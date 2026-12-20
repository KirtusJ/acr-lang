"""Run the selected Rook guest on a temporary disk copy. No network adapter."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile

from build import OUT, TARGETS, binary, require
from vm import command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=TARGETS)
    parser.add_argument("--board", choices=("pc", "q35"), default="pc")
    parser.add_argument("--qemu", default=os.getenv("QEMU", "qemu-system-x86_64"))
    parser.add_argument("--fw", type=Path, help="SeaBIOS and VGA ROM directory")
    parser.add_argument("--serial", action="store_true", help="Use this terminal in place of VGA")
    cfg = parser.parse_args()
    folder = OUT / ("rook-" + cfg.variant)
    img = (folder / "Rook.img").read_bytes()
    expected = json.loads((folder / "sha256.json").read_text())["Rook.img"]
    require(sha256(img).hexdigest() == expected, "Image differs from build manifest")
    args = command(binary(cfg.qemu), cfg.fw.resolve(strict=True) if cfg.fw else None, cfg.board)
    # Keep the UART present for the guest's hardware polling loop.
    args += ["-display", "none", "-serial", "stdio"] if cfg.serial else ["-serial", "null"]
    if cfg.serial:
        print("Use Ctrl+C to end the emulator after H halts the guest.", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "boot.img").write_bytes(img)
        try:
            subprocess.run(args, cwd=tmp, check=True)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
