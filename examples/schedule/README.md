# Scheduler variants

These three profile 1 programs accept a seven-byte scheduler state. The application contract below fixes the output of a sufficiently funded invocation. Changes in structural cost, diagnostics and traps at a particular budget remain observable.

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

Build the engine with `python -O tools/build.py` from the repository root. Run `python -O tests/rook.py` for six command bytes at each admissible state, or append `--all` for all 256 command bytes. The [comparison](../../tests/rook.py) checks the results against a direct policy calculation. It also compares selected complete replies with the [execution records](../../evidence/rook/).

The complete admissible space has 393,216 inputs per program. Each of the three images matched the policy for all these inputs. Under a uniform traversal, `shift.emp` used 27,137,760 cells in total, `pool.emp` used 28,875,840 and `select.emp` used 29,594,976. The smaller bound of `select.emp` compared with `pool.emp` did not imply a lower total. These are charged steps, with ample credit for each invocation.

An optional comparison uses the [Rook fixture](https://github.com/KirtusJ/emperor-lang/tree/04ec04e3a717533f8a9fe9d44199b0f8c6592f48/experiments/rook-02). Add `--rook DIRECTORY` with the four files `policy.emp`, `source.emp`, `sink.emp` and `beacon.emp` from that directory. The test checks each digest before interpreting the bytes. See [test setup](../../tests/README.md) for dependencies and guest requirements.
