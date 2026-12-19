"""Paired transfer experiment. Use the exact enwik8 corpus, no downloads.

Run with --host and --images for full engine parity. The experiment reads
plain files and writes only to a private temporary directory and stdout.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path
import random
import subprocess
import tempfile


def require(ok, where):
    if not ok:
        raise ValueError(where)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sample(data, reference, size):
    # Accept whole chunks only. Include the new seam in the overlap test.
    out = bytearray()
    for i in range(0, len(data) - 255, 256):
        piece = out[-15:] + data[i:i+256]
        if any(bytes(piece[j:j+16]) in reference for j in range(len(piece)-15)):
            continue
        out.extend(data[i:i+256])
        if len(out) == size:
            return bytes(out)
    raise ValueError("not enough disjoint chunks")


def matrix(corpus, cpp):
    source = cpp.read_bytes()
    require(digest(source) == "151eb6bd83cb6c6f5261d64b1db49358710f844ee1a2aa4b9cb63e17319df122", "libzpaq.cpp")
    with corpus.open("rb") as f:
        donors = {"wiki": f.read(65536), "code": source[:65536]}
        targets = {}
        for i in range(10):
            f.seek(5_000_000 + 10_000_000 * i)
            targets[f"wiki-{i}"] = f.read(16384)
            start = 65536 + (len(source) - 65536 - 16384) * i // 9
            targets[f"code-{i}"] = source[start:start+16384]
    return donors, targets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus", type=Path)
    ap.add_argument("twin", type=Path)
    ap.add_argument("--host", type=Path)
    ap.add_argument("--images", type=Path, help="gen.py 15 14 DIR")
    ap.add_argument("--cpp", type=Path, help="contiguous matrix using ZPAQ 7.15 libzpaq.cpp")
    ap.add_argument("--shuffled", action="store_true", help="add two permuted donors to the matrix")
    args = ap.parse_args()
    require(not args.shuffled or args.cpp, "--shuffled requires --cpp")
    require(bool(args.host) == bool(args.images), "supply host and images together")
    with args.corpus.open("rb") as f:
        require(hashlib.file_digest(f, "sha1").hexdigest() == "57b8363b814821dc9d47aa4d41f58733519076b2", "enwik8")
    if args.cpp:
        donors, targets = matrix(args.corpus, args.cpp)
        if args.shuffled:
            for label, data in list(donors.items()):
                scrambled = bytearray(data)
                random.Random(781).shuffle(scrambled)
                donors[label + "_shuffled"] = bytes(scrambled)
    else:
        with args.corpus.open("rb") as f:
            f.seek(0)
            donor = f.read(65536)
            f.seek(50_000_000)
            pool = f.read(1_048_576)
        shuffled = bytearray(donor)
        random.Random(781).shuffle(shuffled)
        reference = {d[i:i+16] for d in (donor, bytes(shuffled)) for i in range(len(d)-15)}
        source = Path(__file__).with_name("gen.py").read_bytes().replace(b"\r\n", b"\n")
        targets = {"wiki": sample(pool, reference, 16384), "python": sample(source, reference, 16384),
                   "noise": random.Random(782).randbytes(16384)}
        donors = {"ordered": donor, "shuffled": bytes(shuffled)}
        require(digest(targets["python"]) == "b5e6013559a5c5e636ec796ca289cc46785037df2e04d665e62f2328909c53cd",
                "filtered generator fixture changed")
    result = {"logs": [15, 14], "engine": bool(args.host), "sha256": {}, "priors": {}, "cases": []}
    for key, data in dict(donors, **targets).items():
        result["sha256"][key] = digest(data)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        def run(mode, data, prior=None):
            src = root / "input"
            src.write_bytes(data)
            opts = [] if prior is None else ["prior=" + str(root / prior)]
            def call(binary, images, settings):
                dst = root / "out"
                dst.unlink(missing_ok=True)
                cmd = [binary.resolve(), mode, *images, src, dst, *settings, *opts]
                rec = json.loads(subprocess.check_output(cmd, cwd=Path(__file__).resolve().parent))
                return dst.read_bytes(), rec
            out, rec = call(args.twin, [], ["slots=15", "mt=14"])
            if args.host:
                same, obs = call(args.host, [args.images.resolve()], [])
                require(out == same and rec["fnv"] == obs["fnv"], (mode, prior, "engine mismatch"))
            return out

        for label, data in donors.items():
            prior = run("t", data)
            result["priors"][label] = {"bytes": len(prior), "sha256": digest(prior)}
            (root / label).write_bytes(prior)
        for name, target in targets.items():
            if not args.cpp:
                require(all(target[i:i+16] not in reference for i in range(len(target)-15)), name)
            for n in ((16384,) if args.cpp else (1024, 4096, 16384)):
                row = {"target": name, "n": n}
                for label in ("cold", *donors):
                    p = None if label == "cold" else label
                    coded = run("c", target[:n], p)
                    require(run("d", coded, p) == target[:n], (name, n, label, "decode"))
                    row[label] = len(coded)
                result["cases"].append(row)
                print(json.dumps(row), file=sys.stderr, flush=True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
