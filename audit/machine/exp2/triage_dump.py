"""Show each undetected exp1 single-bit mutant: original and mutated bytes
disassembled around the flipped byte. Read-only on exp1."""
import json, os
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

HERE = os.path.dirname(os.path.abspath(__file__))
E1 = os.path.join(HERE, "..", "exp1")
md = Cs(CS_ARCH_X86, CS_MODE_64)


def insn_at(code, off, end):
    """Linear sweep from 0; return (start, text) of the instruction covering off."""
    for i in md.disasm(code[:end], 0):
        if i.address <= off < i.address + i.size:
            return i.address, i.size
    return None, None


def show(code, start, n, end):
    return "; ".join("%x:%s %s" % (i.address, i.mnemonic, i.op_str)
                     for k, i in enumerate(md.disasm(code[start:min(end, start + 40)], start)) if k < n)


with open(os.path.join(E1, "results", "fault_b.json")) as f:
    res = json.load(f)["kernel_bit_flips"]
for name, r in res.items():
    with open(os.path.join(E1, "bin", name + ".bin"), "rb") as f:
        code = f.read()
    with open(os.path.join(E1, "bin", name + ".json")) as f:
        sym = json.load(f)["sym"]
    end = sym["code_end"]
    print("==", name)
    for s in r["survivors"]:
        off, bit = s["byte"], s["bit"]
        mut = bytearray(code); mut[off] ^= 1 << bit
        if off >= end:
            print(off, bit, s["after_symbol"], s["delta"], "DATA %02x -> %02x" % (code[off], mut[off]))
            continue
        st, sz = insn_at(code, off, end)
        print(off, bit, s["after_symbol"], "+%d" % s["delta"])
        print("    orig:", show(code, st, 2, end))
        print("    mut :", show(bytes(mut), st, 3, end))
