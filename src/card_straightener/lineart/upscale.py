"""Four times larger pictures with smooth outlines (Real-ESRGAN animevideov3), for small scans: 245 px wide
cards otherwise give lines that follow the pixels. It adds no detail."""

from __future__ import annotations

import cv2
import numpy as np

from .. import models

FACTOR = 4
TILE, OVERLAP = 256, 16  # px; the model has a fixed input size
WORTH = 2.0  # enlargement from which it is used by itself; larger scans hardly gain


def available() -> bool:
    return models.available("upscale")


def upscale(img: np.ndarray) -> np.ndarray:
    """In overlapping tiles. ModelFailed if the model cannot run."""
    h, w = img.shape[:2]
    p, step = OVERLAP, TILE - 2 * OVERLAP
    src = cv2.copyMakeBorder(img, p, p + TILE, p, p + TILE, cv2.BORDER_REPLICATE)
    out = np.zeros((h * FACTOR, w * FACTOR, 3), np.uint8)
    for y in range(0, h, step):
        for x in range(0, w, step):
            tile = src[y:y + TILE, x:x + TILE, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
            big = models.run("upscale", 0, tile)[0].transpose(1, 2, 0)[p * FACTOR:, p * FACTOR:, ::-1]
            hh, ww = min(step, h - y) * FACTOR, min(step, w - x) * FACTOR
            out[y * FACTOR:y * FACTOR + hh, x * FACTOR:x * FACTOR + ww] = np.clip(big[:hh, :ww] * 255 + 0.5, 0, 255)
    return out
