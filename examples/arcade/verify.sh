#!/bin/sh
set -eu
unset PYTHONOPTIMIZE
sh build.sh
python3 native.py
python3 grid.py
python3 test.py
python3 pack.py
python3 server.py >/dev/null 2>&1 &
pid=$!
trap 'kill "$pid"' EXIT
sleep 0.4
kill -0 "$pid"
node replay.cjs
