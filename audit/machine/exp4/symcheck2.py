"""exp4: stricter SMT check of one executor step of exp2/bin/c6.bin (bytes).
Reads the frozen binary; never executes it. Supersedes exp3/symcheck.py, whose
feasible() silently dropped a branch when the solver answered `unknown`.

Fail-closed rules in this tool
  - a solver `unknown` anywhere is a tool failure, never a dropped path
  - an unsupported instruction, an undecodable byte, a read after a write, an
    unmodelled flag, a read that matches no named location: tool failure
  - an opcode passes only if it has at least one finished path, every path
    ends at a named exit, and every obligation is `proved`
  - the assumptions must be satisfiable (no vacuous proofs)

The split that closes exp3's four unknowns: no SMT arrays. Pre-state memory is
never modelled as a whole. Each read must be PROVED to hit one of a few named
locations (r[x], r[y], r[z], p[x], p[z], the input bytes at r[y], the two
limit slots, the cell, constant code) and then yields that location's
variable. Writes are logged. The functional claim is then pure bit-vector
arithmetic over those variables: the write log must be exactly the spec's
write (address, width, value), or empty when the spec writes nothing.
Aliasing is kept sound by asserting only what every memory satisfies:
equal addresses of equal width hold equal values.

Properties (per step, from `next`)
  A function     24 defined opcodes, fields in validated ranges
  B confinement  256 opcode bytes, arbitrary fields; unnamed reads return an
                 unconstrained value (over-approximation)
  C no #DE       divisor nonzero and rdx = 0 at every div
  S setup        the executor-setup block establishes the start state that A
                 and B assume, for ARBITRARY header and request bytes

usage: python symcheck2.py [A|B|S ...]      writes results/symcheck2.json
       python symcheck2.py mutate N SEED     teeth: N single-bit flips"""
import json, os, random, sys, time
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_REG, X86_OP_IMM
import z3

HERE = os.path.dirname(os.path.abspath(__file__))
E2 = os.path.join(HERE, "..", "exp2", "bin")
with open(os.path.join(E2, "c6.bin"), "rb") as f:
    ORIG = f.read()
with open(os.path.join(E2, "c6.json")) as f:
    SYM = json.load(f)["sym"]
md = Cs(CS_ARCH_X86, CS_MODE_64)
md.detail = True
BV = z3.BitVecVal
CB, MB = 0x1000000, 0x2000000
PC = MB + 1040 + 8 * 5
NEXT = CB + SYM["next"]
ENDS = dict((CB + SYM[n], n) for n in ("trapc", "xspent", "fault0", "tlimit"))
STEP_ENDS = dict(ENDS)
STEP_ENDS[NEXT] = "next"
TIMEOUT = 20000
R64 = ["rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi"] + ["r%d" % i for i in range(8, 16)]
SUB = dict((n, (n, 0, 64)) for n in R64)
for n, e, w, l in zip(R64[:8], ["eax", "ecx", "edx", "ebx", "esp", "ebp", "esi", "edi"],
                      ["ax", "cx", "dx", "bx", "sp", "bp", "si", "di"],
                      ["al", "cl", "dl", "bl", "spl", "bpl", "sil", "dil"]):
    SUB[e], SUB[w], SUB[l] = (n, 0, 32), (n, 0, 16), (n, 0, 8)
for n, h in zip(R64[:4], ["ah", "ch", "dh", "bh"]):
    SUB[h] = (n, 8, 8)
for n in R64[8:]:
    SUB[n + "d"], SUB[n + "w"], SUB[n + "b"] = (n, 0, 32), (n, 0, 16), (n, 0, 8)


class ToolFailure(Exception):
    pass


def check(base, cond, extra=()):
    sv = z3.Solver(); sv.set("timeout", TIMEOUT)
    sv.add(*base); sv.add(*cond); sv.add(*extra)
    r = sv.check()
    if r == z3.unknown:
        raise ToolFailure("solver unknown")
    return r == z3.sat


def proved(base, cond, claim):
    """'proved' | 'REFUTED' ; raises on unknown.
    First tries without the path condition: a claim proved from fewer
    assumptions also holds under more, and hard-but-irrelevant branch
    conditions (a 128-bit product, say) then never reach the solver."""
    if cond and not check(base, [], [z3.Not(claim)]):
        return "proved"
    return "REFUTED" if check(base, cond, [z3.Not(claim)]) else "proved"


class St:
    def __init__(s, code, regs, base, locs, strict):
        s.code, s.regs, s.base, s.locs, s.strict = code, regs, base, locs, strict
        s.cond, s.cf, s.zf = [], None, None
        s.rip, s.steps, s.writes, s.acc, s.divs, s.fresh = None, 0, [], [], [], [0]

    def fork(s):
        t = St(s.code, dict(s.regs), s.base, s.locs, s.strict)
        t.cond, t.cf, t.zf, t.rip, t.steps = list(s.cond), s.cf, s.zf, s.rip, s.steps
        t.writes, t.acc, t.divs, t.fresh = list(s.writes), list(s.acc), list(s.divs), s.fresh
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
        if m.base:
            bn = i.reg_name(m.base)
            a = a + (BV(i.address + i.size, 64) if bn == "rip" else s.regs[SUB[bn][0]])
        if m.index: a = a + s.regs[i.reg_name(m.index)] * m.scale
        return z3.simplify(a)

    def rmem(s, a, n):
        for wa, wn, _ in s.writes:
            # a read after a write is allowed only if proved not to overlap it
            apart = z3.Or(z3.And(z3.ULE(a, a + n), z3.ULE(a + n, wa)),
                          z3.And(z3.ULE(wa, wa + wn), z3.ULE(wa + wn, a)))
            if check(s.base, s.cond, [z3.Not(apart)]):
                raise ToolFailure("read may overlap an earlier write")
        s.acc.append(("r", a, n, list(s.cond)))
        if z3.is_bv_value(a):
            v = a.as_long()
            if CB <= v and v + n <= CB + len(s.code):
                return BV(int.from_bytes(s.code[v - CB:v - CB + n], "little"), 8 * n)
        for la, ln, lv in s.locs:
            if ln == n and not check(s.base, s.cond, [a != la]):
                return lv
        if s.strict:
            raise ToolFailure("read matches no named location: %s" % a)
        s.fresh[0] += 1
        return z3.BitVec("any%d" % s.fresh[0], 8 * n)

    def wmem(s, a, n, v):
        s.acc.append(("w", a, n, list(s.cond)))
        s.writes.append((a, n, z3.simplify(v)))

    def rd(s, i, o):
        if o.type == X86_OP_REG: return s.rreg(i.reg_name(o.reg))
        if o.type == X86_OP_IMM: return BV(o.imm & (2**(8 * o.size) - 1), 8 * o.size)
        return s.rmem(s.addr(i, o.mem), o.size)

    def wr(s, i, o, v):
        if o.type == X86_OP_REG: s.wreg(i.reg_name(o.reg), v)
        else: s.wmem(s.addr(i, o.mem), o.size, v)

    def flag(s, which):
        f = s.cf if which == "c" else s.zf
        if f is None:
            raise ToolFailure("flag used but not modelled")
        return f


CC = {"ae": lambda s: z3.Not(s.flag("c")), "b": lambda s: s.flag("c"),
      "e": lambda s: s.flag("z"), "ne": lambda s: z3.Not(s.flag("z")),
      "a": lambda s: z3.And(z3.Not(s.flag("c")), z3.Not(s.flag("z"))),
      "be": lambda s: z3.Or(s.flag("c"), s.flag("z"))}


def run(st, start, ends, limit=80):
    """Every feasible path from start to an address in ends. Raises ToolFailure
    rather than guess. Returns [(end name, state)]."""
    st.rip = start
    done, work = [], [st]
    while work:
        s = work.pop()
        while True:
            if s.rip in ends and s.steps:
                done.append((ends[s.rip], s)); break
            if s.steps >= limit:
                raise ToolFailure("path too long")
            if not CB <= s.rip < CB + SYM["code_end"]:
                raise ToolFailure("control left the code at %x" % s.rip)
            ins = list(md.disasm(s.code[s.rip - CB:s.rip - CB + 15], s.rip, 1))
            if not ins:
                raise ToolFailure("undecodable bytes at %x" % s.rip)
            i = ins[0]
            m, ops, nxt = i.mnemonic, i.operands, i.address + i.size
            s.steps += 1
            if m in ("mov", "movzx"):
                v = s.rd(i, ops[1])
                if m == "movzx": v = z3.ZeroExt(8 * (ops[0].size - ops[1].size), v)
                if v.size() != 8 * ops[0].size: raise ToolFailure("width")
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
                s.cf = s.zf = None
            elif m == "mul" and ops[0].size == 8:
                p = z3.ZeroExt(64, s.regs["rax"]) * z3.ZeroExt(64, s.rd(i, ops[0]))
                s.regs["rax"], s.regs["rdx"] = z3.Extract(63, 0, p), z3.Extract(127, 64, p)
                s.cf, s.zf = z3.Extract(127, 64, p) != 0, None
            elif m == "div" and ops[0].size == 8:
                d = s.rd(i, ops[0])
                s.divs.append((d, s.regs["rdx"], list(s.cond)))
                a = s.regs["rax"]            # valid only if rdx = 0, which is an obligation
                s.regs["rax"], s.regs["rdx"] = z3.UDiv(a, d), z3.URem(a, d)
                s.cf = s.zf = None
            elif m in ("sete", "setb"):
                s.wr(i, ops[0], z3.If(s.flag("z" if m == "sete" else "c"), BV(1, 8), BV(0, 8)))
            elif m.startswith("cmov") and m[4:] in CC:
                c = CC[m[4:]](s)
                v = z3.If(c, s.rd(i, ops[1]), s.rd(i, ops[0]))
                s.wr(i, ops[0], v)           # 32-bit cmov zero-extends either way
            elif m == "jmp":
                t = BV(ops[0].imm, 64) if ops[0].type == X86_OP_IMM else z3.simplify(s.rd(i, ops[0]))
                if not z3.is_bv_value(t):
                    raise ToolFailure("jump target not a constant: %s" % t)
                nxt = t.as_long()
            elif m[0] == "j" and m[1:] in CC:
                c = z3.simplify(CC[m[1:]](s))
                tk, nt = check(s.base, s.cond, [c]), check(s.base, s.cond, [z3.Not(c)])
                if not tk and not nt:
                    raise ToolFailure("path condition became unsatisfiable")
                if tk and nt:
                    t = s.fork(); t.cond.append(c); t.rip = ops[0].imm; work.append(t)
                    s.cond.append(z3.Not(c))
                elif tk:
                    s.cond.append(c); nxt = ops[0].imm
                else:
                    s.cond.append(z3.Not(c))
            else:
                raise ToolFailure("unsupported instruction %s %s" % (m, i.op_str))
            s.rip = nxt
    if not done:
        raise ToolFailure("no finished path")
    return done


# ---------------------------------------------------------------- one step
def step_state(code, op, strict, has_fuel=True):
    x, y, z = z3.BitVecs("x y z", 8)
    k = z3.BitVec("k", 32)
    a, c, oldx, L, L8, in8 = z3.BitVecs("ry rz rx L L8 in8", 64)
    px, pz, in1 = z3.BitVecs("px pz in1", 8)
    zx = lambda v: z3.ZeroExt(56, v)
    A = dict(rx=BV(MB + 32, 64) + zx(x) * 8, ry=BV(MB + 32, 64) + zx(y) * 8,
             rz=BV(MB + 32, 64) + zx(z) * 8, px=BV(MB + 160, 64) + zx(x),
             pz=BV(MB + 160, 64) + zx(z), inp=BV(MB + 512, 64) + a)
    cell = z3.Concat(k, z, y, x, BV(op, 8))
    locs = [(BV(PC, 64), 4, z3.Extract(31, 0, cell)), (BV(PC + 4, 64), 4, k),
            (BV(MB + 176, 64), 8, L), (BV(MB + 184, 64), 8, L8)]
    base = [z3.ULE(L, 256), L8 == z3.If(z3.UGE(L, 7), L - 7, BV(0, 64))]
    if strict:
        locs += [(A["ry"], 8, a), (A["rz"], 8, c), (A["rx"], 8, oldx), (A["px"], 1, px),
                 (A["pz"], 1, pz), (A["inp"], 1, in1), (A["inp"], 8, in8)]
        # true of every memory: same address and width, same contents
        base += [z3.Implies(x == y, oldx == a), z3.Implies(x == z, oldx == c),
                 z3.Implies(y == z, a == c), z3.Implies(x == z, px == pz)]
    regs = dict((n, z3.BitVec("init_" + n, 64)) for n in R64)
    lim = z3.BitVec("limit", 64)       # any limit pointer; has_fuel picks the side
    base.append(z3.UGT(lim, PC) if has_fuel else z3.ULE(lim, PC))
    regs.update(r9=BV(MB, 64), r10=BV(MB + 32, 64), r8=BV(PC, 64), r11=lim,
                rdi=BV(CB + SYM["jtab"], 64), rbp=BV(MB + 1040, 64))
    v = dict(x=x, y=y, z=z, k=k, a=a, c=c, oldx=oldx, L=L, in8=in8, in1=in1, px=px, pz=pz, A=A)
    return St(code, regs, base, locs, strict), v


LIMITS = {0: (16, 1, 1), 1: (16, 1, 1), 2: (16, 16, 1), 3: (16, 16, 1), 4: (16, 16, 1),
          5: (16, 16, 1), 0x20: (8, 16, 16), 0x21: (8, 16, 16), 0x22: (16, 16, 8),
          0x23: (8, 1, 1)}
LIMITS.update((o, (16, 16, 16)) for o in range(0x10, 0x1a))    # spec/0.md table


def spec(op, v):
    """spec/0.md as (trap code BV8, 0 = none; write (when, addr, width, value) or
    None; return value or None)."""
    a, c, k, L, A = v["a"], v["c"], v["k"], v["L"], v["A"]
    no, yes = BV(0, 8), z3.BoolVal(True)
    T = lambda cond, code, els=no: z3.If(cond, BV(code, 8), els)
    W = lambda val: (yes, A["rx"], 8, val)
    if op == 0: return no, None, v["oldx"]
    if op == 1: return no, W(z3.ZeroExt(32, k)), None
    if op == 2: return no, W(a), None
    if op == 3: return no, W(z3.Concat(k, z3.Extract(31, 0, a))), None
    if op == 4: return T(z3.Not(z3.And(z3.UGE(L, 1), z3.ULE(a, L - 1))), 36), W(z3.ZeroExt(56, v["in1"])), None
    if op == 5: return T(z3.Not(z3.And(z3.UGE(L, 8), z3.ULE(a, L - 8))), 36), W(v["in8"]), None
    wide = lambda t: z3.ZeroExt(64, t)
    hi = lambda t: z3.Extract(127, 64, t)
    lo = lambda t: z3.Extract(63, 0, t)
    if op == 0x10: return T(hi(wide(a) + wide(c)) != 0, 33), W(a + c), None
    if op == 0x11: return T(z3.ULT(a, c), 33), W(a - c), None
    if op == 0x12: return T(hi(wide(a) * wide(c)) != 0, 33), W(lo(wide(a) * wide(c))), None
    if op == 0x13: return T(c == 0, 34), W(z3.UDiv(a, c)), None
    if op == 0x14: return T(c == 0, 34), W(z3.URem(a, c)), None
    if op == 0x15: return no, W(a & c), None
    if op == 0x16: return no, W(a | c), None
    if op == 0x17: return no, W(a ^ c), None
    if op == 0x18:
        s = wide(a) << wide(c)
        return T(z3.UGE(c, 64), 35, T(hi(s) != 0, 33)), W(lo(s)), None
    if op == 0x19: return T(z3.UGE(c, 64), 35), W(z3.LShR(a, c)), None
    if op in (0x20, 0x21):
        t = a == c if op == 0x20 else z3.ULT(a, c)
        return no, (yes, A["px"], 1, z3.If(t, BV(1, 8), BV(0, 8))), None
    if op == 0x22: return no, (v["pz"] != 0, A["rx"], 8, a), None
    if op == 0x23: return T(v["px"] == 0, 37), None, None


def frame(s0, s, name):
    keep = ["r9", "r10", "rdi", "rbp"] + ([] if name == "xspent" else ["r11"])
    return z3.And(s.regs["r8"] == PC + 8, *[s.regs[r] == s0[r] for r in keep])


def access_ok(s, wlo=MB + 32, whi=MB + 176):
    """Reads inside the mailbox or constant code; writes inside [wlo, whi).
    A step may write result bytes 32..175 only; setup, the two limit slots."""
    out = []
    for kind, a, n, cond in s.acc:
        if kind == "r" and z3.is_bv_value(a) and CB <= a.as_long() and a.as_long() + n <= CB + len(s.code):
            continue
        lo, hi = (MB, MB + 16384 - n) if kind == "r" else (wlo, whi - n)
        out.append(proved(s.base, cond, z3.And(z3.UGE(a, lo), z3.ULE(a, hi))))
    for d, hi, cond in s.divs:
        out.append(proved(s.base, cond, z3.And(d != 0, hi == 0)))
    return out


def prop_a(code, op):
    st, v = step_state(code, op, True)
    lx, ly, lz = LIMITS[op]
    st.base += [z3.ULT(v["x"], lx), z3.ULT(v["y"], ly), z3.ULT(v["z"], lz)]
    if op not in (1, 3): st.base.append(v["k"] == 0)
    if not check(st.base, []):
        raise ToolFailure("assumptions unsatisfiable")
    s0 = dict(st.regs)
    trap, wspec, ret = spec(op, v)
    paths, out, cover = [], [], set()
    for name, s in run(st, NEXT, STEP_ENDS):
        paths.append(name)
        if name == "next" and ret is None:
            claim = trap == 0
            if not s.writes:
                claim = z3.And(claim, z3.Not(wspec[0]) if wspec else True)
            elif len(s.writes) == 1 and wspec and s.writes[0][1] == wspec[2]:
                wa, wn, wv = s.writes[0]
                claim = z3.And(claim, wspec[0], wa == wspec[1], wv == wspec[3])
            else:
                claim = z3.BoolVal(False)
        elif name == "trapc":
            claim = z3.And(trap != 0, s.rreg("cl") == trap) if not s.writes else z3.BoolVal(False)
        elif name == "xspent" and ret is not None and not s.writes:
            claim = z3.And(s.regs["rdx"] == ret, s.rreg("ecx") == 0, s.rreg("r11d") == 0xFFFFFFFF)
        else:
            claim = z3.BoolVal(False)
        out.append(proved(s.base, s.cond, z3.And(claim, frame(s0, s, name))))
        out += access_ok(s)
    return paths, out


def prop_b(code, op):
    st, v = step_state(code, op, False)
    if not check(st.base, []):
        raise ToolFailure("assumptions unsatisfiable")
    s0 = dict(st.regs)
    paths, out = [], []
    for name, s in run(st, NEXT, STEP_ENDS):
        paths.append(name)
        if name in ("next", "trapc", "xspent"):
            out.append(proved(s.base, s.cond, frame(s0, s, name)))
        elif name != "fault0":
            out.append("REFUTED")
        out += access_ok(s)
    return paths, out


def prop_f(code, op):
    """Cell pointer at or past the limit: the step must go to `tlimit` having
    touched no memory and changed none of r8, r9, r10, r11, rbp."""
    st, v = step_state(code, op, False, has_fuel=False)
    if not check(st.base, []):
        raise ToolFailure("assumptions unsatisfiable")
    s0 = dict(st.regs)
    paths, out = [], []
    for name, s in run(st, NEXT, STEP_ENDS):
        paths.append(name)
        if name != "tlimit" or s.acc:
            out.append("REFUTED"); continue
        out.append(proved(s.base, s.cond, z3.And(*[s.regs[r] == s0[r] for r in
                                                   ("r8", "r9", "r10", "r11", "rbp")])))
    return paths, out


# ---------------------------------------------------------------- setup block
def find_setup(code):
    """Address of the first executor-setup instruction: lea r10, [r9 + 0x20]."""
    hits = [i.address for i in md.disasm(code[:SYM["jtab"]], CB)
            if i.mnemonic == "lea" and i.op_str == "r10, [r9 + 0x20]"]
    if len(hits) != 1:
        raise ToolFailure("setup block not found uniquely")
    return hits[0]


def prop_s(code):
    """From setup entry to `next`, with r9 = mailbox, rbp = cell base and
    ARBITRARY header N, L and request budget (no validator assumed)."""
    N, Lh = z3.BitVecs("hdrN hdrL", 16)
    bud = z3.BitVec("budget", 32)
    locs = [(BV(MB + 1040 - 16 + 8, 64), 2, N), (BV(MB + 1040 - 16 + 10, 64), 2, Lh),
            (BV(MB + 504, 64), 4, bud)]
    regs = dict((n, z3.BitVec("init_" + n, 64)) for n in R64)
    regs.update(r9=BV(MB, 64), rbp=BV(MB + 1040, 64))
    st = St(code, regs, [], locs, True)
    out, paths = [], []
    for name, s in run(st, find_setup(code), {NEXT: "next"}):
        paths.append(name)
        w = dict((z3.simplify(a).as_long() if z3.is_bv_value(z3.simplify(a)) else None, (n, val))
                 for a, n, val in s.writes)
        if set(w) != {MB + 176, MB + 184} or any(n != 8 for n, _ in w.values()):
            out.append("REFUTED"); continue
        l1, l8 = w[MB + 176][1], w[MB + 184][1]
        cells = z3.LShR(s.regs["r11"] - (MB + 1040), 3)
        n64, b64 = z3.ZeroExt(48, N), z3.ZeroExt(32, bud)
        claim = z3.And(
            s.regs["r9"] == MB, s.regs["r10"] == MB + 32, s.regs["r8"] == MB + 1040,
            s.regs["rbp"] == MB + 1040, s.regs["rdi"] == CB + SYM["jtab"],
            # limits: some L <= 256 with LIM1 = L and LIM8 = max(L - 7, 0)
            z3.ULE(l1, 256), l8 == z3.If(z3.UGE(l1, 7), l1 - 7, BV(0, 64)),
            # and that L is the header's whenever the header's is legal
            z3.Implies(z3.ULE(Lh, 256), l1 == z3.ZeroExt(48, Lh)),
            # limit pointer: cell aligned, at most 1024 cells, never past N or budget
            (s.regs["r11"] - (MB + 1040)) & 7 == 0, z3.ULE(cells, 1024),
            z3.ULE(cells, n64), z3.ULE(cells, b64),
            z3.Implies(z3.ULE(N, 1024), cells == z3.If(z3.ULT(n64, b64), n64, b64)))
        out.append(proved(s.base, s.cond, claim))
        out += access_ok(s, MB + 176, MB + 192)
    return paths, out


# ---------------------------------------------------------------- driver
def verdict(fn, *args):
    try:
        paths, out = fn(*args)
    except ToolFailure as e:
        return [], ["TOOL FAILURE: %s" % e], False
    except Exception as e:                      # any crash is a failure, never a pass
        return [], ["TOOL CRASH: %s: %s" % (type(e).__name__, e)], False
    ok = len(paths) > 0 and len(out) >= len(paths) and all(o == "proved" for o in out)
    return paths, out, ok


def full(parts):
    t0 = time.time()
    res, bad = {}, 0
    if "A" in parts:
        res["function"] = {}
        for op in sorted(LIMITS):
            paths, out, ok = verdict(prop_a, ORIG, op)
            bad += not ok
            res["function"]["%02x" % op] = {"paths": paths, "obligations": len(out), "ok": ok,
                                            "not_proved": [o for o in out if o != "proved"]}
            print("A op %02x %-22s %2d obligations  %s" % (
                op, ",".join(paths), len(out), "proved" if ok else [o for o in out if o != "proved"]))
    if "A" in parts:
        paths, out, ok = verdict(prop_f, ORIG, 0x10)
        bad += not ok
        res["no_fuel"] = {"paths": paths, "obligations": len(out), "ok": ok}
        print("F no fuel: %s %s" % (paths, "proved" if ok else out))
    if "S" in parts:
        paths, out, ok = verdict(prop_s, ORIG)
        bad += not ok
        res["setup"] = {"paths": paths, "obligations": len(out), "ok": ok,
                        "not_proved": [o for o in out if o != "proved"]}
        print("S setup %d paths %d obligations %s" % (len(paths), len(out),
              "proved" if ok else [o for o in out if o != "proved"]))
    if "B" in parts:
        res["confinement"], tally = {}, {}
        for op in range(256):
            paths, out, ok = verdict(prop_b, ORIG, op)
            bad += not ok
            res["confinement"]["%02x" % op] = {"paths": paths, "obligations": len(out), "ok": ok}
            key = ",".join(sorted(set(paths))) + (" proved" if ok else " FAILED %s" % out[:2])
            tally[key] = tally.get(key, 0) + 1
        for kx, n in sorted(tally.items()):
            print("B %3d opcode bytes: %s" % (n, kx))
    res["not_ok"], res["seconds"] = bad, round(time.time() - t0)
    print("not ok:", bad, "seconds:", res["seconds"])
    if set(parts) == {"A", "B", "S"}:
        os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
        with open(os.path.join(HERE, "results", "symcheck2.json"), "w") as f:
            json.dump(res, f, indent=1, sort_keys=True)
    return 1 if bad else 0


def mutate(n, seed):
    """Teeth. Flip one bit in the dispatch+handler bytes (store .. h_bad) and
    rerun property A for all 24 opcodes. A mutant counts as rejected only on a
    REFUTED obligation; tool failures are reported separately; `accepted`
    means A still holds for every opcode and is listed for inspection."""
    rng = random.Random(seed)
    lo, hi = SYM["store"], SYM["h_bad"]
    tally, accepted = {"refuted": 0, "tool_failure_only": 0, "accepted": 0}, []
    for _ in range(n):
        off, bit = rng.randrange(lo, hi), rng.randrange(8)
        code = bytearray(ORIG); code[off] ^= 1 << bit; code = bytes(code)
        paths, out, ok = verdict(prop_f, code, 0x10)
        ref = "REFUTED" in out
        fail = any(o.startswith("TOOL") for o in out)
        for op in ([] if ref else sorted(LIMITS)):
            paths, out, ok = verdict(prop_a, code, op)
            ref |= "REFUTED" in out
            fail |= any(o.startswith("TOOL") for o in out)
            if ref: break
        k = "refuted" if ref else ("tool_failure_only" if fail else "accepted")
        tally[k] += 1
        if k == "accepted":
            near = max((v, s) for s, v in SYM.items() if v <= off)
            accepted.append({"byte": off, "bit": bit, "symbol": near[1], "delta": off - near[0]})
    print(tally)
    for a in accepted: print("   accepted", a)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "mutate_%d_%d.json" % (n, seed)), "w") as f:
        json.dump({"tally": tally, "accepted": accepted, "range": [lo, hi]}, f, indent=1, sort_keys=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["mutate"]:
        mutate(int(sys.argv[2]), int(sys.argv[3]))
    else:
        sys.exit(full(sys.argv[1:] or ["A", "S", "B"]))
