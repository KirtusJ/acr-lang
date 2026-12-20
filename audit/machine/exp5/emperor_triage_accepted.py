"""exp5: triage of mutants that the exp5 lemmas accepted.

For each accepted mutant in results/mutate3_*.json: show the changed
instruction, then run exp4's properties (setup S, out-of-fuel F, function A on
all defined opcodes, confinement B on all 256 opcode bytes) on the same
mutated bytes. A mutant accepted by both sets is listed as `accepted by all`
and must be explained by hand. exp4 is imported read-only.
usage: python emperor_triage_accepted.py     writes results/triage_accepted.json"""
import glob, json, os, sys
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "exp4"))
import symcheck2 as X4                    # noqa: E402

code, sym = X4.ORIG, X4.SYM
md = Cs(CS_ARCH_X86, CS_MODE_64)


def starts():
    out = []
    for lo, hi in ((0, sym["jtab"]), (sym["store"], sym["code_end"])):
        out += [i.address for i in md.disasm(code[lo:hi], lo)]
    return out


def dis(c, a, n):
    return "; ".join("%s %s" % (i.mnemonic, i.op_str) for k, i in enumerate(md.disasm(c[a:a + 40], a)) if k < n)


def exp4_verdict(mut):
    seen = set()

    def note(fn, *args):
        paths, out, ok = X4.verdict(fn, *args)
        if "REFUTED" in out: seen.add("refuted")
        elif not ok: seen.add("tool_failure")
    note(X4.prop_s, mut)
    note(X4.prop_f, mut, 0x10)
    for op in sorted(X4.LIMITS):
        note(X4.prop_a, mut, op)
        if "refuted" in seen: break
    if not seen:
        for op in range(256):
            note(X4.prop_b, mut, op)
            if seen: break
    return "refuted" if "refuted" in seen else ("tool_failure_only" if seen else "accepted")


def main():
    st = starts()
    rows, tally = [], {}
    for path in sorted(glob.glob(os.path.join(HERE, "results", "mutate3_*.json"))):
        with open(path) as f:
            acc = json.load(f)["accepted"]
        for m in acc:
            off = m["byte"]
            a = max(s for s in st if s <= off)
            mut = bytearray(code); mut[off] ^= 1 << m["bit"]; mut = bytes(mut)
            o, n = dis(code, a, 2), dis(mut, a, 2)
            v = exp4_verdict(mut)
            same = dis(code, a, 6) == dis(mut, a, 6)
            kind = v if v != "accepted" else ("accepted by all, identical disassembly" if same
                                              else "accepted by all")
            tally[kind] = tally.get(kind, 0) + 1
            rows.append({"byte": off, "bit": m["bit"], "symbol": m["symbol"], "delta": m["delta"],
                         "original": o, "mutant": n, "exp4": v, "class": kind})
            print("%-9s+%-3d bit %d  %s\n     orig: %s\n     mut : %s" % (
                m["symbol"], m["delta"], m["bit"], kind, o, n))
    print("tally", tally, "total", len(rows))
    with open(os.path.join(HERE, "results", "triage_accepted.json"), "w") as f:
        json.dump({"rows": rows, "tally": tally, "total": len(rows)}, f, indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
