"""Black-box checks of the two Emperor readers for Press output.

Run python -B -O tests/desktop/reader.py after building empstream. Pillow
decodes the bitmap in the HTML proof. No browser or source text is supplied
to either reader.
"""
import base64
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
EXE = ROOT / "out/empstream.exe"
BUNDLES = ROOT / "apps/folio/press"
READERS = ("extract", "proof")


def edit(data, old, new):
    """One same-width change so no other byte moves."""
    if data.count(old) != 1 or old == new or len(old) != len(new):
        raise AssertionError((old, new))
    return data.replace(old, new)


def add_key(data, marker, key):
    """Insert a dictionary entry and relocate every affected xref offset."""
    pos = data.index(marker)
    start = int(data.split(b"startxref\n")[-1].splitlines()[0])
    rows = data[start:].splitlines(keepends=True)
    count = int(rows[1].split()[1])
    for i in range(1, count):
        row = rows[2 + i]
        offset = int(row[:10])
        if offset > pos:
            rows[2 + i] = f"{offset+len(key):010}".encode() + row[10:]
    rows[-2] = f"{start+len(key)}\n".encode()
    return data[:pos] + key + data[pos:start] + b"".join(rows)


def altered(data):
    """Faults in a one-page Press document with a 5 by 5 RGB figure."""
    yield "truncated", data[:-7]
    yield "appended", data + b"\n%%EOF\n"
    yield "filter", add_key(data, b"/BitsPerComponent", b"/Filter /FlateDecode ")
    yield "duplicate key", add_key(data, b"/Parent", b"/Parent 2 0 R ")
    yield "extra reference", add_key(data, b"/Contents", b"/Thumb 7 0 R ")
    yield "content filter", add_key(data, b"/Length 10 0 R", b"/Filter /ASCIIHexDecode ")
    start = int(data.split(b"startxref\n")[-1].splitlines()[0])
    yield "startxref", edit(data, f"\n{start}\n%%EOF".encode(), f"\n{start+1}\n%%EOF".encode())
    # Change the nonsequential page tree entry, leaving the actual object intact.
    row = start + len(b"xref\n0 11\n") + 2 * 20
    offset = int(data[row:row+10])
    yield "xref offset", data[:row] + f"{offset+1:010}".encode() + data[row+10:]
    length = re.search(rb"10 0 obj\n(\d+)\nendobj", data)[1]
    yield "indirect length", edit(data, b"obj\n" + length, b"obj\n" + str(int(length)-1).encode())
    for old, new in [
        (b"%PDF-1.4", b"%PDF-1.7"),
        (b"1 0 obj\n", b"1 1 obj\n"),
        (b"/Catalog", b"/CatAlog"),
        (b"/Pages 2 0 R", b"/Pages 3 0 R"),
        (b"/Helvetica-Bold", b"/Helvetica-Xold"),
        (b"/Encoding /WinAnsiEncoding >>\nendobj\n7", b"/Encoding /WinAnsiEncodinX >>\nendobj\n7"),
        (b"/Type /XObject", b"/Type /XObjecX"),
        (b"/Width 5", b"/Width 6"),
        (b"/Length 75", b"/Length 74"),
        (b"/DeviceRGB", b"/DeviceCMY"),
        (b"/BitsPerComponent 8", b"/BitsPerComponent 4"),
        (b"8 0 obj", b"7 0 obj"),
        (b"/Parent 2 0 R", b"/Parent 1 0 R"),
        (b"/Contents 9 0 R", b"/Contents 7 0 R"),
        (b"/F1 3 0 R", b"/F1 5 0 R"),
        (b"/Fig 7 0 R", b"/Fig 8 0 R"),
        (b"/Length 10 0 R", b"/Length 11 0 R"),
        (b"58 697 Td", b"58 698 Td"),
        (b"58 697 Td", b"58 068 Td"),
        (b"/F1 12 Tf", b"/F8 12 Tf"),
        (b"Harbor", b"Ha\0bor"),
        (b"Harbor", b"Ha\nbor"),
        (b"Harbor", b"Ha\x7fbor"),
        (b"Harbor", b"Ha\xffbor"),
        (b"\\(west", b"\\nwest"),
        (b"\\(west", b"((west"),
        (b"cm /Fig Do", b"cm /Fog Do"),
        (b"q 255 0 0 255", b"q 256 0 0 255"),
        (b"/Count 1", b"/Count 2"),
        (b"/Kids [\n8", b"/Kids [\n7"),
        (b"0 11\n0000000000", b"0 12\n0000000000"),
        (b"65535 f", b"65535 n"),
        (b"/Root 1 0 R", b"/Root 2 0 R"),
        (b"/Size 11", b"/Size 10"),
    ]:
        yield (old, new), edit(data, old, new)


class Readers(unittest.TestCase):
    def invoke(self, program, data, asset=None, *, reject=False, existing=False):
        with tempfile.TemporaryDirectory(prefix="Folio reader ") as folder:
            work = Path(folder)
            source = work / ("notes.txt" if program == "press" else "source.pdf")
            figure = work / "figure.ppm"
            out = work / {"press": "file.pdf", "extract": "text.txt", "proof": "proof.html"}[program]
            source.write_bytes(data)
            if asset is not None:
                figure.write_bytes(asset)
            if existing:
                out.write_bytes(b"Private original")
            before = {p: p.read_bytes() for p in work.iterdir()}
            result = subprocess.run([EXE, BUNDLES / f"{program}.emps", source,
                                     figure if asset is not None else "-", out],
                                    cwd=work, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            code = 1 if reject else 2 if existing else 0
            self.assertEqual(result.returncode, code, (program, result.stdout, result.stderr))
            self.assertFalse(result.stdout if code else result.stderr)
            receipt = json.loads(result.stderr if code else result.stdout)
            self.assertEqual(set(work.iterdir()), set(before) if code else set(before) | {out})
            for path, original in before.items():
                self.assertEqual(path.read_bytes(), original)
            if code:
                self.assertNotEqual(receipt["status"], 0)
                self.assertTrue(receipt["error"])
                self.assertEqual(receipt["bytes"], 0)
                return
            self.assertEqual(receipt["status"], 0)
            self.assertEqual(receipt["bytes"], out.stat().st_size)
            return out.read_bytes()

    def proof(self, data):
        html = self.invoke("proof", data)
        self.assertTrue(html.startswith(b"<!doctype html>"))
        self.assertTrue(html.endswith(b"</body></html>\n"))
        return ET.fromstring(html[html.index(b"<body>"):html.index(b"</html>")])

    def test_strings_styles_and_pages(self):
        rows = ["Field notes", "Signals", r'Harbor (west) C:\map <text> &amp; </text> "ok"',
                "x = (23 + 5) / 2", "left     right", "A < B & B > C",
                "&" * 40, "\\" * 57, "i" * 114]
        prefixes = ["# ", "## ", "", "> ", "| ", ": ", "", "", ""]
        source = "\r\n".join(p + row for p, row in zip(prefixes, rows)) + "\r\n~\r\nLast"
        data = self.invoke("press", source.encode("ascii"))
        self.assertEqual(self.invoke("extract", data), ("\n".join(rows) + "\n\nLast\n\n").encode())
        proof = self.proof(data)
        pages = proof.findall("svg[@class='sheet']")
        self.assertEqual(len(pages), 2)
        for number, (page, lines) in enumerate(zip(pages, [rows, ["Last"]]), 1):
            self.assertEqual(page.get("viewBox"), "0 0 612 792")
            self.assertEqual([t.text for t in page.findall("text")],
                             ["FOLIO    /    DOCUMENT", str(number), *lines])
        self.assertEqual([t.get("font-size") for t in pages[0].findall("text")[2:8]],
                         ["26", "15", "12", "11", "10", "10"])

    def test_bitmap_rows_channels_and_padding(self):
        # Cross the 24-pixel transfer boundary with 0, 1 or 2 residual pixels.
        for w, h in [(8, 3), (5, 5), (13, 2), (37, 37)]:
            with self.subTest(width=w, height=h):
                pixels = bytes((i * 73 + 31) % 256 for i in range(3 * w * h))
                asset = f"P6\n{w} {h}\n255\n".encode() + pixels
                data = self.invoke("press", b"!\n~\n!", asset)
                self.assertEqual(self.invoke("extract", data), b"[Figure]\n\n[Figure]\n\n")
                proof = self.proof(data)
                images = proof.findall(".//symbol[@id='picture']/image")
                self.assertEqual(len(images), 1)
                self.assertEqual([u.get("href") for u in proof.findall(".//use")], ["#picture"] * 2)
                kind, encoded = images[0].get("href").split(",")
                self.assertEqual(kind, "data:image/bmp;base64")
                bmp = base64.b64decode(encoded, validate=True)
                self.assertEqual(base64.b64encode(bmp).decode(), encoded)
                self.assertEqual(encoded.count("="), (-4 * w * h) % 3)
                with Image.open(BytesIO(bmp)) as image:
                    self.assertEqual((image.format, image.size), ("BMP", (w, h)))
                    self.assertEqual(image.convert("RGB").tobytes(), pixels)

    def test_position_comes_from_pdf(self):
        original = self.invoke("press", b"Harbor\n!", b"P6\n1 1\n255\nabc")
        moved = edit(original, b"58 697 Td", b"58 691 Td")
        moved = edit(moved, b"178 426 cm", b"178 410 cm")
        for data, baseline, top in [(original, "95", "111"), (moved, "101", "127")]:
            self.assertEqual(self.invoke("extract", data), b"Harbor\n[Figure]\n\n")
            sheet = self.proof(data).find("svg[@class='sheet']")
            label = sheet.findall("text")[-1]
            self.assertEqual((label.text, label.get("y")), ("Harbor", baseline))
            self.assertEqual(sheet.find("use").get("y"), top)

    def test_refuse_malformed_or_unsupported(self):
        data = self.invoke("press", b"Harbor (west) C:\\map\n!", b"P6\n5 5\n255\n" + bytes(range(75)))
        for reader in READERS:
            self.invoke(reader, data)
        for name, changed in altered(data):
            for reader in READERS:
                with self.subTest(reader=reader, fault=name):
                    self.invoke(reader, changed, reject=True)

    def test_existing_output_and_late_failure(self):
        data = self.invoke("press", b"One\n~\nTwo")
        # The fault is only encountered after both pages have produced output.
        broken = edit(data, b"/Count 2", b"/Count 3")
        for reader in READERS:
            self.invoke(reader, data, existing=True)
            self.invoke(reader, broken, reject=True)
            self.invoke(reader, broken, reject=True, existing=True)
            self.invoke(reader, data, b"unexpected asset", reject=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
