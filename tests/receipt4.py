"""Check the four PCP-OS stream captures without needing a boot. No authentication."""
import argparse
import copy
from hashlib import sha256
import json
from pathlib import Path
from direct_guest import CASES, batch
from stream import decode, TAG

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT/"evidence/b4"
OUT = ROOT/"out"
ENGINE = (ROOT/"evidence/b3/compact.bin").read_bytes()
MACHINE = json.loads((ROOT/"evidence/b3/trial3.json").read_bytes())


def unique(pairs):
    d = {}
    for k,v in pairs:
        if k in d:
            raise ValueError("duplicate key")
        d[k] = v
    return d


def require(ok):
    if not ok:
        raise ValueError("B4 record mismatch")


def lines(serial):
    return [s for s in serial.decode("utf-8","replace").splitlines()
            if s.startswith(("running image (code","starting Research (",TAG,"Research ended "))]


def verify(name,doc,elf,stream,summary):
    buf,expected,results = batch(name)
    require(doc["network"] is False and stream == expected)
    for k in ["qemu","kernel","iso_disk","firmware"]:
        require(doc[k] == MACHINE[k])
    for k,b in dict(engine=ENGINE,stream=stream,elf=elf,image=buf).items():
        require(sha256(b).hexdigest()==doc[k])
    require(elf.count(ENGINE) == 1 and elf.count(buf+stream) == 1)
    for k,v in dict(count=len(results),application_exit=0,emulator_exit=0).items():
        require(type(doc[k]) is int and doc[k] == v)
    require(len(summary) == 4 and summary[0] == "Serial SHA-256 "+doc["serial_sha256"])
    require(doc["kernel"]+" (measured; equal" in summary[1])
    require(summary[2] == f'starting Research ({len(elf)} bytes, SHA-256 {doc["elf"]})')
    require(summary[-1].startswith("Research ended DONE: exit 0 after ") and
            "0 both writable and executable" in summary[-1])
    require([decode(s) for s in doc["responses"]]==results)


def observed(doc,serial):
    seq = lines(serial)
    require(sha256(serial).hexdigest() == doc["serial_sha256"])
    require(seq[2:-1] == doc["responses"])
    return ["Serial SHA-256 "+doc["serial_sha256"], *seq[:2], seq[-1]]


def review(name,args):
    stem = "run_"+name
    def read(folder):
        return (json.loads((folder/(stem+".json")).read_bytes(),object_pairs_hook=unique),
                (folder/(stem+".elf")).read_bytes(), (folder/(name+".stream")).read_bytes())
    doc,elf,stream = read(FROZEN)
    summary = (FROZEN/(name+".txt")).read_text(encoding="ascii").splitlines()
    verify(name,doc,elf,stream,summary)
    rejected = 0
    for k,v in [("emulator_exit",False),("application_exit",1),("network",True),
                ("count",doc["count"]+1),("engine","0"*64)]:
        try:
            verify(name,dict(doc,**{k:v}),elf,stream,summary)
        except ValueError:
            rejected += 1
    d = copy.deepcopy(doc)
    d["responses"][-1] = d["responses"][0]
    for vals in [(d,elf,stream,summary),(doc,elf[:-1],stream,summary),
                 (doc,elf,stream[:-1],summary),(doc,elf,stream,summary[:-1])]:
        try:
            verify(name,*vals)
        except ValueError:
            rejected += 1
    require(rejected==9)
    if args.live or args.rebuilt:
        require((OUT/(stem+".elf")).read_bytes()==elf and (OUT/(name+".stream")).read_bytes()==stream)
    if args.live:
        d,e,s = read(OUT)
        verify(name,d,e,s,observed(d,(OUT/(stem+".serial")).read_bytes()))
    return doc["count"],rejected


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--rebuilt",action="store_true")
    a = parser.parse_args()
    counts = list(zip(*(review(name,a) for name in CASES)))
    print("PCP-OS cases",sum(counts[0]),"alterations rejected",sum(counts[1]))
