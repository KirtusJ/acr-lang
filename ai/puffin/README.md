# Compare Puffin’s next token in Emperor

For the prompt **The penguin and the puffin**, two Puffin checkpoints put different tokens first. Emperor ranks all 1,280 pairs of raw scores from [this prediction](puffin.bin) and compares the winners. The leading space belongs to each token.

| Checkpoint | Winner | Runner-up | Logit gap |
|---|---|---|---:|
| Span | 286 ` was` | 636 ` lived` | 0.053592 |
| Duration | 408 ` were` | 636 ` lived` | 0.673159 |

## Replay without a model

From a trusted Emperor checkout on Windows x64, [build the runner](../../cmd/README.md) and run the two profile 1 images. Replay needs only the executable, programs and data.

```powershell
.\cmd\build.cmd
.\out\empfold.exe ai\puffin\rank.emp ai\puffin\disagree.emp ai\puffin\puffin.bin 8 63154
```

Expect exit 0, phase 6, status 0, 10,240 accepted bytes and scalar `"1"` for disagreement. At 63,153 steps the last call traps with status 32. Both output fields stay empty.

## Score a prompt offline

Use Python 3.11+ with NumPy and a trusted local [Puffin checkout at 25fdcda](https://github.com/KirtusJ/Puffin/tree/25fdcda9cc915e5feae8941cb8a4380b658f113a) next to Emperor. Adjust the checkout path as needed.

```powershell
python ai/puffin/compare.py ../Puffin "The penguin and the puffin" --save out/pairs.bin
python ai/puffin/compare.py ../Puffin "The bird landed beside"
```

[The caller](compare.py) verifies both weight digests and the shared tokenizer, adds BOS to at most 255 prompt tokens and runs Puffin on CPU. It sends only scores to the fixed programs. It checks the complete state and scalar against a stable numerical sort and computes each gap by subtracting the second logit from the first. For the second prompt both checkpoints chose ID 265 (` the`). The optional save path must be new. The JSON includes the tokenized prompt, token bytes in hex and input digests.

The captured run used Python 3.14.7 and NumPy 2.5.5. Fresh inference can vary with numerical libraries. The binary replay fixes the input bytes. A gap measures separation on one prediction. These examples establish neither calibrated confidence nor writing quality. There is no sampling or tool selection by the model.

## Binary contract

Record index is the token ID. Each record is two little-endian binary32 logits, Span then Duration. [rank.emp](rank.emp) rejects infinities and NaNs even at excluded IDs 256 (BOS) and 258 (PAD). ID 257 (EOS) remains eligible. Equal scores, including signed zeros, favor the smaller ID.

The [fold driver](../../cmd/empfold.md) starts with 40 zero bytes. The first four u64 words hold the two best keys for Span then the two for Duration, best first. For magnitude bits `m` the high u32 is `2^31 - m` for negative scores and `2^31 + m` otherwise. The low u32 is `1279 - ID`. Unsigned comparison thus ranks finite logits and breaks ties. Masked IDs get key zero. A zero u32 and cumulative u32 record count follow. [disagree.emp](disagree.emp) requires exactly 1,280 records and returns 0 for matching IDs or 1 for different IDs. It relies on the driver's private state. A reordered file can change the answer.

Each update takes 34 steps plus 48 per pair. Two zero-credit probes, 50 updates of up to 26 pairs and a 14-step final call use 53 calls and 63,154 steps. The budget covers Emperor cells only.

```powershell
python ai/puffin/images.py
python -O ai/puffin/check.py
```

[images.py](images.py) compares every program byte or emits copies with `--emit NEW_DIRECTORY`. [The tests](check.py) use only standard Python and the runner. They include ties across batches, finite extremes, malformed files, short credit and a valid replacement program that returns the wrong scalar with the correct state.
