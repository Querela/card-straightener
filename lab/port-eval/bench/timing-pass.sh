#!/usr/bin/env bash
# Plan 13: all timings in one sequential pass (run on an otherwise idle machine).
# Results: out/port-eval/results/*.jsonl, then: python3 lab/port-eval/bench/report.py
set -euo pipefail
cd "$(dirname "$0")/../../.."
R=${REPEAT:-3}
uv run python lab/port-eval/baseline.py --repeat "$R"                                      # CPython, latest OpenCV (5.1)
uv run --with opencv-python-headless==4.14.0.94 python lab/port-eval/baseline.py --repeat "$R" --variant cpython-cv414
uv run --with opencv-python-headless==4.11.0.86 python lab/port-eval/baseline.py --repeat "$R" --variant cpython-cv411
node lab/port-eval/bench/run.mjs pyodide --repeat "$R"
node lab/port-eval/bench/run.mjs pyodide --repeat "$R" --build pyodide-cv51                      # our OpenCV 5.1 (phase 5b)
node lab/port-eval/bench/run.mjs opencvjs --stage slice --repeat "$R"
node lab/port-eval/bench/run.mjs opencvjs --stage slice --repeat "$R" --kernel wasm
node lab/port-eval/bench/kernel.mjs --repeat 7
node lab/port-eval/bench/run.mjs opencvjs --stage slice --repeat "$R" --build opencvjs-plain
uv run --group e2e python lab/port-eval/bench/browser.py pyodide --stages slice,full --repeat "$R"
uv run --group e2e python lab/port-eval/bench/browser.py pyodide --stages slice,full --repeat "$R" --build pyodide-cv51
uv run --group e2e python lab/port-eval/bench/browser.py opencvjs --stages slice --repeat "$R"
uv run --group e2e python lab/port-eval/bench/browser.py opencvjs --stages slice --repeat "$R" --build opencvjs-plain
lab/port-eval/java/jep/run.sh "$R"                                                      # Java via JEP (full pipeline)
echo "timing pass done"
