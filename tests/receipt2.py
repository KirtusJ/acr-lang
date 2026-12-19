"""Consistency of evidence at B2. Does not execute a firmware image."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
E = ROOT / "evidence/b2"
BASE = json.loads((ROOT/"evidence/b1/profile1.json").read_bytes())
from policy import cursor, after_store, mutations
from app_images import sort16, gcd64


def need(value):
    if not value:
        raise ValueError("inconsistent B2 evidence")


def sha(b):
    return sha256(b).hexdigest()


def selection(content):
    return "\n".join(s for s in content.decode("utf8", "replace").splitlines()
                     if s.startswith(("running image (code", "starting Research (",
                                      "AL2 ", "Research ended "))) + "\n"


def verify(doc, log, trace, bad):
    tag = "veto" if bad else "cycle"
    report = "AL2 01_______" if bad else "AL2 012302028"
    app, fw = doc["pcpos"], doc["uefi"]
    need(sha(cursor() if not bad else next(mutations())[0]) == doc["policy"])
    need(doc["engine"] == BASE["engine"])
    for record in (app, fw):
        need(record["network"] is False)
        need(record["firmware"] == BASE["firmware"] and record["qemu"] == BASE["qemu"])
    need(app["iso_disk"] == BASE["iso_disk"] and app["kernel"] == BASE["kernel"])
    need(fw["template"] == "ed96de34e0c58336a1f6b4b737f47e8b04edf3efd545e4e6d0558d0a88997968")
    for val, expected in [(app["emulator_exit"], 0), (app["application_exit"], int(bad)),
                          (fw["emulator_exit"], 35 if bad else 33)]:
        need(type(val) is int and val == expected)
    need(trace == fw["trace"].encode("ascii") == ("X"+report+"\n").encode())
    section = "FAILED: exit 1" if bad else "DONE: exit 0"
    lines = log.splitlines()
    need(len(lines) == 4 and app["kernel"]+" (measured; equal" in lines[0])
    need(lines[1] == f'starting Research ({25392 if bad else 25352} bytes, SHA-256 {doc["elf"]})')
    need(lines[2] == app["trace"] == report)
    need(lines[3].startswith("Research ended "+section+" after "))
    for k in ("elf", "efi"):
        need(re.fullmatch("[0-9a-f]{64}", doc[k]))
    need(re.fullmatch("[0-9a-f]{64}", app["serial_sha256"]))


def main():
    rebuilt, live = "--rebuilt" in sys.argv, "--live" in sys.argv
    out = ROOT/"out"
    for bad, tag in enumerate(("cycle", "veto")):
        name = tag+"-both.json"
        d = json.loads((E/name).read_bytes())
        log = (E/(tag+".txt")).read_text(encoding="ascii")
        trace = (E/(tag+".trace")).read_bytes()
        verify(d, log, trace, bad)
        for family, key, val in [
            ("pcpos", "application_exit", 1-bad), ("uefi", "trace", trace[1:].decode()),
            ("pcpos", "trace", "AL2"), ("uefi", "emulator_exit", 0),
            ("pcpos", "network", True), ("pcpos", "emulator_exit", False)]:
            broken = deepcopy(d)
            broken[family][key] = val
            try:
                verify(broken, log, trace, bad)
            except ValueError:
                continue
            raise ValueError("accepted altered receipt")
        if rebuilt or live:
            code = (out/"extended.bin").read_bytes()
            need(sha(code) == d["engine"])
            image = cursor() if not bad else next(mutations())[0]
            package = code + image + after_store() + gcd64() + sort16()
            for k in ("elf", "efi"):
                b = (out/(tag+"."+k)).read_bytes()
                need(sha(b) == d[k] and b.count(package) == 1)
        if live:
            capture = json.loads((out/name).read_bytes())
            serial = (out/(tag+".serial")).read_bytes()
            need(sha(serial) == capture["pcpos"]["serial_sha256"])
            need(all(capture[k] == d[k] for k in ("elf", "efi", "engine", "policy")))
            verify(capture, selection(serial), (out/(tag+".fwtrace")).read_bytes(), bad)
    print("two paired records checked and 12 adverse alterations rejected")


if __name__ == "__main__":
    main()
