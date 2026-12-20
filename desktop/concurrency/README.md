# Emperor concurrency on Windows

Run one counter workload through native Emperor functions and a managed reference. The window displays committed units per second, attempts, conflicts, elapsed time and the independently checked total. It exposes a practical choice for an application. Does the next reader need to see each unit, a whole batch or only the final total?

## Start

On Windows x64 with .NET Framework 4.8, extract the portable folder and launch **Emperor.exe** beside **Private.dll** and **Shared.dll**. Select workers and units per method, then choose **Run comparison**. A second request replaces the pending run. Cancel discards unpublished results. Closing during work asks the workers to stop and drains the current request before closing.

To build from a trusted checkout, use [the native toolchain](../../native/x64/README.md#build-on-windows-x64) and the 64-bit .NET Framework C# compiler. Run these commands at the repository root. Supply fresh output names.

```powershell
.\native\x64\build.cmd
.\desktop\concurrency\build.cmd out\counter
.\out\counter\Emperor.exe
```

The host uses Windows Forms. The two small libraries come directly from the checked-in raw instruction streams via `emx pack` and `emx --shared pack`. Launching the application requires neither a compiler nor Python. It accepts no external code or user-supplied libraries.

## What the four rows measure

| Method | Work per attempt | When is the combined total available? |
|---|---|---|
| Worker totals | Private [sum](../../native/x64/examples/sum.emx) adds one. The caller reads its own result. | After a host reduction following all joins |
| Shared word | [claim](../../native/x64/examples/claim.emx) attempts to add one | At each successful comparison |
| Batch of 64 | The same function attempts up to 64 units, with a shorter final block per worker where needed | Once per successful block |
| .NET reference | Managed checked add followed by [Interlocked.CompareExchange](https://learn.microsoft.com/en-us/dotnet/api/system.threading.interlocked.compareexchange?view=netframework-4.8.1) | At each successful comparison |

Rows run in display order. Each rate is one observation including worker wake-up, calls and joins. Bar length is relative to the fastest finished row. The meter tracks processed input. Units in a batch count individually towards the rate even though they share one call. A final total alone cannot establish visibility during a run. Use the [rotated benchmark](../../bench/x64/concurrency.md) to compare repeated observations.

## Ownership and cancellation

* [Native.cs](Native.cs) checks the two complete files against embedded hashes before loading from the application directory. It checks the mapped export bytes as well. The [loader](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryexw) retains the images for the process lifetime. Use a trusted local directory. Hashes in a replaceable executable do not authenticate its publisher.
* [Trial.cs](Trial.cs) starts dedicated workers behind a gate and keeps the arena alive through their [joins](https://learn.microsoft.com/en-us/dotnet/api/system.threading.thread.join?view=netframework-4.8.1). Only status 39 is retried. A streak of 4,096 conflicts fails the run. No caller may infer a retry guarantee. Workers count outcomes independently and never touch a control. A worker failure cancels its siblings.
* [Window.cs](Window.cs) keeps one live run and at most one pending request. A UI timer samples progress and consumes finished rows. Only the message loop changes controls. [Cancellation](https://learn.microsoft.com/en-us/dotnet/standard/threading/cancellation-in-managed-threads) is cooperative. A call already in progress can still commit to its own arena. No cancelled run supplies the next result. A fault also discards the queued request and displays an error. Forced process termination and asynchronous thread abort are outside this protocol.

## Exercise the application

```powershell
.\out\counter\Checks.exe
.\out\counter\Checks.exe ui out\lifecycle
.\out\counter\Checks.exe sweep out\sweep.csv
```

[Checks.cs](Checks.cs) exercises the same host code. The first command covers 48 trials across 1, 2, 4 and 8 workers, including no retries, a saturated cap, the sign boundary, the maximum word and zero capacity. It also forces a worker error. The second command runs a real off-screen forms message loop. It blocks a worker, cancels and replaces pending work, checks run identity and verifies that the UI continues to service a timer. It repeats 50 times, captures completed normal and compact windows, checks closing during a blocked run and bypasses the normal close path with direct disposal. It requires an interactive Windows session. It does not measure frame times or certify responsiveness on every machine. The last command writes the timing sweep.

[One-word contract](../../native/x64/concurrency.md) · [Native checks](../../native/x64/verification.md#shared-updates) · [Emperor](../../README.md)
