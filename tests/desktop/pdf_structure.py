"""Read the narrow PDF 1.4 subset produced by Folio's Emperor writer.

Run with Python 3.11+ and one or more PDF paths. Add --mutations to exercise
rejections on copies in memory. No PDF library, recovery or rendering is used.
"""
import argparse
import json
from pathlib import Path
import re


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Ref(int):
    """Keep object references distinct from integer values such as /Length."""


# Dictionaries in this format contain only names, numbers, arrays, references
# and nested dictionaries. Text literals and binary data belong inside streams.
TOKEN = re.compile(rb"<<|>>|\[|\]|(?:\d+\s+0\s+R|/[\w.-]+|-?\d+(?:\.\d+)?)"
                   rb"(?=[\s<>\[\]/]|\Z)|(\S)")


def read_value(raw):
    def lex():
        for match in TOKEN.finditer(raw):
            require(match[1] is None, f"invalid token at byte {match.start()} of value")
            yield match[0]

    tokens = lex()

    def parse(token, depth=0):
        require(token and depth < 8, "missing or excessively nested value")
        if token == b"<<":
            result = {}
            while (key := next(tokens, b"")) != b">>":
                require(key.startswith(b"/") and key not in result, f"invalid or duplicate key {key!r}")
                result[key] = parse(next(tokens, None), depth + 1)
            return result
        if token == b"[":
            values = []
            while (item := next(tokens, None)) != b"]":
                values.append(parse(item, depth + 1))
            return values
        if token.startswith(b"/"):
            return token
        if token.endswith(b"R"):
            return Ref(token.split()[0])
        return float(token) if b"." in token else int(token)

    result = parse(next(tokens, None))
    require(next(tokens, None) is None, "extra data after value")
    return result


def fields(value, required, optional=b""):
    require(isinstance(value, dict) and set(required.split()) <= value.keys()
            <= set(required.split() + optional.split()), f"expected dictionary with {required!r}")


def read_xref(data):
    footer = re.search(rb"(?m)^startxref\r?\n(\d+)\r?\n%%EOF(?:\r?\n)?\Z", data)
    require(footer, "missing startxref or final %%EOF")
    start = int(footer[1])
    section = data[start:footer.start()]
    header = re.match(rb"xref\r?\n0 (\d+)\r?\n", section)
    require(header, "startxref does not point to a single dense xref")
    size = int(header[1])
    rows = header.end()
    tail = rows + size * 20
    require(size > 1 and tail < len(section), "invalid xref count")
    require(re.fullmatch(rb"0000000000 65535 f(?: \n|\r\n)", section[rows:rows+20]),
            "invalid free xref entry")
    offsets = {}
    for number in range(1, size):
        pos = rows + number * 20
        row = section[pos:pos+20]
        require(re.fullmatch(rb"\d{10} 00000 n(?: \n|\r\n)", row), f"invalid xref row {number}")
        offset = int(row[:10])
        require(offset < start and data.startswith(f"{number} 0 obj".encode(), offset),
                f"xref offset or object ID mismatch for {number}")
        offsets[number] = offset
    trailer = re.fullmatch(rb"trailer\s+(.+?)\s+", section[tail:], re.S)
    require(trailer, "expected exactly one trailer")
    root = read_value(trailer[1])
    fields(root, b"/Root /Size")
    require(type(root[b"/Size"]) is int and root[b"/Size"] == size, "wrong /Size")
    return start, offsets, root[b"/Root"]


def read_objects(data, start, offsets):
    # The page tree can be written after its children. Bound every object by
    # physical offsets, never by searching for a keyword in text or pixels.
    order = sorted(offsets, key=offsets.get)
    require(re.fullmatch(rb"%PDF-1\.4\r?\n(?:%[^\r\n]*\r?\n)*\s*", data[:offsets[order[0]]]),
            "invalid PDF header or unindexed data")
    objects, streams = {}, {}
    end = start
    for number in reversed(order):
        chunk = data[offsets[number]:end]
        end = offsets[number]
        obj = re.fullmatch(rb"\d+ 0 obj\s+(.+)\s+endobj\s+", chunk, re.S)
        require(obj, f"object {number} boundary")
        # The writer emits a separate EOL before endstream, outside /Length.
        stream = re.fullmatch(rb"(<<.*?>>)\s*stream(\r?\n)(.*)\2endstream\s*", obj[1], re.S)
        if stream:
            streams[number] = stream[3]
        objects[number] = read_value(stream[1] if stream else obj[1])
    return objects, streams


CONTENT = re.compile(rb"%[^\r\n]*|\((?:\\.|[^\\()])*\)|<[0-9a-fA-F\s]*>|/[\w.-]+|"
                     rb"[^()\s<>/%]+|\S", re.S)
NUMBER = re.compile(rb"-?\d+(?:\.\d+)?")
NUMERIC_OPERANDS = {b"BT": 0, b"ET": 0, b"q": 0, b"Q": 0, b"f": 0,
                    b"rg": 3, b"re": 4, b"Td": 2, b"cm": 6}
FONTS = {b"/Helvetica", b"/Helvetica-Bold", b"/Times-Roman", b"/Courier"}


def check_content(content, fonts, images):
    """Read the writer's operands without interpreting text as resource uses."""
    operands = []
    for match in CONTENT.finditer(content):
        token = match[0]
        if token.startswith(b"%"):
            continue
        if NUMBER.fullmatch(token) or (len(token) > 1 and token.startswith((b"/", b"(", b"<"))):
            operands.append(token)
            continue
        if token == b"Tf":
            require(len(operands) == 2 and operands[0] in fonts and float(operands[1]) > 0,
                    "unknown font or malformed Tf")
        elif token == b"Do":
            require(len(operands) == 1 and operands[0] in images, "unknown image or malformed Do")
        elif token == b"Tj":
            require(len(operands) == 1 and operands[0].startswith((b"(", b"<")), "malformed Tj")
        else:
            require(len(operands) == NUMERIC_OPERANDS.get(token)
                    and all(NUMBER.fullmatch(o) for o in operands), f"invalid operator {token!r}")
        operands.clear()
    require(not operands, "unfinished content operands")


def inspect_pdf(data):
    start, offsets, root = read_xref(data)
    objects, streams = read_objects(data, start, offsets)
    reached, fonts, images = set(), set(), set()

    def resolve(ref, stream=False):
        require(isinstance(ref, Ref) and ref in objects and (ref in streams) == stream,
                f"invalid object reference {ref!r}")
        reached.add(ref)
        return objects[ref]

    def mapping(value):
        value = resolve(value) if isinstance(value, Ref) else value
        require(isinstance(value, dict), "expected resource dictionary")
        return value

    for number, body in streams.items():
        length = objects[number].get(b"/Length")
        if isinstance(length, Ref):
            length = resolve(length)
        require(type(length) is int and length == len(body), f"stream {number} /Length mismatch")

    catalog = resolve(root)
    fields(catalog, b"/Type /Pages")
    require(catalog[b"/Type"] == b"/Catalog", "wrong /Catalog")
    parent = catalog[b"/Pages"]
    tree = resolve(parent)
    fields(tree, b"/Type /Count /Kids")
    kids, count = tree[b"/Kids"], tree[b"/Count"]
    require(tree[b"/Type"] == b"/Pages" and type(count) is int and count > 0
            and isinstance(kids, list) and len(kids) == count
            and all(isinstance(k, Ref) for k in kids) and len(set(kids)) == count,
            "invalid /Pages, /Kids or /Count")
    for kid in kids:
        page = resolve(kid)
        fields(page, b"/Type /Parent /MediaBox /Resources /Contents")
        require(page[b"/Type"] == b"/Page" and isinstance(page[b"/Parent"], Ref)
                and page[b"/Parent"] == parent, f"wrong /Page or /Parent for {kid}")
        box = page[b"/MediaBox"]
        require(isinstance(box, list) and len(box) == 4 and all(type(x) in (int, float) for x in box)
                and box[0] < box[2] and box[1] < box[3], f"invalid /MediaBox for {kid}")
        resources = mapping(page[b"/Resources"])
        fields(resources, b"", b"/Font /XObject")
        names = mapping(resources.get(b"/Font", {}))
        pictures = mapping(resources.get(b"/XObject", {}))
        for ref in names.values():
            font = resolve(ref)
            fields(font, b"/Type /Subtype /BaseFont", b"/Encoding")
            require(font[b"/Type"] == b"/Font" and font[b"/Subtype"] == b"/Type1"
                    and isinstance(font[b"/BaseFont"], bytes) and font[b"/BaseFont"] in FONTS
                    and font.get(b"/Encoding", b"/WinAnsiEncoding") == b"/WinAnsiEncoding",
                    f"invalid font {ref}")
            fonts.add(ref)
        for ref in pictures.values():
            image = resolve(ref, stream=True)
            fields(image, b"/Type /Subtype /Width /Height /ColorSpace /BitsPerComponent /Length")
            width, height = image[b"/Width"], image[b"/Height"]
            require(image[b"/Type"] == b"/XObject" and image[b"/Subtype"] == b"/Image"
                    and image[b"/ColorSpace"] == b"/DeviceRGB"
                    and type(image[b"/BitsPerComponent"]) is int and image[b"/BitsPerComponent"] == 8
                    and type(width) is int and type(height) is int and min(width, height) > 0
                    and len(streams[ref]) == width * height * 3, f"invalid RGB image {ref}")
            images.add(ref)
        contents = page[b"/Contents"]
        fields(resolve(contents, stream=True), b"/Length")
        check_content(streams[contents], names, pictures)
    require(reached == objects.keys(), "unreachable objects")
    return dict(pages=count, objects=len(objects), streams=len(streams), images=len(images),
                fonts=len(fonts), startxref=start)


def verify(path):
    """Return structural counts for one writer output, or raise ValueError."""
    return inspect_pdf(Path(path).read_bytes())


def mutations(path):
    """Require each same-width edit to fail the intended check, even with -O."""
    data = Path(path).read_bytes()
    inspect_pdf(data)
    start, offsets, root = read_xref(data)
    objects, streams = read_objects(data, start, offsets)
    rejected = []

    def change(name, pos, replacement, expected):
        end = pos + len(replacement)
        if not 0 <= pos < end <= len(data) or data[pos:end] == replacement:
            raise AssertionError(f"ineffective mutation {name}")
        try:
            inspect_pdf(data[:pos] + replacement + data[end:])
        except ValueError as exc:
            if expected not in str(exc):
                raise AssertionError(f"{name} failed a different check") from exc
            rejected.append(name)
        else:
            raise AssertionError(f"accepted mutation {name}")

    def number(name, pos, prefix, expected, *, off_by_one=False):
        match = re.compile(prefix + rb"\s*(\d+)").search(data, pos)
        if not match:
            raise AssertionError(f"missing mutation target {name}")
        old = int(match[1])
        new = (old - 1 if old else 1) if off_by_one else 0
        change(name, match.start(1), str(new).zfill(len(match[1])).encode(), expected)

    rows = data.index(b"0000000000 65535 f", start)
    trailer = data.index(b"trailer", rows)
    change("header", 7, b"5", "header")
    change("EOF", data.rindex(b"%%EOF"), b"!", "%%EOF")
    number("startxref", trailer, b"startxref", "startxref", off_by_one=True)
    change("free", rows + 17, b"n", "free xref")
    change("generation", rows + 20 + 15, b"1", "xref row")
    change("offset", rows + 20, f"{offsets[1]+1:010}".encode(), "xref offset")
    change("ID", offsets[1], b"2", "object ID")
    number("Size", trailer, b"/Size", "wrong /Size")
    number("Root", trailer, b"/Root", "invalid object reference")
    tree = objects[root][b"/Pages"]
    page = objects[tree][b"/Kids"][0]
    number("Count", offsets[tree], b"/Count", "/Count")
    number("Kids", offsets[tree], rb"/Kids\s*\[", "invalid object reference")
    number("Parent", offsets[page], b"/Parent", "/Parent")
    for ref, payload in streams.items():
        length = objects[ref][b"/Length"]
        if isinstance(length, Ref) and "indirect length" not in rejected:
            number("indirect length", offsets[length], b"obj", "/Length mismatch", off_by_one=True)
        if type(length) is int and "direct length" not in rejected:
            number("direct length", offsets[ref], b"/Length", "/Length mismatch", off_by_one=True)
        if b"/Width" in objects[ref]:
            if "RGB size" not in rejected:
                number("RGB size", offsets[ref], b"/Width", "invalid RGB image")
            continue
        for match in CONTENT.finditer(payload):
            if match[0].startswith(b"/"):
                operand = match.start() + 1
            if match[0] in (b"Tf", b"Do") and match[0].decode() not in rejected:
                pos = data.index(payload, offsets[ref]) + operand
                change(match[0].decode(), pos, b"Y" if data[pos:pos+1] == b"Z" else b"Z", "unknown")
    return rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, nargs="+")
    parser.add_argument("--mutations", action="store_true")
    args = parser.parse_args()
    for path in args.pdf:
        try:
            report = verify(path)
            if args.mutations:
                report["rejected"] = mutations(path)
        except (OSError, ValueError) as error:
            parser.exit(1, f"{path}: {error}\n")
        print(json.dumps(dict(path=str(path), **report)))


if __name__ == "__main__":
    main()
