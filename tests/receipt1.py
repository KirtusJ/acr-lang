"""Replay B1 consistency checks independently of a guest boot. No attestation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import projections

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "evidence/b1"
FILES = {"engine": "extended.bin", "elf": "profile1.elf", "suite": "suite1.bin"}
PAIRS = [d.hex() for d, ok in projections.pairs() if ok]
LABEL = "AL1 GCD8 SORTBITS PAIRS "
IDENTITY = json.loads((ROOT / "evidence/b0/profile0.json").read_bytes())


def need(ok):
    if not ok:
        raise ValueError("B1 record mismatch")


def excerpt(log):
    selection = ("running image (code and read-only data), SHA-256: ",
                 "starting Research (", "AL1 ", "Research ended ")
    lines = [line for line in log.decode("utf8", errors="replace").splitlines()
             if line.startswith(selection)]
    return "\n".join(["SHA-256 of full serial stream "+sha256(log).hexdigest(), *lines])+"\n"


def verify(d, summary, blobs):
    need(d["network"] is False)
    for k, val in dict(cases=134, application_exit=0, emulator_exit=0).items():
        need(type(d[k]) is int and d[k] == val)
    for key in ["kernel", "iso_disk", "firmware", "qemu"]:
        need(d[key] == IDENTITY[key])
    for key, content in blobs.items():
        need(sha256(content).hexdigest() == d[key])
    elf = blobs["elf"]
    need(len(blobs["engine"]) == 2296 and elf.count(blobs["engine"]) == 1)
    need(elf.count(blobs["suite"]) == 1 and struct.unpack_from("<I", blobs["suite"])[0] == 134)
    lines = summary.splitlines()
    need(len(lines) == 5)
    need(lines[0] == "SHA-256 of full serial stream "+d["serial_sha256"])
    need(d["kernel"]+" (measured; equal" in lines[1])
    need(lines[2] == f'starting Research ({len(elf)} bytes, SHA-256 {d["elf"]})')
    need(len(PAIRS) == 44 and PAIRS == d["pairs"] and lines[3] == LABEL+" ".join(PAIRS))
    need(lines[4].startswith("Research ended DONE: exit 0 after ") and
         "0 both writable and executable" in lines[4])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebuilt", action="store_true")
    parser.add_argument("--live", action="store_true", help="also compare out/ capture")
    args = parser.parse_args()
    frozen = json.loads((FROZEN / "profile1.json").read_bytes())
    summary = (FROZEN / "serial.txt").read_text(encoding="ascii")
    files = {k: (FROZEN / name).read_bytes() for k, name in FILES.items()}
    verify(frozen, summary, files)
    corrupt = [(dict(frozen, **{k: v}), summary, files) for k, v in [
        ("network", True), ("application_exit", False), ("emulator_exit", 1),
        ("cases", 93), ("pairs", PAIRS[:-1]), ("kernel", "0"*64)]]
    corrupt.extend((frozen, summary, dict(files, **{k: blob[:-1]})) for k, blob in files.items())
    corrupt.append((frozen, summary.replace("SORTBITS ", ""), files))
    for triple in corrupt:
        try:
            verify(*triple)
        except ValueError:
            continue
        raise ValueError("accepted altered record")
    out = ROOT / "out"
    if args.rebuilt or args.live:
        need({k:(out / name).read_bytes() for k, name in FILES.items()} == files)
    if args.live:
        verify(json.loads((out / "profile1.json").read_bytes()),
               excerpt((out / "profile1.serial").read_bytes()), files)
    print("B1 guest record consistent, altered records refused", len(corrupt))


if __name__ == "__main__":
    main()
