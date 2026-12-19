"""Check RoBird outputs, final word fingerprints, transfer and error handling.

Build the engine with python3 -O tools/build.py. Pass --bin DIR to use existing
Rust host and twin binaries from DIR, otherwise rustc builds them in temporary storage.
"""
import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import gen

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "out" / ("emperor.dll" if os.name == "nt" else "emperor.so")


def text(seed, n):
    rnd = random.Random(seed)
    words = ["the", "of", "and", "Emperor", "[[link]]", "model", "bit", "context", "a", "is", "in", "1987", "&amp;",
             "language", "table", "==Title==", "mix", "é", "to", "it"]
    out = []
    while sum(map(len, out)) + len(out) < n:
        out.append(rnd.choice(words) if rnd.random() < 0.9 else "".join(rnd.choice("abcdefgh\n") for _ in range(5)))
    return " ".join(out).encode()[:n]


def run(*cmd, env=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env, cwd=HERE)
    if r.returncode:
        raise RuntimeError(" ".join(map(str, cmd)) + "\n" + r.stdout + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", type=Path)
    ap.add_argument("--full", action="store_true", help="also sweep all 36 sampler combinations")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        suffix = ".exe" if os.name == "nt" else ""
        b = args.bin.resolve() if args.bin else t
        twin, host = b / ("twin" + suffix), b / ("host" + suffix)
        if not args.bin:
            for exe in (twin, host):
                subprocess.run(["rustc", "-O", "-o", str(exe), str(HERE / (exe.stem + ".rs"))], check=True)
        env = {**os.environ, "EMPEROR_SO": str(ENGINE)}
        rnd = random.Random(5)
        cases = [("empty", b""), ("one byte", b"E"), ("text", text(1, 5000)), ("repeats", text(2, 300) * 12),
                 ("bytes", bytes(rnd.randrange(256) for _ in range(1500))), ("zeros", bytes(2000))]
        count = 0
        for slots, mt in ((6, 5), (11, 10)):
            images = t / ("img%d_%d" % (slots, mt))
            lay, imgs, man = gen.build(slots, mt, 0)
            images.mkdir()
            for name, data in imgs.items():
                (images / name).write_bytes(data)
            (images / "manifest.txt").write_text(gen.manifest_text(man, lay))
            (images / "profile.txt").write_text(f"RBP1 {slots} {mt} {lay['sm']} {lay['apm']}\n")
            size = ["slots=%d" % slots, "mt=%d" % mt]
            for name, data in cases:
                (t / "in").write_bytes(data)
                a = run(twin, "c", t / "in", t / "c.twin", *size)
                b = run(host, "c", images, t / "in", t / "c.emp", env=env)
                if (t / "c.twin").read_bytes() != (t / "c.emp").read_bytes() or a["fnv"] != b["fnv"]:
                    raise ValueError("encode", name, slots, a, b)
                d = run(host, "d", images, t / "c.emp", t / "back", env=env)
                if (t / "back").read_bytes() != data or d["fnv"] != a["fnv"]:
                    raise ValueError("decode", name, slots)
                a = run(twin, "g", t / "in", t / "g.twin", *size, "n=120", "seed=3")
                b = run(host, "g", images, t / "in", t / "g.emp", "n=120", "seed=3", env=env)
                if (t / "g.twin").read_bytes() != (t / "g.emp").read_bytes() or a["fnv"] != b["fnv"]:
                    raise ValueError("generate", name, slots)
                count += 3
        # the Python host is the readable definition of the host: it must agree as well
        (t / "in").write_bytes(text(9, 600))
        run(sys.executable, HERE / "host.py", "c", t / "in", t / "c.py", "slots=6", "mt=5")
        run(twin, "c", t / "in", t / "c.twin", "slots=6", "mt=5")
        if (t / "c.py").read_bytes() != (t / "c.twin").read_bytes():
            raise ValueError("python host")
        run(sys.executable, HERE / "host.py", "d", t / "c.py", t / "back", "slots=6", "mt=5")
        if (t / "back").read_bytes() != text(9, 600):
            raise ValueError("python host decode")
        print("RoBird cold cases", count + 2, flush=True)
        check_transfer(t, host, twin, env, args.full)


def check_transfer(t, host, twin, env, full):
    def commands(mode, src, opt, training=False):
        layout = (6, 5) if training else (11, 10)
        image = t / ("img%d_%d" % layout)
        size = [f"slots={layout[0]}", f"mt={layout[1]}"]
        return [
            [twin, mode, src, t / "rust", *size, *opt],
            [host, mode, image, src, t / "emp", *opt],
            [sys.executable, HERE / "host.py", mode, src, t / "py", *size, *opt],
        ]

    def agree(mode, data, *opts, training=False):
        (t / "input").write_bytes(data)
        results = [run(*cmd, env=env) for cmd in commands(mode, t / "input", opts, training)]
        a, b, c = results
        files = [(t / p).read_bytes() for p in ("rust", "emp", "py")]
        if files[0] != files[1] or files[1] != files[2] or a["fnv"] != b["fnv"]:
            raise ValueError("outputs or Rust word fingerprints differ", mode, results)
        if mode == "g" and not (a["consumed"] == b["consumed"] == c["consumed"]):
            raise ValueError("draws", results)
        return files[0], a

    def reject(frame, *opts):
        (t / "input").write_bytes(frame)
        for cmd, p in zip(commands("d", t / "input", opts), ("rust", "emp", "py")):
            dest = t / p
            dest.write_bytes(b"untouched")
            r = subprocess.run(cmd, env=env, capture_output=True, cwd=HERE)
            if r.returncode == 0 or dest.read_bytes() != b"untouched":
                raise ValueError("accepted or wrote invalid frame", p, frame[:32])

    # The prior is the only shared artifact between two differently sized layouts.
    train = b"albatross " * 50 + bytes(range(256))
    prior, _ = agree("t", train, training=True)
    cold, _ = agree("t", b"", training=True)
    if len(prior) != 46108 or prior == cold or any(cold[4:-4]):
        raise ValueError("unexpected learned state")
    (t / "prior").write_bytes(prior)
    (t / "zero").write_bytes(cold)
    use = "prior=" + str(t / "prior")
    zero = "prior=" + str(t / "zero")
    data = b"flight " * 64 + b"\x00\xff"
    raw, a = agree("c", data)
    base, b = agree("c", data, zero)
    if base[20:] != raw or a["fnv"] != b["fnv"]:
        raise ValueError("zero prior changed prediction")
    empty, _ = agree("c", b"", use)
    if len(empty) != 28 or agree("d", empty, use)[0] != b"":
        raise ValueError("empty")
    frame, a = agree("c", data, use)
    recovered, b = agree("d", frame, use)
    if recovered != data or a["fnv"] != b["fnv"] or frame[20:] == raw:
        raise ValueError("transfer")
    # Faults include the old decoder accepting a four-byte header without a code.
    reject(b"\x01\0\0\0")
    reject(raw[:-1])
    reject(raw + b"\x00")
    reject(raw[:-1] + bytes([raw[-1] ^ 1]))
    reject(raw, "limit=1")
    reject(frame)
    reject(frame, zero)
    reject(frame[:-1], use)
    reject(frame[:16] + bytes([frame[16] ^ 1]) + frame[17:], use)
    reject(frame[:8] + b"\x06" + frame[9:], use)
    (t / "bad").write_bytes(prior[:-1] + bytes([prior[-1] ^ 1]))
    reject(frame, "prior=" + str(t / "bad"))
    print("RoBird prior and 11 rejection cases across three readers", flush=True)

    grid = [(b"", 0, 0), (b"", 1, 1), (b"A", 3, -1), (train[:300], 300, 0)]
    if full:
        grid = [(x, n, s) for x in (b"", b"A", train[:300]) for n in (0, 1, 3, 300) for s in (0, 1, -1)]
    for prompt, n, seed in grid:
        out, a = agree("g", prompt, f"n={n}", f"seed={seed}", use)
        if len(out) != n or not ((4 <= a["consumed"] <= 32*n+4) if n else a["consumed"] == 0):
            raise ValueError("sample")
    # No prompt means the encoder starts with precisely the same learned state.
    # Its settled bytes (everything before the terminal flush) must reproduce
    # the consumed random tape except for the four live code bytes.
    gen, a = agree("g", b"", "n=300", "seed=18446744073709551615", use)
    if gen != agree("g", b"", "n=300", "seed=-1", use)[0]:
        raise ValueError("signed seed mismatch")
    code, _ = agree("c", gen, use)
    settled = code[24:-4]
    mask = (1 << 64) - 1
    state = (-0x9E3779B97F4A7C15) & mask
    tape = bytearray()
    for _ in range(a["consumed"] - 4):
        state ^= state * 8192 & mask
        state ^= state // 128
        state ^= state * 131072 & mask
        tape.append(state // 16777216 % 256)
    if not tape or settled != tape:
        raise ValueError("encoder failed to recover settled random bytes")
    print("RoBird sampling cases", len(grid), "replayed bytes", len(tape))


if __name__ == "__main__":
    main()
