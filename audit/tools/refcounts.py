"""E2. reference/lib.rs against the frozen assembly engine, same requests, same counting.

Writes audit/data/reference.json. Execution cost per step is the difference
between a full-budget call and a zero-budget call (validation and fixed work).
The two engines have different interfaces: the assembly engine works in a
caller mailbox, the Rust candidate takes slices and returns 288 bytes by value.
"""
import json
import sys

from engine import Engine, fields, ROOT, CAP
from reference import Reference
import workloads

OUT = ROOT / "audit" / "data" / "reference.json"


def main():
    asm = Engine()
    refs = {"3": Reference("3"), "s": Reference("s"),
            "3_window": Reference("3", "window"), "3_masked": Reference("3", "masked")}
    rows = []
    for name, img, data in workloads.short():
        r, c = asm.call(img, data, CAP)
        _, c0 = asm.call(img, data, 0)
        steps = fields(r)["steps"]
        row = dict(name=name, steps=steps, cells=int.from_bytes(img[8:10], "little"),
                   asm=dict(insn=c.insn, rep=c.rep, zero_budget=c0.insn, stack=c.stack,
                            cond=c.cond, taken=c.taken))
        for opt, ref in refs.items():
            got, k = ref.call(img, data, CAP)
            if got != r:
                raise RuntimeError("engines differ")
            _, k0 = ref.call(img, data, 0)
            row["rust_O" + opt] = dict(insn=k["insn"], rep=k["rep"], zero_budget=k0["insn"],
                                       stack=k["stack"], indirect=k["indirect"],
                                       cond=k["cond"], taken=k["taken"])
        rows.append(row)
    doc = dict(text_bytes={"asm": len(asm.text), **{"rust_O" + o: len(r.text) for o, r in refs.items()}},
               rustc="x86_64-unknown-none, panic=abort, codegen-units=1, fat LTO with the audit entry",
               rows=rows)
    OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii", newline="\n")
    print(doc["text_bytes"])
    print(f"{'workload':24s}{'steps':>7s}{'asm insn':>10s}{'O3 insn':>10s}{'Os insn':>10s}"
          f"{'asm/step':>9s}{'O3/step':>8s}{'Os/step':>8s}{'asm v0':>8s}{'O3 v0':>7s}{'O3 stack':>9s}")
    for r in rows:
        a, b, c = r["asm"], r["rust_O3"], r["rust_Os"]
        s = max(r["steps"], 1)
        print(f"{r['name']:24s}{r['steps']:7d}{a['insn']:10d}{b['insn']:10d}{c['insn']:10d}"
              f"{(a['insn']-a['zero_budget'])/s:9.1f}{(b['insn']-b['zero_budget'])/s:8.1f}"
              f"{(c['insn']-c['zero_budget'])/s:8.1f}{a['zero_budget']:8d}{b['zero_budget']:7d}{b['stack']:9d}")
    print("experimental copies of the reference (not proposals for exact text):")
    for r in rows:
        s = max(r["steps"], 1)
        cols = [r[k] for k in ("asm", "rust_O3", "rust_O3_window", "rust_O3_masked")]
        print(f"{r['name']:24s}" + "".join(f"{(c['insn']-c['zero_budget'])/s:8.1f}" for c in cols)
              + " |" + "".join(f"{c['zero_budget']:8d}" for c in cols))


if __name__ == "__main__":
    sys.exit(main())
