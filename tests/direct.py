"""Semantic checks for directly authored binaries. No program generator or repair."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import random
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
from native import Engine
import blocks
from model import NONE, MAX, Result

SOURCES = {
    "reserve":"7ee1a592daa78bc258f5cbd2713cd63f30c25d2b17b994d036af446332a46897",
    "credit":"f22346571af44d144746f6f5015f00b08e4edad5bc47a04bb6e9837552ef466e",
}


def program(name):
    image = (ROOT/"examples/direct"/(name+".acr")).read_bytes()
    if sha256(image).hexdigest() != SOURCES[name]:
        raise ValueError(name, "unreviewed image")
    return image


def reserve(mask):
    if mask:
        first = next(i for i in range(64) if mask >> i & 1)
        mask ^= 1<<first
    return Result(0,NONE,7,mask)


def credit(r,inc,cap):
    if r > cap:
        return Result(37,80,9)
    return Result(0,NONE,14,min(cap,r+inc))


def rows(name):
    rng = random.Random(671)
    if name == "reserve":
        for n in [*range(65536),MAX,*(1<<i for i in range(64)),*(MAX << i & MAX for i in range(64))]:
            yield struct.pack("<Q",n),reserve(n)
        for i in range(20000):
            n = rng.getrandbits(64)
            yield struct.pack("<Q",n),reserve(n)
    elif name == "credit":
        extremes = [0,1,2,3,7,255,256,1<<31,1<<32,(1<<63)-1,1<<63,MAX-2,MAX-1,MAX]
        for inputs in product(extremes, repeat=3):
            yield struct.pack("<3Q",*inputs),credit(*inputs)
        for inputs in product(range(32),repeat=3):
            yield struct.pack("<3Q",*inputs),credit(*inputs)
        for i in range(20000):
            inputs = [rng.getrandbits(64) for _ in range(3)]
            yield struct.pack("<3Q",*inputs),credit(*inputs)
    else:
        raise ValueError("unknown kernel")


def run(name, gen, engines):
    image = program(name)
    touched = {}
    digest = sha256(image)
    total = 0
    def check(data, fuel, want):
        nonlocal total
        outcome = want.encode()
        if blocks.run(image,data,fuel) != want:
            raise ValueError(name,data.hex(),fuel,"reference",blocks.run(image,data,fuel),want)
        for machine in engines:
            actual = machine.run(image,data,fuel,fill=total%256)
            if actual != outcome:
                raise ValueError(name,data.hex(),fuel,"engine")
        touched[want.status] = touched.get(want.status,0)+1
        digest.update(struct.pack("<II",len(data),fuel)+data+outcome)
        total += 1
    for i,(data,want) in enumerate(gen):
        check(data,want.spent,want)
        if i % 73 == 0:
            for budget in range(want.spent):
                check(data,budget,Result(32,16+budget*8,budget))
            check(data[:-1],0,Result(12,10))
            check(data+b'!',0,Result(12,10))
    return dict(count=total, statuses=touched, sha256=digest.hexdigest())


if __name__ == "__main__":
    drivers = [Engine(),Engine(True),Engine(compact=True)]
    print(json.dumps({k:run(k,rows(k),drivers) for k in SOURCES}))
