"""Printed text on the art: found, and filled with the colours around it before anything is drawn.
Removing the lines of letters afterwards would leave crumbs and cut the drawing."""

from __future__ import annotations

import cv2
import numpy as np

from .. import CARD_H_MM, CARD_W_MM
from ..layout import TextBox
from .lines import ellipse

STROKE = 28  # lightness difference (0..255) of a letter to what is around it
COLOR_RANGE = 60  # Lab; wide enough for the soft edge of the letters
OUTLINE = 0.2  # width of the zone around a letter, as a share of the box height


def letters(art: np.ndarray, boxes: list[TextBox], window: tuple[float, float, float, float], halo: float) -> np.ndarray:
    """Pixels of printed letters (1), grown by `halo` px to cover their outline. `boxes` and `window`
    are shares of the card.

    Flow, per text line:
      1. Its box in the picture, with room on all sides, as the detector's boxes are tight.
      2. Thin strokes, separately lighter and darker than their surroundings; the stronger kind in
         the middle of the box is the text.
      3. Of those only the strokes in the text's colour: on a patterned background the pattern has
         strokes too, and filling them all would blank the whole box.
      4. Strokes of either kind right next to them: the printed outline of the letters.
    """
    x0, y0, x1, y1 = window
    h, w = art.shape[:2]
    lab = cv2.cvtColor(art, cv2.COLOR_BGR2LAB)
    out = np.zeros((h, w), np.uint8)
    for b in boxes:

        # 1. The box; `inner` is the detector's own box in it.
        px, py = 0.9 * b.h * CARD_H_MM / CARD_W_MM, 0.6 * b.h
        ax, ay = max(0, round((b.x - px - x0) / (x1 - x0) * w)), max(0, round((b.y - py - y0) / (y1 - y0) * h))
        bx, by = min(w, round((b.x + b.w + px - x0) / (x1 - x0) * w)), min(h, round((b.y + b.h + py - y0) / (y1 - y0) * h))
        if bx - ax < 8 or by - ay < 8:
            continue
        part = lab[ay:by, ax:bx]
        margin = (by - ay) // 4
        inner = np.zeros(part.shape[:2], bool)
        inner[margin:-margin, :] = True

        # 2. Light or dark strokes.
        k = ellipse(max(5, (by - ay) // 2 | 1))
        kinds = [cv2.morphologyEx(part[..., 0], op, k) for op in (cv2.MORPH_TOPHAT, cv2.MORPH_BLACKHAT)]
        strokes = max(kinds, key=lambda s: int(s[inner].sum(dtype=np.int64)))
        sure = (strokes >= max(STROKE, np.percentile(strokes[inner], 85))) & inner
        if not sure.any():
            continue

        # 3. The text's colour.
        color = np.median(part[sure], axis=0)
        near = np.linalg.norm(part.astype(np.float32) - color, axis=2) < COLOR_RANGE
        text = ((strokes > STROKE) & near).astype(np.uint8)

        # 4. Their outline.
        close = cv2.dilate(text, ellipse(max(3, OUTLINE * (by - ay))))
        out[ay:by, ax:bx] |= text | (close & (np.maximum(*kinds) > STROKE))
    return cv2.dilate(out, ellipse(halo))


def fill(img: np.ndarray, hole: np.ndarray) -> np.ndarray:
    """Fill the holes (1) from ever coarser averages of the known pixels. Compared with
    `photo.inpaint` (lab/lineart-eval): about as good, faster, and in the browser's OpenCV."""
    known = (1 - hole).astype(np.float32)[..., None]
    stack = [(img * known, known)]
    while min(stack[-1][0].shape[:2]) > 4:
        c, k = stack[-1]
        size = (max(1, c.shape[1] // 2), max(1, c.shape[0] // 2))
        stack.append((cv2.resize(c, size, interpolation=cv2.INTER_AREA), cv2.resize(k, size, interpolation=cv2.INTER_AREA)[..., None]))
    out = stack[-1][0] / np.maximum(stack[-1][1], 1e-6)

    # From coarse to fine: each level keeps what it knows, colours are already weighted by k.
    for c, k in reversed(stack[:-1]):
        out = c + cv2.resize(out, c.shape[1::-1], interpolation=cv2.INTER_LINEAR) * (1 - k)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)
