"""Direct source interpreter exercises. Only tests use the host grammar below."""
import argparse
from hashlib import sha256
from pathlib import Path
import random
import re
import struct
from develop import need, replace
from direct import Engine, ROOT, blocks, Result, NONE
from stream import package, pack, decode

D=ROOT/"examples/source"
N=1<<32
PIN={"c32":("7e5e8fe9da714fd9c186e3c2feb50f7a64a90c46a588072acff502b5d3be7446",16027),
     "rust32":("0fa93c6f60a98d115ab0fe6b7b157bac2c568d05f69b8b2de7ab27ab2ff3d58c",11138)}


def source(rs,seq):
    mid=b"".join(op+str(x).encode()+(b"u32" if rs else b"u") for op,x in seq)
    if rs:
        return b"pub fn f(x:u32)->u32{x"+mid+b"}\n"
    return b"unsigned f(unsigned x){return x"+mid+b";}\n"


def frame(code,x):
    need(0<len(code)<=252,"source length")
    return code.ljust(252,b"\0")+x.to_bytes(4,"little")


def expected(rs,record):
    text=record[:252].rstrip(b"\0")
    x=int.from_bytes(record[252:],"little")
    prefix,tail=(b"pub fn f(x:u32)->u32{x",b"}\n") if rs else (b"unsigned f(unsigned x){return x",b";}\n")
    if not text.startswith(prefix) or not text.endswith(tail):
        return None
    expr=text[len(prefix):-len(tail)]
    suffix=b"u32" if rs else b"u"
    if not re.fullmatch(rb"(?:[+*](?:0|[1-9][0-9]{0,9})"+suffix+rb")*",expr):
        return None
    # Split by addition first. Use unbounded products, checking every
    # Rust intermediate, even if a later factor is zero.
    result=0
    for group in (str(x).encode()+expr.replace(suffix,b"")).split(b"+"):
        term=1
        for raw in group.split(b"*"):
            y=int(raw)
            if y>=N: return None
            term*=y
            if rs and term>=N: return None
        result+=term
    if rs and result>=N: return None
    return result%N


def cases(rs):
    sample=source(rs,[(b"+",2),(b"*",3)])
    need((D/("add.rs" if rs else "add.c")).read_bytes()==sample,"checked-in sample")
    longest=45 if rs else 72
    for seq in [[],[(b"+",2),(b"*",3)],[(b"*",2)],[(b"+",1)],
                [(b"*",N-1),(b"*",0)],[(b"+",N-1),(b"*",2)],
                [(b"*",0),(b"+",N-1)],[(b"+",N)],[(b"+",0)]*longest]:
        for x in (5,0,N-1):
            yield frame(source(rs,seq),x)
    for z in [b"00",b"01",b"",b"4294967296",b"000000000000000001",b"0x1",b"1 ",b"-1",b"3_0"]:
        yield frame(sample.replace(b"+2u",b"+"+z+b"u"),5)
    for i in range(len(sample)):
        yield frame(sample[:i]+sample[i+1:],5)
    # Each byte position of this complete file with every replacement,
    # including valid source changes and text outside the grammar.
    for i in range(len(sample)):
        for b in range(256):
            yield frame(replace(sample,i,b),5)
    for pos in range(len(sample),252):
        yield replace(frame(sample,5),pos,10)
    rng=random.Random(77)
    for _ in range(500):
        seq=[(rng.choice((b"+",b"*")),rng.choice((rng.randrange(N),0,1,2,7,N-1)))
             for _ in range(rng.randrange(12))]
        yield frame(source(rs,seq),rng.randrange(N))


def collect(driver,work=None):
    for name,(pin,bound) in PIN.items():
        rs=name=="rust32"
        buf=(D/(name+".emp")).read_bytes()
        need(sha256(buf).hexdigest()==pin,"interpreter")
        # First failed integration used 10 as z instead of k for REPEAT.
        bad_at=656 if rs else 744
        wrong=bytearray(buf)
        need(wrong[bad_at:bad_at+8]==bytes.fromhex("330009000a000000"),"loop encoding")
        wrong[bad_at+3:bad_at+5]=b"\x0a\x00"
        reject=Result(11,bad_at+3).encode()
        need(driver.run(bytes(wrong),bytes(256),0)==blocks.run(bytes(wrong),bytes(256),0).encode()==reject,
             "mistaken example")
        h=sha256(buf)
        guest=[]
        accepted=refused=compared=0
        for i,data in enumerate(cases(rs)):
            want=expected(rs,data)
            raw=driver.run(buf,data,bound,fill=i%256)
            status,pc,steps,n,value,W=struct.unpack_from("<IIIIQI",raw)
            need(W==bound and 1<=steps<=bound and n==0 and not any(raw[28:]),name,i,"fields")
            if want is None:
                need(status==37 and not value and 16<=pc<len(buf) and buf[pc]==0x23,name,i,"refusal",pc,status)
                refused+=1
            else:
                need(status==0 and pc==NONE and value==want,name,i,data,value,want)
                accepted+=1
            h.update(data+raw)
            if i<36 or i%293==0:
                need(blocks.run(buf,data,bound).encode()==raw,name,"model",i)
                compared+=1
                if i<36:
                    guest.append((data,bound,raw))
            if i in (0,3,24):
                for b in (0,steps-1,steps):
                    r=driver.run(buf,data,b)
                    need(blocks.run(buf,data,b).encode()==r and
                         (r==raw if b==steps else r[:4]==b"\x20\0\0\0" and not any(r[12:24])
                          and not any(r[28:])),"budget")
                    guest.append((data,b,r))
        print(name,accepted,"accepted",refused,"refused",compared,"model samples",
              h.hexdigest(),flush=True)
        doc=package(buf,pack([(d,b) for d,b,_ in guest]),name,work)
        trace=[r for _,_,r in guest]
        if work:
            need(list(map(decode,doc["responses"]))==trace,"PCP-OS",name)
        yield "run_"+name,doc,["EMP1 "+r.hex() for r in trace]


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--work",type=Path)
    args=parser.parse_args()
    for label,meta,lines in collect(Engine(compact=True),args.work):
        print(label,len(lines),meta["elf"],"live" if args.work else "rebuilt",flush=True)
