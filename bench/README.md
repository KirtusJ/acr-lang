# Benchmarks

[Binary authorship](authorship/README.md) records 16 independent task submissions and the [composition trial](authorship/chain-plan.md) poses a separate test.

[Validation and dispatch after B5](../review/variants.md) covers private storage, memory validation and a direct dispatch tree. It includes the slower constant case and placement controls.

## Two validators on the same implementation

B3 changes admission and structural accounting without changing program semantics. Read the [plan](plan.md), [results](../review/B3.md) and [paired measurements](../evidence/b3/ratios.json). Run `python -O bench/analyze.py` for the archived data. A host timing run requires the linked images and the Windows driver.

| Workload | B3 time divided by B1 time |
|---|---:|
| Mixed 1024-cell profile 1 | 0.735–0.740 |
| 16-byte sort | 0.955–0.961 |
| Early operand rejection | 0.992–1.003 |

These are ranges of five run medians from paired repeated calls on one Windows machine at a shared buffer address. The [complete table](../review/B3.md) includes the first series in which different addresses made a slowdown look attributable to the implementation. These data cannot support a speed claim against another language.

## Comparison policy

Measured cells, emulator instruction events, elapsed time and a processor's worst-case time are different quantities. A cross-language claim needs matched input and output conventions, algorithm, host, workload, call boundaries and error semantics. Distinguish checking a fresh program on each call from running already admitted code. Account for runner size, reusable engine size and per-program image size separately. Retain unfavorable results.
