"""exp2: build the compact kernel, check its tables, test it, measure it.
Uses exp1's harness, generators and binaries as frozen inputs.
usage: python run.py [random programs] [seed]     writes bin/ and results/compact.json"""
import json, os, random, struct, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
E1 = os.path.join(HERE, "..", "exp1")
sys.path.insert(0, E1)
sys.path.insert(0, HERE)
import gen, test_diff, bench, fault      # noqa: E402
from harness import Kernel               # noqa: E402
from elftools.elf.elffile import ELFFile  # noqa: E402
import triage                            # noqa: E402


def build(name, skip):
    out = os.path.join(HERE, "bin")
    os.makedirs(out, exist_ok=True)
    obj = os.path.join(out, name + ".o")
    subprocess.run(["clang", "--target=x86_64-unknown-none-elf", "-c", "-x",
                    "assembler-with-cpp", "-DSKIPVAL=%d" % skip,
                    os.path.join(HERE, "kernel_c.S"), "-o", obj], check=True)
    with open(obj, "rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec.name.startswith(".rel") and sec.num_relocations():
                raise SystemExit("unexpected relocations")
        text = elf.get_section_by_name(".text").data()
        sym = dict((s.name, s["st_value"]) for s in
                   elf.get_section_by_name(".symtab").iter_symbols() if s.name)
    os.remove(obj)
    with open(os.path.join(out, name + ".bin"), "wb") as f:
        f.write(text)
    with open(os.path.join(out, name + ".json"), "w") as f:
        json.dump({"bytes": len(text), "sym": sym}, f, indent=1, sort_keys=True)
    return text, sym


def check_tables(text, sym, skip):
    """Every one of the 64 slots lands on the intended handler; the validator
    table equals the one implied by model.SHAPES."""
    jt = text[sym["jtab"]:sym["jtab_end"]]
    ok = len(jt) == 64
    at = dict((v, s) for s, v in sym.items() if s.startswith("h_") or s == "store")
    for op, b in enumerate(jt):
        h = at.get(sym["jtab"] + 2 * b)
        ok &= h is not None and (h != "h_bad") == (op in gen.model.SHAPES)
    if not skip:
        for op in range(0x24):
            lim = gen.model.SHAPES.get(op)
            got = struct.unpack_from("<Q", text, sym["vtab"] + 8 * op)[0]
            exp = 2**64 - 1 if lim is None else sum(
                ((0xff if i < 3 else 0xffffffff) & ~(l - 1)) << (8 * (i + 1))
                for i, l in enumerate(lim))
            ok &= got == exp
        ok &= sym["vtab_end"] - sym["vtab"] == 288
    return ok


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    res = {"seed": seed}
    text, sym = build("c6", 0)
    ftext, fsym = build("cf6", 1)
    res["bytes"] = {"c6": len(text), "c6_code": sym["code_end"],
                    "exp1_k6": os.path.getsize(os.path.join(E1, "bin", "k6_mask_limit_fv.bin")),
                    "exp1_k0": os.path.getsize(os.path.join(E1, "bin", "k0_trust_count.bin"))}
    print("bytes", res["bytes"])
    res["tables_ok"] = check_tables(text, sym, 0) and check_tables(ftext, fsym, 1)
    print("tables ok", res["tables_ok"])

    # differential test: exp1 directed set, exp2 killing cases, random + mutants
    rng = random.Random(seed)
    cases = [c for _, c, _ in gen.peers()] + test_diff.directed() + list(triage.KILL.values())
    for _ in range(n):
        c = gen.rand_program(rng)
        cases += [c, gen.mutate(rng, c), gen.mutate(rng, c)]
    k = Kernel("c6", code=text)
    fails = []
    for c in cases:
        img, data, budget, li, ld = c
        g = k.call(img, data, budget, len_image=li, len_input=ld)
        if g["result"] != gen.expect(c).encode() or g["problems"]:
            fails.append((struct.unpack_from("<IIIIQ", g["result"]),
                          struct.unpack_from("<IIIIQ", gen.expect(c).encode()),
                          g["problems"], img.hex()[:96], budget, li, ld))
    for i, c in enumerate(cases[::23]):
        if c[3] is None and c[4] is None:
            g = k.call(c[0], c[1], c[2], seed=i)
            if g["result"] != gen.expect(c).encode() or g["problems"]:
                fails.append(("randfill", g["problems"], c[0].hex()[:96]))
    res["diff"] = {"cases": len(cases), "failures": len(fails)}
    print("differential", res["diff"])
    for f in fails[:8]:
        print("   FAIL", f)

    # instruction counts, same workloads and method as exp1/bench.py
    res["bench"] = {}
    # fresh emulator for c6: blocks translated before the counting hook was
    # added are not instrumented
    for name, kk in (("c6", Kernel("c6", code=text)), ("exp1_k6", Kernel("k6_mask_limit_fv")),
                     ("exp1_k0", Kernel("k0_trust_count"))):
        res["bench"][name] = {}
        for w, f in bench.WORK.items():
            ia, da = f(64); ib, db = f(1024)
            va = bench.measure(kk, ia, da, 0)[0]; vb = bench.measure(kk, ib, db, 0)[0]
            ta, ja = bench.measure(kk, ia, da, 1048576); tb, jb = bench.measure(kk, ib, db, 1048576)
            r = {"validate_per_cell": (vb - va) / 960, "total_per_cell": (tb - ta) / 960,
                 "cond_branches_per_cell": (jb - ja) / 960}
            r["execute_per_cell"] = r["total_per_cell"] - r["validate_per_cell"]
            res["bench"][name][w] = r
            print("%-8s %-14s valid %5.2f exec %5.2f total %5.2f jcc %5.2f" % (
                name, w, r["validate_per_cell"], r["execute_per_cell"],
                r["total_per_cell"], r["cond_branches_per_cell"]))

    # validator removed: same generator and seed as exp1 fault.py part A
    frng = random.Random(11)
    fk = Kernel("cf6", code=ftext)
    tally = {"invalid": 0, "invalid_breach": 0, "invalid_status0": 0, "control": 0}
    for _ in range(1500):
        base = gen.rand_program(frng)
        r = frng.random()
        if r < .4:
            for _ in range(20):
                c = gen.mutate(frng, base)
                if 1 <= gen.expect(c).status < 32:
                    break
        elif r < .7:
            cnt = frng.randrange(1, 64)
            c = (bytes.fromhex("a743521a01000000") + struct.pack("<HHHH", cnt, 0, 0, 0)
                 + frng.randbytes(8 * cnt), b"", frng.choice([1048576, cnt, 5]), None, None)
        elif r < .85:
            c = (frng.randbytes(frng.choice([16, 64, 512, 8208])), frng.randbytes(8),
                 frng.choice([1048576, 2**32 - 1, 9]), None, None)
        else:
            c = base
        exp = gen.expect(c)
        g = fk.call(c[0], c[1], c[2], len_image=c[3], len_input=c[4], limit=200000)
        if exp.status == 0 or exp.status >= 32:
            tally["control"] += 1
            assert g["result"] == exp.encode() and not g["problems"]
        else:
            tally["invalid"] += 1
            tally["invalid_breach"] += bool(g["problems"])
            tally["invalid_status0"] += (not g["problems"] and
                                         struct.unpack_from("<I", g["result"])[0] == 0)
    res["validator_removed"] = tally
    print("validator removed", tally)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "compact.json"), "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    return 1 if fails or not res["tables_ok"] or tally["invalid_breach"] else 0


if __name__ == "__main__":
    sys.exit(main())
