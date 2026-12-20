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
