"""Replay the four direct payloads. Answers are checked after the guest exits."""
import argparse
from direct import ROOT, MAX, NONE, Result, json, struct, program, reserve, credit
from direct_apps import admit, charge, image
from stream import decode, pack, package
from pathlib import Path

CASES = {
    "reserve": ("Q", reserve, [(0,), (1,), (1<<63,), (MAX,), (0xa0,)]),
    "credit": ("3Q", credit, [(0,0,0), (MAX,MAX,MAX), (10,4,18),(10,9,18),(10,0,9)]),
    "admit": ("QB", admit, [(0,0),(0,1),(MAX,64),(MAX,65),(0x800000000000002a,3),
                             (0x800000000000002a,5)]),
    "charge": ("4Q", charge, [(0,0,0,0),(1,6,7,7),(5,3,9,9),(MAX,MAX,MAX,MAX),
                               (MAX,0,MAX-1,0),(1,MAX,MAX,1)])
}


def batch(name):
    buf = program(name) if name in ("reserve","credit") else image(name)
    fmt, oracle, values = CASES[name]
    rows = []
    want = []
    for args in values:
        inp = struct.pack("<"+fmt,*args)
        good = oracle(*args)
        last = good.offset if good.status else len(buf)-8
        for budget, answer in [(good.spent,good),
                                (good.spent-1,Result(32,last,good.spent-1,bound=good.bound))]:
            rows.append((inp,budget))
            want.append(answer.encode())
    rows.extend([(inp,0),(inp[:-1],0)])
    want.extend([Result(32,16,bound=good.bound).encode(),Result(12,10).encode()])
    return buf,pack(rows),want


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--work", type=Path)
    p.add_argument("--case", choices=CASES)
    args = p.parse_args()
    for name in ([args.case] if args.case else CASES):
        buf,stream,want = batch(name)
        (ROOT/"out"/(name+".stream")).write_bytes(stream)
        result = package(buf,stream,name,args.work)
        if args.work:
            got = [decode(line) for line in result["responses"]]
            if got != want:
                raise ValueError(name, "machine output")
        print(name,len(buf),len(want),result['elf'],"guest match" if args.work else "build only",flush=True)


if __name__ == '__main__':
    main()
