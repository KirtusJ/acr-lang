# Measurement record

Everything behind the numbers in [README.md](README.md): data, machine, commands, raw output, and the
experiments that shaped the design. Dated 2026-12-19.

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
`fnv` is FNV-1a over that whole memory.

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

Transformer reference, first 1 MB:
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

`twin p enwik8 - tests=<files> n=<bytes> slots=24 mt=24`, raw lines for n = 90,000,000. The `bpc` list is
cold, warm, frozen, small as defined in [LANDSCAPE.md](LANDSCAPE.md), which has the full table.
```
{"test":"wiki_2k","bytes":2000,"pretrain":90000000,"cold":1042,"warm":387,"frozen":421,"small":993,"bpc":[4.168,1.548,1.684,3.972]}
{"test":"wiki_20k","bytes":20000,"pretrain":90000000,"cold":6426,"warm":4062,"frozen":4735,"small":6116,"bpc":[2.570,1.625,1.894,2.446]}
{"test":"wiki_200k","bytes":200000,"pretrain":90000000,"cold":50927,"warm":37492,"frozen":44908,"small":49188,"bpc":[2.037,1.500,1.796,1.968]}
{"test":"wiki_2000k","bytes":2000000,"pretrain":90000000,"cold":422657,"warm":362484,"frozen":461685,"small":415234,"bpc":[1.691,1.450,1.847,1.661]}
{"test":"book_2k","bytes":2000,"pretrain":90000000,"cold":980,"warm":598,"frozen":722,"small":942,"bpc":[3.920,2.392,2.888,3.768]}
{"test":"book_20k","bytes":20000,"pretrain":90000000,"cold":6574,"warm":5053,"frozen":6731,"small":6396,"bpc":[2.630,2.021,2.692,2.558]}
{"test":"book_200k","bytes":200000,"pretrain":90000000,"cold":48651,"warm":44092,"frozen":64075,"small":48026,"bpc":[1.946,1.764,2.563,1.921]}
{"test":"license_35k","bytes":35149,"pretrain":90000000,"cold":9070,"warm":7051,"frozen":9387,"small":8836,"bpc":[2.064,1.605,2.137,2.011]}
{"test":"code_200k","bytes":200000,"pretrain":90000000,"cold":31422,"warm":30345,"frozen":69691,"small":31203,"bpc":[1.257,1.214,2.788,1.248]}
```

## Not done

- A full enwik8 pass through the engine. It was started on 2026-12-19 at `slots=26 mt=24` and takes about four
  hours; this record will be updated if it completes. Until then the 100 MB figures are twin results, backed by
  the engine and twin agreeing word for word on 1 MB and on the cases in `check.py`.
- The Windows-only tests of the repository were not run; this work was done on Linux.
