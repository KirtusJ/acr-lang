"""Run python tests/x64_check.py after native/x64/build.cmd on Windows x64.

Only the standalone verifier is linked and called. All candidates stay data.
"""
import ctypes as C
import mmap
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXITS = bytes.fromhex("49 89 01 31 c0 c3  b8 21 00 00 00 c3  b8 25 00 00 00 c3")
INIT = bytes.fromhex("48 89 c8")  # mov rax, rcx
CMP = bytes.fromhex("48 39 d1")   # cmp rcx, rdx
INPUTS = {1, 2, 8}
ALLOWED = INPUTS | {0, 10, 11}


def initialize(reg):
    return bytes([0x48 + reg // 8, 0x89, 0xc8 + reg % 8])


def cases():
    for size in range(112):
        yield (INIT * 40)[:size], 0 < size <= 110 and size % 3 == 0
    for reg in range(16):
        immediate = bytes([0x48 + reg // 8, 0xb8 + reg % 8]) + b"\xff" * 8
        yield immediate, reg == 0
        yield initialize(reg), reg == 0
        yield INIT + immediate, reg in ALLOWED

    # No other unit can consume eight zero bytes after a two-byte header.
    for rex in range(256):
        for op in range(256):
            reg = op - 0xb8 + 8 * (rex & 1)
            valid = rex in (0x48, 0x49) and 0xb8 <= op <= 0xbf and reg in ALLOWED
            yield INIT + bytes([rex, op]) + bytes(8), valid

    # Every possible initialization state and register pair. Set RAX after
    # the tested unit when needed to isolate its own read-before-write rule.
    for mask in range(8):
        extra = [r for i, r in enumerate((0, 10, 11)) if mask >> i & 1]
        ready = INPUTS.union(extra)
        before = b"".join(map(initialize, extra))
        after = b"" if 0 in ready else INIT
        for rex in (0x48, 0x49, 0x4c, 0x4d):
            for m in range(256):
                rm = m % 8 + (8 if rex & 1 else 0)
                reg = m // 8 % 8 + (8 if rex & 4 else 0)
                source = m >= 0xc0 and reg in ready
                both = source and rm in ready
                yield before + bytes([rex, 0x89, m]) + after, source and rm in ALLOWED
                for op in (0x21, 0x09, 0x31):
                    yield before + bytes([rex, op, m]) + after, both
                for op in (0x01, 0x29):
                    yield before + bytes([rex, op, m, 0x72, len(after) + 6]) + after, both
                for cc in range(2, 8):
                    jump = bytes([0x70 + cc, len(after) + 12])
                    yield before + bytes([rex, 0x39, m]) + jump + after, both
                    yield before + CMP + bytes([rex, 0x0f, 0x40 + cc, m]) + after, both

    for v in range(256):
        yield INIT + bytes([v, 0x89, 0xc8]), v in (0x48, 0x49)
        yield INIT + bytes([0x48, v, 0xc8]), v in (0x89, 0x21, 0x09, 0x31)
        yield INIT + CMP + bytes([v, 0x0f, 0x42, 0xc8]), v in (0x48, 0x49)
        yield INIT + CMP + bytes([0x48, v, 0x42, 0xc8]), v == 0x0f
        yield INIT + CMP + bytes([0x48, 0x0f, v, 0xc8]), 0x42 <= v <= 0x47

    # All short branch encodings at two distances, including a 128-byte image.
    for after in (INIT, INIT * 35):
        for op in (0x01, 0x29, 0x39):
            distance = len(after) + (12 if op == 0x39 else 6)
            for jump in range(256):
                valid = 0x72 <= jump <= 0x77 if op == 0x39 else jump == 0x72
                for offset in range(256):
                    unit = bytes([0x48, op, 0xd1, jump, offset])
                    yield unit + after, valid and offset == distance

    for unit in (b"\x48\xb8" + b"\xff" * 8, CMP + b"\x48\x0f\x46\xc1",
                 CMP + b"\x77\x0c", b"\x48\x01\xc8\x72\x06"):
        for size in range(len(unit) + 1):
            yield INIT + unit[:size], size in (0, len(unit))


def images():
    for body, valid in cases():
        yield body + EXITS, valid
    for size in range(len(EXITS)):
        yield INIT + EXITS[:size], False
    for body in (INIT, INIT * 36):
        for i, expected in enumerate(EXITS):
            for v in range(256):
                yield body + EXITS[:i] + bytes([v]) + EXITS[i+1:], v == expected


def exercise(check, start, end, candidates, minimum):
    # Invalid lengths must be rejected before accessing even the first byte.
    for n in (*range(minimum), 129, 130, 0x80000000, 0xffffffff):
        if check(end, n) != 1:
            raise AssertionError(("length", n))
    for n in range(129):
        if check(None, n) != 1:
            raise AssertionError(("null", n))
    for count, (image, valid) in enumerate(candidates(), 1):
        for pointer in (start, end - len(image)):
            C.memmove(pointer, image, len(image))
            got = check(pointer, len(image))
            if got != int(not valid):
                raise AssertionError((count, image.hex(), valid, got))
    print("x64 verifier passed", count, "cases at both page edges plus length and null checks")


def guarded(check, candidates, minimum):
    # Reserve three pages. Commit only the center page as non-executable data.
    kernel = C.WinDLL("kernel32", use_last_error=True)
    alloc = kernel.VirtualAlloc
    alloc.argtypes = C.c_void_p, C.c_size_t, C.c_ulong, C.c_ulong
    alloc.restype = C.c_void_p
    free = kernel.VirtualFree
    free.argtypes = C.c_void_p, C.c_size_t, C.c_ulong
    page = mmap.PAGESIZE
    base = alloc(None, 3 * page, 0x2000, 1)  # MEM_RESERVE, PAGE_NOACCESS
    if not base:
        raise C.WinError(C.get_last_error())
    try:
        start = base + page
        if alloc(start, page, 0x1000, 4) != start:  # MEM_COMMIT, PAGE_READWRITE
            raise C.WinError(C.get_last_error())
        exercise(check, start, start + page, candidates, minimum)
    finally:
        if not free(base, 0, 0x8000):  # MEM_RELEASE
            raise C.WinError(C.get_last_error())


def main(symbol="emx_check", candidates=images, minimum=len(EXITS)):
    from _ctypes import FreeLibrary
    with tempfile.TemporaryDirectory(prefix="emx") as folder:
        path = Path(folder).resolve() / "check.dll"
        subprocess.run([os.environ.get("LLD", "lld.exe"), "-flavor", "link",
                        "/dll", "/noentry", "/nodefaultlib", "/machine:x64",
                        f"/export:{symbol}", f"/out:{path}", "out/emx-check.obj"],
                       cwd=ROOT, check=True)
        dll = C.WinDLL(str(path))
        try:
            check = getattr(dll, symbol)
            check.argtypes = C.c_void_p, C.c_uint32
            check.restype = C.c_uint32
            guarded(check, candidates, minimum)
        finally:
            FreeLibrary(dll._handle)


if __name__ == "__main__":
    main()
