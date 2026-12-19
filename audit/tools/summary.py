"""Print the figures quoted in audit/README.md from the recorded result files."""
import json
import sys

sys.dont_write_bytecode = True
from engine import ROOT

D = ROOT / "audit" / "data"


def load(name):
    return json.loads((D / name).read_bytes())


def span(xs):
    xs = list(xs)
    return f"{min(xs):.1f} to {max(xs):.1f}"


def main():
    c = load("counts.json")["rows"]
    loops = [r for r in c if r["steps"] >= 300]
    short = [r for r in c if r["steps"] <= 100]
    print("E1 rows", len(c), "loops", len(loops), "short", len(short))
    print(" chain % of all insn, steps >= 300:", span(100 * r["chain"] / r["insn"] for r in loops))
    print(" execute insn per step, steps >= 300:", span(r["execute"] / r["steps"] for r in loops))
    print(" validate % of insn, steps <= 100:", span(100 * r["validate"] / r["insn"] for r in short))
    print(" validate insn per cell:", span(r["validate"] / r["cells"] for r in c))
    print(" REP iterations per call:", sorted({r["rep"] for r in c}), "bytes written", sorted({r["wbytes"] for r in c})[:3], "...")
    print(" taken share of conditional branches, loops:", span(100 * r["taken"] / r["cond"] for r in loops))
    p = load("counts.json")["probe"]
    print(" insn per cell by opcode:", min(v["insn"] for v in p.values()), "to", max(v["insn"] for v in p.values()))
    mix = load("counts.json")["mix"]
    total = sum(v[0] for v in mix.values())
    top = sorted(mix.items(), key=lambda kv: -kv[1][0])[:8]
    print(" dynamic mix, top opcodes:", [(k, round(100 * v[0] / total, 1)) for k, v in top])
    p1 = sum(v[0] for k, v in mix.items() if int(k, 16) >= 0x30)
    print(f" profile-1 opcodes are {100*p1/total:.1f}% of fetched cells")

    r = load("reference.json")
    rows = r["rows"]

    def per(key, rr):
        return (rr[key]["insn"] - rr[key]["zero_budget"]) / max(rr["steps"], 1)
    big = [x for x in rows if x["steps"] >= 300]
    for key in ("asm", "rust_O3", "rust_Os", "rust_O3_window", "rust_O3_masked"):
        print(f" {key:15s} insn/step (steps >= 300) {span(per(key, x) for x in big)}"
              f"  zero-budget insn per cell {span(x[key]['zero_budget'] / x['cells'] for x in rows if x['cells'] >= 20)}"
              f"  stack {min(x[key]['stack'] for x in rows)}  rep {span(x[key]['rep'] for x in rows)}")
    print(" static", r["static"], r["text_bytes"])

    rb = load("readback.json")
    for n in ("bad_magic", "early_reject", "return", "p0_64", "shift", "rook", "gcd64", "sort16"):
        a = rb["alignment"][n]
        print(f" {n:13s} {a['ns_aligned32'][1]:7.0f} -> {a['ns_offset16'][1]:7.0f} ns  x{a['ratio']:.2f}"
              f"  paired {a['paired_to_16']:.2f} / {a['paired_to_0']:.2f}")
    print(" clears", rb["clears_on_bad_magic"])
    f = rb["fit"]
    print(" fit a v x", round(f["a"], 1), round(f["v"], 4), round(f["x"], 4),
          "max |error| %", round(100 * max(abs(v["error"]) for v in f["rows"].values()), 1),
          "ns/insn", span(v["ns_per_insn"] for k, v in f["rows"].items() if v["insn"] > 1000))
    d = rb["dispatch"]
    err = [abs(v["tree"] - v["tree_measured_time"]) for v in d.values() if v["tree_measured_time"]]
    print(" tree predicted vs measured: max abs difference", round(max(err), 3), "mean", round(sum(err) / len(err), 3))
    print(" frequency order", rb["frequency_order"][:10])

    s = load("scale.json")
    for g in ("crc", "tally"):
        for k, t in s[g].items():
            print(f" {g} {k}: bytes {t['bytes']} calls {t['calls']} steps {t['steps']} insn {t['insn']}"
                  f" insn/byte {t['insn']/t['bytes']:.1f} steps/byte {t['steps']/t['bytes']:.2f}"
                  f" validate% {100*t['validate']/t['insn']:.2f} fixed+validate insn/call {(t['entry']+t['exit']+t['validate'])/t['calls']:.0f}")
    print(" native", {k: round(v["insn"] / v["bytes"], 2) for k, v in s["native"].items()}, "what-if cases", s["what_if_cases"])
    a = load("adverse.json")
    v = a["validation"]
    print(" validation insn:", [(x["name"], x["validate"]) for x in v])
    print(" per step:", a["per_step"])
    print(" full budget:", a["full_budget"])
    o = load("oracle.json")["rows"]
    print(" oracle us/step", span(x["us_per_step"] for x in o if x["steps"] > 500),
          "decode us/cell", span(x["decode_us"] / x["cells"] for x in o))
    cl = load("callers.json")
    print(" image totals", cl["image_total"])


if __name__ == "__main__":
    main()
