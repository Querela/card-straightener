"""Printed card layouts: where a flat card has its art and where it prints text.

    found = recognise(card)          # None: no known layout
    window = art_window(card)        # x0, y0, x1, y1 as shares of the card
    picture = cut(card, window)

The templates in layouts.npz are averages over the cards of one layout: the edges of its frame and
labels, which all its cards share. They were computed once by lab/layouts/ from the user's collection
of card images (English and Japanese, Base Set to Mega Evolution). The tools need only this file.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from . import CARD_H_MM, CARD_W_MM
from .layout import TextBox

DATA = Path(__file__).with_name("layouts.npz")
FULL_ART = (0.035, 0.03, 0.965, 0.97)  # the card without its border, for full art and unknown layouts
SIZE = (61, 84)  # width, height of an edge map
STRONG = 40.0  # step (0..255) from which an edge counts fully
SURE = 0.4  # similarity below which the layout is unknown (another game, a custom card)
CLOSE = 0.2  # layouts this much less similar than the best are compared by their window
CREDIBLE = 0.6  # support a window needs to be preferred over an equally similar full-art layout
INSETS = (0.0, 0.01, 0.02, 0.03)  # tried shares of the width: anniversary reprints put the old card into a new border
INSET_GAIN = 0.03  # similarity an inset has to gain, as nearly all cards have none
LARGEST_TEXT = 0.075  # share of the card height; larger lettering is part of the artwork
FRAMED = 0.9  # a window wider than this has no side lines (art over the frame)
LINE = 24.0  # step (0..255) of a frame line in `refine`
LONG = 0.8  # share of the side that has to be on the line
IN, OUT = 7, 14  # px of 672 that a side may move inwards and outwards
SMALL_TEXT = 0.03  # share of the card height, up to the names of attacks; such text may also stand next to a text zone
PRINTED = 0.15  # share of a layout's cards that print text at a place, from which it is a text zone


@dataclass(frozen=True)
class CardLayout:
    window: tuple[float, float, float, float] | None  # x0, y0, x1, y1 as shares of the card; None = full art
    text: np.ndarray  # share of the cards with text, per cell (rows x columns)
    similarity: float
    expected: tuple[float, float, float, float] | None = None  # the window as the layout has it, before it was moved to this card's lines
    inset: float = 0.0  # share of the width by which the layout is smaller than the card (reprints in a border)

    @property
    def kind(self) -> str:
        return "full art" if self.window is None else "art window"

    def prints(self, box: TextBox) -> bool:
        """Is this text line one the layout prints, rather than lettering in the artwork? Small text may
        be one row of cells off, as the attacks start at another height on every card."""
        if box.h > LARGEST_TEXT:
            return False
        zone = (self.text >= PRINTED).astype(np.uint8)
        if box.h <= SMALL_TEXT:
            zone = cv2.dilate(zone, np.ones((3, 1), np.uint8))
        rows, cols = zone.shape
        dx, dy = self.inset, self.inset * CARD_W_MM / CARD_H_MM
        sx, sy = cols / (1 - 2 * dx), rows / (1 - 2 * dy)
        x0, x1 = max(0, int((box.x - dx) * sx)), int(np.ceil((box.x + box.w - dx) * sx))
        y0, y1 = max(0, int((box.y - dy) * sy)), int(np.ceil((box.y + box.h - dy) * sy))
        cells = zone[y0:y1, x0:x1]
        return bool(cells.size) and float(cells.mean()) >= 0.5


def steps(img: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Horizontal and vertical step per pixel (0..255), of the colour channel where it is largest."""
    out = []
    for d in ((1, 0), (0, 1)):
        b, g, r = cv2.split(np.abs(cv2.Sobel(img, cv2.CV_32F, *d, ksize=3, scale=1 / 4)))
        out.append(cv2.max(cv2.max(b, g), r))  # about 20 times faster than .max(2)
    return out[0], out[1]


def edge_maps(card: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Strength (0..1) of the vertical and the horizontal edges, 244 x 336 px. Only the strength
    counts: colours differ per energy type."""
    img = cv2.GaussianBlur(cv2.resize(card, (244, 336), interpolation=cv2.INTER_AREA), (0, 0), 0.7)
    x, y = steps(img)
    return np.minimum(x / STRONG, 1), np.minimum(y / STRONG, 1)


def edge_vector(card: np.ndarray, maps: tuple[np.ndarray, np.ndarray] | None = None) -> np.ndarray:
    """The edge maps, small, centred and of unit length: the product of two vectors is their similarity."""
    v = np.concatenate([cv2.resize(cv2.dilate(e, np.ones((2, 2), np.uint8)), SIZE, interpolation=cv2.INTER_AREA).ravel()
                        for e in maps or edge_maps(card)])
    v -= v.mean()
    return v / max(float(np.linalg.norm(v)), 1e-6)


def window_support(maps: tuple[np.ndarray, np.ndarray], window: np.ndarray) -> float:
    """How much of the window's outline lies on edges of the card, 1 px of shift allowed (0..1): the
    mean over the sides, but the weakest side counts double."""
    x, y = maps
    h, w = x.shape
    x0, y0, x1, y1 = np.rint(window * (w, h, w, h)).astype(int)
    sides = [x[y0 + 8:y1 - 8, max(0, c - 2):c + 2].max(1) for c in (x0, x1)]
    sides += [y[max(0, r - 2):r + 2, x0 + 8:x1 - 8].max(0) for r in (y0, y1)]
    shares = [float((s > 0.4).mean()) for s in sides]
    return (sum(shares) + min(shares)) / 5


@lru_cache(maxsize=1)
def _templates() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(unit vectors, windows with NaN for full art, text zones)."""
    with np.load(DATA) as d:
        t = d["edges"].astype(np.float32)
        t -= t.mean(1, keepdims=True)
        return t / np.linalg.norm(t, axis=1, keepdims=True), d["windows"], d["text"].astype(np.float32) / 100


def refine(card: np.ndarray, window: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """Move each side of the window to the frame line of this very card: the innermost long line near the
    template's side. A side without such a line (art over the frame) stays."""
    w, h = 488, 672
    # Enlarging with INTER_AREA would repeat pixels, and an edge would jump by a pixel of the card.
    img = cv2.resize(card, (w, h), interpolation=cv2.INTER_AREA if card.shape[1] > w else cv2.INTER_CUBIC)
    x, y = steps(img)
    x0, y0, x1, y1 = (round(v * s) for v, s in zip(window, (w, h, w, h)))

    def side(edges: np.ndarray, at: int, outwards: int, a: int, b: int) -> float:
        """`edges` with the side along its rows. The first line from inside, at its steepest point: the
        soft edge of a line begins 2 to 3 px before the frame."""
        margin = (b - a) // 12  # rounded corners, art in the corner
        rows = [at + outwards * d for d in range(-IN, OUT + 1)]
        rows = [i for i in rows if 0 <= i < len(edges)]
        part = edges[rows, a + margin:b - margin]
        long = np.flatnonzero((part > LINE).mean(1) > LONG)
        if not len(long):
            return at
        strength = np.median(part, axis=1)
        k = int(long[0])
        while k + 1 < len(rows) and strength[k + 1] > strength[k]:
            k += 1

        # Between the rows: the centre of the peak. A row's middle is at + 0.5.
        near = strength[max(0, k - 1):k + 2]
        return float(np.average(rows[max(0, k - 1):k + 2], weights=near)) + 0.5
    top, bottom = side(y, y0, -1, x0, x1), side(y, y1, 1, x0, x1)
    left, right = side(x.T, x0, -1, round(top), round(bottom)), side(x.T, x1, 1, round(top), round(bottom))
    return left / w, top / h, right / w, bottom / h


def recognise(card: np.ndarray) -> CardLayout | None:
    """The layout of a card; None if it looks like none of them.

    Flow:
      1. Compare the card with all templates, also without its outer few percent: reprints of old cards
         have the old layout, a little smaller, inside a new border.
      2. Among the templates nearly as similar as the best one take the one whose window fits this card's
         own edges best; reprints and special sets mix features of several layouts.
      3. Move the window to the card's own frame lines and back to shares of the whole card.
    """
    # 1. The best inset.
    edges, windows, text = _templates()
    h, w = card.shape[:2]
    best, found = -1.0, None
    for inset in INSETS:
        d = round(inset * w)
        part = card[d:h - d, d:w - d]
        maps = edge_maps(part)
        similarity = edges @ edge_vector(part, maps)
        value = float(similarity.max()) - (INSET_GAIN if inset else 0)
        if value > best:
            best, found = value, (d, part, maps, similarity)
    assert found is not None
    d, part, maps, similarity = found
    if similarity.max() < SURE:
        return None

    # 2. The template. Full art has no window to test; it gets the support at which a window becomes credible.
    score = np.full(len(edges), -1.0)
    for k in np.flatnonzero(similarity > similarity.max() - CLOSE):
        x0, y0, x1, y1 = windows[k]
        framed = x1 - x0 < FRAMED and y1 < FRAMED  # not NaN, not a window that the art runs over
        score[k] = similarity[k] + CLOSE * (window_support(maps, windows[k]) if framed else CREDIBLE)
    k = int(score.argmax())
    if np.isnan(windows[k, 0]):
        return CardLayout(None, text[k], float(similarity[k]), inset=d / w)

    # 3. The window.
    a = windows[k].tolist()
    x0, y0, x1, y1 = refine(part, (a[0], a[1], a[2], a[3])) if a[2] - a[0] < FRAMED else a
    pw, ph = w - 2 * d, h - 2 * d
    def whole(x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
        return (x0 * pw + d) / w, (y0 * ph + d) / h, (x1 * pw + d) / w, (y1 * ph + d) / h

    return CardLayout(whole(x0, y0, x1, y1), text[k], float(similarity[k]), whole(a[0], a[1], a[2], a[3]), d / w)


def art_window(card: np.ndarray) -> tuple[float, float, float, float]:
    """The art of the card as shares of its width and height."""
    found = recognise(card)
    return (found and found.window) or FULL_ART


def cut(card: np.ndarray, window: tuple[float, float, float, float]) -> np.ndarray:
    h, w = card.shape[:2]
    x0, y0, x1, y1 = window
    return card[round(y0 * h):round(y1 * h), round(x0 * w):round(x1 * w)]
