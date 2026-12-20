"""Emit two Emperor profile 1 images. With no argument check every byte."""
from argparse import ArgumentParser
from pathlib import Path
from struct import pack

HERE = Path(__file__).resolve().parent


def cell(op, x=0, y=0, z=0, k=0):
    return pack("<4BI", op, x, y, z, k)


def image(size, output, cells):
    return pack("<4sBB5H", b"\xa7CR\x1a", 1, 1, 0, len(cells), size, output, 0) + b"".join(cells)


def update():
    # r0:r1 and r2:r3 hold best:second keys. r5 counts processed IDs.
    cells = []

    def emit(*args, **kwargs):
        cells.append(cell(*args, **kwargs))

    for i, r in enumerate([0, 1, 2, 3, 5]):
        emit(0x01, 4, k=8*i)
        emit(0x05, r, 4)
    emit(0x01, 11, k=32)
    emit(0x19, 5, 5, 11)
    emit(0x01, 4, k=40)
    emit(0x05, 6, 4)             # batch length
    emit(0x10, 7, 5, 6)
    emit(0x01, 8, k=1281)
    emit(0x21, 0, 7, 8)
    emit(0x23, 0)                # reject excess records
    emit(0x01, 12, k=0x7fffffff)
    emit(0x01, 13, k=0x80000000)
    emit(0x01, 14, k=0x7f800000)
    emit(0x33, 0, 6, k=26)      # REPEAT snapshots r6 before the first load
    emit(0x01, 7, k=8)
    emit(0x10, 4, 4, 7)
    emit(0x05, 6, 4)
    for b, token in [(1, 256), (2, 258)]:
        emit(0x01, 7, k=token)
        emit(0x20, b, 5, 7)
    for best in [0, 2]:
        if best == 0:
            emit(0x03, 7, 6)     # Span, low half
        else:
            emit(0x19, 7, 6, 11) # Duration, high half
        emit(0x15, 8, 7, 12)
        emit(0x21, 0, 8, 14)
        emit(0x23, 0)            # finite, even at masked IDs
        emit(0x20, 0, 7, 8)
        emit(0x11, 9, 13, 8)     # negative score, reversed magnitude
        emit(0x10, 10, 13, 8)    # positive score, increasing magnitude
        emit(0x22, 9, 10, 0)     # both zeros give 0x80000000
        emit(0x18, 9, 9, 11)
        emit(0x01, 10, k=1279)
        emit(0x11, 10, 10, 5)
        emit(0x16, 9, 9, 10)     # low half favors smaller token IDs
        emit(0x22, 9, 15, 1)     # BOS and PAD get key zero (r15 stays zero)
        emit(0x22, 9, 15, 2)
        emit(0x21, 0, best+1, 9)
        emit(0x22, best+1, 9, 0)
        emit(0x21, 0, best, 9)
        emit(0x22, best+1, best, 0)
        emit(0x22, best, 9, 0)
    emit(0x01, 7, k=1)
    emit(0x10, 5, 5, 7)
    emit(0x32, 1)
    emit(0x18, 6, 5, 11)
    for i, r in enumerate([0, 1, 2, 3, 6]):
        emit(0x01, 4, k=8*i)
        emit(0x45, r, 4)
    emit(0x00, 5)
    return image(256, 40, cells)


def finish():
    return image(40, 0, [
        cell(0x01, 4, k=32), cell(0x05, 5, 4),
        cell(0x03, 6, 6, k=1280), cell(0x20, 0, 5, 6), cell(0x23, 0),
        cell(0x05, 0, 7), cell(0x03, 0, 0),  # Span winner ID key
        cell(0x01, 4, k=16), cell(0x05, 2, 4), cell(0x03, 2, 2),
        cell(0x20, 0, 0, 2), cell(0x01, 3, k=1), cell(0x22, 3, 7, 0),
        cell(0x00, 3),
    ])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--emit", type=Path, help="write both images to a new directory")
    target = parser.parse_args().emit
    if target:
        target.mkdir()
    for name, data in [("rank.emp", update()), ("disagree.emp", finish())]:
        if target:
            (target / name).write_bytes(data)
        elif (HERE / name).read_bytes() != data:
            raise SystemExit(f"image mismatch in {name}")
        print(name, len(data), "bytes")
