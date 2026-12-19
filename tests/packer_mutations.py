"""Exercise every byte of every packer instruction on two independent evaluators."""
from collections import Counter
from hashlib import sha256
import json
import random
import struct
import sys

from direct import ROOT, Engine, blocks
from reference import Independent, OUT, build
from guest import need

sys.path.insert(0,str(ROOT/"library/packer"))
import check as packer


def classify(raw):
    status,_,_,size,scalar=struct.unpack_from("<4IQ",raw)
    return status,scalar,raw[32:32+size]


def main():
    native=Engine(compact=True)
    rust=Independent(build(False))
    program=packer.PACK
    need(len(program)==4368 and sha256(program).hexdigest()==
         "789d5c9271a04e18c266aa005f49355f70dd12b719da0c6701f62480500032c2","packer")
    battery=packer.sharp()+packer.fuzz(400)
    random.Random("emperor packer mutation order").shuffle(battery)
    need(len(battery)==3673,"coverage")
    wanted=[(0,*packer.reference(r)) for r in battery]
    credit=1<<20
    checked=0
    h=sha256()
    for req in battery:
        h.update(req)

    def test(img,req,model=False):
        nonlocal checked
        raw=native.run(img,req,credit)
        need(raw==rust.run(img,req,credit),("disagreement",checked))
        if model:
            need(raw==blocks.run(img,req,credit).encode(),("model",checked))
        h.update(raw)
        checked+=1
        return raw

    for i,(req,want) in enumerate(zip(battery,wanted)):
        need(classify(test(program,req,i%71==0))==want,("control",i))

    counts=Counter()
    survivors=[]
    for at in range(16,len(program)):
        for delta in (1,-1):
            img=program[:at]+bytes([(program[at]+delta)%256])+program[at+1:]
            h.update(img)
            err=blocks.decode(img)
            if isinstance(err,packer.model.Result):
                raw=test(img,battery[0])
                need(raw==err.encode() and raw[0]!=0,("validation",at,delta))
                counts["validation"]+=1
                continue
            for i,(req,want) in enumerate(zip(battery,wanted)):
                raw=test(img,req)
                if classify(raw)!=want:
                    counts["behavior"]+=1
                    break
            else:
                counts["survive"]+=1
                survivors.append([at,delta])
        if (at-15)%512==0:
            print("cells",(at-15)//8,counts,checked,flush=True)
    need(sum(counts.values())==8704,"mutations")
    doc=dict(image=sha256(program).hexdigest(),requests=len(battery),counts=dict(counts),
             cases=checked,trace=h.hexdigest(),survivors=survivors)
    (OUT/"packer-mutations.json").write_bytes((json.dumps(doc,indent=2)+"\n").encode())
    print(counts,checked,h.hexdigest())


if __name__=="__main__":
    main()
