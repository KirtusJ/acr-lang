# Weighted selection over a sequence of pages

A caller supplies nonnegative integer weights and a zero-based ticket. The answer is the unique index whose half-open interval contains that ticket. With a uniform ticket below the total, index *i* is chosen with probability *weight[i] / total*. Generating an unbiased ticket remains the caller's responsibility.

[Program](rank.emp) · [Emitter](emit.py) · [Host](choice.py) · [Tests](check.py) · [Lean contract](Rank.lean) · [Profile 1](../../spec/1.md)

## Interface

Each invocation takes exactly 32 little-endian unsigned 64-bit words.

| Word | Meaning |
|---|---|
| 0 | Sum of every preceding page, initially zero |
| 1 | Unchanged global ticket |
| 2 through 31 | Thirty successive weights |

The 8-byte output is the new sum. The scalar return is the number of cumulative **upper** endpoints on this page that are at most the ticket. Sum these counts across all pages to obtain the selected index. Process every page, including those after the first hit. An addition outside the unsigned range traps with status 33. A successful page alone certifies neither a valid ticket nor a complete distribution.

For weights (0, 2, 0, 3) the upper endpoints are (0, 2, 2, 5). Ticket 2 skips the first three entries. Pad **only the final page**, on the right with zeros. Its extra endpoints equal the final total, which exceeds any valid ticket. Interior padding changes positions. Zero weights in the original table remain real positions.

The host accepts immutable tuples of 1 through 65,536 integers, checks the declared total against the final sum, and publishes no provisional choice. A wrong total, invalid ticket or failed page invalidates the operation. Use a separate workspace per concurrent caller. Reusing an image across unrelated tables does not retain their weights. Trusted native libraries and immutable input during each invocation are essential.

## Work and verification

The program has 17 cells and 152 bytes including the header. It uses a sticky flag that becomes one when the cumulative sum first exceeds the ticket. Unsigned checked addition prevents it from becoming false later. The image counts flags and subtracts that count from 30. Every valid call takes 7 setup steps, 30 iterations of 7 steps and 3 final steps. Both the successful charge and static bound are 220. At the table limit the host issues at most 2,185 calls or 480,700 steps. Host validation, ticket generation, packet copies and per-call image validation are additional costs. Fixed steps do not imply constant elapsed time.

The Lean file proves existence and uniqueness of the interval, the check on the sum, composition across pages and invariance under final padding. It quantifies over lists of natural numbers. The layout hypothesis requires that the flattened pages equal the original weights followed by zeros. Byte decoding, the emitter, the x86 implementation and the calling code remain outside the proof.

From the Emperor root on x86-64 run the following commands.

```sh
python -O tools/build.py
python -O library/choice/check.py
lean library/choice/Rank.lean
```

Add `--rust` to the check for the Windows reference adapter. Add `--work WORK` for an offline PCP-OS boot with the [guest prerequisites](../../tests/README.md). The checker compares complete 288-byte records and guards against stale results. The [recorded run](checks.json) includes 1,054 page cases, 6,063 valid tickets across small and boundary tables, 12 rejected tables and an injected missing native write. The 124 guest cases augment the shared suite. The serial digest records a specific boot and can vary.

The image and wrapper are used by the [RoBird word model](https://github.com/KirtusJ/RoBird/tree/main/english). This library has no model dependency.
