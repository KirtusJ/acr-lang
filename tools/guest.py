"""Build an assembly-only PCP-OS app and optionally boot on a disposable offline disk."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import queue
import threading
import time

from build import ROOT, OUT, call, assembly
sys.path.insert(0, str(ROOT / "tests"))
import cases
import examples
import projections

DISK = "3bb422053c4a5265e5bfdc8e191d8080234c77220bbfa1936af13b2ee599cf65"
KERNEL = "52f8ab52fbb216fc765c845988a827635b3a1e351de36345b2e39ef0df485550"


def need(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fixtures(extended=False, extra=()):
    from struct import pack
    if extended:
        import control
        import apps
        apps.check()
        rows = list(control.trials()) + list(apps.guest_cases()) + list(extra)
    else:
        rows = list(cases.cases())
    block = bytearray()
    ptr = {}
    head = bytearray(pack("<I", len(rows)))

    def intern(data):
        if data not in ptr:
            ptr[data] = 4 + len(rows)*24 + len(block)
            block.extend(data)
        return ptr[data]

    for _, buf, data, fuel, want in rows:
        need(len(want) == 288 and (extended or not any(want[24:])), "non-scalar expectation")
        head.extend(pack("<6I", intern(buf), len(buf), intern(data), len(data), fuel, intern(want if extended else want[:24])))
    (OUT / ("suite1.bin" if extended else "suite.bin")).write_bytes(head+block)
    return len(rows)


def link(name, source, flat):
    obj = OUT / (name + ".o")
    elf = OUT / (name + ".elf")
    assembly(source, "x86_64-unknown-none-elf", obj)
    call(os.getenv("LLD", "lld"), "-flavor", "gnu", "-m", "elf_x86_64",
         "-T", "pcpos/guest.ld", obj, "-o", elf)
    need(elf.read_bytes().count(flat.read_bytes()) == 1, "text mismatch in ELF")
    return elf


def prepare(folder, vm, elf):
    from pyfatfs.PyFatFS import PyFatFS
    base = vm / "pcp-research.raw"
    need(digest(base) == DISK, "unexpected research image")
    disk = folder / "test.raw"
    shutil.copyfile(base, disk)
    shutil.copyfile(vm / "firmware/edk2-i386-vars.fd", folder / "vars.fd")
    with PyFatFS(str(disk), offset=2048*512, preserve_case=True) as fs:
        names = {p.upper():p for p in fs.walk.files()}
        grub = names["/EFI/BOOT/GRUB.CFG"]
        text = fs.readbytes(grub).decode("ascii")
        need(text.count("auto=WalkCheck") == 1 and text.count("WALK.ELF WalkCheck") == 1
             and "/PCPOS/ACR.ELF" not in names, "unexpected loader layout")
        new = text.replace("auto=WalkCheck", "auto=Research")
        new = new.replace("WALK.ELF WalkCheck", "ACR.ELF Research")
        fs.writebytes(grub, new.encode("ascii"))
        fs.writebytes("/PCPOS/ACR.ELF", elf.read_bytes())
        need(fs.readbytes("/PCPOS/ACR.ELF") == elf.read_bytes(), "guest image readback")


def monitor(proc):
    incoming = queue.Queue()

    def pump():
        for line in proc.stdout:
            incoming.put(line)
        incoming.put(None)

    threading.Thread(target=pump, daemon=True).start()

    def wait_for(key):
        until = time.monotonic() + 8
        while True:
            row = incoming.get(timeout=max(0, until-time.monotonic()))
            need(row is not None, "monitor disconnected")
            msg = json.loads(row)
            if key in msg:
                return msg
            need("event" in msg, "monitor refused request")

    wait_for("QMP")
    proc.stdin.write(b'{"execute":"qmp_capabilities"}\n')
    proc.stdin.flush()
    wait_for("return")

    def stop():
        proc.stdin.write(b'{"execute":"quit"}\n')
        proc.stdin.flush()
        proc.wait(timeout=10)
    return stop


def boot(work, elf, limit=120, label="AL0 PAIRS", trace=None, expected_exit=0, capture=None):
    vm = work / "vm"
    fw = vm / "firmware"
    default_qemu = work/"tools/qemu/qemu-system-x86_64.exe"
    qemu = Path(os.environ.get("EMP_QEMU", os.environ.get("ACR_QEMU", default_qemu)))
    firmware = fw / "edk2-x86_64-code.fd"
    serial = OUT / (elf.stem + ".serial")
    err = OUT / (elf.stem + ".stderr")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        wd = Path(tmp)
        prepare(wd, vm, elf)
        cmd = [qemu, "-name", "Emperor", "-L", fw, "-machine", "q35", "-accel", "tcg",
               "-cpu", "max", "-smp", "1", "-m", "256",
               "-drive", "if=pflash,unit=0,format=raw,readonly=on,file=" + str(firmware),
               "-drive", "if=pflash,unit=1,format=raw,file=vars.fd",
               "-drive", "if=ide,media=disk,format=raw,snapshot=on,file=test.raw",
               "-boot", "order=c", "-nic", "none", "-no-reboot", "-display", "none",
               "-vga", "none", "-device", "VGA,xres=1920,yres=1080",
               "-serial", "file:serial.log", "-monitor", "none", "-qmp", "stdio"]
        log = wd / "serial.log"
        with err.open("wb") as stderr, subprocess.Popen(
                cmd, cwd=wd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            stop = None
            try:
                stop = monitor(proc)
                start = time.monotonic()
                while proc.poll() is None:
                    s = log.read_bytes() if log.exists() else b""
                    if b"Research ended " in s or b"KERNEL STOPPED:" in s:
                        break
                    need(time.monotonic()-start < limit, "guest deadline, see " + serial.name)
                    time.sleep(0.1)
            finally:
                try:
                    if proc.poll() is None and stop:
                        stop()
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=5)
                    if log.exists():
                        shutil.copyfile(log, serial)
            need(proc.returncode == 0 and log.exists(), "QEMU did not exit cleanly")
    text = serial.read_text(encoding="utf8", errors="replace")
    need(KERNEL + " (measured; equal" in text, "kernel identity")
    need(digest(elf) in text, "application identity")
    need(type(expected_exit) is int and expected_exit in (0, 1), "unsupported guest expectation")
    exit_label = "FAILED" if expected_exit else "DONE"
    need(text.count(f"Research ended {exit_label}: exit {expected_exit} ") == 1 and
         text.count("Research ended ") == 1 and "ended FAULT" not in text, "guest exit")
    lines = [s for s in text.splitlines() if label in s]
    if capture is not None:
        need(type(capture) is int and capture > 0 and len(lines) == capture, "capture length")
        need(trace is None and all(s.startswith(label) for s in lines), "unexpected line")
        return dict(iso_disk=DISK, kernel=KERNEL, firmware=digest(firmware),
                    qemu=digest(qemu), serial_sha256=digest(serial), responses=lines,
                    application_exit=expected_exit, emulator_exit=proc.returncode, network=False)
    if trace is not None:
        need(lines == [trace], "unexpected trace")
        return dict(iso_disk=DISK, kernel=KERNEL, firmware=digest(firmware),
                    qemu=digest(qemu), serial_sha256=digest(serial), trace=lines[0],
                    application_exit=expected_exit, emulator_exit=proc.returncode, network=False)
    need(len(lines) == 1, "guest report")
    seen = lines[0].split(label)[1].split()
    expected = [d.hex() for d, ok in projections.pairs() if ok]
    need(seen == expected and len(expected) == 44, "wrong observed prefixes")
    return dict(iso_disk=DISK, kernel=KERNEL, firmware=digest(firmware),
                qemu=digest(qemu), serial_sha256=digest(serial), pairs=seen,
                application_exit=0, emulator_exit=proc.returncode, network=False)


def main():
    arg = argparse.ArgumentParser()
    arg.add_argument("--work", type=Path, help="PCP-OS lab root. Omit for build only.")
    arg.add_argument("--extended", action="store_true")
    arg.add_argument("--compact", action="store_true")
    args = arg.parse_args()
    flat = OUT / ("extended.bin" if args.extended else "engine.bin")
    if args.compact:
        args.extended = True
        flat = OUT/"compact.bin"
    need(flat.is_file(), "build the engine first")
    examples.check_or_write(False)
    n = fixtures(args.extended)
    if args.compact:
        elf = link("trial3", "pcpos/compact.s", flat)
        label, suite = "AL3 GCD8 SORTBITS PAIRS", "suite1.bin"
    elif args.extended:
        elf = link("profile1", "pcpos/extended.s", flat)
        label, suite = "AL1 GCD8 SORTBITS PAIRS", "suite1.bin"
    else:
        elf = link("profile0", "pcpos/check.s", flat)
        label, suite = "AL0 PAIRS", "suite.bin"
    doc = dict(cases=n, engine=digest(flat), elf=digest(elf), suite=digest(OUT/suite))
    if args.work:
        doc.update(boot(args.work.resolve(), elf, label=label))
        (OUT / (elf.stem+".json")).write_text(json.dumps(doc, indent=2)+"\n",encoding="ascii", newline="\n")
    print(json.dumps(doc))


if __name__ == "__main__":
    main()
