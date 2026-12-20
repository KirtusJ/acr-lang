"""Independent bit-vector checks over the four project-owned x86-64 examples.

Run after native/x64/build.cmd. Requires Capstone 5 and z3-solver.
Only the assembler and checker run. Every candidate function stays data.
"""
from pathlib import Path
import subprocess
import tempfile

import capstone as cs
from capstone.x86 import X86_OP_IMM, X86_OP_REG
import z3 as z

ROOT = Path(__file__).resolve().parents[1]
EMX = ROOT / "out/emx.exe"
EX = ROOT / "native/x64/examples"
A, B, C, OLD = z.BitVecs("first second third prior_output", 64)


def expect(ok, reason):
    if not ok:
        raise ValueError(reason)


SNAP = z.BitVec("snapshot", 64)


def obligations(code, shared=False):
    """Model only the decoded instructions in the examples. Fail on every other form."""
    cpu = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    cpu.detail = True
    ins = list(cpu.disasm(code, 0))
    expect(sum(op.size for op in ins) == len(code), "incomplete decode")
    regs = {"rcx": A, "rdx": B, "r8": C}
    exits = [("mov", "eax, 0x21"), ("ret", ""), ("mov", "eax, 0x25"), ("ret", "")]
    targets = {ins[-4].address: 33, ins[-2].address: 37}
    if shared:
        expect((ins[0].mnemonic, ins[0].op_str) == ("mov", "r11, qword ptr [r9]"), "load")
        regs["r11"] = SNAP
        ins = ins[1:]
        exits = [("xchg", "r11, rax"), ("lock cmpxchg", "qword ptr [r9], r11"),
                 ("jne", hex(ins[-6].address)), ("xor", "eax, eax"), ("ret", ""),
                 ("mov", "eax, 0x27"), ("ret", "")] + exits
    else:
        exits = [("mov", "qword ptr [r9], rax"), ("xor", "eax, eax"), ("ret", "")] + exits
    tail = [(op.mnemonic, op.op_str) for op in ins[-len(exits):]]
    expect(tail == exits, ("exits", tail))
    live = z.BoolVal(True)
    flags = None
    for op in ins[:-len(exits)]:
        name = op.mnemonic
        if name in ("ja", "jb", "jae"):
            expect(flags is not None and len(op.operands) == 1, "branch flags")
            dest = op.operands[0]
            expect(dest.type == X86_OP_IMM, "jump kind")
            carry, zero = flags
            test = {"jb": carry, "jae": z.Not(carry), "ja": z.And(z.Not(carry), z.Not(zero))}[name]
            yield z.And(live, test), targets[dest.imm], OLD
            live, flags = z.And(live, z.Not(test)), None
            continue
        dst, src = op.operands
        expect(dst.type == X86_OP_REG and dst.size == 8, "destination")
        d = op.reg_name(dst.reg)
        expect(d in {"rcx", "rdx", "r8", "rax", "r10", "r11"}, d)
        if name == "movabs":
            expect(src.type == X86_OP_IMM and src.size == 8, "literal")
            regs[d] = z.BitVecVal(src.imm, 64)
            flags = None
            continue
        expect(src.type == X86_OP_REG and src.size == 8, "source")
        r = regs[op.reg_name(src.reg)]
        if name == "mov":
            regs[d] = r
            flags = None
        elif name in ("cmp", "sub"):
            flags = z.ULT(regs[d], r), regs[d] == r
            if name == "sub":
                regs[d] = regs[d] - r
        elif name == "add":
            total = regs[d] + r
            flags = z.ULT(total, regs[d]), total == 0
            regs[d] = total
        elif name == "and":
            regs[d] = regs[d] & r
            flags = None
        elif name in ("cmova", "cmovb"):
            carry, zero = flags
            test = carry if name == "cmovb" else z.And(z.Not(carry), z.Not(zero))
            regs[d] = z.If(test, r, regs[d])
            flags = None
        else:
            raise ValueError((name, op.op_str))
    if shared:
        # OLD can be any word at the decision, including a value that
        # changed after the load. CAS itself is assumed indivisible.
        regs["rax"], regs["r11"] = regs["r11"], regs["rax"]
        zero = regs["rax"] == OLD
        yield z.And(live, zero), 0, regs["r11"]
        yield z.And(live, z.Not(zero)), 39, OLD
    else:
        yield live, 0, regs["rax"]


def mismatch(name, code):
    """Independent unsigned specification. 66 bits hold three full u64s."""
    a, b, c = (z.ZeroExt(2, r) for r in (A, B, C))
    if name == "credit":
        status = z.If(z.UGT(a, c), 37, 0)
        result = z.Extract(63, 0, z.If(z.UGT(a+b, c), c, a+b))
    elif name == "claim":
        new = z.ZeroExt(2, SNAP) + a
        status = z.If(z.UGE(new, 1 << 64), 33,
                      z.If(z.UGT(new, b), 37, z.If(SNAP != OLD, 39, 0)))
        result = z.Extract(63, 0, new)
    elif name == "reserve":
        status, result = z.IntVal(0), A & (A-1)
    else:
        expect(name == "sum", name)
        status = z.If(z.UGE(a+b+c, 1 << 64), 33, 0)
        result = z.Extract(63, 0, a+b+c)
    output = z.If(status == 0, result, OLD)
    paths = list(obligations(code, name == "claim"))
    solver = z.Solver()
    solver.set(timeout=30000)
    bad = [z.Not(z.Or([path for path, _, _ in paths]))]
    for path, ret, word in paths:
        bad.append(z.And(path, z.Or(status != ret, output != word)))
    solver.add(z.Or(bad))
    answer = solver.check()
    if answer == z.unknown:
        raise RuntimeError(solver.reason_unknown())
    return None if answer == z.unsat else solver.model()


def main():
    with tempfile.TemporaryDirectory() as folder:
        for name in ("credit", "reserve", "sum", "claim"):
            path = Path(folder) / (name + ".bin")
            mode = ["--shared"] if name == "claim" else []
            subprocess.run([EMX, *mode, "--raw", EX / (name + ".emx"), path], check=True)
            raw = path.read_bytes()
            found = mismatch(name, raw)
            expect(found is None, (name, found))
            print(name, "no counterexample in the decoded model")
            if name == "claim":
                # Replace strict > by >=. The cap itself must still be accepted.
                key = bytes.fromhex("48 39 d0 77 18")
                expect(raw.count(key) == 1, "claim branch changed")
                wrong = raw.replace(key, bytes.fromhex("48 39 d0 73 18"))
                control = Path(folder) / "bad_cap.bin"
                control.write_bytes(wrong)
                subprocess.run([EMX, "--shared", "check", control], check=True)
                expect(mismatch(name, wrong) is not None, "incorrect cap escaped")
                print("claim control admitted, counterexample found")
            if name == "credit":
                # Same registers and layout, opposite selection. This file must
                # pass structural admission but violate the mathematical contract.
                key = bytes.fromhex("48 0f 47 c2")
                expect(raw.count(key) == 1, "credit selection changed")
                wrong = raw.replace(key, bytes.fromhex("48 0f 42 c2"))
                control = Path(folder) / "control.bin"
                control.write_bytes(wrong)
                subprocess.run([EMX, "check", control], check=True)
                expect(mismatch(name, wrong) is not None, "wrong selection escaped")
                print("credit control admitted, counterexample found")


if __name__ == "__main__":
    main()
