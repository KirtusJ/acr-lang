"""Windows x64. Assemble trusted examples, check the link and compare with Core.

Run native\\x64\\build.cmd, python tools/build.py, then python -B -O tests/x64.py.
No candidate file from outside the fixed examples is called as a function.
"""
import ctypes as ct
import itertools
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from direct import Engine, MAX, program, rows

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "native/x64/examples"
EMX = ROOT / "out/emx.exe"
U = ct.c_uint64
SENTINEL = 0xDBCDEEF01AFE51B0
FOOTER = """mov qword ptr [r9], rax
xor eax, eax
ret
overflow:
mov eax, 33
ret
reject:
mov eax, 37
ret
"""


def run(*argv, expected=0):
    r = subprocess.run(argv, capture_output=True, timeout=30, cwd=ROOT)
    if r.returncode != expected:
        raise RuntimeError(argv, r.returncode, r.stdout[:256], r.stderr[:256])
    return r


def llvm(src, tmp):
    """Independent Intel-syntax assembler. Spell out the one pseudo-instruction."""
    if src.count("\ncommit\n") != 1:
        raise ValueError("expected one commit on a line by itself")
    asm = tmp / "oracle.s"
    obj = tmp / "oracle.o"
    raw = tmp / "oracle.bin"
    asm.write_text(".intel_syntax noprefix\n.text\n.globl leaf\nleaf:\n"
                   + src.replace("\ncommit\n", "\n" + FOOTER), encoding="ascii")
    run(os.getenv("CLANG", "clang"), "-c", "-target", "x86_64-unknown-none-elf", asm, "-o", obj)
    run(os.getenv("LLD", "lld"), "-flavor", "gnu", "-m", "elf_x86_64",
        "-Ttext=0", "--oformat=binary", "--entry=leaf", "-o", raw, obj)
    return raw.read_bytes()


def coff(name, obj, raw):
    """Check file and section extent, relocation count, symbol and string table."""
    expected = (struct.pack("<HHIIIHH", 0x8664, 1, 0, 60+len(raw), 1, 0, 0)
                + struct.pack("<8sIIIIIIHHI", b".text", 0, 0, len(raw), 60, 0, 0, 0, 0, 0x60500020)
                + raw + struct.pack("<8sIhHBBI", name.encode("ascii"), 0, 1, 0x20, 2, 0, 4))
    if obj != expected:
        raise ValueError("COFF layout or machine bytes differ", name)


def invoke(fn, arguments, expected):
    buf = (U*3)(42, SENTINEL, 73)
    status = fn(*arguments, ct.cast(ct.byref(buf, 8), ct.POINTER(U)))
    if status != expected[0] or tuple(buf) != (42, expected[1], 73):
        raise ValueError(arguments, expected, status, tuple(buf))


class Native(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_examples(self):
        # Package only the three project-owned examples. Compare all bytes before
        # a call. Never invoke fuzzed bytes, hand-edited objects or source input.
        lib = self.tmp / "cases"
        run("cmd.exe", "/d", "/c", "native\\x64\\examples.cmd", str(lib))
        raw = {}
        for name in ("credit", "reserve", "sum"):
            raw[name] = (lib / (name + ".bin")).read_bytes()
            self.assertEqual(raw[name], (EXAMPLES / (name + ".bin")).read_bytes())
            self.assertEqual(raw[name], llvm((EXAMPLES / (name + ".emx")).read_text("ascii"), self.tmp))
            coff(name, (lib / (name + ".obj")).read_bytes(), raw[name])
        engine = Engine(compact=True)
        # Windows holds DLLs open while mapped. Unload before removing this folder.
        import _ctypes
        dll = ct.CDLL(str(lib / "examples.dll"))
        try:
            for name, code in raw.items():
                fn = getattr(dll, name)
                self.assertEqual(code, ct.string_at(ct.cast(fn, ct.c_void_p).value, len(code)))
                fn.argtypes = (U, U, U, ct.POINTER(U))
                fn.restype = ct.c_uint32
                count = 0
                if name == "sum":
                    values = (0, 1, 2, 3, 1 << 31, 1 << 32, (1 << 63)-1, 1 << 63, MAX-2, MAX-1, MAX)
                    for args in itertools.product(values, repeat=3):
                        value = sum(args)
                        invoke(fn, args, (0, value) if value <= MAX else (33, SENTINEL))
                        count += 1
                else:
                    image = program(name)
                    for data, want in rows(name):
                        # Core has a different ABI. Compare its complete observation
                        # to the old oracle, then compare the shared status and value.
                        if engine.run(image, data, want.spent) != want.encode():
                            self.fail(("Core", name, data.hex()))
                        args = struct.unpack("<3Q", data.ljust(24, b"\0"))
                        expected = (want.status, SENTINEL if want.status else want.value)
                        invoke(fn, args, expected)
                        count += 1
                print(name, len(code), "code bytes,", count, "cases")
        finally:
            _ctypes.FreeLibrary(dll._handle)

    def test_source_and_object(self):
        path, raw = self.tmp / "source file.emx", self.tmp / "out.bin"
        src = "# lead\r\n\tmovabs rax,0xffffffffffffffff # u64\r\ncommit"
        path.write_bytes(src.encode())
        run(EMX, "--raw", path, raw)
        run(EMX, "check", raw)
        code = raw.read_bytes()
        self.assertEqual(code, llvm(src.replace("\r", "")+"\n", self.tmp))
        run(EMX, "--raw", path, raw, expected=2)
        self.assertEqual(raw.read_bytes(), code)
        for symbol in ["_x", "a", "ABCDEFG8"]:
            obj = self.tmp / (symbol + ".obj")
            run(EMX, "object", symbol, path, obj)
            coff(symbol, obj.read_bytes(), code)
        for name in ["9a", "A-b", "é", "very_long", ""]:
            target = self.tmp/"untouched.obj"
            run(EMX, "object", name, path, target, expected=2)
            self.assertFalse(target.exists())

    def test_boundaries(self):
        src, dest = self.tmp/"max.emx", self.tmp/"max.bin"
        program = b"movabs rax, 0x0\n"*11 + b"commit\n#"
        src.write_bytes(program.ljust(16384, b" "))
        run(EMX, "--raw", src, dest)
        self.assertEqual(len(dest.read_bytes()), 128)
        run(EMX, "check", dest)
        for i, (text, rc) in enumerate([(program.ljust(16385,b" "),2),
                                        (b"mov rax, rcx\n"+program,1),
                                        (b"jc overflow\n"*56+b"commit",1)]):
            src.write_bytes(text)
            out = self.tmp / f"reject{i}"
            run(EMX, "--raw", src, out, expected=rc)
            self.assertFalse(out.exists())

    def test_refusals(self):
        src = self.tmp / "refuse.emx"
        dest = self.tmp / "refuse.bin"
        cases = [b"", b"commit", b"# no program\n", b"mov rax,rcx",
                 b"mov rax,rcx\ncommit\ncommit", b"mov rax,rcx\ncommit\nmov rcx,rdx",
                 b"mov rax,rcx\rcommit\n", b"mov rax,rcx\ncommit\0",
                 b"mov rax,rcx\ncommit#\x80", b"\xef\xbb\xbfmov rax,rcx\ncommit"]
        for bad in ["mov rax,r9", "mov rax,r10", "mov rsp,rcx", "mov rax,[rcx]",
                    "mov rax rcx", "movabs rax,0x", "movabs rax,0x10000000000000000",
                    "movabs rax,0x1fZ", "mov rax,rcx; ret", "cmp rcx,rdx",
                    "cmove rax,rcx", "add rcx,rdx", "sub rdx,r8\njb reject",
                    "cmp r8,rcx\njc overflow", "cmp rcx,rdx\ncmova r10,rdx",
                    "cmp rax,rdx\ncmovb rax,r11", "cmp rdx,r8\njne rejectx",
                    "add rax,rcx\nmov rax,rcx\njc overflow", "jc overflow", "commitmore"]:
            cases.append(("mov rax,rcx\n" + bad + "\ncommit\n").encode())
        for i, data in enumerate(cases):
            src.write_bytes(data)
            rejected = run(EMX, "--raw", src, dest, expected=1)
            self.assertIn(b"emx:", rejected.stderr)
            self.assertFalse(dest.exists(), i)
        src.write_bytes(b"# hi\n\nbogus\n")
        self.assertTrue(run(EMX, "--raw", src, dest, expected=1).stderr.endswith(b" 3\n"))
        run(EMX, "check", ROOT/"examples/direct/credit.emp", expected=1)

    def test_encoding(self):
        # Cover the whole register matrix with both ModRM directions, all
        # condition codes and every REX combination. Compare without executing.
        regs = ("rax", "rcx", "rdx", "r8", "r10", "r11")
        cases = []
        for i, dst in enumerate(regs):
            for j, src in enumerate(regs):
                cc = ("b", "ae", "e", "ne", "be", "a")[(i+j) % 6]
                text = f"""movabs rax, 0x8000000000000000
movabs r10, 0xabcdef
mov r11, rdx
mov {dst}, {src}
add {dst}, {src}
jc overflow
sub {dst}, {src}
jc overflow
and {dst}, {src}
or {dst}, {src}
xor {dst}, {src}
cmp {src}, {dst}
cmov{cc} {dst}, {src}
cmp {dst}, {src}
j{cc} reject
commit
"""
                cases.append(text)
        src = self.tmp / "matrix.emx"
        for i, asm in enumerate(cases):
            src.write_text(asm, encoding="ascii")
            out = self.tmp/f"{i}.bin"
            run(EMX, "--raw", src, out)
            self.assertEqual(out.read_bytes(), llvm(asm, self.tmp), asm)


if __name__ == "__main__":
    unittest.main(verbosity=2)
