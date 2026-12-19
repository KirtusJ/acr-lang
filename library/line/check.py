"""Exhaustive cursor boundaries and stateful replay against Python slicing."""
from pathlib import Path
import struct
from hashlib import sha256
import random
import argparse
import json
import sys
import emit
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"tools"),str(ROOT/"tests")]
from native import Engine
from model import NONE,Result
import blocks


def wrap(s,c,ev=0,arg=0):
    return struct.pack("<4B4x32s",ev,arg,len(s),c,s)


def update(s,c,e,b):
    act=e if e>=9 else 0
    if e==1:
        if len(s)==32:
            act=16
        else:
            s,c=s[:c]+bytes([b])+s[c:],c+1
    elif e==2: c=max(0,c-1)
    elif e==3: c=min(len(s),c+1)
    elif e==4: c=0
    elif e==5: c=len(s)
    elif e==6 and c: s,c=s[:c-1]+s[c:],c-1
    elif e==7: s=s[:c]+s[c+1:]
    elif e==8: s,c=b"",0
    return s,c,act


def check():
    parser=argparse.ArgumentParser()
    parser.add_argument("--rust",action="store_true")
    parser.add_argument("--work",type=Path)
    args=parser.parse_args()
    img=(emit.HERE/"line.emp").read_bytes()
    if img!=emit.emit(): raise RuntimeError("emitter")
    engine=Engine(compact=True)
    rust=None
    if args.rust:
        import reference
        rust=reference.Independent(reference.build(False))
    extra=[]
    tests=0

    def trial(s,c,e,b,diff=False):
        nonlocal tests
        data=wrap(s,c,e,b)
        s,c,act=update(s,c,e,b)
        result=engine.run(img,data,832)
        spent=struct.unpack_from("<I",result,8)[0]
        expected=Result(0,NONE,spent,act,wrap(s,c),832).encode()
        if result!=expected or not 0<spent<=832:
            raise RuntimeError(tests)
        if diff:
            if blocks.run(img,data,832).encode()!=result or (rust and rust.run(img,data,832)!=result):
                raise RuntimeError("engine disagreement",tests)
            if c==0 and len(extra)<96 and (len(s) in (0,1,31,32)):
                extra.append(("edit",img,data,832,expected))
            if engine.run(img,data,spent-1)!=Result(32,len(img)-8,spent-1,bound=832).encode():
                raise RuntimeError("partial result")
        tests+=1
        return s,c

    for n in range(33):
        for c in range(n+1):
            for ev in range(16):
                trial(bytes(range(32,32+n)),c,ev,126,True)
    invalid=[wrap(b"",0,1,b) for b in (0,31,127,255)]
    invalid += [wrap(b"",0,16),wrap(b"",1),wrap(b"x"*33,0),wrap(b"\xff",0),wrap(b"\0",0)]
    for data in invalid:
        result=engine.run(img,data,832)
        if result[0] not in (33,37) or any(result[12:24]+result[28:]) or blocks.run(img,data,832).encode()!=result:
            raise RuntimeError("invalid state")
        extra.append(("invalid",img,data,832,result))
    rng=random.Random(4472)
    s,c=b"",0
    for _ in range(100000):
        e=rng.choice([1]*10+[2,3,4,5,6,6,7,7,8,9,12,14])
        s,c=trial(s,c,e,rng.randrange(32,127))
    report=dict(bytes=len(img),sha256=sha256(img).hexdigest(),bound=832,valid=tests,invalid=len(invalid),
                differential=tests-100000,rust=bool(rust))
    if args.work:
        import guest
        n=guest.fixtures(True,extra)
        elf=guest.link("editor","pcpos/compact.s",guest.OUT/"compact.bin")
        info=guest.boot(args.work.resolve(),elf,label="AL3 GCD8 SORTBITS PAIRS")
        report["guest"]=dict(cases=len(extra),total=n,elf=guest.digest(elf),
                             **{k:info[k] for k in ("kernel","serial_sha256","application_exit","emulator_exit")})
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    check()
