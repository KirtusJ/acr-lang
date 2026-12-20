"""Exercise the native panel without displaying windows or opening documents."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
PRESS = ROOT / "apps/folio/press"


class PressPanel(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=OUT)
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.app = self.work / "Folio Press \u03b1"
        self.app.mkdir()
        for name in ("Folio-Press.exe", "empstream.exe"):
            shutil.copyfile(OUT / name, self.app / name)
        for name in ("press.emps", "proof.emps", "extract.emps"):
            shutil.copyfile(PRESS / name, self.app / name)
        self.panel = self.app / "Folio-Press.exe"
        self.note = self.work / "Field notes & plans.txt"
        self.note.write_bytes(b"# Field notes\nAcross the river.\n")
        self.pdf = self.work / "First \u03b2.PDF"

    def call(self, *args, rc=0):
        p = subprocess.run(
            [self.panel, *args], cwd=self.work, capture_output=True, timeout=30
        )
        self.assertEqual(p.returncode, rc, (args, p.stdout, p.stderr))
        return p

    def job(self, action, source, *rest):
        p = self.call("--run", action, source, *rest)
        self.assertFalse(p.stderr)
        row = json.loads(p.stdout)
        self.assertEqual(row["status"], 0)
        self.assertEqual(row["bytes"], rest[-1].stat().st_size)
        self.assertGreater(row["turns"], 0)
        bundle = dict(create="press", figure="press", preview="proof", extract="extract")[action]
        asset = rest[0] if action == "figure" else "-"
        direct = self.work / ("direct-" + action + ".bin")
        q = subprocess.run(
            [self.app / "empstream.exe", self.app / (bundle + ".emps"), source, asset, direct],
            cwd=self.work, capture_output=True, timeout=30, check=True,
        )
        self.assertEqual(p.stdout, q.stdout)
        self.assertEqual(rest[-1].read_bytes(), direct.read_bytes())
        return direct.read_bytes()

    def test_native_configuration(self):
        # Prepare all four sets of IFileDialog objects. Skip Show and dispatch.
        before = set(self.work.iterdir())
        self.call("--check")
        self.assertEqual(before, set(self.work.iterdir()))

    def test_operations(self):
        (self.work / "press.emps").write_bytes(b"decoy")
        pdf = self.job("create", self.note, self.pdf)
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertIn(b"Across the river.", pdf)
        html = self.job("preview", self.pdf, self.work / "Preview.html")
        self.assertTrue(html.lower().startswith(b"<!doctype html>"))
        self.assertIn(b"Across the river.", html)
        text = self.job("extract", self.pdf, self.work / "Read back.txt")
        self.assertIn(b"Across the river.", text)
        self.note.write_bytes(b"# Field notes\n!\nCaption\n")
        figure = self.work / "Small image.ppm"
        pixels = bytes(range(12))
        figure.write_bytes(b"P6\n2 2\n255\n" + pixels)
        result = self.job("figure", self.note, figure, self.work / "Figure.pdf")
        self.assertIn(pixels, result)

    def test_refusal(self):
        self.pdf.write_bytes(b"keep")
        self.call("--run", "create", self.note, self.pdf, rc=2)
        self.assertEqual(self.pdf.read_bytes(), b"keep")
        fresh = self.work / "unused.pdf"
        attempts = [
            ("figure", self.note, fresh),
            ("create", self.note, fresh, fresh),
            ("unknown", self.note, fresh),
            ("create", self.note.name, fresh),
            ("create", self.note, fresh.name),
            ("create", self.note, self.work / "wrong.html"),
            ("create", self.pdf, fresh),
            ("create", self.note, str(fresh) + ":other.pdf"),
            ("create", self.note, str(self.work) + '\\bad"name.pdf'),
            ("create", self.note, self.work / ("x" * 241 + ".pdf")),
        ]
        for args in attempts:
            with self.subTest(args=args):
                self.call("--run", *args, rc=2)
                self.assertFalse(fresh.exists())
        self.note.write_bytes(b"")
        p = self.call("--run", "create", self.note, fresh, rc=1)
        self.assertTrue(json.loads(p.stderr)["status"])
        self.assertFalse(fresh.exists())
        self.assertFalse(list(self.work.glob("*.tmp")))

    def test_no_search_fallback(self):
        # A working runner and bundle in the current directory must not
        # repair a missing application-local dependency.
        for name in ("empstream.exe", "press.emps"):
            local = self.app / name
            other = self.work / name
            local.rename(other)
            self.call("--run", "create", self.note, self.pdf, rc=3)
            self.assertFalse(self.pdf.exists())
            other.rename(local)


if __name__ == "__main__":
    unittest.main()
