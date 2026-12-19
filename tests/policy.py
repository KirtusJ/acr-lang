"""Cyclic decision and task corpus. Binary fixture bytes and host checks."""
from itertools import product
import json
import sys
import struct
from app_images import c, image, repeat, done, EX
from control import blocks, CAP, NONE
from native import Engine


def cursor():
    # r0 fixed zero, r1 stride, r2 cardinality, r3 wrap mask, r4 position,
    # r5 ready, r6 eligible, r7 answer, r8 next cursor, r9/10 temporaries.
    return image(
        c(1, 1, k=1), c(1, 2, k=8), c(1, 3, k=7),
        c(4, 4), c(0x21, 0, 4, 2), c(0x23),
        c(4, 5, 1), c(1, 6, k=2), c(4, 6, 6),
        c(0x15, 6, 5, 6), c(0x17, 6, 5, 6),
        c(2, 7, 2), c(2, 8, 4),
        repeat(8, 2),
        c(0x10, 10, 4, 1), c(0x15, 10, 10, 3),
        c(0x18, 9, 1, 4), c(0x15, 9, 6, 9), c(0x21, 1, 0, 9),
        c(0x20, 0, 7, 2), c(0x30), c(0x22, 7, 4, 1), c(0x22, 8, 10, 1),
        c(0x32), c(2, 4, 10), done,
        c(0x44, 8), c(0x44, 6, 1), c(0, 7), size=3, output=2)


def after_store():
    return image(c(1, 1, k=42), c(0x44, 1), c(0x23), c(0, 1), output=1)


def decision(data):
    start, ready, exclude = data
    if start >= 8:
        return blocks.Result(37, 56, 6, bound=113)
    elig = ready & ~exclude
    dist = min(((i-start) % 8 for i in range(8) if (elig >> i) & 1), default=8)
    slot = (dist+start) % 8 if dist < 8 else 8
    nxt = (slot+1) % 8 if slot < 8 else start
    used = 113 - 3*max(0, 7-dist)
    return blocks.Result(0, NONE, used, slot, bytes([nxt, elig]), 113)


def mutations():
    # Each mutation preserves structural validity.
    for idx, patch, data in [
        (10, c(2, 6, 5), bytes([2, 12, 4])),
        (12, c(1, 8), bytes([7, 0, 0])),
        (15, c(0x15, 10, 10, 2), bytes([7, 1, 0])),
    ]:
        b = 16+8*idx
        yield cursor()[:b]+patch+cursor()[b+8:], data


def check_images(write=False):
    for path, blob in [(EX/"cursor.emp",cursor()), (EX/"rollback.emp", after_store())]:
        if write:
            path.write_bytes(blob)
        if path.read_bytes() != blob:
            raise ValueError("unexpected program", path)


def check(engine, exhaustive):
    buf = cursor()
    if blocks.decode(buf).bound != 113:
        raise ValueError("unexpected W", blocks.decode(buf).bound)
    cases = idle = rejected = 0
    masks = range(256) if exhaustive else (0, 1, 2, 3, 7, 31, 64, 128, 170, 240, 255)
    for t in product(range(8), masks, masks):
        data = bytes(t)
        want = decision(data)
        raw = engine.run(buf, data, 113)
        if raw != want.encode():
            raise ValueError(t, want, raw[:34].hex())
        if t[1] == t[2] or t[2] == 0:
            if blocks.run(buf, data) != want:
                raise ValueError("tree", t)
        idle += want.value == 8
        cases += 1
    for t in product(range(8, 256), [0, 255], [0, 255]):
        data = bytes(t)
        if engine.run(buf, data) != decision(data).encode():
            raise ValueError("invalid cursor", t)
        rejected += 1
    for broken, data in mutations():
        got = blocks.run(broken, data)
        if got.status != 0 or got.value == decision(data).value and got.output == decision(data).output:
            raise ValueError("mutation inconclusive", data.hex(), got)
        if engine.run(broken, data) != got.encode():
            raise ValueError("mutation discrepancy")
    if exhaustive and (idle != 8*3**8 or cases != 524288):
        raise ValueError("cardinality", idle, cases)
    print(json.dumps(dict(used=cases, idle=idle, rejected=rejected, mutations=3)))


if __name__ == "__main__":
    check_images("--write" in sys.argv)
    check(Engine(True), "--full" in sys.argv)
