"""Optional card finder: a small network that finds the cards in a photo and their corners (QuadDet, ONNX).

The network (1.4M parameters, by the CardCorpus authors, Apache-2.0) was trained on synthetic scenes and real photos. It
knows what a card looks like, so it is not misled by frames, sleeves and neighbours as the edge search is, but it places
the corners only to about 1 % of the card's diagonal. So its outlines are a start: the refinement still moves the sides
onto the edges of the photo (`cards.with_found`, `pipeline.finish`). See lab/training/README.md for the measurements.

The network looks at the photo in cells of 4 x 4 px. For each cell it says how likely the middle of a card is there, how
large that card is and where its four corners are; a second map marks card corners directly, and is more exact.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from . import models
from .geometry import order_corners

CELL = 4  # px
SIDE = 1024  # px, the long side of the photo for the network; 1280, as its authors use it, is not better on our photos
MULTIPLE = 32  # the sides of the input are multiples of it, filled up with grey
LEAST = 0.2  # score of a card, as in the settings of its authors
CORNER_LEAST = 0.1  # score of a corner
SNAP = 0.08  # a corner moves to a marked one at most this far, as a share of the card's size
COVERED = 0.75  # a card lying in another one by this share is its art window, not a card


@dataclass(frozen=True)
class Found:
    quad: np.ndarray  # TL TR BR BL in the pixels of the picture given
    score: float  # 0..1


def available() -> bool:
    return models.available("finder")


def finder_input(bgr: np.ndarray, side: int = SIDE) -> np.ndarray:
    """The network's input for a BGR picture: float32 NCHW, RGB 0..1, the picture at the upper left."""
    h, w = bgr.shape[:2]
    f = side / max(h, w)
    tw, th = round(w * f), round(h * f)
    small = cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((-(-th // MULTIPLE) * MULTIPLE, -(-tw // MULTIPLE) * MULTIPLE, 3), 114, np.uint8)
    canvas[:th, :tw] = small[..., ::-1]
    return canvas.transpose(2, 0, 1)[None].astype(np.float32) / 255


def found_from_output(cells: np.ndarray, size: tuple[int, int], side: int = SIDE) -> list[Found]:
    """The network's output (1, 15, h, w) -> the cards in a picture of `size` (w, h), the most certain first.

    Flow:
      1. The marked corners: their score, and where in their cell they are.
      2. Per cell that is the middle of a card: the four corners, each moved to the best marked corner close to it.
      3. Leave out what lies inside a more certain card, such as its art window.
    """
    # 1. Channels: 0 middle of a card, 1-2 its place in the cell, 3 log of the size, 4-11 corners, 12 corner, 13-14 its place.
    out = np.asarray(cells, np.float64).reshape(np.shape(cells)[-3:])
    rows, cols = np.nonzero(out[12] > CORNER_LEAST)
    marked = np.stack([cols + 0.5 + out[13, rows, cols], rows + 0.5 + out[14, rows, cols]], 1) * CELL
    certain = out[12, rows, cols]

    # 2.
    found = []
    rows, cols = np.nonzero(out[0] > LEAST)
    for r, c in sorted(zip(rows, cols), key=lambda at: -out[0, at[0], at[1]]):
        v = out[:, r, c]
        extent = float(np.exp(np.clip(v[3], -4, 8))) * CELL
        quad = (np.array([c, r]) + 0.5 + v[1:3]) * CELL + v[4:12].reshape(4, 2) * extent
        for k in range(4):
            near = np.nonzero(np.linalg.norm(marked - quad[k], axis=1) <= SNAP * extent)[0]
            if len(near):
                quad[k] = marked[near[np.argmax(certain[near])]]
        found.append((float(out[0, r, c]), quad))

    # 3.
    kept: list[Found] = []
    for score, quad in found:
        if all(_inside(quad, k.quad) < COVERED for k in kept):
            kept.append(Found(order_corners(quad), score))
    f = max(size) / side
    return [Found(k.quad * f, k.score) for k in kept]


def _inside(quad: np.ndarray, other: np.ndarray) -> float:
    """The share of `quad` that lies in `other`; both drawn small, as nearly equal quads upset OpenCV's exact way."""
    low = np.minimum(quad.min(0), other.min(0))
    f = 200 / max(1e-6, float((np.maximum(quad.max(0), other.max(0)) - low).max()))
    masks = []
    for q in (quad, other):
        m = np.zeros((202, 202), np.uint8)
        cv2.fillPoly(m, [np.round((q - low) * f).astype(np.int32)], 1)
        masks.append(m)
    return float((masks[0] & masks[1]).sum() / max(1, masks[0].sum()))


def find(bgr: np.ndarray) -> list[Found]:
    """The cards in a picture. Raises `models.ModelFailed` if the network cannot run."""
    h, w = bgr.shape[:2]
    return found_from_output(models.run("finder", 0, finder_input(bgr)), (w, h))


__all__ = ["Found", "available", "find", "finder_input", "found_from_output"]
