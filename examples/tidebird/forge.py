"""Numeric encoding of Tidebird's profile 1 image. No pathfinding runs here."""
import struct
from pathlib import Path


def image():
    cells = []

    def op(code, x=0, y=0, z=0, k=0):
        cells.append(struct.pack('<4BI', code, x, y, z, k))

    def lit(x, n):
        op(1, x, k=n)

    def times(n):
        lit(15, n)
        op(0x33, y=15, k=n)

    def end_loop():
        op(0x32, 1)

    def branch(test, a, b):
        op(test, 0, a, b)
        op(0x30)

    def end():
        op(0x32)

    def require(test, a, b):
        op(test, 0, a, b)
        op(0x23)

    # r0..4 stay 0, 1, 11, 121, 256. Require a closed reef border.
    for i, n in enumerate([1, 11, 121, 256], 1):
        lit(i, n)
    lit(8, 4)
    lit(9, 10)
    times(121)
    op(4, 6, 5)
    require(0x21, 6, 8)
    for axis in [0x13, 0x14]:
        op(axis, 7, 5, 2)
        for edge in [0, 9]:
            branch(0x20, 7, edge)
            require(0x20, 6, 0)
            end()
    op(0x10, 5, 5, 1)
    end_loop()

    op(4, 5, 3)                  # beacon
    require(0x21, 5, 3)
    op(4, 6, 5)
    lit(7, 3)
    require(0x20, 6, 7)
    lit(14, 122)
    op(4, 14, 14)                # requested table
    lit(7, 7)
    require(0x21, 14, 7)
    op(0x12, 14, 14, 4)

    # r6 head, r7 tail. Queue holds both beacon phases at distance code 1.
    lit(6, 1792)
    op(2, 7, 6)
    times(2)
    op(0x42, 5, 7)
    op(0x42, 1, 5)
    op(0x10, 7, 7, 1)
    op(0x10, 5, 5, 3)
    end_loop()

    times(162)
    branch(0x21, 6, 7)
    op(0x40, 5, 6)               # r5 state
    op(0x10, 6, 6, 1)
    op(0x40, 8, 5)
    op(0x10, 8, 8, 1)            # r8 neighbor distance code
    op(0x14, 9, 5, 3)            # r9 position
    op(0x13, 10, 5, 3)
    op(0x11, 10, 1, 10)          # r10 next phase
    op(0x18, 11, 1, 10)          # r11 permission bit
    op(0x12, 10, 10, 3)          # r10 next phase offset
    for page, (code, delta) in enumerate([
        (0x11, 2), (0x10, 1), (0x10, 2), (0x11, 1), (0x10, 0)
    ], 1):                       # north, east, south, west, wait
        op(code, 12, 9, delta)
        op(4, 13, 12)
        op(0x15, 13, 13, 11)
        branch(0x20, 13, 11)
        op(0x10, 12, 12, 10)
        lit(13, page * 256)
        op(0x10, 13, 13, 5)
        op(0x42, 12, 13)         # transition, even for an old neighbor
        op(0x40, 13, 12)
        branch(0x20, 13, 0)
        op(0x42, 8, 12)          # mark before enqueue
        op(0x42, 12, 7)
        op(0x10, 7, 7, 1)
        lit(13, 1536)
        op(0x10, 13, 13, 12)
        op(0x42, 5, 13)          # next state toward the beacon
        end()
        end()
    end()
    end_loop()

    # Publish exactly 242 entries. The last 2 cells compute and return coverage.
    lit(5, 0)
    times(242)
    op(0x40, 8, 14)
    op(0x44, 8, 5)
    op(0x10, 14, 14, 1)
    op(0x10, 5, 5, 1)
    end_loop()
    lit(6, 1792)
    op(0x11, 7, 7, 6)
    op(0, 7)
    return struct.pack('<4sBB5H', b'\xa7CR\x1a', 1, 1, 0, len(cells), 123, 242, 0) + b''.join(cells)


if __name__ == '__main__':
    Path(__file__).with_name('tidebird.acr').write_bytes(image())
