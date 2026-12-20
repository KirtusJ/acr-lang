"""Classify the 21 single-bit mutants of exp1 that its suite did not detect.
Reads exp1 as frozen input. Emulation only. Writes results/triage.json.

Classes
  REAL        the mutant is wrong on a valid-contract call; a killing case is given
              and run against both the original and the mutant
  UNREACHED   the flipped byte is never executed/read in a complete build:
              checked by block and table-read coverage over the exp1 directed set,
              and argued from the validator (coverage is a sample, not a proof)
  REDUNDANT   executed, but only changes a clamp that the validator already
              guarantees is inactive (argument, plus observed operand range)
  EQUIVALENT  same architectural effect for every state that can reach it
              (argument stated per mutant; identical disassembly where noted)
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
E1 = os.path.join(HERE, "..", "exp1")
sys.path.insert(0, E1)
import gen, test_diff                      # noqa: E402
from harness import Kernel, CODE           # noqa: E402
from unicorn import UC_HOOK_BLOCK, UC_HOOK_MEM_READ, UC_HOOK_CODE  # noqa: E402
from unicorn.x86_const import UC_X86_REG_EBX, UC_X86_REG_ESI  # noqa: E402
from capstone import Cs, CS_ARCH_X86, CS_MODE_64  # noqa: E402

I = gen.image
# Killing cases, written from the spec, not from the mutants' output.
KILL = {
    # N = 0 in a 16-byte image: "Invalid N" must give (6, 8).
    "n_zero_len16": (bytes.fromhex("a743521a01000000") + bytes(8), b"", 9, None, None),
    # an unknown opcode in cell 0 of an 8-cell program: (9, 16).
    "bad_cell0_of_8": (I([(0xff, 0, 0, 0, 0)] + [(1, 1, 0, 0, 5)] * 6 + [(0, 1, 0, 0, 0)]),
                       b"", 9, None, None),
    # a field violation in each of cells 0..3 of a 12-cell program
    **{"bad_field_cell%d_of_12" % i:
       (I([(1, 1, 0, 0, 5)] * i + [(0x10, 1, 1, 16, 0)] + [(1, 1, 0, 0, 5)] * (10 - i)
          + [(0, 1, 0, 0, 0)]), b"", 99, None, None) for i in range(4)},
    # remainder with high bits, then fuel runs out: value must be zero.
    "mod_then_fuel": (I(gen.load(1, 2**64 - 1) + gen.load(2, 2**63 + 5) +
                        [(0x14, 3, 1, 2, 0), (0, 3, 0, 0, 0)]), b"", 5, None, None),
    "div_then_fuel": (I(gen.load(1, 2**64 - 1) + gen.load(2, 2**63 + 5) +
                        [(0x13, 3, 1, 2, 0), (0, 3, 0, 0, 0)]), b"", 5, None, None),
    "mul_then_fuel": (I(gen.load(1, 2**32 - 1) + gen.load(2, 2**32 - 1) +
                        [(0x12, 3, 1, 2, 0), (0, 3, 0, 0, 0)]), b"", 3, None, None),
}

# (build, byte, bit): (class, reason, killing case names)
VERDICT = {
 ("k0_trust_count", 290, 3): ("EQUIVALENT", "sub r11d,r9d became sub r11,r9; the next instruction is a 32-bit sub, which discards bits 32-63", []),
 ("k0_trust_count", 1276, 1): ("UNREACHED", "dispatch slot 0x0a, an undefined opcode the validator rejects", []),
 ("k0_trust_count", 495, 3): ("EQUIVALENT", "movzx ebx,word became movzx rbx,word; both zero-extend to 64 bits", []),
 ("k0_trust_count", 1311, 2): ("UNREACHED", "dispatch slot 0x1b, undefined opcode", []),
 ("k0_trust_count", 390, 4): ("EQUIVALENT", "shr rax,16 became sar; a preceding shr rax,8 always clears bit 63", []),
 ("k0_trust_count", 268, 1): ("EQUIVALENT", "REX.X set on an instruction without an index register; identical disassembly", []),
 ("k0_trust_count", 1318, 2): ("UNREACHED", "dispatch slot 0x1f, undefined opcode", []),
 ("k5_mask_sent_fv", 383, 4): ("EQUIVALENT", "cmp became sub into rdx; dl is overwritten by sete and the rest of rdx is dead until rewritten", []),
 ("k5_mask_sent_fv", 1314, 3): ("EQUIVALENT", "32-bit store of spent became 64-bit; spent < 2^32 so bytes 12-15 receive the zero they must hold", []),
 ("k5_mask_sent_fv", 205, 3): ("REAL", "ja became jg in the N range check: N = 0 is no longer rejected there", ["n_zero_len16"]),
 ("k5_mask_sent_fv", 299, 5): ("REAL", "fast validator loads cell i+4 instead of cell i: cells 0-3 of programs with 6 or more cells go unchecked", ["bad_cell0_of_8"] + ["bad_field_cell%d_of_12" % i for i in range(4)]),
 ("k5_mask_sent_fv", 528, 7): ("REDUNDANT", "constant of the executor's L clamp; validated L <= 256 so cmova never moves", []),
 ("k5_mask_sent_fv", 427, 3): ("EQUIVALENT", "add became or; operands are a multiple of 8 and a value 1-4", []),
 ("k5_mask_sent_fv", 1274, 1): ("UNREACHED", "status constant of the fail-closed path", []),
 ("k5_mask_sent_fv", 1284, 4): ("UNREACHED", "offset constant of the fail-closed path", []),
 ("k5_mask_sent_fv", 1288, 1): ("EQUIVALENT", "REX.X set without an index register; identical disassembly", []),
 ("k5_mask_sent_fv", 1406, 7): ("UNREACHED", "dispatch slot 0x1f, undefined opcode", []),
 ("k5_mask_sent_fv", 988, 1): ("EQUIVALENT", "REX.X set without an index register; identical disassembly", []),
 ("k5_mask_sent_fv", 1442, 7): ("UNREACHED", "dispatch slot 0x31, reachable only from an undefined opcode", []),
 ("k5_mask_sent_fv", 526, 2): ("REDUNDANT", "constant of the executor's L clamp, as above", []),
 ("k5_mask_sent_fv", 1258, 0): ("EQUIVALENT", "xor edx,edx became xor dl,dl on the fuel trap; in the sentinel build dispatch has just zero-extended a 4-bit field into rdx. NOT equivalent in countdown or limit-pointer builds, see the transplant below", []),
}


def load(name):
    with open(os.path.join(E1, "bin", name + ".bin"), "rb") as f:
        code = f.read()
    with open(os.path.join(E1, "bin", name + ".json")) as f:
        return code, json.load(f)["sym"]


def agrees(k, case):
    img, data, budget, li, ld = case
    g = k.call(img, data, budget, len_image=li, len_input=ld, limit=100000)
    return g["result"] == gen.expect(case).encode() and not g["problems"]


def coverage(name, cases):
    """Executed code bytes and dispatch-table bytes read, over cases."""
    code, sym = load(name)
    k = Kernel(name, code=code)
    execd, tread, lmax = set(), set(), [0]
    k.mu.hook_add(UC_HOOK_BLOCK, lambda mu, a, s, _: execd.update(range(a - CODE, a - CODE + s)))
    k.mu.hook_add(UC_HOOK_MEM_READ, lambda mu, acc, a, s, v, _: tread.update(range(a - CODE, a - CODE + s)),
                  begin=CODE + sym["jtab"], end=CODE + sym["jtab_end"] - 1)
    for c in cases:
        assert agrees(k, c)
    return execd, tread


def main():
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    directed = test_diff.directed()
    out, tally = [], {}
    cov = {}
    ok = True
    for (name, off, bit), (cls, why, kills) in VERDICT.items():
        code, sym = load(name)
        mut = bytearray(code); mut[off] ^= 1 << bit
        mk, ok_k = Kernel(name, code=bytes(mut)), Kernel(name, code=code)
        ev = {}
        if cls == "REAL":
            ev["original_passes"] = all(agrees(ok_k, KILL[n]) for n in kills)
            ev["mutant_fails"] = {n: not agrees(mk, KILL[n]) for n in kills}
            ok &= ev["original_passes"] and any(ev["mutant_fails"].values())
        else:
            # none of the new killing cases may distinguish a non-REAL mutant
            ev["survives_new_cases"] = all(agrees(mk, c) for c in KILL.values())
            ok &= ev["survives_new_cases"]
        if cls == "UNREACHED":
            if name not in cov:
                cov[name] = coverage(name, directed)
            execd, tread = cov[name]
            ev["byte_executed_or_read"] = off in execd or off in tread
            ok &= not ev["byte_executed_or_read"]
        if "identical disassembly" in why:
            a = [(i.mnemonic, i.op_str) for i in md.disasm(code[:sym["code_end"]], 0)]
            b = [(i.mnemonic, i.op_str) for i in md.disasm(bytes(mut[:sym["code_end"]]), 0)]
            ev["identical_disassembly"] = a == b
            ok &= a == b
        tally[cls] = tally.get(cls, 0) + 1
        out.append({"build": name, "byte": off, "bit": bit, "class": cls, "reason": why,
                    "evidence": ev})
        print("%-16s %5d.%d %-10s %s %s" % (name, off, bit, cls, ev, why[:60]))
    # Transplant: the xor edx,edx -> xor dl,dl flip, applied to the fuel-trap
    # path of the builds where rdx can hold a remainder or a high product.
    trans = {}
    for name in ("k0_trust_count", "k6_mask_limit_fv"):
        code, sym = load(name)
        at = code.index(b"\x31\xd2", sym["tfuel"])
        assert at < sym["tfuel"] + 32
        mut = bytearray(code); mut[at] ^= 1
        mk = Kernel(name, code=bytes(mut))
        trans[name] = {
            "killed_by_exp1_directed": not all(agrees(mk, c) for c in directed),
            "killed_by": [n for n in ("mod_then_fuel", "div_then_fuel", "mul_then_fuel")
                          if not agrees(mk, KILL[n])]}
        print("transplant", name, trans[name])
    # every complete exp1 build must still pass the new cases
    newpass = {}
    for name in ["k0_trust_count", "k1_mask_limit", "k2_mask_sentinel", "k3_trust_sentinel",
                 "k4_trust_count_fv", "k5_mask_sent_fv", "k6_mask_limit_fv"]:
        k = Kernel(name)
        newpass[name] = all(agrees(k, c) for c in KILL.values())
        ok &= newpass[name]
    print("tally", tally, "exp1 builds pass new cases:", all(newpass.values()))
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "triage.json"), "w") as f:
        json.dump({"mutants": out, "tally": tally, "transplant": trans,
                   "exp1_builds_pass_new_cases": newpass}, f, indent=1, sort_keys=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
