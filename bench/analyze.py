"""Check recorded validator measurements and recompute per-run summaries (standard library)."""
from pathlib import Path
from statistics import median
from collections import defaultdict
import argparse
import hashlib
import json
import random
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT/"evidence/b3"
SAMPLES = (511,821,977,1003,1201)
SHARED = (3107,3119,3131,3137,3163)
CROSS = (1901,1902,1903)
PADS = (0,16,32,48)
OFFSETS = (0,16,32,48,1024,2032,3056,4080)
ORDER = "p0_64 p1_64 p0_1024 p1_1024 gcd64 sort16 ordered pair4 cursor early_reject late_reject".split()
FOUR = dict(p1_1024=96,gcd64=512,ordered=512,early_reject=3072)
HASHES = {"extended.bin": hashlib.sha256((ROOT/"evidence/b1/extended.bin").read_bytes()).hexdigest(),
          "compact.bin": hashlib.sha256((DEST/"compact.bin").read_bytes()).hexdigest(),
          "paired.dll":"cfa5d8e1d06c5a242807e0040881ab67199bd30842e9ddc20dde07d075e166f3"}


def check(cond):
    if not cond:
        raise ValueError("unexpected timing record")


def clocks(x,y):
    check(type(x) is int and type(y) is int and min(x,y) > 0)
    return y/x


def simple(d,seed):
    rng = random.Random(seed)
    order = ORDER.copy()
    rng.shuffle(order)
    n = 51 if seed == 511 else 101
    check(d["seed"] == seed and d["rounds"] == n and list(d["cases"]) == order)
    check(d["hashes"] == HASHES and d["timer"] == "perf_counter_ns")
    check(d["columns"] == ["B1_ns","candidate_ns","first_index"])
    check(d["os"] == "Windows" and d["arch"] == "AMD64")
    if seed in SHARED:
        a,b = d["offsets"]
        check(a == b and 0 <= a < 4096 and a % 16 == 0 and d["shared"] is True)
    else:
        check(not d.get("shared"))
    result = {}
    for name,c in d["cases"].items():
        check(c["calls"] == (128 if name in {"p0_1024","p1_1024","late_reject","sort16"} else 2048))
        check(len(c["pairs"]) == n)
        rat = []
        for x,y,f in c["pairs"]:
            check(type(f) is int and f == rng.getrandbits(1))
            rat.append(clocks(x,y))
        check(median(rat) == c["median_ratio"])
        result[name] = median(rat)
    return result


def crossed(d,seed):
    rng = random.Random(seed)
    check(d["seed"] == seed and list(d["events"]) == list(FOUR))
    check(d["dll"] == "215e1ee2f2b247c20fa486c8732b50fd02918449a1a6eaa15656f9c52e5de73e")
    check(d["columns"] == ["pair","code_pad","box_offset","first","ns0","ns1"])
    keys = "BB CC BC CB BD CD".split()
    if seed != 1901:
        keys.extend("BE CE BF CF".split())
    result = {}
    for name,c in d["events"].items():
        check(c["calls"] == FOUR[name])
        rows = iter(c["samples"])
        obs = defaultdict(list)
        for _ in range(11):
            plan = [(k,p,o) for k in keys for p in PADS for o in OFFSETS]
            rng.shuffle(plan)
            for k,p,o in plan:
                label,pad,off,first,x,y = next(rows)
                rng.getrandbits(1)  # choice of arena was not logged
                check((label,pad,off,first) == (k,p,o,rng.getrandbits(1)))
                obs[k,o].append(clocks(x,y))
        check(next(rows,None) is None)
        result[name] = {k:[round(median(obs[k,o]),6) for o in OFFSETS] for k in keys}
    return result


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--save", action="store_true", help="package original out/ captures")
    save = cli.parse_args().save
    names = [f"paired-{i}.json" for i in SAMPLES+SHARED]+[f"crossed-{i}.json" for i in CROSS]
    path = DEST/"timing.zip"
    if save:
        with zipfile.ZipFile(path,"x") as archive:
            for name in names:
                archive.writestr(zipfile.ZipInfo(name), (ROOT/"out"/name).read_bytes(),
                                 compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(path) as archive:
        check(archive.namelist() == names and all(i.file_size < 600000 for i in archive.infolist()))
        jobs = {seed:simple(json.loads(archive.read(f"paired-{seed}.json")),seed)
                for seed in SAMPLES+SHARED}
        crossed_results = {seed:crossed(json.loads(archive.read(f"crossed-{seed}.json")),seed)
                           for seed in CROSS}
    summary = {"columns": list(SAMPLES+SHARED), "paired":
               {k:[round(jobs[i][k],6) for i in jobs] for k in ORDER},
               "offsets":OFFSETS, "crossed":crossed_results}
    contents = (json.dumps(summary,indent=1)+"\n").encode()
    dest = DEST/"ratios.json"
    if save:
        with dest.open("xb") as f:
            f.write(contents)
    check(dest.read_bytes() == contents)
    for k in ORDER:
        print(k, *(f"{fn(jobs[i][k] for i in group):.4f}" for group in (SAMPLES,SHARED)
                   for fn in (min,max)))


if __name__ == "__main__":
    main()
