"""Build the Profile 1 five-row integer allocation kernel."""
from pathlib import Path
import struct

IMAGE = Path(__file__).with_name("share.emp")


def program():
    # r0 constant 0, r1 remaining budget, r2 stride, r3 cursor, r4 repetitions,
    # r5-r8 row total, penalty, lower and upper endpoints, r12 accumulated share.
    cells = [(0x05,1,0,0,0), (1,2,0,0,8), (1,3,0,0,8), (1,4,0,0,5),
             (0x33,0,4,0,5)]
    for r in range(5,9):
        cells.extend([(0x05,r,3,0,0), (0x10,3,3,2,0)])
    cells += [
        (0x21,0,0,5,0), (0x23,0,0,0,0),    # positive row total
        (0x11,9,5,8,0), (0x11,9,8,7,0),    # enforce lo <= hi <= total
        (0x10,9,5,6,0), (0x12,10,1,5,0), (0x13,10,10,9,0),
        (0x11,1,1,10,0),                     # debit reserved share
        (0x12,11,10,8,0), (0x13,11,11,5,0), # upper floor
        (0x12,9,10,7,0), (0x13,9,9,5,0),    # lower floor
        (0x11,11,11,9,0), (0x10,12,12,11,0),
        (0x32,1,0,0,0),
        (0x20,0,0,1,0), (0x23,0,0,0,0),    # no unallocated remainder
        (0,12,0,0,0),
    ]
    return (struct.pack("<4sBBHHHHH", b"\xa7CR\x1a", 1, 1, 0, len(cells), 168, 0, 0)
            + b"".join(struct.pack("<4BI", *v) for v in cells))


if __name__ == "__main__":
    IMAGE.write_bytes(program())
