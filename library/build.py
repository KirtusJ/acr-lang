"""Deterministic generator for the Emperor standard library pilot.

Every cell below is the numeric tuple (op, x, y, z, k) of spec/0.md and
spec/1.md. There is no parser, no symbol table and no register allocation:
a leaf is a fixed list of cells and "linking" is byte concatenation.

    python library/build.py          write the .emp files and manifest.json
    python library/build.py --check  regenerate in memory and compare with disk

No dependency on tools/ or on the test oracle. Output is byte-identical on
every run (no timestamps, no environment, sorted JSON).
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAGIC = bytes.fromhex("a743521a")
M32 = 0xFFFFFFFF


def pack(cells):
    return b"".join(struct.pack("<BBBBI", *c) for c in cells)


def cost_depth(cells):
    """Sequence cost by the rules of spec/1.md, and maximum block depth."""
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
            if kind == 0x30:
                cost = outer + 2 + max(cost, first or 0)
            else:
                cost = outer + 1 + k * (cost + 1)
        else:
            cost += 1
    if stack:
        raise ValueError("unbalanced blocks")
    return cost, depth


# --------------------------------------------------------------------------
# Leaves. Convention L0: arguments r0..r3, results as declared, r0..r7 and
# b0..b3 volatile, r8..r15 and b4..b7 never written. No RETURN. Balanced.
# --------------------------------------------------------------------------

SPAN_OK = [  # r0 off, r1 len, r2 cap -> r0 = b0 = (off <= cap and len <= cap - off)
    (0x21, 1, 2, 0, 0),      # b1 = cap < off
    (0x02, 4, 2, 0, 0),      # r4 = cap
    (0x22, 4, 0, 1, 0),      # r4 = max(cap, off)
    (0x11, 4, 4, 0, 0),      # r4 = room = max(cap, off) - off, never negative
    (0x21, 2, 4, 1, 0),      # b2 = room < len
    (0x01, 5, 0, 0, 0),      # r5 = 0
    (0x01, 0, 0, 0, 1),      # r0 = 1
    (0x22, 0, 5, 1, 0),      # r0 = 0 if off beyond cap
    (0x22, 0, 5, 2, 0),      # r0 = 0 if len beyond room
    (0x21, 0, 5, 0, 0),      # b0 = 0 < r0
]

SAT_ADD = [  # r0 a, r1 b -> r0 = min(a + b, 2^64 - 1), r1 = b0 = overflowed
    (0x01, 4, 0, 0, M32),
    (0x03, 4, 4, 0, M32),    # r4 = 2^64 - 1
    (0x11, 5, 4, 0, 0),      # r5 = room = MAX - a
    (0x21, 0, 5, 1, 0),      # b0 = room < b
    (0x22, 1, 5, 0, 0),      # b = min(b, room)
    (0x10, 0, 0, 1, 0),      # a + b, cannot exceed MAX
    (0x01, 1, 0, 0, 0),
    (0x01, 5, 0, 0, 1),
    (0x22, 1, 5, 0, 0),      # r1 = 1 if overflowed
]

SAT_MUL = [  # r0 a, r1 b -> r0 = min(a * b, 2^64 - 1), r1 = b0 = overflowed
    (0x01, 4, 0, 0, M32),
    (0x03, 4, 4, 0, M32),    # r4 = MAX
    (0x01, 5, 0, 0, 0),      # r5 = 0
    (0x01, 6, 0, 0, 1),      # r6 = 1
    (0x20, 1, 1, 5, 0),      # b1 = b == 0
    (0x02, 7, 1, 0, 0),
    (0x22, 7, 6, 1, 0),      # r7 = b, or 1 when b is zero
    (0x13, 7, 4, 7, 0),      # r7 = floor(MAX / r7), divisor never zero
    (0x21, 0, 7, 0, 0),      # b0 = quotient < a
    (0x22, 0, 5, 0, 0),      # a = 0 if overflowed
    (0x12, 0, 0, 1, 0),      # product now fits
    (0x22, 0, 4, 0, 0),      # MAX if overflowed
    (0x02, 1, 5, 0, 0),
    (0x22, 1, 6, 0, 0),      # r1 = 1 if overflowed
]

LOAD = [  # r0 input offset, r1 scratch offset, r2 n <= 256 -> r0 += n, r1 += n
    (0x01, 4, 0, 0, 1),
    (0x33, 0, 2, 0, 256),    # REPEAT n, limit 256
    (0x04, 5, 0, 0, 0),      # r5 = input byte at r0
    (0x42, 5, 1, 0, 0),      # scratch byte at r1 = r5
    (0x10, 0, 0, 4, 0),
    (0x10, 1, 1, 4, 0),
    (0x32, 1, 0, 0, 0),
]

EMIT = [  # r0 scratch offset, r1 output offset, r2 n <= 256 -> r0 += n, r1 += n
    (0x01, 4, 0, 0, 1),
    (0x33, 0, 2, 0, 256),
    (0x40, 5, 0, 0, 0),      # r5 = scratch byte at r0
    (0x44, 5, 1, 0, 0),      # output byte at r1 = r5
    (0x10, 0, 0, 4, 0),
    (0x10, 1, 1, 4, 0),
    (0x32, 1, 0, 0, 0),
]

CRC32 = [  # r0 scratch offset, r1 n <= 256, r2 previous crc -> r0 = crc
    (0x01, 4, 0, 0, M32),
    (0x15, 2, 2, 4, 0),      # previous crc is taken modulo 2^32
    (0x17, 2, 2, 4, 0),      # c = crc xor 0xffffffff
    (0x01, 5, 0, 0, 0xEDB88320),
    (0x01, 6, 0, 0, 1),
    (0x33, 0, 1, 0, 256),    # REPEAT n, limit 256
    (0x40, 7, 0, 0, 0),      #   r7 = scratch byte at r0
    (0x17, 2, 2, 7, 0),      #   c ^= byte
    (0x10, 0, 0, 6, 0),      #   offset += 1
    (0x01, 7, 0, 0, 8),
    (0x33, 0, 7, 0, 8),      #   REPEAT 8 (count read once, r7 reused below)
    (0x15, 7, 2, 6, 0),      #     r7 = c & 1
    (0x19, 2, 2, 6, 0),      #     c >>= 1
    (0x12, 7, 7, 5, 0),      #     r7 = polynomial or 0
    (0x17, 2, 2, 7, 0),      #     c ^= r7
    (0x32, 1, 0, 0, 0),
    (0x32, 1, 0, 0, 0),
    (0x17, 0, 2, 4, 0),      # r0 = c xor 0xffffffff
]

VARINT_GET = [  # r0 scratch offset, r1 end -> r0 value, r1 next, r2 status
    (0x01, 3, 0, 0, 0),      # r3 = accumulator
    (0x01, 4, 0, 0, 0),      # r4 = shift
    (0x01, 2, 0, 0, 2),      # status = 2 until shown otherwise
    (0x20, 0, 3, 3, 0),      # b0 = running = true
    (0x01, 7, 0, 0, 10),
    (0x33, 0, 7, 0, 10),     # REPEAT 10
    (0x21, 1, 0, 1, 0),      #   b1 = offset < end
    (0x30, 1, 0, 0, 0),      #   IF b1
    (0x40, 5, 0, 0, 0),      #     r5 = byte
    (0x01, 7, 0, 0, 1),
    (0x10, 0, 0, 7, 0),      #     offset += 1
    (0x01, 7, 0, 0, 0x7F),
    (0x15, 6, 5, 7, 0),      #     r6 = low seven bits
    (0x20, 2, 5, 6, 0),      #     b2 = terminator (byte == low)
    (0x01, 7, 0, 0, M32),
    (0x03, 7, 7, 0, M32),
    (0x19, 7, 7, 4, 0),      #     r7 = MAX >> shift
    (0x21, 3, 7, 6, 0),      #     b3 = low does not fit at this shift
    (0x30, 3, 0, 0, 0),      #     IF b3
    (0x21, 0, 2, 2, 0),      #       running = false, status stays 2 (tenth byte only)
    (0x31, 0, 0, 0, 0),      #     ELSE
    (0x18, 6, 6, 4, 0),      #       low << shift, checked above
    (0x16, 3, 3, 6, 0),      #       accumulate
    (0x30, 2, 0, 0, 0),      #       IF terminator
    (0x21, 0, 2, 2, 0),      #         running = false
    (0x01, 1, 0, 0, 0),      #         end = 0
    (0x01, 7, 0, 0, 0),
    (0x20, 1, 5, 7, 0),      #         b1 = byte == 0
    (0x21, 3, 7, 4, 0),      #         b3 = 0 < shift
    (0x01, 2, 0, 0, 0),      #         status = 0
    (0x01, 6, 0, 0, 0),
    (0x01, 7, 0, 0, 2),
    (0x22, 6, 7, 1, 0),      #         r6 = 2 if byte == 0
    (0x22, 2, 6, 3, 0),      #         padded zero byte after the first: 2
    (0x31, 0, 0, 0, 0),      #       ELSE
    (0x01, 7, 0, 0, 7),
    (0x10, 4, 4, 7, 0),      #         shift += 7
    (0x32, 0, 0, 0, 0),
    (0x32, 0, 0, 0, 0),
    (0x32, 0, 0, 0, 0),
    (0x32, 1, 0, 0, 0),      # END REPEAT
    (0x30, 0, 0, 0, 0),      # IF still running
    (0x01, 2, 0, 0, 1),      #   ran out of bytes: 1
    (0x01, 7, 0, 0, 70),
    (0x20, 1, 4, 7, 0),      #   b1 = ten continuation bytes were read
    (0x01, 7, 0, 0, 2),
    (0x22, 2, 7, 1, 0),      #   then 2
    (0x32, 0, 0, 0, 0),
    (0x02, 1, 0, 0, 0),      # r1 = next offset
    (0x02, 0, 3, 0, 0),      # r0 = value
    (0x01, 7, 0, 0, 0),
    (0x21, 1, 7, 2, 0),      # b1 = status != 0
    (0x22, 0, 7, 1, 0),      # then value = 0
    (0x22, 1, 7, 1, 0),      # and next = 0
]

VARINT_PUT = [  # r0 value, r1 scratch offset -> r1 = next offset, r0 = 0
    (0x01, 7, 0, 0, 10),
    (0x20, 0, 7, 7, 0),      # b0 = running = true
    (0x33, 0, 7, 0, 10),     # REPEAT 10
    (0x30, 0, 0, 0, 0),      #   IF running
    (0x01, 7, 0, 0, 0x7F),
    (0x15, 5, 0, 7, 0),      #     r5 = low seven bits
    (0x01, 7, 0, 0, 7),
    (0x19, 0, 0, 7, 0),      #     value >>= 7
    (0x01, 7, 0, 0, 0),
    (0x21, 0, 7, 0, 0),      #     running = 0 < value
    (0x01, 6, 0, 0, 0),
    (0x01, 7, 0, 0, 0x80),
    (0x22, 6, 7, 0, 0),      #     continuation bit if more follows
    (0x16, 5, 5, 6, 0),
    (0x42, 5, 1, 0, 0),      #     scratch byte at r1 = r5
    (0x01, 7, 0, 0, 1),
    (0x10, 1, 1, 7, 0),      #     offset += 1
    (0x32, 0, 0, 0, 0),
    (0x32, 1, 0, 0, 0),
]

R = ["r0", "r1", "r2", "r3"]
LEAVES = {
    # name: cells, argument registers, result registers, memory opcodes
    "span_ok": (SPAN_OK, R[:3], ["r0", "b0"], []),
    "sat_add": (SAT_ADD, R[:2], ["r0", "r1", "b0"], []),
    "sat_mul": (SAT_MUL, R[:2], ["r0", "r1", "b0"], []),
    "load": (LOAD, R[:3], ["r0", "r1"], [0x04, 0x42]),
    "emit": (EMIT, R[:3], ["r0", "r1"], [0x40, 0x44]),
    "crc32": (CRC32, R[:3], ["r0"], [0x40]),
    "varint_get": (VARINT_GET, R[:2], ["r0", "r1", "r2"], [0x40]),
    "varint_put": (VARINT_PUT, R[:2], ["r0", "r1"], [0x42]),
}


class Img:
    """A cell list that remembers where each leaf was pasted."""

    def __init__(self, profile, length, out):
        self.head = (profile, length, out)
        self.cells = []
        self.splices = []

    def c(self, *cells):
        self.cells.extend(cells)

    def leaf(self, name):
        self.splices.append([name, 16 + 8 * len(self.cells)])
        self.cells.extend(LEAVES[name][0])

    def encode(self):
        p, length, out = self.head
        return struct.pack("<4sBBHHHHH", MAGIC, 1, p, 0, len(self.cells),
                           length, out, 0) + pack(self.cells)


# --------------------------------------------------------------------------
# Library images.
# --------------------------------------------------------------------------

def fit():
    """Profile 0. Input u64 used, count, size, cap. 1 iff used+count*size <= cap."""
    m = Img(0, 32, 0)
    m.c((0x01, 8, 0, 0, 8),
        (0x05, 0, 8, 0, 0),      # r0 = count
        (0x10, 9, 8, 8, 0),      # r9 = 16
        (0x05, 1, 9, 0, 0))      # r1 = size
    m.leaf("sat_mul")
    m.c((0x02, 10, 1, 0, 0),     # r10 = product overflowed
        (0x02, 1, 0, 0, 0),      # r1 = product
        (0x01, 11, 0, 0, 0),
        (0x05, 0, 11, 0, 0))     # r0 = used
    m.leaf("sat_add")
    m.c((0x16, 10, 10, 1, 0),    # either overflow
        (0x10, 9, 9, 8, 0),      # r9 = 24
        (0x05, 12, 9, 0, 0),     # r12 = cap
        (0x21, 4, 12, 0, 0),     # b4 = cap < total
        (0x01, 13, 0, 0, 1),
        (0x22, 13, 11, 4, 0),    # 0 if beyond cap
        (0x21, 5, 11, 10, 0),    # b5 = overflowed
        (0x22, 13, 11, 5, 0),    # 0 if overflowed
        (0x00, 13, 0, 0, 0))
    return m


def crc32():
    """Input u32 previous crc, u16 n <= 250, 250 data bytes. Value: CRC-32."""
    m = Img(1, 256, 0)
    m.c((0x01, 8, 0, 0, 0),
        (0x05, 9, 8, 0, 0),      # r9 = first input word
        (0x03, 10, 9, 0, 0),     # r10 = previous crc (low 32 bits)
        (0x01, 11, 0, 0, 32),
        (0x19, 9, 9, 11, 0),
        (0x01, 11, 0, 0, 0xFFFF),
        (0x15, 9, 9, 11, 0),     # r9 = n
        (0x01, 11, 0, 0, 251),
        (0x21, 4, 9, 11, 0),     # b4 = n < 251
        (0x23, 4, 0, 0, 0),      # REQUIRE: the count fits the window
        (0x01, 0, 0, 0, 6),
        (0x01, 1, 0, 0, 0),
        (0x02, 2, 9, 0, 0))
    m.leaf("load")               # input[6..6+n) -> scratch[0..n)
    m.c((0x01, 0, 0, 0, 0),
        (0x02, 1, 9, 0, 0),
        (0x02, 2, 10, 0, 0))
    m.leaf("crc32")
    m.c((0x00, 0, 0, 0, 0))
    return m


def frame_enc():
    """Input u16 n <= 248, 248 payload bytes. Output: EF1 frame. Value: its size."""
    m = Img(1, 250, 254)
    m.c((0x01, 8, 0, 0, 0),
        (0x05, 9, 8, 0, 0),
        (0x01, 11, 0, 0, 0xFFFF),
        (0x15, 9, 9, 11, 0),     # r9 = n
        (0x01, 11, 0, 0, 249),
        (0x21, 4, 9, 11, 0),
        (0x23, 4, 0, 0, 0),      # REQUIRE n < 249
        (0x02, 0, 9, 0, 0),
        (0x01, 1, 0, 0, 0))
    m.leaf("varint_put")         # scratch[0..h) = varint(n)
    m.c((0x02, 10, 1, 0, 0),     # r10 = h
        (0x01, 0, 0, 0, 2),
        (0x02, 1, 10, 0, 0),
        (0x02, 2, 9, 0, 0))
    m.leaf("load")               # input[2..2+n) -> scratch[h..h+n)
    m.c((0x10, 12, 10, 9, 0),    # r12 = h + n
        (0x01, 0, 0, 0, 0),
        (0x02, 1, 12, 0, 0),
        (0x01, 2, 0, 0, 0))
    m.leaf("crc32")              # over prefix and payload
    m.c((0x43, 0, 12, 0, 0),     # scratch word at h+n = crc (upper half zero)
        (0x01, 13, 0, 0, 4),
        (0x10, 12, 12, 13, 0),   # r12 = frame size
        (0x01, 0, 0, 0, 0),
        (0x01, 1, 0, 0, 0),
        (0x02, 2, 12, 0, 0))
    m.leaf("emit")
    m.c((0x00, 12, 0, 0, 0))
    return m


def frame_dec():
    """Input u16 fill <= 254, 254 buffer bytes. See README for the result."""
    m = Img(1, 256, 248)
    m.c((0x01, 14, 0, 0, 0),
        (0x05, 8, 14, 0, 0),
        (0x01, 15, 0, 0, 0xFFFF),
        (0x15, 8, 8, 15, 0),     # r8 = fill
        (0x01, 15, 0, 0, 255),
        (0x21, 4, 8, 15, 0),
        (0x23, 4, 0, 0, 0),      # REQUIRE fill < 255
        (0x01, 0, 0, 0, 2),
        (0x01, 1, 0, 0, 0),
        (0x02, 2, 8, 0, 0))
    m.leaf("load")               # input[2..2+fill) -> scratch[0..fill)
    m.c((0x01, 0, 0, 0, 0),
        (0x02, 1, 8, 0, 0))
    m.leaf("varint_get")
    m.c((0x02, 9, 0, 0, 0),      # r9 = n
        (0x02, 10, 1, 0, 0),     # r10 = h
        (0x01, 11, 0, 0, 0),     # r11 = status
        (0x01, 12, 0, 0, 0),     # r12 = consumed
        (0x01, 13, 0, 0, 0),     # r13 = length field
        (0x01, 15, 0, 0, 2),
        (0x20, 4, 2, 15, 0),
        (0x22, 11, 15, 4, 0),    # bad prefix: status 2
        (0x01, 15, 0, 0, 0),
        (0x20, 4, 2, 15, 0),     # b4 = prefix complete
        (0x30, 4, 0, 0, 0),      # IF b4
        (0x01, 15, 0, 0, 248),
        (0x21, 5, 15, 9, 0),     #   b5 = 248 < n
        (0x30, 5, 0, 0, 0),      #   IF b5
        (0x01, 11, 0, 0, 3),     #     too long for this window: status 3
        (0x31, 0, 0, 0, 0),      #   ELSE
        (0x10, 14, 10, 9, 0),    #     r14 = h + n
        (0x01, 15, 0, 0, 4),
        (0x10, 13, 14, 15, 0),   #     r13 = whole frame size
        (0x02, 0, 10, 0, 0),
        (0x10, 1, 9, 15, 0),     #     r1 = n + 4
        (0x02, 2, 8, 0, 0))
    m.leaf("span_ok")            #     is [h, h+n+4) inside [0, fill)?
    m.c((0x30, 0, 0, 0, 0),      #     IF b0
        (0x01, 0, 0, 0, 0),
        (0x02, 1, 14, 0, 0),
        (0x01, 2, 0, 0, 0))
    m.leaf("crc32")
    m.c((0x41, 15, 14, 0, 0),    #       r15 = scratch word at h+n
        (0x03, 15, 15, 0, 0),    #       its low 32 bits
        (0x20, 5, 0, 15, 0),
        (0x30, 5, 0, 0, 0),      #       IF crc matches
        (0x01, 11, 0, 0, 1),     #         status 1
        (0x02, 12, 13, 0, 0),    #         consumed = frame size
        (0x02, 13, 9, 0, 0),     #         length field = n
        (0x02, 0, 10, 0, 0),
        (0x01, 1, 0, 0, 0),
        (0x02, 2, 9, 0, 0))
    m.leaf("emit")               #         scratch[h..h+n) -> output[0..n)
    m.c((0x31, 0, 0, 0, 0),      #       ELSE
        (0x01, 11, 0, 0, 4),     #         status 4
        (0x01, 13, 0, 0, 0),
        (0x32, 0, 0, 0, 0),
        (0x32, 0, 0, 0, 0),      #     END (not yet whole: status 0, size hint)
        (0x32, 0, 0, 0, 0),
        (0x32, 0, 0, 0, 0),
        (0x01, 15, 0, 0, 16),
        (0x18, 12, 12, 15, 0),
        (0x01, 15, 0, 0, 32),
        (0x18, 13, 13, 15, 0),
        (0x16, 11, 11, 12, 0),
        (0x16, 11, 11, 13, 0),   # status | consumed << 16 | length << 32
        (0x00, 11, 0, 0, 0))
    return m


# --------------------------------------------------------------------------
# One harness shape for every leaf. Input: four u64 arguments, 64 data bytes.
# Output (256 bytes): r0..r3, b0, r8..r15, b4..b7 packed, scratch[0..64),
# then 80 bytes that only the leaf can have staged.
# --------------------------------------------------------------------------

def junk(i):
    return 0xA5A50000 | i * 0x111, 0x0BAD0000 | i


def harness(name):
    m = Img(1, 96, 256)
    m.c((0x01, 0, 0, 0, 32), (0x01, 1, 0, 0, 0), (0x01, 2, 0, 0, 64))
    m.leaf("load")                               # data -> scratch[0..64)
    for i in range(4, 16):                       # dirty every other register
        lo, hi = junk(i)
        m.c((0x01, i, 0, 0, lo), (0x03, i, i, 0, hi))
    for i in range(8):                           # b5 and b7 false, rest true
        m.c((0x21 if i in (5, 7) else 0x20, i, 8, 8, 0))
    for i, at in ((3, 24), (2, 16), (1, 8), (0, 0)):
        m.c((0x01, i, 0, 0, at), (0x05, i, i, 0, 0))
    m.leaf(name)
    m.c((0x01, 4, 0, 0, 0), (0x01, 5, 0, 0, 8))
    for i in (0, 1, 2, 3):
        m.c((0x45, i, 4, 0, 0), (0x10, 4, 4, 5, 0))
    m.c((0x01, 6, 0, 0, 0), (0x01, 7, 0, 0, 1), (0x22, 6, 7, 0, 0),
        (0x45, 6, 4, 0, 0), (0x10, 4, 4, 5, 0))
    for i in range(8, 16):
        m.c((0x45, i, 4, 0, 0), (0x10, 4, 4, 5, 0))
    m.c((0x02, 8, 0, 0, 0), (0x01, 1, 0, 0, 0))  # r8 = r0 for the return
    for j in range(4):
        m.c((0x01, 2, 0, 0, 0), (0x01, 3, 0, 0, 1 << j),
            (0x22, 2, 3, 4 + j, 0), (0x16, 1, 1, 2, 0))
    m.c((0x45, 1, 4, 0, 0),
        (0x01, 0, 0, 0, 0), (0x01, 1, 0, 0, 112), (0x01, 2, 0, 0, 64))
    m.leaf("emit")                               # scratch[0..64) -> output
    m.c((0x00, 8, 0, 0, 0))
    return m


def build():
    files, manifest = {}, {"convention": "L0", "leaves": {}, "images": {}}
    for name, (cells, args, results, mem) in LEAVES.items():
        cost, depth = cost_depth(cells)
        img = harness(name)
        at = img.splices[1][1]       # splice 0 is the data prologue
        manifest["leaves"][name] = {
            "sha256": hashlib.sha256(pack(cells)).hexdigest(),
            "cells": len(cells), "cost": cost, "depth": depth,
            "args": args, "results": results,
            "memory_ops": ["%02x" % op for op in mem],
            "profile0": not mem and depth == 0,
            "harness": "leaf/%s.emp" % name, "at": at,
        }
        files["leaf/%s.emp" % name] = img
    for name, make in (("fit", fit), ("crc32", crc32),
                       ("frame_enc", frame_enc), ("frame_dec", frame_dec)):
        files["lib/%s.emp" % name] = make()
    for path, img in files.items():
        data = img.encode()
        cost, depth = cost_depth(img.cells)
        glue = len(img.cells) - sum(len(LEAVES[n][0]) for n, _ in img.splices)
        manifest["images"][path] = {
            "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            "profile": img.head[0], "input": img.head[1], "output": img.head[2],
            "cells": len(img.cells), "glue_cells": glue,
            "W": cost if img.head[0] else 0, "depth": depth,
            "splices": img.splices,
        }
        files[path] = data
    files["manifest.json"] = (json.dumps(manifest, indent=1, sort_keys=True)
                              + "\n").encode()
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
