"""Compare unsigned sequence summaries with exact endpoints and an explicit gap sum."""
from hashlib import sha256
from itertools import product
import json
import random
import struct
from direct import ROOT, Engine, blocks, MAX, NONE
from reference import Independent, build
from guest import need, OUT

DIR=ROOT/"examples/sequence"
A=(DIR/"accept.emp").read_bytes()
B=(DIR/"missing.emp").read_bytes()
PINS=["089dcd089c769dcc89be5cfb989848313d9c50df82d3fdc71678271059c29b69",
      "5fc6e8a51db4bfafd258a03886c328a80be48c2ca08b503513804560f78b78ee"]
ALL=(1<<32)-1
ZERO=bytes(32)


def state(first,last,lost,count):
    return struct.pack("<QQQ4xI",first,last,lost,count)


def raw(seq):
    return struct.pack("<"+"Q"*len(seq),*seq)


def frame(s,seq):
    return (s+raw([len(seq),*seq])).ljust(256,b"\0")


def expected(s,seq):
    first,last,lost,reserved,n=struct.unpack("<QQQII",s)
    if reserved or (not n and s!=ZERO) or (n==1 and first!=last):
        return None
    if n and last-first!=lost+n-1:
        return None
    if n+len(seq)>ALL:
        return None
    for x in seq:
        if n:
            if x<=last:
                return None
            lost+=x-last-1
        else:
            first=x
        last=x
        n+=1
    return state(first,last,lost,n)


def pairs(full):
    vals=[0,1,2,1<<31,1<<32,(1<<63)-1,1<<63,MAX-1,MAX]
    for k in range(4):
        for xs in product(vals,repeat=k):
            yield ZERO,list(xs)
    for n in [1,2,3,27,1<<31,ALL-26,ALL-1,ALL]:
        for a in [0,1,(1<<63)-1,MAX-n+1]:
            for z in [a+n-1,MAX]:
                if z<a+n-1 or (n==1 and z!=a):
                    continue
                s=state(a,z,z-a-(n-1),n)
                for xs in [[],[0],[z],[MAX],list(range(z+1,min(z+28,MAX+1)))]:
                    yield s,xs
    for s in (ZERO,state(MAX,MAX,0,1),state(0,MAX,MAX-1,2),state(0,ALL-1,0,ALL)):
        for bit in range(256):
            yield (int.from_bytes(s,"little")^(1<<bit)).to_bytes(32,"little"),[MAX]
    rng=random.Random(23666)
    for j in range(30000 if full else 400):
        n=rng.randrange(2,ALL+1)
        a=rng.randrange(MAX-n+1)
        z=rng.randrange(a+n-1,MAX+1)
        s=state(a,z,z-a-n+1,n)
        seq=sorted(rng.randrange(z,MAX+1) for _ in range(j%28))
        if j%5==0:
            seq.reverse()
        if j%7==0 and seq:
            seq[0]=z
        yield s,seq


def history_test(evaluators):
    # Keep the two histories separate until after both updates. They have
    # opposite gap locations but lead to exactly the same visible state.
    z=MAX-27
    suffix=list(range(z+1,MAX+1))
    for evaluator in evaluators:
        def advance(s,xs):
            w=evaluator.run(A,frame(s,xs),460)
            need(w[0]==0 and w[12:16]==(32).to_bytes(4,"little"),"history update")
            return w[32:64]
        for j in [1,z-1]:
            s=advance(ZERO,[0,j,z])
            need(s==state(0,z,z-2,3),"interior indistinguishability")
            final=advance(s,suffix)
            need(final==state(0,MAX,MAX-29,30),"full suffix")
            need(advance(advance(ZERO,[0,j,z]+suffix[:24]),suffix[24:])==final,
                 "different partition")
            w=evaluator.run(B,final,31)
            need(w[0]==0 and int.from_bytes(w[16:24],"little")==MAX-29,"final gap")
            need(evaluator.run(A,frame(final,[0]),460)[0]==37,"wrapped identifier")


def run(full):
    need([sha256(img).hexdigest() for img in (A,B)]==PINS,"image identity")
    need([blocks.decode(img).bound for img in (A,B)]==[460,31],"bounds")
    need((DIR/"limits.bin").read_bytes()==raw([0,MAX]),"fixture")
    native=Engine(compact=True)
    rust=Independent(build(False))
    history_test((native,rust))
    total=fail=0
    h=sha256()
    def test(img,d,want,credit=1<<20):
        nonlocal total,fail
        w=native.run(img,d,credit)
        need(w==rust.run(img,d,credit),"implementation mismatch")
        if total%201==0 or credit<460:
            need(w==blocks.run(img,d,credit).encode(),"model mismatch")
        total+=1
        h.update(bytes([int(img==A)])+struct.pack("<I",credit)+d+w)
        code,pc,cost,n,v,bound=struct.unpack_from("<4IQI",w)
        need(0<cost<=min(bound,credit) and not any(w[28:32]),"charge")
        if want is None or credit<460:
            need(code==(37 if want is None else 32) and n==v==0 and not any(w[32:])
                 and pc>=16 and pc<len(img) and pc%8==0,"rejection")
            fail+=1
        else:
            need(code==0 and pc==NONE and (v,w[32:32+n])==want and not any(w[32+n:]),
                 (d.hex(),want,w[:64].hex()))
        return cost
    for s,xs in pairs(full):
        q=expected(s,xs)
        d=frame(s,xs)
        want=None if q is None else (int.from_bytes(q[28:],"little"),q)
        c=test(A,d,want)
        if q is not None and total%29==0:
            test(A,d,want,c-1)
        end=s if q is None else q
        final=expected(end,[])
        test(B,end,None if final is None else (int.from_bytes(end[16:24],"little"),b""))
    for count in [28,29,ALL,1<<32,MAX]:
        test(A,ZERO+raw([count])+bytes(216),None)
    for k in range(27):
        data=frame(ZERO,range(k))
        for p in range(40+8*k,256):
            test(A,data[:p]+b"\x01"+data[p+1:],None)
    report=dict(full=full,images=PINS,requests=total,rejections=fail,digest=h.hexdigest())
    (OUT/("sequence-full.json" if full else "sequence-small.json")).write_bytes(
        (json.dumps(report,indent=2)+"\n").encode())
    print(report)


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--full",action="store_true")
    run(p.parse_args().full)
