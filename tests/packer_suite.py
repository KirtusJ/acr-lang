"""Run both existing model suites with a differential check of the two producers."""
from collections import Counter
from hashlib import sha256
import json
import struct
import sys

from reserve_packer import GUARD, PIN, eligible
from packer import D, CAP, packer
from direct import Engine, blocks
from guest import OUT, need
from reference import Independent, build
import hazards


def main():
    need(len(sys.argv)==1,"run without options")
    need(sha256(GUARD).hexdigest()==PIN and hazards.PACK==packer.PACK,"images")
    asm=Engine(compact=True)
    rust=Independent(build(False))
    counts=Counter()
    trace=sha256()

    def compare(img,d,b):
        a=asm.run(img,d,b)
        need(a==rust.run(img,d,b),"native and reference")
        trace.update(struct.pack("<II",len(d),b)+d+a)
        return a

    class Checked:
        def __getattr__(self,name):
            return getattr(blocks,name)

        def run(self,buf,data=b"",budget=CAP):
            result=blocks.run(buf,data,budget)
            if buf==packer.PACK:
                d=bytes(data)
                a=compare(buf,d,budget)
                need(a==result.encode(),"producer disagrees with model")
                if len(d)!=256 or budget!=CAP:
                    counts["other"]+=1
                else:
                    g=compare(GUARD,d,CAP)
                    if eligible(d):
                        need(g[0]==a[0]==0 and g[12:24]==a[12:24] and g[28:]==a[28:] and
                             int.from_bytes(g[8:12],"little")==result.spent+398,"guard pass")
                        counts["pass"]+=1
                    else:
                        need(g[0]==37 and not any(g[12:24]+g[28:]),"guard trap")
                        counts["trap"]+=1
            return result

    # Observe calls without changing the model or its returned objects.
    for suite in (packer,hazards):
        need(suite.blocks is blocks,"module")
        argv=sys.argv
        suite.blocks=Checked()
        try:
            sys.argv=[suite.__file__]+(["--full"] if suite is hazards else [])
            need(suite.main()==0,suite.__name__)
        finally:
            suite.blocks=blocks
            sys.argv=argv

    # Read the supplied rows separately, including the short-credit cases.
    rows=json.loads((D/"vectors.json").read_bytes())["pack.emp"]
    need(len(rows)==63 and min(counts["pass"],counts["trap"],counts["other"])>0,"counts")
    for q in rows:
        d=bytes.fromhex(q["input"])
        r=blocks.run(packer.PACK,d,q["budget"])
        need(r.encode()==compare(packer.PACK,d,q["budget"]) and
             packer.shape(r)==q["result"],"vector")
    doc=dict(plain=sha256(packer.PACK).hexdigest(),reserved=PIN,counts=dict(counts),
             vectors=len(rows),trace=trace.hexdigest())
    (OUT/"packer-suite.json").write_bytes((json.dumps(doc,indent=2)+"\n").encode())
    print(doc)


if __name__=="__main__":
    main()
