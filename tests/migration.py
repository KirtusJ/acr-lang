"""Test the thirteen-program transition. No filename ever establishes validity."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import argparse
import json
import subprocess
from tempfile import TemporaryDirectory
from direct import ROOT, Engine
from receipt4 import unique

ANCHOR = "db59f0c165d442ca5de5e71079b5e2f5e7be9fff"
# Pinned separately to avoid accepting a silently regenerated manifest.
PATHS = ["examples/"+s for s in
         "answer cursor gcd64 ordered pair4 prefix rollback sort16 successor direct/admit direct/charge direct/credit direct/reserve".split()]


def need(test):
    if not test:
        raise ValueError("transition check failed")


def verify(m, root, history=False):
    def git(*args):
        return subprocess.check_output(["git","-c","safe.directory="+ROOT.as_posix(),"-C",str(ROOT),*args])
    need(m["commit"] == ANCHOR)
    expected = {stem+".acr" for stem in PATHS}
    need(set(m["images"]) == expected and len(expected)==13)
    if history:
        before = git("ls-tree","-r","--name-only",ANCHOR,"examples/").decode().splitlines()
        need({f for f in before if f.endswith(".acr")} == expected)
    for old,v in m["images"].items():
        new = old[:-4]+".emp"
        need(v["file"] == new and not (root/old).exists())
        b = (root/new).read_bytes()
        need(type(v["bytes"]) is int and v["bytes"]==len(b) and v["sha256"]==sha256(b).hexdigest())
        if history:
            need(git("cat-file","blob",ANCHOR+":"+old)==b)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--history",action="store_true")
    args = p.parse_args()
    doc = json.loads((ROOT/"evidence/b4/migration.json").read_bytes(),object_pairs_hook=unique)
    verify(doc, ROOT, args.history)
    miss = deepcopy(doc)
    wrong = deepcopy(doc)
    key = "examples/answer.acr"
    del miss["images"][key]
    wrong["images"][key]["file"] = "examples/credit.emp"
    corrupted = deepcopy(doc)
    corrupted["images"][key]["sha256"] = "0"*64
    failures = 0
    for tryit in [lambda:verify(miss,ROOT), lambda:verify(wrong,ROOT),lambda:verify(corrupted,ROOT),
                  lambda:json.loads('{"a":1,"a":2}',object_pairs_hook=unique)]:
        try:
            tryit()
        except ValueError:
            failures += 1
    need(failures==4)

    # Temp copies model missing paths and demonstrate why the suffix is untrusted.
    with TemporaryDirectory() as td:
        tmp = Path(td)
        machine = Engine(compact=True)
        src = (ROOT/"examples/answer.emp").read_bytes()
        alt = tmp/"answer.acr"
        target = tmp/"answer.emp"
        alt.write_bytes(src)
        try:
            target.read_bytes()
        except FileNotFoundError:
            pass
        else:
            raise ValueError("missing program accepted")
        target.write_bytes(b"X"+src[1:])
        need(machine.run(target.read_bytes())[0]==2)
        want = machine.run(alt.read_bytes())
        need(want[0]==0 and int.from_bytes(want[16:24],"little")==42)
    print("13 images verified, history checked",args.history,"4 manifest mutations rejected")


if __name__ == "__main__":
    main()
