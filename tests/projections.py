"""Independent range and sequence oracles for the small Core examples."""
from pathlib import Path
from itertools import product
import sys
import struct
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import model


def prefix(r, p):
    # Neon's sequence oracle with strict adapter types.
    if any(type(x) is not int or not 0 <= x <= 255 for x in (r, p)):
        raise ValueError("expected two bytes")
    required = [i for i in range(1, 9) if r & (1 << (i-1))]
    passed = [i for i in range(1, 9) if p & (1 << (i-1))]
    if not {1, 5, 6}.issubset(required) or required[-1] > 6:
        return False
    return passed == required[:len(passed)]


def load(name):
    return (ROOT / "examples" / (name + ".acr")).read_bytes()


def pairs():
    for r, p in product(range(256), repeat=2):
        yield bytes([r, p]), int(prefix(r, p))


def check(evaluate):
    matches = 0
    buf = load("prefix")
    for data, want in pairs():
        obs = evaluate(buf, data, 22)
        if obs != struct.pack("<IIIIQ264x", 0, 0xffffffff, 22, 0, want):
            raise ValueError("prefix", data.hex(), obs[:24].hex(), want)
        matches += want
    buf = load("successor")
    failures = []
    for x in range(256):
        obs = evaluate(buf, bytes([x]), 7)
        if obs != struct.pack("<IIIIQ264x", 0, 0xffffffff, 7, 0, int(x+1 < 256)):
            raise ValueError("successor", x, obs[:24].hex())
        if obs[16] == 0:
            failures.append(x)
    if matches != 44 or failures != [255] or 254 in failures:
        raise ValueError(matches, failures)
    print("prefix", matches, "of 65536. successor counterexamples", failures)


if __name__ == "__main__":
    check(lambda *a: model.run(*a).encode())
