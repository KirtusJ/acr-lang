"""A bounded host for an immutable weight table and a trusted compact engine."""
import ctypes as ct
from hashlib import sha256
from pathlib import Path
import platform
import struct
import sys

U64 = (1 << 64) - 1
LIMIT = 65536
SHA = "d5b4ea710643e99743f7ada28db58c9dde1d0e571bf6a005885eca9e36157cab"
FUEL = 220


class Selector:
    """One workspace per thread. The supplied native library must be trusted."""

    def __init__(self, library):
        if (sys.platform not in ("win32", "linux") or ct.sizeof(ct.c_void_p) != 8
                or platform.machine().lower() not in ("amd64", "x86_64")):
            raise OSError("expected x86-64 Windows or Linux")
        image = Path(__file__).with_name("rank.emp").read_bytes()
        if sha256(image).hexdigest() != SHA or len(image) != 152:
            raise ValueError("rank image mismatch")
        lib = ct.CDLL(str(Path(library).resolve()))
        self.entry = lib.emp_run if sys.platform == "win32" else lib.emp_sysv
        self.entry.argtypes = [ct.c_void_p]
        self.entry.restype = None
        self.space = ct.create_string_buffer(16384 + 63)
        self.base = (ct.addressof(self.space) + 63) & -64
        self.image = image
        self.calls = 0

    def page(self, packet):
        if type(packet) is not bytes or len(packet) != 256:
            raise ValueError("one 256-byte page required")
        ct.memset(self.base, 0xa5, 288)
        ct.memmove(self.base + 1024, self.image, len(self.image))
        ct.memmove(self.base + 496, struct.pack("<III", 152, 256, FUEL), 12)
        ct.memmove(self.base + 512, packet, 256)
        self.entry(self.base)
        self.calls += 1
        result = ct.string_at(self.base, 288)
        code, at, spent, length, count, bound, prefix = struct.unpack_from("<IIIIQI4xQ", result)
        if code == 33:
            raise OverflowError(code, at)
        if code:
            raise RuntimeError("rank engine fault", code, at)
        if ((at, spent, length, bound) != (0xffffffff, FUEL, 8, FUEL)
                or count > 30 or any(result[28:32]) or any(result[40:])):
            raise RuntimeError("invalid rank result")
        return prefix, count

    def select(self, weights, total, ticket):
        if type(weights) is not tuple or not 1 <= len(weights) <= LIMIT:
            raise ValueError("expected a bounded nonempty tuple")
        if not (type(ticket) is type(total) is int and 0 <= ticket < total <= U64):
            raise ValueError("invalid ticket or total")
        index = prefix = 0
        for start in range(0, len(weights), 30):
            chunk = weights[start:start+30]
            if any(type(w) is not int or not 0 <= w <= U64 for w in chunk):
                raise ValueError("invalid weight")
            packet = struct.pack("<32Q", prefix, ticket, *chunk, *([0]*(30-len(chunk))))
            prefix, skipped = self.page(packet)
            index += skipped
        if prefix != total or index >= len(weights) or weights[index] == 0:
            raise ValueError("inconsistent weight table")
        return index
