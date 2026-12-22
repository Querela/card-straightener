#!/usr/bin/env bash
# Plan 13: build the kernel twice, scalar and with wasm SIMD (simd128), into dist/port-eval/bgprob/.
set -euo pipefail
cd "$(dirname "$0")"
OUT=../../../../dist/port-eval/bgprob
mkdir -p "$OUT"
cargo build --release --target wasm32-unknown-unknown --target-dir "$OUT/target"
cp "$OUT/target/wasm32-unknown-unknown/release/bgprob.wasm" "$OUT/bgprob.wasm"
RUSTFLAGS="-C target-feature=+simd128" cargo build --release --target wasm32-unknown-unknown --target-dir "$OUT/target-simd"
cp "$OUT/target-simd/wasm32-unknown-unknown/release/bgprob.wasm" "$OUT/bgprob-simd.wasm"
ls -l "$OUT"/*.wasm
