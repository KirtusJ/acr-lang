"""Integer oracle uses signed dot products and floor division, independently of Emperor."""
from hashlib import sha256
from pathlib import Path
import argparse
import sys
import struct
import random
import json

import emit
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"tests"),str(ROOT/"tools")]
from native import Engine
import blocks
from model import Result, NONE

def oracle(data,read):
    cost = 1298 if read else 1210
    for i,u in enumerate(data[:16]):
        if u > 64:
            return Result(37,64,7+6*i,bound=cost)
    out = bytearray()
    for i in range(8):
        prod = sum(data[j]*(data[32+16*i+j]-128) for j in range(16))
        if read:
            bias = int.from_bytes(data[16+2*i:18+2*i],"little")-32768
            z = max(0,min(4095,(prod+64*bias)//16 + 2048))
            q,r = divmod(z,256)
            out.extend(struct.pack("<Q",(256+r)*2**q))
        else:
            out.append(max(0,min(64,prod//64+data[16+i]+data[24+i]-256)))
    return Result(0,NONE,cost,0,bytes(out),cost)


def inputs():
    for u in (0,1,32,63,64):
        for a in (0,127,128,129,255):
            for b in (0,127,128,129,255):
                yield bytes([u]*16+[a]*16+[b]*128)
    for i in range(16):
        for x in (65,255):
            yield bytes(i)+bytes([x])+bytes(159-i)
    for x in range(256):
        yield bytes([1]+[0]*15)+b"\x00\x80"*8+bytes([x])*128
    rng = random.Random(3201)
    for _ in range(1500):
        yield bytes(rng.randrange(65) for _ in range(16))+rng.randbytes(144)


def check():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rust",action="store_true")
    parser.add_argument("--work",type=Path)
    args = parser.parse_args()
    tests = {"x86":Engine(compact=True).run,"spec":lambda a,d,c:blocks.run(a,d,c).encode()}
    if args.rust:
        import reference
        tests["rust"]=reference.Independent(reference.build(False)).run
    report = dict(evaluators=list(tests))
    extra = []
    for read,name in enumerate(("state","weight")):
        img = (emit.HERE/(name+".emp")).read_bytes()
        if img != emit.tile(read):
            raise ValueError("emitter")
        cost = 1298 if read else 1210
        def matches(data,fuel,result,guest=False):
            expected = result.encode()
            for key,test in tests.items():
                if test(img,data,fuel)!=expected:
                    raise ValueError(key,name,data.hex(),result)
            if guest:
                extra.append((name,img,data,fuel,expected))
        cases=0
        for i,data in enumerate(inputs()):
            matches(data,cost,oracle(data,read),i%43==0 or 125<=i<157)
            cases+=1
        matches(bytes(160),cost-1,Result(32,len(img)-8,cost-1,bound=cost),True)
        matches(bytes(159),0,Result(12,10),True)
        matches(bytes(161),cost,Result(12,10),True)
        report[name]=dict(cases=cases+3,bytes=len(img),sha256=sha256(img).hexdigest(),steps=cost)
    if args.work:
        import guest
        n=guest.fixtures(True,extra)
        elf=guest.link("neural","pcpos/compact.s",guest.OUT/"compact.bin")
        info=guest.boot(args.work.resolve(),elf,label="AL3 GCD8 SORTBITS PAIRS")
        report["pcpos"]=dict(tile_cases=len(extra),total=n,elf=guest.digest(elf),
                               **{k:info[k] for k in ("kernel","serial_sha256","application_exit","emulator_exit")})
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    check()
