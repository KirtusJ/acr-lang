"""Tests for crc32_table.emp against the reference model in tools/blocks.py.

  python audit/checksum/check.py                  all sections, about two minutes
  python audit/checksum/check.py --skip-mutation  everything except section 8

The expected values do not come from build.py. They come from zlib, from a
bit-serial checksum written here, and from the unchanged library image
library/lib/crc32.emp run through the same model. The model is the only
executor used. Nothing is run on an engine.

Sections
  1  library images are byte-identical to their manifests, the program file
     equals the builder output
  2  static facts: header, bound, table constants, operations that can trap
  3  every count 0..250: value, step formula, agreement with the library image
  4  oversize counts: trap 37, nothing published
  5  adversarial inputs: ignored bytes, extreme values, single-bit sensitivity
  6  budgets and input lengths: every budget below the cost of one request
  7  long data carried across 250-byte windows, regular and irregular
  8  mutation: every byte of the image changed by +1 and by -1, bounded

Writes audit/checksum/evidence/report.json.
"""
from pathlib import Path
import hashlib
import json
import random
import struct
import sys
import zlib

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import blocks  # noqa: E402  reference model, read only

# Load the generator beside this file by path. A different module named
# "build" exists in tools/ and must not be imported in its place.
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("checksum_builder", HERE / "build.py")
builder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(builder)

CAP = 1 << 20
NONE = 0xFFFFFFFF
IMAGE = (HERE / "crc32_table.emp").read_bytes()
LIBRARY = (ROOT / "library" / "lib" / "crc32.emp").read_bytes()
TRAP_AT = 96                        # the REQUIRE cell
TRAP_STEPS = 11


def need(ok, *what):
    if not ok:
        raise SystemExit("FAILED: " + " ".join(str(w) for w in what))


def bit_serial(data, previous=0):
    """CRC-32 from its definition, one bit at a time."""
    c = (previous ^ NONE) & NONE
    for byte in data:
        c ^= byte
        for _ in range(8):
            c = (c >> 1) ^ (0xEDB88320 if c & 1 else 0)
    return c ^ NONE


def request(previous, n, body=b""):
    return struct.pack("<IH250s", previous, n, body)


def steps(n):
    return 70 + 84 * (n // 8) + 14 * (n % 8)


def observable(r):
    """The contract shared with the library image."""
    return r.status, r.value, len(r.output), r.output


def section1():
    count = 0
    for manifest in ("library/manifest.json", "library/stream/manifest.json"):
        doc = json.loads((ROOT / manifest).read_bytes())
        for name, info in doc["images"].items():
            data = ((ROOT / manifest).parent / name).read_bytes()
            need(hashlib.sha256(data).hexdigest() == info["sha256"], "library image changed", name)
            count += 1
    need(builder.TARGET == HERE / "crc32_table.emp" and builder.build() == IMAGE, "crc32_table.emp is not the builder output")
    return dict(library_images_unchanged=count, sha256=hashlib.sha256(IMAGE).hexdigest())


def section2():
    tree = blocks.decode(IMAGE)
    need(isinstance(tree, blocks.Tree), "image rejected", tree)
    need(tree.encode() == IMAGE, "re-encoding differs")
    need((IMAGE[5], tree.length, tree.size) == (1, 256, 0), "header")
    # The stored constants must be the checksum of each four-bit value.
    table = []
    for i in range(16):
        c = i
        for _ in range(4):
            c = (c >> 1) ^ (0xEDB88320 if c & 1 else 0)
        table.append(c)
    cells = tree.cells
    stored = {}
    for a, b, c in zip(cells, cells[1:], cells[2:]):
        if a[0] == 1 and b[0] == 1 and c[0] == 0x43 and c[1] == a[1] and c[2] == b[1]:
            stored[b[4]] = a[4]
    need(stored == {8 * i: table[i] for i in range(1, 16)}, "table constants")
    need(table[0] == 0, "entry zero")
    # Only these operations can trap. Each is bounded in README.md.
    ops = sorted({c[0] for c in cells})
    need(ops == [0x00, 0x01, 0x04, 0x05, 0x10, 0x15, 0x17, 0x18, 0x19, 0x21, 0x23, 0x32, 0x33, 0x41, 0x43],
         "operation inventory", [hex(o) for o in ops])
    repeats = [(c[2], c[4]) for c in cells if c[0] == 0x33]
    need(repeats == [(6, 31), (7, 7)], "loop limits")
    requires = [16 + 8 * i for i, c in enumerate(cells) if c[0] == 0x23]
    need(requires == [TRAP_AT], "one REQUIRE")
    lib = blocks.decode(LIBRARY)
    return dict(cells=len(cells), bytes=len(IMAGE), bound=tree.bound, library_cells=len(lib.cells),
                library_bytes=len(LIBRARY), library_bound=lib.bound)


def section3(rng, bound):
    runs = 0
    for n in range(251):
        for k in range(3):
            previous = (0, NONE, rng.getrandbits(32))[k]
            body = rng.randbytes(250)
            data = request(previous, n, body)
            r = blocks.run(IMAGE, data)
            want = zlib.crc32(body[:n], previous)
            need(want == bit_serial(body[:n], previous), "oracles disagree")
            need((r.status, r.offset, r.value, r.output, r.bound) == (0, NONE, want, b"", bound), "value", n, k)
            need(r.spent == steps(n), "step formula", n, r.spent)
            need(observable(blocks.run(LIBRARY, data)) == observable(r), "library image differs", n)
            runs += 1
    return dict(requests=runs, counts="0..250, three previous values each")


def section4(rng, bound):
    counts = set(range(251, 1024)) | {65535, 65534, 32768, 32767, 256, 506, 0x0100, 0x01FA, 0xFA00, 0xFF00}
    counts |= {(1 << b) + d for b in range(8, 16) for d in (-1, 0, 1)} - {255, 65536}
    counts |= {rng.randrange(251, 65536) for _ in range(1500)}
    counts = sorted(c for c in counts if 250 < c < 65536)
    for i, n in enumerate(counts):
        data = request(rng.getrandbits(32), n, rng.randbytes(250))
        r = blocks.run(IMAGE, data)
        need((r.status, r.offset, r.spent, r.value, r.output, r.bound) == (37, TRAP_AT, TRAP_STEPS, 0, b"", bound),
             "oversize count", n, r)
        if i % 16 == 0:
            need(observable(blocks.run(LIBRARY, data)) == observable(r), "library image differs", n)
    return dict(requests=len(counts), lowest=counts[0], highest=counts[-1])


def section5(rng):
    runs = 0
    # Bytes beyond the count must not matter, including inside the last word.
    for n in (0, 1, 7, 8, 9, 15, 16, 17, 63, 64, 65, 241, 247, 248, 249, 250):
        body = rng.randbytes(250)
        base = blocks.run(IMAGE, request(7, n, body))
        for junk in (bytes(250 - n), b"\xff" * (250 - n), rng.randbytes(250 - n)):
            r = blocks.run(IMAGE, request(7, n, body[:n] + junk))
            need((r.status, r.value, r.spent) == (base.status, base.value, base.spent), "ignored bytes", n)
            runs += 1
    # Extreme contents.
    for fill in (0x00, 0xFF, 0x80, 0x7F, 0x0F, 0xF0):
        for previous in (0, NONE, 0x80000000, 1):
            for n in (1, 8, 250):
                body = bytes([fill]) * 250
                r = blocks.run(IMAGE, request(previous, n, body))
                need((r.status, r.value) == (0, zlib.crc32(body[:n], previous)), "extreme", fill, previous, n)
                runs += 1
    # The published check value.
    r = blocks.run(IMAGE, request(0, 9, b"123456789"))
    need(r.value == 0xCBF43926, "check value")
    # A CRC detects every single-bit error. Flip each covered bit and each
    # bit of the previous value. Flips beyond the count must change nothing.
    n = 19
    body = rng.randbytes(250)
    data = bytearray(request(0x12345678, n, body))
    base = blocks.run(IMAGE, bytes(data)).value
    for bit in list(range(32)) + list(range(48, 48 + 8 * n)):
        flipped = bytearray(data)
        flipped[bit // 8] ^= 1 << (bit % 8)
        v = blocks.run(IMAGE, bytes(flipped))
        want = zlib.crc32(bytes(flipped[6:6 + n]), int.from_bytes(flipped[:4], "little"))
        # A flip in the previous value can equal a flip in the first data
        # bytes, so values are compared with the oracle and with the base only.
        need(v.status == 0 and v.value == want and v.value != base, "single-bit change not reflected", bit)
        runs += 1
    for bit in range(48 + 8 * n, 2048, 13):
        flipped = bytearray(data)
        flipped[bit // 8] ^= 1 << (bit % 8)
        need(blocks.run(IMAGE, bytes(flipped)).value == base, "uncovered bit mattered", bit)
        runs += 1
    return dict(requests=runs + 1)


def section6(rng, bound):
    runs = 0
    body = rng.randbytes(250)
    for n in (0, 9, 250):
        data = request(3, n, body)
        full = blocks.run(IMAGE, data)
        need(full.spent == steps(n), "cost")
        budgets = range(full.spent) if n == 9 else (0, 1, TRAP_STEPS, full.spent - 1)
        for budget in budgets:
            r = blocks.run(IMAGE, data, budget)
            need((r.status, r.spent, r.value, r.output, r.bound) == (32, budget, 0, b"", bound), "budget stop", n, budget)
            need(16 <= r.offset < len(IMAGE) and r.offset % 8 == 0, "stop offset")
            runs += 1
        for budget in (full.spent, full.spent + 1, bound, CAP):
            need(blocks.run(IMAGE, data, budget) == full, "sufficient budget", n, budget)
            runs += 1
        need(observable(blocks.run(IMAGE, data, CAP + 1)) == (13, 0, 0, b""), "budget above the limit")
        runs += 1
    need(blocks.run(IMAGE, request(0, 0), 0).offset == 16, "preflight offset")
    for size in (0, 1, 6, 255, 257):
        for img in (IMAGE, LIBRARY):
            r = blocks.run(img, bytes(size))
            need((r.status, r.offset, r.spent) == (12, 10, 0), "input length", size)
        runs += 1
    return dict(requests=runs)


def chain(img, data, sizes):
    value = spent = calls = at = 0
    for n in sizes:
        r = blocks.run(img, request(value, n, data[at:at + n]))
        need(r.status == 0, "chained call failed")
        value, spent, calls, at = r.value, spent + r.spent, calls + 1, at + n
    need(at == len(data), "chain did not cover the data")
    return value, spent, calls


def windows(total):
    return [250] * (total // 250) + ([total % 250] if total % 250 or total == 0 else [])


def section7(rng):
    rows = []
    for total in (0, 1, 249, 250, 251, 499, 500, 4097, 65537, 1048579):
        data = rng.randbytes(total)
        sizes = windows(total)
        value, spent, calls = chain(IMAGE, data, sizes)
        need(value == zlib.crc32(data), "long data", total)
        need(spent == sum(steps(n) for n in sizes), "long data cost", total)
        row = dict(bytes=total, calls=calls, steps=spent)
        if total <= 4097:
            lib_value, lib_spent, _ = chain(LIBRARY, data, sizes)
            need(lib_value == value and lib_spent == sum(26 + 51 * n for n in sizes), "library chain", total)
            row["library_steps"] = lib_spent
        else:
            row["library_steps_by_formula"] = sum(26 + 51 * n for n in sizes)
        rows.append(row)
    # Irregular windows, including empty ones.
    data = rng.randbytes(20000)
    sizes, left = [], len(data)
    while left:
        n = min(left, rng.choice((0, 1, 7, 8, 9, 250, rng.randrange(251))))
        sizes.append(n)
        left -= n
    value, spent, calls = chain(IMAGE, data, sizes)
    need(value == zlib.crc32(data), "irregular windows")
    return dict(regular=rows, irregular=dict(bytes=len(data), calls=calls, steps=spent))


def battery(rng):
    rows = []
    for previous, n, body in (
            (0, 0, b""), (NONE, 1, b"\x00"), (0x12345678, 7, rng.randbytes(7)), (1, 8, rng.randbytes(8)),
            (0x80000000, 9, rng.randbytes(9)), (0, 16, rng.randbytes(16)), (5, 23, rng.randbytes(23)),
            (0xDEADBEEF, 250, rng.randbytes(250)), (0, 250, b"\xff" * 250), (0, 249, rng.randbytes(250)),
            (0, 9, b"123456789"), (9, 251, rng.randbytes(250)), (9, 261, rng.randbytes(250)),
            (9, 0xFA00, rng.randbytes(250)), (9, 65535, b"\xff" * 250)):
        data = request(previous, n, body)
        want = (0, zlib.crc32(body[:n], previous), 0, b"") if n <= 250 else (37, 0, 0, b"")
        rows.append((data, want, steps(n) if n <= 250 else TRAP_STEPS))
    return rows


def section8(rng, bound):
    """At most 2 * len(IMAGE) mutants, 15 requests each, each run capped at
    the original bound in steps."""
    tests = battery(rng)
    for data, want, cost in tests:
        r = blocks.run(IMAGE, data, bound)
        need(observable(r) == want and r.spent == cost, "battery on the original")
    tally = dict(rejected=0, wrong=0, cost_only=0, survived=0)
    by_region = {"header": dict(tally), "cells": dict(tally)}
    cost_only, survived = [], []
    for at in range(len(IMAGE)):
        for delta in (1, -1):
            mutant = IMAGE[:at] + bytes([(IMAGE[at] + delta) & 255]) + IMAGE[at + 1:]
            region = by_region["header" if at < 16 else "cells"]
            tree = blocks.decode(mutant)
            if not isinstance(tree, blocks.Tree):
                region["rejected"] += 1
                continue
            verdict = "survived" if tree.bound == bound else "cost_only"
            for data, want, cost in tests:
                r = blocks.run(mutant, data, bound)
                if observable(r) != want:
                    verdict = "wrong"
                    break
                if r.spent != cost:
                    verdict = "cost_only"
            region[verdict] += 1
            if verdict == "cost_only":
                cost_only.append([at, delta])
            elif verdict == "survived":
                survived.append([at, delta])
    return dict(mutants=2 * len(IMAGE), requests_per_mutant=len(tests), step_cap=bound,
                by_region=by_region, cost_only=cost_only, survived=survived)


def main():
    skip = sys.argv[1:] == ["--skip-mutation"]
    need(skip or not sys.argv[1:], "usage: check.py [--skip-mutation]")
    rng = random.Random(20261219)
    report = {}
    report["1 files"] = section1()
    print("1 files", report["1 files"], flush=True)
    report["2 static"] = s2 = section2()
    print("2 static", s2, flush=True)
    bound = s2["bound"]
    for label, fn, args in (("3 counts", section3, (rng, bound)), ("4 oversize", section4, (rng, bound)),
                            ("5 adversarial", section5, (rng,)), ("6 budgets", section6, (rng, bound)),
                            ("7 long data", section7, (rng,))):
        report[label] = fn(*args)
        print(label, report[label], flush=True)
    if not skip:
        report["8 mutation"] = m = section8(rng, bound)
        print("8 mutation", {k: v for k, v in m.items() if k not in ("cost_only", "survived")}, flush=True)
        print("  cost only", m["cost_only"])
        print("  survived ", m["survived"])
        (HERE / "evidence").mkdir(exist_ok=True)
        (HERE / "evidence" / "report.json").write_text(json.dumps(report, indent=1) + "\n",
                                                        encoding="ascii", newline="\n")
    print("all sections passed" + (" (mutation skipped, report not written)" if skip else ""))


if __name__ == "__main__":
    main()
