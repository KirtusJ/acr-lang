# Folio 1.1 on published papers, specifications and illustrated documents

Folio 1.1 preserved all 360 bookmarks and 2,347 internal links when reversing the complete page order of eight PDFs totaling 501 pages. Extracting selected pages still broke links, even when both pages remained. One specification also had unreadable XMP after rotation or reversal. Keep originals when navigation or metadata matters.

## What changed

The two Windows x64 builds used PDFium 159.0.8149.0. These SHA-256 prefixes identify the exact executable and application catalog tested. A separate compilation may yield a different executable hash.

| Version | `folio.exe` | `app/application.json` |
|---|---|---|
| 1.0 | `824e1226499f355f` | `0eb0e9548b5ffee6` |
| 1.1 | `e427a07bd7cb6a66` | `3e809d76f64afa70` |

| Full reversal with `select N-1` | Source | Folio 1.0 | Folio 1.1 |
|---|---:|---:|---:|
| Combined bytes | 30,846,181 | 98,798,808 | 31,642,942 |
| Pages matching geometry, render and text | 501 | 501 | 501 |
| Bookmark entries | 360 | 0 | 360 |
| Named destinations | 1,627 | 0 | 1,627 |
| Internal links with the right target | 2,347 | 135 | 2,347 |
| URI links with the same address and position | 478 | 478 | 478 |
| Matching document information dictionaries | 8 | 0 | 8 |
| Original XMP packets readable and unchanged | 3 | 0 | 2 |

Folio 1.0 kept just the 135 same-page links in the long mathematical collection. It left 1,849 named links unresolved and lost 363 other direct links. In 1.1 the 115-page preprint took 2,833,090 bytes after reversal, down from 37,585,593 in 1.0. The original was 2,286,192 bytes.

## Save warnings

When the CLI rewrites a PDF, Folio 1.1 includes `xmp_metadata` and `pdf_navigation` in the JSON `warnings` array. Each warning has a `code` and a `message`. A separate receipt check confirmed both codes on all eight reversals, one partial selection and one rotation. Six PNG exports produced no such warnings.

The desktop asks for confirmation before publishing a rewritten copy or a split batch. Cancelling leaves the files unwritten. These warnings flag possible losses across documents. They do not diagnose individual files or repair damaged metadata and links.

## Sample

Fingerprints are the first 16 hexadecimal digits of each source's SHA-256. The repository contains no source PDFs or extracted content. Fonts count distinct font object numbers per file. Images count raster placements including inline images. Links show internal and URI counts separately.

| Document | Fingerprint | Pages | Fonts | Images | Bookmarks | Internal | URI | Text score |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Static response study | `721f032db070d440` | 23 | 40 | 0 | 12 | 124 | 0 | 99.77% |
| Delay discrimination study | `a9aa17d20a33c8eb` | 11 | 25 | 0 | 8 | 24 | 10 | 99.79% |
| Cosmology paper with color plots | `e0620ece5640da47` | 29 | 145 | 6 | 13 | 246 | 0 | 98.87% |
| Illustrated brand guide | `896ae680592c0b84` | 7 | 5 | 9 | 8 | 5 | 7 | 99.68% |
| Formal specification with diagrams | `bc894e40a2b60c8b` | 34 | 7 | 3 | 19 | 0 | 17 | 99.91% |
| Linked specification | `0c90332345537004` | 39 | 3 | 0 | 74 | 36 | 71 | 99.96% |
| Mathematical manuscripts and supplements | `1603a03f09939bf2` | 243 | 520 | 0 | 161 | 498 | 46 | 99.81% |
| Physics preprint with inline images | `653b134dbe2207d9` | 115 | 132 | 15 | 65 | 1,414 | 327 | 99.35% |

## Independent checks

- **Inspection and search.** `info` agreed with PyMuPDF for page count, first-page geometry in whole points, rotation, title, author, creator and producer. One case-insensitive `find` query per file returned the expected first matching page. The CLI starts on page one.
- **Full reversal and rotation.** PyMuPDF reopened each output without repair. All 501 pages matched the original media box, crop box, visible bounds, orientation, RGB render at 72 dpi and exact PyMuPDF text in each operation. For `rotate 1 90`, the test first verified the new angle and then restored it in memory to compare appearance and link rectangles. Both operations preserved bookmark hierarchy, titles, targets, destination names, link positions, destination coordinates and zoom in the revised build.
- **PNG export.** The 30 sampled pages covered all 33 raster placements on 11 pages. Each 960-pixel-wide Folio PNG had the expected proportions. For a coarse comparison the test averaged each image and the corresponding PyMuPDF render into 64 by 64 RGB cells. The largest page mean absolute channel difference was 1.026 on a 0–255 scale. Averaging can hide individual glyph errors.
- **Visual inspection.** A separate check used Poppler 26.11.0 at 550 pixels wide. Its PNGs of the originals and corresponding reversed pages were byte-identical on the static response study p. 12, cosmology p. 22, brand guide p. 4, illustrated specification p. 7, manuscript collection p. 122 and physics preprint p. 36. Comparing these pages with Folio showed the plots, diagrams, portraits and equation layouts intact. Poppler drew red link borders on the cosmology page that Folio omitted.
- **Text export.** The score compares Folio's UTF-8 `text all` output with PyMuPDF's independent extraction. Both strings undergo Unicode NFKC normalization and whitespace removal. The score is twice the multiset overlap of adjacent character pairs divided by the combined pair count. It measures local similarity. It cannot certify reading order, equation semantics, punctuation or accessibility. The lowest score was 98.87%.
- **Extraction and merge.** For each file the test selected the first and last pages plus up to three image-bearing pages, using the middle page when there were no images. The eight extracts and their combined 30-page merge preserved every checked page's geometry, pixels and text across four distinct visible page sizes.

## Remaining losses

**Partial selection.** No extract retained a bookmark, named destination or the original document information dictionary. All three XMP packets disappeared. PyMuPDF found 105 unresolved internal links in the extracts. Even among links whose source and target were both selected, 0 of 36 still worked. The losses were 3, 6, 19 and 8 in the static response, delay discrimination, cosmology and physics papers respectively. All 54 sampled URI links survived. No additional page objects outside the page tree were detected. This last check cannot establish that a file is safe for redaction.

**Compressed XMP.** In the linked specification, the saved metadata stream retained the same 419 compressed bytes but lost its `/Filter /FlateDecode` declaration. PyMuPDF's XML accessor returned 131 characters of invalid data in place of 910 characters of valid XML. This occurred after both full reversal and first-page rotation in the revised build. The document information dictionary still matched. The independent check therefore reports a failure for this file.

## Run against your own trusted PDFs

Build [Folio](../../desktop/README.md), then run [corpus.py](corpus.py) from the repository root with Python 3.11 or later, PyMuPDF and Pillow. This run used PyMuPDF 2.2, MuPDF 1.28.6 and Pillow 13.0.0. Poppler was used separately for the manual checks.

```powershell
python -B tests/desktop/corpus.py paper.pdf specification.pdf guide.pdf
```

Use `--exe` to test a different complete Folio installation and `--scratch` to choose an existing directory for temporary files. The commands operate on copies. The test checks input hashes and removes temporary files on normal exit. It emits one JSON line for the build, one per input and a merged-file check for multiple successful extracts. The sample alone cannot establish behavior for scanned text, forms, signatures, encryption, arbitrary scripts, physical printing or the desktop controls.

The process exits nonzero on a command error, invalid output, changed input, inspection or search mismatch, missing text, page differences, extra page objects, or a full-document navigation or metadata mismatch. The PNG difference, text similarity and partial-selection navigation and metadata counts are diagnostics.

**Folio 1.1 result.** Seven files passed and one failed the compressed XMP check, so the command exited with code 1. All eight source hashes were unchanged.
