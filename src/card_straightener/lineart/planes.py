"""Flat areas that follow the lines: what the lines enclose is a plane, and similar colours within it become one."""

from __future__ import annotations

import heapq

import cv2
import numpy as np

from .flatten import shared_borders
from .lines import join

BRIDGE = 7.0  # px, half the width of a gap in the lines that an area does not leak through
CLOSED = (3.0, 1.5)  # px, the same for areas too narrow for that
SEED = 40  # px², a smaller one is a sliver between two lines, not an area
SAME_LINE = 11  # px, the subject's edge this close to a line is that line
SCRAP = 150  # px²; a smaller piece of colour within a plane always joins another one: mostly the seam along a line
APART = 0.4  # Lab difference that joins, per percent. At 100 not every colour does, as open outlines would leak (plan 48)
LIGHTNESS = 0.5  # weight of the lightness in it: shading joins before other colours do


def planes(lines: np.ndarray, subject: np.ndarray | None, px: float = 1.0) -> np.ndarray:
    """The number of the enclosed area per pixel, 0..n-1. The subject's edge closes its outline where no line runs.

    Flow:
      1. Add the subject's edge to the lines.
      2. A seed for each area: what is left at some distance from the lines, so gaps are closed. Areas
         too narrow for that get theirs at a smaller distance.
      3. Grow the seeds, all at the same speed, up to the lines; the pixels of the lines go to the
         nearest area. Not with cv2.watershed: it does not stop at the lines, and the borders lay some px beside them.
    """
    # 1. The lines.
    if subject is not None:
        edge = subject - cv2.erode(subject, np.ones((3, 3), np.uint8), borderValue=1)
        lines = join([lines, edge], SAME_LINE * px, 1)
    distance = cv2.distanceTransform(1 - lines, cv2.DIST_L2, 5) if lines.any() else np.full(lines.shape, 255, np.float32)

    # 2. Seeds.
    seeds, n = np.zeros(lines.shape, np.int32), 0
    for reach in (BRIDGE, *CLOSED):
        count, lab = cv2.connectedComponents((distance > reach * px).astype(np.uint8), connectivity=4)
        new = (np.bincount(lab.ravel(), minlength=count) >= SEED * px * px).astype(np.int32)
        new[lab[seeds > 0]] = 0
        new[0] = 0
        seeds += (np.cumsum(new) + n).astype(np.int32)[lab] * new[lab]
        n += int(new.sum())
    if n < 2:
        return np.zeros(lines.shape, np.int32)

    # 3. Areas. Steps along the axes do not slip through a diagonal line.
    grown, cross = seeds.astype(np.float32), cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))  # dilate takes no int32
    left, now = -1, 0
    while now != left:
        still_open = ((lines == 0) & (grown == 0)).astype(np.uint8)
        left, now = now, cv2.countNonZero(still_open)
        cv2.copyTo(cv2.dilate(grown, cross), still_open, grown)
    seeds = grown.astype(np.int32)
    _, nearest = cv2.distanceTransformWithLabels((seeds <= 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    known = seeds > 0
    table = np.zeros(int(nearest.max()) + 1, np.int32)
    table[nearest[known]] = seeds[known]
    return np.unique(table[nearest], return_inverse=True)[1].reshape(lines.shape).astype(np.int32)


def tinted(plane: np.ndarray) -> np.ndarray:
    """The planes in a colour each (BGR), to look at: hues far apart for numbers close together."""
    k = np.arange(int(plane.max()) + 1)
    hsv = np.stack([k * 111 % 180, 90 + k * 53 % 100, 190 + k * 37 % 60], 1).astype(np.uint8)
    return cv2.cvtColor(hsv[None], cv2.COLOR_HSV2BGR)[0][plane]


def follow(img: np.ndarray, areas: np.ndarray, flat: np.ndarray, plane: np.ndarray, percent: float, px: float = 1.0,
           lightness: float = LIGHTNESS) -> tuple[np.ndarray, np.ndarray]:
    """(area number per pixel, picture with one colour per area): `areas` cut at the borders of the
    planes, and within each plane neighbours joined, the most similar first. An area takes the
    colour of its largest part: a mean of quite different ones would be muddy. `lightness` is its weight in the difference.

    Flow:
      1. Cut the areas at the planes; size, colour and shared borders of the pieces.
      2. Join the closest pair again and again, up to the difference that `percent` allows.
      3. Follow the joins to the final area.
    """
    # 1. Pieces.
    code = plane.ravel().astype(np.int64) * (int(areas.max()) + 1) + areas.ravel()
    _, first, piece = np.unique(code, return_index=True, return_inverse=True)
    n = len(first)
    size = np.bincount(piece, minlength=n).astype(float)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).reshape(-1, 3)
    total = np.stack([np.bincount(piece, lab[:, c], n) * w for c, w in enumerate((lightness, 1, 1))], 1)
    of, piece = plane.ravel()[first], piece.reshape(areas.shape).astype(np.int32)
    near = [{b for b in border if of[a] == of[b]} for a, border in enumerate(shared_borders(piece, n))]

    # 2. Joins. An entry is outdated if one of its areas has changed since (`version`).
    version, target, largest, own = [0] * n, np.arange(n), np.arange(n), size.copy()

    def entry(a: int, b: int) -> tuple[float, int, int, int, int]:
        apart = float(np.linalg.norm(total[a] / size[a] - total[b] / size[b]))
        scrap = min(size[a], size[b]) < SCRAP * px * px
        return (apart - 1e3 if scrap else apart), a, b, version[a], version[b]

    heap = [entry(a, b) for a in range(n) for b in near[a] if a < b]
    heapq.heapify(heap)
    while heap:
        apart, a, b, va, vb = heapq.heappop(heap)
        if (va, vb) != (version[a], version[b]):
            continue
        if apart >= APART * percent:
            break
        if size[a] > size[b]:
            a, b = b, a
        target[a] = b
        size[b] += size[a]
        total[b] += total[a]
        if own[largest[a]] > own[largest[b]]:
            largest[b] = largest[a]
        version[a], version[b] = -1, version[b] + 1
        for c in near[a]:
            near[c].discard(a)
        near[b] |= near[a] - {b}
        near[a] = set()
        for c in near[b]:
            near[c].add(b)
            heapq.heappush(heap, entry(b, c))

    # 3. Areas.
    while not np.array_equal(target[target], target):
        target = target[target]
    color = flat.reshape(-1, 3)[first][largest[target]]
    return np.unique(target, return_inverse=True)[1][piece].astype(np.int32), color[piece]
