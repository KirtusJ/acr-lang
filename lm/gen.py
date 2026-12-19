"""Generate the three Emperor images of the language model and the host manifest.

hash.emp  bookkeeping at a byte or nibble boundary and the eight context hashes
slot.emp  choice of a table slot for each context and the match lookup
bit.emp   one predicted bit: mixing, coding and every parameter update

The host is a memory. It fetches the words an image asked for, runs the image, stores the
words it returns and passes 56 bytes of carry to the next image. It performs no model arithmetic.
"""
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from control import cell as c, image  # noqa: E402

N, NIN, SETS, STATES = 8, 10, 3, 1024
KNOT = [1, 2, 4, 6, 10, 17, 27, 45, 73, 120, 194, 311, 488, 748, 1102, 1546, 2048,
        2550, 2994, 3348, 3608, 3785, 3902, 3976, 4023, 4051, 4069, 4079, 4086, 4090, 4092, 4094, 4095]
M32 = 0xffffffff
KMIX = 0x9E3779B1
WEYL = 0x9E3779B1
PAR = dict(lr=10, lr2=2, sh=20, nlim=1023, dmax=2048, winit=1228, w2init=1365, apm_rate=7, mlim=1023)
C = 56
IN_C = 5
# carry: byte fields, then 32-bit fields
FB = dict(mode=0, c0=1, node=2, bp=3, pred=4, mlen=5, inword=6, fin=7)
F4 = dict(c4=8, c8=12, word=16, word1=20, pos=24, mptr=28, rem=32, rem2=36, x1=40, x2=44, x=48)
Z, ONE = 0, 1


def layout(slog, mtlog, hist):
    if not 1 <= slog <= 27 or not 1 <= mtlog <= 29 or not 0 <= hist <= (128 << 20) + 1:
        raise ValueError("table or history size outside RoBird bounds")
    at = 0
    lay = {}

    def take(name, n):
        nonlocal at
        lay[name] = at
        at += n
    take("slot", 16 << slog)
    take("sm", N * STATES * 2)
    take("msm", 64 * 2)
    take("w0", 256 * NIN)
    take("w1", 65 * NIN)
    take("w2", 256 * NIN)
    take("wf", 256 * SETS)
    take("apm", 65536 * 17)
    take("apm2", (1 << 22) * 17)
    take("mt", 2 << mtlog)
    take("hist", hist)
    lay["words"] = at
    return lay


class B:
    """A list of cells with one method per opcode."""

    def __init__(self):
        self.p = []

    def raw(self, op, x=0, y=0, z=0, k=0):
        self.p.append(c(op, x, y, z, k))

    def li(self, r, v):
        assert 0 <= v < 1 << 64, v
        self.raw(1, r, k=v & M32)
        if v >> 32:
            self.raw(3, r, r, k=v >> 32)

    def mov(self, d, a): self.raw(2, d, a)
    def in1(self, d, i): self.raw(4, d, i)
    def in8(self, d, i): self.raw(5, d, i)
    def add(self, d, a, b): self.raw(0x10, d, a, b)
    def sub(self, d, a, b): self.raw(0x11, d, a, b)
    def mul(self, d, a, b): self.raw(0x12, d, a, b)
    def div(self, d, a, b): self.raw(0x13, d, a, b)
    def and_(self, d, a, b): self.raw(0x15, d, a, b)
    def or_(self, d, a, b): self.raw(0x16, d, a, b)
    def xor(self, d, a, b): self.raw(0x17, d, a, b)
    def shl(self, d, a, b): self.raw(0x18, d, a, b)
    def shr(self, d, a, b): self.raw(0x19, d, a, b)
    def eq(self, b, x, y): self.raw(0x20, b, x, y)
    def lt(self, b, x, y): self.raw(0x21, b, x, y)
    def cmov(self, d, a, b): self.raw(0x22, d, a, b)
    def IF(self, b): self.raw(0x30, b)
    def ELSE(self): self.raw(0x31)
    def END(self): self.raw(0x32)
    def REP(self, r, limit): self.raw(0x33, 0, r, 0, limit)
    def DONE(self): self.raw(0x32, 1)
    def rd1(self, d, a): self.raw(0x40, d, a)
    def rd8(self, d, a): self.raw(0x41, d, a)
    def wr1(self, v, a): self.raw(0x42, v, a)
    def wr8(self, v, a): self.raw(0x43, v, a)
    def out1(self, v, a): self.raw(0x44, v, a)
    def out8(self, v, a): self.raw(0x45, v, a)
    def ret(self, r): self.raw(0, r)

    # conveniences that take an immediate through a temporary register
    def ini(self, d, off, t):
        self.li(t, off)
        self.in8(d, t)

    def outi(self, v, off, t):
        self.li(t, off)
        self.out8(v, t)

    def lds(self, d, addr, t=None):
        self.li(d if t is None else t, addr)
        self.rd8(d, d if t is None else t)

    def sts(self, v, addr, t):
        self.li(t, addr)
        self.wr8(v, t)

    def mix(self, d, a, m32, km, t):
        """d = (((a & M32) * KMIX) >> 15) & M32"""
        self.and_(d, a, m32)
        self.mul(d, d, km)
        self.li(t, 15)
        self.shr(d, d, t)
        self.and_(d, d, m32)

    def knots(self, t, ta):
        for g in range(9):
            word = sum(KNOT[4 * g + j] << (16 * j) for j in range(4) if 4 * g + j < 33)
            self.li(t, word)
            self.li(ta, 8 * g)
            self.wr8(t, ta)


def peek4(b, d, t, ta):
    """d = four stream bytes, most significant first"""
    b.li(d, 0)
    for i in range(4):
        b.li(t, 8)
        b.shl(d, d, t)
        b.li(ta, 1 + i)
        b.in1(t, ta)
        b.or_(d, d, t)


def bit_request(b, off, c0, bp, pred, mlen, c4, node, t1, t2, t3, c1, ta):
    """Ten request bytes for the next bit image: node, match entry, c0, match set, c1, two refinement rows."""
    b.li(ta, 255)
    b.and_(c1, c4, ta)
    # live = mlen > 0 and ((pred | 256) >> (8 - bp)) == c0
    b.li(t1, 256)
    b.or_(t1, pred, t1)
    b.li(t2, 8)
    b.sub(t2, t2, bp)
    b.shr(t1, t1, t2)
    b.eq(0, t1, c0)
    b.lt(1, Z, mlen)
    b.li(t3, 0)                       # t3 = live
    b.IF(1)
    b.cmov(t3, ONE, 0)
    b.END()
    b.li(t1, 7)
    b.sub(t1, t1, bp)
    b.shr(t1, pred, t1)
    b.and_(t1, t1, ONE)               # expected bit
    b.mov(t2, mlen)
    b.li(ta, 31)
    b.lt(0, ta, mlen)
    b.cmov(t2, ta, 0)                 # min(mlen, 31)
    b.add(t2, t2, t2)
    b.add(t2, t2, t1)                 # index
    b.mul(t2, t2, t3)                 # zero when not live
    b.add(t1, t2, ONE)
    b.mul(t1, t1, t3)                 # match set, zero when not live
    # compose node | midx<<8 | c0<<16 | msel<<24 | c1<<32 | (c0 | c1<<8)<<40
    b.li(ta, 8)
    b.shl(t2, t2, ta)
    b.or_(t2, t2, node)
    b.li(ta, 16)
    b.shl(t3, c0, ta)
    b.or_(t2, t2, t3)
    b.li(ta, 24)
    b.shl(t1, t1, ta)
    b.or_(t2, t2, t1)
    b.li(ta, 32)
    b.shl(t3, c1, ta)
    b.or_(t2, t2, t3)
    b.li(ta, 40)
    b.shl(t3, c0, ta)
    b.or_(t2, t2, t3)
    b.li(ta, 48)
    b.shl(t3, c1, ta)
    b.or_(t2, t2, t3)
    b.outi(t2, off, ta)
    b.li(t1, 0xffffff)
    b.and_(t1, c4, t1)
    b.li(ta, 8)
    b.shl(t1, t1, ta)
    b.or_(t1, t1, c0)
    b.li(t2, M32)
    b.li(t3, KMIX)
    b.mix(t1, t1, t2, t3, ta)
    b.li(ta, 10)
    b.shr(t1, t1, ta)
    b.outi(t1, off + 7, ta)


# ---------------------------------------------------------------------------------------------
# hash.emp
H_L, H_XW, H_REQ, H_C = 64, 8, 15, 55
H_O = H_C + C + 8


def gen_hash(lay, slog, mtlog):
    b = B()
    R_M32, R_KM, TA = 2, 3, 15
    V = {name: 1024 + 8 * i for i, name in enumerate(list(FB) + list(F4) + ["cons", "emitn", "emitv", "next"])}

    def ld(r, name):
        b.li(TA, V[name])
        b.rd8(r, TA)

    def sv(r, name):
        b.li(TA, V[name])
        b.wr8(r, TA)

    b.li(ONE, 1)
    b.li(R_M32, M32)
    b.li(R_KM, KMIX)
    for name, off in FB.items():
        b.li(TA, IN_C + off)
        b.in1(4, TA)
        sv(4, name)
    for name, off in F4.items():
        b.li(TA, IN_C + off)
        b.in8(4, TA)
        b.and_(4, 4, R_M32)
        sv(4, name)
    sv(ONE, "next")
    ld(6, "bp")
    b.li(4, 8)
    b.eq(0, 6, 4)
    b.IF(0)
    # ---- a byte has just been completed
    ld(4, "c0")                       # the byte
    ld(5, "pos")
    b.li(7, lay["hist"])
    b.add(7, 7, 5)
    b.outi(7, H_XW + 1, TA)
    b.outi(4, H_XW + 5, TA)
    b.li(TA, H_XW)
    b.out1(ONE, TA)
    b.add(5, 5, ONE)
    sv(5, "pos")
    ld(7, "mode")
    b.eq(1, 7, ONE)
    b.IF(1)                           # decoding: the byte is the output
    b.li(7, 24)
    b.shl(7, 4, 7)
    sv(7, "emitv")
    sv(ONE, "emitn")
    b.END()
    ld(7, "c4")
    ld(8, "c8")
    b.li(9, 8)
    b.shl(8, 8, 9)
    b.li(10, 24)
    b.shr(10, 7, 10)
    b.or_(8, 8, 10)
    b.and_(8, 8, R_M32)
    sv(8, "c8")
    b.shl(7, 7, 9)
    b.or_(7, 7, 4)
    b.and_(7, 7, R_M32)
    sv(7, "c4")
    # letter class: A-Z, a-z or 128 and above. r9 = lowercase form, r10 = is a letter
    b.mov(9, 4)
    b.li(10, 0)
    b.li(11, 191)
    b.add(11, 4, 11)
    b.li(12, 255)
    b.and_(11, 11, 12)
    b.li(12, 26)
    b.lt(1, 11, 12)                   # upper case
    b.li(13, 32)
    b.add(13, 4, 13)
    b.cmov(9, 13, 1)
    b.cmov(10, ONE, 1)
    b.li(11, 159)
    b.add(11, 4, 11)
    b.li(13, 255)
    b.and_(11, 11, 13)
    b.lt(1, 11, 12)                   # lower case
    b.cmov(10, ONE, 1)
    b.li(11, 127)
    b.lt(1, 11, 4)
    b.cmov(10, ONE, 1)
    ld(7, "word")
    ld(8, "inword")
    b.eq(1, 10, ONE)
    b.IF(1)
    b.add(7, 7, 7)
    b.add(7, 7, 9)
    b.add(7, 7, ONE)
    b.mix(7, 7, R_M32, R_KM, 11)
    sv(7, "word")
    sv(ONE, "inword")
    b.ELSE()
    b.eq(2, 8, ONE)
    b.IF(2)
    sv(7, "word1")
    sv(Z, "word")
    sv(Z, "inword")
    b.END()
    b.END()
    # follow the match or drop it
    ld(7, "mlen")
    ld(8, "pred")
    ld(9, "mptr")
    b.lt(1, Z, 7)
    b.eq(2, 8, 4)
    b.li(10, 0)                       # new length
    b.IF(1)
    b.IF(2)
    b.add(10, 7, ONE)
    b.li(11, 255)
    b.lt(3, 11, 10)
    b.cmov(10, 11, 3)
    b.add(9, 9, ONE)
    b.END()
    b.END()
    sv(10, "mlen")
    sv(9, "mptr")
    ld(7, "rem")
    b.sub(7, 7, ONE)
    sv(7, "rem")
    sv(ONE, "c0")
    sv(Z, "bp")
    sv(ONE, "node")
    b.ELSE()
    b.eq(1, 6, Z)
    b.IF(1)
    # ---- first call
    sv(ONE, "c0")
    sv(ONE, "node")
    sv(R_M32, "x2")
    ld(7, "mode")
    b.eq(2, 7, ONE)
    b.IF(2)
    peek4(b, 8, 9, TA)
    sv(8, "x")
    b.li(9, 4)
    sv(9, "cons")
    b.END()
    b.ELSE()
    sv(ONE, "node")
    b.END()
    b.END()
    # ---- at a byte start with nothing left: switch from prompt to sampling, or finish
    ld(6, "bp")
    ld(7, "rem")
    b.eq(0, 6, Z)
    b.eq(1, 7, Z)
    b.IF(0)
    b.IF(1)
    ld(7, "mode")
    ld(8, "rem2")
    b.li(9, 2)
    b.eq(2, 7, 9)
    b.lt(3, Z, 8)
    b.li(10, 0)
    b.IF(2)
    b.cmov(10, ONE, 3)
    b.END()
    b.eq(2, 10, ONE)
    b.IF(2)
    sv(ONE, "mode")
    sv(8, "rem")
    sv(Z, "rem2")
    sv(Z, "x1")
    sv(R_M32, "x2")
    peek4(b, 8, 9, TA)
    sv(8, "x")
    b.li(9, 4)
    sv(9, "cons")
    b.ELSE()
    sv(ONE, "fin")
    b.eq(3, 7, Z)
    b.IF(3)                           # encoding: flush the four bytes of x1
    ld(8, "x1")
    sv(8, "emitv")
    b.li(9, 4)
    sv(9, "emitn")
    b.END()
    b.END()
    b.END()
    b.END()
    # ---- eight hashes for the nibble that starts now
    ld(4, "c4")
    ld(5, "c8")
    ld(6, "word")
    ld(7, "word1")
    ld(8, "c0")
    b.eq(0, 8, ONE)
    b.cmov(8, Z, 0)
    b.li(9, 0x2545F491)
    b.mul(8, 8, 9)                    # nibble term
    b.li(9, 0xffff)
    b.and_(9, 5, 9)                   # c8 & 0xffff
    masks = [0xff, 0xffff, 0xffffff, M32]
    pairs = [(None, 0), (None, 1), (None, 2), (4, None), (4, 9), (4, 5), (6, None), (6, 7)]
    for i in range(N):
        lo, hi = pairs[i]
        if lo is None:
            b.li(10, masks[hi])
            b.and_(10, 4, 10)
            hi = None
        else:
            b.mov(10, lo)
        b.li(11, ((i + 1) * 0x632BE5AB) & M32)
        b.xor(10, 10, 11)
        b.mix(10, 10, R_M32, R_KM, 11)
        if hi is not None:
            b.add(10, 10, hi)
        b.mix(10, 10, R_M32, R_KM, 11)
        b.add(10, 10, 8)
        b.mix(10, 10, R_M32, R_KM, 11)
        b.outi(10, H_REQ + 4 * i, TA)
    b.li(11, 0x7F4A7C15)
    b.xor(10, 4, 11)
    b.mix(10, 10, R_M32, R_KM, 11)
    b.add(10, 10, 9)
    b.mix(10, 10, R_M32, R_KM, 11)
    b.li(11, 32 - mtlog)
    b.shr(10, 10, 11)
    b.outi(10, H_REQ + 32, TA)
    ld(10, "mptr")
    b.outi(10, H_REQ + 36, TA)
    # ---- carry and header
    for name, off in FB.items():
        ld(4, name)
        b.li(TA, H_C + off)
        b.out1(4, TA)
    for name, off in F4.items():
        ld(4, name)
        b.outi(4, H_C + off, TA)
    ld(4, "next")
    ld(5, "cons")
    b.li(6, 8)
    b.shl(5, 5, 6)
    b.or_(4, 4, 5)
    ld(5, "emitn")
    b.li(6, 16)
    b.shl(5, 5, 6)
    b.or_(4, 4, 5)
    ld(5, "emitv")
    b.li(6, 32)
    b.shl(5, 5, 6)
    b.or_(4, 4, 5)
    b.out8(4, Z)
    b.ret(Z)
    return image(*b.p, size=H_L, output=H_O)


# ---------------------------------------------------------------------------------------------
# slot.emp
S_P, S_MT = 61, 61 + 12 * N
S_L = S_MT + 8
S_XW = 8
S_ZF = S_XW + 1 + 6 * N + 8
S_SR = S_ZF + 1 + 4 * N + 8
S_WB = S_SR + 4 * N
S_REQ = S_WB + 4
S_C = S_REQ + 10
S_O = S_C + C + 8


def gen_slot(lay, slog, mtlog):
    b = B()
    R_M16, R_M32, R_KM, P, SRP, NC, TA = 2, 3, 4, 5, 6, 9, 15
    XP, ZP = 1200, 1208               # scratch cursors for the two lists
    b.li(ONE, 1)
    b.li(R_M16, 0xffff)
    b.li(R_M32, M32)
    b.li(R_KM, KMIX)
    b.li(P, S_P)
    b.li(SRP, S_SR)
    b.li(7, S_XW + 1)
    b.sts(7, XP, TA)
    b.li(7, S_ZF + 1)
    b.sts(7, ZP, TA)
    b.li(7, N)
    b.REP(7, N)
    b.in8(10, P)
    b.and_(10, 10, R_M32)             # h
    b.li(11, 0x5bd1e995)
    b.xor(11, 10, 11)
    b.mix(11, 11, R_M32, R_KM, 12)
    b.li(12, 16)
    b.shr(11, 11, 12)
    b.or_(11, 11, ONE)                # check
    b.li(12, 32 - slog)
    b.shr(12, 10, 12)                 # slot index
    b.and_(13, 12, ONE)               # which half of the pair is preferred
    b.shr(12, 12, ONE)
    b.li(14, 32)
    b.mul(12, 12, 14)
    b.li(14, lay["slot"])
    b.add(12, 12, 14)                 # address of the lower slot
    b.li(14, 16)
    b.mul(14, 14, 13)
    b.add(7, 12, 14)                  # r7 = preferred slot a
    b.li(8, 16)
    b.add(8, 12, 8)
    b.sub(8, 8, 14)                   # r8 = the other slot b
    b.li(14, 4)
    b.add(14, P, 14)
    b.in8(10, 14)                     # four words: check, state of the lower, then of the upper
    b.li(12, 32)
    b.shr(14, 10, 12)
    b.and_(TA, 10, R_M32)
    b.shl(TA, TA, 12)
    b.or_(14, 14, TA)                 # halves exchanged
    b.eq(0, 13, ONE)
    b.cmov(10, 14, 0)                 # low half is now slot a
    b.and_(12, 10, R_M16)             # check of a
    b.eq(0, 12, 11)
    b.mov(13, 7)                      # chosen
    b.IF(0)
    b.ELSE()
    b.li(14, 32)
    b.shr(14, 10, 14)
    b.and_(14, 14, R_M16)             # check of b
    b.eq(1, 14, 11)
    b.IF(1)
    b.mov(13, 8)
    b.ELSE()
    # priorities: zero for an empty slot, else 1 + n0 + n1 of the first node
    for chk, shift, flag in ((12, 16, 2), (14, 48, 3)):
        b.li(TA, shift)
        b.shr(TA, 10, TA)
        b.and_(TA, TA, R_M16)
        b.eq(flag, chk, Z)
        b.li(7, 15)
        b.and_(chk, TA, 7)
        b.li(7, 4)
        b.shr(TA, TA, 7)
        b.li(7, 15)
        b.and_(TA, TA, 7)
        b.add(chk, chk, TA)
        b.add(chk, chk, ONE)
        b.cmov(chk, Z, flag)
    b.lt(2, 14, 12)
    b.cmov(13, 8, 2)
    # claim: write the check, clear the fifteen node words
    b.lds(7, XP)
    b.out8(13, 7)
    b.li(TA, 4)
    b.add(TA, 7, TA)
    b.out8(11, TA)
    b.li(TA, 6)
    b.add(7, 7, TA)
    b.sts(7, XP, TA)
    b.lds(7, ZP)
    b.add(TA, 13, ONE)
    b.out8(TA, 7)
    b.li(TA, 4)
    b.add(7, 7, TA)
    b.sts(7, ZP, TA)
    b.add(NC, NC, ONE)
    b.END()
    b.END()
    b.out8(13, SRP)
    b.li(TA, 4)
    b.add(SRP, SRP, TA)
    b.li(TA, 12)
    b.add(P, P, TA)
    b.DONE()
    b.li(TA, S_XW)
    b.out1(NC, TA)
    b.li(TA, S_ZF)
    b.out1(NC, TA)
    # ---- match lookup at a byte start
    b.ini(5, IN_C, TA)                # carry word 0
    b.li(6, 255)
    b.li(TA, 8)
    b.shr(7, 5, TA)
    b.and_(7, 7, 6)                   # c0
    b.li(TA, 24)
    b.shr(8, 5, TA)
    b.and_(8, 8, 6)                   # bp
    b.li(TA, 32)
    b.shr(9, 5, TA)
    b.and_(9, 9, 6)                   # pred
    b.li(TA, 40)
    b.shr(10, 5, TA)
    b.and_(10, 10, 6)                 # mlen
    b.ini(11, IN_C + 24, TA)          # pos | mptr << 32
    b.li(TA, 32)
    b.shr(12, 11, TA)                 # mptr
    b.and_(11, 11, R_M32)             # pos
    b.ini(13, S_MT, TA)               # table entry (2 words), byte behind it, byte at mptr
    b.and_(14, 13, R_M32)             # stored pointer, also the value written back
    b.eq(0, 7, ONE)
    b.IF(0)
    b.eq(1, 10, Z)
    b.IF(1)
    b.lt(2, Z, 14)
    b.IF(2)
    b.mov(12, 14)
    b.li(10, 1)
    b.li(TA, 32)
    b.shr(9, 13, TA)
    b.and_(9, 9, 6)
    b.ELSE()
    b.li(9, 0)
    b.END()
    b.ELSE()
    b.li(TA, 48)
    b.shr(9, 13, TA)
    b.and_(9, 9, 6)
    b.END()
    b.mov(14, 11)
    b.END()
    b.outi(14, S_WB, TA)
    # ---- request for the first bit of the nibble
    b.ini(13, IN_C + 8, TA)
    b.and_(13, 13, R_M32)             # last four bytes
    b.sts(5, 1224, TA)
    b.sts(11, 1232, TA)
    bit_request(b, S_REQ, 7, 8, 9, 10, 13, ONE, 5, 11, 14, 6, TA)
    b.lds(5, 1224)
    b.lds(11, 1232)
    # ---- carry: words 0 and 3 change
    b.li(TA, 0xffff0000ffffffff)
    b.and_(5, 5, TA)
    b.li(TA, 32)
    b.shl(9, 9, TA)
    b.or_(5, 5, 9)
    b.li(TA, 40)
    b.shl(10, 10, TA)
    b.or_(5, 5, 10)
    b.outi(5, S_C, TA)
    for wi in (1, 2):
        b.ini(5, IN_C + 8 * wi, TA)
        b.outi(5, S_C + 8 * wi, TA)
    b.li(TA, 32)
    b.shl(12, 12, TA)
    b.or_(11, 11, 12)
    b.outi(11, S_C + 24, TA)
    for wi in (4, 5, 6):
        b.ini(5, IN_C + 8 * wi, TA)
        b.outi(5, S_C + 8 * wi, TA)
    b.ini(5, IN_C, TA)
    b.li(TA, 56)
    b.shr(5, 5, TA)                   # fin
    b.li(4, 253)
    b.mul(4, 4, 5)
    b.li(5, 2)
    b.add(4, 4, 5)                    # next: the bit image, or 255 to stop
    b.out8(4, Z)
    b.ret(Z)
    return image(*b.p, size=S_L, output=S_O)


# ---------------------------------------------------------------------------------------------
# bit.emp
B_ST, B_E, B_W, B_APM, B_APM2, B_Q = 61, 77, 113, 179, 213, 247
B_L = 253
B_OST, B_OE, B_OW, B_XW, B_REQ, B_C = 8, 32, 76, 150, 183, 193
B_O = B_C + C


def gen_bit(lay):
    b = B()
    M16, EIGHT, TA = 2, 3, 15
    SARR, PKA, VB = 128, 256, 512     # scratch: inputs + 2048, set outputs, saved values
    names = "w0 mode c0 node bp bit x1 x2 x cons emitn emitv lo a0 a1 b0 b1 k0 k1 k".split()
    V = {n: VB + 8 * i for i, n in enumerate(names)}

    def ld(r, name):
        b.li(r, V[name])
        b.rd8(r, r)

    def sv(r, name):
        b.li(TA, V[name])
        b.wr8(r, TA)

    def squash(t, out, i, w, k):
        b.li(TA, 7)
        b.shr(i, t, TA)
        b.li(TA, 127)
        b.and_(w, t, TA)
        b.add(i, i, i)
        b.rd8(k, i)
        b.and_(out, k, M16)
        b.li(TA, 16)
        b.shr(k, k, TA)
        b.and_(k, k, M16)
        b.li(TA, 128)
        b.sub(TA, TA, w)
        b.mul(out, out, TA)
        b.mul(k, k, w)
        b.add(out, out, k)
        b.li(TA, 64)
        b.add(out, out, TA)
        b.li(TA, 7)
        b.shr(out, out, TA)

    b.li(ONE, 1)
    b.li(M16, 0xffff)
    b.li(EIGHT, 8)
    b.knots(4, TA)
    # ---- inputs: stored logit + 32768, divided by 16, is the input + 2048
    b.li(4, B_E)
    b.li(5, SARR)
    b.li(6, 32768)
    b.li(7, 4)
    b.li(8, 9)
    b.REP(8, 9)
    b.in8(9, 4)
    b.and_(9, 9, M16)
    b.add(9, 9, 6)
    b.and_(9, 9, M16)
    b.shr(9, 9, 7)
    b.wr8(9, 5)
    b.add(4, 4, 7)
    b.add(5, 5, EIGHT)
    b.DONE()
    b.li(TA, B_Q)
    b.in1(9, TA)
    b.eq(6, 9, Z)                     # no live match: that input is zero
    b.li(9, 2048)
    b.li(TA, SARR + 64)
    b.rd8(10, TA)
    b.cmov(10, 9, 6)
    b.wr8(10, TA)
    b.li(9, 2304)
    b.li(TA, SARR + 72)
    b.wr8(9, TA)
    # ---- three weight sets, then the final set over their outputs
    WP, SP, P, SW, SS, INIT, T, S, K, CNT, TWO = 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14
    b.li(WP, B_W)
    b.li(K, 0)
    b.li(TWO, 2)
    b.li(T, 4)
    b.REP(T, 4)
    b.li(CNT, NIN)
    b.li(TA, SETS)
    b.eq(5, K, TA)
    b.cmov(CNT, TA, 5)
    b.li(INIT, PAR["winit"] + 32768)
    b.li(TA, PAR["w2init"] + 32768)
    b.cmov(INIT, TA, 5)
    b.li(SP, SARR)
    b.li(TA, SARR + 80)
    b.cmov(SP, TA, 5)
    b.li(P, 0)
    b.li(SW, 0)
    b.li(SS, 0)
    b.REP(CNT, NIN)
    b.in8(T, WP)
    b.and_(T, T, M16)
    b.add(T, T, INIT)
    b.and_(T, T, M16)
    b.rd8(S, SP)
    b.mul(TA, T, S)
    b.add(P, P, TA)
    b.add(SW, SW, T)
    b.add(SS, SS, S)
    b.add(SP, SP, EIGHT)
    b.add(WP, WP, TWO)
    b.DONE()
    b.li(TA, 1 << 26)
    b.mul(TA, TA, CNT)
    b.add(P, P, TA)
    b.li(TA, 1 << 40)
    b.add(P, P, TA)
    b.li(TA, 11)
    b.shl(SW, SW, TA)
    b.sub(P, P, SW)
    b.li(TA, 15)
    b.shl(SS, SS, TA)
    b.sub(P, P, SS)
    b.li(TA, 12)
    b.shr(P, P, TA)
    b.li(TA, (1 << 28) - 2047)
    b.lt(0, P, TA)
    b.cmov(P, TA, 0)
    b.li(TA, (1 << 28) + 2047)
    b.lt(0, TA, P)
    b.cmov(P, TA, 0)
    b.li(TA, (1 << 28) - 2048)
    b.sub(P, P, TA)                   # output + 2048, in 1..4095
    b.mul(T, K, EIGHT)
    b.li(TA, SARR + 80)
    b.add(TA, TA, T)
    b.wr8(P, TA)
    squash(P, S, SW, SS, CNT)
    b.li(TA, PKA)
    b.add(TA, TA, T)
    b.wr8(S, TA)
    b.add(K, K, ONE)
    b.DONE()
    # ---- refinement: two tables of 17 knots, read between the two knots around the mixed logit
    b.lds(4, SARR + 104)              # final output + 2048
    b.lds(12, PKA + 24)               # its probability
    b.shr(5, 4, EIGHT)                # lo
    b.li(TA, 255)
    b.and_(6, 4, TA)                  # weight of the upper knot
    sv(5, "lo")
    b.add(7, 5, 5)
    b.add(9, 7, 7)
    b.rd8(9, 9)                       # knots 2lo .. 2lo+3
    b.li(TA, 32)
    b.shr(10, 9, TA)
    b.and_(10, 10, M16)
    b.and_(9, 9, M16)
    b.li(TA, 16)
    b.mul(9, 9, TA)
    b.mul(10, 10, TA)
    sv(9, "k0")
    sv(10, "k1")
    b.li(13, 256)
    b.sub(13, 13, 6)                  # weight of the lower knot
    for base, n0, n1, scale in ((B_APM, "a0", "a1", 1), (B_APM2, "b0", "b1", 2)):
        b.li(TA, base)
        b.add(TA, TA, 7)
        b.in8(11, TA)
        b.li(TA, 16)
        b.shr(14, 11, TA)
        b.and_(14, 14, M16)
        b.and_(11, 11, M16)
        b.add(11, 11, 9)
        b.and_(11, 11, M16)
        b.add(14, 14, 10)
        b.and_(14, 14, M16)
        sv(11, n0)
        sv(14, n1)
        b.mul(11, 11, 13)
        b.mul(14, 14, 6)
        b.add(11, 11, 14)
        b.li(TA, 12)
        b.shr(11, 11, TA)
        for _ in range(scale):
            b.add(12, 12, 11)
    b.li(TA, 2)
    b.add(12, 12, TA)
    b.shr(12, 12, TA)
    b.lt(0, 12, ONE)
    b.cmov(12, ONE, 0)
    b.li(TA, 4095)
    b.lt(0, TA, 12)
    b.cmov(12, TA, 0)                 # p, 12 bits, never 0 or 4096
    # ---- coder
    b.ini(4, IN_C, TA)
    sv(4, "w0")
    b.li(13, 255)
    b.and_(5, 4, 13)                  # mode
    b.shr(6, 4, EIGHT)
    b.and_(6, 6, 13)                  # c0
    sv(6, "c0")
    b.li(7, 16)
    b.shr(7, 4, 7)
    b.and_(7, 7, 13)
    sv(7, "node")
    b.li(8, 24)
    b.shr(8, 4, 8)
    b.and_(8, 8, 13)                  # bits of this byte already seen
    sv(8, "bp")
    b.li(7, M32)
    b.ini(9, IN_C + 40, TA)
    b.li(TA, 32)
    b.shr(10, 9, TA)                  # x2
    b.and_(9, 9, 7)                   # x1
    b.ini(11, IN_C + 48, TA)
    b.and_(11, 11, 7)                 # x
    b.sub(13, 10, 9)
    b.li(TA, 12)
    b.shr(13, 13, TA)
    b.mul(13, 13, 12)
    b.add(13, 13, 9)                  # xmid
    b.eq(1, 5, ONE)                   # decoding
    b.IF(1)
    b.lt(0, 13, 11)
    b.li(14, 1)
    b.cmov(14, Z, 0)
    b.ELSE()
    b.in1(14, ONE)
    b.li(TA, 7)
    b.sub(TA, TA, 8)
    b.shr(14, 14, TA)
    b.and_(14, 14, ONE)
    b.END()
    sv(14, "bit")
    b.eq(7, 14, Z)                    # predicate 7: the bit is 0, kept to the end
    b.IF(7)
    b.add(9, 13, ONE)
    b.ELSE()
    b.mov(10, 13)
    b.END()
    sv(10, "emitv")
    b.xor(13, 9, 10)
    b.li(4, 0)
    for th in (1 << 24, 1 << 16, 1 << 8, 1):
        b.li(TA, th)
        b.lt(0, 13, TA)
        b.add(TA, 4, ONE)
        b.cmov(4, TA, 0)              # leading bytes now settled
    b.mul(13, 4, EIGHT)
    b.shl(9, 9, 13)
    b.and_(9, 9, 7)
    b.shl(10, 10, 13)
    b.shl(TA, ONE, 13)
    b.sub(TA, TA, ONE)
    b.or_(10, 10, TA)
    b.and_(10, 10, 7)
    sv(9, "x1")
    sv(10, "x2")
    b.li(9, 0)                        # consumed
    b.li(10, 0)                       # emitted
    b.IF(1)
    peek4(b, 12, 14, TA)
    b.li(TA, 32)
    b.sub(TA, TA, 13)
    b.shr(12, 12, TA)
    b.shl(11, 11, 13)
    b.or_(11, 11, 12)
    b.and_(11, 11, 7)
    b.mov(9, 4)
    b.ELSE()
    b.li(TA, 7)
    b.eq(0, 8, TA)
    b.cmov(9, ONE, 0)
    b.eq(0, 5, Z)
    b.cmov(10, 4, 0)
    b.END()
    sv(11, "x")
    sv(9, "cons")
    sv(10, "emitn")
    # ---- weights
    WP, SP, RNG, E, CK, OFFI, G, M20, C4096, T, S = 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14
    b.ini(RNG, IN_C + 24, TA)
    b.li(TA, M32)
    b.and_(RNG, RNG, TA)              # pos
    b.li(TA, 256)
    b.mul(RNG, RNG, TA)
    ld(T, "c0")
    b.add(RNG, RNG, T)
    b.li(T, M32)
    b.li(S, KMIX)
    b.mix(RNG, RNG, T, S, TA)         # dither seed for this bit
    b.li(WP, B_W)
    b.li(G, WEYL)
    b.li(M20, (1 << PAR["sh"]) - 1)
    b.li(C4096, 4096)
    sv(Z, "k")
    b.li(T, 4)
    b.REP(T, 4)
    ld(T, "k")
    b.li(S, NIN)
    b.li(TA, SETS)
    b.eq(5, T, TA)
    b.cmov(S, TA, 5)
    b.li(OFFI, PAR["winit"] + 32768)
    b.li(TA, PAR["w2init"] + 32768)
    b.cmov(OFFI, TA, 5)
    b.li(SP, SARR)
    b.li(TA, SARR + 80)
    b.cmov(SP, TA, 5)
    b.mul(E, T, EIGHT)
    b.li(TA, PKA)
    b.add(E, E, TA)
    b.rd8(E, E)
    b.sub(TA, C4096, E)
    b.cmov(TA, E, 7)                  # distance from the bit
    b.li(E, PAR["lr"])
    b.li(CK, PAR["lr2"])
    b.cmov(E, CK, 5)
    b.mul(E, E, TA)
    b.li(TA, 11)
    b.shl(CK, E, TA)
    b.li(TA, 1 << 32)
    b.sub(CK, TA, CK)
    b.add(T, T, ONE)
    sv(T, "k")
    b.REP(S, NIN)
    b.add(RNG, RNG, G)
    b.shr(T, RNG, EIGHT)
    b.and_(T, T, M20)
    b.rd8(S, SP)
    b.sub(TA, C4096, S)
    b.cmov(S, TA, 7)
    b.mul(S, S, E)
    b.add(T, T, S)
    b.add(T, T, CK)
    b.li(TA, PAR["sh"])
    b.shr(T, T, TA)                   # step + 4096
    b.in8(S, WP)
    b.and_(S, S, M16)
    b.add(S, S, OFFI)
    b.and_(S, S, M16)
    b.add(T, T, S)
    b.li(TA, 4097)
    b.lt(0, T, TA)
    b.cmov(T, TA, 0)
    b.li(TA, 4096 + 65535)
    b.lt(0, TA, T)
    b.cmov(T, TA, 0)
    b.li(TA, 126976)
    b.sub(TA, TA, OFFI)
    b.add(T, T, TA)
    b.and_(T, T, M16)
    b.li(TA, B_W - B_OW)
    b.sub(TA, WP, TA)
    b.out8(T, TA)
    b.add(SP, SP, EIGHT)
    b.add(WP, WP, ONE)
    b.add(WP, WP, ONE)
    b.DONE()
    b.DONE()
    # ---- adaptive logit tables
    EP, OP, C32K, T, NN, KK, Q, FOUR = 4, 5, 6, 7, 8, 9, 10, 11
    b.li(EP, B_E)
    b.li(OP, B_OE)
    b.li(C32K, 32768)
    b.li(FOUR, 4)
    b.li(T, 9)
    b.REP(T, 9)
    b.in8(T, EP)
    b.li(TA, 16)
    b.shr(NN, T, TA)
    b.and_(NN, NN, M16)
    b.and_(T, T, M16)
    b.add(T, T, C32K)
    b.and_(T, T, M16)
    b.li(TA, 11)
    b.shr(KK, T, TA)
    b.add(KK, KK, KK)
    b.rd8(KK, KK)
    b.and_(Q, KK, M16)
    b.li(TA, 16)
    b.shr(KK, KK, TA)
    b.and_(KK, KK, M16)
    b.add(Q, Q, KK)                   # twice the probability of a 1 at this logit
    b.li(TA, 8192)
    b.sub(TA, TA, Q)
    b.cmov(Q, TA, 7)
    b.add(KK, NN, NN)
    b.li(TA, 3)
    b.add(KK, KK, TA)
    b.mul(KK, KK, Q)
    b.li(TA, 67108864)
    b.div(KK, TA, KK)
    b.li(TA, PAR["dmax"])
    b.lt(0, TA, KK)
    b.cmov(KK, TA, 0)                 # step
    b.IF(7)
    b.li(TA, 16)
    b.add(TA, TA, KK)
    b.lt(0, T, TA)
    b.cmov(T, TA, 0)
    b.sub(T, T, KK)
    b.ELSE()
    b.add(T, T, KK)
    b.li(TA, 65520)
    b.lt(0, TA, T)
    b.cmov(T, TA, 0)
    b.END()
    b.add(T, T, C32K)
    b.and_(T, T, M16)
    b.li(TA, PAR["nlim"])
    b.lt(0, NN, TA)
    b.add(TA, NN, ONE)
    b.cmov(NN, TA, 0)
    b.li(TA, 16)
    b.shl(NN, NN, TA)
    b.or_(T, T, NN)
    b.out8(T, OP)
    b.add(EP, EP, FOUR)
    b.add(OP, OP, FOUR)
    b.DONE()
    # ---- bit histories
    IP, OP, SHI, SHD, C15, VV, A, D, H, BIT, TWO = 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14
    b.li(IP, B_ST)
    b.li(OP, B_OST)
    b.li(SHI, 4)
    b.li(SHD, 0)
    b.cmov(SHI, Z, 7)
    b.li(TA, 4)
    b.cmov(SHD, TA, 7)
    b.li(C15, 15)
    ld(BIT, "bit")
    b.li(TWO, 2)
    b.REP(EIGHT, 8)
    b.in8(VV, IP)
    b.li(TA, STATES - 1)
    b.and_(VV, VV, TA)
    b.shr(A, VV, SHI)
    b.and_(A, A, C15)
    b.shr(D, VV, SHD)
    b.and_(D, D, C15)
    b.lt(0, A, C15)
    b.add(TA, A, ONE)
    b.cmov(A, TA, 0)
    b.eq(0, D, Z)
    b.add(D, D, TWO)
    b.shr(D, D, ONE)
    b.cmov(D, Z, 0)
    b.shr(H, VV, EIGHT)
    b.add(H, H, H)
    b.or_(H, H, BIT)
    b.li(TA, 3)
    b.and_(H, H, TA)
    b.shl(H, H, EIGHT)
    b.shl(A, A, SHI)
    b.shl(D, D, SHD)
    b.or_(A, A, D)
    b.or_(A, A, H)
    b.out8(A, OP)
    b.add(IP, IP, TWO)
    b.add(OP, OP, TWO)
    b.DONE()
    # ---- the four refinement entries around the mixed logit
    ld(6, "k0")
    ld(7, "k1")
    ld(11, "lo")
    b.li(TA, B_Q - 2)
    b.in8(12, TA)                     # two bytes of the last table, match set, then the two rows
    b.li(TA, 24)
    b.shr(12, 12, TA)
    b.and_(10, 12, M16)               # row by (partial byte, previous byte)
    b.li(TA, 16)
    b.shr(12, 12, TA)                 # row by hash
    b.li(TA, 17)
    b.mul(10, 10, TA)
    b.mul(12, 12, TA)
    b.li(TA, lay["apm"])
    b.add(10, 10, TA)
    b.add(10, 10, 11)
    b.li(TA, lay["apm2"])
    b.add(12, 12, TA)
    b.add(12, 12, 11)
    at = B_XW + 1
    for names_, addr in ((("a0", "a1"), 10), (("b0", "b1"), 12)):
        for name, k in zip(names_, (6, 7)):
            ld(4, name)
            b.li(TA, PAR["apm_rate"])
            b.shr(8, 4, TA)
            b.sub(8, 4, 8)            # towards 0
            b.sub(9, M16, 4)
            b.shr(9, 9, TA)
            b.add(9, 9, 4)            # towards 65535
            b.cmov(9, 8, 7)
            b.li(TA, 65536)
            b.add(9, 9, TA)
            b.sub(9, 9, k)
            b.and_(9, 9, M16)
            b.outi(addr, at, TA)
            b.outi(9, at + 4, TA)
            b.add(addr, addr, ONE)
            at += 6
    b.li(4, 4)
    b.li(TA, B_XW)
    b.out1(4, TA)
    ld(8, "c0")
    b.ini(9, IN_C + 8, TA)
    b.li(TA, M32)
    b.and_(9, 9, TA)                  # last four bytes
    # ---- advance
    ld(13, "bit")
    b.add(7, 8, 8)
    b.add(7, 7, 13)
    b.li(TA, 255)
    b.and_(7, 7, TA)                  # c0
    ld(8, "bp")
    b.add(8, 8, ONE)                  # bp
    ld(12, "node")
    b.add(12, 12, 12)
    b.add(12, 12, 13)
    b.and_(12, 12, TA)                # node
    ld(4, "w0")
    b.li(TA, 32)
    b.shr(13, 4, TA)
    b.li(TA, 255)
    b.and_(13, 13, TA)                # pred
    b.li(TA, 40)
    b.shr(10, 4, TA)
    b.li(TA, 255)
    b.and_(10, 10, TA)                # mlen
    b.li(TA, 0xffffffff000000ff)
    b.and_(4, 4, TA)
    b.shl(5, 7, EIGHT)
    b.or_(4, 4, 5)
    b.li(TA, 16)
    b.shl(5, 12, TA)
    b.or_(4, 4, 5)
    b.li(TA, 24)
    b.shl(5, 8, TA)
    b.or_(4, 4, 5)                    # carry word 0
    b.li(6, 2)                        # next image
    b.li(TA, 4)
    b.eq(2, 8, TA)
    b.cmov(6, Z, 2)
    b.eq(2, 8, EIGHT)
    b.cmov(6, Z, 2)
    b.eq(2, 6, Z)
    b.IF(2)
    b.ELSE()
    b.sts(4, V["w0"], TA)
    b.sts(6, V["k"], TA)
    bit_request(b, B_REQ, 7, 8, 13, 10, 9, 12, 4, 5, 6, 11, TA)
    b.lds(4, V["w0"])
    b.lds(6, V["k"])
    b.END()
    b.outi(4, B_C, TA)
    for wi in (1, 2, 3, 4):
        b.ini(5, IN_C + 8 * wi, TA)
        b.outi(5, B_C + 8 * wi, TA)
    ld(5, "x1")
    ld(7, "x2")
    b.li(TA, 32)
    b.shl(7, 7, TA)
    b.or_(5, 5, 7)
    b.outi(5, B_C + 40, TA)
    ld(5, "x")
    b.outi(5, B_C + 48, TA)
    ld(5, "cons")
    b.shl(5, 5, EIGHT)
    b.or_(6, 6, 5)
    ld(5, "emitn")
    b.li(TA, 16)
    b.shl(5, 5, TA)
    b.or_(6, 6, 5)
    ld(5, "emitv")
    b.li(TA, 32)
    b.shl(5, 5, TA)
    b.or_(6, 6, 5)
    b.out8(6, Z)
    b.ret(Z)
    return image(*b.p, size=B_L, output=B_O)


# ---------------------------------------------------------------------------------------------
# What the host fetches and stores for each image
def g(at, n, base, reg=-1, rq=(0, 0, 0, 0), via=None):
    return dict(at=at, n=n, base=base, reg=reg, rq=list(rq), via=via)


def manifest(lay, slog):
    hash_ = dict(id=0, file="hash.emp", size=H_L, out=H_O, gather=[], echo=[], wb=[], xw=H_XW, zf=-1, sr=-1,
                 req=[H_REQ, 40], carry=H_C)
    sg, se = [], []
    for i in range(N):
        at = S_P + 12 * i
        se.append([at, 4 * i, 4])
        field = (4 * i, 4, 32 - slog + 1, 32)
        sg.append(g(at + 4, 2, lay["slot"], rq=field))
        sg.append(g(at + 8, 2, lay["slot"] + 16, rq=field))
    mt = (32, 4, 0, 2)
    sg.append(g(S_MT, 2, lay["mt"], rq=mt))
    sg.append(g(S_MT + 4, 1, lay["hist"], via=dict(base=lay["mt"], reg=-1, rq=list(mt), words=2, mask=M32, scale=1)))
    sg.append(g(S_MT + 6, 1, lay["hist"], rq=(36, 4, 0, 1)))
    slot = dict(id=1, file="slot.emp", size=S_L, out=S_O, gather=sg, echo=se, wb=[[2 * N, S_WB]], xw=S_XW, zf=S_ZF,
                sr=S_SR, req=[S_REQ, 10], carry=S_C)
    bg, wb = [], []
    node = (0, 1, 0, 1)
    for i in range(N):
        wb.append([len(bg), B_OST + 2 * i])
        bg.append(g(B_ST + 2 * i, 1, 0, reg=i, rq=node))
    for i in range(N):
        wb.append([len(bg), B_OE + 4 * i])
        bg.append(g(B_E + 4 * i, 2, lay["sm"] + i * STATES * 2,
                    via=dict(base=0, reg=i, rq=list(node), words=1, mask=STATES - 1, scale=2)))
    wb.append([len(bg), B_OE + 4 * N])
    bg.append(g(B_E + 4 * N, 2, lay["msm"], rq=(1, 1, 0, 2)))
    for k, (name, off, cnt) in enumerate((("w0", 2, NIN), ("w1", 3, NIN), ("w2", 4, NIN), ("wf", 2, SETS))):
        wb.append([len(bg), B_OW + 2 * NIN * k])
        bg.append(g(B_W + 2 * NIN * k, cnt, lay[name], rq=(off, 1, 0, cnt)))
    bg.append(g(B_APM, 17, lay["apm"], rq=(5, 2, 0, 17)))
    bg.append(g(B_APM2, 17, lay["apm2"], rq=(7, 3, 0, 17)))
    bit = dict(id=2, file="bit.emp", size=B_L, out=B_O, gather=bg, echo=[[B_Q, 3, 1], [B_Q + 1, 5, 5]], wb=wb,
               xw=B_XW, zf=-1, sr=-1, req=[B_REQ, 10], carry=B_C)
    return [hash_, slot, bit]


def manifest_text(man, lay):
    out = ["words %d" % lay["words"]]
    for m in man:
        out.append("image %d %s %d %d %d %d %d %d %d %d" % (m["id"], m["file"], m["size"], m["out"], m["xw"], m["zf"],
                                                         m["sr"], m["req"][0], m["req"][1], m["carry"]))
        for x in m["gather"]:
            v = x["via"]
            vals = [x["at"], x["n"], x["base"], x["reg"], *x["rq"]]
            vals += [1, v["base"], v["reg"], *v["rq"], v["words"], v["mask"], v["scale"]] if v else [0] * 10
            out.append("g " + " ".join(map(str, vals)))
        for e in m["echo"]:
            out.append("e %d %d %d" % tuple(e))
        for w in m["wb"]:
            out.append("w %d %d" % tuple(w))
    return "\n".join(out) + "\n"


def build(slog, mtlog, hist):
    lay = layout(slog, mtlog, hist)
    imgs = {"hash.emp": gen_hash(lay, slog, mtlog), "slot.emp": gen_slot(lay, slog, mtlog), "bit.emp": gen_bit(lay)}
    return lay, imgs, manifest(lay, slog)


def main():
    slog, mtlog = int(sys.argv[1]), int(sys.argv[2])
    out = Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    lay, imgs, man = build(slog, mtlog, 0)
    for name, data in imgs.items():
        (out / name).write_bytes(data)
        print(name, (len(data) - 16) // 8, "cells")
    (out / "manifest.txt").write_text(manifest_text(man, lay))
    # Separate from the original manifest so existing cold hosts can still read it.
    (out / "profile.txt").write_text(f"RBP1 {slog} {mtlog} {lay['sm']} {lay['apm']}\n")
    print("words before history", lay["words"])


if __name__ == "__main__":
    main()
