"""Reference host for RoBird. The Python wire-format reader is independent of Rust.

Usage: host.py c|d|g|t <in> <out> [prior=FILE] [slots=16] [mt=16] [n=...] [seed=1] [trace=FILE] [fnv=1]
The host gathers the words an image names, calls the engine, and stores what comes back.
"""
import ctypes as ct
import os
import struct
import zlib
import sys
from array import array
from pathlib import Path

import gen

ROOT = Path(__file__).resolve().parents[1]


class Engine:
    def __init__(self):
        win = sys.platform == "win32"
        default = ROOT / "out" / ("emperor.dll" if win else "emperor.so")
        lib = ct.CDLL(str(Path(os.environ.get("EMPEROR_SO", default)).resolve()))
        self.entry = lib.emp_run if win else lib.emp_sysv
        self.entry.argtypes = [ct.c_void_p]
        self.entry.restype = None
        self.space = ct.create_string_buffer(16384 + 64)
        self.base = (ct.addressof(self.space) + 63) & -64
        self.loaded = None

    def run(self, key, image, data):
        base = self.base
        if self.loaded != key:
            ct.memmove(base + 1024, image, len(image))
            self.loaded = key
        ct.memmove(base + 496, struct.pack("<III", len(image), len(data), 1 << 20), 12)
        ct.memmove(base + 512, data, len(data))
        self.entry(base)
        status, offset, steps, count = struct.unpack("<IIII", ct.string_at(base, 16))
        if status:
            raise RuntimeError("image %s stopped: status %d at cell %d" % (key, status, (offset - 16) // 8))
        return ct.string_at(base + 32, count), steps


def fnv(mem):
    h = 0xcbf29ce484222325
    for w in mem:
        h = ((h ^ w) * 0x100000001b3) & 0xffffffffffffffff
    return h


class Host:
    def __init__(self, slog, mtlog, hist):
        self.lay, self.imgs, man = gen.build(slog, mtlog, hist)
        self.man = {m["id"]: m for m in man}
        self.mem = array("H", [0]) * self.lay["words"]
        self.reg = [0] * 8
        self.eng = Engine()
        self.steps = 0
        self.calls = 0

    def field(self, rq, req):
        off, width, shr, scale = rq
        return scale * (int.from_bytes(req[off:off + width], "little") >> shr) if width else 0

    def addr(self, x, req):
        a = x["base"] + (self.reg[x["reg"]] if x["reg"] >= 0 else 0) + self.field(x["rq"], req)
        v = x.get("via")
        if v:
            va = v["base"] + (self.reg[v["reg"]] if v["reg"] >= 0 else 0) + self.field(v["rq"], req)
            word = sum(self.mem[va + j] << (16 * j) for j in range(v["words"]))
            a += v["scale"] * (word & v["mask"])
        return a

    def run(self, mode, stream, rem, rem2=0, trace=None, seed=1):
        mem = self.mem
        carry = bytearray(gen.C)
        carry[0] = mode
        struct.pack_into("<II", carry, 32, rem, rem2)
        req, at, out, img = b"", 0, bytearray(), 0
        state = (seed * 0x9E3779B97F4A7C15 | 1) & ((1 << 64) - 1)
        window, end = bytearray(4), len(stream)
        budget = 12 * (rem + rem2) + 2
        while img != 255:
            if self.calls >= budget:
                raise ValueError("job budget exhausted")
            m = self.man[img]
            data = bytearray(m["size"])
            if rem2 and at >= len(stream):
                if not at <= end <= at + 4:
                    raise ValueError("invalid sample cursor")
                while end < at + 4:
                    state ^= (state << 13) & ((1 << 64) - 1)
                    state ^= state >> 7
                    state ^= (state << 17) & ((1 << 64) - 1)
                    window.pop(0)
                    window.append((state >> 24) & 255)
                    end += 1
                data[1:5] = window
            else:
                data[1:5] = (stream[at:at + 4] + bytes(4))[:4]
            data[gen.IN_C:gen.IN_C + gen.C] = carry
            for e_at, off, n in m["echo"]:
                data[e_at:e_at + n] = req[off:off + n]
            addrs = []
            for x in m["gather"]:
                a = self.addr(x, req)
                addrs.append(a)
                data[x["at"]:x["at"] + 2 * x["n"]] = mem[a:a + x["n"]].tobytes()
            o, steps = self.eng.run(img, self.imgs[m["file"]], bytes(data))
            self.steps += steps
            self.calls += 1
            nxt, cons, emitn = o[0], o[1], o[2]
            for j in range(emitn):
                out.append(o[7 - j])
            at += cons
            if cons > 4 or emitn > 4 or (not rem2 and at > len(stream)):
                raise ValueError("invalid consumption or truncated input")
            for gi, w_at in m["wb"]:
                x = m["gather"][gi]
                mem[addrs[gi]:addrs[gi] + x["n"]] = array("H", o[w_at:w_at + 2 * x["n"]])
            if m["xw"] >= 0:
                p = m["xw"]
                for j in range(o[p]):
                    a, v = struct.unpack_from("<IH", o, p + 1 + 6 * j)
                    mem[a] = v
            if m["zf"] >= 0:
                p = m["zf"]
                for j in range(o[p]):
                    a, = struct.unpack_from("<I", o, p + 1 + 4 * j)
                    mem[a:a + 15] = array("H", bytes(30))
            if m["sr"] >= 0:
                self.reg = list(struct.unpack_from("<8I", o, m["sr"]))
            req = o[m["req"][0]:m["req"][0] + m["req"][1]]
            if carry[0] == 2 and o[m["carry"]] == 1 and (not rem2 or at != len(stream) + 4):
                raise ValueError("incorrect sampling boundary")
            carry = o[m["carry"]:m["carry"] + gen.C]
            if trace is not None and img == 2:
                trace.write("%08x %08x\n" % struct.unpack_from("<II", carry, 40))
            img = nxt
        self.consumed = at - len(stream)
        if rem2 and not 4 <= self.consumed <= 32 * rem2 + 4:
            raise ValueError("invalid sample length")
        if self.calls != budget or self.consumed < 0:
            raise ValueError("incomplete stream")
        if mode == 1 and (self.consumed or carry[40:44] != carry[48:52] or len(out) != rem):
            raise ValueError("trailing or noncanonical range code")
        return bytes(out)


WORDS = 23050
LIMIT = 128 << 20
MAGIC = b"\xff\xff\xff\xffRBC1"


def checked_prior(path, slog, mtlog):
    if path is None:
        return None, b""
    if Path(path).stat().st_size != 8 + 2 * WORDS:
        raise ValueError("prior size")
    b = Path(path).read_bytes()
    if b[:4] != b"RBP1" or struct.pack("<I", zlib.crc32(b[:-4])) != b[-4:]:
        raise ValueError("invalid prior")
    return array("H", b[4:-4]), MAGIC + bytes((slog, mtlog, 0, 0)) + b[-4:]


def main():
    if sys.byteorder != "little":
        raise ValueError("x86-64 engine requires little-endian words")
    mode, src, dst = sys.argv[1:4]
    opt = {}
    for a in sys.argv[4:]:
        key, value = a.split("=", 1)
        if key in opt or key not in ("slots", "mt", "n", "limit", "seed", "trace", "fnv", "prior"):
            raise ValueError("duplicate or unknown option")
        opt[key] = value
    slog, mtlog = int(opt.get("slots", 16)), int(opt.get("mt", 16))
    limit = int(opt.get("limit", LIMIT))
    seed = int(opt.get("seed", 1))
    if not (0 <= limit <= LIMIT and -(1 << 63) <= seed < 1 << 64):
        raise ValueError("limit or seed")
    prior, header = checked_prior(opt.get("prior"), slog, mtlog)
    data = Path(src).read_bytes()
    second = 0
    if mode in ("c", "t"):
        n = int(opt.get("n", len(data)))
        if not 0 <= n <= LIMIT:
            raise ValueError("invalid input length")
        data = data[:n]
        stream, first = data, len(data)
    elif mode == "d":
        if prior is not None:
            if len(data) < 28 or not data.startswith(header):
                raise ValueError("prior / layout mismatch")
            checksum, = struct.unpack_from("<I", data, 16)
            data = data[20:]
        if len(data) < 8:
            raise ValueError("short frame")
        first, = struct.unpack_from("<I", data)
        stream = data[4:]
    elif mode == "g":
        stream, first, second = data, len(data), int(opt.get("n", 256))
    else:
        raise ValueError("expected c, d, g or t")
    if second < 0 or first + second > limit:
        raise ValueError("stream exceeds limit")
    h = Host(slog, mtlog, first + second + 1)
    learned = slice(h.lay["sm"], h.lay["apm"])
    if prior is not None:
        if len(prior) != h.lay["apm"] - h.lay["sm"]:
            raise ValueError("prior layout")
        h.mem[learned] = prior
    trace = open(opt["trace"], "w") if "trace" in opt else None
    try:
        out = h.run({"c": 0, "d": 1, "t": 2, "g": 2}[mode], stream, first, second, trace, seed)
    finally:
        if trace is not None:
            trace.close()
    if mode == "c":
        if prior is not None:
            header += struct.pack("<I", zlib.crc32(data))
        out = header + struct.pack("<I", first) + out
    elif mode == "t":
        out = b"RBP1" + h.mem[learned].tobytes()
        out += struct.pack("<I", zlib.crc32(out))
    elif mode == "d" and prior is not None and zlib.crc32(out) != checksum:
        raise ValueError("decoded CRC mismatch")
    Path(dst).write_bytes(out)
    digest = "%016x" % fnv(h.mem) if opt.get("fnv") == "1" else ""
    print('{"out":%d,"calls":%d,"cells":%d,"words":%d,"fnv":"%s","consumed":%d}' %
          (len(out), h.calls, h.steps, len(h.mem), digest, h.consumed))


if __name__ == "__main__":
    main()
