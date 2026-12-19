"""Check the trace contract under fresh Lean objects and altered arithmetic and acceptance."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"out"
FILE=ROOT/"proof/Fold.lean"
CONTROLS=[
    ("credit - offer + (offer - cost)","credit - offer + (offer - cost) + 1"),
    ("if a.spent ≤ offer ∧ a.accepted = true then","if a.spent ≤ offer then"),
    ("let total := count + take/r","let total := count + take/r + 1")
]


def need(test,message):
    if not test:
        raise RuntimeError(message)


def main():
    exe=os.getenv("LEAN","lean")
    version=subprocess.check_output([exe,"--version"],encoding="utf8").strip()
    need(version.startswith("Lean (version 4.19.0,"),version)
    src=FILE.read_bytes()
    OUT.mkdir(exist_ok=True)
    names="capacity balance completion veto sizing one_less bound block".split()
    axioms={k:("propext, Classical.choice, Quot.sound" if i<4 else "propext, Quot.sound")
            for i,k in enumerate(names)}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        def invoke(name,body):
            path=name+".lean"
            (Path(tmp)/path).write_bytes(body)
            p=subprocess.run([exe,"-s","40000",path],cwd=tmp,env=dict(os.environ,LEAN_PATH=tmp),
                             capture_output=True,encoding="utf8",timeout=180)
            need(not p.stderr,p.stderr[:300])
            return p.returncode,p.stdout
        rc,text=invoke("Fold",src)
        need(rc==0 and text.splitlines()==[
            f"'Emperor.Fold.{k}' depends on axioms: [{axioms[k]}]" for k in names
        ],text[:400])
        for i,(key,bad) in enumerate(CONTROLS):
            need(src.count(key.encode())==1,key)
            rc,text=invoke(f"Fault{i}",src.replace(key.encode(),bad.encode()))
            need(rc==1 and "error:" in text and
                 any(t in text for t in ("omega","unsolved goals","invalid projection",
                                         "type mismatch","application type mismatch")),text[:400])
            print("rejected",key,flush=True)
    doc=dict(lean=version,source=sha256(src).hexdigest(),dependencies=axioms,controls=CONTROLS)
    (OUT/"fold-proof.json").write_bytes((json.dumps(doc,indent=2,ensure_ascii=False)+"\n").encode())
    print(len(names),"claims,",len(CONTROLS),"adverse changes")


if __name__=="__main__":
    main()
