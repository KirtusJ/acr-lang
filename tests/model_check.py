"""Run from the repository with python -O tests/model_check.py."""
import hashlib
import struct
import sys
from pathlib import Path
from cases import cases
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import model


def check():
    summary = hashlib.sha256()
    for count, (label, img, inp, gas, want) in enumerate(cases(), 1):
        body = model.decode(img)
        if isinstance(body, model.Body) and body.encode() != img:
            raise ValueError("round trip", count)
        obs = model.run(img, inp, gas)
        if obs.encode() != want:
            raise ValueError(count, label, obs, struct.unpack_from("<IIIIQ", want))
        summary.update(struct.pack("<III", len(img), len(inp), gas) + img + inp + want)
    for wrong in (None, True, False, -1, 1.0, 2**32, "1"):
        try:
            model.run(b"", b"", wrong)
        except ValueError:
            continue
        raise ValueError("accepted non-u32 budget", wrong)
    print("model", count, summary.hexdigest(), "plus seven invalid transport types/ranges")


if __name__ == "__main__":
    check()
