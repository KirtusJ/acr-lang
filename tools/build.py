"""Assemble engine/run.s via LLVM, compare each native payload byte to the flat engine."""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"


def call(*cmd):
    subprocess.run(cmd, cwd=ROOT, check=True, timeout=60)


def assembly(src, target, output):
    call(os.getenv("CLANG", "clang"), "-c", "-target", target, src, "-o", output)


def assemble_flat(asm, obj, flat):
    assembly(asm, "x86_64-unknown-none-elf", obj)
    call(os.getenv("LLD", "lld"), "-flavor", "gnu", "-m", "elf_x86_64", "-Ttext=0",
         "--oformat=binary", "--entry=emp_run", "-o", flat, obj)
    blob = flat.read_bytes()
    if not 0 < len(blob) <= 16384:
        raise RuntimeError("invalid flat image extent")
    return blob


def build(extended=False, compact=False):
    OUT.mkdir(exist_ok=True)
    name = "emperor_b1" if extended else "emperor_b0"
    asm = ROOT / ("engine/extended.s" if extended else "engine/run.s")
    flat = OUT / ("extended.bin" if extended else "engine.bin")
    if compact:
        name, asm, flat = "emperor", ROOT/"engine/compact.s", OUT/"compact.bin"
    obj = OUT / (name + ".o")
    blob = assemble_flat(asm, obj, flat)
    lld = os.getenv("LLD", "lld")
    print("engine", len(blob), hashlib.sha256(blob).hexdigest())
    if sys.platform == "win32":
        host = OUT / (name + ".dll")
        call(os.getenv("CLANG", "clang"), "-c", "-target", "x86_64-pc-windows-msvc",
             "-Wa,-defsym,EMP_COFF=1", asm, "-o", OUT / (name + ".obj"))
        call(lld, "-flavor", "link", "/dll", "/noentry", "/nodefaultlib",
             "/timestamp:0", "/export:emp_run", "/export:acr_run", "/out:" + str(host), OUT / (name + ".obj"))
    elif sys.platform == "linux":
        # The public entry is the same on all platforms. This adapter converts RDI to RCX.
        host = OUT / (name + ".so")
        assembly("tools/sysv.s", "x86_64-unknown-linux-gnu", OUT / "sysv.o")
        call(lld, "-flavor", "gnu", "-m", "elf_x86_64", "-shared", "-Bsymbolic",
             "-z", "noexecstack", "-o", host, OUT / "sysv.o", obj)
    else:
        raise RuntimeError("use flat output on this target, no native test driver")
    if host.read_bytes().count(blob) != 1:
        raise RuntimeError("host text is not an exact copy")
    print("identical bytes in", host.name)


if __name__ == "__main__":
    build()
    build(True)
    build(compact=True)
