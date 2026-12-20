#!/bin/sh
set -eu
cd "$(dirname "$0")"
unset PYTHONOPTIMIZE
mkdir -p replay
sh build.sh -DTEST_DIRTY_OUTPUT
mv Rook.img dirty.img
sh build.sh -DMASK_TIMER
mv Rook.img masked.img
sh build.sh
gcc -shared -fPIC -Wl,-z,noexecstack bridge.c emperor.o -o emperor.so
{
 "${QEMU:-qemu-system-x86_64}" --version
 gcc --version
 as --version
 wc -c boot.bin payload.bin *.emp Rook.img
 size rook.elf
 sha256sum Rook.img masked.img dirty.img *.emp
 (if [ ! -d engine ]; then cd ../..; fi; sha256sum engine/compact.s engine/run.s engine/blocks.inc engine/check.inc engine/predicates.inc)
 python3 checks.py
 python3 crosscheck.py
 python3 calc_checks.py
 python3 trials.py
 python3 calc_trials.py
 python3 catalog_test.py
 python3 numeric.py
} >replay/report.txt
cat replay/report.txt
