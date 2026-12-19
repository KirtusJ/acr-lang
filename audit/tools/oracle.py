"""E7. Cost of the Python test oracle (tools/blocks.py). Indicative elapsed time.

This is the only experiment here that uses a clock. It reports elapsed time
on a shared host, minimum of five batches, for orders of magnitude only:
how long one oracle call takes, and how much of it is re-decoding the image.
Writes audit/data/oracle.json.
"""
import json
import sys
import time

sys.dont_write_bytecode = True
from engine import ROOT, CAP, blocks
import workloads

OUT = ROOT / "audit" / "data" / "oracle.json"


def best(f, n=5):
    """Nanoseconds per call. The call is repeated until one sample spans 50 ms."""
    reps = 1
    while True:
        a = time.perf_counter_ns()
        for _ in range(reps):
            f()
        if time.perf_counter_ns() - a > 50_000_000:
            break
        reps *= 4
    t = []
    for _ in range(n):
        a = time.perf_counter_ns()
        for _ in range(reps):
            f()
        t.append((time.perf_counter_ns() - a) / reps)
    return min(t)


def main():
    rows = []
    pick = {"gcd64 (adverse)", "sort16 reversed", "lib/crc32 max", "lib/frame_dec min",
            "stream/tally min", "stream/tally max", "schedule/pool", "lib/fit"}
    for name, img, data in workloads.short():
        if name not in pick:
            continue
        r = blocks.run(img, data, CAP)
        run_ns = best(lambda: blocks.run(img, data, CAP))
        dec_ns = best(lambda: blocks.decode(img))
        rows.append(dict(name=name, cells=int.from_bytes(img[8:10], "little"), steps=r.spent,
                         run_us=run_ns / 1e3, decode_us=dec_ns / 1e3, decode_share=dec_ns / run_ns,
                         us_per_step=(run_ns - dec_ns) / 1e3 / r.spent))
    OUT.write_text(json.dumps(dict(note="elapsed time, shared host, minimum of five batches", rows=rows),
                              indent=1) + "\n", encoding="ascii", newline="\n")
    for r in rows:
        print(f"{r['name']:22s} cells {r['cells']:4d} steps {r['steps']:6d} run {r['run_us']:9.0f} us "
              f"decode {r['decode_us']:6.0f} us ({100*r['decode_share']:4.1f}%) {r['us_per_step']:.2f} us/step")


if __name__ == "__main__":
    main()
