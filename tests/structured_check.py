"""Differential campaign for both profiles, including operator and structural mutations."""
import argparse
from collections import Counter
import hashlib
import json
import random
import struct
import cases
from control import cell, image, repeat, alt, end, done, trials, CAP, blocks
from native import Engine


def programs(rng, n):
    # r0..3 are initially small repeat counts. In some bodies they are overwritten.
    easy = n % 3 == 0
    size = rng.choice([8, 16, 32, 256])
    data = rng.randbytes(size)
    dest = rng.choice([11, 32, 256] if easy else [0, 1, 7, 8, 15, 256])
    head = [cell(1, i, k=i) for i in range(4)] + [cell(0x20), cell(0x21, 1, 1, 0)]
    ops = ([1, 2, 0x20, 0x21, 0x22, 0x15, 0x16, 0x17] if easy else
           [op for op in blocks.SHAPE if 0 < op < 0x30])
    seq = []

    def body(level):
        for _ in range(rng.randrange(1 if not level else 0, 8 if not level else 5)):
            choice = rng.randrange(8)
            if level < 5 and choice == 0:
                seq.append(cell(0x30, rng.randrange(2)))
                body(level+1)
                if rng.randrange(2):
                    seq.append(alt)
                    body(level+1)
                seq.append(end)
            elif level < 5 and choice == 1:
                seq.append(repeat(3 if easy else rng.randint(1, 4), rng.randrange(4)))
                body(level+1)
                seq.append(done)
            elif choice < 4:
                op = rng.randrange(0x40, 0x46)
                idx = rng.randrange(4) if easy else rng.randrange(16)
                x = rng.randrange(4, 16) if op < 0x42 else rng.randrange(4)
                seq.append(cell(op, x, idx))
            else:
                op = rng.choice(ops)
                fields = [rng.randrange(q) for q in blocks.SHAPE[op]]
                if easy and op not in (0x20, 0x21):
                    fields[0] = rng.randrange(4, 16)
                seq.append(cell(op, *fields))

    body(0)
    # A deterministic cut is allowed to create malformed cases.
    code = (head + seq)[:1023] + [cell(0, rng.randrange(16))]
    raw = image(*code, size=size, output=dest)
    yield raw, data, CAP
    yield raw, data, rng.randrange(0, min(65, len(code)))
    changed = bytearray(raw)
    j = rng.randrange(0 if n % 4 == 0 else 16, len(raw))
    changed[j] ^= 1 << rng.randrange(8)
    yield bytes(changed), data, CAP
    j = rng.randrange(2, len(code)-1)
    code[j] = rng.choice([end, done, alt, repeat(CAP), cell(0x30), cell(0x23),
                          cell(0x31, k=1), cell(0), cell(0x32, 2), cell(0xff)])
    yield image(*code, size=size, output=dest), data, rng.choice([0, CAP, CAP+1])


def campaign(engine, count, seed):
    rng = random.Random(seed)
    digest = hashlib.sha256()
    stats = Counter()
    maximum = 0

    def check(image, data, budget, key, prediction=None):
        nonlocal maximum
        result = blocks.run(image, data, budget)
        want = result.encode()
        got = engine.run(image, data, budget, fill=sum(stats.values()) & 255)
        if got != want or (prediction is not None and prediction != want):
            raise ValueError(key, image.hex(), data.hex(), budget, got.hex(), want.hex())
        if result.bound and (result.spent > result.bound or result.spent > budget):
            raise ValueError("broken bound", key)
        maximum = max(maximum, result.spent)
        stats[result.status] += 1
        digest.update(struct.pack("<III", len(image), len(data), budget)+image+data+got)
        return result

    prior = 0
    for name, buf, data, fuel, predicted in cases.cases():
        # Profile byte 1 changed meaning. The old engine still rejects it.
        if buf[5:6] == b"\x01":
            continue
        check(buf, data, fuel, name, predicted)
        prior += 1
    directed = 0
    for name, buf, data, fuel, predicted in trials():
        check(buf, data, fuel, name, predicted)
        directed += 1
    for i in range(count):
        for j, args in enumerate(programs(rng, i)):
            result = check(*args, (seed, i, j))
            if j == 0 and i % 3 == 0 and result.status:
                raise ValueError("safe subset failed", seed, i, result)
    if sum(stats.values()) != prior+directed+count*4:
        raise ValueError("coverage count")
    return dict(seed=seed, families=count, legacy=prior, directed=directed, maximum=maximum,
                statuses=dict(sorted(stats.items())), cases=sum(stats.values()),
                engine=hashlib.sha256(engine.blob).hexdigest(), transcript=digest.hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=171)
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()
    if not 0 < args.count <= 2000000:
        raise ValueError("campaign size")
    print(json.dumps(campaign(Engine(True, compact=args.compact), args.count, args.seed)))
