"""Deterministic instruction counts under Unicorn. Not hardware time.
Each `rep stosq` iteration counts as one instruction in this emulator.
Writes results/bench.json."""
import json, os, sys
import build, gen
from harness import Kernel

HERE = os.path.dirname(os.path.abspath(__file__))


def mix(n):
    """Non-trapping blend, one of each common shape per 10 cells."""
    cyc = [(0x10, 3, 1, 2, 0), (0x17, 4, 3, 1, 0), (0x20, 0, 3, 4, 0),
           (0x22, 5, 1, 0, 0), (0x15, 6, 3, 2, 0), (0x19, 7, 3, 1, 0),
           (2, 8, 7, 0, 0), (0x21, 1, 1, 2, 0), (4, 9, 0, 0, 0), (1, 10, 0, 0, 9)]
    cells = [(1, 1, 0, 0, 3), (1, 2, 0, 0, 5)]
    while len(cells) < n - 1:
        cells.append(cyc[(len(cells) - 2) % len(cyc)])
    return gen.image(cells[:n - 1] + [(0, 3, 0, 0, 0)], 8), bytes(8)


def uniform(cell):
    def f(n):
        pre = [(1, 1, 0, 0, 3), (1, 2, 0, 0, 5)]
        return gen.image((pre + [cell] * n)[:n - 1] + [(0, 3, 0, 0, 0)], 8), bytes(8)
    return f


WORK = {"mix": mix, "all_li": uniform((1, 4, 0, 0, 7)),
        "all_add": uniform((0x10, 3, 1, 2, 0)), "all_div": uniform((0x13, 3, 1, 2, 0)),
        "all_sel_false": uniform((0x22, 3, 1, 0, 0))}


def measure(k, img, data, budget):
    r = k.call(img, data, budget, count=True)
    assert not r["problems"], r["problems"]
    assert r["result"] == gen.expect((img, data, budget, None, None)).encode()
    return r["insns"], r["jccs"]


def main():
    names = sys.argv[1:] or [c for c in build.CONFIGS if c.startswith("k")]
    out = {}
    hdr = f"{'kernel':20s} {'work':14s} {'valid/cell':>10s} {'exec/cell':>9s} {'total/cell':>10s} {'jcc/cell':>8s} {'fixed':>6s}"
    print(hdr)
    for name in names:
        k = Kernel(name)
        out[name] = {}
        for w, f in WORK.items():
            a, b = 64, 1024
            ia, da = f(a); ib, db = f(b)
            # budget 0: full validation, then an immediate fuel trap
            va, _ = measure(k, ia, da, 0); vb, _ = measure(k, ib, db, 0)
            ta, ja = measure(k, ia, da, 1048576); tb, jb = measure(k, ib, db, 1048576)
            vc = (vb - va) / (b - a)
            tc = (tb - ta) / (b - a)
            jc = (jb - ja) / (b - a)
            fixed = ta - tc * a
            out[name][w] = {"validate_per_cell": vc, "execute_per_cell": tc - vc,
                            "total_per_cell": tc, "cond_branches_per_cell": jc,
                            "fixed": fixed, "total_1024": tb, "total_64": ta}
            print(f"{name:20s} {w:14s} {vc:10.2f} {tc - vc:9.2f} {tc:10.2f} {jc:8.2f} {fixed:6.0f}")
        # short programs: where fixed cost dominates
        ex = bytes.fromhex("a743521a010000000200000000000000010000002a0000000000000000000000")
        out[name]["two_cell_total"] = measure(k, ex, b"", 1048576)[0]
        print(f"{name:20s} two-cell example total {out[name]['two_cell_total']}")
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "bench.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
