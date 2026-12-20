# Windows x64 libraries

A machine can supply the exact [instruction bytes](contract.md#byte-grammar) that an application will call. Each input file holds one complete function, including the return sequences. There is no source parser on the binary path. Use the [examples](README.md#binary-input) to build a library.

| Input | Validate only | One COFF object | One to sixteen named functions |
|---|---|---|---|
| Raw x86-64 | `check CODE.bin` | `wrap NAME CODE.bin NEW.obj` | `pack NEW.dll NAME CODE.bin …` |
| Text | `--raw SOURCE.emx NEW.bin` also emits bytes | `object NAME SOURCE.emx NEW.obj` | `library NEW.dll NAME SOURCE.emx …` |
| Emperor DLL | `verify LIBRARY.dll` | — | — |

The table gives the arguments after `emx`. Place `--shared` before the command to require the [shared word profile](concurrency.md) for every function. A file cannot mix profiles. A raw stream and a COFF object have no separate ownership tag. Select the correct checker before loading or linking.

Names match `[A-Za-z_][A-Za-z_0-9]{0,7}`. Sort by unsigned ASCII, case sensitive, shorter prefix first. The order fixes ordinal numbers and code slots. A public client should use the name. Adding a preceding name can change an ordinal. The output path and source paths are absent from the file.

## Execution

The [writer](library.inc) accepts one bounded function at a time. It checks the actual bytes in each final slot. A rejected function prevents publication of the whole library. Loading requires a trusted file and the normal Windows x64 loader. There is no entry point, import table, writable section, TLS initializer or embedded interpreter. Instructions contain no absolute image addresses. Windows resolved both copies of the maximum fixture at distinct addresses in the [loader test](../../tests/x64_library.py).

Both profiles use the [Win64 register convention](contract.md#call-boundary). The host supplies valid storage and enforces the selected access policy. Code runs directly with the caller's privileges. These functions qualify as [leaves](https://learn.microsoft.com/en-us/cpp/build/stack-usage?view=msvc-170#function-types) because they make no calls, preserve the stack pointer and leave nonvolatile registers unchanged. The older Core engine saves registers and has [different metadata requirements](verification.md#core-packaging).

## File layout

The format is a closed subset of [PE32+ for AMD64](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format). For N functions, let C = 512 × ceil(N / 4). All integers are little endian. The file has 1024 + C bytes.

| File offset | RVA | Length | Contents |
|---:|---:|---:|---|
| 0 | 0 | 512 | Fixed MZ and PE headers with code extent C |
| 512 | 4096 | 512 | Read-only export directory and lengths |
| 1024 | 8192 | C | Executable, read-only code slots |

The metadata starts with the export directory. Its internal filename is always `Emperor.dll`. The unused bytes and unused table entries are zero. For zero-based i below N, use these offsets relative to the metadata.

| Offset | Field |
|---:|---|
| 20, 24 | Both 32-bit counts equal N |
| 64 + 4i | 32-bit function RVA, 8192 + 128i |
| 128 + 4i | 32-bit name RVA, 4320 + 9i |
| 192 + 2i | 16-bit table index i, public ordinal i + 1 |
| 224 + 9i | Nine bytes containing the symbol with a zero terminator and zero padding |
| 368 + i | One byte recording the complete instruction length, at most 128 |
| 384 | Four zero bytes for private functions or ASCII `CAS1` for shared functions |

The code for i begins at file offset 1024 + 128i. The rest of its slot and all unused code space are filled with `cc`. No allowed branch lands on this padding.

## Assurance boundary

`verify` reads a file as data. It checks the count and size, takes names and lengths from fixed offsets, rechecks every instruction stream and rebuilds the canonical file in a separate buffer. The full file must compare equal. The checker never follows an input RVA. The writer and verifier share layout code. [An independent serializer](../../tests/x64_library.py) checks the layout in tests.

Verification cannot identify the intended calculation, authenticate the producer or prevent a file replacement after inspection. Changing one conditional move in `credit` produces a different valid library. Pin approved bytes separately, control the load location and check the result contract. A general DLL, a signed or post-processed file, or an object from an external linker can be a valid Windows artifact and still fall outside this format.
