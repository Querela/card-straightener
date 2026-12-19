"""Optional learned edge detector (TEED, ONNX) for the occlusion's edge crossings.

Colour Canny also fires on holo sparkle, printed texture and noise. TEED (Soria et al., "Tiny
and Efficient Model for the Edge Detection Generalization", 2023) answers mostly on object
outlines, so a Canny edge counts only where TEED sees an edge too. The model's probabilities
are blurry and a few pixels wide: Canny keeps the position and the direction of the edge.
"""

from __future__ import annotations

import cv2
import numpy as np

from .models import is_installed, model_path

_SESSION = None
MEAN_BGR = (104.007, 116.669, 122.679)  # the model's input normalisation
PAD = 16  # context around each box (the model's receptive field is small)


def available() -> bool:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return is_installed("edges")


def _session():
    global _SESSION
    if _SESSION is None:
        import onnxruntime as ort

        so = ort.SessionOptions()
        so.log_severity_level = 3
        _SESSION = ort.InferenceSession(str(model_path("edges")), so, providers=["CPUExecutionProvider"])
    return _SESSION


def _run(bgr: np.ndarray) -> np.ndarray:
    h, w = bgr.shape[:2]
    hh, ww = (h + 7) // 8 * 8, (w + 7) // 8 * 8  # the input must be a multiple of 8
    p = cv2.copyMakeBorder(bgr, 0, hh - h, 0, ww - w, cv2.BORDER_REFLECT)
    x = (p.astype(np.float32) - MEAN_BGR).transpose(2, 0, 1)[None].astype(np.float32)
    sess = _session()
    return sess.run(None, {sess.get_inputs()[0].name: x})[0][0, 0, :h, :w]


def edge_probability(bgr: np.ndarray, boxes: list[tuple[int, int, int, int]] | None = None) -> np.ndarray:
    """TEED's edge probability, same size as the input; only inside `boxes` (x0, y0, x1, y1)
    when given (0 elsewhere), which saves time when only a band matters. The model's output
    never drops below about 0.44 (its sigmoid floor), so thresholds sit between 0.44 and 1."""
    h, w = bgr.shape[:2]
    if boxes is None:
        return _run(bgr)
    out = np.zeros((h, w), np.float32)
    for x0, y0, x1, y1 in boxes:
        a0, b0 = max(0, x0 - PAD), max(0, y0 - PAD)
        a1, b1 = min(w, x1 + PAD), min(h, y1 + PAD)
        if a1 - a0 < 8 or b1 - b0 < 8:
            continue
        p = _run(bgr[b0:b1, a0:a1])
        c0, d0, c1, d1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        out[d0:d1, c0:c1] = np.maximum(out[d0:d1, c0:c1], p[d0 - b0:d1 - b0, c0 - a0:c1 - a0])
    return out
