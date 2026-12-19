"""E4. Work past one 256-byte window: where the instructions go and one what-if.

  a. library/lib/crc32.emp chained over 4,097 bytes (17 calls).
  b. library/stream tally and tally_fast over the spec/1.md code point stream.
  c. A what-if CRC image using a 16-entry table built in scratch on every call.
     It is an experiment in audit/data, not a library proposal. It is checked
     against zlib and against the library image through the oracle first.
  d. A C comparator for the same checksum, emulated with the same counting.
Writes audit/data/scale.json and audit/data/crc_nibble.emp.
"""
import json
import os
import random
import struct
import subprocess
import sys
import zlib

sys.dont_write_bytecode = True
import unicorn as uc
from unicorn import x86_const as x
from elftools.elf.elffile import ELFFile

from engine import Engine, fields, ROOT, BUILD, CAP, blocks
import workloads
from workloads import cell, image

OUT = ROOT / "audit" / "data" / "scale.json"


def crc_nibble_image():
    table = []
    for i in range(16):
        c = i
        for _ in range(4):
            c = (c >> 1) ^ (0xEDB88320 if c & 1 else 0)
        table.append(c)
    code = []
    for i in range(1, 16):                      # entry 0 is the zeroed scratch
        code += [cell(1, 3, k=table[i]), cell(1, 4, k=8 * i), cell(0x43, 3, 4)]
    code += [
        cell(1, 8, k=15), cell(1, 9, k=4), cell(1, 10, k=3), cell(1, 11, k=1),
        cell(1, 12, k=0xffffffff), cell(1, 13, k=32), cell(1, 14, k=0xffff), cell(1, 15, k=251),
        cell(5, 6, 7),                          # r6 = input word at r7 = 0
        cell(0x15, 0, 6, 12),                   # previous value
        cell(0x19, 2, 6, 13), cell(0x15, 2, 2, 14),   # n
        cell(0x21, 0, 2, 15), cell(0x23, 0),    # n <= 250, else trap 37
        cell(0x17, 0, 0, 12),
        cell(1, 1, k=6),                        # data begins at input offset 6
        cell(0x33, 0, 2, 0, 250),
        cell(4, 3, 1), cell(0x17, 0, 0, 3),
        cell(0x15, 4, 0, 8), cell(0x18, 4, 4, 10), cell(0x41, 5, 4), cell(0x19, 0, 0, 9), cell(0x17, 0, 0, 5),
        cell(0x15, 4, 0, 8), cell(0x18, 4, 4, 10), cell(0x41, 5, 4), cell(0x19, 0, 0, 9), cell(0x17, 0, 0, 5),
        cell(0x10, 1, 1, 11),
        cell(0x32, 1),
        cell(0x17, 0, 0, 12),
        cell(0, 0),
    ]
    return image(code, 1, size=256, output=0)


def check_nibble(alt, lib):
    rng = random.Random(20261219)
    n_cases = 0
    for n in [0, 1, 2, 249, 250, 251, 65535] + [rng.randrange(251) for _ in range(300)]:
        prev = rng.choice([0, 0xffffffff, rng.getrandbits(32)])
        body = rng.randbytes(250)
        data = struct.pack("<IH250s", prev, n, body)
        a, b = blocks.run(alt, data), blocks.run(lib, data)
        if (a.status, a.value) != (b.status, b.value) or a.output != b.output:
            raise RuntimeError("what-if image differs from the library image")
        if n <= 250 and a.value != zlib.crc32(body[:n], prev):
            raise RuntimeError("what-if image differs from zlib")
        if n > 250 and a.status != 37:
            raise RuntimeError("what-if image accepted an oversize count")
        n_cases += 1
    return n_cases


def add(total, c, r):
    f = fields(r)
    total["calls"] += 1
    total["steps"] += f["steps"]
    total["insn"] += c.insn
    total["rep"] += c.rep
    for k in ("entry", "validate", "execute", "exit"):
        total[k] += c.phase.get(k, 0)
    total["chain"] += c.chain
    return f


def new_total():
    return dict(calls=0, steps=0, insn=0, rep=0, entry=0, validate=0, execute=0, exit=0, chain=0)


def crc_chain(e, img, data):
    t, prev = new_total(), 0
    for make in workloads.crc_calls(data):
        r, c = e.call(img, make(prev), CAP)
        f = add(t, c, r)
        if f["status"]:
            raise RuntimeError("crc call failed")
        prev = f["value"]
    if prev != zlib.crc32(data):
        raise RuntimeError("chained checksum differs from zlib")
    t["bytes"] = len(data)
    return t


def tally_chain(e, img, data):
    t, state = new_total(), bytes(80)
    for make in workloads.tally_calls(data):
        r, c = e.call(img, make(state), CAP)
        f = add(t, c, r)
        if f["status"] or f["size"] != 80:
            raise RuntimeError("tally call failed")
        state = r[32:112]
    count, _, _, total, crc, status = struct.unpack_from("<6Q", state)
    if (total, crc, status) != (len(data), zlib.crc32(data), 1):
        raise RuntimeError("stream state differs from the whole-stream answer")
    t["bytes"], t["records"] = len(data), count
    return t


def native_counts(data):
    """Compile the comparator for a bare target and count under Unicorn."""
    env = dict(os.environ, TMP=str(BUILD / "tmp"), TEMP=str(BUILD / "tmp"))
    obj, elf = BUILD / "crc_native.o", BUILD / "crc_native.elf"
    base = 0x400000
    for cmd in (["clang", "--target=x86_64-unknown-none-elf", "-O2", "-ffreestanding", "-fno-pic",
                 "-mno-sse", "-c", "audit/tools/crc_native.c", "-o", str(obj)],
                ["lld", "-flavor", "gnu", "-m", "elf_x86_64", "-static", "--entry=crc_bitwise",
                 f"-Ttext={base:#x}", "-o", str(elf), str(obj)]):
        subprocess.run(cmd, cwd=ROOT, env=env, check=True, timeout=120)
    cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
    with open(elf, "rb") as fh:
        f = ELFFile(fh)
        segs = [(s["p_vaddr"], s.data(), s["p_memsz"]) for s in f.iter_segments() if s["p_type"] == "PT_LOAD"]
        sym = {s.name: s["st_value"] for s in f.get_section_by_name(".symtab").iter_symbols() if s.name}
    lo = min(v for v, _, _ in segs) & ~0xfff
    hi = (max(v + m for v, _, m in segs) + 0xfff) & ~0xfff
    cpu.mem_map(lo, hi - lo)
    for v, d, _ in segs:
        cpu.mem_write(v, d)
    cpu.mem_map(0x800000, 0x4000)
    cpu.mem_map(0xa00000, 0x4000)
    count = [0]
    cpu.hook_add(uc.UC_HOOK_CODE, lambda *_: count.__setitem__(0, count[0] + 1))
    out = {}
    for name in ("crc_bitwise", "crc_nibble"):
        cpu.mem_write(0x800000, data)
        cpu.mem_write(0xa03f00, struct.pack("<Q", 0x7fff0000))
        for reg, v in ((x.UC_X86_REG_RSP, 0xa03f00), (x.UC_X86_REG_RDI, 0),
                       (x.UC_X86_REG_RSI, 0x800000), (x.UC_X86_REG_RDX, len(data))):
            cpu.reg_write(reg, v)
        count[0] = 0
        try:
            cpu.emu_start(sym[name], 0x7fff0000)
        except uc.UcError:
            if cpu.reg_read(x.UC_X86_REG_RIP) != 0x7fff0000:
                raise
        if cpu.reg_read(x.UC_X86_REG_EAX) != zlib.crc32(data):
            raise RuntimeError("comparator differs from zlib")
        out[name] = dict(insn=count[0], bytes=len(data))
    return out


def main():
    e = Engine()
    rng = random.Random(4097)
    data = rng.randbytes(4097)
    lib = workloads.emp("library/lib/crc32.emp")
    alt = crc_nibble_image()
    (ROOT / "audit" / "data" / "crc_nibble.emp").write_bytes(alt)
    doc = dict(what_if_cases=check_nibble(alt, lib))
    doc["crc"] = dict(library=crc_chain(e, lib, data), what_if=crc_chain(e, alt, data))
    for label, img in (("library", lib), ("what_if", alt)):
        t = blocks.decode(img)
        doc["crc"][label].update(cells=len(t.cells), bound=t.bound)
    doc["native"] = native_counts(data[:4000])
    stream = workloads.spec_stream()
    doc["tally"] = {name: tally_chain(e, workloads.emp(f"library/stream/{name}.emp"), stream)
                    for name in ("tally", "tally_fast")}
    OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii", newline="\n")
    for group in ("crc", "tally"):
        for label, t in doc[group].items():
            print(f"{group:6s}{label:11s} bytes {t['bytes']:5d} calls {t['calls']:3d} steps {t['steps']:8d} "
                  f"insn {t['insn']:9d} insn/byte {t['insn']/t['bytes']:8.1f} steps/byte {t['steps']/t['bytes']:6.1f} "
                  f"validate {100*t['validate']/t['insn']:.2f}% chain {100*t['chain']/t['insn']:.1f}% "
                  f"rep/byte {t['rep']/t['bytes']:.1f}")
    for label, t in doc["native"].items():
        print(f"native {label:11s} insn/byte {t['insn']/t['bytes']:.1f}")
    print("what-if image cells", doc["crc"]["what_if"]["cells"], "W", doc["crc"]["what_if"]["bound"],
          "library cells", doc["crc"]["library"]["cells"], "W", doc["crc"]["library"]["bound"])


if __name__ == "__main__":
    main()
