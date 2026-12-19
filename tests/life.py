"""One generation of Conway's Life on a 16 by 16 torus. Fixture bytes, oracle, sweeps and a viewer."""
import argparse
import hashlib
import json
import random
import struct
import sys
from pathlib import Path
from control import cell as c, image, repeat, done
import blocks

EX = Path(__file__).resolve().parents[1] / "examples" / "life"
SIDE = 16
CELLS = SIDE * SIDE
SIZE = CELLS // 8
W = 29451


def life():
    # r0 zero, r1 one, r2 fifteen, r3 seven, r4 cell count, r5 cell index,
    # r6 column, r7 packed byte, r8 neighbourhood sum including the centre,
    # r9 row offset, r10 column offset, r11 temporary, r12 population,
    # r13 three, r14 four, r15 row base and then the new state.
    # Offsets 15, 16, 17 reduce modulo 16 to -1, 0, +1 without a subtraction.
    return image(
        c(1, 1, k=1), c(1, 2, k=15), c(1, 3, k=7), c(1, 4, k=CELLS),
        c(1, 13, k=3), c(1, 14, k=4),
        # Unpack 256 input bits to one scratch byte each.
        repeat(CELLS, 4),
        c(0x19, 11, 5, 13), c(4, 7, 11), c(0x15, 11, 5, 3),
        c(0x19, 7, 7, 11), c(0x15, 7, 7, 1), c(0x42, 7, 5),
        c(0x10, 5, 5, 1), done,
        c(1, 5), c(1, 7),
        repeat(CELLS, 4),
        c(0x15, 6, 5, 2), c(1, 8), c(1, 9, k=15),
        repeat(3, 13),
        c(0x19, 15, 5, 14), c(0x10, 15, 15, 9), c(0x15, 15, 15, 2),
        c(0x18, 15, 15, 14), c(1, 10, k=15),
        repeat(3, 13),
        c(0x10, 11, 6, 10), c(0x15, 11, 11, 2), c(0x16, 11, 11, 15),
        c(0x40, 11, 11), c(0x10, 8, 8, 11), c(0x10, 10, 10, 1), done,
        c(0x10, 9, 9, 1), done,
        # Three in the block is birth or survival. Four keeps the centre as it was.
        c(0x40, 11, 5), c(0x20, 0, 8, 13), c(0x20, 1, 8, 14),
        c(1, 15), c(0x22, 15, 1, 0), c(0x22, 15, 11, 1),
        c(0x10, 12, 12, 15),
        # Rebuild each output byte in a register. The last store to a byte wins.
        c(0x15, 11, 5, 3), c(0x20, 2, 11, 0), c(0x22, 7, 0, 2),
        c(0x18, 15, 15, 11), c(0x16, 7, 7, 15),
        c(0x19, 11, 5, 13), c(0x44, 7, 11),
        c(0x10, 5, 5, 1), done,
        c(0, 12), size=SIZE, output=SIZE)


def check(write=False):
    path = EX / "life.emp"
    if write:
        path.write_bytes(life())
    if path.read_bytes() != life():
        raise ValueError("fixture bytes")


def step(grid):
    """Independent oracle on a Python integer. Bit y*16+x is the cell in column x of row y."""
    board = int.from_bytes(grid, "little")
    nxt = 0
    for i in range(CELLS):
        x, y = i % SIDE, i // SIDE
        near = sum(board >> ((y+dy) % SIDE * SIDE + (x+dx) % SIDE) & 1
                   for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy)
        if near == 3 or (near == 2 and board >> i & 1):
            nxt |= 1 << i
    return nxt.to_bytes(SIZE, "little")


def reply(grid):
    out = step(grid)
    return struct.pack("<IIIIQI4x256s", 0, 0xffffffff, W, SIZE,
                       int.from_bytes(out, "little").bit_count(), W, out)


def place(rows, x=0, y=0):
    board = 0
    for dy, row in enumerate(rows):
        for dx, ch in enumerate(row):
            if ch != ".":
                board |= 1 << ((y+dy) % SIDE * SIDE + (x+dx) % SIDE)
    return board.to_bytes(SIZE, "little")


PATTERNS = {
    "glider": [".#.", "..#", "###"],
    "blinker": ["###"],
    "toad": [".###", "###."],
    "block": ["##", "##"],
    "rpentomino": [".##", "##.", ".#."],
    "spaceship": [".#..#", "#....", "#...#", "####."],
}


def neighbourhoods(x, y):
    """All 512 fillings of the block centred on one cell, on an otherwise empty board."""
    for bits in range(512):
        board = 0
        for j in range(9):
            if bits >> j & 1:
                board |= 1 << ((y+j//3-1) % SIDE * SIDE + (x+j % 3-1) % SIDE)
        yield board.to_bytes(SIZE, "little")


def inputs(seed, count):
    rng = random.Random(seed)
    yield bytes(SIZE)
    yield b"\xff" * SIZE
    for i in range(CELLS):
        yield (1 << i).to_bytes(SIZE, "little")
    for x in range(SIDE):
        for y in range(SIDE):
            yield from neighbourhoods(x, y)
    for name in PATTERNS:
        for x, y in ((0, 0), (14, 14), (7, 15), (15, 3)):
            yield place(PATTERNS[name], x, y)
    for _ in range(count):
        density = rng.choice((1, 2, 3, 4, 6))
        yield bytes(rng.getrandbits(8) & rng.getrandbits(8) if density == 1 else
                    rng.getrandbits(8) if density == 2 else
                    rng.getrandbits(8) | rng.getrandbits(8) if density == 3 else
                    rng.getrandbits(8) & rng.getrandbits(8) & rng.getrandbits(8)
                    if density == 4 else
                    rng.getrandbits(8) | rng.getrandbits(8) | rng.getrandbits(8)
                    for _ in range(SIZE))


def engines():
    from native import Engine
    return {"extended": Engine(True).run, "compact": Engine(compact=True).run}


def orbit(run, grid, generations):
    buf = life()
    for _ in range(generations):
        got = run(buf, grid)
        if got != reply(grid):
            raise ValueError("orbit", grid.hex())
        grid = got[32:32+SIZE]
    return grid


def faults(run):
    buf = life()
    glider = place(PATTERNS["glider"])
    # Budget one short, wrong input length and a preflight call publish nothing.
    short = run(buf, glider, W-1)
    want = struct.pack("<IIIIQI", 32, len(buf)-8, W-1, 0, 0, W) + bytes(260)
    if short != want:
        raise ValueError("short budget")
    if run(buf, glider[:-1]) != struct.pack("<II", 12, 10) + bytes(280):
        raise ValueError("input length")
    if run(buf, glider, 0) != struct.pack("<IIIIQI", 32, 16, 0, 0, 0, W) + bytes(260):
        raise ValueError("preflight")
    return 3


def show(grid, value=None, n=None):
    board = int.from_bytes(grid, "little")
    lines = ["".join("#" if board >> (y*SIDE+x) & 1 else "." for x in range(SIDE))
             for y in range(SIDE)]
    head = "" if n is None else "generation %d, population %d\n" % (n, value)
    return head + "\n".join(lines)


def play(name, generations):
    run = engines()["compact"]
    buf = life()
    grid = place(PATTERNS[name], 6, 6)
    print(show(grid, int.from_bytes(grid, "little").bit_count(), 0))
    for n in range(1, generations+1):
        got = run(buf, grid)
        status, _, spent, size, value = struct.unpack_from("<IIIIQ", got)
        if status or size != SIZE:
            raise ValueError("status", status)
        grid = got[32:32+SIZE]
        print()
        print(show(grid, value, n))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--play", choices=sorted(PATTERNS))
    ap.add_argument("--generations", type=int, default=4)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--random", type=int, default=20000)
    args = ap.parse_args()
    check(args.write)
    if args.play:
        play(args.play, args.generations)
        return
    buf = life()
    runs = engines()
    digest = hashlib.sha256()
    total = 0
    for grid in inputs(args.seed, args.random):
        want = reply(grid)
        for name, run in runs.items():
            if run(buf, grid) != want:
                raise ValueError(name, grid.hex())
        digest.update(want)
        total += 1
    # The Python model is slow. It replays the named patterns and a small sample.
    sample = [place(p, 14, 15) for p in PATTERNS.values()]
    sample += list(inputs(args.seed+1, 24))[-24:]
    for grid in sample:
        if blocks.run(buf, grid).encode() != reply(grid):
            raise ValueError("model", grid.hex())
    glider = place(PATTERNS["glider"], 3, 9)
    if orbit(runs["compact"], glider, 4) != place(PATTERNS["glider"], 4, 10):
        raise ValueError("glider displacement")
    if orbit(runs["compact"], glider, 64) != glider:
        raise ValueError("glider period on the torus")
    blinker = place(PATTERNS["blinker"], 15, 0)
    if orbit(runs["extended"], blinker, 2) != blinker:
        raise ValueError("blinker period")
    controls = sum(faults(run) for run in runs.values())
    print(json.dumps(dict(image=hashlib.sha256(buf).hexdigest(), cells=(len(buf)-16)//8,
                          W=W, inputs=total, model=len(sample), controls=controls,
                          sha256=digest.hexdigest())))


if __name__ == "__main__":
    sys.exit(main())
