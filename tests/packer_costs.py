"""Distinguish result equality, changes in static cost and actual budget failures."""
from collections import Counter
from hashlib import sha256
import json
import random
from direct import Engine, blocks
from guest import OUT, need
from reference import Independent, build
from receipt6 import read
from packer_mutations import classify, packer


def main():
    base=packer.PACK
    original=read(OUT/"packer-mutations.json")
    need(original["image"]==sha256(base).hexdigest() and
         original["counts"]["survive"]==len(original["survivors"])==241,"first pass")
    native=Engine(compact=True)
    rust=Independent(build(False))
    battery=packer.sharp()+packer.fuzz(400)
    random.Random("emperor packer mutation order").shuffle(battery)
    cap=1<<20
    records=[native.run(base,q,cap) for q in battery]
    def steps(raw):
        return int.from_bytes(raw[8:12],"little")
    def replay(program,q,credit):
        raw=native.run(program,q,credit)
        need(raw==rust.run(program,q,credit)==blocks.run(program,q,credit).encode(),"wire")
        return raw
    counts=Counter()
    witnesses=[]
    for at,delta in original["survivors"]:
        other=base[:at]+bytes([(base[at]+delta)%256])+base[at+1:]
        bound=blocks.decode(other).bound
        kind="bound" if bound!=blocks.decode(base).bound else "same"
        for index,(q,a) in enumerate(zip(battery,records)):
            r=native.run(other,q,cap)
            need(classify(r)==classify(a),"survivor returned different data")
            if steps(r)!=steps(a):
                credit=min(steps(r),steps(a))
                pair=[replay(img,q,credit) for img in (base,other)]
                need(sorted(w[0] for w in pair)==[0,32],"no budget witness")
                witnesses.append([at,delta,index,steps(a),steps(r)])
                kind="steps"
                break
            need(r[:24]==a[:24] and r[28:]==a[28:],"other discrepancy")
        counts[kind]+=1
    need(sum(counts.values())==241,"secondary coverage")
    doc=dict(counts=dict(counts),fields=["offset","delta","case","steps","changed"],
             witnesses=witnesses)
    (OUT/"packer-costs.json").write_bytes((json.dumps(doc,indent=2)+"\n").encode())
    print(dict(counts),"examples",witnesses[:3])


if __name__=="__main__":
    main()
