"""Checks for the Emperor standard library.

Reads the shipped .emp bytes and manifest.json as data. Never imports the
generator. tools/blocks.py and tools/model.py are the machine oracles. The
expected answers below are written separately from the programs (zlib,
unbounded integers, a plain LEB128 loop) and predict status, diagnostic
offset, value, output and W, plus the step count where a formula is claimed.

    python library/check.py              default run (about one minute)
    python library/check.py --full       adds every two-byte varint prefix
    python library/check.py --mutate     also mutate every leaf byte (slow)
    python library/check.py --require-z3  fail on any missing symbolic result
    python library/check.py --vectors    rewrite vectors.json from the oracle

The default exit status covers required checks under the Python model.
Symbolic proofs are reported separately. A counterexample always fails.
Missing or inconclusive solver results fail in strict mode. The native
engine needs a separate test.
"""
import hashlib
import itertools
import json
import random
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True     # leave tools/ untouched
sys.path.insert(0, str(HERE.parent / "tools"))
import blocks  # noqa: E402
import model   # noqa: E402

MAX, M32, NONE = (1 << 64) - 1, (1 << 32) - 1, (1 << 32) - 1
MAN = json.loads((HERE / "manifest.json").read_text())
IMG = {p: (HERE / p).read_bytes() for p in MAN["images"]}
LEAF = {}
for _n, _m in MAN["leaves"].items():
    _h = IMG[_m["harness"]]
    LEAF[_n] = _h[_m["at"]:_m["at"] + 8 * _m["cells"]]
FAIL = []
COUNT = {}


def note(key, n=1):
    COUNT[key] = COUNT.get(key, 0) + n


def fail(msg):
    FAIL.append(msg)
    if len(FAIL) <= 20:
        print("FAIL", msg)


def cells_of(raw):
    return list(struct.iter_unpack("<BBBBI", raw))


def wrap(profile, length, out, raw):
    return struct.pack("<4sBBHHHHH", model.MAGIC, 1, profile, 0, len(raw) // 8,
                       length, out, 0) + raw


def cell(*c):
    return struct.pack("<BBBBI", *c)


# ------------------------------------------------------------ static checks

def verify_leaf(cells, args, results, memory_ops):
    """Convention L0, checked on every path without running anything.

    Reads must be of an argument or of something the leaf assigned on every
    path to that read. Writes stay in r0..r7 and b0..b3. No RETURN.
    """
    bad = []
    R = {int(a[1:]) for a in args if a[0] == "r"}
    B = set()
    stack = []

    def rd(i, r):
        if r not in R:
            bad.append("cell %d reads r%d before it is assigned" % (i, r))

    def rb(i, b):
        if b not in B:
            bad.append("cell %d reads b%d before it is assigned" % (i, b))

    def wr(i, r):
        if r > 7:
            bad.append("cell %d writes preserved r%d" % (i, r))
        R.add(r)

    def wb(i, b):
        if b > 3:
            bad.append("cell %d writes preserved b%d" % (i, b))
        B.add(b)

    for i, (op, x, y, z, k) in enumerate(cells):
        if op == 0:
            bad.append("cell %d is RETURN" % i)
        elif op == 1:
            wr(i, x)
        elif op in (2, 3):
            rd(i, y), wr(i, x)
        elif op in (4, 5, 0x40, 0x41):
            rd(i, y), wr(i, x)
        elif 0x10 <= op <= 0x19:
            rd(i, y), rd(i, z), wr(i, x)
        elif op in (0x20, 0x21):
            rd(i, y), rd(i, z), wb(i, x)
        elif op == 0x22:
            rd(i, y), rd(i, x), rb(i, z), wr(i, x)
        elif op == 0x23:
            rb(i, x)
        elif op == 0x30:
            rb(i, x)
            stack.append(["if", set(R), set(B), None])
        elif op == 0x31:
            if not stack or stack[-1][0] != "if" or stack[-1][3]:
                return bad + ["cell %d: stray ELSE" % i]
            stack[-1][3] = (R, B)
            R, B = set(stack[-1][1]), set(stack[-1][2])
        elif op == 0x32:
            if not stack or (stack[-1][0] == "rep") != (x == 1):
                return bad + ["cell %d: stray END" % i]
            kind, eR, eB, first = stack.pop()
            if kind == "if":
                oR, oB = first if first else (eR, eB)
                R, B = R & oR, B & oB
            else:                      # a loop may run zero times
                R, B = eR, eB
        elif op == 0x33:
            rd(i, y)
            stack.append(["rep", set(R), set(B), None])
        elif 0x42 <= op <= 0x45:
            rd(i, x), rd(i, y)
        else:
            bad.append("cell %d: unknown op %02x" % (i, op))
        if op in (4, 5) or 0x40 <= op <= 0x45:
            if "%02x" % op not in memory_ops:
                bad.append("cell %d: undeclared memory op %02x" % (i, op))
    if stack:
        bad.append("unbalanced blocks")
    for res in results:
        if int(res[1:]) not in (R if res[0] == "r" else B):
            bad.append("result %s not assigned on every path" % res)
    return bad


def static_checks():
    for path, m in MAN["images"].items():
        raw = IMG[path]
        if hashlib.sha256(raw).hexdigest() != m["sha256"]:
            fail("digest " + path)
        t = blocks.decode(raw)
        if isinstance(t, model.Result):
            fail("%s rejected %d at %d" % (path, t.status, t.offset))
            continue
        w = t.bound if m["profile"] else 0
        if (w, raw[5], len(raw)) != (m["W"], m["profile"], m["bytes"]):
            fail("manifest fields " + path)
        for name, at in m["splices"]:
            if raw[at:at + len(LEAF[name])] != LEAF[name]:
                fail("%s does not contain %s verbatim at %d" % (path, name, at))
            note("verbatim splices")
        if m["profile"] == 0 and any(not MAN["leaves"][n]["profile0"]
                                     for n, _ in m["splices"]):
            fail("profile 0 image uses a profile 1 leaf: " + path)
    for name, m in MAN["leaves"].items():
        raw = LEAF[name]
        if hashlib.sha256(raw).hexdigest() != m["sha256"]:
            fail("leaf digest " + name)
        t = blocks.decode(wrap(1, 0, 0, raw + cell(0, 0, 0, 0, 0)))
        if isinstance(t, model.Result) or t.bound - 1 != m["cost"]:
            fail("leaf cost " + name)
        for msg in verify_leaf(cells_of(raw), m["args"], m["results"],
                               m["memory_ops"]):
            fail("L0 %s: %s" % (name, msg))
        ops = {c[0] for c in cells_of(raw)}
        if m["profile0"] != (ops <= set(model.SHAPES) - {0, 4, 5}):
            fail("profile0 flag " + name)
        note("leaves statically checked")


# ------------------------------------------------------------------ oracles

def leb(v):
    out = bytearray()
    while True:
        out.append((v & 0x7F) | (0x80 if v >> 7 else 0))
        v >>= 7
        if not v:
            return bytes(out)


def unleb(buf, off, end, trap_at=None):
    """(value, next, status) or ("trap", 36). Reads only below end."""
    val = 0
    for i in range(10):
        if off + i >= end:
            return 0, 0, 1
        if off + i >= len(buf):
            return "trap", 36
        b = buf[off + i]
        if (b & 0x7F) << (7 * i) > MAX:
            return 0, 0, 2
        val |= (b & 0x7F) << (7 * i)
        if b < 0x80:
            return (0, 0, 2) if b == 0 and i else (val, off + i + 1, 0)
    return 0, 0, 2


def o_span_ok(a, s, inp):
    ok = int(a[0] <= a[2] and a[1] <= a[2] - a[0])
    return {"r0": ok, "b0": ok}, {}


def o_sat_add(a, s, inp):
    t = a[0] + a[1]
    return {"r0": min(t, MAX), "r1": int(t > MAX), "b0": int(t > MAX)}, {}


def o_sat_mul(a, s, inp):
    t = a[0] * a[1]
    return {"r0": min(t, MAX), "r1": int(t > MAX), "b0": int(t > MAX)}, {}


def o_load(a, s, inp):
    src, dst, n = a[:3]
    if n > 256:
        return "trap", 38, 1
    for i in range(n):
        if src + i >= len(inp):
            return "trap", 36, 2
        if dst + i >= 2048:
            return "trap", 36, 3
        s[dst + i] = inp[src + i]
    return {"r0": src + n, "r1": dst + n}, {}


def o_emit(a, s, inp):
    src, dst, n = a[:3]
    out = {}
    if n > 256:
        return "trap", 38, 1
    for i in range(n):
        if src + i >= 2048:
            return "trap", 36, 2
        if dst + i >= 256:
            return "trap", 36, 3
        out[dst + i] = s[src + i]
    return {"r0": src + n, "r1": dst + n}, out


def o_crc32(a, s, inp):
    off, n, prev = a[:3]
    if n > 256:
        return "trap", 38, 5
    if n and off + n > 2048:
        return "trap", 36, 6
    return {"r0": zlib.crc32(bytes(s[off:off + n]), prev & M32)}, {}


def o_varint_get(a, s, inp):
    got = unleb(s, a[0], a[1])
    if got[0] == "trap":
        return "trap", 36, 8
    return {"r0": got[0], "r1": got[1], "r2": got[2]}, {}


def o_varint_put(a, s, inp):
    enc = leb(a[0])
    for i, b in enumerate(enc):
        if a[1] + i >= 2048:
            return "trap", 36, 14
        s[a[1] + i] = b
    return {"r0": 0, "r1": a[1] + len(enc)}, {}


ORACLE = {n: globals()["o_" + n] for n in MAN["leaves"]}
H_STEPS = 97 + 2 * (5 * 64 + 2)   # harness glue plus its own load and emit
STEPS = {                        # claimed exact leaf step counts
    "span_ok": lambda a: 10, "sat_add": lambda a: 9, "sat_mul": lambda a: 14,
    "load": lambda a: 5 * a[2] + 2, "emit": lambda a: 5 * a[2] + 2,
    "crc32": lambda a: 46 * a[1] + 7,
    "varint_put": lambda a: 23 + 14 * len(leb(a[0])),
}
SENTINEL = [((0x0BAD0000 | i) << 32) | 0xA5A50000 | i * 0x111 for i in range(8, 16)]


def leaf_case(name, a, data, image=None):
    """Run one harness request. Return None, or a description of a mismatch."""
    m = MAN["leaves"][name]
    hm = MAN["images"][m["harness"]]
    inp = struct.pack("<4Q", *a) + data
    s = bytearray(data) + bytearray(2048 - 64)
    want = ORACLE[name](a, s, inp)
    r = blocks.run(image or IMG[m["harness"]], inp)
    if r.bound != hm["W"]:
        return "bound %d" % r.bound
    if want[0] == "trap":
        got = (r.status, r.offset, r.value, r.output)
        exp = (want[1], m["at"] + 8 * want[2], 0, b"")
        return None if got == exp else "trap %r, expected %r" % (got[:2], exp[:2])
    if r.status or r.offset != NONE or len(r.output) != 256:
        return "status %d at %d" % (r.status, r.offset)
    w = struct.unpack("<14Q", r.output[:112])
    reg = {"r0": w[0], "r1": w[1], "r2": w[2], "r3": w[3], "b0": w[4]}
    for k, v in want[0].items():
        if reg[k] != v:
            return "%s = %d, expected %d" % (k, reg[k], v)
    if list(w[5:13]) != SENTINEL or w[13] != 5:
        return "preserved state changed"
    tail = bytearray(80)
    for at, b in want[1].items():
        if at >= 176:
            tail[at - 176] = b
    if r.output[112:176] != bytes(s[:64]) or r.output[176:] != bytes(tail):
        return "memory differs"
    if "r0" in want[0] and r.value != want[0]["r0"]:
        return "value"
    if name in STEPS and r.spent != H_STEPS + STEPS[name](a):
        return "steps %d" % (r.spent - H_STEPS)
    if r.spent - H_STEPS > m["cost"]:
        return "leaf steps above its declared cost"
    return None


EDGE = [0, 1, 2, 3, 7, 8, 127, 128, 255, 256, 257, 2047, 2048, 2049,
        M32 - 1, M32, M32 + 1, (1 << 63) - 1, 1 << 63, MAX - 1, MAX]


def leaf_cases(name, full=False):
    """Deterministic (args, data) requests, sharpest first."""
    rng = random.Random("emperor pilot " + name)
    rnd = lambda: bytes(rng.randrange(256) for _ in range(64))  # noqa: E731
    out = []
    add = lambda *a, d=None: out.append((list(a) + [rng.getrandbits(64)] * (4 - len(a)),  # noqa: E731
                                         rnd() if d is None else d))
    if name == "span_ok":
        small = [0, 1, 2, 255, 256, 257, M32, 1 << 63, MAX - 1, MAX]
        for t in itertools.product(small, repeat=3):
            add(*t)
        for _ in range(400):
            cap = rng.choice(EDGE)
            off = max(0, min(MAX, cap + rng.randrange(-3, 4)))
            add(off, max(0, min(MAX, cap - off + rng.randrange(-3, 4))), cap)
        rng.shuffle(out)
    elif name in ("sat_add", "sat_mul"):
        for t in itertools.product(EDGE, repeat=2):
            add(*t)
        for _ in range(500):
            x = rng.getrandbits(rng.randrange(1, 65))
            if name == "sat_add":
                y = max(0, min(MAX, MAX - x + rng.randrange(-2, 3)))
            else:
                y = max(0, min(MAX, MAX // max(x, 1) + rng.randrange(-2, 3)))
            add(x, y)
            add(y, x)
        rng.shuffle(out)
    elif name == "load":
        for t in ((0, 0, 0), (0, 0, 96), (32, 0, 64), (95, 63, 1), (96, 0, 0),
                  (96, 0, 1), (0, 0, 97), (1, 0, 96), (0, 0, 256), (0, 0, 257),
                  (0, 2047, 1), (0, 2047, 2), (0, 2048, 0), (0, 2048, 1),
                  (MAX, 0, 1), (0, MAX, 1), (MAX, MAX, 0), (0, 0, MAX),
                  (0, 1952, 96), (0, 1953, 96), (5, 60, 30), (0, 0, 255)):
            add(*t)
        for _ in range(150):
            n = rng.randrange(0, 97)
            add(rng.randrange(0, 97 - n + 2), rng.randrange(0, 64), n)
    elif name == "emit":
        for t in ((0, 176, 80), (0, 176, 81), (0, 255, 1), (0, 256, 0),
                  (0, 256, 1), (0, 0, 256), (0, 0, 257), (1, 0, 256),
                  (1792, 0, 256), (1793, 0, 256), (2047, 200, 1), (2048, 200, 1),
                  (2048, 200, 0), (MAX, 200, 1), (0, MAX, 1), (0, 200, MAX),
                  (10, 180, 0), (63, 176, 2), (0, 177, 79), (0, 177, 80)):
            add(*t)
        for _ in range(150):
            n = rng.randrange(0, 81)
            add(rng.randrange(0, 70), 176 + rng.randrange(0, 80 - n + 2), n)
    elif name == "crc32":
        add(0, 9, 0, d=b"123456789" + bytes(55))
        for t in ((0, 0, 0), (0, 1, 0), (0, 64, 0), (0, 256, 0), (0, 257, 0),
                  (1792, 256, 0), (1793, 256, 0), (2047, 1, 0), (2048, 0, 7),
                  (2048, 1, 0), (MAX, 1, 0), (0, MAX, 0), (0, 3, M32),
                  (0, 3, M32 + 1), (0, 3, MAX), (3, 0, MAX), (60, 8, 1)):
            add(*t)
        for _ in range(120):
            n = rng.randrange(0, 40)
            add(rng.randrange(0, 64), n,
                rng.getrandbits(rng.choice((0, 32, 32, 64))))
    elif name == "varint_get":
        def enc(raw, off=0, end=None, pad=None):
            d = bytearray(rnd() if pad is None else bytes([pad]) * 64)
            d[off:off + len(raw)] = raw
            add(off, off + len(raw) if end is None else end, d=bytes(d[:64]))
        vals = sorted({0, 1, 2, MAX, 1 << 63, (1 << 63) - 1, 300, 248, 249}
                      | {(1 << 7 * k) + e for k in range(1, 10) for e in (-1, 0, 1)})
        for v in vals:
            e = leb(v)
            enc(e)
            enc(e, 5, 64)                      # more bytes available than used
            for cut in range(len(e)):
                enc(e, 3, 3 + cut)             # truncated
            enc(e[:-1] + bytes([e[-1] | 0x80, 0]))        # padded zero
            enc(e[:-1] + bytes([e[-1] | 0x80, 0x80, 0]))
        for last in (0, 1, 2, 3, 0x7F, 0x80, 0x81, 0x82, 0xFF):
            enc(b"\xff" * 9 + bytes([last]))
            enc(b"\x80" * 9 + bytes([last]))
            enc(b"\x80" * 9 + bytes([last]), 0, 64, pad=0x80)
        enc(b"\x80" * 11), enc(b"\xff" * 20), enc(b"\x80" * 64, 0, 64)
        enc(b"\x05", 10, 10), enc(b"\x05", 10, 9), enc(b"\x05", 10, 0)
        enc(b"\x05", 0, MAX), enc(b"\x85", 63, MAX, pad=0)
        for t in ((2047, 2048), (2047, MAX), (2048, 2048), (2048, 2049),
                  (2040, 4000), (MAX, MAX), (MAX - 1, MAX), (MAX, 0)):
            add(*t, d=bytes(64))
        for b in range(256):
            enc(bytes([b]))
        step = 1 if full else 13
        for i in range(0, 65536, step):
            enc(bytes([i & 0xFF, i >> 8]))
        for _ in range(300):
            raw = bytes(rng.choice((0x80, 0xFF, 0x00, 0x01, 0x7F, rng.randrange(256)))
                        for _ in range(rng.randrange(1, 12)))
            off = rng.randrange(0, 50)
            enc(raw, off, off + rng.randrange(0, 14))
    elif name == "varint_put":
        vals = sorted({0, 1, MAX, 1 << 63, 300}
                      | {(1 << 7 * k) + e for k in range(1, 10) for e in (-1, 0, 1)})
        for v in vals:
            add(v, 0), add(v, 54)
        for t in ((MAX, 2038), (MAX, 2039), (127, 2047), (128, 2047), (0, 2048),
                  (0, MAX), (5, 63), (300, 63), (1 << 62, 2039), (1 << 63, 2039)):
            add(*t)
        for _ in range(200):
            add(rng.getrandbits(rng.randrange(0, 65)), rng.randrange(0, 60))
    return out


def leaf_tests(full):
    for name in MAN["leaves"]:
        for a, d in leaf_cases(name, full):
            bad = leaf_case(name, a, d)
            if bad:
                fail("leaf %s%r: %s" % (name, a, bad))
            note("leaf harness requests")
    # An answer predicted outside both the program and zlib.
    r = blocks.run(IMG["leaf/crc32.emp"],
                   struct.pack("<4Q", 0, 9, 0, 0) + b"123456789" + bytes(55))
    if r.value != 0xCBF43926:
        fail("CRC-32 check value")
    # The register-only leaves again, as profile 0 cells.
    for name in ("span_ok", "sat_add", "sat_mul"):
        for res in MAN["leaves"][name]["results"]:
            if res[0] != "r":
                continue
            pre = b"".join(cell(1, i, 0, 0, 8 * i) + cell(5, i, i, 0, 0)
                           for i in (3, 2, 1, 0))
            img = wrap(0, 32, 0, pre + LEAF[name] + cell(0, int(res[1:]), 0, 0, 0))
            for a, d in leaf_cases(name)[:300]:
                r = model.run(img, struct.pack("<4Q", *a))
                want = ORACLE[name](a, None, None)[0][res]
                if (r.status, r.value, r.spent) != (0, want, len(img) // 8 - 2):
                    fail("profile 0 %s %r" % (name, a))
                note("profile 0 leaf requests")


# ------------------------------------------------------------------- images

def pack_value(status, consumed=0, length=0):
    return status | consumed << 16 | length << 32


def o_fit(inp):
    used, count, size, cap = struct.unpack("<4Q", inp)
    return (0, NONE, 40, int(used + count * size <= cap), b"")


def o_crc(inp):
    prev, n = struct.unpack_from("<IH", inp)
    if n > 250:
        return (37, 88, 10, 0, b"")
    return (0, NONE, 26 + 51 * n, zlib.crc32(inp[6:6 + n], prev), b"")


def frame(payload):
    body = leb(len(payload)) + payload
    return body + struct.pack("<I", zlib.crc32(body))


def o_enc(inp):
    n, = struct.unpack_from("<H", inp)
    if n > 248:
        return (37, 64, 7, 0, b"")
    f = frame(inp[2:2 + n])
    return (0, NONE, None, len(f), f + bytes(254 - len(f)))


def o_dec(inp):
    fill, = struct.unpack_from("<H", inp)
    if fill > 254:
        return (37, 64, 7, 0, b"")
    buf = inp[2:2 + fill]
    n, h, st = unleb(buf, 0, fill)
    val, out = 0, b""
    if st == 2:
        val = 2
    elif st == 0 and n > 248:
        val = 3
    elif st == 0:
        total = h + n + 4
        if fill < total:
            val = pack_value(0, 0, total)
        elif zlib.crc32(buf[:h + n]) == int.from_bytes(buf[h + n:total], "little"):
            val, out = pack_value(1, total, n), buf[h:h + n]
        else:
            val = 4
    return (0, NONE, None, val, out + bytes(248 - len(out)))


IMAGE_ORACLE = {"lib/fit.emp": o_fit, "lib/crc32.emp": o_crc,
                "lib/frame_enc.emp": o_enc, "lib/frame_dec.emp": o_dec}


def image_case(path, inp, image=None):
    status, offset, steps, value, output = IMAGE_ORACLE[path](inp)
    r = blocks.run(image or IMG[path], inp)
    if (r.status, r.offset, r.value, r.output) != (status, offset, value, output):
        return "got %d at %d value %x" % (r.status, r.offset, r.value)
    if steps is not None and r.spent != steps:
        return "steps %d" % r.spent
    if r.bound != MAN["images"][path]["W"] or r.spent > max(r.bound, 40):
        return "bound"
    return None


def window(n, body, size):
    return struct.pack("<H", n) + body + bytes(size - 2 - len(body))


def image_cases(path):
    rng = random.Random("emperor pilot " + path)
    blob = lambda n: bytes(rng.randrange(256) for _ in range(n))  # noqa: E731
    out = []
    if path == "lib/fit.emp":
        for t in itertools.product([0, 1, 2, M32, M32 + 1, 1 << 63, MAX - 1, MAX],
                                   repeat=4):
            out.append(struct.pack("<4Q", *t))
        for _ in range(3000):
            c = rng.getrandbits(rng.randrange(1, 65))
            s = rng.getrandbits(rng.randrange(1, 65))
            p = min(c * s, MAX)
            u = rng.choice((0, 1, MAX - p, max(MAX - p, 1) - 1, min(MAX - p + 1, MAX),
                            rng.getrandbits(64)))
            t = u + c * s
            cap = max(0, min(MAX, rng.choice((t - 1, t, t + 1, MAX, t % (MAX + 1)))))
            out.append(struct.pack("<4Q", u, c, s, cap))
        rng.shuffle(out)
    elif path == "lib/crc32.emp":
        out.append(struct.pack("<IH", 0, 9) + b"123456789" + bytes(241))
        for n in (0, 1, 2, 249, 250, 251, 252, 255, 256, 0x100 + 3, 0xFFFF, 0x8000):
            out.append(struct.pack("<IH", 0, n) + blob(250))
            out.append(struct.pack("<IH", rng.getrandbits(32), n) + blob(250))
        for _ in range(150):
            out.append(struct.pack("<IH", rng.getrandbits(32), rng.randrange(251))
                       + blob(250))
    elif path == "lib/frame_enc.emp":
        for n in (0, 1, 5, 126, 127, 128, 129, 247, 248, 249, 250, 255, 256,
                  0x1F8, 0xFFFF):
            out.append(struct.pack("<H", n) + blob(248))
            out.append(struct.pack("<H", n) + bytes(248))
        for _ in range(150):
            out.append(struct.pack("<H", rng.randrange(249)) + blob(248))
    else:
        W = lambda n, b: out.append(window(n, b, 256))  # noqa: E731
        for n in (0, 1, 2, 127, 128, 129, 200, 247, 248):
            f = frame(blob(n))
            W(len(f), f)                                   # exactly one frame
            if len(f) < 254:
                W(len(f) + 1, f + b"\x00")                 # and the next begins
                W(len(f) - 1, f)                           # one byte short
                W(len(f) - 1, (f[:-1] + blob(254))[:254])  # stale bytes after fill
            W(254, (f + blob(254))[:254])
            W(0, f)
            for cut in (1, 2, 3, len(f) - 4, len(f) - 5):
                if 0 <= cut < len(f):
                    W(cut, f)
        f = frame(b"emperor")
        for cut in range(len(f) + 1):
            W(cut, f)
        for bit in range(8 * len(f)):                      # every single bit
            g = bytearray(f)
            g[bit >> 3] ^= 1 << (bit & 7)
            W(len(g), bytes(g))
        f = frame(blob(200))
        for bit in rng.sample(range(8 * len(f)), 200):
            g = bytearray(f)
            g[bit >> 3] ^= 1 << (bit & 7)
            W(len(g), bytes(g))
        for fill in (254, 255, 256, 257, 0xFFFF, 0x8000, 0x1FE):
            W(fill, frame(blob(10)))
        for raw in (leb(249), leb(250), leb(MAX), leb(1 << 63), leb(1 << 32),
                    b"\x80\x00", b"\x81\x80\x00", b"\x80" * 9, b"\x80" * 10,
                    b"\x80" * 11, b"\xff" * 10, b"\xff" * 9 + b"\x01",
                    b"\xff" * 9 + b"\x02", b"\xf8\x01", b"\xf9\x01", b"\x80",
                    b"\x00", b"\x00\x00\x00\x00\x00", b"\x00\x00\x00\x00\x01",
                    b"\x00\x00\x00\x00"):
            W(len(raw), raw)
            W(254, raw + blob(254 - len(raw)))
            W(len(raw), raw + blob(254 - len(raw)))
        for _ in range(150):
            f = frame(blob(rng.randrange(0, 249)))
            g = bytearray(f + blob(254))[:254]
            if rng.random() < 0.5:
                g[rng.randrange(len(f))] = rng.randrange(256)
            W(rng.choice((len(f), 254, rng.randrange(255), max(len(f) - 1, 0))),
              bytes(g))
    return out


def image_tests():
    for path in IMAGE_ORACLE:
        for inp in image_cases(path):
            bad = image_case(path, inp)
            if bad:
                fail("%s %s: %s" % (path, inp[:12].hex(), bad))
            note("library image requests")
    rng = random.Random("emperor pilot chains")
    enc, dec, crc = (IMG["lib/frame_%s.emp" % k] for k in ("enc", "dec")), None, None
    enc, dec = enc
    # Chain 1: encoder bytes straight into the decoder, payload must survive.
    # Statuses other than 1 must publish nothing but zeros.
    for n in list(range(0, 249, 9)) + [247, 248]:
        p = bytes(rng.randrange(256) for _ in range(n))
        e = blocks.run(enc, window(n, p, 250))
        f = e.output[:e.value]
        d = blocks.run(dec, window(len(f), f, 256))
        if d.value != pack_value(1, len(f), n) or d.output[:n] != p:
            fail("round trip %d" % n)
        note("encoder to decoder chains")
    for path in ("lib/frame_dec.emp",):
        for inp in image_cases(path):
            d = blocks.run(IMG[path], inp)
            if d.status == 0 and d.value & 0xFF != 1 and any(d.output):
                fail("payload leaked on status %d" % (d.value & 0xFF))
    # Every single-bit change of two frames. None may be accepted.
    seen, flip = {}, random.Random(5)
    for p in (b"emperor", bytes(flip.randrange(256) for _ in range(40))):
        f = frame(p)
        for bit in range(8 * len(f)):
            g = bytearray(f)
            g[bit >> 3] ^= 1 << (bit & 7)
            st = blocks.run(dec, window(len(g), bytes(g), 256)).value & 0xFF
            seen[st] = seen.get(st, 0) + 1
            note("single-bit frame changes")
    if seen != {4: 445, 0: 9, 3: 2}:
        fail("single-bit changes gave %r" % seen)
    # Chain 2: a stream of frames fed in arbitrary chunks through a 254-byte
    # buffer. The only caller logic is: append, call, drop `consumed` bytes.
    for trial in range(12):
        msgs = [bytes(rng.randrange(256) for _ in range(rng.choice((0, 1, 30, 120, 248))))
                for _ in range(6)]
        wire, buf, got, calls = b"".join(frame(m) for m in msgs), b"", [], 0
        while wire or buf:
            take = min(rng.randrange(1, 90), 254 - len(buf), len(wire))
            buf, wire = buf + wire[:take], wire[take:]
            d = blocks.run(dec, window(len(buf), buf, 256))
            calls += 1
            st, used, ln = d.value & 0xFF, d.value >> 16 & 0xFFFF, d.value >> 32
            if st == 1:
                got.append(d.output[:ln])
                buf = buf[used:]
            elif st != 0 or (take == 0 and not wire) or calls > 500:
                fail("stream trial %d stuck with status %d" % (trial, st))
                break
            elif ln and not (len(buf) < ln <= 254):
                fail("size hint %d with %d buffered" % (ln, len(buf)))
        if got != msgs:
            fail("stream trial %d reassembly" % trial)
        note("decoder stream calls", calls)
    # Chain 3: CRC-32 of data longer than one window, state carried by caller.
    crc = IMG["lib/crc32.emp"]
    for size in (0, 1, 250, 251, 1000, 4097):
        data = bytes(rng.randrange(256) for _ in range(size))
        state, at = 0, 0
        while True:
            part = data[at:at + rng.randrange(1, 251)]
            state = blocks.run(crc, struct.pack("<IH", state, len(part)) + part
                               + bytes(250 - len(part))).value
            at += len(part)
            note("crc chain calls")
            if at >= size:
                break
        if state != zlib.crc32(data):
            fail("chained crc over %d bytes" % size)
    # Budgets: one short of the charge publishes nothing; zero is a preflight.
    for path, inp in (("lib/frame_dec.emp", window(11, frame(b"emperor"), 256)),
                      ("lib/frame_enc.emp", window(7, b"emperor", 250)),
                      ("lib/crc32.emp", struct.pack("<IH", 0, 3) + bytes(250))):
        ok = blocks.run(IMG[path], inp)
        short = blocks.run(IMG[path], inp, ok.spent - 1)
        zero = blocks.run(IMG[path], inp, 0)
        exact = blocks.run(IMG[path], inp, ok.spent)
        if (ok.status or exact != ok or (short.status, short.value, short.output)
                != (32, 0, b"") or (zero.status, zero.spent, zero.bound)
                != (32, 0, ok.bound)):
            fail("budget behaviour " + path)
        if blocks.run(IMG[path], inp[:-1]).status != 12:
            fail("input length " + path)
        note("budget and length requests", 5)


# ----------------------------------------------------------------- z3 proofs

def z3_proofs():
    """All 2^128 or 2^192 inputs for the three register-only leaves."""
    try:
        import z3
    except ImportError:
        print("z3 unavailable. Three symbolic checks skipped.")
        note("z3 skipped",3)
        return
    bv = lambda v: z3.BitVecVal(v, 64)  # noqa: E731
    wide = lambda v: z3.ZeroExt(64, v)  # noqa: E731
    for name in ("span_ok", "sat_add", "sat_mul"):
        r = [z3.BitVec("r%d" % i, 64) for i in range(16)]
        b = [z3.Bool("b%d" % i) for i in range(8)]
        a = list(r[:3])
        trap = z3.BoolVal(False)
        for op, x, y, z, k in cells_of(LEAF[name]):
            if op == 1:
                r[x] = bv(k)
            elif op == 2:
                r[x] = r[y]
            elif op == 3:
                r[x] = z3.Concat(z3.BitVecVal(k, 32), z3.Extract(31, 0, r[y]))
            elif op == 0x10:
                trap = z3.Or(trap, z3.Not(z3.BVAddNoOverflow(r[y], r[z], False)))
                r[x] = r[y] + r[z]
            elif op == 0x11:
                trap = z3.Or(trap, z3.ULT(r[y], r[z]))
                r[x] = r[y] - r[z]
            elif op == 0x12:
                trap = z3.Or(trap, z3.Not(z3.BVMulNoOverflow(r[y], r[z], False)))
                r[x] = r[y] * r[z]
            elif op == 0x13:
                trap = z3.Or(trap, r[z] == 0)
                r[x] = z3.UDiv(r[y], r[z])
            elif op == 0x20:
                b[x] = r[y] == r[z]
            elif op == 0x21:
                b[x] = z3.ULT(r[y], r[z])
            elif op == 0x22:
                r[x] = z3.If(b[z], r[y], r[x])
            else:
                raise RuntimeError("no symbolic rule for op %02x" % op)
        one = lambda c: z3.If(c, bv(1), bv(0))  # noqa: E731
        if name == "span_ok":
            ok = z3.And(z3.ULE(a[0], a[2]), z3.ULE(a[1], a[2] - a[0]))
            good = z3.And(r[0] == one(ok), b[0] == ok)
        else:
            exact = (wide(a[0]) + wide(a[1]) if name == "sat_add"
                     else wide(a[0]) * wide(a[1]))
            over = z3.UGT(exact, z3.BitVecVal(MAX, 128))
            good = z3.And(r[0] == z3.If(over, bv(MAX), z3.Extract(63, 0, exact)),
                          r[1] == one(over), b[0] == over)
        s = z3.Solver()
        s.set("timeout", 30000)
        s.add(z3.Or(trap, z3.Not(good)))
        verdict = str(s.check())
        print("z3 %-8s %s" % (name, {"unsat": "proved for every input",
                                      "sat": "REFUTED", "unknown": "no verdict"}
                               [verdict]))
        if verdict == "sat":
            fail("z3 counterexample for %s: %s" % (name, s.model()))
        if verdict == "unknown":
            print("z3",name,"inconclusive",s.reason_unknown())
        note("z3 " + {"unsat": "proofs", "sat": "refutations",
                      "unknown": "inconclusive"}[verdict])


# ------------------------------------------------------------------ mutation

REVIEWED = """
sat_mul 9:1+ 9:2+ 12:0+
span_ok 7:2-
varint_get 3:2+ 3:3+ 11:5+ 11:5- 11:6+ 11:6- 11:7+ 11:7- 14:4+ 14:4- 14:5+ 14:5-
varint_get 14:6+ 14:6- 14:7+ 14:7- 15:2- 15:4+ 15:4- 15:5+ 15:5- 15:6+ 15:6- 15:7-
varint_get 17:3- 19:2- 22:0+ 25:0+ 25:4+ 27:2+ 27:3- 28:2- 48:0+
varint_put 10:0+ 13:0+
lib/fit.emp 18:0+ 20:1+ 21:1+ 21:2+ 21:2- 36:2-
lib/crc32.emp 0:0+ 0:1+ 0:1- 1:2+ 1:2- 2:0- 2:4+ 2:4- 2:5+ 2:5- 2:6+ 2:6- 2:7+ 2:7-
lib/crc32.emp 11:1+ 12:0+ 21:0+ 21:1+ 22:0+
lib/frame_enc.emp 0:0+ 0:1+ 0:1- 1:2+ 1:2- 7:0+ 8:1+ 28:0+ 30:0+ 30:1+ 31:0+ 41:0+
lib/frame_enc.emp 41:1+ 42:0+ 65:0+ 66:0+
lib/frame_dec.emp 0:0+ 0:1+ 0:1- 1:2+ 1:2- 8:1+ 9:0+ 18:0+ 18:1+ 74:0+ 75:1+ 76:1+
lib/frame_dec.emp 76:1- 77:1+ 77:1- 82:3- 92:0+ 93:1- 94:0+ 107:0+ 108:0+ 132:0+
lib/frame_dec.emp 133:0+ 134:0+ 136:0+ 155:0+ 156:0+
"""


def mutation(limit=None):
    """Add or subtract one in one byte of one cell. Who notices?

    REVIEWED lists, as cell:byte and sign, the survivors that were each read
    and found to compute the same function (reasons in the README). Any other
    survivor, or a listed one that no longer survives, fails the run.
    """
    tally, alive = {}, set()

    def judge(who, cell_no, byte, delta, how):
        if how == "survived":
            alive.add("%s %d:%d%s" % (who, cell_no, byte, "+" if delta == 1 else "-"))
        tally[how] = tally.get(how, 0) + 1

    for name, m in MAN["leaves"].items():
        base = IMG[m["harness"]]
        cases = leaf_cases(name)[:limit]
        for pos in range(len(LEAF[name])):
            for delta in (1, 255):
                mut = bytearray(base)
                mut[m["at"] + pos] = (mut[m["at"] + pos] + delta) & 0xFF
                mut = bytes(mut)
                raw = mut[m["at"]:m["at"] + len(LEAF[name])]
                if isinstance(blocks.decode(mut), model.Result):
                    how = "rejected by the validator"
                elif verify_leaf(cells_of(raw), m["args"], m["results"],
                                 m["memory_ops"]):
                    how = "refused by the L0 check"
                elif any(leaf_case(name, a, d, mut) for a, d in cases):
                    how = "wrong answer in the harness"
                else:
                    how = "survived"
                judge(name, pos // 8, pos % 8, delta, how)
    print("leaf mutants:", json.dumps(tally, sort_keys=True))
    tally = {}
    for path in IMAGE_ORACLE:              # the glue cells of the library images
        base, m = IMG[path], MAN["images"][path]
        inside = set()
        for name, at in m["splices"]:
            inside.update(range(at, at + len(LEAF[name])))
        cases = image_cases(path)[:limit]
        for pos in range(16, len(base)):
            if pos in inside:
                continue
            for delta in (1, 255):
                mut = bytearray(base)
                mut[pos] = (mut[pos] + delta) & 0xFF
                mut = bytes(mut)
                if isinstance(blocks.decode(mut), model.Result):
                    how = "rejected by the validator"
                elif any(image_case(path, inp, mut) for inp in cases):
                    how = "wrong answer from the image"
                else:
                    how = "survived"
                judge(path, (pos - 16) // 8, pos % 8, delta, how)
    print("glue mutants:", json.dumps(tally, sort_keys=True))
    reviewed = set()
    for line in REVIEWED.split("\n"):
        who, *marks = line.split() or [""]
        reviewed.update("%s %s" % (who, mark) for mark in marks)
    for item in sorted(alive - reviewed):
        fail("unreviewed surviving mutant: " + item)
    for item in sorted(reviewed - alive):
        fail("reviewed mutant no longer survives: " + item)
    note("surviving mutants, all reviewed", len(alive & reviewed))


# ------------------------------------------------------------------- vectors

def shape(r):
    return {"status": r.status, "offset": r.offset, "steps": r.spent,
            "size": len(r.output), "value": str(r.value), "bound": r.bound,
            "output": r.output.hex()}


def vectors():
    """At most 64 requests per image, in the JSON shape the runner prints."""
    doc = {}
    for path, m in MAN["images"].items():
        if path.startswith("leaf/"):
            name = path[5:-4]
            inputs = [struct.pack("<4Q", *a) + d for a, d in leaf_cases(name)[:57]]
        else:
            inputs = image_cases(path)
            step = max(1, len(inputs) // 57)
            inputs = (inputs[:29] + inputs[29::step])[:57]
        reqs = [(i, 1 << 20) for i in inputs]
        first = next(i for i in inputs if blocks.run(IMG[path], i).status == 0)
        spent = blocks.run(IMG[path], first).spent
        reqs += [(first, 0), (first, 1), (first, spent - 1), (first, spent),
                 (first, (1 << 20) + 1), (first[:-1], 1 << 20), (first[:-1], 0)]
        doc[path] = [{"input": i.hex(), "budget": b,
                      "result": shape(blocks.run(IMG[path], i, b))}
                     for i, b in reqs]
    return (json.dumps(doc, indent=0, sort_keys=True) + "\n").encode()


# ------------------------------------------------- limits of "paste anywhere"

def review_checks():
    """Literal expectations added after external review. No oracle function.

    These bound the splicing claim: what a paste site must provide, and what
    differs from site to site even when the leaf bytes are identical.
    """
    def expect(what, got, want):
        note("paste-site limit checks")
        if got != want:
            fail("%s: got %r, expected %r" % (what, got, want))

    IF4, ENDIF, RET = cell(0x30, 4, 0, 0, 0), cell(0x32, 0, 0, 0, 0), cell(0, 0, 0, 0, 0)
    # Nesting: a leaf of depth d is valid under at most 16 - d open blocks.
    for name, m in MAN["leaves"].items():
        d = m["depth"]
        for outer in (16 - d, 17 - d):
            t = blocks.decode(wrap(1, 0, 0, IF4 * outer + LEAF[name] + ENDIF * outer + RET))
            ok = not isinstance(t, model.Result)
            expect("%s under %d blocks" % (name, outer), ok, outer == 16 - d)
            if not ok:
                expect("%s nesting diagnostic" % name, t.status, 14)
    # varint_get: any offset at or above 2048 with end beyond it traps 36 at
    # the leaf's read cell (cell 8). No bytes available never traps.
    m = MAN["leaves"]["varint_get"]
    img = IMG[m["harness"]]
    for off, end, want in (
            (2048, 2049, 36), (2049, 2050, 36), (5000, MAX, 36), (1 << 32, MAX, 36),
            (MAX - 1, MAX, 36), (2048, 2048, 1), (2049, 2048, 1), (MAX, 0, 1),
            (MAX, MAX, 1), (2047, 2048, 0), (2047, MAX, 0)):
        r = blocks.run(img, struct.pack("<4Q", off, end, 0, 0) + b"\x80" * 64)
        if want == 36:
            expect("varint_get %d,%d" % (off, end), (r.status, r.offset, r.output),
                   (36, m["at"] + 8 * 8, b""))
        else:      # scratch beyond the 64 data bytes is zero: value 0 at 2047
            expect("varint_get %d,%d" % (off, end),
                   (r.status,) + struct.unpack("<3Q", r.output[:24]),
                   (0, 0, 2048 if want == 0 else 0, want))
    # Fuel: a leaf is not atomic. The budget can end on any of its cells, and
    # the diagnostic names an image offset, which depends on the paste site.
    m = MAN["leaves"]["crc32"]
    before = 3 + (5 * 64 + 2) + 24 + 8 + 8        # harness steps before the leaf
    for inside in (0, 3):
        r = blocks.run(IMG[m["harness"]], bytes(96), before + inside)
        expect("budget ends in crc32 cell %d" % inside,
               (r.status, r.offset, r.spent, r.value, r.output),
               (32, m["at"] + 8 * inside, before + inside, 0, b""))
    # Region size: load is bounded by the image's L and emit by its O, so the
    # same bytes trap in one image and not in another.
    for size, n, want in ((16, 16, 0), (16, 17, 36), (8, 8, 0), (8, 9, 36)):
        head = cell(1, 2, 0, 0, n)                # r0 = r1 = 0, r2 = n
        r = blocks.run(wrap(1, 0, size, head + LEAF["emit"] + RET))
        expect("emit %d into O=%d" % (n, size), (r.status, r.offset if want else NONE),
               (want, 16 + 8 + 8 * 3 if want else NONE))
        r = blocks.run(wrap(1, size, 0, head + LEAF["load"] + RET), bytes(size))
        expect("load %d from L=%d" % (n, size), (r.status, r.offset if want else NONE),
               (want, 16 + 8 + 8 * 2 if want else NONE))
    # Scratch is shared: a leaf owns none of it. varint_put overwrites whatever
    # the caller kept at its target, and a paste in a loop multiplies its cost.
    one = blocks.decode(wrap(1, 0, 0, LEAF["crc32"] + RET)).bound - 1
    rep = blocks.decode(wrap(1, 0, 0, cell(0x33, 0, 8, 0, 7) + LEAF["crc32"]
                             + cell(0x32, 1, 0, 0, 0) + RET)).bound - 1
    expect("crc32 cost inside REPEAT 7", rep, 1 + 7 * (one + 1))
    t = blocks.decode(wrap(1, 0, 0, cell(0x33, 0, 8, 0, 89) + LEAF["crc32"]
                           + cell(0x32, 1, 0, 0, 0) + RET))
    expect("crc32 inside REPEAT 89 exceeds the cost cap",
           isinstance(t, model.Result) and t.status, 15)


def main():
    args = sys.argv[1:]
    static_checks()
    review_checks()
    z3_proofs()
    proofs = COUNT.get("z3 proofs", 0)
    if proofs != 3 and "--require-z3" in args:
        fail("strict mode requires all three z3 proofs")
        return 1
    leaf_tests("--full" in args)
    image_tests()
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
    if FAIL:
        print("%d failed checks" % len(FAIL))
    elif proofs != 3:
        print("Required tests passed. Symbolic coverage incomplete (%d of 3 proved)." % proofs)
    else:
        print("Required tests passed. All three symbolic checks proved.")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
