"""E1. Where the frozen engine spends x86 instructions on the shipped programs.

Writes audit/data/counts.json. Deterministic. Every counted call is first
compared with tools/blocks.py over all 288 result bytes and the private area.
"""
from collections import Counter
import json
import sys

from engine import Engine, fields, ROOT, CAP
import workloads

OUT = ROOT / "audit" / "data" / "counts.json"


def row(name, img, data, c, r):
    f = fields(r)
    n = int.from_bytes(img[8:10], "little")
    ex = c.phase.get("execute", 0)
    return dict(name=name, profile=img[5], cells=n, status=f["status"], steps=f["steps"],
                bound=f["bound"], insn=c.insn, rep=c.rep, entry=c.phase.get("entry", 0),
                validate=c.phase.get("validate", 0), execute=ex, exit=c.phase.get("exit", 0),
                chain=c.chain, cond=c.cond, taken=c.taken, wbytes=c.wbytes, stack=c.stack)


def main():
    e = Engine()
    rows = []
    per_op = Counter()
    per_op_insn = Counter()
    for name, img, data in workloads.short():
        r, c = e.call(img, data, CAP)
        rows.append(row(name, img, data, c, r))
        for op, (n, ins) in c.cells.items():
            per_op[op] += n
            per_op_insn[op] += ins
    # One cell of every executable opcode in isolation, for the dispatch table.
    table = {}
    for op in [1, 2, 3, 4, 5, *range(0x10, 0x1a), 0x20, 0x21, 0x22, 0x23, 0x30, 0x31,
               0x32, 0x33, *range(0x40, 0x46)]:
        cells = {
            0x13: [workloads.cell(1, 2, k=1), workloads.cell(0x13, 1, 1, 2)],
            0x14: [workloads.cell(1, 2, k=1), workloads.cell(0x14, 1, 1, 2)],
            0x23: [workloads.cell(0x20, 0), workloads.cell(0x23, 0)],
            0x30: [workloads.cell(0x20, 0), workloads.cell(0x30, 0), workloads.cell(0x32)],
            0x31: [workloads.cell(0x20, 0), workloads.cell(0x30, 0), workloads.cell(0x31), workloads.cell(0x32)],
            0x32: [workloads.cell(0x20, 0), workloads.cell(0x30, 0), workloads.cell(0x32)],
            0x33: [workloads.cell(1, 1, k=1), workloads.cell(0x33, 0, 1, 0, 1), workloads.cell(0x32, 1)],
        }.get(op, [workloads.cell(op)])
        prof = 1
        img = workloads.image(cells + [workloads.cell(0)], prof, size=8, output=8)
        r, c = e.call(img, bytes(8), CAP)
        if fields(r)["status"]:
            raise RuntimeError(f"probe {op:02x} trapped")
        n, ins = c.cells[op]
        # Chain length is static: the comparisons before this opcode's branch.
        table[f"{op:02x}"] = dict(insn=ins // n)
    doc = dict(engine=dict(bytes=len(e.text), sha256=__import__("hashlib").sha256(e.text).hexdigest()),
               rows=rows, probe=table,
               mix={f"{op:02x}": [per_op[op], per_op_insn[op]] for op in sorted(per_op)})
    OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii", newline="\n")
    print(f"{'workload':24s}{'cells':>6s}{'steps':>7s}{'insn':>9s}{'rep':>6s}{'valid%':>7s}"
          f"{'exec%':>6s}{'chain%':>7s}{'i/step':>7s}{'v/cell':>7s}")
    for r in rows:
        t = r["insn"]
        print(f"{r['name']:24s}{r['cells']:6d}{r['steps']:7d}{t:9d}{r['rep']:6d}"
              f"{100*r['validate']/t:7.1f}{100*r['execute']/t:6.1f}{100*r['chain']/t:7.1f}"
              f"{r['execute']/max(r['steps'],1):7.1f}{r['validate']/r['cells']:7.1f}"
              + ("" if r["status"] == 0 else f"  status {r['status']}"))
    print("probe insn per cell:", " ".join(f"{k}:{v['insn']}" for k, v in table.items()))


if __name__ == "__main__":
    sys.exit(main())
