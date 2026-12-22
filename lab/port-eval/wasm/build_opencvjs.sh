#!/usr/bin/env bash
# Plan 13: custom opencv.js builds (LSD bound, only the detection's functions), with and without SIMD.
# Needs dist/port-eval/opencv-src (OpenCV 5.1.0) and dist/port-eval/emsdk (emsdk 6.0.9, activated).
# Output: dist/port-eval/opencvjs-<variant>/bin/opencv.js (+ .wasm). make -j4: the full -j$(nproc) runs out of RAM here.
set -euo pipefail
LAB="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$LAB/../../dist/port-eval"
source "$DIST/emsdk/emsdk_env.sh" > /dev/null
cd "$DIST/opencv-src"
# OpenCV 5.1's binding template says `using namespace cv::segmentation;`, but with a whitelist
# without IntelligentScissors no header declares that namespace: declare it empty (idempotent).
grep -q "namespace segmentation {}" modules/js/src/core_bindings.cpp ||
  sed -i 's|^using namespace cv::segmentation;  // FIXIT|namespace cv { namespace segmentation {} }  // plan 13 patch\nusing namespace cv::segmentation;  // FIXIT|' modules/js/src/core_bindings.cpp
for variant in ${VARIANTS:-simd plain}; do
  out="$DIST/opencvjs-$variant"
  flags=(--build_wasm --disable_single_file --config "$LAB/wasm/opencv_js.slice.config.py" --config_only
         --cmake_option=-DBUILD_LIST=core,imgproc,geometry,js)
  [ "$variant" = simd ] && flags+=(--simd)
  start=$(date +%s)
  emcmake python3 platforms/js/build_js.py "$out" "${flags[@]}"
  (cd "$out" && make -j4 opencv.js)
  echo "$variant: $(( $(date +%s) - start )) s" | tee -a "$DIST/opencvjs-build-times.txt"
  ls -la "$out/bin/"
done
