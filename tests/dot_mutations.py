"""Single-bit sensitivity test. Only validated Emperor data reach the two evaluators."""
from collections import Counter
import json
import struct
from dot32 import (blocks, Engine, Independent, build, W, IMAGE, OUT, PIN, anchors, frame, ZERO,
                   expected, MAX, ALL, U, state, SIGN, sha256, need)


def challenge():
    need(sha256(IMAGE).hexdigest()==PIN,"image")
    examples=[d for d,b in anchors() if b>=W and len(d)==256]
    # Permutations of digits, single-limb borrows and arbitrary prior states.
    for i in range(37):
        j=16*i
        for s in (-1,1):
            n=(s<<j) if j<585 else 0
            examples.append(frame(state(n,ALL-20),[(1^(SIGN if s>0 else 0),1)]))
    for e in [0,1,2,15,16,17,89,122,127,128,136,160,193,254]:
        examples.append(frame(ZERO,[(e<<23|7,MAX),(e<<23|SIGN,MAX)]))
    # Reject a zero-count prior whose first two nonzero words cancel
    # under XOR, an oversized request before its loop, and an impossible
    # negative prior with valid sign extension. Test a count overflow
    # from a negative prior. Two negative finite factors give a positive term.
    examples.extend([
        frame(state(1+(1<<64),0),[]),
        ZERO+struct.pack("<Q168x",22),
        frame(state(-3*U,2),[]),
        frame(state(-1,ALL),[(1,1),(1,1)]),
        frame(ZERO,[(SIGN|1,SIGN|1)])
    ])
    driver=Engine(compact=True)
    rust=Independent(build(False))
    vectors=list(dict.fromkeys(examples))
    baseline=[driver.run(IMAGE,d,W) for d in vectors]
    for d,y in zip(vectors,baseline):
        status,value,out=expected(d)
        need(y==rust.run(IMAGE,d,W) and y[0]==status and int.from_bytes(y[16:24],"little")==value
             and y[32:]==out.ljust(256,b"\0"),"baseline")
    counts=Counter()
    survivors=[]
    tested=0
    for k in range(len(IMAGE)*8):
        arr=bytearray(IMAGE)
        arr[k//8]^=1<<(k%8)
        candidate=bytes(arr)
        plan=blocks.decode(candidate)
        if isinstance(plan,blocks.Result):
            counts["rejected"]+=1
            need(driver.run(candidate,bytes(256),0)==rust.run(candidate,bytes(256),0)==plan.encode(),
                 ("admission",k))
            continue
        different=False
        for d,ref in zip(vectors,baseline):
            wire=driver.run(candidate,d,W)
            tested+=1
            need(wire==rust.run(candidate,d,W),("execution",k))
            if wire[:4]!=ref[:4] or wire[12:24]!=ref[12:24] or wire[32:]!=ref[32:]:
                counts["semantics_or_trap"]+=1
                break
            different|=wire!=ref
        else:
            if different:
                counts["only_accounting_or_offset"]+=1
            else:
                counts["survivors"]+=1
                survivors.append(k)
    need(sum(counts.values())==8*len(IMAGE),"mutation census")
    doc=dict(image=PIN,total=sum(counts.values()),cases=len(vectors),mutant_calls=tested,
             counts=dict(sorted(counts.items())),same_on_battery=survivors)
    (OUT/"dot-mutations.json").write_text(json.dumps(doc,indent=2)+"\n",encoding="utf8",newline="\n")
    print("mutations",counts,"surviving bit positions",survivors[:20])


if __name__=="__main__":
    challenge()
