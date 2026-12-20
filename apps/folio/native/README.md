# Folio native navigation

The Windows x64 GUI calls seven checked Emperor functions from a 2,048-byte library. They operate on integers. No function receives a PDF pointer, a window handle, a file path or another thread's output slot. The [desktop host](../../../desktop/README.md) owns the document, user interface and worker lifetime.

## Admission

[The build](../../../desktop/build.ps1) packs the seven binary files in name order, runs the [native checker](../../../native/x64/contract.md) and verifies the expected library digest. [The loader](../../../desktop/windows/Navigation.cs) reads and hashes the exact DLL under a file lock, resolves its exports and compares the mapped function bytes with those on disk. A missing or changed DLL prevents a stock GUI session starting. Keep the full distribution together.

Only the [catalog](../application.json) whose hash is compiled into the host can select native navigation. [Machine](../../../desktop/windows/Machine.cs) checks the catalog and each image before [Session](../../../desktop/windows/Platform.cs) selects a path. CLI document commands, other catalogs, operations outside the input contract and document edits retain Core execution. These checks presume trusted executables and an intact installation.

## Function contracts

The binary stream is the program. A text spelling is provided for inspection. RCX, RDX and R8 carry unsigned values. R9 points to the session's private result word. Only a successful call can publish a value. A call on the wrong thread fails before entry.

| Function | Inputs | Successful output |
|---|---|---|
| [admit](admit.emx) | Cached bytes, new bytes, ceiling | Sum within the ceiling |
| [fit](fit.emx) | Zoom | 0 |
| [next](next.emx) | Index, page count | Next index, clamped at the end |
| [page](page.emx) | Index, page count, one-based destination | Requested index within the document |
| [prev](prev.emx) | Index | Previous index, clamped at zero |
| [zoomin](zoomin.emx) | Zoom | 100 from fit, otherwise add 25 or hold at 500 |
| [zoomout](zoomout.emx) | Zoom | 50 from fit, otherwise subtract 25 or hold at 25 |

Valid indices start at zero. Counts range from 1 through 10,000. Zoom is 0 for fit or an integer from 25 through 500. An off-grid value can take a step outside that range. The host rejects the result before updating the session, just as Core would. Try zooming out from 26 or in from 499. Rejection leaves state and history intact.

## Render ownership

[Workspace](../../../desktop/windows/Workspace.cs) reports the current viewport to [DisplayQueue](../../../desktop/windows/DisplayQueue.cs) on each paint. Visible demand consists of one full page and up to twelve thumbnails. The cache key includes the PDF view object, page index, dimensions, zoom, scale and thumbnail flag. The queue owns at most one running raster task per window. Requests arriving while it runs replace the visible set. The next missing full page takes priority over previews.

The worker sizes and rasterizes the selected page. The [PDF provider](../../../desktop/windows/Pdf.cs) serializes native access and document disposal under one process-wide lock, as required by [PDFium](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/public/fpdfview.h). A [progressive render callback](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/public/fpdf_progressive.h) checks cancellation and elapsed time. The callback frequency depends on PDFium. A long native operation can delay other PDF requests or shutdown.

The worker cannot publish a bitmap into the cache. [Control.BeginInvoke](https://learn.microsoft.com/en-us/dotnet/api/system.windows.forms.control.begininvoke?view=netframework-4.8.1) posts completion to the owning window. Repaint can also harvest a finished task. Only the current task can transfer its result, once. A cancelled or displaced result is disposed even if its pixels were already computed. Closing the window cancels outstanding work and joins the raster task without waiting on a UI continuation. The session releases its PDF view before the process shuts down PDFium.

Admission checks the sum of retained pixel bytes. Eviction removes the least recently used entry outside the current viewport. Completed tiles have a joint cap of 96 MiB and 32 entries. A page has a ceiling of 18 million pixels and a thumbnail 512,000 pixels. One temporary raster, PDFium allocations, Windows buffers, undo data and other process memory are additional.

At fractional DPI the main page is already rasterized at device resolution. The window uses [explicit pixel dimensions](https://learn.microsoft.com/en-us/dotnet/desktop/winforms/advanced/how-to-improve-performance-by-avoiding-automatic-scaling) and rounds its origin to the nearest device pixel. Thumbnail layout retains logical coordinates.

## Evidence

See the [replay instructions](../../../tests/desktop/README.md) and [measurements](../../../bench/x64/folio/README.md) for equivalence, failure cases, timing controls and limitations.
