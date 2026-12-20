# Native call benchmark on Windows x64

For shared updates, contention and managed calls, see the [concurrency measurements](concurrency.md).

How much time does one call take in a warm loop over mixed inputs? This benchmark compares the three [Emperor examples](../../native/x64/examples) with [freestanding C](rig.c) compiled by Clang at `-O3` for generic x86-64. Both expose the [same Win64 interface](../../native/x64/contract.md) and return the same status codes. Failure must preserve the previous output word.

## Run

Use 64-bit CPython 3.11 or later, Clang and LLD. The [native build instructions](../../native/x64/README.md) describe the optional `CLANG` and `LLD` paths. In PowerShell at the repository root, choose a fresh examples directory and JSON filename.

```powershell
.\native\x64\build.cmd
.\native\x64\examples.cmd out\leaves
python -B -O bench/x64/run.py out\leaves\examples.dll --json out\calls.json
```

Pass only a trusted local DLL. The driver loads and executes its exports. The [native tests](../../native/x64/verification.md) check the assembled and linked code separately. The benchmark builds its own temporary DLL for the caller and C functions.

## Observations

On an Intel Core i5-10210U under Windows 11 x64 with Clang and LLD 15.0.1, these were the median paired elapsed-time ratios for Emperor divided by optimized C. Each link supplies the inputs to the calculation, including all 32 pairs of timer readings for each function. Smaller values favor Emperor.

| Seed | Capped credit | Clear lowest bit | Checked sum |
|---|---:|---:|---:|
| [804721](../../evidence/x64/calls-804721.json) | 1.073 | 0.985 | 0.852 |
| [910213](../../evidence/x64/calls-910213.json) | 1.059 | 0.995 | 0.846 |
| [107741](../../evidence/x64/calls-107741.json) | 1.071 | 1.003 | 0.843 |

The checked sum took less time in all three runs. Capped credit took more. Clearing the lowest bit was close to parity, with the middle half of each set of paired ratios spanning one. The runs share one processor and the same two binaries. In particular, branch history and code placement can change this comparison. Building, loading and resolving names are outside these measurements.

## Measurement

* The default seed, 804721, gives 4,096 shuffled triples. Four boundary cases accompany 1,023 groups of four. Each group contains one random u64 triple, its 62-bit version, and two variants with the first input set to a single bit or zero. These exercise clipped and rejected credit, empty and populated masks, and overflow at either addition.
* Each DLL first runs one pass and a full warm-up batch. Before every batch the driver restores the same 160 KiB table, including a distinct prior output per row. After each batch it compares all rows against Python integer arithmetic, including inputs, status, output and guard. Repeated passes overwrite the same slots. Only the final state of a batch is inspected.
* The same C loop loads three arguments, calls through one function pointer and stores the status. Two native `QueryPerformanceCounter` calls bracket the loop. Python, data preparation and result checks are outside the interval. No overhead is subtracted.
* By default each function gets 32 pairs. Each side runs 512 passes per batch, or 2,097,152 calls. The order within each pair is shuffled with each side first equally often. Use `--rounds`, `--passes` and `--seed` to change these settings.

The table gives medians and the middle half of batch times per call, plus the median and middle half of the paired Emperor/C time ratios. A ratio below one favors Emperor on that workload. Status counts refer to one pass. The optional JSON records host, tool versions, flags, hashes, timer frequency and every pair in ticks. Quartiles use Python's inclusive method and appear in ascending order.

The shared loop and memory traffic contribute to every result. One code layout, repeated data, scheduling and processor frequency can all affect the measurements. The driver leaves affinity and frequency settings alone. These observations do not predict inlined C, cold starts or whole-application speed.
