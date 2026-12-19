# Emperor stream consumer

Two binary programs accept fragments of a variable-length integer stream. The [library](../README.md) supplies the leaf bytes. The [state tests](../../tests/tally.py) carry the previous state through each call.

The caller supplies arbitrary fragments up to 160 bytes. Each call returns the state for the next one. In 504 fragmented runs and four transport chains the final state agreed with a separate calculation over the complete stream.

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
- After checking field ranges, a terminal call returns the same logical state without consuming a fragment. Carry padding beyond `carry_len` is zeroed even if the incoming padding was nonzero.
- On status 2 and 3, carry_len is 0. The bad or unfinished bytes are dropped.
- Incrementing count or total beyond 64 bits traps 33. Even a consistent history of multibyte records can exhaust the byte counter first. The host control uses a synthetic state with only eight bytes of counter space left and a valid ten-byte record.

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

Compare the library's `frame_dec`, where the caller keeps the buffer and must drop `consumed` bytes itself. That is still needed for whole frames. It is not needed here.

## Verification

| Claim that could fail | Test | Result |
|---|---|---|
| Tested fragmentations agree with a whole-stream oracle. | 28 streams (one real: every code point of `spec/1.md`, 5,524 bytes), each under 9 cuttings: none, 160s, single bytes, empty fragments, sizes around 9–11 and 159–161, random. Final flag on the last fragment or on a separate empty call. Both images. | 504 runs, 18,424 calls, all equal to the whole-stream answer. |
| Errors land on the same record whatever the cutting. | Non-minimal, too long, above 64 bits and cut-off records placed at byte 0, 157, 160, 163 and 400. | Same status, count, total and CRC in every cutting. |
| Each single call is right. | 566 requests against a per-call oracle: status, value, all 80 output bytes, W, and the **exact step count** from a formula. Both images. | Agree. |
| A failed call cannot double count. | Budgets 0, 1, 600 and one short: nothing published. Same request again: identical result. | Holds. A retry is safe because the state only advances when the caller adopts the output. |
| Frames compose with the stream. | Wire bytes in random chunks → `library/lib/frame_dec.emp` → payloads → `tally`. Records straddle frames, frames straddle chunks. | 4 chains, 328 calls, equal to the whole-stream answer. |
| The leaf images match the library. | Each of the 16 pastes hashed against `library/manifest.json`. `build.py` reads them from the library images and does not regenerate them. | Identical. |
| The tests can notice a wrong program. | ±1 on every glue byte of `tally.emp` (1,984 mutants). | See below. |

**Mutation test.** Of 1,984 changes to `tally.emp`, 1,133 failed validation and 825 changed an answer or step count. Five of those differences required inputs that test the high bytes of a field. The 26 other variants agreed on the tested cases. The list is in `check.py`. The same functional tests cover `tally_fast.emp`, but the mutation test covers only `tally.emp`.

## Limits

- **The state is not authenticated and not bound to a stream.** A caller can replay an old state, swap two fragments or feed one twice. The program cannot tell. One test shows that a duplicated fragment simply changes the figures. The only help offered: while status is 0, bytes fed = total + carry_len, which a caller can check for itself. Generations, identities and stale events belong to the adapter work, not here.
- One consumer, one record format. Nothing here shows that every stream task fits. A record longer than nine bytes of carry would need a different state layout.
- 160 data bytes per call, because 96 bytes of the window carry the state and header.
- The CRC is an accident detector, not authentication. Status 1 says the bytes parsed. It says nothing about who sent them.
- W is 76,766 (plain) and 78,287 (fast) for every call. The largest charge seen is 25,684 and 17,304. A caller that funds less than W can be refused on a valid input.
- Register pressure was real. Eight state values, the fragment length and the cursor do not fit in r8–r15 next to anything else, so the request is copied to scratch and fields are read and written there. That costs 485 charged cells per call before any record is looked at. An empty call costs 912.

## Cost of a missing early exit

The table counts charged cells over complete streams fed in 160-byte fragments. The plain and fast columns use the two executable images. The final estimate subtracts iterations after the answer is known and adds one cell per early exit, leaving W unchanged. No BREAK instruction exists in either profile.

| Stream | Bytes | Records | Plain | Fast path | BREAK est. | Of which CRC |
|---|---:|---:|---:|---:|---:|---:|
| `spec/1.md` code points (99 % one-byte records) | 5,524 | 5,497 | 847,904 | 519,987 (−39 %) | 704,814 (−17 %) | 254,104 |
| Random 32-bit values (mostly five bytes) | 4,001 | 812 | 376,672 | 384,198 (+2 %) | 358,177 (−5 %) | 184,046 |
| Random 64-bit values (nine or ten bytes) | 4,002 | 422 | 348,995 | 353,011 (+1 %) | 340,887 (−2 %) | 184,092 |

The plain image charges 148 cells per one-byte record and the fast path charges 88. In the plain path `varint_get` uses 70 cells including 27 for nine idle iterations. The fast path costs 13 additional static cells. A caller with many long records may prefer the plain program.

Constant loads occupy 78 of the 240 cells of `tally.emp`. CRC computation costs 46 charged cells per byte in both programs. These counts give no bound on elapsed time. The early-exit estimate applies only to these loops.

## Reproduce

From the repository root, retain the library paths used by the checks.

```text
python library/stream/build.py --check
python library/stream/check.py
python library/stream/check.py --mutate
```

Results are the same with `-O`. `vectors.json` holds 64 requests per image in the library's format (field names of the native runner, no input above 256 bytes, the last seven are budget and length edges).
