# Folio

A local PDF editor for Windows x64 with a command line and a graphical workspace. Open a file, change the order of its pages, add text or an image and save a new copy. Folio leaves the source file in place. You can also create a document from scratch, inspect a folder, export a page, extract embedded text or print selected pages.

For an illustrated note that you can compose, extract and preview without .NET or PDFium, use [Folio Press](press/README.md). It accepts a small PDF subset. This page covers the general editor.

![Folio showing a three-page document, page thumbnails and editing controls](workspace.png)

## Open the workspace

From a distributed copy, extract the complete folder, then open **Folio-Desktop.exe**. From source, follow the [Windows build guide](../../desktop/README.md) and open `out/Folio/Folio-Desktop.exe`. The programs run locally without a network connection or model.

- The first launch shows **Coastal Atlas**, an editable sample generated in memory. Try rotating page two, undoing the change and saving a copy.
- Use **Open**, drop one PDF onto the window or press **Ctrl+O**. Press **Ctrl+B** to browse a folder. Filter the list, open one file or select several to merge in list order. This list checks names and file attributes only.
- **Ctrl+N** opens the text editor. Enter paragraphs and a title. Folio wraps text onto letter pages. Choose **Blank document** in the menu for a different page size.
- Click thumbnails, press the arrow keys, or use **Ctrl+G**. Scroll over the page strip or tool pane to reach more items. **Ctrl+F** searches embedded text starting after the current page and wraps once.
- Use **Ctrl** and the mouse wheel for zoom, drag a magnified page to pan and press **Ctrl+0** to fit. **F10** lists the commands, including those hidden on narrower displays.
- **Ctrl+Z** and **Ctrl+Y** restore up to four document snapshots in each direction. Restoring a snapshot marks it unsaved. A new edit clears redo. A new document clears the history. **Ctrl+Shift+S** saves a copy under a new name.
- **Ctrl+P** opens the print settings and then the Windows print dialog. **Print to PDF** uses the local Microsoft virtual printer and creates raster pages. To retain searchable text when possible use **Save a copy**.

The selected page number can change before the document appears. While **Rendering page** is visible, you can keep navigating. The workspace renders the current page first, then visible thumbnails. It reuses recent pages at the same zoom and window size. Changing documents or restoring an earlier version clears the display cache. The cache is separate from undo history and does not save your work.

## Command line

Run PowerShell in the folder containing `folio.exe`. Use new output names, including when repeating an example. Run `./folio.exe --help` for all positional arguments. Commands return a JSON receipt on standard output. A rejected job exits with code 1 and emits a JSON error on standard error.

```powershell
./folio.exe demo atlas.pdf
./folio.exe info atlas.pdf
./folio.exe find atlas.pdf "Harbor"
./folio.exe select atlas.pdf "3,1,2,2" sequence.pdf
./folio.exe rotate sequence.pdf "2-3" 90 turned.pdf
./folio.exe number turned.pdf all 1 numbered.pdf
./folio.exe png numbered.pdf 2 1600 preview.png
./folio.exe text numbered.pdf all extracted.txt
./folio.exe catalog .
./folio.exe view numbered.pdf
```

The selection creates four pages. Pages 3 and 4 both come from the second page of the sample. Page numbers start at 1. `current` means page 1 in a new CLI session. Ranges can run backwards. PNG export additionally accepts page 0 to mean the current page.

### Creation and editing

```powershell
"Notes from the south coast." | Set-Content -Encoding utf8 field.txt
./folio.exe create field.txt "Notes" notes.pdf
./folio.exe blank 2 612 792 sheets.pdf
./folio.exe merge combined.pdf notes.pdf sheets.pdf
./folio.exe insert combined.pdf 2 612 792 inserted.pdf
./folio.exe move inserted.pdf 1 3 moved.pdf
./folio.exe delete moved.pdf "1,4" short.pdf
./folio.exe stamp short.pdf 1 "Reviewed" 54 64 16 marked.pdf
./folio.exe append marked.pdf notes.pdf extended.pdf
New-Item -ItemType Directory pages
./folio.exe split extended.pdf pages
```

`merge` takes the destination first. `append` takes the base file first and destination last. The `image` command takes source, pages, PNG or JPEG path, x, y, width and destination. It preserves the image's aspect ratio. Text and image coordinates use points from the visible lower left after page rotation. One inch is 72 points for ordinary PDFs. `stamp` adds a line over the page. It cannot redact material underneath or replace existing text.

### Printing

```powershell
./folio.exe print-file atlas.pdf "3,1,3" printed.pdf
```

The destination must be new. This path requires the local Microsoft Print to PDF queue, matching driver and file prompt port. Use `./folio.exe print atlas.pdf all` for an interactive printer choice. Output is fitted to each sheet and rasterized at up to 300 dpi. For a normal PDF copy, avoid the print pipeline.

## Application and platform

Keep `folio-nav.dll` with the other application files. The stock Windows x64 workspace uses [seven native functions](../../apps/folio/native/README.md) for page selection, zoom and cache accounting. It checks this library on startup. Restore the complete folder if that check fails. CLI document commands use Core.

The portable bundle consists of [binary Emperor programs](images/), a [binding and resource catalog](application.json) and its digest. Emperor chooses continuations, page operations, ranges of work, text placement, history slots and file or print requests. For example, [undo.emp](images/undo.emp) checks history before the program shifts and restores document handles. The [desktop host](../../desktop/README.md) implements the service contract. C# provides CLI and window controls, validation, text measurement, wrapping, file access and printing. PDFium parses, edits, serializes and rasterizes documents. The complete executable stack therefore has native and .NET dependencies. The [construction recipe](../../tools/folio-images.mjs) is optional at development time.

## Navigation and metadata

For a complete reorder, include every page exactly once. Emperor checks the selection and requests a move within a working copy. Choosing a subset or repeating a page builds a new document by importing pages. The CLI reports `permutation` as 1 or 0 respectively for `select`.

Keep the original. Inspect the new copy before distributing it. The desktop asks for confirmation before saving a rewrite. CLI clients should inspect the receipt's `warnings` array for `xmp_metadata` and `pdf_navigation`. These warnings identify risks for the operation. They do not diagnose an individual file.

On [eight test documents](../../tests/desktop/corpus.md), complete reversal retained the tested bookmarks and internal links. One document lost readable XMP metadata. In partial extracts, all 36 links between selected pages stopped working.

## Known limits

- Use trusted documents. This build has no parser sandbox or recovery service. Large files can block the window. See [resource limits](../../desktop/README.md).
- Encrypted PDFs are refused. There is no OCR, form editor, signature preservation, redaction, in-place paragraph rewriting or guarantee that outlines, links, forms, attachments, layers and accessibility information survive page assembly. Keep originals and check important outputs.
- Creation uses UTF-8 text up to 1 MiB and 200,000 characters, with 12,000 wrapped lines at most. It collapses runs of spaces and uses installed fonts with suitable embedding rights. Unsupported characters and supplementary Unicode are refused. Complex-script shaping is outside the tested scope.
- A split checks names before publication. Each file is published separately. If the disk fills or another process creates a destination while publishing, some pages may have been saved.
- The [test guide](../../tests/desktop/README.md) separates file, interface, display and printing checks. Virtual printing cannot establish physical output quality.
