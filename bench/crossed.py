"""Cross mailbox & code placement with identity controls on the Windows x64 harness."""
import ctypes as ct
import json
import random
from statistics import median
from paired import Engine, need, adapter, OUT, call, assembly, os, blocks, vectors, digest, time

PADS = (0, 16, 32, 48)
OFFSETS = (0, 16, 32, 48, 1024, 2032, 3056, 4080)


def bundle():
    # Two slots of each alignment in one DLL, no executable memory generation.
    cells = []
    exports = []
    for place in range(2):
        for pad in PADS:
            for name in ("extended", "compact"):
                label = f"{name}_{place}_{pad}"
                exports.append(label)
                cells.extend([".balign 4096", f".space {pad}, 0x90",
                              ".globl "+label, label+":", f'.incbin "out/{name}.bin"'])
    src = OUT/"crossed.s"
    src.write_text(".text\n"+"\n".join(cells)+"\n", encoding="ascii")
    obj = OUT/"crossed.obj"
    dll = OUT/"crossed.dll"
    assembly(str(src), "x86_64-pc-windows-msvc", obj)
    call(os.getenv("LLD","lld"), "-flavor","link","/dll","/noentry","/nodefaultlib",
         "/timestamp:0", "/out:"+str(dll), obj, *("/export:"+s for s in exports))
    lib = ct.CDLL(str(dll))
    table = {}
    for label in exports:
        name, place, pad = label.split("_")
        code = (OUT/(name+".bin")).read_bytes()
        address = ct.cast(getattr(lib, label), ct.c_void_p).value
        need(address % 4096 == int(pad), "entry alignment")
        need(ct.string_at(address, len(code)) == code, "entry mismatch")
        table[name, int(place), int(pad)] = address
    return lib, table


def run(seed, isolate):
    labels_to_run = ("BB","CC","BC","CB","BD","CD")
    if isolate:
        labels_to_run += ("BE","CE","BF","CF")
    batch = adapter()
    lib, table = bundle()
    rng = random.Random(seed)
    # Both engine implementations may receive the very same address.
    arenas = [ct.create_string_buffer(28672) for _ in range(2)]
    bases = [(ct.addressof(b)+4095+64) & -4096 for b in arenas]
    driver = Engine(True)
    records = {}
    for title, img, data in vectors():
        if title not in {"p1_1024", "early_reject", "ordered", "gcd64"}:
            continue
        expected = blocks.run(img, data)
        repeats = 96 if title == "p1_1024" else (3072 if title == "early_reject" else 512)

        def measure(address, code):
            driver.address = address
            need(driver.run(img, data) == expected.encode(), "setup")
            need(batch(address,code,4) == 4*expected.spent, "warm")
            start = time.perf_counter_ns()
            total = batch(address, code, repeats)
            elapsed = time.perf_counter_ns()-start
            need(total == repeats*expected.spent and elapsed > 0, "batch")
            need(ct.string_at(address, 288) == expected.encode(), "result bytes")
            need(ct.string_at(address+10240,6144) == bytes(6144), "workspace")
            return elapsed

        rows = []
        # B = direct validator, C = compact validator. Digit swap changes code slots. Both BC
        # orientations execute the same methods via different addresses.
        for _ in range(11):
            plan = [(kind, off, pad) for kind in labels_to_run
                    for pad in PADS for off in OFFSETS]
            rng.shuffle(plan)
            for kind, off, pad in plan:
                control = kind[1]
                second_off = (off+16) % 4096 if control in "DE" else off
                q = rng.getrandbits(1)
                # For E the mailboxes overlap. Recreate each whole request
                # before starting its clock. No concurrent access.
                pointers = [bases[q]+off, bases[1-q if control in "DF" else q]+second_off]
                labels = [kind[0], kind[0] if control in "DEF" else kind[1]]
                slots = [table["extended" if x == "B" else "compact", j, pad]
                         for j,x in enumerate(labels)]
                start = rng.getrandbits(1)
                pair = [0,0]
                for j in (start, 1-start):
                    pair[j] = measure(pointers[j],slots[j])
                rows.append([kind, pad, off, start, *pair])
        records[title] = dict(calls=repeats, samples=rows)
        show(title, rows)
    return dict(seed=seed, dll=digest(OUT/"crossed.dll"),
                columns=["pair", "code_pad", "box_offset", "first", "ns0", "ns1"],
                events=records)


def show(title, rows):
    print(title, flush=True)
    for kind in dict.fromkeys(r[0] for r in rows):
        ratios = [median(y/x for k,p,s,i,x,y in rows if k == kind and s == off)
                  for off in OFFSETS]
        print(kind, *[round(q,3) for q in ratios], flush=True)


if __name__ == "__main__":
    import sys
    number = int(sys.argv[1])
    result = run(number, "--isolate" in sys.argv)
    (OUT/f"crossed-{number}.json").write_text(json.dumps(result)+"\n", encoding="ascii", newline="\n")
