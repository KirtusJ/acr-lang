"""Reference host for the language model images: a word memory and nothing else.

Usage: host.py c|d|g <in> <out> [slots=16] [mt=16] [n=...] [seed=1] [trace=FILE] [fnv=1]
The host gathers the words an image names, calls the engine, and stores what comes back.
"""
import ctypes as ct
import struct
import sys
from array import array
from pathlib import Path

import gen

ROOT = Path(__file__).resolve().parents[1]


class Engine:
    def __init__(self):
        lib = ct.CDLL(str(ROOT / "out" / "emperor.so"))
        self.entry = lib.emp_sysv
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
        self.mem = array("H", bytes(2 * self.lay["words"]))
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

    def run(self, mode, stream, rem, rem2=0, trace=None):
        mem = self.mem
        carry = bytearray(gen.C)
        carry[0] = mode
        struct.pack_into("<II", carry, 32, rem, rem2)
        req, at, out, img = b"", 0, bytearray(), 0
        while img != 255:
            m = self.man[img]
            data = bytearray(m["size"])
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
            carry = o[m["carry"]:m["carry"] + gen.C]
            if trace is not None and img == 2:
                trace.write("%08x %08x\n" % struct.unpack_from("<II", carry, 40))
            img = nxt
        return bytes(out)


def xorshift(seed, n):
    st = (seed * 0x9E3779B97F4A7C15 | 1) & (1 << 64) - 1
    out = bytearray()
    for _ in range(n):
        st ^= (st << 13) & (1 << 64) - 1
        st ^= st >> 7
        st ^= (st << 17) & (1 << 64) - 1
        out.append((st >> 24) & 255)
    return bytes(out)


def main():
    mode, src, dst = sys.argv[1:4]
    opt = dict(a.split("=") for a in sys.argv[4:])
    slog, mtlog = int(opt.get("slots", 16)), int(opt.get("mt", 16))
    data = Path(src).read_bytes()
    trace = open(opt["trace"], "w") if "trace" in opt else None
    if mode == "c":
        data = data[:int(opt.get("n", len(data)))]
        h = Host(slog, mtlog, len(data) + 1)
        out = struct.pack("<I", len(data)) + h.run(0, data, len(data), trace=trace)
    elif mode == "d":
        n, = struct.unpack_from("<I", data)
        h = Host(slog, mtlog, n + 1)
        out = h.run(1, data[4:] + bytes(8), n, trace=trace)
    else:
        n = int(opt.get("n", 256))
        h = Host(slog, mtlog, len(data) + n + 1)
        out = h.run(2, data + xorshift(int(opt.get("seed", 1)), 4 * n + 64), len(data), n, trace=trace)
    Path(dst).write_bytes(out)
    digest = "%016x" % fnv(h.mem) if "fnv" in opt else ""
    print('{"out":%d,"calls":%d,"cells":%d,"words":%d,"fnv":"%s"}' % (len(out), h.calls, h.steps, len(h.mem), digest))


if __name__ == "__main__":
    main()
