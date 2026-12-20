"""Compile the exact-sum model in a clean directory, checking reported dependencies."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/"mathematics/proof"
OUT=ROOT/"out"
NAMES=["DigitAccumulator."+n for n in ("run_spec","add_mod","sub_mod")]+["ExactDot.exact_result"]
ALLOWED=["propext","Classical.choice","Quot.sound"]


def require(b,detail):
    if not b:
        raise ValueError(detail)


def proof(results):
    names=[]
    for line in results.splitlines():
        found=re.fullmatch(r"'([^']+)' depends on axioms: \[(.+)\]",line)
        require(found,line)
        require(found.group(2).split(", ")==ALLOWED,"unexpected assumptions")
        names.append(found.group(1))
    require(names==NAMES,"missing or duplicate theorem")


def check():
    OUT.mkdir(exist_ok=True)
    files={n:(SRC/n).read_bytes() for n in ["Carry.lean","Exact.lean"]}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        env=dict(os.environ,LEAN_PATH=tmp)
        def invoke(*args,ok=True):
            p=subprocess.run([os.getenv("LEAN","lean"),*args],env=env,cwd=tmp,
                             encoding="utf8",stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
            require((p.returncode==0)==ok,p.stdout)
            return p.stdout
        v=invoke("--version").strip()
        require(v.startswith("Lean (version 4.19.0,"),v)
        for name,data in files.items():
            (Path(tmp)/name).write_bytes(data)
        first=invoke("-s","40000","-o","Carry.olean","Carry.lean")
        second=invoke("-s","40000","Exact.lean")
        proof(first+second)
        for bad in [first,first+second+second,(first+second).replace("Quot.sound","sorryAx")]:
            try:
                proof(bad)
            except ValueError:
                continue
            raise ValueError("accepted a false report")
        # Reversing the sign of the carry must break the induction step.
        src=files["Carry.lean"]
        old=b"else a + b + c"
        require(src.count(old)==1,"control location")
        (Path(tmp)/"Carry.lean").write_bytes(src.replace(old,b"else a + b - c"))
        failure=invoke("-s","40000","Carry.lean",ok=False)
        require("error:" in failure and "omega" in failure,"control did not fail as intended")
        require(all((SRC/n).read_bytes()==s for n,s in files.items()),"inputs changed")
        print(first+second,end="")
        doc=dict(lean=v,files={n:sha256(s).hexdigest() for n,s in files.items()},
                 statements=NAMES,axioms=ALLOWED,controls=4)
        (OUT/"dot-proof.json").write_text(json.dumps(doc,indent=2)+"\n",encoding="utf8",newline="\n")


if __name__=="__main__":
    check()
