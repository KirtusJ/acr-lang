"""Guard-page tests for emx_check_shared after native/x64/build.cmd.

Only the two checker entry points run. Candidate bytes stay non-executable.
"""
from itertools import product

import x64_check as plain

PREFIX = bytes.fromhex("4d 8b 19")
EXITS = bytes.fromhex("49 93 f0 4d 0f b1 19 75 03 31 c0 c3"
                      " b8 27 00 00 00 c3 b8 21 00 00 00 c3 b8 25 00 00 00 c3")
LOAD = bytes.fromhex("4c 89 d8")  # mov rax, r11
LIMIT = 95
WRITABLE = plain.ALLOWED - {11}


def register_cases():
    # R11 is ready at entry. Vary the other scratch registers independently.
    # A final MOV isolates the tested unit from the exit's RAX requirement.
    for extra in ((), (0,), (10,), (0, 10)):
        ready = plain.INPUTS.union({11}, extra)
        before = b"".join(map(plain.initialize, extra))
        after = b"" if 0 in ready else LOAD
        for reg, rm, mode in product(range(16), range(16), range(4)):
            rex = 0x48 + 4 * (reg // 8) + rm // 8
            modrm = mode * 64 + 8 * (reg % 8) + rm % 8
            source = mode == 3 and reg in ready
            both = source and rm in ready
            write = both and rm in WRITABLE
            yield before + bytes([rex, 0x89, modrm]) + after, source and rm in WRITABLE
            for op in (0x21, 0x09, 0x31):
                yield before + bytes([rex, op, modrm]) + after, write
            for op in (0x01, 0x29):
                yield before + bytes([rex, op, modrm, 0x72, len(after) + 18]) + after, write
            # Either CMP operand may be R11. CMOV writes reg, not r/m.
            cmp = bytes([rex, 0x39, modrm])
            yield before + cmp + bytes([0x72, len(after) + 24]) + after, both
            yield before + cmp + bytes.fromhex("49 0f 42 cb") + after, both
            for cc in range(0x42, 0x48):
                cmov = bytes([rex, 0x0f, cc, modrm])
                yield before + plain.CMP + cmov + after, both and reg in WRITABLE


def bodies():
    for size in range(LIMIT + 2):
        yield (LOAD * 32)[:size], 0 < size <= LIMIT and size % 3 == 0
    yield plain.initialize(10), False
    yield plain.initialize(11) + LOAD, False
    yield LOAD + PREFIX, False
    yield LOAD + EXITS, False
    yield from register_cases()

    # Immediate data is opaque, even if it contains a lock or a second load.
    payload = PREFIX + EXITS[2:7]
    for rex, op in product(range(256), repeat=2):
        reg = op - 0xb8 + 8 * (rex & 1)
        valid = rex in (0x48, 0x49) and 0xb8 <= op <= 0xbf and reg in WRITABLE
        yield LOAD + bytes([rex, op]) + bytes(8), valid
    for reg in range(16):
        yield bytes([0x48 + reg // 8, 0xb8 + reg % 8]) + payload, reg == 0
    yield LOAD * 28 + b"\x48\xb8" + payload, True  # 94 bytes

    # All rel8 encodings at the shortest and longest possible distances.
    # The longest case reaches the 128-byte image limit exactly.
    for before, after in ((LOAD, b""), (b"", LOAD * 30)):
        for op in (0x01, 0x29, 0x39):
            target = len(after) + (24 if op == 0x39 else 18)
            for jump, offset in product(range(256), repeat=2):
                allowed = 0x72 <= jump <= 0x77 if op == 0x39 else jump == 0x72
                unit = bytes([0x4c, op, 0xd9, jump, offset])  # rcx, r11
                yield before + unit + after, allowed and offset == target

    for unit in (b"\x48\xb8" + payload, plain.CMP + b"\x49\x0f\x47\xc3",
                 plain.CMP + b"\x77\x18", b"\x4c\x01\xd8\x72\x12"):
        for size in range(len(unit) + 1):
            yield LOAD + unit[:size], size in (0, len(unit))


def images():
    for body, valid in bodies():
        yield PREFIX + body + EXITS, valid

    # Delete or substitute each fixed byte, including XCHG, LOCK, the
    # CMPXCHG operands, the conflict branch and every status immediate.
    for body in (LOAD, LOAD * 30 + plain.CMP + b"\x72\x18"):
        image = PREFIX + body + EXITS
        for size in range(len(PREFIX)):
            yield PREFIX[:size] + body + EXITS, False
        for size in range(len(EXITS)):
            yield PREFIX + body + EXITS[:size], False
        for i in (*range(len(PREFIX)), *range(len(image) - len(EXITS), len(image))):
            yield image[:i] + image[i+1:], False
            for v in range(256):
                yield image[:i] + bytes([v]) + image[i+1:], v == image[i]

    for body in (plain.INIT * 5, plain.INIT * 31):
        yield body + plain.EXITS, False
        yield PREFIX + body + plain.EXITS, False
        yield body + EXITS, False


def plain_images():
    # The opt-in profile must never be admitted through the original API.
    for body in (plain.INIT, plain.INIT * 31, LOAD, LOAD * 30 + plain.CMP + b"\x72\x18"):
        yield PREFIX + body + EXITS, False


if __name__ == "__main__":
    print("emx_check_shared", end=" ")
    plain.main("emx_check_shared", images, len(PREFIX) + len(EXITS))
    print("emx_check", end=" ")
    plain.main(candidates=plain_images)
