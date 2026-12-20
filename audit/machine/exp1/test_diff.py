"""Differential test: every non-fault kernel against model.py.
usage: python test_diff.py [cases] [seed] [kernel ...]"""
import random, struct, sys
import build, gen
from harness import Kernel


def directed():
    """Boundary cases written by hand from spec/0.md."""
    I, ld = gen.image, gen.load
    M = 2**64 - 1
    out = []
    ex = bytes.fromhex("a743521a010000000200000000000000010000002a0000000000000000000000")
    out += [(ex, b"", 1048576, None, None), (ex, b"", 1, None, None),
            (ex, b"", 0, None, None), (ex, b"", 2, None, None),
            (ex, b"", 1048577, None, None), (ex, b"x", 5, None, None)]
    for a in gen.EDGE:
        for c in gen.EDGE:
            for op in gen.R3:
                out.append((I(ld(1, a) + ld(2, c) + [(op, 3, 1, 2, 0), (0, 3, 0, 0, 0)]),
                            b"", 1048576, None, None))
            for op in (0x20, 0x21):
                out.append((I(ld(1, a) + ld(2, c) + [(op, 5, 1, 2, 0), (0x22, 4, 1, 5, 0),
                            (0x23, 5, 0, 0, 0), (0, 4, 0, 0, 0)]), b"", 1048576, None, None))
    for L in (0, 1, 7, 8, 9, 255, 256):
        data = bytes((i * 7 + 1) & 255 for i in range(L))
        for i in (0, 1, L - 9, L - 8, L - 7, L - 1, L, L + 1, 2**32, M - 7, M):
            if 0 <= i <= M:
                for op in (4, 5):
                    out.append((I(ld(1, i) + [(op, 2, 1, 0, 0), (0, 2, 0, 0, 0)], L),
                                data, 1048576, None, None))
    # aliasing: destination equals a source, all registers
    for r in range(16):
        out.append((I(ld(r, 3) + [(0x10, r, r, r, 0), (0x12, r, r, r, 0), (0, r, 0, 0, 0)]),
                    b"", 9, None, None))
    # largest image, each budget class
    big = I([(1, i & 15, 0, 0, i) for i in range(1023)] + [(0, 7, 0, 0, 0)])
    for b in (0, 1, 1022, 1023, 1024, 1025, 1048576):
        out.append((big, b"", b, None, None))
    # every opcode byte and every field byte, in a nonfinal and the final cell
    for op in range(256):
        out.append((I([(op, 0, 0, 0, 0), (0, 0, 0, 0, 0)]), b"", 9, None, None))
        out.append((I([(1, 0, 0, 0, 0), (op, 0, 0, 0, 0)]), b"", 9, None, None))
        for f in range(1, 5):
            for v in (1, 7, 8, 15, 16, 128, 255):
                c = bytearray(8); c[0] = op; c[f if f < 4 else 4 + v % 4] = v
                out.append((I([struct.unpack("<BBBBI", c), (0, 0, 0, 0, 0)]),
                            b"", 9, None, None))
    # every single bit of a cell, for every defined opcode, nonfinal and final;
    # and every field at its largest permitted value
    for op, lim in gen.model.SHAPES.items():
        for bit in range(8, 64):
            c = struct.unpack("<BBBBI", struct.pack("<Q", op | 1 << bit))
            out.append((I([c, (0, 0, 0, 0, 0)]), b"", 9, None, None))
            out.append((I([(1, 0, 0, 0, 0), c]), b"", 9, None, None))
        top = (op,) + tuple(l - 1 for l in lim)
        out.append((I([top, (0, 0, 0, 0, 0)]), b"", 9, None, None))
        out.append((I([(1, 0, 0, 0, 0), top]), b"", 9, None, None))
    # header: every single-bit change of the 16 header bytes of a valid image
    base = I([(1, 1, 0, 0, 5), (0, 1, 0, 0, 0)])
    for bit in range(128):
        b = bytearray(base); b[bit >> 3] ^= 1 << (bit & 7)
        out.append((bytes(b), b"", 9, None, None))
    # transported lengths around every limit
    for li in (0, 15, 16, 24, 31, 32, 33, 40, 8208, 8209, 2**31, 2**32 - 1):
        out.append((base, b"", 9, li, None))
    for ld in (1, 255, 256, 257, 2**32 - 1):
        out.append((base, b"", 9, None, ld))
    for bud in (1048575, 1048576, 1048577, 2**31, 2**32 - 1):
        out.append((base, b"", bud, None, None))
    return out


def check(k, case, tag, fails, seed=None):
    exp = gen.expect(case).encode()
    img, data, budget, li, ld = case
    got = k.call(img, data, budget, len_image=li, len_input=ld, seed=seed)
    if seed is not None:   # random mailbox fill changes storage the oracle pads
        return got
    if got["result"] != exp or got["problems"]:
        fails.append((k.name, tag, struct.unpack_from("<IIIIQ", got["result"]),
                      struct.unpack_from("<IIIIQ", exp), got["problems"],
                      img.hex()[:120], data.hex()[:40], budget, li, ld))
    return got


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    names = sys.argv[3:] or [c for c in build.CONFIGS if c.startswith("k")]
    rng = random.Random(seed)
    cases = [("peer", c) for _, c, _ in gen.peers()]
    for name, c, exp in gen.peers():   # the oracle itself against Neon's predictions
        r = gen.expect(c)
        assert [r.status, r.offset, r.spent, len(r.output), r.value] == exp, name
    cases += [("directed", c) for c in directed()]
    for _ in range(n):
        c = gen.rand_program(rng)
        cases.append(("random", c))
        for _ in range(2):
            cases.append(("mutant", gen.mutate(rng, c)))
    hist = {}
    for _, c in cases:
        s = gen.expect(c).status
        hist[s] = hist.get(s, 0) + 1
    print("cases", len(cases), "oracle status histogram", dict(sorted(hist.items())))
    bad = 0
    for name in names:
        k = Kernel(name)
        fails = []
        for tag, c in cases:
            check(k, c, tag, fails)
        # mailbox pre-filled with random bytes: results must not depend on stale
        # result bytes, ignored regions or private storage
        nf = 0
        for i, (tag, c) in enumerate(cases[::23]):
            if c[3] is None and c[4] is None:
                nf += 1
                g = k.call(c[0], c[1], c[2], seed=i)
                if g["result"] != gen.expect(c).encode() or g["problems"]:
                    fails.append((k.name, "randfill " + tag, g["problems"], c[0].hex()[:120]))
        print(f"{name:20s} {len(cases) - len(fails)}/{len(cases)} agree "
              f"(plus {nf} random-fill reruns)")
        for f in fails[:5]:
            print("   FAIL", f)
        bad += len(fails)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
