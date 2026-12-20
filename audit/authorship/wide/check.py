"""Checks for the wide multiplication images mul256.emp and mul256_small.emp.

    python wide/check.py             default run, about one minute
    python wide/check.py --vectors   rewrite vectors.json
    python wide/check.py --mutate    add one-byte mutations of both images (short)

Reads the shipped bytes as data and never imports the generator.
tools/blocks.py is the machine. Python integers are the arithmetic oracle.
`ranges(...)` is a separate small interpreter over intervals, used to show
that no input can trap. No assert statements. Same result with and without
-O. Model evidence only: no engine runs any of this.
"""
import hashlib
import json
import random
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "tools"))
import blocks  # noqa: E402
import model   # noqa: E402

MAX, CAP, LIMB = (1 << 64) - 1, 1 << 20, (1 << 32) - 1
FULL = (1 << 256) - 1
MAN = json.loads((HERE / "manifest.json").read_text())
IMAGES = {name: (HERE / name).read_bytes() for name in sorted(MAN)}
FAIL, COUNT = [], {}


def note(key, n=1):
    COUNT[key] = COUNT.get(key, 0) + n


def fail(msg):
    FAIL.append(msg)
    if len(FAIL) <= 20:
        print("FAIL", msg)


def pair(a, b):
    return a.to_bytes(32, "little") + b.to_bytes(32, "little")


def expected(a, b):
    """(value, output) from Python integers."""
    return int(a * b > FULL), (a * b).to_bytes(64, "little")


# ------------------------------------------------------------------ operands

def limbs(*v):
    return sum((x & LIMB) << 32 * i for i, x in enumerate(v))


def edges():
    out = {0, 1, 2, 3, FULL, FULL - 1, FULL - 2}
    for k in (1, 15, 16, 31, 32, 33, 63, 64, 65, 95, 96, 127, 128, 129, 160, 191, 192, 223,
              224, 225, 254, 255):
        out |= {1 << k, (1 << k) - 1, (1 << k) + 1, FULL - (1 << k), FULL >> k << k}
    for i in range(8):                                   # one limb at its extremes
        out |= {LIMB << 32 * i, (LIMB - 1) << 32 * i, 1 << (32 * i + 31),
                FULL ^ LIMB << 32 * i, FULL ^ 1 << 32 * i}
    for i in range(4):                                   # one 64-bit word at its maximum
        out.add(MAX << 64 * i)
    for v in (1, 2, LIMB, LIMB - 1, 1 << 31, (1 << 31) - 1, (1 << 31) + 1, 1 << 16, 0x10001,
              0xFFFF0001, 0xFFFF, 0xAAAAAAAA, 0x55555555):
        out.add(limbs(*[v] * 8))                         # the same limb eight times
    out |= {limbs(LIMB, 0, LIMB, 0, LIMB, 0, LIMB, 0), limbs(0, LIMB, 0, LIMB, 0, LIMB, 0, LIMB),
            limbs(LIMB, 1, LIMB, 1, LIMB, 1, LIMB, 1), limbs(1, LIMB, 1, LIMB, 1, LIMB, 1, LIMB),
            limbs(1, 2, 3, 4, 5, 6, 7, 8), limbs(*range(LIMB, LIMB - 8, -1)),
            limbs(LIMB, LIMB, LIMB, LIMB), limbs(0, 0, 0, 0, LIMB, LIMB, LIMB, LIMB)}
    return sorted(out)


def boundary_pairs(rng):
    """Products just below, at and above 2^256, for the returned flag."""
    out = [(FULL, 1), (FULL, 2), (1 << 255, 2), ((1 << 255) - 1, 2), (1 << 255, 1), (0, FULL)]
    for k in range(1, 256, 5):
        out += [(1 << k, 1 << (256 - k)), (1 << k, (1 << (256 - k)) - 1),
                ((1 << k) - 1, 1 << (256 - k)), ((1 << k) + 1, (1 << (256 - k)) - 1)]
    for _ in range(150):
        x = rng.getrandbits(rng.randrange(2, 256)) | 1
        q = FULL // x
        out += [(x, q), (x, min(q + 1, FULL)), (q, x)]
    return out


def randoms(rng, n):
    out = []
    for i in range(n):
        if i % 3 == 0:
            a, b = rng.getrandbits(256), rng.getrandbits(256)
        elif i % 3 == 1:
            a, b = (rng.getrandbits(rng.randrange(1, 257)) for _ in range(2))
        else:                                            # limbs drawn from extremes
            a, b = (limbs(*[rng.choice((0, 1, LIMB, LIMB - 1, 1 << 31, rng.getrandbits(32)))
                            for _ in range(8)]) for _ in range(2))
        out.append((a, b))
    return out


# --------------------------------------------------------------------- tests

def static_checks():
    for name, raw in IMAGES.items():
        t = blocks.decode(raw)
        if isinstance(t, model.Result):
            fail("%s is rejected by the validator" % name)
            continue
        m = MAN[name]
        if (hashlib.sha256(raw).hexdigest(), len(raw), len(t.cells), t.bound, t.length, t.size) != (
                m["sha256"], m["bytes"], m["cells"], m["W"], 64, 64):
            fail("%s: manifest fields" % name)
        if raw[5] != 1 or any(c[0] in (0x23, 0x30, 0x31) for c in t.cells):
            fail("%s: unexpected profile or a REQUIRE, IF or ELSE cell" % name)
        note("images statically checked")


def one(name, a, b):
    r = blocks.run(IMAGES[name], pair(a, b))
    w = MAN[name]["W"]
    if (r.status, r.value, r.output, r.spent, r.bound) != (0, *expected(a, b), w, w):
        fail("%s: %x * %x gave status %d value %d" % (name, a, b, r.status, r.value))
        return False
    return True


def oracle_tests():
    rng = random.Random("emperor wide mul256")
    e = edges()
    sets = (("every pair of edge operands", [(a, b) for a in e for b in e]),
            ("products around 2^256", boundary_pairs(rng)),
            ("random and extreme-limb pairs", randoms(rng, 3000)))
    for name in IMAGES:
        for label, pairs in sets:
            if name.endswith("small.emp") and label.startswith("every"):
                pairs = pairs[::5]                       # the small image gets a fifth of them
            for a, b in pairs:
                one(name, a, b)
            note("%-18s %s" % (name, label), len(pairs))
    flags = [expected(a, b)[0] for a, b in sets[1][1]]
    if not (0 < sum(flags) < len(flags)):
        fail("boundary pairs do not exercise both flag values")
    print("edge operands: %d" % len(e))


def machine_edges():
    a, b = FULL, FULL - 1
    for name, raw in IMAGES.items():
        w = MAN[name]["W"]
        good = blocks.run(raw, pair(a, b), w)
        if (good.status, good.spent) != (0, w):
            fail("%s: exact budget" % name)
        for budget in (0, 1, w // 2, w - 1):
            r = blocks.run(raw, pair(a, b), budget)
            if (r.status, r.spent, r.value, r.output, r.bound) != (32, budget, 0, b"", w):
                fail("%s: budget %d published something" % (name, budget))
            note("short-budget requests")
        for data in (b"", pair(a, b)[:63], pair(a, b) + b"\0", bytes(32), bytes(128)):
            r = blocks.run(raw, data)
            if (r.status, r.offset, r.value, r.output) != (12, 10, 0, b""):
                fail("%s: input of %d bytes" % (name, len(data)))
            note("wrong-length requests")
        if blocks.run(raw, pair(a, b), CAP + 1).status != 13:
            fail("%s: budget above the cap" % name)


# ------------------------------------------------------------ interval run

class Unknown(Exception):
    pass


def ranges(raw, data=None):
    """Execute an image over intervals [lo, hi] of unsigned integers.

    With data=None every input word is the interval [0, 2^64-1], so one run
    covers every 64-byte input. With data given, every interval is a point
    and the run is an ordinary trace. Raises Unknown as soon as a trap cannot
    be excluded or the image leaves what this interpreter understands:
    constant addresses, constant shift counts and loop counts, no IF.
    Returns (steps, value interval, peak add/mul result, peak carry, output).
    """
    t = blocks.decode(raw)
    cells = t.cells
    r, b = [(0, 0)] * 16, [False] * 8
    mem, out = {}, bytearray(t.size)
    out_known, loops, pc, steps, peak, carry = True, [], 0, 0, 0, 0

    def point(v, what):
        if v[0] != v[1]:
            raise Unknown("%s is not a constant at cell %d" % (what, pc))
        return v[0]

    def fits(lo, hi):
        if lo < 0 or hi > MAX:
            raise Unknown("cell %d can leave the 64-bit range: [%d, %d]" % (pc, lo, hi))
        return lo, hi

    while True:
        op, x, y, z, k = cells[pc]
        steps += 1
        if op == 0x00:
            return steps, r[x], peak, carry, (bytes(out) if out_known else None)
        elif op == 0x01:
            r[x] = (k, k)
        elif op == 0x02:
            r[x] = r[y]
        elif op == 0x05:
            at = point(r[y], "input index")
            if at + 8 > t.length:
                raise Unknown("input read past the end at cell %d" % pc)
            if data is None:
                r[x] = (0, MAX)
            else:
                r[x] = (int.from_bytes(data[at:at + 8], "little"),) * 2
        elif op == 0x10:
            r[x] = fits(r[y][0] + r[z][0], r[y][1] + r[z][1])
            peak = max(peak, r[x][1])
        elif op == 0x11:
            r[x] = fits(r[y][0] - r[z][1], r[y][1] - r[z][0])
        elif op == 0x12:
            r[x] = fits(r[y][0] * r[z][0], r[y][1] * r[z][1])
            peak = max(peak, r[x][1])
        elif op == 0x15:
            if r[y][0] == r[y][1] and r[z][0] == r[z][1]:
                r[x] = (r[y][0] & r[z][0],) * 2
            else:
                r[x] = (0, min(r[y][1], r[z][1]))
        elif op == 0x16:
            if r[y][0] == r[y][1] and r[z][0] == r[z][1]:
                r[x] = (r[y][0] | r[z][0],) * 2
            else:
                r[x] = (max(r[y][0], r[z][0]), (1 << max(r[y][1], r[z][1]).bit_length()) - 1)
        elif op in (0x18, 0x19):
            s = point(r[z], "shift count")
            if s >= 64:
                raise Unknown("shift count %d at cell %d" % (s, pc))
            if op == 0x18:
                r[x] = fits(r[y][0] << s, r[y][1] << s)
            else:
                r[x] = (r[y][0] >> s, r[y][1] >> s)
                carry = max(carry, r[x][1]) if s == 32 else carry
        elif op == 0x21:
            b[x] = True if r[y][1] < r[z][0] else False if r[y][0] >= r[z][1] else None
        elif op == 0x22:
            if b[z] is None:
                r[x] = (min(r[x][0], r[y][0]), max(r[x][1], r[y][1]))
            elif b[z]:
                r[x] = r[y]
        elif op == 0x33:
            n = point(r[y], "loop count")
            if not 0 < n <= k:
                raise Unknown("loop count %d at cell %d" % (n, pc))
            loops.append([pc, n])
        elif op == 0x32 and x == 1:
            loops[-1][1] -= 1
            if loops[-1][1]:
                pc = loops[-1][0]
            else:
                loops.pop()
        elif op in (0x41, 0x43):
            at = point(r[y], "scratch index")
            if at + 8 > 2048 or any(abs(at - other) < 8 and other != at for other in mem):
                raise Unknown("scratch access at %d, cell %d" % (at, pc))
            if op == 0x41:
                r[x] = mem.get(at, (0, 0))
            else:
                mem[at] = r[x]
        elif op == 0x45:
            at = point(r[y], "output index")
            if at + 8 > t.size:
                raise Unknown("output write past the end at cell %d" % pc)
            if r[x][0] == r[x][1]:
                out[at:at + 8] = r[x][0].to_bytes(8, "little")
            else:
                out_known = False
        else:
            raise Unknown("no rule for op %02x at cell %d" % (op, pc))
        pc += 1


def range_tests():
    worst = pair(FULL, FULL)
    rng = random.Random("emperor wide trace")
    for name, raw in IMAGES.items():
        w = MAN[name]["W"]
        try:
            steps, value, peak, carry, _ = ranges(raw)
        except Unknown as e:
            fail("%s: a trap is not excluded: %s" % (name, e))
            continue
        if steps != w or value != (0, 1) or peak != MAX or carry != LIMB:
            fail("%s: interval run gave steps %d value %r" % (name, steps, value))
        print("%-17s every input: no trap possible, %d cells, add and multiply results "
              "at most 2^64-1, carries at most 2^32-1" % (name, steps))
        note("interval runs over every input")
        # The same interpreter on single inputs must equal the machine.
        for a, b in [(FULL, FULL), (0, 0), (1, FULL)] + randoms(rng, 60):
            steps, value, peak1, carry1, out = ranges(raw, pair(a, b))
            r = blocks.run(raw, pair(a, b))
            if (steps, value[0], value[1], out) != (r.spent, r.value, r.value, r.output):
                fail("%s: trace and machine differ" % name)
            note("traces compared with the machine")
        _, _, peak1, carry1, _ = ranges(raw, worst)
        if (peak1, carry1) != (MAX, LIMB):
            fail("%s: the bounds are not reached by the all-ones operands" % name)
    print("the largest operands reach both bounds exactly: 2^64-1 and 2^32-1")


# ------------------------------------------------------------------ mutation

def mutation():
    """+1 and -1 on every byte of every cell. A survivor is a mutant that the
    validator accepts and that answers a fixed battery of 76 pairs exactly
    like the original, in status, value, output, charge and W."""
    rng = random.Random("emperor wide mutation")
    e = edges()
    battery = [(FULL, FULL), (FULL, 1), (1, FULL), (1 << 128, 1 << 128), (0, FULL),
               (1 << 255, 2), (2, 1 << 255), ((1 << 255) - 1, 2)]
    battery += [(1 << k, 1 << (256 - k)) for k in range(32, 256, 32)]
    battery += [((1 << k) - 1, 1 << (256 - k)) for k in range(32, 256, 32)][:6]
    battery += [(rng.choice(e), rng.choice(e)) for _ in range(25)] + randoms(rng, 30)
    for name, raw in IMAGES.items():
        w = MAN[name]["W"]
        wanted = [(0, *expected(a, b), w, w) for a, b in battery]
        tally, where = {}, {}
        for pos in range(16, len(raw)):
            for delta in (1, 255):
                mut = bytearray(raw)
                mut[pos] = (mut[pos] + delta) & 0xFF
                mut = bytes(mut)
                if isinstance(blocks.decode(mut), model.Result):
                    how = "rejected by the validator"
                else:
                    how = "survived"
                    for (a, b), want in zip(battery, wanted):
                        r = blocks.run(mut, pair(a, b))
                        if (r.status, r.value, r.output, r.spent, r.bound) != want:
                            how = "wrong answer, trap, charge or W"
                            break
                    if how == "survived":
                        where.setdefault((pos - 16) // 8, []).append(
                            "%d%s" % (pos % 8, "+" if delta == 1 else "-"))
                tally[how] = tally.get(how, 0) + 1
        print("%s mutants: %s" % (name, json.dumps(tally, sort_keys=True)))
        print("  survivors by cell (byte and direction): %s" % json.dumps(
            {str(k): v for k, v in sorted(where.items())}))


# ------------------------------------------------------------------- vectors

def shape(r):
    return {"status": r.status, "offset": r.offset, "steps": r.spent,
            "size": len(r.output), "value": str(r.value), "bound": r.bound,
            "output": r.output.hex()}


def vectors():
    rng = random.Random("emperor wide vectors")
    e = edges()
    pairs = [(0, 0), (1, 1), (FULL, FULL), (FULL, 1), (1, FULL), (1 << 128, 1 << 128),
             ((1 << 128) - 1, (1 << 128) + 1), (1 << 255, 2), ((1 << 255) - 1, 2),
             (limbs(*[LIMB] * 4), limbs(0, 0, 0, 0, LIMB, LIMB, LIMB, LIMB)),
             (limbs(1, 2, 3, 4, 5, 6, 7, 8), limbs(*range(LIMB, LIMB - 8, -1)))]
    pairs += [(rng.choice(e), rng.choice(e)) for _ in range(12)] + randoms(rng, 9)
    doc = {}
    for name, raw in IMAGES.items():
        w = MAN[name]["W"]
        first = pair(*pairs[2])
        calls = [(pair(a, b), CAP) for a, b in pairs] + [
            (first, 0), (first, 1), (first, w - 1), (first, w), (first, CAP + 1),
            (first[:-1], CAP), (first + b"\0", CAP), (b"", 0)]
        doc[name] = [{"input": q.hex(), "budget": n, "result": shape(blocks.run(raw, q, n))}
                     for q, n in calls]
    return (json.dumps(doc, indent=0, sort_keys=True) + "\n").encode()


def main():
    args = sys.argv[1:]
    static_checks()
    if FAIL:
        print("FAILED: %d" % len(FAIL))
        return 1
    oracle_tests()
    machine_edges()
    range_tests()
    made = vectors()
    target = HERE / "vectors.json"
    if "--vectors" in args:
        if FAIL:
            print("vectors not written: checks failed")
        else:
            target.write_bytes(made)
    elif not target.is_file() or target.read_bytes() != made:
        fail("vectors.json is missing or stale")
    note("replay vectors", sum(len(v) for v in json.loads(made).values()))
    if "--mutate" in args:
        mutation()
    for key in sorted(COUNT):
        print("%8d  %s" % (COUNT[key], key))
    print("FAILED: %d" % len(FAIL) if FAIL else "all checks hold")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
