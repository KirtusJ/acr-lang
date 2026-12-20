"""Build trusted claim, compare both encoders and test snapshot/commit schedules.

Windows x64. Requires Unicorn for the split-instruction schedules. Only the
pinned bytes run, never any file supplied from outside this checkout.
"""
import _ctypes
import ctypes as ct
import itertools
from hashlib import sha256
from pathlib import Path
import os
import struct
import tempfile
import unittest

import unicorn as u
from unicorn import x86_const as r
from x64 import EMX, EXAMPLES, MAX, U, run, coff
from x64_library import canonical, NAMES

RAW = (EXAMPLES/"claim.bin").read_bytes()
PIN = "d06c8565deafc8db5c15acf6e7b617834656b30820a7f772fc678ef80a6926a4"
PROFILE = b"CAS1"
TAG = 512 + 384
BASE, WORD, STACK = 0x10000, 0x20000, 0x30000
RETURN = BASE + 1024
EXIT = """xchg rax, r11
lock cmpxchg qword ptr [r9], r11
jne conflict
xor eax, eax
ret
conflict:
mov eax, 39
ret
overflow:
mov eax, 33
ret
reject:
mov eax, 37
ret
"""


def expect(snapshot, current, n, cap):
    total = snapshot + n
    if total > MAX:
        return 33, current
    if total > cap:
        return 37, current
    return (0, total) if current == snapshot else (39, current)


def dll_bytes(names):
    data = bytearray(canonical([(s, RAW) for s in names]))
    data[TAG:TAG+4] = PROFILE
    return bytes(data)


def llvm_explicit(src, tmp):
    asm, obj, raw = tmp/"oracle.s", tmp/"oracle.o", tmp/"oracle.bin"
    asm.write_text(".intel_syntax noprefix\n.text\n.globl claim\nclaim:\n"+src, encoding="ascii")
    run(os.getenv("CLANG", "clang"), "-c", "-target", "x86_64-unknown-none-elf", asm, "-o", obj)
    run(os.getenv("LLD", "lld"), "-flavor", "gnu", "-m", "elf_x86_64",
        "-Ttext=0", "--oformat=binary", "--entry=claim", "-o", raw, obj)
    return raw.read_bytes()


class Shared(unittest.TestCase):
    def setUp(self):
        self.assertEqual(sha256(RAW).hexdigest(), PIN)
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_profiles(self):
        raw, src = EXAMPLES/"claim.bin", EXAMPLES/"claim.emx"
        obj, binary = self.tmp/"c.obj", self.tmp/"c.bin"
        run(EMX, "--shared", "--raw", src, binary)
        self.assertEqual(binary.read_bytes(), RAW)
        # Use a second assembler with explicit prefix and compare/exchange.
        oracle = ("mov r11, qword ptr [r9]\n" + src.read_text("ascii")).replace(
            "publish\n", EXIT)
        self.assertEqual(llvm_explicit(oracle, self.tmp), RAW)
        run(EMX, "--shared", "object", "claim", src, obj)
        coff("claim", obj.read_bytes(), RAW)
        wrapped = self.tmp/"c2.obj"
        run(EMX, "--shared", "wrap", "claim", raw, wrapped)
        self.assertEqual(obj.read_bytes(), wrapped.read_bytes())
        run(EMX, "--shared", "check", raw)
        run(EMX, "check", raw, expected=1)
        private = EXAMPLES/"credit.bin"
        run(EMX, "--shared", "check", private, expected=1)
        for opts, bad in (([], raw), (["--shared"], private)):
            for sub in ("pack", "wrap"):
                dest = self.tmp/"never"
                args = (dest, "X", bad) if sub == "pack" else ("X", bad, dest)
                run(EMX, *opts, sub, *args, expected=1)
                self.assertFalse(dest.exists())
        for names in (["claim"], NAMES):
            dll = self.tmp/f"shared{len(names)}.dll"
            args = [v for name in names for v in (name, raw)]
            run(EMX, "--shared", "pack", dll, *args)
            self.assertEqual(dll.read_bytes(), dll_bytes(names))
            run(EMX, "--shared", "verify", dll)
            run(EMX, "verify", dll, expected=1)
            data = bytearray(dll.read_bytes())
            for off in (TAG, 1024, 1024+18, 1024+128*(len(names)-1)+16):
                data[off] ^= 0x01
                bad = self.tmp/"invalid.dll"
                bad.write_bytes(data)
                for opts in ([], ["--shared"]):
                    run(EMX, *opts, "verify", bad, expected=1)
                data[off] ^= 0x01

    def test_source(self):
        src = self.tmp/"short.emx"
        dest = self.tmp/"out.bin"
        for shared, program in [(False,"mov rax,rcx\npublish"), (True,"mov rax,rcx\ncommit"),
                                (True,"mov r11,rcx\nmov rax,r11\npublish"),
                                (True,"mov rax,r11\ncmp r11,rdx\ncmovb r11,rax\npublish"),
                                (True,"mov rax,r11\n"*32+"publish")]:
            src.write_text(program, encoding="ascii")
            run(EMX, *(["--shared"] if shared else []), "--raw", src, dest, expected=1)
            self.assertFalse(dest.exists())
        src.write_text("mov rax,r11\n"*30+"add rax,rcx\njc overflow\npublish", encoding="ascii")
        run(EMX, "--shared", "--raw", src, dest)
        self.assertEqual(dest.stat().st_size, 128)
        run(EMX, "--shared", "check", dest)

    def test_windows(self):
        dest = self.tmp/"fresh.dll"
        run(EMX, "--shared", "library", dest, "claim", EXAMPLES/"claim.emx")
        self.assertEqual(dest.read_bytes(), dll_bytes(["claim"]))
        lib = ct.CDLL(str(dest))
        try:
            fn = lib.claim
            self.assertEqual(ct.string_at(ct.cast(fn, ct.c_void_p).value, len(RAW)), RAW)
            fn.argtypes = (U,U,U,ct.POINTER(U))
            fn.restype = ct.c_uint32
            for x,n,cap in itertools.product((0,1,7,8,2**63,MAX-1,MAX), repeat=3):
                buf = (U*3)(42,x,73)
                rc = fn(n,cap,MAX,ct.cast(ct.byref(buf,8),ct.POINTER(U)))
                self.assertEqual((rc,buf[1]), expect(x,x,n,cap))
                self.assertEqual((buf[0],buf[2]),(42,73))
        finally:
            _ctypes.FreeLibrary(lib._handle)

    def test_schedules(self):
        # Each successful path has two shared-word events. Pause immediately
        # after the load. Retrying is outside the tested machine code.
        cpu = u.Uc(u.UC_ARCH_X86, u.UC_MODE_64)
        cpu.mem_map(BASE, 4096, u.UC_PROT_READ | u.UC_PROT_EXEC)
        cpu.mem_write(BASE, RAW)
        for page in (WORD, STACK):
            cpu.mem_map(page,4096,u.UC_PROT_READ | u.UC_PROT_WRITE)
        def write(x):
            cpu.mem_write(WORD, struct.pack("<Q", x))
        def read():
            return struct.unpack("<Q", cpu.mem_read(WORD,8))[0]
        def begin(n,cap,slot):
            sp = STACK + 0x108 + 128*slot
            cpu.mem_write(sp, struct.pack("<Q",RETURN))
            for reg, v in [(r.UC_X86_REG_RSP,sp),(r.UC_X86_REG_RCX,n),
                           (r.UC_X86_REG_RDX,cap),(r.UC_X86_REG_R9,WORD)]:
                cpu.reg_write(reg,v)
            cpu.emu_start(BASE, BASE+3, count=1)
            self.assertEqual(cpu.reg_read(r.UC_X86_REG_R11),read())
            return cpu.context_save(), read(), n, cap
        def finish(frame):
            ctx, snapshot, n, cap = frame
            before = read()
            cpu.context_restore(ctx)
            cpu.emu_start(BASE+3, RETURN, count=30)
            self.assertEqual(cpu.reg_read(r.UC_X86_REG_RIP),RETURN)
            rc = cpu.reg_read(r.UC_X86_REG_RAX)
            self.assertEqual((rc,read()),expect(snapshot,before,n,cap))
            return rc

        schedules = [p for p in itertools.permutations(range(6))
                     if all(p.index(i)<p.index(i+3) for i in range(3))]
        self.assertEqual(len(schedules), 90)
        for start, cap, weights in [(0, 10, (1,1,1)), (5, 9, (1,3,4)),
                                     (MAX-1, MAX, (1,2,1)), (8,7,(1,0,MAX))]:
            for order in schedules:
                write(start)
                work, accepted = {}, 0
                for step in order:
                    if step < 3:
                        work[step] = begin(weights[step],cap,step)
                    elif finish(work[step-3]) == 0:
                        accepted += weights[step-3]
                self.assertEqual(read(),start+accepted)

        write(0)
        a,b = begin(1,2,0),begin(1,2,1)
        self.assertEqual((finish(a),finish(b),read()),(0,39,1))
        # Equality cannot distinguish a cell restored by an external writer.
        write(4)
        frame = begin(1,9,0)
        write(7)
        write(4)
        self.assertEqual((finish(frame),read()),(0,5))


if __name__ == "__main__":
    unittest.main()
