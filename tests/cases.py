"""Independent fixture predictions. Numeric operands below are binary test data."""
from pathlib import Path
import json
import struct

HERE = Path(__file__).resolve().parent
NONE = 0xffffffff
MAX = (1 << 64) - 1


def cell(op, x=0, y=0, z=0, k=0):
    return bytes([op, x, y, z]) + k.to_bytes(4, "little")


def image(*ops, size=0):
    return b"\xa7CR\x1a\x01\0\0\0" + len(ops).to_bytes(2, "little") + (
        size.to_bytes(2, "little") + bytes(4) + b"".join(ops))


def fixture(title, buf, status, pc, steps=0, value=0, data=b"", budget=1048576):
    return (title, buf, data, budget,
            struct.pack("<IIIIQ264x", status, pc, steps, 0, value))


def word(x, val):
    return cell(1, x, k=val & NONE), cell(3, x, x, k=val >> 32)


def cases():
    for row in json.loads((HERE / "peer.json").read_bytes()):
        name, code, data, budget, result = row
        yield ("peer " + name, bytes.fromhex(code), bytes.fromhex(data),
               budget, struct.pack("<IIIIQ264x", *result))
    ret = cell(0)
    base = image(ret)
    yield fixture("zero", base, 0, NONE, 1)
    yield fixture("forty-two", image(cell(1, k=42), ret), 0, NONE, 2, 42)
    for size in (0, 1, 15, 8209):
        yield fixture("extent", bytes(size), 1, 0)
    for i, v, status, loc in [(3, 0, 2, 0), (4, 0, 3, 4), (5, 1, 4, 5),
                             (7, 1, 5, 6), (15, 1, 5, 14), (8, 0, 6, 8),
                             (11, 2, 7, 10), (12, 1, 8, 12), (16, 0x30, 9, 16),
                             (16, 1, 10, 16), (17, 16, 11, 17), (23, 128, 11, 20)]:
        yield fixture("bad field", base[:i] + bytes([v]) + base[i+1:], status, loc)
    yield fixture("input before budget", base, 12, 10, data=b"x", budget=NONE)
    yield fixture("oversized input", base, 12, 10, data=bytes(257))
    yield fixture("budget", base, 13, NONE, budget=1048577)
    yield fixture("preflight", image(cell(0x23), cell(255)), 9, 24, budget=0)
    yield fixture("assert false", image(cell(0x23), ret), 37, 16, 1)
    yield fixture("last predicate", image(cell(0x20, 7), cell(0x23, 7), ret),
                  0, NONE, 3)
    yield fixture("fresh false", image(cell(1, k=99), cell(0x22, 0, 1, 7), ret),
                  0, NONE, 3, 99)
    yield fixture("unsigned predicate", image(*word(15, MAX), cell(0x21, 7, 0, 15),
                  cell(0x22, 0, 15, 7), ret), 0, NONE, 5, MAX)
    yield fixture("high replaces", image(*word(0, MAX), cell(3), ret), 0, NONE, 4, NONE)
    yield fixture("copy", image(*word(15, MAX), cell(2, 0, 15), ret), 0, NONE, 4, MAX)
    for op, a, b, status, result in [
            (0x10, 1, MAX-1, 0, MAX), (0x10, 1, MAX, 33, 0),
            (0x11, MAX, 1, 0, MAX-1), (0x11, 0, 1, 33, 0),
            (0x12, MAX, 0, 0, 0), (0x12, MAX, 2, 33, 0),
            (0x12, 3, MAX//3, 0, MAX), (0x13, MAX, 0, 34, 0),
            (0x13, MAX, 2, 0, MAX//2), (0x14, MAX, 0, 34, 0),
            (0x14, MAX, 2, 0, 1), (0x15, 5, 3, 0, 1),
            (0x16, 5, 3, 0, 7), (0x17, 5, 3, 0, 6),
            (0x18, 1, 63, 0, 1 << 63), (0x18, 2, 63, 33, 0),
            (0x18, MAX, 0, 0, MAX), (0x18, 0, 64, 35, 0),
            (0x19, MAX, 63, 0, 1), (0x19, 2, MAX, 35, 0)]:
        for dest in (0, 1, 2):
            program = image(*word(0, a), *word(1, b), cell(op, dest, 0, 1), cell(0, dest))
            yield fixture("alu", program, status, 48 if status else NONE,
                          5 if status else 6, result)
    for op, width in [(4, 1), (5, 8)]:
        for n in [0, 1, 7, 8, 9, 255, 256]:
            for i in sorted({0, 1, max(n-width, 0), max(n+1-width, 0),
                             MAX-7, MAX, 1 << 32}):
                program = image(*word(0, i), cell(op), ret, size=n)
                data = bytes(reversed(range(n)))
                if 0 <= i <= n-width:
                    result = sum(data[i+j] << (j*8) for j in range(width))
                    yield fixture("get", program, 0, NONE, 4, result, data)
                else:
                    yield fixture("get", program, 36, 32, 3, 0, data)
    program = image(*([cell(2)] * 1023), ret)
    for i in range(1024):
        yield fixture("budget sweep", program, 32, 16+8*i, i, budget=i)
    yield fixture("max program", program, 0, NONE, 1024, budget=1024)
