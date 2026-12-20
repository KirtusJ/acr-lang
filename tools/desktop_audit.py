"""List desktop ABI 1 dataflow from the catalog and binary images only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "apps/folio"

# Display labels for Job.Call. The low byte of the tag is authoritative.
SERVICES = dict(enumerate("""
copy slot.read slot.write fail require string length at pdf.read file.write
decode filename concat decimal list list.add report text.read wrap pdf.create
pdf.open pdf.save pages width height rotation rotate import remove blank
text.add rectangle text.get metadata png image.add image.read image.width image.height contains
print.page print.submit sequence builder line encode reverse dispose message list.contains
measure report.json
""".split(), 1))
SERVICES.update({55: "page.path", 57: "literal.add", 58: "notice", 59: "flatten", 60: "array",
                 61: "entries", 62: "bytes", 63: "modified", 64: "row", 65: "pages.move"})

# Each field is a register, predicate, or reserved zero. No loops or scratch.
BINARY = {0x10: "+", 0x11: "-", 0x12: "*", 0x13: "//", 0x14: "%",
          0x20: "==", 0x21: "<"}
FIELDS = {0: "r--", 1: "r--", 5: "rr-", 0x22: "rrp", 0x30: "p--",
          0x31: "---", 0x32: "---", 0x45: "rr-"}
FIELDS.update({op: "prr" if op >= 0x20 else "rrr" for op in BINARY})


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def cells(image):
    require(24 <= len(image) <= 8208, "image length")
    magic, version, profile, flags, count, size, output, reserved = struct.unpack_from("<4sBB5H", image)
    require((magic, version, profile, flags, size, output, reserved) ==
            (b"\xa7CR\x1a", 1, 1, 0, 256, 256, 0), "desktop header")
    require(len(image) == 16 + count * 8, "cell count")
    code = list(struct.iter_unpack("<4BI", image[16:]))
    for i, (op, x, y, z, k) in enumerate(code):
        where = f"at byte {16 + i*8}"
        require(op in FIELDS, f"unsupported opcode {op:02x} {where}")
        require((op == 0) == (i == count - 1), f"return position {where}")
        limits = {"r": 16, "p": 8, "-": 1}
        require(all(v < limits[t] for v, t in zip((x, y, z), FIELDS[op]))
                and (op == 1 or k == 0), f"operand {where}")
    return code


def word(offset):
    require(type(offset) is int and 0 <= offset <= 248 and offset % 8 == 0,
            f"expected a fixed aligned word offset, got {offset}")
    return offset // 8


def expression(text):
    require(len(text) <= 1024, "expression too long for this listing")
    return text


def decode(image, names):
    """Symbolic evaluation. Both branches must end in a static continuation."""
    code = cells(image)
    result = code[-1][1]
    reads = set()
    writes = {}

    def branch(i, r, p, depth):
        require(depth <= 16, "control nesting")
        while True:
            op, x, y, z, k = code[i]
            if op in (0, 0x31, 0x32):
                pc = r[result]
                require(type(pc) is int and 0 <= pc <= len(names), f"unknown continuation {pc}")
                return i, {"pc": pc, "name": names[pc-1] if pc else "stop"}
            if op == 0x30:
                j, yes = branch(i+1, r.copy(), p.copy(), depth+1)
                require(code[j][0] == 0x31, "missing ELSE")
                j, no = branch(j+1, r.copy(), p.copy(), depth+1)
                require(code[j][0] == 0x32, "missing END")
                require(code[j+1][0] in (0, 0x31, 0x32), "nonterminal IF")
                return j+1, {"if": p[x], "then": yes, "else": no}
            if op == 1:
                r[x] = k
            elif op == 5:
                slot = word(r[y])
                reads.add(slot)
                r[x] = f"F{slot}"
            elif op in BINARY:
                dest = p if op >= 0x20 else r
                dest[x] = expression(f"({r[y]} {BINARY[op]} {r[z]})")
            elif op == 0x22:
                r[x] = expression(f"({p[z]} ? {r[y]} : {r[x]})")
            elif op == 0x45:
                require(depth == 0, "conditional output")
                slot = word(r[y])
                require(slot not in writes, f"conflicting stores at output byte {slot*8}")
                writes[slot] = r[x]
            i += 1

    end, decision = branch(0, [0]*16, [False]*8, 0)
    require(end == len(code)-1, "unmatched control delimiter")
    requests = []
    destinations = set()
    slots = set()
    for q in range(4):
        tag = writes.get(q*8, 0)
        args = [writes.get(q*8+i, 0) for i in range(1, 8)]
        if tag == 0:
            require(not any(args), f"arguments without a service in request {q}")
            continue
        require(type(tag) is int and 0 < tag < 8192 and tag % 256 in SERVICES,
                f"unknown service tag {tag}")
        dst, op = divmod(tag, 256)
        if dst:
            require(dst not in destinations, f"conflicting destinations F{dst}")
            destinations.add(dst)
        if op == 3:
            require(args[0] not in slots, f"conflicting slot writes {args[0]}")
            slots.add(args[0])
        requests.append(dict(index=q, tag=tag, service=SERVICES[op], dst=dst, args=args))
    old = sorted(reads & destinations)
    # Distinguish reading one's own counter from expecting a fresh service result.
    updates = {q["dst"] for q in requests if q["tag"] % 256 == 1 and
               re.search(rf"\bF{q['dst']}\b", str(q["args"][0]))}
    return dict(reads=sorted(reads), requests=requests, old=old,
                review=sorted(set(old) - updates), next=decision)


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items), "duplicate JSON key")
    return obj


def inspect(catalog, read):
    require(type(catalog["abi"]) is int and catalog["abi"] == 1, "unknown ABI")
    names = catalog["images"]
    require(isinstance(names, list) and 1 <= len(names) <= 2048, "catalog size")
    require(len(set(names)) == len(names) and set(names) == set(catalog["pins"]), "catalog pins")
    entries = [{} for _ in names]
    actions = set()
    for action in catalog["actions"]:
        pc, label = action["entry"], action["id"]
        require(type(pc) is int and 1 <= pc <= len(names), "unknown action entry")
        require(re.fullmatch("[a-z0-9_-]+", label) and label not in actions, "action name")
        actions.add(label)
        fields = {}
        for field in action["fields"]:
            index, key = field["index"], field["id"]
            require(type(index) is int and 9 <= index <= 15 and index not in fields.values(),
                    f"invalid input slot for {label}")
            require(re.fullmatch("[a-z0-9_-]+", key) and key not in fields, "input name")
            fields[key] = index
        entries[pc-1][label] = fields
    rows = {}
    for pc, name in enumerate(names, 1):
        require(re.fullmatch(r"[a-z0-9_-]+\.emp", name), "invalid image name")
        image = read(name)
        require(sha256(image).hexdigest() == catalog["pins"][name], f"{name}: image digest")
        try:
            flow = decode(image, names)
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from error
        rows[name] = dict(pc=pc, name=name, actions=entries[pc-1], **flow)
    return rows


def load(folder):
    with (folder / "application.json").open("rb") as stream:
        data = stream.read(1900001)
    require(len(data) <= 1900000, "catalog length")
    catalog = json.loads(data.decode("utf-8"), object_pairs_hook=unique)

    def read(name):
        with (folder / "images" / name).open("rb") as stream:
            return stream.read(8209)

    return inspect(catalog, read)


def pins(rows):
    return {name: sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            for name, row in rows.items()}


def differences(actual, expected):
    require(isinstance(expected, dict), "expected a mapping of listing digests")
    return sorted(k for k in set(actual) | set(expected)
                  if k not in actual or k not in expected or actual[k] != expected[k])


def target(node):
    if "pc" in node:
        return f"{node['pc']}:{node['name']}"
    return f"({node['if']} ? {target(node['then'])} : {target(node['else'])})"


def listing(row):
    def slots(key):
        return " ".join(f"F{i}" for i in row[key]) or "-"

    yield f"{row['pc']:4} {row['name']}"
    for label, fields in row["actions"].items():
        args = " ".join(f"{k}=F{v}" for k, v in fields.items())
        yield f"     @{label} {args}".rstrip()
    yield f"     reads {slots('reads')}    old {slots('old')}"
    if row["review"]:
        yield f"     review old destination: {slots('review')}"
    for request in row["requests"]:
        dst = request["dst"]
        dest = f"F{dst}" if dst else "discard"
        args = ", ".join(map(str, request["args"]))
        tag = request["tag"]
        yield f"     [{request['index']}] {tag} {tag%256}:{request['service']}({args}) -> {dest}"
    yield f"     next {target(row['next'])}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=DEFAULT)
    parser.add_argument("--image", action="append", help="show one filename, repeatable")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="list as JSON")
    mode.add_argument("--pins", action="store_true", help="print per-image listing digests")
    mode.add_argument("--check", type=Path, help="compare the full listing to saved digests")
    args = parser.parse_args()
    try:
        rows = load(args.folder)
        if args.image:
            require(not (args.check or args.pins), "digest operations require all images")
            rows = {name: rows[name] for name in args.image}
        if args.check:
            expected = json.loads(args.check.read_bytes(), object_pairs_hook=unique)
            changes = differences(pins(rows), expected)
            if changes:
                parser.exit(1, "Changed dataflow: " + ", ".join(changes) + "\n")
            print(f"{len(rows)} images match")
        elif args.pins or args.json:
            print(json.dumps(pins(rows) if args.pins else rows, indent=2))
        else:
            for row in rows.values():
                print(*listing(row), sep="\n")
    except (OSError, KeyError, TypeError, ValueError, RecursionError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
