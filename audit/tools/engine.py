"""Deterministic counting harness for the frozen Emperor engine (audit only).

The engine source in engine/ is assembled with local labels kept. Its .text must
equal the frozen flat binary byte for byte, otherwise nothing is measured. The
bytes are then interpreted by Unicorn. Nothing here runs natively and nothing in
the repository outside audit/ is written.

Counted quantities (all exact and repeatable, none is a time):
  insn      x86 instructions, a REP string instruction counted once
  rep       iterations of REP STOSQ / REP MOVSQ (8 bytes each)
  phase     insn split by address range: entry, validate, execute, exit
  chain     insn spent in the ordered opcode comparison chains
  cells     per opcode: fetched cells and the insn between two fetches
  cond      conditional branches executed and how many were taken
  wbytes    bytes written to the mailbox, stack excluded
  stack     lowest stack address touched, relative to entry RSP
"""
from collections import Counter
from pathlib import Path
import hashlib
import os
import struct
import subprocess
import sys

sys.dont_write_bytecode = True      # keep the frozen tree free of caches

import capstone
import unicorn as uc
from unicorn import x86_const as x
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "audit" / "_build"
sys.path.insert(0, str(ROOT / "tools"))
import blocks  # noqa: E402  normative test oracle, read only

PIN = "68b252b064fce6749e4d3a0c369eec06bd70ad89772eb7329e907f6a269f1d90"
CODE, BOX, TOP = 0x200000, 0x500000, 0x901f88
RET = CODE + 0x7000
CAP = 1 << 20


def assemble():
    """Return (.text bytes, {label: offset}) for engine/compact.s."""
    (BUILD / "tmp").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TMP=str(BUILD / "tmp"), TEMP=str(BUILD / "tmp"))
    obj = BUILD / "compact.o"
    subprocess.run(["clang", "-c", "--target=x86_64-unknown-none-elf", "-Wa,-L",
                    "engine/compact.s", "-o", str(obj)], cwd=ROOT, env=env,
                   check=True, timeout=60)
    with open(obj, "rb") as fh:
        elf = ELFFile(fh)
        text = elf.get_section_by_name(".text").data()
        names = {s.name: s["st_value"] for s in
                 elf.get_section_by_name(".symtab").iter_symbols()
                 if s.name and s["st_shndx"] != "SHN_ABS"}
    frozen = (ROOT / "evidence" / "b3" / "compact.bin").read_bytes()
    if text != frozen or hashlib.sha256(text).hexdigest() != PIN:
        raise RuntimeError("assembled engine differs from the frozen bytes")
    return text, names


class Counts:
    __slots__ = ("insn", "rep", "phase", "chain", "cells", "cond", "taken",
                 "wbytes", "stack", "hits")

    def as_dict(self):
        return dict(insn=self.insn, rep=self.rep, phase=dict(self.phase),
                    chain=self.chain, cond=self.cond, taken=self.taken,
                    wbytes=self.wbytes, stack=self.stack,
                    cells={f"{k:02x}": v for k, v in sorted(self.cells.items())})


class Engine:
    def __init__(self):
        self.text, self.sym = assemble()
        s = self.sym
        self.code_end = s[".shape"]
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        self.ins = {}
        # Code is [0, .shape) and [.block, end). The table between is data.
        for lo, hi in ((0, s[".shape"]), (s[".block"], len(self.text))):
            for i in md.disasm(self.text[lo:hi], lo):
                self.ins[i.address] = (i.size, i.mnemonic, i.op_str)
        self.rep_at = {a for a, v in self.ins.items() if v[1].startswith("rep")}
        self.cond_at = {a: a + v[0] for a, v in self.ins.items()
                        if v[1].startswith("j") and v[1] != "jmp"}
        # The chain begins at "test r11d, r11d" after the operand loads.
        chain0 = next(a for a in sorted(self.ins) if a > s[".fetch"]
                      and self.ins[a][1:] == ("test", "r11d, r11d"))
        self.chain = set(a for a in self.ins if chain0 <= a < s[".const"]
                         or s[".extended"] <= a < s[".Lif"])
        self.fetch = s[".fetch"]
        self.decoded = chain0

        def phase(a):
            if a < s[".validate"]:
                return "entry"             # prologue, clears, header checks
            if a < s[".fetch"]:
                return "validate"          # cells, then input length and budget
            if a < s[".return"]:
                return "execute"
            if a < s[".shape"]:
                return "exit"              # result copy, traps, scrub, epilogue
            if a < s[".extended"]:
                return "validate"          # structural validator
            return "execute"
        self.phase_of = {a: phase(a) for a in self.ins}
        # Execution setup between the checks and the first fetch is "validate"
        # above. It is seven instructions and is not separated further.
        self.cpu = cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
        cpu.mem_map(CODE, 0x8000)
        cpu.mem_write(CODE, self.text)
        cpu.mem_protect(CODE, 0x8000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        cpu.mem_map(BOX, 0x8000)           # room for shifted mailboxes
        cpu.mem_map(TOP & ~8191, 8192)
        self.hits = [0] * len(self.text)
        self._state = [0, -1, 0, 0, 0, 0]  # last, cell op, since, wbytes, lowsp, taken
        self.cellstat = {}
        self.takenstat = Counter()
        cpu.hook_add(uc.UC_HOOK_CODE, self._code, begin=CODE, end=CODE + len(self.text))
        cpu.hook_add(uc.UC_HOOK_MEM_WRITE, self._write)

    def _code(self, cpu, addr, size, _):
        a = addr - CODE
        st = self._state
        last = st[0]
        if a == last and a in self.rep_at:
            self.hits[a] += 1              # another REP iteration
            return
        nxt = self.cond_at.get(last)
        if nxt is not None and a != nxt:
            self.takenstat[last] += 1
        self.hits[a] += 1
        st[0] = a
        st[2] += 1
        if a == self.fetch:
            self._flush()
        elif a == self.decoded:
            st[1] = cpu.reg_read(x.UC_X86_REG_R11D)

    def _flush(self):
        st = self._state
        if st[1] >= 0:
            c = self.cellstat.setdefault(st[1], [0, 0])
            c[0] += 1
            c[1] += st[2] - 1              # exclude the fetch just reached
        st[1] = -1
        st[2] = 1

    def _write(self, cpu, access, addr, size, value, _):
        st = self._state
        if BOX <= addr < BOX + 0x8000:
            st[3] += size
        elif addr < st[4]:
            st[4] = addr

    def call(self, image, data=b"", budget=CAP, *, offset=0, check=True, fill=0x5a):
        cpu = self.cpu
        base = BOX + offset
        box = bytearray([fill]) * 16384
        struct.pack_into("<III", box, 496, len(image), len(data), budget)
        box[512:512 + min(len(data), 256)] = data[:256]
        box[1024:1024 + min(len(image), 8208)] = image[:8208]
        cpu.mem_write(base, bytes(box))
        cpu.mem_write(TOP, struct.pack("<Q", RET))
        cpu.reg_write(x.UC_X86_REG_RSP, TOP)
        cpu.reg_write(x.UC_X86_REG_RCX, base)
        cpu.reg_write(x.UC_X86_REG_EFLAGS, 2)
        self.hits = [0] * len(self.text)
        self._state = [-1, -1, 0, 0, TOP, 0]
        self.cellstat = {}
        self.takenstat = Counter()
        cpu.emu_start(CODE, RET)
        if cpu.reg_read(x.UC_X86_REG_RIP) != RET:
            raise RuntimeError("engine did not return")
        got = bytes(cpu.mem_read(base, 16384))
        if check:
            want = blocks.run(image, data, budget).encode()
            box[:288] = want
            box[10240:] = bytes(6144)
            if got != box:
                raise RuntimeError("engine and oracle differ, counts withheld")
        # A trailing cell (return or trap) never reaches another fetch.
        st = self._state
        if st[1] >= 0:
            c = self.cellstat.setdefault(st[1], [0, 0])
            c[0] += 1
            c[1] = c[1]                    # exit path insn are in phase "exit"
        out = Counts()
        hits = self.hits
        out.hits = hits
        # Unicorn reports a REP instruction once per iteration and once more
        # when the count reaches zero.
        reps = sum(1 for a in self.rep_at if hits[a])
        out.rep = sum(hits[a] for a in self.rep_at) - reps
        out.insn = sum(hits) - out.rep - reps + reps
        ph = Counter()
        for a, n in enumerate(hits):
            if n:
                ph[self.phase_of[a]] += 1 if a in self.rep_at else n
        out.phase = ph
        out.chain = sum(hits[a] for a in self.chain)
        out.cond = sum(hits[a] for a in self.cond_at)
        out.taken = sum(self.takenstat.values())
        out.cells = {k: tuple(v) for k, v in self.cellstat.items()}
        out.wbytes = st[3]
        out.stack = st[4] - TOP
        return got[:288], out


def fields(result):
    status, offset, spent, size, value, bound = struct.unpack_from("<IIIIQI", result)
    return dict(status=status, offset=offset, steps=spent, size=size, value=value, bound=bound)


if __name__ == "__main__":
    e = Engine()
    img = bytes.fromhex("a743521a010000000200000000000000010000002a0000000000000000000000")
    for name, im, budget in (("answer", img, CAP), ("bad magic", bytes(24), CAP)):
        r, c = e.call(im, b"", budget)
        print(name, fields(r), c.as_dict())
