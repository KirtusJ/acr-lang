"""Run Folio on trusted local PDFs. See corpus.md for checks and limitations."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unicodedata

from PIL import Image, ImageChops, ImageStat
import pymupdf as pdf


EXE = Path(__file__).resolve().parents[2] / "out" / "Folio" / "folio.exe"


class CheckError(Exception):
    """A diagnostic that contains no input filenames or document content."""


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(exe, folder, command, *args):
    result = subprocess.run([str(exe), command, *map(str, args)], cwd=folder,
                            capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    if result.returncode:
        raise CheckError(f"{command} exited {result.returncode}")
    receipt = json.loads(result.stdout)
    if receipt["action"] != command or receipt["steps"] < 1:
        raise CheckError(f"Invalid {command} receipt")
    return receipt


def pairs(text):
    s = "".join(unicodedata.normalize("NFKC", text).split())
    return Counter(zip(s, s[1:]))


def compare_png(page, path):
    with Image.open(path) as image:
        image.load()
        rect = page.rect
        if (image.format != "PNG" or image.width != 960 or
                abs(image.height - 960 * rect.height / rect.width) > 1):
            raise CheckError("Unexpected PNG dimensions or encoding")
        zoom = pdf.Matrix(image.width / rect.width, image.height / rect.height)
        pix = page.get_pixmap(matrix=zoom)
        reference = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        a = image.convert("RGB").resize((64, 64), Image.Resampling.BOX)
        b = reference.resize((64, 64), Image.Resampling.BOX)
        return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3


def appearance(page):
    return (page.rotation, tuple(page.mediabox), tuple(page.cropbox), tuple(page.rect),
            page.get_pixmap().digest, page.get_text())


def navigation(doc, order):
    """Map physical pages in this file back to their original zero-based numbers."""
    def destination(item):
        target = item.get("page", -1)
        page = order[target] if 0 <= target < len(order) else -1
        point = item.get("to")
        if isinstance(point, (pdf.Point, list)):
            point = tuple(point)
        return page, point, item.get("zoom"), item.get("nameddest")

    names = {key: destination(value) for key, value in doc.resolve_names().items()}
    toc = [(level, title, destination(info)) for level, title, _, info in doc.get_toc(False)]
    local, urls = Counter(), Counter()
    for page, source in zip(doc, order):
        for link in page.get_links():
            key = source, tuple(link["from"])
            if link["kind"] in (pdf.LINK_GOTO, pdf.LINK_NAMED):
                local[key + destination(link)] += 1
            elif link["kind"] == pdf.LINK_URI:
                urls[key + (link["uri"],)] += 1
    return names, toc, local, urls


def extra_pages(doc):
    # Page objects may survive deletion via indirect references outside the page tree.
    pages = {doc.page_xref(i) for i in range(len(doc))}
    count = 0
    for xref in range(1, doc.xref_length()):
        if xref in pages:
            continue
        try:
            count += doc.xref_get_key(xref, "Type") == ("name", "/Page")
        except (RuntimeError, pdf.mupdf.FzErrorFormat) as error:
            if "cannot find object in xref" not in str(error):
                raise
    return count


def compare_pages(doc, expected):
    if len(doc) != len(expected) or doc.is_repaired:
        raise CheckError("Unexpected page count or repaired PDF")
    bad = {"geometry": [], "pixels": [], "text": []}
    for page, original in zip(doc, expected):
        current = appearance(page)
        for field, index in (("geometry", slice(0, 4)), ("pixels", 4), ("text", 5)):
            if current[index] != original[index]:
                bad[field].append(page.number + 1)
    return {field: pages for field, pages in bad.items() if pages}


def check_file(exe, source, folder, sample, row):
    path = folder / "input.pdf"
    shutil.copyfile(source, path)
    original = digest(source)
    row.update(sha256=original[:16], size=path.stat().st_size)

    def cli(command, *args):
        return run(exe, folder, command, path, *args)

    with pdf.open(path) as doc:
        if not doc.is_pdf or doc.needs_pass or not len(doc):
            raise CheckError("A readable, unprotected PDF is required")
        order = list(range(len(doc)))
        info = cli("info")
        front = doc[0]
        expected = {key: doc.metadata[key] or "" for key in ("title", "author", "creator", "producer")}
        expected.update(page=1, pages=len(doc), width_pt=math.floor(front.rect.width),
                        height_pt=math.floor(front.rect.height), degrees=front.rotation)
        row["info_diff"] = [k for k in expected if info.get(k) != expected[k]]
        pages = [appearance(p) for p in doc]
        images = [len(p.get_image_info()) for p in doc]
        raster = [i for i, count in enumerate(images) if count]
        selection = sorted({0, len(doc) - 1, *(raster[:3] or [len(doc) // 2])})
        names, toc, local, urls = navigation(doc, order)
        row.update(pages=len(doc), fonts=len({f[0] for p in doc for f in p.get_fonts()}),
                   raster_pages=len(raster), images=sum(images), bookmarks=len(toc),
                   destinations=len(names), internal=local.total(), uris=urls.total())
        cli("text", "all", "text.txt")
        exported = (folder / "text.txt").read_text(encoding="utf-8-sig")
        a, b = pairs("".join(p[-1] for p in pages)), pairs(exported)
        total = a.total() + b.total()
        row["text_dice"] = round(2 * (a & b).total() / total, 6) if total else None
        row["missing_text"] = bool(a and not b)
        # A fresh CLI search starts on page one. The window's Find Next wraps.
        for query in ("appendix", "figure", "section", "table", "the"):
            hit = next((i + 1 for i in order if query in pages[i][-1].lower()), 0)
            if hit:
                break
        row["find_expected"] = hit
        row["find_actual"] = cli("find", query)["match"]
        errors = []
        for i in selection:
            png = folder / f"page-{i}.png"
            cli("png", i + 1, 960, png)
            errors.append(compare_png(doc[i], png))
        row["png_max_mae"] = round(max(errors), 4)

        for job in ("reverse", "rotate", "subset"):
            output = sample if job == "subset" else folder / f"{job}.pdf"
            if job == "rotate":
                indices = order
                cli("rotate", 1, 90, output)
            else:
                indices = order[::-1] if job == "reverse" else selection
                spec = f"{len(doc)}-1" if job == "reverse" else ",".join(str(i + 1) for i in indices)
                cli("select", spec, output)
            check = row[job] = dict(bytes=output.stat().st_size)
            with pdf.open(output) as out:
                if job == "rotate":
                    first = out[0]
                    check["rotation_ok"] = first.rotation == (front.rotation + 90) % 360
                    first.set_rotation(front.rotation)  # Undo only in memory for comparison.
                    first = out.reload_page(first)  # Refresh the link rectangles too.
                check["page_diff"] = compare_pages(out, [pages[i] for i in indices])
                dest, outline, links, web = navigation(out, indices)
                check.update(metadata=doc.metadata == out.metadata,
                             xmp=doc.get_xml_metadata() == out.get_xml_metadata(),
                             bookmarks=len(outline), destinations=len(dest),
                             unresolved=sum(n for k, n in links.items() if k[2] < 0),
                             unresolved_names=sum(d[0] < 0 for d in dest.values()))
                if not check["xmp"]:
                    check["xmp_lengths"] = [len(d.get_xml_metadata()) for d in (doc, out)]
                if job == "subset":
                    check["pages"] = [i + 1 for i in indices]
                    check["extra_page_objects"] = extra_pages(out)
                    eligible = Counter({k: n for k, n in local.items() if k[0] in indices and k[2] in indices})
                    external = Counter({k: n for k, n in urls.items() if k[0] in indices})
                else:
                    check.update(toc_ok=toc == outline, destinations_ok=names == dest,
                                 links_ok=local == links and urls == web)
                    eligible, external = local, urls
                check.update(internal_eligible=eligible.total(), internal_kept=(eligible & links).total(),
                             uris_eligible=external.total(), uris_kept=(external & web).total())
    row["unchanged"] = original == digest(path) == digest(source)
    return [pages[i] for i in selection]


def passed(row):
    full = ("reverse", "rotate")
    return (row["unchanged"] and not row["info_diff"] and not row["missing_text"]
            and row["find_expected"] == row["find_actual"] and row["rotate"]["rotation_ok"]
            and all(not row[job]["page_diff"] for job in (*full, "subset"))
            and all(row[job][key] for job in full
                    for key in ("metadata", "xmp", "toc_ok", "destinations_ok", "links_ok"))
            and not row["subset"]["extra_page_objects"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--exe", type=Path, default=EXE)
    parser.add_argument("--scratch", type=Path, help="Existing parent for temporary copies")
    args = parser.parse_args()
    exe = args.exe.resolve(strict=True)
    pdf.TOOLS.mupdf_display_errors(False)
    pdf.TOOLS.mupdf_display_warnings(False)
    print(json.dumps(dict(exe=digest(exe)[:16], catalog=digest(exe.parent / "app" / "application.json")[:16],
                          pymupdf=pdf.pymupdf_version, mupdf=pdf.mupdf_version)), flush=True)
    success = True
    with tempfile.TemporaryDirectory(dir=args.scratch) as temp:
        base = Path(temp).resolve()
        extracts, expected = [], []
        for i, source in enumerate(args.files, start=1):
            row = {"file": i}
            sample = base / f"sample-{i}.pdf"
            try:
                with tempfile.TemporaryDirectory(dir=base) as folder:
                    pages = check_file(exe, source, Path(folder), sample, row)
                expected.extend(pages)
                extracts.append(sample)
                row["pass"] = passed(row)
            except Exception as error:
                message = str(error) if isinstance(error, CheckError) else type(error).__name__
                row.update({"pass": False, "error": message})
            print(json.dumps(row), flush=True)
            success &= row["pass"]
        if len(extracts) > 1:
            merged = base / "mixed.pdf"
            run(exe, base, "merge", merged, *extracts)
            with pdf.open(merged) as doc:
                diff = compare_pages(doc, expected)
                print(json.dumps(dict(merged=len(doc), sizes=len({tuple(p.rect) for p in doc}),
                                      page_diff=diff, files=len(extracts))))
                success &= not diff
    return int(not success)


if __name__ == "__main__":
    raise SystemExit(main())
