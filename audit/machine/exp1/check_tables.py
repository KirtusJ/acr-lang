"""Static checks on the built binaries, independent of emulation.
1. FASTV forbidden-bit table equals the table implied by model.SHAPES. Every
   limit is a power of two, so  v < 2**n  <=>  v & ~(2**n - 1) == 0  exactly,
   and the mask test accepts a cell iff the model accepts its fields.
2. Limit-compare table (FASTV=0) equals model.SHAPES.
3. Every dispatch slot of every build lands on a handler entry symbol; MASK
   builds have exactly 64 slots, so a 6-bit opcode cannot index outside."""
import json, os, struct, sys
import build, gen

HERE = os.path.dirname(os.path.abspath(__file__))
ok = True
for name, (mask, fuel, fastv, skip) in build.CONFIGS.items():
    with open(os.path.join(HERE, "bin", name + ".bin"), "rb") as f:
        code = f.read()
    with open(os.path.join(HERE, "bin", name + ".json")) as f:
        sym = json.load(f)["sym"]
    jt = code[sym["jtab"]:sym["jtab_end"]]
    slots = struct.unpack("<%dh" % (len(jt) // 2), jt)
    handlers = dict((v, s) for s, v in sym.items() if s.startswith("h_"))
    names = [handlers.get(sym["jtab"] + o) for o in slots]
    want = 64 if mask else 0x24 + (fuel == 2)
    good = len(slots) == want and None not in names
    for op, h in enumerate(names):
        defined = op in gen.model.SHAPES
        sentinel = fuel == 2 and op == (0x3f if mask else 0x24)
        if sentinel:
            good &= h == "h_sent"
        else:
            good &= (h != "h_bad") == defined and h != "h_sent"
    if not skip:
        vt = code[sym["vtab"]:sym["vtab_end"]]
        for op in range(0x24):
            lim = gen.model.SHAPES.get(op)
            if fastv:
                got = struct.unpack_from("<Q", vt, 8 * op)[0]
                if lim is None:
                    exp = 2**64 - 1
                else:
                    exp = sum(((0xff if i < 3 else 0xffffffff) & ~(l - 1)) << (8 * (i + 1))
                              for i, l in enumerate(lim))
            else:
                got = tuple(vt[4 * op:4 * op + 4])
                exp = (0, 0, 0, 0) if lim is None else lim[:3] + (int(lim[3] > 1),)
            good &= got == exp
        good &= len(vt) == 0x24 * (8 if fastv else 4)
    print("%-20s slots %3d tables %s" % (name, len(slots), "ok" if good else "MISMATCH"))
    ok &= good
sys.exit(0 if ok else 1)
