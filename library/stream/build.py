"""Deterministic generator for the Emperor stream consumer.

    python library/stream/build.py          write tally.emp, tally_fast.emp, manifest.json
    python library/stream/build.py --check  regenerate in memory and compare with disk

The leaves are NOT regenerated here. Their bytes are read from the frozen
pilot images at the positions library/manifest.json gives, and their digests
are checked. Everything else is literal (op, x, y, z, k) cells.
No dependency on tools/. Same result with and without -O.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PILOT = HERE.parent
MAGIC = bytes.fromhex("a743521a")
S = 1024            # scratch offset of the copied request (state and header)
STATE = ("count", "sum", "max", "total", "crc", "status", "overflow", "carry_len")
AT = {name: 8 * i for i, name in enumerate(STATE)}
AT.update(carry=64, n=80, final=88, data=96)
LIMIT = (("status", 4), ("overflow", 2), ("carry_len", 10), ("n", 161),
         ("final", 2), ("crc", 1 << 32))


def pilot_leaves():
    man = json.loads((PILOT / "manifest.json").read_text())
    out = {}
    for name, m in man["leaves"].items():
        raw = (PILOT / m["harness"]).read_bytes()[m["at"]:m["at"] + 8 * m["cells"]]
        if hashlib.sha256(raw).hexdigest() != m["sha256"]:
            raise ValueError("pilot leaf %s does not match its digest" % name)
        out[name] = raw
    return out, man


def cost_depth(cells):
    stack, cost, depth = [], 0, 0
    for op, x, y, z, k in cells:
        if op in (0x30, 0x33):
            stack.append([op, k, cost, None])
            depth = max(depth, len(stack))
            cost = 0
        elif op == 0x31:
            stack[-1][3] = cost
            cost = 0
        elif op == 0x32:
            kind, k, outer, first = stack.pop()
            cost = (outer + 2 + max(cost, first or 0) if kind == 0x30
                    else outer + 1 + k * (cost + 1))
        else:
            cost += 1
    if stack:
        raise ValueError("unbalanced blocks")
    return cost, depth


class Img:
    def __init__(self, leaves):
        self.leaves, self.raw, self.splices, self.marks = leaves, b"", [], {}

    def c(self, *cells):
        self.raw += b"".join(struct.pack("<BBBBI", *(tuple(c) + (0,) * (5 - len(c))))
                             for c in cells)

    def leaf(self, name):
        self.splices.append([name, 16 + len(self.raw)])
        self.raw += self.leaves[name]

    def mark(self, name):
        self.marks[name] = 16 + len(self.raw)


def tally(leaves, fast):
    """Profile 1, L = 256, O = 80. Value: status. See README for the contract.

    Across leaves: r8 pos, r9 carry_len then fill, r10 n then count, r11 sum,
    r12 max, r13 overflow, r14 status, b4 running.
    """
    m = Img(leaves)
    m.c((0x01, 0, 0, 0, 0), (0x01, 1, 0, 0, S), (0x01, 2, 0, 0, 96))
    m.leaf("load")                              # request header -> scratch[S..S+96)
    for (name, limit), reg in zip(LIMIT, (14, 13, 9, 10, 0, 0)):
        m.c((0x01, 1, 0, 0, S + AT[name]), (0x41, reg, 1))
        if limit > 0xFFFFFFFF:
            m.c((0x01, 2, 0, 0, 0), (0x03, 2, 2, 0, limit >> 32))
        else:
            m.c((0x01, 2, 0, 0, limit))
        m.c((0x21, 4, reg, 2))
        m.mark("require_" + name)
        m.c((0x23, 4))                          # REQUIRE field < limit
    m.c((0x01, 2, 0, 0, 0),
        (0x20, 4, 14, 2),                       # b4 = status == 0 = running
        (0x30, 4),                              # IF running
        (0x01, 0, 0, 0, AT["carry"]), (0x01, 1, 0, 0, 0), (0x02, 2, 9))
    m.leaf("load")                              #   carry -> scratch[0..carry_len)
    m.c((0x01, 0, 0, 0, AT["data"]), (0x02, 1, 9), (0x02, 2, 10))
    m.leaf("load")                              #   data -> scratch[carry_len..fill)
    m.c((0x10, 9, 9, 10),                       #   r9 = fill
        (0x01, 8, 0, 0, 0),                     #   r8 = pos
        (0x01, 1, 0, 0, S + AT["count"]), (0x41, 10, 1),
        (0x01, 1, 0, 0, S + AT["sum"]), (0x41, 11, 1),
        (0x01, 1, 0, 0, S + AT["max"]), (0x41, 12, 1),
        (0x33, 0, 9, 0, 169),                   #   REPEAT fill (a record is >= 1 byte)
        (0x30, 4))                              #     IF running
    if fast:
        m.c((0x21, 5, 8, 9),                    #       b5 = pos < fill
            (0x21, 6, 8, 8),                    #       b6 = false
            (0x30, 5),
            (0x40, 0, 8),                       #         r0 = byte at pos
            (0x01, 3, 0, 0, 0x80),
            (0x21, 6, 0, 3),                    #         b6 = one-byte varint
            (0x32, 0),
            (0x30, 6),                          #       IF one byte
            (0x01, 3, 0, 0, 1),
            (0x10, 1, 8, 3),                    #         next = pos + 1
            (0x01, 2, 0, 0, 0),                 #         status 0, value already in r0
            (0x31,),                            #       ELSE the general leaf
            (0x02, 0, 8), (0x02, 1, 9))
        m.leaf("varint_get")
        m.c((0x32, 0),)
    else:
        m.c((0x02, 0, 8), (0x02, 1, 9))
        m.leaf("varint_get")                    #       r0 value, r1 next, r2 status
    m.c((0x01, 3, 0, 0, 0),
        (0x20, 5, 2, 3),
        (0x30, 5),                              #       IF a whole record
        (0x02, 8, 1),                           #         pos = next
        (0x01, 3, 0, 0, 1), (0x10, 10, 10, 3),  #         count += 1
        (0x21, 6, 12, 0), (0x22, 12, 0, 6),     #         max
        (0x02, 1, 0), (0x02, 0, 11))
    m.leaf("sat_add")
    m.c((0x02, 11, 0),                          #         sum, saturating
        (0x16, 13, 13, 1),                      #         overflow is sticky
        (0x31,),                                #       ELSE stop
        (0x21, 4, 3, 3),                        #         running = false
        (0x01, 3, 0, 0, 2), (0x20, 6, 2, 3),
        (0x22, 14, 3, 6),                       #         malformed: status 2
        (0x32, 0),
        (0x32, 0),
        (0x32, 1),                              #   END REPEAT
        (0x01, 1, 0, 0, S + AT["crc"]), (0x41, 2, 1),
        (0x01, 0, 0, 0, 0), (0x02, 1, 8))
    m.leaf("crc32")                             #   over the consumed bytes only
    m.c((0x01, 1, 0, 0, S + AT["crc"]), (0x43, 0, 1),
        (0x01, 1, 0, 0, S + AT["total"]), (0x41, 2, 1), (0x10, 2, 2, 8), (0x43, 2, 1),
        (0x01, 1, 0, 0, S + AT["count"]), (0x43, 10, 1),
        (0x01, 1, 0, 0, S + AT["sum"]), (0x43, 11, 1),
        (0x01, 1, 0, 0, S + AT["max"]), (0x43, 12, 1),
        (0x01, 1, 0, 0, S + AT["overflow"]), (0x43, 13, 1),
        (0x11, 15, 9, 8),                       #   r15 = leftover = fill - pos
        (0x01, 2, 0, 0, 0),
        (0x20, 5, 14, 2),
        (0x30, 5),                              #   IF still status 0
        (0x01, 1, 0, 0, S + AT["final"]), (0x41, 4, 1),
        (0x01, 3, 0, 0, 1), (0x20, 6, 4, 3),
        (0x30, 6),                              #     IF final
        (0x01, 14, 0, 0, 3),                    #       truncated: status 3
        (0x20, 7, 15, 2),
        (0x22, 14, 3, 7),                       #       nothing left: status 1
        (0x32, 0),
        (0x32, 0),
        (0x20, 5, 14, 2),
        (0x01, 9, 0, 0, 0),
        (0x22, 9, 15, 5),                       #   carry only while status 0
        (0x01, 1, 0, 0, S + AT["status"]), (0x43, 14, 1),
        (0x01, 1, 0, 0, S + AT["carry_len"]), (0x43, 9, 1),
        (0x31,),                                # ELSE terminal state: pass through
        (0x01, 8, 0, 0, S + AT["carry"]),
        (0x32, 0),
        (0x01, 0, 0, 0, S), (0x01, 1, 0, 0, 0), (0x01, 2, 0, 0, 64))
    m.leaf("emit")                              # eight state words
    m.c((0x02, 0, 8), (0x01, 1, 0, 0, 64), (0x02, 2, 9))
    m.leaf("emit")                              # carry bytes, zero padded by default
    m.c((0x00, 14),)
    return m


def build():
    leaves, pilot = pilot_leaves()
    files = {}
    manifest = {"pilot_manifest_sha256": hashlib.sha256(
        (PILOT / "manifest.json").read_bytes()).hexdigest(), "images": {}}
    for path, fast in (("tally.emp", False), ("tally_fast.emp", True)):
        m = tally(leaves, fast)
        cells = list(struct.iter_unpack("<BBBBI", m.raw))
        data = struct.pack("<4sBBHHHHH", MAGIC, 1, 1, 0, len(cells), 256, 80, 0) + m.raw
        cost, depth = cost_depth(cells)
        files[path] = data
        manifest["images"][path] = {
            "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            "profile": 1, "input": 256, "output": 80, "cells": len(cells),
            "glue_cells": len(cells) - sum(len(leaves[n]) // 8 for n, _ in m.splices),
            "W": cost, "depth": depth, "splices": m.splices, "marks": m.marks,
        }
    files["manifest.json"] = (json.dumps(manifest, indent=1, sort_keys=True)
                              + "\n").encode()
    return files


def main():
    files = build()
    if "--check" in sys.argv[1:]:
        bad = [p for p, d in files.items()
               if not (HERE / p).is_file() or (HERE / p).read_bytes() != d]
        print("reproducible: %d files identical" % len(files) if not bad
              else "DIFFERENT: %s" % bad)
        return 1 if bad else 0
    for path, data in files.items():
        (HERE / path).write_bytes(data)
    print("wrote %d files" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
