"""Deterministic fixture bytes. No source-language parser or runtime builder."""
from pathlib import Path
from control import cell as c, image, repeat, alt, end, done

EX = Path(__file__).resolve().parents[1] / "examples"


def gcd64():
    # Euclid over two words. 96 updates cover even the consecutive Fibonacci case.
    return image(c(5, 1), c(1, 2, k=8), c(5, 2, 2), c(1, 3, k=96),
                 repeat(96, 3), c(0x21, 0, 0, 2), c(0x30),
                 c(0x14, 4, 1, 2), c(2, 1, 2), c(2, 2, 4), end, done,
                 c(0x20, 0, 0, 2), c(0x23), c(0, 1), size=16)


def sort16():
    # Read into scratch. Fifteen shrinking sweeps, each comparing adjacent bytes.
    return image(c(1, 1, k=1), c(1, 2, k=16), c(1, 3, k=15),
                 repeat(16, 2), c(4, 4, 5), c(0x42, 4, 5),
                 c(0x10, 5, 5, 1), done,
                 repeat(15, 3), c(1, 5), repeat(15, 3),
                 c(0x10, 6, 5, 1), c(0x40, 7, 5), c(0x40, 8, 6),
                 c(0x21, 0, 8, 7), c(0x30), c(0x42, 7, 6), c(0x42, 8, 5), end,
                 c(2, 5, 6), done, c(0x11, 3, 3, 1), done,
                 c(0x41, 9), c(0x45, 9), c(1, 10, k=8), c(0x41, 9, 10),
                 c(0x45, 9, 10), c(0), size=16, output=16)


def ordered():
    # 0,1 constants. 2 length, 3 upper sentinel, 4 mandatory bits, 5 full flag,
    # 6 index, 7 previous, 8 end of reported list, 9 seen, 10 required,
    # 11 reported, 12..13 temporary, 14 outcome. No shift of unchecked input.
    return image(
        c(1, 1, k=1), c(1, 2, k=6), c(1, 3, k=7), c(1, 4, k=98),
        c(4, 5), c(1, 6, k=1), c(1, 14, k=1),
        c(0x21, 0, 1, 5), c(0x22, 14, 0, 0),
        repeat(6, 2),
        c(4, 10, 6), c(0x10, 12, 6, 2), c(4, 11, 12),
        c(0x21, 0, 2, 10), c(0x22, 14, 0, 0), c(0x22, 10, 0, 0),
        c(0x20, 0, 10, 0), c(0x30),
        c(2, 7, 3), alt,
        c(0x21, 0, 7, 10), c(0x30), c(2, 7, 10), alt, c(1, 14), end,
        c(0x18, 13, 1, 10), c(0x16, 9, 9, 13), end,
        c(0x20, 1, 11, 0), c(0x30, 1),
        c(1, 8, k=1), alt,
        c(0x17, 12, 10, 11), c(0x16, 12, 12, 8),
        c(0x21, 2, 0, 12), c(0x22, 14, 0, 2), end,
        c(0x10, 6, 6, 1), done,
        c(1, 13, k=126), c(0x20, 0, 5, 1), c(0x22, 4, 13, 0),
        c(0x15, 12, 9, 4), c(0x21, 0, 12, 4), c(0x22, 14, 0, 0), c(0, 14), size=13)


def pair4():
    # Fable's proposal, with explicit rejection of half-empty pairs.
    # r0..4 = 0,1,2,4,255. r5/6 request. r7 cursor, r8/9 slot,
    # r10 exact, r11 possible, r12..15 temporary. No permission bit.
    return image(
        c(1, 1, k=1), c(1, 2, k=2), c(1, 3, k=4), c(1, 4, k=255),
        c(1, 5, k=8), c(4, 5, 5), c(1, 6, k=9), c(4, 6, 6),
        c(0x21, 0, 0, 5), c(0x23), c(0x21, 0, 0, 6), c(0x23),
        repeat(4, 3), c(4, 8, 7), c(0x10, 7, 7, 1), c(4, 9, 7), c(0x10, 7, 7, 1),
        c(1, 12), c(1, 13),
        c(0x20, 0, 8, 0), c(0x22, 12, 1, 0), c(0x20, 1, 9, 0), c(0x22, 13, 1, 1),
        c(0x20, 2, 12, 13), c(0x23, 2),
        c(0x20, 0, 8, 5), c(0x20, 1, 9, 6),
        c(0x30), c(0x22, 10, 1, 1), end,
        c(0x20, 2, 8, 4), c(0x22, 8, 5, 2), c(0x20, 2, 9, 4), c(0x22, 9, 6, 2),
        c(0x20, 0, 8, 5), c(0x20, 1, 9, 6),
        c(0x30), c(0x22, 11, 2, 1), end, done,
        c(0x20, 0, 10, 1), c(0x22, 11, 1, 0),
        c(0x20, 0, 5, 4), c(0x22, 11, 2, 0), c(0x20, 0, 6, 4), c(0x22, 11, 2, 0),
        c(0, 11), size=10)


def binaries():
    return {fn.__name__: fn() for fn in (gcd64, sort16, ordered, pair4)}


def check(write=False):
    for name, buf in binaries().items():
        path = EX / (name+".emp")
        if write:
            path.write_bytes(buf)
        if path.read_bytes() != buf:
            raise ValueError("fixture bytes", name)


if __name__ == "__main__":
    import sys
    check(sys.argv[1:] == ["--write"])
