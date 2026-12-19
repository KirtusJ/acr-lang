# Emperor on Windows x64

The command is a native launcher for one local program at a time. It opens the named disk file for reading, supplies the bytes and optional input to the linked engine, and writes the result. There is no Python, runtime DLL from this project, source compiler or downloaded code on this path.

For programs that build other images or interpret source data, see the [development adapter](empdev.md). For files that span calls, choose [two-stage stream processing](empflow.md) or [fixed-width record processing](empfold.md).

## Build

Run `.\cmd\build.cmd` from a trusted checkout. It uses Clang's assembler and LLD, tested with LLVM 15.0.1. Set the environment variables CLANG and LLD to full executable paths if they are absent from PATH. The two definition files name operating-system imports. They require no SDK libraries. A failed build invalidates any old output still present. Build in a fresh directory for verification.

## Interface

```text
emperor [--raw] FILE.emp [HEX|- [BUDGET]]
```

- Use a stable, regular local program file. Paths follow [Windows argument splitting](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-commandlinetoargvw). The launcher opens the exact path, including its suffix. There is no fallback search. Bytes select the format. Files of 8209 through 4294967295 bytes reach the length diagnostic without a body read (status 1, exit 1). A file of 4294967296 bytes or more has no u32 transport length. The launcher reports a file error and exits 2 without truncating the length.
- Omit input or use a single hyphen for empty input. Otherwise supply one to 256 bytes as an even number of hexadecimal digits without a prefix, whitespace or separators. Do not pass secrets on a command line.
- Budget defaults to 1048576. An explicit budget is one to ten unsigned decimal digits in the u32 range. Values above 1048576 reach the engine for the documented diagnostic.
- Default output is one JSON object. Value is an unsigned decimal string. Output is lowercase hexadecimal. Offset is the failing byte or 4294967295 when no position is specified. Bound is the profile-1 W where defined. See the [result layout](../spec/0.md) and [profile 1](../spec/1.md).
- `--raw` writes the exact 288-byte result instead. Use a binary-safe pipe. A handle recognized as a Windows console is refused. Shell redirection can alter bytes. The tests capture the native pipe directly.
- Exit 0 indicates a successful invocation or help. Exit 1 means a rejection or trap with a result. Exit 2 means a launcher failure. Discard partial output on I/O error. The launcher never retries with a different program.

The launcher trusts its operating system, the command line supplied by its caller and the linked engine. It is a short-lived process. It has no service loop, signal recovery, isolation from administrators or time guarantee. Device paths, network shares, special files and concurrently modified files are outside the supported use. The [file API](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew) and the [x64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention) are part of this interface. The bare engine has no such file dependency.

On Windows x64, `cmd\tree.cmd` also builds `out\emperor-tree.exe`. It uses the same command line, program format and result contract. The [measured tradeoff](../bench/dispatch.md) depends on the workload. The default runner, development tools and file adapter use the standard engine.

For isolated command tests, run `python -O tests/cli.py` after building. See [test coverage](../tests/README.md).
