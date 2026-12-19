"""Test the three scheduler images and optionally compare a pinned external fixture."""
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
import argparse
import json
import struct
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from guest import need,OUT
from native import Engine
from stream import package,pack,decode
import blocks

REV="04ec04e3a717533f8a9fe9d44199b0f8c6592f48"
PINS=["57b1016e70697ddccebe8bfa69a8099448de4d1d301a5ff27e5c0524edb649a8",
      "41deb78c258401fcc52addf89f07a1f19aa48311426102599af739c8d365de2d",
      "a88ca4bf6913bd03a63429f2988b0362cd6d56a9b1d8bccc0cef5fade99b5fa5",
      "41deb78c258401fcc52addf89f07a1f19aa48311426102599af739c8d365de2d"]
NAMES=("policy","source","sink","beacon")
LIMITS=(3,2,4,2,8,4)
def images(folder=None):
    out=[]
    for name,h in zip(NAMES,PINS):
        if folder is None:
            # Optional benchmark records select these exact Git objects.
            data=subprocess.check_output(["git","-c","safe.directory="+ROOT.as_posix(),"cat-file",
                "blob",REV+":experiments/rook-02/"+name+".emp"],cwd=ROOT)
        else:
            data=(folder/(name+".emp")).read_bytes()
        need(sha256(data).hexdigest()==h,"program pin")
        out.append(data)
    return out


def policy(d):
    i,full,t,pause,mask,failed,cmd=d
    if cmd==ord("r"):
        mask=0
    if failed:
        mask |= 1<<(failed-1)
    pause ^= int(cmd==ord("p"))
    if cmd==ord("h"):
        return 4,bytes([i,full,t,pause,mask])
    if pause:
        return 3,bytes([i,full,t,1,mask])
    choices=[j for j in {full,2} if not (mask>>j)&1 and (j!=2 or t<2)]
    # Optimize a cyclic distance over the set, independent of a scanning loop.
    job=min(choices,key=lambda j:(j-i)%3,default=3)
    j=i if job==3 else (job+1)%3
    t=3 if job==2 else max(0,t-1)
    return job,bytes([j,full,t,0,mask])


def states():
    return product(*(range(n) for n in LIMITS))


def host(e,buf,exhaustive,w):
    times=Counter()
    selected={}
    commands=range(256) if exhaustive else (0,102,104,112,114,255)
    for s in states():
        for c in commands:
            d=bytes([*s,c])
            job,want=policy(d)
            r=e.run(buf,d,139)
            count=int.from_bytes(r[8:12],"little")
            header=struct.pack("<4I Q I 4x",0,0xffffffff,count,5,job,w)
            need(0<count<=w and header+want+bytes(251)==r,"policy "+d.hex())
            times[count]+=1
            selected.setdefault((job,count),d)
    return times,selected


def tasks(e,programs):
    for name,p in zip(NAMES[1:],programs[1:]):
        steps=8 if name=="sink" else 9
        for a,b in product(range(256),repeat=2):
            data=bytes([a,b])
            v=a^b if name=="sink" else (a+1)%256
            want=struct.pack("<4I Q I 4x B 255x",0,0xffffffff,steps,1,v,steps,v)
            need(e.run(p,data,9)==want,"job")
            need(e.run(p,data,steps-1)==struct.pack("<4I Q I 260x",32,8+8*steps,steps-1,0,0,steps),"short")
    print("task calls",3*2*65536)


def sample(e,p,sel,work,variant,w):
    # Include every reachable (job, charged cost) pair, then adversarial budgets.
    cases=[(d,139) for _,d in sorted(sel.items())]
    k=max(sel,key=lambda k:k[1])
    cases.extend((sel[k],fuel) for fuel in (0,k[1]-1,k[1],w-1))
    cases.extend((bytes([0]*i+[n]+[0]*(6-i)),139) for i,n in enumerate(LIMITS))
    for j in range(1,4):
        cases.append((bytes([0,0,0,0,7,j,114]),139))
    cases=list(dict.fromkeys(cases))
    for i in range(0,len(cases),64):
        batch(e,p,cases[i:i+64],work,i,variant)


def batch(e,p,cases,work,i,variant):
    want=[e.run(p,d,f) for d,f in cases]
    need(all(blocks.run(p,d,f).encode()==w for (d,f),w in zip(cases,want)),"model")
    res=package(p,pack(cases),"rook"+variant+str(i),work)
    saved=json.loads((ROOT/"evidence/rook"/f"run_rook{variant}{i}.json").read_bytes())
    need(all(saved[k]==v for k,v in res.items() if k in ("count","engine","elf","image","stream")),
         "pinned executable")
    need(want==[decode(r) for r in saved["responses"]] and saved["application_exit"]==0,
         "recorded sample")
    if work:
        need(want==[decode(r) for r in res["responses"]],"PCP")
    print("sample",len(cases),res["elf"],"live" if work else "build")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--all",action="store_true")
    parser.add_argument("--work",type=Path)
    parser.add_argument("--rook",type=Path,help="optional directory of pinned comparison programs")
    args=parser.parse_args()
    programs=images(args.rook) if args.rook is not None else []
    e=Engine(compact=True)
    schedules=[("pool",115),("select",100),("shift",93)]
    if programs:
        schedules.insert(0,("pr",139))
    for variant,w in schedules:
        p=programs[0] if variant=="pr" else (ROOT/"examples"/"schedule"/(variant+".emp")).read_bytes()
        print(variant,"cells",(len(p)-16)//8,"literal loads",p[16::8].count(1),flush=True)
        times,sel=host(e,p,args.all,w)
        print("tuples",sum(times.values()),"job/cost",len(sel),"fetched",min(times),max(times),
              "total",sum(k*v for k,v in times.items()),
              "example",sel[max(sel,key=lambda k:k[1])].hex(),flush=True)
        for i,limit in enumerate(LIMITS):
            for n in range(limit,256):
                data=bytes(i)+bytes([n])+bytes(6-i)
                wire=e.run(p,data,139)
                need(wire[0]==37 and not any(wire[32:]) and
                     wire==blocks.run(p,data,139).encode(),"invalid field")
        sample(e,p,sel,args.work,variant,w)
    if args.all and programs:
        tasks(e,programs)
