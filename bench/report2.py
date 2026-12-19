"""Audit the recorded experiment and report paired elapsed-time ratios."""
from collections import defaultdict
from pathlib import Path
from statistics import median, quantiles
import argparse
import json
import random

HERE = Path(__file__).resolve().parents[1]
DATA = HERE/"evidence"/"variants"
NAMES = ("base","defer","memory","tree","combined","split","bounded","tail","short")
STEPS = {"p0_64","p1_1024","gcd64","sort16","ordered","early_reject","late_reject","bad_magic",
         "return","const","memory","skipped","loop","shift","rook","grid"}


def need(x):
    if not x:
        raise ValueError("inconsistent experiment")


def table(doc):
    t = doc["timing"]
    need(doc["proposals"] is True and set(t["cases"])==STEPS and t["rounds"]==7)
    need(doc["tests"]["native"]==1914)
    tests = doc["tests"]["bounded"]
    need(all(tests[k]==709 for k in NAMES))
    need("uninitialized private read" in tests["tailbug"] and "scratch zeroed" in tests["costbug"])
    labs = NAMES+("same","offset")
    rng = random.Random(t["seed"])
    yield ("workload","variant","pairs","p25","median","p75","placement_low","placement_high")
    for name,entry in t["cases"].items():
        n = 0
        values = defaultdict(list)
        places = defaultdict(lambda:defaultdict(list))
        for _ in range(7):
            plan = [(lab,p,s,j) for lab in labs for p in (0,16,32,48)
                    for s in (0,16,32,48,4080) for j in (0,1)]
            rng.shuffle(plan)
            for key in plan:
                v,p,s,j,first,x,y = entry["pairs"][n]
                n+=1
                need((v,p,s,j)==key and first==rng.getrandbits(1))
                need(type(x) is type(y) is int and 0<x and 0<y)
                values[v].append(y/x)
                places[v][p,s,j].append(y/x)
        need(n==len(entry["pairs"]))
        for v in labs:
            a = values[v]
            spread = [median(z) for z in places[v].values()]
            need(len(spread)==40 and len(a)==280)
            yield (name,v,len(a),*("%.5f"%f for f in
                  [*quantiles(a,n=4,method="inclusive"),min(spread),max(spread)]))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--csv",action="store_true")
    args=parser.parse_args()
    doc=json.loads((DATA/"variants-60491.json").read_bytes())
    machine=json.loads((HERE/"evidence/b3/trial3.json").read_bytes())
    for n in NAMES:
        guest=json.loads((DATA/("var_"+n+"_guest.json")).read_bytes())
        need(guest["engine"]==doc["blobs"][n][1] and guest["cases"]==710)
        need(guest["network"] is False and guest["application_exit"]==guest["emulator_exit"]==0)
        need(guest["suite"]=="1ab278d310bb20fc25ae717efb3f6c0338d409e700891b8051ae0515070beffc")
        need(all(guest[k]==machine[k] for k in ["firmware","kernel","iso_disk","qemu","pairs"]))
    results=list(table(doc))
    if args.csv:
        for row in results:
            print(",".join(map(str,row)))
        return
    need((DATA/"summary.csv").read_text(encoding="ascii")==
         "".join(",".join(map(str,row))+"\n" for row in results))
    print("workload",*NAMES,"same offset")
    for n in doc["timing"]["cases"]:
        print(n,*[row[4] for row in results if row[0]==n])
    print(sum(row[2] for row in results[1:]),"pairs and",len(NAMES),"boot records")


if __name__=="__main__":
    main()
