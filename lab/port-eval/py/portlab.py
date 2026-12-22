"""Shared by the CPython baseline, the Pyodide entry and the fixture test (plan 13).

Runs the detection slice (signals + candidates) or the whole pipeline on pixels instead of a
path, and dumps comparable JSON. Every runtime calls the same functions here, so their
outputs can be compared key by key.
"""

from __future__ import annotations

import math
import time
from typing import Any

import cv2
import numpy as np

from card_straightener import pipeline
from card_straightener.candidates import Candidate, generate_candidates
from card_straightener.imageio import LoadedImage
from card_straightener.signals import Signals, compute_signals

DIGITS = 4  # rounding of floats in the dumps (parity is judged with tolerances anyway)
PROBES = 8  # probe grid PROBES x PROBES for per-pixel signals


def r(value: Any, digits: int = DIGITS) -> Any:
    """Round floats (also inside arrays and lists) for JSON."""
    if isinstance(value, np.ndarray):
        return np.round(value.astype(np.float64), digits).tolist()
    if isinstance(value, (list, tuple)):
        return [r(v, digits) for v in value]
    if isinstance(value, (float, np.floating)):
        return round(float(value), digits)
    if isinstance(value, (np.integer,)):
        return int(value)
    return value


def loaded_from_rgb(rgb: np.ndarray, work_size: int = 1024, name: str = "pixels") -> LoadedImage:
    """`imageio.load_image` without the file: RGB(A) pixels -> LoadedImage (same resize)."""
    alpha = rgb[..., 3].copy() if rgb.shape[2] == 4 else None
    bgr = cv2.cvtColor(np.ascontiguousarray(rgb[..., :3]), cv2.COLOR_RGB2BGR)
    h, w = bgr.shape[:2]
    scale = min(1.0, work_size / max(h, w))
    work = bgr if scale == 1.0 else cv2.resize(bgr, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    return LoadedImage(path=name, bgr=bgr, alpha=alpha, work=work, scale=scale)  # type: ignore[arg-type]


def process_pixels(rgb: np.ndarray, options: pipeline.Options | None = None, name: str = "pixels") -> pipeline.Result:
    """`pipeline.process` on pixels: the loader is swapped for the call."""
    opts = options or pipeline.Options()
    image = loaded_from_rgb(rgb, opts.work_size, name)
    original = pipeline.load_image
    pipeline.load_image = lambda path, work_size: image  # type: ignore[assignment]
    try:
        return pipeline.process(name, opts)
    finally:
        pipeline.load_image = original


def full_options() -> pipeline.Options:
    """Options for the comparison: no OCR layout, no depth (no onnxruntime in every runtime)."""
    return pipeline.Options(classify=False, depth=False)


def probe_points(w: int, h: int, n: int = PROBES) -> np.ndarray:
    xs = np.linspace(0.05 * w, 0.95 * w, n).astype(int)
    ys = np.linspace(0.05 * h, 0.95 * h, n).astype(int)
    return np.array([(x, y) for y in ys for x in xs])


def signals_json(sig: Signals) -> dict[str, Any]:
    """The slice's intermediate results: probes of the per-pixel fields, counts, segments, lines, contours."""
    h, w = sig.mag.shape
    pts = probe_points(w, h)
    px, py = pts[:, 0], pts[:, 1]
    return {
        "probes": pts.tolist(),
        "lab": r(sig.lab[py, px]),
        "gx": r(sig.gx[py, px]),
        "gy": r(sig.gy[py, px]),
        "mag": r(sig.mag[py, px]),
        "fg_prob": r(sig.fg_prob[py, px]),
        "mag_mean": r(float(sig.mag.mean())),
        "canny_count": int(np.count_nonzero(sig.canny)),
        "grabcut_count": int(np.count_nonzero(sig.grabcut)),
        "fg_count": int(np.count_nonzero(sig.fg_prob > 0.5)),
        "bg_centers": r(sig.bg_centers),
        "segments": r(sig.segments, 2),
        "lines": [{"line": r(m.line, 6), "p0": r(m.p0, 2), "p1": r(m.p1, 2), "support": r(m.support, 2),
                   "coverage": r(m.coverage, 2), "source": m.source} for m in sig.lines],
        "contours": [{"source": c["source"], "points": int(len(c["contour"])),
                      "area": r(float(cv2.contourArea(c["contour"].astype(np.float32))), 1), "hull": r(c["hull"].reshape(-1, 2), 2)}
                     for c in sig.contours],
    }


def candidate_json(c: Candidate) -> dict[str, Any]:
    return {"quad": r(c.quad, 3), "source": c.source, "score": r(c.score, 5),
            "terms": {k: r(v, 5) for k, v in c.terms.items()}, "side_support": r(c.side_support, 4)}


def run_slice(work_bgr: np.ndarray, top: int = 10) -> dict[str, Any]:
    """Signals + candidates on the working image; timings kept apart from the comparable data."""
    t0 = time.perf_counter()
    sig = compute_signals(work_bgr)
    t1 = time.perf_counter()
    cands = generate_candidates(sig)
    t2 = time.perf_counter()
    h, w = work_bgr.shape[:2]
    return {"size": [w, h], "diag": r(math.hypot(w, h)), "signals": signals_json(sig),
            "n_candidates": len(cands), "candidates": [candidate_json(c) for c in cands[:top]],
            "timings": {"signals": t1 - t0, "candidates": t2 - t1}}


def run_full(rgb: np.ndarray, name: str = "pixels") -> dict[str, Any]:
    """The whole pipeline on pixels; its manifest record (timings included)."""
    res = process_pixels(rgb, full_options(), name)
    out = res.to_json()
    out.pop("source", None)
    return out
