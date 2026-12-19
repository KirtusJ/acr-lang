"""Application oracles, peer-supplied adverse controls and replayable sweeps."""
from collections import Counter
import argparse
from itertools import combinations, permutations, product
import json
import math
import random
import struct
from app_images import binaries, check
from control import cell, repeat, done, trial, blocks, CAP
from native import Engine

B = binaries()
W = dict(gcd64=680, sort16=2385, ordered=161, pair4=128)


def ordered(data):
    def unpad(s):
        return tuple(s.rstrip(b"\x00"))
    full = data[0]
    r, p = unpad(data[1:7]), unpad(data[7:])
    policy = set(range(1, 7))
    valid = (full in (0, 1) and {1, 5, 6} <= set(r) <= policy
             and tuple(sorted(set(r))) == r and (not full or set(r) == policy))
    return int(valid and p == r[:len(p)])


def pair4(data):
    slots = list(zip(data[:8:2], data[1:8:2]))
    request = tuple(data[8:])
    if 0 in request or any((a == 0) != (r == 0) for a, r in slots):
        return -37
    if 255 in request:
        return 2
    if request in slots:
        return 1
    if any(all(v in (x, 255) for v, x in zip(s, request)) for s in slots):
        return 2
    return 0


def expected(name, data):
    if name == "sort16":
        return 0, bytes(sorted(data))
    if name == "gcd64":
        return math.gcd(*struct.unpack("<QQ", data)), b""
    if name == "ordered":
        return ordered(data), b""
    if name == "pair4":
        return pair4(data), b""
    raise ValueError(name)


def steps(name, data):
    if name == "gcd64":
        a, b = struct.unpack("<QQ", data)
        n = 0
        while b:
            a, b = b, a % b
            n += 1
        return 8 + 96*3 + n*4
    if name == "sort16":
        inversions = sum(a > b for i, a in enumerate(data) for b in data[i+1:])
        return 975 + 3*inversions
    return None


def pack(full, required, passed):
    if len(required) > 6 or len(passed) > 6:
        raise ValueError("slot count")
    return bytes([full]) + bytes(required).ljust(6, b"\0") + bytes(passed).ljust(6, b"\0")


def peer_trials():
    # Relative tail and exposure W predicted by Neon before execution.
    code = [cell(1, k=65), cell(1, 1), cell(0x44, 0, 1), cell(1, 2, k=1),
            cell(1, k=300), cell(1, 1, k=256), repeat(3, 2), cell(0x44, 0, 1),
            done, cell(0)]
    yield trial("Neon combined", code, 14, 8, status=36, fail_at=7, out=256)
    yield trial("Neon fuel precedence", code, 14, 7, status=32, fail_at=7, out=256, fuel=7)
    yield trial("generator regression", [cell(1, 1, k=3), cell(0x45, 0, 1), cell(0)],
                3, 2, status=36, fail_at=1, out=8)


def fixtures():
    for a, b in [(0, 0), (3, 0), (0, 5), (12, 8), (672, 792),
                 (7540113804746346429, 12200160415121876738),
                 (2**64-1, 2**63), (2**64-1, 2**64-1)]:
        yield "gcd64", struct.pack("<QQ", a, b), None
    for data in [bytes(16), bytes(range(16)), bytes(reversed(range(16))), bytes([0, 255])*8]:
        yield "sort16", data, None
    # Fable's ten predictions plus three local challenges.
    for slots, q, answer in [
        ([1,10,2,11], [2,10], 0), ([1,10,2,10], [2,10], 1),
        ([1,10,2,11], [1,10], 1), ([], [2,10], 0),
        ([2,255], [2,10], 2), ([255,11,1,255], [2,10], 0),
        ([2,255,2,10], [2,10], 1), ([2,10], [255,10], 2),
        ([], [0,10], -37), ([255,255], [2,10], 2),
        ([2,10,0,1], [2,10], -37), ([0,1], [1,255], -37), ([], [255,255], 2)
    ]:
        yield "pair4", bytes(slots).ljust(8, b"\0")+bytes(q), answer
    for f, r, p, a in [
        (0, [1,5,6], [], 1), (0, [1,5,6], [1,5], 1), (0, [1,5,6], [5,1], 0),
        (0, [1,5,6], [1,1,5], 0), (0, [1,5,6], [1,0,5], 0),
        (1, [1,5,6], [1], 0), (1, range(1,7), range(1,7), 1),
        (2, range(1,7), [], 0), (0, [1,0,5,6], [], 0),
        (0, [1,5,6,255], [], 0), (0, [1,6,5], [1], 0),
        (0, [1,3,5,6], [1,5], 0), (0, [1,3,5,6], [1,3], 1)
    ]:
        yield "ordered", pack(f, r, p), a


def guest_cases():
    yield from peer_trials()
    for name, data, predicted in fixtures():
        buf = B[name]
        want, out = expected(name, data)
        if predicted is not None and want != predicted:
            raise ValueError(name, data.hex(), predicted, want)
        # The model supplies the full diagnostic when only the application value
        # was predicted. Cross-check independent W, output and available step facts.
        result = blocks.run(buf, data)
        if (result.bound != W[name] or result.status != max(0, -want)
                or result.value != max(0, want) or result.output != out
                or steps(name, data) not in (None, result.spent)):
            raise ValueError(name, data.hex(), result, want, out.hex(), steps(name, data))
        yield name, buf, data, CAP, result.encode()


def records():
    gates = list(range(1, 7))
    # Exhaust permutations of all subsets and exact prefixes.
    for i in range(7):
        for r in permutations(gates, i):
            for j in range(i+1):
                for full in (0, 1):
                    yield pack(full, r, r[:j])
    # Every byte value in every slot at all locally admitted pairs.
    for k in range(4):
        for sub in combinations([2, 3, 4], k):
            r = [1, *sub, 5, 6]
            for f in range(1+int(k == 3)):
                for i in range(len(r)+1):
                    s = pack(f, r, r[:i])
                    for j in range(13):
                        for x in range(256):
                            if x != s[j]:
                                yield s[:j] + bytes([x]) + s[j+1:]


def sweep(engine, name, inputs):
    counts = Counter()
    buf = B[name]
    for data in inputs:
        want, out = expected(name, data)
        raw = engine.run(buf, data)
        status, pos, used, size, value, bound = struct.unpack_from("<IIIIQI", raw)
        if (status != max(0, -want) or value != max(0, want) or size != len(out)
            or raw[28:] != bytes(4)+out.ljust(256, b"\0")
            or bound != W[name] or not 0 < used <= bound
            or steps(name, data) not in (None, used)
            or (not status and pos != 0xffffffff)):
            raise ValueError(name, data.hex(), want, raw.hex())
        counts[want] += 1
    return dict(sorted(counts.items()))


def combinations_by_length():
    for n in range(3, 7):
        for r in combinations(range(1, 7), n):
            if 1 in r and 5 in r and 6 in r:
                yield r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", action="store_true")
    ap.add_argument("--records", action="store_true")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    check()
    run = Engine(True)
    if args.pairs:
        # Includes every permutation of every grant roster in this alphabet.
        tuples = product((0,1,2,3,255), repeat=10)
        result = sweep(run, "pair4", map(bytes, tuples))
        valid = 16 * 17**4
        definite = 9 * (17**4 - 16**4)
        miss = 9 * 13**4
        if result != {-37: 5**10-valid, 0: miss, 1: definite, 2: valid-definite-miss}:
            raise ValueError("pair census", result)
        print(json.dumps(result))
        return
    if args.records:
        result = sweep(run, "ordered", records())
        # Independent finite set of all locally acceptable declarations.
        valid = {pack(f, r, r[:i]) for r in combinations_by_length()
                 for i in range(len(r)+1) for f in range(1+int(len(r) == 6))}
        if len(valid) != 51:
            raise ValueError("cardinality")
        positive = len(valid) + sum(sum(x != y for x, y in zip(a, b)) == 1
                                    for a in valid for b in valid)
        total = 2*sum((i+1)*math.perm(6, i) for i in range(7)) + len(valid)*13*255
        if result != {0:total-positive, 1:positive}:
            raise ValueError("ordered census", result)
        print(json.dumps(result))
        return
    n = 0
    for name, buf, data, budget, predicted in guest_cases():
        if run.run(buf, data, budget) != predicted:
            raise ValueError(name, data.hex())
        n += 1
    print("additional guest cases", n)
    rng = random.Random(args.seed)
    for name in ("gcd64", "sort16", "pair4", "ordered"):
        size = int.from_bytes(B[name][10:12], "little")
        print(name, sweep(run, name, (rng.randbytes(size) for _ in range(2048))))


if __name__ == "__main__":
    main()
