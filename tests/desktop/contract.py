"""Exercise the immutable Windows CLI with a different, directly encoded application.

The test supplies no documents or folder permissions to the replacement application.
It changes only a temporary copy of the application bundle.
"""
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from struct import pack
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

DIST = Path(__file__).resolve().parents[2] / "out" / "Folio"


def c(op, x=0, y=0, z=0, k=0):
    return pack("<4BI", op, x, y, z, k)


def load(reg, n):
    return c(1, reg, k=n)


def stage(reg, offset):
    return load(14, offset) + c(0x45, reg, 14)


def image(body, next_slot):
    cells = body + load(0, next_slot) + c(0)
    return pack("<4sBBHHHHH", bytes.fromhex("a743521a"), 1, 1, 0, len(cells)//8, 256, 256, 0) + cells


def convert(factor):
    # Exactly one 64-bit checked product. F11 is millimeters, F12 receives micrometers.
    return image(load(1, 11*8) + c(5, 1, 1) + load(2, factor) + c(0x12, 1, 1, 2)
                 + load(3, 12*256+1) + stage(3, 0) + stage(1, 8), 2)


def emit_result():
    # Emit F12 as an unsigned report field. The key is literal zero.
    return image(load(1, 12*8) + c(5, 1, 1) + load(3, 17) + stage(3, 0) + stage(1, 16), 0)


class Protocol(unittest.TestCase):
    def setUp(self):
        d = Path(self.enterContext(TemporaryDirectory()))
        self.exe = d / "folio.exe"
        for file in ("folio.exe", "emperor.dll", "pdfium.dll"):
            copyfile(DIST/file, d/file)
        self.digest = sha256(self.exe.read_bytes()).digest()
        self.app = d / "app"
        (self.app/"images").mkdir(parents=True)

    def bind(self, calc, emit=None):
        programs = {"scale.emp": calc, "read.emp": emit or emit_result()}
        for name, buf in programs.items():
            (self.app/"images"/name).write_bytes(buf)
        config = dict(abi=1, name="Units", strings=["answer"], images=list(programs),
                      pins={k: sha256(v).hexdigest() for k, v in programs.items()},
                      actions=[dict(id="scale", cli=True, entry=1, fields=[
                          dict(id="distance", label="Distance", type="number", min=0, max=5000, index=11)])])
        data = json.dumps(config).encode()
        (self.app/"application.json").write_bytes(data)
        (self.app/"application.sha256").write_bytes(sha256(data).hexdigest().encode())

    def invoke(self, reject=None):
        r = run([self.exe, "scale", "37"], capture_output=True, timeout=15)
        self.assertEqual(sha256(self.exe.read_bytes()).digest(), self.digest)
        if reject:
            self.assertEqual(r.returncode, 1)
            self.assertFalse(r.stdout)
            self.assertIn(reject, json.loads(r.stderr)["error"])
        else:
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)

    def test_change_only_image_and_pins(self):
        for scale in (1000, 10, 0):
            self.bind(convert(scale))
            r = self.invoke()
            self.assertEqual((r["answer"], r["turns"]), (37*scale, 2))
        # A value read during this turn is old, even after a staged write.
        announce = load(1, 12*8) + c(5, 1, 1) + load(3, 17) + stage(3, 64) + stage(1, 80)
        self.bind(image(load(2, 99)+load(3, 12*256+1)+stage(3, 0)+stage(2, 8)+announce, 0))
        self.assertEqual(self.invoke()["answer"], 0)

    def test_no_fallback(self):
        self.bind(convert(1000))
        (self.app/"images"/"scale.emp").write_bytes(convert(10))
        self.invoke("identity")
        self.bind(convert(1000))
        (self.app/"application.json").write_bytes(b"{}")
        self.invoke("catalog identity")
        self.bind(convert(1000))
        (self.app/"images"/"scale.emp").unlink()
        self.invoke("scale.emp")

    def test_conflicts_and_bad_destinations(self):
        self.bind(image(load(3, 12*256+1) + stage(3, 0) + stage(3, 64), 2))
        self.invoke("Conflicting")
        self.bind(image(b"", 3))
        self.invoke("continuation")
        self.bind(image(load(3, 255) + stage(3, 0), 2))
        self.invoke("Unavailable")
        self.bind(image(load(3, 9) + stage(3, 0) + load(1, 37) + stage(1, 8), 2))
        self.invoke("Permit")
        self.bind(image(b"", 1))
        self.invoke("event limit")


if __name__ == "__main__":
    unittest.main(verbosity=2)
