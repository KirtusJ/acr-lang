# Folio Press

Create a typeset PDF, extract its text or make an offline browser proof on Windows x64. Press handles short papers, specifications and illustrated notes written in printable ASCII. Its reader accepts a restricted PDF 1.4 grammar. Use [Folio](https://github.com/KirtusJ/emperor-lang/tree/main/apps/folio) for existing PDFs from other applications.

## Use the panel

Extract the entire package into a trusted local folder and open **Folio-Press.exe**. Choose a task, select the files in order and give the result a new name. The panel closes when the task finishes. Open a saved HTML proof in your browser. The proof uses local fonts and has no remote assets or scripts.

To make the illustrated example, choose **Create with figure** and select `example.txt` followed by `field.ppm`. The portable package includes this raster. The commands below recreate it from the digit in `field.txt`.

## Run the numerical example

Run these commands in PowerShell from the extracted folder. Use fresh output names. On a source checkout, first run `./desktop/press.ps1 -Archive out/Press.zip` from the repository root with Clang and LLD on PATH, then extract the ZIP.

```powershell
./empstream.exe field.emps field.txt - calculation.ppm
./empstream.exe press.emps example.txt calculation.ppm note.pdf
./empstream.exe extract.emps note.pdf - transcript.txt
./empstream.exe proof.emps note.pdf - proof.html
```

The first program evaluates two integer profiles on a 1,080 by 464 grid, adds a 40-row color scale and writes the RGB samples. The default input is the single digit 2. Digits 0 through 9 change the amplitude of the second profile. The example text and tables describe the default setting. Edit them if you change the parameter. Each command should exit with code 0 and a JSON receipt with status 0.

For a plain document use `./empstream.exe press.emps notes.txt - notes.pdf`. A dash means there is no asset. Each job starts a new process. The original text and raster are unnecessary for extraction or preview.

## Input

Use printable ASCII, with LF or CRLF line endings. Blank lines add space. Ordinary lines are paragraphs. A marker must start in the first column. The first five prefixes below include a space after the symbol.

| Line | Result |
|---|---|
| `# Title` | Large heading |
| `## Section` | Section heading |
| `> a = b + c` | Indented monospaced equation |
| `\| 1     2` | Monospaced table row |
| `: Figure 1.` | Caption |
| `!` | Place the same supplied raster here |
| `~` | Start the next page |

Text wraps at spaces using the selected font's advances. Formula and table rows must fit on one line. Shorten an unbreakable word or wide row if the job fails. The paper is US Letter. The body uses Times-Roman, labels use Helvetica and the monospaced face is Courier. The PDF uses standard fonts without embedding. Local substitutes can differ. Formula input is literal text. There is no mathematical markup, Unicode shaping, automatic table layout or citation engine.

A figure must be a single [binary PPM](https://netpbm.sourceforge.net/doc/ppm.html) using exactly `P6\nWIDTH HEIGHT\n255\n` followed by three bytes per pixel in red, green, blue order from the top left. Here `\n` means one LF byte. No comments or trailing data are supported. The full raster file must fit in 32 MiB. Each dimension is 1 through 10,000. The writer fits an integer box within 496 by 255 points and rejects a dimension that would round to zero. Use at least one placement when supplying an asset.

## Limits and interpretation

Source text can occupy up to 1 MiB. The writer limits output to 1,024 pages. Execution, turn and byte limits also apply. A large proof can exhaust its budget even when the PDF was successfully created. The reader checks the expected cross-reference table, objects, resources, stream lengths, page list and drawing instructions. Unsupported files fail with a nonzero exit. The reader does not authenticate authorship or guarantee the absence of clipping or overlap in modified input.

Extraction returns displayed lines, a figure marker per placement and a blank line per page. Source markers, running furniture and original wrapping are omitted. The proof represents PDF coordinates and colors in SVG with a shared embedded bitmap. A browser paints the result. Use an independent PDF viewer when checking final typography.

## Implementation

The four `.emps` files contain consecutive Emperor profile 1 images. The programs compute the field, measure text, decide page breaks, write the PDF, parse its saved bytes and produce the two exports. The [assembly runner](https://github.com/KirtusJ/emperor-lang/blob/main/cmd/empstream.md) embeds Emperor Core, moves file windows, records offsets and enforces job limits. The [Windows panel](https://github.com/KirtusJ/emperor-lang/blob/main/cmd/press-panel.md) chooses files and launches the same runner. Both use operating system services. Neither requires C#, .NET, PDFium, Python or Node at runtime.

The [authoring recipe](https://github.com/KirtusJ/emperor-lang/blob/main/tools/press.mjs) and independent [verification programs](https://github.com/KirtusJ/emperor-lang/tree/main/tests/desktop) are development tools. The document structure follows a small subset of [ISO 32000-1](https://pdfa.org/resource/iso-32000-1/), especially sections 7.3, 7.5, 7.7, 8.9 and 9.
