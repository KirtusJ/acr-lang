"""Replay the integer square root proof with independent byte and proof controls."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from direct import ROOT
from guest import OUT, digest, need

SOURCE=ROOT/"proof/IntegerRoot.lean"
IMAGE=ROOT/"library/packer/targets/isqrt64.emp"


def main():
    OUT.mkdir(exist_ok=True)
    lean=os.environ.get("LEAN","lean")
    version=subprocess.check_output([lean,"--version"],text=True).strip()
    source=SOURCE.read_text(encoding="utf8")
    img=IMAGE.read_bytes()
    names=["setBit","refineStep","solve","isqrt64","one","instructionLoop","program"]
    claims=[f"'Emperor.IntegerRoot.{k}' depends on axioms: [propext, Quot.sound]" for k in names]
    claims += ["'Emperor.IntegerRoot.layout' does not depend on any axioms",
               "'Emperor.IntegerRoot.image' depends on axioms: [propext, Quot.sound]"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        path=Path(tmp)/"IntegerRoot.lean"
        target=Path(tmp)/"Root.emp"
        def run(src,data):
            path.write_bytes(src.encode())
            target.write_bytes(data)
            r=subprocess.run([lean,"-j1","-s","40000","--run",path,target],capture_output=True,
                             timeout=90,encoding="utf8")
            return r.returncode,(r.stdout+r.stderr).splitlines()
        rc,lines=run(source,img)
        need(rc==0 and lines==claims+["128 bytes match"],lines[:12])
        # Replace the input operand by the partial root in the comparison.
        at=16+8*8+2
        need(img[at]==0 and img[at-2]==33,"comparison cell")
        other=img[:at]+bytes([1])+img[at+1:]
        rc,lines=run(source,other)
        need(rc!=0 and any("integer root bytes differ" in line for line in lines),"file control")
        old="⟨33,0,0,5,0⟩"
        need(source.count(old)==1,"literal")
        rc,lines=run(source.replace(old,"⟨33,0,1,5,0⟩"),other)
        need(rc!=0 and any("error:" in line for line in lines) and
             any("type mismatch" in line or "unsolved goals" in line or "tactic" in line
                 for line in lines) and not any("integer root bytes differ" in line for line in lines),
             ("paired control",lines[:10]))
        # Change both serialized control and file. The parser and semantic
        # theorem must reject the altered instance before the file check.
        controls=[]
        for field,i,before,after in [
            ("cap",60,"⟨51,0,15,0,32⟩","⟨51,0,15,0,31⟩"),
            ("end",113,"⟨50,1,0,0,0⟩","⟨50,0,0,0,0⟩"),
            ("return",121,"⟨0,1,0,0,0⟩","⟨0,0,0,0,0⟩")
        ]:
            need(source.count(before)==1 and img[i] in (1,32),field)
            changed=img[:i]+bytes([img[i]-1])+img[i+1:]
            rc,lines=run(source.replace(before,after),changed)
            need(rc!=0 and any("error:" in line for line in lines) and
                 any("'rfl' failed" in line for line in lines) and
                 not any("integer root bytes differ" in line for line in lines),
                 (field,lines[:14]))
            controls.append([field,i,"rejected"])
    doc=dict(lean=version,source=digest(SOURCE),image=digest(IMAGE),bytes=len(img),
             claims=claims,controls=controls,adverse=dict(at=at,old=0,new=1,file="rejected",paired="rejected"))
    (OUT/"integer-root.json").write_bytes((json.dumps(doc,indent=2)+"\n").encode())
    print(version,len(claims),"claims, 128 bytes and five rejected controls")


if __name__=="__main__":
    main()
