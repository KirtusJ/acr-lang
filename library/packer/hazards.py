"""Supplemental hazard checks for the Emperor packer (pack.emp).

    python library/packer/hazards.py          about one minute
    python library/packer/hazards.py --full   exhaustive block skeletons one record longer

Separate from check.py and deliberately different in method. Nothing here
uses check.py's reference function. The judges are:

  * tools/blocks.py: the validator's verdict on raw images, and execution of
    packed images under the model;
  * Python integers, for what an immediate record is supposed to MEAN;
  * a few literal expectations taken from the README.

Reads pack.emp as data. Writes nothing. No assert statements, same result
with and without -O. Model evidence only: no engine runs any of this.
"""
import itertools
import random
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import blocks  # noqa: E402
import model   # noqa: E402

MAX, CAP, TAG = (1 << 64) - 1, 1 << 20, 0xE1
PACK = (HERE / "pack.emp").read_bytes()
FAIL, COUNT, SPENT = [], {}, [1 << 30, 0]

IF, ELSE, END, ENDR = (0x30, 0, 0, 0, 0), (0x31, 0, 0, 0, 0), (0x32, 0, 0, 0, 0), (0x32, 1, 0, 0, 0)
ONE = (0x01, 1, 0, 0, 1)


def REP(k, y=1):
    return (0x33, 0, y, 0, k)


def note(key, n=1):
    COUNT[key] = COUNT.get(key, 0) + n


def fail(msg):
    FAIL.append(msg)
    if len(FAIL) <= 20:
        print("FAIL", msg)


def request(profile, length, out, ret, temp, records, pad=b""):
    head = struct.pack("<BBHHBB", TAG, profile, length, out, len(records), ret << 4 | temp)
    return (head + b"".join(struct.pack("<BBBBI", *r) for r in records) + pad).ljust(256, b"\0")


def image(profile, length, out, cells):
    return struct.pack("<4sBBHHHHH", model.MAGIC, 1, profile, 0, len(cells), length,
                       out, 0) + b"".join(struct.pack("<BBBBI", *c) for c in cells)


def pack(req):
    """(image or None, refusal code, record index). Checks the result shape."""
    r = blocks.run(PACK, req)
    if r.status:
        fail("the packer trapped with status %d on %s" % (r.status, req[:32].hex()))
        return None, -1, -1
    SPENT[0], SPENT[1] = min(SPENT[0], r.spent), max(SPENT[1], r.spent)
    if r.spent > r.bound:
        fail("charged more than W")
    if r.value > 256:
        if any(r.output):
            fail("a refusal published bytes")
        return None, r.value >> 32, r.value >> 16 & 0xFFFF
    if any(r.output[r.value:]):
        fail("nonzero tail after the image")
    return r.output[:r.value], 0, 0


def valid(raw):
    return not isinstance(blocks.decode(raw), model.Result)


def plain_agrees(cells, profile=1, length=8, out=8, ret=0):
    """Plain records only: the packer must accept exactly when the validator
    accepts the hand-built image, and then return those bytes."""
    want = image(profile, length, out, list(cells) + [(0, ret, 0, 0, 0)])
    got, code, _ = pack(request(profile, length, out, ret, 15, cells))
    ok = valid(want)
    if ok != (got is not None) or (ok and got != want):
        fail("plain records and validator disagree (code %d): %r" % (code, cells))
    return ok, code


# ------------------------------------------------- 1. block structure, exhaustive

def skeletons(depth):
    """Every sequence of up to `depth` records over seven control shapes,
    then a fixed sample of longer ones."""
    big = REP(CAP // 2 - 1)          # two of these, or one with two cells inside, cross the cap
    alphabet = (IF, ELSE, END, ENDR, REP(3), ONE, big)
    for n in range(depth + 1):
        for recs in itertools.product(alphabet, repeat=n):
            ok, _ = plain_agrees(recs)
            note("1. exhaustive block skeletons")
            note("1.   of which accepted by both", int(ok))
    rng = random.Random("emperor packer hazards skeletons")
    for _ in range(2500):
        ok, _ = plain_agrees([rng.choice(alphabet) for _ in range(rng.randrange(depth + 1, 13))])
        note("1. sampled longer skeletons")
        note("1.   of which accepted by both", int(ok))


# ------------------------------------------------- 2. cost boundary, validator-located

def template(rng):
    """A balanced random nest of at most 28 cells with one marked REPEAT."""
    cells, stack = [], []
    size = rng.randrange(3, 27)
    while len(cells) + len(stack) < size:
        roll = rng.random()
        if roll < 0.28 and len(stack) < 14 and len(cells) + len(stack) + 2 <= size:
            if rng.random() < 0.65:
                stack.append([1, False])
                cells.append(REP(rng.choice((1, 2, 3, 5, 17, 40)), rng.randrange(16)))
            else:
                stack.append([0, False])
                cells.append((0x30, rng.randrange(8), 0, 0, 0))
        elif roll < 0.38 and stack and stack[-1] == [0, False] and len(cells) + len(stack) < size:
            stack[-1][1] = True
            cells.append(ELSE)
        elif roll < 0.62 and stack:
            cells.append(ENDR if stack.pop()[0] else END)
        else:
            cells.append(rng.choice((ONE, (0x10, 2, 2, 3, 0), (0x23, 0, 0, 0, 0))))
    while stack:
        cells.append(ENDR if stack.pop()[0] else END)
    loops = [i for i, c in enumerate(cells) if c[0] == 0x33]
    return cells, (rng.choice(loops) if loops else None)


def cost_boundaries(n=260):
    rng = random.Random("emperor packer hazards cost")
    done = 0
    while done < n:
        cells, at = template(rng)
        if at is None:
            continue
        done += 1
        put = lambda k: cells[:at] + [REP(k, cells[at][2])] + cells[at + 1:]  # noqa: E731
        ok_at = lambda k: valid(image(1, 8, 8, put(k) + [(0, 0, 0, 0, 0)]))   # noqa: E731
        lo, hi = 0, CAP + 1                      # largest limit the validator accepts
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (mid, hi) if ok_at(mid) else (lo, mid)
        if 0 < lo < CAP:
            note("2.   of which with the boundary strictly inside 1..2^20")
        for k in sorted({max(lo - 1, 1), max(lo, 1), min(lo + 1, CAP), min(lo + 2, CAP)}):
            plain_agrees(put(k))
            note("2. cost-boundary requests")
        # One more ordinary cell at a random place, at the last accepted limit:
        # the validator may now reject at a cell that is not an END.
        if lo:
            grown = put(lo)
            grown.insert(rng.randrange(len(grown) + 1), ONE)
            plain_agrees(grown)
            note("2. cost-boundary requests")
    # The delayed case in its smallest form. The validator rejects at the ONE.
    for recs, code, rec in (([REP(CAP - 1), ENDR, ONE], 23, 3),
                            ([REP(CAP - 3), ENDR, ONE], 0, 0),
                            ([IF, REP(CAP - 1), ENDR, ONE, END], 23, 4),
                            ([REP(1), REP(CAP - 2), ENDR, ONE, ENDR], 23, 4),
                            ([IF, REP(CAP - 1), ENDR, ONE], 30, 4)):
        plain_agrees(recs)
        got = pack(request(1, 8, 8, 0, 15, recs))
        if got[1:] != (code, rec):
            fail("late cost refusal: got code %d record %d for %r" % (got[1], got[2], recs))
        note("2. late cost refusals pinned")


# ------------------------------------------------- 3. what an immediate record means

def arith(op, a, c):
    """(status, value) of one arithmetic cell over mathematical integers."""
    if op in (0x13, 0x14) and c == 0:
        return 34, 0
    if op in (0x18, 0x19) and c >= 64:
        return 35, 0
    v = {0x10: a + c, 0x11: a - c, 0x12: a * c, 0x13: a // c if c else 0,
         0x14: a % c if c else 0, 0x15: a & c, 0x16: a | c, 0x17: a ^ c,
         0x18: a << min(c, 64), 0x19: a >> min(c, 64)}[op]
    return (0, v) if 0 <= v <= MAX else (33, 0)


def meaning():
    rng = random.Random("emperor packer hazards meaning")
    wide = [0, 1, 2, 63, 64, 65, 255, 256, (1 << 32) - 1, 1 << 32, (1 << 63) - 1, 1 << 63,
            MAX - 1, MAX] + [rng.getrandbits(rng.randrange(1, 65)) for _ in range(6)]
    small = [0, 1, 2, 3, 63, 64, 255, 1 << 31, (1 << 32) - 1] + [rng.getrandbits(32) for _ in range(3)]
    get = [(0x01, 0, 0, 0, 0), (0x05, 1, 0, 0, 0)]          # r1 = the input word, plain cells

    def run(raw, data=b""):
        r = blocks.run(raw, data)
        return r.status, r.value, r.output

    for temp in (9, 2):                                     # 2: the destination is T
        for k in small:
            for op in range(0x10, 0x1A):                    # r2 = r1 <op> k
                raw = pack(request(1, 8, 0, 2, temp, get + [(op | 0x80, 2, 1, 0, k)]))[0]
                seen = pack(request(1, 8, 0, temp, temp, get + [(op | 0x80, 3, 1, 0, k)]))[0]
                for a in wide:
                    status, v = arith(op, a, k)
                    data = struct.pack("<Q", a)
                    if raw is None or run(raw, data)[:2] != (status, v):
                        fail("meaning of %02x with %d and %d" % (op | 0x80, a, k))
                    if seen is None or run(seen, data)[:2] != (status, 0 if status else k):
                        fail("T after %02x is not the immediate" % (op | 0x80))
                    note("3. immediate meaning: arithmetic", 2)
            for op in (0x20, 0x21):                         # r6 = 1 if r1 <cmp> k
                raw = pack(request(1, 8, 0, 6, temp, get + [
                    (op | 0x80, 3, 1, 0, k), (0x01, 4, 0, 0, 1), (0x22, 6, 4, 3, 0)]))[0]
                for a in wide + [k, k + 1, max(k, 1) - 1]:
                    want = int(a == k if op == 0x20 else a < k)
                    if raw is None or run(raw, struct.pack("<Q", a))[:2] != (0, want):
                        fail("meaning of %02x with %d and %d" % (op | 0x80, a, k))
                    note("3. immediate meaning: comparison")
    data = bytes(rng.randrange(1, 256) for _ in range(16))
    for k in list(range(18)) + [255, 256, 1 << 31, (1 << 32) - 1]:   # input loads at k
        for op, width in ((0x04, 1), (0x05, 8)):
            raw = pack(request(0, 16, 0, 7, 7, [(op | 0x80, 7, 0, 0, k)]))[0]
            want = (0, int.from_bytes(data[k:k + width], "little")) if k + width <= 16 else (36, 0)
            if raw is None or run(raw, data)[:2] != want:
                fail("meaning of %02x at %d" % (op | 0x80, k))
            note("3. immediate meaning: loads and stores")
    for k in (0, 1, 7, 8, 1000, 2039, 2040, 2041, 2047, 2048, (1 << 32) - 1):
        for value in (0, 1, 255, 256, 0x0123456789ABCDEF, MAX):
            lo, hi = value & 0xFFFFFFFF, value >> 32
            val = [(0x01, 1, 0, 0, lo), (0x03, 1, 1, 0, hi)]          # r1 = value, plain
            at = [(0x01, 0, 0, 0, k)]                                 # r0 = k, plain
            for width, store, load in ((1, 0x42, 0x40), (8, 0x43, 0x41)):
                fits = k + width <= 2048
                stored = (36, 0) if not fits else (33, 0) if value >> 8 * width else (0, value)
                # immediate store, plain read back
                raw = pack(request(1, 0, 0, 2, 9, val + [(store | 0x80, 1, 0, 0, k)] + at + [(load, 2, 0, 0, 0)]))[0]
                if raw is None or run(raw)[:2] != stored:
                    fail("meaning of %02x at %d" % (store | 0x80, k))
                # plain store, immediate read back
                raw = pack(request(1, 0, 0, 2, 9, val + at + [(store, 1, 0, 0, 0), (load | 0x80, 2, 0, 0, k)]))[0]
                if raw is None or run(raw)[:2] != stored:
                    fail("meaning of %02x at %d" % (load | 0x80, k))
                note("3. immediate meaning: loads and stores", 2)
            for width, op in ((1, 0x44), (8, 0x45)):                  # staged output at k
                raw = pack(request(1, 0, 16, 2, 9, val + [(op | 0x80, 1, 0, 0, k)]))[0]
                if k + width > 16:
                    want = (36, 0, b"")
                elif value >> 8 * width:
                    want = (33, 0, b"")
                else:
                    want = (0, 0, (bytes(k) + value.to_bytes(width, "little")).ljust(16, b"\0"))
                if raw is None or run(raw) != want:
                    fail("meaning of %02x at %d" % (op | 0x80, k))
                note("3. immediate meaning: loads and stores")
    for k in small:                                                   # select: r2 = k if b5
        for flag in (0, 1):
            raw = pack(request(0, 0, 0, 2, 9, [(0x01, 2, 0, 0, 77), (0x20 + flag, 5, 2, 2, 0),
                                               (0xA2, 2, 0, 5, k)]))[0]
            if raw is None or run(raw)[:2] != (0, 77 if flag else k):
                fail("meaning of a2 with %d" % k)
            note("3. immediate meaning: select and REPEAT")
    for k in list(range(1, 40)) + [1000, 4093]:                       # REPEAT k runs k times
        raw = pack(request(1, 0, 0, 2, 9, [(0x01, 3, 0, 0, 1), (0xB3, 0, 0, 0, k),
                                           (0x10, 2, 2, 3, 0), (0x01, 9, 0, 0, 0), ENDR]))[0]
        r = blocks.run(raw) if raw else None
        if r is None or (r.status, r.value, r.spent, r.bound) != (0, k, 4 + 3 * k, 4 + 3 * k):
            fail("meaning of b3 with %d" % k)
        note("3. immediate meaning: select and REPEAT")


# ------------------------------------------------- 4. the temp register, as documented

def temp_register():
    def value(ret, temp, records, profile=1):
        raw = pack(request(profile, 0, 0, ret, temp, records))[0]
        r = blocks.run(raw) if raw else None
        return None if r is None or r.status else r.value

    cases = (
        # DOCUMENTED LOSS: r1 = 7 is kept in T and silently replaced by a later immediate.
        ("a value kept in T is lost across records", 1, 1, [(0x01, 1, 0, 0, 7), (0x90, 2, 0, 0, 5)], 5),
        ("the same program with a free T keeps it", 1, 9, [(0x01, 1, 0, 0, 7), (0x90, 2, 0, 0, 5)], 7),
        ("destination may be T", 4, 4, [(0x01, 1, 0, 0, 7), (0x90, 4, 1, 0, 5)], 12),
        ("load form does not touch T", 9, 9, [(0x01, 9, 0, 0, 7), (0xC0, 2, 0, 0, 100)], 7),
        ("T reloaded on every pass of a loop", 2, 9, [
            (0xB3, 0, 0, 0, 5), (0x90, 2, 2, 0, 3), (0x01, 9, 0, 0, 0), ENDR], 15),
        ("REPEAT reads its count once", 2, 9, [
            (0x01, 3, 0, 0, 1), (0xB3, 0, 0, 0, 6), (0x10, 2, 2, 3, 0), (0x01, 9, 0, 0, 0), ENDR], 6),
    )
    for label, ret, temp, records, want in cases:
        got = value(ret, temp, records)
        if got != want:
            fail("temp register: %s (got %r, want %d)" % (label, got, want))
        note("4. temp register behaviours pinned")
    for temp in range(16):                       # the two refused shapes, for every T
        for rec, code in (((0x90, 0 if temp else 1, temp, 0, 1), 18), ((0xA2, temp, 0, 0, 1), 18),
                          ((0xC3, temp, 0, 0, 1), 18), ((0x90, temp, (temp + 1) % 16, 0, 1), 0),
                          ((0x85, temp, 0, 0, 0), 0), ((0xB3, 0, 0, 0, 1), 30)):
            got = pack(request(1, 8, 8, 0, temp, [rec]))
            if got[1] != code:
                fail("temp register: record %r with T=%d gave code %d" % (rec, temp, got[1]))
            note("4. temp register behaviours pinned")


# ------------------------------------------------- 5. end of list and request edges

def edges():
    tail = lambda n: bytes(247 - 8 * n) + b"\x01"       # noqa: E731  last byte of the request
    for recs, pad, want in (
            ([IF], b"", (30, 1)), ([IF], tail(1), (31, 30)),
            ([REP(CAP - 1), ENDR, ONE], tail(3), (31, 30)),
            ([REP(CAP - 1), ENDR, ONE], b"\0\0\0\0\0\0\0\x80", (31, 3)),
            ([IF, REP(CAP - 1), ENDR, ONE], b"", (30, 4)),
            ([ELSE, ONE], tail(2), (21, 0)), ([], tail(0), (31, 30)), ([], b"\x01", (31, 0))):
        got = pack(request(1, 8, 8, 0, 15, recs, pad))
        if got[1:] != want:
            fail("end of list: %r gave code %d record %d" % (recs, got[1], got[2]))
        note("5. end-of-list precedence pinned")
    good = request(1, 8, 8, 0, 15, [ONE])
    for data in (b"", good[:255], good + b"\0", good + good):
        r = blocks.run(PACK, data)
        if (r.status, r.value, r.output) != (12, 0, b""):
            fail("request of %d bytes was not refused by the machine" % len(data))
        note("5. wrong-length requests")
    rng = random.Random("emperor packer hazards noise")
    for i in range(1500):                        # noise behind a plausible header
        req = bytearray(rng.getrandbits(8) for _ in range(256))
        req[0], req[1], req[3], req[5] = TAG, rng.randrange(2), 0, 0
        if req[1] == 0:
            req[4] = 0
        req[6] = rng.choice((0, 1, 2, 3, 29))
        if i % 3:
            req[8 + 8 * req[6]:] = bytes(248 - 8 * req[6])
        if i % 2:                                # make most opcode bytes real ones
            for j in range(req[6]):
                req[8 + 8 * j] = rng.choice(sorted(blocks.SHAPE)) | rng.choice((0, 0, 0x80))
                for f in (1, 2, 3):
                    req[8 + 8 * j + f] = rng.choice((0, 0, 1, 7, 8, 15, 16, rng.getrandbits(8)))
        raw, code, _ = pack(bytes(req))
        note("5. noise requests")
        if raw is None:
            continue
        t = blocks.decode(raw)
        if isinstance(t, model.Result) or (raw[5], raw[10:14]) != (req[1], bytes(req[2:6])):
            fail("noise request produced an image the validator rejects")
        note("5.   of which packed and accepted by the validator")


# ------------------------------------------------- 6. packed images are fixed points

def fixed_points(n=700):
    """Random programs with immediate records. Whatever the packer emits must
    pass the validator, and its cells sent back as plain records must
    reproduce it byte for byte."""
    rng = random.Random("emperor packer hazards fixed point")
    imm = sorted(set(range(0x10, 0x1A)) | {0x04, 0x05, 0x20, 0x21, 0x22, 0x33, 0x40, 0x41,
                                           0x42, 0x43, 0x44, 0x45})
    ops = sorted(set(blocks.SHAPE) - {0, 0x31, 0x32})
    for _ in range(n):
        profile, temp, recs, opened = rng.randrange(4) > 0, rng.randrange(16), [], []
        for _ in range(rng.randrange(1, 18)):
            if opened and rng.random() < 0.25:
                kind = opened.pop()
                if kind == 0x30 and rng.random() < 0.3:
                    recs.append(ELSE)
                recs.append(ENDR if kind == 0x33 else END)
                continue
            op = rng.choice(ops)
            stop = blocks.SHAPE[op]
            x, y, z = (rng.randrange(min(16, s + (rng.random() < 0.03))) for s in stop[:3])
            k = rng.choice((1, 2, 9)) if op == 0x33 else rng.getrandbits(32) if stop[3] > 1 else 0
            if op in imm and rng.random() < 0.5:
                k = rng.choice((0, 1, 5, 300, CAP, rng.getrandbits(32)))
                x, y, z = (x, y, 0) if op < 0x22 and op >= 0x10 else (x, 0, z)
                if op == 0x33:
                    x = z = 0
                op |= 0x80
            if op & 0x7F in (0x30, 0x33):
                opened.append(op & 0x7F)
            recs.append((op, x, y, z, k))
        recs += [ENDR if kind == 0x33 else END for kind in reversed(opened)]
        if len(recs) > 29:
            continue
        length, out, ret = rng.choice((0, 8, 256)), rng.choice((0, 8, 256)) * profile, rng.randrange(16)
        raw, code, _ = pack(request(int(profile), length, out, ret, temp, recs))
        note("6. random programs with immediate records")
        if raw is None:
            continue
        t = blocks.decode(raw)
        if isinstance(t, model.Result):
            fail("emitted image rejected by the validator: %r" % (recs,))
            continue
        again = pack(request(int(profile), length, out, ret, (temp + 1) % 16, list(t.cells[:-1])))[0]
        if again != raw or t.cells[-1] != (0, ret, 0, 0, 0):
            fail("emitted image is not a fixed point: %r" % (recs,))
        want = sum(2 if r[0] & 0x80 else 1 for r in recs) + 1
        if len(t.cells) != want:
            fail("cell count %d, expected %d" % (len(t.cells), want))
        note("6.   of which packed, validated and reproduced from their own cells")


# ------------------------------------------------- 7. the shipped targets' budgets

def target_budgets():
    """The README table gives W for the three profile 1 targets and says each
    call is charged exactly W. Checked on the shipped target bytes."""
    rng = random.Random("emperor packer hazards targets")
    inputs = [0, 1, MAX, 1 << 63] + [rng.getrandbits(rng.randrange(1, 65)) for _ in range(60)]
    for name, w in (("ctz64", 78), ("isqrt64", 231), ("be64", 70)):
        raw = (HERE / "targets" / (name + ".emp")).read_bytes()
        for x in inputs:
            r = blocks.run(raw, struct.pack("<Q", x))
            if (r.status, r.spent, r.bound) != (0, w, w):
                fail("%s: status %d, charged %d, W %d" % (name, r.status, r.spent, r.bound))
            note("7. target budget observations")
    raw = (HERE / "targets" / "sat_add64.emp").read_bytes()
    for x in inputs:
        r = model.run(raw, struct.pack("<2Q", x, inputs[-1]))
        if (r.status, r.spent, r.bound) != (0, 14, 0):
            fail("sat_add64: status %d, charged %d" % (r.status, r.spent))
        note("7. target budget observations")


def main():
    if isinstance(blocks.decode(PACK), model.Result):
        print("pack.emp is rejected by the validator")
        return 1
    skeletons(5 if "--full" in sys.argv[1:] else 4)
    cost_boundaries()
    meaning()
    temp_register()
    edges()
    fixed_points()
    target_budgets()
    for key in sorted(COUNT):
        print("%8d  %s" % (COUNT[key], key))
    print("charged cells per packer call here: %d to %d" % tuple(SPENT))
    print("FAILED: %d" % len(FAIL) if FAIL else "all hazard checks hold")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
