#!/bin/sh
# Runs a script in the lab's environment, without network and without Cactus' telemetry, with at most 3 GB.
# usage: lab/tag-words/run.sh lab/tag-words/trial.py   (from the repository root; setup: README.md)
set -e
base="$PWD/out/tag-words"
CACTUS_LIB_PATH=$(find "$base/cache" -name libcactus.so | head -n 1)
CACTUS_NEEDLE_WEIGHTS=$(find "${HF_HOME:-$HOME/.cache/huggingface}/hub/models--Cactus-Compute--needle3" -name needle3.cact | head -n 1)
export CACTUS_LIB_PATH CACTUS_NEEDLE_WEIGHTS CACTUS_TELEMETRY=0 DO_NOT_TRACK=1
exec unshare -rn prlimit --as=3000000000 "$base/venv/bin/python" "$@"
