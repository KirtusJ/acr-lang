"""Build two Lean results, check the exact library fragment, reject two changes."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"out"
FILE=ROOT/"proof/Saturate.lean"
IMAGE=ROOT/"library/leaf/sat_mul.emp"
MANIFEST=ROOT/"library/manifest.json"
EXPECTED=[
    "'Emperor.Saturate.formula' depends on axioms: [propext]",
    "'Emperor.Saturate.saturating_product' depends on axioms: [propext, Quot.sound]",
    "14 cells match at 416"
]


def need(condition,message):
    if not condition:
        raise RuntimeError(message)


def main():
    data=IMAGE.read_bytes()
    src=FILE.read_text(encoding="utf8")
    m=json.loads(MANIFEST.read_bytes())["leaves"]["sat_mul"]
    fragment=data[416:528]
    need((m["at"],m["cells"],m["harness"],m["sha256"])==
         (416,14,"leaf/sat_mul.emp",sha256(fragment).hexdigest()),"manifest")
    exe=os.getenv("LEAN","lean")
    version=subprocess.check_output([exe,"--version"],encoding="utf8").strip()
    need(version.startswith("Lean (version 4.19.0,"),version)
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        def invoke(source,blob):
            (Path(tmp)/"Part.lean").write_bytes(source.encode())
            (Path(tmp)/"harness.emp").write_bytes(blob)
            p=subprocess.run([exe,"-s","40000","--run","Part.lean","harness.emp"],
                             cwd=tmp,env=dict(os.environ,LEAN_PATH=tmp),capture_output=True,
                             encoding="utf8",timeout=180)
            return p.returncode,(p.stdout+p.stderr).splitlines()
        rc,lines=invoke(src,data)
        need(rc==0 and lines==EXPECTED,lines[:6])
        # Disable substitution of one on a zero divisor, using r5 instead.
        mutant=bytearray(data)
        at=416+6*8+2
        need(mutant[at]==6,"position")
        mutant[at]=5
        rc,lines=invoke(src,mutant)
        need(rc!=0 and any("saturating multiplication bytes differ" in s for s in lines),
             ("byte control",lines[:6]))
        old="⟨0x22,7,6,1,0⟩"
        need(src.count(old)==1,"source position")
        rc,lines=invoke(src.replace(old,"⟨0x22,7,5,1,0⟩"),mutant)
        need(rc!=0 and any("error:" in s for s in lines) and
             any("unsolved goals" in s or "not definitionally equal" in s
                 or "made no progress" in s or "type mismatch" in s for s in lines),
             ("semantic control",lines[:8]))
    report=dict(lean=version,source=sha256(src.encode()).hexdigest(),image=sha256(data).hexdigest(),
                fragment=m["sha256"],at=416,size=112,checked=EXPECTED,
                adverse=dict(offset=at,old=6,new=5,bytes="rejected",proof="rejected"))
    (OUT/"saturate.json").write_bytes((json.dumps(report,indent=2)+"\n").encode())
    print(version,*EXPECTED,"byte and semantic controls rejected",sep="\n")


if __name__=="__main__":
    main()
