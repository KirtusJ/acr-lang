"""B6 replay. Distinguish recorded data, fresh builds and separately collected boots."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from pilot import LIB, CAP, OUT, ROOT, VECTORS, need, Engine, blocks, expected, pack, boundaries
import pilot
import tally
import construct
import lean6
from receipt4 import MACHINE, ENGINE, unique

DATA=ROOT/"evidence/b6"


def sha(b):
    return sha256(b).hexdigest()


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def eq(a,b):
    # A JSON boolean is not a count, and a floating point 0 is not status 0.
    return json.dumps(a,sort_keys=True,allow_nan=False)==json.dumps(b,sort_keys=True,allow_nan=False)


class Model:
    run=staticmethod(lambda i,d,b:blocks.run(i,d,b).encode())


def predictions():
    batch=list(construct.rows())
    raw=b"".join(struct.pack("<QQIIIBB2x",*r) for r in batch)
    trace=[s for row in batch for s in construct.host(Model,row)]
    yield "construct",dict(rows=sha(raw),maker=sha(construct.MAKER),checker=sha(construct.CHECK),
                           cases=46,calls={"M":46,"C":43,"P":26}),trace
    for path,pin in [(LIB,VECTORS),(tally.D,tally.PIN)]:
        need(sha((path/"vectors.json").read_bytes())==pin,"vectors")
        for key,samples in read(path/"vectors.json").items():
            buf=(path/key).read_bytes()
            label=Path(key).stem
            if path==LIB:
                label="std_"+Path(key).parent.name+"_"+label
            bunch=[(label,[expected(item) for item in samples])]
            if key=="lib/frame_dec.emp":
                bunch.append(("std_windows",list(boundaries())))
            for n,items in bunch:
                rows,answers=zip(*items)
                need(all(Model.run(buf,d,b)==a for (d,b),a in items),"model "+n)
                meta=dict(stream=sha(pack(rows)),image=sha(buf),count=len(rows))
                yield "run_"+n,meta,["EMP1 "+a.hex() for a in answers]
            if key in ("lib/crc32.emp","lib/frame_dec.emp"):
                meta=dict(fixture=sha(struct.pack("<II",CAP,0)+bytes(range(256))),
                          declared=257,image=sha(buf))
                yield "length257_"+Path(key).stem,meta,["EMP1 "+struct.pack("<II280x",12,10).hex()]
            if path==tally.D:
                record,trace=bytearray(),[]
                for parts,values,status in tally.fragments():
                    prev=bytes(80)
                    for j,part in enumerate(parts):
                        suffix=struct.pack("<QQ160s",len(part),int(j==len(parts)-1),part)
                        record.extend(struct.pack("<Q",int(j==0))+suffix)
                        w=Model.run(buf,prev+suffix,CAP)
                        need(w[:4]==bytes(4),"stream error")
                        prev=w[32:112]
                        trace.append("EMP6 T "+w.hex())
                    need(prev==tally.state(values,status),"stream terminal")
                yield "chain_"+label,dict(image=sha(buf),count=len(trace),fragments=sha(record)),trace


def file(name):
    return ("construct-live" if name=="construct" else name)+".json"


def check(d,summary,meta,trace):
    need(len(summary)==4 and re.fullmatch("[0-9a-f]{64}",summary[0]) is not None,"lines")
    need(summary[1].startswith("running image (code") and MACHINE["kernel"]+" (measured; equal" in summary[1],"kernel")
    info=re.fullmatch(r"starting Research \(([0-9]+) bytes, SHA-256 ([0-9a-f]{64})\)",summary[2])
    need(info is not None and int(info[1])>0,"launch")
    need(summary[3].startswith("Research ended DONE: exit 0 after ") and
         "0 both writable and executable" in summary[3],"termination")
    wanted=dict(**meta,application_exit=0,emulator_exit=0,network=False,engine=sha(ENGINE),
                serial_sha256=summary[0],responses=trace,elf=info[2])
    for k in ("qemu","firmware","iso_disk","kernel"):
        wanted[k]=MACHINE[k]
    need(eq(wanted,d),"guest fields or trace")


def check_proof(doc):
    need(doc["lean"].startswith("Lean (version 4.19.0,"),"version")
    lean6.validate([k for k in doc["kernel"] if k.startswith("checked ")])
    need(eq(doc["assumptions"],lean6.ASSUMPTIONS) and doc["controls"]==lean6.CONTROLS,"proof labels")
    blobs={p.name:p.read_bytes() for p in lean6.SOURCES+lean6.FILES}
    blobs["Replay6.lean"]=lean6.replay_script(blobs["Replay.lean"].decode()).encode()
    need(eq(doc["sha256"],{k:sha(v) for k,v in blobs.items()}),"proof sources")


def reject(func,*args):
    try:
        func(*args)
    except RuntimeError:
        return 1
    raise ValueError("accepted negative")


def observed(name):
    raw=(OUT/(name+".serial")).read_bytes()
    lines=raw.decode("utf8","replace").splitlines()
    return [sha(raw)]+[s for s in lines if s.startswith(
        ("running image (code","starting Research (","Research ended "))]


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--rebuilt",action="store_true",help="also run native cases and relink the apps")
    p.add_argument("--live",action="store_true",help="also require locally captured guest and proof data")
    args=p.parse_args()
    reports=read(DATA/"reports.json")
    proof=read(DATA/"construct-proof.json")
    check_proof(proof)
    n=0
    bad=deepcopy(proof)
    bad["assumptions"]["constructAudit"]=["sorryAx"]
    n+=reject(check_proof,bad)
    bad=deepcopy(proof)
    bad["kernel"].remove("checked Emperor.Construct.chain")
    n+=reject(check_proof,bad)
    count=0
    seen=set()
    for name,meta,trace in predictions():
        need(name not in seen,"duplicate image")
        seen.add(name)
        record=read(DATA/file(name))
        summary=reports[name]
        check(record,summary,meta,trace)
        count+=len(trace)
        if name=="construct":
            for k,v in [("cases",46.0),("network",0),("application_exit",1),
                        ("responses",trace[:-1]),("responses",trace+trace[-1:]),
                        ("responses",trace[::-1]),("elf","0"*64)]:
                n+=reject(check,dict(record,**{k:v}),summary,meta,trace)
            n+=reject(check,record,summary[:3]+["FAILED"],meta,trace)
            snap=read(DATA/"snapshot.json")
            need(snap["original"]==record["elf"] and snap["trace"]==sha(("\n".join(trace)+"\n").encode())
                 and [snap[k] for k in ("entries","disturbed","different_product_images","different_lines")]
                 ==[115,43,26,20],"intervention data")
        if args.live:
            local=read(OUT/file(name))
            check(local,observed(name),meta,trace)
            need(local["elf"]==record["elf"],"local guest bytes")
    need(seen==set(reports) and len(seen)==20 and count==1073 and n==10,"coverage")
    print(len(seen),"archived guest runs,",count,"responses,",n,"rejections")
    if args.rebuilt or args.live:
        driver=Engine(compact=True)
        for name,meta,_ in [("construct",*construct.run(driver)),*pilot.collect(driver),*tally.collect(driver)]:
            doc=read(DATA/file(name))
            need(all(eq(v,doc[k]) for k,v in meta.items()),"rebuilt "+name)
        print("native response comparisons and 20 guest rebuilds")
    if args.live:
        check_proof(read(OUT/"construct-proof.json"))
        need(eq(read(OUT/"snapshot.json"),read(DATA/"snapshot.json")),"snapshot experiment")
        print("local proof report, intervention and guest captures agree")


if __name__=="__main__":
    main()
