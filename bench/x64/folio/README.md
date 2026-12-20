# Folio desktop performance

The principal speedup in this measurement came from changes in page rendering and reuse. Native x86-64 reduced the time spent changing session state, a much smaller part of the cost of showing a page.

## Completed frames

Median elapsed milliseconds to a settled frame, including visible thumbnails. Lower is faster. This is an off-screen Windows test on one Intel Core i5-10210U at 150% display scaling, with a 1,080 × 740 client area. The scripts use the same pinned PDFium and application catalog for every path.

| Input and action | Original synchronous Core | Queued Core | Queued native |
|---|---:|---:|---:|
| Paper, traversal | 41.138 | 38.663 | 39.141 |
| Paper, repeated turns | 31.627 | 11.699 | 11.703 |
| Paper, command burst | 31.459 | 11.874 | 11.940 |
| Illustrated guide, traversal | 72.786 | 37.264 | 32.872 |
| Illustrated guide, repeated turns | 109.984 | 10.096 | 9.905 |
| Illustrated guide, command burst | 99.604 | 10.218 | 10.175 |

The [source fingerprints](../../../tests/desktop/corpus.md#sample) are `721f032db070d440` and `896ae680592c0b84`. The original executable's source is [210d10f](https://github.com/KirtusJ/emperor-lang/tree/210d10f55ad7ca27a73e122a9e5afdd428ed29c1). All three modes run the same [driver](../../../tests/desktop/WindowReplay.cs). The Core control keeps the new background rendering, cache and device-pixel drawing. It disables native session transitions and uses managed cache accounting. The control still loads the library before timing.

The driver opens a fresh process, loads the document and settles on page one before timing. Each process visits 2, 3, 4, 5, 6, 1, then alternates pages 2 and 1 twelve times. The burst trace repeats that alternation with ten intervening requests for pages 3–6 before each paint. These requests test coalescing before paint. They are not ten completed displays. Each mode runs three times in rotated order per document, giving 18 traversal frames and 36 frames in each other row per mode.

The first paint on traversal took 5.623 ms on the paper and 5.641 ms on the illustrated guide with the native path. It can show a loading message. The settled measurement additionally pumps window events until there is no outstanding display work and captures the completed frame. Both include the foreground action and drawing into a bitmap. Timing excludes reading the original file, hashing pixels and physical display scanout. Traversal includes cached returns and warm file data. It is not a cold-start measurement.

## Pixel and session checks

All 540 rows matched on source raster, placement and surrounding interface across the three modes. The exterior comparison masks the page and a two-pixel fringe. Both queued modes also matched each other on the full client bitmap. Their page crops matched the PDFium raster byte for byte. The original program could resample the raster at fractional scaling, so a whole-window match against the original is not required. Thumbnails use the previous layout.

The [action measurement](../../../tests/desktop/NavigationTests.cs) alternates 12 pairs of 20,000 next/previous calls after warm-up. Median time per action was 1,841.11 ns through Core and 311.77 ns through native navigation. It includes session bookkeeping and excludes painting. A typed shortcut bypasses the entire general event transaction for these operations. The difference does not isolate instruction speed.

The rendering changes are bundled here. This experiment cannot partition their effect between scheduling, caching and device-pixel drawing. Individual traversal results varied. An earlier queued version that retained logical-coordinate drawing took 43.28 ms on the paper against 41.72 ms synchronously. A traversal speedup on other documents or hardware is uncertain. These results do not predict editing, searching, printing or file throughput.

## Reproduce

Check the [window rows](windows.csv) and [action batches](actions.csv) with `python -B -O tests/desktop/compare.py`. The [test guide](../../../tests/desktop/README.md#desktop-performance) describes fresh trials. The CSV files contain only timings, dimensions, test identifiers and digests.
