"""exp5: are the CLAIMS right? A proof against a mistranscribed spec is worthless.

Evaluates the z3 spec transcriptions used by emperor_symcheck3.py on concrete
values and compares them with the independent oracle model.py:
  header_model  vs  model.decode on images with mutated headers and lengths
  cell_model    vs  model.decode on two- and three-cell images, every opcode
                    byte, final and nonfinal position, boundary field values
This is a sample comparison of two readings of spec/0.md. Both readings share
the spec text; agreement does not show the spec says what is wanted.
usage: python emperor_spec_crosscheck.py [seed]   writes results/crosscheck_seedN.json"""
import json, os, random, struct, sys
import z3
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import model                              # noqa: E402
import emperor_symcheck3 as E             # noqa: E402

BV = z3.BitVecVal


def val(t):
    t = z3.simplify(t)
    assert z3.is_bv_value(t), t
    return t.as_long()


def header_cases(rng, n):
    good = struct.pack("<4sBBHHHHH", model.MAGIC, 1, 0, 0, 2, 0, 0, 0)
    body = struct.pack("<BBBBI", 1, 0, 0, 0, 7) + bytes(8)
    for _ in range(n):
        h = bytearray(good)
        for _ in range(rng.choice([0, 1, 1, 2, 3])):
            j = rng.randrange(16)
            h[j] = rng.choice([0, 1, 2, 4, 0xff, rng.randrange(256)])
        ncells = struct.unpack_from("<H", h, 8)[0]
        cells = body if ncells == 2 else (struct.pack("<BBBBI", 1, 0, 0, 0, 7) * max(ncells - 1, 0)
                                          + bytes(8))[:8 * 1024]
        img = bytes(h) + cells
        cut = rng.choice([len(img)] * 4 + [0, 15, 16, len(img) - 1, len(img) + 8, 8208, 8209])
        img = (img + bytes(8300))[:cut]
        yield img


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    rng = random.Random(seed)
    res = {"seed": seed, "header": {"cases": 0, "mismatch": 0, "by_code": {}},
           "cell": {"cases": 0, "mismatch": 0, "by_code": {}}}
    for img in header_cases(rng, 4000):
        h = (img + bytes(16))[:16]
        magic, ver, prof, flags, N, L, O, pad = struct.unpack("<IBBHHHHH", h)
        mc, mo = E.header_model(BV(len(img), 32), BV(magic, 32), BV(ver, 8), BV(prof, 8),
                                BV(flags, 16), BV(N, 16), BV(L, 16), BV(O, 16), BV(pad, 16))
        mc, mo = val(mc), val(mo)
        r = model.decode(img)
        oc = (r.status, r.offset) if isinstance(r, model.Result) and r.status <= 8 else (0, 0)
        res["header"]["cases"] += 1
        res["header"]["mismatch"] += (mc, mo) != oc
        res["header"]["by_code"][str(mc)] = res["header"]["by_code"].get(str(mc), 0) + 1
    edge = [0, 1, 7, 8, 15, 16, 17, 128, 255]
    for op in range(256):
        for last in (False, True):
            for _ in range(40):
                x, y, z = (rng.choice(edge) if rng.random() < .6 else 0 for _ in range(3))
                k = rng.choice([0, 0, 1, 2**31, 2**32 - 1])
                cell = struct.pack("<BBBBI", op, x, y, z, k)
                cells = [struct.pack("<BBBBI", 1, 0, 0, 0, 0), cell]
                if not last: cells.append(bytes(8))
                img = model.HDR.pack(model.MAGIC, 1, 0, 0, len(cells), 0, 0, 0) + b"".join(cells)
                mc, mf = E.cell_model(op, BV(x, 8), BV(y, 8), BV(z, 8), BV(k, 32), z3.BoolVal(last))
                mc, mf = val(mc), val(mf)
                r = model.decode(img)
                if isinstance(r, model.Result) and r.offset >= 24 and r.offset < 32:
                    oc = (r.status, r.offset - 24)
                elif isinstance(r, model.Result):
                    oc = ("later", r.status, r.offset)     # failure in the filler cell
                else:
                    oc = (0, 0)
                if oc[0] == "later":
                    # the cell under test passed; only its own verdict is compared
                    oc = (0, 0)
                res["cell"]["cases"] += 1
                res["cell"]["mismatch"] += (mc, mf) != oc
                res["cell"]["by_code"][str(mc)] = res["cell"]["by_code"].get(str(mc), 0) + 1
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "crosscheck_seed%d.json" % seed), "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    for part in ("header", "cell"):
        print(part, "cases", res[part]["cases"], "mismatch", res[part]["mismatch"],
              "by model code", dict(sorted(res[part]["by_code"].items())))
    return 1 if res["header"]["mismatch"] or res["cell"]["mismatch"] else 0


if __name__ == "__main__":
    sys.exit(main())
