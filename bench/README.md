# Measuring Emperor

For checked x86-64 functions, see [Windows DLL calls against optimized C](x64/README.md). [Folio navigation and page display](x64/folio/README.md) measures session actions and off-screen frames. The measurements below cover the portable profiles.

A step is one instruction fetched by the Emperor engine. It is not one processor instruction or a unit of time. Validation scans the entire image before any steps are charged. Command startup, file I/O, calls into the engine, output handling and computation should be measured separately.

[Varied-input dispatch measurements](dispatch.md) cover the standard runner and an optional comparison tree. They include scientific workloads, 32 placements and a separate check of the two machine-code dispatch sequences.

## Dispatch and validation

Each row compares paired runs of two implementations on the same Windows x64 host. The reference uses an ordered sequence of opcode comparisons. The alternative uses a tree of direct branches. Each invocation validates the program and clears private storage. Ratios below 1 favor the alternative. The middle half contains the 25th through 75th percentiles of 280 paired ratios.

| Workload | Median elapsed time ratio | Middle half |
|---|---:|---:|
| 16-byte reverse sort | 0.469 | 0.416–0.506 |
| Bounded loop | 0.503 | 0.454–0.540 |
| Greatest common divisor | 0.535 | 0.499–0.574 |
| Memory operations | 0.605 | 0.588–0.631 |
| Scheduler | 0.807 | 0.779–0.836 |
| Mixed 1,024-cell program | 0.833 | 0.798–0.867 |
| Late invalid instruction | 1.000 | 0.976–1.024 |
| 1,023 constants and return | 1.112 | 1.048–1.178 |

The programs with loops spend more of each call executing instructions. A constant appears near the beginning of the ordered chain, which helps explain why this case favors the reference. The experiment changes layout as well as control flow. The measured ratios do not isolate a single cause.

The [test code](variants.py), [paired observations](../evidence/variants/variants-60491.json), [summary](../evidence/variants/summary.csv) and [analysis](report2.py) include placement controls and alternative validation strategies. Each workload used 40 placements and seven pairs per placement on one shared Windows 11 host. Requests were repeated within a process. There was no core pinning or frequency control. Do not extrapolate to a different processor, cold start or elapsed time on a physical target.

## Validator comparison

A separate experiment compares a compact validator with a direct one at a shared buffer address. Across five runs, median ratios ranged from 0.735 to 0.740 on a mixed 1,024-cell program, 0.955 to 0.961 on sorting and 0.992 to 1.003 for early operand rejection. [Measurements](../evidence/b3/ratios.json) · [Analysis](analyze.py).

## Reproducing the measurements

The 2,325-byte engine belongs to the [B3 record](../tests/receipt3.py) and the [archived dispatch experiment](report_dispatch.py). Those checks preserve the original measurements. New benchmarks assemble the reference engine from the current source, compare it byte for byte with `out/compact.bin` and record the actual size and digest. A different build needs its own measurements.

On Windows x64 with Python 3.11+, LLVM, Unicorn and pyelftools, run `python -O tests/engine_build.py` to [check a changed build](../tests/engine_build.py). The test appends a byte in a temporary copy of the assembly, then substitutes a stale binary of the same length.

From the repository root, `python -O bench/report2.py` recomputes the dispatch summaries from the stored observations. Run `python -O bench/analyze.py` for the validator ratios. Neither command starts a fresh timing experiment.

For a new Windows x64 run, follow the [test setup](../tests/README.md) and build with `python -O tools/build.py`. Then run `python -O bench/variants.py --seed 60491 --rounds 7` for the bundled programs. Its output goes under `out/`. The complete archived workload also used `--proposals`. That option expects the [scheduler](https://github.com/KirtusJ/emperor-lang/tree/04ec04e3a717533f8a9fe9d44199b0f8c6592f48) and [grid](https://github.com/KirtusJ/emperor-lang/tree/3068a5df7682c61cc92c9cadc00d221e21f23227) Git objects to be available locally. The optional tests read the pinned program bytes without running code from those trees. Omit the option for a source archive.

## Interpreting a comparison

Keep input and output semantics, algorithm, host, workload, error behavior, call boundaries and correctness checks fixed. Vary inputs and include failing cases. Report any reused admission result and account for the cost of maintaining its validity. Record program size, engine size, scratch space, caller storage and the time or instruction counts separately. No current benchmark supplies a worst-case deadline or a general speed ranking against another language.

[Binary authorship](authorship/README.md) measures a different question. Its trials examine whether directly specified images perform their assigned functions.
