"""Repeated identical requests, validation included. Windows x64 host only."""
import argparse
import ctypes as ct
import json
import os
from pathlib import Path
import platform
import random
from statistics import median
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"tests"), str(ROOT/"tools")]
from costs import vectors
from native import Engine
from build import OUT, call, assembly
from guest import digest, need
import blocks


def adapter():
    if os.name != "nt":
        raise RuntimeError("Windows x64 only")
    obj, dll = OUT/"paired.obj", OUT/"paired.dll"
    assembly("bench/paired.s", "x86_64-pc-windows-msvc", obj)
    call(os.getenv("LLD", "lld"), "-flavor", "link", "/dll", "/noentry", "/nodefaultlib",
         "/timestamp:0", "/export:run_batch", "/out:"+str(dll), obj)
    f = ct.CDLL(str(dll)).run_batch
    f.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_uint32]
    f.restype = ct.c_int64
    for n in (0,32769,0xffffffff):
        need(f(None, None, n) == -1, "count range")
    return f


def run(seed, n, shared):
    engine = [Engine(True), Engine(compact=True)]
    if shared:
        engine[1].address = engine[0].address
    batch = adapter()
    all_cases = list(vectors())
    rng = random.Random(seed)
    rng.shuffle(all_cases)
    results = {}
    for title, buf, data in all_cases:
        want = blocks.run(buf, data)
        copies = 128 if "1024" in title or "late" in title or "sort" in title else 2048
        requests = []
        for e in engine:
            need(e.run(buf, data) == want.encode(), "initial result")
            requests.append((e.address, ct.cast(e.entry,ct.c_void_p), copies))

        def timer(which):
            a = requests[which]
            t = time.perf_counter_ns()
            got = batch(*a)
            elapsed = time.perf_counter_ns()-t
            need(got == copies*want.spent and elapsed > 0, "batch result")
            need(ct.string_at(a[0], 288) == want.encode(), "result bytes")
            need(ct.string_at(a[0]+10240, 6144) == bytes(6144), "private region")
            return elapsed

        for _ in range(4):
            timer(0)
            timer(1)
        rows = []
        for _ in range(n):
            first = rng.getrandbits(1)
            row = [0,0,first]
            row[first] = timer(first)
            row[1-first] = timer(1-first)
            rows.append(row)
        ratio = median(b/a for a,b,_ in rows)
        print(title, f"{ratio:.4f}", flush=True)
        results[title] = dict(calls=copies, pairs=rows, median_ratio=ratio)
    return dict(seed=seed, rounds=n, shared=shared,
                offsets=[e.address % 4096 for e in engine], os=platform.system(), arch=platform.machine(),
                python=platform.python_version(), timer="perf_counter_ns",
                columns=["B1_ns", "candidate_ns", "first_index"],
                hashes={k:digest(OUT/k) for k in ["extended.bin", "compact.bin","paired.dll"]},
                cases=results)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--samples", type=int, default=51)
    p.add_argument("--shared", action="store_true")
    args = p.parse_args()
    need(5 <= args.samples <= 501, "sample count")
    d = run(args.seed, args.samples, args.shared)
    (OUT/f"paired-{args.seed}.json").write_text(json.dumps(d)+"\n", encoding="ascii", newline="\n")
