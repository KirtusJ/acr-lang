# Folding fixed-width records into one result

`empfold` runs two Emperor programs. An update program receives batches of records and carries a private state. A second program receives that state once, after the last batch. The operating system handles the file. Neither program can read the file directly.

On Windows x64, build with `.\cmd\build.cmd` in a trusted checkout. The [PCP-OS driver](../pcpos/fold.s) uses the same [record logic](fold.inc) on supplied data. The production of the test files and the comparison with other implementations are separate from running the command.

```text
empfold UPDATE.emp FINISH.emp FILE RECORD_BYTES TOTAL_STEPS
```

Both numeric arguments are unsigned decimal strings of at most 20 digits. The record size is 1 through 244 and the shared step credit is 0 through $2^{64}-1$. The state must leave room for at least one record. Use stable regular files on a trusted local disk. The input data file can contain at most $2^{32}-1$ bytes. This is a transport limit.

## Example

[Two binary32 products](../mathematics/pairs.bin) give a total just below a binary32 midpoint. Use the exact [update](../mathematics/README.md) and the separate [conversion](../mathematics/round32.md).

```powershell
.\out\empfold.exe mathematics\dot32.emp mathematics\round32.emp mathematics\pairs.bin 8 1575
```

Expect exit 0, phase 6, four calls, value `"5360320513"` and the 80 bytes of [exact state](../mathematics/midpoint.bin) in hexadecimal. With 1,574 steps the final call runs out of credit. Even though all 16 input bytes have been accepted, exit 1, phase 4 and status 32 leave both `value` and `output` empty. The [sequence example](../examples/sequence/README.md) uses the same adapter for a different type of record.

## Program contract

Use two profile 1 images. Let S be the update program's output size, and R the supplied record size. Require $4\le S\le247$ and $S+8+R\le256$. All fields are little-endian.

| Field | Update input, exactly 256 bytes |
|---|---|
| First S bytes | State. Initially all zeros. Last four state bytes hold the cumulative record count as u32 |
| Next 8 bytes | Number of records in this batch, as u64 |
| Remaining bytes | Complete records in file order followed by zero padding |

The caller batches as many records as will fit, up to $\lfloor(248-S)/R\rfloor$. Each update must return S bytes. Its scalar result and the last four bytes of its state must both equal the cumulative number of records accepted **including this batch**. Only then can its output become the next input. The application must check the record contents. The adapter checks lengths and counts.

The final program takes S input bytes, returns a scalar and produces no output bytes. It must handle an all-zero state if the application allows an empty file. There is no empty update. A file ending in an incomplete record fails before either program executes.

## Accounting

With N input bytes and K bytes per full batch, the owner allows exactly $3+\lceil N/K\rceil$ invocations for a complete job. Two probes inspect each image with zero credit. They require profile 1 and a zero-spend budget trap at offset 16 on a correctly sized input. Then come the updates and a single final call. Both images are validated on every invocation.

Before each working call the owner reserves the lesser of the remaining credit and 1,048,576. Reported cost must fit that offer. The unused portion is returned even on a normal trap. Overreported spend stops the job without a refund. A partial result is never made available for restart. Input reading can run ahead of acceptance. The owner checks end of file and successful closure before reporting success.

The two mailboxes occupy 32,768 bytes in all. The Windows driver allocates 128 bytes of context, a 62,464-byte read buffer for up to 256 batches and a 1,024-byte report buffer. Stack, code, OS resources and startup are additional. Cell credit excludes validation, copying, file I/O and wall time. See the [composition rules](../spec/composition.md) and the [synchronous file API](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-readfile).

## Interpreting a reply

| Exit | Phase | Meaning |
|---|---|---|
| 0 | 6 | All batches and the final program succeeded |
| 1 | 1 or 2 | Update or final interface rejected during a probe |
| 1 | 3 or 4 | Update or final program trapped, or a reply failed the interface check |
| 1 | 5 | Internal accounting or sequencing check failed |
| 1 | 7 | Incomplete record |
| 2 | None required | Usage, file or reporting failure |

Check the process exit code, phase and entire response. `status` and `offset` are the rejected engine status and offset if one exists. A job can fail despite status 0. `calls` includes probes. `limit` is zero before the probes, two during the probes and the job ceiling thereafter. `accepted` counts complete input bytes through the last accepted update. `steps` and `left` are decimal strings. Only on success is `value` the final unsigned decimal scalar and `output` the state's S bytes in hexadecimal. Discard any partial response on a write error.

A structurally correct program can return nonsense. The [test suite](../tests/fold.py) substitutes a final program that always returns zero and passes all interface checks despite seven missing sequence numbers between 1 and 9. Application-specific tests, input identity, trusted control of images and ownership of effects remain necessary.

## Workspace lifetime

Each job needs a new zeroed pair of mailboxes and zeroed context before installing the request. The Windows command uses process storage once. The PCP-OS driver clears it before every job. Reinitializing just the lengths and credit in an old workspace would break the contract.

The [linked-code test](../tests/fold_context.py) deliberately leaves the count and a matching state for identifier 0 in place, then supplies a file containing only identifier 9. The private routine returns eight gaps where a fresh invocation returns zero. Changing just the count or just the state causes rejection in this case. Matching internal counters cannot establish input identity. The same test checks the call limit by attempting an extra charge after finalization at ten budgets.

## Verification

[Lean](../proof/Fold.lean) checks the batch formula, count limits, credit arithmetic and completion conditions of an abstract trace after the probes. Rejection anywhere in that trace rules out a successful publication. The model takes each reply's acceptance flag as given. It does not verify the engine, files, register allocation, x86 instructions or OS behavior.

Follow the [test guide](../tests/README.md) to build the runner and set up Rust and Lean, then run

```text
python -O tests/fold_proof.py
python -O tests/sequence.py --full
python -O tests/fold.py
```

Add `--work PATH_TO_LAB` to the last command for a guest comparison. The stress case supplies 131,075 pairs over 1,048,600 bytes. Each group of five pairs contributes a huge positive product, one, two zeros and the negation of the huge product. The exact sum is 26,215. Neither block boundaries nor file refills stay aligned to the five-pair groups.
