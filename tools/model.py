"""Executable definition for differential testing. No runtime dependency."""
from dataclasses import dataclass
import struct

NONE = (1 << 32) - 1
MAX = (1 << 64) - 1
HDR = struct.Struct("<4sBBHHHHH")
CELL = struct.Struct("<BBBBI")
MAGIC = bytes.fromhex("a743521a")
# Range limits (exclusive) for x, y, z, k. 1 admits exactly zero.
SHAPES = {
    0: (16, 1, 1, 1),
    1: (16, 1, 1, 1 << 32),
    2: (16, 16, 1, 1),
    3: (16, 16, 1, 1 << 32),
    4: (16, 16, 1, 1),
    5: (16, 16, 1, 1),
    **{op: (16, 16, 16, 1) for op in range(0x10, 0x1a)},
    0x20: (8, 16, 16, 1),
    0x21: (8, 16, 16, 1),
    0x22: (16, 16, 8, 1),
    0x23: (8, 1, 1, 1),
}


@dataclass(frozen=True)
class Result:
    status: int
    offset: int
    spent: int = 0
    value: int = 0
    output: bytes = b""
    bound: int = 0

    def encode(self):
        return struct.pack("<IIIIQI4x256s", self.status, self.offset, self.spent,
                           len(self.output), self.value, self.bound, self.output)


@dataclass(frozen=True)
class Body:
    length: int
    cells: tuple

    def encode(self):
        head = HDR.pack(MAGIC, 1, 0, 0, len(self.cells), self.length, 0, 0)
        return head + b"".join(CELL.pack(*cell) for cell in self.cells)


def decode(image):
    if type(image) is not bytes:
        raise ValueError("bytes only")
    if not 16 <= len(image) <= 8208:
        return Result(1, 0)
    magic, version, profile, flags, count, length, out, pad = HDR.unpack_from(image)
    if magic != MAGIC:
        return Result(2, 0)
    if version != 1:
        return Result(3, 4)
    if profile:
        return Result(4, 5)
    if flags or pad:
        return Result(5, 6 if flags else 14)
    if not 1 <= count <= 1024 or 16 + 8 * count != len(image):
        return Result(6, 8)
    if length > 256:
        return Result(7, 10)
    if out:
        return Result(8, 12)
    cells = tuple(CELL.iter_unpack(image[16:]))
    for pos, (op, *fields) in enumerate(cells):
        start = 16 + 8 * pos
        if op not in SHAPES:
            return Result(9, start)
        if (op == 0) != (pos == count - 1):
            return Result(10, start)
        for i, (v, limit) in enumerate(zip(fields, SHAPES[op]), 1):
            if v >= limit:
                return Result(11, start + i)
    return Body(length, cells)


def run(image, data=b"", budget=1048576):
    if type(budget) is not int or not 0 <= budget <= NONE:
        raise ValueError("not a u32 request")
    if type(image) is not bytes or type(data) is not bytes:
        raise ValueError("bytes only")
    body = decode(image)
    if isinstance(body, Result):
        return body
    if body.length != len(data):
        return Result(12, 10)
    if budget > 1048576:
        return Result(13, NONE)
    r = [0] * 16
    b = [False] * 8
    for i, (op, x, y, z, k) in enumerate(body.cells):
        offset = 16 + 8 * i
        if i == budget:
            return Result(32, offset, i)
        steps = i + 1
        res = eval_cell((op, x, y, z, k), r, b, data, offset, steps)
        if res is not None:
            return res
    raise RuntimeError("no return in validated image")


def eval_cell(cell, r, b, data, offset, steps):
    op, x, y, z, k = cell
    a, c = r[y], r[z]
    if op == 0:
        return Result(0, NONE, steps, r[x])
    if op == 1:
        val = k
    elif op == 2:
        val = a
    elif op == 3:
        val = (a & NONE) | (k << 32)
    elif op in (4, 5):
        width = 1 if op == 4 else 8
        # Mathematical integers. There is no wrapping in this sum.
        if a + width > len(data):
            return Result(36, offset, steps)
        val = int.from_bytes(data[a:a+width], "little")
    elif op == 0x10:
        val = a + c
    elif op == 0x11:
        val = a - c
    elif op == 0x12:
        val = a * c
    elif op in (0x13, 0x14):
        if not c:
            return Result(34, offset, steps)
        val = a // c if op == 0x13 else a % c
    elif op == 0x15:
        val = a & c
    elif op == 0x16:
        val = a | c
    elif op == 0x17:
        val = a ^ c
    elif op in (0x18, 0x19):
        if c >= 64:
            return Result(35, offset, steps)
        val = a << c if op == 0x18 else a >> c
    elif op in (0x20, 0x21):
        b[x] = a == c if op == 0x20 else a < c
        return None
    elif op == 0x22:
        val = a if b[z] else r[x]
    elif op == 0x23:
        if not b[x]:
            return Result(37, offset, steps)
        return None
    else:
        raise RuntimeError("model has no rule for a validated cell")
    if not 0 <= val <= MAX:
        return Result(33, offset, steps)
    r[x] = val
