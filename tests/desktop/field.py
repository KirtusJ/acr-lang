"""Recalculate the illustrated note and compare its image with an independent RGB implementation."""
import subprocess
import tempfile
import unittest
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "apps/folio/press"
EXE = ROOT / "out/empstream.exe"
PALETTE = [bytes.fromhex(s) for s in "091733 164469 167984 43afa4 b9d897 f6dd85 f29d60 d74d40 8b2243".split()]


def response(x, y, d):
    return sum(amplitude * r**2 // (r**2 + (x - i)**2 + (y - j)**2)
               for i, j, r, amplitude in [(368, 182, 116, 23040), (701, 271, 88, 15400 + 800*d)])


def color(v, stripe=False):
    k, f = divmod(v, 3200)
    strength = 0 if stripe else max(0, 90 - min(f, 3200 - f))
    def component(a, b):
        c = a + (b - a)*f // 3200
        return c + (255 - c)*strength // 180
    return bytes(map(component, PALETTE[k], PALETTE[k+1]))


class Field(unittest.TestCase):
    def test_note(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            def run(program, source, asset, target):
                subprocess.run([EXE, APP / (program + ".emps"), source, asset, target],
                               check=True, capture_output=True, timeout=120)
            for digit, maximum, ties in [(0, 23985, 2), (2, 24084, 1), (9, 24955, 2)]:
                src = tmp / f"{digit}.txt"
                src.write_bytes(str(digit).encode())
                if digit == 2:
                    src = APP / "field.txt"
                    self.assertEqual(src.read_bytes().strip(), b"2")
                ppm = tmp / f"{digit}.ppm"
                run("field", src, "-", ppm)
                values = [response(x, y, digit) for y in range(464) for x in range(1080)]
                self.assertEqual((max(values), values.count(maximum)), (maximum, ties))
                palette = [color(i) for i in range(25600)]
                raster = bytearray()
                for v in values:
                    raster.extend(palette[v])
                for y in range(40):
                    for x in range(1080):
                        raster.extend(b"\xff"*3 if y < 8 or (x % 135 < 3 and y < 23)
                                      else color(x*25600//1080, True))
                self.assertTrue(ppm.read_bytes() == b"P6\n1080 504\n255\n" + raster,
                                f"Raster mismatch for d={digit}")
                if digit == 2:
                    self.assertEqual((len(values), min(values), sum(values)), (501120, 1148, 3374084659))
                    self.assertEqual(divmod(values.index(maximum), 1080), (182, 370))
                    self.assertEqual(sum(v >= 16000 for v in values), 29306)
                    note = tmp / "note.pdf"
                    run("press", APP / "example.txt", ppm, note)
                    with pymupdf.open(note) as doc:
                        self.assertEqual(len(doc), 2)
                        xref, = [im[0] for im in doc[0].get_images()]
                        self.assertTrue(doc.xref_stream(xref) == raster)
                        self.assertIn("24,084", doc[1].get_text())
                        self.assertIn("3,374,084,659", doc[1].get_text())


if __name__ == "__main__":
    unittest.main()
