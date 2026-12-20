# Emperor Desktop for Windows x64

Desktop ABI 1 binds [Emperor profile 1](../spec/1.md) programs to interactive events and host services. [Folio](../apps/folio/README.md) is a working document editor. The [scripting guide](../scripting/README.md) distinguishes program bytes, execution contracts and external automation.

For a smaller Windows stack, [Folio Press](../apps/folio/press/README.md) runs its own PDF writer and restricted reader on the [streaming runner](../cmd/empstream.md). The assembly panel uses native Windows dialogs. The following build is for the general editor.

## Build

Use Windows x64 with .NET Framework 4.8, the Framework64 C# compiler, Windows Forms, WPF font services, Clang and LLD. The PDF library is PDFium 159.0.8149.0 from the [pypdfium2 5.15.2](https://pypi.org/project/pypdfium2/5.15.2/) Windows x64 wheel. Use an extracted wheel or obtain it in a fresh folder using these commands from the repository root.

```powershell
python -m pip install --no-deps --only-binary=:all: --target out/vendor pypdfium2==5.15.2
if ($LASTEXITCODE) { throw "Dependency setup failed" }
./desktop/build.ps1 -PdfiumDirectory out/vendor/pypdfium2_raw
./out/Folio/folio.exe --help
./out/Folio/Folio-Desktop.exe
```

[build.ps1](build.ps1) checks the PDFium DLL digest, builds Core and verifies the [navigation library](../apps/folio/native/README.md), compiles the Windows provider, copies the binary programs, includes license notices and validates the catalog. The runtime has no Python, JavaScript, Rust, model, account or network dependency. Keep both executables, all three DLLs, the application directory and licenses together. The normal build uses the checked-in [images](../apps/folio/images/). Node.js is optional for auditing the [offline recipe](../tools/folio-images.mjs).

## Execution contract

1. Admit a trusted local bundle. Check the complete catalog digest, ABI number, action names, entry numbers, field destinations, image names, sizes, digests and 256-byte interfaces. The one-based slot order is part of the catalog. Co-located digests detect changes relative to those digests. Authenticating a distribution requires an independently trusted reference.
2. Resolve an event to an entry number. Bind typed inputs to a 32-word frame. The [CLI](windows/Program.cs) and [window](windows/Workspace.cs) share the catalog. Only the exact stock Folio GUI may dispatch six presentation actions to native functions and return immediately. All Core entries follow steps 3–5. Input collection, layout, selection, confirmation and presentation belong to the host.
3. Copy the snapshot into the [native mailbox](../spec/abi.md) and pass the original bytes to Core. Every call runs Core validation. On success the scalar selects the next slot or zero to finish after this turn. The host checks the slot, status, output length, cost and distinct nonzero destinations. It never compiles or evaluates a script string.
4. Decode four fixed 64-byte records in order. Each contains a little-endian u64 tag and seven u64 arguments. Zero tag skips the record. The low byte selects a [service](services.md). The upper bits specify destination 0–31. Zero discards the reply. Arguments and continuation come from the **old** input frame. The next invocation sees the updated frame. Effects on a document occur in record order. A record cannot reference another record's reply.
5. Abort on a trap, failed service, invalid continuation or exhausted budget. Work on private PDF copies. At a successful terminal event, validate the new presentation and publish pending writes or print requests before changing the session. Each output uses same-directory staging and a non-replacing rename. A multi-file batch can be partially published if storage fails or another writer wins a race during publication. A submitted print job cannot be rolled back.

## Frame and handles

| Words | Role in the document presentation profile |
|---|---|
| 0 | CLI 0, graphical session 1 |
| 1–4 | Document byte handle, page count, zero-based current page and zoom percent (zero fits the page) |
| 5–8 | Available undo and redo counts, dirty flag and title handle |
| 9–15 | Arguments by field index. CLI source and destination typically occupy 9 and 10 |
| 16–31 | Transient working words, cleared at the start of each event |

The session has 64 additional persistent slots. Folio uses slots 0–3 for undo and 4–7 for redo. Only immutable snapshot bytes and title text survive as referenced objects. Temporary job objects expire after the event. The window retains a separate PDF view and display cache until replacement or disposal. A typed handle indexes a process-local table. It does not isolate mutually hostile scripts. Only run trusted bundles with authorized paths.

| Limit | Value |
|---|---:|
| Catalog images | 2,048 |
| Fetched cells per call / event | 1,048,576 / 16,000,000 |
| Calls per event | 200,000 |
| Input PDF / aggregate file reads | 96 / 384 MiB |
| Retained session snapshots / queued output | 384 / 256 MiB |
| Pages per document / output files per batch / queued print pages | 10,000 / 512 / 512 |
| Completed display cache | 96 MiB of pixel data, 32 entries |
| In-flight display work | One page or thumbnail per window |

These limits do not bound native parsing time, memory expansion, drawing time, driver delays or overall process resources. The host runs PDFium in process. Page and thumbnail rendering run on a worker. Opening, editing, saving and printing can still make the window wait. Use trusted files. Isolate files of unknown provenance.

## Inspection and reproduction

[Inspect the images](../scripting/audit.md) without the recipe. The [desktop checks](../tests/desktop/README.md) cover independent PDF reading, application replacement and timing. A separate two-image arithmetic program runs through the same executable. The runtime still implements substantial file, graphics and PDF functionality.

The provider calls PDFium's [page import](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/public/fpdf_ppo.h), [page editing](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/public/fpdf_edit.h) and [rendering](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/public/fpdfview.h) interfaces. It serializes native access, checks font embedding rights and uses the Windows [PrintPage event](https://learn.microsoft.com/en-us/dotnet/api/system.drawing.printing.printdocument.printpage?view=netframework-4.8.1). Keep the [upstream notices](https://github.com/pypdfium2-team/pypdfium2#licensing) with the exact redistributed DLL.
