"""Build and boot an offline RoBird transfer test on a disposable PCP-OS disk."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE.parent), str(ROOT / "tools")]
import gen
import guest


def init(seq):
    if isinstance(seq, (tuple, list, bytes)):
        return "{" + (",".join(map(init, seq)) or "0") + "}"
    return str(seq if seq < 2**31 else seq - 2**32)


def header(folder, twin):
    layout, images, manifest = gen.build(15, 14, 0)
    lines = [f"#define NWORDS {layout['words']}", f"#define LEARNED {layout['sm']}"]
    tables = {k: [[], [], []] for k in "gew"}
    sizes, info = [], []
    for row in gen.manifest_text(manifest, layout).splitlines():
        fields = row.split()
        if fields[0] == "image":
            index = int(fields[1])
            image = images[fields[2]]
            guest.need(index == len(sizes) and len(image) <= 15360, "image layout")
            lines.append(f"static const B image{index}[]={init(image)};")
            sizes.append(len(image))
            info.append(list(map(int, fields[3:])))
        elif fields[0] != "words":
            tables[fields[0]][index].append(list(map(int, fields[1:])))
    lines += ["static const B* const code[]={image0,image1,image2};",
              f"static const U sizes[]={init(sizes)};",
              f"static const int imgs[3][8]={init(info)};"]
    for key, name, width in (("g", "gathers", 18), ("e", "echoes", 3), ("w", "writes", 2)):
        rows = tables[key]
        lengths = list(map(len, rows))
        guest.need(max(lengths) <= 32 and all(len(r) == width for group in rows for r in group), name)
        lines += [f"static const U {key}c[]={init(lengths)};",
                  f"static const int {name}[3][32][{width}]={init(rows)};"]

    donor = (b"The tide turns when the birds return. " * 8)[:256]
    target = (b"At dawn the birds turn back to the shore.\n" * 7)[:256]
    for name, data in (("donor", donor), ("original", target)):
        (folder / name).write_bytes(data)
        lines.append(f"static const B {name}[256]={init(data)};")

    def reference(*args):
        subprocess.run([twin, *args, "slots=15", "mt=14"], cwd=folder, stdout=subprocess.PIPE, check=True)

    reference("t", "donor", "transfer.rbp")
    reference("c", "original", "transfer.rbc", "prior=transfer.rbp")
    prior = (folder / "transfer.rbp").read_bytes()
    frame = (folder / "transfer.rbc").read_bytes()
    guest.need(prior[:4] == b"RBP1" and zlib.crc32(prior[:-4]) == int.from_bytes(prior[-4:], "little"), "prior")
    guest.need(frame[:24] == b"\xff"*4 + b"RBC1\x0f\x0e\0\0" + prior[-4:]
               + struct.pack("<II", zlib.crc32(target), 256), "frame")
    words = struct.unpack("<23050H", prior[4:-4])
    lines.append(f"static const unsigned short expected_prior[]={init(words)};")
    (folder / "gallery.h").write_text("\n".join(lines) + "\n", encoding="ascii")
    return frame[24:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path, help="directory containing vm/ and tools/qemu/")
    parser.add_argument("twin", type=Path)
    args = parser.parse_args()
    elf = guest.OUT / "robird.elf"
    with tempfile.TemporaryDirectory(dir=guest.OUT) as tmp:
        folder = Path(tmp)
        expected = header(folder, args.twin.resolve())
        subprocess.run(["clang", "-O2", "-target", "x86_64-unknown-none-elf", "-fno-builtin",
                        "-fno-stack-protector", "-ffreestanding", "-mno-sse", "-mno-sse2", "-mcmodel=large",
                        "-mno-red-zone", "-fno-pic", "-I", folder, "-c", HERE / "transfer.c", "-o", "test.o"],
                       cwd=folder, check=True)
        subprocess.run(["clang", "-target", "x86_64-unknown-none-elf", "-c", ROOT / "tools/sysv.s",
                        "-o", "sysv.o"], cwd=folder, check=True)
        subprocess.run(["lld", "-flavor", "gnu", "-m", "elf_x86_64", "-T", ROOT / "pcpos/guest.ld",
                        "-o", elf, "test.o", "sysv.o", guest.OUT / "emperor.o"], cwd=folder, check=True)
    guest.need(elf.read_bytes().count((guest.OUT / "compact.bin").read_bytes()) == 1, "engine bytes")
    record = guest.boot(args.work.resolve(), elf, label="ROBIRD ", capture=1)
    payload = bytes.fromhex(record["responses"][0].split()[1])
    guest.need(payload == expected, "unexpected payload")
    record.update(elf=guest.digest(elf), payload_bytes=len(payload), calls=9222,
                  matched_prior_words=23050, trained_bytes=256, decoded_bytes=256)
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
