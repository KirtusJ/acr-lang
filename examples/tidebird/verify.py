"""Run with Python 3.10+ after assembling the profile 1 engine."""
import hashlib
import itertools
import random
import struct
from charts import HERE, CHARTS, Engine, pack, export
import blocks
from forge import image

PROGRAM = (HERE / 'tidebird.acr').read_bytes()
ENGINE = Engine(extended=True)
W = 22826


def check(ok, *detail):
    if not ok:
        raise AssertionError(detail)


def oracle(data):
    # Coordinate graph and synchronous relaxation. No queue or bytecode decoding.
    tiles, beacon = data[:-1], data[-1]
    nodes = {(x, y, phase) for y in range(1, 10) for x in range(1, 10)
             for phase in (0, 1) if tiles[y*11+x] in (3, phase+1)}
    edges = {(x, y, t): [(x+dx, y+dy, 1-t) for dx, dy in
                         [(0,-1), (1,0), (0,1), (-1,0), (0,0)]]
             for x, y, t in nodes}
    dist = {n: 0 for n in nodes if n[:2] == (beacon % 11, beacon // 11)}
    while True:
        extra = {n: 1+min(dist[v] for v in edges[n] if v in dist)
                 for n in nodes-dist.keys() if any(v in dist for v in edges[n])}
        if not extra:
            break
        dist.update(extra)

    def state(n):
        x, y, t = n
        return 121*t + 11*y + x

    rows = [bytearray(242) for _ in range(6)]
    for n, d in dist.items():
        rows[0][state(n)] = d+1
        for a, v in enumerate(edges[n], 1):
            if v in nodes:
                rows[a][state(n)] = state(v)
    return rows, len(dist)


def trial(data, model=False):
    want, count = oracle(data)
    costs = set()
    for n in range(7):
        payload = data + bytes([n])
        result = ENGINE.run(PROGRAM, payload, W)
        status, pc, spent, length, total, bound, pad = struct.unpack('<IIIIQII', result[:32])
        check((status, pc, length, total, bound, pad) == (0, 2**32-1, 242, count, W, 0)
              and 0 < spent <= W and result[274:] == bytes(14), n, result[:32])
        costs.add(spent)
        if model:
            check(blocks.run(PROGRAM, payload, W).encode() == result, 'model', n)
        page = result[32:274]
        if n < 6:
            check(page == want[n], data.hex(), n)
        else:
            for s, t in enumerate(page):
                d = want[0][s]
                if d <= 1:
                    check(t == 0, 'terminal', s)
                else:
                    check(t and t in [row[s] for row in want[1:]]
                          and want[0][t] == d-1, 'hint', s, t)
    check(len(costs) == 1, "page-dependent cost", costs)
    return spent


def main():
    check(PROGRAM == image(), 'stale program')
    check(export().encode() == (HERE/'Tidebird.html').read_bytes(), 'stale player')
    print('image', len(PROGRAM), hashlib.sha256(PROGRAM).hexdigest())
    for name, _, rows in CHARTS:
        data, start = pack(rows)
        steps = trial(data, True)
        d = oracle(data)[0][0][start]
        check(d > 1, name)
        print(name, 'par', d-1, 'steps', steps)
    # Exhaust the five free cells of a 2 x 3 window with one corner beacon.
    for terrain in itertools.product(range(4), repeat=5):
        tiles = bytearray(121)
        tiles[12:15] = bytes([3, *terrain[:2]])
        tiles[23:26] = bytes(terrain[2:])
        trial(bytes(tiles)+bytes([12]))
    rng = random.Random(761)
    for i in range(256):
        tiles = bytearray(121)
        inside = [y*11+x for y in range(1,10) for x in range(1,10)]
        for j in inside:
            tiles[j] = rng.randrange(4)
        b = rng.choice(inside)
        tiles[b] = 3
        trial(bytes(tiles)+bytes([b]), i < 12)
    full = bytes(3 if i in inside else 0 for i in range(121))+bytes([108])
    steps = trial(full, True)
    check(oracle(full)[1] == 162)
    print('1024 small, 256 seeded, open board', steps, 'steps')
    payload = full+bytes([6])
    for budget in [0, 1, steps-1200, steps-4, steps-1, steps]:
        result = ENGINE.run(PROGRAM, payload, budget)
        check(result == blocks.run(PROGRAM, payload, budget).encode(), budget)
        if budget < steps:
            check(result[:4] == bytes([32,0,0,0]) and result[12:24] == bytes(12)
                  and result[32:] == bytes(256), 'partial output', budget)
    for i, v in [(j, 1) for j in range(121) if j not in inside]+[
            (12,4),(108,1),(108,2),(108,0),(121,121),(121,255),(122,7),(122,255)]:
        bad = bytearray(payload)
        bad[i] = v
        result = ENGINE.run(PROGRAM, bytes(bad))
        check(result == blocks.run(PROGRAM, bytes(bad)).encode()
              and result[0] == 37 and result[32:] == bytes(256), i, v)
    check(ENGINE.run(PROGRAM, payload[:-1])[0] == 12)
    # A legal but wrong image: fly south when north was requested.
    mutant = PROGRAM.replace(bytes([0x11,12,9,2]), bytes([0x10,12,9,2]), 1)
    result = ENGINE.run(mutant, full+b'\x01')
    check(result[0] == 0 and result[32:274] != oracle(full)[0][1], 'mutant escaped')
    print('6 budgets, 48 malformed charts, 1 bad length, 1 live mutant detected')


if __name__ == '__main__':
    main()
