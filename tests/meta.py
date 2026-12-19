"""A profile 0 evaluator written as a profile 1 image. Fixture bytes, envelope and differential sweeps."""
import argparse
import hashlib
import json
import random
import struct
import sys
from collections import Counter
from pathlib import Path
from control import cell as c, image, repeat, alt, end, done
from cases import cases, word, image as image0, NONE, MAX
import blocks
import model

EX = Path(__file__).resolve().parents[1] / "examples" / "meta"
ROOM = 248
CELLS = (ROOM - 16) // 8
# Registers of the evaluator. Z is never written and stays zero.
Z, ONE, T3, T4, OFF, ST, DG, SP, OP, X, A, ZR, K, B, T1, T2 = range(16)
# Scratch layout. Guest registers are words at 0, guest predicates are bytes at 128.
PRED, ILEN, DLEN, FUEL, COUNT, LENGTH, BASE, VALUE, TABLE = 128, 256, 264, 272, 280, 288, 296, 304, 512


def li(r, k):
    return [c(1, r, k=k)]


def big(r, v):
    return [c(1, r, k=v & NONE), c(3, r, r, k=v >> 32)]


def lds(r, addr):
    return [c(1, r, k=addr), c(0x41, r, r)]


def sts(r, addr, tmp):
    return [c(1, tmp, k=addr), c(0x43, r, tmp)]


def flip(b, tmp):
    """Negate predicate b through an integer. There is no Boolean connective."""
    return [c(1, tmp, k=1), c(0x22, tmp, Z, b), c(0x20, b, tmp, ONE)]


def setf(b, code, off):
    return [c(1, T1, k=code), c(0x22, ST, T1, b), c(1, T1, k=off), c(0x22, DG, T1, b)]


def setr(b, code, delta):
    return [c(1, T1, k=code), c(0x22, ST, T1, b), c(1, T1, k=delta),
            c(0x10, T1, T1, OFF), c(0x22, DG, T1, b)]


def field(dst, src, shift, mask=None):
    ops = [c(1, T2, k=shift), c(0x19, dst, src, T2)]
    if mask is not None:
        ops += [c(1, T2, k=mask), c(0x15, dst, dst, T2)]
    return ops


def fetch():
    """Decode the guest cell at guest offset OFF into OP, X, A (y), ZR and K."""
    return [c(1, T2, k=8), c(0x10, T2, OFF, T2), c(5, T3, T2), c(1, T4, k=255),
            c(0x15, OP, T3, T4),
            c(1, T2, k=8), c(0x19, X, T3, T2), c(0x15, X, X, T4),
            c(1, T2, k=16), c(0x19, A, T3, T2), c(0x15, A, A, T4),
            c(1, T2, k=24), c(0x19, ZR, T3, T2), c(0x15, ZR, ZR, T4),
            c(1, T2, k=32), c(0x19, K, T3, T2)]


def put(r):
    return [c(1, T1, k=8), c(0x12, T1, T1, X), c(0x43, r, T1)]


def trap(code):
    return [c(1, ST, k=code), c(2, DG, OFF)]


def when(op, *body):
    out = [c(1, T1, k=op), c(0x20, 1, OP, T1), c(0x30, 1)]
    for part in body:
        out += part if isinstance(part, list) else [part]
    return out + [end]


def guard(b, taken, other):
    return [c(0x30, b), *taken, alt, *other, end]


def evaluator():
    p = li(ONE, 1)
    # Operand limits by opcode: x, y, z limits in three bytes, then whether k is free.
    for op, (xl, yl, zl, kl) in sorted(model.SHAPES.items()):
        p += li(T1, xl | yl << 8 | zl << 16 | (kl > 1) << 24) + li(T2, TABLE+8*op)
        p += [c(0x43, T1, T2)]
    # Envelope: image length, input length, budget. Both parts must fit in the room.
    p += [c(5, T1, Z)] + li(T2, 0xffff) + [c(0x15, A, T1, T2)]
    p += li(T3, 16) + [c(0x19, B, T1, T3), c(0x15, B, B, T2)]
    p += li(T3, 32) + [c(0x19, K, T1, T3)]
    p += [c(0x10, T1, A, B)] + li(T2, ROOM+1) + [c(0x21, 0, T1, T2), c(0x23, 0)]
    p += sts(A, ILEN, T1) + sts(B, DLEN, T1) + sts(K, FUEL, T1)
    p += li(T1, 8) + [c(0x10, T1, T1, A)] + sts(T1, BASE, T2)
    # Header. Lower priority first, so the last conditional move is the first failure.
    p += li(T1, 8) + [c(5, T3, T1)] + li(T1, 16) + [c(5, T4, T1)]
    p += field(K, T4, 32, 0xffff) + [c(0x21, 0, Z, K)] + setf(0, 8, 12)
    p += field(K, T4, 16, 0xffff) + sts(K, LENGTH, T1)
    p += li(T2, 256) + [c(0x21, 0, T2, K)] + setf(0, 7, 10)
    p += li(T2, 0xffff) + [c(0x15, K, T4, T2)] + sts(K, COUNT, T1)
    p += li(T2, 8) + [c(0x12, T2, T2, K)] + li(T1, 16) + [c(0x10, T2, T2, T1)]
    p += [c(0x20, 0, T2, A)] + li(OP, 1) + [c(0x22, OP, Z, 0), c(0x20, 1, K, Z),
                                             c(0x22, OP, ONE, 1), c(0x20, 0, OP, ONE)]
    p += setf(0, 6, 8)
    p += field(K, T4, 48) + [c(0x21, 0, Z, K)] + setf(0, 5, 14)
    p += field(K, T3, 48) + [c(0x21, 0, Z, K)] + setf(0, 5, 6)
    p += field(K, T3, 40, 255) + [c(0x21, 0, Z, K)] + setf(0, 4, 5)
    p += field(K, T3, 32, 255) + [c(0x20, 0, K, ONE)] + flip(0, OP) + setf(0, 3, 4)
    p += li(T2, NONE) + [c(0x15, K, T3, T2)] + li(T2, 0x1a5243a7)
    p += [c(0x20, 0, K, T2)] + flip(0, OP) + setf(0, 2, 0)
    p += li(T2, 16) + [c(0x21, 0, A, T2)] + setf(0, 1, 0)
    # Every cell, ascending. The first cell with a failure ends the scan.
    p += [c(0x20, 0, ST, Z), c(0x30)] + lds(T1, COUNT) + li(OFF, 16)
    p += [repeat(CELLS, T1), c(0x20, 0, ST, Z), c(0x30)] + fetch()
    p += [c(2, T2, OP)] + li(T1, 35) + [c(0x21, 1, T1, OP)] + li(T1, 36)
    p += [c(0x22, T2, T1, 1)] + li(T1, 8) + [c(0x12, T2, T2, T1)] + li(T1, TABLE)
    p += [c(0x10, T2, T2, T1), c(0x41, B, T2)]
    p += li(T2, 24) + [c(0x19, T3, B, T2), c(2, T2, K), c(0x20, 1, T3, ONE),
                       c(0x22, T2, Z, 1), c(0x21, 1, Z, T2)] + setr(1, 11, 4)
    for value, shift, delta in ((ZR, 16, 3), (A, 8, 2), (X, 0, 1)):
        p += li(T2, shift) + [c(0x19, T3, B, T2), c(0x15, T3, T3, T4), c(0x21, 1, value, T3)]
        p += flip(1, T2) + setr(1, 11, delta)
    p += li(T2, 0) + [c(0x20, 1, OP, Z), c(0x22, T2, ONE, 1)] + li(T3, 0) + li(T1, 8)
    p += [c(0x10, T1, T1, OFF)] + lds(T4, ILEN) + [c(0x20, 1, T1, T4), c(0x22, T3, ONE, 1),
                                                    c(0x20, 1, T2, T3)]
    p += flip(1, T2) + setr(1, 10, 0)
    p += [c(0x20, 1, B, Z)] + setr(1, 9, 0)
    p += [end] + li(T1, 8) + [c(0x10, OFF, OFF, T1), done, end]
    # Input length, then budget ceiling.
    p += [c(0x20, 0, ST, Z), c(0x30)] + lds(T2, FUEL) + li(T3, 1 << 20)
    p += [c(0x21, 1, T3, T2)] + li(T1, 13) + [c(0x22, ST, T1, 1)] + li(T1, NONE)
    p += [c(0x22, DG, T1, 1)] + lds(T2, DLEN) + lds(T3, LENGTH) + [c(0x20, 1, T2, T3)]
    p += flip(1, T4) + setf(1, 12, 10) + [end]
    # Execution. Profile 0 is straight-line, so one pass over the cells is enough.
    ops = []
    ops += when(0, li(T1, 8), c(0x12, T1, T1, X), c(0x41, T2, T1), sts(T2, VALUE, T1))
    ops += when(1, put(K))
    ops += when(2, put(A))
    ops += when(3, li(T2, NONE), c(0x15, T2, A, T2), li(T3, 32), c(0x18, T3, K, T3),
                c(0x16, T2, T2, T3), put(T2))
    ops += when(4, lds(T2, LENGTH), c(0x21, 2, A, T2),
                guard(2, lds(T3, BASE) + [c(0x10, T3, T3, A), c(4, T2, T3)] + put(T2), trap(36)))
    ops += when(5, lds(T2, LENGTH), li(T4, 1), c(0x21, 2, A, T2), c(0x30, 2), li(T3, 8),
                c(0x10, T3, T3, A), li(T4, 0), c(0x21, 3, T2, T3), c(0x22, T4, ONE, 3), end,
                c(0x20, 2, T4, Z),
                guard(2, lds(T3, BASE) + [c(0x10, T3, T3, A), c(5, T2, T3)] + put(T2), trap(36)))
    ops += when(0x10, big(T2, MAX), c(0x11, T2, T2, B), c(0x21, 2, T2, A),
                guard(2, trap(33), [c(0x10, T2, A, B)] + put(T2)))
    ops += when(0x11, c(0x21, 2, A, B), guard(2, trap(33), [c(0x11, T2, A, B)] + put(T2)))
    ops += when(0x12, c(2, T3, B), c(0x20, 2, B, Z), c(0x22, T3, ONE, 2), big(T2, MAX),
                c(0x13, T2, T2, T3), c(0x21, 2, T2, A),
                guard(2, trap(33), [c(0x12, T2, A, B)] + put(T2)))
    for op in (0x13, 0x14):
        ops += when(op, c(0x20, 2, B, Z), guard(2, trap(34), [c(op, T2, A, B)] + put(T2)))
    for op in (0x15, 0x16, 0x17):
        ops += when(op, c(op, T2, A, B), put(T2))
    ops += when(0x18, li(T2, 63), c(0x21, 2, T2, B),
                guard(2, trap(35), [c(0x11, T2, T2, B), c(0x19, T3, A, T2), c(0x19, T3, T3, ONE),
                                    c(0x21, 3, Z, T3)]
                      + guard(3, trap(33), [c(0x18, T2, A, B)] + put(T2))))
    ops += when(0x19, li(T2, 63), c(0x21, 2, T2, B),
                guard(2, trap(35), [c(0x19, T2, A, B)] + put(T2)))
    for op in (0x20, 0x21):
        ops += when(op, c(op, 2, A, B), li(T2, 0), c(0x22, T2, ONE, 2), li(T1, PRED),
                    c(0x10, T1, T1, X), c(0x42, T2, T1))
    ops += when(0x22, li(T1, PRED), c(0x10, T1, T1, ZR), c(0x40, T2, T1), c(0x20, 2, T2, ONE),
                c(0x30, 2), put(A), end)
    ops += when(0x23, li(T1, PRED), c(0x10, T1, T1, X), c(0x40, T2, T1), c(0x20, 2, T2, Z),
                c(0x30, 2), trap(37), end)
    p += [c(0x20, 0, ST, Z), c(0x30)] + lds(T1, COUNT) + li(OFF, 16)
    p += [repeat(CELLS, T1), c(0x20, 0, ST, Z), c(0x30)] + lds(T2, FUEL) + [c(0x20, 1, SP, T2)]
    load = fetch() + li(T1, 8) + [c(0x12, T2, A, T1), c(0x41, A, T2),
                                  c(0x12, T2, ZR, T1), c(0x41, B, T2)]
    p += guard(1, trap(32), [c(0x10, SP, SP, ONE)] + load + ops)
    p += [end] + li(T1, 8) + [c(0x10, OFF, OFF, T1), done, end]
    # The first 24 bytes of the guest's reply. The scalar is the guest status.
    p += [c(0x20, 0, ST, Z)] + li(T1, NONE) + [c(0x22, DG, T1, 0)] + lds(T2, VALUE)
    p += li(T1, 32) + [c(0x18, T1, DG, T1), c(0x16, T1, T1, ST), c(0x45, T1, Z)]
    p += li(T3, 8) + [c(0x45, SP, T3)] + li(T3, 16) + [c(0x45, T2, T3), c(0, ST)]
    return image(*p, size=256, output=24)


def check(write=False):
    path = EX / "eval0.emp"
    if write:
        path.write_bytes(evaluator())
    if path.read_bytes() != evaluator():
        raise ValueError("fixture bytes")


def envelope(guest, data=b"", budget=1 << 20):
    if len(guest) + len(data) > ROOM:
        raise ValueError("room")
    return (struct.pack("<HHI", len(guest), len(data), budget) + guest + data).ljust(256, b"\0")


def reply(guest, data, budget):
    return model.run(guest, data, budget).encode()[:24]


def programs(seed, count):
    """Mostly valid guests with interesting operands, then damaged copies."""
    rng = random.Random(seed)
    edge = [0, 1, 2, 7, 8, 63, 64, 255, 256, 1 << 31, NONE, 1 << 32, 1 << 63, MAX-1, MAX]
    ops = sorted(model.SHAPES)[1:]
    for _ in range(count):
        size = rng.choice((0, 0, 1, 7, 8, 9, 16, rng.randrange(0, 40)))
        limit = CELLS - (size+7)//8
        n = limit if rng.random() < 0.05 else rng.randrange(1, limit+1)
        # A small pool makes later cells consume earlier results.
        pool = rng.sample(range(16), rng.choice((2, 3, 4, 16)))
        flags = rng.sample(range(8), rng.choice((1, 2, 8)))
        cells = []

        def pick(limit):
            return 0 if limit == 1 else rng.choice(flags if limit == 8 else pool)

        while len(cells) < n-1:
            roll = rng.random()
            if roll < 0.25 and len(cells) < n-2:
                cells += word(rng.choice(pool), rng.choice(edge) if rng.random() < 0.7
                              else rng.getrandbits(rng.randrange(1, 65)))
                continue
            op = rng.choice(ops)
            xl, yl, zl, kl = model.SHAPES[op]
            cells.append(c(op, pick(xl), pick(yl), pick(zl),
                           rng.choice((0, 1, 8, NONE, rng.getrandbits(32))) if kl > 1 else 0))
        cells.append(c(0, rng.choice(pool)))
        guest = image0(*cells[:n-1], cells[-1], size=size)
        data = bytes(rng.getrandbits(8) for _ in range(size))
        budget = rng.choice((1 << 20, 1 << 20, 1 << 20, n, n-1, rng.randrange(0, n+1),
                             (1 << 20)+1, NONE, 0))
        yield guest, data, budget
        roll = rng.random()
        if roll < 0.35:
            blob = bytearray(guest)
            for _ in range(rng.choice((1, 1, 2))):
                at = rng.randrange(len(blob))
                blob[at] = rng.choice((0, 1, blob[at] ^ (1 << rng.randrange(8)), rng.getrandbits(8)))
            yield bytes(blob), data, budget
        elif roll < 0.45:
            cut = rng.randrange(0, len(guest)+9)
            if cut + len(data) <= ROOM:
                yield (guest + bytes(8))[:cut], data, budget
        elif roll < 0.5 and len(guest) + len(data) < ROOM:
            yield guest, data + b"\0", budget
        elif roll < 0.55 and data:
            yield guest, data[:-1], budget


def shipped(seed):
    """The repository's own profile 0 images that fit, over their documented domains."""
    rng = random.Random(seed)
    root = EX.parent
    words = [0, 1, 2, 3, 4, 10, 14, 18, 160, 255, 1 << 32, 1 << 63, MAX-1, MAX]
    yield (root/"answer.emp").read_bytes(), b"", 1 << 20
    successor = (root/"successor.emp").read_bytes()
    for x in range(256):
        yield successor, bytes([x]), rng.choice((7, 7, 7, 6, rng.randrange(8)))
    prefix = (root/"prefix.emp").read_bytes()
    for pair in range(65536):
        yield prefix, pair.to_bytes(2, "little"), 1 << 20
    reserve = (root/"direct"/"reserve.emp").read_bytes()
    for v in words + [rng.getrandbits(64) for _ in range(3000)]:
        yield reserve, struct.pack("<Q", v), rng.choice((1 << 20, 7, 6, rng.randrange(8)))
    credit = (root/"direct"/"credit.emp").read_bytes()
    for _ in range(12000):
        row = [rng.choice(words) if rng.random() < 0.6 else rng.getrandbits(rng.randrange(1, 65))
               for _ in range(3)]
        yield credit, struct.pack("<QQQ", *row), rng.choice((1 << 20, 14, 13, rng.randrange(15)))


def corpus(seed, count):
    for title, guest, data, budget, _ in cases():
        if len(guest) + len(data) <= ROOM:
            yield guest, data, budget
    for op in range(256):
        for x, y, z, k in ((0, 0, 0, 0), (15, 15, 15, 0), (7, 0, 0, 0), (8, 0, 0, 0),
                           (16, 0, 0, 0), (0, 16, 0, 0), (0, 0, 8, 0), (0, 0, 16, 0),
                           (0, 0, 0, 1), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 7, NONE)):
            yield image0(c(op, x, y, z, k), c(0)), b"", 1 << 20
            yield image0(c(1, 0, k=5), c(op, x, y, z, k)), b"", 1 << 20
    # A bare header claiming no cells has the right length for its count and is still invalid.
    yield image0()[:16], b"", 1 << 20
    yield image0(c(0))[:16], b"", 1 << 20
    full = image0(*[c(1, i % 16, k=i) for i in range(CELLS-1)], c(0, 11))
    for budget in (1 << 20, CELLS, CELLS-1, 0):
        yield full, b"", budget
    yield image0(c(1, 3, k=ROOM-24-1), c(4, 3, 3), c(0, 3), size=ROOM-40), bytes(range(ROOM-40)), 3
    yield from shipped(seed)
    yield from programs(seed, count)


def agrees(got, want, bound):
    """Every one of the 288 bytes of the evaluator's own reply for a well-formed envelope."""
    status, at, spent, size, value, w = struct.unpack_from("<IIIIQI", got)
    return ((status, at, size, w) == (0, NONE, 24, bound) and got[32:56] == want
            and value == struct.unpack_from("<I", want)[0] and not any(got[28:32])
            and not any(got[56:]))


def refusals():
    """Envelopes whose two parts exceed the room. The evaluator itself must trap 37."""
    for ilen, dlen in ((200, 49), (249, 0), (0, 249), (16, 233), (65535, 65535), (0, 65535)):
        yield struct.pack("<HHI", ilen, dlen, 1 << 20) + image0(c(0)).ljust(248, b"\0")


def refused(got, bound):
    at = evaluator_guard()
    return got == struct.pack("<IIIIQI", 37, 16+8*at, at+1, 0, 0, bound) + bytes(260)


def engines():
    from native import Engine
    return {"extended": Engine(True).run, "compact": Engine(compact=True).run}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--random", type=int, default=200000)
    ap.add_argument("--run", nargs="+", metavar=("IMAGE", "HEX"),
                    help="evaluate a profile 0 image: path, input in hex or -, budget")
    args = ap.parse_args()
    check(args.write)
    if args.run:
        guest = Path(args.run[0]).read_bytes()
        data = bytes.fromhex(args.run[1]) if len(args.run) > 1 and args.run[1] != "-" else b""
        budget = int(args.run[2]) if len(args.run) > 2 else 1 << 20
        got = engines()["compact"](evaluator(), envelope(guest, data, budget))
        status, _, spent, _, _, bound = struct.unpack_from("<IIIIQI", got)
        if status:
            raise ValueError("evaluator status", status)
        inner = struct.unpack_from("<IIIIQ", got, 32)
        print(json.dumps(dict(status=inner[0], offset=inner[1], steps=inner[2], size=inner[3],
                              value=str(inner[4]), evaluator=dict(steps=spent, bound=bound))))
        return
    buf = evaluator()
    runs = engines()
    preflight = runs["compact"](buf, envelope(image0(c(0))), 0)
    status, _, _, _, _, bound = struct.unpack_from("<IIIIQI", preflight)
    if status != 32:
        raise ValueError("preflight", status)
    digest = hashlib.sha256()
    seen = Counter()
    total = most = 0
    for n, (guest, data, budget) in enumerate(corpus(args.seed, args.random)):
        want = reply(guest, data, budget)
        request = envelope(guest, data, budget)
        for name, run in runs.items():
            got = run(buf, request)
            if not agrees(got, want, bound):
                raise ValueError(name, guest.hex(), data.hex(), budget, got[:56].hex(), want.hex())
            most = max(most, struct.unpack_from("<I", got, 8)[0])
        if n % 997 == 0 and blocks.run(buf, request).encode()[32:56] != want:
            raise ValueError("model", guest.hex())
        seen[struct.unpack_from("<I", want)[0]] += 1
        digest.update(want)
        total += 1
    # A malformed envelope is the evaluator's own failure, not a guest result.
    controls = 0
    for request in refusals():
        for name, run in runs.items():
            if not refused(run(buf, request), bound):
                raise ValueError("envelope control", name)
            controls += 1
    print(json.dumps(dict(image=hashlib.sha256(buf).hexdigest(), cells=(len(buf)-16)//8, W=bound,
                          guests=total, most=most, statuses=dict(sorted(seen.items())),
                          controls=controls, sha256=digest.hexdigest())))


def evaluator_guard():
    """Index of the requirement that both envelope parts fit."""
    buf = evaluator()
    return next(i for i in range((len(buf)-16)//8) if buf[16+8*i] == 0x23)


if __name__ == "__main__":
    sys.exit(main())
