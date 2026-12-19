# Cell decoding in the Rust reference evaluator

This directory proposes one change to the reference evaluator in `reference/lib.rs`: a different body for the private function `decode`. The historical file is not modified. The proposed file is [`lib.rs`](lib.rs) and the change alone is [`decode.patch`](decode.patch), 14 changed lines in one hunk.

The evaluator remains `#![no_std]` and `#![forbid(unsafe_code)]`. No attribute, intrinsic, pointer cast, alignment assumption or target-specific construct is introduced. The specification is not involved: the change is internal to one implementation and has no observable effect on any result.

## Recommendation

Integrate the patch as a new revision beside the historical candidate, if the Rust evaluator is used anywhere that its speed matters, for example as a comparison implementation in long test campaigns. The change is small, it is proved equivalent to the historical routine including its failure condition, and it makes the bounds reasoning simpler than before.

If the evaluator is used only as a readable second implementation, the change is optional. The historical routine is correct. This is not a defect fix.

Two further changes that were measured are **not** recommended; see [Alternatives not taken](#alternatives-not-taken).

## The change

A cell is eight consecutive bytes at offset 16 + 8·pc. The historical routine reads them through eight separate index expressions on the whole image:

```rust
fn decode(image: &[u8], pc: usize) -> Cell {
    let at = cell_offset(pc);
    Cell {
        op: image[at],
        x: image[at + 1] as usize,
        y: image[at + 2] as usize,
        z: image[at + 3] as usize,
        k: read_u32(image, at + 4),
    }
}
```

The proposed routine selects the cell once and then indexes the selection:

```rust
fn decode(image: &[u8], pc: usize) -> Cell {
    // Select the whole cell once. The fixed length of `cell` puts every
    // index below in bounds without a further check.
    let cell = &image[cell_offset(pc)..][..CELL_SIZE];
    Cell {
        op: cell[0],
        x: cell[1] as usize,
        y: cell[2] as usize,
        z: cell[3] as usize,
        k: read_u32(cell, 4),
    }
}
```

`read_u32` is unchanged and still assembles the immediate from four individually indexed bytes with `u32::from_le_bytes`.

## Why the two routines are the same function

Write `at` for the cell offset and `len` for the image length.

1. **Same success condition.** The historical routine succeeds exactly when its largest index is in bounds, `at + 7 < len`. The proposed routine succeeds exactly when `at <= len` (taking the tail) and `len - at >= 8` (taking eight bytes of it). Both say `at + 8 <= len`.
2. **Same bytes.** Element `i` of `image[at..]` is element `at + i` of `image`. The historical indices are `at, at + 1, at + 2, at + 3` and `(at + 4) + 0..3`. These are the same eight positions in the same order.
3. **Same byte order.** The immediate is built by the same function from the same four bytes in the same order. `u32::from_le_bytes` on an explicit array defines the value arithmetically, so the result does not depend on the endianness or alignment rules of the target.
4. **No new arithmetic.** The proposed routine performs no addition after `cell_offset`. The historical routine performs seven. Step 1 therefore has no overflow case to consider on the proposed side, at any width of `usize`.
5. **Same failure condition.** When `at + 8 > len` both routines panic. They differ in which panic message is produced (a range error instead of an index error). With `panic=abort` on a bare target that difference is not observable. Validation guarantees `len = 16 + 8·count` and `pc < count` before any call, so neither panic is reachable from `run`.

Point 1 has one subtlety. With wrapping arithmetic, `at + 4` could wrap to a small in-bounds index if `len` were allowed to exceed half the address space. Rust guarantees that a slice is at most `isize::MAX` bytes, which excludes this. The solver check below states that assumption explicitly.

Why this is cheaper: each historical index is a separate check with its own failure site, and the compiler must keep them all because an earlier failure hides the later ones. After `[..CELL_SIZE]` the length 8 is known, and constant indices 0 to 7 need no check.

## Evidence

All results are reproducible with the commands at the end. Compiled code was interpreted by an instruction emulator; nothing built here was run on the host. Results are stored in [`evidence/`](evidence).

### Solver check (`check/prove.py`)

Both routines are modelled over machine integers with the image as an uninterpreted byte array, a symbolic length up to `isize::MAX` and an **unconstrained** offset. This covers every slice, every position of a subslice within a larger buffer, and offsets that violate the caller's contract. Z3 5.5.0 finds no counterexample to any of the following for `usize` widths of **16, 32 and 64 bits**, under both wrapping arithmetic and overflow checks that panic:

| Property | Statement |
|---|---|
| P1 | One routine panics if and only if the other does |
| P2 | When neither panics, `op`, `x`, `y`, `z` and the little-endian `k` are equal |
| P3 | Every byte the proposed routine reads lies inside the slice |
| P4 | Under the validated contract (1 ≤ count ≤ 1024, len = 16 + 8·count, pc < count) neither routine panics and the offset arithmetic does not overflow |

Two controls confirm that the queries can fail: a routine that requires only seven bytes violates P1, and a big-endian immediate violates P2. The solver reports a counterexample for each at every width.

The model is a transcription of Rust's indexing and integer semantics. It says nothing about compiler output. The next section covers that for one target.

### Emulated differential tests (`check/differential.py`)

**Isolated routines.** The source text of both routines is extracted from the two files and compiled into one test artifact for `x86_64-unknown-none`, once with wrapping arithmetic at opt-level 3 and once with overflow checks at opt-level 1. Each routine is called on every slice length from 0 to 40, at 19 program counters including values whose offset computation wraps to 0, 8 and 16, with the slice placed directly against an unmapped page on either side.

| Build | Cases | Both return equal fields | Both panic |
|---|---:|---:|---:|
| Wrapping | 1,558 | 474 | 1,084 |
| Overflow checks | 1,558 | 54 | 1,504 |

In all 3,116 cases the two routines agree with each other and with a direct statement of the intended function, no call touches the unmapped pages, and no read falls outside the slice.

**Whole evaluators.** The historical and proposed evaluators are compared on a bounded request set. Every reply must equal the reply of `tools/blocks.py` in all 288 bytes, and every read of the image area must fall inside the slice passed to the call.

| Requests | Count | Builds |
|---|---:|---|
| Recorded library and stream vectors | 896 | Historical O3, proposed O3 |
| Truncations of a small image to every length 0–40; a 1,024-cell image and its neighbours at 8,200, 8,207, 8,209 and 8,216 bytes; a maximal image of nested blocks; a final cell with an invalid field; every shipped image against a guard page and between misleading neighbour bytes; 1,000 seeded single-bit mutations of five images | 1,282 | Historical O3, proposed O3, proposed Os, proposed O1 with overflow checks |

All 2,178 requests agree on every build, with 21 distinct statuses represented. No evaluator panicked or read outside its slice. As a control, an evaluator whose `decode` takes the immediate from offset 3 disagrees with the oracle on 1,080 of the 1,282 edge requests.

This is a check of one routine. It is not a conformance suite and does not replace one.

### Instruction counts (`check/counts.py`)

Exact counts under emulation for `x86_64-unknown-none`, rustc 1.100.1, `panic=abort`, one codegen unit. Each cell of the table is *instructions per executed step / instructions per cell of a zero-budget call* (validation and fixed work).

| Build | Text bytes | Panic call sites | Scheduler | gcd | Sort | Source interpreter | CRC, 250 bytes | 1,024 constants |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Historical, O3 | 4,687 | 19 | 81 / 124 | 78 / 147 | 81 / 141 | 82 / 123 | 86 / 129 | 73 / 113 |
| Proposed, O3 | 4,431 | 17 | 36 / 94 | 34 / 115 | 36 / 109 | 36 / 93 | 40 / 99 | 28 / 85 |
| Historical, Os | 4,383 | 15 | 92 / 127 | 86 / 149 | 97 / 144 | 94 / 126 | 95 / 133 | 82 / 118 |
| Proposed, Os | 4,287 | 14 | 64 / 98 | 58 / 118 | 69 / 112 | 66 / 96 | 67 / 103 | 54 / 90 |

Opt-level 2 matches opt-level 3 within one instruction per cell. Stack use is unchanged at about 5 KB (4,984 to 5,048 bytes).

**These are instruction counts, not times.** They show that the routine was a large share of the evaluator's work and that the share is removed. They do not establish a wall-clock ratio, and they are not comparable with counts for an implementation that dispatches differently. Timing belongs with the machine-level measurements made elsewhere in the project.

## Portability

- **Width of `usize`.** Offsets never exceed 8,200 and lengths never exceed 8,208, so every quantity fits in 16 bits. The solver check covers 16, 32 and 64 bits.
- **Endianness and alignment.** Bytes are read individually and combined arithmetically. There is no wide load.
- **Not compiled for a 32-bit target.** Only `x86_64` targets were available in the toolchain used. The 32-bit claim rests on the argument above and the solver model, not on a build. A compile and test on one 32-bit bare target is the one check worth adding before relying on it there.
- **Language level.** Range indexing on slices only. No library function newer than Rust 1.0 is used by the changed lines.

## Alternatives not taken

| Alternative | Result | Decision |
|---|---|---|
| `&image[at..at + CELL_SIZE]` | Proved equivalent as well. Same counts at O3, two instructions fewer at Os. | Not chosen. It adds an addition whose overflow must then be argued. |
| `#[inline]` on `decode` | No effect at O3. At Os, 41–56 instead of 54–69 instructions per step. | Not proposed. It is a tuning hint tied to one compiler's heuristics. Reasonable to add if size-optimised builds are what is deployed. |
| Masking register indices (`r[c.x & 15]`) | About two instructions per step and five fewer panic sites, measured separately. | **Advised against.** The check it removes is the only thing that would stop a validation defect from silently selecting a wrong register. |
| Decoding all cells once during validation | Removes decoding from execution entirely. | Advised against. It needs 16 KB or more of additional stack and restructures the evaluator. |
| `try_into` to `&[u8; 8]`, `first_chunk`, slice patterns | Equivalent in effect. | Not needed. Each adds either an unreachable arm or a newer library requirement. |

## Limits of this work

- Correctness evidence for compiled code covers one compiler version and one 64-bit target.
- The instruction counts are from an emulator and ignore caches, branch prediction and memory cost.
- The request set is bounded and chosen to stress the changed routine: boundaries of the image, placement in memory and malformed cells.
- Validation in the evaluator remains several times more expensive per cell than execution. That was not addressed.
- The solver model and the tests were written together with the patch. The independent elements are the test oracle in `tools/`, the recorded library vectors and the negative controls.

## Reproduce

Python 3.11 or later with `unicorn`, `capstone`, `pyelftools` and `z3-solver`; `rustc` with the `x86_64-unknown-none` target; `lld`. Run from the repository root. Build products go to `audit/_build/rust/`.

```text
python audit/rust/check/patch.py          lib.rs and decode.patch are the derived text
python audit/rust/check/prove.py          solver check, a few seconds
python audit/rust/check/differential.py   emulated tests, about five minutes
python audit/rust/check/counts.py         instruction counts, about three minutes
```

| File | Content |
|---|---|
| `lib.rs` | The evaluator with the proposed routine. sha256 `0673b20a…8d69` |
| `decode.patch` | Unified diff against `reference/lib.rs` (sha256 `9ffd6fce…46f6`) |
| `check/common.py` | Builds, the emulator harness, the text of every variant |
| `check/entry.rs` | Test entry point linked into emulated artifacts only |
| `evidence/*.json` | Recorded output of the three checks |
