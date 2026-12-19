"""Numerical fixtures producing binary artifacts. No textual language input."""
from pathlib import Path
import sys
from cases import image, cell

ROOT = Path(__file__).resolve().parents[1]


def gate_prefix():
    # P = input[1], R = input[0]. Prefix iff all required
    # positions up through the highest p bit are exactly p.
    ops = [cell(4, 1, 0), cell(1, 2, k=1), cell(4, 3, 2),
           cell(2, 4, 3)]
    for n in (1, 2, 4):
        ops += [cell(1, 5, k=n), cell(0x19, 6, 4, 5), cell(0x16, 4, 4, 6)]
    # 0 as result by default. 1 when the bit tests below all succeed.
    # Mask R by 11110001. Demand 00110001, checking G1,5,6 and both high bits.
    ops += [cell(0x15, 4, 4, 1), cell(0x20, 0, 4, 3),
            cell(0x22, 7, 2, 0), cell(1, 8, k=0xf1), cell(0x15, 8, 1, 8),
            cell(1, 9, k=0x31), cell(0x20, 1, 8, 9), cell(0x22, 0, 7, 1), cell(0)]
    return image(*ops, size=2)


def successor():
    # Return 1 iff the mathematical successor fits in one unsigned byte.
    return image(cell(4), cell(1, 1, k=1), cell(0x10, 2, 0, 1),
                 cell(1, 3, k=256), cell(0x21, 0, 2, 3),
                 cell(0x22, 4, 1, 0), cell(0, 4), size=1)


def assets():
    return {"answer": image(cell(1, k=42), cell(0)),
            "successor": successor(), "prefix": gate_prefix()}


def check_or_write(write):
    for name, buf in assets().items():
        path = ROOT / "examples" / (name + ".emp")
        if write:
            path.write_bytes(buf)
        if path.read_bytes() != buf:
            raise ValueError("binary artifact mismatch", path)
        print(name, len(buf))


if __name__ == "__main__":
    check_or_write(sys.argv[1:] == ["--write"])
