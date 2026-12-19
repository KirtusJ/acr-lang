#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 programs.py
python3 calculator.py
python3 catalog.py
as --32 boot.s -o boot.o
ld -m elf_i386 -Ttext 0x7c00 --oformat binary boot.o -o boot.bin
as start.s -o start.o
engine_root=../..
if [ -f engine/compact.s ]; then engine_root=.; fi
as -I "$engine_root" "$engine_root/engine/compact.s" -o emperor.o
gcc -c -Os -Wall -Wextra -Werror -fno-strict-aliasing -ffreestanding -mno-red-zone -mfpmath=387 -mno-sse -mno-sse2 -mno-mmx -fno-pie -fno-stack-protector -fno-asynchronous-unwind-tables \
 -DSEQUENCE_SIZE=$(wc -c <sequence.emp) -DNUMBER_SIZE=$(wc -c <number.emp) -DEXACT_SIZE=$(wc -c <exact.emp) -DGUIDE_SIZE=$(wc -c <guide.emp) -DPOLICY_SIZE=$(wc -c <policy.emp) -DSOURCE_SIZE=$(wc -c <source.emp) \
 -DSINK_SIZE=$(wc -c <sink.emp) -DBEACON_SIZE=$(wc -c <beacon.emp) \
 "$@" executive.c -o executive.o
ld -z noexecstack -T layout.ld start.o executive.o emperor.o -o rook.elf
objcopy -O binary rook.elf payload.bin
cat boot.bin payload.bin > Rook.img
test "$(wc -c <Rook.img)" -le 65536
truncate -s 65536 Rook.img
