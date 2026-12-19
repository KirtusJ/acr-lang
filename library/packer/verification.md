# Verifying the recipe packer

The test unit is a complete producer request, its reply and, when applicable, a second call with a new budget. The [request guide](README.md) defines the interface. The [manifest](manifest.json) gives both producer digests, sizes and costs. The language, machine interface and cost limit are those of [Emperor Core](../../spec/1.md).

## Program construction

The [model suite](check.py) checks the emitted bytes, refusals, budget limits and target results. It includes 3,273 systematic requests, 2,500 generated requests, 1,497 comparisons of plain recipes with the validator, 11 existing images rebuilt byte for byte and 63 [stored vectors](vectors.json). These groups overlap.

The [structure and operand tests](hazards.py) use a different method. They cover all 19,608 sequences of length zero through five over a seven-symbol control alphabet, 2,500 longer samples, 1,300 cost boundaries, 11,209 immediate-operation cases, 102 temporary-register cases and 700 generated programs with immediate records. These are finite checks. The reference description and both suites share authorship and parts of the [executable specification](../../tools/blocks.py). A common mistake can survive agreement.

The [limit tests](../../tests/packer_limits.py) construct 60 nested cases independently of the recipe reference. Twenty-one meet the 1,048,576-step limit exactly. The other 39 report code 23, including 13 refusals after the last record. A zero-credit probe checks whether a product passes validation. It does not execute the entire loop. Sixteen nested opener and closer pairs cannot fit in the 29 cells available before RETURN. The supported depth of the core therefore exceeds the deepest balanced target this packer can generate.

## Execution evidence

| Observation | Scope |
|---|---|
| [Producer and product](../../evidence/b9/packer-live.json) | The guest attempted 62 builds. Four stopped on credit and four declined a recipe. The remaining 54 led to a second invocation, giving 116 replies. |
| [Reserved producer](../../evidence/b9/run_reserved.json) | A separate boot tested 64 requests. The two [launch records](../../evidence/b9/launch.json) identify the application images and serial captures. |
| [Reservation checks](../../evidence/b9/reserve-tests.json) | 26,265 host calls, including 256 values at each of 88 field positions in one base request. This varies one byte at a time. |
| [Combined suites](../../evidence/b9/packer-suite.json) | The compact engine and Rust evaluator compare whole replies from the general producer with the model. The two engines also check the reserved variant on full-credit, 256-byte requests. In 25,638 eligible calls, the value and published data were preserved at exactly 398 additional steps. The other 13,628 full-credit requests of that length trapped with status 37. Counts include repeated calls. There were 17 calls with other lengths or budgets, and a separate replay of the 63 vectors. |

The [construction driver](../../tests/packer.py) also runs 4,096 additional input comparisons per target on the host. Native x86-64 and Rust replies must agree, with spot checks in the executable specification. The arithmetic expectations use Python integers. The guest receives the requests and inputs. The four sample target images are absent as contiguous strings from the guest application. This rules out one simple form of fixture reuse, without proving the origin of every computed byte.

## Faults and budget sensitivity

The [mutation test](../../tests/packer_mutations.py) changed each non-header byte of `pack.emp` by +1 and −1 modulo 256. The first pass compared status, scalar and published output with the recipe reference at full credit. Each surviving change faced all 3,673 requests. The test stopped at the first mismatch for other changes and compared full replies between the two engines throughout.

| Outcome | Changes |
|---|---:|
| Rejected during validation | 4,721 |
| Changed status, scalar or published output | 3,742 |
| Passed the first comparison | 241 |
| Total | 8,704 |

The [record](../../evidence/b9/packer-mutations.json) counts 1,398,610 paired invocations, including the unchanged controls. A [second comparison](../../tests/packer_costs.py) found that nine changes altered actual steps. At the smaller of the two charges, one program finished and the other ran out of credit. Another 19 changed only the structural bound on this battery. The remaining 213 matched the recorded behavior on these inputs. None of these classes establishes equivalence for untested requests. The [nine budget witnesses](../../evidence/b9/packer-costs.json) describe distinct changes, some using the same request. These counts concern the general producer only.

## Mathematical scope

For the [square-root image](targets/isqrt64.emp), [Lean](../../proof/IntegerRoot.lean) proves that every natural number `x` below $2^{64}$ yields a value `y` satisfying $y^2 \le x < (y+1)^2$ in a specialized execution with charge 231. The proof bounds each candidate square below $2^{64}$ and checks the encoded header, loop control and result register. The model receives a numerical input word. It assumes the input representation and starting state. The [replay](../../tests/integer_root.py) checks the 128 bytes on disk and rejects a file change, a coupled change to a comparison and its file, and coupled changes to the loop cap, END kind and return register.

The [proof record](../../evidence/b9/integer-root.json) binds the source and image digests. It does not prove the packer, the general decoder, budget failure behavior, the x86-64 implementation or the guest environment correct. No general trap-freedom result is claimed for either producer.

In the separate symbolic target model, Z3 found no counterexample for the trailing-zero and byte-order targets. It returned no verdict for the square root with a 30-second solver limit. That run did not attempt the saturating sum. The Lean proof is independent of those solver results.

## Reproduction

From the repository root, `python -O tests/receipt9.py` verifies the pinned JSON set. It reconstructs the two response streams, checks the 63 vectors, rejects twelve modified records and replays the nine budget witnesses. It also recomputes bounds on the reported step-stable subset. It reads the proof and mutation summaries. It does not run Lean, classify every change again or boot a guest.

For a fresh comparison, use the [Windows tools](../../tests/README.md), [Rust setup](../../reference/README.md), [Lean 4.19.0](../../proof/README.md) and [PCP-OS environment](../../pcpos/README.md). Install `z3-solver` for the optional solver checks. Replace `WORK` with the lab directory. Run sequentially and stop after a failure. The suite command includes `check.py` and `hazards.py --full`.

```powershell
.\cmd\build.cmd
python -O tools/build.py
python -O library/packer/build.py --check
python -O tests/packer_suite.py
python -O tests/packer_limits.py
python -O tests/integer_root.py
python -O tests/packer.py --full --work WORK
python -O tests/reserve_packer.py --work WORK
python -O tests/packer_mutations.py
python -O tests/packer_costs.py
python -O tests/receipt9.py --live
```

The live comparison checks local executable identities, serial output, launch and exit conditions, and the regenerated supporting reports. These comparisons share tools and a host. They establish reproducibility under the stated setup. They do not qualify Emperor for use in safety-critical equipment.
