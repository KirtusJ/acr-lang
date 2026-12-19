# RoBird

The [standalone RoBird repository](https://github.com/KirtusJ/RoBird) maintains the language model and English generation experiments. This directory contains the byte predictor for use with this Emperor checkout.

RoBird is a byte language model for [Emperor](../README.md). It predicts the next bit,
encodes or decodes it, and adapts immediately. A small trained file can initialize the
predictor for a new document without bringing along the training text or its match index.

[How it works](#model) · [File formats](FORMAT.md) · [Transfer experiment](TRANSFER.md) · [Compression measurements](RESULTS.md)

## Run it

Use Python 3.11+, Rust and the [engine build tools](../README.md) on x86-64.
From the repository root, build the engine and enter this directory.

```sh
python -O tools/build.py
cd lm
python gen.py 15 14 ../out/images
rustc -O host.rs -o ../out/host
rustc -O twin.rs -o ../out/twin
```

With Windows Rust, use `../out/host.exe` and `../out/twin.exe` as output names.
The host loads `../out/emperor.dll` on Windows or `../out/emperor.so` on Linux.
Use `EMPEROR_SO` to select a trusted library elsewhere. Use only locally generated
images and manifests. Files in these examples go under the ignored `out/` directory.

### Train and reuse a prior

```sh
../out/host t ../out/images README.md ../out/bird.rbp
../out/host c ../out/images FORMAT.md ../out/demo.rbc prior=../out/bird.rbp
../out/host d ../out/images ../out/demo.rbc ../out/restored prior=../out/bird.rbp
python -c "from pathlib import Path as P; import sys; sys.exit(P('FORMAT.md').read_bytes() != P('../out/restored').read_bytes())"
../out/host g ../out/images README.md ../out/sample.bin n=300 seed=4 prior=../out/bird.rbp
```

The `t` command trains on the input in one pass. Its **46,108-byte prior** holds
23,050 learned words and eight bytes of framing. It can be reused across table sizes.
Encoding and decoding one document require matching target table sizes and the same prior.
Each invocation starts a new document. Only `t` writes a new prior. Omit `prior=...` for
cold operation. Generated samples can contain arbitrary bytes.

### Compare implementations

```sh
../out/twin c FORMAT.md ../out/twin.rbc slots=15 mt=14 prior=../out/bird.rbp
python host.py d ../out/twin.rbc ../out/check slots=15 mt=14 prior=../out/bird.rbp
python -O check.py --bin ../out --full
python -O check_bits.py ../out/twin
```

[The Rust twin](twin.rs) implements the predictor directly. [The Python reference host](host.py)
drives the same Emperor images as [the native host](host.rs) and independently handles framing.
Always specify table exponents when comparing them. The default twin uses 22/22 and the Python host
uses 16/16. [Tests](check.py) compare exact outputs, final word fingerprints on the two Rust paths,
bad-input rejection and sampling. The fingerprints do not prove equality of all intermediate states.
[Bit replay](check_bits.py) checks the range transition after every bit, including
steps where integer rounding hides the predictor probability.

## Model

RoBird uses [PAQ-style context mixing](https://mattmahoney.net/dc/dce.html).
[The generator](gen.py) writes three Profile 1 images. The engine performs the predictor
arithmetic, adaptation and range coding. The host selects images, gathers words, commits
writes, supplies sampling bytes and handles files, framing and diagnostics.

| image | cells | when | what |
|---|---|---|---|
| `hash.emp` | 647 | twice per byte | byte bookkeeping, word tracking, eight context hashes |
| `slot.emp` | 286 | twice per byte | picks a table slot per context, match lookup |
| `bit.emp` | 804 | once per bit | prediction, arithmetic coding, every parameter update |

- **Parameters use 16-bit words.** Learned weights use offsets from
  their starting values. A prior replaces one slice of that zeroed memory.
- **The estimators store logits.** Only the inverse (logit to probability) is needed, done with
  33 knots and linear interpolation. No stretch table.
- **Eight contexts** (orders 1, 2, 3, 4, 6, 8, current word, word pair) each own a 16-word slot per nibble:
  a 16-bit check and 15 bit-history states. Two candidate slots, the weaker one is replaced.
- **Indirect modelling.** A bit-history state (two capped counts, two last bits) selects an adaptive logit with
  its own count; updates shrink with the count and depend on the probability of the observed bit.
- **Match model.** A hash lookup starts a match. Matching bytes extend it. The match length selects an estimator.
- **Mixing.** Three weight sets, selected by partial byte, match state and previous byte, feed a final mixer.
  Weight updates use dithered rounding, so small updates can survive 16-bit quantization.
- **Two refinement tables** of 17 knots, keyed by (partial byte, previous byte) and by a hash of three bytes.
- **32-bit binary arithmetic coder.** Encoding gives compression, decoding gives the text back exactly, and
  decoding seeded bytes generates a repeatable sample.

## Scope

One valid job uses `12 × (input or output text bytes + sampled bytes) + 2` engine calls.
A 256-byte per-call I/O boundary does not limit the complete model to 256 bytes.
The 15/14 example uses 72,997,386 base words, about 139 MiB, plus history, I/O and host overhead.
The full 100 MB benchmark configuration uses about 2.56 GB for its word array alone.
These are storage counts. The array includes raw history and unused capacity.

The [transfer study](TRANSFER.md) measures the difference between learned initialization,
a shuffled donor and a cold start. A prior can increase coded size. It has a distribution cost
and can retain information about its source. This experimental implementation assumes trusted
artifacts. Keep original data, and verify decoded bytes independently.
