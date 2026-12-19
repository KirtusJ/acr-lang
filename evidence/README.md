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
| [b7](b7/) | Files, language tools and standalone evaluator | [Flow](../tests/flow.py) · [Tools](../tests/develop.py) · [Fragments](../tests/source.py) · [Rust](../tests/reference.py) |
| [Numerical tests](b7/dot32-full.json) | Exact dot product and [single-bit changes](b7/dot-mutations.json) | [Kernel](../science/README.md) · [Proof dependencies](b7/dot-proof.json) |
| [variants](variants/) | Alternative dispatch and validation paths | [Experiments](../bench/variants.py) |

Names such as `b3` identify a fixed set of bytes, independent of the language profile. Retaining original identifiers avoids silently attributing a measurement to different code. Machine-readable captures can include historical names and encodings.

The evidence does not assume independent hardware. A digest can establish agreement with a copy held by the reader. It cannot establish the accuracy of the underlying measurement.
