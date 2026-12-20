"""Disassemble the mutants that property A still accepted (results/mutate_*.json)."""
import glob, json, os
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "..", "exp2", "bin", "c6.bin"), "rb") as f:
    code = f.read()
with open(os.path.join(HERE, "..", "exp2", "bin", "c6.json")) as f:
    sym = json.load(f)["sym"]
md = Cs(CS_ARCH_X86, CS_MODE_64)
starts = [i.address for i in md.disasm(code[sym["store"]:sym["code_end"]], sym["store"])]


def dis(c, a, n):
    return "; ".join("%s %s" % (i.mnemonic, i.op_str) for k, i in enumerate(md.disasm(c[a:a + 32], a)) if k < n)


for path in sorted(glob.glob(os.path.join(HERE, "results", "mutate_*.json"))):
    with open(path) as f:
        for m in json.load(f)["accepted"]:
            off = m["byte"]
            st = max(s for s in starts if s <= off)
            mut = bytearray(code); mut[off] ^= 1 << m["bit"]
            print("%s+%d bit %d" % (m["symbol"], m["delta"], m["bit"]))
            print("   orig:", dis(code, st, 2))
            print("   mut :", dis(bytes(mut), st, 3))
