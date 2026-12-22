#!/usr/bin/env bash
# Build recipes/opencv-python-headless (OpenCV 5.1, wasm SIMD) for Pyodide 314.0.8 with pyodide-build
# and Emscripten 5.0.3 (plan 13, phase 5b; moved here in plan 17). Output: dist/pyodide-build/dist/*.whl,
# which scripts/build_offline.py puts into the browser bundle. About 11 minutes with 2 jobs.
#   OPENCV_JOBS   parallel compile jobs (default: half the cores, at most 4; memory-hungry, ~1.5 GB each)
#   EMSDK_DIR     an emsdk checkout to use (default: dist/emsdk, cloned on the first run)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
B=$ROOT/dist/pyodide-build
HALF=$(( $(nproc) / 2 )); [ "$HALF" -lt 1 ] && HALF=1; [ "$HALF" -gt 4 ] && HALF=4
export OPENCV_JOBS=${OPENCV_JOBS:-$HALF}
if [ ! -x "$B/venv/bin/pyodide" ]; then
  uv venv -q --python 3.14 "$B/venv"
  uv pip install -q --python "$B/venv/bin/python" pyodide-build
fi
"$B/venv/bin/pyodide" xbuildenv install 314.0.8
EMSDK=${EMSDK_DIR:-$ROOT/dist/emsdk}
[ -x "$EMSDK/emsdk" ] || git clone -q --depth 1 https://github.com/emscripten-core/emsdk.git "$EMSDK"
"$EMSDK/emsdk" install 5.0.3 >/dev/null
"$EMSDK/emsdk" activate 5.0.3 >/dev/null
# shellcheck disable=SC1091
source "$EMSDK/emsdk_env.sh" >/dev/null 2>&1
# NumPy headers from NumPy's Pyodide wheel (the one the bundle ships)
NP_WHL=$(python3 "$ROOT/scripts/build_offline.py" --numpy-wheel | tail -1)
rm -rf "$B/numpy-headers" && mkdir -p "$B/numpy-headers"
unzip -q "$NP_WHL" 'numpy/_core/include/*' -d "$B/numpy-headers"
export OPENCV_NUMPY_INCLUDE="$B/numpy-headers/numpy/_core/include"
RECIPES=$ROOT/scripts/pyodide/recipes
cd "$B"
export PATH="$B/venv/bin:$PATH"
pyodide build-recipes-no-deps opencv-python-headless --recipe-dir "$RECIPES" \
  --build-dir "$B/build" --skip-emscripten-install "$@" || { mv -f "$RECIPES"/*/build.log "$B/" 2>/dev/null; exit 1; }
mv -f "$RECIPES"/*/build.log "$B/" 2>/dev/null || true  # pyodide-build logs next to the recipe
mkdir -p "$B/dist"
cp "$B"/build/opencv-python-headless/build/opencv-python-headless-*/dist/*.whl "$B/dist/"  # fails (set -e) if the build made no wheel
ls -l "$B/dist"
