"""Black-box comparisons for Rook Scientific RC-02."""
import cmath
import math
import random
import re
from statistics import NormalDist
import time

from build import require
from vm import BANNER, guest
from .catalog import tools
from .vectors import cases

HOME = b"Choose a two-digit"
REPEAT = b"R repeat"


def type_keys(vm, data, marker):
    # QEMU's Windows stdio backend may drop bursts or consume CR.
    # Space keys by at least one guest tick and submit with LF.
    for key in data.replace(b"\r", b"\n"):
        vm.send(bytes([key]))
        time.sleep(.08)
    return vm.recv(marker)


def calculator(vm):
    def send(data, marker):
        return type_keys(vm, data, marker)

    send(b"c", HOME)
    plan = send(b"1713\r", b"Start   >")
    require(b"add  value 2" in plan and b"multiply by  value 3" in plan, "Plan ordering")
    send(b"2\r3\r4\r", b"Result = 20\n")
    send(b"s", b"Saved")
    send(b"h", HOME)
    send(b"1612\r3\r4\r", b"Result = 14\n")
    send(b"h", HOME)
    send(b"013a\r0\r", b"Zero divisor    Answer unchanged")
    send(b"h", HOME)
    send(b"010a\rm\r", b"Result = 34\n")
    send(b"h", HOME)
    send(b"01018446744073709551615\r1\r", b"Integer range    Answer unchanged")
    send(b"r", b"Input order")
    send(b"a\r8\r", b"Result = 42\n")
    send(b"h", HOME)
    send(b"010" + b"0" * 32 + b"8\x08\r", b"2/2")
    send(b"1\r", b"Result = 1\n")
    send(b"h", HOME)
    send(b"010" + b"9" * 23 + b"!\r", b"Invalid numeric field")
    send(b"2\r3\r", b"Result = 5\n")
    send(b"h", HOME)
    result = send(b"0623\r4\r1\r-2\r", b"Imag = -2\n")
    require(b"Real = 11\n" in result, "Complex product")
    send(b"h", HOME)
    send(b"d", b"RAD")
    send(b"041p\r", b"Result = -1\n")
    send(b"h", HOME)
    send(b"d", b"DEG")
    send(b"\x1b", BANNER)


def wrong_replies(cfg, disk, exact):
    def change(pattern, position, value):
        require(exact.count(pattern) == 1, "Ambiguous Core mutation")
        modified = bytearray(exact)
        modified[exact.index(pattern) + position] = value
        return disk.replace(exact, modified)

    wrong = change(bytes([16, 4, 1, 2, 0, 0, 0, 0]), 0, 18)
    with guest(cfg, "wrong-add", wrong) as vm:
        type_keys(vm, b"c0106\r7\r", b"Native sum mismatch    Answer unchanged")
    wrong = change(bytes([1, 6, 0, 0, 48, 0, 0, 0]), 4, 8)
    with guest(cfg, "wrong-digits", wrong) as vm:
        type_keys(vm, b"c02040\r2\r", b"Result = 42\n")
        vm.send(b"h", HOME)
        type_keys(vm, b"0126\r7\r", b"Bad digit reply    Answer unchanged")
        vm.send(b"h", HOME)
        type_keys(vm, b"020a\r1\r", b"Result = 43\n")
    print("Invalid sum and malformed digits rejected, preceding answer retained", flush=True)


def evaluate(vm, index, args, expected):
    # In accelerated mode wait for each echo or prompt, independent of host speed.
    prompt = b"   > "
    vm.recv(prompt)
    group1, group2, tool = [c.encode() for c in f"{index + 10:03}"]
    vm.send(group1, group1)
    vm.send(group2, prompt)
    result = vm.send(tool, prompt)
    for i, value in enumerate(args):
        for digit in str(value):
            vm.send(digit.encode(), digit.encode())
        result += vm.send(b"\n", REPEAT if i == len(args) - 1 else prompt)
    name, _, labels = tools[index]
    require(name.encode() in result, f"Wrong route for {index} {args}")
    vm.send(b"h", HOME)
    if expected is None:
        require(b"Answer unchanged" in result, f"Expected rejection {index} {args}")
        return 0
    if isinstance(expected, complex):
        expected = expected.real, expected.imag
    if not isinstance(expected, tuple):
        expected = (expected,)
    require(len(labels.split()) == len(expected), f"Arity mismatch {name}")
    largest = 0
    for label, reference in zip(labels.split(), expected):
        matches = re.findall(rb"^   " + re.escape(label.encode()) + rb" = (\S+)", result, re.M)
        require(len(matches) == 1, f"Missing or ambiguous {label} {index} {args} {result[-300:]!r}")
        if isinstance(reference, str):
            require(matches[0].decode() == reference, "Base conversion")
        else:
            error = abs(float(matches[0]) - reference) / max(1, abs(reference))
            require(error <= 2e-8, f"{index} {name} {args} got {matches[0]!r}, expected {reference}")
            largest = max(largest, error)
    return largest


def catalogue(vm):
    vm.send(b"c", HOME)
    require(len(cases) == len(tools) == 160, "Incomplete catalogue")
    for index, (args, expected) in enumerate(cases):
        evaluate(vm, index, args.split(), expected)
    print("160 menu routes matched their reference vectors", flush=True)


def numerical(vm):
    vm.send(b"c", HOME)
    rng = random.Random(617)
    errors = []

    def check(index, args, value):
        errors.append(evaluate(vm, index, args, value))

    for _ in range(25):
        a, b, c, d = [rng.randrange(-300, 301) / 100 for _ in range(4)]
        z, w = complex(a, b), complex(c, d)
        for index, value in enumerate((z + w, z - w, z * w, z / w), 50):
            check(index, [a, b, c, d], value)
        check(62, [a, b, c, d], z**w)
        for index, fn in [(61, cmath.sqrt), (63, cmath.exp), (64, cmath.log), (65, cmath.sin),
                          (66, cmath.cos), (67, cmath.tan), (68, cmath.sinh), (69, cmath.cosh)]:
            check(index, [a, b], fn(z))
        for index, fn in [(30, math.sin), (31, math.cos), (32, math.tan)]:
            check(index, [a * 100], fn(math.radians(a * 100)))
        check(23, [abs(b) + 1, c], (abs(b) + 1)**c)
        check(116, [a, 0, 1], NormalDist().cdf(a))
        check(42, [a], math.tanh(a))
        check(121, [a, b, c, d, 2], 12 * a + 4 * b + c)
    for index, args in [(13, [2, 0]), (21, [-1]), (25, [0]), (27, [2, 1]), (32, [90]), (33, [2]),
                        (53, [2, 3, 0, 0]), (57, [0, 0]), (64, [0, 0]), (71, [0, 1, 1]),
                        (81, [1, 2, 2, 4]), (91, [0, 0, 0]), (108, [2, 1, 4, 1, 6]), (110, [70]),
                        (112, [3, 4]), (116, [1, 0, 0]), (124, [1, 0, 0, 1, 2, 3]), (143, [102]),
                        (149, [1, 0])]:
        check(index, args, None)
    check(64, [-1, 0], complex(0, math.pi))
    check(61, [-4, 0], 2j)
    check(61, [3, -4], 2 - 1j)
    check(143, ["1" * 32], 4294967295)
    check(3, [8, 3], 2)
    check(13, [8, 3], 8 / 3)
    print(len(errors), "numerical and domain cases, max scaled error", f"{max(errors):.4g}", flush=True)
