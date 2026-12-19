# Binary authorship evidence

[Full experimental record](https://github.com/KirtusJ/emperor-lang/tree/8274521037bcf48364865471e07573e11fab0ecf/bench/authorship) · [Tasks](tasks.json) · [Submitted programs](submissions.json) · [Results](scores.json)

The [plan and prompts](https://github.com/KirtusJ/emperor-lang/tree/236c6d3/bench/authorship) preceded the requests. Each attempt had exactly one task. Raw submissions had to include every header byte. The other arm supplied all fields numerically, including instruction count. Serializing numeric fields did not infer or repair values.

| Format | Attempts | Complete | Parsed | Admitted | Passed all selected tests |
|---|---:|---:|---:|---:|---:|
| Raw hex bytes | 8 | 8 | 8 | 8 | 8 |
| Numeric fields | 8 | 8 | 8 | 8 | 8 |

The cases include unsigned rotation by arbitrary counts, alignment with constrained failure, span checks, compaction and byte permutation. Across the 16 submissions, 12,290 full-budget requests matched the specified function or expected trap. The 12,483 comparisons including admission and budget probes also agreed on the complete reply across the Rust evaluator, executable model and assembly. One three-argument task accounts for 6,987 full-budget cases. There were 16 submissions.

All submissions came from one source. The tasks differ between arms and many have short conventional solutions. These results do not estimate a general success rate or establish an advantage for either format. See [the scope of AI assistance](../../ACKNOWLEDGEMENTS.md) and [a separate malformed-image test](../../examples/source/README.md).

Build the [standalone evaluator prerequisites](../../reference/README.md), then run `python -O tools/build.py` and `python -O bench/authorship/grade.py` on Windows. The grader verifies submission digests, transport fields and the expected per-task result table. The full experimental record preserves the original input specifications, prompts, settings and checks of the request digests.
