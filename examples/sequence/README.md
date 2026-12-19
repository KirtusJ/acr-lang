# Missing sequence numbers

A file contains unsigned 64-bit identifiers, one per eight bytes, little-endian. The identifiers must increase strictly. The job counts unused identifiers **between** the first and last record. An empty file and a singleton both give zero. A duplicate, decrease or wrap rejects the job.

Build the [file driver](../../cmd/empfold.md) and run from the repository root on Windows x64.

```powershell
.\out\empfold.exe examples\sequence\accept.emp examples\sequence\missing.emp examples\sequence\limits.bin 8 1000
```

The two identifiers are 0 and $2^{64}-1$. Expect phase 6 with 222 steps charged and scalar `"18446744073709551614"`. Using 221 steps fails during finalization. Read the result only on exit code 0.

## State and limits

| Offset | Length | Unsigned little-endian field |
|---|---|---|
| 0 | 8 | First identifier |
| 8 | 8 | Last identifier |
| 16 | 8 | Missing count |
| 24 | 4 | Reserved, zero |
| 28 | 4 | Record count |

Start with 32 zero bytes. [accept.emp](accept.emp) takes that state, an eight-byte batch count, up to 27 identifiers and zero padding to 256 bytes. It returns the new state and cumulative record count. [missing.emp](missing.emp) checks the state and returns the missing count without output bytes. The separate per-call bounds are 460 and 31 steps. The [driver](../../cmd/empfold.md) limits the file to $2^{32}-1$ bytes. Standalone tests also cover the larger record counts representable in the state.

## What the state establishes

For $n>0$ records, write $a,b$ for the first and last identifiers and $g$ for the number missing. Each adjacent pair contributes its difference minus one, so $b-a=g+n-1$ in ordinary integers. A singleton additionally requires $a=b$. For $n\ge2$ this equality with $g\ge0$ leaves at least $n-2$ possible interior values. Taking the first $n-2$ of them constructs one realization. These conditions check consistency. They cannot establish which records actually occurred.

For example, both `0,1,9` and `0,8,9` leave precisely the same state. No common suffix can recover the location of the gap. A consumer needing that information must retain more data. The [sequence tests](../../tests/sequence.py) compare both images with integer arithmetic and probe invalid states, short budgets and malformed frames.
