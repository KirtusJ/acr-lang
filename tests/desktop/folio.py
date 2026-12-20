"""Black-box Folio CLI tests. Run with Python and PyMuPDF after building Folio.

All input and output paths are private temporary files. No command opens a UI or
submits a print job. Fixtures and output checks are independent of PDFium.
"""
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import pymupdf as pdf


ROOT = Path(__file__).resolve().parents[2]
EXE = ROOT / "out" / "Folio" / "folio.exe"
METADATA = dict(title="Coast of Québec", author="Ada Example",
                creator="Fixture writer", producer="PDF test")


def fixture(path, labels):
    with pdf.open() as doc:
        doc.set_metadata(METADATA)
        for label in labels:
            page = doc.new_page(width=360, height=540)
            page.insert_text((45, 100), f"Sheet-{label}", fontsize=18)
            page.insert_text((45, 140), f"Only {label}", fontsize=14)
            page.set_cropbox(pdf.Rect(10, 20, 330, 500))
        doc.save(path)


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() if p.is_file() else None
            for p in root.rglob("*")}


class Folio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not EXE.is_file():
            raise FileNotFoundError(f"Build Folio first. Expected {EXE}")

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Folio tests ")
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.source = self.dir / "Entrée A.pdf"
        fixture(self.source, "ABCD")
        self.original = self.source.read_bytes()

    def tearDown(self):
        self.assertEqual(self.source.read_bytes(), self.original, "Source changed")

    def cli(self, command, *args, reject=False):
        self.assertNotIn(command, ("print", "print-file"))
        if reject:
            before = snapshot(self.dir)
        result = subprocess.run(
            [str(EXE), command, *map(str, args)], cwd=self.dir,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=45,
        )
        message = f"{command} {args!r}\n{result.stdout!r}\n{result.stderr!r}"
        if reject:
            self.assertEqual(result.returncode, 1, message)
            self.assertFalse(result.stdout, message)
            self.assertTrue(json.loads(result.stderr)["error"], message)
            self.assertEqual(snapshot(self.dir), before, message)
            return
        self.assertEqual(result.returncode, 0, message)
        report = json.loads(result.stdout)
        self.assertEqual(report["action"], command, message)
        self.assertGreater(report["steps"], 0, message)
        if command in {"merge", "append", "select", "delete", "move", "insert",
                       "rotate", "stamp", "number", "image", "split"}:
            warnings = report["warnings"]
            self.assertCountEqual([w["code"] for w in warnings],
                                  ["xmp_metadata", "pdf_navigation"], message)
            by_code = {w["code"]: w["message"] for w in warnings}
            self.assertIn("XMP", by_code["xmp_metadata"])
            self.assertIn("bookmarks", by_code["pdf_navigation"].lower())
            self.assertIn("links", by_code["pdf_navigation"].lower())
        else:
            self.assertNotIn("warnings", report, message)
        return report

    def check_order(self, path, expected):
        with pdf.open(path) as doc:
            self.assertFalse(doc.is_repaired)
            self.assertEqual(len(doc), len(expected))
            for page, label in zip(doc, expected):
                text = page.get_text()
                self.assertEqual(re.findall(r"Sheet-([A-Z])", text),
                                 [] if label == "-" else [label])
                if label == "-":
                    self.assertEqual(text.strip(), "")

    def test_create_and_paginate(self):
        lines = [f"row-{i:03} west channel" for i in range(145)]
        lines += ["Café — Привет γειά", "shelf " * 180]
        manuscript = self.dir / "notes.txt"
        manuscript.write_text("\n".join(lines), encoding="utf-8-sig")
        out = self.dir / "survey.pdf"
        self.cli("create", manuscript, "Field survey", out)
        with pdf.open(out) as doc:
            self.assertGreater(len(doc), 1)
            text = "\n".join(p.get_text() for p in doc)
            self.assertIn("Field survey", text)
            self.assertIn(lines[-2], text)
            self.assertEqual(text.count("shelf"), 180)
            self.assertEqual(re.findall(r"row-\d{3} west channel", text), lines[:-2])
            for page in doc:
                self.assertEqual((page.rect.width, page.rect.height), (612, 792))
                for word in page.get_text("words"):
                    self.assertTrue(page.rect.contains(pdf.Rect(word[:4])), word)
        extracted = self.dir / "round trip.txt"
        self.cli("text", out, "all", extracted)
        round_trip = extracted.read_text("utf-8")
        self.assertIn(lines[-2], round_trip)
        self.assertEqual(re.findall(r"row-\d{3} west channel", round_trip), lines[:-2])

    def test_blank_insert_and_arrange(self):
        out = self.dir / "empty.pdf"
        self.cli("blank", 3, 420, 630, out)
        self.check_order(out, "---")
        with pdf.open(out) as doc:
            self.assertTrue(all(p.rect == pdf.Rect(0, 0, 420, 630) for p in doc))
        cases = [
            ("insert", (2, 180, 250), "A-BCD"),
            ("insert", (0, 180, 250), "ABCD-"),
            ("select", ("4-2,1,2",), "DCBAB"),
            ("select", ("current",), "A"),
            ("delete", ("2,4",), "AC"),
            ("move", (1, 4), "BCDA"),
            ("move", (3, 1), "CABD"),
        ]
        for i, (command, args, expected) in enumerate(cases):
            with self.subTest(command=command, args=args):
                path = self.dir / f"{command}{i}.pdf"
                self.cli(command, self.source, *args, path)
                self.check_order(path, expected)

    def test_merge_append_split(self):
        extra = self.dir / "extra pages.pdf"
        fixture(extra, "XY")
        out = self.dir / "combined.pdf"
        self.cli("merge", out, extra, self.source, extra)
        self.check_order(out, "XYABCDXY")
        appended = self.dir / "appended.pdf"
        self.cli("append", self.source, extra, extra, appended)
        self.check_order(appended, "ABCDXYXY")
        folder = self.dir / "pages"
        folder.mkdir()
        self.cli("split", self.source, folder)
        parts = sorted(folder.iterdir())
        self.assertEqual([p.name for p in parts], [f"page-{i:04}.pdf" for i in range(1, 5)])
        for path, letter in zip(parts, "ABCD"):
            self.check_order(path, letter)

    def test_rotate_stamp_and_number(self):
        rotated = self.dir / "rotated.pdf"
        self.cli("rotate", self.source, "2,4", 90, rotated)
        with pdf.open(rotated) as doc:
            self.assertEqual([p.rotation for p in doc], [0, 90, 0, 90])
        stamped = self.dir / "stamped.pdf"
        self.cli("stamp", rotated, "2", "Reviewed", 40, 50, 16, stamped)
        with pdf.open(stamped) as doc:
            self.assertEqual([p.get_text().count("Reviewed") for p in doc], [0, 1, 0, 0])
            page = doc[1]
            bounds = page.search_for("Reviewed")[0] * page.rotation_matrix
            self.assertAlmostEqual(bounds.x0, 40, delta=2)
            self.assertLess(bounds.y0, page.rect.height - 50)
            self.assertGreater(bounds.y1, page.rect.height - 50)
        numbered = self.dir / "numbered.pdf"
        self.cli("number", stamped, "2-4", 301, numbered)
        self.check_order(numbered, "ABCD")
        with pdf.open(numbered) as doc:
            self.assertEqual([re.findall(r"30[1-3]", p.get_text()) for p in doc],
                             [[], ["301"], ["302"], ["303"]])

    def test_images_and_rendering(self):
        pixels = pdf.Pixmap(pdf.csRGB, pdf.IRect(0, 0, 80, 40), False)
        pixels.set_rect(pdf.IRect(0, 0, 80, 20), (255, 0, 0))
        pixels.set_rect(pdf.IRect(0, 20, 80, 40), (0, 0, 255))
        for ext in ("png", "jpg"):
            with self.subTest(format=ext):
                image = self.dir / f"stripe.{ext}"
                pixels.save(image)
                embedded = self.dir / f"{ext}.pdf"
                self.cli("image", self.source, "2", image, 40, 60, 100, embedded)
                with pdf.open(embedded) as doc:
                    self.assertEqual([len(p.get_image_info()) for p in doc], [0, 1, 0, 0])
                    page = doc[1]
                    area = pdf.Rect(page.get_image_info()[0]["bbox"])
                    self.assertEqual(area, pdf.Rect(40, 370, 140, 420))
                    self.check_stripes(page.get_pixmap())
                png = self.dir / f"render-{ext}.png"
                self.cli("png", embedded, 2, 320, png)
                self.assertTrue(png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
                self.check_stripes(pdf.Pixmap(png))

    def check_stripes(self, pixels):
        self.assertEqual((pixels.width, pixels.height), (320, 480))
        self.assertGreater(pixels.pixel(65, 382)[0], 225)
        self.assertLess(pixels.pixel(65, 382)[2], 30)
        self.assertLess(pixels.pixel(65, 408)[0], 30)
        self.assertGreater(pixels.pixel(65, 408)[2], 225)

    def test_info_find_and_extract(self):
        report = self.cli("info", self.source)
        for key, expected in dict(METADATA, pages=4, page=1, width_pt=320,
                                  height_pt=480, degrees=0).items():
            self.assertEqual(report[key], expected, key)
        for query, expected in [("oNly C", 3), ("Only A", 1), ("not present", 0)]:
            self.assertEqual(self.cli("find", self.source, query)["match"], expected)
        out = self.dir / "text.txt"
        self.cli("text", self.source, "4,2,2", out)
        self.assertEqual(re.findall(r"Sheet-([A-Z])", out.read_text("utf-8")), ["D", "B", "B"])

    def test_demo(self):
        out = self.dir / "demo.pdf"
        self.cli("demo", out)
        with pdf.open(out) as doc:
            self.assertEqual(len(doc), 3)
            for page, title in zip(doc, ("Coastal Atlas", "South Channel", "Harbor Lights")):
                self.assertIn(title, page.get_text())

    def test_refuse_overwrite_and_partial_split(self):
        dest = self.dir / "existing.pdf"
        dest.write_bytes(b"Keep this file unchanged")
        for path in (self.source, dest):
            self.cli("rotate", self.source, "all", 180, path, reject=True)
        folder = self.dir / "conflict"
        folder.mkdir()
        (folder / "page-0003.pdf").write_bytes(b"Already here")
        self.cli("split", self.source, folder, reject=True)

    def test_invalid_jobs_leave_no_files(self):
        bad = self.dir / "broken.pdf"
        bad.write_bytes(b"not a document")
        invalid = self.dir / "invalid.txt"
        invalid.write_bytes(b"\xff\xfe\x00")
        image = self.dir / "broken.png"
        image.write_bytes(b"not an image")
        out = self.dir / "failed.pdf"
        cases = [
            ("merge", out, self.source, bad),
            ("create", invalid, "Title", out),
            ("image", self.source, "1", image, 5, 5, 80, out),
            ("rotate", self.source, "all", 91, out),
            ("move", self.source, 3, 5, out),
            ("blank", 0, 612, 792, out),
            ("blank", 1, 612, 792, self.dir / "wrong.txt"),
            ("select", self.source, "0,2", out),
            ("select", self.source, "1--2", out),
            ("delete", self.source, "all", out),
            ("stamp", self.source, "all", "Outside", 316, 45, 18, out),
            ("png", self.source, 8, 320, self.dir / "missing.png"),
        ]
        for job in cases:
            with self.subTest(job=job):
                self.cli(*job, reject=True)

    def test_folder_catalog(self):
        bad = self.dir / "BROKEN.PDF"
        bad.write_bytes(b"unreadable")
        other = self.dir / "Not-a-document.txt"
        other.write_bytes(b"unrelated")
        nested = self.dir / "more"
        nested.mkdir()
        (nested / "hidden.pdf").write_bytes(self.original)
        record = self.cli("catalog", self.dir)
        self.assertEqual(record["documents"], 2)
        self.assertEqual(record["bytes"], len(self.original) + len(bad.read_bytes()))
        self.assertEqual([r[0] for r in record["rows"]], [bad.name, self.source.name])
        self.assertEqual(self.cli("catalog", nested)["documents"], 1)
        self.cli("catalog", other, reject=True)

    def test_protected_documents_are_rejected(self):
        for access in ("password", "restricted"):
            with self.subTest(access=access):
                path = self.dir / f"{access}.pdf"
                with pdf.open(self.source) as doc:
                    doc.save(path, encryption=pdf.PDF_ENCRYPT_AES_256, owner_pw="fixture-owner",
                             user_pw="reader" if access == "password" else "",
                             permissions=pdf.PDF_PERM_PRINT)
                self.cli("select", path, "all", self.dir / "copy.pdf", reject=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
