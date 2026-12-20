"""Independent numerical oracle, frame contracts and implementation comparison."""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
import random
import struct

from direct import ROOT, Engine, NONE, blocks
from reference import Independent, build
from guest import need, OUT, digest
from stream import decode, pack, package

PROGRAM = ROOT/"mathematics/dot32.emp"
IMAGE = PROGRAM.read_bytes()
PIN = "d1d420810e8e22cf69b6a475c62ba7f9ae757930689006f83bf862bca4dcb63b"
W = 17593
U = 1<<554
CAP = 1<<20
SIGN = 1<<31
ALL = (1<<32)-1
MAX = 0x7f7fffff
ONE = 0x3f800000
LARGE = 0x7f000000
NAN = 0x7fc00000
INF = 0x7f800000
ZERO = bytes(80)


def binary32(x):
    return struct.unpack("<f",struct.pack("<I",x))[0]


def math_dot(pairs):
    # Decode with the host float conversion, then multiply and add exact
    # rationals. No arithmetic on these operands occurs in floating point.
    acc=Fraction()
    for a,b in pairs:
        x,y=binary32(a),binary32(b)
        if not math.isfinite(x) or not math.isfinite(y):
            return None
        acc+=Fraction(x)*Fraction(y)
    dyadic=acc*(1<<298)
    need(dyadic.denominator==1,"scale")
    return dyadic.numerator


def state(n,count):
    return n.to_bytes(74,"little",signed=True)+struct.pack("<HI",0,count)


def frame(prior,pairs):
    need(len(prior)==80 and len(pairs)<=21,"frame dimensions")
    return prior+struct.pack("<Q",len(pairs))+b"".join(
        struct.pack("<II",a,b) for a,b in pairs).ljust(168,b"\0")


def expected(d):
    if len(d)!=256:
        return 12,0,b""
    n=int.from_bytes(d[:74],"little",signed=True)
    reserved,prior,k=struct.unpack_from("<HIQ",d,74)
    valid=(-prior*U<=n<prior*U) if prior else (n==0)
    if not valid or reserved or k>21 or prior+k>ALL or any(d[88+8*k:]):
        return 37,0,b""
    change=math_dot(struct.iter_unpack("<II",d[88:88+8*k]))
    if change is None:
        return 37,0,b""
    new=n+change
    need(abs(new)<1<<586 and (-(prior+k)*U<=new<(prior+k)*U or prior+k==new==0),
         "arithmetic bound")
    return 0,prior+k,state(new,prior+k)


def extreme():
    # Explicit, sparse analytic predictions, independent of the conversion oracle.
    a,b=(LARGE,LARGE),(LARGE|SIGN,LARGE)
    return [
        ([],0), ([(1,1)],1), ([(SIGN|1,1)],-1),
        ([(SIGN,MAX),(ONE,SIGN),(0,SIGN)],0),
        ([a,(1,1),b],1), ([a,(SIGN|1,1)],(1<<552)-1),
        ([(SIGN|1,1),(0x71800000,0x71800000),b,a],(1<<498)-1),
        ([(MAX,MAX)]*21,21*((1<<24)-1)**2<<506),
        ([(MAX|SIGN,MAX)]*21,-21*((1<<24)-1)**2<<506),
        ([(1,0x800000)],1<<23),
        ([(1,0x7fffff)],(1<<23)-1),
        ([(ONE,ONE)],1<<298),
        ([(0x3f800001,0x3f800001),(0xbf800002,ONE)],1<<252)
    ]


def anchors():
    for pairs,value in extreme():
        need(math_dot(pairs)==value,"independent analytic case")
        yield frame(ZERO,pairs),CAP
    for q in [NAN,INF,0x7f800001,0xff800000,0xffffffff]:
        yield frame(ZERO,[(0,q)]),CAP
        yield frame(ZERO,[(MAX,MAX)]*20+[(q,1)]),CAP
    for p in [-U-1,-U,-U+1,U-1,U]:
        yield frame(state(p,1),[(0,0)]),CAP
    for count in [0,1,ALL-21,ALL-20,ALL-1,ALL]:
        for add in [1,21]:
            yield frame(state(0,count),[(MAX,MAX)]*add),CAP
    for i in [0,73,74,75,80,87,88,255]:
        x=bytearray(256)
        x[i]=255
        yield bytes(x),CAP
    for add in [0,1,21]:
        d=frame(ZERO,[(SIGN|1,1)]*add)
        steps=blocks.run(IMAGE,d).spent
        for budget in [0,steps-1,steps,W]:
            yield d,budget
    yield bytes(255),CAP
    yield bytes(257),CAP


def additional(full):
    # Every exponent combination including non-finite operands, signs vary.
    exps=range(256) if full else [0,1,2,15,16,17,63,126,127,128,150,224,253,254,255]
    for i,j in product(exps,repeat=2):
        a=(i<<23)|((i+j*65537)&0x7fffff)|((j&1)<<31)
        b=(j<<23)|((j+i*129+3)&0x7fffff)|((i&1)<<31)
        yield frame(ZERO,[(a,b)])
    # Below, sign-dependent borrow, exact zero and full propagation.
    for bit in range(0,586,1 if full else 7):
        for s in [-1,1]:
            for t in [-1,1]:
                yield frame(state(s<<bit,ALL-1),[(1|(SIGN if t<0 else 0),1)])
    for n in range(22):
        d=frame(ZERO,[(1,1)]*n)
        for j in range(88+n*8,256):
            x=bytearray(d)
            x[j]=1
            yield bytes(x)
    for j in range(80,88):
        x=bytearray(256)
        x[j]=22 if j==80 else 1
        yield bytes(x)
    for i in range(21):
        for side in range(2):
            for special in (INF,NAN,0x7f800001,0xffffffff):
                pairs=[(1,1)]*21
                pairs[i]=(0,special) if side else (special,0)
                yield frame(ZERO,pairs)


def require_wire(d,budget,raw):
    status,value,out=expected(d)
    s,offset,spent,size,v,w=struct.unpack_from("<4IQI",raw)
    need(len(raw)==288 and w==(0 if status==12 else W) and not any(raw[28:32]),"wire shape")
    need(spent<=min(W,budget),"charge")
    if s==32:
        need(budget<W and budget==spent and status!=12,"unexpected budget trap")
        status,value,out=32,0,b""
    need((s,v,size)==(status,value,len(out)) and raw[32:]==out.ljust(256,b"\0"),
         (d.hex(),budget,raw[:112].hex(),status,value,out.hex()))
    if s==0:
        need(offset==NONE and spent>0,"completion")
    elif s==12:
        need(offset==10 and spent==0,"size diagnostic")
    else:
        need(16<=offset<len(IMAGE) and offset%8==0,"cell offset")
    return s,spent


def streams(check,full):
    rng=random.Random(62051)
    for j in range(8 if full else 2):
        n=2049 if full else 137
        def finite():
            t=rng.randrange(INF)
            return t|(rng.getrandbits(1)<<31)
        pairs=[(finite(),finite()) for _ in range(n)]
        if j%2==0:
            pairs.extend((x^SIGN,y) for x,y in pairs[:])
            pairs.insert(17,(1,1))
        target=state(math_dot(pairs),len(pairs))
        for width in [1,7,20,21]:
            rng.shuffle(pairs)
            st=ZERO
            for i in range(0,len(pairs),width):
                raw=check(frame(st,pairs[i:i+width]),CAP)
                need(raw[0]==0,"prefix")
                st=raw[32:112]
            need(st==target,"partition and permutation invariant")

def trial(work,full):
    need(digest(PROGRAM)==PIN and blocks.decode(IMAGE).bound==W,"program identity")
    need((PROGRAM.parent/"cancellation.bin").read_bytes()==frame(ZERO,extreme()[4][0]),
         "cancellation fixture")
    native=Engine(compact=True)
    independent=Independent(build(False))
    summary=Counter()
    steps=[]
    h=sha256()
    def check(d,b,strict=False):
        raw=native.run(IMAGE,d,b)
        need(raw==independent.run(IMAGE,d,b),"assembly / Rust disagreement")
        status,cost=require_wire(d,b,raw)
        if strict:
            need(raw==blocks.run(IMAGE,d,b).encode(),"specification disagreement")
        summary[status]+=1
        if not status:
            steps.append(cost)
        h.update(struct.pack("<II",len(d),b)+d+raw)
        return raw
    rows,wire=[],[]
    for d,b in anchors():
        raw=check(d,b,True)
        if len(d)<=256:
            rows.append((d,b))
            wire.append(raw)
    need(len(rows)<=64,"guest capacity")
    doc=package(IMAGE,pack(rows),"dot32",work)
    if work:
        need([decode(line) for line in doc["responses"]]==wire,"guest replies")
    print(len(rows),"guest rows","live" if work else "relinked",flush=True)
    for i,d in enumerate(additional(full)):
        check(d,CAP,i%401==0)
    streams(check,full)
    info=dict(image=PIN,engine=doc["engine"],trace=h.hexdigest(),expanded=full,rows=len(rows),
              total=sum(summary.values()),counts=dict(sorted(summary.items())),min=min(steps),max=max(steps))
    print(json.dumps(info,indent=2))
    (OUT/("dot32-full.json" if full else "dot32-small.json")).write_text(
        json.dumps(info,indent=2)+"\n",encoding="utf8",newline="\n")
    return doc,wire


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    p.add_argument("--full",action="store_true")
    a=p.parse_args()
    trial(a.work,a.full)
