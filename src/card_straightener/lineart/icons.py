"""Icons and labels printed on the art: stage, energy types, costs of the attacks, rule box, set symbol.
On full art cards they would be drawn like a part of the picture."""

from __future__ import annotations

import cv2
import numpy as np

from .. import CARD_H_MM, CARD_W_MM
from ..info import CardInfo

ROW = ("weakness", "resistance", "retreat")  # one bar, or three beside each other
FIELDS = (*ROW, "set", "number", "previous stage", "type", "stage", "evolves")  # besides the found icons
WIDTH = 600  # px of the card in which the costs are looked for
DISC = (12, 19)  # px of WIDTH, radius of a cost
COSTS = 0.42  # share of the attacks' width, from the left, in which they are printed
RIM = 14  # change of brightness (0..255) across the rim of a disc …
ROUND = 0.72  # … and on how much of it


def costs(card: np.ndarray, info: CardInfo) -> list[tuple[float, float, float]]:
    """The round energy costs beside the attacks: middle and radius, x and y as shares of the card, the radius of its width.

    Flow:
      1. Circles of the right size at the left of the attacks.
      2. Those with a rim nearly all around, and in one of the rows that start at the left: costs stand side by side.
    """
    if (f := info.fields.get("attacks")) is None:
        return []
    height = round(WIDTH * CARD_H_MM / CARD_W_MM)
    gray = cv2.cvtColor(cv2.resize(card[..., :3], (WIDTH, height), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)

    # 1. Circles.
    x0, y0 = max(0, round(f.x * WIDTH) - DISC[1]), max(0, round(f.y * height) - DISC[1])
    x1, y1 = round((f.x + COSTS * f.w) * WIDTH), round((f.y + f.h) * height) + DISC[1]
    part = cv2.GaussianBlur(gray[y0:y1, x0:x1], (0, 0), 1)
    circles = cv2.HoughCircles(part, cv2.HOUGH_GRADIENT, 1, 1.7 * DISC[0], param1=120, param2=16, minRadius=DISC[0], maxRadius=DISC[1])
    if circles is None:
        return []

    # 2. The clear ones.
    angles = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    found = []
    for x, y, r in circles.reshape(-1, 3):
        radii = np.array([[r - 2.5], [r + 2.5]])
        inner, outer = cv2.remap(part, (x + radii * np.cos(angles)).astype(np.float32), (y + radii * np.sin(angles)).astype(np.float32),
                                 cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        if (np.abs(outer - inner) > RIM).mean() >= ROUND:
            found.append((float(x + x0), float(y + y0), float(r)))
    rows: list[tuple[float, float, float]] = []
    for x, y, r in sorted(found):
        beside = any(abs(y - b) < 5 and 0 < x - a < 3.2 * DISC[1] for a, b, _ in rows)
        if x < f.x * WIDTH + 2.5 * DISC[1] or beside:
            rows.append((x, y, r))
    return [(x / WIDTH, y / height, r / WIDTH) for x, y, r in rows]


def names(info: CardInfo) -> list[str]:
    """What `mask` covers besides the costs, for people."""
    return [i.name for i in info.icons.values()] + [n for n in FIELDS if n in info.fields]


def mask(card: np.ndarray, info: CardInfo, shape: tuple[int, int], window: tuple[float, float, float, float]) -> np.ndarray:
    """What to fill (1) in a picture of `shape` (height, width) that shows `window` of the card."""
    h, w = shape
    x0, y0, x1, y1 = window
    sx, sy = w / (x1 - x0), h / (y1 - y0)
    out = np.zeros(shape, np.uint8)
    single = [*info.icons.values(), *(info.fields[n] for n in FIELDS if n in info.fields and n not in ROW)]
    boxes = [(f.x, f.y, f.x + f.w, f.y + f.h) for f in single]
    if row := [(f.x, f.y, f.x + f.w, f.y + f.h) for n in ROW if (f := info.fields.get(n))]:
        boxes.append((*np.min(row, axis=0)[:2], *np.max(row, axis=0)[2:]))
    for a, b, c, d in boxes:
        cv2.rectangle(out, (round((a - x0) * sx), round((b - y0) * sy)), (round((c - x0) * sx), round((d - y0) * sy)), 1, -1)
    for x, y, r in costs(card, info):
        cv2.circle(out, (round((x - x0) * sx), round((y - y0) * sy)), round(r * sx), 1, -1)
    return out
