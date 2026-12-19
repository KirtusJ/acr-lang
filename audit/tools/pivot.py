"""Print the complete recorded variant table (evidence/variants/summary.csv).

Every workload and build is shown, favourable or not. Nothing is measured.
"""
import csv
import sys

sys.dont_write_bytecode = True
from engine import ROOT

BUILDS = ["same", "offset", "defer", "memory", "tree", "combined", "split", "bounded", "tail", "short"]


def main():
    rows = list(csv.DictReader(open(ROOT / "evidence/variants/summary.csv")))
    table = {(r["workload"], r["variant"]): r for r in rows}
    work = list(dict.fromkeys(r["workload"] for r in rows))
    print("median recorded time divided by the frozen engine")
    print(" " * 13 + "".join(f"{b:>9s}" for b in BUILDS))
    for w in work:
        print(f"{w:13s}" + "".join(f"{float(table[w, b]['median']):9.3f}" for b in BUILDS))
    print("range of placement medians: tree, combined, bounded")
    for w in work:
        cells = [f"{table[w, b]['placement_low']}-{table[w, b]['placement_high']}" for b in ("tree", "combined", "bounded")]
        print(f"{w:13s}" + "".join(f"{c:>18s}" for c in cells))


if __name__ == "__main__":
    main()
