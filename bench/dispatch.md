# Opcode dispatch on changing inputs

The [standard engine](../engine/compact.s) tests opcodes in order. The optional [tree](../engine/tree.inc) tests ranges first. In this experiment the tree occupied 2,426 bytes, 101 bytes more than the standard build. Both use the same validator, operation bodies, budget accounting and 16 KiB mailbox. Both execute the same binary profiles. There is no validation cache or opcode-indexed indirect jump. A third measurement tests the constant instruction before splitting by range.

## Results

Each entry below is a median of 160 paired ratios of elapsed time to that of the standard engine. A value below one means less time. The control compares two placements of the standard engine. The last column counts placements in which the tree had a lower median time. It counts placements of this host experiment, not independent machines.

| Workload | Control | Tree | Constant first | Tree faster |
|---|---:|---:|---:|---:|
| Return only | 1.011 | 1.001 | 1.009 | 15/32 |
| Invalid header | 1.000 | 0.984 | 1.000 | 20/32 |
| 1,023 constants | 1.017 | 1.109 | 0.982 | 7/32 |
| Mixed 1,024 cells | 1.003 | 0.830 | 0.885 | 30/32 |
| Greatest common divisor | 1.003 | 0.599 | 0.664 | 32/32 |
| Sort 16 bytes | 0.999 | 0.524 | 0.589 | 32/32 |
| Sort with insufficient credit | 0.992 | 0.524 | 0.612 | 32/32 |
| Scheduler | 0.993 | 0.817 | 0.852 | 31/32 |
| Decimal records | 1.009 | 0.579 | 0.666 | 32/32 |
| CRC-32 | 1.001 | 0.673 | 0.775 | 32/32 |
| Exact binary32 dot product | 1.006 | 0.622 | 0.714 | 32/32 |
| Repeated subtraction of tiny products | 0.999 | 0.642 | 0.717 | 32/32 |

On this host, sorting and numerical work favored the tree across all placements. The constants case took 10.9% longer at the median. Testing opcode 1 first recovered most of that cost but took more time on the numerical workloads. The standard path remains the default. The tree is an option for applications that can measure their own instruction mix, processor and deployment environment.

## Method

The [driver](dispatch.py) prepares 16 distinct requests for each workload. An input, an image or a budget changes between requests. All implementations receive the same sequence. For example, the constants case changes the image and the sort case changes the data. A [Windows x64 loop](sequence.s) visits all 16 mailboxes on each pass. Each paired measurement starts from the same mailbox addresses and initial bytes, followed by a warm-up pass. The timed batch repeats those same requests. Full validation, private clearing, execution and return are included. Process startup, file access and copying from the test generator are excluded.

Each batch checks total charged steps. Before and after timing the driver checks every result byte, preserved inputs, trailing guards and cleared private storage. The check observes the final contents of each mailbox. A transient earlier incorrect response with the same charge could escape detection.

There are two code slots, four entry alignments within a page and four starting mailbox offsets modulo 64, all multiples of 16. Each of five rounds shuffles 96 comparisons per workload and randomizes the order within each pair. The [analysis](report_dispatch.py) replays this schedule. The [summary](../evidence/dispatch/summary.csv) includes the quartiles of the paired ratios and the range of the 32 placement medians. See the [5,760 observations](../evidence/dispatch/dispatch_804721.json).

The measurement used one shared Windows 11 x64 host, Intel family 6 model 142 stepping 12. A CPU-intensive test of a separate library was running. The host had no core affinity or frequency lock. The pairs share data, timings and hardware conditions. They do not constitute independent samples for significance tests. Layout and control flow both change. These measurements cannot establish a portable speedup or deadline.

## Reproduction

From the repository root on Windows x64, follow the [test setup](../tests/README.md). The optional runner takes the same arguments as [the standard runner](../cmd/README.md).

```powershell
.\cmd\tree.cmd
.\out\emperor-tree.exe examples\answer.emp -
python -O bench/report_dispatch.py
python -O tests/tree.py --measured
```

The `--measured` option requires both local engines to match the archived hashes. Omit it to check a current build. The [dispatch proof](../proof/README.md) still requires the actual instruction windows and destination addresses to match its model. A change there requires a fresh proof.

For a new measurement first run `python -O tools/build.py`. Use `python -O bench/dispatch.py --measure --seed 804721 --rounds 5`. Add `--work WORK` to boot the three comparison builds on [PCP-OS](../pcpos/README.md). The driver writes to `out`. The archived measurements stay unchanged. The guest exercises functional cases and sweeps. All timing comes from the host.

The [standard](../evidence/dispatch/var_base_guest.json), [tree](../evidence/dispatch/var_tree_guest.json) and [constant-first](../evidence/dispatch/var_early_guest.json) builds each ran 709 guest cases plus byte-mask sweeps. Each passed 708 emulated cases before 1,913 native checks. A [Lean check](../proof/README.md) covers the two offered dispatch paths. It does not cover the constant-first experiment.
