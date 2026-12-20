"""Check the rounding theorems with fresh Lean objects and four invalid changes."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from dot_proof import ALLOWED, OUT, SRC, require

ORDER=["Nearest","Grid","Optimal","Width","Round","Extract","Prefix","Guard"]
REPORTS={
    "Nearest":"exact midpoint carry pick_spec roundIndex_spec",
    "Round":"point_strict grid chooseWidth nearest_even overflow_iff rounds_to_zero",
    "Prefix":"lowPrefix_eq_zero_iff digit_pair lowPrefix_lt",
    "Guard":"digits_round digit_bounds extract guard_round magnitude"
}
CONTROLS=[
    ("Nearest","2 * r = d ∧ q % 2 = 0","2 * r = d ∧ q % 2 = 1"),
    ("Round","2^426 - 2^401 ≤ x","2^426 - 2^402 ≤ x"),
    ("Prefix","lowPrefix x i ||| digit x i","lowPrefix x i ^^^ digit x i"),
    ("Guard","sticky = true ∨ q % 2 = 1","sticky = false ∨ q % 2 = 1")
]


def inspect(name,lines):
    claims={}
    expected=REPORTS.get(name,"").split()
    require(len(lines)==len(expected),"missing or extra output")
    prefix="EmperorMathematics."+("NearestEven." if name=="Nearest" else "Binary32.")
    for key,line in zip(expected,lines,strict=True):
        m=re.fullmatch(r"'([^']+)' depends on axioms: \[(.+)\]",line)
        require(m and m[1]==prefix+key,"claim "+line[:90])
        allowed=ALLOWED
        if key in ("exact","midpoint","lowPrefix_lt"):
            allowed=ALLOWED[:1]
        if key in ("carry","point_strict","grid","extract","lowPrefix_eq_zero_iff","digit_pair"):
            allowed=[ALLOWED[0],ALLOWED[-1]]
        require(m[2].split(", ")==allowed,"assumptions "+key)
        claims[m[1]]=allowed
    return claims


def main():
    files={k:(SRC/(k+".lean")).read_bytes() for k in ORDER}
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        env=dict(os.environ,LEAN_PATH=tmp)
        def invoke(*args,fail=False):
            p=subprocess.run([os.getenv("LEAN","lean"),"-s","40000",*args],cwd=tmp,env=env,
                             encoding="utf8",capture_output=True,timeout=240)
            require((p.returncode==1 if fail else p.returncode==0) and not p.stderr,
                    (p.returncode,p.stdout[:500],p.stderr[:300]))
            return p.stdout
        version=invoke("--version").strip()
        require(version.startswith("Lean (version 4.19.0,"),version)
        claims={}
        for name,src in files.items():
            path=name+".lean"
            (Path(tmp)/path).write_bytes(src)
            claims.update(inspect(name,invoke("-o",name+".olean",path).splitlines()))
            print("checked",name,flush=True)
        for name,before,after in CONTROLS:
            s=files[name].decode()
            require(s.count(before)==1,"mutation location")
            path="Fault"+name+".lean"
            (Path(tmp)/path).write_bytes(s.replace(before,after).encode())
            text=invoke(path,fail=True)
            require("error:" in text and any(k in text for k in
                    ["omega","unsolved goals","type mismatch","tactic 'decide'","tactic 'rewrite' failed"]),
                    "unexpected failure "+text[:300])
            print("rejected",name,flush=True)
        require(all((SRC/(k+".lean")).read_bytes()==s for k,s in files.items()),"source changed")
        doc=dict(lean=version,files={k+".lean":sha256(s).hexdigest() for k,s in files.items()},
                 claims=claims,controls=CONTROLS)
        (OUT/"round-proof.json").write_bytes((json.dumps(doc,indent=2,ensure_ascii=False)+"\n").encode())
        print(len(claims),"claims,",len(CONTROLS),"controls")


if __name__=="__main__":
    main()
