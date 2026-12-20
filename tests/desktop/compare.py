"""Check and summarize Folio's off-screen timing evidence, with optional fresh runs."""
import argparse
import csv
import hashlib
import io
import re
import statistics
import subprocess
from collections import defaultdict
from pathlib import Path

MODES = ("legacy", "native", "core")
TRACES = {"visit": [2, 3, 4, 5, 6, 1], "repeat": [2, 1] * 6, "burst": [2, 1] * 6}
DEFAULT = Path(__file__).resolve().parents[2] / "bench/x64/folio"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def launch(old, new, inputs, dest):
    dest.mkdir(parents=True, exist_ok=False)
    docs = [(hashlib.sha256(p.read_bytes()).hexdigest()[:16], p) for p in inputs]
    need(len({d for d, _ in docs}) == len(inputs), "duplicate inputs")
    with (dest / "windows.csv").open("w", newline="") as out:
        writer = None
        for i in range(3):
            for doc, path in docs:
                for j in range(3):
                    mode = MODES[(i+j) % 3]
                    program = old if mode == "legacy" else new
                    log = subprocess.check_output([program, mode, path], text=True, timeout=120)
                    report = csv.DictReader(io.StringIO(log))
                    if writer is None:
                        writer = csv.writer(out, lineterminator="\n")
                        writer.writerow(["doc", "round", *report.fieldnames])
                    rows = list(report)
                    need(len(rows) == 30 and all(x["mode"] == mode for x in rows), "incomplete run")
                    for row in rows:
                        writer.writerow([doc, i, *row.values()])
    nav = subprocess.check_output([new.with_name("NavigationTests.exe")], text=True, timeout=60)
    status, data = nav.split("\n", 1)
    need(status == "Equivalent session cases: 1454", "different equivalence suite")
    (dest / "actions.csv").write_text(data, encoding="ascii")


def verify(directory):
    timings, nav = defaultdict(list), defaultdict(list)
    oracle, complete, seen, docs = {}, {}, set(), set()
    with (directory / "windows.csv").open() as src:
        for r in csv.DictReader(src):
            d, m, t = r["doc"], r["mode"], r["trace"]
            i, turn, page = (int(r[k]) for k in ("round", "turn", "page"))
            key = d, t, turn
            slot = key, m, i
            need(m in MODES and 0 <= i < 3 and slot not in seen, slot)
            need(0 <= turn < len(TRACES[t]) and TRACES[t][turn] == page, key)
            docs.add(d)
            seen.add(slot)
            for k in ("bgra", "raster", "exterior"):
                need(re.fullmatch("[A-F0-9]{64}", r[k]), (k, slot))
            proof = tuple(r[k] for k in "width height scale x y w h raster exterior".split())
            need(oracle.setdefault(key, proof) == proof, ("page or exterior mismatch", slot))
            if m != "legacy":
                need(complete.setdefault(key, r["bgra"]) == r["bgra"], ("window mismatch", slot))
            a, b, f = (int(r[k]) for k in ("first_paint_ticks", "settled_ticks", "frequency"))
            need(0 < a <= b and f > 0, slot)
            timings[d, t, m].append((a * 1000 / f, b * 1000 / f))
    need(docs and len(seen) == 270 * len(docs), "incomplete window matrix")
    print(len(seen), "frames. Median first paint and settled times in milliseconds")
    for k, pairs in sorted(timings.items()):
        print(*k, *(round(statistics.median(col), 3) for col in zip(*pairs)))
    batches = set()
    with (directory / "actions.csv").open() as src:
        for r in csv.DictReader(src):
            i, j, n, count, ticks, freq = (int(r[k]) for k in
                ("round", "position", "native", "actions", "ticks", "frequency"))
            need((i,j) not in batches and 0 <= i < 12 and j in (0,1) and n == (i+j)%2, (i,j))
            need(count == 20000 and ticks > 0 and freq > 0, "invalid batch")
            batches.add((i,j))
            value = 1e9 * ticks / count / freq
            need(abs(value - float(r["ns_per_action"])) < .000051, "timer conversion")
            nav[n].append(value)
    need(len(batches) == 24, "incomplete action matrix")
    print("Median ns per session action", *(round(statistics.median(nav[i]), 2) for i in (0,1)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--directory", type=Path, default=DEFAULT)
    cli.add_argument("--run", nargs="+", type=Path, help="legacy executable, current executable, PDFs")
    args = cli.parse_args()
    if args.run:
        need(len(args.run) >= 3, "supply both executables and trusted documents")
        launch(*args.run[:2], args.run[2:], args.directory)
    verify(args.directory)
