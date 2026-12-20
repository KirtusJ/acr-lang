"""Fault amplification, emulation only.
A. Validator removed (f* builds): what does each executor do on images the
   validator would have rejected?  Counts contract breaches by kind.
B. Kernel mutation: flip one bit of a complete kernel binary and ask whether
   the differential suite notices. Survivors measure the suite's blind spots.
Writes results/fault.json. usage: python fault.py [A cases] [B mutants] [seed]"""
import json, os, random, struct, sys
import build, gen, test_diff
from harness import Kernel

HERE = os.path.dirname(os.path.abspath(__file__))


def kinds(problems):
    out = set()
    for p in problems:
        if p.startswith("memory access"): out.add("access outside mailbox/stack/code")
        elif p.startswith("emulation error"): out.add("emulator fault")
        else: out.add(p)
    return out


def part_a(n, rng):
    cases = []
    for _ in range(n):
        base = gen.rand_program(rng)
        r = rng.random()
        if r < .4:      # rejected mutants of a valid program
            for _ in range(20):
                c = gen.mutate(rng, base)
                if 1 <= gen.expect(c).status < 32:
                    break
            cases.append(("rejected mutant", c))
        elif r < .7:    # random cells under a valid header, no return guaranteed
            cnt = rng.randrange(1, 64)
            img = bytes.fromhex("a743521a01000000") + struct.pack("<HHHH", cnt, 0, 0, 0) \
                + rng.randbytes(8 * cnt)
            cases.append(("random cells", (img, b"", rng.choice([1048576, cnt, 5]), None, None)))
        elif r < .85:   # pure noise, including the header
            img = rng.randbytes(rng.choice([16, 64, 512, 8208]))
            cases.append(("noise", (img, rng.randbytes(8), rng.choice([1048576, 2**32 - 1, 9]), None, None)))
        else:           # valid, as a control
            ok = gen.expect(base).status
            cases.append(("valid control" if ok == 0 or ok >= 32 else "rejected mutant", base))
    out = {}
    for name in [c for c in build.CONFIGS if c.startswith("f")]:
        k = Kernel(name)
        tally, sites = {}, 0
        for tag, c in cases:
            img, data, budget, li, ld = c
            g = k.call(img, data, budget, len_image=li, len_input=ld, limit=200000)
            exp = gen.expect(c)
            t = tally.setdefault(tag, {"cases": 0, "clean": 0, "breach": {}, "claims_success": 0})
            t["cases"] += 1
            ks = kinds(g["problems"])
            if not ks:
                t["clean"] += 1
            for kd in ks:
                t["breach"][kd] = t["breach"].get(kd, 0) + 1
            st = struct.unpack_from("<I", g["result"])[0]
            if tag == "valid control":
                assert not ks and g["result"] == exp.encode(), (name, c)
            elif st == 0 and not ks and exp.status != 0:
                t["claims_success"] += 1   # returned status 0 for an invalid image
        out[name] = tally
        print(name)
        for tag, t in tally.items():
            print(f"   {tag:16s} cases {t['cases']:4d} clean {t['clean']:4d} "
                  f"status0-on-invalid {t['claims_success']:4d} breaches {t['breach']}")
    return out


def part_b(m, rng, names=("k0_trust_count", "k5_mask_sent_fv")):
    srng = random.Random(7)
    suite = [c for _, c, _ in gen.peers()] + srng.sample(test_diff.directed(), 400)
    for _ in range(120):
        c = gen.rand_program(srng)
        suite += [c, gen.mutate(srng, c)]
    exps = [gen.expect(c).encode() for c in suite]
    full = test_diff.directed()
    out = {}
    for name in names:
        with open(os.path.join(HERE, "bin", name + ".bin"), "rb") as f:
            code = f.read()
        with open(os.path.join(HERE, "bin", name + ".json")) as f:
            sym = json.load(f)["sym"]
        killed, late, surv = 0, 0, []
        for _ in range(m):
            bit = rng.randrange(len(code) * 8)
            mut = bytearray(code); mut[bit >> 3] ^= 1 << (bit & 7)
            k = Kernel(name, code=bytes(mut))
            dead = False
            for c, e in zip(suite, exps):
                img, data, budget, li, ld = c
                g = k.call(img, data, budget, len_image=li, len_input=ld, limit=100000)
                if g["result"] != e or g["problems"]:
                    dead = True
                    break
            if not dead:      # second stage: the full directed set
                for c in full:
                    img, data, budget, li, ld = c
                    g = k.call(img, data, budget, len_image=li, len_input=ld, limit=100000)
                    if g["result"] != gen.expect(c).encode() or g["problems"]:
                        dead = True
                        late += 1
                        break
            if dead:
                killed += 1
            else:
                off = bit >> 3
                near = max((v, s) for s, v in sym.items() if v <= off)
                surv.append({"byte": off, "bit": bit & 7, "after_symbol": near[1],
                             "delta": off - near[0]})
        out[name] = {"mutants": m, "killed": killed, "survivors": surv,
                     "killed_only_by_full_directed": late,
                     "suite_cases": len(suite), "full_directed_cases": len(full)}
        print(f"{name}: {killed}/{m} single-bit mutants detected "
              f"({late} only by the full directed set of {len(full)})")
        for s in surv:
            print("   survivor", s)
    return out


def main():
    na = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    mb = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 11
    rng = random.Random(seed)
    res = {"seed": seed}
    if na: res["validator_removed"] = part_a(na, rng)
    if mb: res["kernel_bit_flips"] = part_b(mb, rng)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    tag = "fault.json" if na and mb else ("fault_a.json" if na else "fault_b.json")
    with open(os.path.join(HERE, "results", tag), "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
