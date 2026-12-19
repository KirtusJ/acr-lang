"""E5. Adverse requests for the frozen engine. Counts only.

  a. Validation of 1,024-cell images by cell kind. Validation is never charged
     to the step budget, so this is the largest uncharged work per call.
  b. Instructions per charged step for a loop of each opcode, and the two
     full-budget extremes obtained by exact linear extrapolation.
Writes audit/data/adverse.json.
"""
import json
import sys

sys.dont_write_bytecode = True
from engine import Engine, fields, ROOT, CAP
from workloads import cell, image

sys.path[:0] = [str(ROOT / "tests")]
import costs  # noqa: E402  the recorded "mixed" benchmark image, used as data

OUT = ROOT / "audit" / "data" / "adverse.json"
RET = cell(0)
IF, ELSE, END, DONE = cell(0x30), cell(0x31), cell(0x32), cell(0x32, 1)


def rep1(k=1):
    return cell(0x33, 0, 0, 0, k)


def validation_images():
    yield "benchmark mixed p1_1024 (recorded)", costs.lengthy(1024, 1)[0], 8
    yield "benchmark mixed p0_1024 (recorded)", costs.lengthy(1024, 0)[0], 8
    yield "constants, profile 0", image([cell(1)] * 1023 + [RET], 0), 0
    yield "constants, profile 1", image([cell(1)] * 1023 + [RET], 1), 0
    yield "output word stores", image([cell(0x45)] * 1023 + [RET], 1, output=8), 0
    yield "IF END pairs", image([IF, END] * 511 + [cell(1), RET], 1), 0
    yield "IF ELSE END triples", image([IF, ELSE, END] * 341 + [RET], 1), 0
    yield "REPEAT END pairs", image([rep1(), DONE] * 511 + [cell(1), RET], 1), 0
    deep = [IF] * 16 + [ELSE, END] + [END] * 15
    yield "IF nested 16 with ELSE", image(deep * 30 + [cell(1)] * 33 + [RET], 1), 0
    deep = [rep1()] * 16 + [DONE] * 16
    yield "REPEAT nested 16", image(deep * 31 + [cell(1)] * 31 + [RET], 1), 0
    yield "bad last field after 1,023 cells", image([cell(1)] * 1023 + [cell(0, 16)], 1), 0
    yield "bad last field after IF ELSE END", image([IF, ELSE, END] * 341 + [cell(0, 16)], 1), 0


def loop(op, m, count, setup=()):
    """count iterations of m copies of one opcode. r1 = 1, r2 = count."""
    if op == 1:
        body = cell(1, 3, k=7)
    elif op in (2, 3):
        body = cell(op, 3, 4, k=1 if op == 3 else 0)
    elif op in (4, 5) or op >= 0x40:
        body = cell(op, 3, 5)                                     # index r5 = 0
    elif op in (0x12, 0x13, 0x14, 0x15, 0x16, 0x17):
        body = cell(op, 3, 4, 1)                                  # r4 with r1 = 1
    elif op in (0x10, 0x11, 0x18, 0x19):
        body = cell(op, 3, 4, 5)                                  # r4 with r5 = 0
    elif op in (0x20, 0x21):
        body = cell(op, 1, 4, 5)
    elif op == 0x22:
        body = cell(0x22, 3, 4, 0)                                # b0 is true
    elif op == 0x23:
        body = cell(0x23, 0)
    else:
        raise ValueError(op)
    code = [cell(1, 1, k=1), cell(1, 2, k=count), cell(0x20, 0, 5, 5), *setup,
            cell(0x33, 0, 2, 0, max(count, 1)), *([body] * m), DONE, RET]
    return image(code, 1, size=8, output=8)


def main():
    e = Engine()
    doc = dict(validation=[], per_step={}, full_budget={})
    for name, img, n in validation_images():
        r, c = e.call(img, bytes(n), 0)
        f = fields(r)
        cells = int.from_bytes(img[8:10], "little")
        doc["validation"].append(dict(name=name, cells=cells, status=f["status"], steps=f["steps"],
                                      insn=c.insn, validate=c.phase.get("validate", 0), rep=c.rep,
                                      cond=c.cond, taken=c.taken))
    ops = [1, 2, 3, 4, 5, *range(0x10, 0x1a), 0x20, 0x21, 0x22, 0x23, *range(0x40, 0x46)]
    for op in ops:
        r, c = e.call(loop(op, 20, 50), bytes(8), CAP)
        if fields(r)["status"]:
            raise RuntimeError(f"loop of {op:02x} trapped")
        n, ins = c.cells[op]
        doc["per_step"][f"{op:02x}"] = ins / n
    # Control cells: IF with a true and a false condition, ELSE, both END kinds.
    r, c = e.call(image([cell(1, 2, k=50), cell(0x20, 0), rep1(50)[:2] + bytes([2, 0]) + (50).to_bytes(4, "little"),
                         IF, cell(1, 3), ELSE, cell(1, 3), END, cell(0x30, 1), END, DONE, RET], 1), b"", CAP)
    if fields(r)["status"]:
        raise RuntimeError("control loop trapped")
    for op in (0x30, 0x31, 0x32, 0x33):
        n, ins = c.cells[op]
        doc["per_step"][f"{op:02x}"] = ins / n
    # Full budget, exact by linearity in the iteration count (checked below).
    for label, op, m in (("dearest: output word stores", 0x45, 1015), ("cheapest: constants", 1, 1015),
                         ("64-bit divisions", 0x13, 1015)):
        runs = []
        for count in (2, 3, 4):
            setup = [cell(1, 4, k=0xffffffff), cell(3, 4, 4, k=0xffffffff)] if op == 0x13 else []
            r, c = e.call(loop(op, m, count, setup), bytes(8), CAP)
            f = fields(r)
            if f["status"]:
                raise RuntimeError("full-budget loop trapped")
            runs.append((f["steps"], c.insn))
        d_steps, d_insn = runs[1][0] - runs[0][0], runs[1][1] - runs[0][1]
        if (runs[2][0] - runs[1][0], runs[2][1] - runs[1][1]) != (d_steps, d_insn):
            raise RuntimeError("not linear")
        count = (CAP - (runs[0][0] - 2 * d_steps)) // d_steps      # largest count with steps <= 2^20
        steps = runs[0][0] + (count - 2) * d_steps
        insn = runs[0][1] + (count - 2) * d_insn
        doc["full_budget"][label] = dict(iterations=count, steps=steps, insn=insn, insn_per_step=insn / steps)
    OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii", newline="\n")
    base = doc["validation"][0]["validate"]
    print(f"{'validation at budget 0':40s}{'cells':>6s}{'status':>7s}{'validate insn':>14s}{'per cell':>9s}{'vs mixed':>9s}")
    for v in doc["validation"]:
        print(f"{v['name']:40s}{v['cells']:6d}{v['status']:7d}{v['validate']:14d}{v['validate']/v['cells']:9.1f}"
              f"{v['validate']/base:9.2f}")
    print("insn per charged step:", " ".join(f"{k}:{v:.0f}" for k, v in doc["per_step"].items()))
    for k, v in doc["full_budget"].items():
        print(f"{k:32s} steps {v['steps']:8d} insn {v['insn']:10d} per step {v['insn_per_step']:.1f}")


if __name__ == "__main__":
    main()
