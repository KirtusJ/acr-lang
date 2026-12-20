"""Inspect Core object metadata and ask Windows to unwind synthetic Core frames.

Run after tools/build.py on Windows x64. No faults or debugger are needed.
"""
import ctypes as ct
from pathlib import Path
import struct
import unittest

OUT = Path(__file__).resolve().parents[1] / "out"
PUSH = bytes.fromhex("53 55 56 57 41 54 41 55 41 56 41 57")
POP = bytes.fromhex("41 5f 41 5e 41 5d 41 5c 5f 5e 5d 5b c3")
REG = (3, 5, 6, 7, 12, 13, 14, 15)
OFF = (0, 1, 2, 3, 4, 6, 8, 10, 12)
U, P = ct.c_uint64, ct.c_void_p
RUNTIME = ct.c_uint32 * 3


def sections(obj):
    data = obj.read_bytes()
    if data[:6] != b"\x7fELF\x02\x01":
        raise ValueError("ELF64 little endian required")
    start, = struct.unpack_from("<Q", data, 40)
    size, count, index = struct.unpack_from("<HHH", data, 58)
    table = [struct.unpack_from("<IIQQQQ", data, start + size*i) for i in range(count)]
    names = table[index][4]
    return {data[names+s[0]:].split(b"\0", 1)[0]: s for s in table}


class Frames(unittest.TestCase):
    def test_stack(self):
        for stem in ("emperor", "emperor_b0", "emperor_b1"):
            note = sections(OUT / (stem + ".o"))[b".note.GNU-stack"]
            self.assertEqual((note[1], note[2], note[5]), (1, 0, 0))

    def test_win64(self):
        kernel = ct.WinDLL("kernel32")
        lookup = kernel.RtlLookupFunctionEntry
        lookup.argtypes = U, ct.POINTER(U), P
        lookup.restype = ct.POINTER(RUNTIME)
        unwind = kernel.RtlVirtualUnwind
        unwind.argtypes = ct.c_uint32, U, U, ct.POINTER(RUNTIME), P, P, P, P
        unwind.restype = P
        for stem, image in (("emperor", "compact"), ("emperor_b0", "engine"),
                            ("emperor_b1", "extended")):
            dll = ct.CDLL(str(OUT / (stem + ".dll")))
            code = (OUT / (image + ".bin")).read_bytes()
            pc = ct.cast(dll.emp_run, P).value
            self.assertEqual(ct.string_at(pc, len(code)), code)
            self.assertTrue(code.startswith(PUSH))
            self.assertEqual(code.count(POP), 1)
            end = code.index(POP) + len(POP)
            base = U()
            entry = lookup(pc, ct.byref(base), None)
            self.assertTrue(entry)
            begin_rva, end_rva, desc = entry.contents
            self.assertEqual((begin_rva + base.value, end_rva + base.value), (pc, pc+end))
            # Version 1, no handler, eight UWOP_PUSH_NONVOL records, no frame register.
            expected = bytes([1, 12, 8, 0]) + b"".join(
                bytes([pos, reg << 4]) for pos, reg in reversed(list(zip(OFF[1:], REG))))
            self.assertEqual(ct.string_at(base.value + desc, len(expected)), expected)
            for n, off in enumerate(OFF):
                self.restore(unwind, entry, base, pc+off, n)
                self.restore(unwind, entry, base, pc+end-1-off, n)
            print(stem, "9 prologue/body and 9 epilogue positions")

    def restore(self, unwind, entry, base, ip, saved):
        # Offsets in AMD64 CONTEXT per winnt.h. Use only synthetic register
        # values and separate scratch storage; never install a running context.
        context = ct.create_string_buffer(1248)
        address = (ct.addressof(context) + 15) & -16
        ct.c_uint32.from_address(address + 48).value = 0x100003
        regs = (U * 17).from_address(address + 120)
        memory = ct.create_string_buffer(256)
        sp = ((ct.addressof(memory) + 128) & -16) + 8
        U.from_address(sp).value = 0x12345678
        for i, reg in enumerate(REG):
            marker = 0x12340000 + reg
            if i < saved:
                U.from_address(sp - 8*(i+1)).value = marker
            else:
                regs[reg] = marker
        regs[4], regs[16] = sp - 8*saved, ip
        data, frame = P(), U()
        unwind(0, base, ip, entry, address, ct.byref(data), ct.byref(frame), None)
        self.assertEqual((regs[4], regs[16]), (sp+8, 0x12345678))
        self.assertEqual([regs[r] for r in REG], [0x12340000+r for r in REG])


if __name__ == "__main__":
    unittest.main()
