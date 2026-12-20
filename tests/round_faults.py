"""Alter well-formed instructions, keeping the control structure and bound intact."""
import json
import struct
from hashlib import sha256

from round32 import (IMAGE, INF, MAX, OUT, PIN, ROOT, W, Engine, Independent, blocks,
                     build, dot32, math_dot, need, oracle, state, two_stage, units, U)


def alterations():
    mid=(units(MAX)+units(INF))//2
    # name, zero-based cell, byte in cell, old byte, new byte, challenge state
    yield "padding",9,2,8,0,bytes(74)+b"\1"+bytes(5)
    yield "zero count",59,2,9,0,state(1,0)
    yield "upper equality",27,1,1,0,state(U,1)
    yield "lower equality",22,3,1,0,state(-U,1)
    yield "omit negation carry",32,2,5,0,state(-(1<<149),1)
    yield "top digit mask",46,3,15,0,state(1<<578,1<<25)
    yield "leading bit",88,3,1,2,state(3<<298,1)
    yield "minimum width",92,4,172,173,state(1<<149,1)
    yield "prefix update",50,3,8,0,state((1<<148)+1,1)
    yield "XOR prefix",50,0,22,23,state((1<<148)+(1<<32)+1,1)
    yield "in-window sticky",113,3,8,0,state((1<<148)+(1<<144),1)
    yield "halfway parity",118,2,8,0,state(3<<148,1)
    yield "increment",122,2,7,0,state(3<<148,1)
    yield "inexact halfway",125,3,7,0,state(1<<148,1)
    yield "overflow flags",135,4,3,1,state(mid,1)
    yield "negative zero",139,3,5,0,state(-1,1)


def main():
    asm=Engine(compact=True)
    rust=Independent(build(False))
    need(sha256(IMAGE).hexdigest()==PIN,"unexpected image")
    pairs,direct,via=list(two_stage())[-1]
    sample=(ROOT/"mathematics/midpoint.bin").read_bytes()
    need(sample==state(math_dot(pairs),2) and oracle(sample)==(0,5360320513)
         and direct!=via,"double rounding fixture")
    # Dropping a subnormal input here destroys a normal result.
    pairs=[(0x00400000,0x40000000)]
    need(sha256(dot32.IMAGE).hexdigest()==dot32.PIN,"dot product image")
    for evaluator in (asm,rust):
        wire=evaluator.run(dot32.IMAGE,dot32.frame(dot32.ZERO,pairs),dot32.W)
        need(wire[0]==0 and wire[32:112]==state(1<<172,1),"smallest normal")
        y=evaluator.run(IMAGE,wire[32:112],W)
        need(y[0]==0 and int.from_bytes(y[16:24],"little")==0x00800000,
             "subnormal input")
    report=[]
    for name,i,k,old,new,data in alterations():
        at=16+8*i+k
        need(IMAGE[at]==old and new!=old and 0<=k<8,name)
        other=IMAGE[:at]+bytes([new])+IMAGE[at+1:]
        need(blocks.decode(other).bound==W,name)
        def answer(image):
            wire=asm.run(image,data,W)
            need(wire==rust.run(image,data,W)==blocks.run(image,data,W).encode(),name)
            status,pc,cost,n,v,bound=struct.unpack_from("<4IQI",wire)
            need(status in (0,37) and 0<cost<=W and bound==W and not n
                 and not any(wire[28:]),(name,status))
            return status,v
        actual,changed=answer(IMAGE),answer(other)
        need(actual==oracle(data) and actual!=changed,(name,actual,changed))
        report.append(dict(test=name,offset=at,old=old,new=new,input=data.hex(),
                           expected=actual,observed=changed))
    need(len(report)==len({d["test"] for d in report})==16,"controls")
    doc=dict(image=PIN,bound=W,columns=["status","scalar"],cases=report)
    (OUT/"round-faults.json").write_bytes((json.dumps(doc,indent=2)+"\n").encode())
    print(len(report),"well-formed variants distinguished")


if __name__=="__main__":
    main()
