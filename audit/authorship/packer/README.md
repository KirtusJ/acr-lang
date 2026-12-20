# Emperor packer

Status: **experimental, model-checked only.** Every result below comes from the Python model in `tools/blocks.py` and `tools/model.py`. This document reports no native or guest execution of `pack.emp` or of the four targets, and no mutation-testing result. The encoding of profiles 0 and 1 is unchanged, and nothing outside `packer/` is changed.

## What it is

`pack.emp` is an Emperor program (profile 1, L = 256, O = 256, 544 cells, W = 15,386) that turns **one 256-byte request into one complete `.emp` image** of at most 30 cells. A machine that can produce 256 bytes and run the ordinary runner can make a small new program. No assembler, script or helper language is involved at that point.

```text
recipe (256 bytes) ──run pack.emp──► value, 256 output bytes
                                       │
        value ≤ 256: the first `value` output bytes are the image, the rest are zero
        value > 256: refused, output all zero, value = 2³²·code + 2¹⁶·record
```

The output is data. Nothing runs it. To use it, a caller keeps exactly `value` bytes and hands them to the runner like any other image, where the engine's own validator checks them again. Keeping the first `value` bytes is a step the caller performs. The packer cannot do it.

## Request

Little-endian. Eight header bytes, then up to 29 records of eight bytes, then zeros to 256.

| Byte | Field | Valid |
|---:|---|---|
| 0 | Tag | `e1` |
| 1 | Target profile | 0 or 1 |
| 2–3 | Target L | 0–256 |
| 4–5 | Target O | 0–256, and 0 for profile 0 |
| 6 | Record count R | 0–29 |
| 7 | High nibble: register returned. Low nibble: temp register T. | any |
| 8 + 8i | Record i: `op x y z` then k as u32 | see below |

A **plain record** is a cell of spec/0.md or spec/1.md, byte for byte, and becomes that cell. RETURN is not a record: the packer appends `RETURN r` itself, with r from byte 7. The header's N, the reserved zeros and the final RETURN are therefore never hand-written.

An **immediate record** has bit 7 of the opcode set and k as the immediate. It becomes two cells. This is the only macro.

| Record `op\|80` | For op | Becomes | Field that must be zero | Refused if |
|---|---|---|---|---|
| `x y – k` | 10–19 arithmetic, 20, 21 compare | `01 T k` · `op x y T` | z | y = T |
| `x – – k` | 04, 05, 40, 41 loads | `01 x k` · `op x x` | y | – |
| `x – z k` | 42–45 stores, 22 select | `01 T k` · `op x T z` | y | x = T |
| `– – – k` | 33 REPEAT, count = limit = k | `01 T k` · `33 – T – k` | y | – |

Three properties of the immediate form that a recipe author must know:

- **T is not tracked across records.** Every immediate record except the load form overwrites T. The packer refuses only the two shapes where a single record would read T after overwriting it. A value kept in T and used after a later immediate record is silently replaced. Choose a T the program does not otherwise use. A destination equal to T is allowed and behaves as written.
- **An immediate does not save a cell.** It saves a record and a hand-chosen register, but the result is still two cells, and the 29-cell limit counts cells.
- **An immediate REPEAT always runs k times and its limit is k**, so its full cost is charged statically and at run time. A data-dependent count needs the plain form.

## Results

Success: `value` = 16 + 8·(cells), between 24 and 256. Output = the image, then zeros.

Refusal: `value` = 2³²·code + 2¹⁶·record, output all zero. The caller must test `value ≤ 256`. `record` is the index of the failing record, R for codes 30 and 23 raised at the end of the list, the slot index for code 31, and 0 for header codes.

| Code | Meaning |
|---:|---|
| 1–5 | Header: tag, profile, L, O, record count |
| 10 | Unknown opcode, or RETURN used as a record |
| 16, 17, 18 | Immediate form: not defined for this op, replaced field not zero, would read T after overwriting it |
| 11 | Op needs profile 1 but the target is profile 0 |
| 15, 12, 13, 14 | k, x, y, z outside what the spec allows for the op |
| 24 | More than 29 cells before the RETURN (the image would exceed 256 bytes) |
| 20, 21, 22 | A 17th open block, stray or second ELSE, END of the wrong kind |
| 23 | Structural cost above 1,048,576 |
| 31 | A nonzero byte after the last record |
| 30 | A block still open at the end |

The first failing check wins, in this order:

1. Header, codes 1 to 5 in that order.
2. Records in order. For each record: 10, 16, 17, 18. Then each cell it generates, in order: 11, 15, 12, 13, 14, 24, then the block rules 20, 21, 22, and 23 when an END closes a block whose parent sequence now costs too much.
3. After the last record: 31 (lowest nonzero slot), then 30, then 23 for the root sequence including the RETURN.

**Cost is refused later than the validator would refuse it.** The validator checks every addition to a sequence. The packer checks only at an END and at the end of the list. An ordinary cell that pushes a sequence over the cap is therefore not reported at that cell. It is reported at the END that closes the sequence or at the end of the list, unless another refusal comes first. The request is refused either way. Only the code and record index differ from what the validator's offset would suggest.

Refusal codes are the packer's own. They are not the engine's status numbers, and a packer refusal and the validator's diagnosis of the equivalent hand-built image can name different places.

**Machine traps.** `pack.emp` contains no REQUIRE. No tested request of 256 bytes made it trap, and reading the generator shows no trapping path, but that reading is not a machine-checked proof. A caller can still get 12 (input not 256 bytes), 13 or 32 (budget). Funding W = 15,386 is always enough. Observed charges ranged from 176 to 5,520 cells.

## Recipes and targets

Each recipe is the literal 256-byte request. Each target is exactly what `pack.emp` returns for it under the model. To reproduce a target with nothing but the runner: run `pack.emp` on the recipe and keep the first `value` output bytes.

| Recipe → target | Profile, L, O | Records → cells | Result | W |
|---|---|---:|---|---:|
| `ctz64` | 1, 8, 0 | 17 → 23 | Index of the lowest set bit of a u64. 64 for zero. | 78 |
| `isqrt64` | 1, 8, 0 | 11 → 14 | Floor of the square root of a u64. | 231 |
| `be64` | 1, 8, 8 | 8 → 14 | The u64 as eight output bytes, most significant first. Value 0. | 70 |
| `sat_add64` | 0, 16, 0 | 11 → 14 | min(a + b, 2⁶⁴−1). Contains the existing `sat_add` leaf, pasted as nine plain records. | – |

`ctz64` and `isqrt64` are new kernels made on this path. `ctz64` pairs with the existing mask programs (`reserve`, `admit`): it names the slot that the lowest bit stands for. None of the four trapped on any tested input of the right length. The three profile 1 targets were charged exactly W on every tested input.

`recipes/isqrt64.req`, first 96 bytes (the rest is zero):

```text
e1 01 0800 0000 0b 1f              tag, profile 1, L 8, O 0, 11 records, return r1, T = r15
85 00 00 00 00000000               r0 = input word at 0          (immediate load)
01 03 00 00 01000000               r3 = 1
01 02 00 00 00000080               r2 = 2^31, the candidate bit
b3 00 00 00 20000000               REPEAT 32                     (immediate count)
16 04 01 02 00000000                 r4 = root | bit
12 05 04 04 00000000                 r5 = r4 · r4
21 00 00 05 00000000                 b0 = x < r5
22 04 01 00 00000000                 if b0: r4 = root
02 01 04 00 00000000                 root = r4
19 02 02 03 00000000                 bit >>= 1
32 01 00 00 00000000               END
```

## Why this shape

A more compact record encoding was considered. Records stay at the full eight bytes of a cell for these reasons:

- **Capacity is not the limit.** The output cap is 256 bytes, which is 30 cells. 29 records of 8 bytes plus the header are 240 bytes. Compaction would buy nothing.
- **Nothing new to learn or mis-encode.** A plain record is the cell from the spec. The only additions are bit 7 and the 8-byte header.
- **Fixed stride.** A wrong length in a variable-size record shifts every later record. Here record i is always at 8 + 8i.
- **Refusal by value, not by trap.** A trap could not say which record failed. The cost is that `value` is a byte count only on success, so the caller must test `value ≤ 256`. A strict zero on refusal would lose the code and the record index.

Precedent and the failure modes it predicts:

| Precedent | Failure mode | Here |
|---|---|---|
| Assembler pseudo-instructions use a hidden scratch register: MIPS `$at` with [`.set noat`](https://onlinedocs.microchip.com/oxy/GUID-91118B1F-52AE-4822-A75E-B65FA4C48896-en-US-2/GUID-C28E8974-42AD-4C61-A3C2-84852BB0E79A.html), RISC-V pseudos whose scratch value is ["unpredictable following the pseudo"](https://github.com/riscv-non-isa/riscv-asm-manual/blob/main/src/asm-manual.adoc) | A macro silently destroys a live value | T is named in the request, not hidden. The in-record case is refused (code 18). The cross-record case is **not** detected. |
| The same RISC-V manual loads through the destination register as scratch | – | The load form does the same and needs no T. |
| [BPF](https://docs.kernel.org/bpf/verifier.html) and [WebAssembly](https://webassembly.github.io/spec/core/appendix/properties.html) check code at the loader, whatever produced it | Trusting the generator | The packer is not trusted. Its output goes through the engine's validator like any image. The packer's own checks exist to refuse early and say where. |
| Hand-assembled headers in the existing direct programs | Wrong count, nonzero reserved field, missing RETURN | Computed or appended by the packer. |
| Length-prefixed inputs with ignored tails | Stray bytes change nothing and hide mistakes | Refused (code 31). |
| Fixed output buffers | Silent truncation | Refused (code 24). Never truncated. |

## Who this helps, and how much

For someone who writes Emperor images directly as bytes:

- **What it removes.** The 16-byte header, the cell count, the reserved zeros and the final RETURN. With immediate records, also the constant-loading cell and the choice of register for it, except for T.
- **What it adds beyond the validator.** Little for plain records. The validator already reports a status and a byte offset for a hand-built image, and in every tested case the packer accepted plain records exactly when the validator accepted the same cells. The packer's distinct contributions are the immediate form, the refusal of stray trailing bytes, and a refusal that names a record in the request rather than an offset in an image that was never produced.
- **What it costs.** One run of `pack.emp` (fund 15,386 cells), a caller-side cut to `value` bytes, a second set of codes to learn, and the T rule above. An image built this way is not smaller or cheaper than the same cells written by hand.
- **What it does not reach.** Programs above 30 cells, which includes most of the existing library images and the packer itself. There is no composition of several requests, no naming or reuse of library leaves other than pasting their cells, and no check that a recipe computes what its author intended.

The fair summary is a convenience and a demonstration, not a toolchain: it shows an Emperor program producing validated Emperor programs from fixed-size binary input with no text and no helper language at the point of use, for programs small enough to fit one output buffer. Building the packer itself still needs `build.py`.

## What was checked

All under the Python model. `reference` in `check.py` is a second description of the packer written from this document. Its opcode limits come from `tools/blocks.py`, not from the packer's table.

`check.py`:

| Claim that could fail | Test | Result |
|---|---|---|
| The packer does what this document says. | 3,273 systematic requests (every opcode byte 0–255 plain and immediate, every field at its bound and beyond, every header bound, every refusal code, cost and nesting boundaries) and 2,500 fuzz requests, compared in value and all 256 output bytes. | Agree. All 22 result codes occur. |
| Every image the packer emits is accepted by the validator, with the requested profile, L and O, and a zero tail. | `blocks.decode` on each of the 2,044 emitted images. No reference involved. | Holds. |
| For plain records the packer accepts exactly what the validator accepts. | 1,497 plain requests rebuilt as raw images and given to `blocks.decode`. | Same verdict on all (444 accepted by both), same bytes. |
| It can rebuild existing programs. | Every existing image of at most 30 cells in the tree the check ran in, as plain records. | 11 of 11 byte-identical: `answer`, `successor`, `prefix`, `rollback`, `gcd64`, `sort16`, `cursor`, `reserve`, `credit`, `admit`, `charge`. |
| The expansions are the documented cells. | Six expected images written by hand as hex, plus the `answer.emp` bytes of spec/README.md from one record. | Equal. |
| The targets compute what the table says. | 893 inputs each for `ctz64`, `isqrt64`, `be64` (all single bits, masks, squares ± 1, random) and 600 pairs for `sat_add64` under the model, against Python integers. | Agree. |
| The same, for every 64-bit input. | A small symbolic executor in `check.py` over the shipped target bytes, with z3. | `ctz64` and `be64`: no counterexample exists. `isqrt64`: no verdict within the 30-second limit. `sat_add64`: not attempted. |

`hazards.py` is a separate suite that does not use the reference. It was written to attack the claims above after the fact:

| Hazard | Test | Result |
|---|---|---|
| A block or cost rule that differs from the validator's on some arrangement. | Every sequence of up to 4 records (up to 5 with `--full`) over seven control shapes including a loop sized to straddle the cost cap, and 2,500 sampled sequences of up to 12, each compared with `blocks.decode` on the hand-built image. | Same verdict and same bytes on all. |
| An off-by-one at the cost cap inside nested blocks. | 260 random nests up to 14 deep with one loop limit left free. The validator locates the largest accepted limit by bisection. The packer is then tried at that limit, its neighbours, and with one more ordinary cell inserted. | Same verdict on all 1,300. The boundary fell strictly inside the legal range in all 260. |
| An immediate record that packs to valid cells but means something else. | 11,209 executions of packed images under the model against Python integers: all ten arithmetic ops and both comparisons with constants, including the overflow, zero-divisor and shift-count traps; loads and stores at constant indices up to and past each area's end; select; REPEAT counts. | Agree. |
| The T rule is stated wrongly. | The silent cross-record loss shown on a concrete program, the same program with a free T, destination = T, T inside loops, and the refused shapes for every T. | As documented. |
| End-of-list and late-cost precedence stated wrongly. | 13 pinned cases. | As documented in Results. |
| Arbitrary bytes behind a plausible header produce a bad image or a trap. | 1,500 noise requests and four wrong-length requests. | No trap. All 198 emitted images pass the validator with the requested header. |
| The plain and immediate paths disagree with each other. | 700 random programs with immediate records. Each emitted image is validated, and its own cells sent back as plain records must reproduce it. | 407 packed, all reproduced byte for byte. |
| The budget column of the targets table. | 64 inputs per target. | Charged exactly W (14 cells for `sat_add64`). |

## Limits of this evidence

- **Model only.** No engine has run any of this as far as this document knows. `vectors.json` holds 63 requests for `pack.emp` in the existing vector format for native and guest replay. The four targets have no vector file.
- **Mutation testing is not reported here.** `check.py` contains a one-byte mutation mode, but no result of it is claimed. How many faults in `pack.emp` these suites would notice is therefore unmeasured in this document. Passing tests show agreement on the requests tried and nothing about requests of a kind that was not tried.
- **Sampling, not proof.** The request space is 2²⁰⁴⁸. The exhaustive parts cover block structure up to five records over seven shapes. Everything else is directed or random sampling. Two of four targets have a result for every input, and that result rests on a symbolic executor that is itself unverified.
- **Single author.** The packer, the reference and both suites have one author, who also wrote this document. The checks that do not pass through the reference are the validator's verdict on emitted images, the comparison of plain records with the validator, the rebuilt existing programs, and all of `hazards.py`. All of them still rest on `tools/blocks.py` being a correct reading of the specs.
- **Valid is not correct.** The packer checks form. A recipe can pack and compute the wrong thing. The packer does not check that constant offsets fit the target's L and O, that registers are initialised as intended, or that T is free.
- **Nesting 16 deep** cannot be completed inside 29 cells, so that acceptance boundary is tested only from the refusal side (the 17th opener).
- **Layout assumptions of the scripts.** `check.py` and `hazards.py` expect `tools/` beside `packer/`. `check.py` and `build.py` also read the existing leaf manifest beside `packer/` for `sat_add64`, and the count of rebuilt images depends on which images the surrounding tree holds.

## Reproduce

```text
python packer/build.py --check     6 generated files identical
python packer/check.py             about one minute
python packer/hazards.py           about one minute, add --full for about two
```

Same results with `-O`. `check.py --targets` and `--vectors` rewrite the checked-in outputs and refuse if any check fails. `hazards.py` writes nothing.
