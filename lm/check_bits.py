"""Check bit decisions using unmodified Emperor images and a forward integer replay.

Usage from lm/: python -O check_bits.py ../out/twin
"""
import argparse
from collections import Counter
from hashlib import shake_256
import json
from math import fsum, log2
from pathlib import Path
import struct
import subprocess
import tempfile

import gen
import host

MASK = 2**32 - 1


def need(test, label):
    if not test:
        raise ValueError(label)


class Capture(host.Engine):
    def __init__(self):
        super().__init__()
        self.steps = []

    def run(self, key, image, data):
        out, steps = super().run(key, image, data)
        if key == 2:
            lo, hi = struct.unpack_from("<II", out, gen.B_C + gen.F4["x1"])
            self.steps.append((lo, hi, out[2]))
        return out, steps


def replay(data, rows, steps, payload):
    # The original bit image reports the new interval and number of emitted
    # bytes, not its probability. Reverse the width change where identifiable.
    lo, hi, pos, tree = 0, MASK, 0, 1
    counts = Counter()
    blind = 0
    coded = bytearray()
    need(len(rows) == len(steps) == 8*len(data), "trace length")
    for i, (row, (low, high, emitted)) in enumerate(zip(rows, steps)):
        _, byte, node, prob, bit, left, right = row.split()
        p, bit = int(prob), int(bit)
        need(1 <= p < 4096 and int(byte) == pos and int(node) == tree, ("state", i))
        need(bit == (data[pos] >> (7-i%8)) & 1, ("bit", i))
        need(0 <= emitted <= 4 and 0 <= low <= high <= MASK, ("bounds", i))
        distance = hi - lo
        q = distance >> 12
        scale = 256**emitted
        width, rem = divmod(high - low + 1, scale)
        need(rem == 0 and width > 0, ("normalization", i))
        cut = width - 1 if bit else distance - width
        if q:
            need(divmod(cut, q) == (p, 0), ("inferred probability", i))
        else:
            need(cut == 0, ("zero quotient", i))
            blind += 1

        # Separately replay each transition from the twin's integer probability.
        mid = lo + q*p
        if bit:
            hi = mid
        else:
            lo = mid + 1
        need(lo <= hi, ("empty", i))
        before = len(coded)
        while lo >> 24 == hi >> 24:
            coded.append(lo >> 24)
            lo, hi = (lo << 8) & MASK, ((hi << 8) | 255) & MASK
        need((lo, hi) == (int(left, 16), int(right, 16)), ("twin", i))
        need((lo, hi, len(coded)-before) == (low, high, emitted), ("engine", i))
        counts[p if bit else 4096-p] += 1
        tree = 2*tree + bit
        if tree >= 256:
            tree, pos = 1, pos+1
    need(coded + lo.to_bytes(4, "big") == payload, "final flush")
    score = fsum(n * (12-log2(p)) for p, n in counts.items())
    return {"bits": len(rows), "determined": len(rows)-blind, "blind": blind,
            "twin_log_loss": score, "payload_bytes": len(payload)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("twin", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        src, dst, prior = [folder / name for name in ("in", "out", "prior")]
        src.write_bytes(b"A seabird rests after the crossing. " * 60)
        subprocess.run([args.twin.resolve(), "t", src, prior, "slots=11", "mt=10"],
                       stdout=subprocess.PIPE, check=True)
        data = b"wings and water " * 128 + shake_256(b"RoBird test bytes").digest(2048)
        src.write_bytes(data)
        for use in (False, True):
            extra = ["prior=" + str(prior)] if use else []
            cmd = [args.twin.resolve(), "c", src, dst, "slots=6", "mt=5",
                   f"trace={8*len(data)}", *extra]
            run = subprocess.run(cmd, capture_output=True, check=True)
            rows = run.stderr.decode().splitlines()
            h = host.Host(6, 5, len(data) + 1)
            h.eng = Capture()
            if use:
                learned, _ = host.checked_prior(prior, 6, 5)
                h.mem[h.lay["sm"]:h.lay["apm"]] = learned
            payload = h.run(0, data, len(data))
            need(payload == dst.read_bytes()[24 if use else 4:], "encoded bytes")
            obs = replay(data, rows, h.eng.steps, payload)
            need(abs(obs["twin_log_loss"] / len(data) - json.loads(run.stdout)["model_bpc"]) <= .000051,
                 "reported score")
            # Make sure an erroneous probability is rejected even when output length agrees.
            invalid = rows.copy()
            first = invalid[0].split()
            first[3] = str(1 if int(first[3]) != 1 else 2)
            invalid[0] = " ".join(first)
            try:
                replay(data, invalid, h.eng.steps, payload)
            except ValueError as err:
                need(err.args[0] == ("inferred probability", 0), err)
            else:
                raise ValueError("probability mutation accepted")
            print(json.dumps(dict(prior=use, **obs)))
            del h


if __name__ == "__main__":
    main()
