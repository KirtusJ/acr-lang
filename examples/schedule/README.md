# Scheduler variants

These three Profile 1 programs take the same seven bytes as the [Rook 02 proposal](https://github.com/KirtusJ/emperor-lang/blob/04ec04e3a717533f8a9fe9d44199b0f8c6592f48/experiments/rook-02/programs.py). The application contract below fixes the output of a sufficiently funded invocation. Changes in structural cost, diagnostics and traps at a particular budget remain observable.

| Input offset | Meaning | Range |
|---|---|---|
| 0 | First candidate | 0–2 |
| 1 | Message slot, empty or full | 0–1 |
| 2 | Beacon cooldown | 0–3 |
| 3 | Paused | 0–1 |
| 4 | Exclusion mask | 0–7 |
| 5 | Failed job plus one, or zero | 0–3 |
| 6 | Command byte | 0–255 |

Reset (114) clears the exclusion mask first. A nonzero failure then sets its bit, including on a reset. Pause (112) toggles the pause flag. Halt (104) returns job 4. Pause returns job 3, idle. Otherwise decrement positive cooldown and scan cyclically from the first candidate. The eligible jobs before exclusion are source (0) for an empty slot or sink (1) for a full slot, and beacon (2) when cooldown is now zero. Select the first eligible unmasked job, advancing the cursor past it, or idle with unchanged cursor. Selecting the beacon reloads cooldown to three. The five output bytes are the updated first five fields. The caller still owns the message slot and updates it after a successful job.

| Image | Cells | Structural bound | Transformation |
|---|---:|---:|---|
| [pool.emp](pool.emp) | 93 | 115 | Keep common constants in registers. Use initial r8 as zero. |
| [select.emp](select.emp) | 82 | 100 | Replace selected conditional assignments with predicate-driven selection. |
| [shift.emp](shift.emp) | 75 | 93 | Compute the failure bit by shifting and the decrement by selection. |

The constant registers for 0–4 are r8, r7, r13, r10 and r15. The last four are populated while reading the input. Copies still cost a cell. The second program may compute values that an untaken branch previously skipped. XOR and OR remain in range. The largest speculative eligibility sum is six.

The third program uses `(1 << failure) >> 1`, producing 0, 1, 2 or 4. The previous range check is essential. For the cooldown, r11 starts at zero and receives one only for a positive count. Subtraction therefore cannot underflow. The code later reuses r11 for eligibility. Moving either use past a conflicting assignment can silently change the policy.

Run [the comparison](../../tests/rook.py) from the repository root. See the [review](https://github.com/KirtusJ/emperor-lang/tree/8274521037bcf48364865471e07573e11fab0ecf/review/rook.md) for the pinned input, traces, failure cases and limits.
