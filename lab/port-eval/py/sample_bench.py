#!/usr/bin/env python3
"""Plan 14: micro-benchmark of candidates.sample and its variants, in CPython and in Pyodide.

The variants are written out here, so one run compares them side by side whatever the package's
current `sample` is:
  int64      plan 13's sample (int64 indices, float64 weights, clip per corner)
  intp       intp indices, each axis clipped once (bit-identical to int64)
  f32        intp + float32 weights and sum, float64 result (one cast at the end)
  f32-out    intp + float32 weights and sum, float32 result
  package    card_straightener.candidates.sample as installed

    uv run python lab/port-eval/py/sample_bench.py [--repeat 200]
    PYODIDE_BUNDLE=pyodide-cv51 node lab/port-eval/bench/pyodide-sample.mjs

Prints µs per call (median of the repeats) per case and variant, and the largest difference of
each variant from int64.
"""

from __future__ import annotations

import argparse
import platform
import statistics
import sys
import time

import numpy as np

from card_straightener.candidates import sample as package


def int64(img, xs, ys):
    h, w = img.shape[:2]
    xs = np.asarray(xs, np.float64)
    ys = np.asarray(ys, np.float64)
    x0 = np.floor(xs)
    y0 = np.floor(ys)
    fx, fy = xs - x0, ys - y0
    x0 = x0.astype(np.int64)
    y0 = y0.astype(np.int64)
    out = 0.0
    for dx, dy, wgt in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        xi, yi = x0 + dx, y0 + dy
        ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
        vals = img[np.clip(yi, 0, h - 1), np.clip(xi, 0, w - 1)]
        wgt = np.where(ok, wgt, 0.0)
        out = out + (vals * (wgt[..., None] if img.ndim == 3 else wgt))
    return out


def _axes(xs, ys, w, h, dtype):
    """Per axis: the two clipped neighbour indices and their weights (0 outside the image)."""
    xs = np.asarray(xs, np.float64)
    ys = np.asarray(ys, np.float64)
    x0, y0 = np.floor(xs), np.floor(ys)
    fx, fy = (xs - x0).astype(dtype), (ys - y0).astype(dtype)
    x0, y0 = x0.astype(np.intp), y0.astype(np.intp)
    zero = dtype(0)
    cols = [np.clip(x0, 0, w - 1), np.clip(x0 + 1, 0, w - 1)]
    rows = [np.clip(y0, 0, h - 1), np.clip(y0 + 1, 0, h - 1)]
    wx = [np.where((x0 >= 0) & (x0 < w), 1 - fx, zero), np.where((x0 >= -1) & (x0 < w - 1), fx, zero)]
    wy = [np.where((y0 >= 0) & (y0 < h), 1 - fy, zero), np.where((y0 >= -1) & (y0 < h - 1), fy, zero)]
    return cols, rows, wx, wy


def _gather(img, cols, rows, wx, wy):
    out = 0
    for j in (0, 1):
        for i in (0, 1):
            wgt = wx[i] * wy[j]
            out = out + img[rows[j], cols[i]] * (wgt[..., None] if img.ndim == 3 else wgt)
    return out


def intp(img, xs, ys):
    h, w = img.shape[:2]
    return _gather(img, *_axes(xs, ys, w, h, np.float64))


def f32(img, xs, ys):
    h, w = img.shape[:2]
    return _gather(img, *_axes(xs, ys, w, h, np.float32)).astype(np.float64)


def f32_out(img, xs, ys):
    h, w = img.shape[:2]
    return _gather(img, *_axes(xs, ys, w, h, np.float32))


VARIANTS = {"int64": int64, "intp": intp, "f32": f32, "f32-out": f32_out, "package": package}


def cases():
    rng = np.random.default_rng(0)
    h, w = 768, 1024
    for name, shape, n in (("field 2ch, 3000 pts", (h, w, 2), 3000), ("gray 1ch, 3000 pts", (h, w), 3000),
                           ("Lab 3ch, 400 pts", (h, w, 3), 400)):
        img = rng.normal(0, 50, shape).astype(np.float32)
        xs = rng.uniform(-3, w + 2, n)  # a few points outside, as near the photo's border
        ys = rng.uniform(-3, h + 2, n)
        yield name, img, xs, ys


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=200)
    args = ap.parse_args(argv)
    print(f"{platform.python_implementation()} {sys.version.split()[0]} {sys.platform}, numpy {np.__version__}, intp {np.dtype(np.intp)}")
    print("| case | " + " | ".join(VARIANTS) + " |")
    print("| --- |" + " ---: |" * len(VARIANTS))
    diffs = {}
    for name, img, xs, ys in cases():
        ref = int64(img, xs, ys)
        row = []
        for vname, fn in VARIANTS.items():
            got = fn(img, xs, ys)
            diffs[vname] = max(diffs.get(vname, 0.0), float(np.max(np.abs(got - ref))))
            for _ in range(5):
                fn(img, xs, ys)
            times = []
            for _ in range(args.repeat):
                t = time.perf_counter()
                fn(img, xs, ys)
                times.append(time.perf_counter() - t)
            row.append(f"{statistics.median(times) * 1e6:.0f}")
        print(f"| {name} | " + " | ".join(row) + " |")
    print("max |variant - int64|: " + ", ".join(f"{k} {v:.2e}" for k, v in diffs.items()))


if __name__ == "__main__":
    main()
