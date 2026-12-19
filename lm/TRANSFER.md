# Transfer of learned statistics

Can an initial state learned from one document reduce the encoded size of a
different one after discarding the donor's text, match index and hash slots?
RoBird transfers only the [estimator and mixer words](FORMAT.md). It keeps
learning after the transfer. This design excludes the donor's explicit match buffer from
learned initialization. The learned words can retain local patterns.

[Filtered samples](measurements/filtered.json) · [Contiguous samples](measurements/contiguous.json) · [Shuffled controls](measurements/controls.json) · [Bit replay](measurements/bits.json) · [Guest record](measurements/pcpos.json)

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

## Contiguous blocks

A second experiment avoids stitching. The donors are the first 65,536 bytes of
enwik8 and the first 65,536 bytes of the [ZPAQ 7.15](https://mattmahoney.net/dc/zpaq.html)
source file `libzpaq.cpp`. The latter is read as bytes only. Each source contributes
ten non-overlapping, contiguous 16 KiB targets. Wikipedia offsets are 5,000,000
plus 10,000,000 times the zero-based index. C++ offsets span 65,536 through
256,481 at uniform spacing rounded down. The first C++ target immediately follows
its donor. Natural repeated substrings remain in these inputs.

| Target | Cold | Wikipedia prior | C++ prior | Shuffled Wikipedia | Shuffled C++ |
|---|---:|---:|---:|---:|---:|
| Wikipedia | 54,102 | 52,798 | 53,765 | 54,307 | 54,620 |
| C++ | 38,079 | 37,469 | 37,385 | 38,938 | 38,583 |

Numbers are summed frame lengths in bytes. The hosts agreed on both priors and the
60 cold and ordered cases, including every encoded and decoded file. Shuffled
columns use the Rust twin only.
The matching prior beat cold encoding on all 20 blocks. The median saving was
132 bytes for Wikipedia and 67 for C++. The matching prior also beat the other
prior in all ten Wikipedia cases, with a median advantage of 99.5 bytes.
For C++ it won seven, tied one and lost two, with a median advantage of **two
bytes**. That weak second result does not justify treating a domain label as a
reliable rule for choosing a prior.

Using the Wikipedia prior throughout costs 90,267 framed bytes versus 92,181
cold. Matching both domains costs 90,183. The second prior buys 84 bytes of
frame savings and costs another 46,108 bytes to distribute. Even the single
prior does not pay for itself here. Each domain has only one donor and one source.
These are descriptive paired differences. Overlap of vocabulary, recurring file
structure and repeated code can all contribute. The experiment does not establish
a population success rate or a general theory of specialization.

## Interpretation of continuation

The [separate twin experiment](https://github.com/KirtusJ/emperor-lang/blob/b5b6d190af777856c6d2f79bde62b0012f65f67f/lm/twin.rs)
uses a different boundary. Its warm arm keeps the donor's history and current
context. Frozen still advances match memory. Small clears slots and match
entries, but keeps rolling context, position, previously resolved addresses
and both refinement tables. It measures a different object from an RBP1 restart.

A control at 11/10 with an empty donor tested the bytes
`flight flight flight. a bird in the hand. ` repeated 16 times, including the
space after the final period. Clearing slots after resolving them, as in small,
and starting a fresh model with only the same estimator, mixer and refinement
words both produced 37-byte payloads. The payloads first differed at zero-based
offset eight. Comparing lengths alone would miss that difference.

## Reproduction

Run from the repository root after the [build](README.md#run-it).
Supply the uncompressed file. Python 3.11 or newer checks its SHA-1.
The JSON includes hashes of the derived samples and priors.

```sh
python -O lm/transfer.py /data/enwik8 out/twin --host out/host --images out/images
python -O lm/transfer.py /data/enwik8 out/twin --cpp /data/libzpaq.cpp --host out/host --images out/images
python -O lm/transfer.py /data/enwik8 out/twin --cpp /data/libzpaq.cpp --shuffled
```

Use the Windows executable names on Windows. Set `EMPEROR_SO` to the absolute library path
if the engine is installed outside `out/`. Omitting both engine arguments runs only
the Rust twin. See [the measurement record](RESULTS.md) for the cold full-file benchmark.

## Bit-level replay

[The checker](check_bits.py) uses the unmodified bit image. For the inclusive
pre-step range [L,H], write D = H − L and q = floor(D / 4096). The predictor
chooses an integer p between 1 and 4095. It splits at L + qp. If k bytes were
emitted, divide the observed post-step **width** by 256^k to undo normalization.
The result must be qp + 1 for a one bit or D − qp for a zero bit.

When q is positive, the observed width and input bit determine p uniquely. When
q is zero, every p selects the same cut. The checker also replays both range
endpoints and every emitted byte from the twin trace, and rejects a purposely
changed first probability. The two runs used the same 4,096 input bytes.
All 65,536 transitions matched. One cold transition could not identify p.
The other 65,535 inferred values matched. This only exercises those traces.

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
