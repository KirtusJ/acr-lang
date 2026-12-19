"""Workloads for the audit. Images are read as data from the frozen tree."""
from pathlib import Path
import json
import struct
import zlib

ROOT = Path(__file__).resolve().parents[2]
CAP = 1 << 20


def emp(rel):
    return (ROOT / rel).read_bytes()


def cell(op, x=0, y=0, z=0, k=0):
    return bytes([op, x, y, z]) + k.to_bytes(4, "little")


def image(cells, profile=1, size=0, output=0):
    return struct.pack("<4sBBHHHHH", bytes.fromhex("a743521a"), 1, profile, 0,
                       len(cells), size, output, 0) + b"".join(cells)


def stream_rows(rel):
    s, i, rows = emp(rel), 0, []
    while i < len(s):
        n, budget = struct.unpack_from("<II", s, i)
        rows.append((s[i + 8:i + 8 + n], budget))
        i += 8 + n
    return rows


def vectors(rel, key):
    doc = json.loads(emp(rel))
    return [(bytes.fromhex(it["input"]), it["budget"], it["result"]) for it in doc[key]]


def extremes(rel, key):
    """Successful full-budget requests with the fewest and the most steps."""
    ok = [(r["steps"], d) for d, b, r in vectors(rel, key) if r["status"] == 0 and b == CAP]
    ok.sort(key=lambda t: t[0])
    return ok[0][1], ok[-1][1]


def source_record(text, x):
    return text.ljust(252, b"\0") + x.to_bytes(4, "little")


def leb(v):
    out = bytearray()
    while v >= 128:
        out.append((v & 127) | 128)
        v >>= 7
    out.append(v)
    return bytes(out)


def spec_stream():
    """The stream used by library/stream: every code point of spec/1.md."""
    return b"".join(leb(ord(ch)) for ch in emp("spec/1.md").decode("utf8"))


def short():
    """(name, image, input) for one call each, full budget."""
    fib = struct.pack("<QQ", 12200160415121876738, 7540113804746346429)
    yield "answer", emp("examples/answer.emp"), b""
    yield "successor", emp("examples/successor.emp"), b"\x07"
    yield "prefix", emp("examples/prefix.emp"), bytes([0x31, 0x31])
    yield "direct/reserve", emp("examples/direct/reserve.emp"), stream_rows("evidence/b4/reserve.stream")[0][0]
    yield "direct/credit", emp("examples/direct/credit.emp"), struct.pack("<QQQ", 10, 4, 18)
    yield "direct/admit", emp("examples/direct/admit.emp"), stream_rows("evidence/b4/admit.stream")[0][0]
    yield "direct/charge", emp("examples/direct/charge.emp"), stream_rows("evidence/b4/charge.stream")[0][0]
    yield "lib/fit", emp("library/lib/fit.emp"), bytes(32)
    yield "construct/adder", emp("examples/construct/adder.emp"), bytes(8)
    yield "construct/accept", emp("examples/construct/accept.emp"), bytes(64)
    yield "cursor", emp("examples/cursor.emp"), bytes([3, 7, 2])
    for n in ("shift", "select", "pool"):
        yield "schedule/" + n, emp(f"examples/schedule/{n}.emp"), bytes([1, 0, 1, 0, 0, 0, 0])
    yield "ordered", emp("examples/ordered.emp"), bytes([1, 1, 2, 3, 4, 5, 6, 1, 2, 3, 0, 0, 0])
    yield "pair4", emp("examples/pair4.emp"), bytes([1, 10, 2, 11, 0, 0, 0, 0, 2, 10])
    yield "gcd64 (84,30)", emp("examples/gcd64.emp"), struct.pack("<QQ", 84, 30)
    yield "gcd64 (adverse)", emp("examples/gcd64.emp"), fib
    yield "sort16 sorted", emp("examples/sort16.emp"), bytes(range(16))
    yield "sort16 reversed", emp("examples/sort16.emp"), bytes(reversed(range(16)))
    yield "source/c32 add.c", emp("examples/source/c32.emp"), source_record(emp("examples/source/add.c"), 5)
    longest = b"unsigned f(unsigned x){return x" + b"+0u" * 72 + b";}\n"
    yield "source/c32 longest", emp("examples/source/c32.emp"), source_record(longest, 5)
    yield "source/rust32 add.rs", emp("examples/source/rust32.emp"), source_record(emp("examples/source/add.rs"), 5)
    longest = b"pub fn f(x:u32)->u32{x" + b"+0u32" * 45 + b"}\n"
    yield "source/rust32 longest", emp("examples/source/rust32.emp"), source_record(longest, 5)
    for key in ("lib/crc32.emp", "lib/frame_enc.emp", "lib/frame_dec.emp"):
        lo, hi = extremes("library/vectors.json", key)
        yield key[:-4] + " min", emp("library/" + key), lo
        yield key[:-4] + " max", emp("library/" + key), hi
    for key in ("tally.emp", "tally_fast.emp"):
        lo, hi = extremes("library/stream/vectors.json", key)
        yield "stream/" + key[:-4] + " min", emp("library/stream/" + key), lo
        yield "stream/" + key[:-4] + " max", emp("library/stream/" + key), hi


def crc_calls(data):
    """Inputs for library/lib/crc32.emp over a long buffer. Yields a function
    of the previous value because each call needs the preceding result."""
    for i in range(0, max(len(data), 1), 250):
        part = data[i:i + 250]
        yield lambda prev, part=part: struct.pack("<IH250s", prev, len(part), part)


def crc_reference(data):
    return zlib.crc32(data)


def tally_calls(data):
    parts = [data[i:i + 160] for i in range(0, len(data), 160)] or [b""]
    for j, part in enumerate(parts):
        final = int(j == len(parts) - 1)
        yield lambda state, part=part, final=final: state + struct.pack("<QQ160s", len(part), final, part)
