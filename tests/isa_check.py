"""Bounded instruction emulation of the reviewed flat engine, before native checks."""
from pathlib import Path
import struct
import unicorn as uc
from unicorn import x86_const as x
from cases import cases, image, cell

ROOT = Path(__file__).resolve().parents[1]
CODE, BOX, TOP = 0x200000, 0x500000, 0x901f88
END = CODE + 0x7000
SAVE = [x.UC_X86_REG_RBX, x.UC_X86_REG_RBP, x.UC_X86_REG_RDI,
        x.UC_X86_REG_RSI, x.UC_X86_REG_R12, x.UC_X86_REG_R13,
        x.UC_X86_REG_R14, x.UC_X86_REG_R15]


def scope(p, n, lo, hi):
    return lo <= p <= hi - n


def new_cpu(blob, code=CODE, box=BOX, top=TOP):
    cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
    cpu.mem_map(code, 0x8000)
    cpu.mem_write(code, blob)
    cpu.mem_protect(code, 0x8000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    rw = uc.UC_PROT_READ | uc.UC_PROT_WRITE
    cpu.mem_map(box, 16384, rw)
    cpu.mem_map(top & ~8191, 8192, rw)
    return cpu


def exercise(extra=False, compact=False, layout=(CODE,BOX,TOP), *, candidate=None, more=()):
    CODE, BOX, TOP = layout
    END = CODE + 0x7000
    import control
    path = "out/compact.bin" if compact else ("out/extended.bin" if extra else "out/engine.bin")
    blob = (ROOT / path).read_bytes() if candidate is None else candidate
    cpu = new_cpu(blob,CODE,BOX,TOP)
    touched = []
    violations = []
    written = bytearray(6144)

    def watch(cpu, access, address, size, _value, _state):
        def inside(lo, hi):
            return scope(address, size, lo, hi)
        def local(lo, hi):
            return inside(BOX + lo, BOX + hi)
        if inside(TOP - 128, TOP + (8 if access == uc.UC_MEM_READ else 0)):
            return
        if local(10240, 16384):
            start = address - (BOX+10240)
            if access == uc.UC_MEM_WRITE:
                written[start:start+size] = b'\1'*size
                return
            if all(written[start:start+size]):
                return
            # Fail even when the value from a previous call happens to match.
            violations.append(('uninitialized private read',start,size))
            cpu.emu_stop()
            return
        if local(0, 288):
            return
        if access == uc.UC_MEM_READ:
            if inside(CODE, CODE+len(blob)) or local(496, 508):
                return
            if local(1024, 1024+min(8208, len(buf))):
                return
            if local(512, 512+min(256, len(data))):
                touched.append((address-BOX-512, size))
                return
        violations.append((cpu.reg_read(x.UC_X86_REG_RIP)-CODE, access, address, size))
        cpu.emu_stop()

    cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, watch)
    trials = 0
    from itertools import chain
    from apps import guest_cases
    samples = chain(control.trials(), guest_cases()) if extra else cases()
    for name, buf, data, budget, want in chain(samples,more):
        if name == "actual full W":
            # The full run is checked natively and inside PCP-OS.
            continue
        if name == "budget sweep" and budget not in (0, 1, 512, 1023):
            continue
        written[:] = bytes(6144)
        touched.clear()
        cpu.mem_write(BOX, b"\xd3" * 16384)
        cpu.mem_write(BOX+496, struct.pack("<III", len(buf), len(data), budget))
        cpu.mem_write(BOX+512, data[:256])
        cpu.mem_write(BOX+1024, buf[:8208])
        cpu.mem_write(TOP, struct.pack("<Q", END))
        cpu.reg_write(x.UC_X86_REG_RSP, TOP)
        cpu.reg_write(x.UC_X86_REG_RCX, BOX)
        cpu.reg_write(x.UC_X86_REG_EFLAGS, 2)
        for i, reg in enumerate(SAVE):
            cpu.reg_write(reg, 0x123456789abcdef0+i)
        cpu.emu_start(CODE, END, count=200000)
        if violations or cpu.reg_read(x.UC_X86_REG_RIP) != END:
            raise ValueError(name, "access or control", violations)
        if cpu.reg_read(x.UC_X86_REG_RSP) != TOP+8 or cpu.reg_read(x.UC_X86_REG_EFLAGS) & 1024:
            raise ValueError(name, "postcondition")
        if any(cpu.reg_read(reg) != 0x123456789abcdef0+i for i, reg in enumerate(SAVE)):
            raise ValueError(name, "nonvolatile register")
        got = bytes(cpu.mem_read(BOX, 288))
        if got != want or bytes(cpu.mem_read(BOX+10240, 6144)) != bytes(6144):
            raise ValueError(name, trials, got[:28].hex(), want[:28].hex())
        if (want[0] in range(1,16) or (not extra and want[0] == 36)) and touched:
            raise ValueError(name, "unexpected input access", touched)
        trials += 1
    print("bounded instruction emulations", trials)
    return trials


if __name__ == "__main__":
    exercise()
    exercise(True)
    exercise(True, True)
    # Distinct high halves, then place the mailbox across a 4 GiB boundary.
    exercise(True, True, (0x123400200000,0x7f1234560000,0x555500901f88))
    exercise(True, True, (0x7f1234560000,0x1ffffe000,0x333300901f88))
