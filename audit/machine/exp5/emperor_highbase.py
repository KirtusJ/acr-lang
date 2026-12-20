"""exp5: rerun every exp4 and exp5 property with the mailbox above 4 GiB.

Why: triage of accepted mutants showed that with the mailbox at 0x2000000 a
64-bit pointer operation truncated to 32 bits is invisible to the proofs.
Both earlier tools fixed the mailbox there. This script changes only the
modelled mailbox address (to 0x7f1234560000) and reruns the same properties.
The code address stays below 4 GiB, so truncation of CODE pointers is still
not exercised. exp4 is imported read-only and patched in memory, not on disk.
usage: python emperor_highbase.py      writes results/highbase.json"""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "exp4"))
sys.path.insert(0, HERE)
import symcheck2 as X4                    # noqa: E402
import emperor_symcheck3 as X5            # noqa: E402

HIGH = 0x7f1234560000
X4.MB, X4.PC = HIGH, HIGH + 1040 + 8 * 5
_orig = X4.access_ok                      # its default bounds were bound at the old address
X4.access_ok = lambda s, wlo=None, whi=None: _orig(
    s, X4.MB + 32 if wlo is None else wlo, X4.MB + 176 if whi is None else whi)
X5.MB, X5.CELLS = HIGH, HIGH + 1040


def main():
    t0 = time.time()
    items = [("x4_S", "setup", X4.prop_s, (X4.ORIG,)), ("x4_F", "no_fuel", X4.prop_f, (X4.ORIG, 0x10))]
    items += [("x4_A", "%02x" % op, X4.prop_a, (X4.ORIG, op)) for op in sorted(X4.LIMITS)]
    items += [("x4_B", "%02x" % op, X4.prop_b, (X4.ORIG, op)) for op in range(256)]
    items += [("x5_" + g, k, fn, args) for g, k, fn, args in X5.all_props(X5.ORIG)]
    res = {}
    for group, key, fn, args in items:
        v = X4.verdict if group.startswith("x4") else X5.verdict
        paths, out, ok = v(fn, *args)
        res.setdefault(group, {})[key] = {"paths": paths, "ok": ok,
                                          "not_proved": [o for o in out if o != "proved"]}
        if not ok:
            print(group, key, [o for o in out if o != "proved"][:3])
    summary = dict((g, {"instances": len(v), "ok": sum(x["ok"] for x in v.values())})
                   for g, v in res.items())
    for g in sorted(summary):
        print("%s: %d of %d instances proved" % (g, summary[g]["ok"], summary[g]["instances"]))
    res["summary"], res["mailbox_base"], res["seconds"] = summary, hex(HIGH), round(time.time() - t0)
    with open(os.path.join(HERE, "results", "highbase.json"), "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    return 0 if all(s["ok"] == s["instances"] for s in summary.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
