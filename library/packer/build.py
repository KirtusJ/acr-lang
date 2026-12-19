"""Construction-time generator for the Emperor packer and its recipes.

    python library/packer/build.py          write both packers, recipes/*.req, manifest.json
    python library/packer/build.py --check  regenerate in memory and compare with disk

Use this file to reproduce the two producers. At runtime either producer
reads a 256-byte recipe and emits an image without a source compiler.
No dependency on tools/. No assert. Same result with and without -O.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIBRARY = HERE.parent
MAGIC = bytes.fromhex("a743521a")
CAP = 1 << 20
TAG = 0xE1

# Scratch layout of pack.emp.
TAB, FR, IMG = 0, 1024, 1728            # op table, block frames, image under construction
G_PROFILE, G_T, G_RET, G_L, G_O, G_R = 1600, 1608, 1616, 1624, 1632, 1640


def entry(maxx, maxy, maxz, kclass=0, p1=0, imm=0):
    """Table word for one opcode: field maxima, then flags with a valid bit."""
    return maxx | maxy << 8 | maxz << 16 | (kclass | p1 << 2 | imm << 4 | 0x80) << 24


# kclass 0: k must be zero. 1: any u32. 2: 1..1048576.
# imm 1: immediate replaces z. 2: constant index for a load. 3: replaces y. 4: REPEAT count.
TABLE = (
    (0x01, 1, entry(15, 0, 0, kclass=1)),
    (0x02, 1, entry(15, 15, 0)),
    (0x03, 1, entry(15, 15, 0, kclass=1)),
    (0x04, 2, entry(15, 15, 0, imm=2)),
    (0x10, 10, entry(15, 15, 15, imm=1)),
    (0x20, 2, entry(7, 15, 15, imm=1)),
    (0x22, 1, entry(15, 15, 7, imm=3)),
    (0x23, 1, entry(7, 0, 0)),
    (0x30, 1, entry(7, 0, 0, p1=1)),
    (0x31, 1, entry(0, 0, 0, p1=1)),
    (0x32, 1, entry(1, 0, 0, p1=1)),
    (0x33, 1, entry(0, 15, 0, kclass=2, p1=1, imm=4)),
    (0x40, 2, entry(15, 15, 0, p1=1, imm=2)),
    (0x42, 4, entry(15, 15, 0, p1=1, imm=3)),
)


class P:
    """A cell list with one-line helpers. Each helper appends literal cells."""

    def __init__(self):
        self.cells = []

    def c(self, op, x=0, y=0, z=0, k=0):
        self.cells.append((op, x, y, z, k))

    def li(self, r, k): self.c(0x01, r, k=k)
    def mov(self, x, y): self.c(0x02, x, y)
    def in8(self, x, y): self.c(0x05, x, y)
    def add(self, x, y, z): self.c(0x10, x, y, z)
    def sub(self, x, y, z): self.c(0x11, x, y, z)
    def mul(self, x, y, z): self.c(0x12, x, y, z)
    def band(self, x, y, z): self.c(0x15, x, y, z)
    def shl(self, x, y, z): self.c(0x18, x, y, z)
    def shr(self, x, y, z): self.c(0x19, x, y, z)
    def eq(self, b, y, z): self.c(0x20, b, y, z)
    def lt(self, b, y, z): self.c(0x21, b, y, z)
    def sel(self, x, y, b): self.c(0x22, x, y, b)
    def IF(self, b): self.c(0x30, b)
    def ELSE(self): self.c(0x31)
    def END(self): self.c(0x32, 0)
    def REP(self, y, k): self.c(0x33, 0, y, k=k)
    def ENDR(self): self.c(0x32, 1)
    def ld8(self, x, y): self.c(0x41, x, y)
    def st8(self, x, y): self.c(0x43, x, y)
    def out8(self, x, y): self.c(0x45, x, y)

    def err(self, code, b):                 # code register r9, temp r10
        self.li(10, code)
        self.sel(9, 10, b)

    def fields(self, w):                    # r1 op, r2 x, r3 y, r4 z, r5 k of word w
        self.band(1, w, 15)
        for reg, sh in ((2, 8), (3, 16), (4, 24)):
            self.li(10, sh)
            self.shr(reg, w, 10)
            self.band(reg, reg, 15)
        self.li(10, 32)
        self.shr(5, w, 10)

    def ok(self, b):                        # b = (code == 0)
        self.li(10, 0)
        self.eq(b, 9, 10)


def packer():
    """Registers: r0-r7, r10 temporaries. r8 cells emitted, r9 refusal code,
    r11 open blocks, r12 cost of the current sequence, r13 second pending
    cell, r14 record index, r15 = 255."""
    p = P()
    p.li(15, 0xFF)
    p.li(0, 2), p.li(1, FR), p.st8(0, 1)            # frame 0: kind 2 matches nothing
    for op, count, word in TABLE:                   # opcode table
        p.li(0, word), p.li(1, TAB + 8 * op)
        if count <= 2:
            p.st8(0, 1)
            if count == 2:
                p.li(1, TAB + 8 * op + 8), p.st8(0, 1)
        else:
            p.li(2, 8), p.li(3, count), p.REP(3, count)
            p.st8(0, 1), p.add(1, 1, 2), p.ENDR()
    # ---- request header: tag, profile, L, O, record count, ret<<4 | temp
    p.li(0, 0), p.in8(1, 0)
    p.band(2, 1, 15)                                             # r2 tag
    p.li(0, 8), p.shr(3, 1, 0), p.band(3, 3, 15)                 # r3 profile
    p.li(0, 16), p.shr(4, 1, 0), p.li(0, 0xFFFF), p.band(4, 4, 0)   # r4 L
    p.li(0, 32), p.shr(5, 1, 0), p.li(0, 0xFFFF), p.band(5, 5, 0)   # r5 O
    p.li(0, 48), p.shr(6, 1, 0), p.band(6, 6, 15)                # r6 R
    p.li(0, 56), p.shr(7, 1, 0)
    p.li(0, 4), p.shr(10, 7, 0)                                  # r10 return register
    p.li(0, 15), p.band(7, 7, 0)                                 # r7 temp register
    for reg, at in ((3, G_PROFILE), (7, G_T), (10, G_RET), (4, G_L), (5, G_O), (6, G_R)):
        p.li(0, at), p.st8(reg, 0)
    p.li(0, 29), p.lt(0, 0, 6), p.err(5, 0)                      # more than 29 records
    p.li(0, 256), p.li(1, 0), p.eq(0, 3, 1), p.sel(0, 1, 0)      # O limit: 0 in profile 0
    p.lt(0, 0, 5), p.err(4, 0)
    p.li(0, 256), p.lt(0, 0, 4), p.err(3, 0)
    p.li(0, 1), p.lt(0, 0, 3), p.err(2, 0)
    p.li(0, TAG), p.eq(0, 2, 0), p.mov(1, 9), p.li(9, 1), p.sel(9, 1, 0)   # tag wins
    # ---- records
    p.ok(0), p.IF(0)
    p.li(0, G_R), p.ld8(0, 0), p.REP(0, 29)
    p.ok(0), p.IF(0)
    p.li(0, 1), p.add(0, 14, 0), p.li(1, 3), p.shl(0, 0, 1), p.in8(0, 0)   # record word
    p.fields(0)
    p.li(10, 7), p.shr(7, 1, 10)                                 # r7 immediate bit
    p.li(10, 0x7F), p.band(1, 1, 10)                             # r1 base op
    p.li(10, 3), p.shl(6, 1, 10), p.ld8(6, 6)                    # r6 table word
    p.li(10, 0), p.eq(7, 6, 10)                                  # b7 unknown op
    p.lt(0, 10, 7), p.IF(0)                                      # immediate form
    p.li(10, 28), p.shr(6, 6, 10), p.li(10, 7), p.band(6, 6, 10)  # r6 class
    p.li(7, G_T), p.ld8(7, 7)                                    # r7 T
    for b, cls in ((1, 1), (2, 2), (3, 3), (4, 4)):
        p.li(10, cls), p.eq(b, 6, 10)
    p.mov(10, 2), p.sel(10, 3, 1), p.eq(5, 10, 7)                # source register == T
    p.li(10, 0), p.li(13, 1), p.sel(10, 13, 1), p.sel(10, 13, 3)   # applies to classes 1, 3
    p.li(13, 0), p.sel(13, 10, 5)
    p.li(10, 0), p.lt(5, 10, 13), p.err(18, 5)
    p.mov(10, 3), p.sel(10, 4, 1), p.li(13, 0), p.lt(5, 13, 10), p.err(17, 5)
    p.li(10, 0), p.eq(5, 6, 10), p.err(16, 5)
    p.mov(10, 7), p.sel(10, 2, 2)                                # first cell: 01 D, k
    p.li(13, 8), p.shl(10, 10, 13), p.li(13, 1), p.add(10, 10, 13)
    p.li(13, 32), p.shl(0, 5, 13), p.add(0, 0, 10)
    p.mov(10, 7), p.sel(10, 3, 1), p.sel(10, 2, 2)               # second cell: y field
    p.li(13, 16), p.shl(10, 10, 13), p.add(1, 1, 10)
    p.li(13, 8), p.shl(10, 2, 13), p.add(1, 1, 10)               # x field
    p.mov(10, 4), p.sel(10, 7, 1)                                # z field
    p.li(13, 24), p.shl(10, 10, 13), p.add(1, 1, 10)
    p.li(10, 0), p.sel(10, 5, 4)                                 # k only for REPEAT
    p.li(13, 32), p.shl(10, 10, 13), p.add(13, 1, 10)
    p.ELSE()
    p.li(13, 0)                                                  # plain: one cell, r0
    p.END()
    p.err(10, 7)                                                 # unknown op wins
    # ---- each generated cell goes through the same checks
    p.li(10, 2), p.REP(10, 2)
    p.li(10, 0), p.eq(0, 9, 10), p.lt(1, 10, 0)
    p.IF(0), p.IF(1)
    p.fields(0)
    p.li(10, 3), p.shl(6, 1, 10), p.ld8(6, 6)
    p.li(10, 28), p.lt(2, 10, 8), p.err(24, 2)                   # no room for 30 cells
    p.li(10, 16), p.shr(10, 6, 10), p.band(10, 10, 15), p.lt(2, 10, 4), p.err(14, 2)
    p.li(10, 8), p.shr(10, 6, 10), p.band(10, 10, 15), p.lt(2, 10, 3), p.err(13, 2)
    p.band(10, 6, 15), p.lt(2, 10, 2), p.err(12, 2)
    p.li(10, 24), p.shr(7, 6, 10)                                # r7 flags
    p.li(10, 3), p.band(3, 7, 10)                                # k class
    p.li(10, 1), p.eq(2, 3, 10), p.li(10, 2), p.eq(3, 3, 10)
    p.li(4, 0), p.li(10, 0xFFFFFFFF), p.sel(4, 10, 2), p.li(10, CAP), p.sel(4, 10, 3)
    p.lt(4, 4, 5)                                                # k above its maximum
    p.li(4, 0), p.li(10, 1), p.sel(4, 10, 3), p.lt(5, 5, 4)      # k below its minimum
    p.li(10, 15), p.sel(9, 10, 4), p.sel(9, 10, 5)
    p.li(10, 4), p.band(3, 7, 10), p.li(10, G_PROFILE), p.ld8(4, 10)
    p.li(10, 0), p.lt(2, 10, 4), p.sel(3, 10, 2), p.lt(2, 10, 3), p.err(11, 2)
    p.ok(0), p.IF(0)
    # opener
    p.li(10, 0x30), p.eq(1, 1, 10), p.li(10, 0x33), p.eq(2, 1, 10)
    p.li(3, 0), p.li(10, 1), p.sel(3, 10, 1), p.sel(3, 10, 2)
    p.li(10, 0), p.lt(3, 10, 3), p.IF(3)
    p.li(10, 16), p.lt(3, 11, 10), p.IF(3)
    p.li(10, 1), p.add(11, 11, 10)
    p.li(10, 5), p.shl(4, 11, 10), p.li(10, FR), p.add(4, 4, 10)
    p.li(6, 0), p.li(10, 1), p.sel(6, 10, 2)
    p.li(10, 8)
    p.st8(6, 4), p.add(4, 4, 10), p.st8(5, 4), p.add(4, 4, 10), p.st8(12, 4)
    p.add(4, 4, 10), p.li(6, 0), p.st8(6, 4)
    p.li(12, 0)
    p.ELSE(), p.li(9, 20), p.END()
    p.END()
    # ELSE
    p.li(10, 0x31), p.eq(1, 1, 10), p.IF(1)
    p.li(10, 5), p.shl(4, 11, 10), p.li(10, FR), p.add(4, 4, 10)
    p.ld8(6, 4), p.li(10, 24), p.add(4, 4, 10), p.ld8(7, 4)
    p.add(6, 6, 7), p.li(10, 0), p.eq(3, 6, 10)
    p.IF(3)
    p.li(10, 1), p.add(6, 12, 10), p.st8(6, 4), p.li(12, 0)
    p.ELSE(), p.li(9, 21), p.END()
    p.END()
    # END
    p.li(10, 0x32), p.eq(1, 1, 10), p.IF(1)
    p.li(10, 5), p.shl(4, 11, 10), p.li(10, FR), p.add(4, 4, 10)
    p.ld8(6, 4), p.eq(3, 6, 2)
    p.IF(3)
    p.li(10, 8), p.add(4, 4, 10), p.ld8(3, 4)                    # r3 loop limit
    p.add(4, 4, 10), p.ld8(7, 4)                                 # r7 cost before the block
    p.add(4, 4, 10), p.ld8(4, 4)                                 # r4 first arm cost + 1
    p.li(10, 0), p.eq(4, 4, 10), p.li(10, 1), p.sel(4, 10, 4), p.sub(4, 4, 10)
    p.lt(4, 4, 12), p.sel(4, 12, 4)                              # larger arm
    p.li(10, 2), p.add(4, 4, 10), p.add(4, 4, 7)
    p.li(10, 1), p.add(12, 12, 10), p.mul(12, 12, 3), p.add(12, 12, 10), p.add(12, 12, 7)
    p.li(10, 0), p.eq(4, 6, 10), p.sel(12, 4, 4)
    p.li(10, 1), p.sub(11, 11, 10)
    p.li(10, CAP), p.lt(4, 10, 12), p.err(23, 4)
    p.ELSE(), p.li(9, 22), p.END()
    p.END()
    # every other cell costs one
    p.li(10, 0x30), p.lt(1, 1, 10), p.li(10, 0x33), p.lt(2, 10, 1)
    p.li(3, 0), p.li(10, 1), p.sel(3, 10, 1), p.sel(3, 10, 2), p.add(12, 12, 3)
    p.ok(1), p.IF(1)
    p.li(10, 3), p.shl(4, 8, 10), p.li(10, IMG + 16), p.add(4, 4, 10), p.st8(0, 4)
    p.li(10, 1), p.add(8, 8, 10)
    p.END()
    p.END()
    p.END(), p.END()
    p.mov(0, 13), p.li(13, 0)
    p.ENDR()
    p.ok(0), p.IF(0), p.li(10, 1), p.add(14, 14, 10), p.END()
    p.END()
    p.ENDR()
    p.END()
    # ---- every slot after the last record must be zero
    p.ok(0), p.IF(0)
    p.li(0, G_R), p.ld8(0, 0), p.li(1, 31), p.sub(2, 1, 0)
    p.mov(3, 1), p.li(4, 31)
    p.REP(2, 31)
    p.li(10, 3), p.shl(5, 3, 10), p.in8(5, 5)
    p.li(10, 0), p.lt(1, 10, 5)
    p.li(10, 1), p.sub(3, 3, 10)
    p.sel(4, 3, 1)
    p.ENDR()
    p.li(10, 31), p.lt(1, 4, 10)
    p.IF(1), p.li(9, 31), p.mov(14, 4), p.END()
    p.END()
    # ---- end of list
    p.ok(0), p.IF(0)
    p.li(10, 1), p.add(12, 12, 10)
    p.li(10, CAP), p.lt(1, 10, 12), p.err(23, 1)
    p.li(10, 0), p.lt(1, 10, 11), p.err(30, 1)
    p.END()
    p.ok(0), p.IF(0)
    p.li(0, G_RET), p.ld8(0, 0), p.li(10, 8), p.shl(0, 0, 10)    # RETURN cell
    p.li(10, 3), p.shl(4, 8, 10), p.li(10, IMG + 16), p.add(4, 4, 10), p.st8(0, 4)
    p.li(10, 1), p.add(8, 8, 10)
    p.li(0, struct.unpack("<I", MAGIC)[0])
    p.li(1, G_PROFILE), p.ld8(1, 1), p.li(10, 8), p.shl(1, 1, 10)
    p.li(10, 1), p.add(1, 1, 10)
    p.li(10, 32), p.shl(1, 1, 10), p.add(0, 0, 1), p.li(1, IMG), p.st8(0, 1)
    p.li(1, G_L), p.ld8(1, 1), p.li(10, 16), p.shl(1, 1, 10), p.add(0, 8, 1)
    p.li(1, G_O), p.ld8(1, 1), p.li(10, 32), p.shl(1, 1, 10), p.add(0, 0, 1)
    p.li(1, IMG + 8), p.st8(0, 1)
    p.li(1, IMG), p.li(2, 0), p.li(3, 8), p.li(4, 32), p.REP(4, 32)
    p.ld8(0, 1), p.out8(0, 2), p.add(1, 1, 3), p.add(2, 2, 3)
    p.ENDR()
    p.li(10, 3), p.shl(0, 8, 10), p.li(10, 16), p.add(0, 0, 10)  # value: byte count
    p.ELSE()
    p.li(10, 32), p.shl(0, 9, 10), p.li(10, 16), p.shl(1, 14, 10), p.add(0, 0, 1)
    p.END()
    p.c(0x00, 0)
    return [c for c in p.cells if c is not None]


def cost_depth(cells):
    stack, cost, depth = [], 0, 0
    for op, x, y, z, k in cells:
        if op in (0x30, 0x33):
            stack.append([op, k, cost, None])
            depth = max(depth, len(stack))
            cost = 0
        elif op == 0x31:
            stack[-1][3] = cost
            cost = 0
        elif op == 0x32:
            kind, k, outer, first = stack.pop()
            cost = (outer + 2 + max(cost, first or 0) if kind == 0x30
                    else outer + 1 + k * (cost + 1))
        else:
            cost += 1
    if stack:
        raise ValueError("unbalanced blocks")
    return cost, depth


# --------------------------------------------------------------------------
# Recipes. A record is (op, x, y, z, k), eight bytes. Bit 7 of op selects the
# immediate form. Each recipe is exactly the 256 bytes a developer would send.
# --------------------------------------------------------------------------

def request(profile, length, out, ret, temp, records):
    if len(records) > 29:
        raise ValueError("too many records")
    head = struct.pack("<BBHHBB", TAG, profile, length, out, len(records), ret << 4 | temp)
    body = b"".join(struct.pack("<BBBBI", *r) for r in records)
    return (head + body).ljust(256, b"\0")


def library_leaf(name):
    man = json.loads((LIBRARY / "manifest.json").read_text())["leaves"][name]
    raw = (LIBRARY / man["harness"]).read_bytes()[man["at"]:man["at"] + 8 * man["cells"]]
    if hashlib.sha256(raw).hexdigest() != man["sha256"]:
        raise ValueError("library leaf digest")
    return list(struct.iter_unpack("<BBBBI", raw))


def recipes():
    out = {}
    # ctz64: index of the lowest set bit of a u64, or 64 for zero.
    out["ctz64"] = request(1, 8, 0, ret=1, temp=15, records=[
        (0x85, 0, 0, 0, 0),        # r0 = input word at 0
        (0x01, 3, 0, 0, 1),        # r3 = 1
        (0x01, 2, 0, 0, 32),       # r2 = width, 32 then halved
        (0xB3, 0, 0, 0, 6),        # REPEAT 6
        (0x18, 4, 3, 2, 0),        #   r4 = 1 << width
        (0x11, 4, 4, 3, 0),        #   r4 = mask of the low `width` bits
        (0x15, 5, 0, 4, 0),        #   r5 = x & mask
        (0xA0, 0, 5, 0, 0),        #   b0 = (r5 == 0)
        (0x19, 6, 0, 2, 0),        #   r6 = x >> width
        (0x22, 0, 6, 0, 0),        #   if b0: x = r6
        (0x10, 6, 1, 2, 0),        #   r6 = n + width
        (0x22, 1, 6, 0, 0),        #   if b0: n = r6
        (0x19, 2, 2, 3, 0),        #   width >>= 1
        (0x32, 1, 0, 0, 0),        # END
        (0xA0, 0, 0, 0, 0),        # b0 = (x == 0): the input was zero
        (0x90, 6, 1, 0, 1),        # r6 = n + 1
        (0x22, 1, 6, 0, 0),        # if b0: n = 64
    ])
    # isqrt64: floor of the square root of a u64.
    out["isqrt64"] = request(1, 8, 0, ret=1, temp=15, records=[
        (0x85, 0, 0, 0, 0),        # r0 = x
        (0x01, 3, 0, 0, 1),
        (0x01, 2, 0, 0, 1 << 31),  # r2 = candidate bit
        (0xB3, 0, 0, 0, 32),       # REPEAT 32
        (0x16, 4, 1, 2, 0),        #   r4 = root | bit
        (0x12, 5, 4, 4, 0),        #   r5 = r4 squared (below 2^64)
        (0x21, 0, 0, 5, 0),        #   b0 = x < r5
        (0x22, 4, 1, 0, 0),        #   if too large keep the old root
        (0x02, 1, 4, 0, 0),
        (0x19, 2, 2, 3, 0),        #   bit >>= 1
        (0x32, 1, 0, 0, 0),
    ])
    # sat_add64: profile 0 kernel around the library leaf, pasted as plain records.
    out["sat_add64"] = request(0, 16, 0, ret=0, temp=15, records=[
        (0x85, 0, 0, 0, 0),        # r0 = a
        (0x85, 1, 0, 0, 8),        # r1 = b
    ] + library_leaf("sat_add"))
    # be64: a u64 as eight output bytes, most significant first.
    out["be64"] = request(1, 8, 8, ret=0, temp=15, records=[
        (0x85, 0, 0, 0, 0),        # r0 = x
        (0x01, 1, 0, 0, 8),        # r1 = output index + 1
        (0xB3, 0, 0, 0, 8),        # REPEAT 8
        (0x91, 1, 1, 0, 1),        #   r1 -= 1
        (0x95, 2, 0, 0, 255),      #   r2 = x & 255
        (0x44, 2, 1, 0, 0),        #   output byte at r1 = r2
        (0x99, 0, 0, 0, 8),        #   x >>= 8
        (0x32, 1, 0, 0, 0),
    ])
    return out


# Optional convention. The first 9 cells restrict the header. In each of
# 29 slots check the three raw fields and advance to the next slot. Clear
# every touched register before the ordinary producer takes over.
PREFIX = [
    (0x01, 1, 0, 0, 15),
    (0x01, 2, 0, 0, 7),
    (0x04, 2, 2, 0, 0),
    (0x15, 3, 2, 1, 0),
    (0x20, 0, 3, 1, 0),
    (0x23, 0, 0, 0, 0),
    (0x01, 3, 0, 0, 240),
    (0x21, 0, 2, 3, 0),
    (0x23, 0, 0, 0, 0),
    (0x01, 2, 0, 0, 9),
    (0x01, 3, 0, 0, 1),
    (0x01, 4, 0, 0, 6),
    (0x01, 5, 0, 0, 29),
    (0x33, 0, 5, 0, 29),
    (0x04, 6, 2, 0, 0),
    (0x21, 0, 6, 1, 0),
    (0x23, 0, 0, 0, 0),
    (0x10, 2, 2, 3, 0),
    (0x04, 6, 2, 0, 0),
    (0x21, 0, 6, 1, 0),
    (0x23, 0, 0, 0, 0),
    (0x10, 2, 2, 3, 0),
    (0x04, 6, 2, 0, 0),
    (0x21, 0, 6, 1, 0),
    (0x23, 0, 0, 0, 0),
    (0x10, 2, 2, 4, 0),
    (0x32, 1, 0, 0, 0),
    (0x01, 1, 0, 0, 0),
    (0x01, 2, 0, 0, 0),
    (0x01, 3, 0, 0, 0),
    (0x01, 4, 0, 0, 0),
    (0x01, 5, 0, 0, 0),
    (0x01, 6, 0, 0, 0),
    (0x21, 0, 0, 0, 0),
]


def build():
    cells = packer()
    files = {}
    man = {"recipes": {}}
    for name, program in [("pack.emp", cells), ("reserved.emp", PREFIX + cells)]:
        if len(program) > 1024:
            raise ValueError(name + " too large")
        raw = b"".join(struct.pack("<4BI", *c) for c in program)
        image = struct.pack("<4sBBHHHHH", MAGIC, 1, 1, 0, len(program), 256, 256, 0) + raw
        cost, depth = cost_depth(program)
        if cost > CAP:
            raise ValueError(name + " cost above the cap")
        files[name] = image
        man[name] = {"sha256": hashlib.sha256(image).hexdigest(), "bytes": len(image),
                     "cells": len(program), "W": cost, "depth": depth,
                     "input": 256, "output": 256}
    for name, req in recipes().items():
        files["recipes/%s.req" % name] = req
        man["recipes"][name] = {"request_sha256": hashlib.sha256(req).hexdigest()}
    files["manifest.json"] = (json.dumps(man, indent=1, sort_keys=True) + "\n").encode()
    return files


def main():
    files = build()
    if "--check" in sys.argv[1:]:
        bad = [p for p, d in files.items()
               if not (HERE / p).is_file() or (HERE / p).read_bytes() != d]
        print("reproducible: %d files identical" % len(files) if not bad
              else "DIFFERENT: %s" % bad)
        return 1 if bad else 0
    for path, data in files.items():
        (HERE / path).parent.mkdir(parents=True, exist_ok=True)
        (HERE / path).write_bytes(data)
    print("wrote %d files" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
