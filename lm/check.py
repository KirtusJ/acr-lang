"""Check the Emperor images against the twin: same output and the same memory, word for word.

Needs rustc and out/emperor.so (python3 -O tools/build.py). Uses no data set.
"""
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import gen

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "out" / "emperor.so"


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
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for src in ("twin", "host"):
            subprocess.run(["rustc", "-O", "-o", str(t / src), str(HERE / (src + ".rs"))], check=True, capture_output=True)
        env = {"EMPEROR_SO": str(ENGINE)}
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
            size = ["slots=%d" % slots, "mt=%d" % mt]
            for name, data in cases:
                (t / "in").write_bytes(data)
                a = run(t / "twin", "c", t / "in", t / "c.twin", *size)
                b = run(t / "host", "c", images, t / "in", t / "c.emp", env=env)
                if (t / "c.twin").read_bytes() != (t / "c.emp").read_bytes() or a["fnv"] != b["fnv"]:
                    raise ValueError("encode", name, slots, a, b)
                d = run(t / "host", "d", images, t / "c.emp", t / "back", env=env)
                if (t / "back").read_bytes() != data or d["fnv"] != a["fnv"]:
                    raise ValueError("decode", name, slots)
                a = run(t / "twin", "g", t / "in", t / "g.twin", *size, "n=120", "seed=3")
                b = run(t / "host", "g", images, t / "in", t / "g.emp", "n=120", "seed=3", env=env)
                if (t / "g.twin").read_bytes() != (t / "g.emp").read_bytes() or a["fnv"] != b["fnv"]:
                    raise ValueError("generate", name, slots)
                count += 3
        # the Python host is the readable definition of the host: it must agree as well
        (t / "in").write_bytes(text(9, 600))
        run(sys.executable, HERE / "host.py", "c", t / "in", t / "c.py", "slots=6", "mt=5")
        run(t / "twin", "c", t / "in", t / "c.twin", "slots=6", "mt=5")
        if (t / "c.py").read_bytes() != (t / "c.twin").read_bytes():
            raise ValueError("python host")
        run(sys.executable, HERE / "host.py", "d", t / "c.py", t / "back", "slots=6", "mt=5")
        if (t / "back").read_bytes() != text(9, 600):
            raise ValueError("python host decode")
        print("language model", count + 2)


if __name__ == "__main__":
    main()
