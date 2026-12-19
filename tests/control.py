"""Pre-assembly predictions for profile 1. No calls to either engine in trials()."""
from pathlib import Path
import sys
import struct
from cases import cell, word, NONE, MAX
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import blocks

CAP = 1 << 20
ret = cell(0)
one = cell(1, 1, k=1)
cond = cell(0x30)
alt = cell(0x31)
end = cell(0x32)
done = cell(0x32, 1)
true = cell(0x20)


def repeat(count, reg=0):
    return cell(0x33, 0, reg, 0, count)


def image(*ops, size=0, output=0):
    return struct.pack("<4sBBHHHHH", b"\xa7CR\x1a", 1, 1, 0,
                       len(ops), size, output, 0) + b"".join(ops)


def trial(title, code, bound, spent, *, value=0, status=0, fail_at=None,
          data=b"", fuel=CAP, result=b"", out=0):
    loc = NONE if fail_at is None else 16 + fail_at*8
    if status:
        if result or value:
            raise ValueError(title)
    elif len(result) != out:
        raise ValueError(title)
    expected = struct.pack("<IIIIQI4x256s", status, loc, spent, len(result),
                           value, bound, result)
    return title, image(*code, size=len(data), output=out), data, fuel, expected


def bad(title, code, status, offset):
    return (title, image(*code), b"", 0, struct.pack("<II280x", status, offset))


def trials():
    yield trial("only return", [ret], 1, 1)
    yield trial("opener cost when false", [cond, end, ret], 3, 2)
    yield trial("empty then", [true, cond, alt, end, ret], 4, 4)
    yield trial("skipped require", [cond, cell(0x23), end, ret], 4, 2)
    yield trial("right", [cond, cell(0x23), alt, one, end, cell(0, 1)], 4, 4, value=1)
    yield trial("left", [true, cond, one, alt, cell(0x23, 1), one, end, cell(0, 1)],
                6, 5, value=1)
    yield trial("zero iterations", [repeat(4), cell(0x23), done, ret], 10, 2)
    yield trial("preflight", [repeat(4), cell(0x23), done, ret], 10, 0,
                fuel=0, status=32, fail_at=0)
    yield trial("empty repeat", [one, repeat(1, 1), done, ret], 4, 4)
    yield trial("count greater than bound", [cell(1, k=4), repeat(3), done, ret],
                6, 2, status=38, fail_at=1)
    yield trial("unsigned count", [*word(0, MAX), repeat(5), done, ret],
                9, 3, status=38, fail_at=2)
    count = [cell(1, k=3), one, repeat(3), cell(0x10, 2, 2, 1),
             cell(1), done, cell(0, 2)]
    yield trial("count snapshot", count, 13, 13, value=3)
    for i, pc in enumerate([0,1,2,3,4,5,3,4,5,3,4,5,6]):
        yield trial("budget", count, 13, i, status=32, fuel=i, fail_at=pc)
    yield trial("zero inner", [one, repeat(2, 1), repeat(3), done, done, ret], 13, 5)
    yield trial("depth 16", [cond]*16+[end]*16+[ret], 33, 2)
    yield trial("last accepted W", [repeat(CAP-2), done, ret], CAP, 2)
    yield trial("actual full W", [cell(1, k=CAP-3), repeat(CAP-3), done, ret],
                CAP, CAP, value=CAP-3)
    yield bad("root over W", [repeat(CAP-1), done, ret], 15, 32)
    yield bad("block over W", [repeat(CAP), done, ret], 15, 24)
    # 1 + 65536*(65535 + 1) = 2^32+1. A u32 accumulator would accept it.
    yield bad("wrap W", [repeat(65536), repeat(65534), done, done, ret], 15, 40)
    yield bad("depth 17", [cond]*17+[end]*17+[ret], 14, 144)
    yield bad("ELSE in loop", [repeat(1), alt, done, ret], 14, 24)
    yield bad("duplicate ELSE", [cond, alt, alt, end, ret], 14, 32)
    yield bad("mismatched END", [cond, done, ret], 14, 24)
    yield bad("naked END", [done, ret], 14, 16)
    yield bad("unclosed", [cond, ret], 14, 24)
    yield bad("invalid END kind", [cell(0x32, 2), ret], 11, 17)
    yield bad("invalid IF", [cell(0x30, 8), end, ret], 11, 17)
    yield bad("no cap", [repeat(0), done, ret], 11, 20)
    yield bad("oversize cap", [repeat(CAP+1), done, ret], 11, 20)
    yield bad("hidden invalid", [cond, cell(255), end, ret], 9, 24)
    yield bad("early return", [cond, ret, end, ret], 10, 24)
    yield bad("fields first", [cell(0x31, k=1), ret], 11, 20)
    yield bad("bad return register first", [cond, cell(0, 16)], 11, 25)
    yield bad("deep invalid fields", [cond]*16+[cell(0x30, 9), ret], 11, 145)
    yield bad("unknown at last", [cond, cell(0x46)], 9, 24)
    for op in range(0x40, 0x46):
        width = 1 if op % 2 == 0 else 8
        limit = 2048 if op < 0x44 else 256
        size = 0 if limit == 2048 else limit
        v = 0xbc if width == 1 else 0x0807060504030201
        for addr in (0, 1, limit-width, limit-width+1, MAX-3, MAX):
            code = [*word(1, v), *word(2, addr), cell(op, 1, 2)]
            if addr+width > limit:
                yield trial("overrun", code+[ret], 6, 5, status=36, fail_at=4, out=size)
            elif op < 0x42:
                yield trial("scratch zeroed", code+[cell(0, 1)], 6, 6)
            elif op < 0x44:
                yield trial("scratch roundtrip", code+[cell(op-2, 2, 2), cell(0, 2)], 7, 7, value=v)
            else:
                result = bytes(addr)+v.to_bytes(width, "little")+bytes(size-addr-width)
                yield trial("output", code+[ret], 6, 6, result=result, out=size)
    yield trial("bounds before narrowing", [cell(1, 1, k=256), cell(0x44, 1), ret],
                3, 2, status=36, fail_at=1)
    yield trial("narrowing", [cell(1, 1, k=256), cell(0x44, 1), ret],
                3, 2, status=33, fail_at=1, out=1)
    staged = [one, cell(0x44, 1)]
    yield trial("rollback on require", staged+[cell(0x23), ret], 4, 3,
                status=37, fail_at=2, out=1)
    yield trial("rollback on fuel", staged+[ret], 3, 2, status=32, fail_at=2, out=1, fuel=2)
    yield trial("later write wins", staged+[cell(0x44), ret], 4, 4, result=b"\0", out=1)
    yield trial("unwritten gap", [one, cell(0x44, 1, 1), ret], 3, 3, out=3, result=b"\0\1\0")
    yield trial("overlapping scratch", [*word(1, MAX), cell(0x43, 1), cell(1, 1, k=1),
                cell(0x42, 0, 1), cell(0x41), ret], 7, 7, value=MAX-0xff00)
    yield trial("small output", [cell(0x45), ret], 2, 1, out=7, status=36, fail_at=0)
    yield ("large output", image(ret, output=257), b"", 0, struct.pack("<II280x", 8, 12))


def check():
    for n, (name, buf, data, budget, expected) in enumerate(trials(), 1):
        tree = blocks.decode(buf)
        if isinstance(tree, blocks.Tree) and tree.encode() != buf:
            raise ValueError("roundtrip", n, name)
        result = blocks.run(buf, data, budget)
        if result.encode() != expected:
            raise ValueError(n, name, result, struct.unpack_from("<IIIIQI", expected))
    print("profile 1 model", n)


if __name__ == "__main__":
    check()
