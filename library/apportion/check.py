"""Differential and multi-query mass conservation tests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
import struct
import sys

import emit
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"tests"),str(ROOT/"tools")]
import blocks
from native import Engine
from model import Result, NONE

MAX = 2**64-1


def oracle(budget, rows):
    # Independent arbitrary-precision recurrence, with explicit checked-domain boundaries.
    acc = 0
    for i,(n,d,lo,hi) in enumerate(rows):
        def fail(code, cell):
            return Result(code,16+cell*8,cell+1+i*23,bound=123)
        if not n:
            return fail(37,14)
        if hi > n:
            return fail(33,15)
        if lo > hi:
            return fail(33,16)
        if n+d > MAX:
            return fail(33,17)
        if n*budget > MAX:
            return fail(33,18)
        b = budget*n//(n+d)
        budget -= b
        acc += b*hi//n-b*lo//n
    if budget:
        return Result(37,248,122,bound=123)
    return Result(0,NONE,123,acc,bound=123)


def check():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rust",action="store_true")
    args = ap.parse_args()
    img = emit.IMAGE.read_bytes()
    if img != emit.program():
        raise RuntimeError("image differs")
    runs = {"native":Engine(compact=True).run, "profile":lambda a,b,c: blocks.run(a,b,c).encode()}
    if args.rust:
        import reference
        runs["rust"] = reference.Independent(reference.build(False)).run
    cases = 0

    def trial(budget, rows, fuel=123):
        nonlocal cases
        packet = struct.pack("<21Q",budget,*(x for row in rows for x in row))
        expected = oracle(budget,rows) if fuel == 123 else Result(32,256,122,bound=123)
        for tag, run in runs.items():
            if run(img,packet,fuel) != expected.encode():
                raise RuntimeError(tag,cases,packet.hex(),expected)
        cases += 1
        return expected.value

    zero = (1,0,0,0)
    trial(MAX, [zero]*5,122)
    trial(MAX, [(1,0,0,1)]*5)
    trial(0, [(MAX,0,0,MAX)]*5)
    trial(1, [(1,1,0,1)]*5)
    for pos in range(5):
        for bad in [(0,0,0,0),(1,0,1,0),(1,0,0,2),(MAX,1,0,0),(2,0,0,1)]:
            trial(2**63, [(1,1,0,0)]*pos+[bad]+[zero]*(4-pos))
    values = [trial(17,[(5,5,l,h)]*4+[(5,0,l,h)]) for l,h in [(0,1),(1,3),(3,5)]]
    if values != [1,7,9]:
        raise RuntimeError(values)
    rng = random.Random(34251)
    for _ in range(500):
        total = rng.randrange(2**32)
        length = rng.randrange(1,22)
        rows = []
        for j in range(5):
            n = rng.choice([1,2,5,100,2**32-1])
            d = rng.randrange(2**32) if j<4 else 0
            cuts = [0]+sorted(rng.randrange(n+1) for i in range(length-1))+[n]
            rows.append([(n,d,a,b) for a,b in zip(cuts,cuts[1:])])
        if sum(trial(total,query) for query in zip(*rows)) != total:
            raise RuntimeError("partition lost mass")
    print(json.dumps(dict(sha256=sha256(img).hexdigest(),bytes=len(img),successful_steps=123,
                          evaluators=list(runs),cases=cases,random_partitions=500),indent=2))


if __name__ == "__main__":
    check()
