"""Build the fixed x86-64 examples and optionally run offline QEMU guests.

After native/x64/build.cmd, run python tests/x64_guest.py [--work PCP_LAB_ROOT].
Add --shared to run the one-word claim instead. Only pinned byte strings below can enter these fixtures. Use a
private checkout. Concurrent builds must not share this output directory.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
from guest import OUT, ROOT, assembly, boot, call, digest, link, need
from cycle import efi_boot, pe_check

PINS = {
    "credit": "8ccceece6fe61131c3851d306a2470c38e6b5458b475860704ffc63f2d161170",
    "reserve": "6ff55cbfd2f5960d3c43f5efc052f3ed4bc120a7a90dfd59d829eea6a765f6c5",
    "sum": "72566130d1afca227446b5f3ba5ba79e761fb7002debfc54b0f140d2a64ba188",
}


SHARED = {"claim": "d06c8565deafc8db5c15acf6e7b617834656b30820a7f772fc678ef80a6926a4"}


def examples(pins, shared):
    data = OUT / "emx-guest"
    data.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        for name, sha in pins.items():
            target = Path(tmp)/(name+".bin")
            call(OUT/"emx.exe", *(["--shared"] if shared else []), "--raw", ROOT/"native/x64/examples"/(name+".emx"), target)
            need(digest(target) == sha, name+" changed")
            (data/target.name).write_bytes(target.read_bytes())
    payload = data/"examples.bin"
    payload.write_bytes(b"".join((data/(key+".bin")).read_bytes() for key in pins))
    return payload


def pair(negative, payload, shared):
    tag = "emx_wrong" if negative else "emx_calls"
    if shared:
        tag += "_shared"
    for part, entry in [("process", "pcpos/cycle.s"), ("handoff", "kernel/firmware.s")]:
        prefix = ".set EXTERNAL_CYCLE, 1\n"
        if shared:
            prefix += ".set SHARED_TRIALS, 1\n"
        if negative:
            prefix += ".set WRONG_EXPECTATION, 1\n"
        src = OUT/(tag+"_"+part+".s")
        src.write_text(prefix+f'.include "{entry}"\n.include "native/x64/guest.inc"\n',
                       encoding="ascii", newline="\n")
        if part == "process":
            elf = link(tag, src, payload)
        else:
            obj, efi = OUT/(tag+".obj"), OUT/(tag+".efi")
            assembly(src, "x86_64-pc-windows-msvc", obj)
            call(os.getenv("LLD", "lld"), "-flavor", "link", "/nodefaultlib",
                 "/entry:efi_entry", "/machine:x64", "/subsystem:efi_application",
                 "/timestamp:0", "/out:"+str(efi), obj)
            pe_check(efi)
            need(efi.read_bytes().count(payload.read_bytes()) == 1, "UEFI code mismatch")
    return elf, efi


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--work", type=Path)
    p.add_argument("--shared", action="store_true")
    args = p.parse_args()
    pins = SHARED if args.shared else PINS
    payload = examples(pins, args.shared)
    for broken in (False, True):
        elf, efi = pair(broken, payload, args.shared)
        report = dict(code=pins, elf=digest(elf), efi=digest(efi), wrong_expected_answer=broken)
        if args.work:
            want = "EMX ef......." if broken else "EMX efeR0ecOO"
            if args.shared:
                want = "EMX 15......." if broken else "EMX 15RfOO0Rf"
            report["pcpos"] = boot(args.work.resolve(), elf, label="EMX ", trace=want,
                                   expected_exit=int(broken))
            report["uefi"] = efi_boot(args.work.resolve(), efi, broken, expected=want)
        (OUT/(elf.stem+".json")).write_text(json.dumps(report, indent=2)+"\n", encoding="ascii")
        print(json.dumps(report))
