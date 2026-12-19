"""Exercise the optional scratch-register convention, including malformed requests."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct
from direct import ROOT, Engine, blocks
from reference import Independent, build
from guest import OUT, digest, need
from stream import package, pack, decode
from packer import D, CAP, packer

GUARD=(D/"reserved.emp").read_bytes()
PIN="763120a25fe212aefc0cef710f003061930c4f64d35929118b6234c8d764fd87"


def eligible(req):
    return req[7] in range(15,240,16) and all(
        max(req[i+1:i+4])<15 for i in range(8,240,8))


def history(t):
    return packer.request(0,0,0,1,t,[(1,1,0,0,7),(0x90,2,0,0,5)])


def anchors():
    for name in sorted(packer.MAN["recipes"]):
        d=(D/"recipes"/(name+".req")).read_bytes()
        cost=blocks.run(GUARD,d).spent
        for b in [0,397,398,cost-1,cost]:
            yield d,b
    for i in range(16):
        yield history(i),CAP
    d=packer.request(1,0,0,0,15,[])
    for at in (9,10,11,233,234,235):
        for value in (14,15,16,255):
            yield d[:at]+bytes([value])+d[at+1:],CAP
    for req in (b"",d[:-1],bytes(256),bytes([255])*256):
        yield req,CAP


def run(work):
    need(sha256(GUARD).hexdigest()==PIN and GUARD[288:]==packer.PACK[16:],"prefix")
    need(blocks.decode(GUARD).bound==15784,"bound")
    asm=Engine(compact=True)
    rust=Independent(build(False))
    h=sha256()
    counts=Counter()
    def trial(data,credit=CAP,model=False):
        a=asm.run(GUARD,data,credit)
        need(a==rust.run(GUARD,data,credit),"Rust disagreement")
        if model:
            need(a==blocks.run(GUARD,data,credit).encode(),"model disagreement")
        counts[a[0]]+=1
        h.update(struct.pack("<II",len(data),credit)+data+a)
        if credit==CAP and len(data)==256:
            if eligible(data):
                plain=asm.run(packer.PACK,data,credit)
                need(plain[0]==a[0]==0 and plain[12:24]==a[12:24] and plain[28:]==a[28:] and
                     int.from_bytes(plain[8:12],"little")+398==int.from_bytes(a[8:12],"little"),
                     "accepted body")
            else:
                need(a[0]==37 and not any(a[12:24]+a[28:]),"guard")
        return a
    rows=list(anchors())
    results=[trial(d,b,True) for d,b in rows]
    d=packer.request(1,0,0,0,15,[])
    for j in [7]+[i+k for i in range(8,240,8) for k in (1,2,3)]:
        for value in range(256):
            trial(d[:j]+bytes([value])+d[j+1:])
    for data in packer.sharp()+packer.fuzz(400):
        trial(data)
    for t,want in [(1,5),(15,7)]:
        # Both images succeed in the general producer. Inspect their return
        # values under the engine, including the overwritten register.
        raw=asm.run(packer.PACK,history(t),CAP)
        n=int.from_bytes(raw[16:24],"little")
        need(raw[0]==0 and 24<=n<=256,"producer")
        target=raw[32:32+n]
        reply=asm.run(target,b"",CAP)
        need(reply==rust.run(target,b"",CAP) and reply[0]==0 and
             int.from_bytes(reply[16:24],"little")==want,"temporary effect")
    need(len(rows)==64 and sum(counts.values())==26265,"coverage")
    meta=package(GUARD,pack(rows),"reserved",work)
    if work:
        need([decode(s) for s in meta["responses"]]==results,"guest comparison")
    report=dict(image=PIN,engine=meta["engine"],trace=h.hexdigest(),total=sum(counts.values()),
                counts=dict(sorted(counts.items())),header_and_operand_trials=22528)
    (OUT/"reserve-tests.json").write_bytes((json.dumps(report,indent=2)+"\n").encode())
    print(report, "guest cases",len(meta.get("responses",[])))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    run(p.parse_args().work)
