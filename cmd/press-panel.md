# Folio Press for Windows x64

Open `Folio-Press.exe` and choose one operation. Select the source, a figure if requested, and a new output name. The panel reports the saved path and exits. It leaves the document closed. Cancel any picker to quit before execution.

| Command | Choose | Save | Bundle |
|---|---|---|---|
| Create PDF | A Press text document (`.txt`) | New `.pdf` | [press.emps](../apps/folio/press/press.emps) |
| Create with figure | A `.txt` with a line containing only `!`, then a P6 `.ppm` | New `.pdf` | [press.emps](../apps/folio/press/press.emps) |
| Preview as HTML | A PDF produced by Press | New `.html` | [proof.emps](../apps/folio/press/proof.emps) |
| Extract text | A PDF produced by Press | New `.txt` | [extract.emps](../apps/folio/press/extract.emps) |

Try the [sample text](empstream.md#build-and-run) for the first operation. Preview and extraction expect the Press document format. Other PDFs can fail. The Emperor images implement all document processing. The [panel](press-panel.s) presents native Windows command links and file pickers. Its [launch code](press-panel-run.s) runs one copy of [empstream.exe](empstream.md), waits for it and reports the outcome.

## Build a local copy

Use Windows 10 version 1703 or later on x64, with LLVM on PATH or `CLANG` and `LLD` set to the full executable paths. From the repository root, run the following in PowerShell. Each build command produces its own executable under `out`. A new folder keeps the five runtime files together.

```powershell
.\cmd\stream.cmd
if ($LASTEXITCODE) { throw "Runner build failed" }
.\cmd\press-panel.cmd
if ($LASTEXITCODE) { throw "Panel build failed" }
$app = New-Item -ItemType Directory -Path (Join-Path .\out ([guid]::NewGuid().ToString('N')))
Copy-Item -LiteralPath .\out\Folio-Press.exe, .\out\empstream.exe -Destination $app
Copy-Item -LiteralPath .\apps\folio\press\press.emps, .\apps\folio\press\proof.emps, .\apps\folio\press\extract.emps -Destination $app
& "$app\Folio-Press.exe"
```

Keep the folder and its parent directories under trusted control. The panel resolves the runner and the selected bundle beside its own module. It passes the absolute executable path directly to Windows and supplies the file arguments as quoted UTF-16 strings. It neither invokes a command shell nor searches PATH for the runner. The application folder and the files inside it must remain stable through completion.

Choose ordinary files on a local fixed drive. The panel accepts absolute paths with backslashes up to 240 UTF-16 code units each. It rejects embedded quotes, alternate streams, reparse points, path normalization changes and mismatched extensions. The native **Save** picker requests a fresh destination. The runner enforces no replacement at publication. Its [limits and failure rules](empstream.md#publication-and-diagnostics) apply, including the need for a writable directory and room for a temporary sibling. If reporting fails after the final rename, check the destination before retrying.

## Run without windows

The following forms use the same file checks, bundle selection and child process as the interactive panel. Supply fully qualified paths for every input and output. A completed child process normally passes its JSON receipt through to captured stdout or stderr. A refusal before dispatch returns only an exit code. Use a caller that waits for GUI executables.

```text
Folio-Press.exe --run create INPUT.txt NEW.pdf
Folio-Press.exe --run figure INPUT.txt IMAGE.ppm NEW.pdf
Folio-Press.exe --run preview INPUT.pdf NEW.html
Folio-Press.exe --run extract INPUT.pdf NEW.txt
Folio-Press.exe --check
```

| Exit | Meaning |
|---|---|
| 0 | Job completed, or dialog configuration passed for `--check` |
| 1 | The runner rejected the program, input or resource request |
| 2 | Invalid arguments, file selection, existing output or I/O error |
| 3 | A required component or Windows dialog was unavailable |
| 4 | The user cancelled |

`--check` configures the actual Windows open and save dialogs for all four bindings. It skips showing the dialogs and dispatching the runner. After building both executables, run `python tests\press_panel.py -v`. The [isolated tests](../tests/press_panel.py) compare each output and execution receipt with a direct invocation, exercise refusal paths and check that a different working directory cannot substitute missing components. These checks do not inspect the visible layout or exercise mouse and keyboard interaction.
