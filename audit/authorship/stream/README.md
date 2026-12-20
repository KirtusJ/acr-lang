# Emperor stream consumer

Status: **experimental, model-checked only.** Results come from `tools/blocks.py`. No native engine or guest has run these bytes. Both profiles are unchanged. The pilot in `../pilot` is frozen and is used here only as data.

## Question

Can a program use the library safely on an input stream that is longer than one 256-byte window and arrives in arbitrary fragments, with a caller that does no parsing and no offset arithmetic?

**Answer for this case: yes.** One consumer, two encodings of it, 504 fragmented runs and 4 transport chains agree with a whole-stream answer written without any notion of calls. What it does not give is listed under Limits.

## The consumer

`tally.emp` reads a stream of unsigned LEB128 records and keeps the count, the saturating sum, the maximum, the number of bytes consumed and their CRC-32. `tally_fast.emp` computes the same function with one extra test for one-byte records. Profile 1, L = 256, O = 80.

All fields are little-endian u64. The first 80 input bytes are the **state**. The 80 output bytes are the next state in the same layout. The value is the status.

| Offset | Field | Valid | Meaning |
|---:|---|---|---|
| 0 | count | any | Whole records so far |
| 8 | sum | any | Sum of record values, stuck at 2⁶⁴−1 once it overflows |
| 16 | max | any | Largest record value |
| 24 | total | any | Bytes of whole records consumed |
| 32 | crc | < 2³² | CRC-32 (zlib) of those bytes |
| 40 | status | 0–3 | See below |
| 48 | overflow | 0–1 | 1 once the sum has overflowed |
| 56 | carry_len | 0–9 | Bytes of an unfinished record held in the state |
| 64 | carry | 16 bytes | Those bytes, then ignored padding (zero on output) |
| 80 | n | 0–160 | Bytes in this fragment |
| 88 | final | 0–1 | 1 if the stream ends with this fragment |
| 96 | data | 160 bytes | The fragment, then ignored padding |

| Status | Meaning | Terminal |
|---:|---|---|
| 0 | Running. More may follow. | no |
| 1 | Stream ended cleanly. All figures are final. | yes |
| 2 | Malformed record (non-minimal, above 64 bits, or longer than ten bytes). Figures cover the records before it. | yes |
| 3 | Stream ended inside a record. Figures cover the records before it. | yes |

- **A field outside its valid range traps 37** (a broken call, not bad data). Fields are checked in the order status, overflow, carry_len, n, final, crc, at image offsets 128, 168, 208, 248, 288, 336. The first failure wins. The offsets are the same in both images.
- A terminal state is returned as given, with nothing consumed, whatever the fragment holds.
- On status 2 and 3, carry_len is 0. The bad or unfinished bytes are dropped.
- A state with count or total so large that the next addition leaves 64 bits traps 33. That needs a hand-made state or 2⁶⁴ records.

### The whole caller

```text
state = 80 zero bytes
for each fragment of at most 160 bytes (mark the last one final, or send an empty final one):
    result = run(image, state ‖ n ‖ final ‖ fragment padded to 160)
    if the call failed (any nonzero machine status): keep state, decide, maybe retry
    state = result.output
    if result.value ≠ 0: stop
```

The caller presents every stream byte **exactly once**. It never re-sends a tail, never adds a consumed count to an offset and never looks inside the state. An unfinished record at a fragment edge travels in the state (at most nine bytes).

Compare the pilot's `frame_dec`, where the caller keeps the buffer and must drop `consumed` bytes itself. That is still needed for whole frames. It is not needed here.

## What was shown

| Claim that could fail | Test | Result |
|---|---|---|
| Any cutting of a stream gives the same final state as no cutting. | 28 streams (one real: every code point of `spec/1.md`, 5,524 bytes), each under 9 cuttings: none, 160s, single bytes, empty fragments, sizes around 9–11 and 159–161, random. Final flag on the last fragment or on a separate empty call. Both images. | 504 runs, 18,424 calls, all equal to the whole-stream answer. |
| Errors land on the same record whatever the cutting. | Non-minimal, too long, above 64 bits and cut-off records placed at byte 0, 157, 160, 163 and 400. | Same status, count, total and CRC in every cutting. |
| Each single call is right. | 566 requests against a per-call oracle: status, value, all 80 output bytes, W, and the **exact step count** from a formula. Both images. | Agree. |
| A failed call cannot double count. | Budgets 0, 1, 600 and one short: nothing published. Same request again: identical result. | Holds. A retry is safe because the state only advances when the caller adopts the output. |
| The pilot composes with it. | Wire bytes in random chunks → frozen `pilot/lib/frame_dec.emp` → payloads → `tally`. Records straddle frames, frames straddle chunks. | 4 chains, 328 calls, equal to the whole-stream answer. |
| The leaves are the pilot's. | Each of the 16 pastes hashed against `pilot/manifest.json`. `build.py` reads them from the pilot images and does not regenerate them. | Identical. |
| The tests can notice a wrong program. | ±1 on every glue byte of `tally.emp` (1,984 mutants). | See below. |

**Mutation.** 1,133 rejected by the validator, 820 gave a wrong answer or step count, 31 survived the first run. **Five of the 31 were a real gap in my tests**: a mutant that validated only the low byte of a field survived, because no request had an invalid field whose low byte was valid (for example status = 256). The program was right. I added those requests (values 256, 2³², 2⁶³ for every checked field) and the five now die. The other 26 were each read and compute the same function: op 02 turned into op 03 on a value below 2³², a register still at its initial zero, a one-byte read or write of a word already known to be below 256, swapped operands of a commutative use, and an argument register that already held the right value from the previous leaf. They are listed in `check.py`, and a new survivor fails `--mutate`. `tally_fast.emp` was not mutated. It is covered by the same requests and by equality with `tally.emp`.

## Limits

- **The state is not authenticated and not bound to a stream.** A caller can replay an old state, swap two fragments or feed one twice. The program cannot tell. One test shows that a duplicated fragment simply changes the figures. The only help offered: while status is 0, bytes fed = total + carry_len, which a caller can check for itself. Generations, identities and stale events belong to the adapter work, not here.
- One consumer, one record format. Nothing here shows that every stream task fits. A record longer than nine bytes of carry would need a different state layout.
- 160 data bytes per call, because 96 bytes of the window carry the state and header.
- The CRC is an accident detector, not authentication. Status 1 says the bytes parsed. It says nothing about who sent them.
- W is 76,766 (plain) and 78,287 (fast) for every call. The largest charge seen is 25,684 and 17,304. A caller that funds less than W can be refused on a valid input.
- Register pressure was real. Eight state values, the fragment length and the cursor do not fit in r8–r15 next to anything else, so the request is copied to scratch and fields are read and written there. That costs 485 charged cells per call before any record is looked at. An empty call costs 912.

## Cost of a missing early exit

Charged cells, whole stream fed in 160-byte fragments. "Plain" and "fast" are measured on the two images. "BREAK est." is **arithmetic, not a measurement and not an implementation**: the plain image's count minus the iterations that do nothing after the answer is known, plus one cell for each exit taken, assuming a one-cell structured BREAK and an unchanged W. It credits no other simplification, so a leaf redesigned around BREAK could do somewhat better. The step formula it is derived from matches the model exactly on every request.

| Stream | Bytes | Records | Plain | Fast path (today) | BREAK est. | Of which CRC |
|---|---:|---:|---:|---:|---:|---:|
| `spec/1.md` code points (99 % one-byte records) | 5,524 | 5,497 | 847,904 | 519,987 (−39 %) | 704,814 (−17 %) | 254,104 |
| Random 32-bit values (mostly five bytes) | 4,001 | 812 | 376,672 | 384,198 (+2 %) | 358,177 (−5 %) | 184,046 |
| Random 64-bit values (nine or ten bytes) | 4,002 | 422 | 348,995 | 353,011 (+1 %) | 340,887 (−2 %) | 184,092 |

Per one-byte record: 148 charged cells plain, 88 fast. `varint_get` alone charges 70 for a one-byte record: 27 of those are its nine idle iterations, which is what BREAK would remove.

Reading of these numbers:

1. **An early exit helps only where iterations are idle.** That is small records here: 17 %. For long records it is 2–5 %.
2. **The profile already has two early exits, and both were used.** REPEAT takes its count from a register, so the record loop runs `fill` times instead of a fixed 169 (a record is at least one byte). And an IF around the general leaf is an exit for the common first case: 13 more cells, 39 % fewer charged cells on small records, 1–2 % more on long ones. On this workload that beats the BREAK estimate.
3. **Neither changes W.** A caller that funds W gains nothing from either.
4. **The largest single cost is not control flow.** The bit-by-bit CRC charges 46 cells per byte, 30–53 % of each row. A table-driven CRC in scratch needs no profile change and would save more than BREAK on every row. I have not built it. The pilot leaf is frozen.
5. Constant loads: 78 of the 240 cells of `tally.emp` are op 01 or 03. On the one-byte path I count by hand about 19 of the 97 parse cells per record. Immediates would touch more of this workload than BREAK does. That is a count, not a recommendation.
6. Calls: the image pastes `load` three times and `emit` twice. A call mechanism could save at most 21 of 240 cells here.

So on this evidence I do not ask for BREAK. A result that would change this: a library loop with a large limit and a cheap body whose exit point cannot be computed beforehand or peeled off with an IF, where idle iterations dominate the charge. The scheduler recoding may be such a case. This one is not.

## Record of failures

1. The mutation test gap above (five survivors, tests extended, program unchanged).
2. No program fault was found. Both images matched the oracles on their first run. That is weak evidence on its own, since I wrote both sides. The mutation run is the check on that.
3. Not attempted: mutation of `tally_fast.emp`, a table-driven CRC, any measurement on an engine.

## Reproduce

From the workspace root. The pilot tree must be present and unchanged.

```text
python stream/build.py --check     3 generated files identical
python stream/check.py             about two minutes, prints the cost table
python stream/check.py --mutate    about four more minutes
```

Results are the same with `-O`. `vectors.json` holds 64 requests per image in the pilot's format (field names of the native runner, no input above 256 bytes, the last seven are budget and length edges).
