"""Replay one named byte-level contract. Lean 4.19, trusted local sources only."""
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT/"proof"
ARTIFACT = ROOT/"examples/direct/reserve.emp"
OUT = ROOT/"out"
LEAN = os.getenv("LEAN", "lean")
PREFIX = "Emperor.Reserve."
CORE = ("decoded", "rawContract", "wire", "lowest", "exactValue")
SUPPORT = ("read_put", "resultLength")
PLAIN = ["propext"]
EXPECTED = {PREFIX+n: (PLAIN if n in ("decoded", "resultLength") else PLAIN+["Quot.sound"])
            for n in CORE+SUPPORT}
EXPECTED["reserveAudit"] = PLAIN+["Quot.sound"]


def need(p, name):
    if not p:
        raise RuntimeError(name)


def check_axioms(source, names):
    found = {}
    for row in source.splitlines():
        m = re.fullmatch(r"'([^']+)' depends on axioms: \[([^\]]+)\]", row)
        need(m is not None, "unknown report line " + row[:90])
        name, entries = m.groups()
        need(name not in found, "duplicate named result")
        found[name] = entries.split(", ")
    need(found == {key:EXPECTED[key] for key in names}, "unexpected claim set or assumptions")
    return found


def mutation(source, a, b):
    need(source.count(a)==1, "source layout")
    return source.replace(a,b)


def main():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as name:
        folder = Path(name)
        env = dict(os.environ, LEAN_PATH=str(folder), LEAN_SRC_PATH=str(folder))
        env.pop("LEAN_SYSROOT", None)

        def lean(*args, failure=None):
            p = subprocess.run([LEAN,"-s","32000",*args], env=env, cwd=folder,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
            text = p.stdout.decode("utf8").replace("\r\n","\n")
            if failure is None:
                need(p.returncode == 0, text[:1500])
            else:
                need(p.returncode != 0 and failure in text, "wrong rejection: " + text[:500])
            return text

        versions = subprocess.check_output([LEAN,"--version"], env=env, cwd=folder,
                                           timeout=30).decode("utf8").strip()
        need("version 4.19.0," in versions, "use Lean 4.19.0")
        sources = ["Reserve.lean","Replay.lean","Claim.lean"]
        blobs = {f:(PROOF/f).read_bytes() for f in sources}
        blobs[ARTIFACT.name] = ARTIFACT.read_bytes()
        for f,b in blobs.items():
            (folder/f).write_bytes(b)
        deps = lean("-o","Reserve.olean","Reserve.lean")
        audits = check_axioms(deps,[PREFIX+n for n in CORE])
        report = lean("--run","Replay.lean","Reserve.olean").splitlines()
        checks = [s for s in report if s.startswith("checked ")]
        need(checks==["checked "+PREFIX+n for n in ("decoded","rawContract","lowest","wire","exactValue")],
             "missing kernel replay")
        claim = lean("--run","Claim.lean","reserve.emp")
        end = "checked 72 program bytes\n"
        need(claim.endswith(end), "expected exact image")
        audits.update(check_axioms(claim.removesuffix(end),["reserveAudit"]+[PREFIX+n for n in SUPPORT]))

        # Test controls inside the fresh folder. No tracked inputs are modified.
        data = bytearray(blobs["reserve.emp"])
        data[65] = 3  # still a valid image, now returns a different register
        (folder/"other.emp").write_bytes(data)
        lean("--run","Claim.lean","other.emp",failure="reserve file mismatch")

        # An incorrect expected charge must not be derivable.
        wrong = mutation(blobs["Claim.lean"].decode(), "put 4 7 ++", "put 4 6 ++")
        (folder/"Wrong.lean").write_bytes(wrong.encode())
        lean("Wrong.lean",failure="tactic 'rfl' failed")

        # A perfectly proved weaker claim under the same name can compile.
        # The external statement still requires the original wire theorem.
        src = blobs["Reserve.lean"].decode()
        weaker = mutation(src,"theorem wire ","theorem wire : True := by trivial\n\ntheorem previous ")
        weaker = mutation(weaker,"  · rw [wire]","  · rw [previous]")
        def variant(label):
            nonlocal folder
            folder = Path(name)/label
            folder.mkdir()
            env["LEAN_PATH"] = env["LEAN_SRC_PATH"] = str(folder)
            for file in ["Claim.lean","Replay.lean"]:
                (folder/file).write_bytes(blobs[file])

        variant("weak")
        (folder/"Reserve.lean").write_bytes(weaker.encode())
        lean("-o","Reserve.olean","Reserve.lean")
        lean("Claim.lean", failure="True")
        # A spurious axiom unrelated to the claim must also fail local replay.
        variant("axiom")
        (folder/"Reserve.lean").write_bytes(blobs["Reserve.lean"]+b"\naxiom gratuitous : True\n")
        lean("-o","Reserve.olean","Reserve.lean")
        lean("--run","Replay.lean","Reserve.olean",failure="local axiom gratuitous")
        try:
            check_axioms(deps.replace("Quot.sound","sorryAx",1),[PREFIX+n for n in CORE])
        except RuntimeError:
            pass
        else:
            raise RuntimeError("unexpected axiom accepted")
        need(blobs["reserve.emp"]==ARTIFACT.read_bytes() and
             all(blobs[n]==(PROOF/n).read_bytes() for n in sources), "source changed during replay")
        receipt = dict(lean=versions,sha256={f:sha256(b).hexdigest() for f,b in blobs.items()},
                       assumptions=audits,kernel=report,
                       controls=["different image","wrong charge","weaker theorem",
                                 "additional axiom","altered dependencies"])
        (OUT/"reserve-proof.json").write_bytes((json.dumps(receipt,indent=2,sort_keys=True)+"\n").encode())
        print(versions, len(audits), "dependency lists,", len(checks), "replayed names, 5 controls")


if __name__=="__main__":
    main()
