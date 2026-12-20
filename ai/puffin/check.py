"""Replay one captured Puffin prediction and exercise the native fold boundary."""
from hashlib import sha256
import json
from pathlib import Path
import random
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest

from compare import HERE, RUNNER, RANK, FINISH, STEPS, compare, verify

CAPTURE = (HERE / "puffin.bin").read_bytes()


def fold(data, steps=STEPS, finish=FINISH):
    with TemporaryDirectory() as folder:
        path = Path(folder) / "pairs.bin"
        path.write_bytes(data)
        run = subprocess.run([RUNNER, RANK, finish, path, "8", str(steps)],
                             capture_output=True, timeout=10)
    return run.returncode, json.loads(run.stdout)


class Puffin(unittest.TestCase):
    def test_capture(self):
        self.assertEqual(sha256(CAPTURE).hexdigest(),
                         "13ce608d574932ca4d4af7fccaa311f618d39bef249af61a9df705212e9260c3")
        result = compare(CAPTURE)
        self.assertTrue(result["disagree"])
        self.assertEqual(result["span"], dict(winner=286, runner_up=636, logit_gap=0.05359220504760742))
        self.assertEqual(result["duration"], dict(winner=408, runner_up=636, logit_gap=0.673159122467041))

    def test_masks_eos_ties_and_signed_zero(self):
        data = bytearray(struct.pack("<ff", -1, -1) * 1280)
        for i in [256, 258]:
            struct.pack_into("<ff", data, 8*i, 99, 99)
        for i in [25, 26, 257, 1279]:
            struct.pack_into("<ff", data, 8*i, -0.0 if i == 25 else 0.0, 1 if i >= 257 else -1)
        result = compare(data)
        self.assertEqual(result["span"], dict(winner=25, runner_up=26, logit_gap=0))
        self.assertEqual(result["duration"], dict(winner=257, runner_up=1279, logit_gap=0))
        self.assertFalse(compare(bytes(10240))["disagree"])

    def test_finite_extremes_and_subnormals(self):
        data = bytearray(struct.pack("<II", 0xff7fffff, 0xff7fffff) * 1280)
        struct.pack_into("<II", data, 0, 0x80000002, 0x7f7ffffe)
        struct.pack_into("<II", data, 8*1279, 0x80000001, 0x7f7fffff)
        result = compare(data)
        self.assertFalse(result["disagree"])
        self.assertEqual(result["span"]["winner"], 1279)
        self.assertEqual(result["span"]["logit_gap"], 2.0**-149)

    def test_numeric_sort(self):
        rng = random.Random(736)
        for sign in [0, 1]:
            for _ in range(8):
                data = b"".join(struct.pack("<I", (sign << 31) | rng.randrange(0x7f800000))
                                for _ in range(2560))
                compare(data)

    def rejected(self, data, phase, status, steps=STEPS):
        code, reply = fold(data, steps)
        self.assertEqual((code, reply["phase"], reply["status"]), (1, phase, status))
        self.assertEqual((reply["value"], reply["output"]), ("", ""))
        return reply

    def test_no_partial_publication(self):
        late = self.rejected(CAPTURE, 4, 32, STEPS-1)
        self.assertEqual((late["accepted"], late["steps"]), (10240, str(STEPS-1)))
        self.rejected(b"", 4, 37)
        self.rejected(CAPTURE[:-8], 4, 37)
        self.rejected(CAPTURE + bytes(8), 3, 37)
        self.rejected(CAPTURE[:-1], 7, 0)
        for c in [0, 1]:
            for i, bits in [(0, 0x7f800000), (256, 0xff800000), (258, 0x7fc00001), (1279, 0x7f800001)]:
                data = bytearray(CAPTURE)
                struct.pack_into("<I", data, 8*i + 4*c, bits)
                self.rejected(data, 3, 37)

    def test_valid_program_can_lie(self):
        # Replace the final return register with unused r7. Same cost and state.
        with TemporaryDirectory() as folder:
            wrong = Path(folder) / "wrong.emp"
            changed = bytearray(FINISH.read_bytes())
            changed[-7] = 7
            wrong.write_bytes(changed)
            code, reply = fold(CAPTURE, finish=wrong)
        self.assertEqual((code, reply["phase"], reply["value"]), (0, 6, "0"))
        with self.assertRaises(ValueError):
            verify(CAPTURE, reply)
        reply["value"] = "1"
        verify(CAPTURE, reply)
        reply["output"] = "00" + reply["output"][2:]
        with self.assertRaises(ValueError):
            verify(CAPTURE, reply)


if __name__ == "__main__":
    unittest.main()
