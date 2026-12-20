# Running an Emperor bundle over binary files

`empstream` runs a sequence of [profile 1](../spec/1.md) images in one Windows x64 process. Each turn calls one image. Its reply selects the next image, asks for a window of bytes and can append up to 128 bytes. The program decides which bytes to emit and when to finish. The [runner](empstream.s) owns the files and enforces the limits.

## Build and run

From the repository root in PowerShell, put `clang.exe` and `lld.exe` on PATH or set `CLANG` and `LLD` to their full paths. The [build script](stream.cmd) assembles [the compact engine](../engine/compact.s) and embeds it in `out\empstream.exe`. The executable imports only Kernel32 and Shell32.

```powershell
.\cmd\stream.cmd
.\out\empstream.exe --help
```

```text
empstream BUNDLE INPUT ASSET_OR_- NEW_OUTPUT
```

For example, run [Folio Press](../apps/folio/press/press.emps) on a short ASCII document. This example creates a fresh folder each time. The dash supplies an empty asset.

```powershell
$demo = New-Item -ItemType Directory -Path (Join-Path .\out ([guid]::NewGuid().ToString('N')))
[IO.File]::WriteAllText("$demo\note.txt", "# Field notes`nAcross the river.`n", [Text.Encoding]::ASCII)
.\out\empstream.exe apps\folio\press\press.emps "$demo\note.txt" - "$demo\note.pdf"
if ($LASTEXITCODE -ne 0) { throw "Press failed" }
Get-Item -LiteralPath "$demo\note.pdf"
```

Press interprets the heading, lays out the text and generates the PDF. Another bundle can consume and produce arbitrary binary data under the same interface. Each application can impose tighter limits than the port.

## Bundle and turn interface

Concatenate 1 through 512 ordinary `.emp` images without separators or a wrapper. The first image is number 1. Each image has a 16-byte header and `N` eight-byte cells, where `N` is a little-endian u16 at byte 8 and must be 1 through 1,024. Every image must declare profile 1 and `L = O = 256`. A truncated image, stray trailing bytes or a rejected image anywhere in the bundle prevent execution. The separate Press JSON index is optional for inspection.

Both the input frame `F` and the staged output `O` contain 32 little-endian unsigned 64-bit words. Indexing starts at zero, so word `i` starts at byte `8*i`. Each invocation uses the ordinary [mailbox ABI](../spec/abi.md).

| Input | Contents |
|---|---|
| F0–F11 | Persistent state. All twelve words start at zero. |
| F12 | Input file length in bytes. |
| F13 | Asset length in bytes, zero for `-`. |
| F14 | Bytes appended before this turn. |
| F15 | Valid bytes in the window, 0 through 128. |
| F16–F31 | Window bytes, zero-padded to 128 bytes. The first turn starts at input offset zero. |

| Reply | Effect |
|---|---|
| O0–O11 | Replace all twelve state words for the next turn. |
| O12 | Choose the next source. 0 selects empty, 1 input, 2 asset, 3 output so far, 4 scratch. |
| O13 | Byte offset in that source. It can equal its size, yielding an empty window. Source 0 requires offset zero. |
| O14 | Append the first 0 through 128 bytes from O16–O31. |
| O15 | Zero skips the write. A slot from 1 through 8,192 stores the old F14 as a little-endian u64 at scratch offset `8*(slot-1)`. |
| Scalar result | A valid one-based image number continues execution. Zero finishes after this append. Every other value aborts. |

The 65,536-byte scratch array starts at zero and survives turns. It is separate from the engine's private per-call scratch. The runner records the old length, appends the payload and then checks the selected window against the updated source. A turn can immediately read its own append or scratch write on the next invocation. The window length is `min(128, source_size - offset)`. An offset beyond the end aborts. The runner checks the request even on the final turn. Finishing with zero **bytes** fails. A nonempty result consisting entirely of zero bytes is valid.

## Limits and accounting

| Resource | Maximum |
|---|---:|
| Bundle | 512 × 8,208 bytes |
| Input, asset and output | 64 MiB (67,108,864 bytes) each |
| Execution turns | 2,000,000 |
| Fetched cells per turn | 1,048,576 |
| Fetched cells across the job | 1,000,000,000 |

Before turn 1 the runner probes each image with zero credit. A valid probe reports status 32 at byte 16 and zero steps. These probes have their own limit of 512 and do not count as turns. Execution starts at image 1. Each attempted turn reserves the smaller of remaining credit and the per-call limit. The runner checks reported use and refunds unused credit, including on a trap. The [composition rules](../spec/composition.md) distinguish cell charges from validation, memory traffic and I/O.

The process reserves three 64 MiB data buffers, 512 private 16 KiB mailboxes, bundle storage, scratch and smaller working buffers. A window limits what an image can read per turn. The host holds the files in memory. The step budget gives no wall-clock deadline for Windows I/O.

## Publication and diagnostics

Supply trusted, stable local disk paths and directories. Relative and drive-letter paths are accepted. Explicit device paths, UNC names, DOS device aliases and alternate data streams are rejected. The caller controls directory permissions, links, drive mappings and the choice of bundle. A program can copy any input or asset bytes into the output. Validation cannot establish whether those bytes are appropriate to share.

The [file adapter](stream_io.inc) waits for a successful, nonempty result before creating a temporary sibling named `NEW_OUTPUT.<eight hex PID digits>.tmp`. Allow room for this suffix and permission to create and rename files. It uses exclusive creation, writes and flushes the result, then renames the open file without replacing an existing target. Failed writes and renames request deletion by handle. A crash or cleanup failure can leave a temporary file. A close or reporting failure after a successful rename can leave the complete output in place.

| Exit | Meaning |
|---|---|
| 0 | Successful job with a JSON record on stdout, or help text for `--help`. |
| 1 | Bundle structure, engine, turn contract or resource failure. |
| 2 | Command syntax, disk path, I/O or reporting failure. |

For a job, check exit 0 and a complete JSON record with `status` 0. `image` gives the final image number, `turns` and `steps` count execution, and `bytes` is the result length. `offset` is 4294967295 when no byte offset applies. Failure records go to stderr and add `error`. They report zero published bytes. A command syntax error prints usage, and reporting failures may leave no complete record.

Core failures preserve the engine status and image-relative byte offset. Host statuses 256–260 cover file operations, 261–265 cover bundle layout and interfaces, and 266–274 cover replies, limits and empty output. For a rejected field, the host offset identifies the offending header or staged-output byte position where applicable. No failed turn is resumable.

## Verify

After the build, run the [port tests](../tests/stream_port.py) with Python. The quick suite includes a pair of programs with identical counters. Changing one mask changes the output from binary data to all zeros, and the test compares both files byte for byte. The full suite also exercises the exact and exceeded resource limits.

```powershell
python tests\stream_port.py
python tests\stream_port.py --full
```
