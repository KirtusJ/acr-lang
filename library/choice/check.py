"""Independent interval oracle, complete result records and optional offline replay."""
import argparse
from bisect import bisect_right
import itertools as it
import json
from pathlib import Path
import random
import struct
import sys

import choice
import emit

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"tests"), str(ROOT/"tools")]
import blocks
from native import Engine
from model import Result, NONE


def need(test, *args):
    if not test:
        raise RuntimeError(*args)


def cases():
    def row(prefix, rank, weights, fuel=220):
        packet = struct.pack("<32Q", prefix, rank, *weights)
        upper = list(it.accumulate(weights, initial=prefix))[1:]
        first_bad = bisect_right(upper, choice.U64)
        if first_bad < 30:
            want = Result(33, 80, 9+7*first_bad, bound=220)
        elif fuel == 219:
            want = Result(32, 144, 219, bound=220)
        else:
            want = Result(0, NONE, 220, bisect_right(upper, rank), struct.pack("<Q", upper[-1]), 220)
        return packet, fuel, want.encode()

    yield bytes(255), 0, Result(12, 10).encode()
    yield bytes(257), 220, Result(12, 10).encode()
    for i in range(30):
        weights = [0]*30
        weights[i] = 1
        yield row(choice.U64, 0, weights)
        yield row(0, 0, weights, 219)
        yield row(choice.U64-1, choice.U64-1, weights)
    for r in (0, choice.U64):
        yield row(0, r, [0]*30)
    rng = random.Random(2601)
    for i in range(320):
        start = rng.randrange(2**60)
        weights = [rng.randrange(2**59) if rng.randrange(3) else 0 for _ in range(30)]
        pivot = start+sum(weights[:i%31])
        for rank in (pivot-1, pivot, pivot+1):
            yield row(start, rank, weights)


def integrated(s):
    trials = 0
    for n in range(1, 7):
        for ws in it.product(range(3), repeat=n):
            hits = [0]*n
            for j in range(sum(ws)):
                k = s.select(ws, sum(ws), j)
                need(k == bisect_right(list(it.accumulate(ws)), j), ws, j, k)
                hits[k] += 1
                trials += 1
            need(tuple(hits) == ws, ws)
    for n in (29, 30, 31, 59, 60, 61, 451, choice.LIMIT):
        for i in {0, n//2, n-1}:
            ws = (0,)*i + (choice.U64,) + (0,)*(n-i-1)
            for j in (0, choice.U64-1):
                need(s.select(ws, choice.U64, j) == i, n, i, j)
                trials += 1
    bad = [
        ((), 1, 0), ((1,)*65537, 1, 0), ((1,), 1, 1), ((0,), 0, 0),
        ((1,), 1, -1), ((1,), 2, 0), ((1,)*31, 30, 0), ((1,)*31, 32, 0),
        ((True,), 1, 0), ((1,), 1, False), ((1, -1), 1, 0),
        ((choice.U64,) + (0,)*29 + (1,), choice.U64, 0),
    ]
    for args in bad:
        try:
            s.select(*args)
        except (ValueError, ArithmeticError):
            continue
        raise RuntimeError("accepted invalid distribution")
    need(s.select((1,), 1, 0) == 0, "stale state after error")
    previous = s.entry
    s.entry = lambda base: None
    try:
        s.select((1,), 1, 0)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("accepted stale result")
    finally:
        s.entry = previous
    return dict(stale_rejected=True, valid_tickets=trials, rejected_tables=len(bad), page_calls=s.calls)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rust", action="store_true", help="also build independent Windows evaluator")
    ap.add_argument("--work", type=Path, help="also boot PCP-OS")
    args = ap.parse_args()
    image = emit.IMAGE.read_bytes()
    need(image == emit.program(), "image differs from emitter")
    need(emit.COST == choice.FUEL, "wrong adapter fuel")
    engine = Engine(compact=True)
    checks = {"profile": lambda a,b,c: blocks.run(a,b,c).encode(), "native": engine.run}
    if args.rust:
        import reference
        checks["rust"] = reference.Independent(reference.build(False)).run
    rows = []
    for n, (packet, fuel, want) in enumerate(cases()):
        for label, run in checks.items():
            need(run(image, packet, fuel) == want, label, n)
        rows.append((str(n), image, packet, fuel, want))
    lib = ROOT/"out"/("emperor.dll" if sys.platform == "win32" else "emperor.so")
    report = dict(sha256=choice.SHA, bytes=len(image), steps=emit.COST, cases=len(rows),
                  evaluators=list(checks), **integrated(choice.Selector(lib)))
    if args.work:
        import guest
        # Reuse the standard suite with a bounded representative set.
        extra = rows[:93]+rows[93::32]
        total = guest.fixtures(True, extra)
        elf = guest.link("rank", "pcpos/compact.s", guest.OUT/"compact.bin")
        info = guest.boot(args.work.resolve(), elf, label="AL3 GCD8 SORTBITS PAIRS")
        report["guest"] = dict(new_cases=len(extra), total=total, elf=guest.digest(elf),
                               **{k: info[k] for k in ("kernel","serial_sha256","application_exit","emulator_exit")})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
