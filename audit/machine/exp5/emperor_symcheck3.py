"""exp5 (Emperor B0, experimental kernel c6): block lemmas for the rest of the path.

Subject: exp2/bin/c6.bin, read as bytes, never executed. c6 is an experiment.
It is NOT the Emperor engine or its validator, and nothing here is a result
about them.

exp4 covered executor setup (S) and one dispatch step (A, F, B, C). This file
adds the blocks around them, each as a small self-contained property:

  H  entry, zeroing and header checks  -> `vfail`, or the first cell check
  V  one validator cell, slow path     -> `vfail`, next cell, or loop exit
  Q  one validator cell, fast path     -> slow path same cell, or next cell
  T  input-length and budget checks    -> `vfail`, or executor setup
  E  every exit to `ret`: vfail, trapc, xspent (return), tlimit, fault0
     -> the exact 288 result bytes, scratch zeroed, saved registers restored,
        no other mailbox byte written

Each claim is stated from spec/0.md and spec/abi.md. Composition of the
lemmas (each block's exit state is the next block's entry state, and the
induction over cells) is by inspection and is NOT mechanised.

Fail-closed rules are those of exp4: solver `unknown`, unsupported or
undecodable instruction, unmodelled flag, unmatched read, ambiguous overlap,
zero finished paths, any crash: failure, never a pass. All counts printed and
stored are computed from the result data.

usage: python emperor_symcheck3.py            writes results/symcheck3.json
       python emperor_symcheck3.py mutate N SEED"""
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
CELLS = MB + 1040
TIMEOUT = 20000
NONE = 0xFFFFFFFF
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
# spec/0.md opcode table: exclusive limits for x, y, z and whether k is free
SHAPE = {0: (16, 1, 1, 0), 1: (16, 1, 1, 1), 2: (16, 16, 1, 0), 3: (16, 16, 1, 1),
         4: (16, 16, 1, 0), 5: (16, 16, 1, 0), 0x20: (8, 16, 16, 0), 0x21: (8, 16, 16, 0),
         0x22: (16, 16, 8, 0), 0x23: (8, 1, 1, 0)}
SHAPE.update((o, (16, 16, 16, 0)) for o in range(0x10, 0x1a))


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
    if cond and not check(base, [], [z3.Not(claim)]):
        return "proved"
    return "REFUTED" if check(base, cond, [z3.Not(claim)]) else "proved"


class St:
    """regs: 64-bit terms. locs: named pre-state memory (addr, bytes, term).
    writes: ordered log of (addr, bytes, term or 0 for a zero fill)."""

    def __init__(s, code, regs, base, locs):
        s.code, s.regs, s.base, s.locs = code, regs, base, locs
        s.cond, s.cf, s.zf = [], None, None
        s.rip, s.steps, s.writes, s.reads = None, 0, [], []

    def fork(s):
        t = St(s.code, dict(s.regs), s.base, s.locs)
        t.cond, t.cf, t.zf, t.rip, t.steps = list(s.cond), s.cf, s.zf, s.rip, s.steps
        t.writes, t.reads = list(s.writes), list(s.reads)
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
        s.reads.append((a, n, list(s.cond)))
        if z3.is_bv_value(a):
            v = a.as_long()
            if CB <= v and v + n <= CB + len(s.code):
                return BV(int.from_bytes(s.code[v - CB:v - CB + n], "little"), 8 * n)
        for wa, wn, wv in reversed(s.writes):
            apart = z3.Or(z3.And(z3.ULE(a, a + n), z3.ULE(a + n, wa)),
                          z3.And(z3.ULE(wa, wa + wn), z3.ULE(wa + wn, a)))
            if not check(s.base, s.cond, [z3.Not(apart)]):
                continue                      # proved not to overlap
            if wn == n and not check(s.base, s.cond, [a != wa]):
                return wv if not isinstance(wv, int) else BV(0, 8 * n)
            raise ToolFailure("read may partly overlap an earlier write")
        for la, ln, lv in s.locs:
            if ln == n and not check(s.base, s.cond, [a != la]):
                return lv
        raise ToolFailure("read matches no named location: %s (%d bytes)" % (a, n))

    def rd(s, i, o):
        if o.type == X86_OP_REG: return s.rreg(i.reg_name(o.reg))
        if o.type == X86_OP_IMM: return BV(o.imm & (2**(8 * o.size) - 1), 8 * o.size)
        return s.rmem(s.addr(i, o.mem), o.size)

    def wr(s, i, o, v):
        if o.type == X86_OP_REG: s.wreg(i.reg_name(o.reg), v)
        else: s.writes.append((s.addr(i, o.mem), o.size, z3.simplify(v)))

    def flag(s, which):
        f = s.cf if which == "c" else s.zf
        if f is None:
            raise ToolFailure("flag used but not modelled")
        return f


CC = {"ae": lambda s: z3.Not(s.flag("c")), "b": lambda s: s.flag("c"),
      "e": lambda s: s.flag("z"), "ne": lambda s: z3.Not(s.flag("z")),
      "a": lambda s: z3.And(z3.Not(s.flag("c")), z3.Not(s.flag("z"))),
      "be": lambda s: z3.Or(s.flag("c"), s.flag("z"))}


def run(st, start, ends, limit=120):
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
            if m == "ret":
                done.append(("ret", s)); break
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
            elif m == "inc":
                r = z3.simplify(s.rd(i, ops[0]) + 1)      # CF unchanged
                s.zf = r == 0
                s.wr(i, ops[0], r)
            elif m in ("shl", "shr"):
                a, c = s.rd(i, ops[0]), s.rd(i, ops[1])
                c = z3.ZeroExt(a.size() - 8, c & (63 if a.size() == 64 else 31))
                s.wr(i, ops[0], a << c if m == "shl" else z3.LShR(a, c))
                s.cf = s.zf = None
            elif m == "bsf" and ops[0].size == 8:
                src = s.rd(i, ops[1])
                if proved(s.base, s.cond, src != 0) != "proved":
                    raise ToolFailure("bsf source may be zero")
                r = BV(63, 64)
                for bit in range(62, -1, -1):
                    r = z3.If(z3.Extract(bit, bit, src) == 1, BV(bit, 64), r)
                s.wr(i, ops[0], r)
                s.cf = s.zf = None
            elif m in ("sete", "setb"):
                s.wr(i, ops[0], z3.If(s.flag("z" if m == "sete" else "c"), BV(1, 8), BV(0, 8)))
            elif m.startswith("cmov") and m[4:] in CC:
                s.wr(i, ops[0], z3.If(CC[m[4:]](s), s.rd(i, ops[1]), s.rd(i, ops[0])))
            elif m == "rep stosq":
                cnt, val, dst = (z3.simplify(s.regs[r]) for r in ("rcx", "rax", "rdi"))
                if not z3.is_bv_value(cnt) or cnt.as_long() > 4096:
                    raise ToolFailure("rep count not a small constant")
                if proved(s.base, s.cond, val == 0) != "proved":
                    raise ToolFailure("rep stosq of a nonzero value is not modelled")
                n = 8 * cnt.as_long()          # direction flag clear, per spec/abi.md
                s.writes.append((dst, n, 0))
                s.regs["rdi"], s.regs["rcx"] = z3.simplify(dst + n), BV(0, 64)
            elif m == "jmp":
                t = BV(ops[0].imm, 64) if ops[0].type == X86_OP_IMM else z3.simplify(s.rd(i, ops[0]))
                if not z3.is_bv_value(t):
                    raise ToolFailure("jump target not a constant")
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


# ------------------------------------------------------------ shared pieces
def sym_regs():
    r = dict((n, z3.BitVec("init_" + n, 64)) for n in R64)
    r["r9"] = BV(MB, 64)
    return r


def stack_base(regs):
    """spec/abi.md: stack and mailbox are disjoint, nonwrapping ranges. The
    kernel may touch [rsp, rsp+40) (return address and home space)."""
    sp = regs["rsp"]
    return [z3.ULE(sp, sp + 40), z3.Or(z3.ULE(sp + 40, MB), z3.UGE(sp, MB + 16384)),
            z3.ULE(sp + 40, BV(2**63, 64))]


def addr_of(code, pred, what):
    hits = [i.address for i in md.disasm(code[:SYM["code_end"]], CB) if pred(i)]
    if len(hits) != 1:
        raise ToolFailure("%s not found uniquely" % what)
    return hits[0]


def landmarks(code):
    vdiag, vfast = CB + SYM["vdiag"], CB + SYM["vfast"]
    loop_exit = addr_of(code, lambda i: i.mnemonic == "jb" and i.operands[0].imm == vdiag,
                        "validator loop exit")
    setup = addr_of(code, lambda i: i.mnemonic == "lea" and i.op_str == "r10, [r9 + 0x20]", "setup")
    je = addr_of(code, lambda i: i.mnemonic == "jb" and i.operands[0].imm == vdiag, "x")
    # the instruction after `jb vdiag`
    nxt = next(md.disasm(code[je - CB:je - CB + 15], je)).size + je
    return dict(vdiag=vdiag, vfast=vfast, vdone=nxt, setup=setup, vfail=CB + SYM["vfail"])


def mailbox_effect(s, pre):
    """Fold the write log into final mailbox bytes. pre: {offset: BV8 term}
    for bytes whose prior value is known; others are 'unknown-old'. Returns
    {offset: term} for every mailbox byte written, and the stack writes.
    Every write must be at a constant mailbox address or proved off-mailbox."""
    final, stack = {}, []
    for a, n, v in s.writes:
        a = z3.simplify(a)
        if z3.is_bv_value(a):
            o = a.as_long() - MB
            if not (0 <= o and o + n <= 16384):
                raise ToolFailure("constant write outside the mailbox")
            for k in range(n):
                final[o + k] = BV(0, 8) if isinstance(v, int) else z3.simplify(z3.Extract(8 * k + 7, 8 * k, v))
        else:
            off = z3.Or(z3.ULE(a + n, MB), z3.UGE(a, MB + 16384))
            if proved(s.base, s.cond, z3.And(off, z3.ULE(a, a + n))) != "proved":
                raise ToolFailure("symbolic write not proved off the mailbox")
            stack.append((a, n, v))
    return final, stack


def result_claim(final, pre, status, offset, spent, value):
    """The 288 result bytes equal spec/0.md's encoding; scratch 32..191 is
    zero; and nothing outside result bytes 0..287 was written."""
    want = z3.Concat(BV(0, 64), value, BV(0, 32), spent, offset, status)   # bytes 31..0
    parts = []
    for o in range(288):
        got = final.get(o, pre.get(o))
        if got is None:
            raise ToolFailure("result byte %d has no known value" % o)
        exp = z3.Extract(8 * o + 7, 8 * o, want) if o < 32 else BV(0, 8)
        parts.append(got == exp)
    if any(o >= 288 for o in final):
        return z3.BoolVal(False)
    return z3.And(*parts)


def restored(s, saved):
    return z3.And(*[s.regs[r] == v for r, v in saved.items()])


def u32(t):
    return z3.simplify(z3.Extract(31, 0, t))


# ------------------------------------------------------------ E: exits
def exit_state(code, i_max):
    regs = sym_regs()
    i = z3.BitVec("cell_index", 64)
    base = stack_base(regs) + [z3.ULE(i, i_max)]
    sv = dict((r, z3.BitVec("saved_" + r, 64)) for r in ("rbx", "rsi", "rdi", "rbp"))
    sp = regs["rsp"]
    bud = z3.BitVec("budget", 32)
    locs = [(sp + 8, 8, sv["rbx"]), (sp + 16, 8, sv["rsi"]), (sp + 24, 8, sv["rdi"]),
            (sp + 32, 8, sv["rbp"]), (BV(MB + 504, 64), 4, bud)]
    regs["rbp"] = BV(CELLS, 64)
    # result bytes outside the scratch are zero since entry (lemma H) and no
    # step writes them (exp4 B); scratch bytes 32..175 and the limit slots are arbitrary
    pre = dict((o, BV(0, 8)) for o in list(range(32)) + list(range(192, 288)))
    return St(code, regs, base, locs), i, sv, bud, pre


def prop_exit(code, which):
    out, paths = [], []
    if which == "vfail":
        st, i, sv, bud, pre = exit_state(code, 1024)
        stat, off = z3.BitVecs("status offset", 32)
        st.regs["r10"] = z3.Concat(z3.BitVec("hi10", 32), stat)
        st.regs["r11"] = z3.Concat(z3.BitVec("hi11", 32), off)
        exp = lambda s: [(z3.BoolVal(True), stat, off, BV(0, 32), BV(0, 64))]
    elif which == "trapc":            # r8 already advanced past trapping cell i
        st, i, sv, bud, pre = exit_state(code, 1023)
        code8 = z3.BitVec("trap", 8)
        st.regs["rcx"] = z3.Concat(z3.BitVec("hic", 56), code8)
        st.regs["r8"] = CELLS + 8 * i + 8
        st.base += [z3.UGE(code8, 33), z3.ULE(code8, 37)]
        exp = lambda s: [(z3.BoolVal(True), z3.ZeroExt(24, code8), u32(16 + 8 * i),
                          u32(i + 1), BV(0, 64))]
    elif which == "xspent":           # from the return handler
        st, i, sv, bud, pre = exit_state(code, 1023)
        val = z3.BitVec("value", 64)
        st.regs["rdx"] = val
        st.regs["rcx"] = z3.Concat(z3.BitVec("hic", 32), BV(0, 32))
        st.regs["r11"] = z3.Concat(z3.BitVec("hi11", 32), BV(NONE, 32))
        st.regs["r8"] = CELLS + 8 * i + 8
        exp = lambda s: [(z3.BoolVal(True), BV(0, 32), BV(NONE, 32), u32(i + 1), val)]
    elif which == "tlimit":           # r8 at cell i, not advanced
        st, i, sv, bud, pre = exit_state(code, 1024)
        st.regs["r8"] = CELLS + 8 * i
        hit = u32(i) == bud
        exp = lambda s: [(hit, BV(32, 32), u32(16 + 8 * i), u32(i), BV(0, 64)),
                         (z3.Not(hit), BV(9, 32), u32(16 + 8 * i), BV(0, 32), BV(0, 64))]
    elif which == "fault0":
        st, i, sv, bud, pre = exit_state(code, 1024)
        st.regs["r8"] = CELLS + 8 * i
        exp = lambda s: [(z3.BoolVal(True), BV(9, 32), u32(16 + 8 * i), BV(0, 32), BV(0, 64))]
    if not check(st.base, []):
        raise ToolFailure("assumptions unsatisfiable")
    for name, s in run(st, CB + SYM[which], {}):
        paths.append(name)
        if name != "ret":
            out.append("REFUTED"); continue
        final, stack = mailbox_effect(s, pre)
        if stack:
            out.append("REFUTED"); continue
        cases = [z3.And(c, result_claim(final, pre, a, b, d, e)) for c, a, b, d, e in exp(s)]
        out.append(proved(s.base, s.cond, z3.And(z3.Or(*cases), restored(s, sv),
                                                  s.regs["r9"] == MB)))
        for a, n, cond in s.reads:             # reads: mailbox, the four home slots, or code
            a = z3.simplify(a)
            if z3.is_bv_value(a) and CB <= a.as_long() < CB + len(code):
                continue
            sp = st.regs["rsp"]
            ok = z3.Or(z3.And(z3.UGE(a, MB), z3.ULE(a + n, MB + 16384)),
                       z3.And(z3.UGE(a, sp + 8), z3.ULE(a + n, sp + 40)))
            out.append(proved(s.base, cond, ok))
    return paths, out


# ------------------------------------------------------------ H: entry + header
def header_model(ilen, magic, ver, prof, flags, N, L, O, pad):
    """spec/0.md ordered validation, header part: (code, offset), (0, 0) = ok.
    emperor_spec_crosscheck.py compares this transcription with the oracle."""
    n32 = z3.ZeroExt(16, N)
    rules = [(z3.Or(z3.ULT(ilen, 16), z3.UGT(ilen, 8208)), 1, 0), (magic != 0x1a5243a7, 2, 0),
             (ver != 1, 3, 4), (prof != 0, 4, 5), (flags != 0, 5, 6), (pad != 0, 5, 14),
             (z3.Or(N == 0, z3.UGT(N, 1024), 16 + 8 * n32 != ilen), 6, 8),
             (z3.UGT(L, 256), 7, 10), (O != 0, 8, 12)]
    mcode, moff = BV(0, 32), BV(0, 32)
    for c, cd, of in reversed(rules):
        mcode, moff = z3.If(c, BV(cd, 32), mcode), z3.If(c, BV(of, 32), moff)
    return mcode, moff


def prop_header(code):
    regs = sym_regs()
    regs["rcx"] = BV(MB, 64)
    del regs["r9"]; regs["r9"] = z3.BitVec("init_r9", 64)
    base = stack_base(regs)
    ilen = z3.BitVec("image_len", 32)
    magic = z3.BitVec("magic", 32)
    ver, prof = z3.BitVecs("version profile", 8)
    flags, N, L, O, pad = z3.BitVecs("flags N L O pad", 16)
    H = MB + 1024
    locs = [(BV(MB + 496, 64), 4, ilen), (BV(H, 64), 4, magic), (BV(H + 4, 64), 1, ver),
            (BV(H + 5, 64), 1, prof), (BV(H + 6, 64), 2, flags), (BV(H + 8, 64), 2, N),
            (BV(H + 10, 64), 2, L), (BV(H + 12, 64), 2, O), (BV(H + 14, 64), 2, pad)]
    st = St(code, regs, base, locs)
    s0 = dict(regs)
    lm = landmarks(code)
    mcode, moff = header_model(ilen, magic, ver, prof, flags, N, L, O, pad)
    out, paths = [], []
    ends = {lm["vfail"]: "vfail", lm["vfast"]: "vfast", lm["vdiag"]: "vdiag"}
    for name, s in run(st, CB, ends):
        paths.append(name)
        final, stack = mailbox_effect(s, {})
        zeroed = set(range(288)) | set(range(10240, 16384))
        sp = s0["rsp"]
        want_stack = [(sp + 8, s0["rbx"]), (sp + 16, s0["rsi"]), (sp + 24, s0["rdi"]), (sp + 32, s0["rbp"])]
        eff = [set(final) == zeroed, len(stack) == 4]
        if not all(eff):
            out.append("REFUTED"); continue
        claim = [final[o] == 0 for o in sorted(final)]
        claim += [z3.And(a == wa, v == wv) for (a, n, v), (wa, wv) in zip(stack, want_stack)]
        claim += [s.regs["r9"] == MB]
        if name == "vfail":
            claim += [mcode != 0, u32(s.regs["r10"]) == mcode, u32(s.regs["r11"]) == moff]
        else:
            end = CELLS + 8 * z3.ZeroExt(48, N)
            claim += [mcode == 0, s.regs["rbp"] == CELLS, s.regs["rsi"] == end,
                      s.regs["rdi"] == CB + SYM["vtab"]]
            if name == "vfast":   # at least two cells; r8 points at the last one
                claim += [s.regs["r8"] == end - 8, z3.UGE(N, 2)]
            else:                 # exactly one cell goes straight to the slow path
                claim += [N == 1]
        out.append(proved(s.base, s.cond, z3.And(*claim)))
    return paths, out


# ------------------------------------------------------------ V, Q: one cell
def cell_model(op, x, y, z, k, last):
    """spec/0.md per-cell rule -> (code, field index) with code 0 for ok."""
    if op not in SHAPE:
        return BV(9, 32), BV(0, 32)
    lx, ly, lz, kfree = SHAPE[op]
    bad = [(z3.UGE(x, lx), 1), (z3.UGE(y, ly), 2), (z3.UGE(z, lz), 3)]
    if not kfree: bad.append((k != 0, 4))
    cd, fi = BV(0, 32), BV(0, 32)
    for c, f in reversed(bad):
        cd, fi = z3.If(c, BV(11, 32), cd), z3.If(c, BV(f, 32), fi)
    place = last if op == 0 else z3.Not(last)        # return iff last
    return z3.If(place, cd, BV(10, 32)), z3.If(place, fi, BV(0, 32))


def cell_state(code, op):
    regs = sym_regs()
    i, n = z3.BitVecs("cell_index cell_count", 64)
    x, y, z = z3.BitVecs("x y z", 8)
    k = z3.BitVec("k", 32)
    base = [z3.UGE(n, 1), z3.ULE(n, 1024), z3.ULT(i, n)]
    regs.update(rbp=CELLS + 8 * i, rsi=CELLS + 8 * n, rdi=BV(CB + SYM["vtab"], 64))
    locs = [(CELLS + 8 * i, 8, z3.Concat(k, z, y, x, BV(op, 8)))]
    return St(code, regs, base, locs), (i, n, x, y, z, k)


def prop_cell_slow(code, op):
    st, (i, n, x, y, z, k) = cell_state(code, op)
    s0, lm = dict(st.regs), landmarks(code)
    last = i == n - 1
    mcode, mfield = cell_model(op, x, y, z, k, last)
    out, paths = [], []
    for name, s in run(st, lm["vdiag"], {lm["vfail"]: "vfail", lm["vdiag"]: "vdiag", lm["vdone"]: "vdone"}):
        paths.append(name)
        keep = z3.And(*[s.regs[r] == s0[r] for r in ("rsi", "rdi", "r9")])
        if s.writes:
            out.append("REFUTED"); continue
        if name == "vfail":
            claim = z3.And(mcode != 0, u32(s.regs["r10"]) == mcode,
                           u32(s.regs["r11"]) == u32(16 + 8 * i) + mfield)
        elif name == "vdiag":
            claim = z3.And(mcode == 0, z3.Not(last), s.regs["rbp"] == s0["rbp"] + 8, keep)
        else:
            claim = z3.And(mcode == 0, last, keep)
        out.append(proved(s.base, s.cond, claim))
    return paths, out


def prop_cell_fast(code, op):
    st, (i, n, x, y, z, k) = cell_state(code, op)
    st.base.append(z3.ULT(i, n - 1))                 # fast loop only sees nonfinal cells
    st.regs["r8"] = CELLS + 8 * n - 8
    s0, lm = dict(st.regs), landmarks(code)
    mcode, _ = cell_model(op, x, y, z, k, z3.BoolVal(False))
    out, paths = [], []
    for name, s in run(st, lm["vfast"], {lm["vfast"]: "vfast", lm["vdiag"]: "vdiag"}):
        paths.append(name)
        keep = z3.And(*[s.regs[r] == s0[r] for r in ("rsi", "rdi", "r9", "r8")])
        if s.writes:
            out.append("REFUTED"); continue
        same, adv = s.regs["rbp"] == s0["rbp"], s.regs["rbp"] == s0["rbp"] + 8
        if name == "vfast":      # accepted and more nonfinal cells remain
            claim = z3.And(adv, mcode == 0, z3.ULT(i + 1, n - 1), keep)
        else:                    # handed to the slow path: same cell, or accepted and now at the last
            claim = z3.And(z3.Or(same, z3.And(adv, mcode == 0, i + 1 == n - 1)), keep)
        out.append(proved(s.base, s.cond, claim))
    return paths, out


# ------------------------------------------------------------ T: tail checks
def prop_tail(code):
    regs = sym_regs()
    lm = landmarks(code)
    L = z3.BitVec("L", 16)
    inlen, bud = z3.BitVecs("input_len budget", 32)
    locs = [(BV(MB + 1034, 64), 2, L), (BV(MB + 500, 64), 4, inlen), (BV(MB + 504, 64), 4, bud)]
    st = St(code, regs, [], locs)
    mism = inlen != z3.ZeroExt(16, L)
    over = z3.UGT(bud, 1048576)
    out, paths = [], []
    for name, s in run(st, lm["vdone"], {lm["vfail"]: "vfail", lm["setup"]: "setup"}):
        paths.append(name)
        if s.writes:
            out.append("REFUTED"); continue
        if name == "vfail":
            claim = z3.Or(z3.And(mism, u32(s.regs["r10"]) == 12, u32(s.regs["r11"]) == 10),
                          z3.And(z3.Not(mism), over, u32(s.regs["r10"]) == 13,
                                 u32(s.regs["r11"]) == NONE))
        else:
            claim = z3.And(z3.Not(mism), z3.Not(over), s.regs["rbp"] == CELLS)
        out.append(proved(s.base, s.cond, z3.And(claim, s.regs["r9"] == MB)))
    return paths, out


# ------------------------------------------------------------ driver
def verdict(fn, *args):
    try:
        paths, out = fn(*args)
    except ToolFailure as e:
        return [], ["TOOL FAILURE: %s" % e], False
    except Exception as e:
        return [], ["TOOL CRASH: %s: %s" % (type(e).__name__, e)], False
    ok = len(paths) > 0 and len(out) >= len(paths) and all(o == "proved" for o in out)
    return paths, out, ok


EXITS = ("vfail", "trapc", "xspent", "tlimit", "fault0")


def all_props(code):
    """(group, key, function, args) for every property instance."""
    items = [("H", "entry_header", prop_header, (code,)), ("T", "tail", prop_tail, (code,))]
    items += [("E", w, prop_exit, (code, w)) for w in EXITS]
    items += [("V", "%02x" % op, prop_cell_slow, (code, op)) for op in range(256)]
    items += [("Q", "%02x" % op, prop_cell_fast, (code, op)) for op in range(256)]
    return items


def full():
    t0 = time.time()
    res = {}
    for group, key, fn, args in all_props(ORIG):
        paths, out, ok = verdict(fn, *args)
        res.setdefault(group, {})[key] = {
            "paths": paths, "obligations": len(out), "ok": ok,
            "not_proved": [o for o in out if o != "proved"]}
        if group in "HTE" or not ok:
            print("%s %-13s paths %-40s %3d obligations %s" % (
                group, key, ",".join(paths)[:40], len(out),
                "proved" if ok else [o for o in out if o != "proved"][:3]))
    summary = {}
    for group, items in res.items():       # counts come from the data, not from prose
        summary[group] = {"instances": len(items), "ok": sum(v["ok"] for v in items.values()),
                          "paths": sum(len(v["paths"]) for v in items.values()),
                          "obligations": sum(v["obligations"] for v in items.values())}
        print("%s: %d of %d instances proved, %d paths, %d obligations" % (
            group, summary[group]["ok"], summary[group]["instances"],
            summary[group]["paths"], summary[group]["obligations"]))
    res["summary"], res["seconds"] = summary, round(time.time() - t0)
    res["defined_opcodes"] = len(SHAPE)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    k = 1                                   # never overwrite an earlier run
    while os.path.exists(os.path.join(HERE, "results", "symcheck3_run%d.json" % k)):
        k += 1
    with open(os.path.join(HERE, "results", "symcheck3_run%d.json" % k), "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    bad = sum(s["instances"] - s["ok"] for s in summary.values())
    print("instances not proved:", bad, "seconds:", res["seconds"])
    return 1 if bad else 0


def mutate(n, seed):
    """Flip one bit anywhere in the code outside the dispatch/handler range
    that exp4 already mutated, and rerun H, T, E and the V/Q instances for
    eight representative opcode bytes."""
    rng = random.Random(seed)
    span = [o for o in range(SYM["code_end"]) if not SYM["store"] <= o < SYM["h_bad"]
            and not SYM["jtab"] <= o < SYM["jtab_end"]]
    reps = (0x00, 0x01, 0x03, 0x10, 0x22, 0x23, 0x24, 0xff)
    tally, accepted = {"refuted": 0, "tool_failure_only": 0, "accepted": 0}, []
    for _ in range(n):
        off, bit = rng.choice(span), rng.randrange(8)
        code = bytearray(ORIG); code[off] ^= 1 << bit; code = bytes(code)
        ref = fail = False
        for group, key, fn, args in all_props(code):
            if group in "VQ" and int(key, 16) not in reps:
                continue
            paths, out, ok = verdict(fn, *args)
            ref |= "REFUTED" in out
            fail |= any(o.startswith("TOOL") for o in out)
            if ref: break
        kind = "refuted" if ref else ("tool_failure_only" if fail else "accepted")
        tally[kind] += 1
        if kind == "accepted":
            near = max((v, s) for s, v in SYM.items() if v <= off)
            accepted.append({"byte": off, "bit": bit, "symbol": near[1], "delta": off - near[0]})
    print(tally)
    for a in accepted: print("   accepted", a)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "mutate3_%d_%d.json" % (n, seed)), "w") as f:
        json.dump({"tally": tally, "accepted": accepted, "mutants": n}, f, indent=1, sort_keys=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["mutate"]:
        mutate(int(sys.argv[2]), int(sys.argv[3]))
    else:
        sys.exit(full())
