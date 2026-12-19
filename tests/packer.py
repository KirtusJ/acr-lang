"""Make and use programs without a source compiler. Python checks the results."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import isqrt
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile

from direct import ROOT, MAX, Engine, blocks
from guest import OUT, digest, link, boot, need
from receipt4 import unique
from reference import Independent, build

D=ROOT/"library/packer"
sys.path.insert(0,str(D))
import check as packer

TAG="EMP PACK "
CAP=1<<20


def row(name,x,y):
    if name=="sat_add64":
        return struct.pack("<QQ",x,y),min(x+y,MAX),b""
    data=struct.pack("<Q",x)
    if name=="isqrt64":
        return data,isqrt(x),b""
    if name=="ctz64":
        return data,64 if not x else (x&-x).bit_length()-1,b""
    need(name=="be64","unknown target")
    return data,0,struct.pack(">Q",x)


def meaning(wire):
    s,_,_,size,value,_=struct.unpack_from("<4IQI",wire)
    return s,value,wire[32:32+size]


def run(work,full):
    rng=random.Random(906)
    controls=[0,1,2,3,15,16,17,1<<63,MAX-1,MAX]
    maker=packer.PACK
    assembly=Engine(compact=True)
    rust=Independent(build(False))
    trace=[]
    rows=bytearray()
    count=Counter()
    h=sha256()
    made=[]

    def evaluate(program,data,credit,model=True):
        r=assembly.run(program,data,credit)
        need(r==rust.run(program,data,credit),"evaluator mismatch")
        if model:
            need(r==blocks.run(program,data,credit).encode(),"model mismatch")
        count["calls"]+=1
        h.update(struct.pack("<III",len(program),len(data),credit)+program+data+r)
        return r

    def case(req,data,first=CAP,second=CAP):
        need(len(req)==256 and len(data)<=16,"fixture")
        rows.extend(req+struct.pack("<III4x16s",first,second,len(data),data))
        m=evaluate(maker,req,first)
        trace.append(TAG+"M "+m.hex())
        s,n,image=meaning(m)
        if s:
            need(s==32 and not (n or image),"maker failure")
            count["exhausted"]+=1
            return
        need((n,image)==packer.reference(req),"recipe")
        if n>256:
            need(not any(image),"partial export")
            count["declined"]+=1
            return
        need(24<=n<=256 and not n%8 and len(image)==256 and not any(image[n:]),"export")
        r=evaluate(image[:n],data,second)
        trace.append(TAG+"P "+r.hex())
        count["product"]+=1
        return m,r

    with tempfile.TemporaryDirectory() as tmp:
        temp=Path(tmp)
        for name in sorted(packer.MAN["recipes"]):
            recipe=D/"recipes"/(name+".req")
            target=(D/"targets"/(name+".emp")).read_bytes()
            req=recipe.read_bytes()
            made.append(target)
            data,v,output=row(name,MAX,1)
            m,r=case(req,data)
            fuel=int.from_bytes(m[8:12],"little")
            cost=int.from_bytes(r[8:12],"little")
            need(meaning(m)==(0,len(target),target.ljust(256,b"\0")),"made image")
            need(meaning(r)==(0,v,output),"result")
            need(case(req,data,fuel-1) is None,"producer short")
            need(case(req,data,fuel,cost)==(m,r),"exact budgets")
            need(meaning(case(req,data,fuel,cost-1)[1])==(32,0,b""),"product short")
            need(meaning(case(req,data[:-1])[1])==(12,0,b""),"length")
            need(case(bytes(256),data) is None,"bad tag")
            for x in controls[:-1]:
                d,v,o=row(name,x,MAX-x)
                need(meaning(case(req,d)[1])==(0,v,o),"target")
            exe=OUT/"empdev.exe"
            p=subprocess.run([exe,"file",D/"pack.emp",recipe,"-","product.emp"],
                             cwd=temp,capture_output=True,timeout=15)
            dest=temp/"product.emp"
            need(p.returncode==0 and not p.stderr and dest.read_bytes()==target,"file creation")
            obj=json.loads(p.stdout,object_pairs_hook=unique)
            need(int(obj["value"])==len(target) and bytes.fromhex(obj["output"])==m[32:],"file report")
            p=subprocess.run([OUT/"emperor.exe","product.emp",data.hex()],
                             cwd=temp,capture_output=True,timeout=15)
            obj=json.loads(p.stdout,object_pairs_hook=unique)
            need(p.returncode==0 and not p.stderr and int(obj["value"])==meaning(r)[1] and
                 bytes.fromhex(obj["output"])==output,"run generated file")
            dest.unlink()
            for i in range(4096 if full else 64):
                d,v,o=row(name,rng.getrandbits(64),rng.getrandbits(64))
                w=evaluate(target,d,CAP,i%113==0)
                need(meaning(w)==(0,v,o),name)
                count["additional"]+=1
    # A runnable program can be made from a recipe with no operation records.
    # Also exercise a producer filling all 256 available bytes.
    for n in [0,29]:
        req=packer.request(1,0,0,0,1,[(1,0,0,0,k+1) for k in range(n)])
        m,r=case(req,b"")
        need(meaning(m)[1]==24+8*n and meaning(r)==(0,n,b""),"extent")
    need(len(made)==4 and len(rows)==62*288 and len(trace)==116,"coverage")
    (OUT/"packer.rows").write_bytes(rows)
    elf=link("packer","pcpos/packer.s",OUT/"compact.bin")
    raw=elf.read_bytes()
    need(raw.count(rows)==raw.count(maker)==1 and all(t not in raw for t in made),
         "unexpected embedded program")
    doc=dict(packer=digest(D/"pack.emp"),engine=digest(OUT/"compact.bin"),
             elf=digest(elf),rows=sha256(rows).hexdigest(),jobs=len(rows)//288,
             replies=len(trace),counts=dict(count),trace=h.hexdigest(),full=full)
    print(doc,flush=True)
    if work:
        live=boot(work.resolve(),elf,label=TAG,capture=len(trace))
        need(live["responses"]==trace,"guest")
        doc.update(live)
        print("PCP-OS",len(trace),"matched")
    target=OUT/("packer-live.json" if work else "packer-host.json")
    target.write_bytes((json.dumps(doc,indent=2)+"\n").encode())


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--work",type=Path)
    p.add_argument("--full",action="store_true")
    args=p.parse_args()
    run(args.work,args.full)
