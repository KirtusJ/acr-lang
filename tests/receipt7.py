"""Replay the B7 streams using the executable specification, with optional local captures."""
import argparse
from collections import Counter
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import re
import struct

from receipt6 import ROOT, OUT, ENGINE, MACHINE, read, eq, need, reject, sha, pack, blocks, observed
import develop
import source
import reference
import flow
import dot32

DATA=ROOT/"evidence/b7"
EVALUATOR="9ffd6fcec590983c50f0bd5eed65b72ea94740638e1879a1b71aba637a2b46f6"


@lru_cache(maxsize=64)
def predict(img,data,credit):
    return blocks.run(img,data,credit).encode()


def streams():
    for name,(digest,bound) in source.PIN.items():
        image=(source.D/(name+".emp")).read_bytes()
        need(sha(image)==digest,"source image")
        rows=[]
        for i,d in enumerate(source.cases(name=="rust32")):
            if i==36:
                break
            rows.append((d,bound))
            if i in (0,3,24):
                used=blocks.run(image,d,bound).spent
                rows.extend((d,b) for b in (0,used-1,used))
        yield name,image,rows
    for name in develop.FILES:
        image=develop.program(name)
        known=set()
        peak=-1
        rows=[]
        bound=1207 if name=="census" else 177
        for i,data in enumerate(develop.records(name)):
            r=blocks.run(image,data,bound)
            if r.status==37:
                if r.offset not in known:
                    rows.append((data,bound))
                    known.add(r.offset)
                continue
            need(r.status==0,"unexpected diagnostic")
            if i%521==0:
                rows.append((data,bound))
            if r.spent>peak:
                peak,at=r.spent,data
        need(peak>0,"successful case")
        rows.extend([(at,peak),(at,0),(at,peak-1),(at[:-1],bound),(at,1<<21)])
        yield name,image,rows
    yield "dot32",dot32.IMAGE,[(d,b) for d,b in dot32.anchors() if len(d)<=256]


def reference_cases():
    h=sha256()
    status=Counter()
    lines=[]
    stream=bytearray()
    for i,(img,d,b,want) in enumerate(reference.cases(),1):
        wire=predict(img,d,b)
        need(want is None or want==wire,"expected wire")
        raw=reference.request(img,d,b)
        packet=struct.pack("<I",len(raw))+raw
        h.update(packet+wire)
        if wire[0] not in status or (i%293==0 and len(lines)<32):
            stream.extend(packet)
            lines.append("EMP1 "+wire.hex())
        status[wire[0]]+=1
    meta=dict(cases=i,digest=h.hexdigest(),status={str(k):v for k,v in status.items()},
              stream=sha(stream),guest_requests=len(lines))
    return meta,lines


def flow_cases():
    rows=bytearray()
    lines=[]
    for a,b,part,n,width,budget in flow.sample():
        raw=part*n
        row=flow.oracle(predict,a,b,raw,width,budget)
        need(int(row["steps"])+int(row["left"])==budget,"total credit")
        if a==flow.A and b==flow.B and budget==flow.MAX:
            out=flow.decimal(raw)
            need((row["phase"]==6)==(out is not None) and
                 (out is None or out.hex()==row["output"]),"application result")
        rows.extend(struct.pack("<IIQIII4x",len(part),n,budget,width,len(a),len(b))+a+b+part)
        lines.append(flow.receipt(row,len(raw),width))
    return dict(rows=sha(rows),calls=73358,frames=12871,files=196,engine=sha(ENGINE)),lines


def predictions():
    for name,img,rows in streams():
        wire=[predict(img,d,b) for d,b in rows]
        if name=="dot32":
            for (d,b),raw in zip(rows,wire):
                dot32.require_wire(d,b,raw)
        yield ("run_"+name,dict(image=sha(img),engine=sha(ENGINE),stream=sha(pack(rows)),
                                count=len(rows)),["EMP1 "+w.hex() for w in wire])
    yield "reference-live",*reference_cases()
    yield "flow-live",*flow_cases()


def validate(name,doc,launch,meta,lines,evaluator=EVALUATOR):
    need(len(launch)==4 and re.fullmatch("[0-9a-f]{64}",launch[0]) is not None,"launch")
    need(MACHINE["kernel"]+" (measured; equal" in launch[1],"measured kernel")
    app=re.fullmatch(r"starting Research \(([1-9][0-9]*) bytes, SHA-256 ([0-9a-f]{64})\)",launch[2])
    need(app is not None and app[2]==doc["elf"],"executable")
    need(launch[3].startswith("Research ended DONE: exit 0 after ") and
         "0 both writable and executable" in launch[3],"termination")
    guest={k:MACHINE[k] for k in ("kernel","iso_disk","firmware","qemu")}
    guest.update(serial_sha256=launch[0],network=False,responses=lines,
                 application_exit=0,emulator_exit=0)
    want=dict(meta,elf=app[2])
    if name=="reference":
        want.update(guest=guest,dll=doc["dll"],rustc=doc["rustc"],reference=evaluator)
    else:
        want.update(guest)
    need(eq(doc,want),"capture "+name)


def validate_aux():
    proofs=read(DATA/"dot-proof.json")
    for name in ["Carry.lean","Exact.lean"]:
        need(proofs["files"][name]==sha((ROOT/"mathematics/proof"/name).read_bytes()),name)
    need(proofs["controls"]==4 and proofs["axioms"]==["propext","Classical.choice","Quot.sound"],
         "assumptions")
    tests=read(DATA/"dot32-full.json")
    masks=read(DATA/"dot-mutations.json")
    need(tests["image"]==masks["image"]==sha(dot32.IMAGE) and tests["engine"]==sha(ENGINE),
         "dot implementation")
    need(tests["total"]==sum(tests["counts"].values())==100482 and tests["expanded"] is True,
         "dot trials")
    bits=masks["same_on_battery"]
    need(masks["total"]==sum(masks["counts"].values())==8*len(dot32.IMAGE)
         and sorted(set(bits))==bits and min(bits)>=0 and max(bits)<masks["total"]
         and len(bits)==masks["counts"]["survivors"],"mutations")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--live",action="store_true",help="also require local reports, binaries and serial logs")
    live=p.parse_args().live
    manifest=b"".join(f.name.encode()+b"\0"+bytes.fromhex(sha(f.read_bytes()))
                      for f in sorted(DATA.glob("*.json")))
    need(sha(manifest)=="b774cfa7a36184d6f960c45a0473a4a880817ffc3b884fb06e8ab7d9caa46555",
         "archived manifest")
    validate_aux()
    launches=read(DATA/"launch.json")
    seen=set()
    count=n=0
    for stem,meta,lines in predictions():
        name=stem.removesuffix("-live")
        need(name not in seen,"duplicate simulation")
        seen.add(name)
        file=stem+".json"
        doc=read(DATA/file)
        launch=launches[name]
        validate(name,doc,launch,meta,lines)
        count+=len(lines)
        for key,value in [("responses",lines[::-1]),("responses",lines[:-1]),
                          ("network",0),("emulator_exit",False),("application_exit",1)]:
            bad=deepcopy(doc)
            bad.get("guest",bad)[key]=value
            n+=reject(validate,name,bad,launch,meta,lines)
        if live:
            local=read(OUT/file)
            serial=(OUT/(name+".serial")).read_bytes().decode("utf8","replace").splitlines()
            tag=flow.TAG if name=="flow" else "EMP1 "
            need([s for s in serial if tag in s]==lines and
                 not any("ended FAULT" in s for s in serial),"serial replies")
            validate(name,local,observed(name),meta,lines)
            need(sha((OUT/(name+".elf")).read_bytes())==local["elf"]==doc["elf"],"live executable")
            if name=="reference":
                need(sha((ROOT/"reference/lib.rs").read_bytes())==EVALUATOR and
                     sha((OUT/"reference.dll").read_bytes())==local["dll"]==doc["dll"] and
                     local["rustc"]==doc["rustc"],"Rust toolchain or artifact")
        print(name,len(lines),flush=True)
    need(seen==set(launches) and (len(seen),count,n)==(7,283,35),"coverage")
    print(len(seen),"archived runs,",count,"replies,",n,"negative checks")
    if live:
        for name in ("dot32-full.json","dot-mutations.json","dot-proof.json"):
            need(eq(read(OUT/name),read(DATA/name)),name)
        print("Local launch records, replies, images and numerical reports match")


if __name__=="__main__":
    main()
