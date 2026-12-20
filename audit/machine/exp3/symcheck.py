"""exp3: SMT check of the executor BYTES of exp2/bin/c6.bin, one dispatch step.

Reads the frozen exp2 binary. Does not execute it. A small x86 lifter (only
the instructions the executor uses) runs each path from `next` symbolically
with z3 until the step ends at `next`, `trapc`, `xspent` or `fault0`.

Property A (function), per defined opcode, fields in their validated ranges:
    every path ends as the spec says: same trap code, or the same new
    register/predicate bytes and nothing else in memory changed.
Property B (confinement), per opcode byte 0..255, ARBITRARY x, y, z, k:
    every read is inside the mailbox (or constant code), every write is inside
    result bytes 32..175, and control ends at one of the four exits.
Property C (no hardware fault): every `div` has a nonzero divisor and rdx = 0.

Assumed, not proved here: the lifter and z3 are right; the step starts with
r9/r10/r8/r11/rdi as executor setup leaves them, pc < limit, and the two input
limits hold LIM1 = L, LIM8 = max(L - 7, 0) for some L <= 256. Setup, validator,
exits and the entry/return convention are NOT covered.
usage: python symcheck.py        writes results/symcheck.json"""
import json, os, sys, time
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_REG, X86_OP_IMM, X86_OP_MEM
import z3

HERE = os.path.dirname(os.path.abspath(__file__))
E2 = os.path.join(HERE, "..", "exp2", "bin")
with open(os.path.join(E2, "c6.bin"), "rb") as f:
    CODE = f.read()
with open(os.path.join(E2, "c6.json")) as f:
    SYM = json.load(f)["sym"]
md = Cs(CS_ARCH_X86, CS_MODE_64)
md.detail = True
BV = z3.BitVecVal
CB, MB = 0x1000000, 0x2000000          # code base, mailbox base
PC = MB + 1040 + 8 * 5                 # an arbitrary cell
ENDS = dict((CB + SYM[n], n) for n in ("trapc", "xspent", "fault0"))
NEXT = CB + SYM["next"]
R64 = ["rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi"] + ["r%d" % i for i in range(8, 16)]
SUB = {}
for i, n in enumerate(R64):
    SUB[n] = (n, 0, 64)
for n, e, w, l in zip(R64[:8], ["eax", "ecx", "edx", "ebx", "esp", "ebp", "esi", "edi"],
                      ["ax", "cx", "dx", "bx", "sp", "bp", "si", "di"],
                      ["al", "cl", "dl", "bl", "spl", "bpl", "sil", "dil"]):
    SUB[e], SUB[w], SUB[l] = (n, 0, 32), (n, 0, 16), (n, 0, 8)
for n, h in zip(R64[:4], ["ah", "ch", "dh", "bh"]):
    SUB[h] = (n, 8, 8)
for n in R64[8:]:
    SUB[n + "d"], SUB[n + "w"], SUB[n + "b"] = (n, 0, 32), (n, 0, 16), (n, 0, 8)


class Unsupported(Exception):
    pass


class St:
    def __init__(s, regs, mem, cond, known):
        s.regs, s.mem, s.cond, s.known = regs, mem, cond, known
        s.cf = s.zf = None
        s.rip, s.wrote, s.acc, s.divs = NEXT, False, [], []

    def fork(s):
        t = St(dict(s.regs), s.mem, list(s.cond), s.known)
        t.cf, t.zf, t.rip, t.wrote = s.cf, s.zf, s.rip, s.wrote
        t.acc, t.divs = list(s.acc), list(s.divs)
        return t

    def rreg(s, name):
        b, lo, n = SUB[name]
        return z3.simplify(z3.Extract(lo + n - 1, lo, s.regs[b]))

    def wreg(s, name, v):
        b, lo, n = SUB[name]
        old = s.regs[b]
        if n == 64: new = v
        elif n == 32: new = z3.ZeroExt(32, v)
        elif lo == 0: new = z3.Concat(z3.Extract(63, n, old), v)
        else: new = z3.Concat(z3.Extract(63, 16, old), v, z3.Extract(7, 0, old))
        s.regs[b] = z3.simplify(new)

    def addr(s, i, m):
        a = BV(m.disp & (2**64 - 1), 64)
        if m.base: a = a + s.regs[SUB[i.reg_name(m.base)][0]] if i.reg_name(m.base) != "rip" else a + BV(i.address + i.size, 64)
        if m.index: a = a + s.regs[i.reg_name(m.index)] * m.scale
        return z3.simplify(a)

    def rmem(s, a, n):
        s.acc.append(("r", a, n, list(s.cond)))
        out = []
        for k in range(n):
            ak = z3.simplify(a + k)
            if z3.is_bv_value(ak):
                v = ak.as_long()
                if CB <= v < CB + len(CODE):
                    out.append(BV(CODE[v - CB], 8)); continue
                if v in s.known and not s.wrote:
                    out.append(s.known[v]); continue
            out.append(z3.Select(s.mem, ak))
        return z3.simplify(z3.Concat(*reversed(out))) if n > 1 else out[0]

    def wmem(s, a, n, v):
        s.acc.append(("w", a, n, list(s.cond)))
        s.wrote = True
        for k in range(n):
            s.mem = z3.Store(s.mem, z3.simplify(a + k), z3.Extract(8 * k + 7, 8 * k, v))

    def rd(s, i, o):
        if o.type == X86_OP_REG: return s.rreg(i.reg_name(o.reg))
        if o.type == X86_OP_IMM: return BV(o.imm & (2**(8 * o.size) - 1), 8 * o.size)
        return s.rmem(s.addr(i, o.mem), o.size)

    def wr(s, i, o, v):
        if o.type == X86_OP_REG: s.wreg(i.reg_name(o.reg), v)
        else: s.wmem(s.addr(i, o.mem), o.size, v)


JCC = {"jae": lambda s: z3.Not(s.cf), "jb": lambda s: s.cf, "je": lambda s: s.zf,
       "jne": lambda s: z3.Not(s.zf), "ja": lambda s: z3.And(z3.Not(s.cf), z3.Not(s.zf)),
       "jbe": lambda s: z3.Or(s.cf, s.zf)}


def feasible(base, cond):
    sv = z3.Solver(); sv.add(*base); sv.add(*cond)
    return sv.check() == z3.sat


def run(st, base, budget=60):
    """All feasible paths of one dispatch step. Returns [(exit name, state)]."""
    done, work = [], [st]
    while work:
        s = work.pop()
        for _ in range(budget):
            if s.rip in ENDS or (s.rip == NEXT and s.acc):
                done.append((ENDS.get(s.rip, "next"), s)); break
            if not CB <= s.rip < CB + SYM["code_end"]:
                done.append(("escaped", s)); break
            i = next(md.disasm(CODE[s.rip - CB:s.rip - CB + 15], s.rip))
            m, ops, nxt = i.mnemonic, i.operands, i.address + i.size
            if m in ("mov", "movzx"):
                v = s.rd(i, ops[1])
                if m == "movzx": v = z3.ZeroExt(8 * (ops[0].size - ops[1].size), v)
                s.wr(i, ops[0], v)
            elif m == "lea":
                s.wr(i, ops[0], z3.Extract(8 * ops[0].size - 1, 0, s.addr(i, ops[1].mem)))
            elif m in ("add", "sub", "cmp", "and", "or", "xor", "test"):
                a, b = s.rd(i, ops[0]), s.rd(i, ops[1])
                if b.size() < a.size(): b = z3.SignExt(a.size() - b.size(), b)
                if m == "add": r, s.cf = a + b, z3.ULT(a + b, a)
                elif m in ("sub", "cmp"): r, s.cf = a - b, z3.ULT(a, b)
                else:
                    r = a & b if m in ("and", "test") else (a | b if m == "or" else a ^ b)
                    s.cf = z3.BoolVal(False)
                r = z3.simplify(r); s.zf = r == 0
                if m not in ("cmp", "test"): s.wr(i, ops[0], r)
            elif m in ("shl", "shr"):
                a, c = s.rd(i, ops[0]), s.rd(i, ops[1])
                c = z3.ZeroExt(a.size() - 8, c & (63 if a.size() == 64 else 31))
                s.wr(i, ops[0], a << c if m == "shl" else z3.LShR(a, c))
                s.cf = s.zf = None          # not modelled; any later use raises
            elif m == "mul":
                p = z3.ZeroExt(64, s.regs["rax"]) * z3.ZeroExt(64, s.rd(i, ops[0]))
                s.regs["rax"], s.regs["rdx"] = z3.Extract(63, 0, p), z3.Extract(127, 64, p)
                s.cf, s.zf = s.regs["rdx"] != 0, None
            elif m == "div":
                d = s.rd(i, ops[0])
                s.divs.append((d, s.regs["rdx"], list(s.cond)))
                a = s.regs["rax"]
                s.regs["rax"], s.regs["rdx"] = z3.UDiv(a, d), z3.URem(a, d)
                s.cf = s.zf = None
            elif m in ("sete", "setb"):
                f = s.zf if m == "sete" else s.cf
                s.wr(i, ops[0], z3.If(f, BV(1, 8), BV(0, 8)))
            elif m == "jmp":
                t = s.rd(i, ops[0]) if ops[0].type != X86_OP_IMM else BV(ops[0].imm, 64)
                t = z3.simplify(t)
                if not z3.is_bv_value(t): raise Unsupported("symbolic jump target")
                nxt = t.as_long()
            elif m in JCC:
                c = z3.simplify(JCC[m](s))
                tk, nt = feasible(base, s.cond + [c]), feasible(base, s.cond + [z3.Not(c)])
                if tk and nt:
                    t = s.fork(); t.cond.append(c); t.rip = ops[0].imm; work.append(t)
                    s.cond.append(z3.Not(c))
                elif tk:
                    nxt = ops[0].imm
            else:
                raise Unsupported("%s %s" % (m, i.op_str))
            s.rip = nxt
        else:
            done.append(("too long", s))
    return done


def proved(base, cond, claim):
    sv = z3.Solver(); sv.set("timeout", 60000)
    sv.add(*base); sv.add(*cond); sv.add(z3.Not(claim))
    r = sv.check()
    return "proved" if r == z3.unsat else ("REFUTED" if r == z3.sat else "unknown")


def setup(op):
    x, y, z = z3.BitVecs("x y z", 8)
    k = z3.BitVec("k", 32)
    mem = z3.Array("mem", z3.BitVecSort(64), z3.BitVecSort(8))
    L = z3.BitVec("L", 64)
    regs = dict((n, z3.BitVec("init_" + n, 64)) for n in R64)
    regs.update(r9=BV(MB, 64), r10=BV(MB + 32, 64), r8=BV(PC, 64), r11=BV(PC + 8, 64),
                rdi=BV(CB + SYM["jtab"], 64), rbp=BV(MB + 1040, 64))
    cell = [BV(op, 8), x, y, z] + [z3.Extract(8 * j + 7, 8 * j, k) for j in range(4)]
    known = dict((PC + j, c) for j, c in enumerate(cell))

    def rd64(m, a):
        return z3.Concat(*[z3.Select(m, a + j) for j in reversed(range(8))])
    base = [z3.Select(mem, BV(PC + j, 64)) == c for j, c in enumerate(cell)]
    base += [z3.ULE(L, 256), rd64(mem, BV(MB + 176, 64)) == L,
             rd64(mem, BV(MB + 184, 64)) == z3.If(z3.UGE(L, 7), L - 7, BV(0, 64))]
    return St(regs, mem, [], known), base, (x, y, z, k, mem, L, rd64)


def st64(m, a, v):
    for j in range(8):
        m = z3.Store(m, a + j, z3.Extract(8 * j + 7, 8 * j, v))
    return m


def spec(op, x, y, z, k, mem, L, rd64):
    """(trap code as BV8 or 0, expected memory, return value or None) from spec/0.md."""
    zx = lambda v: z3.ZeroExt(56, v)
    Rg = lambda i: rd64(mem, BV(MB + 32, 64) + zx(i) * 8)
    Pa = lambda i: BV(MB + 160, 64) + zx(i)
    a, c = Rg(y), Rg(z)
    no = BV(0, 8)
    T = lambda cond, code, els=no: z3.If(cond, BV(code, 8), els)
    wr = lambda v: st64(mem, BV(MB + 32, 64) + zx(x) * 8, v)
    if op == 0: return no, mem, Rg(x)
    if op == 1: return no, wr(z3.ZeroExt(32, k)), None
    if op == 2: return no, wr(a), None
    if op == 3: return no, wr(z3.Concat(k, z3.Extract(31, 0, a))), None
    if op == 4:
        return T(z3.UGE(a, L), 36), wr(z3.ZeroExt(56, z3.Select(mem, BV(MB + 512, 64) + a))), None
    if op == 5:
        return (T(z3.Or(z3.ULT(L, 8), z3.UGT(a, L - 8)), 36),
                wr(rd64(mem, BV(MB + 512, 64) + a)), None)
    if op == 0x10: return T(z3.ULT(a + c, a), 33), wr(a + c), None
    if op == 0x11: return T(z3.ULT(a, c), 33), wr(a - c), None
    if op == 0x12:
        p = z3.ZeroExt(64, a) * z3.ZeroExt(64, c)
        return T(z3.Extract(127, 64, p) != 0, 33), wr(z3.Extract(63, 0, p)), None
    if op == 0x13: return T(c == 0, 34), wr(z3.UDiv(a, c)), None
    if op == 0x14: return T(c == 0, 34), wr(z3.URem(a, c)), None
    if op == 0x15: return no, wr(a & c), None
    if op == 0x16: return no, wr(a | c), None
    if op == 0x17: return no, wr(a ^ c), None
    if op == 0x18:
        wide = z3.ZeroExt(64, a) << z3.ZeroExt(64, c)
        return (T(z3.UGE(c, 64), 35, T(z3.Extract(127, 64, wide) != 0, 33)),
                wr(z3.Extract(63, 0, wide)), None)
    if op == 0x19: return T(z3.UGE(c, 64), 35), wr(z3.LShR(a, c)), None
    if op in (0x20, 0x21):
        t = a == c if op == 0x20 else z3.ULT(a, c)
        return no, z3.Store(mem, Pa(x), z3.If(t, BV(1, 8), BV(0, 8))), None
    if op == 0x22:
        return no, z3.If(z3.Select(mem, Pa(z)) != 0, wr(a), mem), None
    if op == 0x23: return T(z3.Select(mem, Pa(x)) == 0, 37), mem, None


LIMITS = {0: (16, 1, 1), 1: (16, 1, 1), 2: (16, 16, 1), 3: (16, 16, 1), 4: (16, 16, 1),
          5: (16, 16, 1), 0x20: (8, 16, 16), 0x21: (8, 16, 16), 0x22: (16, 16, 8),
          0x23: (8, 1, 1)}
LIMITS.update((o, (16, 16, 16)) for o in range(0x10, 0x1a))   # from spec/0.md


def prop_a(op):
    st, base, v = setup(op)
    x, y, z, k, mem, L, rd64 = v
    lx, ly, lz = LIMITS[op]
    base = base + [z3.ULT(x, lx), z3.ULT(y, ly), z3.ULT(z, lz)]
    if op not in (1, 3): base.append(k == 0)
    trap, emem, ret = spec(op, *v)
    out, exits = [], []
    for name, s in run(st, base):
        exits.append(name)
        if name == "next":
            claim = z3.And(trap == 0, s.mem == emem, s.regs["r8"] == PC + 8) if ret is None else z3.BoolVal(False)
        elif name == "trapc":
            claim = z3.And(trap != 0, s.rreg("cl") == trap, s.mem == mem, s.regs["r8"] == PC + 8)
        elif name == "xspent" and ret is not None:
            claim = z3.And(s.regs["rdx"] == ret, s.rreg("ecx") == 0, s.rreg("r11d") == 0xFFFFFFFF,
                           s.mem == mem, s.regs["r8"] == PC + 8)
        else:
            claim = z3.BoolVal(False)
        fixed = z3.And(*[s.regs[r] == st.regs[r] for r in ("r9", "r10", "rdi", "rbp")])
        if name != "xspent": fixed = z3.And(fixed, s.regs["r11"] == st.regs["r11"])
        r = proved(base, s.cond, z3.And(claim, fixed))
        if r == "unknown" and name == "next" and ret is None:
            # same claim, memory compared at one arbitrary address instead of
            # as whole arrays (equivalent, since the address is unconstrained)
            q = z3.BitVec("q", 64)
            r = proved(base, s.cond, z3.And(trap == 0, s.regs["r8"] == PC + 8, fixed,
                                            z3.Select(s.mem, q) == z3.Select(emem, q)))
            if r == "proved": r = "proved"
        out.append(r)
        for d, hi, cond in s.divs:
            out.append(proved(base, cond, z3.And(d != 0, hi == 0)))
    return exits, out


def prop_b(op):
    st, base, v = setup(op)
    out, exits = [], []
    for name, s in run(st, base):
        exits.append(name)
        if name not in ("next", "trapc", "xspent", "fault0"):
            out.append("REFUTED")
        for kind, a, n, cond in s.acc:
            if z3.is_bv_value(a) and CB <= a.as_long() <= CB + len(CODE) - n and kind == "r":
                continue
            lo, hi = (MB, MB + 16384 - n) if kind == "r" else (MB + 32, MB + 176 - n)
            out.append(proved(base, cond, z3.And(z3.UGE(a, lo), z3.ULE(a, hi))))
        for d, hi, cond in s.divs:
            out.append(proved(base, cond, z3.And(d != 0, hi == 0)))
    return exits, out


def main():
    t0 = time.time()
    res = {"function": {}, "confinement": {}}
    bad = 0
    global CODE
    args = sys.argv[1:]
    if args and args[0].startswith("flip="):
        # teeth check: flip one bit at symbol+delta, e.g. flip=h_add+4.0
        where, bit = args.pop(0)[5:].split(".")
        name, delta = where.split("+")
        b = bytearray(CODE); b[SYM[name] + int(delta)] ^= 1 << int(bit); CODE = bytes(b)
        if not args:
            raise SystemExit("flip needs explicit opcodes")
    only = [int(a, 16) for a in args]
    for op in (only or sorted(LIMITS)):
        try:
            exits, out = prop_a(op)
        except Unsupported as e:
            exits, out = [], ["unsupported: %s" % e]
        res["function"]["%02x" % op] = {"paths": exits, "checks": out}
        okk = bool(out) and all(o == "proved" for o in out)
        bad += not okk
        print("A op %02x paths %-28s %s" % (op, ",".join(exits), "proved" if okk else out))
    tally = {}
    if only:
        print("partial run, nothing written")
        return 1 if bad else 0
    for op in range(256):
        try:
            exits, out = prop_b(op)
        except Unsupported as e:
            exits, out = [], ["unsupported: %s" % e]
        okk = bool(out) and all(o == "proved" for o in out)
        bad += not okk
        key = ",".join(sorted(set(exits))) + (" proved" if okk else " FAILED " + str(out))
        tally[key] = tally.get(key, 0) + 1
        res["confinement"]["%02x" % op] = {"paths": exits, "ok": okk, "checks": len(out)}
    for kx, n in sorted(tally.items()):
        print("B %3d opcode bytes: %s" % (n, kx))
    res["seconds"] = round(time.time() - t0)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "symcheck.json"), "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    print("not proved:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
