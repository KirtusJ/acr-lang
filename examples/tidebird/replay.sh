#!/usr/bin/env bash
# Run from a trusted Linux x86-64 checkout. Builds the existing profile 1 target.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p out
gcc -c engine/extended.s -o out/acr1.o
gcc -c tools/sysv.s -o out/sysv.o
ld -shared -Bsymbolic -z noexecstack -o out/acr1.so out/sysv.o out/acr1.o
objcopy -O binary -j .text out/acr1.o out/extended.bin
sha256sum out/extended.bin
cd examples/tidebird
python3 verify.py
