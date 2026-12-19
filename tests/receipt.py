"""Check the frozen B0 evidence and, on its tag, local build products."""
import hashlib
import json
from pathlib import Path
import sys
import projections

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "evidence/b0"


def verify(record, serial, elf, engine):
    def check(condition):
        if not condition:
            raise ValueError("B0 evidence mismatch")

    check(record["application_exit"] == record["emulator_exit"] == 0 and record["network"] is False)
    check(record["cases"] == 1204)
    check(hashlib.sha256(engine).hexdigest() == record["engine"])
    check(hashlib.sha256(elf).hexdigest() == record["elf"])
    check(len(engine) == 1334 and elf.count(engine) == 1)
    lines = serial.splitlines()
    check(len(lines) == 5)
    check(lines[0] == "SHA-256 of full serial stream " + record["serial_sha256"])
    check(record["kernel"] + " (measured; equal" in lines[1])
    check(lines[2] == f'starting Research ({len(elf)} bytes, SHA-256 {record["elf"]})')
    expected = [d.hex() for d, v in projections.pairs() if v]
    check(lines[3] == "AL0 PAIRS " + " ".join(expected))
    check(record["pairs"] == expected and len(expected) == 44)
    check(lines[4].startswith("Research ended DONE: exit 0 ") and
          "0 both writable and executable" in lines[4])


if __name__ == "__main__":
    doc = json.loads((B / "profile0.json").read_bytes())
    lines = (B / "repeat.txt").read_text(encoding="ascii")
    elf = (B / "profile0.elf").read_bytes()
    blob = (B / "engine.bin").read_bytes()
    verify(doc, lines, elf, blob)
    for args in [(dict(doc, emulator_exit=1), lines, elf, blob),
                 (doc, lines.replace("3100", "3110"), elf, blob),
                 (doc, lines, elf[:-1], blob),
                 (doc, lines, elf, bytes(len(blob)))]:
        try:
            verify(*args)
        except ValueError:
            continue
        raise ValueError("accepted altered record")
    if "--rebuilt" in sys.argv:
        for name in ("engine.bin", "profile0.elf", "suite.bin"):
            key = {"engine.bin":"engine", "profile0.elf":"elf", "suite.bin":"suite"}[name]
            if hashlib.sha256((ROOT / "out" / name).read_bytes()).hexdigest() != doc[key]:
                raise ValueError("different build product", name)
    print("B0 receipt checks and four adverse cases passed")
