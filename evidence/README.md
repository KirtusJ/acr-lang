# Execution records

These files are data for repeatable comparisons. Do not install recorded firmware or run archived binaries on physical machines. Build the source locally and use the [test guide](../tests/README.md).

| Set | Subject | Check |
|---|---|---|
| [b0](b0/) | Scalar instructions and diagnostics | [Scalar receipt](../tests/receipt.py) |
| [b1](b1/) | Structured control and staged writes | [Structured receipt](../tests/receipt1.py) |
| [b2](b2/) | Cyclic scheduler after UEFI handoff | [Firmware receipt](../tests/receipt2.py) |
| [b3](b3/) | Compact validator and placement-controlled timings | [Compact receipt](../tests/receipt3.py) |
| [b4](b4/) | Direct binary programs | [Program receipts](../tests/receipt4.py) |
| [b5](b5/) | Rust caller and byte-level proof checks | [Binding and proof receipts](../tests/receipt5.py) |
| [b6](b6/) | Library, state carry and checked construction | [Library receipts](../tests/receipt6.py) |
| [b7](b7/) | Files, language tools and standalone evaluator | [Recorded streams and local captures](../tests/receipt7.py) · [Flow](../tests/flow.py) · [Rust](../tests/reference.py) |
| [Numerical tests](b7/dot32-full.json) | Exact dot product and [single-bit changes](b7/dot-mutations.json) | [Kernel](../mathematics/README.md) · [Proof dependencies](b7/dot-proof.json) |
| [b8](b8/) | Counted records, binary32 rounding and the Rust evaluator | [Three guest streams](../tests/receipt8.py) · [Application tests](../tests/sequence.py) · [Count and credit](b8/fold-proof.json) |
| [b9](b9/) | A program producing another program and a reserved-register variant | [Two guest captures](../tests/receipt9.py) · [Coverage and limits](../library/packer/verification.md) · [Root proof](b9/integer-root.json) |
| [Rounded results](b8/round32-full.json) | Binary32 conversion and [valid instruction changes](b8/round-faults.json) | [Rounding](../mathematics/round32.md) · [Proof dependencies](b8/round-proof.json) · [Guest replies](b8/run_round32.json) |
| [Saturating multiplication](b8/saturate.json) | Clamped product and two overflow indicators | [Instruction proof](../proof/Saturate.lean) · [File and proof checks](../tests/saturate.py) |
| [dispatch](dispatch/) | Whole-call timings with 16 distinct requests per workload | [Design and results](../bench/dispatch.md) · [Schedule and statistics](../bench/report_dispatch.py) |
| [Opcode dispatch proof](b8/dispatch-proof.json) | Engine signatures, byte windows and handler addresses | [Lean statement](../proof/Dispatch.lean) · [Verification](../tests/tree.py) |
| [variants](variants/) | Alternative dispatch and validation paths | [Experiments](../bench/variants.py) |

Names such as `b3` identify a fixed set of bytes, independent of the language profile. Retaining original identifiers avoids silently attributing a measurement to different code. Machine-readable captures can include historical names and encodings.

The evidence does not assume independent hardware. A digest can establish agreement with a copy held by the reader. It cannot establish the accuracy of the underlying measurement.
