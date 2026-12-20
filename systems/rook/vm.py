"""Disposable, single-CPU QEMU guests. Serial and QMP use child pipes only."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time

from build import require

BANNER = b"IR JB ER FL MS TX RX HB QM PS\n"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def command(qemu, firmware, board):
    args = [qemu]
    if firmware:
        args.extend(["-L", firmware])
    return args + ["-machine", board + ",accel=tcg", "-cpu", "qemu64", "-m", "16M",
                   "-smp", "1", "-nic", "none", "-no-user-config", "-monitor", "none",
                   "-no-reboot", "-no-shutdown", "-drive", "file=boot.img,format=raw,if=ide,snapshot=on"]


class Console:
    def __init__(self, proc, name):
        self.proc = proc
        self.name = name
        self.trace = bytearray()
        self.pos = 0
        self.chunks = queue.Queue()
        self.reader = threading.Thread(target=self.collect, daemon=True)
        self.reader.start()

    def collect(self):
        while data := os.read(self.proc.stdout.fileno(), 4096):
            self.chunks.put(data)
        self.chunks.put(None)

    def recv(self, marker=b"\n", timeout=8):
        stop = time.monotonic() + timeout
        while (i := self.trace.find(marker, self.pos)) < 0:
            try:
                chunk = self.chunks.get(timeout=max(0, stop - time.monotonic()))
            except queue.Empty:
                raise TimeoutError(self.name, marker, self.trace[-300:]) from None
            require(chunk, f"{self.name} closed early {self.trace[-300:]!r}")
            self.trace.extend(chunk)
        start = self.pos
        self.pos = i + len(marker)
        return bytes(self.trace[start:self.pos])

    def send(self, data, marker=None):
        self.proc.stdin.write(data)
        self.proc.stdin.flush()
        if marker is not None:
            return self.recv(marker)

    def qmp(self, action, **args):
        self.send(json.dumps({"execute": action, "arguments": args}).encode() + b"\n")
        while True:
            message = json.loads(self.recv())
            if "event" not in message:
                require("return" in message, f"QMP error {message}")
                return message["return"]


@contextmanager
def guest(cfg, name, disk, board="pc", *, fast=False, keyboard=False, banner=True):
    args = command(cfg.qemu, cfg.fw, board) + ["-display", "none"]
    args += ["-serial", "file:com1.txt", "-qmp", "stdio"] if keyboard else ["-serial", "stdio"]
    if fast:
        args += ["-icount", "shift=4,sleep=off"]
    with tempfile.TemporaryDirectory(dir=cfg.logs) as tmp:
        path = Path(tmp)
        (path / "boot.img").write_bytes(disk)
        with (cfg.logs / (name + ".err")).open("wb") as err, subprocess.Popen(
                args, cwd=path, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=err, creationflags=NO_WINDOW) as proc:
            vm = Console(proc, name)
            vm.path = path
            try:
                if keyboard:
                    require("QMP" in json.loads(vm.recv()), "QMP greeting")
                    vm.qmp("qmp_capabilities")
                elif banner:
                    data = vm.recv(BANNER)
                    require(b"ROOK 02" in data and b"native claim + sum" in data, "Banner")
                yield vm
            finally:
                if proc.poll() is None:
                    proc.terminate()
                proc.wait(timeout=5)
                vm.reader.join(timeout=3)
                while not vm.chunks.empty():
                    vm.trace.extend(vm.chunks.get() or b"")
                if keyboard:
                    (cfg.logs / (name + ".qmp")).write_bytes(vm.trace)
                    if (path / "com1.txt").exists():
                        vm.trace = (path / "com1.txt").read_bytes()
                (cfg.logs / (name + ".txt")).write_bytes(vm.trace)
                require((path / "boot.img").read_bytes() == disk, "Guest wrote its base disk")
