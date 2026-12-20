"""Rebuild with build.py first. These checks boot copies and send real serial or PS/2 input."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import time

from build import OUT, ROOT, TARGETS, binary, require, verify_disk
from vm import BANNER, NO_WINDOW, guest
from scientific.checks import calculator, catalogue, numerical, wrong_replies

ROW = re.compile(rb"(?:[0-9A-F]{2} ){10}\n")


def row(vm):
    data = vm.recv()
    require(ROW.fullmatch(data), f"Invalid dispatcher row {data!r}")
    return bytes.fromhex(data.decode("ascii"))


def scheduler(vm):
    def until(key, matches):
        vm.send(key)
        rows = []
        for _ in range(30):
            rows.append(row(vm))
            if matches(rows[-1]):
                return rows
        raise RuntimeError(f"Unanswered key {key!r}")

    first = [row(vm) for _ in range(6)]
    require([r[1] for r in first] == [0, 1, 2] * 2 and
            first[-1][3:] == bytes([0, 0, 2, 3, 2, 0, 0]), "Initial scheduler state")
    failed = first + until(b"f", lambda r: r[2] != 0)
    bad = failed[-1]
    require(bad[1:3] == bytes([0, 32]) and bad[3:8] == failed[-2][3:8], "Dirty failure")
    after = [row(vm) for _ in range(8)]
    require(all(r[1] in (2, 3) and r[3:7] == bad[3:7] and r[8] == 1 for r in after)
            and (after[-1][7] - bad[7]) % 256 >= 2, "Heartbeat or quarantine")
    paused = until(b"p", lambda r: r[9] == 1)[-1]
    require(paused[1] == 3 and all(row(vm)[1:] == paused[1:] for _ in range(3)), "Pause")
    until(b"p", lambda r: r[9] == 0)
    until(b"r", lambda r: r[8] == 0 and r[1] == 0 and r[3] == 1)
    recovered = until(b"", lambda r: r[1] == 1 and r[3] == 0)[-1]
    require(recovered[5] == (bad[5] + 1) % 256 and
            recovered[6] == bad[6] ^ recovered[5], "Recovery")
    return recovered


def rollover(vm):
    tx = rx = hb = 0
    for i in range(780):
        job = i % 3
        if job == 0:
            tx = (tx + 1) % 256
        elif job == 1:
            rx ^= tx
        else:
            hb = (hb + 1) % 256
        expected = bytes([job, 0, int(job == 0), tx if job == 0 else 0, tx, rx, hb, 0, 0])
        require(row(vm)[1:] == expected, f"Rollover mismatch at {i}")


def controls(cfg, folder, disk, streams):
    def control(name):
        return (folder / "controls" / (name + ".img")).read_bytes()

    with guest(cfg, "masked", control("masked")) as vm:
        time.sleep(0.7)
        require(vm.pos == len(vm.trace) and vm.chunks.empty() and vm.proc.poll() is None,
                "Observed activity with IRQ0 masked")
    with guest(cfg, "dirty", control("dirty")) as vm:
        row(vm)
        vm.send(b"f", b"LEAK STOP 20 \n")
    with guest(cfg, "full", control("full")) as vm:
        require(vm.recv() == b"CLAIM STOP 25 \n", "Full slot admitted")

    for name in ("claim", "sum"):
        raw = streams[name]
        changed = disk.replace(raw, b"\xff" + raw[1:])
        with guest(cfg, "invalid-" + name, changed, banner=False) as vm:
            require(vm.recv() == b"NATIVE CHECK STOP\n", f"Malformed {name} admitted")

    # A valid but wrong Core increment must still fail the native comparison.
    source = streams["source"]
    one = bytes.fromhex("0101000001000000")
    require(source.count(one) == 1, "Source increment encoding")
    changed = disk.replace(source, source.replace(one, bytes.fromhex("0101000002000000")), 1)
    with guest(cfg, "wrong-increment", changed) as vm:
        require(vm.recv() == b"NATIVE SUM STOP\n", "Wrong producer result committed")

    policy = streams["policy"]
    for name, pos, value, message in (
        ("invalid-policy", 16, 255, b"POLICY STOP 09 \n"),
        ("empty-sink", -7, 7, b"CONTRACT STOP entries 00 \n"),
        ("full-source", -7, 8, b"CONTRACT STOP entries 01 \n"),
    ):
        changed = bytearray(policy)
        changed[pos] = value
        with guest(cfg, name, disk.replace(policy, changed)) as vm:
            if name == "full-source":
                require(row(vm)[1:] == bytes([0, 0, 1, 1, 1, 0, 0, 0, 0]), "Initial producer")
            require(vm.recv() == message, f"Unexpected {name} response")


def keyboard(cfg, disk, board, scientific):
    name = "keyboard-" + board
    with guest(cfg, name, disk, board, keyboard=True) as vm:
        def wait_for(marker):
            stop = time.monotonic() + 8
            while time.monotonic() < stop:
                transcript = (vm.path / "com1.txt").read_bytes()
                if marker in transcript:
                    return transcript
                time.sleep(.025)
            raise TimeoutError(name, marker)

        def press(keys):
            for key in keys:
                vm.qmp("send-key", keys=[{"type": "qcode", "data": key}], **{"hold-time": 25})
                time.sleep(.11)

        def frame(stage):
            capture = name + "-" + stage + ".png"
            vm.qmp("screendump", filename=capture, format="png")
            data = (vm.path / capture).read_bytes()
            require(data.startswith(b"\x89PNG\r\n\x1a\n"), "Missing VGA screenshot")
            (cfg.logs / capture).write_bytes(data)

        wait_for(BANNER)
        time.sleep(.65)
        registers = vm.qmp("human-monitor-command", **{"command-line": "info registers"})
        mapping = vm.qmp("human-monitor-command", **{"command-line": "info mem"})
        cr0 = re.search(r"CR0=([0-9A-Fa-f]+)", registers)
        require(cr0 and int(cr0[1], 16) & 0x10000 and "CS64" in registers, "Long mode and WP")
        require(re.search(r"0*8000-0*18000\s+0*10000\s+-r-", mapping), "Payload write protection")
        frame("trace")
        if scientific:
            press("c")
            wait_for(b"Esc task trace")
            frame("menu")
            press("012")
            wait_for(b"Input order")
            press(["left", "right", "delete", "ctrl_r", "shift", "6", "kp_enter", "7", "ret"])
            result = wait_for(b"Result = 42\n")
            require(b"?" not in result, "Stray extended scancode")
            frame("answer")
        else:
            press("h")
            wait_for(b"HALTED\n")


def test_variant(cfg, variant):
    folder = OUT / ("rook-" + variant)
    cfg.logs = folder / "logs"
    cfg.logs.mkdir(exist_ok=True)
    manifest = json.loads((folder / "sha256.json").read_text())
    for name, digest in manifest.items():
        require(sha256((folder / name).read_bytes()).hexdigest() == digest, "Changed " + name)
    disk = (folder / "Rook.img").read_bytes()
    streams = {p.stem: p.read_bytes() for p in folder.glob("*.emp")}
    for name in ("claim", "sum"):
        streams[name] = (ROOT / "native" / "x64" / "examples" / (name + ".bin")).read_bytes()
    verify_disk(disk, (folder / "payload.bin").read_bytes(), streams)
    scientific = variant == "scientific"
    for board in ("pc", "q35"):
        with guest(cfg, board, disk, board) as vm:
            before = scheduler(vm)
            if scientific:
                calculator(vm)
                require((row(vm)[7] - before[7]) % 256 >= 4, "Heartbeat stopped during calculator")
            vm.send(b"h", b"HALTED\n")
        keyboard(cfg, disk, board, scientific)
        print(variant, board, "boot, scheduler, serial, PS/2, VGA, halt passed", flush=True)
    controls(cfg, folder, disk, streams)
    with guest(cfg, "rollover", disk, fast=True) as vm:
        rollover(vm)
    print(variant, "fault controls and 780 scheduler turns passed", flush=True)
    if scientific:
        wrong_replies(cfg, disk, streams["exact"])
        if cfg.full:
            with guest(cfg, "catalogue", disk, fast=True) as vm:
                catalogue(vm)
            with guest(cfg, "numerical", disk, fast=True) as vm:
                numerical(vm)
    require((folder / "Rook.img").read_bytes() == disk, "Base image changed")
    print(variant, "verified", sha256(disk).hexdigest(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qemu", default=os.getenv("QEMU", "qemu-system-x86_64"))
    parser.add_argument("--fw", type=Path, help="Directory containing SeaBIOS and VGA ROMs")
    parser.add_argument("--full", action="store_true", help="Also run all menu and numerical vectors")
    cfg = parser.parse_args()
    cfg.qemu = binary(cfg.qemu)
    if cfg.fw:
        cfg.fw = cfg.fw.resolve(strict=True)
    print(subprocess.check_output([cfg.qemu, "--version"], creationflags=NO_WINDOW).decode().splitlines()[0])
    for variant in TARGETS:
        test_variant(cfg, variant)


if __name__ == "__main__":
    main()
