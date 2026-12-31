"""Optional monocular depth (Depth Anything V2 Small, ONNX): extra evidence for the outline.

A card stands out as a near plateau. Its silhouettes give candidates (signals.py), and a depth
step across a side counts in their score (candidates.py); the occlusion mask uses the map, too.
It also gives two measurements: whether the card region is planar (bent cards are not) and how
far the card stands out from its surroundings.
"""

from __future__ import annotations

import cv2
import numpy as np

from . import models

SHORT_SIDE = 392  # the model's input: short side in px (a multiple of 14)


def available() -> bool:
    return models.available("depth")


def depth_input(bgr: np.ndarray, short_side: int = SHORT_SIDE) -> np.ndarray:
    """The model's input for a BGR image: float32 NCHW, normalised, sides multiples of 14."""
    h, w = bgr.shape[:2]
    s = short_side / min(h, w)
    th, tw = max(14, round(h * s / 14) * 14), max(14, round(w * s / 14) * 14)
    rgb = cv2.cvtColor(cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
    x = (rgb.astype(np.float32) / 255.0 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    return x.transpose(2, 0, 1)[None].astype(np.float32)


def depth_from_output(pred: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """The model's output (1, H, W) -> relative inverse depth 0..1 (1 = near) at `size` (w, h)."""
    pred = np.asarray(pred, dtype=np.float32).reshape(np.asarray(pred).shape[-2:])
    lo, hi = np.percentile(pred, [1, 99])
    pred = np.clip((pred - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)
    return cv2.resize(pred, size, interpolation=cv2.INTER_LINEAR)


def estimate_depth(bgr: np.ndarray, short_side: int = SHORT_SIDE) -> np.ndarray:
    """Relative inverse depth normalised to 0..1 (1 = near), same size as the input.
    Raises `models.ModelFailed` if the model cannot run."""
    h, w = bgr.shape[:2]
    pred = models.run("depth", 0, depth_input(bgr, short_side))[0]
    return depth_from_output(pred, (w, h))


def depth_metrics(depth: np.ndarray, quad: np.ndarray) -> dict[str, float]:
    """Planarity of the card region and its depth contrast against a ring around it."""
    h, w = depth.shape
    inner = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(inner, np.round(quad).astype(np.int32), 255)
    k = max(3, int(0.04 * max(h, w)))
    ring = cv2.dilate(inner, np.ones((k, k), np.uint8)) & ~cv2.dilate(inner, np.ones((3, 3), np.uint8))
    eroded = cv2.erode(inner, np.ones((k // 2 + 1, k // 2 + 1), np.uint8))
    ys, xs = np.nonzero(eroded)
    if len(xs) < 50:
        return {}
    z = depth[ys, xs]
    a = np.column_stack([xs, ys, np.ones_like(xs)]).astype(np.float64)
    coef, *_ = np.linalg.lstsq(a, z, rcond=None)
    resid = z - a @ coef
    ring_vals = depth[ring > 0]
    return {
        "depth_plane_rms": float(np.sqrt(np.mean(resid ** 2))),
        "depth_card_mean": float(z.mean()),
        "depth_ring_mean": float(ring_vals.mean()) if ring_vals.size else float("nan"),
    }
