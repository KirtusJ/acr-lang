"""Compare exact outputs across predeclared, adverse and mutated cases."""
import sys
import struct
from pathlib import Path
from cases import cases, image, cell, word, MAX, NONE
import examples
import projections
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import model
from native import Engine


def mutations():
    for base in examples.assets().values():
        for i, b in enumerate(base):
            for j in range(256):
                if b != j:
                    yield base[:i] + bytes([j]) + base[i+1:]
        for i in range(len(base)):
            yield base[:i]
        yield base+b"\0"
    # A known trap before an invalid final opcode cannot escape validation.
    for i in range(256):
        yield image(cell(0x23), cell(i, 16, 255, 255, NONE))
    for op in range(256):
        yield image(cell(op), cell(0))


def basic(engine):
    for i, (title, buf, data, budget, want) in enumerate(cases(), 1):
        got = engine.run(buf, data, budget)
        if got != want:
            raise ValueError(i, title, got[:24].hex(), want[:24].hex())
    print("native predictions", i)
    # Oversized fields are checked without supplying oversized physical buffers.
    for n, m, err, pos in [(NONE, 0, 1, 0), (24, NONE, 12, 10), (0, NONE, 1, 0)]:
        got = engine.run(image(cell(0)), sizes=(n, m))
        if got != model.Result(err, pos).encode():
            raise ValueError("oversized mailbox field")
    for n in (256, 512, 1024, 2048):
        buf = image(*word(0, MAX), cell(5, 1), cell(0, 1), size=8)
        data = n.to_bytes(8, "little")
        if engine.run(buf, data) != model.Result(36, 32, 3).encode():
            raise ValueError("wrapped word access")


def compare(engine):
    ok = 0
    for i, buf in enumerate(mutations(), 1):
        data = bytes([37]) * min(256, int.from_bytes(buf[10:12], "little"))
        want = model.run(buf, data)
        if want.status == 0:
            ok += 1
        got = engine.run(buf, data, fill=i % 256)
        if got != want.encode():
            raise ValueError(i, buf.hex(), data.hex(), want, got[:24].hex())
    print("mutations, truncations and adverse forms", i, "successful results", ok)


if __name__ == "__main__":
    instance = Engine()
    basic(instance)
    projections.check(instance.run)
    compare(instance)
