"""Test the no_std interface on Windows and in the offline x86-64 guest."""
import argparse
import ctypes as c
from hashlib import sha256
import json
import os
from pathlib import Path
import random
from struct import pack, pack_into
import subprocess
from direct_guest import batch, CASES
from stream import TAG, decode, unpack
from model import Result, NONE
from guest import need, digest, boot, OUT, ROOT
from rust_build import build
from migration import PATHS
import blocks

DEF = 1048576


def request(img,data,budget):
    return pack("<II",len(img),budget)+img+data


def vectors():
    for name in CASES:
        img,stream,want = batch(name)
        for (data,fuel),ref in zip(unpack(stream),want,strict=True):
            yield img,data,fuel,ref
    img = (ROOT/"examples/direct/reserve.emp").read_bytes()
    m = (1<<64)-1
    good = pack("<Q",m)
    for b in (0,1,2,3,4,5):
        yield img,good,b,Result(32,16+8*b,b).encode()
    yield img,good,DEF,Result(0,NONE,7,m-1).encode()
    yield img,good,DEF+1,Result(13,NONE).encode()
    yield img,bytes(257),DEF+1,Result(12,10).encode()
    yield bytes(8209),bytes(257),0,Result(1,0).encode()
    yield img[:-1]+b"\x80",b"",0,Result(11,68).encode()
    yield b"",b"",NONE,Result(1,0).encode()


def stress():
    rng = random.Random(81535)
    path = ROOT/"examples"
    for name in ("reserve","credit","charge","admit"):
        img,_,_ = batch(name)
        n = int.from_bytes(img[10:12],"little")
        for b in range(8*len(img)):
            v = bytearray(img)
            v[b//8] ^= 1 << (b%8)
            yield bytes(v),rng.randbytes(n),rng.choice((0,7,DEF,NONE))
    for f in sorted(ROOT/(s+".emp") for s in PATHS):
        blob = f.read_bytes()
        size = int.from_bytes(blob[10:12],"little")
        for fuel in (0,1,6,7,8,24,64,DEF-1,DEF,DEF+1,NONE):
            yield blob,rng.randbytes(size),fuel
    for n in [0,1,255,256,257]:
        # Max-size images. The last two values differ in admission.
        img = pack("<4sBBHHHHH",bytes.fromhex("a743521a"),1,1,0,1024,256,n,0)
        img += bytes.fromhex("0101000001000000")*1023 + bytes(8)
        for k in (0,1,255,256,257):
            yield img,rng.randbytes(k),DEF
    reserve = (path/"direct/reserve.emp").read_bytes()
    for n in range(65536):
        yield reserve,pack("<Q",n),7


def host(artifact,rows):
    dll = c.CDLL(str(artifact))
    call = dll.test_invoke
    call.argtypes = (c.c_void_p,c.c_void_p,c.c_uint32,c.c_void_p)
    call.restype = c.c_uint32
    arena = c.create_string_buffer(16384+192)
    addr = (c.addressof(arena)+127)&-64
    answer = c.create_string_buffer(288+128)
    dest = c.addressof(answer)+64
    c.memset(addr-64,0xab,16384+128)
    guard = bytes([0xab])*64
    total = 0
    h = sha256()

    def test(img,data,budget,expect):
        nonlocal total
        req = request(img,data,budget)
        raw = c.create_string_buffer(req)
        c.memset(dest-64,0xab,288+128)
        before = bytearray(c.string_at(addr+288,10240-288))
        pack_into("<III",before,496-288,len(img),len(data),budget)
        if len(img)<=8208:
            before[1024-288:1024-288+len(img)] = img
        if len(data)<=256:
            before[512-288:512-288+len(data)] = data
        need(call(addr,raw,len(req),dest)==0,"bridge rejected row "+str(total))
        need(raw.raw==req+b"\0","changed input")
        need(c.string_at(dest,288)==expect==c.string_at(addr,288),"response "+str(total))
        need(c.string_at(addr+288,len(before))==before,"request overwritten")
        need(c.string_at(addr+10240,6144)==bytes(6144),"private residue")
        need(all(c.string_at(p,64)==guard for p in (addr-64,addr+16384,dest-64,dest+288)),
             "damaged guard")
        h.update(pack("<I",len(req))+req+expect)
        total += 1

    for item in rows:
        test(*item)
    for img,data,budget in stress():
        # Independent low bit search for the exhaustive short masks.
        if img==rows[0][0] and len(data)==8 and budget==7:
            n = int.from_bytes(data,"little")
            value = n if not n else n-(next(1<<b for b in range(64) if n&(1<<b)))
            expect = Result(0,NONE,7,value).encode()
        else:
            expect = blocks.run(img,data,budget).encode()
        test(img,data,budget,expect)
    return dict(count=total,sha256=h.hexdigest(),dll=digest(artifact))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    p.add_argument("--guest-only",action="store_true")
    args = p.parse_args()
    rows = list(vectors())
    need(len(rows)==64,"case count")
    stream = bytearray()
    answers = []
    for img,data,budget,expect in rows:
        need(blocks.run(img,data,budget).encode()==expect,"reference mismatch")
        r = request(img,data,budget)
        stream += pack("<I",len(r))+r
        answers.append(expect)
    (OUT/"rust.stream").write_bytes(stream)
    report = dict(engine=digest(OUT/"compact.bin"),count=len(rows),
                  stream=sha256(stream).hexdigest(),frames=sha256(b"".join(answers)).hexdigest(),
                  rustc=subprocess.check_output([os.getenv("RUSTC","rustc"),"-V"]).decode().strip())
    elf = build(True)
    report.update(elf=digest(elf))
    need(elf.read_bytes().count(bytes(stream))==1,"linked requests")
    if not args.guest_only:
        report["host"] = host(build(False),rows)
        print("host",report["host"],flush=True)
    if args.work:
        result = boot(args.work.resolve(),elf,label=TAG,capture=len(rows))
        need([decode(s) for s in result["responses"]]==answers,"different guest bytes")
        report["guest"] = result
    print("guest",len(answers),"matched" if args.work else "prepared",report["elf"])
    (OUT/("rust-live.json" if args.work else "rust-build.json")).write_bytes(
        (json.dumps(report,indent=2,sort_keys=True)+"\n").encode())


if __name__=="__main__":
    main()
