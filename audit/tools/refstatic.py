"""Static facts about the compiled reference candidate and the two experiments.

Counts call sites that reach a panic routine, indirect jumps and text bytes.
Nothing is executed. Appends to audit/data/reference.json under "static".
"""
import json
import sys

sys.dont_write_bytecode = True
import capstone

from engine import ROOT
from reference import Reference

OUT = ROOT / "audit" / "data" / "reference.json"


def main():
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    static = {}
    for opt, variant in (("3", "frozen"), ("s", "frozen"), ("3", "window"), ("3", "masked")):
        r = Reference(opt, variant)
        panics = {v for n, (v, _) in r.sym.items() if "panic" in n}
        sites = sum(1 for i in md.disasm(r.text, r.text_lo)
                    if i.mnemonic in ("call", "jmp") and i.op_str.startswith("0x")
                    and int(i.op_str, 16) in panics)
        funcs = sorted(n for n, (v, s) in r.sym.items() if s and r.text_lo <= v < r.text_lo + len(r.text))
        static[f"O{opt}_{variant}"] = dict(text_bytes=len(r.text), panic_call_sites=sites,
                                           indirect_jumps=len(r.indirect),
                                           decode_is_a_function=any("decode" in n for n in funcs))
    doc = json.loads(OUT.read_bytes())
    doc["static"] = static
    OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii", newline="\n")
    for k, v in static.items():
        print(k, v)


if __name__ == "__main__":
    main()
