"""Solver check that the proposed decode routine equals the historical one.

The two routines are modelled over fixed-width machine integers for usize
widths of 16, 32 and 64 bits. The image is an uninterpreted byte array with a
symbolic length of at most isize::MAX, and the cell offset is an unconstrained
usize, so the result covers every slice, every subslice position and every
program counter, including values that violate the caller's contract.

For each width and for both arithmetic modes (wrapping, and overflow checks
that panic) the solver must find no assignment where

  P1  one routine panics and the other does not, or
  P2  neither panics and any decoded field differs, or
  P3  the proposed routine reads an index at or beyond the slice length.

Under the contract established by validation (1 <= count <= 1024,
len = 16 + 8 * count, pc < count) it must also find no assignment where

  P4  either routine panics or the offset arithmetic overflows.

Two deliberately wrong routines are checked as controls. The solver must
produce a counterexample for each. The model is a transcription of the Rust
semantics of slice indexing and integer arithmetic. It does not examine
compiler output. differential.py does that for the 64-bit target.

Writes audit/rust/evidence/proof.json.
"""
import json
import sys

sys.dont_write_bytecode = True
import z3

from common import EVIDENCE

CELL = 8


def add(a, b, mode, ok):
    """usize addition. In 'checked' mode an overflow is a panic."""
    if mode == "checked":
        ok.append(z3.BVAddNoOverflow(a, b, False))
    return a + b


def historical(mem, length, at, w, mode):
    """image[at], image[at + 1..3], read_u32(image, at + 4)."""
    ok = []
    idx = [at] + [add(at, z3.BitVecVal(i, w), mode, ok) for i in (1, 2, 3)]
    base = add(at, z3.BitVecVal(4, w), mode, ok)
    idx += [base] + [add(base, z3.BitVecVal(j, w), mode, ok) for j in (1, 2, 3)]
    ok += [z3.ULT(i, length) for i in idx]                 # each index expression
    return z3.And(ok), [mem[i] for i in idx], idx


def proposed(mem, length, at, w, mode, need=CELL):
    """&image[at..][..8], then constant indices 0..7 into that slice."""
    ok = [z3.ULE(at, length),                              # image[at..]
          z3.UGE(length - at, z3.BitVecVal(need, w))]      # [..8] on the tail
    # Element i of the tail is element at + i of the image. No addition is
    # written in the source. P3 checks that this index is inside the slice.
    idx = [at + z3.BitVecVal(i, w) for i in range(CELL)]
    return z3.And(ok), [mem[i] for i in idx], idx


def ranged(mem, length, at, w, mode):
    """&image[at..at + 8], the alternative that writes the end explicitly."""
    ok = []
    end = add(at, z3.BitVecVal(CELL, w), mode, ok)
    ok += [z3.ULE(at, end), z3.ULE(end, length)]
    idx = [at + z3.BitVecVal(i, w) for i in range(CELL)]
    return z3.And(ok), [mem[i] for i in idx], idx


def fields(b):
    """op, x, y, z and the little-endian immediate."""
    k = z3.Concat(b[7], b[6], b[5], b[4])                  # b4 | b5 << 8 | b6 << 16 | b7 << 24
    return b[0], b[1], b[2], b[3], k


def refuted(claim, *assumptions):
    s = z3.Solver()
    s.set("timeout", 60000)
    s.add(*assumptions, z3.Not(claim))
    r = s.check()
    if r == z3.unknown:
        raise RuntimeError("solver gave no verdict")
    return r == z3.sat, (s.model() if r == z3.sat else None)


def prove(w, mode, candidate):
    length, at = z3.BitVecs("len at", w)
    mem = z3.Array("image", z3.BitVecSort(w), z3.BitVecSort(8))
    slice_ok = z3.ULE(length, z3.BitVecVal((1 << (w - 1)) - 1, w))     # len <= isize::MAX
    ok_a, bytes_a, _ = historical(mem, length, at, w, mode)
    ok_b, bytes_b, idx_b = candidate(mem, length, at, w, mode)
    out = {}
    out["P1 same panic condition"] = not refuted(ok_a == ok_b, slice_ok)[0]
    same = z3.And([p == q for p, q in zip(fields(bytes_a), fields(bytes_b))])
    out["P2 same fields"] = not refuted(z3.Implies(z3.And(ok_a, ok_b), same), slice_ok)[0]
    inside = z3.And([z3.ULT(i, length) for i in idx_b] +
                    [z3.BVAddNoOverflow(at, z3.BitVecVal(i, w), False) for i in range(CELL)])
    out["P3 reads inside slice"] = not refuted(z3.Implies(ok_b, inside), slice_ok)[0]
    # Contract. count and pc are 16-bit header quantities, widened to usize.
    count, pc = z3.BitVecs("count pc", 16)
    wide = (lambda v: v) if w == 16 else (lambda v: z3.ZeroExt(w - 16, v))
    offset_ok = [z3.BVMulNoOverflow(z3.BitVecVal(8, w), wide(pc), False),
                 z3.BVAddNoOverflow(z3.BitVecVal(16, w), 8 * wide(pc), False)]
    contract = [z3.UGE(count, 1), z3.ULE(count, 1024), z3.ULT(pc, count),
                length == 16 + 8 * wide(count), at == 16 + 8 * wide(pc)]
    out["P4 no panic under contract"] = not refuted(z3.And(ok_a, ok_b, *offset_ok), slice_ok, *contract)[0]
    return out


def controls(w):
    """Wrong routines must be caught."""
    length, at = z3.BitVecs("len at", w)
    mem = z3.Array("image", z3.BitVecSort(w), z3.BitVecSort(8))
    slice_ok = z3.ULE(length, z3.BitVecVal((1 << (w - 1)) - 1, w))
    ok_a, bytes_a, _ = historical(mem, length, at, w, "wrapping")
    ok_short, _, _ = proposed(mem, length, at, w, "wrapping", need=7)
    found_short, _ = refuted(ok_a == ok_short, slice_ok)
    ok_b, bytes_b, _ = proposed(mem, length, at, w, "wrapping")
    big_endian = z3.Concat(bytes_b[4], bytes_b[5], bytes_b[6], bytes_b[7])
    found_order, _ = refuted(z3.Implies(z3.And(ok_a, ok_b), fields(bytes_a)[4] == big_endian), slice_ok)
    return {"seven-byte bound is caught": found_short, "big-endian immediate is caught": found_order}


def main():
    doc = dict(z3=z3.get_version_string(), results={}, controls={})
    good = True
    for w in (16, 32, 64):
        for mode in ("wrapping", "checked"):
            for label, candidate in (("proposed", proposed), ("range", ranged)):
                r = prove(w, mode, candidate)
                doc["results"][f"usize {w}, {mode}, {label}"] = r
                good &= all(r.values())
                print(f"usize {w:2d} {mode:8s} {label:8s}", " ".join(f"{k.split()[0]}={'proved' if v else 'FAILED'}" for k, v in r.items()))
        c = controls(w)
        doc["controls"][f"usize {w}"] = c
        good &= all(c.values())
        print(f"usize {w:2d} controls", c)
    doc["all_proved"] = good
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE / "proof.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii", newline="\n")
    if not good:
        raise SystemExit("a property was not proved")


if __name__ == "__main__":
    main()
