"""E6. Static facts about callers and images. Nothing is executed.

  a. Mailbox address modulo 64 in every archived guest ELF (symbol table).
  b. Mailbox alignment directives in the shipped caller sources.
  c. Encoding density of every shipped .emp image.
Writes audit/data/callers.json.
"""
from collections import Counter
import json
import re
import struct
import sys

sys.dont_write_bytecode = True
from elftools.elf.elffile import ELFFile

from engine import ROOT

OUT = ROOT / "audit" / "data" / "callers.json"
NAMES = ("box", "mailbox", "trial", "workspace")


def elves():
    rows = []
    for path in sorted((ROOT / "evidence").rglob("*.elf")):
        with open(path, "rb") as fh:
            elf = ELFFile(fh)
            table = elf.get_section_by_name(".symtab")
            found = {}
            if table is not None:
                for s in table.iter_symbols():
                    if s.name in NAMES:
                        found[s.name] = s["st_value"]
            data = elf.get_section_by_name(".data")
            rows.append(dict(file=path.relative_to(ROOT).as_posix(),
                             symbols={k: dict(address=hex(v), mod32=v % 32, mod64=v % 64) for k, v in found.items()},
                             data=None if data is None else hex(data["sh_addr"])))
    return rows


def sources():
    rows = []
    for folder in ("cmd", "pcpos", "kernel", "tests", "rust"):
        for path in sorted((ROOT / folder).glob("*")):
            if path.suffix not in (".s", ".inc", ".rs"):
                continue
            lines = path.read_text(encoding="utf8").splitlines()
            for i, line in enumerate(lines):
                if re.match(r"\s*(box|mailbox|trial):", line) or "struct Workspace" in line:
                    back = [l.strip() for l in lines[max(0, i - 3):i] if "align" in l]
                    rows.append(dict(file=path.relative_to(ROOT).as_posix(), line=i + 1,
                                     label=line.strip().split(":")[0], alignment=back[-1] if back else "none"))
    return rows


def images():
    rows, total = [], Counter()
    paths = sorted((ROOT / "examples").rglob("*.emp")) + sorted((ROOT / "library").rglob("*.emp"))
    for path in paths:
        b = path.read_bytes()
        n = struct.unpack_from("<H", b, 8)[0]
        cells = [b[16 + 8 * i:24 + 8 * i] for i in range(n)]
        zero_k = sum(c[4:] == bytes(4) for c in cells)
        zero_bytes = sum(v == 0 for c in cells for v in c)
        const = sum(c[0] in (1, 3) for c in cells)
        row = dict(file=path.relative_to(ROOT).as_posix(), cells=n, zero_immediate=zero_k,
                   zero_bytes=zero_bytes, body_bytes=8 * n, constant_cells=const)
        rows.append(row)
        for k in ("cells", "zero_immediate", "zero_bytes", "body_bytes", "constant_cells"):
            total[k] += row[k]
    return rows, dict(total)


def main():
    img, total = images()
    doc = dict(elf=elves(), sources=sources(), images=img, image_total=total)
    OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii", newline="\n")
    for r in doc["elf"]:
        print(r["file"], r["symbols"] or "no named mailbox symbol", "data", r["data"])
    for r in doc["sources"]:
        print(f"{r['file']}:{r['line']} {r['label']} <- {r['alignment']}")
    t = total
    print(f"images {len(img)} cells {t['cells']} zero immediates {t['zero_immediate']} "
          f"({100*t['zero_immediate']/t['cells']:.1f}%) zero bytes {t['zero_bytes']}/{t['body_bytes']} "
          f"({100*t['zero_bytes']/t['body_bytes']:.1f}%) constant-load cells {t['constant_cells']} "
          f"({100*t['constant_cells']/t['cells']:.1f}%)")


if __name__ == "__main__":
    main()
