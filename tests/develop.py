"""Independent arithmetic oracles for two directly supplied developer tools."""
import argparse
from hashlib import sha256
from pathlib import Path
import random
import struct
from direct import Engine, ROOT, blocks, Result, NONE
from stream import package, pack, decode

D=ROOT/"examples"/"develop"
FILES={"census":"a46e2a6b0f6b992876a9934ab61992aa1e03dcb4a4ba4fd0d44d02c1a88419b6",
       "rewrite":"ea4ee614cfba3d1aa52c3152051f832f61735def9c07e945ef0c5075d21e173c"}
ANSWER=(ROOT/"examples/answer.emp").read_bytes()


def need(test,*why):
    if not test:
        raise ValueError(*why)


def program(name):
    buf=(D/(name+".emp")).read_bytes()
    need(sha256(buf).hexdigest()==FILES[name],"program changed",name)
    return buf


def header(data):
    return struct.unpack_from("<4sBBHHHHH",data)


def census(data):
    magic,v,p,res,n,L,O,tail=header(data)
    if magic!=b"\xa7CR\x1a" or v!=1 or p>1 or res: return 88
    if n==0: return 152
    if n>30: return 184
    if L>256: return 232
    if O>p*256 or tail: return 256
    if any(data[16+n*8:]): return 592
    ops=data[16:16+n*8:8]
    counts=[sum(x in family for x in ops) for family in (
        (1,), (4,5), (68,69), range(48,52), range(64,68))]
    scalar=int.from_bytes(bytes([n]+counts),"little")
    return Result(0,NONE,187+14*n+3*sum(counts),scalar,b"",1207)


def rewrite(data):
    magic,v,p,res,n,L,O,tail=header(data)
    i,k,old=struct.unpack_from("<II8s",data,240)
    if magic!=b"\xa7CR\x1a" or v!=1 or p>1 or res: return 112
    if n>28: return 152
    if L>256: return 192
    if O>p*256 or tail: return 232
    if i+1>=n: return 280
    at=16+8*i
    if data[at:at+8]!=old: return 336
    if old[0]!=1: return 360
    if old[1]>=16 or any(old[2:4]): return 392
    size=16+8*n
    out=data[:at+4]+k.to_bytes(4,"little")+data[at+8:size]
    return Result(0,NONE,65+4*n,size,out.ljust(256,b"\0"),177)


def request(subject=ANSWER,i=0,k=13,old=None):
    need(len(subject)<=240,"length")
    if old is None:
        old=subject[16+8*i:24+8*i]
        need(len(old)==8,"old")
    return subject.ljust(240,b"\0")+struct.pack("<II8s",i,k,old)


def replace(data,at,x):
    return data[:at]+bytes([x])+data[at+1:]


def records(name):
    sample=ANSWER.ljust(256,b"\0") if name=="census" else request()
    yield sample
    # One-bit coverage includes all reserved and inactive bytes.
    for at,b in enumerate(sample):
        for bit in range(8):
            yield replace(sample,at,b^(1<<bit))
    for n in range(1,31):
        for p in (0,1):
            h=struct.pack("<4sBBHHHHH",b"\xa7CR\x1a",1,p,0,n,256,p*256,0)
            if name=="census":
                for x in range(256):
                    yield (h+(bytes([x])+bytes(7))*n).ljust(256,b"\0")
                yield (h+ANSWER[16:24]*(n-1)+bytes(8)).ljust(256,b"\0")
            elif 2<=n<=28:
                for i in range(n-1):
                    body=b"".join(struct.pack("<BBBBI",1,j%16,0,0,j+16)
                                  for j in range(n-1))+bytes(8)
                    for x in (0,0x80000000,0xffffffff):
                        yield request(h+body,i,x)
    if name=="rewrite":
        for j in range(4):
            for x in range(256):
                yield request(replace(ANSWER,16+j,x))
        for i in (1,28,2**31,2**32-1):
            yield request(i=i,old=bytes(8))
    rng=random.Random(6809)
    for _ in range(600):
        junk=rng.randbytes(256)
        yield sample[:16]+junk[16:]
        yield junk


def check(name,driver):
    tool=program(name)
    judge,bound=(census,1207) if name=="census" else (rewrite,177)
    errors=set()
    successes=total=longest=0
    seen=sha256(tool)
    guest=[]
    def compare(data,b,w):
        nonlocal total
        need(driver.run(tool,data,b,fill=total%256)==w.encode(),name,total,"native")
        seen.update(data+struct.pack("<I",b)+w.encode())
        total+=1
    peak=None
    for i,data in enumerate(records(name)):
        expected=judge(data)
        r=blocks.run(tool,data,bound)
        if isinstance(expected,int):
            need(r.status==37 and r.offset==expected and r.bound==bound
                 and not r.value and not r.output,name,i,r,expected)
            if expected not in errors:
                guest.append((data,bound,r))
                errors.add(expected)
        else:
            need(r==expected,name,i,r,expected)
            if r.spent>longest:
                longest=r.spent
                peak=(data,r)
            successes+=1
            if not i or i%521==0:
                guest.append((data,bound,r))
        compare(data,bound,r)
    need(errors==({88,152,184,232,256,592} if name=="census" else
                  {112,152,192,232,280,336,360,392}),errors)
    need(longest==(697 if name=="census" else 177),"maximum")
    data,r=peak
    guest.append((data,longest,r))
    for b in range(longest):
        z=blocks.run(tool,data,b)
        need(z.status==32 and z.spent==b and z.value==0 and not z.output,"budget")
        compare(data,b,z)
        if b in (0,longest-1):
            guest.append((data,b,z))
    for data,b in ((data[:-1],bound),(data,1<<21)):
        z=blocks.run(tool,data,b)
        need(z.status==(12 if len(data)<256 else 13),"length/budget")
        compare(data,b,z)
        guest.append((data,b,z))
    print(name,"full-budget successes",successes,"native checks",total,
          "max charged",longest,seen.hexdigest(),flush=True)
    return guest


def collect(driver,work=None):
    for name in FILES:
        seq=check(name,driver)
        doc=package(program(name),pack([(d,b) for d,b,_ in seq]),name,work)
        trace=[r.encode() for _,_,r in seq]
        if work:
            need(list(map(decode,doc["responses"]))==trace,"PCP-OS",name)
        yield "run_"+name,doc,["EMP1 "+r.hex() for r in trace]


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    args=p.parse_args()
    for n,meta,lines in collect(Engine(compact=True),args.work):
        print(n,len(lines),meta["elf"],"live" if args.work else "rebuilt",flush=True)
