"""Checks for the Emperor packer (pack.emp), its recipes and their targets.

Reads shipped bytes as data. Never imports the generator. tools/blocks.py is
the machine oracle and also the judge of every image the packer emits.
`reference(...)` below is a second description of the packer, written from
the README. Its opcode table is taken from tools/, not from the packer.

    python library/packer/check.py             default run
    python library/packer/check.py --targets   rewrite targets/*.emp from pack.emp output
    python library/packer/check.py --vectors   rewrite vectors.json
    python library/packer/check.py --mutate    one-byte mutations of pack.emp (slow)

No assert statements. Same result with and without -O. Model evidence only.
"""
import hashlib
import json
import math
import random
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
import blocks  # noqa: E402
import model   # noqa: E402

MAX, CAP, TAG = (1 << 64) - 1, 1 << 20, 0xE1
MAN = json.loads((HERE / "manifest.json").read_text())
PACK = (HERE / "pack.emp").read_bytes()
W = MAN["pack.emp"]["W"]
FAIL, COUNT = [], {}
A_OPS = set(range(0x10, 0x1A)) | {0x20, 0x21}        # immediate replaces z
B_OPS = {0x04, 0x05, 0x40, 0x41}                     # constant index for a load
C_OPS = {0x22, 0x42, 0x43, 0x44, 0x45}               # immediate replaces y
D_OPS = {0x33}                                       # REPEAT with a constant count
VALID = sorted(set(blocks.SHAPE) - {0})


def note(key, n=1):
    COUNT[key] = COUNT.get(key, 0) + n


def fail(msg):
    FAIL.append(msg)
    if len(FAIL) <= 20:
        print("FAIL", msg)


def request(profile, length, out, ret, temp, records, tag=TAG, count=None, pad=b""):
    head = struct.pack("<BBHHBB", tag, profile, length, out,
                       len(records) if count is None else count, ret << 4 | temp)
    body = b"".join(struct.pack("<BBBBI", *r) for r in records) + pad
    return (head + body).ljust(256, b"\0")[:256]


def image(profile, length, out, cells):
    return struct.pack("<4sBBHHHHH", model.MAGIC, 1, profile, 0, len(cells), length,
                       out, 0) + b"".join(struct.pack("<BBBBI", *c) for c in cells)


# --------------------------------------------------------------- reference

def reference(req):
    """(value, 256 output bytes) the README promises for a 256-byte request."""
    tag, profile, length, out, count, rt = struct.unpack_from("<BBHHBB", req)
    ret, temp = rt >> 4, rt & 15
    refuse = lambda code, rec=0: (code << 32 | rec << 16, bytes(256))  # noqa: E731
    if tag != TAG:
        return refuse(1)
    if profile > 1:
        return refuse(2)
    if length > 256:
        return refuse(3)
    if out > (256 if profile else 0):
        return refuse(4)
    if count > 29:
        return refuse(5)
    cells, stack, cost = [], [], 0
    for i in range(count):
        op, x, y, z, k = struct.unpack_from("<BBBBI", req, 8 + 8 * i)
        base = op & 0x7F
        if base not in VALID:
            return refuse(10, i)
        if op & 0x80:
            if base not in A_OPS | B_OPS | C_OPS | D_OPS:
                return refuse(16, i)
            if (z if base in A_OPS else y):
                return refuse(17, i)
            if (base in A_OPS and y == temp) or (base in C_OPS and x == temp):
                return refuse(18, i)
            if base in A_OPS:
                made = [(1, temp, 0, 0, k), (base, x, y, temp, 0)]
            elif base in B_OPS:
                made = [(1, x, 0, 0, k), (base, x, x, z, 0)]
            elif base in C_OPS:
                made = [(1, temp, 0, 0, k), (base, x, temp, z, 0)]
            else:
                made = [(1, temp, 0, 0, k), (base, x, temp, z, k)]
        else:
            made = [(op, x, y, z, k)]
        for cell in made:
            op, x, y, z, k = cell
            stop = blocks.SHAPE[op]
            if op not in model.SHAPES and profile == 0:
                return refuse(11, i)
            if (k >= stop[3]) or (op == 0x33 and k == 0):
                return refuse(15, i)
            for code, field, top in ((12, x, stop[0]), (13, y, stop[1]), (14, z, stop[2])):
                if field >= top:
                    return refuse(code, i)
            if len(cells) >= 29:
                return refuse(24, i)
            if op in (0x30, 0x33):
                if len(stack) == 16:
                    return refuse(20, i)
                stack.append([op, k, cost, None])
                cost = 0
            elif op == 0x31:
                if not stack or stack[-1][0] != 0x30 or stack[-1][3] is not None:
                    return refuse(21, i)
                stack[-1][3] = cost
                cost = 0
            elif op == 0x32:
                if not stack or (stack[-1][0] == 0x33) != (x == 1):
                    return refuse(22, i)
                kind, limit, outer, first = stack.pop()
                cost = (outer + 2 + max(cost, first or 0) if kind == 0x30
                        else outer + 1 + limit * (cost + 1))
                if cost > CAP:
                    return refuse(23, i)
            else:
                cost += 1
            cells.append(cell)
    for slot in range(count, 31):
        if any(req[8 + 8 * slot:16 + 8 * slot]):
            return refuse(31, slot)
    if stack:
        return refuse(30, count)
    if cost + 1 > CAP:
        return refuse(23, count)
    made = image(profile, length, out, cells + [(0, ret, 0, 0, 0)])
    return len(made), made.ljust(256, b"\0")


def run(req, budget=CAP, pack=PACK):
    return blocks.run(pack, req, budget)


def one(req, pack=PACK):
    """None, or how pack.emp differs from the reference on this request."""
    value, output = reference(req)
    r = blocks.run(pack, req)
    if r.status:
        return "machine status %d at %d" % (r.status, r.offset)
    if (r.value, r.output) != (value, output):
        return "value %x, expected %x" % (r.value, value)
    if r.bound != W or r.spent > W:
        return "bound"
    return None


def judged(req, r):
    """Checks that need no reference: what the engine's validator says."""
    if r.status:
        return "the packer trapped: status %d" % r.status
    if r.value > 256:
        if any(r.output) or r.value >> 32 == 0 or r.value & 0xFFFF:
            return "a refusal published bytes or has no code"
        return None
    made = r.output[:r.value]
    t = blocks.decode(made)
    if isinstance(t, model.Result):
        return "emitted image is rejected: %d at %d" % (t.status, t.offset)
    if any(r.output[r.value:]) or r.value != 16 + 8 * len(t.cells):
        return "length or tail"
    if (made[5], t.length, struct.unpack_from("<H", made, 12)[0]) != (
            req[1], struct.unpack_from("<H", req, 2)[0], struct.unpack_from("<H", req, 4)[0]):
        return "header fields differ from the request"
    return None


# -------------------------------------------------------------------- cases

def sharp():
    """Systematic requests: every op, every field bound, every refusal."""
    out = []
    add = lambda recs, p=1, L=8, O=8, ret=0, t=15, **kw: out.append(  # noqa: E731
        request(p, L, O, ret, t, recs, **kw))
    add([])
    add([], p=0, O=0, ret=15)
    for tag in (0, 0xE0, 0xE2, 0xFF):
        add([], tag=tag)
    for p in (0, 1, 2, 255):
        for O in (0, 1, 256, 257, 0xFFFF):
            add([], p=p, O=O)
    for L in (0, 256, 257, 0xFFFF):
        add([], L=L)
    for count in (1, 29, 30, 31, 255):
        add([], count=count)
        add([(0x01, 1, 0, 0, 5)] * min(count, 31), count=count)
    add([], tag=0, p=9, L=999, O=999, count=99)
    add([], p=9, L=999, O=999, count=99)
    add([], L=999, O=999, count=99)
    add([], O=999, count=99)
    for op in range(256):                        # every opcode byte, plain or immediate
        add([(op, 0, 0, 0, 0)])
        add([(op, 1, 2, 0, 1)], t=3)
        add([(op, 1, 0, 2, 1)], t=3)
    for op in VALID:
        stop = blocks.SHAPE[op]
        top = [s - 1 for s in stop[:3]]
        kk = 1 if op == 0x33 else 0
        add([(op, top[0], top[1], top[2], kk)])
        add([(op, top[0], top[1], top[2], kk)], p=0, O=0)
        for f in range(3):
            for extra in (1, 2, 200):
                v = list(top)
                v[f] = min(255, v[f] + extra)
                add([(op, v[0], v[1], v[2], kk)])
        for k in (0, 1, CAP - 1, CAP, CAP + 1, 0xFFFFFFFF):
            add([(op, 0, 0, 0, k)])
        add([(op, 99, 99, 99, 7)])
        add([(op, 99, 99, 99, 7)], p=0, O=0)
        for t in (0, 1, 2, 15):                  # immediate forms and the temp register
            for x, y, z in ((0, 0, 0), (1, 2, 0), (2, 1, 0), (1, 0, 2), (0, 1, 1),
                            (t, 3, 0), (3, t, 0), (t, t, 0), (16, 0, 0), (0, 16, 0),
                            (3, 0, 7), (3, 0, 8), (7, 0, 0), (8, 0, 0)):
                add([(op | 0x80, x, y, z, 5)], t=t)
        add([(op | 0x80, 1, 0, 0, 0)], p=0, O=0)
        add([(op | 0x80, 1, 0, 0, CAP)])
        add([(op | 0x80, 1, 0, 0, CAP + 1)])
    IF, ELSE, END, ENDR = (0x30, 0, 0, 0, 0), (0x31, 0, 0, 0, 0), (0x32, 0, 0, 0, 0), (0x32, 1, 0, 0, 0)
    REP = lambda k, y=1: (0x33, 0, y, 0, k)      # noqa: E731
    ONE = (0x01, 1, 0, 0, 1)
    for recs in ([ELSE], [END], [ENDR], [IF], [REP(1)], [IF, END], [IF, ENDR], [REP(1), END],
                 [REP(1), ENDR], [IF, ELSE, END], [IF, ELSE, ELSE, END], [REP(3), ELSE, ENDR],
                 [IF, ONE, ELSE, ONE, ONE, END], [IF, ONE, ONE, ELSE, ONE, END],
                 [IF, IF, ELSE, END, ELSE, END], [IF, REP(2), END, ENDR], [IF, END, END],
                 [IF, END, ELSE], [REP(5), IF, ONE, END, ENDR, ONE],
                 [REP(CAP - 2), ENDR], [REP(CAP - 1), ENDR], [REP(CAP), ENDR],
                 [REP(CAP // 2 - 1), ONE, ENDR], [REP(CAP // 2), ONE, ENDR],
                 [REP(1024), REP(1023), ENDR, ENDR], [REP(1024), REP(1024), ENDR, ENDR],
                 [REP(CAP), REP(CAP), REP(CAP), REP(CAP), ENDR, ENDR, ENDR, ENDR],
                 [REP(CAP)] * 14 + [ENDR] * 14, [REP(CAP)] * 16 + [ENDR] * 13,
                 [IF] * 16, [IF] * 17, [IF] * 16 + [REP(1)], [REP(1)] * 16 + [IF],
                 [IF] * 14 + [END] * 14, [IF] * 14 + [END] * 15, [IF] * 15 + [END] * 14,
                 [IF, ONE, END] * 9, [IF, ONE, ELSE, END] * 7,
                 [IF, ELSE, ONE, ONE, ONE, END, REP(7), ONE, ENDR],
                 [(0xB3, 0, 0, 0, 3), ONE, ENDR], [(0xB3, 0, 0, 0, 0), ENDR],
                 [(0xB3, 0, 0, 0, CAP - 3), ENDR], [(0xB3, 0, 0, 0, CAP - 2), ENDR]):
        add(recs)
        add(recs, p=0, O=0)
    for n in (27, 28, 29):
        add([ONE] * n)
    for n in (13, 14, 15, 16):                   # immediate forms make two cells each
        add([(0x90, 1, 2, 0, 9)] * n)
        add([(0x90, 1, 2, 0, 9)] * n + [ONE])
        add([ONE] + [(0x90, 1, 2, 0, 9)] * n)
    for count in (0, 1, 28, 29):                 # nothing may follow the last record
        for at in range(8 + 8 * count, 256, 7):
            pad = bytearray(256 - 8 - 8 * count)
            pad[at - 8 - 8 * count] = 1 + at % 250
            add([ONE] * count, pad=bytes(pad))
        add([ONE] * count, pad=b"\xff" * (248 - 8 * count))
    for ret in range(16):
        add([ONE], ret=ret, t=15 - ret)
    return out


def program(rng, profile):
    """A random record list that is usually a valid program."""
    recs, opened, cells = [], [], 0
    t = rng.randrange(16)
    plain = [op for op in VALID if op < 0x30 or (profile and op >= 0x40)]
    while cells < rng.randrange(1, 29) and len(recs) < 29:
        roll = rng.random()
        if profile and roll < 0.12 and len(opened) < 4:
            kind = rng.choice((0x30, 0x33, 0xB3))
            opened.append([kind, False])
            k = rng.choice((1, 2, 7, 300)) if kind != 0x30 else 0
            recs.append((kind, rng.randrange(8) if kind == 0x30 else 0,
                         rng.randrange(16) if kind == 0x33 else 0, 0, k))
            cells += 2 if kind == 0xB3 else 1
        elif opened and roll < 0.2 and opened[-1][0] == 0x30 and not opened[-1][1]:
            opened[-1][1] = True
            recs.append((0x31, 0, 0, 0, 0))
            cells += 1
        elif opened and roll < 0.35:
            recs.append((0x32, int(opened.pop()[0] != 0x30), 0, 0, 0))
            cells += 1
        else:
            op = rng.choice(plain)
            stop = blocks.SHAPE[op]
            x, y, z = (rng.randrange(s) for s in stop[:3])
            k = rng.getrandbits(rng.choice((3, 32))) if stop[3] > 1 else 0
            if rng.random() < 0.35 and op in A_OPS | B_OPS | C_OPS:
                k = rng.getrandbits(rng.choice((3, 32)))
                if op in A_OPS:
                    z = 0
                else:
                    y = 0
                op |= 0x80
                cells += 1
            recs.append((op, x, y, z, k))
            cells += 1
    while opened and len(recs) < 29:
        recs.append((0x32, int(opened.pop()[0] != 0x30), 0, 0, 0))
    return request(profile, rng.choice((0, 8, 16, 256)),
                   rng.choice((0, 8, 256)) if profile else 0, rng.randrange(16), t, recs)


def fuzz(n=2500):
    rng = random.Random("emperor packer fuzz")
    out = []
    for i in range(n):
        req = bytearray(program(rng, rng.randrange(2)))
        style = i % 5
        if style == 1:                           # one changed byte
            req[rng.randrange(8 + 8 * req[6] + 8 if req[6] < 30 else 256) % 256] = rng.randrange(256)
        elif style == 2:                         # a few changed bytes in the records
            for _ in range(rng.randrange(1, 4)):
                req[8 + rng.randrange(8 * max(req[6], 1))] = rng.choice(
                    (0, 1, 7, 8, 15, 16, 0x30, 0x31, 0x32, 0x33, 0x80, 0xFF, rng.randrange(256)))
        elif style == 3 and i % 25 == 3:         # noise
            req = bytearray(rng.randrange(256) for _ in range(256))
            if rng.random() < 0.7:
                req[0], req[1], req[6] = TAG, rng.randrange(2), rng.randrange(30)
                req[3], req[5] = 0, 0
        out.append(bytes(req))
    return out


# -------------------------------------------------------------------- tests

def static_checks():
    for name in ("pack.emp", "reserved.emp"):
        image = (HERE / name).read_bytes()
        t = blocks.decode(image)
        if isinstance(t, model.Result):
            fail(name + " is rejected")
            continue
        m = MAN[name]
        if (hashlib.sha256(image).hexdigest(), t.bound, len(t.cells), len(image),
                t.length, t.size) != (m["sha256"], m["W"], m["cells"], m["bytes"],
                                      m["input"], m["output"]) or (t.length, t.size) != (256, 256):
            fail(name + " manifest fields")
        note("images statically checked")


def literal_checks():
    """Expansions written out by hand as bytes. No reference function."""
    hx = bytes.fromhex
    for rec, cells in (
            ((0x90, 6, 1, 0, 9), "010f000009000000" "1006010f00000000"),      # add immediate
            ((0xA1, 2, 5, 0, 7), "010f000007000000" "2102050f00000000"),      # compare
            ((0x85, 3, 0, 0, 8), "0103000008000000" "0503030000000000"),      # load at 8
            ((0xC5, 4, 0, 0, 16), "010f000010000000" "45040f0000000000"),     # stage at 16
            ((0xA2, 4, 0, 2, 1), "010f000001000000" "22040f0200000000")):     # select
        r = run(request(1, 8, 8, 0, 15, [rec]))
        want = hx("a743521a01010000" "0300" "0800" "0800" "0000") + hx(cells) + bytes(8)
        note("hand-written expansions")
        if (r.status, r.value, r.output) != (0, 40, want.ljust(256, b"\0")):
            fail("expansion of %02x" % rec[0])
    r = run(request(1, 0, 0, 5, 9, [(0xB3, 0, 0, 0, 3), (0x32, 1, 0, 0, 0)]))
    want = hx("a743521a01010000" "0400" "0000" "0000" "0000" "0109000003000000"
              "3300090003000000" "3201000000000000" "0005000000000000")
    note("hand-written expansions")
    if (r.status, r.value, r.output) != (0, 48, want.ljust(256, b"\0")):
        fail("expansion of REPEAT")
    # The examples/answer.emp bytes from one plain record.
    r = run(request(0, 0, 0, 0, 0, [(0x01, 0, 0, 0, 42)]))
    if r.output[:r.value] != hx("a743521a010000000200000000000000"
                                "010000002a0000000000000000000000"):
        fail("answer.emp from one record")


def reference_tests():
    codes = {}
    for label, reqs in (("systematic requests", sharp()), ("fuzz requests", fuzz())):
        for req in reqs:
            bad = one(req)
            if bad:
                fail("%s %s: %s" % (label, req[:24].hex(), bad))
            r = run(req)
            bad = judged(req, r)
            if bad:
                fail("%s %s: %s" % (label, req[:24].hex(), bad))
            note(label)
            codes[r.value >> 32 if r.value > 256 else 0] = codes.get(
                r.value >> 32 if r.value > 256 else 0, 0) + 1
            # Plain requests: the packer and the engine's validator must agree.
            n = req[6]
            if req[0] == TAG and n <= 29 and not any(req[8 + 8 * n:]) and not any(
                    req[8 + 8 * i] & 0x80 for i in range(n)):
                cells = list(struct.iter_unpack("<BBBBI", req[8:8 + 8 * n]))
                made = image(req[1], *struct.unpack_from("<HH", req, 2),
                             cells + [(0, req[7] >> 4, 0, 0, 0)])
                accepted = not isinstance(blocks.decode(made), model.Result)
                if accepted != (r.value <= 256) or (accepted and r.output[:r.value] != made):
                    fail("plain request and validator disagree: %s" % req[:24].hex())
                note("plain requests compared with the validator",)
                note("  of which accepted by both", int(accepted))
    want = {0, 1, 2, 3, 4, 5, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 21, 22, 23, 24, 30, 31}
    if set(codes) != want:
        fail("refusal codes seen %r" % sorted(set(codes) ^ want))
    print("results by code:", json.dumps({str(k): codes[k] for k in sorted(codes)}))


def repack_tests():
    """Existing images of at most 30 cells, turned into plain records and back."""
    done = 0
    paths = [p for base in ("examples", "library", "mathematics", "science")
             for p in (ROOT / base).rglob("*.emp")]
    for path in sorted(paths):
        if HERE in path.parents:
            continue
        raw = path.read_bytes()
        t = blocks.decode(raw)
        if isinstance(t, model.Result) or len(t.cells) > 30:
            continue
        req = request(raw[5], t.length, struct.unpack_from("<H", raw, 12)[0],
                      t.cells[-1][1], 0, list(t.cells[:-1]))
        r = run(req)
        if r.status or r.output[:r.value] != raw or r.value != len(raw):
            fail("repack of %s" % path.name)
        done += 1
    note("existing images rebuilt byte for byte", done)
    if done < 6:
        fail("too few existing images found to rebuild")


def bit_reverse_free_ctz(x):
    return 64 if x == 0 else (x & -x).bit_length() - 1


def recipe_tests(write):
    rng = random.Random("emperor packer recipes")
    targets = {}
    for name, m in MAN["recipes"].items():
        req = (HERE / "recipes" / (name + ".req")).read_bytes()
        if len(req) != 256 or hashlib.sha256(req).hexdigest() != m["request_sha256"]:
            fail("recipe %s" % name)
        r = run(req)
        if r.status or r.value > 256 or judged(req, r) or one(req):
            fail("recipe %s does not pack" % name)
            continue
        targets[name] = r.output[:r.value]
        path = HERE / "targets" / (name + ".emp")
        if write and not FAIL:
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(targets[name])
        elif not path.is_file() or path.read_bytes() != targets[name]:
            fail("targets/%s.emp is missing or is not the packer's output" % name)
        note("recipes packed")
    edge = [0, 1, 2, 3, 4, 255, 256, (1 << 32) - 1, 1 << 32, (1 << 32) + 1,
            (1 << 63) - 1, 1 << 63, MAX - 1, MAX]
    edge += [1 << i for i in range(64)] + [(1 << i) - 1 for i in range(1, 64)]
    edge += [MAX << i & MAX for i in range(64)] + [3 << i & MAX for i in range(64)]
    edge += [v * v + d for v in (1, 2, 3, 255, 65535, 65536, (1 << 32) - 1, (1 << 31) + 7)
             for d in (-1, 0, 1) if 0 <= v * v + d <= MAX]
    edge += [rng.getrandbits(rng.randrange(1, 65)) for _ in range(600)]
    if "ctz64" in targets:
        for x in edge:
            r = blocks.run(targets["ctz64"], struct.pack("<Q", x))
            if (r.status, r.value) != (0, bit_reverse_free_ctz(x)):
                fail("ctz64(%d) = %d" % (x, r.value))
            note("target requests")
    if "isqrt64" in targets:
        for x in edge:
            r = blocks.run(targets["isqrt64"], struct.pack("<Q", x))
            if (r.status, r.value) != (0, math.isqrt(x)):
                fail("isqrt64(%d) = %d" % (x, r.value))
            note("target requests")
    if "be64" in targets:
        for x in edge:
            r = blocks.run(targets["be64"], struct.pack("<Q", x))
            if (r.status, r.value, r.output) != (0, 0, struct.pack(">Q", x)):
                fail("be64(%d)" % x)
            note("target requests")
    if "sat_add64" in targets:
        leaf = json.loads((ROOT / "library" / "manifest.json").read_text())["leaves"]["sat_add"]
        if hashlib.sha256(targets["sat_add64"][48:48 + 72]).hexdigest() != leaf["sha256"]:
            fail("sat_add64 does not contain the library leaf")
        if targets["sat_add64"][5] != 0:
            fail("sat_add64 is not profile 0")
        for a in edge[:40] + edge[-60:]:
            for b in (0, 1, MAX - a, min(MAX, MAX - a + 1), MAX, rng.getrandbits(64)):
                r = model.run(targets["sat_add64"], struct.pack("<2Q", a, b))
                if (r.status, r.value) != (0, min(a + b, MAX)):
                    fail("sat_add64(%d, %d)" % (a, b))
                note("target requests")


def z3_targets():
    """Symbolic execution of the shipped target bytes over every u64 input.

    Covers targets without IF whose loop counts and shift counts are constants.
    A verdict other than "proved" is printed and counted, never hidden.
    """
    try:
        import z3
    except ImportError:
        print("z3 not available: target proofs skipped")
        return
    X = z3.BitVec("x", 64)
    val = lambda v: z3.BitVecVal(v, 64)  # noqa: E731

    def execute(raw):
        cells = blocks.decode(raw).cells
        r, b, out = [val(0)] * 16, [z3.BoolVal(False)] * 8, {}
        trap, pc, loops = z3.BoolVal(False), 0, []
        const = lambda e: z3.simplify(e).as_long()  # noqa: E731
        while True:
            op, x, y, z, k = cells[pc]
            pc += 1
            if op == 0:
                return r[x], out, trap
            if op == 1:
                r[x] = val(k)
            elif op == 2:
                r[x] = r[y]
            elif op == 5 and const(r[y]) == 0:
                r[x] = X
            elif op == 0x10:
                trap = z3.Or(trap, z3.Not(z3.BVAddNoOverflow(r[y], r[z], False)))
                r[x] = r[y] + r[z]
            elif op == 0x11:
                trap = z3.Or(trap, z3.ULT(r[y], r[z]))
                r[x] = r[y] - r[z]
            elif op == 0x12:
                trap = z3.Or(trap, z3.Not(z3.BVMulNoOverflow(r[y], r[z], False)))
                r[x] = r[y] * r[z]
            elif op == 0x15:
                r[x] = r[y] & r[z]
            elif op == 0x16:
                r[x] = r[y] | r[z]
            elif op in (0x18, 0x19):
                c = const(r[z])
                if c >= 64:
                    return None
                if op == 0x18:
                    trap = z3.Or(trap, z3.LShR(r[y], 64 - c) != 0) if c else trap
                    r[x] = r[y] << c
                else:
                    r[x] = z3.LShR(r[y], c)
            elif op == 0x20:
                b[x] = r[y] == r[z]
            elif op == 0x21:
                b[x] = z3.ULT(r[y], r[z])
            elif op == 0x22:
                r[x] = z3.If(b[z], r[y], r[x])
            elif op == 0x33:
                n = const(r[y])
                if n > k or n == 0:
                    return None
                loops.append([pc, n])
            elif op == 0x32 and x == 1:
                loops[-1][1] -= 1
                if loops[-1][1]:
                    pc = loops[-1][0]
                else:
                    loops.pop()
            elif op == 0x44:
                trap = z3.Or(trap, z3.UGT(r[x], val(255)))
                out[const(r[y])] = r[x]
            else:
                return None

    wide = lambda e: z3.ZeroExt(64, e)  # noqa: E731
    specs = {
        "ctz64": lambda v, out: z3.If(X == 0, v == 64, z3.Or(
            [z3.And(z3.Extract(n, n, X) == 1, z3.Extract(n, 0, X) == (1 << n), v == n)
             for n in range(64)])),
        "be64": lambda v, out: z3.And([v == 0] + [
            out.get(i, val(999)) == z3.LShR(X, 8 * (7 - i)) & 255 for i in range(8)]),
        "isqrt64": lambda v, out: z3.And(
            z3.ULE(wide(v) * wide(v), wide(X)), z3.UGT((wide(v) + 1) * (wide(v) + 1), wide(X))),
    }
    for name, spec in specs.items():
        got = execute((HERE / "targets" / (name + ".emp")).read_bytes())
        if got is None:
            verdict = "not attempted"
        else:
            solver = z3.Solver()
            solver.set("timeout", 30000)
            solver.add(z3.Or(got[2], z3.Not(spec(got[0], got[1]))))
            verdict = {"unsat": "proved for every input", "sat": "REFUTED",
                       "unknown": "no verdict"}[str(solver.check())]
            if verdict == "REFUTED":
                fail("z3 counterexample for %s: %s" % (name, solver.model()))
        print("z3 %-8s %s" % (name, verdict))
        note("z3 target proofs" if verdict.startswith("proved") else "z3 targets without a proof")


def budget_tests():
    req = (HERE / "recipes" / "ctz64.req").read_bytes()
    good = run(req)
    for budget in (0, 1, 500, good.spent - 1):
        r = run(req, budget)
        if (r.status, r.value, r.output) != (32, 0, b""):
            fail("budget %d published something" % budget)
        note("short-budget requests")
    if run(req, good.spent) != good or run(req[:-1]).status != 12:
        fail("exact budget or wrong length")
    spent = [run(q).spent for q in sharp()[::7]] + [good.spent]
    print("charged cells per packer call: %d to %d, W %d" % (min(spent), max(spent), W))


# ------------------------------------------------------------------ mutation

def mutation(first=0, last=None):
    """+1 and -1 on every byte of the cells first..last-1 of pack.emp.

    A survivor is a mutant that is a valid image and answers the whole
    battery exactly like the reference. Survivors are counted and listed by
    cell, not individually reviewed (see README). The run can be split:
    `--mutate 0 136` then `--mutate 136 272` and so on.
    """
    battery = sharp() + fuzz(400)
    random.Random("emperor packer mutation order").shuffle(battery)
    wanted = [reference(req) for req in battery]
    last = (len(PACK) - 16) // 8 if last is None else last
    tally, cells = {}, {}
    for pos in range(16 + 8 * first, 16 + 8 * last):
        for delta in (1, 255):
            mut = bytearray(PACK)
            mut[pos] = (mut[pos] + delta) & 0xFF
            mut = bytes(mut)
            if isinstance(blocks.decode(mut), model.Result):
                how = "rejected by the validator"
            else:
                how = "survived"
                for req, (value, output) in zip(battery, wanted):
                    r = blocks.run(mut, req)
                    if (r.status, r.value, r.output) != (0, value, output):
                        how = "wrong answer"
                        break
                if how == "survived":
                    cells.setdefault((pos - 16) // 8, []).append(
                        "%d%s" % (pos % 8, "+" if delta == 1 else "-"))
            tally[how] = tally.get(how, 0) + 1
    record = ROOT / "out" / "packer-model-mutations.json"
    record.parent.mkdir(exist_ok=True)
    doc = json.loads(record.read_text()) if record.is_file() else {}
    doc["%03d-%03d" % (first, last)] = {
        "pack_sha256": hashlib.sha256(PACK).hexdigest(), "tally": tally,
        "survivors_by_cell": {str(k): v for k, v in sorted(cells.items())}}
    record.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    print("cells %d to %d mutants: %s" % (first, last, json.dumps(tally, sort_keys=True)))


# ------------------------------------------------------------------- vectors

def shape(r):
    return {"status": r.status, "offset": r.offset, "steps": r.spent,
            "size": len(r.output), "value": str(r.value), "bound": r.bound,
            "output": r.output.hex()}


def vectors():
    """63 requests for pack.emp, the recipes, one request per result code,
    more systematic ones, and budget and length edges."""
    reqs = [(HERE / "recipes" / (n + ".req")).read_bytes() for n in sorted(MAN["recipes"])]
    seen = set()
    pool = sharp()
    for req in pool:
        value = reference(req)[0]
        code = value >> 32 if value > 256 else 0
        if code not in seen:
            seen.add(code)
            reqs.append(req)
    reqs += pool[5::len(pool) // 30][:57 - len(reqs)]
    first = reqs[0]
    spent = run(first).spent
    doc = [(q, CAP) for q in reqs[:57]] + [
        (first, 0), (first, 1), (first, spent - 1), (first, spent), (first, CAP + 1),
        (first[:-1], CAP), (first[:-1], 0)]
    out = {"pack.emp": [{"input": q.hex(), "budget": b, "result": shape(run(q, b))}
                        for q, b in doc]}
    return (json.dumps(out, indent=0, sort_keys=True) + "\n").encode()


def main():
    args = sys.argv[1:]
    static_checks()
    literal_checks()
    reference_tests()
    repack_tests()
    recipe_tests("--targets" in args)
    z3_targets()
    budget_tests()
    made = vectors()
    target = HERE / "vectors.json"
    if "--vectors" in args:
        if FAIL:
            print("vectors not written: checks failed")
        else:
            target.write_bytes(made)
    elif not target.is_file() or target.read_bytes() != made:
        fail("vectors.json is missing or stale")
    note("replay vectors", len(json.loads(made)["pack.emp"]))
    if "--mutate" in args:
        span = [int(v) for v in args[args.index("--mutate") + 1:][:2] if v.isdigit()]
        mutation(*span)
    for key in sorted(COUNT):
        print("%8d  %s" % (COUNT[key], key))
    print("FAILED: %d" % len(FAIL) if FAIL else "all checks hold")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
