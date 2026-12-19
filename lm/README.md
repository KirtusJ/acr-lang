# A language model in Emperor

A byte-level language model whose every arithmetic step runs in the Emperor engine. It predicts one bit at a
time, learns from each bit as soon as it is known, and uses integers only. Three Emperor images do the work:

| image | cells | when | what |
|---|---|---|---|
| `hash.emp` | 647 | twice per byte | byte bookkeeping, word tracking, eight context hashes |
| `slot.emp` | 286 | twice per byte | picks a table slot per context, match lookup |
| `bit.emp` | 804 | once per bit | prediction, arithmetic coding, every parameter update |

The host ([host.rs](host.rs), reference [host.py](host.py)) is a word memory. It fetches the words an image
names, runs the image, and stores what comes back. It does no hashing, no probabilities, no coding, no learning.
One byte costs 12 engine calls and about 27,000 executed cells.

## Design

Standard practice for a language model is a transformer trained offline with floating point on a GPU. This model
takes the other road, context mixing as in PAQ, and reworks it for a machine with checked unsigned integers,
256 bytes in and out per call, and no branches other than `IF` and bounded `REPEAT`:

- **Parameters are 16-bit words and all-zero memory is the initial model.** Each word stores the offset from its
  starting value, so the host never initialises anything.
- **Everything learned is stored as a logit.** Only the inverse (logit to probability) is needed, done with
  33 knots and linear interpolation. No stretch table.
- **Eight contexts** (orders 1, 2, 3, 4, 6, 8, current word, word pair) each own a 16-word slot per nibble:
  a 16-bit check and 15 bit-history states. Two candidate slots, the weaker one is replaced.
- **Indirect modelling.** A bit-history state (two capped counts, two last bits) selects an adaptive logit with
  its own count; the step size is 1/(n+1.5) scaled by the current probability of the observed bit.
- **Match model.** The longest recent repeat predicts the next bit through a table keyed by match length.
- **Mixing.** Three weight sets, selected by partial byte, match state and previous byte, feed a final mixer.
  Weight updates use dithered rounding, which is worth 2% of the output: without it small gradients vanish in
  16-bit weights.
- **Two refinement tables** of 17 knots, keyed by (partial byte, previous byte) and by a hash of three bytes.
- **32-bit binary arithmetic coder.** Encoding gives compression, decoding gives the text back exactly, and
  decoding a pseudo-random stream is sampling from the model.
- Signed quantities are carried with a bias so the engine's overflow and underflow traps never fire.

[twin.rs](twin.rs) is the same model in Rust with no engine. It defines the integers exactly and is fast enough
for experiments. [check.py](check.py) checks that engine and twin agree. [RESULTS.md](RESULTS.md) has the raw
output, the commands and the experiments behind the design. [LANDSCAPE.md](LANDSCAPE.md) places the model among
published systems and reports what pretraining does for it.

## Results

Coded size in bytes; the model's output decodes back to the input exactly.

| | first 10 MB of enwik8 | enwik8 (100 MB) |
|---|---|---|
| gzip -9 | 3,685,296 | 36,445,248 |
| bzip2 -9 | 2,916,026 | 29,008,758 |
| zstd -22 | 2,793,338 | 25,333,695 |
| xz -9e | 2,720,256 | 24,831,648 |
| 7z PPMd order 16 | 2,296,690 | 21,553,033 |
| zpaq -m5 (context mixing, default 64 MB blocks) | 2,091,358 | 19,625,015 |
| zpaq -m57 (one block; measured on the `codex/robird` branch, not here) | | 19,084,598 |
| this model, 0.47 billion words (`slots=24`) | 2,100,446 | 19,705,456 |
| this model, 1.28 billion words (`slots=26`) | | **19,359,208** (1.549 bits per byte) |

On the last 10 MB of enwik8 the 1.28 billion word model spends 1.486 bits per byte.

What was measured where:

- Engine and twin produce the same output and the same memory, word for word, on the first 1 MB of enwik8
  (226,992 bytes out, 12,000,002 engine calls, 27.2 billion cells, 138 s) and on the cases in `check.py`.
- The 10 MB and 100 MB rows were run on the twin. The engine takes about 140 microseconds per byte, close to
  four hours for enwik8, and that run has not been completed. The twin takes about 3 microseconds per byte.
- An earlier version with one refinement table gave 19,911,700 / 19,529,685 / 19,465,525 bytes at
  0.40 / 1.21 / 2.28 billion words, so more table still helps a little.

Neural reference point, same protocol (one pass, predict then learn): [baseline/transformer.py](baseline/transformer.py),
3 layers, 128 wide, 0.69 million parameters, 2 CPU threads, first 1 MB of enwik8: 3.97 bits per byte in 189 s.
This model on the same megabyte: 1.82 bits per byte (twin 3 s, engine 138 s).

Limits, stated plainly. From the published record, not measured here: large transformers trained for many
passes on GPUs reach about 1.0 bits per byte on enwik8's test split, and the strongest context mixers (cmix,
paq8) reach about 1.2 on the whole file. This
model is not in that class. What it has instead: it beats zpaq -m5 with default blocks but is 1.4% behind zpaq -m57 in a single block, it learns in one pass with
no separate training, every run is bit-reproducible on any host, and each bit has a fixed cost bound checked by
the engine before it runs.

## Use

```
python3 -O tools/build.py                      # the engine, out/emperor.so
cd lm
python3 check.py                               # needs rustc; prints "language model 38"
python3 gen.py 22 22 img                       # images and manifest for 2^22 slots, 2^22 match entries
rustc -O -o host host.rs
./host c img input.txt out.emp                 # compress
./host d img out.emp back.txt                  # decompress
./host g img prompt.txt sample.txt n=300       # learn the prompt, then sample 300 bytes
rustc -O -o twin twin.rs && ./twin c input.txt out.twin slots=22 mt=22
```

Sample after learning the first 10 MB of enwik8 (twin, `slots=24`, `seed=4`), the first 232 bytes as produced:

```
:Casa)]]
|-
| Professor Sir [[Jingluoh,0

* &amp;n=2 Harper |
|-
| Pal [[1990]]), Pakistan. In the only later Site
*[http://www.nyteknis

==Formosawby's]]
[[Category:Languages. Singh
}}
{{Element. Pal Corporeal Morv0
</text>
    </r
```
