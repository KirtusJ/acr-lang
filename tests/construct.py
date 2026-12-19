"""Run a maker, exact-template checker and checked-add product. No native generation."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import argparse
import json
import random
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from guest import need, link, boot, OUT, digest
from native import Engine
from model import Result
import blocks

D = ROOT/"examples"/"construct"
MAKER = (D/"adder.emp").read_bytes()
CHECK = (D/"accept.emp").read_bytes()
need(sha256(MAKER).hexdigest()=="8488315df3d4dd6ca3ea5651b4b5a83af9c7495aedad96d78b112f91bc309070","maker")
need(sha256(CHECK).hexdigest()=="822dfee13565a84aba4ae3fa69ed8cd4cf5d7d78513bfa96b45eb365eb01e00a","checker")
MAX = (1<<64)-1
NONE = 0xffffffff
CAP = 1<<20


def word(k):
    return k.to_bytes(8,"little")


def gold(k):
    v = word(k)
    return (bytes.fromhex("a743521a 01000000 05000800 00000000 05010000 00000000 01020000")
            + v[:4] + bytes.fromhex("03020200") + v[4:]
            + bytes.fromhex("10010102 00000000 00010000 00000000"))


def want(f,n,v,payload=b"",bound=0):
    if f>CAP:
        return Result(13,NONE)
    if f<n:
        return Result(32,16+8*f,f,bound=bound)
    return Result(0,NONE,n,v,payload,bound)


def plus(k,x,f):
    if k+x>MAX and 4<=f<=CAP:
        return Result(33,40,4)
    return want(f,5,k+x)


def rows():
    for k in (0,1,(1<<32)-1,1<<32,0x123456780badcafe,1<<63,MAX):
        for x in (0,MAX-k,min(MAX,MAX-k+1)):
            yield k,x,31,45,5,0,0
    for m,c,p in [(0,45,5),(30,45,5),(CAP+1,45,5),(31,44,5),(31,CAP+1,5),
                  (31,45,0),(31,45,4),(31,45,CAP+1),(CAP,CAP,CAP)]:
        yield 5,7,m,c,p,0,0
    for off in (0,4,8,10,16,17,24,28,31,32,36,39,40,48,55):
        yield 7,12,31,45,5,off,1
    # After refusals, distinguish a fresh response from stale output.
    yield 13,144,31,45,5,0,0


def host(e,row):
    k,x,m,c,p,i,mask = row
    trace = []
    def observe(tag,buf,data,fuel,expect):
        wire = e.run(buf,data,fuel)
        need(wire==expect.encode()==blocks.run(buf,data,fuel).encode(),tag)
        trace.append("EMP6 "+tag+" "+wire.hex())
        return wire
    made = observe("M",MAKER,word(k),m,want(m,31,56,gold(k),31))
    if made[:4]!=bytes(4):
        return trace
    candidate = bytearray(made[32:88])
    candidate[i] ^= mask
    snapshot = bytes(candidate)
    verdict = observe("C",CHECK,snapshot+word(k),c,want(c,45,int(snapshot==gold(k))))
    if verdict[:4]==bytes(4) and verdict[16:24]==word(1):
        observe("P",snapshot,word(x),p,plus(k,x,p))
    return trace


def run(e,work=None):
    batch = list(rows())
    record = b"".join(struct.pack("<QQIIIBB2x",*r) for r in batch)
    (OUT/"construct.rows").write_bytes(record)
    flat = OUT/"compact.bin"
    elf = link("construct","pcpos/construct.s",flat)
    need(all(elf.read_bytes().count(v)==1 for v in (MAKER,CHECK,record)),"installed inputs")
    trace = [s for row in batch for s in host(e,row)]
    counts = dict(Counter(s[5] for s in trace))
    result = dict(elf=digest(elf),engine=digest(flat),maker=digest(D/"adder.emp"),
                  checker=digest(D/"accept.emp"),rows=sha256(record).hexdigest(),
                  cases=len(batch),calls=counts)
    if work:
        record = boot(work.resolve(),elf,label="EMP6 ",capture=len(trace))
        need(record["responses"]==trace,"guest")
        result.update(record)
        (OUT/"construct-live.json").write_bytes((json.dumps(result,indent=2)+"\n").encode())
    print("row tests",len(batch),counts,result["elf"],"live" if work else "build",flush=True)
    return result,trace


def challenges(e):
    # All unordered pairs, including changes to the supplied constant.
    k=0x8040201008040201
    baseline=gold(k)+word(k)
    yes=Result(0,NONE,45,1).encode()
    no=Result(0,NONE,45,0).encode()
    expected={(28*8+i,56*8+i) for i in range(32)}
    expected.update((36*8+i,60*8+i) for i in range(32))
    passes=set()
    total=0
    for n in (1,2):
        for changes in combinations(range(512),n):
            data=bytearray(baseline)
            for i in changes:
                data[i//8] ^= 1<<(i%8)
            ans=e.run(CHECK,bytes(data),45)
            need(ans==(yes if changes in expected else no),"parameter pairing")
            if ans==yes:
                passes.add(changes)
            total+=1
    need(passes==expected and total==131328,"mutation set")

    # A valid alternative program can even be extensionally equal. Change
    # LOAD's zero index register from r0 to a different initial zero.
    alt=bytearray(gold(k))
    alt[18]=3
    for x in (0,MAX-k,MAX-k+1):
        need(e.run(bytes(alt),word(x))==plus(k,x,5).encode(),"alternative")
    need(e.run(CHECK,bytes(alt)+word(k))==no,"template distinct")

    # Intervene on the checker. Make its final OR ignore the low immediate.
    weak=bytearray(CHECK)
    off=16+8*40+3
    need(weak[off]==3,"checker layout")
    weak[off]=1
    bad=gold(k^1)
    need(e.run(bad,word(0))==plus(k^1,0,5).encode(),"wrong but executable")
    need(e.run(CHECK,bad+word(k))==no,"good checker")
    need(e.run(bytes(weak),bad+word(k))==yes,"weak checker")
    # Illustrate why a verified snapshot must be the one subsequently used.
    source=bytearray(gold(k))
    snapshot=bytes(source)
    need(e.run(CHECK,snapshot+word(k))==yes,"original")
    source[28]^=1
    need(e.run(snapshot,word(0))!=e.run(bytes(source),word(0)),"substitution")
    for sample in (baseline[:-1],baseline+b"\0"):
        need(e.run(CHECK,sample)==Result(12,10).encode(),"envelope")
    for sample in (snapshot[:-1],snapshot+b"\0"):
        need(e.run(sample,word(0))[0]!=0,"invalid product")
    # Distinct constants exercise every byte, both sides of the carry, and
    # both the arithmetic trap and the final-return budget boundary.
    rng=random.Random(20261219)
    values=list(dict.fromkeys([0,1,MAX]+[1<<i for i in range(64)]+
        [MAX^(1<<i) for i in range(64)]+[rng.getrandbits(64) for _ in range(2048)]))
    for v in values:
        wire=e.run(MAKER,word(v),31)
        need(wire==want(31,31,56,gold(v),31).encode(),"producer")
        snap=wire[32:88]
        need(e.run(CHECK,snap+word(v),45)==yes,"checker")
        for x in (MAX-v,min(MAX,MAX-v+1),rng.getrandbits(64)):
            for f in (3,4,5):
                need(e.run(snap,word(x),f)==plus(v,x,f).encode(),"checked sum")
    print("changes",total,"paired",len(passes),"constants",len(values),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    p.add_argument("--all",action="store_true")
    args=p.parse_args()
    e=Engine(compact=True)
    run(e,args.work)
    if args.all:
        challenges(e)
