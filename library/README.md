# Emperor standard library · pilot

**Experimental standard library.** Fable designed the routines and the model tests. The [B6 review](../review/B6.md) records a separate native replay, 15 PCP-OS boots for this pilot and four more for the [stream consumer](stream/README.md). The table below records the development tests unless otherwise marked. Profiles and the ABI are unchanged.

## What is here

| Path | Content |
|---|---|
| `lib/*.emp` | Four complete library images (one profile 0, three profile 1) |
| `leaf/*.emp` | Eight complete test images, each carrying one reusable leaf |
| `manifest.json` | Digests, sizes, W, and the byte position of every leaf in every image |
| `vectors.json` | 768 requests with full expected results for native and guest replay |
| `build.py` | Deterministic generator: numeric cell tuples, concatenation, nothing else |
| `check.py` | Separately written oracles, static leaf check, adversarial cases, mutation |

Program logic is in `.emp` bytes only. `build.py` is not a language: it holds each leaf as a literal list of `(op, x, y, z, k)` numbers and joins lists. It allocates no registers, resolves no names and rewrites no cell.

## Composition that works today

**1. Splicing.** No Emperor instruction names a target, so a block-balanced run of cells without RETURN needs no address fix-up when it moves. A *leaf* is such a run with a fixed register contract. Using a leaf is copying its bytes. `manifest.json` records 37 pastes, and `check.py` confirms each is byte-identical to the leaf.

That is a narrow claim. Identical bytes give the same transition of registers and memory **only if the paste site provides all of the following**, and several observables still differ from site to site:

| The paste site must | Otherwise |
|---|---|
| Put the arguments in the fixed registers r0–r3 (the leaf's bindings cannot be renamed) | Wrong answer, no diagnostic |
| Keep nothing it still needs in r0–r7 or b0–b3 | Silent loss of that value |
| Have at most 16 − d blocks open, for a leaf of depth d | Image rejected, status 14 |
| Keep the image within 1024 cells and W within 1048576. A paste inside REPEAT k costs k·(C + 1). | Rejected, status 6 or 15 |
| Be a profile 1 image for the five byte leaves | Rejected, status 9 |
| Own the scratch bytes the leaf reads and writes. A leaf reserves none. `varint_put` overwrites up to ten bytes at its target. | Silent overwrite or stale read |
| Respect the image's own L and O. `load` is bounded by L and `emit` by O, so the same bytes trap in one image and not in another. | Trap 36 |

What is *not* the same at two sites: the diagnostic offset of a trap (it is an image offset, the paste position plus eight times the leaf's cell index), the steps already spent, the remaining budget, and W. A leaf is not atomic for fuel: the budget can run out on any of its cells (trap 32 at that cell), and like every trap that publishes nothing. `check.py` holds a literal test for each row.

**2. Chaining by the caller.** An image is a pure function of its input, so a caller can feed one result into another call. Three chains are tested: encoder output into the decoder, a byte stream fed in arbitrary chunks through the decoder (the caller only appends, calls and drops `consumed` bytes), and CRC-32 over 4097 bytes carried across 250-byte windows. The caller moves bytes. It makes no decision that belongs to the program.

### Leaf convention L0 (optional)

- Whole cells. No RETURN. Blocks balanced. Declared maximum nesting depth d, so the paste site needs d free levels: at most 16 − d blocks may be open around it.
- Arguments in r0–r3. Results as declared. **r0–r7 and b0–b3 are volatile. r8–r15 and b4–b7 are never written.**
- A leaf reads only its arguments and what it has itself assigned on every path. It may be pasted after any code, with any junk in the other registers.
- Byte leaves work on **scratch** only. Input and output are touched by exactly two movers, `load` and `emit`.
- Malformed *data* is reported by value. A trap means the *paster* broke a precondition (span outside its region, count above the loop limit).
- Cost is additive: a leaf adds its declared cost C to the enclosing sequence, then the ordinary rules of spec/1.md apply (a paste inside a REPEAT is multiplied like any other body).

`check.py` enforces the read and write rules statically on every path, not only on executed ones.

| Leaf | Arguments → results | Cells | Cost C | Depth | Steps actually charged | Profile 0 |
|---|---|---:|---:|---:|---|---|
| `span_ok` | off, len, cap → r0 = b0 = (off ≤ cap and len ≤ cap − off) | 10 | 10 | 0 | 10 | yes |
| `sat_add` | a, b → r0 = min(a+b, 2⁶⁴−1), r1 = b0 = overflowed | 9 | 9 | 0 | 9 | yes |
| `sat_mul` | a, b → r0 = min(a·b, 2⁶⁴−1), r1 = b0 = overflowed | 14 | 14 | 0 | 14 | yes |
| `load` | input off, scratch off, n → both offsets advanced by n | 7 | 1282 | 1 | 5n + 2 | no |
| `emit` | scratch off, output off, n → both offsets advanced by n | 7 | 1282 | 1 | 5n + 2 | no |
| `crc32` | scratch off, n, previous crc → r0 = CRC-32 | 18 | 11783 | 2 | 46n + 7 | no |
| `varint_get` | scratch off, end → r0 value, r1 next off, r2 status | 54 | 319 | 4 | 49 to 241 observed | no |
| `varint_put` | value, scratch off → r1 next off, r0 = 0 | 19 | 163 | 2 | 23 + 14·(bytes written) | no |

Details that a user of a leaf must know:

- The three numeric leaves never trap, for any 64-bit arguments. They exist to turn trap 33 into a value where a program wants to refuse instead of abort.
- `load`, `emit`, `crc32`: n above 256 traps 38 at the leaf's REPEAT (cell 1, 1, 5). A byte outside its region traps 36 at the cell that touches it (`load` 2 for input, 3 for scratch; `emit` 2 for scratch, 3 for output; `crc32` 6), after the earlier bytes were processed. n = 0 touches nothing, even with an offset outside the region. The regions are the image's L input bytes, 2048 scratch bytes and the image's O output bytes.
- The traps a leaf is meant to raise are 36 and 38 as listed, plus 32 when the budget ends inside it. No leaf contains a REQUIRE (37). No test produced 33, 34 or 35 from a leaf. That absence is proved for `span_ok` and `sat_add` and argued, not proved, for the others.
- `crc32` is the IEEE 802.3 / zlib CRC (reflected 0xEDB88320, initial and final complement). The previous value is taken modulo 2³². Pass 0 to start. Passing a result back in continues the same checksum.
- `varint_get` reads unsigned LEB128 at `[off, end)`. Status 0: value and next offset valid. Status 1: bytes ran out before the terminator. Status 2: more than ten bytes, a value above 2⁶⁴−1, or a non-minimal encoding (final byte zero after the first). On status 1 and 2, r0 = r1 = 0. It reads byte p only when off ≤ p < end, and never reads at or beyond `end`. **Precondition for no trap: end ≤ 2048, or off ≥ end.** Nothing stops a caller from passing off ≥ 2048 with end > off: that traps 36 at once, at the leaf's cell 8. With off < 2048 < end it traps 36 only if the varint runs up to offset 2048. With off ≥ end it reports status 1 and reads nothing, whatever the values.
- `varint_put` writes 1 to 10 bytes and traps 36 if one falls outside scratch.

### Library images

All integers little-endian. A *window* is a count followed by a fixed-size area. Bytes of the area beyond the count are ignored. **A count larger than the area traps 37** at the stated offset: that is a broken call, not bad data.

| Image | Profile | Input (L) | Value | Output (O) | W | Steps |
|---|---:|---|---|---|---:|---|
| `fit.emp` | 0 | u64 used, count, size, cap (32) | 1 iff used + count·size ≤ cap over the integers, else 0. With sufficient fuel and a valid request, no arithmetic trap. | none | – | 40 |
| `crc32.emp` | 1 | u32 previous, u16 n ≤ 250, 250 bytes (256) | CRC-32 of the first n bytes, continuing `previous`. n > 250 traps 37 at 88. | none | 13082 | 26 + 51n |
| `frame_enc.emp` | 1 | u16 n ≤ 248, 248 bytes (250) | Frame size, n + 5 or n + 6. n > 248 traps 37 at 64. | The frame, zero padded (254) | 14534 | 143 to 14096 |
| `frame_dec.emp` | 1 | u16 fill ≤ 254, 254 bytes (256) | status + 2¹⁶·consumed + 2³²·length. fill > 254 traps 37 at 64. | Payload, zero padded (248) | 14733 | 81 to 14177 |

**Frame format EF1 (pilot).** `varint(n) ‖ payload (n bytes) ‖ CRC-32, four bytes little-endian, over varint(n) ‖ payload`. Here n ≤ 248, so a frame is 5 to 254 bytes.

**Framing counterexample.** Both `04 8d ef 02 d2 dc 79 c4 d4` and `00 8d ef 02 d2 dc 79 c4 d4` yield status 1 with fill 9. The first consumes nine bytes and returns four. The second consumes five and returns an empty payload. Its new checksum is the old payload. See [the live comparison](../tests/pilot.py). A caller expecting one frame with a known extent must check the consumed count against that extent.

**Decoder status** occupies the low byte of the returned value. Status 1 alone permits the caller to consume a frame. Its payload can be empty.

| Status | Meaning | consumed | length field |
|---:|---|---:|---|
| 0 | No whole frame yet | 0 | Whole frame size if the prefix is complete, else 0 |
| 1 | Frame at the start of the buffer | frame size | n, and the payload is published |
| 2 | Length prefix malformed | 0 | 0 |
| 3 | Declared length above 248 | 0 | 0 |
| 4 | CRC mismatch | 0 | 0 |

Statuses 2 to 4 give no resynchronisation point. EF1 has none. The caller must reset the stream.

Pasting overhead, measured: in `frame_dec` 16 of 158 cells only move arguments into r0–r2 or results out. In `frame_enc` 12 of 75. Each such cell is charged once per call, against 56 charged cells per payload byte.

## What cannot be done yet

| Limit | Consequence in this pilot |
|---|---|
| No call. Each use of a leaf is a copy. | Fine at this size (largest image 158 of 1024 cells). A program using `crc32` at five sites pays 90 cells. |
| The opcode fixes the region (input, scratch, output). | No leaf can be generic over regions. Hence "work in scratch, two movers". Cost: 10 extra cells per byte moved in and out. |
| Output cannot be read back. | A frame must be finished in scratch before `emit`. |
| Exact input length, at most 256 bytes. | Variable data needs a count plus fixed area. EF1 payload stops at 248. Longer data only by caller chaining. |
| No early exit. Static loop limit. | `varint_get` always runs ten iterations. W of every byte image is about 14 k cells although a 16-byte frame is charged about 1.1 k. A caller that funds exactly W overpays. A caller that funds less can be refused on a valid long input. |
| Fixed registers, no renaming. | A caller keeps its own state in r8–r15, b4–b7 and marshals with op 02. Renaming would need a rewriting tool. Not built. |
| No Boolean AND/OR/NOT, no immediates. | Conditions are combined through 0/1 integers. Constants are reloaded (one cell each) instead of held. |
| The manifest is outside the image. | Nothing in an `.emp` says which cells are a leaf. A digest match is the only link, and it authenticates nothing. |

I do not ask for a new instruction on this evidence. The first limit to hurt was the 256-byte window, then the missing early exit. Missing calls did not hurt at pilot size.

## Claims, tests, and what would change the choice

| Claim that could fail | Test | Result | A different result would mean |
|---|---|---|---|
| A leaf behaves identically wherever pasted. | Static check of reads and writes on all paths. Harness presets every other register and Boolean to junk and publishes r8–r15, b4–b7 afterwards. | Holds for 8 leaves, 10,983 harness requests. | Fixed registers are unsafe without a checker in the build. |
| Leaf cost adds. | W recomputed by `blocks.py` for all 12 images and for each leaf alone. | Equal to the manifest. | Costs must be quoted per image, not per leaf. |
| Results match meaning, not just the generator. | Oracles use zlib, unbounded integers and a plain LEB128 loop. They predict status, offset, value, output and W, and steps where a formula is given. CRC check value 0xCBF43926 for "123456789" is written as a literal. | 8,073 image requests agree. | See the record of failures below for the one formula that was wrong. |
| Register-only leaves are right for every input. | z3 over all inputs and all initial states. | `span_ok` and `sat_add` proved. **`sat_mul`: no verdict** in 30 s (nor 120 s). | `sat_mul` rests on 1,441 harness and 600 profile 0 requests and the argument a·b ≤ M ⇔ a ≤ ⌊M/b⌋ for b > 0. |
| The numeric leaves are valid profile 0 cells. | Same bytes wrapped in profile 0 images, run by `model.py`. | 1,500 requests agree. | – |
| Do single-bit changes preserve the intended packet boundary? | All 456 individual bit changes of two selected frames. | 445 gave status 4, nine status 0 and two status 3. | A distinct third example below lost the boundary after one bit changed. |
| The tests can notice a wrong program. | One-byte mutations of every leaf byte and every glue byte of the library images. | See below. | – |
| Scratch-only leaves are cheap enough. | Steps per payload byte: 56 in `frame_dec`, of which 10 are the two moves. | 18 % | If moves dominated a real workload, add region variants as separate leaves. |

**Mutation result.** Each byte of each leaf cell, and of each glue cell in the four library images, was changed by +1 and by −1 (4,128 mutants), then run against the full case lists.

| Target | Mutants | Rejected by the validator | Refused by the L0 check | Wrong answer | Survived |
|---|---:|---:|---:|---:|---:|
| 8 leaves | 2,208 | 1,269 | 232 | 668 | 39 |
| Glue of 4 images | 1,920 | 1,107 | – | 745 | 68 |

Fable inspected all 107 survivors and found plausible reasons for agreement, including OR and XOR on disjoint bits and loads of an already zero register. The experiment establishes agreement on these cases only. The `REVIEWED` list in `check.py` pins the survivors for ±1 changes to individual bytes. The driver reports a change in either direction.

## Record of failed and rejected designs

1. **Leaves generic over regions.** Rejected. Each region is a different opcode, so each variant is a different byte string, and the encoder could not checksum bytes it had staged. Replaced by scratch-only leaves.
2. The pilot includes the length prefix in the checksum. It can still recognize an unintended shorter prefix when the length changes.
3. **Decoder result header in the output** (two words then payload). Did not fit: 16 + 248 > 256. Packed into the value.
4. **`varint_get` with an integer state and one IF per condition.** Depth 6. Rewritten with a persistent Boolean and `end := 0` to stop: depth 4.
5. **Wrong cost claim.** I stated `varint_put` charges 23 + 15·len. The first run measured 23 + 14·len. The program was right and my count was wrong. Claim corrected, bytes unchanged.
6. **Redundant cell.** Mutation showed all 13 changes to one `varint_get` cell were harmless: it stopped a loop that was already on its last pass. Removed (55 → 54 cells).
7. **Weak mutation battery.** With the first 60 cases per leaf, 91 mutants survived. The full case list killed 42 of them. The short battery was dropped.
8. **Proof of `sat_mul`.** Not obtained. Kept as a stated gap.
9. **Leaves as standalone fragment files.** Rejected: a fragment has no header, and `.emp` means a complete image. Leaves ship inside valid images and are located by the manifest.
10. A test-construction slip (a case longer than the window) stopped the first run. Fixed in the test.

## Corrections after review

The images, the manifest and `vectors.json` are unchanged (frozen for native replay). These statements and files were corrected:

1. **Nesting.** I wrote that a depth-d leaf "needs 16 − d free levels". Wrong. It needs d free levels, so at most 16 − d blocks may be open around it. Checked for all eight leaves at 16 − d (accepted) and 17 − d (status 14).
2. **`varint_get` trap condition.** "Traps 36 only if `end` lets it reach offset 2048" hid the direct case: off ≥ 2048 with end > off traps immediately. The precondition is now stated. The behaviour was already in the tests. The sentence was wrong, not the bytes.
3. **"Means the same thing at every position".** Too broad. Replaced by the table of what a paste site must provide and what differs per site (register bindings, nesting, scratch ownership, L and O, fault position, fuel).
4. **`assert` in `build.py`.** One structural check used `assert`, which `python -O` removes. Replaced by an explicit raise. `check.py` had none. Both files now give identical results with and without `-O`.
5. An earlier `vectors.json` held two requests with 257 input bytes. They were removed before the final file. The reviewer replayed them separately.

## Reproduce

From the workspace root, Python 3.11 or later. z3 is optional (the proofs are skipped without it).

```text
python library/build.py --check     regenerate in memory, compare all 13 generated files
python library/check.py             about one minute, half of it the z3 timeout (same result with -O)
python library/check.py --full      adds all 65,536 two-byte varint inputs, about three minutes
python library/check.py --mutate    adds the mutation run, about ten more minutes
```

`build.py` writes the files. `check.py --vectors` rewrites `vectors.json` and refuses if any check fails.

**Replay on an engine.** `vectors.json` maps each image path to at most 64 requests: `input` (hex), `budget`, and `result` in the field names the native runner prints (`status`, `offset`, `steps`, `size`, `value` as a decimal string, `bound`, `output` as hex of `size` bytes). Each list ends with seven edge requests: budget 0, 1, one short, exact, 1048577, and an input one byte short at two budgets. No input exceeds 256 bytes. [The driver](../tests/pilot.py) converts these requests for the guest.

## Cautions

- Model evidence only. The same author wrote the programs and the oracles. Agreement with `tools/` shows agreement with one reading of the specification.
- The harness uses `load` and `emit` to observe the other leaves. A compensating fault in both would hide. The library image tests do not share that path's expectations, but do share the leaves.
- EF1 is experimental. CRC-32 is a checksum. It provides no sender authentication. A damaged length can stall the caller or expose a different valid prefix. Enforce a timeout and an independently known message boundary or count where that matters. Stop on a framing error. The format supplies no reliable way to recover alignment.
- `fit` answers an arithmetic question. It reserves nothing. Check and use are separate events.
- Statuses 0 to 4 of `frame_dec` are successful machine results. Only the caller can decide what a status permits.
- W is a cell count with no time unit. Step formulas are counts under the model.
- Async events, write progress and the adapter are outside this pilot.
