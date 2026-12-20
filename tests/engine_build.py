"""Exercise fresh and stale engine comparisons in a disposable source tree."""
from contextlib import chdir
from pathlib import Path
from shutil import copytree
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"bench"), str(ROOT/"tools")]
import build
import cycle
import dispatch
import tree
import variants


class EngineBuild(unittest.TestCase):
    def test_current_source(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        copytree(ROOT/"engine", root/"engine")
        out = root/"out"
        out.mkdir()
        for module in (build, cycle, variants):
            self.enterContext(patch.multiple(module, ROOT=root, OUT=out))
        self.enterContext(chdir(root))
        source = root/"engine/compact.s"
        flat = out/"compact.bin"
        original = build.assemble_flat(source, out/"base.o", flat)

        # Append a byte outside the modeled dispatch windows. No test image runs.
        with source.open("a", encoding="ascii") as f:
            f.write("\n.byte 0x90\n")
        changed = build.assemble_flat(source, out/"changed.o", flat)
        self.assertEqual(changed, original + b"\x90")
        self.assertEqual(dispatch.engines()["base"], changed)
        self.assertEqual(variants.compile_all()["base"], changed)
        cycle.check_engine(flat)
        self.assertEqual(tree.read_target("compact")[0], changed)

        # A stale binary can have the expected length. Require byte identity.
        flat.write_bytes(original + b"\x00")
        for check in (dispatch.engines, variants.compile_all, lambda: cycle.check_engine(flat)):
            with self.assertRaisesRegex(RuntimeError, "stale compact.bin"):
                check()
        with self.assertRaisesRegex(ValueError, "text or relocations"):
            tree.read_target("compact")


if __name__ == "__main__":
    unittest.main()
