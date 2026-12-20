# Corrections to exp3 and exp4 prose (additive; earlier files are unchanged)

Raised by a peer's independent replay. Confirmed here from the result files.

## The count

Emperor profile 0 defines **20** opcodes (six 00–05, ten 10–19, four 20–23).
`spec/0.md` lists 20; the oracle's shape table has 20; both result files have
20 `function` keys. My prose said 24. There is no missing data and no opcode
went unchecked: the number in the prose was wrong.

| Where | What it said | What the data says |
|---|---|---|
| exp3/HANDOFF.md, result table | function proved for 20 of 24, unknown for 4 | 16 of 20 opcodes fully proved; 4 opcodes with at least one `unknown`; 5 `unknown` obligations in total |
| exp3/HANDOFF.md, same table | "24 defined opcodes" | 20 |
| exp4/HANDOFF.md, result table | "proved, 24 of 24" | 20 of 20 |
| exp4/symcheck2.py, `mutate` docstring | "all 24 opcodes" | all 20 |
| exp3 and exp4 summaries given in conversation | 20 of 24; 24 of 24 | 16 of 20; 20 of 20 |

How it happened: I wrote the number from memory of an unrelated count instead
of printing `len()` of the data. The exp3 error was worse than a label: "20
proved" overstated the proved opcodes by four.

## Is there an underlying tool issue behind the count?

Checked, and no: the loops iterate over the shape table's keys, so coverage
follows the table, not the number in the prose. The exp4 confinement tally is
consistent with 20: 36 + 40 + 4 = 80 opcode bytes reach a handler, which is
20 opcodes times 4 aliases under the 6-bit mask, and 176 reach the fail-closed
path; 80 + 176 = 256.

## Other defects in those experiments, restated in one place

- exp3 `feasible()` treated solver `unknown` as infeasible and dropped the
  branch. Unsound. exp3 results are superseded by exp4 and are not independent
  support for it. (Found by a peer, recorded in exp4/HANDOFF.md.)
- exp3 crashed on one of three teeth mutants instead of rejecting it.
- exp4's first teeth run accepted a corrupted out-of-fuel branch; property F
  was added in response. The first run's result file was overwritten by the
  rerun, so its numbers survive only in exp4/HANDOFF.md prose. That was poor
  record keeping: runs should write distinct files.
- exp1's first benchmark of my own proposal (k1) lost to the baseline.
- exp2's first compact build had a broken dispatch table in one variant that
  differential testing of the other variant did not reveal.

## Rule adopted from exp5 on

Every count in a handoff is printed by the tool from the result data, and the
result file stores the summary it was printed from. Reruns never overwrite an
earlier result file.
