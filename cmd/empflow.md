# Streaming a file through two Emperor programs

Build with `.\cmd\build.cmd` on Windows x64. The adapter executes two profile 1 images for each part of one file and a final pair at end of file. The executable contains the engine. It requires no interpreter for a second language.

```text
empflow A.emp B.emp FILE CHUNK TOTAL_STEPS
```

Supply stable, regular, local files. Specify a chunk size of 1 through 110 bytes and a shared unsigned 64-bit step limit in decimal, each with at most 20 digits. The input file can contain up to 4,294,967,295 bytes. This is a transport ceiling. It is neither a tested maximum nor a recommendation for a time-critical job.

## Example

Create a file with two LF-terminated numbers. Run the [decimal parser and aggregator](../examples/flow/README.md) in two-byte chunks. The PowerShell line creates the input fixture only.

```powershell
[IO.File]::WriteAllBytes("$PWD\out\numbers.txt", [byte[]]@(51,10,55,10))
.\out\empflow.exe examples\flow\decimal.emp examples\flow\aggregate.emp out\numbers.txt 2 20000
```

Expect `phase` 6 and `output` equal to `02000000000000000a0000000000000003000000000000000700000000000000`. The four little-endian words indicate two numbers with sum 10, minimum 3 and maximum 7. Try a limit of 643 on the same input. The first parser call can finish, but the aggregator cannot begin execution. The adapter publishes no state.

## Interface

All indices start at zero. Both private states are initially 32 zero bytes.

| Stage | Input | Output | Scalar |
|---|---|---|---|
| A | 144 bytes. Old A state, payload length n, final flag, 110 bytes of payload with zero padding | 256 bytes. New A state, one count byte m, 223 frame bytes | m ≤ 55 |
| B | 256 bytes. Old B state, m, the 223 frame bytes from A | 32 bytes of new B state | m |

Only the final request has n = 0 and flag 1. Earlier requests have n > 0 and flag 0. The adapter checks both statuses, both output lengths, the count byte, the two scalars and the count limit before replacing either state. The programs define the meaning of the frame, including any internal padding. The adapter has no decimal or statistics logic.

### Limits and accounting

For a file of S bytes and chunk size c the attempt limit is `4 + 2 ceil(S / c)`. Two attempts probe the interfaces at zero credit. Successful probes must trap at byte 16 with status 32 and no spend. The final two calls process EOF, even for an empty file. Every attempt counts. Any failure stops the stream. No retry occurs.

For each subsequent call the adapter reserves the smaller of remaining credit and 1,048,576. It charges actual fetched cells including a trapping instruction, refunding only the unspent portion. A budget trap can spend zero. The [shared assembly](flow.inc) assumes a trusted synchronous engine, stable requests and one owner. Only a successful final pair makes the B state available for output. With the maximum file size the number of attempts fits 34 bits and the maximum total debit is at most 2^53. Steps and remaining credit use decimal strings in JSON.

Two mailboxes occupy 32,768 bytes, the driver context occupies 128 and the read buffer occupies 56,320. Each read group holds up to 512 chunks. The adapter also uses stack space, a report buffer and operating-system resources. Reads may run ahead of acceptance. Input size, host memory traffic, validation, wall time and I/O are outside the step charge.

### Completion

Check exit status and the entire record before consuming data. Only exit 0 with phase 6, the expected counts, and a complete 32-byte result is a successful job.

| Exit | Phase | Meaning |
|---|---|---|
| 0 | 6 | Both stages completed through EOF |
| 1 | 1, 2 | A or B failed the structural or interface probe |
| 1 | 3, 4 | A or B trapped or returned an inconsistent result |
| 1 | 5 | Internal driver invariant failed |
| 2 | None required | Usage, file or reporting failure. Ignore any partial bytes |

`status` and `offset` describe the last rejected engine reply. For a mismatch in the interface they can indicate ordinary engine success or a normal zero-budget trap. The phase determines whether the job succeeded. `calls` includes probes, `limit` is the attempt ceiling, and `accepted` counts payload bytes through the last completed data pair. An accepted prefix is never a resumable checkpoint. An empty output string on failure contains no application result.

The owner must ensure the identity of both images, the provenance and stability of the file and the intended semantics. Correct lengths and equal counts cannot establish any of these. This publication rule covers private memory in this process. It provides no transaction across devices, no guaranteed erasure of caller buffers and no upper bound on blocking time.
