"""Compare Folio's decoded desktop requests with a separate review baseline."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import desktop_audit as audit
import blocks

REFERENCE = HERE / "flow.json"


def literal(image, reg, old, new, occurrence=0):
    """Edit one immediate operand of an actual load-constant instruction."""
    matches = [i for i in range(16, len(image), 8)
               if struct.unpack_from("<4BI", image, i) == (1, reg, 0, 0, old)]
    offset = matches[occurrence] + 4
    return image[:offset] + struct.pack("<I", new) + image[offset+4:]


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads((audit.DEFAULT / "application.json").read_bytes())
        cls.images = {n: (audit.DEFAULT / "images" / n).read_bytes() for n in cls.catalog["images"]}
        cls.rows = audit.load(audit.DEFAULT)
        cls.expected = json.loads(REFERENCE.read_bytes(), object_pairs_hook=audit.unique)

    def test_listing(self):
        self.assertEqual(audit.differences(audit.pins(self.rows), self.expected), [])
        self.assertEqual([n for n, row in self.rows.items() if row["review"]], [])
        row = self.rows["open.emp"]
        self.assertEqual((row["actions"], row["reads"]), ({"open": {"source": 9}}, [9]))
        self.assertEqual(row["requests"][0], dict(index=0, tag=265, service="pdf.read",
                                                  dst=1, args=["F9", 0, 0, 0, 0, 0, 0]))
        self.assertEqual(row["next"]["name"], "reset.emp")

    def test_catalog_and_cell_coverage(self):
        self.assertEqual(set(self.images), {p.name for p in (audit.DEFAULT / "images").glob("*.emp")})
        for name, image in self.images.items():
            with self.subTest(name=name):
                tree = blocks.decode(image)
                self.assertIsInstance(tree, blocks.Tree)
                self.assertEqual(tuple(audit.cells(image)), tree.cells)

    def test_old_counter_and_nested_choice(self):
        inc = self.rows["next-set.emp"]
        self.assertEqual((inc["old"], inc["review"]), ([3], []))
        self.assertEqual(inc["requests"][0]["args"][0], "(F3 + 1)")
        choice = self.rows["line-write.emp"]["next"]
        self.assertEqual(choice["if"], "((F18 + 1) < F19)")
        self.assertEqual(choice["then"]["if"], "(F21 < 84)")
        self.assertEqual(choice["then"]["then"]["name"], "line-more.emp")
        self.assertEqual(choice["then"]["else"]["name"], "line-get.emp")
        self.assertEqual(choice["else"]["name"], "created.emp")

    def mutate(self, name, changed):
        """Replace both the image and its catalog pin in an in-memory copy."""
        catalog = dict(self.catalog, pins=dict(self.catalog["pins"]))
        catalog["pins"][name] = sha256(changed).hexdigest()
        return audit.inspect(catalog, {**self.images, name: changed}.__getitem__)

    def test_valid_but_wrong(self):
        changes = [
            ("prev.emp", 2, 24, 16),             # F3 -> F2
            ("undo-push.emp", 1, 4, 3),          # different shared history slot
            ("prev.emp", 1, self.rows["prev-set.emp"]["pc"], self.rows["next.emp"]["pc"]),
        ]
        for name, reg, old, new in changes:
            with self.subTest(name=name, old=old, new=new):
                rows = self.mutate(name, literal(self.images[name], reg, old, new))
                self.assertEqual(audit.differences(audit.pins(rows), self.expected), [name])

    def test_entry_and_input_binding(self):
        first, *other = self.catalog["actions"]
        for changed in (dict(first, entry=self.rows["save.emp"]["pc"]),
                        dict(first, fields=[dict(first["fields"][0], index=11)])):
            catalog = dict(self.catalog, actions=[changed, *other])
            rows = audit.inspect(catalog, self.images.__getitem__)
            names = audit.differences(audit.pins(rows), self.expected)
            self.assertIn("open.emp", names)

    def test_stale_argument_after_repinning(self):
        # Read the still-old F1 for filename after staging a PDF read to F1.
        changed = literal(self.images["open.emp"], 1, 72, 8, occurrence=1)
        with TemporaryDirectory() as folder:
            bundle = Path(folder)
            (bundle / "images").mkdir()
            images = {**self.images, "open.emp": changed}
            for name, data in images.items():
                (bundle / "images" / name).write_bytes(data)
            catalog = dict(self.catalog, pins={n: sha256(b).hexdigest() for n, b in images.items()})
            raw = json.dumps(catalog).encode()
            (bundle / "application.json").write_bytes(raw)
            (bundle / "application.sha256").write_text(sha256(raw).hexdigest(), encoding="ascii")
            rows = audit.load(bundle)
            self.assertEqual(rows["open.emp"]["old"], [1])
            self.assertEqual(rows["open.emp"]["review"], [1])
            self.assertEqual(audit.differences(audit.pins(rows), self.expected), ["open.emp"])
            run = subprocess.run([sys.executable, "-B", audit.__file__, bundle, "--check", REFERENCE],
                                 capture_output=True, timeout=20)
            self.assertEqual(run.returncode, 1)
            self.assertIn(b"Changed dataflow: open.emp", run.stderr)

    def test_rejections(self):
        cases = [
            ("reset.emp", 1, 769, 4097, "conflicting destinations"),
            ("open.emp", 14, 64, 0, "conflicting stores"),
            ("undo-push-shift.emp", 1, 5, 6, "conflicting slot writes"),
            ("prev.emp", 1, self.rows["prev-set.emp"]["pc"], len(self.rows)+1, "unknown continuation"),
            ("prev.emp", 2, 24, 25, "aligned word"),
            ("open.emp", 1, 265, 511, "unknown service"),
        ]
        for name, reg, old, new, error in cases:
            with self.subTest(name=name, error=error):
                with self.assertRaisesRegex(ValueError, error):
                    self.mutate(name, literal(self.images[name], reg, old, new))

    def test_bytes_and_listing_are_different_checks(self):
        # The final literal in this image puts zero in r1. Unused r0 is also zero.
        name = "next-set.emp"
        image = self.images[name]
        changed = image[:-7] + bytes(7)
        self.assertNotEqual(image, changed)
        with self.assertRaisesRegex(ValueError, "image digest"):
            audit.inspect(self.catalog, {**self.images, name: changed}.__getitem__)
        self.assertEqual(audit.pins(self.mutate(name, changed)), self.expected)

    def test_unsupported_images(self):
        image = self.images["open.emp"]
        for offset, value in [(5, 0), (14, 1), (16, 0x33), (17, 16), (18, 1)]:
            with self.subTest(offset=offset):
                changed = bytearray(image)
                changed[offset] = value
                with self.assertRaises(ValueError):
                    self.mutate("open.emp", bytes(changed))


if __name__ == "__main__":
    unittest.main(verbosity=2)
