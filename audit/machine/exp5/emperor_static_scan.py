"""exp5: whole-binary syntactic lemma for exp2/bin/c6.bin (experimental kernel).

The block lemmas track only the registers they name. This scan closes the
rest of the register convention of spec/abi.md syntactically:
  - every instruction is in the small set the lifter models (so no vector,
    string-direction, stack, system or privileged instruction exists)
  - no instruction writes rsp, r12, r13, r14 or r15 (or a part of them),
    except the single final `ret`
  - rbx, rsi, rdi, rbp are written, so their restore matters (lemma E)
  - there is exactly one indirect jump and exactly one `ret`
Decoding is a linear sweep over the two code ranges on either side of the
dispatch table; it must consume them exactly. A linear sweep can be fooled by
overlapping instructions reached through a computed jump; the one computed
jump is covered by exp4 property B (targets are handler entries).
usage: python emperor_static_scan.py     writes results/static_scan.json"""
import json, os, sys
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM

HERE = os.path.dirname(os.path.abspath(__file__))
E2 = os.path.join(HERE, "..", "exp2", "bin")
with open(os.path.join(E2, "c6.bin"), "rb") as f:
    code = f.read()
with open(os.path.join(E2, "c6.json")) as f:
    sym = json.load(f)["sym"]
md = Cs(CS_ARCH_X86, CS_MODE_64)
md.detail = True
ALLOWED = {"mov", "movzx", "lea", "add", "sub", "cmp", "and", "or", "xor", "test", "inc",
           "shl", "shr", "bsf", "mul", "div", "sete", "setb", "cmova", "cmovb", "rep stosq",
           "jmp", "ja", "jae", "jb", "jbe", "je", "jne", "ret", "nop"}
PROTECTED = {"rsp", "esp", "sp", "spl"} | {"r%d%s" % (n, s) for n in range(12, 16) for s in ("", "d", "w", "b")}
SAVED = {"rbx": 0, "rsi": 0, "rdi": 0, "rbp": 0}
FAM = {"ebx": "rbx", "bx": "rbx", "bl": "rbx", "bh": "rbx", "esi": "rsi", "si": "rsi", "sil": "rsi",
       "edi": "rdi", "di": "rdi", "dil": "rdi", "ebp": "rbp", "bp": "rbp", "bpl": "rbp"}
res = {"instructions": 0, "mnemonics": {}, "problems": [], "indirect_jumps": 0, "rets": 0}
for lo, hi in ((0, sym["jtab"]), (sym["store"], sym["code_end"])):
    pos = lo
    for i in md.disasm(code[lo:hi], lo):
        if i.address != pos:
            res["problems"].append("gap at %d" % pos)
        pos = i.address + i.size
        res["instructions"] += 1
        res["mnemonics"][i.mnemonic] = res["mnemonics"].get(i.mnemonic, 0) + 1
        if i.mnemonic not in ALLOWED:
            res["problems"].append("%x: instruction outside the modelled set: %s" % (i.address, i.mnemonic))
        _, written = i.regs_access()
        names = {i.reg_name(r) for r in written}
        if i.mnemonic == "ret":
            res["rets"] += 1
        elif names & PROTECTED:
            res["problems"].append("%x: writes %s" % (i.address, sorted(names & PROTECTED)))
        for n in names:
            n = FAM.get(n, n)
            if n in SAVED: SAVED[n] += 1
        if i.mnemonic == "jmp" and i.operands[0].type != X86_OP_IMM:
            res["indirect_jumps"] += 1
        if i.mnemonic[0] == "j" and i.operands[0].type == X86_OP_IMM:
            t = i.operands[0].imm
            if not (0 <= t < sym["jtab"] or sym["store"] <= t < sym["code_end"]):
                res["problems"].append("%x: direct jump outside the code" % i.address)
    if pos != hi:
        res["problems"].append("range %d..%d not consumed exactly (ended %d)" % (lo, hi, pos))
if res["indirect_jumps"] != 1: res["problems"].append("indirect jumps: %d" % res["indirect_jumps"])
if res["rets"] != 1: res["problems"].append("rets: %d" % res["rets"])
res["writes_to_saved"] = SAVED
res["ok"] = not res["problems"]
os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
with open(os.path.join(HERE, "results", "static_scan.json"), "w") as f:
    json.dump(res, f, indent=1, sort_keys=True)
print("instructions", res["instructions"], "distinct mnemonics", len(res["mnemonics"]),
      "indirect jumps", res["indirect_jumps"], "rets", res["rets"])
print("writes to saved registers", SAVED)
print("ok" if res["ok"] else res["problems"])
sys.exit(0 if res["ok"] else 1)
