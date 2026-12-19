#!/bin/sh
set -eu
as -I ../.. ../../engine/compact.s -o emperor.o
gcc -shared -fPIC -Wl,-z,noexecstack bridge.c emperor.o -o emperor.so
