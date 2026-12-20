"""Black-box tests for the Emperor PDF writer. Build empstream first.

Run python -B -O tests/desktop/press.py with PyMuPDF installed. All jobs use
the published bytecode and private temporary files, without Folio or PDFium.
"""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import pymupdf as pdf
import pdf_structure


ROOT = Path(__file__).resolve().parents[2]
EXE = ROOT / "out/empstream.exe"
PROGRAM = ROOT / "apps/folio/press/press.emps"


def ppm(width, height):
    size = 3 * width * height
    data = (bytes(range(256)) * ((size + 255) // 256))[:size]
    return f"P6\n{width} {height}\n255\n".encode() + data


def chart():
    """An asymmetric three-bar chart with binary and PDF-like sample bytes."""
    data = bytearray()
    for y in range(37):
        for x in range(37):
            color = (246, 247, 249)
            for left, top, ink in [(3, 7, (21, 114, 111)), (14, 15, (241, 156, 45)),
                                   (25, 23, (201, 68, 75))]:
                if left <= x < left + 9 and top <= y < 34:
                    color = ink
            data.extend(color)
    marker = b"\0\xff\nendstream\nendobj\nxref\nstartxref\n%%EOF\n"
    data[:len(marker)] = marker
    return b"P6\n37 37\n255\n" + data


def wrapped(words, font, size, measure):
    """Use MuPDF's font metrics as an independent greedy line-break oracle."""
    result = []
    line = ""
    for word in words:
        proposed = line + " " + word if line else word
        escaped = len(proposed) + sum(proposed.count(c) for c in "\\()")
        if escaped > 114 or pdf.get_text_length(proposed, font, size) > measure + 0.001:
            result.append(line)
            line = word
        else:
            line = proposed
    return result + [line]


def spans(page):
    return [s for block in page.get_text("dict", flags=0)["blocks"]
            for line in block["lines"] for s in line["spans"] if 60 < s["origin"][1] < 730]


class Press(unittest.TestCase):
    def job(self, source, raster=None, *, reject=False, existing=False):
        folder = tempfile.TemporaryDirectory(prefix="Folio press ")
        self.addCleanup(folder.cleanup)
        work = Path(folder.name)
        source = source.encode("ascii") if isinstance(source, str) else source
        text = work / "source file.txt"
        image = work / "figure.ppm"
        target = work / "résultat final.pdf"
        text.write_bytes(source)
        if raster is not None:
            image.write_bytes(raster)
        if existing:
            target.write_bytes(b"Keep original")
        before = set(work.iterdir())
        result = subprocess.run([EXE, PROGRAM, text, image if raster is not None else "-", target],
                                stdin=subprocess.DEVNULL, capture_output=True, cwd=work,
                                timeout=90)
        self.assertEqual(result.returncode, 2 if existing else int(reject),
                         (source[:80], result.stdout, result.stderr))
        self.assertEqual(text.read_bytes(), source)
        if raster is not None:
            self.assertEqual(image.read_bytes(), raster)
        if reject or existing:
            self.assertFalse(result.stdout)
            error = json.loads(result.stderr)
            self.assertTrue(error["error"])
            self.assertNotEqual(error["status"], 0)
            self.assertEqual(error["bytes"], 0)
            self.assertEqual(before, set(work.iterdir()))
            if existing:
                self.assertEqual(target.read_bytes(), b"Keep original")
            return
        self.assertEqual(before | {target}, set(work.iterdir()))
        self.assertFalse(result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["status"], 0)
        self.assertEqual(receipt["bytes"], target.stat().st_size)
        self.assertGreater(receipt["steps"], 0)
        summary = pdf_structure.verify(target)
        with pdf.open(target) as doc:
            self.assertEqual(len(doc), summary["pages"])
            self.assertFalse(doc.is_repaired)
        return target

    def body(self, page):
        self.assertEqual(page.rect, pdf.Rect(0, 0, 612, 792))
        lines = page.get_text().splitlines()
        self.assertEqual(lines[:2], ["FOLIO    /    DOCUMENT", str(page.number + 1)])
        return lines[2:]

    def test_styles_table_and_literals(self):
        chars = "".join(map(chr, range(32, 127)))
        rows = ["Station    Depth    Tide", "Pier A        24    High", "Pier B         8    Low "]
        literal = r"Use (a + (b)) \path\\, /Ghost 8 Tf, /Fake Do, % and endstream."
        expected = ["Harbor log", "Survey", literal, "x = (a + b) / 2", *rows,
                    "Table 1. Water level", chars[:48], chars[48:]]
        source = ["# Harbor log", "", "## Survey", literal, "> x = (a + b) / 2",
                  *("| " + row for row in rows), ": Table 1. Water level",
                  "| " + chars[:48], "| " + chars[48:]]
        out = self.job("\n".join(source))
        self.assertEqual(out.read_bytes(), self.job("\r\n".join(source) + "\r\n").read_bytes())
        with pdf.open(out) as doc:
            self.assertEqual(self.body(doc[0]), expected)
            runs = spans(doc[0])
            self.assertEqual([(s["font"], s["size"]) for s in runs],
                             [("Helvetica-Bold", 26), ("Helvetica-Bold", 15), ("Times-Roman", 12),
                              ("Courier", 11), *[("Courier", 10)] * 3, ("Helvetica", 10),
                              ("Courier", 10), ("Courier", 10)])
            with pdf.open(self.job("# Harbor log\n## Survey")) as compact:
                self.assertEqual(runs[1]["origin"][1] - spans(compact[0])[1]["origin"][1], 8)
            # The third field starts at zero-based column 20 in all three rows.
            words = doc[0].get_text("words")
            self.assertEqual([w[0] for w in words if w[4] in ("Tide", "High", "Low")], [178] * 3)

    def test_title_clearance(self):
        # A body line's normal advance is too small for the next title's ink.
        source = "My hanging gypsy graph\n# REVIEW TITLE\n: Caption gy\n# RESULTS\n!\n# NOTES"
        with pdf.open(self.job(source, chart())) as doc:
            self.assertEqual(len(doc), 1)
            marks = doc[0].get_bboxlog()[-6:]
            self.assertEqual([op for op, _ in marks], ["fill-text"] * 4 + ["fill-image", "fill-text"])
            for earlier, later in zip(marks, marks[1:]):
                self.assertLess(earlier[1][3], later[1][1])
        with pdf.open(self.job("Start\n" + "\n" * 100 + "# New title")) as doc:
            self.assertEqual(len(doc), 2)
            self.assertEqual(self.body(doc[1]), ["New title"])
            self.assertEqual(spans(doc[1])[0]["origin"][1], 95)

    def test_proportional_wrap_and_order(self):
        words = [f"{word}{i:03}" for i in range(170)
                 for word in ("iii", "WWW", r"(Y)\X", "swell")]
        for marker, font, point, width in [("", "tiro", 12, 490), ("# ", "hebo", 26, 494),
                                           ("## ", "hebo", 15, 492), (": ", "helv", 10, 490)]:
            with self.subTest(marker=marker):
                expected = wrapped(words, font, point, width)
                with pdf.open(self.job(marker + " ".join(words))) as doc:
                    self.assertGreater(len(doc), 1)
                    actual = [line for page in doc for line in self.body(page)]
                    self.assertEqual(actual, expected)
                    self.assertEqual(" ".join(actual), " ".join(words))
                    for page in doc:
                        for run in spans(page):
                            self.assertEqual(run["size"], point)
                            self.assertTrue(pdf.Rect(54, 60, 558, 730).contains(run["bbox"]))

    def test_window_edges_and_escaped_byte_limit(self):
        # Place CR at absolute byte 127, 128 or 129. A marker at the start
        # of a wrapped continuation remains literal text.
        for n in (12, 13, 14):
            lines = ["x" * n, "i" * 114, "(" * 57, "!" * 3, "~ text", "#x", "##x"]
            with pdf.open(self.job("\r\n".join(lines) + "\r\n" + "i" * 114 + " !")) as doc:
                self.assertEqual(self.body(doc[0]), lines + ["i" * 114, "!"])
        for marker, char, limit in [("", "i", 114), ("", "\\", 57), ("| ", "x", 81),
                                    ("> ", "x", 69), ("| ", "(", 57), ("# ", "W", 20)]:
            with self.subTest(marker=marker, char=char):
                with pdf.open(self.job(marker + char * limit)) as doc:
                    self.assertEqual(self.body(doc[0]), [char * limit])
                self.job(marker + char * (limit + 1), reject=True)

    def test_wrap_at_final_separator(self):
        # The separator overflows on the last printable line. Leaving LF
        # unconsumed used to emit an empty continuation on a second page.
        source = "abc\n" * 39 + "i" * 114 + " "
        for eol in ("", "\n", "\r\n"):
            with pdf.open(self.job(source + eol)) as doc:
                self.assertEqual(len(doc), 1)
                self.assertEqual(self.body(doc[0]), ["abc"] * 39 + ["i" * 114])
        with pdf.open(self.job(source + "\r\n## Heading\n~\nAfter")) as doc:
            self.assertEqual(len(doc), 3)
            self.assertEqual(self.body(doc[1]), ["Heading"])
            self.assertEqual(spans(doc[1])[0]["size"], 15)
            self.assertEqual(self.body(doc[2]), ["After"])

    def test_graphic_bytes_placement_and_color(self):
        raster = chart()
        out = self.job("# Stations\r\n!\r\n: Chart 1\r\n!\r\n!\r\n: Repeat", raster)
        self.assertEqual(pdf_structure.verify(out)["images"], 1)
        self.assertTrue({"indirect length", "direct length", "RGB size", "Tf", "Do",
                         "Parent", "Kids", "offset", "ID"} <= set(pdf_structure.mutations(out)))
        with pdf.open(out) as doc:
            self.assertEqual([self.body(p) for p in doc], [["Stations", "Chart 1"], ["Repeat"]])
            self.assertEqual([len(p.get_image_info()) for p in doc], [2, 1])
            refs = {image[0] for page in doc for image in page.get_images()}
            self.assertEqual(len(refs), 1)
            self.assertEqual(doc.xref_stream_raw(refs.pop()), raster.split(b"\n", 3)[3])
            for page in doc:
                pixels = page.get_pixmap()
                boxes = [pdf.Rect(info["bbox"]) for info in page.get_image_info()]
                for i, box in enumerate(boxes):
                    self.assertEqual((box.width, box.height, box.x0), (255, 255, 178))
                    self.assertTrue(page.rect.contains(box))
                    self.assertFalse(any(box.intersects(other) for other in boxes[:i]))
                    self.assertFalse(any(box.intersects(s["bbox"]) for s in spans(page)))
                    for x, y, rgb in [(7, 12, (21, 114, 111)), (18, 20, (241, 156, 45)),
                                      (29, 27, (201, 68, 75)), (29, 12, (246, 247, 249))]:
                        point = int(box.x0 + box.width * x / 37), int(box.y0 + box.height * y / 37)
                        self.assertEqual(pixels.pixel(*point), rgb)

    def test_raster_lengths_and_dimensions(self):
        for w, h in [(1, 1), (1, 42), (1, 43), (8, 16), (10000, 40), (40, 10000)]:
            with self.subTest(width=w, height=h):
                raster = ppm(w, h)
                with pdf.open(self.job("!", raster)) as doc:
                    ref = doc[0].get_images()[0][0]
                    self.assertEqual(doc.xref_stream_raw(ref), raster.split(b"\n", 3)[3])
        self.job("!", b"P6\n00001 00001\n255\n\x00\x0a\xff")

    def test_invalid_raster(self):
        valid = ppm(1, 1)
        self.job("! without a marker", valid, reject=True)
        for raster in [None, b"", valid[:-1], valid + b"\0", ppm(10001, 40), ppm(40, 10001),
                       ppm(1, 10000), ppm(10000, 1)]:
            self.job("!", raster, reject=True)
        for bad in [b"P3\n1 1\n255\n", b"P6\r\n1 1\n255\n", b"P6\n1 1\n254\n",
                    b"P6\n1  1\n255\n", b"P6\n0 1\n255\n", b"P6\n000001 1\n255\n"]:
            self.job("!", bad + b"abc", reject=True)

    def test_bad_text_and_publication(self):
        for bad in [b"", b"~\nfirst", b"last\n~", b"A\n~\n~\nB", b"x\r", b"x\ry", b"\t",
                    b"text\0", b"\x7f", b"caf\xc3\xa9", b"\xef\xbb\xbfabc", b"line\n" * 150 + b"\xff"]:
            with self.subTest(prefix=bad[:12]):
                self.job(bad, reject=True)
        self.job("Valid", existing=True)
        self.assertEqual(self.job("Plain").read_bytes(), self.job("Plain", b"").read_bytes())

    def test_page_limit(self):
        rows = [f"Page {i}" for i in range(1, 1025)]
        source = "\n~\n".join(rows)
        with pdf.open(self.job(source)) as doc:
            self.assertEqual(len(doc), 1024)
            self.assertEqual([self.body(p) for p in doc], [[row] for row in rows])
        self.job(source + "\n~\nOverflow", reject=True)

    def test_mebibyte(self):
        rows = [f"L{i:05} " + "i" * 56 for i in range(16384)]
        source = "\n".join(rows) + "\n"
        self.assertEqual(len(source), 1 << 20)
        with pdf.open(self.job(source)) as doc:
            self.assertEqual(len(doc), 410)
            actual = [row for page in doc for row in self.body(page)]
            self.assertEqual(sum(map(len, actual)), (1 << 20) - len(rows))
            self.assertEqual(actual, rows)
        self.job(source + "x", reject=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
