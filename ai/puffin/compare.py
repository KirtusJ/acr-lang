"""Compare one next-token prediction from two local Puffin checkpoints."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

import images

HERE = Path(__file__).resolve().parent
RUNNER = HERE.parents[1] / "out/empfold.exe"
RANK = HERE / "rank.emp"
FINISH = HERE / "disagree.emp"
STEPS = 63154
PROMPT = "The penguin and the puffin"
WEIGHTS = {
    "span": "57f75f7da7bc093bdeecc914ad24b7e35e0de6c805defd40d59dd7a01ffcaf82",
    "duration": "9f1eb42f5b6364042cad79129b71ba2720cd6bad954fc417dd3dd0589b279d55",
}
MERGES = "85036be6d50250f4cfdb4c8466875d724dd893cde3e4da2a6e856c961161d9c7"


def score(checkout, prompt):
    """Load trusted local Puffin code. Keep every logit, including masked IDs."""
    if len(prompt) > 4096:
        raise ValueError("prompt exceeds 4096 bytes")
    root = checkout.resolve(strict=True)
    if not (root / "transformer/inference.py").is_file():
        raise ValueError("missing Puffin reader")
    sys.path.insert(0, str(root))
    try:
        from transformer import inference
    finally:
        sys.path.pop(0)
    import numpy as np

    if Path(inference.__file__).resolve() != root / "transformer/inference.py":
        raise ValueError("wrong Puffin module")
    rows = []
    for name, expected in WEIGHTS.items():
        model = inference.verified(root / "transformer/checkpoints" / name)
        if (model.weights_sha256, model.merges_sha256) != (expected, MERGES):
            raise ValueError(f"unexpected {name} checkpoint")
        if not rows:
            codec = model.codec
            prefix = [256] + codec.encode(prompt)
            if len(prefix) > 256:
                raise ValueError("prompt exceeds 255 tokens")
        row = model.forward(prefix, last=True)[0]
        if row.shape != (1280,) or row.dtype != np.float32:
            raise ValueError("unexpected model output")
        rows.append(row)
    return np.column_stack(rows).astype("<f4", copy=False).tobytes(), prefix, codec


def verify(data, reply):
    """Check full state against a stable numerical sort independent of Emperor."""
    pairs = list(struct.iter_unpack("<ff", data))
    if len(pairs) != 1280 or not all(math.isfinite(x) for p in pairs for x in p):
        raise ValueError("expected 1280 finite pairs")
    eligible = [i for i in range(1280) if i not in (256, 258)]
    top = [sorted(eligible, key=lambda i: -pairs[i][c])[:2] for c in range(2)]
    state = bytearray()
    for c, ids in enumerate(top):
        for token in ids:
            value = pairs[token][c]
            magnitude, = struct.unpack("<I", struct.pack("<f", abs(value)))
            order = (1 << 31) + (-magnitude if value < 0 else magnitude)
            state += struct.pack("<II", 1279 - token, order)
    state += struct.pack("<II", 0, 1280)
    expected = dict(phase=6, status=0, offset=0, calls=53, limit=53, accepted=10240,
                    steps=str(STEPS), left="0", value=str(int(top[0][0] != top[1][0])),
                    output=state.hex())
    if reply != expected:
        raise ValueError("Emperor response differs from the checked ranking or accounting")
    # Publish IDs from the verified engine state. Recover scores from the input.
    keys = struct.unpack("<10I", bytes.fromhex(reply["output"]))
    result = dict(disagree=bool(int(reply["value"])), steps=int(reply["steps"]),
                  records_sha256=sha256(data).hexdigest())
    for c, name in enumerate(WEIGHTS):
        first, second = (1279 - keys[4*c+j] for j in (0, 2))
        result[name] = dict(winner=first, runner_up=second,
                            logit_gap=pairs[first][c] - pairs[second][c])
    return result


def compare(data):
    if len(data) != 10240:
        raise ValueError("expected a single 10240-byte prediction")
    if RANK.read_bytes() != images.update() or FINISH.read_bytes() != images.finish():
        raise ValueError("unexpected Emperor program")
    with TemporaryDirectory() as folder:
        rows = Path(folder) / "scores.bin"
        rows.write_bytes(data)
        run = subprocess.run([RUNNER, RANK, FINISH, rows, "8", str(STEPS)],
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=True)
    return verify(data, json.loads(run.stdout))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="trusted local Puffin checkout")
    parser.add_argument("prompt", nargs="?", default=PROMPT)
    parser.add_argument("--save", type=Path, help="also write the logit pairs to a new file")
    args = parser.parse_args()
    try:
        data, prefix, codec = score(args.checkout, args.prompt.encode())
        result = compare(data)
        result.update(prefix=prefix, weights_sha256=WEIGHTS, merges_sha256=MERGES)
        for name in WEIGHTS:
            row = result[name]
            row["winner_hex"] = codec.raw[row["winner"]].hex()
            row["runner_up_hex"] = codec.raw[row["runner_up"]].hex()
        if args.save:
            with args.save.open("xb") as out:
                out.write(data)
        print(json.dumps(result, allow_nan=False))
    except (OSError, ValueError, ImportError, subprocess.SubprocessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
