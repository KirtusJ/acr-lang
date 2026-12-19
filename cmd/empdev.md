# Binary file adapter

Build from the repository root with `.\cmd\build.cmd`. The normal [runner](README.md) remains available. Both binaries contain the same engine. This adapter is a Windows x64 caller for development with regular files.

```text
empdev file    TOOL.emp FILE|-      HEX|- NEW.emp|- [BUDGET]
empdev subject TOOL.emp SUBJECT.emp HEX|- NEW.emp|- [BUDGET]
empdev text    TOOL.emp SOURCE      HEX32 NEW.emp|- [BUDGET]
```

The fourth argument is a hexadecimal byte sequence in transport order. A single hyphen means no suffix. In text mode it must be exactly four bytes, such as `05000000` for a little-endian 5. The last required argument selects a new file or `-` for reporting alone. Budget syntax and JSON follow the ordinary runner.

| Mode | Bytes presented to TOOL |
|---|---|
| file | Exact file contents followed by the suffix. A hyphen in the file position means empty data. |
| subject | A complete validated image, zeros, then the suffix at the end of the tool's declared input. |
| text | A nonempty ASCII file without NUL, zeros, then the four supplied bytes at the end of the declared input. No tokenization, trimming, transcoding or line-ending conversion. |

Reject a tool file longer than 8,208 bytes, an input file longer than 256 bytes or any combination that cannot fit the selected envelope. The file mode passes a short request on to the engine, which enforces its own exact input length. Preflight of a subject uses its actual length **before** adding padding. Without this order, a missing final zero could be supplied by the transport.

## Export

1. The requested tool must return status zero. For a new file its scalar must be a length from 24 through the published byte count. All remaining published bytes must be zero.
2. Copy exactly that prefix into a second mailbox. Supply its declared input length and a budget of zero. Require a budget stop at byte 16 with no steps spent. The engine checks structure before fetching a cell. Subject validation uses the same test. Changes to validation order require reconsidering this adapter.
3. In a trusted local working directory open one new basename. Use one through 64 lowercase ASCII letters, digits, hyphens or underscores followed by `.emp`. Device stems are excluded. No directories, streams or alternate suffixes. One [CREATE_NEW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew) request avoids the existence-check race described in Rust's [create_new](https://doc.rust-lang.org/std/fs/struct.OpenOptions.html#method.create_new). Require a disk handle, complete [writes](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-writefile), [flush](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-flushfilebuffers) and close before reporting success.

Exit 0 means a successful invocation or help. Inspect the verdict as required by the particular tool. Exit 1 reports a tool rejection or trap. Exit 2 means the adapter failed and output is untrusted. Errors can leave a partial file, or a complete one if the diagnostic stream failed. The adapter never deletes a path on error. Never assume an existing file was produced by a failed invocation. This is neither a transactional filesystem protocol nor protection against a hostile working directory.

Use stable local input paths in a trusted directory. Do not supply arbitrary paths from an untrusted party. Opening a handle can have effects before its type is known. Windows [device and namespace rules](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file) apply. The adapter trusts exclusive ownership and the OS, handles no device or network inputs and gives no power-loss guarantee. Direct file I/O avoids depending on shell redirection, whose treatment of native output [changed in PowerShell 7.4](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_redirection).

Try the [builder, checker and editor](../examples/develop/README.md) or [source interpretation experiment](../examples/source/README.md). Run `python -O tests/empdev.py` to exercise the built executable separately.

## Generating a program

The [recipe packer](../library/packer/README.md) takes a 256-byte request file. To run it in the working directory containing the built executables, follow the [square-root example](../library/packer/README.md#run-an-example). Use a fresh output name. A refusal from the producer may have engine status zero and a scalar above 256. Such a value is never an export length.
