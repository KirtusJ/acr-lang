"""Compare three trusted Emperor DLL exports with optimized C on Windows x64."""
import argparse
from collections import Counter
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import platform
import random
from statistics import quantiles
import subprocess
import tempfile

SOURCE = Path(__file__).with_name("rig.c").resolve()
FLAGS = ["-target", "x86_64-pc-windows-msvc", "-std=c11", "-O3", "-ffreestanding",
         "-fno-stack-protector", "-Wall", "-Wextra", "-Werror"]
NAMES = ("credit", "reserve", "sum")
LINK = ["-flavor", "link", "/machine:x64", "/dll", "/noentry", "/nodefaultlib",
        "/timestamp:0", "/export:batch", *(f"/export:{name}" for name in NAMES)]
MAX = (1 << 64) - 1
U64, U32 = ct.c_uint64, ct.c_uint32


class Row(ct.Structure):
    _fields_ = [("a", U64), ("b", U64), ("c", U64), ("value", U64),
                ("status", U32), ("guard", U32)]


def build(folder):
    clang = os.getenv("CLANG", "clang")
    lld = os.getenv("LLD", "lld")
    obj, dll = folder / "rig.obj", folder / "rig.dll"
    subprocess.run([clang, *FLAGS, "-c", SOURCE, "-o", obj], check=True)
    subprocess.run([lld, *LINK, f"/out:{dll}", obj], check=True)
    versions = [subprocess.check_output([*tool, "--version"], text=True).splitlines()[0]
                for tool in ([clang], [lld, "-flavor", "link"])]
    return dll, versions


def corpus(seed):
    rng = random.Random(seed)
    triples = [(0, 0, 0), (MAX, 1, MAX), (MAX, 0, 1), (MAX, 0, MAX)]
    for _ in range(1023):
        a, b, c = (rng.getrandbits(64) for _ in range(3))
        triples.extend([(a, b, c), (a >> 2, b >> 2, c >> 2),
                        (1 << rng.randrange(64), b, c), (0, b, c)])
    rng.shuffle(triples)
    rows = (Row * len(triples))()
    for i, (a, b, c) in enumerate(triples):
        rows[i] = Row(a, b, c, 0xD15EA5E000000000 + i, 0xFFFFFFFF, 73)
    return rows


def oracle(name, r):
    if name == "credit":
        return (37, r.value) if r.a > r.c else (0, min(r.a + r.b, r.c))
    if name == "reserve":
        return 0, r.a - (r.a & -r.a)
    total = r.a + r.b + r.c
    return (33, r.value) if total > MAX else (0, total)


def measure(name, data, initial, libraries, now, frequency, args):
    functions = [getattr(lib, name) for lib in libraries]
    expected = type(data).from_buffer_copy(initial)
    for r in expected:
        r.status, r.value = oracle(name, r)
    wanted = bytes(expected)
    batch = libraries[1].batch
    batch.argtypes = (ct.c_void_p, ct.c_void_p, ct.POINTER(Row), U32, U32)
    batch.restype = U64

    def sample(which, passes):
        ct.memmove(data, initial, len(initial))
        ticks = batch(now, functions[which], data, len(data), passes)
        if not ticks:
            raise RuntimeError("invalid counter interval")
        if bytes(data) != wanted:
            i = next(i for i, r in enumerate(data) if bytes(r) != bytes(expected[i]))
            raise ValueError(name, ("Emperor", "C")[which], i, "status or data mismatch")
        return ticks

    for passes in (1, args.passes):
        for which in (0, 1):
            sample(which, passes)

    order = [0, 1] * (args.rounds // 2)
    random.Random(args.seed).shuffle(order)
    pairs = []
    for first in order:
        ticks = [0, 0]
        for which in (first, 1 - first):
            ticks[which] = sample(which, args.passes)
        pairs.append([first, *ticks])

    scale = 1e9 / (frequency * len(data) * args.passes)
    summary = {
        "emperor_ns": quantiles([e * scale for _, e, c in pairs], method="inclusive"),
        "c_ns": quantiles([c * scale for _, e, c in pairs], method="inclusive"),
        "emperor_over_c": quantiles([e / c for _, e, c in pairs], method="inclusive"),
    }
    counts = dict(Counter(r.status for r in expected))
    columns = [f"{m:.3f} [{lo:.3f}, {hi:.3f}]" for lo, m, hi in summary.values()]
    print(f"{name:8}", "  ".join(columns), counts, flush=True)
    return dict(status_counts=counts, quartiles=summary, pairs=pairs)


def run(args, folder):
    import _ctypes
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                        r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
        cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    kernel = ct.WinDLL("kernel32")
    freq = ct.c_longlong()
    if not kernel.QueryPerformanceFrequency(ct.byref(freq)) or freq.value <= 0:
        raise RuntimeError("invalid counter frequency")
    rig, versions = build(folder)
    data = corpus(args.seed)
    initial = bytes(data)
    info = dict(system=platform.platform(), cpu=cpu, python=platform.python_version(),
                clang=versions[0], lld=versions[1], flags=FLAGS, link_flags=LINK,
                seed=args.seed, rows=len(data), passes=args.passes, pairs=args.rounds,
                qpc_hz=freq.value, columns=["first_0_emperor_1_c", "emperor_ticks", "c_ticks"],
                sha256={key: hashlib.sha256(content).hexdigest() for key, content in
                        [("examples", args.dll.read_bytes()), ("rig", rig.read_bytes()),
                         ("rig_source", SOURCE.read_bytes()), ("driver", Path(__file__).read_bytes()),
                         ("rows", initial)]})
    print(info["system"], cpu, *versions, " ".join(FLAGS), sep="\n")
    print("Examples DLL SHA-256", info["sha256"]["examples"])
    print(f"seed {args.seed}, {args.rounds} pairs, {len(data)} rows x {args.passes} passes,"
          f" QPC {freq.value} Hz")
    print("Median [Q1, Q3] per batch of calls")
    print("Function Emperor ns/call        C ns/call              Emperor/C              status counts")
    libs = []
    try:
        for path in (args.dll, rig):
            libs.append(ct.CDLL(str(path)))
        info["results"] = {name: measure(name, data, initial, libs, kernel.QueryPerformanceCounter,
                                         freq.value, args) for name in NAMES}
    finally:
        for lib in libs:
            _ctypes.FreeLibrary(lib._handle)
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dll", type=Path, help="trusted examples.dll from native/x64/examples.cmd")
    parser.add_argument("--rounds", type=int, default=32, help="even number of pairs per function")
    parser.add_argument("--passes", type=int, default=512)
    parser.add_argument("--seed", type=int, default=804721)
    parser.add_argument("--json", type=Path, help="new file for metadata and all paired ticks")
    args = parser.parse_args()
    if os.name != "nt" or platform.machine().upper() != "AMD64" or ct.sizeof(ct.c_void_p) != 8:
        parser.error("requires Windows x64 and 64-bit Python")
    if args.rounds < 4 or args.rounds % 2 or not 1 <= args.passes < 2**32:
        parser.error("use an even number of rounds >= 4 and a positive u32 pass count")
    if not args.dll.is_file():
        parser.error(f"missing DLL: {args.dll}")
    if args.json and (args.json.exists() or not args.json.parent.is_dir()):
        parser.error("specify a new JSON file in an existing directory")
    args.dll = args.dll.resolve()
    with tempfile.TemporaryDirectory() as folder:
        result = run(args, Path(folder))
    if args.json:
        with args.json.open("x", encoding="utf-8", newline="\n") as out:
            json.dump(result, out, indent=2)
            out.write("\n")


if __name__ == "__main__":
    main()
