"""Measure whole-call dispatch alternatives on changing inputs. Windows x64 only."""
import argparse
from collections import Counter
import ctypes as ct
import json
import os
from pathlib import Path
import platform
import random
from statistics import median
import struct
from time import perf_counter_ns

import variants as v
from paired import OUT, ROOT, digest, call, assembly, need, blocks
from control import CAP, image, cell, ret
from dot32 import frame, ZERO, IMAGE, SIGN, MAX

CANDIDATES=("base","tree","early")
STRIDE=16448
SEED=804721


def sources():
    base=v.generate("base")
    tree=v.generate("tree")
    early=v.once(tree,"    cmp r11d, 0x20\n    jae .Lupper",
                 "    cmp r11d, 1\n    je .const\n    jb .return\n"
                 "    cmp r11d, 0x20\n    jae .Lupper")
    early=v.once(early,"    cmp r11d, 0\n    je .return\n    cmp r11d, 1\n    je .const\n","")
    for name,s in zip(CANDIDATES,[base,tree,early]):
        yield name,s


def engines():
    need(os.name=="nt" and digest(OUT/"compact.bin")==v.PIN,"compact engine required")
    blobs={}
    for name,source in sources():
        p=OUT/("var_"+name)
        p.with_suffix(".s").write_text(source,encoding="utf8",newline="\n")
        assembly(p.with_suffix(".s"),"x86_64-unknown-none-elf",p.with_suffix(".o"))
        call(os.getenv("LLD","lld"),"-flavor","gnu","-m","elf_x86_64","-Ttext=0",
             "--oformat=binary","--entry=emp_run","-o",p.with_suffix(".bin"),p.with_suffix(".o"))
        blobs[name]=p.with_suffix(".bin").read_bytes()
    need(blobs["base"]==(OUT/"compact.bin").read_bytes(),"byte identity")
    return blobs


def sequence():
    assembly("bench/sequence.s","x86_64-pc-windows-msvc",OUT/"sequence.obj")
    lib=OUT/"sequence.dll"
    call(os.getenv("LLD","lld"),"-flavor","link","/machine:x64","/nodefaultlib",
         "/timestamp:0","/dll","/noentry","/out:"+str(lib),"/export:sequence",OUT/"sequence.obj")
    f=ct.CDLL(str(lib)).sequence
    f.argtypes=(ct.c_void_p,ct.c_void_p,ct.c_uint32)
    f.restype=ct.c_uint64
    return f


def distributions():
    rng=random.Random(SEED)
    def disk(n):
        return (ROOT/n).read_bytes()
    def invert_seed(i):
        return (i%8)*2**56 + rng.randrange(1<<55)
    basic=image(ret,size=1)
    yield "return",[(basic,bytes([i]),CAP) for i in range(16)]
    yield "reject",[(bytes([i])*24,b"",CAP) for i in range(16)]
    yield "const",[(image(*([cell(1,k=i)]*1023),ret),b"",CAP) for i in range(16)]
    samples={n:(a,b) for n,a,b in v.workloads(False)}
    need(len(samples["p1_1024"][1])==8,"mixed example")
    yield "mixed",[(samples["p1_1024"][0],bytes([i])*8,CAP) for i in range(16)]
    yield "gcd",[(samples["gcd64"][0],struct.pack("<QQ",invert_seed(i),rng.getrandbits(64)),CAP)
                  for i in range(16)]
    sort=samples["sort16"][0]
    yield "sort",[(sort,rng.randbytes(16),CAP) for i in range(16)]
    yield "exhaust",[(sort,rng.randbytes(16),i*67) for i in range(16)]
    yield "schedule",[(samples["shift"][0],bytes([i%3,i%2,i%4,i//8,i%8,i%4,31*i%256]),CAP) for i in range(16)]
    parser=disk("examples/flow/decimal.emp")
    data=[str(3**i).encode()+b"\n" for i in range(16)]
    def parse(i):
        s=(data[i]*(110//len(data[i])))
        return parser,(bytes(32)+bytes([len(s),0])+s).ljust(144,b"\0"),CAP
    yield "parser",[parse(i) for i in range(16)]
    crc=disk("library/lib/crc32.emp")
    def request(i):
        n=int.from_bytes(crc[10:12],"little")
        return crc,struct.pack("<IH",i,n-6)+rng.randbytes(n-6),CAP
    yield "crc",[request(i) for i in range(16)]
    def finite():
        return rng.randint(0,MAX)|(rng.getrandbits(1)*SIGN)
    yield "dot",[(IMAGE,frame(ZERO,[(finite(),finite()) for _ in range(21)]),CAP) for i in range(16)]
    yield "borrow",[(IMAGE,frame(ZERO,[(SIGN+1,1)]*(21-i)),CAP) for i in range(16)]


def check_cases():
    for name,rows in distributions():
        need(len(rows)==len(set(rows))==16,"input diversity")
        cases=[blocks.run(*r) for r in rows]
        print(name,dict(Counter(c.status for c in cases)),min(c.spent for c in cases),
              max(c.spent for c in cases),flush=True)
        required={"reject":2,"exhaust":32}.get(name,0)
        need(all(c.status==required for c in cases),"workload assumptions")


def measure(table,seed,rounds):
    batch=sequence()
    arena=ct.create_string_buffer(16*STRIDE+12288)
    base=(ct.addressof(arena)+4095+64)&-4096
    rng=random.Random(seed)
    stats={}
    for name,requests in distributions():
        gold=[blocks.run(*r) for r in requests]
        debit=sum(z.spent for z in gold)
        passes=max(1,min(96,50000//max(1,debit)))
        # Reuse the mailbox contents for a batch. Each slot has a different
        # request. Copy the full immutable part and guards back after timing.
        rows=[]
        for (img,data,budget),z in zip(requests,gold):
            buf=bytearray(b"\xa5"*STRIDE)
            struct.pack_into("<III",buf,496,len(img),len(data),budget)
            buf[512:512+len(data)]=data
            buf[1024:1024+len(img)]=img
            saved=bytes(buf)
            buf[:288]=z.encode()
            buf[10240:16384]=bytes(6144)
            rows.append((saved,bytes(buf)))
        init=b"".join(t for t,_ in rows)
        goldbytes=b"".join(t for _,t in rows)
        times=[]
        def timer(ptr,code):
            ct.memset(ptr-64,0xc8,64)
            ct.memmove(ptr,init,len(init))
            need(batch(ptr,code,1)==debit,"warm-up")
            need(ct.string_at(ptr,len(init))==goldbytes,"warm bytes")
            start=perf_counter_ns()
            got=batch(ptr,code,passes)
            ns=perf_counter_ns()-start
            need(ns>0 and got==passes*debit,"timed batch")
            need(ct.string_at(ptr-64,64)==b"\xc8"*64 and
                 ct.string_at(ptr,len(init))==goldbytes,"batch bytes")
            return ns
        for _ in range(rounds):
            schedule=[(c,slot,pad,off) for c in CANDIDATES for slot in (0,1)
                      for pad in v.PADS for off in (0,16,32,48)]
            rng.shuffle(schedule)
            for c,slot,pad,off in schedule:
                codes=(table["base",slot,pad],table[c,1-slot,pad])
                first=rng.randrange(2)
                elapsed=[0,0]
                for j in [first,1-first]:
                    elapsed[j]=timer(base+off,codes[j])
                times.append([c,slot,pad,off,first,*elapsed])
        stats[name]=dict(steps=debit,passes=passes,samples=times)
        print(name,*[round(median(s[-1]/s[-2] for s in times if s[0]==n),3)
                     for n in CANDIDATES],flush=True)
    return dict(system=platform.platform(),processor=platform.processor(),
                adapter=digest(OUT/"sequence.dll"),dll=digest(OUT/"variants.dll"),rounds=rounds,
                columns=["candidate","reference_slot","code_pad","mailbox_mod64","first","ref_ns","ns"],
                seed=seed,results=stats)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    p.add_argument("--measure",action="store_true")
    p.add_argument("--rounds",type=int,default=5)
    p.add_argument("--seed",type=int,default=SEED)
    args=p.parse_args()
    need(1<=args.rounds<=21,"rounds")
    check_cases()
    v.NAMES=CANDIDATES
    blobs=engines()
    cases=list(v.workloads(False))
    cases.append(("dot-part",IMAGE,frame(ZERO,[(1,1)])))
    report,dll,table=v.validate(blobs,cases)
    report["engines"]={n:dict(bytes=len(b),sha256=digest(OUT/("var_"+n+".bin")))
                       for n,b in blobs.items()}
    if args.work:
        v.boot_all(cases,args.work)
    if args.measure:
        report.update(measure(table,args.seed,args.rounds))
    (OUT/("dispatch_"+str(args.seed)+".json")).write_text(
        json.dumps(report,separators=(",",":"))+"\n",encoding="utf8",newline="\n")


if __name__=="__main__":
    main()
