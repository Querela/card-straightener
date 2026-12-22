#!/usr/bin/env bash
# Plan 13, phase 5b (Track B): build recipes/opencv-python-headless (OpenCV 5.1, SIMD) for Pyodide
# 314.0.8 with pyodide-build and Emscripten 5.0.3. Output: dist/port-eval/pyodide-build/dist/*.whl.
# Memory-hungry: OPENCV_JOBS (default 2) parallel compile jobs.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
B=$ROOT/dist/port-eval/pyodide-build
if [ ! -x "$B/venv/bin/pyodide" ]; then
  uv venv -q --python 3.14 "$B/venv"
  uv pip install -q --python "$B/venv/bin/python" pyodide-build
fi
"$B/venv/bin/pyodide" xbuildenv install 314.0.8
EMSDK=$ROOT/dist/port-eval/emsdk
"$EMSDK/emsdk" install 5.0.3 >/dev/null
"$EMSDK/emsdk" activate 5.0.3 >/dev/null
# shellcheck disable=SC1091
source "$EMSDK/emsdk_env.sh" >/dev/null 2>&1
# NumPy headers from the numpy wheel of the Pyodide bundle (lab/port-eval/pyodide/build.py)
NP_WHL=$(ls "$ROOT"/dist/port-eval/pyodide/numpy-*.whl | head -1)
rm -rf "$B/numpy-headers" && mkdir -p "$B/numpy-headers"
unzip -q "$NP_WHL" 'numpy/_core/include/*' -d "$B/numpy-headers"
export OPENCV_NUMPY_INCLUDE="$B/numpy-headers/numpy/_core/include"
cd "$B"
export PATH="$B/venv/bin:$PATH"
pyodide build-recipes-no-deps opencv-python-headless --recipe-dir "$ROOT/lab/port-eval/pyodide/recipes" \
  --build-dir "$B/build" --skip-emscripten-install "$@" || { mv -f "$ROOT"/lab/port-eval/pyodide/recipes/*/build.log "$B/" 2>/dev/null; exit 1; }
mv -f "$ROOT"/lab/port-eval/pyodide/recipes/*/build.log "$B/" 2>/dev/null || true  # pyodide-build logs next to the recipe
mkdir -p "$B/dist"
cp "$B"/build/opencv-python-headless/build/opencv-python-headless-*/dist/*.whl "$B/dist/"  # fails (set -e) if the build made no wheel
ls -l "$B/dist"
