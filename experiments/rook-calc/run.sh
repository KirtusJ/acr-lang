#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec "${QEMU:-qemu-system-x86_64}" -machine pc,accel=tcg -cpu qemu64 -m 16M -smp 1 -nic none -monitor none -no-reboot -no-shutdown -display none -serial stdio -drive file="${1:-Rook.img}",format=raw,if=ide,snapshot=on
