"""Test a single binary32 rounding from fixed-point state by independent neighbor search."""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import struct

from dot32 import (ALL, CAP, INF, MAX, NONE, ONE, OUT, ROOT, SIGN, U, ZERO, Engine,
                   Independent, binary32, blocks, build, decode, digest, frame, math_dot,
                   need, pack, package, state)
import dot32

PROGRAM=ROOT/"mathematics/round32.emp"
IMAGE=PROGRAM.read_bytes()
PIN="92a0bf2311cadc2a8a31e758557552b23fb7cf6efb335d1fda951a358b2d3c38"
W=483
INEXACT=1<<32
OVERFLOW=1<<33


def units(encoded):
    # INF here names the next point on the unbounded-exponent grid.
    if encoded==INF:
        return 1<<426
    return int(math.ldexp(binary32(encoded),298))


def nearest(x):
    sign=SIGN if x<0 else 0
    x=abs(x)
    lo,hi=0,INF
    while hi-lo>1:
        m=(lo+hi)//2
        if units(m)<=x:
            lo=m
        else:
            hi=m
    if x>=units(INF):
        pick=INF
    else:
        pick=min((lo,hi),key=lambda v:(abs(units(v)-x),v%2))
    if pick==INF:
        return sign|INF|OVERFLOW|INEXACT
    return sign|pick|(INEXACT if units(pick)!=x else 0)


def oracle(data):
    if len(data)!=80:
        return 12,0
    s=int.from_bytes(data[:74],"little",signed=True)
    pad,n=struct.unpack_from("<HI",data,74)
    if pad or (not n and s) or (n and not -n*U<=s<n*U):
        return 37,0
    return 0,nearest(s)


def two_stage():
    # Pairs of raw binary32 encodings, followed by the expected one- and
    # two-rounding low words. The engine also has to report inexactness.
    almost=[(ONE,ONE),(0x33800000,ONE+1)]
    yield almost,ONE+1,ONE+1
    yield almost+[(0xa8000000,0x3f7e0000)],ONE+1,ONE
    yield [(ONE+1,ONE),(0x33800001,ONE-2)],ONE+1,ONE+2


def anchors():
    # Integer midpoint of the intervals at the top and at the subnormal boundary.
    top=(units(MAX)+units(INF))//2
    transition=(units(0x800000)+units(0x7fffff))//2
    for x in [0,1,(1<<148)-1,1<<148,(1<<148)+1,1<<149,3<<148,
              transition-1,transition,transition+1,units(0x800000),
              units(ONE),units(MAX),top-1,top,top+1,U-1,U]:
        yield state(x,1),W
        if x:
            yield state(-x,1),W
    for n in [0,1,ALL]:
        for y in [-n*U-1,-n*U,n*U-1,n*U]:
            yield state(y,n),W
    for pairs,direct,via in two_stage():
        x=math_dot(pairs)
        converted=struct.unpack("<I",struct.pack("<f",float(Fraction(x,1<<298))))[0]
        need(converted==via and nearest(x)==(INEXACT|direct),"control predictions")
        yield state(x,len(pairs)),W
    yield ZERO[:74]+b"\0\x01"+ZERO[76:],W
    yield bytes(79),W
    yield bytes(81),W
    for x in [0,-1,top]:
        d=state(x,1)
        steps=blocks.run(IMAGE,d).spent
        for b in (0,steps-1,steps):
            yield d,b


def more(full):
    rng=random.Random(107239)
    for exp in range(255):
        low=exp<<23
        for frac in [0,1,2,0x3fffff,0x400000,0x7ffffe,0x7fffff,rng.getrandbits(23)]:
            a=low+frac
            left,right=units(a),units(a+1)
            middle=(left+right)//2
            for x in [left,left+1,middle-1,middle,middle+1,right-1,right]:
                for signed in [x,-x]:
                    yield state(signed,1)
    for j in range(592):
        for x in [1<<j,-(1<<j)]:
            if x<(1<<591):
                yield state(x,0)
                yield state(x,ALL)
    for j in range(16):
        yield bytes(74)+struct.pack("<HI",1<<j,1)
    for d in (ZERO,state(-U,1),state(U-1,1),state(units(ONE)+(1<<274),2)):
        for pos in range(640):
            yield d[:pos//8]+bytes([d[pos//8]^(1<<(pos%8))])+d[pos//8+1:]
    for i in range(60000 if full else 1000):
        n=rng.randrange(1,ALL+1)
        if i%4==0:
            x=rng.choice([-n*U,n*U])+rng.randint(-1000,1000)
        elif i%4==1:
            x=rng.randrange(-n*U,n*U)
        else:
            x=rng.getrandbits(rng.randint(1,426))*rng.choice([-1,1])
        yield state(x,n)


def run(full,work):
    need(digest(PROGRAM)==PIN and blocks.decode(IMAGE).bound==W,"converter")
    need(digest(dot32.PROGRAM)==dot32.PIN,"producer")
    asm=Engine(compact=True)
    rust=Independent(build(False))
    summary=Counter()
    flags=Counter()
    steps=[]
    h=sha256()
    def check(data,b=CAP,model=False):
        wire=asm.run(IMAGE,data,b)
        need(wire==rust.run(IMAGE,data,b),"Rust")
        if model:
            need(wire==blocks.run(IMAGE,data,b).encode(),"executable specification")
        want=oracle(data)
        s,pc,cost,n,v,bound=struct.unpack_from("<4IQI",wire)
        need(len(wire)==288 and not n and not any(wire[28:]) and
             cost<=min(W,b) and bound==(0 if want[0]==12 else W),"wire")
        if s==32:
            need(model and cost==b and b<W and not v and 16<=pc<len(IMAGE) and
                 not pc%8,"budget trap")
        else:
            need((s,v)==want,(data.hex(),b,want,s,pc,v))
            if not s:
                need(pc==NONE and cost>0,"return")
                steps.append(cost)
                flags[v>>32]+=1
            elif s==12:
                need(pc==10 and cost==0,"frame length")
            else:
                need(s==37 and 16<=pc<len(IMAGE) and not pc%8 and IMAGE[pc]==0x23,"malformed state")
        summary[s]+=1
        h.update(struct.pack("<II",len(data),b)+data+wire)
        return wire

    rows=list(anchors())
    answers=[check(d,b,True) for d,b in rows]
    meta=package(IMAGE,pack(rows),"round32",work)
    if work:
        need([decode(s) for s in meta["responses"]]==answers,"PCP-OS")
    print(len(rows),"guest cases","matched" if work else "prepared",flush=True)
    for i,data in enumerate(more(full)):
        check(data,model=i%347==0)
    # Real producer output. The converter has no access to the pair sequence.
    rng=random.Random(802516)
    def operand():
        return rng.randrange(INF)|(rng.getrandbits(1)<<31)
    def trials():
        for pairs,_,_ in two_stage():
            yield pairs
        for pairs,_ in dot32.extreme():
            yield pairs
        for _ in range(4000 if full else 100):
            yield [(operand(),operand()) for _ in range(rng.randrange(22))]
    count=0
    for pairs in trials():
        d=frame(ZERO,pairs)
        out=asm.run(dot32.IMAGE,d,CAP)
        need(out==rust.run(dot32.IMAGE,d,CAP) and out[0]==0 and
             out[32:112]==state(math_dot(pairs),len(pairs)),"producer")
        check(out[32:112])
        count+=1
    need(set(flags)=={0,1,3} and set(summary)=={0,12,32,37},"coverage")
    report=dict(image=PIN,engine=meta["engine"],trace=h.hexdigest(),full=full,rows=len(rows),
                cases=sum(summary.values()),producer=count,counts=dict(sorted(summary.items())),
                flags=dict(sorted(flags.items())),min=min(steps),max=max(steps))
    raw=json.dumps(report,indent=2)+"\n"
    (OUT/("round32-full.json" if full else "round32-small.json")).write_bytes(raw.encode())
    print(raw)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--full",action="store_true")
    p.add_argument("--work",type=Path)
    args=p.parse_args()
    run(args.full,args.work)
