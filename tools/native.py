"""Test adapter for a locally assembled, trusted DLL or shared object. No JIT."""
import ctypes as ct
import os
import platform
import struct
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "out"
ZERO = bytes(6144)


class Engine:
    def __init__(self, extended=False, compact=False):
        if platform.machine().lower() not in ("amd64", "x86_64") or ct.sizeof(ct.c_void_p) != 8:
            raise RuntimeError("x86-64 host required")
        windows = os.name == "nt"
        name = "emperor_b1" if extended else "emperor_b0"
        if compact:
            name = "emperor"
        self.lib = ct.CDLL(str(OUT / (name + (".dll" if windows else ".so"))))
        self.entry = self.lib.emp_run if windows else self.lib.emp_sysv
        self.entry.argtypes = [ct.c_void_p]
        self.entry.restype = None
        flat = "compact.bin" if compact else ("extended.bin" if extended else "engine.bin")
        self.blob = (OUT / flat).read_bytes()
        pc = ct.cast(self.lib.emp_run, ct.c_void_p).value
        legacy = self.lib.acr_run if windows else self.lib.acr_sysv
        if ct.cast(self.entry,ct.c_void_p).value != ct.cast(legacy,ct.c_void_p).value:
            raise RuntimeError("inconsistent alias")
        if not self.blob or ct.string_at(pc, len(self.blob)) != self.blob:
            raise RuntimeError("export text mismatch")
        self.space = ct.create_string_buffer(16384 + 144)
        self.address = (ct.addressof(self.space) + 79) & -16

    def run(self, image, data=b"", budget=1048576, fill=0xa5, sizes=None):
        if type(budget) is not int or not 0 <= budget <= 0xffffffff:
            raise ValueError("budget")
        if type(image) is not bytes or type(data) is not bytes:
            raise ValueError("bytes only")
        ilen, dlen = sizes if sizes is not None else (len(image), len(data))
        if any(type(n) is not int or not 0 <= n <= 0xffffffff for n in (ilen, dlen)):
            raise ValueError("transport size")
        base = self.address
        ct.memset(base-64, fill, 16384+128)
        ct.memmove(base+496, struct.pack("<III", ilen, dlen, budget), 12)
        ct.memmove(base+512, data, min(len(data), 256))
        ct.memmove(base+1024, image, min(len(image), 8208))
        saved = ct.string_at(base+288, 10240-288)
        self.entry(base)
        if ct.string_at(base+288, len(saved)) != saved:
            raise RuntimeError("preserved region changed")
        if ct.string_at(base+10240, 6144) != ZERO:
            raise RuntimeError("workspace residue")
        for p in (base-64, base+16384):
            if ct.string_at(p, 64) != bytes([fill])*64:
                raise RuntimeError("guard changed")
        result = ct.string_at(base, 288)
        if result[:4] == b"\xff\0\0\0":
            raise RuntimeError("unexpected dispatch")
        return result
