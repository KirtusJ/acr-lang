"""Verify paired timing records. Use --csv to emit the placement summary."""
from collections import defaultdict
from hashlib import sha256
from statistics import median, quantiles
import argparse
import json
import random

from report2 import HERE, need

ROOT=HERE/"evidence/dispatch"
CODES=("base","tree","early")
PADS=(0,16,32,48)
DEBITS={"return":16,"reject":0,"const":16384,"mixed":16384,"gcd":7100,"sort":18402,"exhaust":8040,
        "schedule":1087,"parser":42013,"crc":204416,"dot":164498,"borrow":181112}


def table(d):
    need(d["seed"]==804721 and d["rounds"]==5 and list(d["results"])==list(DEBITS))
    need(d["native"]==1913 and d["bounded"]==dict.fromkeys(CODES,708))
    need([d["engines"][c]["bytes"] for c in CODES]==[2325,2426,2422])
    need(d["engines"]["base"]["sha256"]==sha256((HERE/"evidence/b3/compact.bin").read_bytes()).hexdigest())
    rng=random.Random(d["seed"])
    yield ("name","path","pairs","p25","median","p75","best_placement","worst_placement","faster_placements")
    for name,subtotal in DEBITS.items():
        group=d["results"][name]
        need(group["steps"]==subtotal and group["passes"]==max(1,min(96,50000//max(1,subtotal))))
        values=defaultdict(list)
        groups=defaultdict(lambda:defaultdict(list))
        j=0
        for _ in range(d["rounds"]):
            schedule=[(c,s,p,o) for c in CODES for s in (0,1) for p in PADS for o in PADS]
            rng.shuffle(schedule)
            for task in schedule:
                c,s,p,o,k,x,y=group["samples"][j]
                j+=1
                need((c,s,p,o)==task and k==rng.randrange(2))
                need(type(x) is type(y) is int and x>0 and y>0)
                values[c].append(y/x)
                groups[c][s,p,o].append(y/x)
        need(len(group["samples"])==j)
        for c in CODES:
            by_place=[median(a) for a in groups[c].values()]
            q=quantiles(values[c],n=4,method="inclusive")
            need(len(by_place)==32 and len(values[c])==160)
            yield (name,c,160,*("%.5f"%z for z in (*q,min(by_place),max(by_place))),
                   sum(z<1 for z in by_place))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--csv",action="store_true")
    args=parser.parse_args()
    files=sorted(ROOT.glob("*.json"))
    manifest=b"".join(p.name.encode()+b"\0"+sha256(p.read_bytes()).digest() for p in files)
    need(sha256(manifest).hexdigest()=="77d787b9723d4da1203428fe41ff6db04ca9c061fe779f2d9342fd182205ec97")
    d=json.loads((ROOT/"dispatch_804721.json").read_bytes())
    m=json.loads((HERE/"evidence/b3/trial3.json").read_bytes())
    for c in CODES:
        g=json.loads((ROOT/("var_"+c+"_guest.json")).read_bytes())
        need(g["engine"]==d["engines"][c]["sha256"] and g["cases"]==709)
        need(g["network"] is False and g["application_exit"]==g["emulator_exit"]==0)
        need(g["suite"]=="4054cf925a1223a1c148e9e3e4c85c1812c4f26ec896aac09e97e844f03dffc1")
        need(all(g[k]==m[k] for k in ("qemu","pairs","kernel","firmware","iso_disk")))
    rows=list(table(d))
    output="".join(",".join(map(str,row))+"\n" for row in rows)
    if args.csv:
        print(output,end="")
        return
    need(output==(ROOT/"summary.csv").read_text(encoding="ascii"))
    print(sum(r[2] for r in rows[1:]),"pairs and",len(CODES),"guest records")
    for n in DEBITS:
        print(n,*[r[4] for r in rows if r[0]==n])


if __name__=="__main__":
    main()
