"""Single-bit damage to the evaluator image. Every survivor must be one already explained."""
import argparse
import json
import struct
import sys
import meta

# Cell and field of each mutant with no observable effect. See examples/meta/README.md.
EXPLAINED = [[16, 1], [22, 1], [25, 1], [28, 1], [31, 1], [34, 1], [37, 1], [40, 1], [43, 1],
             [46, 1], [52, 1], [90, 1], [133, 1], [205, 4], [222, 3], [257, 2], [298, 3],
             [312, 1], [408, 1]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--random", type=int, default=20000)
    args = ap.parse_args()
    meta.check()
    buf = meta.evaluator()
    run = meta.engines()["compact"]
    seen = {}
    for guest, data, budget in meta.corpus(args.seed, args.random):
        seen.setdefault(meta.envelope(guest, data, budget), meta.reply(guest, data, budget))
    rows = list(seen.items())
    bound = struct.unpack_from("<I", run(buf, rows[0][0]), 24)[0]
    bad = list(meta.refusals())
    total = 0
    survivors = []
    # The lowest bit of each operand byte and of the immediate, in every cell.
    for i in range((len(buf)-16)//8):
        for f in (1, 2, 3, 4):
            at = 16 + 8*i + f
            mutant = buf[:at] + bytes([buf[at] ^ 1]) + buf[at+1:]
            total += 1
            for n, (request, want) in enumerate(rows):
                got = run(mutant, request)
                if not meta.agrees(got, want, bound):
                    # Move the witness forward. Later mutants usually fall to recent ones.
                    rows.insert(0, rows.pop(n))
                    break
            else:
                if not all(meta.refused(run(mutant, request), bound) for request in bad):
                    continue
                survivors.append([i, f, buf[16+8*i:24+8*i].hex()])
    if [row[:2] for row in survivors] != EXPLAINED:
        raise ValueError("unexplained survivor", survivors)
    print(json.dumps(dict(requests=len(rows), mutants=total, exposed=total-len(survivors),
                          explained=len(survivors))))


if __name__ == "__main__":
    sys.exit(main())
