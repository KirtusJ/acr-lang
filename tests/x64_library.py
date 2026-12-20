"""Exercise direct PE emission with only emx.exe on the application build path.

Run after native/x64/build.cmd on Windows x64. Only fixed checked-in examples
are loaded. Adverse files are data for the checker, never passed to a loader.
"""
import _ctypes
import ctypes as ct
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "native/x64/examples"
NAMES = ("A", "A1", "ABCDEFG8", "Az", "Z", "_", "_0", "a", "a0",
         "a1234567", "a9", "aa", "ab", "b", "x", "z")
LEAVES = ("credit", "reserve", "sum")
U = ct.c_uint64
MAX = (1 << 64) - 1


def canonical(pairs):
    """Independent field layout. Compare the whole file, including slack."""
    code = b"".join(body.ljust(128, b"\xcc") for _, body in pairs)
    code = code.ljust((len(code) + 511) & -512, b"\xcc")
    header = bytearray(512)
    header[:2] = b"MZ"
    struct.pack_into("<I", header, 60, 128)
    struct.pack_into("<4sHHIIIHH", header, 128, b"PE", 0x8664, 2, 0, 0, 0, 240, 0x2022)
    struct.pack_into("<H2x5IQII", header, 152, 523, len(code), 512, 0, 0, 8192,
                     0x180000000, 4096, 512)
    struct.pack_into("<6H4IHH4Q4I", header, 192, 6, 0, 0, 0, 6, 0, 0, 12288, 512, 0,
                     3, 0x160, 1048576, 4096, 1048576, 4096, 0, 16, 4096, 512)
    struct.pack_into("<8s4I12xI", header, 392, b".rdata", 512, 4096, 512, 512, 0x40000040)
    struct.pack_into("<8s4I12xI", header, 432, b".text", len(code), 8192,
                     len(code), 1024, 0x60000020)
    table = bytearray(512)
    n = len(pairs)
    struct.pack_into("<7I12s", table, 12, 4136, 1, n, n, 4160, 4224, 4288, b"Emperor.dll")
    for i, (name, body) in enumerate(pairs):
        struct.pack_into("<I", table, 64+i*4, 8192+i*128)
        struct.pack_into("<I", table, 128+i*4, 4320+i*9)
        struct.pack_into("<H", table, 192+i*2, i)
        struct.pack_into("9s", table, 224+i*9, name.encode("ascii"))
        table[368+i] = len(body)
    return bytes(header + table + code)


class Library(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.tool = shutil.copyfile(ROOT / "out/emx.exe", self.tmp / "emx.exe")
        for name in LEAVES:
            shutil.copyfile(EX / (name + ".emx"), self.tmp / (name + ".emx"))
            shutil.copyfile(EX / (name + ".bin"), self.tmp / (name + ".bin"))

    def test_binary_only(self):
        for name in LEAVES:
            (self.tmp / (name + ".emx")).unlink()
        self.cmd("pack", "three.dll", "credit", "credit.bin", "reserve",
                 "reserve.bin", "sum", "sum.bin")
        self.cmd("verify", "three.dll")
        self.assertEqual((self.tmp / "three.dll").read_bytes(),
                         canonical([(n, (EX / (n + ".bin")).read_bytes()) for n in LEAVES]))

    def cmd(self, *args, status=0):
        proc = subprocess.run([self.tool, *args], cwd=self.tmp, capture_output=True,
                              env={"SystemRoot": os.environ["SystemRoot"], "PATH": ""},
                              timeout=10)
        self.assertEqual(proc.returncode, status, (args, proc.stdout, proc.stderr))

    def build(self, tag, names):
        pairs, text, binary = [], [], []
        for i, name in enumerate(names):
            leaf = LEAVES[i % 3]
            pairs.append((name, (self.tmp / (leaf+".bin")).read_bytes()))
            text.extend([name, leaf+".emx"])
            binary.extend([name, leaf+".bin"])
        a, b = self.tmp/(tag+" text.dll"), self.tmp/(tag+" binary.dll")
        self.cmd("library", a, *text)
        self.cmd("pack", b, *binary)
        self.assertEqual(a.read_bytes(), canonical(pairs))
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.cmd("verify", b)
        return a, b

    def test_exports(self):
        # Verify every count and every table boundary before any loader call.
        for n in range(1, 17):
            a, b = self.build(str(n), NAMES[:n])
            self.assertEqual(a.stat().st_size, 1024 + 512*((n+3)//4))
        dlls = []
        try:
            for path in (a, b):
                lib = ct.CDLL(str(path))
                dlls.append(lib)
                for i, name in enumerate(NAMES):
                    fn = getattr(lib, name)
                    self.assertEqual(ct.cast(fn, ct.c_void_p).value, lib._handle+8192+128*i)
                    self.assertEqual(ct.cast(lib[i+1], ct.c_void_p).value,
                                     ct.cast(fn, ct.c_void_p).value)
                    fn.argtypes = U, U, U, ct.POINTER(U)
                    fn.restype = ct.c_uint32
                    for triple in ((9, 3, 14), (MAX, 1, 0), (0, MAX, 1), (0, 0, 0)):
                        x, y, z = triple
                        want = ((37, 91) if x > z else (0, min(x+y, z)),
                                (0, x & (x-1)),
                                (33, 91) if x+y+z > MAX else (0, x+y+z))[i % 3]
                        result = U(91)
                        self.assertEqual((fn(x, y, z, ct.byref(result)), result.value), want)
                with self.assertRaises(AttributeError):
                    getattr(lib, "absent")
            self.assertNotEqual(dlls[0]._handle, dlls[1]._handle)
        finally:
            for dll in dlls:
                _ctypes.FreeLibrary(dll._handle)

    def test_sources(self):
        for name in LEAVES:
            self.cmd("wrap", name, name+".bin", name+"-binary.obj")
            self.cmd("object", name, name+".emx", name+"-text.obj")
            self.assertEqual((self.tmp/(name+"-binary.obj")).read_bytes(),
                             (self.tmp/(name+"-text.obj")).read_bytes())
        # Lookahead after a shorter file must never see the previous suffix.
        full = (b"movabs rax, 0x0\n"*11 + b"commit\n#").ljust(16384, b" ")
        (self.tmp/"big").write_bytes(full)
        (self.tmp/"short").write_bytes(b"mov rax,rcx\ncommit")
        self.cmd("library", "max.dll", "A", "big", "B", "short")
        self.cmd("verify", "max.dll")
        self.assertEqual((self.tmp/"max.dll").read_bytes()[880:882], bytes([128, 21]))
        (self.tmp/"short").write_bytes(b"mov rax,rcx\ncommit\r")
        self.cmd("library", "none", "A", "big", "B", "short", status=1)
        self.assertFalse((self.tmp/"none").exists())

    def test_refusals(self):
        good = "credit.bin"
        self.cmd("pack", "ok", "x", good)
        saved = (self.tmp/"ok").read_bytes()
        self.cmd("pack", "ok", "b", "sum.bin", status=2)
        self.assertEqual((self.tmp/"ok").read_bytes(), saved)
        for tail in ([], ["x"], ["", good], ["a",good,"a",good], ["z",good,"a",good],
                     ["9",good], ["a","missing"], ["a",good,"y","missing"],
                     ["ABCDEFGHI",good], ["a-b",good], ["A",good]*17):
            self.cmd("pack", "none", *tail, status=2)
            self.assertFalse((self.tmp/"none").exists())
        for bad in (b"", b"\xc3", b"\x00"*129, b"\xff"*128, saved, b"mov rax,rcx\ncommit"):
            (self.tmp/"bad").write_bytes(bad)
            self.cmd("pack", "none", "A",good,"Z","bad",status=1)
            self.cmd("wrap", "Z","bad","none",status=1)
            self.assertFalse((self.tmp/"none").exists())

    def test_mutations(self):
        a, _ = self.build("valid", LEAVES)
        data = a.read_bytes()
        trial = self.tmp/"trial.dll"
        def check(b, status=1):
            trial.write_bytes(b)
            self.cmd("verify", trial, status=status)

        for size in (0, 128, 1024, 1535):
            check(data[:size])
        check(data+b"\0")
        for off in (0, 60, 128, 132, 134, 146, 152, 156, 168, 176, 184, 208, 212, 222,
                    264, 272, 288, 304, 392, 428, 432, 440, 444, 448, 452, 471, 511,
                    512, 528, 532, 536, 540, 576, 640, 704, 744, 765, 880, 881, 1023,
                    1024, 1066, 1067, 1151, 1535):
            changed = bytearray(data)
            changed[off] ^= 0x80
            check(changed)
        for i, name in ((0, b"9bad"), (1, b"credit"), (2, b"A"), (0, b"A\0bad")):
            changed = bytearray(data)
            at = 736+9*i
            changed[at:at+9] = name.ljust(9, b"\0")
            check(changed)
        # Structural validity cannot detect a different legal program.
        key = bytes.fromhex("48 0f 47 c2")
        self.assertEqual(data.count(key), 1)
        check(data.replace(key, bytes.fromhex("48 0f 42 c2")), 0)


if __name__ == "__main__":
    unittest.main()
