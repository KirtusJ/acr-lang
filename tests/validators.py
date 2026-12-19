"""Structural differences between the B1 and candidate engines."""
from pathlib import Path
from collections import Counter
import json
import struct
from control import blocks, cell, image, CAP
from native import Engine
from model import Result, NONE, SHAPES

ROOT = Path(__file__).resolve().parents[1]


def table():
    out = bytearray()
    for op in range(0x46):
        if op not in blocks.SHAPE:
            out.extend(b"\xff"*4)
            continue
        x, y, z, k = blocks.SHAPE[op]
        if any(q <= 0 or q & (q-1) for q in (x, y, z)):
            raise ValueError("non-power-of-two shape")
        out.extend(bytes([128 if k > 1 else 0, 256-x, 256-y, 256-z]))
    return bytes(out)


def fast_field(code, p):
    # Word comparisons only. Position and structure are distinct checks.
    op, *arg = code
    if op > (0x45 if p else 0x23):
        return 9, 0
    word = struct.unpack_from("<I", TABLE, op*4)[0]
    if word == NONE:
        return 9, 0
    bits = word & struct.unpack_from("<I", code, 0)[0]
    if bits:
        return 11, ((bits & -bits).bit_length()-1)//8
    k = int.from_bytes(code[4:], "little")
    if not (word & 128) and k or op == 0x33 and not 1 <= k <= CAP:
        return 11, 4
    return 0, 0


TABLE = table()


def field_checks():
    count = 0
    for p, shapes in enumerate([SHAPES, blocks.SHAPE]):
        for op in range(256):
            for index in range(1, 5):
                for v in (*range(256), 65536, CAP, CAP+1, NONE):
                    if v > 255 and index < 4:
                        continue
                    fields = [0,0,0,int(op == 0x33)]
                    fields[index-1] = v
                    code = cell(op, *fields)
                    if op not in shapes:
                        want = (9, 0)
                    elif v >= shapes[op][index-1] or op == 0x33 and index == 4 and v == 0:
                        want = (11, index)
                    else:
                        want = (0, 0)
                    if fast_field(code, p) != want:
                        raise ValueError(code.hex(), p, want)
                    count += 1
    return count


def bad_images():
    # Fable identified two gaps in a separate experimental B0 suite.
    yield "N zero", image(), Result(6, 8)
    for n in (6, 12, 1024):
        good = [cell(1)] * (n-1) + [cell(0)]
        for j in range(n):
            op = int(j != n-1)
            for byte in range(1, 8):
                # k is unrestricted for LI. Use COPY for those tests.
                x = bytearray(cell(2 if op else 0))
                x[byte] = 255
                changed = good.copy()
                changed[j] = bytes(x)
                yield "position", image(*changed), Result(11, 16+8*j+min(4, byte))
            changed = good.copy()
            changed[j] = cell(255,255,255,255,NONE)
            yield "unknown", image(*changed), Result(9, 16+8*j)
    for op in sorted(blocks.SHAPE):
        if not op:
            continue
        # Repeat a smallest legal body shape, including late validation
        # failures that dynamic execution would never encounter.
        k = 1 if op == 0x33 else 0
        valid = cell(op, k=k)
        for i in range(64):
            first = (int.from_bytes(valid, "little") ^ (1 << i)).to_bytes(8, "little")
            buf = image(first, cell(0))
            yield "one bit", buf, blocks.run(buf, b"", 0)
    # The active sequence reaches W exactly at END and crosses it one
    # ordinary cell later. A separate cap on the root misses this case.
    for d in (0, 1, 15):
        code = [cell(0x30)]*d + [cell(0x33, k=CAP-1), cell(0x32, 1),
                                  cell(1)] + [cell(0x32)]*d + [cell(0)]
        yield "first excess", image(*code), Result(15, 16+8*(d+2))


def run():
    fast, base = Engine(compact=True), Engine(True)
    if fast.blob.count(TABLE) != 1:
        raise ValueError("linked field predicates do not match contract")
    if base.blob != (ROOT/"evidence/b1/extended.bin").read_bytes():
        raise ValueError("B1 changed")
    counts = Counter()
    for name, buf, prediction in bad_images():
        expected = prediction.encode()
        for driver in [base, fast]:
            if driver.run(buf, b"", 0) != expected:
                raise ValueError(name, buf[:32].hex(), prediction)
        counts[name] += 1
    print(json.dumps(dict(fields=field_checks(), cross=counts)))


if __name__ == "__main__":
    run()
