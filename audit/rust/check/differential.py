"""Bounded differential tests of the compiled decode routines under emulation.

Part A isolates the two routines. Their source text is taken from
reference/lib.rs and audit/rust/lib.rs, compiled together, and called on every
slice length from 0 to 40 at ordinary and extreme program counters, with the
slice placed directly against an unmapped page on either side. Outcomes
(fields or panic) are compared with each other and with an independent
statement of the intended function. Two arithmetic modes are built.

Part B compares whole evaluators on a bounded request set: the recorded
library vectors, every shipped image, truncated and maximal images, images
embedded between misleading neighbour bytes, and seeded single-byte
mutations. Every reply is compared across builds and with tools/blocks.py.
Every read of the image area must fall inside the slice passed to the call.

This is a check of one changed routine. It is not a conformance suite.
Writes audit/rust/evidence/differential.json.
"""
import json
import random
import struct
import sys

from common import (ROOT, BUILD, EVIDENCE, CAP, HISTORICAL, PROPOSED, RESULT, Machine, blocks,
                    build_evaluator, cell, digest, extract, image, link, rustc)

W = 1 << 64
ITEMS = [r"^const HEADER_SIZE: usize = \d+;\n", r"^const CELL_SIZE: usize = \d+;\n",
         r"^#\[derive\(Clone, Copy\)\]\nstruct Cell \{.*?^\}\n", r"^fn read_u32\(.*?^\}\n",
         r"^fn cell_offset\(.*?^\}\n", r"^fn decode\(.*?^\}\n"]
TAIL = """
    pub fn fields(image: &[u8], pc: usize) -> [u64; 5] {
        let c = decode(image, pc);
        [c.op as u64, c.x as u64, c.y as u64, c.z as u64, c.k as u64]
    }
"""
ENTRY = """
use core::panic::PanicInfo;

#[panic_handler]
fn test_panic(_: &PanicInfo) -> ! {
    loop {}
}

#[no_mangle]
pub unsafe extern "C" fn decode_old(p: *const u8, n: usize, pc: usize, out: *mut [u64; 5]) {
    unsafe { *out = old::fields(core::slice::from_raw_parts(p, n), pc) };
}

#[no_mangle]
pub unsafe extern "C" fn decode_new(p: *const u8, n: usize, pc: usize, out: *mut [u64; 5]) {
    unsafe { *out = new::fields(core::slice::from_raw_parts(p, n), pc) };
}
"""


def unit_source():
    parts = ["#![no_std]\n#![allow(dead_code)]\n"]
    for name, path in (("old", HISTORICAL), ("new", PROPOSED)):
        text = path.read_text(encoding="utf8")
        body = "".join(extract(text, p) for p in ITEMS)
        parts.append(f"mod {name} {{\n{body}{TAIL}}}\n")
    return "".join(parts) + ENTRY


def build_unit(tag, flags):
    out = BUILD / ("unit_" + tag)
    out.mkdir(parents=True, exist_ok=True)
    src = out / "unit.rs"
    src.write_text(unit_source(), encoding="utf8", newline="\n")
    lib = out / "libunit.a"
    rustc(*flags, "--crate-name", "unit", "--crate-type=staticlib", str(src), "-o", str(lib))
    elf = out / "unit.elf"
    link(lib, "decode_old", elf, keep=("decode_new",))
    return elf


def intended(data, pc, checked):
    """The function both routines are meant to compute, stated directly."""
    at = 16 + 8 * pc
    if at >= W:
        if checked:
            return "panic"
        at %= W
    if at + 8 > len(data):
        return "panic"
    c = data[at:at + 8]
    return (c[0], c[1], c[2], c[3], int.from_bytes(c[4:], "little"))


def part_a():
    pcs = [0, 1, 2, 3, 4, 5, (1 << 61) - 3, (1 << 61) - 2, (1 << 61) - 1, 1 << 61, (1 << 61) + 1,
           (1 << 61) + 2, 1 << 60, (1 << 63) - 1, 1 << 63, W - 3, W - 2, W - 1, (W - 16) // 8 + 1]
    report = {}
    for tag, flags, checked in (("wrapping", ["-C", "opt-level=3"], False),
                                ("checked", ["-C", "opt-level=1", "-C", "overflow-checks=on"], True)):
        m = Machine(build_unit(tag, flags))
        cases = panics = 0
        for n in range(41):
            data = bytes((37 * i + 11) & 255 for i in range(n))
            for where in ("end", "start"):
                for pc in pcs:
                    want = intended(data, pc, checked)
                    got = []
                    for symbol in ("decode_old", "decode_new"):
                        addr = m.place(data, where)
                        m.cpu.mem_write(RESULT, bytes(40))
                        m.call(symbol, (addr, n, pc, RESULT))
                        if m.fault:
                            raise RuntimeError(f"{symbol} faulted: len {n} pc {pc} {where} {m.fault}")
                        if m.outside:
                            raise RuntimeError(f"{symbol} read outside the slice: len {n} pc {pc} {m.outside}")
                        got.append("panic" if m.panicked else struct.unpack("<5Q", bytes(m.cpu.mem_read(RESULT, 40))))
                    if not got[0] == got[1] == want:
                        raise RuntimeError(f"decode differs: len {n} pc {pc} {where} {got} {want}")
                    cases += 1
                    panics += want == "panic"
        report[tag] = dict(cases=cases, panics=panics, returns=cases - panics)
        print("part A", tag, report[tag], flush=True)
    return report


def vectors():
    for rel in ("library/vectors.json", "library/stream/vectors.json"):
        doc = json.loads((ROOT / rel).read_bytes())
        base = (ROOT / rel).parent
        for key, items in doc.items():
            img = (base / key).read_bytes()
            for it in items:
                yield img, bytes.fromhex(it["input"]), it["budget"]


def shipped():
    return [p.read_bytes() for folder in ("examples", "library") for p in sorted((ROOT / folder).rglob("*.emp"))]


def edge_requests():
    """(image, input, budget, placement, before, after)"""
    ret = cell(0)
    small = image([cell(1, k=42), cell(2, 1, 0), ret], 0)
    for n in range(41):                                   # every truncation, including mid-cell
        for where in ("end", "start"):
            yield small[:n], b"", CAP, where, b"", b""
    full = image([cell(1, k=7)] * 1023 + [ret], 0)
    loop = image([cell(1, 1, k=3), cell(0x33, 0, 1, 0, 3)] + [cell(0x30), cell(0x31), cell(0x32)] * 340
                 + [cell(0x32, 1), ret], 1)
    bad_last = image([cell(1)] * 1023 + [cell(0, 16)], 1)
    for img in (full, loop, bad_last, full + bytes(1), full + ret, full[:-1], full[:-8]):
        for where in ("end", "start"):
            for budget in (0, 1, 1023, CAP):
                yield img, b"", budget, where, b"", b""
    # A valid image between bytes that would change the answer if they were read.
    head = image([ret], 0)[:16]
    for img in shipped():
        size = int.from_bytes(img[10:12], "little")
        for budget in (0, CAP):
            yield img, bytes(size), budget, "middle", head + cell(1, k=9) * 4, cell(1, 3, k=5) + ret * 4
            yield img, bytes(size), budget, "end", b"", b""
    rng = random.Random(20261219)
    for rel in ("examples/sort16.emp", "examples/schedule/pool.emp", "examples/source/c32.emp",
                "library/lib/frame_dec.emp", "library/stream/tally.emp"):
        img = (ROOT / rel).read_bytes()
        size = int.from_bytes(img[10:12], "little")
        for _ in range(200):
            i = rng.randrange(len(img))
            mutant = img[:i] + bytes([img[i] ^ (1 << rng.randrange(8))]) + img[i + 1:]
            data = bytes(int.from_bytes(mutant[10:12], "little")) if rng.random() < 0.8 else bytes(size)
            yield mutant, data, 5000, rng.choice(("end", "start")), b"", b""


def part_b():
    builds = {"historical O3": build_evaluator("historical", "3"),
              "proposed O3": build_evaluator("proposed", "3"),
              "proposed Os": build_evaluator("proposed", "s"),
              "proposed O1 overflow checks": build_evaluator("proposed", "1", ("-C", "overflow-checks=on"))}
    machines = {k: Machine(v) for k, v in builds.items()}
    report = dict(builds={k: digest(v.read_bytes()) for k, v in builds.items()})
    seen = {}

    def one(names, img, data, budget, where="end", before=b"", after=b""):
        want = blocks.run(img, data, budget).encode()
        for name in names:
            m = machines[name]
            status, reply = m.evaluate(img, data, budget, where, before, after)
            if status != "ok":
                raise RuntimeError(f"{name}: {status} {reply!r} on image {digest(img)[:12]} len {len(img)}")
            if reply != want:
                raise RuntimeError(f"{name}: reply differs from the oracle on image {digest(img)[:12]}")
            if m.outside:
                raise RuntimeError(f"{name}: read outside the slice {m.outside[:3]}")
        seen[want[0]] = seen.get(want[0], 0) + 1

    n = 0
    for img, data, budget in vectors():
        one(("historical O3", "proposed O3"), img, data, budget)
        n += 1
    report["library_vectors"] = n
    print("part B library vectors", n, flush=True)
    n = 0
    for img, data, budget, where, before, after in edge_requests():
        one(tuple(machines), img, data, budget, where, before, after)
        n += 1
    report["edge_requests"] = n
    report["statuses"] = {str(k): v for k, v in sorted(seen.items())}
    print("part B edge requests", n, "on", len(machines), "builds; statuses", report["statuses"], flush=True)
    # Negative control: an evaluator whose decode takes the immediate from the
    # wrong offset must disagree with the oracle on this request set.
    wrong = Machine(build_evaluator("control", "3"))
    caught = total = 0
    for img, data, budget, where, before, after in edge_requests():
        status, reply = wrong.evaluate(img, data, budget, where, before, after)
        total += 1
        caught += status != "ok" or reply != blocks.run(img, data, budget).encode()
    report["control"] = dict(requests=total, disagreements=caught)
    print("part B control disagreements", caught, "of", total, flush=True)
    if caught == 0:
        raise RuntimeError("the request set cannot detect a wrong decode routine")
    return report


def main():
    doc = dict(decode_routines=part_a(), evaluators=part_b())
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE / "differential.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii", newline="\n")


if __name__ == "__main__":
    sys.exit(main())
