# RoBird measurement record

The original cold measurements below used the model at
[`9a7d80f`](https://github.com/KirtusJ/emperor-lang/tree/9a7d80f1a7e70f0355c6221f3564f5105285f8cb/lm).
These results concern the cold predictor. [Transfer results](TRANSFER.md) cover the prior separately.

## Data and machine

- enwik8: 100,000,000 bytes, SHA-1 `57b8363b814821dc9d47aa4d41f58733519076b2`. "First 10 MB" and "first 1 MB"
  are prefixes of it.
- Linux x86-64 cloud container, 4 cores, 15 GB RAM. Engine: `out/emperor.so` from `python3 -O tools/build.py`.
- Timings were taken while other jobs shared the cores, so treat them as rough.

## Commands

```
twin c enwik8 out slots=S mt=24            # twin, full file
twin c enwik7 out slots=24 mt=24           # twin, first 10 MB
python3 gen.py 22 22 img && host c img enwik8 out n=1000000     # engine, first 1 MB
twin c enwik8 out n=1000000 slots=22 mt=22                      # twin, same megabyte
python3 baseline/transformer.py enwik8 1000000 threads=2        # neural reference
gzip -9, bzip2 -9, xz -9e, zstd -19 and --ultra -22, 7z with PPMd at order 16, zpaq at -m5
```

`words` in the output counts every 16-bit word of state, including one word per input byte of history.
`fnv` is a diagnostic 64-bit FNV-style fold over 16-bit words, with one multiplication per word.

## Raw output: final design

Twin, enwik8, `slots=24 mt=24`:
```
{"bytes":100000000,"coded":19705456,"bpc":1.5764,"model_bpc":1.5753,"words":474430219,"fnv":"0b15712562bb4ae0"}
```

Twin, enwik8, `slots=26 mt=24`, with the running coded size every 10 MB:
```
10000000 2094740
20000000 4081290
30000000 6057982
40000000 7952305
50000000 9882305
60000000 11801598
70000000 13703076
80000000 15574689
90000000 17501436
100000000 19359200
{"bytes":100000000,"coded":19359208,"bpc":1.5487,"model_bpc":1.5476,"words":1279736587,"fnv":"a6d5ec6a2d90ff4a"}
```

Twin, first 10 MB, `slots=24 mt=24`:
```
{"bytes":10000000,"coded":2100446,"bpc":1.6804,"model_bpc":1.6792,"words":384430219,"fnv":"2627cdd04da4852a"}
```

First 1 MB, `slots=22 mt=22`, engine then twin. Output files compared equal with `cmp`:
```
{"out":226992,"calls":12000002,"cells":27154317884,"words":148937803,"seconds":138.5,"fnv":"0974aa14bd35d431"}
{"bytes":1000000,"coded":226992,"bpc":1.8159,"model_bpc":1.8147,"words":148937803,"fnv":"0974aa14bd35d431"}
```

Transformer reference, first 1 MB (historical output, `coded` is an estimate based on cross-entropy):
```
{"bytes": 999424, "coded": 496170, "bpc": 3.9717, "seconds": 189, "parameters": 693760, "d": 128, "layers": 3, "streams": 32, "step": 128, "ctx": 128, "lr": 0.002, "threads": 2}
```

## Raw output: other compressors

```
enwik7 gzip-9 3685296
enwik7 bzip2-9 2916026
enwik7 xz-9e 2720256
enwik7 zstd-19 2793578
enwik7 zstd-22 2793338
enwik7 7z-ppmd-o16 2296690
enwik8 gzip-9 36445248
enwik8 bzip2-9 29008758
enwik8 xz-9e 24831648
enwik8 zstd-19 26504540
enwik8 zstd-22 25333695
enwik8 7z-ppmd-o16 21553033
enwik7 zpaq-m5 2091358 seconds 33
enwik8 zpaq-m5 19625015 seconds 243
```

## Raw output: earlier design (one refinement table of 33 knots)

Twin, enwik8, `mt=24`, `slots=24`, `26`, `27`:
```
{"bytes":100000000,"coded":19911700,"bpc":1.5929,"model_bpc":1.5919,"words":404175627,"fnv":"f21d1e4d96153774"}
{"bytes":100000000,"coded":19529685,"bpc":1.5624,"model_bpc":1.5613,"words":1209481995,"fnv":"364dcdcd98ed7fb6"}
{"bytes":100000000,"coded":19465525,"bpc":1.5572,"model_bpc":1.5562,"words":2283223819,"fnv":"58340ee985417785"}
```

## Experiments that shaped the design

All on the first 10 MB, `slots=24`, coded bytes. Smaller is better.

| change | result |
|---|---|
| plain rounding of weight updates instead of dithered | 2,161,720 against 2,116,086: dither is worth 2.2% |
| high-order contexts 5 and 6, or 5 and 7, instead of 6 and 8 | 2,123,560 and 2,116,731 against 2,116,156: no gain |
| one refinement table, 17 knots instead of 33 | 2,118,631: costs 0.1% |
| two tables of 17 knots, second keyed by two bytes | 2,107,597 |
| two tables of 17 knots, second keyed by three bytes (adopted) | 2,101,342: 0.7% better than one table |
| three-byte key, mixed 0:2:2 instead of 1:1:2 | 2,103,492: worse |
| two-byte key, mixed 2:1:1, 0:2:2, 0:1:3, 1:0:3 | 2,111,055, 2,112,022, 2,109,640, 2,107,355 |
| second table keyed by one byte | 2,121,877: worse than no second table |
| a simpler dither sequence (one add per weight) | 2,116,156 against 2,116,086: kept, it is cheaper in cells |
| weight scale, learning rates, count limits | flat within 0.1% |

An exploratory floating-point prototype, not kept in the repository, found earlier that indirect modelling
through bit histories beats direct counters by about 1% and that counters in the logit domain cost about 1%
when used alone.

## Why the design has this shape

- One call may read and write at most 256 bytes. `bit.emp` reads 253: carry 56, eight states, nine logit
  entries, 33 weights, two refinement rows of 17. That limit is why there are eight contexts, three weight sets
  and 17-knot tables. Two 17-knot rows cost the same input as one 33-knot row.
- An image has no access to memory, so each one ends by naming what the next one needs. The host turns those
  requests into addresses with a table in `manifest.txt`: base, an address register, a scaled request field,
  and optionally one indirection through a word it reads first.
- All reads of a call happen before all its writes. The twin follows the same rule, otherwise two contexts that
  land in the same slot would make the two implementations differ.
- Without a live match, the match input is zero and its update goes to table entry 0, which no live match uses.
  This keeps the bit image free of a special case.

## Pretraining experiment

`twin p enwik8 - tests=<files> n=90000000 slots=24 mt=24`. Sizes are range payload bytes. The `bpc` list is
cold, warm, frozen, small, prior slice as defined in [LANDSCAPE.md](LANDSCAPE.md), which has the full table.
```
{"test":"wiki_2k","bytes":2000,"pretrain":90000000,"cold":1042,"warm":387,"frozen":421,"small":993,"prior":1011,"bpc":[4.168,1.548,1.684,3.972,4.044]}
{"test":"wiki_20k","bytes":20000,"pretrain":90000000,"cold":6426,"warm":4062,"frozen":4735,"small":6116,"prior":6315,"bpc":[2.570,1.625,1.894,2.446,2.526]}
{"test":"wiki_200k","bytes":200000,"pretrain":90000000,"cold":50927,"warm":37492,"frozen":44908,"small":49188,"prior":50532,"bpc":[2.037,1.500,1.796,1.968,2.021]}
{"test":"wiki_2000k","bytes":2000000,"pretrain":90000000,"cold":422657,"warm":362484,"frozen":461685,"small":415234,"prior":421804,"bpc":[1.691,1.450,1.847,1.661,1.687]}
{"test":"book_2k","bytes":2000,"pretrain":90000000,"cold":980,"warm":598,"frozen":722,"small":942,"prior":964,"bpc":[3.920,2.392,2.888,3.768,3.856]}
{"test":"book_20k","bytes":20000,"pretrain":90000000,"cold":6574,"warm":5053,"frozen":6731,"small":6396,"prior":6535,"bpc":[2.630,2.021,2.692,2.558,2.614]}
{"test":"book_200k","bytes":200000,"pretrain":90000000,"cold":48651,"warm":44092,"frozen":64075,"small":48026,"prior":48599,"bpc":[1.946,1.764,2.563,1.921,1.944]}
{"test":"license_35k","bytes":35149,"pretrain":90000000,"cold":9070,"warm":7051,"frozen":9387,"small":8836,"prior":9010,"bpc":[2.064,1.605,2.137,2.011,2.051]}
{"test":"code_200k","bytes":200000,"pretrain":90000000,"cold":31422,"warm":30345,"frozen":69691,"small":31203,"prior":31397,"bpc":[1.257,1.214,2.788,1.248,1.256]}
```

## Independent reproduction and interpretation

On Windows x64, a separate build of the original Rust twin reproduced **19,359,208**
bytes for all 100,000,000 [enwik8](https://www.mattmahoney.net/dc/textdata.html) bytes
at `slots=26 mt=24`. All ten intermediate counts, the word count and the final fingerprint
matched. The encoded file SHA-256 was
`4144137abcd1196713a57e1198b290c48ddc1e22ea050d20e8cdbbb6e6fbfe00`.
This is a twin result. The full-file engine result is recorded in the next section.

## Full enwik8 through the engine

Linux container, `slots=26 mt=24`, all 100,000,000 bytes coded by the three Emperor
images through `out/emperor.so`:

```
{"out":19359208,"calls":1200000002,"cells":2705223440081,"words":1279736587,"seconds":10627.6,"fnv":"a6d5ec6a2d90ff4a"}
```

- The output file compared equal to the twin's with `cmp` (19,359,208 bytes), and its
  SHA-256 is `4144137abcd1196713a57e1198b290c48ddc1e22ea050d20e8cdbbb6e6fbfe00`, the
  value of the Windows twin run above. Word count and fingerprint equal the twin's.
- 10,627.6 s of coding time is about 106 µs per input byte and 27,052 cells per byte.
- The pass was not one uninterrupted process. The host used was a copy of the earlier
  [host](host.rs) (commit 9a7d80f) with one addition: every 8 MiB of input it wrote the
  whole word memory, carry and output so far to disk. The process was stopped twice
  (a task time limit at 61.9 MB, a container restart at 76.5 MB) and resumed from the
  checkpoints at 58,720,256 and 75,497,472 bytes. The seconds figure sums the three
  segments and leaves out the repeated work. That host is not in the repository.
- Before the run, a stop at 25,000 bytes followed by a resume gave the same output
  as an uninterrupted run on a small input (32,170 bytes).
- The three images used are byte-identical to what [gen.py](gen.py) produces now for
  `26 24`.
- The decode direction was not run through the engine at this size.

On the first 1,000,000 bytes at 22/22, an instrumented replay compared all 226,992
output bytes and all 148,937,803 final words directly. One deliberately changed final
word was detected. The engine reported 12,000,002 calls and 27,154,317,884 cells.
A separate sparse-memory check at 26/24 matched the twin on a 65,536-byte prefix
(18,534 encoded bytes). That check does not exercise the full allocation.
The ordinary [test suite](check.py) compares fingerprints for the Rust paths.
Output equality, final word equality and per-step equivalence are different claims.

### Block size in ZPAQ

A separate Windows x64 comparison used the [ZPAQ 7.15 distribution](https://mattmahoney.net/dc/zpaq.html)
and two fresh archives. Both commands used a single thread. See the
[method and block-size options](https://mattmahoney.net/dc/zpaqdoc.html).

| Command | Blocks logged | Archive bytes |
|---|---:|---:|
| `zpaq64 a enwik8-m5.zpaq enwik8 -m5 -threads 1` | 2 | 19,625,017 |
| `zpaq64 a enwik8-m57.zpaq enwik8 -m57 -threads 1` | 1 | 19,084,598 |

The local default result differs by two bytes from the earlier 19,625,015.
The twin stream is smaller than either default result and **274,610 bytes larger**
than the single-block archive. Both methods use level 5. The block exponent changes
from 6 to 7. Archive metadata and RoBird framing differ. These file sizes establish
neither a ranking across methods nor a speed comparison.

### Neural reference

The historical 3.9717 figure is a predictive log loss over 999,424 byte targets
in 32 parallel streams. Each stream omits 18 tail bytes. The transformer updates
after each of 244 batches. RoBird's 1.815936 is eight times the actual frame length
divided by all 1,000,000 input bytes, with per-bit updates. Different targets, metrics,
memory budgets and update schedules prevent interpreting this pair as a controlled
architecture comparison. The baseline requires positive context. With zero context
the old indexing exposed a target at its own input position. The recorded run used 128.
