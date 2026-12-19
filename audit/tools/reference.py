"""Instruction counts for reference/lib.rs under Unicorn (audit only).

reference/lib.rs is compiled unchanged for x86_64-unknown-none and linked with a
small audit entry (refshim.rs). The ELF is loaded into the emulator. It is never
run natively. Counting follows engine.py: a REP instruction counts once and its
iterations are reported separately.
"""
from pathlib import Path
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
import blocks  # noqa: E402

BASE, DATA, STACK, RET = 0x400000, 0x800000, 0xa00000, 0x7fff0000
CAP = 1 << 20


OLD_DECODE = """fn decode(image: &[u8], pc: usize) -> Cell {
    let at = cell_offset(pc);
    Cell {
        op: image[at],
        x: image[at + 1] as usize,
        y: image[at + 2] as usize,
        z: image[at + 3] as usize,
        k: read_u32(image, at + 4),
    }
}
"""
NEW_DECODE = """#[inline(always)]
fn decode(image: &[u8], pc: usize) -> Cell {
    let at = cell_offset(pc);
    // One range check for the whole cell instead of one per byte.
    let c: &[u8; CELL_SIZE] = match image[at..at + CELL_SIZE].try_into() {
        Ok(c) => c,
        Err(_) => unreachable!(),
    };
    Cell {
        op: c[0],
        x: c[1] as usize,
        y: c[2] as usize,
        z: c[3] as usize,
        k: u32::from_le_bytes([c[4], c[5], c[6], c[7]]),
    }
}
"""


def variant_source(variant):
    """Experimental copies for counting only. reference/lib.rs is never edited.
    window: decode a cell through one 8-byte window and inline it.
    masked: window, and mask register indices in execute (validated already)."""
    import re
    src = (ROOT / "reference" / "lib.rs").read_text(encoding="utf8")
    if variant == "frozen":
        return ROOT / "reference" / "lib.rs"
    if src.count(OLD_DECODE) != 1:
        raise RuntimeError("unanticipated reference source")
    src = src.replace(OLD_DECODE, NEW_DECODE)
    if variant == "masked":
        head, body = src.split("fn execute(", 1)
        body, tail = body.split("fn put_u32(", 1)
        body, n1 = re.subn(r"\br\[c\.([xyz])\]", r"r[c.\1 & 15]", body)
        body, n2 = re.subn(r"\bb\[c\.([xz])\]", r"b[c.\1 & 7]", body)
        if (n1, n2) != (24, 5):
            raise RuntimeError(f"unanticipated execute body {n1} {n2}")
        src = head + "fn execute(" + body + "fn put_u32(" + tail
    elif variant != "window":
        raise ValueError(variant)
    path = BUILD / f"reference_{variant}.rs"
    path.write_text(src, encoding="utf8", newline="\n")
    return path


def build(opt, variant="frozen"):
    out = BUILD / f"ref_{opt}_{variant}"
    out.mkdir(parents=True, exist_ok=True)
    (BUILD / "tmp").mkdir(exist_ok=True)
    env = dict(os.environ, TMP=str(BUILD / "tmp"), TEMP=str(BUILD / "tmp"))
    common = ["rustc", "--edition=2021", "--target", "x86_64-unknown-none", "-C", "panic=abort",
              "-C", f"opt-level={opt}", "-C", "codegen-units=1", "-C", "relocation-model=static"]

    def call(*cmd):
        subprocess.run(cmd, cwd=ROOT, env=env, check=True, timeout=300)
    rlib = out / "libemperor_ref.rlib"
    call(*common, "--crate-name", "emperor_ref", "--crate-type=rlib", str(variant_source(variant)), "-o", str(rlib))
    lib = out / "libshim.a"
    call(*common, "--crate-name", "shim", "--crate-type=staticlib", "-C", "lto=fat",
         "--extern", "emperor_ref=" + str(rlib), "audit/tools/refshim.rs", "-o", str(lib))
    elf = out / "ref.elf"
    call("lld", "-flavor", "gnu", "-m", "elf_x86_64", "--gc-sections", "-static", "--entry=ref_run",
         f"-Ttext={BASE:#x}", "-o", str(elf), str(lib))
    return elf


class Reference:
    def __init__(self, opt="3", variant="frozen"):
        self.elf = build(opt, variant)
        self.cpu = cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
        lo, hi = None, 0
        with open(self.elf, "rb") as fh:
            elf = ELFFile(fh)
            segs = [(s["p_vaddr"], s.data(), s["p_memsz"]) for s in elf.iter_segments()
                    if s["p_type"] == "PT_LOAD"]
            symtab = elf.get_section_by_name(".symtab")
            self.sym = {s.name: (s["st_value"], s["st_size"]) for s in symtab.iter_symbols() if s.name}
            text = elf.get_section_by_name(".text")
            self.text_lo, self.text = text["sh_addr"], text.data()
        lo = min(v for v, _, _ in segs) & ~0xfff
        hi = (max(v + m for v, _, m in segs) + 0xfff) & ~0xfff
        cpu.mem_map(lo, hi - lo)
        for v, d, _ in segs:
            cpu.mem_write(v, d)
        cpu.mem_map(DATA, 0x10000)
        cpu.mem_map(STACK, 0x40000)
        self.top = STACK + 0x3ff00 + 8          # RSP = 8 mod 16 at entry
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        self.rep_at, self.indirect, self.cond_at = set(), set(), {}
        self.ncode = 0
        for i in md.disasm(self.text, self.text_lo):
            self.ncode += 1
            if i.mnemonic.startswith("rep"):
                self.rep_at.add(i.address)
            if i.mnemonic == "jmp" and not i.op_str.startswith("0x"):
                self.indirect.add(i.address)
            if i.mnemonic.startswith("j") and i.mnemonic != "jmp":
                self.cond_at[i.address] = i.address + i.size
        self.panic = {v for n, (v, _) in self.sym.items() if "panic" in n}
        cpu.hook_add(uc.UC_HOOK_CODE, self._code)
        cpu.hook_add(uc.UC_HOOK_MEM_WRITE, self._write)
        self.s = None

    def _code(self, cpu, addr, size, _):
        s = self.s
        if addr == s[0] and addr in self.rep_at:
            s[2] += 1
            return
        nxt = self.cond_at.get(s[0])
        if nxt is not None:
            s[5] += 1
            if addr != nxt:
                s[6] += 1
        s[0] = addr
        s[1] += 1
        if addr in self.rep_at:
            s[2] -= 1                           # the terminating visit
        elif addr in self.indirect:
            s[3] += 1
        elif addr in self.panic:
            s[7] = 1
            cpu.emu_stop()

    def _write(self, cpu, access, addr, size, value, _):
        if STACK <= addr < STACK + 0x40000 and addr < self.s[4]:
            self.s[4] = addr

    def call(self, image, data=b"", budget=CAP, check=True):
        cpu = self.cpu
        cpu.mem_write(DATA, bytes(0x10000))
        cpu.mem_write(DATA + 0x1000, image)
        cpu.mem_write(DATA + 0x4000, data)
        cpu.mem_write(self.top, struct.pack("<Q", RET))
        for reg, v in ((x.UC_X86_REG_RSP, self.top), (x.UC_X86_REG_RDI, DATA + 0x1000),
                       (x.UC_X86_REG_RSI, len(image)), (x.UC_X86_REG_RDX, DATA + 0x4000),
                       (x.UC_X86_REG_RCX, len(data)), (x.UC_X86_REG_R8, budget),
                       (x.UC_X86_REG_R9, DATA), (x.UC_X86_REG_EFLAGS, 2)):
            cpu.reg_write(reg, v)
        self.s = [0, 0, 0, 0, self.top, 0, 0, 0]
        try:
            cpu.emu_start(self.sym["ref_run"][0], RET)
        except uc.UcError:
            if cpu.reg_read(x.UC_X86_REG_RIP) != RET:
                raise
        if self.s[7]:
            raise RuntimeError("reference reached a panic path")
        got = bytes(cpu.mem_read(DATA, 288))
        if check and got != blocks.run(image, data, budget).encode():
            raise RuntimeError("reference and oracle differ, counts withheld")
        s = self.s
        return got, dict(insn=s[1], rep=s[2], indirect=s[3], stack=s[4] - self.top,
                         cond=s[5], taken=s[6])


if __name__ == "__main__":
    for opt in ("3", "s"):
        r = Reference(opt)
        img = bytes.fromhex("a743521a010000000200000000000000010000002a0000000000000000000000")
        print(opt, len(r.text), "text bytes", r.ncode, "insn decoded", len(r.indirect), "indirect jumps",
              len(r.rep_at), "rep sites", sorted(n for n in r.sym if "panic" in n)[:4])
        print(r.call(img)[1], r.call(bytes(24))[1])
