#!/bin/sh
# Runs a script in the lab's environment, without network and without Cactus' telemetry.
# usage: lab/mirage-eval/run.sh lab/mirage-eval/infer.py ARGS   (from the repository root; setup: README.md)
set -e
base="$PWD/out/mirage"
CACTUS_LIB_PATH=$(find "$base/cache" -name libcactus.so | head -n 1)
CACTUS_MIRAGE_WEIGHTS=$(find "$base/cache" -name mirage.cact | head -n 1)
export CACTUS_LIB_PATH CACTUS_MIRAGE_WEIGHTS CACTUS_TELEMETRY=0 DO_NOT_TRACK=1
exec unshare -rn "$base/venv/bin/python" "$@"
