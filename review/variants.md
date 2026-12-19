# Validation and dispatch experiments against B5

[Plan](../bench/plan2.md) · [Experiment](../bench/variants.py) · [Paired observations](../evidence/variants/variants-60491.json) · [All summaries](../evidence/variants/summary.csv)

The review identified three useful experiments. The strongest result on this host is the effect of a direct dispatch tree on mixed programs. Constant loads favor the previous ordered chain. The B6 programs retain the B5 engine. These builds are research fixtures.

## Measurements

Each number is Windows candidate elapsed time divided by B5 time for the same number of requests. Each instruction stream is validated on every call. The middle half is the 25th to 75th percentile of 280 paired ratios. The final column gives the range of medians over 40 placements. Each placement has seven pairs. Ratios below one favor the candidate.

| Change | Request | Median | Middle half | Placement medians |
|---|---|---:|---:|---:|
| Delay initial clear | Bad magic | 0.549 | 0.530–0.564 | 0.522–0.595 |
| Delay initial clear | Bad first cell | 1.004 | 0.980–1.030 | 0.884–1.046 |
| Direct memory cost | Executed memory cells | 0.907 | 0.825–0.957 | 0.797–1.234 |
| Direct memory cost | Skipped memory cells | 0.694 | 0.661–0.744 | 0.638–0.765 |
| Direct memory cost | Ordered check | 1.021 | 0.924–1.087 | 0.854–1.114 |
| Dispatch tree | 1,023 constants and RETURN | 1.112 | 1.048–1.178 | 1.024–1.221 |
| Dispatch tree | Mixed 1,024 cells | 0.833 | 0.798–0.867 | 0.769–0.938 |
| Dispatch tree | Reverse sort | 0.469 | 0.416–0.506 | 0.379–0.509 |
| Dispatch tree | Rook 02 | 0.807 | 0.779–0.836 | 0.760–0.855 |
| Dispatch tree | Rewritten scheduler | 0.782 | 0.763–0.805 | 0.734–0.816 |
| Dispatch tree | Full grid raster | 0.567 | 0.521–0.603 | 0.503–0.628 |
| Same entry, shifted mailbox | RETURN | 0.755 | 0.705–1.396 | 0.651–1.546 |

The fixed sample is one run on a shared Windows 11 machine, Intel family 6 model 142, CPython 3.14.7. Other work including proof development occurred on this host. There was no core pinning or frequency control. Ratios are descriptive. These are repeated warm requests in a single process. No timing inference about PCP-OS, end-to-end scheduling or other machines follows.

Each workload has 11 comparisons in shuffled blocks with both entry orders, four entry offsets modulo 4096 (0, 16, 32, 48) and five mailbox offsets (0, 16, 32, 48, 4080). Two code slots per alignment reverse the order of the builds. Both members of a pair use the same mailbox except the offset control, which adds 16 modulo 4096. That choice samples shifts in one direction unevenly. Its median is not an estimate of an optimal alignment. The duplicate-text and exact-repeat controls are named base and same. The time covers only the host batch loop and calls. Setup, three warm calls, result checks and clearing by the harness are outside each timing. The engine clears are inside. A nonzero private area is checked at setup and during correctness testing. Successive timed calls inherit zeroed private storage.

## Construction and checks

| Build | Bytes | Change from the 2,325-byte reference |
|---|---:|---|
| defer | 2,327 | Initialize private bytes after a legal header |
| memory | 2,331 | Use the ordinary cost increment for 0x40–0x45 |
| tree | 2,426 | Split execution into five opcode groups with direct branches |
| combined | 2,434 | All three |
| split | 2,446 | Combined, initialize 0–3071 before validation and 3072–5375 before execution |
| bounded | 2,446 | Like split, initially clear only 0–703 |
| tail | 2,325 | Clear 704 qwords at entry, changing only an immediate |
| short | 2,325 | Clear 672 qwords at entry, changing only an immediate |

Every build retains the 288-byte result clear and the 6,144-byte final scrub. The delayed passes reset the fill register. A Profile 0 return in this engine also copies all 256 staged bytes. In bounded, the target table can be dirty when validation begins. The IF slot is assigned at ELSE or END, the ELSE slot at END, and the REPEAT and loop END slots at the matching close. An IF close requires no back edge. This argument relies on complete validation, an unmodified image and disjoint scratch. The instruction emulator also checks each private read for a preceding write to every byte in that invocation.

The packed validator admits a memory operation to the ordinary increment only after its profile, placement and fields have passed. The frame cost is at most 1,048,576 before the increment and cannot wrap at that step. The shortcut must still reject excessive cost inside an untaken branch. The experiment preserves all memory bounds checks on execution.

Each of the nine builds passed 709 bounded emulations and 1,914 native requests. The two faulty controls stopped in emulation. Ignoring memory cost produced W = 5 instead of 6 on the zeroed scratch example. Clearing 671 qwords caused an uninitialized eight-byte read at private offset 5368 even for RETURN. The first reporting attempt printed only 24 bytes, hiding the change to W. The corrected diagnostic includes 28 bytes. Each of the nine subsequent offline PCP-OS boots passed 710 fixtures including the million-step case and the application sweeps in the [guest](../pcpos/check.s). See the [guest reports](../evidence/variants/). All are tests under the mailbox assumptions.

The memory and dispatch variants also move instructions. A size-preserving change to the first clear controls text positions while changing work. The experiment has yet to isolate an equal-volume change to the clear itself. It cannot assign timing differences to a single microarchitectural cause. Repeating the experiment on a quieter host and testing a shallow fast path for constants are reasonable next comparisons.

## Replay

Run the first command on the archive. For a fresh experiment use the Windows x64 tools for B5 and fetch the pinned [Arcade](arcade.md) and [Rook](rook.md) objects. No checkout of proposal code is needed. Omit --work for host only. Omit --proposals to drop grid and Rook. Omit --seed to skip timing. The guest harness writes scratch inputs under out, so run it separately from other guest builders.

```text
python -O bench/report2.py
python -O tools/build.py
python -O bench/variants.py --proposals --work PCP_LAB_ROOT --seed 60491
```

The report script reconstructs the shuffled pairing schedule, checks completeness and compares quartiles and placement ranges with the saved CSV. It checks the recorded guest metadata and projection pairs. It cannot authenticate a machine run. The experiment reassembles private copies, checks the B5 byte pin and tests the candidates before timing.
