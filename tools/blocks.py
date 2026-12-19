"""Executable profile 1 contract. Build a tree, then generate only visited cells."""
from dataclasses import dataclass
from model import CELL, HDR, MAGIC, NONE, Result, SHAPES, eval_cell
import model

CAP = 1 << 20
IF, ELSE, END, REPEAT = range(0x30, 0x34)
SHAPE = SHAPES | {
    IF: (8, 1, 1, 1), ELSE: (1, 1, 1, 1), END: (2, 1, 1, 1),
    REPEAT: (1, 16, 1, CAP+1),
    **{op: (16, 16, 1, 1) for op in range(0x40, 0x46)},
}


class Reject(Exception):
    pass


@dataclass(frozen=True)
class Block:
    start: int
    body: tuple
    middle: int
    other: tuple
    close: int


@dataclass(frozen=True)
class Tree:
    cells: tuple
    length: int
    size: int
    code: tuple
    bound: int

    def encode(self):
        h = HDR.pack(MAGIC, 1, 1, 0, len(self.cells), self.length, self.size, 0)
        return h + b"".join(CELL.pack(*c) for c in self.cells)


def parse(cells):
    # A sequence ends before ELSE/END, or includes the one terminal return at root.
    def sequence(i, depth, closing, allow_else):
        cost = 0
        body = []
        while i < len(cells):
            pc = 16 + 8*i
            op, x, y, z, k = cells[i]
            if op not in SHAPE:
                raise Reject(9, pc)
            if (op == 0) != (i+1 == len(cells)):
                raise Reject(10, pc)
            for j, (field, stop) in enumerate(zip((x, y, z, k), SHAPE[op]), 1):
                if field >= stop or (op == REPEAT and j == 4 and k == 0):
                    raise Reject(11, pc+j)
            if op == ELSE or op == END:
                if (op == ELSE and not allow_else) or (op == END and x != closing):
                    raise Reject(14, pc)
                return i, tuple(body), cost
            if op == 0 and depth > 0:
                raise Reject(14, pc)
            if op in (IF, REPEAT):
                if depth == 16:
                    raise Reject(14, pc)
                begin = i
                i, yes, a = sequence(i+1, depth+1, int(op == REPEAT), op == IF)
                mid, no, b = -1, (), 0
                if cells[i][0] == ELSE:
                    mid = i
                    i, no, b = sequence(i+1, depth+1, 0, False)
                body.append(Block(begin, yes, mid, no, i))
                cost += 2+max(a, b) if op == IF else 1+k*(a+1)
            else:
                body.append(i)
                cost += 1
            if cost > CAP:
                raise Reject(15, 16 + i*8)
            i += 1
        return i, tuple(body), cost
    return sequence(0, 0, -1, False)[1:]


def decode(buf):
    if type(buf) is not bytes:
        raise ValueError("bytes only")
    if len(buf) < 6 or buf[5] != 1:
        return model.decode(buf)
    if not 16 <= len(buf) <= 8208:
        return Result(1, 0)
    tag, ver, _, reserve, count, size, out, pad = HDR.unpack_from(buf)
    if tag != MAGIC:
        return Result(2, 0)
    if ver != 1:
        return Result(3, 4)
    if reserve or pad:
        return Result(5, 6 if reserve else 14)
    if count == 0 or len(buf) != 16+8*count:
        return Result(6, 8)
    if size > 256:
        return Result(7, 10)
    if out > 256:
        return Result(8, 12)
    cells = tuple(CELL.iter_unpack(buf[16:]))
    try:
        code, cost = parse(cells)
    except Reject as e:
        return Result(*e.args)
    return Tree(cells, size, out, code, cost)


def walk(body, cells, r, b):
    for node in body:
        if type(node) is int:
            yield node
            continue
        yield node.start
        op, x, y, _, k = cells[node.start]
        if op == IF:
            if b[x]:
                yield from walk(node.body, cells, r, b)
                yield node.middle if node.middle >= 0 else node.close
            elif node.middle >= 0:
                yield from walk(node.other, cells, r, b)
                yield node.close
        else:
            # The caller handled count > k while processing the opener.
            for _ in range(r[y]):
                yield from walk(node.body, cells, r, b)
                yield node.close


def run(buf, data=b"", budget=CAP):
    if type(budget) is not int or not 0 <= budget <= NONE:
        raise ValueError("not a u32 request")
    if type(buf) is not bytes or type(data) is not bytes:
        raise ValueError("bytes only")
    if len(buf) < 6 or buf[5] != 1:
        return model.run(buf, data, budget)
    t = decode(buf)
    if isinstance(t, Result):
        return t
    if len(data) != t.length:
        return Result(12, 10)
    if budget > CAP:
        return Result(13, NONE)
    r, b = [0]*16, [False]*8
    mem, output = bytearray(2048), bytearray(t.size)
    for spent, idx in enumerate(walk(t.code, t.cells, r, b)):
        if spent >= t.bound:
            raise RuntimeError("static bound exceeded")
        pc = 16 + idx*8
        if spent >= budget:
            return Result(32, pc, spent, bound=t.bound)
        op, x, y, _, k = t.cells[idx]
        if op == 0:
            return Result(0, NONE, spent+1, r[x], bytes(output), t.bound)
        if op in (IF, ELSE, END):
            continue
        if op == REPEAT:
            if r[y] > k:
                return Result(38, pc, spent+1, bound=t.bound)
        elif 0x40 <= op <= 0x45:
            region = mem if op < 0x44 else output
            width = 8 if op & 1 else 1
            i = r[y]
            if i+width > len(region):
                return Result(36, pc, spent+1, bound=t.bound)
            if op <= 0x41:
                r[x] = int.from_bytes(region[i:i+width], "little")
            elif r[x] >= 1 << (8*width):
                return Result(33, pc, spent+1, bound=t.bound)
            else:
                region[i:i+width] = r[x].to_bytes(width, "little")
        else:
            result = eval_cell(t.cells[idx], r, b, data, pc, spent+1)
            if result is not None:
                return Result(result.status, pc, spent+1, bound=t.bound)
    raise RuntimeError("validated profile 1 did not return")
