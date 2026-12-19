"""Shared build and emulation support for the decode checks.

Rust sources are compiled for x86_64-unknown-none and the resulting ELF is
interpreted by Unicorn. No compiled artifact is executed on the host.
Build products are written to audit/_build/rust only.
"""
from pathlib import Path
import hashlib
import os
import re
import struct
import subprocess
import sys

sys.dont_write_bytecode = True

import unicorn as uc
from unicorn import x86_const as x
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
BUILD = ROOT / "audit" / "_build" / "rust"
HISTORICAL = ROOT / "reference" / "lib.rs"
PROPOSED = ROOT / "audit" / "rust" / "lib.rs"
EVIDENCE = ROOT / "audit" / "rust" / "evidence"
CAP = 1 << 20

sys.path.insert(0, str(ROOT / "tools"))
import blocks  # noqa: E402  test oracle, read only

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

# The proposed routine and two alternatives kept for comparison only.
VARIANTS = {
    "proposed": """fn decode(image: &[u8], pc: usize) -> Cell {
    // Select the whole cell once. The fixed length of `cell` puts every
    // index below in bounds without a further check.
    let cell = &image[cell_offset(pc)..][..CELL_SIZE];
    Cell {
        op: cell[0],
        x: cell[1] as usize,
        y: cell[2] as usize,
        z: cell[3] as usize,
        k: read_u32(cell, 4),
    }
}
""",
    "range": """fn decode(image: &[u8], pc: usize) -> Cell {
    let at = cell_offset(pc);
    let cell = &image[at..at + CELL_SIZE];
    Cell {
        op: cell[0],
        x: cell[1] as usize,
        y: cell[2] as usize,
        z: cell[3] as usize,
        k: read_u32(cell, 4),
    }
}
""",
    "inline": None,     # the proposed text with #[inline] in front
}
VARIANTS["inline"] = "#[inline]\n" + VARIANTS["proposed"]
# A deliberately wrong routine. The differential test must reject it.
VARIANTS["control"] = VARIANTS["proposed"].replace("read_u32(cell, 4)", "read_u32(cell, 3)")


def source_text(name):
    """Evaluator source for 'historical' or a named decode variant."""
    text = HISTORICAL.read_text(encoding="utf8")
    if name == "historical":
        return text
    if text.count(OLD_DECODE) != 1:
        raise RuntimeError("the historical decode routine was not found exactly once")
    return text.replace(OLD_DECODE, VARIANTS[name])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rustc(*args):
    (BUILD / "tmp").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TMP=str(BUILD / "tmp"), TEMP=str(BUILD / "tmp"))
    subprocess.run(["rustc", "--remap-path-prefix="+str(ROOT)+"=.", "--edition=2021", "--target", "x86_64-unknown-none", "-C", "panic=abort",
                    "-C", "codegen-units=1", "-C", "relocation-model=static", *args],
                   cwd=ROOT, env=env, check=True, timeout=300)


def link(archive, entry, out, keep=()):
    env = dict(os.environ, TMP=str(BUILD / "tmp"), TEMP=str(BUILD / "tmp"))
    subprocess.run(["lld", "-flavor", "gnu", "-m", "elf_x86_64", "--gc-sections", "-static",
                    f"--entry={entry}", *(f"--undefined={k}" for k in keep),
                    "-Ttext=0x400000", "-o", str(out), str(archive)],
                   cwd=ROOT, env=env, check=True, timeout=120)


def build_evaluator(name, opt="3", flags=()):
    """ELF containing the evaluator `name` behind check/entry.rs."""
    tag = f"{name}_O{opt}" + ("_" + digest(" ".join(flags).encode())[:6] if flags else "")
    out = BUILD / tag
    out.mkdir(parents=True, exist_ok=True)
    src = out / "evaluator.rs"
    src.write_text(source_text(name), encoding="utf8", newline="\n")
    if name == "proposed" and src.read_bytes() != PROPOSED.read_bytes():
        raise RuntimeError("audit/rust/lib.rs differs from the proposed variant")
    common = ["-C", f"opt-level={opt}", *flags]
    rlib = out / "libevaluator.rlib"
    rustc(*common, "--crate-name", "evaluator", "--crate-type=rlib", str(src), "-o", str(rlib))
    lib = out / "libentry.a"
    rustc(*common, "-C", "lto=fat", "--crate-name", "entry", "--crate-type=staticlib",
          "--extern", "evaluator=" + str(rlib), str(HERE / "entry.rs"), "-o", str(lib))
    elf = out / "evaluator.elf"
    link(lib, "evaluate", elf)
    return elf


IMAGE_PAGE = 0x800000        # three pages, the outer two stay unmapped
INPUT = 0x900000
RESULT = 0x910000
STACK = 0xa00000
RETURN = 0x7fff0000


class Machine:
    """One loaded ELF. Arguments follow the System V convention."""

    def __init__(self, elf):
        self.cpu = cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
        with open(elf, "rb") as fh:
            f = ELFFile(fh)
            segs = [(s["p_vaddr"], s.data(), s["p_memsz"]) for s in f.iter_segments()
                    if s["p_type"] == "PT_LOAD"]
            self.sym = {s.name: (s["st_value"], s["st_size"])
                        for s in f.get_section_by_name(".symtab").iter_symbols() if s.name}
            text = f.get_section_by_name(".text")
            self.text_at, self.text = text["sh_addr"], text.data()
        lo = min(v for v, _, _ in segs) & ~0xfff
        hi = (max(v + m for v, _, m in segs) + 0xfff) & ~0xfff
        cpu.mem_map(lo, hi - lo)
        for v, d, _ in segs:
            cpu.mem_write(v, d)
        # Image area: 0x801000..0x804000 mapped, guard pages on both sides.
        cpu.mem_map(IMAGE_PAGE + 0x1000, 0x3000)
        cpu.mem_map(INPUT, 0x10000)                 # any u16 input length
        cpu.mem_map(RESULT, 0x1000)
        cpu.mem_map(STACK, 0x40000)
        self.top = STACK + 0x3ff08
        # Any core panic routine or the handler itself ends the call.
        self.panic_at = sorted({v for n, (v, _) in self.sym.items() if "panic" in n or "begin_unwind" in n})
        if not self.panic_at:
            raise RuntimeError("panic handler symbol not found")
        self.panicked = False
        for a in self.panic_at:
            cpu.hook_add(uc.UC_HOOK_CODE, self._panic, begin=a, end=a)
        self.reads = None
        cpu.hook_add(uc.UC_HOOK_MEM_READ, self._read, begin=IMAGE_PAGE + 0x1000, end=IMAGE_PAGE + 0x4000 - 1)

    def _panic(self, cpu, addr, size, _):
        self.panicked = True
        cpu.emu_stop()

    def _read(self, cpu, access, addr, size, value, _):
        lo, hi = self.window
        if addr < lo or addr + size > hi:
            self.outside.append((addr - lo, size))

    def place(self, data, where, before=b"", after=b""):
        """Write `data` into the image area and return its address.
        where = 'end': last byte is the last mapped byte before a guard page.
        where = 'start': first byte is the first mapped byte after a guard page.
        where = 'middle': surrounded by the given neighbour bytes."""
        lo, hi = IMAGE_PAGE + 0x1000, IMAGE_PAGE + 0x4000
        self.cpu.mem_write(lo, b"\xee" * 0x3000)
        if where == "end":
            addr = hi - len(data)
        elif where == "start":
            addr = lo
        else:
            addr = lo + 0x800
            self.cpu.mem_write(addr - len(before), before)
            self.cpu.mem_write(addr + len(data), after)
        self.cpu.mem_write(addr, data)
        self.window = (addr, addr + len(data))
        self.outside = []
        return addr

    def call(self, symbol, args, limit=0):
        cpu = self.cpu
        cpu.mem_write(self.top, struct.pack("<Q", RETURN))
        cpu.reg_write(x.UC_X86_REG_RSP, self.top)
        cpu.reg_write(x.UC_X86_REG_EFLAGS, 2)
        regs = (x.UC_X86_REG_RDI, x.UC_X86_REG_RSI, x.UC_X86_REG_RDX,
                x.UC_X86_REG_RCX, x.UC_X86_REG_R8, x.UC_X86_REG_R9)
        for reg, v in zip(regs, args):
            cpu.reg_write(reg, v)
        self.panicked = False
        self.fault = None
        try:
            cpu.emu_start(self.sym[symbol][0], RETURN, count=limit)
        except uc.UcError as exc:
            if cpu.reg_read(x.UC_X86_REG_RIP) != RETURN:
                self.fault = str(exc)
        if not self.panicked and self.fault is None and cpu.reg_read(x.UC_X86_REG_RIP) != RETURN:
            self.fault = "did not return"

    def evaluate(self, image, data=b"", budget=CAP, where="end", before=b"", after=b""):
        """Returns ('ok', 288 bytes) or ('panic', b'') or ('fault', text)."""
        addr = self.place(image, where, before, after)
        self.cpu.mem_write(INPUT, data)
        self.cpu.mem_write(RESULT, b"\xcc" * 288)
        self.call("evaluate", (addr, len(image), INPUT, len(data), budget, RESULT))
        if self.panicked:
            return "panic", b""
        if self.fault:
            return "fault", self.fault.encode()
        return "ok", bytes(self.cpu.mem_read(RESULT, 288))


def cell(op, a=0, b=0, c=0, k=0):
    return bytes([op, a, b, c]) + k.to_bytes(4, "little")


def image(cells, profile=1, size=0, output=0):
    return struct.pack("<4sBBHHHHH", bytes.fromhex("a743521a"), 1, profile, 0,
                       len(cells), size, output, 0) + b"".join(cells)


def extract(text, pattern):
    m = re.search(pattern, text, re.S | re.M)
    if not m:
        raise RuntimeError("source item not found: " + pattern)
    return m.group(0)
