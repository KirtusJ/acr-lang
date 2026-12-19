"""Construction-time generator for the wide multiplication images.

    python wide/build.py          write mul256.emp, mul256_small.emp, manifest.json
    python wide/build.py --check  regenerate in memory and compare with disk

Needed only to rebuild the images. The images are complete Emperor programs
and need nothing from this file to be used. No dependency on tools/. No
assert. Same result with and without -O.

Both images compute the same function with the same arithmetic:

    input   64 bytes: a, then b, each 32 bytes little-endian
    output  64 bytes: a * b little-endian
    value   1 if a * b >= 2^256, otherwise 0

Limbs are 32 bits. Row i adds a[i] * b to the running result, one limb at a
time:   t = a[i] * b[j] + r[i+j] + carry,   r[i+j] = t mod 2^32,
        carry = floor(t / 2^32).
With every limb and carry at most 2^32 - 1,
        t <= (2^32 - 1)^2 + 2 * (2^32 - 1) = 2^64 - 1,
so no step can leave the 64-bit range and the new carry is again at most
2^32 - 1. Result limb k lives in scratch as an eight-byte word at 32 * k.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAGIC = bytes.fromhex("a743521a")
CAP = 1 << 20


class P:
    """A cell list with one-line helpers. Each helper appends one literal cell."""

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
    def bor(self, x, y, z): self.c(0x16, x, y, z)
    def shl(self, x, y, z): self.c(0x18, x, y, z)
    def shr(self, x, y, z): self.c(0x19, x, y, z)
    def lt(self, b, y, z): self.c(0x21, b, y, z)
    def sel(self, x, y, b): self.c(0x22, x, y, b)
    def rep(self, y, k): self.c(0x33, 0, y, k=k)
    def endr(self): self.c(0x32, 1)
    def ld8(self, x, y): self.c(0x41, x, y)
    def st8(self, x, y): self.c(0x43, x, y)
    def out8(self, x, y): self.c(0x45, x, y)
    def ret(self, r): self.c(0x00, r)


AI, T, U, C, M, S = 8, 9, 10, 11, 12, 13      # a[i], product, limb, carry, 2^32-1, 32


def high_half(p, ptr, out, four, eight, seen):
    """Result limbs 8..15 to output bytes 32..63, two limbs per word.
    `four` and `eight` already hold 4 and 8. `seen` collects the OR of the
    four words. Then value = (seen != 0)."""
    p.rep(four, 4)
    p.ld8(U, ptr), p.add(ptr, ptr, S)
    p.ld8(C, ptr), p.add(ptr, ptr, S)
    p.shl(C, C, S), p.add(U, U, C)             # below 2^32, times 2^32, plus below 2^32
    p.out8(U, out), p.bor(seen, seen, U), p.add(out, out, eight)
    p.endr()
    p.li(T, 0), p.lt(0, T, seen), p.li(U, 1), p.sel(T, U, 0)
    p.ret(T)


def fast():
    """Inner loop unrolled, b in r0..r7. r14 result pointer, r15 = 4 * i."""
    p, PR, PA = P(), 14, 15
    p.li(M, 0xFFFFFFFF), p.li(S, 32)
    p.li(T, 32), p.li(U, 8)
    for k in range(4):                         # b: four input words, two limbs each
        p.in8(C, T), p.band(2 * k, C, M), p.shr(2 * k + 1, C, S)
        if k < 3:
            p.add(T, T, U)
    p.rep(U, 8)                                # U still holds 8
    p.in8(AI, PA), p.band(AI, AI, M)           # a[i]: low half of the word at 4 * i
    for j in range(8):
        p.mul(T, j, AI), p.ld8(U, PR), p.add(T, T, U)
        if j:
            p.add(T, T, C)                     # at most 2^64 - 1
            p.band(U, T, M), p.st8(U, PR)
        else:
            # Limb i is final. All of t is staged at 4i: the limb in bytes
            # 4i..4i+3, the carry in 4i+4..4i+7, where the next row or the
            # high half below overwrites it.
            p.out8(T, PA)
        p.shr(C, T, S), p.add(PR, PR, S)
    p.st8(C, PR)                               # limb i + 8, not written before
    p.li(T, 224), p.sub(PR, PR, T)             # back to limb i + 1
    p.li(T, 4), p.add(PA, PA, T)
    p.endr()
    p.li(0, 8), p.li(1, 0)                     # b is no longer needed
    high_half(p, PR, PA, T, 0, 1)              # PR = 256, PA = 32, T = 4 from the last row
    return p.cells


def small():
    """Both loops kept. b[j] is read from the input on every use."""
    p, PR, PA, PB, FOUR, ROW, N, SEEN = P(), 14, 15, 0, 1, 2, 3, 5
    p.li(M, 0xFFFFFFFF), p.li(S, 32), p.li(FOUR, 4), p.li(N, 8)
    p.rep(N, 8)
    p.in8(AI, PA), p.band(AI, AI, M)
    p.li(PB, 28), p.li(C, 0), p.mov(PR, ROW)
    p.rep(N, 8)
    p.in8(U, PB), p.shr(U, U, S)               # b[j]: high half of the word at 28 + 4 * j
    p.mul(T, U, AI), p.ld8(U, PR), p.add(T, T, U), p.add(T, T, C)
    p.band(U, T, M), p.st8(U, PR), p.shr(C, T, S)
    p.add(PB, PB, FOUR), p.add(PR, PR, S)
    p.endr()
    p.st8(C, PR)                               # limb i + 8, not written before
    p.ld8(U, ROW), p.out8(U, PA)               # limb i is final
    p.add(ROW, ROW, S), p.add(PA, PA, FOUR)
    p.endr()
    high_half(p, ROW, PA, FOUR, N, SEEN)       # ROW = 256, PA = 32, N = 8, SEEN still zero
    return p.cells


def cost_depth(cells):
    stack, cost, depth = [], 0, 0
    for op, x, y, z, k in cells:
        if op == 0x33:
            stack.append((k, cost))
            depth = max(depth, len(stack))
            cost = 0
        elif op == 0x32:
            k, outer = stack.pop()
            cost = outer + 1 + k * (cost + 1)
        else:
            cost += 1
    if stack:
        raise ValueError("unbalanced blocks")
    return cost, depth


def build():
    files, man = {}, {}
    for name, cells in (("mul256.emp", fast()), ("mul256_small.emp", small())):
        raw = b"".join(struct.pack("<BBBBI", *c) for c in cells)
        image = struct.pack("<4sBBHHHHH", MAGIC, 1, 1, 0, len(cells), 64, 64, 0) + raw
        cost, depth = cost_depth(cells)
        if len(cells) > 1024 or cost > CAP:
            raise ValueError("image outside the machine limits")
        files[name] = image
        man[name] = {"sha256": hashlib.sha256(image).hexdigest(), "bytes": len(image),
                     "cells": len(cells), "W": cost, "depth": depth, "input": 64, "output": 64}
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
        (HERE / path).write_bytes(data)
    print("wrote %d files" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
