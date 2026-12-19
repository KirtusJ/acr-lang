"""Three-way differential replay. A discrepancy stops the run, no voting."""
import argparse
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import struct
import subprocess

from direct import Engine, ROOT, NONE, blocks
from guest import need, digest, boot, OUT
from stream import TAG, decode
from control import trials, image, cell, CAP
from rust_build import assembly, call, TARGET, HOST
from rust import vectors, request
from source import frame, source
from develop import program

PIN="0673b20a692b3f9d43882b3c26a03cb83fe2fcab7ffa90c60ce3c1dbd97a8d69"


def build(guest):
    dest=OUT/("ref_guest" if guest else "ref_host")
    dest.mkdir(exist_ok=True,parents=True)
    target=TARGET if guest else HOST
    common=[os.getenv("RUSTC","rustc"),"--edition=2021","--target",target,"-Dwarnings",
            "-Cpanic=abort","-Copt-level=s","-Coverflow-checks=yes","-Ccodegen-units=1"]
    crate=dest/"libemp_reference.rlib"
    lib=dest/("adapter.a" if guest else "adapter.lib")
    call(*common,"--crate-name","emp_reference","--crate-type=rlib","reference/lib.rs","-o",crate)
    call(*common,"--crate-type=staticlib","-Clto=fat","--extern","emp_reference="+str(crate),
         "reference/adapter.rs","-o",lib)
    lld=os.getenv("LLD","lld")
    if guest:
        assembly("pcpos/rust.s","x86_64-unknown-none-elf",dest/"print.o")
        out=OUT/"reference.elf"
        call(lld,"-flavor","gnu","-m","elf_x86_64","--gc-sections","-T","pcpos/guest.ld",
             dest/"print.o",lib,"-o",out)
    else:
        assembly("rust/win-mem.s",HOST,dest/"mem.obj")
        # Keep compiler-inserted stack probing for this larger frame.
        chk=dest/"probe.lib"
        call(lld,"-flavor","link","/machine:x64","/dll","/noentry","/nodefaultlib",
             "/def:reference/kernelbase.def","/timestamp:0","/implib:"+str(chk),
             "/out:"+str(dest/"import-probe.dll"))
        out=OUT/"reference.dll"
        call(lld,"-flavor","link","/machine:x64","/dll","/noentry","/nodefaultlib",
             "/timestamp:0","/opt:ref","/export:test_invoke","/out:"+str(out),lib,dest/"mem.obj",chk)
    need((OUT/"compact.bin").read_bytes() not in out.read_bytes(),"engine linked")
    return out


class Independent:
    def __init__(self,artifact):
        self.dll=ct.CDLL(str(artifact))
        self.f=self.dll.test_invoke
        self.f.argtypes=(ct.c_void_p,ct.c_void_p,ct.c_uint32,ct.c_void_p)
        self.f.restype=ct.c_uint32

    def run(self,img,data,fuel):
        s=request(img,data,fuel)
        need(len(s)<=9000,"test transport")
        buf=ct.create_string_buffer(s)
        out=ct.create_string_buffer(320)
        ct.memset(out,0xda,320)
        need(self.f(None,buf,len(s),ct.addressof(out)+16)==0,"reference bridge")
        need(buf.raw[:-1]==s and out.raw[:16]==out.raw[304:]==b"\xda"*16,"bridge guard")
        return out.raw[16:304]


def cases():
    for _,img,data,fuel,expected in trials():
        yield img,data,fuel,expected
    yield from vectors()
    for name,rs in (("c32",False),("rust32",True)):
        img=(ROOT/"examples/source"/(name+".emp")).read_bytes()
        for x in (0,1,2**32-1):
            yield img,frame(source(rs,[(b"+",2),(b"*",3)]),x),CAP,None
    a=(ROOT/"examples/answer.emp").read_bytes()
    yield program("census"),a.ljust(256,b"\0"),CAP,None
    yield program("rewrite"),a.ljust(240,b"\0")+struct.pack("<II8s",0,13,a[16:24]),CAP,None
    for size in [0,15,16,17,8207,8208,8209]:
        yield bytes(size),bytes(257),NONE,None
    for k in (1023,1024,1025):
        yield image(*([cell(2)]*(k-1)),cell(0)),b"",CAP,None
    # Every opcode and all byte-valued field boundaries, both profiles.
    for p in (0,1):
        for op in range(256):
            raw=image(cell(op),cell(0))
            yield raw[:5]+bytes([p])+raw[6:],b"",CAP,None
        for op in sorted(blocks.SHAPE):
            raw=image(cell(op),cell(0)) if op else image(cell(0))
            for off in range(17,24):
                for v in (0,1,2,7,8,15,16,31,255):
                    raw1=raw[:off]+bytes([v])+raw[off+1:]
                    yield raw1[:5]+bytes([p])+raw1[6:],b"",CAP,None
    # Legal bodies plus isolated bit flips including priorities on invalid inputs.
    rng=random.Random(8109)
    for n in range(1000):
        depth=rng.randrange(1,18)
        code=[cell(1,2,k=rng.randrange(4)),cell(0x20,0,0,n%2)]
        suffix=[]
        for _ in range(depth):
            if rng.getrandbits(1):
                code.append(cell(0x33,0,2,k=3))
                suffix.append([cell(0x32,1)])
            else:
                code.append(cell(0x30))
                suffix.append([cell(0x31),cell(2,7,2),cell(0x32)])
        code.extend([cell(0x10,5,5,2),cell(0x45,5,0)])
        for part in reversed(suffix):
            code.extend(part)
        img=image(*code,cell(0,5),output=8)
        fuel=rng.choice((0,1,7,99,311))
        yield img,b"",fuel,None
        bit=rng.randrange(len(img)*8)
        bad=bytearray(img)
        bad[bit//8]^=1<<(bit%8)
        yield bytes(bad),b"",fuel,None
    # Avoid mirroring overflow logic in the generator.
    for op in range(0x10,0x1a):
        vals=[0,1,2,3,31,32,63,64,65,2**32-1,2**32,2**63,2**64-1]
        for x in vals:
            for y in vals:
                for rd in (1,2):
                    raw=image(cell(5,1),cell(1,3,k=8),cell(5,2,3),cell(op,rd,1,2),cell(0,rd),size=16)
                    yield raw,struct.pack("<QQ",x,y),CAP,None


def run(work=None):
    need(digest(ROOT/"reference/lib.rs")==PIN,"changed evaluator")
    asm=Engine(compact=True)
    dll=build(False)
    oracle=Independent(dll)
    h=sha256()
    status={}
    rows=[]
    total=0
    for img,data,b,want in cases():
        raw=request(img,data,b)
        result=oracle.run(img,data,b)
        native=asm.run(img,data,b)
        model=blocks.run(img,data,b).encode()
        if native!=model or native!=result or (want is not None and native!=want):
            raise ValueError("disagreement",total,img.hex(),data.hex(),b,model.hex(),
                             native.hex(),result.hex())
        h.update(struct.pack("<I",len(raw))+raw+result)
        total+=1
        if result[0] not in status or (total%293==0 and len(rows)<32):
            rows.append((raw,result))
        status[result[0]]=status.get(result[0],0)+1
    need(set(status)==set(range(16))|set(range(32,39)),"diagnostic coverage "+str(status))
    print("joint",total,h.hexdigest(),status,flush=True)
    need(1<=len(rows)<=64,"guest size")
    stream=b"".join(struct.pack("<I",len(s))+s for s,_ in rows)
    (OUT/"rust.stream").write_bytes(stream)
    exe=build(True)
    need(exe.read_bytes().count(stream)==1,"guest requests")
    report=dict(reference=PIN,cases=total,digest=h.hexdigest(),status=status,dll=digest(dll),
                guest_requests=len(rows),stream=sha256(stream).hexdigest(),elf=digest(exe),
                rustc=subprocess.check_output([os.getenv("RUSTC","rustc"),"-V"]).decode().strip())
    if work:
        capture=boot(work.resolve(),exe,label=TAG,capture=len(rows))
        need([decode(s) for s in capture["responses"]]==[r for _,r in rows],"guest")
        report["guest"]=capture
    (OUT/("reference-live.json" if work else "reference-build.json")).write_bytes(
        (json.dumps(report,indent=2,sort_keys=True)+"\n").encode())
    print("guest",len(rows),"matched" if work else "prepared",report["elf"])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    run(p.parse_args().work)
