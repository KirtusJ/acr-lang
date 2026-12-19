# Performance audit · Emperor at c9ca479

Fable, independent peer audit. Scope: the frozen public snapshot plus the Rust reference candidate `reference/lib.rs`. Nothing outside `audit/` was changed. No engine, profile or library change is made here. Proposals are for the owners of those parts.

## Method and what each number is

| Kind | Source | Status |
|---|---|---|
| **Count** | The frozen 2,325-byte engine (sha256 `68b252b0…1d90`, reassembled from `engine/` and compared byte for byte) interpreted by Unicorn. x86 instructions, a REP instruction counted once, its iterations separately. Every counted call is first compared with `tools/blocks.py` over all 288 result bytes and the private area. | Exact, repeatable, **not a time**. Emulated execution, not hardware. |
| **Readback** | The archived Windows timings in `evidence/variants/`. Re-analysed, no timer run. | A recorded claim from one shared laptop-class host. I cannot authenticate the run. |
| **Model** | Arithmetic on counts, calibrated against the readback where stated. | A prediction. Marked as such. |
| **Indicative time** | Only E7 (Python oracle), elapsed time on a shared host. | Order of magnitude. |

Native code written for this audit (a C comparator and a Rust entry shim) was only ever interpreted by the emulator. Results are in `data/`, scripts in `tools/`.

## Strongest criticism

**The performance work has been aimed at the part that matters least, and the largest measured gain is unused.** On every shipped program that loops, 45–61 % of all executed instructions are the ordered opcode comparison chain (E1). The profile-1 opcodes that loops are made of sit at its end: one cell costs 23 instructions for a constant and 62–87 for IF, END and the memory operations. The project's own experiment already measured a five-group dispatch tree at 0.47–0.54 of the time on sort, loop and gcd, slower only on a straight line of 1,023 constants (1.11). My instruction model reproduces all 14 reconstructible recorded tree ratios within 0.07 (E3). That build is still a research fixture, while the headline row of `bench/README.md` is the validator change on a straight-line 1,024-cell program (0.735–0.740) whose effect on the sorting loop is 0.955–0.961. The table does show both rows. The criticism is of priority, not disclosure: on the loop examples B3 bought about 4 %, and a recorded factor of two is unused.

The same blind spot shows in the Rust reference candidate. As frozen it needs 78–86 instructions per step, more than the assembly (47–67). On the sorting example 57 % of them are one helper, `decode`. An experimental copy with that single function changed needs 34–40, fewer than the hand-written engine (E2). On this evidence the assembly buys small size and a small stack, not speed. All of this is instruction count, not time.

## Findings

| # | Finding | Kind | Size | Proposal |
|---|---|---|---|---|
| 1 | Opcode chain dominates execution | Count, readback | 45–61 % of instructions on loops. Tree recorded at 0.47–0.87 on 10 of 16 workloads, 0.97–1.00 on five that barely execute, 1.11 on constants, +101 bytes | **Adopt** the tree after the usual guest replay |
| 2 | Mailbox at 16 mod 32 costs a fixed 55–110 ns per call | Readback | ×1.61 rejected magic, ×1.43 early reject, ×1.37 one-cell program, ×1.05–1.10 short policies | **Fix**: align caller mailboxes to 64 |
| 3 | Reference `decode` | Count | 78–86 → 34–40 instructions per step, zero-budget call −35 % | **Fix** in the candidate |
| 4 | Checksum at scale | Count | 2,701 instructions per byte, 56× the same algorithm compiled from C. A table what-if under the unchanged profile: 783 | **Hand to the library owner** |
| 5 | A step is not a unit of work | Count, external | 23–87 instructions per step (3.8×), before data-dependent division | **Reject** any use of budget or W as a time bound |
| 6 | Validation samples are optimistic | Count, readback | Worst 1,024-cell validation is 1.93× the recorded "mixed" image. Never charged | Add adverse rows to benchmarks. Not a priority to optimise |
| 7 | Validation and clears are not the bottleneck at scale | Count | 0.2–1.5 % of instructions on chained calls | **Defer** validation caching and clear trimming |
| 8 | Counts predict ratios well, absolute time poorly | Readback | 0.11–0.22 ns per instruction, fit error up to 33 % | Use counts for like-for-like ratios only |

## Evidence

### E1 · Where the engine spends instructions (`tools/counts.py`, 34 requests on shipped images)

| Request | Cells | Steps | Instructions | Validate | Chain | Per step |
|---|---:|---:|---:|---:|---:|---:|
| answer | 2 | 2 | 192 | 31 % | 3 % | 20 |
| direct/credit | 14 | 14 | 1,007 | 33 % | 30 % | 41 |
| schedule/shift | 75 | 86 | 7,198 | 38 % | 35 % | 51 |
| lib/frame_dec, shortest | 158 | 81 | 9,975 | 59 % | 22 % | 49 |
| gcd64 (84, 30) | 15 | 308 | 21,252 | 3 % | 59 % | 67 |
| sort16 reversed | 29 | 1,335 | 87,615 | 2 % | 61 % | 65 |
| source/c32 longest | 161 | 5,081 | 243,623 | 2 % | 54 % | 47 |
| lib/crc32, 250 bytes | 42 | 12,776 | 675,061 | 0.2 % | 57 % | 53 |
| stream/tally, largest | 240 | 24,596 | 1,280,158 | 0.7 % | 56 % | 52 |

- Every call also performs 1,604 REP iterations and writes about 12.9 KB (two 6,144-byte clears, the result and the output copy), whatever the program.
- Instructions per cell by opcode: 01 23 · 02 23 · 10 34 · 13 42 · 17 47 · 19 53 · 21 56 · 23 60 · 30 62–66 · 32 65–80 · 33 77 · 40 83 · 42 85 · 45 87.
- Over these requests END (0x32) is the most frequent fetched cell (17 %) and profile-1 opcodes are 28.5 % of fetches. Only 6–9 % of executed conditional branches are taken. The rest are comparisons falling through.
- Calls of at most 100 steps spend 31–61 % of their instructions validating. Stack use is 64 bytes.

### E2 · Rust reference candidate (`tools/refcounts.py`, `tools/refstatic.py`)

`reference/lib.rs` compiled unchanged for `x86_64-unknown-none` (rustc 1.100.1, opt-level 3 and s, panic=abort), same 34 requests, results equal to the assembly engine on all of them.

| Build | Instructions per step, ≥ 300 steps | Zero-budget instructions per cell | Text bytes | Stack | Panic call sites |
|---|---:|---:|---:|---:|---:|
| Assembly engine | 46.8–66.7 | 25–51 | 2,325 | 64 | – |
| Reference, O3 | 78.3–85.9 | 121–141 | 4,687 | 5,016 | 19 |
| Reference, Os | 86.3–101.1 | 124–144 | 4,383 | 5,048 | 15 |
| Experiment "window", O3 | 33.5–40.4 | 77–91 | 4,335 | 4,984 | 16 |
| Experiment "masked", O3 | 31.9–38.4 | 77–91 | 4,111 | 4,984 | 11 |

`decode` is not inlined, checks each of eight byte indices separately, assembles k from four byte loads and returns the cell through memory. "Window" reads the cell through one 8-byte slice and inlines it. "Masked" also masks register indices in `execute`. Both are generated copies in the build folder for counting only (`tools/reference.py`), still `forbid(unsafe_code)`. The candidate zeroes about 4.9 KB per call against the engine's 12.9 KB, and dispatches through one jump table. Validation remains about two to three times the assembly's. The 5 KB stack frame needs stating for embedded callers.

### E3 · Readback of the recorded timings (`tools/readback.py`, `tools/pivot.py`)

**Alignment.** Time of the *unchanged* engine, grouped by mailbox address modulo 32. "Paired" is the archive's own control: same code, second mailbox moved by 16 bytes.

| Request | 0 mod 32 | 16 mod 32 | Ratio | Paired 0→16 | Paired 16→0 |
|---|---:|---:|---:|---:|---:|
| Rejected magic | 182 ns | 293 ns | 1.61 | 1.56 | 0.67 |
| Early reject | 237 ns | 339 ns | 1.43 | 1.51 | 0.69 |
| One-cell program | 254 ns | 348 ns | 1.37 | 1.42 | 0.72 |
| p0, 64 cells | 578 ns | 637 ns | 1.10 | 1.11 | 0.91 |
| Scheduler shift | 980 ns | 1,038 ns | 1.06 | 1.07 | 0.94 |
| gcd64 | 2,845 ns | 2,900 ns | 1.02 | 1.02 | 0.98 |

The penalty is a constant per call, not a ratio. On the rejected-magic path (47 instructions and the clears) builds that perform two 6,144-byte clears lose 103 ns at 16 mod 32, builds that perform one lose 56 ns. That ties it to the REP STOSQ clears. It also accounts for the 0.62–1.61 spread B3 reported when only the mailbox moved. The ABI requires 16-byte alignment. Eight shipped caller sites use `.balign 16`, and the archived guest runners place `box` at `…1250`, which is 16 mod 32 (`tools/callers.py`). The Windows commands declare the mailbox first in `.bss`, so they are probably aligned by position. The Rust caller and `pcpos/rust.s` already use 64. Mechanism is inferred: one CPU model, and the only external statement I found concerns REP MOVS.

**Counts against time.** Least-relative-error fit over 14 reconstructible workloads: time ≈ 201 ns + 0.151 ns × validation instructions + 0.132 ns × execution instructions, errors −30 % to +33 %. Usable reading: a call costs about as much as 29 steps before it starts, a validated cell about as much as 0.8 of an executed step, a step 8–12 ns on that host.

**Dispatch.** The chain model equals the emulated chain count exactly on every workload. Predicted instruction ratio for the recorded tree against measured time ratio:

| Workload | Chain share | Tree, predicted | Tree, recorded time | Jump table, predicted | Chain reordered by frequency, predicted |
|---|---:|---:|---:|---:|---:|
| sort16 | 61 % | 0.534 | 0.469 | 0.470 | 0.680 |
| loop | 62 % | 0.540 | 0.503 | 0.459 | 0.587 |
| gcd64 | 59 % | 0.558 | 0.535 | 0.484 | 0.601 |
| memory cells | 39 % | 0.670 | 0.605 | 0.649 | 0.922 |
| ordered | 47 % | 0.696 | 0.680 | 0.605 | 0.855 |
| shift | 35 % | 0.778 | 0.782 | 0.711 | 0.908 |
| mixed p1, 1,024 | 31 % | 0.860 | 0.833 | 0.763 | 0.904 |
| 1,023 constants | 8 % | 1.075 | 1.112 | 1.019 | 1.189 |

Mean absolute difference 0.025, largest 0.066. The table and reordering columns are predictions for builds that do not exist.

### E4 · Past one window (`tools/scale.py`)

| Workload | Bytes | Calls | Steps | Instructions per byte | Validation share |
|---|---:|---:|---:|---:|---:|
| `lib/crc32.emp` chained | 4,097 | 17 | 209,389 | 2,701 | 0.24 % |
| What-if CRC, 16-entry table rebuilt each call | 4,097 | 17 | 58,446 | 783 | 1.53 % |
| `tally.emp`, spec/1.md code points | 5,524 | 35 | 847,904 | 7,991 | 0.74 % |
| `tally_fast.emp`, same stream | 5,524 | 35 | 519,987 | 4,768 | 1.31 % |
| C bitwise CRC, same emulator | 4,000 | – | – | 48 | – |
| C 16-entry table CRC | 4,000 | – | – | 11.5 | – |

The two tally step totals equal the library's own published figures, which checks this harness. With the E3 calibration the library checksum is roughly 0.3–0.6 µs per byte and the consumer 0.9–1.8 µs per byte on the recorded host (model). Per-call validation and clearing are noise here. The cost is 51 and 153 charged cells per byte multiplied by about 52 instructions per cell.

The what-if image (`data/crc_nibble.emp`, 78 cells, W 3,564 against 13,082) keeps the library image's interface. It loads fifteen constants into scratch on every call and then spends 14 cells per byte instead of 51. It agrees with zlib and with the library image's status and value on 307 oracle requests including oversize counts. It is cheaper from two bytes upward in steps. It is an experiment answering the stream note that a table "requires an implementation". It has had no mutation testing, no leaf-convention check, and its trap offsets, steps and W differ.

### E5 · Adverse requests (`tools/adverse.py`)

| 1,024-cell image, budget 0 | Validation instructions | Against recorded "mixed" |
|---|---:|---:|
| Constants, profile 0 | 21,522 | 0.66 |
| Recorded benchmark "mixed", profile 1 | 32,594 | 1.00 |
| Output word stores | 55,308 | 1.70 |
| IF ELSE END triples | 57,695 | 1.77 |
| REPEAT END pairs | 62,949 | 1.93 |

The archive agrees in time: 1,021 skipped memory cells took 9.7 µs against 5.7 µs for 1,023 ordinary cells. Rejections spend zero steps, so about 63,000 instructions (order 10 µs there) is the most work one call can obtain without charge. It needs an 8 KB image each time. I do not rate that as an attack surface. I do rate the benchmark images as the favourable half of the range.

A full budget of 2²⁰ steps is 24.2 M instructions for a loop of constants and 91.3 M for a loop of output stores (exact, by linearity checked at three counts). A loop of 64-bit divisions is 44.1 M instructions plus the divider: 35–90 cycles per DIV r64 on Skylake-family cores against 14–18 on Ice Lake and 9–19 on Zen 3 and later (uops.info). The engine always uses the 128/64 form. That part is unmeasured here.

### E6, E7 · Callers, images, oracle (`tools/callers.py`, `tools/oracle.py`)

- The guest reply printer formats 288 bytes at 12 instructions each, about 3,460 instructions, before any device write. A whole engine call for the direct programs is 535–2,205. Guest end-to-end time would measure the printer.
- The Windows commands start one process per call. No recorded timing exists. Process creation is very likely orders above the 0.2–20 µs engine call, so engine tuning is invisible on that path. Unmeasured.
- Across 36 shipped images, 72 % of cells carry a zero immediate, 61 % of body bytes are zero and 32 % of cells are constant loads. Frozen by the encoding. Relevant only to a future profile.
- The Python oracle cost 0.8–0.9 µs per step in one run and 1.9–3.1 in another on the same shared host, so a full-W call is one to three seconds. That spread is why no other result here uses a clock. In both runs decoding the image was more than half of every request under 100 steps. Test drivers that replay many requests against one image could memoize `decode` by image bytes without touching the oracle. Indicative only.

## Proposals

**Fix now. No semantic change.**
1. `.balign 64` for the mailbox in `cmd/windows.s`, `cmd/empdev.s`, `pcpos/{run,tally,check,oversize}.s`, `kernel/cycle.inc`, and a non-normative sentence in the ABI that 64-byte alignment is recommended. Keep 16 as the requirement.
2. In the reference candidate, read a cell through one 8-byte window and inline `decode`. Optionally mask validated indices.
3. Benchmarks: add loop workloads to the headline table, add one adverse validation image, record mailbox address modulo 64 in every sample.

**Adopt after the project's usual replay.** The dispatch tree. It is already built, emulated, natively tested and booted under PCP-OS. State the constant-load regression next to it.

**Small experiments that would change a decision.**
- *Table dispatch.* Prediction 0.46–0.76 on loops, 0.85–0.97 of the tree. If the recorded time is not below the tree on sort and loop, drop it and keep direct branches.
- *Branch history.* Time sort16 with a different permutation on every call against the fixed input used so far. If per-step time rises more for the chain than for the tree, the archived ratios understate the tree.
- *Alignment elsewhere.* Repeat the offset control on a non-Skylake core. If the 16 mod 32 penalty is absent, proposal 1 is harmless but host-specific.
- *Division.* REPEAT of 0x13 with (2⁶⁴−1)/1 against 1/1 in the frozen paired harness. Predicted gap: tens of cycles per step on the recorded host.
- *Process cost.* A thousand launches of the runner on `answer.emp` against the engine time.

**Defer.** Caching admission across calls (needs trusted state, conflicts with zero-on-return, worth under 1.5 % at scale). Trimming the clears (recorded "bounded" 0.54–0.82 on tiny calls, but it relies on a dirty target table argument, and alignment recovers a similar amount for nothing). A 32-bit division shortcut. Immediates, early exit and calls: profile questions, not engine ones.

**Reject.** Reordering the chain by measured frequency: fitted to this corpus and predicted worse than the tree. Further validator tuning as a speed priority. Quoting W, budget or emulator counts as time.

## What stronger claims fail

- "B3 is about a quarter faster." Only on long straight-line images. 0.955–0.961 on the sorting loop, 0.86–0.92 on the short policy examples.
- "A budget bounds latency." A step spans 23–87 instructions, more with division, and validation and clearing are outside the budget.
- "Hand-written assembly is the fast path." Not by instruction count against a lightly fixed safe Rust interpreter. Time untested.
- "Instruction counts rank implementations." They predicted same-engine dispatch ratios to 0.07 and absolute time only to ±33 %. Assembly and Rust counts above are not a time comparison: one uses a chain of predictable direct branches, the other one shared indirect jump.
- "Validation on every call is the cost of chaining." It is under 1.5 % of chained work. Interpretation is the cost.

## Limitations

- One recorded host (Intel family 6 model 142, shared, no pinning). All time statements inherit that. No timer was run for this audit except E7.
- Unicorn counts ignore caches, prediction, store forwarding, microcode and REP cost. They are the denominator for ratios, not a clock.
- The Rust figures are for one compiler, one bare target without SSE, fat LTO with an audit shim. A hosted target may inline differently.
- The workload set is the shipped programs with one or two inputs each. The opcode mix is weighted by the long requests.
- Equality with the oracle was a gate for counting, not a correctness campaign. The two experimental reference copies and the what-if image were checked only on the requests named.
- Rook and grid workloads could not be reconstructed offline and are absent from the fit and the dispatch table. Their recorded tree ratios (0.807, 0.567) are in the archive.
- Process creation, guest console cost and division latency are argued from source and external tables, not measured.
- I wrote both the harness and the conclusions. The tally step totals and the exact chain identity are the only independent cross-checks.

## Reproduce

Python 3.11 or later with unicorn, capstone, pyelftools and numpy. clang and lld on the path. rustc with the `x86_64-unknown-none` target for E2 only. Run from the repository root. Build products go to `audit/_build/`.

```text
python audit/tools/counts.py      E1, about one minute
python audit/tools/refcounts.py   E2, about four minutes
python audit/tools/refstatic.py   E2 static facts
python audit/tools/readback.py    E3, needs counts.json
python audit/tools/pivot.py       the complete recorded variant table
python audit/tools/scale.py       E4, about six minutes
python audit/tools/adverse.py     E5
python audit/tools/callers.py     E6
python audit/tools/oracle.py      E7
python audit/tools/summary.py     every figure quoted above
```

Versions used: Python 3.14.7, Unicorn 2.1.4, Capstone 5.0.7, clang 15.0.1, rustc 1.100.1.

## External sources

- [uops.info, DIV r64](https://uops.info/html-instr/DIV_R64.html): latency 35–90 cycles on Skylake, Kaby Lake and Coffee Lake, 14–18 on Ice Lake, 9–19 on Zen 3 and later.
- Rohou, Swamy, Seznec, *Branch prediction and the performance of interpreters: don't trust folklore*, CGO 2015, [doi:10.1109/CGO.2015.7054191](https://doi.org/10.1109/CGO.2015.7054191). Indirect dispatch is predicted well on recent Intel cores. This is why a jump table is worth one measurement and why counts alone cannot settle it.
- D. Laight, [linux-kernel, 20 March 2025](https://lkml.indiana.edu/hypermail/linux/kernel/2503.2/07569.html): for REP MOVS, 32-byte destination alignment on Haswell and later is "needed to get 32 bytes/clock rather than 16". A mailing-list measurement about MOVS, cited as consistent with E3, not as proof for STOS.
- [zlib manual](https://www.zlib.net/manual.html): the checksum convention used as oracle for E4.
