"""Emit a single Profile 1 page. No external runtime dependencies."""
import struct
from pathlib import Path

IMAGE = Path(__file__).with_name("rank.emp")
SLOTS = 30
COST = 7 + 7 * SLOTS + 3


def program():
    ops = [
        (0x05, 1, 0, 0, 0),       # p = incoming prefix
        (0x01, 2, 0, 0, 8),
        (0x05, 3, 2, 0, 0),       # ticket
        (0x01, 4, 0, 0, 16),      # input cursor
        (0x01, 5, 0, 0, 1),
        (0x01, 6, 0, 0, SLOTS),
        (0x33, 0, 6, 0, SLOTS),
        (0x05, 7, 4, 0, 0),
        (0x10, 1, 1, 7, 0),       # checked even after the first hit
        (0x21, 0, 3, 1, 0),       # ticket < p
        (0x22, 8, 5, 0, 0),       # sticky bit, valid by monotonicity
        (0x10, 9, 9, 8, 0),       # number of upper bounds above the ticket
        (0x10, 4, 4, 2, 0),
        (0x32, 1, 0, 0, 0),
        (0x11, 9, 6, 9, 0),       # number at or below the ticket
        (0x45, 1, 0, 0, 0),       # prefix in output
        (0x00, 9, 0, 0, 0),       # count as return value
    ]
    return (struct.pack("<4sBBHHHHH", b"\xa7CR\x1a", 1, 1, 0, len(ops), 256, 8, 0)
            + b"".join(struct.pack("<4BI", *op) for op in ops))


if __name__ == "__main__":
    IMAGE.write_bytes(program())
