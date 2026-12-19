"""Reconstruct the requests and all replies from the two program-building boots."""
import argparse
from copy import deepcopy
from hashlib import sha256
import random
import struct

from receipt6 import ROOT, OUT, ENGINE, read, eq, need, reject, sha, pack, blocks, observed
from receipt7 import predict, validate
import packer as p
import reserve_packer as rr

DATA=ROOT/"evidence/b9"
MANIFEST="6d56c49bc4b666e88eb2d8cc5be0d2bcda062b644c00314ed191cd0bbd588b3d"


def frames():
    h=sha256()
    rows=bytearray()
    lines=[]
    images=[]
    calls=0

    def calc(img,d,b):
        nonlocal calls
        calls+=1
        raw=predict(img,d,b)
        h.update(struct.pack("<III",len(img),len(d),b)+img+d+raw)
        return raw

    maker=p.packer.PACK
    def pair(req,data,b1=p.CAP,b2=p.CAP):
        rows.extend(req+struct.pack("<III4x16s",b1,b2,len(data),data))
        m=calc(maker,req,b1)
        lines.append(p.TAG+"M "+m.hex())
        status,n,output=p.meaning(m)
        if status==32 or n>256:
            need(not any(output),"unpublished")
            return None
        need(status==0 and 24<=n<=256 and not n%8 and not any(output[n:]),"length")
        image=output[:n]
        r=calc(image,data,b2)
        lines.append(p.TAG+"P "+r.hex())
        return m,r,image

    rng=random.Random(906)
    for name in ["be64","ctz64","isqrt64","sat_add64"]:
        req=(p.D/"recipes"/(name+".req")).read_bytes()
        data,v,out=p.row(name,p.MAX,1)
        m,r,img=pair(req,data)
        images.append(img)
        need(img==(p.D/"targets"/(name+".emp")).read_bytes(),"product")
        need(p.meaning(r)==(0,v,out),"anchor")
        n,k=[int.from_bytes(w[8:12],"little") for w in (m,r)]
        need(pair(req,data,n-1) is None,"short producer")
        need(pair(req,data,n,k)==(m,r,img),"exact credit")
        need(pair(req,data,n,k-1)[1][0]==32,"short product")
        need(pair(req,data[:-1])[1][0]==12,"short input")
        need(pair(bytes(256),data) is None,"bad recipe")
        for x in [0,1,2,3,15,16,17,1<<63,p.MAX-1]:
            d,v,o=p.row(name,x,p.MAX-x)
            need(p.meaning(pair(req,d)[1])==(0,v,o),"edge")
        for _ in range(4096):
            d,v,o=p.row(name,rng.getrandbits(64),rng.getrandbits(64))
            need(p.meaning(calc(img,d,p.CAP))==(0,v,o),"host prediction")
    for n in (0,29):
        req=p.packer.request(1,0,0,0,1,[(1,0,0,0,k+1) for k in range(n)])
        m,r,img=pair(req,b"")
        need(len(img)==24+n*8 and p.meaning(r)==(0,n,b""),"size boundary")
    need(calls==16500 and len(lines)==116 and len(rows)==62*288,"trace length")
    meta=dict(packer=sha(maker),engine=sha(ENGINE),rows=sha(rows),jobs=62,replies=116,
              counts=dict(calls=calls,product=54,exhausted=4,declined=4,additional=16384),
              trace=h.hexdigest(),full=True)
    return meta,lines,images


def streams():
    yield "packer-live",*frames()
    rows=list(rr.anchors())
    replies=["EMP1 "+predict(rr.GUARD,d,b).hex() for d,b in rows]
    need(len(rows)==64 and sha(rr.GUARD)==rr.PIN,"guard")
    yield "run_reserved",dict(image=rr.PIN,stream=sha(pack(rows)),engine=sha(ENGINE),
                              count=64),replies,[]


def auxiliary():
    proof=read(DATA/"integer-root.json")
    names=["setBit","refineStep","solve","isqrt64","one","instructionLoop","program","image"]
    claims=[f"'Emperor.IntegerRoot.{n}' depends on axioms: [propext, Quot.sound]" for n in names]
    claims.insert(-1,"'Emperor.IntegerRoot.layout' does not depend on any axioms")
    need(proof["source"]==sha((ROOT/"proof/IntegerRoot.lean").read_bytes()) and
         proof["image"]==sha((p.D/"targets/isqrt64.emp").read_bytes()) and
         proof["bytes"]==128 and proof["claims"]==claims and
         eq(proof["controls"],[[k,i,"rejected"] for k,i in [("cap",60),("end",113),("return",121)]]) and
         eq(proof["adverse"],dict(at=82,old=0,new=1,file="rejected",paired="rejected")),
         "proof records")
    g=read(DATA/"reserve-tests.json")
    need(g["image"]==rr.PIN and g["engine"]==sha(ENGINE) and
         g["header_and_operand_trials"]==88*256 and
         sum(g["counts"].values())==g["total"]==26265,"guard tests")
    s=read(DATA/"packer-suite.json")
    need(s["plain"]==sha(p.packer.PACK) and s["reserved"]==rr.PIN and s["vectors"]==63 and
         eq(s["counts"],{"pass":25638,"trap":13628,"other":17}),"suite")
    rows=read(p.D/"vectors.json")["pack.emp"]
    need(len(rows)==s["vectors"],"vectors")
    for row in rows:
        r=blocks.run(p.packer.PACK,bytes.fromhex(row["input"]),row["budget"])
        need(eq(p.packer.shape(r),row["result"]),"stored vector")
    m=read(DATA/"packer-mutations.json")
    costs=read(DATA/"packer-costs.json")
    base=p.packer.PACK
    survivors={tuple(x) for x in m["survivors"]}
    need(m["image"]==sha(base) and sum(m["counts"].values())==2*(len(base)-16)==8704 and
         m["counts"]["survive"]==len(survivors)==sum(costs["counts"].values())==241,
         "mutant counts")
    samples=p.packer.sharp()+p.packer.fuzz(400)
    need(m["requests"]==len(samples)==3673 and m["cases"]==1398610 and
         eq(m["counts"],dict(validation=4721,behavior=3742,survive=241)),"mutation report")
    random.Random("emperor packer mutation order").shuffle(samples)
    changed=set()
    for at,d,index,sa,sb in costs["witnesses"]:
        need((at,d) in survivors-changed and sa!=sb and 0<=index<len(samples),"cost witness")
        img=base[:at]+bytes([(base[at]+d)%256])+base[at+1:]
        for code,cost in [(base,sa),(img,sb)]:
            q=samples[index]
            r=predict(code,q,p.CAP)
            need(r[0]==0 and int.from_bytes(r[8:12],"little")==cost,"steps")
            need(predict(code,q,min(sa,sb))[0]==(0 if cost==min(sa,sb) else 32),"budget")
        changed.add((at,d))
    need(len(changed)==costs["counts"]["steps"]==9,"witness count")
    # Recheck static costs on the reported, step-stable subset. Full
    # reclassification still requires both native mutation campaigns.
    different=0
    for at,d in survivors-changed:
        need(16<=at<len(base) and d in (-1,1),"byte change")
        img=base[:at]+bytes([(base[at]+d)%256])+base[at+1:]
        result=blocks.decode(img)
        need(not isinstance(result,p.packer.model.Result),"surviving image")
        different+=int(result.bound!=p.packer.W)
    need(different==costs["counts"]["bound"]==19 and costs["counts"]["same"]==213,
         "static costs")


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--live",action="store_true")
    live=ap.parse_args().live
    manifest=b"".join(f.name.encode()+b"\0"+bytes.fromhex(sha(f.read_bytes()))
                      for f in sorted(DATA.glob("*.json")))
    need(sha(manifest)==MANIFEST,"manifest")
    auxiliary()
    launches=read(DATA/"launch.json")
    need(set(launches)=={"packer","run_reserved"},"launches")
    total=negative=0
    for stem,meta,lines,images in streams():
        name=stem.removesuffix("-live")
        file=stem+".json"
        launch=launches[name]
        doc=read(DATA/file)
        validate(name,doc,launch,meta,lines)
        total+=len(lines)
        for key,value in [("network",0),("application_exit",False),("emulator_exit",1),
                          ("responses",lines[:-1]),("responses",lines[::-1]),("elf","0"*64)]:
            bad=deepcopy(doc)
            bad[key]=value
            negative+=reject(validate,name,bad,launch,meta,lines)
        if live:
            local=read(OUT/file)
            validate(name,local,observed(name),meta,lines)
            raw=(OUT/(name+".elf")).read_bytes()
            need(sha(raw)==local["elf"]==doc["elf"] and all(x not in raw for x in images),
                 "local binary")
            tag=p.TAG if images else "EMP1 "
            log=(OUT/(name+".serial")).read_bytes().decode("utf8","replace").splitlines()
            need([s for s in log if tag in s]==lines and
                 not any("ended FAULT" in s for s in log),"serial log")
        print(name,len(lines),flush=True)
    if live:
        for file in ("integer-root","reserve-tests","packer-mutations","packer-costs","packer-suite"):
            path=file+".json"
            need(eq(read(DATA/path),read(OUT/path)),path)
    need(total==180 and negative==12,"coverage")
    print(total,"replies,",negative,"negative checks, 9 budget witnesses")


if __name__=="__main__":
    main()
