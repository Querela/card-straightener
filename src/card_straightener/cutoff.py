"""Cards that run out of the photo on one side (plan 59): the outline completed beyond the photo.

The edge search needs four sides, so for a card that is cut off it takes a line inside the card for the missing one. The
sign of a cut: the two sides beside the missing one run on to the photo's border, where those of a whole card end at a
corner. Three visible sides and the card's ratio then say where the fourth has to be; if the card looks like a known
design, its print says it more exactly.

Only small cuts are completed (`MOST`), and only on one side: with two sides missing, the ratio does not fix the outline.
"""

from __future__ import annotations

import dataclasses
import math

import cv2
import numpy as np

from . import prints
from .candidates import Candidate, complete_side, sample, score_quad
from .geometry import is_convex, quad_area
from .signals import EDGE_UNIT, Signals

MOST = 0.15  # share of the card that may be missing …
LEAST = 0.005  # … and has to, for a cut
REACH = 0.4  # how far the visible sides may still run on to the border, as a share of their length
RUNS_ON = 0.6  # edge support there, from which a side counts as running on
SIDE = 0.5  # edge support of each visible side
POOL = 60  # candidates whose sides are tried
STARTS = 6  # completed outlines that are kept …
MOVED = 3  # … and that are fitted to the print


def missing_share(quad: np.ndarray, size: tuple[int, int]) -> float:
    """Share of the outline's area outside a photo of `size` (w, h)."""
    w, h = size
    photo = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32)
    area = cv2.intersectConvexConvex(np.asarray(quad, np.float32), photo)[0]
    return 1 - float(area) / max(quad_area(np.asarray(quad, np.float64)), 1e-9)


def outside(quad: np.ndarray, side: int, size: tuple[int, int]) -> bool:
    """Whether `side` lies outside a photo of `size` (w, h), and a small share of the card with it."""
    x, y = quad[[side, (side + 1) % 4]].mean(0)
    return not (0 <= x < size[0] and 0 <= y < size[1]) and LEAST <= missing_share(quad, size) <= MOST


def _to_border(p: np.ndarray, d: np.ndarray, size: tuple[int, int]) -> float:
    """How far it is from `p` in direction `d` (unit) to the photo's border; 0 from outside."""
    t = math.inf
    for k in (0, 1):
        if abs(d[k]) > 1e-9:
            t = min(t, ((size[k] - 1 if d[k] > 0 else 0) - p[k]) / d[k])
    return max(0.0, float(t))


def runs_on(sig: Signals, p: np.ndarray, d: np.ndarray, length: float) -> float:
    """Edge support (0..1) of a line from `p` in direction `d`, within +-3 px, as in `candidates.score_quad`."""
    if length < 4:
        return 1.0
    n = np.array([d[1], -d[0]])
    pts = (p + np.linspace(0, length - 1, max(6, int(length / 4)))[:, None] * d)[:, None, :] + np.arange(-3, 4)[None, :, None] * n
    g = sample(sig.fields[..., :2], pts[..., 0], pts[..., 1])
    across, along = np.abs(g[..., 0] * n[0] + g[..., 1] * n[1]), np.abs(g[..., 0] * d[0] + g[..., 1] * d[1])
    return float(np.clip(np.where(across > along, across, 0).max(1) / EDGE_UNIT, 0, 1).mean())


def completed(quads: list[np.ndarray], sig: Signals) -> list[tuple[Candidate, int]]:
    """Outlines with one side placed beyond the photo, and which side, the best supported ones first.

    Flow, for each of `quads` (working coordinates) and each side:
      1. The sides beside it run on to the photo's border, which is not far.
      2. The side moved to where the card's ratio wants it lies outside the photo, by a small share of the card.
      3. The three visible sides are supported.
    """
    h, w = sig.mag.shape
    out: list[tuple[float, Candidate, int]] = []
    for q in quads[:POOL]:
        for side in range(4):
            # 1.
            ends = [(q[side], q[side] - q[(side + 3) % 4]), (q[(side + 1) % 4], q[(side + 1) % 4] - q[(side + 2) % 4])]
            lengths = [float(np.linalg.norm(d)) for _, d in ends]
            units = [d / max(n, 1e-9) for (_, d), n in zip(ends, lengths)]
            gaps = [_to_border(p, u, (w, h)) for (p, _), u in zip(ends, units)]
            if any(g > REACH * n for g, n in zip(gaps, lengths)):
                continue
            support = min(runs_on(sig, p, u, g) for (p, _), u, g in zip(ends, units, gaps))
            if support < RUNS_ON:
                continue

            # 2.
            new = complete_side(q, side, (w, h))
            if new is None or not is_convex(new) or not outside(new, side, (w, h)):
                continue

            # 3.
            c = score_quad(new, sig, "cut", completed=side)
            if c.terms["min_side"] >= SIDE:
                out.append((c.terms["edge"] * support * (0.5 + 0.5 * c.terms["bg_out"]), c, side))
    out.sort(key=lambda t: -t[0])
    kept: list[tuple[Candidate, int]] = []
    near = 0.01 * math.hypot(w, h)
    for _, c, side in out:
        if all(np.abs(c.quad - k.quad).max() > near for k, _ in kept):
            kept.append((c, side))
    return kept[:STARTS]


def best_completed(quads: list[np.ndarray], bgr: np.ndarray, sig: Signals) -> tuple[Candidate, int] | None:
    """The completed outline that the print speaks for most, moved to where it fits best, and its missing side; None: no sign
    of a cut. `bgr`: the working image.

    Flow:
      1. The outlines that look most like a design.
      2. Each with its missing side placed by the print, then with all sides moved: a visible side can be wrong as well, such
         as on a line behind a card whose colour is like the background's. If that brings the side back into the photo,
         nothing was cut off.
      3. Without a design that fits, the ratio alone places the side, for the best supported sides.
    """
    # 1.
    found = completed(quads, sig)
    if not found:
        return None
    found.sort(key=lambda f: -prints.similarity(bgr, f[0].quad, partly=True))

    # 2.
    moved = [(*prints.moved_to_print(bgr, prints.side_by_print(bgr, c.quad, side)[0], partly=True), c, side) for c, side in found[:MOVED]]
    size = (sig.mag.shape[1], sig.mag.shape[0])
    moved = [m for m in moved if outside(m[0], m[3], size)]
    if not moved:
        return None
    quad, fits, c, side = max(moved, key=lambda m: m[1])

    # 3.
    if fits < prints.LEAST:
        return completed(quads, sig)[0]
    return dataclasses.replace(c, quad=quad, terms=c.terms | {"print": fits}), side


__all__ = ["best_completed", "completed", "missing_share", "runs_on"]
