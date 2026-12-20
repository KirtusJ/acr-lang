# Shared counters and desktop call costs

Two experiments ask different questions. How does one contended word scale? What happens if the same function runs in a native loop while keeping the number of publications fixed?

## Contention

[Raw sweep](../../evidence/x64/concurrency.csv) · [Trial code](../../desktop/concurrency/Trial.cs) · [Driver](../../desktop/concurrency/Checks.cs)

Windows x64, Intel Core i5-10210U, four cores, eight logical processors. Each trial processes 1,000,003 units. Entries below are median millions of committed **units** per second with progress enabled. The last column pools conflicts over all calls to the shared one-unit method for that row.

| Workers | Private totals | Shared word | Batch of 64 | Managed reference | Shared conflicts |
|---:|---:|---:|---:|---:|---:|
| 1 | 32.37 | 32.24 | 1,715.48 | 103.74 | 0% |
| 2 | 31.92 | 32.05 | 934.22 | 22.39 | 9.4% |
| 4 | 43.86 | 14.95 | 904.46 | 15.63 | 50.2% |
| 8 | 60.90 | 11.38 | 686.67 | 10.54 | 70.5% |

All 128 measured trials matched the expected totals and success counts. An attempted update that lost a comparison cost time and contributed zero units. The highest observed streak was 661 conflicts. The program aborts at 4,096 consecutive conflicts. These observations cannot bound a future streak.

Each method warmed up on 50,000 units for each worker count. Eight rounds rotated the four methods across all positions twice, alternating progress conditions within each position. Each table entry uses four observations. The file contains the other four with end-only progress, peak conflict streaks and call rates. Progress normally advances every 4,096 units per worker and at the end. It shares a counter separate from the tested cell. Timing starts at gate release and ends after joins, before reductions and validation. The managed comparison word is padded separately. The native cells are 128-byte aligned. The OS schedules the threads. There is no fixed frequency or affinity.

Two-worker managed throughput ranged from 20.46 to 74.43 million units/s with progress enabled. Avoid ranking close results. The most robust distinction here is between publication policies. Private totals can be combined later when no online reader needs a global cap. The batch row is one add per block. It is unsuitable if intermediate values must be visible or rejected individually.

## Managed to native boundary

[Raw timings](../../evidence/x64/boundary.csv) · [Managed loop](Boundary.cs) · [C loop and controls](boundary.c)

One thread, one aligned word, 1,048,576 individual calls per condition. Both implementations add one to the same word with the same inclusive cap. Both compare and exchange once per increment. The native loop makes a separate indirect call on every iteration. A third target immediately returns zero without changing the word.

| Individual calls per managed transition | Emperor ns/unit | Clang C ns/unit | Return only ns/call |
|---:|---:|---:|---:|
| 1 | 29.325 | 29.705 | 25.094 |
| 16 | 9.848 | 9.638 | 2.917 |
| 256 | 8.627 | 8.565 | 1.382 |
| 1,048,576 | 8.233 | 8.233 | 1.227 |

These are medians over 12 rounds with one full warm-up. All 12 conditions occupied each position once. With one managed transition per loop, Emperor ranged from 8.069 to 10.756 ns and Clang C from 7.879 to 9.596 ns. The matching rounded medians give no general speed ordering. The larger change came from how often the application crossed the boundary. The return-only control supports this interpretation. Subtracting its time would not isolate an instruction cost.

A [clean rebuild and repeat](../../evidence/x64/boundary-repeat.csv) on the same machine gave medians of 8.215 ns for Emperor and 8.003 ns for Clang C in the native loop. With a delegate per call the medians were 27.529 and 28.077 ns. Both executions used a benchmark DLL with SHA-256 `9647f18cf5f88ba822cb08e79f3ba00d2156b612319bb5ac2ea582434ca6ad64`. The second run changes the native ranking from a rounded tie to a small Clang lead. It preserves the much larger difference between call paths.

The first row calls a [managed delegate](https://learn.microsoft.com/en-us/dotnet/api/system.runtime.interopservices.marshal.getdelegateforfunctionpointer?view=netframework-4.8.1) for every operation. Other rows pass the target pointer to a native loop. This changes both transition frequency and loop machinery. Every attempt still publishes separately, unlike the batch-of-64 policy. The driver checks the combined status, final word and adjacent guards for each timed sample. It also checks each target on 216 boundary inputs before timing. It does not inspect intermediate values during timing.

Clang and LLD 15.0.1, generic Windows x64, `-O3`, freestanding C11 with [atomic builtins](https://gcc.gnu.org/onlinedocs/gcc/_005f_005fatomic-Builtins.html). Disassembly of the measured C routine showed an initial load, checked arithmetic, a cap branch and a locked comparison. The host loop called through a register. No speed conclusion extends to inlined C, another processor, vector workloads or simultaneous callers. The C fixture is test-only.

## Reproduce

Run in a trusted checkout with the [Windows build prerequisites](../../desktop/concurrency/README.md#start). Choose new output names.

```powershell
.\native\x64\build.cmd
.\bench\x64\boundary.cmd out\boundary
.\out\boundary\Checks.exe sweep out\counters.csv
```

The first measurement writes `out\boundary\boundary.csv`. Its timer records [Stopwatch ticks](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps) and frequency. The second writes `out\counters.csv`. The desktop example needs neither the benchmark DLL nor its native loop.

[Desktop comparison](../../desktop/concurrency/README.md) · [Shared contract](../../native/x64/concurrency.md) · [Private function benchmark](README.md)
