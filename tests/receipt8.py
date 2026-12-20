"""Recompute the numerical and streaming guest replies and audit optional local captures."""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import struct

from receipt6 import ROOT, OUT, ENGINE, blocks, eq, need, pack, read, reject, sha, observed
from receipt7 import predict, reference_cases, validate
import reference
import round32
import sequence
import fold

DATA=ROOT/"evidence/b8"


def fold_cases():
    calls=0
    rows=bytearray()
    responses=[]
    h=sha256()
    phases=Counter()

    def evaluate(img,data,credit):
        nonlocal calls
        calls+=1
        return predict(img,data,credit)

    def case(a,b,data,repeat=1,width=8,budget=fold.MAX,guest=True):
        raw=data*repeat
        result,line=fold.predict(evaluate,a,b,raw,width,budget)
        phases[result["phase"]]+=1
        if budget==fold.MAX and width==8 and len(raw)%width==0 and (a,b) in (
            (fold.A,fold.B),(fold.C,fold.D)
        ):
            v=fold.meaning(a,b,raw)
            if v is None:
                need(result["status"]==37 and result["phase"]==3,"failed stream")
            else:
                need(result["phase"]==6 and
                     (bytes.fromhex(result["output"]),int(result["value"]))==v,"meaning")
        request=struct.pack("<IIQIII4x",len(data),repeat,budget,width,len(a),len(b))+a+b+data
        h.update(request+line.encode())
        if guest:
            rows.extend(request)
            responses.append(line)
        return result
    big=fold.suite(case,evaluate)
    need(len(responses)==77 and sum(phases.values())==95 and calls==12923,"fold coverage")
    return dict(rows=sha(rows),trace=h.hexdigest(),engine=sha(ENGINE),large=big,processes=117,
                agreements=calls,phases={str(k):v for k,v in phases.items()},tasks=95,
                guest_requests=len(responses)),responses


MANIFEST="097fe2f7dfbf39f45bc7f05b50e1b50dfe45b6007524937d4acdc60009c70884"
EVALUATOR="0673b20a692b3f9d43882b3c26a03cb83fe2fcab7ffa90c60ce3c1dbd97a8d69"


def pair(raw):
    return raw[0],int.from_bytes(raw[16:24],"little")


def predictions():
    rows=list(round32.anchors())
    replies=[]
    for data,b in rows:
        raw=predict(round32.IMAGE,data,b)
        if raw[0]==32:
            need(b<round32.W and int.from_bytes(raw[8:12],"little")==b,"round budget")
        else:
            need(pair(raw)==round32.oracle(data),"round arithmetic")
        replies.append("EMP1 "+raw.hex())
    yield "run_round32",dict(count=len(rows),engine=sha(ENGINE),image=round32.PIN,
                             stream=sha(pack(rows))),replies
    yield "reference-live",*reference_cases()
    yield "fold-live",*fold_cases()


def current_round_record():
    """Preserve the original receipt. The only permitted source edit is the namespace."""
    old=read(DATA/"round-proof.json")
    mapped={}
    for name,digest in old["files"].items():
        src=(ROOT/"mathematics/proof"/name).read_bytes()
        before=src.replace(b"EmperorMathematics.",b"EmperorScience.")
        need(sha(before)==digest and before.replace(b"EmperorScience.",b"EmperorMathematics.")==src,name)
        mapped[name]=sha(src)
    claims={k.replace("EmperorScience.","EmperorMathematics."):v for k,v in old["claims"].items()}
    need(len(claims)==len(old["claims"]),"namespace collision")
    return dict(old,files=mapped,claims=claims)


def check_aux():
    conv=round32.IMAGE
    need(sha(conv)==round32.PIN and sha(fold.A)==fold.dot.PIN,"numerical images")
    trials=read(DATA/"round32-full.json")
    need(trials["full"] is True and trials["image"]==round32.PIN and
         trials["engine"]==sha(ENGINE) and trials["rows"]==62 and
         trials["cases"]==sum(trials["counts"].values())==97580,"rounding coverage")
    cases=read(DATA/"round-faults.json")
    need(cases["image"]==round32.PIN and cases["bound"]==round32.W and
         len(cases["cases"])==16,"mutation coverage")
    for row in cases["cases"]:
        at=row["offset"]
        need(conv[at]==row["old"] and at>=16,"original byte")
        img=conv[:at]+bytes([row["new"]])+conv[at+1:]
        need(blocks.decode(img).bound==round32.W,"mutated bound")
        d=bytes.fromhex(row["input"])
        before,after=[pair(predict(x,d,round32.W)) for x in (conv,img)]
        need(before==round32.oracle(d) and before!=after and
             eq([before,after],[row["expected"],row["observed"]]),row["test"])
    seq=read(DATA/"sequence-full.json")
    need(seq["images"]==sequence.PINS==[sha(sequence.A),sha(sequence.B)] and
         seq["full"] is True and (seq["requests"],seq["rejections"])==(68703,15454),
         "sequence coverage")
    rpt=current_round_record()
    need(len(rpt["claims"])==19 and len(rpt["files"])==8 and len(rpt["controls"])==4,
         "rounding claims")
    for name,digest in rpt["files"].items():
        need(sha((ROOT/"mathematics/proof"/name).read_bytes())==digest,name)
    f=read(DATA/"fold-proof.json")
    need(sha((ROOT/"proof/Fold.lean").read_bytes())==f["source"] and
         len(f["dependencies"])==8 and len(f["controls"])==3,"fold proof")
    s=read(DATA/"saturate.json")
    sat=(ROOT/"library/leaf/sat_mul.emp").read_bytes()
    need(s["image"]==sha(sat) and s["fragment"]==sha(sat[416:528]) and
         s["source"]==sha((ROOT/"proof/Saturate.lean").read_bytes()),"saturation")
    d=read(DATA/"dispatch-proof.json")
    need(d["proof"]==sha((ROOT/"proof/Dispatch.lean").read_bytes()) and
         d["engines"]["compact"]["sha256"]==sha(ENGINE),"dispatch")


def inspect(name,doc,launch,meta,lines,original):
    validate(name,doc,launch,meta,lines,EVALUATOR)
    need(doc["elf"]==original["elf"],"executable identity")
    if name=="reference":
        need(all(doc[k]==original[k] for k in ("rustc","dll")),"Rust identity")
        prior=read(ROOT/"evidence/b7/reference-live.json")
        need(eq(prior["guest"]["responses"],lines) and
             all(eq(prior[k],doc[k]) for k in meta),"decoder regression")


def audit(stem,meta,lines,live,launches):
    name=stem.removesuffix("-live")
    file=stem+".json"
    doc=read(DATA/file)
    launch=launches[name]
    inspect(name,doc,launch,meta,lines,doc)
    n=0
    for key,value in (("responses",lines[::-1]),("responses",lines[:-1]),("network",0),
                      ("emulator_exit",False),("application_exit",1),("kernel","0"*64)):
        bad=deepcopy(doc)
        bad.get("guest",bad)[key]=value
        n+=reject(inspect,name,bad,launch,meta,lines,doc)
    bad=dict(doc,elf="0"*64)
    fake=list(launch)
    fake[2]=fake[2].replace(doc["elf"],bad["elf"])
    n+=reject(inspect,name,bad,fake,meta,lines,doc)
    if name=="fold":
        bad=deepcopy(doc)
        bad["large"]["steps"]="0"
        n+=reject(inspect,name,bad,launch,meta,lines,doc)
    if live:
        local=read(OUT/file)
        serial=(OUT/(name+".serial")).read_bytes().decode("utf8","replace").splitlines()
        tag=fold.TAG if name=="fold" else "EMP1 "
        need([s for s in serial if tag in s]==lines and
             not any("ended FAULT" in s for s in serial),"serial replies")
        inspect(name,local,observed(name),meta,lines,doc)
        elf=(OUT/(name+".elf")).read_bytes()
        need(sha(elf)==doc["elf"] and f"({len(elf)} bytes," in launch[2],"ELF")
        if name=="reference":
            need(sha((OUT/"reference.dll").read_bytes())==doc["dll"],"Rust bridge")
    print(name,len(lines),flush=True)
    return n


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--live",action="store_true",help="also check rebuilt reports and guest logs")
    live=p.parse_args().live
    manifest=b"".join(f.name.encode()+b"\0"+bytes.fromhex(sha(f.read_bytes()))
                      for f in sorted(DATA.glob("*.json")))
    need(sha(manifest)==MANIFEST,"archived manifest")
    need(sha((ROOT/"reference/lib.rs").read_bytes())==reference.PIN==EVALUATOR,"Rust source")
    check_aux()
    launches=read(DATA/"launch.json")
    counts={}
    n=0
    for stem,meta,lines in predictions():
        name=stem.removesuffix("-live")
        n+=audit(stem,meta,lines,live,launches)
        counts[name]=len(lines)
    need(set(counts)==set(launches) and counts==dict(run_round32=62,reference=38,fold=77)
         and n==22,"coverage")
    if live:
        for file in ("sequence-full.json","fold-proof.json","round32-full.json",
                     "round-faults.json","round-proof.json","saturate.json","dispatch-proof.json"):
            expected=current_round_record() if file=="round-proof.json" else read(DATA/file)
            need(eq(read(OUT/file),expected),file)
        print("Local records match after the checked rounding namespace translation")
    print(len(counts),"runs,",sum(counts.values()),"replies,",n,"negative checks")


if __name__=="__main__":
    main()
