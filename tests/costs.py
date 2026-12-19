"""Deterministic Unicorn instruction counts. No timing claims."""
import json
import struct
from pathlib import Path
import unicorn as uc
from unicorn import x86_const as x
from isa_check import CODE, BOX, TOP, END, new_cpu
from app_images import binaries
from control import cell, image, blocks, CAP
import cases
import policy

ROOT = Path(__file__).resolve().parents[1]


class Count:
    def __init__(self, name):
        self.flat = (ROOT/"out"/name).read_bytes()
        self.cpu = new_cpu(self.flat)
        self.cpu.hook_add(uc.UC_HOOK_CODE, self.visit)

    def visit(self, machine, addr, size, _):
        if not CODE <= addr < CODE+len(self.flat):
            raise ValueError("unexpected instruction address")
        self.total += 1

    def call(self, img, data, fuel):
        mu = self.cpu
        box = bytearray([0x5a])*16384
        struct.pack_into("<III", box, 496, len(img), len(data), fuel)
        box[512:512+len(data)] = data
        box[1024:1024+len(img)] = img
        mu.mem_write(BOX, bytes(box))
        mu.mem_write(TOP, struct.pack("<Q", END))
        mu.reg_write(x.UC_X86_REG_RSP, TOP)
        mu.reg_write(x.UC_X86_REG_RCX, BOX)
        mu.reg_write(x.UC_X86_REG_EFLAGS, 2)
        self.total = 0
        mu.emu_start(CODE, END, count=500000)
        if mu.reg_read(x.UC_X86_REG_RIP) != END:
            raise ValueError("execution incomplete")
        expected = blocks.run(img, data, fuel).encode()
        box[:288] = expected
        box[10240:] = bytes(6144)
        if bytes(mu.mem_read(BOX, 16384)) != box:
            raise ValueError("mailbox delta")
        return self.total


def lengthy(n, profile):
    # Fixed operator mixture shared with Fable's count experiment.
    cyc = [cell(0x10,3,1,2), cell(0x17,4,3,1), cell(0x20,0,3,4),
           cell(0x22,5,1,0), cell(0x15,6,3,2), cell(0x19,7,3,1),
           cell(2,8,7), cell(0x21,1,1,2), cell(4,9), cell(1,10,k=9)]
    code = [cell(1,1,k=3),cell(1,2,k=5)]
    code += (cyc*n)[:n-3]
    code.append(cell(0,3))
    return (image if profile else cases.image)(*code, size=8), bytes(8)


def vectors():
    for n in (64, 1024):
        for p in (0, 1):
            yield f"p{p}_{n}", *lengthy(n, p)
    b = binaries()
    yield "gcd64", b["gcd64"], struct.pack("<QQ", 84, 30)
    yield "sort16", b["sort16"], bytes(reversed(range(16)))
    yield "ordered", b["ordered"], bytes([1,1,2,3,4,5,6,1,2,3,0,0,0])
    yield "pair4", b["pair4"], bytes([1,10,2,11,0,0,0,0,2,10])
    yield "cursor", policy.cursor(), bytes([3, 7, 2])
    yield "early_reject", image(cell(1,16), cell(0)), b""
    yield "late_reject", image(*([cell(1)]*1023), cell(0,16)), b""


def main():
    results = {}
    for file in ("extended.bin", "compact.bin"):
        test = Count(file)
        results[file] = {name: [test.call(i,d,f) for f in (0,CAP)] for name, i, d in vectors()}
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
