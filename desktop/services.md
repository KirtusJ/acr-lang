# Desktop ABI 1 service table

[Dispatch and frame](README.md) · [Implementation](windows/Platform.cs) · [Independent reader](../tools/desktop_audit.py)

Each row describes a fixed request. Arguments follow the tag in the order shown. Omitted words are zero. All indices start at zero, except the textual page selector and output file number. Literal IDs address the catalog's strings. A handle refers to a typed object in this event. Coordinates are integer PDF points in the visible, rotated page, relative to its lower left. Color is `0xRRGGBB`. Services without a result return zero. Tags 53, 54 and 56 are unassigned.

| ID | Arguments | Effect or result |
|---:|---|---|
|1|word|Copy that word to the destination|
|2|slot|Persistent slot value|
|3|slot, word|Set a persistent slot in the working copy|
|4|literal|Abort with message|
|5|condition, literal|Abort if zero|
|6|literal|String handle|
|7|sequence|Length of an array, word list or UTF-16 string|
|8|sequence, index|Word, UTF-16 unit or item handle|
|9|PDF input|Read bytes|
|10|output, bytes|Queue fresh output|
|11|bytes|Decode strict UTF-8|
|12|path|File name only|
|13|left, right|Concatenate strings|
|14|word|Format as invariant signed 64-bit decimal|
|15| |New word list|
|16|list, word|Append a word|
|17|literal, value, type|Add named report field. Type 0 is a signed integer, other values reference text|
|18|text input|Read a UTF-8 file or reuse text from a form|
|19|text, width, size|Wrap words to a measured width and return lines|
|20| |Create an empty PDF|
|21|bytes|Open a working PDF copy|
|22|document|Serialize to bytes|
|23|document|Page count|
|24, 25|document, page|Visible width or height rounded down|
|26|document, page|Quarter turns clockwise|
|27|document, page, turns|Set absolute rotation|
|28|destination, source, source page, index|Import one page before the index|
|29|document, page|Remove one page|
|30|document, index, width, height|Insert one blank page|
|31|document, page, string, x, y, size, color|Paint one line of text|
|32|document, page, x, y, width, height, color|Paint one filled rectangle|
|33|document, page|Extract embedded text|
|34|document, literal|Read metadata by name|
|35|document, page, pixel width|Render PNG bytes|
|36|document, page, bitmap, x, y, width, height|Paint one image|
|37|image input|Load bitmap|
|38, 39|bitmap|Width or height in pixels|
|40|text, query|Ordinal case-insensitive substring test|
|41|document, page|Queue a page of one print job|
|42|optional PDF output|Request submission. Zero requires a print dialog. Explicit output requires the local virtual PDF printer|
|43|selection, count, current|Expand ordered one-based ranges, including descending runs, current and all|
|44| |Create a text buffer|
|45|buffer, string|Append a line|
|46|string or buffer|Encode UTF-8|
|47|word list|Reverse in place|
|48|disposable object|Release handle early|
|49|string|Set a notice and message field|
|50|word list, word|Membership|
|51|string, size|Rounded-up width in points|
|52| |Encode current report fields as JSON bytes|
|55|output folder, number|Fresh page path such as page-0001.pdf|
|57|document, page, literal, x, y, size, color|Paint a catalog string|
|58|literal|Set a notice|
|59|string|Flatten CR and LF to spaces|
|60|array index|Numeric matrix from the catalog|
|61|input folder|Ordered local PDF file references, no recursion or reparse entries|
|62, 63|file reference|Size in bytes or modification time as UTC text|
|64|name, size, modified|Append one inventory row|
|65|PDF, list of distinct page indices, destination|Move the pages in list order to a position in the remaining page sequence|

Service 65 requires the Windows provider shipped with Folio 1.1 or later. The destination can range from zero through the number of unselected pages, inclusive. A full permutation uses zero. A failed move aborts the job and the host discards the working document. The [PDFium move contract](https://pdfium.googlesource.com/pdfium/+/refs/heads/main/public/fpdf_edit.h#134) leaves the document state indeterminate on failure. A successful move does not certify that document metadata will survive serialization.

## One example

`next-set.emp` reads word 3, adds one with checked arithmetic and stages tag 769. This is service 1 with destination 3. The value following the tag already contains the incremented index. Core returns zero. The host copies the value and validates the presentation. The bound check deciding whether to enter this image lives in `next.emp`. Use the [binary listing](../scripting/audit.md) to trace both decisions.

## Trust and state

Service requests have no branches, expressions, variables or references to results in the same record set. Two requests writing the same nonzero frame destination fail before dispatch. Device handles can still alias. Sequential device operations, persistent slots and private working copies are distinct from frame destinations. The independent listing flags word overlaps, rejects repeated literal slot writes and cannot establish general absence of aliasing. The desktop host accepts a trusted catalog, delegates image validation to Core and checks service arguments as they are used. It does not attempt a whole-program safety proof.
