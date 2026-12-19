"""Checks for the Emperor stream consumer (tally.emp, tally_fast.emp).

Reads shipped bytes as data. Never imports a generator. tools/blocks.py is
the machine oracle. Expected answers come from the plain Python below.

    python library/stream/check.py             default run
    python library/stream/check.py --mutate    also mutate every glue byte of tally.emp
    python library/stream/check.py --vectors   rewrite vectors.json from the oracle

No assert statements: results are the same with and without -O.
A pass is agreement under the Python model. No native engine is involved.
"""
import hashlib
import json
import random
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
import blocks  # noqa: E402
import model   # noqa: E402

MAX, NONE, CAP = (1 << 64) - 1, (1 << 32) - 1, 1 << 20
MAN = json.loads((HERE / "manifest.json").read_text())
PMAN = json.loads((ROOT / "library" / "manifest.json").read_text())
IMG = {p: (HERE / p).read_bytes() for p in MAN["images"]}
PLAIN, FAST = "tally.emp", "tally_fast.emp"
FRAME_DEC = (ROOT / "library" / "lib" / "frame_dec.emp").read_bytes()
FIELDS = ("count", "sum", "max", "total", "crc", "status", "overflow", "carry_len")
ORDER = (("status", 3), ("overflow", 1), ("carry_len", 9), ("n", 160),
         ("final", 1), ("crc", (1 << 32) - 1))        # validation order, maxima
FAIL, COUNT = [], {}


def note(key, n=1):
    COUNT[key] = COUNT.get(key, 0) + n


def fail(msg):
    FAIL.append(msg)
    if len(FAIL) <= 20:
        print("FAIL", msg)


def leb(v):
    out = bytearray()
    while True:
        out.append((v & 0x7F) | (0x80 if v >> 7 else 0))
        v >>= 7
        if not v:
            return bytes(out)


def request(state, data=b"", final=0, n=None, carry=b""):
    """256 input bytes. `state` maps field names to integers (default 0)."""
    words = [state.get(f, 0) for f in FIELDS]
    return (struct.pack("<8Q", *words) + carry.ljust(16, b"\0")[:16]
            + struct.pack("<2Q", len(data) if n is None else n, final)
            + data.ljust(160, b"\0")[:160])


# ------------------------------------------------------------------ oracle

def get(buf, pos):
    """One varint at buf[pos:]. Returns (value, next, status, steps, dead, kind).

    steps and dead describe the pilot varint_get leaf: cells charged, and how
    many of its ten iterations do nothing because the answer is already known.
    """
    val = 0
    for i in range(10):
        if pos + i >= len(buf):
            return 0, 0, 1, 6 + 22 * i + 3 * (10 - i) + 13, 10 - i, "short"
        b = buf[pos + i]
        if (b & 0x7F) << (7 * i) > MAX:
            return 0, 0, 2, 6 + 22 * 9 + 17 + 7, 0, "overflow"
        val |= (b & 0x7F) << (7 * i)
        if b < 0x80:
            steps = 6 + 22 * i + 30 + 3 * (9 - i) + 7
            if b == 0 and i:
                return 0, 0, 2, steps, 9 - i, "end"
            return val, pos + i + 1, 0, steps, 9 - i, "end"
    return 0, 0, 2, 6 + 220 + 13, 0, "long"


def step(inp, fast=False):
    """One call. Returns (status, offset, value, output, steps, saving).

    `saving` is the number of charged cells a one-cell structured BREAK could
    remove from the plain image. It is an estimate, not a measurement.
    """
    w = dict(zip(FIELDS, struct.unpack_from("<8Q", inp)))
    w["n"], w["final"] = struct.unpack_from("<2Q", inp, 80)
    spent = 485
    for name, top in ORDER:
        spent += 6 if name == "crc" else 5
        if w[name] > top:
            return 37, MAN["images"][PLAIN]["marks"]["require_" + name], 0, b"", spent, 0
    carry = inp[64:64 + w["carry_len"]]
    tail = lambda cl: 3 + 322 + 3 + 5 * cl + 2 + 1  # noqa: E731
    if w["status"]:
        out = inp[:64] + carry
        return 0, NONE, w["status"], out.ljust(80, b"\0"), spent + 3 + 2 + tail(len(carry)), 0
    buf = carry + inp[96:96 + w["n"]]
    spent += 3 + 14 + 5 * len(carry) + 2 + 5 * w["n"] + 2 + 1
    pos, status, live, saving = 0, 0, 0, 0
    for _ in range(len(buf)):
        value, nxt, st, vg, dead, kind = get(buf, pos)
        live += 1
        one = pos < len(buf) and buf[pos] < 0x80
        if fast:
            cost = 2 + (5 if pos < len(buf) else 1) + (5 if one else 4 + vg)
        else:
            cost = 2 + vg
        spent += cost + (25 if st == 0 else 11)
        if dead and kind == "end":
            saving += 3 * dead - 1
        elif dead > 1:
            saving += 3 * (dead - 1)
        if st:
            status = 2 if st == 2 else 0
            break
        pos = nxt
        if w["count"] == MAX:
            return 33, None, 0, b"", None, 0
        w["count"] += 1
        w["max"] = max(w["max"], value)
        w["overflow"] |= int(w["sum"] + value > MAX)
        w["sum"] = min(w["sum"] + value, MAX)
    idle = len(buf) - live
    spent += 2 * idle
    if idle:
        saving += 2 * idle - 1
    w["crc"] = zlib.crc32(buf[:pos], w["crc"])
    if w["total"] + pos > MAX:
        return 33, None, 0, b"", None, 0
    w["total"] += pos
    left = len(buf) - pos
    spent += 6 + 46 * pos + 7 + 4 + 8 + 1 + 2 + 7 + 1
    if status == 0:
        spent += 1 + 4 + (5 if w["final"] else 1) + 1
        if w["final"]:
            status = 3 if left else 1
    else:
        spent += 1
    w["status"] = status
    w["carry_len"] = left if status == 0 else 0
    out = struct.pack("<8Q", *(w[f] for f in FIELDS)) + buf[pos:pos + w["carry_len"]]
    return 0, NONE, status, out.ljust(80, b"\0"), spent + tail(w["carry_len"]), saving


def whole(stream):
    """The answer for a complete stream, written without any notion of calls."""
    count = total = high = pos = over = 0
    status = 1
    while pos < len(stream):
        val, i = 0, 0
        while True:
            if pos + i >= len(stream):
                status = 3
                break
            b = stream[pos + i]
            val |= (b & 0x7F) << (7 * i)
            i += 1
            if b < 0x80:
                if val > MAX or (b == 0 and i > 1):
                    status = 2
                break
            if i == 10:
                status = 2
                break
        if status != 1:
            break
        pos += i
        count += 1
        high = max(high, val)
        total += val
    if total > MAX:
        total, over = MAX, 1
    return status, struct.pack("<8Q", count, total, high, pos, zlib.crc32(stream[:pos]),
                               status, over, 0).ljust(80, b"\0")


# ------------------------------------------------------------------ running

def call(path, inp, budget=CAP):
    return blocks.run(IMG[path], inp, budget)


def one_case(inp, images=None):
    """Both images against the oracle for one request. None or a mismatch."""
    for path in images or IMG:
        status, offset, value, output, steps, _ = step(inp, path == FAST)
        r = blocks.run((images or IMG)[path], inp)
        if status == 33:
            if (r.status, r.value, r.output) != (33, 0, b""):
                return "%s: expected trap 33, got %d" % (path, r.status)
            continue
        if (r.status, r.value, r.output) != (status, value, output):
            return "%s: status %d value %d" % (path, r.status, r.value)
        if status == 0 and r.offset != NONE:
            return "%s: offset" % path
        if status == 37 and (r.offset, r.spent) != (offset, steps):
            return "%s: trap 37 at %d after %d" % (path, r.offset, r.spent)
        if status == 0 and r.spent != steps:
            return "%s: %d steps, formula says %d" % (path, r.spent, steps)
        if r.bound != MAN["images"][path]["W"] or r.spent > r.bound:
            return "%s: bound" % path
    return None


def feed(path, stream, pieces, separate_end=False, budget=CAP):
    """The whole caller: cut, call, adopt the returned state. Nothing else.

    Returns (value, state, calls, steps). `pieces` are fragment sizes; any
    piece above 160 bytes is cut further, which is the only arithmetic here.
    """
    cuts, at = [], 0
    for size in pieces:
        while size > 160:
            cuts.append(stream[at:at + 160])
            at, size = at + 160, size - 160
        cuts.append(stream[at:at + size])
        at += size
    while at < len(stream):
        cuts.append(stream[at:at + 160])
        at += 160
    if separate_end or not cuts:
        cuts.append(b"")
    state, calls, steps, value = bytes(80), 0, 0, 0
    for i, part in enumerate(cuts):
        last = int(i == len(cuts) - 1)
        r = blocks.run(IMG[path], state + struct.pack("<2Q", len(part), last)
                       + part.ljust(160, b"\0"), budget)
        calls, steps = calls + 1, steps + r.spent
        if r.status:
            return ("trap", r.status), state, calls, steps
        state, value = r.output, r.value
        if value:
            break
    return value, state, calls, steps


# -------------------------------------------------------------------- cases

def records(rng, kind, size):
    out = bytearray()
    while len(out) < size:
        if kind == "small":
            v = rng.randrange(128)
        elif kind == "u32":
            v = rng.getrandbits(32)
        elif kind == "u64":
            v = rng.getrandbits(64)
        else:
            v = rng.getrandbits(rng.choice((0, 3, 7, 8, 14, 15, 21, 35, 56, 63, 64)))
        out += leb(v)
    return bytes(out)


def spec_stream():
    """Real text as data: each code point of spec/1.md as one varint."""
    text = (ROOT / "spec" / "1.md").read_text(encoding="utf-8")
    return b"".join(leb(ord(ch)) for ch in text)


def cases():
    """Single requests, sharpest first. The order is frozen by vectors.json."""
    rng = random.Random("emperor stream cases")
    blob = lambda n: bytes(rng.randrange(256) for _ in range(n))  # noqa: E731
    out = [request({}), request({}, final=1),
           request({}, bytes([5, 0x80, 1, 0xFF, 0x7F, 3]), final=1),
           request({}, b"\x80"), request({}, b"\x80", final=1),
           request({"carry_len": 1}, b"\x01", carry=b"\x80"),
           request({"carry_len": 9}, b"\x01", carry=b"\xff" * 9),
           request({"carry_len": 9}, b"\x02", carry=b"\xff" * 9),
           request({"carry_len": 9}, b"\x80\x05", carry=b"\x80" * 9),
           request({"carry_len": 2}, b"\x00\x07", carry=b"\x80\x80"),
           request({"sum": MAX - 5, "count": 9}, bytes([5, 1, 0])),
           request({"sum": MAX, "overflow": 1, "max": 7}, bytes([0, 9])),
           request({"crc": 0xFFFFFFFF, "total": 12345}, b"abc"),
           request({}, bytes(160)), request({}, b"\x7f" * 160, final=1),
           request({}, records(rng, "u64", 150) + b"\xff" * 10),
           request({"carry_len": 9}, b"\xff" * 160, carry=b"\xff" * 9),
           request({}, b"\x05" * 159 + b"\x80"),
           request({}, b"\x05" * 159 + b"\x80", final=1)]
    for name, top in ORDER:                        # each bound, both sides
        for v in (top, top + 1, 256, 1 << 32, 1 << 63, MAX):
            key = {name: v} if name in FIELDS else {}
            out.append(request(key, b"\x01\x02", carry=b"\x80" * 9,
                               n=v if name == "n" else None,
                               final=v if name == "final" else 0))
    out.append(request({"status": 9, "overflow": 2, "carry_len": 99}, n=999))
    out.append(request({"overflow": 2, "crc": 1 << 40}))
    for status in (1, 2, 3):                       # terminal states pass through
        out.append(request({"status": status, "count": 3, "sum": 99, "crc": 77,
                            "carry_len": 4}, b"\x01\x02\x03", final=1, carry=blob(16)))
        out.append(request({"status": status}, blob(160)))
    out.append(request({"count": MAX}, b"\x01"))   # crafted state: trap 33
    out.append(request({"total": MAX}, b"\x01"))
    out.append(request({"count": MAX, "total": MAX}))
    for _ in range(500):
        kind = rng.choice(("small", "u32", "u64", "mixed", "noise"))
        n = rng.choice((0, 1, 2, 9, 10, 11, 80, 159, 160, rng.randrange(161)))
        data = blob(n) if kind == "noise" else records(rng, kind, n + 10)[:n]
        cl = rng.choice((0, 0, 1, 5, 9, rng.randrange(10)))
        carry = (records(rng, "u64", 30)[rng.randrange(10):][:cl] if rng.random() < 0.7
                 else blob(cl)).ljust(cl, b"\x80")
        state = {"count": rng.getrandbits(rng.choice((0, 8, 40))),
                 "sum": rng.choice((0, rng.getrandbits(40), MAX - rng.getrandbits(34),
                                    MAX - rng.randrange(300))),
                 "max": rng.getrandbits(rng.choice((0, 7, 64))),
                 "total": rng.getrandbits(40), "crc": rng.getrandbits(32),
                 "overflow": rng.randrange(2), "carry_len": cl}
        out.append(request(state, data, final=rng.randrange(2),
                           carry=carry + blob(16 - cl)))
    return out


# -------------------------------------------------------------------- tests

def static_checks():
    for path, m in MAN["images"].items():
        raw = IMG[path]
        t = blocks.decode(raw)
        if isinstance(t, model.Result):
            fail("%s rejected" % path)
            continue
        if (hashlib.sha256(raw).hexdigest(), t.bound, len(raw)) != (
                m["sha256"], m["W"], m["bytes"]):
            fail("manifest fields " + path)
        for name, at in m["splices"]:
            pm = PMAN["leaves"][name]
            piece = raw[at:at + 8 * pm["cells"]]
            if hashlib.sha256(piece).hexdigest() != pm["sha256"]:
                fail("%s: %s at %d is not the pilot leaf" % (path, name, at))
            note("pastes identical to the frozen pilot leaf")
        note("images statically checked")


def call_tests():
    for inp in cases():
        bad = one_case(inp)
        if bad:
            fail("request %s...: %s" % (inp[:8].hex(), bad))
        note("single requests, each on both images")
    marks = MAN["images"][PLAIN]["marks"]
    if marks != MAN["images"][FAST]["marks"]:
        fail("the two images do not share their validation offsets")
    # First failing field wins, in the documented order.
    r = call(PLAIN, request({"status": 9, "overflow": 2, "carry_len": 99}, n=999))
    if (r.status, r.offset) != (37, marks["require_status"]):
        fail("validation order")
    # A trap publishes nothing, the caller still holds the old state, and the
    # same request repeated gives the same answer. Retrying cannot double count.
    inp = request({"count": 4, "carry_len": 1}, records(random.Random(1), "u32", 100),
                  carry=b"\x81")
    good = call(PLAIN, inp)
    for budget in (0, 1, 600, good.spent - 1):
        r = call(PLAIN, inp, budget)
        if (r.status, r.value, r.output) != (32, 0, b""):
            fail("short budget %d published something" % budget)
        note("short-budget calls")
    again = call(PLAIN, inp, good.spent)
    if good.status or again != good:
        fail("retry after a refused budget differs")


def stream_tests():
    rng = random.Random("emperor stream splits")
    streams = [("spec/1.md code points", spec_stream())]
    for kind, size in (("small", 700), ("u32", 900), ("u64", 900), ("mixed", 1500),
                       ("mixed", 5), ("small", 1)):
        streams.append((kind, records(rng, kind, size)))
    streams.append(("empty", b""))
    base = records(rng, "mixed", 400)
    for label, bad in (("non-minimal", b"\x80\x00"), ("too long", b"\x80" * 10 + b"\x01"),
                       ("above 64 bits", b"\xff" * 9 + b"\x02"),
                       ("cut inside a record", b"\xff\xff")):
        for at in (0, 157, 160, 163, 400):
            head = records(random.Random(at), "mixed", at) if at else b""
            after = b"" if label == "cut inside a record" else base[:50]
            streams.append((label, head + bad + after))
    for label, s in streams:
        want_status, want_state = whole(s)
        plans = [[], [160] * (len(s) // 160 + 1), [1] * min(len(s), 260),
                 [0, 0] + [159] * (len(s) // 159 + 1), [9, 10, 11] * (len(s) // 30 + 1)]
        for _ in range(4):
            plans.append([rng.choice((0, 1, 2, 3, 9, 10, 11, 37, 159, 160, 161, 400))
                          for _ in range(len(s) // 20 + 2)])
        for i, plan in enumerate(plans):
            for path in IMG:
                value, state, calls, _ = feed(path, s, plan, separate_end=bool(i & 1))
                if (value, state) != (want_status, want_state):
                    fail("%s, plan %d, %s: status %r" % (label, i, path, value))
                note("fragmented stream runs")
                note("calls inside stream runs", calls)
    # While running, bytes fed = total + carry_len. A caller can check that.
    s, fed, state = records(rng, "u64", 600), 0, bytes(80)
    while fed < len(s):
        part = s[fed:fed + rng.randrange(0, 40)]
        r = call(FAST, state + struct.pack("<2Q", len(part), 0) + part.ljust(160, b"\0"))
        state, fed = r.output, fed + len(part)
        total, clen = struct.unpack_from("<Q", state, 24)[0], struct.unpack_from("<Q", state, 56)[0]
        if total + clen != fed or clen > 9:
            fail("byte accounting at %d" % fed)
        note("byte-accounting calls")
    # What the design does NOT prevent: the caller feeding a fragment twice.
    s = records(rng, "small", 300)
    once = feed(PLAIN, s, [160])
    twice = feed(PLAIN, s[:160] + s[:160] + s[160:], [160])
    if once[1] == twice[1]:
        fail("a duplicated fragment went unnoticed in the state (unexpected)")


def frame(payload):
    body = leb(len(payload)) + payload
    return body + struct.pack("<I", zlib.crc32(body))


def transport_tests():
    """Wire chunks -> frozen pilot frame_dec.emp -> payloads -> tally.

    Records straddle frame boundaries and frames straddle wire chunks. The
    caller logic for the decoder is the pilot's: append, call, drop consumed.
    """
    rng = random.Random("emperor stream transport")
    for trial, kind in enumerate(("mixed", "u64", "small", "mixed")):
        s = records(rng, kind, 2500)
        wire, at = b"", 0
        while at < len(s):
            size = rng.choice((0, 1, 7, 100, 248, rng.randrange(249)))
            wire, at = wire + frame(s[at:at + size]), at + size
        buf, state, value, calls = b"", bytes(80), 0, 0
        while wire or buf:
            take = min(rng.randrange(1, 120), 254 - len(buf), len(wire))
            buf, wire = buf + wire[:take], wire[take:]
            d = blocks.run(FRAME_DEC, struct.pack("<H", len(buf)) + buf.ljust(254, b"\0"))
            calls += 1
            st, used, ln = d.value & 0xFF, d.value >> 16 & 0xFFFF, d.value >> 32
            if st == 1:
                buf, payload = buf[used:], d.output[:ln]
                for cut in range(0, len(payload), 160):
                    part = payload[cut:cut + 160]
                    r = call(FAST if trial & 1 else PLAIN, state
                             + struct.pack("<2Q", len(part), 0) + part.ljust(160, b"\0"))
                    state, value, calls = r.output, r.value, calls + 1
            elif st != 0 or (not take and not wire) or calls > 5000:
                fail("transport trial %d stuck, decoder status %d" % (trial, st))
                break
        r = call(PLAIN, state + struct.pack("<2Q", 0, 1) + bytes(160))
        if (r.value, r.output) != whole(s):
            fail("transport trial %d differs from the whole-stream answer" % trial)
        note("transport chains through pilot frame_dec.emp")
        note("calls inside transport chains", calls + 1)


def cost_report():
    """Charged cells per stream byte: plain, fast path, and a BREAK estimate."""
    rng = random.Random("emperor stream costs")
    rows = []
    for label, s in (("spec/1.md code points", spec_stream()),
                     ("32-bit values", records(rng, "u32", 4000)),
                     ("64-bit values", records(rng, "u64", 4000))):
        plain = feed(PLAIN, s, [])
        fast = feed(FAST, s, [])
        state, saving, crc, moves = bytes(80), 0, 0, 0
        for at in list(range(0, len(s), 160)) or [0]:
            part = s[at:at + 160]
            inp = (state + struct.pack("<2Q", len(part), int(at + 160 >= len(s)))
                   + part.ljust(160, b"\0"))
            res = step(inp)
            state, saving = res[3], saving + res[5]
            consumed = struct.unpack_from("<Q", state, 24)[0]
            moves += 485 + 5 * len(part) + 330
        crc = 46 * len(s)
        n = whole(s)
        count = struct.unpack_from("<Q", n[1])[0]
        if plain[:2] != n or fast[:2] != n or consumed != len(s):
            fail("cost run " + label)
        rows.append((label, len(s), count, plain[3], fast[3], plain[3] - saving, crc))
    print("charged cells          bytes records    plain     fast  BREAK est.   crc part")
    for label, size, count, p, f, b, crc in rows:
        print("%-22s %5d %7d %8d %8d %11d %10d" % (label, size, count, p, f, b, crc))
        print("%-22s per byte        %8.1f %8.1f %11.1f %10.1f" % (
            "", p / size, f / size, b / size, crc / size))
    return rows


# ------------------------------------------------------------------ mutation

REVIEWED = """
0:0+ 0:1+ 37:0+ 38:2+ 42:3+ 46:0+ 55:0+ 55:1+ 56:0+ 65:1- 74:0+ 75:0+ 133:0+
139:1+ 152:2+ 152:2- 155:2- 162:0+ 194:0- 200:0- 206:2+ 213:0- 215:0- 229:0+
230:1+ 231:0+
"""


def mutation():
    """+1 and -1 on every glue byte of tally.emp, against all single requests
    (answer and exact step count). Survivors must be listed in REVIEWED."""
    base, m = IMG[PLAIN], MAN["images"][PLAIN]
    inside = set()
    for name, at in m["splices"]:
        inside.update(range(at, at + 8 * PMAN["leaves"][name]["cells"]))
    battery = cases()
    tally, alive = {}, set()
    for pos in range(16, len(base)):
        if pos in inside:
            continue
        for delta in (1, 255):
            mut = bytearray(base)
            mut[pos] = (mut[pos] + delta) & 0xFF
            mut = bytes(mut)
            if isinstance(blocks.decode(mut), model.Result):
                how = "rejected by the validator"
            elif any(one_case(inp, {PLAIN: mut}) for inp in battery):
                how = "wrong answer or wrong step count"
            else:
                how = "survived"
                alive.add("%d:%d%s" % ((pos - 16) // 8, pos % 8, "+" if delta == 1 else "-"))
            tally[how] = tally.get(how, 0) + 1
    print("glue mutants:", json.dumps(tally, sort_keys=True))
    reviewed = set(REVIEWED.split())
    for item in sorted(alive - reviewed, key=lambda t: int(t.split(":")[0])):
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
    """64 requests per image, in the JSON field names the runner prints."""
    doc, inputs = {}, cases()[:57]
    for path in IMG:
        first = inputs[2]
        spent = call(path, first).spent
        reqs = [(i, CAP) for i in inputs] + [
            (first, 0), (first, 1), (first, spent - 1), (first, spent),
            (first, CAP + 1), (first[:-1], CAP), (first[:-1], 0)]
        doc[path] = [{"input": i.hex(), "budget": b, "result": shape(call(path, i, b))}
                     for i, b in reqs]
    return (json.dumps(doc, indent=0, sort_keys=True) + "\n").encode()


def main():
    args = sys.argv[1:]
    static_checks()
    call_tests()
    stream_tests()
    transport_tests()
    cost_report()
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
