# Exact statistics from a stream of decimal records

[Run the example](../../cmd/empflow.md) · [Parser](decimal.emp) · [Aggregator](aggregate.emp) · [Replay](../../tests/flow.py)

The parser accepts a sequence of canonical unsigned decimal integers from 0 through 4,294,967,295. Each ends in LF, including the last. The empty file is valid. Empty records, leading zeros on longer numbers, signs, CR, BOM and trailing spaces fail. The final result is four little-endian unsigned 64-bit values giving count, sum, minimum and maximum. All four are zero for an empty file.

## State and invariants

The low word of the parser state is zero between records. While a record is pending it is one plus the value so far. The remaining 24 bytes are zero. A pending zero has encoding 1, so a second digit fails even across a chunk boundary. EOF requires state zero. The next candidate fits in a 64-bit register before the range check because it is at most `10 × (2^32 − 1) + 10` including the offset.

A chunk may start with a terminator for a pending record. Producing m values takes at least `2m − 1` bytes when m > 0. At most 55 values fit in 110 bytes. The output count occupies byte 32. Four bytes per value start at byte 33 and end by byte 252. The remaining frame is zero.

The aggregator checks the count and padding. It obtains value i by loading eight bytes at offset `29 + 4i` and shifting right by 32. For i = 54 the load covers bytes 245 through 252. Only the upper half contributes. The first value initializes the minimum. Subsequent values update both extrema. Count and sum use checked additions. Within the file-size limit even the product of the largest possible count and largest permitted value fits in 64 bits.

## Costs and failure cases

| Image | Cells | Bytes | Structural bound | Successful charge |
|---|---:|---:|---:|---|
| Parser | 83 | 680 | 4,013 | Depends on the data and pending digits |
| Aggregator | 47 | 392 | 1,805 | 1,145 − 8m |

The parser bound is `45 + (1 + 110 × 31) + 2 + (1 + 110 × 5) + 4`. It includes a worst-case data loop and a worst-case padding loop even though their actual iteration counts sum to 110. The sum of both bounds times the number of pairs is sufficient cell credit for these images. Credit does not make malformed data admissible.

A test replaces the addend in the aggregator with the constant 1. On records 3 and 7 the new image passes all interface checks and returns count 2, sum 2, minimum 3 and maximum 7. The expected sum is 10. A second test exhausts the shared budget just before the last return. Even with all payload bytes accepted, that job publishes no result.

The [guest capture](../../evidence/b7/flow-live.json) contains 30 cases. For a 1 MiB stream repeating `1234567` and LF, 110-byte chunks required 19,070 invocations including probes and 33,807,265 fetched cells. The Windows test reads the file from disk. The PCP-OS test repeats supplied bytes in memory and exercises the same two-stage control code. It does not test the Windows file API.
