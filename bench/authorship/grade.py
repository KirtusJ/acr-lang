"""Grade frozen, uncorrected first attempts. No API or network needed."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import random
import re
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
D=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"tests"))
from reference import Independent, build
from direct import Engine, blocks, MAX, NONE
from receipt4 import unique

CAP=1<<20


def require(expr,*args):
    if not expr:
        raise ValueError(*args)


def read(name):
    return json.loads((D/name).read_bytes(),object_pairs_hook=unique)


def digest(data):
    return sha256(data).hexdigest()


def transport(f,text):
    first,*cells=text.splitlines()
    if f=="raw":
        require(re.fullmatch(r"(?:[0-9a-fA-F]{2} *){15}[0-9a-fA-F]{2}",first),"header")
        for c in cells:
            require(re.fullmatch(r"(?:[0-9a-fA-F]{2} *){7}[0-9a-fA-F]{2}",c),"cell")
        return bytes.fromhex(text)
    require(re.fullmatch(r"a743521a(?: [0-9]+){7}",first),"header")
    head,*fields=first.split()
    body=struct.pack("<4sBBHHHHH",bytes.fromhex(head),*map(int,fields))
    for c in cells:
        require(re.fullmatch(r"[0-9]+(?: [0-9]+){4}",c),"cell")
        body+=struct.pack("<BBBBI",*map(int,c.split()))
    return body


def inputs(name,p,n):
    if p==0:
        v=(0,1,2,3,7,8,9,31,32,63,64,65,2**32-1,2**32,2**63-1,2**63,MAX-7,MAX-1,MAX)
        for row in product(v,repeat=n//8):
            yield b"".join(i.to_bytes(8,"little") for i in row)
    else:
        for v in (0,1,2,0x7f,0x80,254,255):
            yield bytes([v])*n
        yield bytes(range(n))
        yield bytes(reversed(range(n)))
        yield bytes([255,0])*(n//2)
        yield bytes([0,255])*(n//2)
        for v,b in ((0,255),(255,0),(1,2),(2,1)):
            for j in range(n):
                yield bytes([b])*j+bytes([v])+bytes([b])*(n-1-j)
    r=random.Random(34977)
    for _ in range(128):
        yield r.randbytes(n)


def oracle(name,p,data):
    if p==0:
        a,b,*extra=struct.unpack("<"+"Q"*(len(data)//8),data)
        k=b%64
        if name=="smaller": value=min(a,b)
        elif name=="larger": value=max(a,b)
        elif name=="ceiling":
            if not b: return 34,0,b""
            value=(a+b-1)//b
        elif name=="average": value=(a+b)//2
        elif name=="past": value=int(a+b<=extra[0])
        elif name=="aligned":
            value=((a+7)//8)*8
            if value>b: return 37,0,b""
        elif name=="rotl": value=((a<<k)|(a>>(64-k)))&MAX
        elif name=="rotr": value=((a>>k)|(a<<(64-k)))&MAX
        else: raise ValueError(name)
        return 0,value,b""
    if name=="sum": return 0,sum(data),b""
    if name=="nonzero": return 0,len(data)-data.count(0),b""
    if name=="reverse": return 0,len(data),data[::-1]
    if name=="pair": return 0,len(data),bytes(data[j^1] for j in range(len(data)))
    if name=="first": return 0,data.find(b"\xff") if 255 in data else len(data),b""
    if name=="last": return 0,data.rfind(b"\0") if 0 in data else len(data),b""
    if name=="exclude": keep=data.replace(b"\0",b"")
    elif name=="even": keep=bytes(t for t in data if t%2==0)
    else: raise ValueError(name)
    return 0,len(keep),keep.ljust(len(data),b"\0")


def grade(name,p,n,o,f,item,machines):
    result={}
    try:
        img=transport(f,item["raw"])
    except (ValueError,struct.error):
        return {"outcome":"transport"}
    result["image"]=digest(img)
    h=sha256()
    calls=0
    def observe(data,budget):
        nonlocal calls
        r=blocks.run(img,data,budget)
        ref=r.encode()
        require(all(m.run(img,data,budget)==ref for m in machines),"disagreement",name,data,budget)
        calls+=1
        h.update(struct.pack("<I",budget)+data+ref)
        return r
    probe=observe(bytes(n),0)
    if probe.status!=32:
        return dict(result,outcome="rejected",status=probe.status,offset=probe.offset)
    if img[5]!=p or struct.unpack_from("<HH",img,10)!=(n,o):
        return dict(result,outcome="interface")
    charge=probe.bound or (len(img)-16)//8
    mismatches=0
    for i,d in enumerate(inputs(name,p,n),start=1):
        if (calls+3)*charge>100_000_000:
            return dict(result,outcome="incomplete",tested=i-1)
        target=oracle(name,p,d)
        r=observe(d,CAP)
        if (r.status,r.value,r.output)!=target:
            mismatches+=1
            if mismatches==1:
                result["first"]=dict(data=d.hex(),actual=[r.status,r.value,r.output.hex()],
                                     expected=[*target[:2],target[2].hex()])
        if i<=4 or i%100==0:
            z=observe(d,r.spent-1)
            require(z.status==32 and z.spent==r.spent-1 and not z.value and not z.output,
                    name,"budget")
    return dict(result,outcome="wrong" if mismatches else "pass",tested=i,wrong=mismatches,
                calls=calls,trace=h.hexdigest())


def main():
    submissions=read("submissions.json")
    rows=read("tasks.json")
    require([r[0] for r in rows]==list(submissions) and len(rows)==16,"incomplete")
    prompt=(D/"prompt.txt").read_text(encoding="utf8")
    spec="\n\n".join(s+"\n"+(ROOT/s).read_text(encoding="utf8") for s in ("spec/0.md","spec/1.md"))
    formats=read("formats.json")
    machines=[Independent(build(False)),Engine(compact=True)]
    scores={}
    for name,p,n,o,task,f in rows:
        item=submissions[name]
        sent=prompt.format(name=name,p=p,n=n,o=o,task=task,format=formats[f=="fields"],specs=spec)
        require(digest(sent.encode())==item["prompt"] and digest(item["raw"].encode())==item["response"],
                "transcript",name)
        doc=grade(name,p,n,o,f,item,machines)
        scores[name]=doc
        print(name,f,doc["outcome"],doc.get("tested"),doc.get("wrong"),flush=True)
    out=(json.dumps(scores,sort_keys=True,indent=2)+"\n").encode()
    (ROOT/"out/authorship.json").write_bytes(out)
    require(out==(D/"scores.json").read_bytes(),"scores changed")


if __name__=="__main__":
    main()
