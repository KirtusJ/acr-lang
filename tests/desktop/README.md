# Desktop verification

Build from the root using the [pinned Windows dependency](../../desktop/README.md) and the test switch. Use a fresh subdirectory name for each graphical run. The independent end-to-end file checks require PyMuPDF. Python 3.11 or later is recommended.

```powershell
./desktop/build.ps1 -PdfiumDirectory out/vendor/pypdfium2_raw -Tests
node tools/folio-images.mjs --check
python -B -O tools/desktop_audit.py --check tests/desktop/flow.json
python -B -O tests/desktop/audit.py
python -B -O tests/desktop/contract.py
python -B -O tests/desktop/folio.py
./out/Folio/Provider.exe
./out/Folio/Interaction.exe out/ui-check-1
./out/Folio/DisplayTests.exe
./out/Folio/NavigationTests.exe
python -B -O tests/desktop/navigation.py
python -B -O tests/desktop/compare.py
./out/Folio/Timing.exe
```

The optional command `./out/Folio/Provider.exe --virtual` sends an additional job to **Microsoft Print to PDF** and checks the file produced. It requires a local Windows print service and the standard driver and file port. Physical printing needs a separate manual check.

## Claims and attempts to refute them

| Question | Check | Remaining uncertainty |
|---|---|---|
| Is the binary bundle the program? | [Contract substitution](contract.py) runs a two-image arithmetic tool on the identical host, changes its multiplier, then removes or damages code and tests refusal. It checks old-state reads, double destinations, a bad continuation, invalid handle and an unbounded cycle. | It exercises the CLI. The window assumes the document presentation bindings. |
| Can a valid image compute the wrong result? | [Independent decoding](audit.py) detects changed frame offsets, stale reads and wrong targets in valid repinned images. Compare the [listing](../../scripting/audit.md) to a separately reviewed reference. | A reference can itself be wrong. Static inspection cannot verify native objects. |
| Are pages usable outside the application? | [Black-box tests](folio.py) independently create and reopen PDFs, check ordered text, rotations, cropped coordinates, color samples, protected-file refusal, folder enumeration and rollback with PyMuPDF. | A finite selection of fonts, PDF features and page transforms. |
| Does editing survive repeated use? | [Interaction](Interaction.cs) runs an off-screen Windows form, drives pointer handlers, invokes the same action path as forms and checks undo, redo, branching, failure, save and reopen. The PNGs capture the actual paint routine. | Automated checks bypass some interactive dialogs and cannot establish accessibility or manual usability. |
| Is the provider correct? | [Provider](Provider.cs) checks storage lifetime, mixed orientation, embedding, import, page contents, bad inputs and optional virtual printing. | No guarantee for every PDF, device or graphics driver. |

## Display concurrency

[NavigationTests](NavigationTests.cs) compares native navigation with the stock Core jobs in 1,454 cases. It checks the result, notice, state, history and view, including off-grid zoom errors, out-of-range destinations, single-page documents and a redo branch. It also challenges cache arithmetic and use of a private output slot on the wrong thread. [Library admission](navigation.py) rebuilds each binary from its text spelling and reproduces the DLL. It tries a missing DLL, three modified files and a different catalog with the same action names.

[DisplayTests](DisplayTests.cs) stalls a worker during sixty UI messages, switches views, changes dimensions, simulates four scale factors and closes during pending work. A separate schedule lets the worker finish before changing the request, then pumps the delayed UI completion. It injects a renderer error, checks recovery and exercises byte eviction with larger zooms. The cache cap excludes the live working bitmap and parser. A finite set of schedules cannot prove freedom from races or guarantee a close deadline.

## Desktop performance

See the [timing definitions and data](../../bench/x64/folio/README.md). Build this checkout with `-Tests` and the [original tree](https://github.com/KirtusJ/emperor-lang/tree/210d10f55ad7ca27a73e122a9e5afdd428ed29c1) separately with the same PDFium. Keep the old folder dedicated to this test. From the current checkout run the commands below, substituting paths to the original tree and two trusted, distinct local PDFs of at least six pages each. Use a new directory for the output.

```powershell
./tests/desktop/legacy.ps1 -Root ../legacy
python -B -O tests/desktop/compare.py --directory out/trial --run ../legacy/out/Folio/WindowReplay.exe out/Folio/WindowReplay.exe paper.pdf guide.pdf
```

[The comparison](compare.py) uses [Frames](Frames.cs) to drive the off-screen paint routine, exercise both current paths and check the full matrix. [Legacy compilation](legacy.ps1) changes only the test driver in the separate output directory. Keep display settings fixed through all three rounds. The clock includes message pumping and waiting for outstanding previews. A first paint can precede the requested page.

## Folio Press

The [native package](../../apps/folio/press/README.md) is independent of the Windows PDF provider. Run from the repository root on Windows x64 with Clang and LLD. Use Python with PyMuPDF and Pillow for the independent checks. Node checks the optional authoring recipe against the committed program bytes.

```powershell
./cmd/stream.cmd
./cmd/press-panel.cmd
node tools/press.mjs --check
python -B -O tests/stream_port.py --full
python -B -O tests/press_panel.py
python -B -O tests/desktop/press.py
python -B -O tests/desktop/reader.py
python -B -O tests/desktop/field.py
./desktop/press.ps1 -Archive out/Press.zip
```

[Writer tests](press.py) check layout, boundary cases and exact samples. The [structure checker](pdf_structure.py) independently reads objects and offsets without PDF repair. The [reader tests](reader.py) distinguish text extraction from positional fidelity and compare the recovered bitmaps. The [numerical check](field.py) recalculates every pixel for three parameter values. The [panel tests](../press_panel.py) exercise command dispatch and dialog configuration without clicking on visible controls.

## General document editing

The [eight-document comparison](corpus.md) covers full reversal, rotation, extraction and assembly in the general editor. It records failures in metadata and internal navigation. The following timing figures refer to the original 234-image catalog. Folio 1.1 ships 242 images.

## Call cost

[Timing.cs](Timing.cs) measures one invocation of the installed zoom-in image with zoom 100 and a verified result of 125. It alternates six orders over 24 rounds of 16,384 calls per path after warm-up. It reports raw timer ticks and inclusive quartiles. The scripted path reuses a job. No GUI drawing, PDF operations, file publication or session commit occurs in a timed call. The constructor test separately includes loading and checking the 234-image catalog from warm storage.

For the first measured run on an Intel Family 6 Model 142 CPU, CLR 4.0.30319.42000, 10 MHz timer, application catalog `0eb0e9548b5ffee6b5f4d4a61b4d80911785563f3f7cce3f51681911978d85e6`, the medians were as follows.

| Path | Median | Middle 50% |
|---|---:|---:|
| Preloaded native invocation through P/Invoke | 334.8 ns | 334.1–338.2 ns |
| Input copy and direct invocation | 376.9 ns | 375.1–378.4 ns |
| Complete single-turn dispatch | 437.8 ns | 433.8–446.2 ns |
| Warm catalog construction | 28.45 ms | 28.13–29.26 ms |

These measurements illustrate the cost of the binding on one machine. They do not measure complete application latency or provide a cross-machine performance promise.

For a clean portable package, use a new output path.

```powershell
./desktop/package.ps1 -PdfiumDirectory out/vendor/pypdfium2_raw -Archive out/Folio.zip
```
