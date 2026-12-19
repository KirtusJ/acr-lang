"""Build a no_std caller. Only LLVM and rustc are needed for compilation."""
import os
import subprocess
from build import ROOT, OUT, assembly, call

TARGET = "x86_64-unknown-none"
HOST = "x86_64-pc-windows-msvc"


def check(ok, what):
    if not ok:
        raise RuntimeError(what)


def rust(target):
    label = "win" if target == HOST else "guest"
    folder = OUT / label
    folder.mkdir(exist_ok=True)
    crate = folder / "libemperor_abi.rlib"
    archive = folder / ("driver.lib" if target == HOST else "driver.a")
    common = [os.getenv("RUSTC","rustc"), "--edition=2024", "--target", target,
              "-C","panic=abort","-C","opt-level=s","-C","codegen-units=1","-Dwarnings"]
    call(*common, "--crate-name", "emperor_abi", "--crate-type=rlib", "rust/lib.rs","-o",crate)
    imported = ["--extern", "emperor_abi="+str(crate)]
    call(*common, "--crate-type=staticlib","-C","lto=fat",*imported, "rust/driver.rs","-o",archive)
    bad = subprocess.run([*common,"--crate-type=lib","--emit=metadata",*imported,
                          "rust/alias-fail.rs","-o",folder/"fail.rmeta"],
                         cwd=ROOT,timeout=60,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    check(bad.returncode != 0 and b"error[E0499]" in bad.stdout, bad.stdout[:350])
    return archive


def build(guest):
    OUT.mkdir(exist_ok=True)
    lld = os.getenv("LLD","lld")
    if guest:
        archive = rust(TARGET)
        assembly("pcpos/rust.s","x86_64-unknown-none-elf",OUT/"rust.o")
        dest = OUT/"rust.elf"
        call(lld,"-flavor","gnu","-m","elf_x86_64","--gc-sections",
             "-T","pcpos/guest.ld",OUT/"rust.o",archive,OUT/"emperor.o","-o",dest)
    else:
        archive = rust(HOST)
        assembly("rust/win-mem.s",HOST,OUT/"win-mem.obj")
        dest = OUT/"rust.dll"
        call(lld,"-flavor","link","/machine:x64","/dll","/noentry","/nodefaultlib",
             "/timestamp:0","/opt:ref","/export:test_invoke","/out:"+str(dest),
             archive,OUT/"emperor.obj",OUT/"win-mem.obj")
    flat = (OUT/"compact.bin").read_bytes()
    check(flat and dest.read_bytes().count(flat)==1,"expected exact compact engine")
    return dest
