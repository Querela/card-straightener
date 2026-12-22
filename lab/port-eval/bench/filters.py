#!/usr/bin/env python3
"""Plan 13, phase 5b: the cv2 filters that make Pyodide slow (cvtColor, GaussianBlur, remap), timed
with the pipeline's typical sizes and parameters. Runs in CPython and, via bench/filters.mjs, in
Pyodide; filters.mjs times the same operations in opencv.js (with the copies in and out).

    uv run python lab/port-eval/bench/filters.py
"""

from __future__ import annotations

import json
import sys
import time

import cv2
import numpy as np


def cases() -> dict:
    rng = np.random.default_rng(0)
    src = rng.integers(0, 256, (1536, 2048, 3), np.uint8)
    src = cv2.GaussianBlur(src, (0, 0), 3)  # image-like, not white noise
    l_card = src[:1048, :750, 0].copy()
    lab_work = cv2.cvtColor(cv2.resize(src, (1024, 768)).astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)
    yy, xx = np.mgrid[0:1048, 0:750].astype(np.float32)
    mx = (200 + xx * 1.6 + 0.05 * yy).astype(np.float32)
    my = (100 + yy * 1.3 + 0.03 * xx).astype(np.float32)
    return {
        "cvtColor BGR2Lab u8 2048x1536": lambda: cv2.cvtColor(src, cv2.COLOR_BGR2Lab),
        "GaussianBlur u8x3 2048x1536 s1": lambda: cv2.GaussianBlur(src, (0, 0), 1.0),
        "GaussianBlur u8 750x1048 s94": lambda: cv2.GaussianBlur(l_card, (0, 0), 750 / 8),
        "GaussianBlur f32x3 1024x768 s1.5": lambda: cv2.GaussianBlur(lab_work, (0, 0), 1.5),
        "remap cubic u8x3 -> 750x1048": lambda: cv2.remap(src, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT),
    }


def main(repeat: int = 5) -> dict:
    out = {}
    for name, fn in cases().items():
        fn()
        ms = []
        for _ in range(repeat):
            t = time.perf_counter()
            fn()
            ms.append((time.perf_counter() - t) * 1e3)
        out[name] = round(sorted(ms)[len(ms) // 2], 1)
    runtime = "Pyodide" if sys.platform == "emscripten" else "CPython"
    print(json.dumps({"runtime": f"{runtime} {sys.version.split()[0]} OpenCV {cv2.__version__}", "ms": out}))
    return out


if __name__ == "__main__":
    main()
