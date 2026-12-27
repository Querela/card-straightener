"""The printed border of a flat card: yellow, silver, gold … and how wide it is.

    border = recognise(card)        # None: no border known, e.g. the art runs to the edge

`borders.npz` holds colour profiles: the colour of the outermost strip at 12 places of each side. A
profile and not one colour, because a silver border is printed as a gradient, by about 30 of 255 levels along a
side, the same on every card. They were made by lab/borders from the user's collection of card images; the
collection is not needed here.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cv2
import numpy as np

DATA = Path(__file__).with_name("borders.npz")
SIZE = (244, 336)  # width, height at which cards are compared
PLACES = 12  # per side
CORNER = 0.08  # share of a side left out at both ends, for the rounded corners
STRIP = (2, 4)  # px from the edge: the outermost pixels are often soft or cut
OUTER = (1, 3)  # tried as well, for thin borders that are cut off
DEEPEST = 20  # px up to which the width is measured
NEAR = 14.0  # largest difference (Lab, 0..255 per channel) that counts as the same colour
LIGHTER = 8.0  # by which a whole border may be lighter or darker: another scan or print
SURE = 0.7  # share of the places that have to agree
CLOSED = 0.95  # from which nothing runs over the border


@dataclass(frozen=True)
class Border:
    kind: str  # yellow, silver …
    width: float  # share of the card's width, the median around the card
    similarity: float  # share of the places that agree with the known profile (SURE..1)
    color: tuple[int, int, int]  # median colour on this card, BGR

    @property
    def closed(self) -> bool:
        """Goes all around the card; else the art runs over a part of it."""
        return self.similarity >= CLOSED


def sides(card: np.ndarray) -> np.ndarray:
    """Lab colours per side (top, right, bottom, left), place along the side, and px from the edge: the
    median over the place's width. Along the side always from left to right or from top to bottom."""
    lab = cv2.cvtColor(cv2.resize(card, SIZE, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2LAB)
    out = np.zeros((4, PLACES, DEEPEST, 3), np.float32)
    for s, part in enumerate((lab, lab[:, ::-1].transpose(1, 0, 2), lab[::-1], lab.transpose(1, 0, 2))):
        cell = round((1 - 2 * CORNER) * part.shape[1] / PLACES)
        first = (part.shape[1] - PLACES * cell) // 2
        cells = part[:DEEPEST, first:first + PLACES * cell].reshape(DEEPEST, PLACES, cell, 3)
        out[s] = np.median(cells, axis=2).transpose(1, 0, 2)
    return out


def profile(around: np.ndarray, strip: tuple[int, int] = STRIP) -> np.ndarray:
    """The colours of the outermost strip, one row per place (48 x 3), from `sides`."""
    return around[:, :, strip[0]:strip[1]].mean(2).reshape(-1, 3)


def differences(colors: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Per known profile (n x 48 x 3) and place: the largest difference of the three channels, after the whole
    border was made up to LIGHTER lighter or darker."""
    off = colors - known
    lighter = np.clip(np.median(off[..., 0], axis=-1), -LIGHTER, LIGHTER)
    off[..., 0] -= lighter[..., None]
    return np.abs(off).max(-1)


def agreement(colors: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Share of the places where a card has the colour of each known profile."""
    return (differences(colors, known) < NEAR).mean(-1)


def width(around: np.ndarray, strip: tuple[int, int] = STRIP) -> float:
    """Where the border ends, as a share of the card's width: per place the first pixel with another colour than
    the outermost strip, then the median, so that text or art over a part of the border does not count."""
    off = np.abs(around - around[:, :, strip[0]:strip[1]].mean(2, keepdims=True)).max(3)[:, :, strip[1]:] >= NEAR
    ends = np.where(off.any(2), off.argmax(2) + strip[1], DEEPEST)
    return float(np.median(ends)) / SIZE[0]


@cache
def known() -> tuple[list[str], np.ndarray]:
    """(kind, profile) of every known border; a kind may have several."""
    with np.load(DATA) as d:
        return [str(k) for k in d["kinds"]], d["profiles"].astype(np.float32)


def recognise(card: np.ndarray) -> Border | None:
    return find(sides(card))


def find(around: np.ndarray) -> Border | None:
    """The border from the colours of `sides`."""
    kinds, profiles = known()
    for strip in (STRIP, OUTER):
        colors = profile(around, strip)
        off = differences(colors, profiles)
        alike = (off < NEAR).mean(-1)
        k = int(np.lexsort((off.mean(-1), -alike))[0])  # equally good: the closest
        if alike[k] >= SURE:
            middle = np.median(colors, axis=0).round().astype(np.uint8)
            b, g, r = cv2.cvtColor(middle[None, None], cv2.COLOR_LAB2BGR)[0, 0].tolist()
            return Border(kinds[k], width(around, strip), float(alike[k]), (b, g, r))
    return None
