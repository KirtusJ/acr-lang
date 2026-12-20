"""Build two test executives. Optional boots use only disposable, offline virtual PCs."""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import guest
from build import assemble_flat
from guest import OUT, ROOT, need, boot, assembly, call, link, digest
import policy

GOOD = "AL2 012302028"
VETO = "AL2 01_______"


def check_engine(flat):
    # Compare the installed image with the current sources before packaging it.
    # tests/receipt2.py --rebuilt checks a named historical build separately.
    source = ROOT/"engine"/flat.with_suffix(".s").name
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        path = Path(temp)
        expected = assemble_flat(source, path/"check.o", path/"check.bin")
    need(flat.read_bytes() == expected, f"stale {flat.name}, run python -O tools/build.py")


def pe_check(path):
    # Lightweight checks of the linked test image. Trust the local build tools.
    buf = path.read_bytes()
    pe = struct.unpack_from("<I", buf, 60)[0]
    need(buf[:2] == b"MZ" and buf[pe:pe+6] == b"PE\0\0\x64\x86", "PE machine")
    n = struct.unpack_from("<H", buf, pe+6)[0]
    opt = pe+24
    need(struct.unpack_from("<H", buf, opt)[0] == 523, "not PE32+")
    need(struct.unpack_from("<H", buf, opt+68)[0] == 10, "not EFI application")
    need(not any(buf[opt+120:opt+128]), "imports")
    need(any(buf[opt+152:opt+160]), "no base relocation")
    table = opt+struct.unpack_from("<H", buf, pe+20)[0]
    for i in range(n):
        flags = struct.unpack_from("<I", buf, table+40*i+36)[0]
        need(flags & 0xa0000000 != 0xa0000000, "section requests writable code")


def build_pair(broken, compact=False):
    tag = "veto" if broken else "cycle"
    if compact:
        tag += "_compact"
    flat = OUT/("compact.bin" if compact else "extended.bin")
    src = "pcpos/cycle.s"
    fw = "kernel/firmware.s"
    selected = policy.cursor()
    if broken:
        selected = next(policy.mutations())[0]
        (OUT/"ignore.emp").write_bytes(selected)
    if broken or compact:
        flags = (".set BAD_POLICY,1\n" if broken else "") + (".set COMPACT_ENGINE,1\n" if compact else "")
        for name, target in (("elf",src), ("efi",fw)):
            (OUT/(tag+"_"+name+".s")).write_text(
                flags+'.include "'+target+'"\n', encoding="ascii", newline="\n")
        src, fw = "out/"+tag+"_elf.s", "out/"+tag+"_efi.s"
    elf = link(tag, src, flat)
    obj = OUT/(tag+".obj")
    efi = OUT/(tag+".efi")
    assembly(fw, "x86_64-pc-windows-msvc", obj)
    call(os.getenv("LLD", "lld"), "-flavor", "link", "/nodefaultlib",
         "/entry:efi_entry", "/machine:x64", "/subsystem:efi_application",
         "/timestamp:0", "/out:"+str(efi), obj)
    pe_check(efi)
    jobs = [policy.after_store(), (ROOT/"examples/gcd64.emp").read_bytes(),
            (ROOT/"examples/sort16.emp").read_bytes()]
    payload = flat.read_bytes()+selected+b"".join(jobs)
    for artifact in (elf, efi):
        need(artifact.read_bytes().count(payload) == 1, "payload identity")
    return elf, efi


def efi_boot(work, efi, broken, *, expected=None):
    from pyfatfs.PyFat import PyFat
    from pyfatfs.PyFatFS import PyFatFS
    qemu = Path(os.getenv("ACR_QEMU", work/"tools/qemu/qemu-system-x86_64.exe"))
    fw = work/"vm/firmware"
    firmware = fw/"edk2-x86_64-code.fd"
    template = fw/"edk2-i386-vars.fd"
    with tempfile.TemporaryDirectory(dir=OUT) as root:
        wd = Path(root)
        disk = wd/"lab.fat"
        with disk.open("xb"):
            pass
        vol = PyFat()
        vol.mkfs(str(disk), fat_type=PyFat.FAT_TYPE_FAT16, size=8 << 20,
                 label="ACRLAB", volume_id=0x41435232)
        vol.close()
        with PyFatFS(str(disk)) as fs:
            fs.makedirs("/EFI/BOOT")
            # The pinned OVMF template selects its shell first.
            fs.writebytes("/startup.nsh", b"fs0:\\EFI\\BOOT\\BOOTX64.EFI\r\n")
            fs.writebytes("/EFI/BOOT/BOOTX64.EFI", efi.read_bytes())
            need(fs.readbytes("/EFI/BOOT/BOOTX64.EFI") == efi.read_bytes(), "disk contents")
        shutil.copyfile(template, wd/"vars.fd")
        cmd = [str(qemu), "-L", str(fw), "-machine", "q35", "-accel", "tcg",
               "-cpu", "max", "-smp", "1", "-m", "256", "-nic", "none",
               "-drive", "if=pflash,unit=0,format=raw,readonly=on,file="+str(firmware),
               "-drive", "if=pflash,unit=1,format=raw,file=vars.fd",
               "-drive", "if=ide,media=disk,format=raw,snapshot=on,file=lab.fat",
               "-boot", "order=c", "-display", "none", "-no-reboot", "-monitor", "none",
               "-serial", "file:serial.log", "-chardev", "file,id=trace,path=trace.log",
               "-device", "isa-debugcon,iobase=0xe9,chardev=trace",
               "-device", "isa-debug-exit,iobase=0xf4,iosize=4"]
        try:
            result = subprocess.run(cmd, cwd=wd, timeout=60, stdin=subprocess.DEVNULL,
                                    capture_output=True, creationflags=getattr(
                                        subprocess, "CREATE_NO_WINDOW", 0))
            (OUT/(efi.stem+".fwerr")).write_bytes(result.stderr)
        finally:
            for x in ("trace", "serial"):
                p = wd/(x+".log")
                if p.exists():
                    shutil.copyfile(p, OUT/(efi.stem+".fw"+x))
        trace = (wd/"trace.log").read_bytes()
        need(result.returncode == (35 if broken else 33), "unexpected QEMU exit")
        if expected is None:
            expected = VETO if broken else GOOD
        need(trace == ("X"+expected+"\n").encode(), "firmware handoff or trace")
        return dict(firmware=digest(firmware), template=digest(template), qemu=digest(qemu),
                    emulator_exit=result.returncode, network=False, trace=trace.decode("ascii"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", type=Path)
    parser.add_argument("--target", choices=["both", "pcpos", "uefi"], default="both")
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()
    policy.check_images()
    name = "compact.bin" if args.compact else "extended.bin"
    check_engine(OUT/name)
    for bad in (False, True):
        elf, efi = build_pair(bad, args.compact)
        info = dict(engine=digest(OUT/name), elf=digest(elf), efi=digest(efi),
                    policy=digest(OUT/"ignore.emp" if bad else ROOT/"examples/cursor.emp"))
        if args.work:
            work = args.work.resolve()
            if args.target in ("both", "uefi"):
                info["uefi"] = efi_boot(work, efi, bad)
            if args.target in ("both", "pcpos"):
                info["pcpos"] = boot(work, elf, label="AL2 ", trace=VETO if bad else GOOD,
                                     expected_exit=int(bad))
            (OUT/(elf.stem+"-"+args.target+".json")).write_text(
                json.dumps(info, indent=2)+"\n", encoding="ascii", newline="\n")
        print(elf.stem, len(elf.read_bytes()), len(efi.read_bytes()), info.get("uefi", {}).get(
              "trace", "").strip(), info.get("pcpos", {}).get("trace", ""))
