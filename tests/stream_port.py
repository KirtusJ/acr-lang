"""Black-box tests of cmd/stream.cmd's executable using tiny profile-1 images.

Run python tests/stream_port.py --full to include the billion-cell boundary.
"""

import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "out/empstream.exe"
FULL = "--full" in sys.argv
LIMIT = 64 << 20
NONE = 0xFFFFFFFF
MASK = (1 << 64) - 1


def c(op, x=0, y=0, z=0, k=0):
    return struct.pack("<4BI", op, x, y, z, k)


def image(code):
    count, remainder = divmod(len(code), 8)
    if remainder or not 1 <= count <= 1024:
        raise ValueError("bad fixture")
    return struct.pack("<IBBHHHHH", 0x1A5243A7, 1, 1, 0, count, 256, 256, 0) + code


def value(n):
    """Load an unsigned constant or the specified test expression into r2."""
    if isinstance(n, bytes):
        return n
    high = c(3, 2, 2, k=n >> 32) if n >> 32 else b""
    return c(1, 2, k=n & NONE) + high


def field(index):
    return c(1, 1, k=index * 8) + c(5, 2, 1)


def put(index, n):
    return value(n) + c(1, 1, k=index * 8) + c(0x45, 2, 1)


def turn(successor=0, *, src=0, at=0, count=0, slot=0, emit=(), state=()):
    words = (*state, *([0] * (12 - len(state))), src, at, count, slot, *emit)
    body = b"".join(put(i, n) for i, n in enumerate(words) if n)
    return image(body + value(successor) + c(0, 2))


def steps(program):
    return (len(program) - 16) // 8  # only for straight-line programs


def repeated(turns, cost):
    # Count turns in O0. Each call appends one byte and returns 1 until
    # the requested turn count. An empty REPEAT sets the exact cell cost.
    body = field(0) + c(1, 3, k=1) + c(0x10, 2, 2, 3) + c(0x45, 2)
    body += c(1, 4, k=turns) + c(0x21, 0, 2, 4) + c(0x22, 5, 3)
    body += put(14, 1)
    loops = cost - len(body) // 8 - 3  # CONST, REPEAT and RETURN
    return image(body + c(1, 6, k=loops) + c(0x33, y=6, k=loops) + c(0x32, 1) + c(0, 5))


class StreamPort(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=EXE.parent)
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)
        self.bundle = self.work / "turns.bin"
        self.data = self.work / "binary data"
        self.data.write_bytes(b"")
        self.asset = self.work / "asset.bin"
        self.target = self.work / "new \u03b1.bin"

    def run_port(self, code, rc=0, *, asset="-", data=None, target=None):
        self.bundle.write_bytes(code)
        args = [self.bundle, data or self.data, asset, target or self.target]
        p = subprocess.run([EXE, *args], cwd=self.work, capture_output=True, timeout=90)
        self.assertEqual(p.returncode, rc, (p.stdout, p.stderr))
        self.assertFalse(p.stdout if rc else p.stderr)
        row = json.loads(p.stderr if rc else p.stdout)
        self.assertEqual(row["status"] == 0, rc == 0)
        self.assertFalse(list(self.work.glob("*.tmp")))
        if rc:
            self.assertTrue(row["error"])
            self.assertEqual(row["bytes"], 0)
            if target is None:
                self.assertFalse(self.target.exists())
        else:
            self.assertEqual(row["bytes"], self.target.stat().st_size)
            self.assertEqual(row["offset"], NONE)
        return row

    def test_all_sources_and_state(self):
        self.data.write_bytes(bytes(range(180)))
        self.asset.write_bytes(b"ignore\x00\xffA")
        initial = tuple(MASK - i for i in range(12))
        frame = tuple(map(field, range(16)))
        window = tuple(map(field, range(16, 32)))
        # Image order differs from execution order. Include zero padding
        # in the emitted bytes, so stale bytes would change the result.
        programs = [
            turn(3, src=2, at=6, count=128, emit=window, state=initial),
            turn(4, src=4, at=65527, slot=1, count=32, emit=window),
            turn(2, src=3, at=127, slot=8192, count=128,
                 emit=(*window[:2], *frame[:12], field(14), field(15))),
            turn(5, src=4, count=16, emit=window),
            turn(6, count=16, emit=window),
            turn(7, src=1, at=180, count=128, emit=frame),
            turn(count=16, emit=window),
        ]
        expected = bytes(range(128))
        expected += b"\0\xffA" + bytes(13) + struct.pack("<14Q", *initial, 128, 3)
        expected += expected[127:159]                    # output after append
        expected += b"\0" + struct.pack("<Q", 128) + bytes(7)  # last scratch slot
        expected += struct.pack("<QQ", 256, 0)         # first slot and untouched slot
        expected += struct.pack("<16Q", *([0] * 12), 180, 9, len(expected), 0)
        expected += bytes(16)
        row = self.run_port(b"".join(programs), asset=self.asset)
        self.assertEqual(self.target.read_bytes(), expected)
        self.assertEqual((row["turns"], row["image"], row["steps"]),
                         (7, 7, sum(map(steps, programs))))

    def test_read_after_append_and_window_padding(self):
        window = tuple(map(field, range(16, 32)))
        self.data.write_bytes(bytes(range(129)))
        first = turn(2, src=1, at=128, count=128, emit=window)
        last = turn(3, src=3, at=127, count=1, emit=window)
        read = turn(4, src=0, count=128, emit=window)
        clear = turn(count=128, emit=window)
        result = self.run_port(first + last + read + clear)
        self.assertEqual(self.target.read_bytes(), bytes(range(129)) + b"\x7f\x80" + bytes(254))
        self.assertEqual(result["turns"], 4)

    def test_reused_mailbox(self):
        # Re-enter image 1 with only a single byte available. A fresh
        # second image would mask a failure to clear window padding.
        self.data.write_bytes(bytes(range(129)))
        body = put(12, 1) + put(13, 128) + put(14, 128)
        body += b"".join(put(i, field(i)) for i in range(16, 32))
        body += field(14) + c(0x20, 0, 2, 0) + c(1, 3, k=1) + c(0x22, 4, 3) + c(0, 4)
        row = self.run_port(image(body))
        self.assertEqual(row["turns"], 2)
        self.assertEqual(self.target.read_bytes(), bytes(range(129)) + bytes(127))

    def test_zero_shadow(self):
        # Change just the mask in one cell. Both jobs report exactly the same
        # counts, but only the unmasked program should publish the input.
        payload = b"\0Z\xff\x80"
        self.data.write_bytes(payload)

        def program(mask):
            word = field(16) + c(1, 3, k=mask) + c(0x15, 2, 2, 3)
            return turn(2, src=3, count=4, emit=(word,)) + turn(count=4, emit=(field(16),))

        actual = self.run_port(program(0xFFFFFFFF))
        self.assertEqual(self.target.read_bytes(), payload * 2)
        self.target = self.work / "shadow.bin"
        self.assertEqual(self.run_port(program(0)), actual)
        self.assertEqual(self.target.read_bytes(), bytes(8))

    def test_no_asset_empty_and_eof(self):
        previous = turn(2, src=2)
        final = turn(src=4, at=65536, count=128, emit=map(field, range(16)))
        self.run_port(previous + final)
        self.assertEqual(self.target.read_bytes(), bytes(128))

    def test_last_image(self):
        def padded(program):
            return image(c(1) * (1024 - steps(program)) + program[16:])

        finish = padded(turn(count=1, emit=(42,)))
        largest = image(c(1) * 1023 + c(0))
        case = padded(turn(512)) + largest * 510 + finish
        self.assertEqual(self.run_port(case + b"\0", 2)["error"], "bundle_file")
        row = self.run_port(case)
        self.assertEqual((row["turns"], row["image"], row["steps"]), (2, 512, 2048))
        self.assertEqual(self.target.read_bytes(), b"*")

    def test_preflight_all_images(self):
        first = turn(count=1, emit=(42,))
        for tail in [first[:15], first[:-1], first[:8] + b"\0\0" + first[10:],
                     first[:8] + b"\x01\x04" + first[10:]]:
            row = self.run_port(first + tail, 1)
            self.assertEqual((row["image"], row["turns"], row["steps"]), (2, 0, 0))
        for index, bad in [(0, 0), (5, 0), (10, 1), (13, 0), (16, 255), (-1, 42)]:
            corrupt = bytearray(first)
            corrupt[index] = bad
            row = self.run_port(first + corrupt, 1)
            self.assertEqual((row["image"], row["turns"], row["steps"]), (2, 0, 0))
            self.assertEqual(row["offset"], {13: 12, -1: len(first) - 4}.get(index, index))
        self.assertEqual(self.run_port(b"", 1)["error"], "incomplete_header")
        self.assertEqual(self.run_port(first * 513, 1)["image"], 513)

    def test_abort_and_bounds(self):
        first = turn(2, count=1, emit=(42,))
        trap = image(put(14, 1) + c(0x23) + c(0))
        row = self.run_port(first + trap, 1)
        self.assertEqual((row["status"], row["offset"], row["image"], row["turns"], row["steps"]),
                         (37, 40, 2, 2, steps(first) + 4))
        self.assertEqual(self.run_port(turn(), 1)["error"], "empty_output")
        bad = [
            ("next_image", dict(successor=65535)),
            ("next_image", dict(successor=(1 << 32) + 1)),
            ("source", dict(src=5)),
            ("source", dict(src=(1 << 32) + 2)),
            ("source_offset", dict(src=0, at=1)),
            ("source_offset", dict(src=1, at=1)),
            ("source_offset", dict(src=2, at=1)),
            ("source_offset", dict(src=3, at=3, count=1)),
            ("source_offset", dict(src=4, at=65537)),
            ("source_offset", dict(src=4, at=MASK)),
            ("append_count", dict(count=129)),
            ("append_count", dict(count=(1 << 32) + 1)),
            ("scratch_slot", dict(slot=8193)),
            ("scratch_slot", dict(slot=(1 << 32) + 1)),
        ]
        for reason, fields in bad:
            with self.subTest(fields=fields):
                row = self.run_port(first + turn(**fields), 1)
                self.assertEqual((row["error"], row["turns"], row["image"]), (reason, 2, 2))

    def test_disk_boundary(self):
        valid = turn(count=1, emit=(42,))
        for bad in ["NUL", "NUL.bin", "x.bin:stream", "missing"]:
            self.assertEqual(self.run_port(valid, 2, data=bad)["error"], "input_file")
        for bad in ["NUL", "NUL.bin", "x.bin:stream"]:
            self.assertEqual(self.run_port(valid, 2, target=bad)["error"], "output_path")
        self.assertEqual(self.run_port(valid, 2, asset=self.asset)["error"], "asset_file")
        self.assertEqual(self.run_port(valid, 2, target=self.data)["error"], "output_file")
        self.assertEqual(self.data.read_bytes(), b"")
        self.target.write_bytes(b"preserve")
        self.assertEqual(self.run_port(valid, 2, target=self.target)["error"], "output_file")
        self.assertEqual(self.target.read_bytes(), b"preserve")
        self.target.unlink()
        with self.data.open("wb") as f:
            f.truncate(LIMIT + 1)
        self.assertEqual(self.run_port(valid, 2)["error"], "input_file")
        self.assertEqual(self.run_port(valid, 2, data=self.bundle, asset=self.data)["error"], "asset_file")

    def test_relative_paths(self):
        self.data.write_bytes(b"abc")
        self.target = self.work / "aux data.bin"
        row = self.run_port(turn(count=3, emit=(field(16),)), data=self.data.name, target=self.target.name)
        self.assertEqual((row["bytes"], self.target.read_bytes()), (3, b"abc"))

    def test_shared_credit(self):
        row = self.run_port(repeated(10, 1000))
        self.assertEqual((row["turns"], row["steps"], row["bytes"]), (10, 10000, 10))

    @unittest.skipUnless(FULL, "use --full for resource limits")
    def test_turn_limit(self):
        row = self.run_port(turn(1), 1)
        self.assertEqual((row["error"], row["turns"], row["steps"]),
                         ("turn_limit", 2_000_000, 4_000_000))
        row = self.run_port(repeated(2_000_000, 16))
        self.assertEqual((row["turns"], row["steps"]), (2_000_000, 32_000_000))

    @unittest.skipUnless(FULL, "use --full for resource limits")
    def test_output_limit(self):
        row = self.run_port(turn(1, count=128), 1)
        self.assertEqual((row["error"], row["turns"]), ("output_limit", LIMIT // 128 + 1))
        with self.data.open("wb") as f:
            f.truncate(LIMIT)
        # Fill 128-byte blocks until output size equals input size.
        body = field(14) + c(1, 3, k=128) + c(0x10, 4, 2, 3) + field(12)
        body += c(0x21, 0, 4, 2) + c(1, 3, k=1) + c(0x22, 5, 3) + put(14, 128) + c(0, 5)
        row = self.run_port(image(body))
        self.assertEqual((row["turns"], row["bytes"]), (LIMIT // 128, LIMIT))

    @unittest.skipUnless(FULL, "use --full for resource limits")
    def test_step_limit(self):
        row = self.run_port(repeated(1000, 1_000_000))
        self.assertEqual((row["steps"], row["bytes"]), (1_000_000_000, 1000))
        self.target.unlink()
        row = self.run_port(repeated(1000, 1_000_001), 1)
        self.assertEqual((row["status"], row["turns"], row["steps"]), (32, 1000, 1_000_000_000))


if __name__ == "__main__":
    unittest.main(argv=[arg for arg in sys.argv if arg != "--full"])
