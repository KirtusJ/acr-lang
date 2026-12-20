"""Test-case generation shared by the experiments. A case is
(image, data, budget, len_image_override, len_input_override)."""
import os, struct, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import model

HDR = bytes.fromhex("a743521a0100")
EDGE = [0, 1, 2, 7, 8, 63, 64, 65, 255, 256, 2**31, 2**32 - 1, 2**32, 2**63 - 1,
        2**63, 2**64 - 2, 2**64 - 1]
R3 = list(range(0x10, 0x1a))


def image(cells, length=0):
    return model.Body(length, tuple(cells)).encode()


def load(reg, v):
    """Cells that set register reg to the 64-bit value v."""
    out = [(1, reg, 0, 0, v & 0xFFFFFFFF)]
    if v >> 32:
        out.append((3, reg, reg, 0, v >> 32))
    return out


def rand_cell(rng):
    op = rng.choice([1, 2, 3, 4, 5] + R3 * 2 + [0x20, 0x21, 0x22, 0x23])
    r = lambda: rng.randrange(16) if rng.random() < .5 else rng.randrange(4)
    b = lambda: rng.randrange(8) if rng.random() < .3 else rng.randrange(2)
    if op == 1: return (1, r(), 0, 0, rng.choice(EDGE) & 0xFFFFFFFF if rng.random() < .7 else rng.getrandbits(32))
    if op == 3: return (3, r(), r(), 0, rng.choice([0, 1, 2**31, 2**32 - 1, rng.getrandbits(32)]))
    if op in (2, 4, 5): return (op, r(), r(), 0, 0)
    if op in R3: return (op, r(), r(), r(), 0)
    if op in (0x20, 0x21): return (op, b(), r(), r(), 0)
    if op == 0x22: return (op, r(), r(), b(), 0)
    return (0x23, b(), 0, 0, 0)


def rand_program(rng, maxn=40):
    n = rng.choice([1, 2, 3, rng.randrange(1, maxn), rng.randrange(1, maxn)])
    L = rng.choice([0, 0, 1, 7, 8, 9, 16, 255, 256, rng.randrange(257)])
    cells = []
    for reg in range(rng.randrange(5)):
        cells += load(reg, rng.choice(EDGE))
    while len(cells) < n - 1:
        cells.append(rand_cell(rng))
    cells = cells[:max(n - 1, 0)] + [(0, rng.randrange(16), 0, 0, 0)]
    data = rng.randbytes(L)
    budget = rng.choice([1048576, 1048576, len(cells), len(cells) - 1, 0, 1,
                         rng.randrange(len(cells) + 2), 1048577, 2**32 - 1])
    return image(cells, L), data, budget, None, None


def mutate(rng, case):
    img, data, budget, li, ld = case
    b = bytearray(img)
    m = rng.randrange(10)
    if m <= 3:   # byte replace, biased to interesting values
        for _ in range(rng.choice([1, 1, 2])):
            i = rng.randrange(len(b))
            b[i] = rng.choice([0, 1, 7, 8, 15, 16, 0x23, 0x24, 0x3f, 0x40, 0x80, 0xff,
                               rng.randrange(256)])
    elif m == 4:  # bit flip
        i = rng.randrange(len(b) * 8); b[i >> 3] ^= 1 << (i & 7)
    elif m == 5:  # truncate or extend
        if rng.random() < .5 and len(b) > 1: del b[rng.randrange(len(b)):]
        else: b += rng.randbytes(rng.choice([1, 7, 8, 9]))
    elif m == 6:  # lying image length
        li = rng.choice([0, 15, 16, 8208, 8209, 2**32 - 1, len(b) + 8, len(b) - 8 & 0xFFFFFFFF])
    elif m == 7:  # input length mismatch
        ld = rng.choice([0, 1, 255, 256, 257, 2**32 - 1, len(data) + 1])
    elif m == 8:  # move the return / duplicate cells
        if len(b) >= 32:
            i = 16 + 8 * rng.randrange((len(b) - 16) // 8)
            j = 16 + 8 * rng.randrange((len(b) - 16) // 8)
            b[i:i + 8] = b[j:j + 8]
    else:  # header field
        i = rng.randrange(16); b[i] = rng.choice([0, 1, 4, 0xff, rng.randrange(256)])
    return bytes(b), data, budget, li, ld


FILL = 0xA5   # harness fill for mailbox bytes the case does not set


def expect(case):
    """Oracle result for a transported case. The declared lengths select the
    image and input from mailbox storage, which holds FILL where the case
    supplied no bytes. A declared input length above 256 can only ever be
    compared with L <= 256, so a 257-byte surrogate is exact for the model."""
    img, data, budget, li, ld = case
    li = len(img) if li is None else li
    ld = len(data) if ld is None else ld
    if li > 8208:
        return model.Result(1, 0)
    mimg = (img[:8208] + bytes([FILL]) * 8208)[:li]
    mdata = bytes(257) if ld > 256 else (data[:256] + bytes([FILL]) * 256)[:ld]
    return model.run(mimg, mdata, budget)


def peers():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "..", "peer.json")) as f:
        rows = json.load(f)
    out = []
    for name, img, data, budget, exp in rows:
        out.append((name, (bytes.fromhex(img), bytes.fromhex(data), budget, None, None), exp))
    return out
