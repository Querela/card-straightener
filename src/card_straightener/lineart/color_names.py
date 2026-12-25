"""Names for the colours of the legend: a small list of our own, in everyday words."""

from __future__ import annotations

import cv2
import numpy as np

NAMES: dict[str, str] = {
    "white": "ffffff", "light grey": "d0d0d0", "grey": "9a9a9a", "dark grey": "5c5c5c", "black": "141414",
    "cream": "f6ecc9", "beige": "dcc8a0", "sand": "c8a870", "tan": "b08858", "light brown": "a87040", "brown": "7a4a24", "dark brown": "452a18", "rust": "a64420", "grey brown": "a88c78", "grey beige": "d8ccc0",
    "olive brown": "6e5a2c", "olive": "84842c", "dark olive": "4c4e20",
    "pale yellow": "faf0a0", "yellow": "f8dc28", "golden yellow": "eab420", "ochre": "c08c28",
    "apricot": "f8c898", "light orange": "f8b060", "orange": "f08420", "dark orange": "cc5c14",
    "salmon": "f09880", "coral": "ec6850", "light red": "d64838", "red": "d01c24", "dark red": "8c1c20", "wine red": "601828",
    "pale pink": "f8d4dc", "pink": "f090b0", "hot pink": "e04088", "dusty pink": "cc9cb4", "old rose": "b87880", "magenta": "b82878",
    "lilac": "ccb0dc", "light purple": "a884c8", "purple": "7c44a4", "dark purple": "482860", "plum": "643c58", "grey purple": "7c7090", "lilac grey": "a8a0b8",
    "lavender blue": "a4a8e0", "violet blue": "5850b4",
    "pale blue": "c4e0f4", "light blue": "88c0ec", "sky blue": "40a0e0", "blue": "2468c8", "dark blue": "1c3c88", "navy blue": "142048", "grey blue": "6c88a4", "slate grey": "485868",
    "pale turquoise": "a8e0dc", "turquoise": "30b8b4", "petrol": "146470",
    "mint green": "b0e4c0", "light green": "90d068", "yellow green": "b4cc38", "green": "38a03c", "dark green": "1c5c30", "fir green": "143828", "grey green": "84987c", "moss green": "54703c",
}


def _lab(bgr: np.ndarray) -> np.ndarray:
    """L* 0..100, a*, b* of n x 3 colours."""
    return cv2.cvtColor(bgr.reshape(1, -1, 3).astype(np.float32) / 255, cv2.COLOR_BGR2LAB)[0]


_KNOWN = list(NAMES)
_COLORS = _lab(np.array([[int(h[i:i + 2], 16) for i in (4, 2, 0)] for h in NAMES.values()]))
NEARLY = 7.0  # Lab difference that a name may be worse than the best one if that is taken


def names(palette: np.ndarray) -> list[str]:
    """The name of each colour (n x 3, BGR). Two colours get the same name only if no other fits."""
    distance = np.linalg.norm(_lab(palette)[:, None] - _COLORS[None], axis=2)
    out = [""] * len(palette)
    taken: set[int] = set()
    for i in np.argsort(distance.min(1), kind="stable").tolist():
        order = np.argsort(distance[i], kind="stable").tolist()
        free = [k for k in order if k not in taken and distance[i][k] <= distance[i][order[0]] + NEARLY]
        best = free[0] if free else order[0]
        taken.add(best)
        out[i] = _KNOWN[best]
    return out
