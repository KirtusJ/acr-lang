"""Replay the fixed-image model, declared claims and deployment comparisons."""
from hashlib import sha256
from pathlib import Path
import json
import os
import subprocess
import tempfile

from lean import ROOT, OUT, PROOF, LEAN, mutation, need

KEYS = ("makerDecoded","checkerDecoded","emitted","checked","uniqueConstant",
        "productDecoded","chain","productWire","fixedWire")
NAMES = ["Emperor.Construct."+n for n in KEYS]
ASSUMPTIONS = {s: ([] if s in NAMES[:2] else ["propext","Quot.sound"])
               for s in [*NAMES,"constructAudit"]}
CONTROLS = ["different maker","different checker","wrong value","changed dependencies","missing replay"]
SOURCES = [PROOF/p for p in ("Construct.lean","ConstructClaim.lean","Replay.lean")]
FILES = [ROOT/"examples"/"construct"/p for p in ("adder.emp","accept.emp")]


def assumptions(lines,names):
    for key in names:
        values = ASSUMPTIONS[key]
        msg = (" depends on axioms: ["+", ".join(values)+"]" if values
               else " does not depend on any axioms")
        need(lines.pop(0)=="'"+key+"'"+msg,"dependencies "+key)
    need(not lines,"unexpected report")


def replay_script(base):
    # Reuse the B5 replay verbatim except for the requested list of names.
    a = base.index("  for key in [")
    b = base.index("] do",a)
    return base[:a]+"  for key in ["+", ".join(""+chr(96)+s for s in NAMES)+base[b:]


def validate(names):
    need(names==["checked "+s for s in NAMES],"missing kernel result")


def main():
    OUT.mkdir(exist_ok=True)
    files = {p.name:p.read_bytes() for p in SOURCES+FILES}
    replay = replay_script(files["Replay.lean"].decode()).encode()
    files["Replay6.lean"] = replay
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        folder = Path(d)
        env = dict(os.environ,LEAN_PATH=d,LEAN_SRC_PATH=d)
        env.pop("LEAN_SYSROOT",None)
        for name,data in files.items():
            (folder/name).write_bytes(data)

        def lean(*cmd, fail=None):
            p = subprocess.run([LEAN,"-s","40000",*cmd],cwd=d,env=env,timeout=210,
                               stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            s = p.stdout.decode("utf8").replace("\r\n","\n")
            if fail is None:
                need(p.returncode==0,s[:1300])
            else:
                need(p.returncode!=0 and fail in s,"wrong rejection "+s[:400])
            return s.splitlines()

        version, = lean("--version")
        need("version 4.19.0," in version,"Lean version")
        deps = lean("-o","Construct.olean","Construct.lean")
        assumptions(deps.copy(),NAMES)
        print("fixed programs and dependency lists",flush=True)
        report = lean("--run","Replay6.lean","Construct.olean")
        names = [s for s in report if s.startswith("checked ")]
        validate(names)
        print("kernel replay",len(names),flush=True)
        images = ["adder.emp","accept.emp"]
        claim = lean("--run","ConstructClaim.lean",*images)
        need(claim.pop()=="matched 264 and 376 bytes","missing match")
        assumptions(claim,["constructAudit"])
        for n,offset,tag in [(0,20,"maker"),(1,339,"checker")]:
            bad = bytearray(files[images[n]])
            bad[offset] ^= 1 if n==0 else 2
            (folder/"changed.emp").write_bytes(bad)
            trial = images.copy()
            trial[n]="changed.emp"
            lean("--run","ConstructClaim.lean",*trial,fail=tag+" mismatch")
        wrong = mutation(files["ConstructClaim.lean"].decode(),".ok (x.val+k.val)",".ok (x.val+k.val+1)")
        (folder/"Wrong.lean").write_bytes(wrong.encode())
        lean("Wrong.lean",fail="type mismatch")
        for check,args in [(validate,[names[:-1]]),
                           (assumptions,[[s.replace("Quot.sound","sorryAx") for s in deps],NAMES])]:
            rejected = False
            try:
                check(*args)
            except RuntimeError:
                rejected = True
            need(rejected,"negative accepted")
        need(all(files[p.name]==p.read_bytes() for p in SOURCES+FILES),"files changed")
        doc = dict(lean=version,sha256={key:sha256(val).hexdigest() for key,val in files.items()},
                   assumptions=ASSUMPTIONS,kernel=report,controls=CONTROLS)
        (OUT/"construct-proof.json").write_bytes((json.dumps(doc,indent=2,sort_keys=True)+"\n").encode())
        print("constructAudit and fixed images, 5 rejection checks")


if __name__=="__main__":
    main()
