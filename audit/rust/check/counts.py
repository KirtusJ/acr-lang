"""Instruction counts for the decode variants under emulation.

Counts are exact and repeatable for a given compiler. They are not times.
A REP string instruction counts once. Execution cost per step is the
difference between a full-budget call and a zero-budget call.
Writes audit/rust/evidence/counts.json.
"""
import json
import struct
import sys

import capstone
import unicorn as uc

from common import (ROOT, EVIDENCE, CAP, Machine, build_evaluator, blocks, cell, image)

BUILDS = [("historical", "3"), ("historical", "s"), ("historical", "2"),
          ("proposed", "3"), ("proposed", "s"), ("proposed", "2"),
          ("range", "3"), ("range", "s"), ("inline", "3"), ("inline", "s")]


def requests():
    def emp(rel):
        return (ROOT / rel).read_bytes()
    yield "schedule/shift", emp("examples/schedule/shift.emp"), bytes([1, 0, 1, 0, 0, 0, 0])
    yield "gcd64", emp("examples/gcd64.emp"), struct.pack("<QQ", 12200160415121876738, 7540113804746346429)
    yield "sort16 reversed", emp("examples/sort16.emp"), bytes(reversed(range(16)))
    yield "source/c32 add.c", emp("examples/source/c32.emp"), emp("examples/source/add.c").ljust(252, b"\0") + (5).to_bytes(4, "little")
    yield "lib/crc32, 250 bytes", emp("library/lib/crc32.emp"), struct.pack("<IH250s", 0, 250, bytes(range(250)))
    yield "1,024 constants", image([cell(1, k=7)] * 1023 + [cell(0)], 0), b""


class Counter(Machine):
    def __init__(self, elf):
        super().__init__(elf)
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        self.rep, self.indirect, self.calls_panic = set(), 0, 0
        targets = {v for n, (v, _) in self.sym.items() if "panic" in n}
        for i in md.disasm(self.text, self.text_at):
            if i.mnemonic.startswith("rep"):
                self.rep.add(i.address)
            if i.mnemonic == "jmp" and not i.op_str.startswith("0x"):
                self.indirect += 1
            if i.mnemonic in ("call", "jmp") and i.op_str.startswith("0x") and int(i.op_str, 16) in targets:
                self.calls_panic += 1
        self.n = 0
        self.last = 0
        self.low = self.top
        self.cpu.hook_add(uc.UC_HOOK_CODE, self._count)
        self.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, self._stack)

    def _count(self, cpu, addr, size, _):
        if addr == self.last and addr in self.rep:
            return
        self.last = addr
        self.n += 1

    def _stack(self, cpu, access, addr, size, value, _):
        if 0xa00000 <= addr < self.low:
            self.low = addr

    def count(self, img, data, budget):
        self.n, self.last, self.low = 0, 0, self.top
        status, reply = self.evaluate(img, data, budget)
        if status != "ok" or reply != blocks.run(img, data, budget).encode():
            raise RuntimeError("evaluator and oracle differ, counts withheld")
        if self.outside:
            raise RuntimeError("read outside the image slice")
        return self.n, self.top - self.low, struct.unpack_from("<I", reply, 8)[0]


def main():
    rows = {}
    for name, opt in BUILDS:
        m = Counter(build_evaluator(name, opt))
        key = f"{name} O{opt}"
        rows[key] = dict(text_bytes=len(m.text), panic_call_sites=m.calls_panic, indirect_jumps=m.indirect,
                         decode_symbol=any("decode" in s for s in m.sym), requests={})
        for label, img, data in requests():
            full, stack, steps = m.count(img, data, CAP)
            zero, _, _ = m.count(img, data, 0)
            rows[key]["requests"][label] = dict(steps=steps, cells=int.from_bytes(img[8:10], "little"),
                                                insn=full, zero_budget=zero, stack=stack)
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE / "counts.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="ascii", newline="\n")
    labels = [r[0] for r in requests()]
    print(f"{'build':16s}{'text':>6s}{'panic':>6s}{'fn':>4s}" + "".join(f"{l[:14]:>16s}" for l in labels))
    for key, r in rows.items():
        cols = []
        for l in labels:
            q = r["requests"][l]
            cols.append(f"{(q['insn']-q['zero_budget'])/q['steps']:7.1f}/{q['zero_budget']/q['cells']:6.1f}  ")
        print(f"{key:16s}{r['text_bytes']:6d}{r['panic_call_sites']:6d}{'yes' if r['decode_symbol'] else 'no':>4s}" + "".join(cols))
    print("columns: instructions per executed step / zero-budget instructions per cell")
    print("stack bytes:", {k: max(q["stack"] for q in r["requests"].values()) for k, r in rows.items()})


if __name__ == "__main__":
    sys.exit(main())
