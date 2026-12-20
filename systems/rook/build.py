"""Build the two BIOS guests from source using LLVM and Python's standard library."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

SRC = Path(__file__).resolve().parent
ROOT = SRC.parents[1]
OUT = ROOT / "out"
TARGETS = ("02", "scientific")
CONTROLS = {"masked": "MASK_TIMER", "dirty": "TEST_DIRTY_OUTPUT", "full": "TEST_FULL_CHANNEL"}
# SHA-256 of the original Core images and the native/x64 example streams.
PINS = {
    "policy": "57b1016e70697ddccebe8bfa69a8099448de4d1d301a5ff27e5c0524edb649a8",
    "source": "41deb78c258401fcc52addf89f07a1f19aa48311426102599af739c8d365de2d",
    "sink": "a88ca4bf6913bd03a63429f2988b0362cd6d56a9b1d8bccc0cef5fade99b5fa5",
    "beacon": "41deb78c258401fcc52addf89f07a1f19aa48311426102599af739c8d365de2d",
    "number": "c09d3bbd498ea87087dd3d483923e031814a816b78e5682954218126225e375f",
    "exact": "33918de9fdb5c9ce5af49e9aeb425b36da37626b3ee91f226ef5cdddec6dfcd2",
    "guide": "f2e8ad2d2de70814d84669b07009eee5c919a3df57bc7092a228661182e90dad",
    "sequence": "d3c9067236356a4bccd3da3971a0d772b358c8be2fc664f2abb6d55b9d485080",
    "claim": "d06c8565deafc8db5c15acf6e7b617834656b30820a7f772fc678ef80a6926a4",
    "sum": "72566130d1afca227446b5f3ba5ba79e761fb7002debfc54b0f140d2a64ba188",
}


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def binary(name):
    program = shutil.which(name)
    require(program, f"Executable missing: {name}")
    return Path(program).resolve()


def verify_disk(image, payload, streams):
    require(len(image) == 1048576 and image[510:512] == b"\x55\xaa", "Invalid boot record")
    require(0 < len(payload) <= 127 * 512, "Payload outside BIOS read")
    require(image[512:] == payload.ljust(1048576 - 512, b"\0"), "Invalid disk contents")
    # Decode the actual disk address packets. Exercise the 64 KiB split.
    packets = b"".join(struct.pack("<BBHHHQ", 16, 0, *values) for values in
                       [(64, 0x8000, 0, 1), (63, 0, 0x1000, 65)])
    boot = image[:512]
    require(boot.count(packets) == 1, "Missing or ambiguous BIOS packets")
    pos = boot.index(packets)
    ram = bytearray(0x20000)
    for offset in (pos, pos + 16):
        _, _, count, base, segment, sector = struct.unpack_from("<BBHHHQ", boot, offset)
        address = segment * 16 + base
        ram[address:address + count * 512] = image[sector * 512:(sector + count) * 512]
    require(ram[0x8000:0x8000 + len(payload)] == payload, "Payload reconstruction failed")
    for name, data in streams.items():
        require(sha256(data).hexdigest() == PINS[name], f"Unexpected {name} bytes")
        copies = 2 if name in ("beacon", "source") else 1
        require(payload.count(data) == copies, f"Wrong count for {name}")


def make(work, variant, cc, ld, zig, emx):
    scientific = variant == "scientific"
    cpu32, cpu64 = (("x86-freestanding", "x86_64-freestanding") if zig
                    else ("i386-none-elf", "x86_64-none-elf"))

    def run(*cmd):
        subprocess.run(cmd, check=True, cwd=work)

    def generate(script):
        env = dict(os.environ, PYTHONPATH=str(SRC / "02"))
        subprocess.run([sys.executable, "-B", SRC / script], cwd=work, env=env, check=True)

    generate("02/programs.py")
    if scientific:
        generate("scientific/calculator.py")
        generate("scientific/catalog.py")
    streams = {p.stem: p.read_bytes() for p in sorted(work.glob("*.emp"))}
    for name in ("claim", "sum"):
        example = ROOT / "native" / "x64" / "examples" / name
        dest = work / (name + ".bin")
        if emx:
            profile = ["--shared"] if name == "claim" else []
            run(emx, *profile, "--raw", example.with_suffix(".emx"), dest)
            run(emx, *profile, "check", dest)
            require(dest.read_bytes() == example.with_suffix(".bin").read_bytes(), name + " build")
        else:
            shutil.copyfile(example.with_suffix(".bin"), dest)
        streams[name] = dest.read_bytes()
    require(len(streams) == (10 if scientific else 6), "Unexpected program set")

    def assemble(source, output, target=cpu64, *extra):
        run(*cc, "-target", target, "-c", "-Wno-unused-command-line-argument", "-I.", "-I", ROOT,
            *extra, source, "-o", output)

    assemble(SRC / "boot.s", "boot.o", cpu32)
    run(*ld, "-m", "elf_i386", "-Ttext", "0x7c00", "--oformat", "binary", "boot.o", "-o", "boot.bin")
    boot = (work / "boot.bin").read_bytes()
    require(len(boot) == 512, "Boot sector length")
    assemble(SRC / "start.s", "start.o", cpu64, *(["-Wa,-defsym,SCIENTIFIC=1"] if scientific else []))
    assemble(ROOT / "engine" / "compact.s", "engine.o")
    assemble(ROOT / "native" / "x64" / "check.s", "check.o")
    flags = ["-target", cpu64, "-c", "-Os", "-Wall", "-Wextra", "-Werror", "-ffreestanding",
             "-mno-sse", "-mno-sse2", "-mno-mmx", "-mno-red-zone", "-fno-pie",
             "-fno-stack-protector", "-fno-asynchronous-unwind-tables", "-I.", "-I", SRC / "scientific"]
    if scientific:
        flags.append("-DSCIENTIFIC")
    flags.extend(f"-D{k.upper()}_SIZE={len(v)}" for k, v in streams.items())

    def link(*defines):
        run(*cc, *flags, *defines, SRC / "02" / "executive.c", "-o", "executive.o")
        run(*ld, "-T", SRC / "layout.ld", "--oformat", "binary", "start.o", "executive.o",
            "engine.o", "check.o", "-o", "linked.bin")
        payload = (work / "linked.bin").read_bytes()
        disk = (boot + payload).ljust(1048576, b"\0")
        verify_disk(disk, payload, streams)
        return disk, payload

    disk, payload = link()
    artifacts = {"Rook.img": disk, "payload.bin": payload, "boot.bin": boot}
    artifacts.update({p.name: p.read_bytes() for p in sorted(work.glob("*.emp"))})
    for control, define in CONTROLS.items():
        artifacts[f"controls/{control}.img"] = link("-D" + define)[0]
    output = OUT / ("rook-" + variant)
    (output / "controls").mkdir(exist_ok=True, parents=True)
    manifest = {name: sha256(data).hexdigest() for name, data in artifacts.items()}
    for name, data in artifacts.items():
        (output / name).write_bytes(data)
    (output / "sha256.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="ascii")
    print(f"rook-{variant}: {len(payload)} payload bytes, Rook.img SHA-256 {manifest['Rook.img']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    compiler = parser.add_mutually_exclusive_group()
    compiler.add_argument("--clang", default=os.getenv("CLANG", "clang"))
    compiler.add_argument("--zig", help="Zig executable for its bundled Clang")
    parser.add_argument("--lld", default=os.getenv("LLD", "ld.lld"))
    parser.add_argument("--emx", default=OUT / "emx.exe" if os.name == "nt" else None)
    args = parser.parse_args()
    cc = [binary(args.zig), "cc"] if args.zig else [binary(args.clang)]
    linker = binary(args.lld)
    ld = [linker]
    if linker.stem.lower() != "ld.lld":
        ld += ["-flavor", "gnu"]
    ld += ["--image-base=0"]
    emx = binary(args.emx) if args.emx else None
    OUT.mkdir(exist_ok=True)
    for variant in TARGETS:
        with tempfile.TemporaryDirectory(prefix="rook-build-", dir=OUT) as tmp:
            make(Path(tmp), variant, cc, ld, args.zig, emx)


if __name__ == "__main__":
    main()
