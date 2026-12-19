# A profile 0 evaluator written in profile 1

[Image](eval0.emp) · [Generator and differential sweep](../../tests/meta.py) · [Mutation check](../../tests/meta_mutations.py) · [Profile 0](../../spec/0.md) · [Profile 1](../../spec/1.md)

[eval0.emp](eval0.emp) is an Emperor program that evaluates Emperor programs. It is a profile 1 image of 638 cells and 5,120 bytes. Its input carries a complete profile 0 image, that image's input and a budget. Its output is the first 24 bytes of the reply the [profile 0 contract](../../spec/0.md) assigns to that request. It validates the guest image in the contract's order, executes it with checked arithmetic and reports guest failures as data.

| Input | Output | Integer | W |
|---|---|---|---:|
| 256-byte envelope | Guest status, offset, steps, output count and value, 24 bytes | Guest status | 11133 |

The guest's output buffer and reserved bytes are always zero under profile 0 and are omitted.

## Envelope

| Offset | Bytes | Content |
|---:|---:|---|
| 0 | 2 | Guest image length I |
| 2 | 2 | Guest input length D |
| 4 | 4 | Guest budget |
| 8 | I | Guest image |
| 8 + I | D | Guest input |

I + D must not exceed 248. That admits at most 29 guest cells with empty input. Bytes after the guest input are ignored. Lengths are taken from the envelope and compared with the guest header exactly as a transport length would be. An envelope whose parts do not fit makes the evaluator itself trap 37. Every other envelope gives a successful evaluator call, including when the guest is rejected or traps.

## Run it

Build the engine once with `python -O tools/build.py`. The arguments are a guest image, its input in hexadecimal or a dash, and an optional budget.

```text
python -O tests/meta.py --run examples/direct/credit.emp 0a0000000000000004000000000000001200000000000000
```

```json
{"status": 0, "offset": 4294967295, "steps": 14, "size": 0, "value": "14", "evaluator": {"steps": 3125, "bound": 11133}}
```

These are the status, steps and value that the [native runner](../../README.md#run-a-program) reports for the same program. The engine fetched 3,125 evaluator cells to perform 14 guest steps. A guest budget one step short of a return gives the same trap as the engine.

```text
python -O tests/meta.py --run examples/answer.emp - 1
```

```json
{"status": 32, "offset": 24, "steps": 1, "size": 0, "value": "0", "evaluator": {"steps": 547, "bound": 11133}}
```

## How the image works

Guest registers are 16 words of private scratch. Guest predicates are eight scratch bytes. A table of operand limits, one word per opcode, is written to scratch at the start of every call.

**Validation.** Emperor has no Boolean connective and no jump, so "first applicable failure wins" is computed backwards. The header checks run from lowest priority to highest and each one conditionally overwrites the status and offset. The last write that fires is the first failure in the contract's order. The same method orders the checks inside one cell. Cells are visited in ascending order under a guard that stops at the first failing cell.

**Execution.** A profile 0 guest is straight-line, so a single pass over at most 29 cells executes it. Each opcode has its own conditional block.

**Checked arithmetic without trapping.** A guest overflow must become guest status 33 and must never trap the evaluator. Each case is decided before the operation is performed.

| Guest operation | Test made first |
|---|---|
| a + b | 2⁶⁴ − 1 − b < a |
| a − b | a < b |
| a · b | ⌊(2⁶⁴ − 1) / max(b, 1)⌋ < a |
| a · 2ⁿ | 63 < n, then ⌊⌊a / 2⁶³⁻ⁿ⌋ / 2⌋ ≠ 0 |
| Input byte or word at a | a < L, then a + width ≤ L |

The two-stage shift avoids a shift by 64 when n is zero.

## Verification and limits

```text
python -O tests/meta.py
python -O tests/meta_mutations.py
```

The first command regenerates the image and compares 394,483 guest requests on two engine builds with the [executable definition](../../tools/model.py) of profile 0. All 288 bytes of the evaluator's own reply are checked, and the 24 published bytes must equal the model's. The slower Python model of profile 1 replays one request in 997. The requests are:

- every [profile 0 fixture](../../tests/cases.py) that fits the envelope;
- two-cell guests covering all 256 opcode values with twelve operand shapes each;
- the shipped [answer](../answer.emp), [successor](../successor.emp) over all 256 inputs, [prefix](../prefix.emp) over all 65,536 inputs, [reserve](../direct/reserve.emp) and [credit](../direct/credit.emp);
- 200,000 seeded random guests drawn from small register pools with boundary constants, and damaged, truncated and wrongly sized copies of many of them.

Every guest status from 0 through 13 and 32 through 37 occurs at least 625 times. The largest observed charge is 6,164 cells against a bound of 11,133. Twelve controls confirm that oversized envelopes trap 37 in the evaluator. The run takes about 30 seconds here.

The second command flips the lowest bit of every operand byte and immediate in the evaluator, 2,552 mutants in all, and requires the corpus to expose each one. 2,533 are exposed. The remaining 19 were traced by hand to changes with no observable effect and are pinned by position, so a new survivor fails the check.

| Cells | Why the mutant is equivalent |
|---|---|
| 16 through 52, eleven mutants | The table entry is stored from a register that still holds an identical value from the previous opcode |
| 90, 133, 408 | A register left stale by the change holds a value with the same effect on the test that follows |
| 205 | Unknown opcodes read table slot 37 in place of 36. Both are zero |
| 222, 298 | The diagnostic offset is written while the status stays zero. It is overwritten before any use |
| 257 | The offset of an x-field failure is formed from a register that equals one exactly when the failure fires |
| 312 | A stale guard admits the execution stage, where the per-cell guard on status stops every cell |

Three real gaps were found this way and closed with added requests: a bare 16-byte header claiming zero cells, envelopes that exceed the room, and the returned scalar.

Those three gaps show that a clean differential run did not imply a complete corpus, and the same can be true of what remains. The mutation check covers one bit per field and no opcode byte. The equivalence arguments are informal. No Lean statement covers this image. The evaluator handles profile 0 only and reports a profile 1 guest as unsupported profile, status 4, where the engine would accept it. Guests above 29 cells, or whose image and input together exceed 248 bytes, cannot be presented. The model and the evaluator were both written from the same specification, and the evaluator was written with the model in view, so a shared misreading would go unseen. The engine that runs the evaluator is the same trusted engine. This is a second description of profile 0 in Emperor itself. It adds no independent assurance about the engine.
