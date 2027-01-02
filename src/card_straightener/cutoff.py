"""Cards that run out of the photo on one side (plan 59): the outline completed beyond the photo.

The edge search needs four sides, so for a card that is cut off it takes a line inside the card for the missing one. The
sign of a cut: the two sides beside the missing one run on to the photo's border, where those of a whole card end at a
corner. Three visible sides and the card's ratio then say where the fourth has to be; if the card looks like a known
design, its print says it more exactly.

The three sides come from the outlines found so far (`completed`), and from all lines of the photo (`from_lines`, plan 60):
the outlines found are often all wrong, as they were searched with four sides.

Only small cuts are completed (`MOST`), and only on one side: with two sides missing, the ratio does not fix the outline.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from . import CARD_RATIO, prints
from .candidates import Candidate, complete_side, sample, score_quad
from .geometry import is_convex, overlap
from .signals import EDGE_UNIT, Signals

MOST = 0.15  # share of the card that may be missing …
LEAST = 0.005  # … and has to, for a cut
REACH = 0.4  # how far the visible sides may still run on to the border, as a share of their length
RUNS_ON = 0.6  # edge support there, from which a side counts as running on
SIDE = 0.5  # edge support of each visible side
POOL = 60  # candidates whose sides are tried
STARTS = 6  # completed outlines that are kept …
MOVED = 3  # … and that are fitted to the print
# Three lines of the photo as the visible sides (plan 60).
LINE = 0.02  # shortest line for the side opposite the cut, share of the photo's longer side: it can be weak (foto03: 11 % of the side)
LINE_BESIDE = 0.06  # … and for the sides beside the cut
LINE_REACH = 0.3  # how far these may end before the border, share of the longer side
BESIDE, OPPOSITE = 24, 80  # lines tried per side of the photo, the strongest ones
SHORT = (0.78, 1.05)  # the visible part's length, share of a whole card's, before the perspective is known
LINE_STARTS = 40  # of them, the best supported ones are completed and compared with the designs
LINE_RUNS_ON = 0.25  # edge support of the last part before the border; faded ones have 0.3 to 0.4, so the print decides
LINES_LEAST = 0.42  # similarity such an outline needs: whole cards that were taken for cut off reached 0.35
SAME_CARD = 0.5  # share of the smaller outline in the other, from which a start is about the same card


def missing_share(quad: np.ndarray, size: tuple[int, int]) -> float:
    """Share of the outline's area outside a photo of `size` (w, h)."""
    w, h = size
    photo = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float64)
    return 1 - overlap(quad, photo)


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


def _meet(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Intersections (n, 2) of the lines a[k] and b[k]; far away for parallel ones."""
    p = np.cross(a, b)
    return p[:, :2] / np.where(np.abs(p[:, 2:]) < 1e-9, 1e-9, p[:, 2:])


def _supports(sig: Signals, a: np.ndarray, b: np.ndarray, n: int = 24) -> np.ndarray:
    """Edge support (0..1) at `n` points of each segment from a[k] to b[k], as `runs_on` but for many at once."""
    d = (b - a) / np.maximum(np.linalg.norm(b - a, axis=1, keepdims=True), 1e-9)
    across = np.stack([d[:, 1], -d[:, 0]], axis=1)
    at = a[:, None] + (b - a)[:, None] * np.linspace(0.04, 0.99, n)[None, :, None]
    at = at[:, :, None] + np.arange(-2, 3)[None, None, :, None] * across[:, None, None]
    g = sample(sig.fields[..., :2], at[..., 0], at[..., 1])
    off, on = np.abs((g * across[:, None, None]).sum(-1)), np.abs((g * d[:, None, None]).sum(-1))
    return np.clip(np.where(off > on, off, 0).max(2) / EDGE_UNIT, 0, 1)


def line_quads_at_border(sig: Signals) -> tuple[np.ndarray, np.ndarray]:
    """Quads (n, 4, 2) of three lines and one side of the photo, where a card may be cut off, and which side that is.

    Flow, for each side of the photo:
      1. Lines that run towards it, and lines across.
      2. Two of the first and one of the second, which lies between them.
      3. The visible part has about the card's ratio, or is a little short.
    """
    h, w = sig.mag.shape
    longer = max(w, h)
    lines = [m for m in sig.lines if m.coverage > LINE * longer]
    none = np.zeros((0, 4, 2)), np.zeros(0, int)
    if len(lines) < 3:
        return none
    angle, line, cover = (np.array([getattr(m, k) for m in lines]) for k in ("angle", "line", "coverage"))
    p0, p1 = np.array([m.p0 for m in lines]), np.array([m.p1 for m in lines])
    middle = (p0 + p1) / 2
    border = np.array([[0, 1.0, 0], [1.0, 0, -(w - 1.0)], [0, 1.0, -(h - 1.0)], [1.0, 0, 0]])
    flat, upright = np.minimum(angle, 180 - angle) < 30, np.abs(angle - 90) < 30
    quads, sides = [], []
    for side, at in enumerate((0, w - 1, h - 1, 0)):
        # 1.
        level = side in (0, 2)
        to, along = (1, 0) if level else (0, 1)  # axis towards this side of the photo, and along it
        gap = np.minimum(np.abs(p0[:, to] - at), np.abs(p1[:, to] - at))
        beside = np.flatnonzero((upright if level else flat) & (gap < LINE_REACH * longer) & (cover > LINE_BESIDE * longer))[:BESIDE]
        opposite = np.flatnonzero(flat if level else upright)[:OPPOSITE]

        # 2.
        i, j, k = (x.ravel() for x in np.meshgrid(beside, beside, opposite, indexing="ij"))
        turn = np.abs(angle[i] - angle[j])
        ok = (middle[j, along] - middle[i, along] > 0.25 * min(w, h)) & (np.minimum(turn, 180 - turn) < 15)
        i, j, k = i[ok], j[ok], k[ok]
        if not len(i):
            continue
        by = {side: np.broadcast_to(border[side], (len(i), 3)), (side + 2) % 4: line[k], (3 if level else 0): line[i], (1 if level else 2): line[j]}
        q = np.stack([_meet(by[0], by[3]), _meet(by[0], by[1]), _meet(by[2], by[1]), _meet(by[2], by[3])], axis=1)
        ends = q[:, [(side + 2) % 4, (side + 3) % 4], along]
        ok = (middle[k, along] > ends.min(1) - 5) & (middle[k, along] < ends.max(1) + 5)

        # 3.
        e = np.roll(q, -1, axis=1) - q
        after = np.roll(e, -1, axis=1)
        ok &= (e[..., 0] * after[..., 1] - e[..., 1] * after[..., 0] > 0).all(1)  # convex
        n = np.linalg.norm(e, axis=2)
        ratio = (n[:, 0] + n[:, 2]) / np.maximum(n[:, 1] + n[:, 3], 1e-9) / CARD_RATIO
        part = 1 / np.maximum(ratio, 1e-9) if level else ratio
        ok &= (part > SHORT[0]) & (part < SHORT[1])
        quads.append(q[ok])
        sides.append(np.full(int(ok.sum()), side))
    return (np.concatenate(quads), np.concatenate(sides)) if quads else none


def from_lines(sig: Signals, near: np.ndarray) -> list[tuple[Candidate, int]]:
    """As `completed`, but from three lines of the photo: outlines of the card at `near` with one side placed beyond the
    photo, and which side.

    Flow:
      1. All quads of three lines and the photo's border, those whose three sides are best supported first. There are up
         to some thousand, so this is done for all at once.
      2. The best ones that differ and are about this card, completed by the card's ratio.
    """
    # 1.
    quads, sides = line_quads_at_border(sig)
    if not len(quads):
        return []
    rows = np.arange(len(quads))
    a, b, c, d = (quads[rows, (sides + k) % 4] for k in range(4))  # a, b: at the border
    one, across, other = _supports(sig, c, b), _supports(sig, c, d), _supports(sig, d, a)
    visible = np.stack([one.mean(1), across.mean(1), other.mean(1)], axis=1)
    last = np.minimum(one[:, -7:].mean(1), other[:, -7:].mean(1))
    order = np.argsort(-visible.mean(1) * visible.min(1), kind="stable")

    # 2.
    h, w = sig.mag.shape
    tried: list[np.ndarray] = []
    out = []
    for k in order[last[order] >= LINE_RUNS_ON][:600]:
        q, side = quads[k], int(sides[k])
        if tried and np.abs(np.array(tried) - q).max(axis=(1, 2)).min() < 0.006 * max(w, h):
            continue
        if max(overlap(q, near), overlap(near, q)) < SAME_CARD:
            continue
        tried.append(q)
        new = complete_side(q, side, (w, h))
        if new is not None and is_convex(new) and outside(new, side, (w, h)):
            card = score_quad(new, sig, "cut:lines", completed=side)
            if card.terms["min_side"] >= SIDE:
                out.append((card, side))
        if len(tried) >= LINE_STARTS:
            break
    return out


def _moved(found: list[tuple[Candidate, int]], bgr: np.ndarray, sig: Signals, most: int = MOVED) -> tuple[Candidate, int] | None:
    """The one of `found` that the print speaks for most, moved to where it fits best (`terms["print"]`), and its missing side.
    `most`: how many are moved, which takes about 0.7 s each.

    Flow:
      1. The outlines that look most like a design.
      2. Each with its missing side placed by the print, then with all sides moved: a visible side can be wrong as well, such
         as on a line behind a card whose colour is like the background's. If that brings the side back into the photo,
         nothing was cut off.
    """
    # 1.
    found = sorted(found, key=lambda f: -prints.similarity(bgr, f[0].quad, partly=True))

    # 2.
    moved = [(*prints.moved_to_print(bgr, prints.side_by_print(bgr, c.quad, side)[0], partly=True), c, side) for c, side in found[:most]]
    size = (sig.mag.shape[1], sig.mag.shape[0])
    moved = [m for m in moved if outside(m[0], m[3], size)]
    if not moved:
        return None
    quad, fits, c, side = max(moved, key=lambda m: m[1])
    return dataclasses.replace(c, quad=quad, terms=c.terms | {"print": fits}), side


def best_completed(quads: list[np.ndarray], bgr: np.ndarray, sig: Signals) -> tuple[Candidate, int] | None:
    """The completed one of the outlines found so far that the print speaks for most, and its missing side; None: no sign of
    a cut. `bgr`: the working image. Without a design that fits, the ratio alone places the side, for the best supported sides."""
    found = completed(quads, sig)
    best = _moved(found, bgr, sig) if found else None
    return found[0] if best is not None and best[0].terms["print"] < prints.LEAST else best


def best_from_lines(near: np.ndarray, bgr: np.ndarray, sig: Signals) -> tuple[Candidate, int] | None:
    """The same from three lines of the photo, for the card at `near`. Three lines are easily found where no card is, such as
    in a page around it, so only if the print fits clearly (`LINES_LEAST`)."""
    found = from_lines(sig, near)
    best = _moved(found, bgr, sig, most=1) if found else None
    return best if best is not None and best[0].terms["print"] >= LINES_LEAST else None


__all__ = ["best_completed", "best_from_lines", "completed", "from_lines", "missing_share", "runs_on"]
