# Binary authorship evidence

[Fixed plan](plan.md) · [Tasks](tasks.json) · [Unedited submissions](submissions.json) · [Per-task results](scores.json)

The [plan and prompts](https://github.com/KirtusJ/emperor-lang/tree/236c6d3/bench/authorship) preceded the requests. Each fresh model session attempted exactly one task. Raw submissions had to include every header byte. The other arm supplied all fields numerically, including instruction count. Serializing numeric fields did not infer or repair values.

| Format | Attempts | Complete | Parsed | Admitted | Passed all selected tests |
|---|---:|---:|---:|---:|---:|
| Raw hex bytes | 8 | 8 | 8 | 8 | 8 |
| Numeric fields | 8 | 8 | 8 | 8 | 8 |

The cases include unsigned rotation by arbitrary counts, alignment with constrained failure, span checks, compaction and byte permutation. Across the 16 submissions, 12,290 full-budget requests matched the specified function or expected trap. The 12,483 comparisons including admission and budget probes also agreed on the complete reply across the Rust evaluator, executable model and assembly. One three-argument task accounts for 6,987 full-budget cases. The number of model responses remains 16.

The empirical result is narrow. There was one model family, many tasks have short conventional solutions, and the tasks differ between arms. No general reliability or comparative advantage follows. The [source experiment](../../examples/source/README.md) records a failure with a different interaction and a faulty instruction example. Earlier handoffs used different selection rules and do not enter these denominators.

Build the [standalone evaluator prerequisites](../../reference/README.md), run `python -O tools/build.py` and `python -O bench/authorship/grade.py` on Windows. The grader recomputes prompt and submission hashes, validates transport and runs the programs as data. It requires the profiles in the repository at the time of the trial. The transcripts represent recorded requests and returns. No API calls, independent receipt signatures or model reproducibility are implied.
