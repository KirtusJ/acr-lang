"""Bounded Unicorn harness for the B0 x86-64 entry (spec/abi.md).
Emulation only. Counts are Unicorn instruction counts, not hardware timings."""
import os, struct
from unicorn import (Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_MEM_READ,
                     UC_HOOK_MEM_WRITE, UC_HOOK_MEM_UNMAPPED, UcError,
                     UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC)
from unicorn.x86_const import *

HERE = os.path.dirname(os.path.abspath(__file__))
CODE, MBOX, STACK, RETPAGE = 0x1000000, 0x2000000, 0x3000000, 0x4000000
RSP0 = STACK + 0x800
RET = RETPAGE + 0x10
SAVED = [UC_X86_REG_RBX, UC_X86_REG_RBP, UC_X86_REG_RSI, UC_X86_REG_RDI,
         UC_X86_REG_R12, UC_X86_REG_R13, UC_X86_REG_R14, UC_X86_REG_R15]
ALLREG = SAVED + [UC_X86_REG_RAX, UC_X86_REG_RDX, UC_X86_REG_R8, UC_X86_REG_R9,
                  UC_X86_REG_R10, UC_X86_REG_R11]


class Kernel:
    def __init__(self, name, bindir=None, code=None):
        if code is None:
            with open(os.path.join(bindir or os.path.join(HERE, "bin"),
                                   name + ".bin"), "rb") as f:
                code = f.read()
        self.name, self.code = name, code
        mu = self.mu = Uc(UC_ARCH_X86, UC_MODE_64)
        mu.mem_map(CODE, 0x1000 * (1 + len(code) // 0x1000),
                   UC_PROT_READ | UC_PROT_EXEC)
        mu.mem_write(CODE, code)
        mu.mem_map(MBOX, 0x4000, UC_PROT_READ | UC_PROT_WRITE)
        mu.mem_map(STACK, 0x1000, UC_PROT_READ | UC_PROT_WRITE)
        mu.mem_map(RETPAGE, 0x1000, UC_PROT_READ | UC_PROT_EXEC)
        mu.mem_write(RETPAGE, b"\xf4" * 0x1000)
        self.trace = False
        mu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, self._mem)
        mu.hook_add(UC_HOOK_MEM_UNMAPPED, self._unmapped)
        self._code_hook = None
        self._jcc = {}

    def _mem(self, mu, access, addr, size, value, _):
        end = addr + size
        if MBOX <= addr and end <= MBOX + 0x4000:
            return
        if RSP0 - 128 <= addr and end <= RSP0 + 40:
            return
        if access == UC_MEM_READ and CODE <= addr and end <= CODE + len(self.code):
            return
        self.viol.append((access, addr, size))

    def _unmapped(self, mu, access, addr, size, value, _):
        self.viol.append(("unmapped", addr, size))
        return False

    def _count(self, mu, addr, size, _):
        self.insns += 1
        j = self._jcc.get(addr)
        if j is None:
            b = bytes(mu.mem_read(addr, 2))
            j = self._jcc[addr] = (0x70 <= b[0] <= 0x7f or b[0] == 0xe3 or
                                   (b[0] == 0x0f and 0x80 <= b[1] <= 0x8f))
        self.jccs += j

    def call(self, image, data=b"", budget=1048576, *, len_image=None,
             len_input=None, fill=0xA5, count=False, limit=400000, seed=None):
        """Returns dict(result, problems, insns, jccs). image/data are the bytes
        stored; len_* override the transported length fields."""
        mu = self.mu
        if seed is None:
            box = bytearray([fill]) * 0x4000
        else:
            import random
            box = bytearray(random.Random(seed).randbytes(0x4000))
        li = len(image) if len_image is None else len_image
        ld = len(data) if len_input is None else len_input
        box[496:512] = struct.pack("<IIII", li, ld, budget, 0xDEADBEEF)
        box[512:512 + min(len(data), 256)] = data[:256]
        box[1024:1024 + min(len(image), 8208)] = image[:8208]
        before = bytes(box)
        mu.mem_write(MBOX, before)
        stack = bytes([0x5A]) * 0x1000
        mu.mem_write(STACK, stack)
        mu.mem_write(RSP0, struct.pack("<Q", RET))
        regs = {}
        for i, r in enumerate(ALLREG):
            regs[r] = 0x1111111111111111 * (i + 1) & 0xFFFFFFFFFFFFFFFF
            mu.reg_write(r, regs[r])
        mu.reg_write(UC_X86_REG_RCX, MBOX)
        mu.reg_write(UC_X86_REG_RSP, RSP0)
        mu.reg_write(UC_X86_REG_EFLAGS, 0x2)
        self.viol, self.insns, self.jccs = [], 0, 0
        if count and self._code_hook is None:
            self._code_hook = mu.hook_add(UC_HOOK_CODE, self._count,
                                          begin=CODE, end=CODE + len(self.code))
        elif not count and self._code_hook is not None:
            mu.hook_del(self._code_hook)
            self._code_hook = None
        problems = []
        try:
            mu.emu_start(CODE, RET, count=limit)
        except UcError as e:
            problems.append(f"emulation error {e}")
        rip = mu.reg_read(UC_X86_REG_RIP)
        if rip != RET:
            problems.append("did not return" if CODE <= rip < CODE + len(self.code)
                            else "control left the code")
        else:
            if mu.reg_read(UC_X86_REG_RSP) != RSP0 + 8:
                problems.append("stack position")
            for r in SAVED:
                if mu.reg_read(r) != regs[r]:
                    problems.append("callee-saved register changed")
                    break
            if mu.reg_read(UC_X86_REG_EFLAGS) & 0x400:
                problems.append("direction flag set")
        after = bytes(mu.mem_read(MBOX, 0x4000))
        if after[288:10240] != before[288:10240]:
            problems.append("preserved mailbox bytes changed")
        if any(after[10240:]):
            problems.append("private storage not zero")
        st = bytes(mu.mem_read(STACK, 0x1000))
        lo, hi = RSP0 - 128 - STACK, RSP0 + 40 - STACK
        if st[:lo] != stack[:lo] or st[hi:] != stack[hi:]:
            problems.append("stack written outside the permitted window")
        if self.viol:
            problems.append(f"memory access outside contract x{len(self.viol)}")
        return {"result": after[:288], "problems": problems,
                "insns": self.insns, "jccs": self.jccs}
