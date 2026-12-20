# Sort 16 bytes with Emperor

Run [sort16.emp](../examples/sort16.emp) on a sequence with two bytes out of order. Then take away one step. The second run shows exactly when a program makes its output available.

## Build the runner

Use **Windows x64**, PowerShell and [LLVM](https://releases.llvm.org/download.html) with `clang.exe` and `lld.exe` on your path. Open PowerShell in the root of a trusted Emperor checkout, where you can see the `cmd` and `examples` directories. The build uses LLVM to assemble and link the Windows tools. The example program is already in executable Emperor format.

```powershell
.\cmd\build.cmd
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
```

You should see usage lines for four commands. This experiment uses `out\emperor.exe`. If the build fails, stop and check the [tool paths](../cmd/README.md) before using any existing executable.

## Allow 978 steps

Each pair of hex digits represents one input byte. The first two bytes are `01 00`, followed by `02` through `0f`. The last argument is a decimal step budget.

```powershell
.\out\emperor.exe examples\sort16.emp 010002030405060708090a0b0c0d0e0f 978
```

```json
{"status":0,"offset":4294967295,"steps":978,"size":16,"value":"0","bound":2385,"output":"000102030405060708090a0b0c0d0e0f"}
```

Exit code `0` and `status: 0` mean the program returned. Read its answer in `output`. All 16 bytes are present, now starting with `00 01`. This program uses the scalar `value` only to return zero. The offset `4294967295` means there is no diagnostic position.

The engine charged 978 instructions for this input. The larger `bound` of 2,385 is a conservative upper limit calculated from the program's structure. Validation happens before execution and has a separate cost. Neither count measures elapsed time.

## Stop one step early

This command **intentionally exits with code 1**. Run it on its own and inspect the reply.

```powershell
.\out\emperor.exe examples\sort16.emp 010002030405060708090a0b0c0d0e0f 977
```

```json
{"status":32,"offset":240,"steps":977,"size":0,"value":"0","bound":2385,"output":""}
```

Status `32` means the budget ran out. Byte 240 is the final return instruction. The program has already staged two eight-byte writes, but the engine releases them only on return. The zero scalar here is a failure placeholder. Check status before using either result field.

## Change the data

Keep the smaller budget and put the first two bytes in order.

```powershell
.\out\emperor.exe examples\sort16.emp 000102030405060708090a0b0c0d0e0f 977
```

This run succeeds in **975 steps**. Avoiding the swap saves three instructions. The [sorting algorithm](../examples/profile1.md) explains why the bound stays the same.

If you get status `12`, check that you supplied exactly 32 hex digits. An odd number of digits or a missing file gives launcher exit `2` instead. In PowerShell, inspect `$LASTEXITCODE` immediately after the command.

**Next** · [Write your own binary program](authoring.md) · [Use Emperor with an AI system](integration.md) · [Documentation home](README.md)
