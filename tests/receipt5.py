"""Check internal consistency, rebuilt files and fresh observations separately."""
from copy import deepcopy
from hashlib import sha256
import argparse
import json
from pathlib import Path
import struct

from rust import vectors, request
from lean import EXPECTED
from receipt4 import unique, MACHINE, observed, ENGINE, OUT, ROOT
from stream import decode

ARCHIVE = ROOT/"evidence/b5"


def need(p):
    if not p:
        raise ValueError("B5 evidence mismatch")


def read(p):
    return json.loads(p.read_bytes(),object_pairs_hook=unique)


def sha(b):
    return sha256(b).hexdigest()


def check(lean,doc,summary):
    need(lean["assumptions"]==EXPECTED)
    need(lean["controls"]==["different image","wrong charge","weaker theorem",
                            "additional axiom","altered dependencies"])
    need(lean["lean"].startswith("Lean (version 4.19.0,"))
    names = ["decoded","rawContract","lowest","wire","exactValue"]
    need([s for s in lean["kernel"] if s.startswith("checked ")]==
         ["checked Emperor.Reserve."+n for n in names])
    sources = [ROOT/"proof"/s for s in ["Claim.lean","Reserve.lean","Replay.lean"]]
    sources += [ROOT/"examples/direct/reserve.emp"]
    need(lean["sha256"]=={p.name:sha(p.read_bytes()) for p in sources})
    need(doc["engine"]==sha(ENGINE) and type(doc["count"]) is int and doc["count"]==64)
    host,d = doc["host"],doc["guest"]
    need(type(host["count"]) is int and host["count"]==70888)
    need(host["sha256"]=="e1c8f393c3260e283bc2d51ccec914957c52750d0dd1534e672a6c013c278ba2")
    need(d["network"] is False)
    for k in ["iso_disk","kernel","firmware","qemu"]:
        need(d[k]==MACHINE[k])
    for k in ["application_exit","emulator_exit"]:
        need(type(d[k]) is int and d[k]==0)
    need(len(summary)==4 and summary[0]=="Serial SHA-256 "+d["serial_sha256"])
    need(MACHINE["kernel"]+" (measured; equal" in summary[1])
    need(summary[2]==f'starting Research (66184 bytes, SHA-256 {doc["elf"]})')
    need(summary[3].startswith("Research ended DONE: exit 0 after ") and
         "0 both writable and executable" in summary[3])
    stream,answers = bytearray(),[]
    for img,data,budget,want in vectors():
        row = request(img,data,budget)
        stream += struct.pack("<I",len(row))+row
        answers.append(want)
    need(len(answers)==64 and [decode(s) for s in d["responses"]]==answers)
    need(sha(stream)==doc["stream"] and sha(b"".join(answers))==doc["frames"])
    return bytes(stream)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rebuilt",action="store_true")
    p.add_argument("--live",action="store_true")
    a = p.parse_args()
    lean = read(ARCHIVE/"reserve-proof.json")
    doc = read(ARCHIVE/"rust-live.json")
    summary = (ARCHIVE/"rust.txt").read_text(encoding="ascii").splitlines()
    stream = check(lean,doc,summary)
    if a.rebuilt or a.live:
        need(lean==read(OUT/"reserve-proof.json"))
        need((OUT/"rust.stream").read_bytes()==stream)
        elf = (OUT/"rust.elf").read_bytes()
        dll = (OUT/"rust.dll").read_bytes()
        need(elf.count(stream)==elf.count(ENGINE)==dll.count(ENGINE)==1)
        need(sha(elf)==doc["elf"] and sha(dll)==doc["host"]["dll"])
        common = {k:v for k,v in doc.items() if k!="guest"}
        if a.rebuilt:
            need(read(OUT/"rust-build.json")==common)
        if a.live:
            now = read(OUT/"rust-live.json")
            need({k:v for k,v in now.items() if k!="guest"}==common)
            check(lean, now, observed(now["guest"],(OUT/"rust.serial").read_bytes()))
    trials = [
        ("proof","controls",[]), ("proof","sha256",{}), ("proof","kernel",[]),
        ("proof","assumptions",{}), ("guest","network",True), ("guest","application_exit",False),
        ("guest","emulator_exit",1), ("guest","responses",doc["guest"]["responses"][::-1]),
        ("body","elf","0"*64), ("body","count",65), ("body","stream","0"*64),
        ("host","count",True), ("host","sha256","0"*64),
    ]
    for part,k,v in trials:
        x,y = deepcopy(lean),deepcopy(doc)
        {"proof":x,"guest":y["guest"],"body":y,"host":y["host"]}[part][k] = v
        try:
            check(x,y,summary)
        except ValueError:
            continue
        raise RuntimeError("alteration accepted",part,k)
    print("B5 records consistent,",len(trials),"alterations rejected")


if __name__=="__main__":
    main()
