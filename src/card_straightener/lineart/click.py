"""The object at a marked point (SlimSAM): for cameos the subject models miss, for corrections of the
subject, and for things to take out of the picture, such as a stamp."""

from __future__ import annotations

import cv2
import numpy as np

from .. import models

SIDE = 1024
MEAN, STD = np.array([123.675, 116.28, 103.53]), np.array([58.395, 57.12, 57.375])
SIZES = ("small", "medium", "large")  # the model's three answers per point, ordered by area


def available() -> bool:
    return models.available("click")


def embed(img: np.ndarray) -> list[np.ndarray]:
    """The slow part, once per picture. ModelFailed if the model cannot run."""
    s = SIDE / max(img.shape[:2])
    small = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)[:SIDE, :SIDE]
    x = np.zeros((SIDE, SIDE, 3), np.float32)
    x[:small.shape[0], :small.shape[1]] = (small[..., ::-1] - MEAN) / STD
    return models.run_named("click", 0, {"pixel_values": x.transpose(2, 0, 1)[None]})


def object_at(embedding: list[np.ndarray], shape: tuple[int, int], x: float, y: float, size: str = "auto") -> np.ndarray:
    """Mask (0/1) in `shape` (height, width) of the object at x, y (shares of the picture); `auto`
    takes the answer the model trusts most."""
    h, w = shape
    s = SIDE / max(h, w)
    score, masks = models.run_named("click", 1, {
        "input_points": np.array([[[[x * w * s, y * h * s]]]], np.float32), "input_labels": np.ones((1, 1, 1), np.int64),
        "image_embeddings": embedding[0], "image_positional_embeddings": embedding[1]})[:2]
    found = masks[0, 0]
    order = np.argsort((found > 0).sum((1, 2)))
    best = int(score[0, 0].argmax()) if size == "auto" else int(order[SIZES.index(size)])
    whole = cv2.resize(found[best], (SIDE, SIDE), interpolation=cv2.INTER_LINEAR)
    part = whole[:max(1, round(h * s)), :max(1, round(w * s))]
    mask = (cv2.resize(part, (w, h), interpolation=cv2.INTER_LINEAR) > 0).astype(np.uint8)

    # Only the piece at the point: larger answers have specks all over the picture.
    n, lab = cv2.connectedComponents(mask, connectivity=4)
    at = lab[min(h - 1, int(y * h)), min(w - 1, int(x * w))]
    if at == 0:  # the point lies in a small gap of its object
        at = 1 + int(np.bincount(lab.ravel(), minlength=n)[1:].argmax()) if n > 1 else -1
    return (lab == at).astype(np.uint8)
