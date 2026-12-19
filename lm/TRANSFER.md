# Transfer of learned statistics

Can an initial state learned from one document reduce the encoded size of a
different one after discarding the donor's text, match index and hash slots?
RoBird transfers only the [estimator and mixer words](FORMAT.md). It keeps
learning after the transfer. This design separates use of the explicit match
buffer from learned initialization. The learned words can retain local patterns.

## Controlled prefixes

The first 65,536 bytes of [enwik8](https://www.mattmahoney.net/dc/textdata.html)
form the donor. The shuffled control preserves its exact byte histogram. All arms
use 15/14 tables. Each target starts in fresh memory. The table reports actual
frame sizes in bytes, including 8 bytes of cold or 28 bytes of conditioned overhead
(counting the four-byte range flush). Transferring the prior costs 46,108 additional
bytes once. The Emperor host and Rust twin matched on the priors, every encoded
and decoded file and the final word fingerprints. Each decode recovered its input.

| Target | Input bytes | Cold | Ordered | Shuffled |
|---|---:|---:|---:|---:|
| Wikipedia | 1,024 | 537 | 512 | 531 |
| Wikipedia | 4,096 | 1,715 | 1,635 | 1,706 |
| Wikipedia | 16,384 | 5,898 | 5,750 | 5,909 |
| Python | 1,024 | 615 | 593 | 613 |
| Python | 4,096 | 1,524 | 1,481 | 1,546 |
| Python | 16,384 | 3,973 | 3,901 | 4,054 |
| Seeded noise | 1,024 | 1,042 | 1,078 | 1,076 |
| Seeded noise | 4,096 | 4,130 | 4,180 | 4,186 |
| Seeded noise | 16,384 | 16,456 | 16,518 | 16,531 |

The 16 KiB targets together cost 26,327 bytes cold and 26,169 bytes with a
previously shared ordered prior. Including one copy of the prior raises the
total to **72,277 bytes**. For any group of files sharing one unchanged prior,
total framed savings must exceed 46,108 bytes to save space overall. Counts include
the 20 extra bytes per conditioned frame already.

The three lengths per target are nested. The Wikipedia and Python fixtures use
256-byte chunks with no exact 16-byte substring shared with either donor, including
across joins. This removes some boilerplate and creates artificial seams. Common
shorter strings remain. The noise result shows a cost of initialization on one
mismatched input. Nothing here establishes semantic generalization.

## Reproduction

Run from the repository root after the [build](README.md#run-it).
Supply the uncompressed file. Python 3.11 or newer checks its SHA-1.
The JSON includes hashes of the derived samples and priors.

```sh
python -O lm/transfer.py /data/enwik8 out/twin --host out/host --images out/images
```

Use the Windows executable names on Windows. Set `EMPEROR_SO` to the absolute library path
if the engine is installed outside `out/`. Omitting both engine arguments runs only
the Rust twin. See [the measurement record](RESULTS.md) for the cold full-file benchmark.

## PCP-OS fixture

```sh
python lm/pcpos/check.py /path/to/work out/twin
```

The [guest runner](../tools/guest.py) requires its matching research VM, QEMU, UEFI
firmware and Python filesystem tools. The freestanding [fixture](pcpos/transfer.c)
uses a bounded sparse word store. It trains from 256 bytes, compares every one of the
23,050 retained words to the Rust twin, clears memory, installs the learned words,
encodes a different 256-byte input, clears and reinstalls again, then decodes.
The offline guest and parent agreed on the 40-byte range payload. The guest checked
the round trip and exactly 9,222 engine calls. This tests the model and the transfer
slice. The guest bypasses the disk file envelopes.
