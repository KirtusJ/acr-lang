# Write a checked byte increment

Build a 56-byte Emperor program that accepts one byte and adds one. For inputs `00` through `fe`, it returns the sum twice, as an unsigned integer and as a single output byte. On `ff` the sum is 256. The instruction that tries to store that value in one byte must fail.

Use **PowerShell 7.2 or later on Windows x64**. [Build the runner](quickstart.md) first, then work from the repository root. PowerShell converts hex to bytes and writes the file. The five instructions in the file perform the calculation.

## Choose a profile

[Profile 0](../spec/0.md) supports straight-line computation with 16 unsigned 64-bit registers and eight predicates. Integers start at zero and predicates start false. Each instruction reads its operands before writing its destination. A checked arithmetic failure stops the program.

[Profile 1](../spec/1.md) adds output, 2,048 bytes of private scratch space, conditional blocks and bounded loops. Choose it here because the caller wants an output byte. Both profiles accept up to 256 bytes of input and require exactly one return, in the last cell.

## Encode the image

Every image starts with a 16-byte header. Multibyte fields are little-endian. These are the exact header bytes for the increment program.

| Byte offset | Hex | Meaning |
| ---: | --- | --- |
| 0 | `a7 43 52 1a` | Magic bytes identifying the format |
| 4 | `01 01` | Version 1, profile 1 |
| 6 | `00 00` | Reserved |
| 8 | `05 00` | Five instructions, including return |
| 10 | `01 00` | Exactly one input byte |
| 12 | `01 00` | Exactly one output byte on success |
| 14 | `00 00` | Reserved |

Each instruction occupies an eight-byte **cell**. The first four bytes are the opcode and the fields `x`, `y`, `z`. The final four bytes hold an unsigned immediate `k`. Unused fields must be zero. Cell number `i` starts at byte `16 + 8 × i`, counting from cell zero.

| Byte offset | Cell in hex | Operation |
| ---: | --- | --- |
| 16 | `04 01 00 00 00 00 00 00` | Read the input byte at index `r0` into `r1`. Register `r0` stays zero throughout. |
| 24 | `01 02 00 00 01 00 00 00` | Load the constant 1 into `r2`. |
| 32 | `10 01 01 02 00 00 00 00` | Add `r1` and `r2` and put the sum in `r1`. |
| 40 | `44 01 00 00 00 00 00 00` | Stage one byte from `r1` at output index `r0`. |
| 48 | `00 01 00 00 00 00 00 00` | Return `r1` and publish the staged byte. |

## Create the file and run it

Paste this block into PowerShell. It creates a new file under `out`. If the name is taken, choose a fresh basename before running the block.

```powershell
$hex = @(
    'a743521a010100000500010001000000'
    '0401000000000000'
    '0102000001000000'
    '1001010200000000'
    '4401000000000000'
    '0001000000000000'
) -join ''
try {
    $bytes = [Convert]::FromHexString($hex)
    $path = Join-Path (Resolve-Path .\out -ErrorAction Stop) 'increment.emp'
    $file = [IO.File]::Open($path, 'CreateNew', 'Write')
    try {
        $file.Write($bytes, 0, $bytes.Length)
    } finally {
        $file.Dispose()
    }
    .\out\emperor.exe $path 7f 5
} catch {
    $path = $null
    throw
}
```

```json
{"status":0,"offset":4294967295,"steps":5,"size":1,"value":"128","bound":5,"output":"80"}
```

The input `7f` means 127. The same sum appears in decimal as `"128"` and in hex as `"80"`. This program has no branches or loops, so a successful call always spends exactly five steps.

## Locate a failure

After the first call succeeds, keep the same shell open so `$path` still points to your file. Each of the following calls intentionally exits with code 1.

```powershell
.\out\emperor.exe $path ff 5
.\out\emperor.exe $path 7f 4
.\out\emperor.exe $path - 0
.\out\emperor.exe $path 7f 0
```

| Input and budget | Status | Offset | Steps | Bound | What happened |
| --- | ---: | ---: | ---: | ---: | --- |
| `ff 5` | 33 | 40 | 4 | 5 | The addition fits in 64 bits. The one-byte store rejects 256. |
| `7f 4` | 32 | 48 | 4 | 5 | The store succeeded. No step remained for return. |
| `- 0` | 12 | 10 | 0 | 0 | Empty input violates the header before execution. |
| `7f 0` | 32 | 16 | 0 | 5 | Validation succeeded. The first cell had no budget. |

All four results have zero size, an empty output and a zero scalar. A trapping operation costs one step. A cell stopped by the budget costs none. A zero budget can reveal a valid profile 1 program's structural bound before execution. Profile 0 always reports zero in `bound`.

For a malformed instruction, the offset can point **inside** a cell. Changing the destination byte at offset 33 from `01` to `10` selects integer register 16, outside the range 0–15. That image gets status `11` at 33 before the engine checks input length. See the [validation order](../spec/0.md) and [control and cost rules](../spec/1.md).

## Test the complete input range

The expected answer comes from ordinary integer addition in the caller. Test the scalar, output and failure position separately. This also catches a program that passes the `7f` example by always returning 128.

```powershell
foreach ($n in 0..255) {
    $arg = $n.ToString('x2')
    $line = & .\out\emperor.exe $path $arg 5
    $exitCode = $LASTEXITCODE
    $reply = $line | ConvertFrom-Json -ErrorAction Stop
    if ($n -lt 255) {
        $sum = $n + 1
        $ok = $exitCode -eq 0 -and $reply.status -eq 0 -and
            $reply.offset -eq 4294967295L -and $reply.steps -eq 5 -and
            $reply.value -ceq [string]$sum -and $reply.size -eq 1 -and
            $reply.output -ceq $sum.ToString('x2')
    } else {
        $ok = $exitCode -eq 1 -and $reply.status -eq 33 -and
            $reply.offset -eq 40 -and $reply.steps -eq 4 -and
            $reply.value -ceq '0' -and $reply.size -eq 0 -and $reply.output -ceq ''
    }
    if (!$ok -or $reply.bound -ne 5) { throw "Unexpected result for $arg" }
}
'All 256 inputs passed'
```

This checks one image with one budget on one runner. For a wider regression check, run `python -O tests/cli.py` with Python 3.11 or later after the command build. The [verification guide](../tests/README.md) covers the independent Rust evaluator and tests for malformed images.

## Call the engine directly

The Windows runner handles the calling convention for you. For a native embedding, follow the complete [x86-64 ABI](../spec/abi.md), including its stack requirements. The caller owns one contiguous, writable 16 KiB mailbox aligned to 16 bytes. Pass its address to `emp_run` in `RCX` using the [Windows x64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170). Keep the mailbox exclusive throughout the call.

| Mailbox byte offset | Data for the `7f` example |
| ---: | --- |
| 496 | Four little-endian 32-bit words. Write image length 56, input length 1, budget 5 and zero. |
| 512 | One input byte `7f` |
| 1,024 | All 56 image bytes |
| 0 | After return, read the 288-byte result here. |

In the result, read 32-bit status, diagnostic offset, steps and size at offsets 0, 4, 8 and 12. The 64-bit scalar starts at 16, the 32-bit bound at 24 and the payload at 32. Check status and size before consuming the payload. Copy any data you need to keep before reusing the mailbox. The [Rust binding](../rust/README.md) gives a typed example.

**Next** · [Build an image with another Emperor program](../library/packer/README.md) · [Inspect or edit an image](../examples/develop/README.md) · [Documentation home](README.md)
