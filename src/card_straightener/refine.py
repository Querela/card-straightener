"""Sub-pixel refinement of a card quad on the full-resolution image.

For every side, points are sampled along the side (rounded-corner zones are skipped) and
the strongest across-edge gradient is searched along the side normal. A robust line fit
through those peaks gives the refined side; the four lines intersect at the refined
corners. The per-side samples also give:

* ``support``: fraction of samples with a clear edge (low = occluded or low contrast),
* ``rms``: residual of the straight-line fit,
* ``bend``: sagitta of a quadratic fit relative to the side length (curved/bent card).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import CORNER_RADIUS_RATIO
from .candidates import sample
from .geometry import (angle_diff, estimate_focal_and_ratio, fit_line_robust, line_angle, is_convex, line_through, quad_from_lines,
                       ratio_deviation, side_lengths)
from .signals import EDGE_UNIT, color_gradients, lab_float

SIDE_NAMES = ("top", "right", "bottom", "left")


@dataclass
class SideFit:
    name: str
    line: np.ndarray  # homogeneous line in original coordinates
    points: np.ndarray  # (K, 2) detected edge points (original coordinates)
    valid: np.ndarray  # (K,) a clear edge was found
    inlier: np.ndarray  # (K,) used by the robust fit
    t: np.ndarray  # (K,) position along the side, 0..1
    residual: np.ndarray  # (K,) signed distance to the fitted line, + = outward
    support: float = 0.0
    rms: float = 0.0
    bend: float = 0.0  # sagitta / side length, signed (+ = bulging outward)
    refined: bool = True
    rule: str = ""  # which peak selection won: max | outer | near


@dataclass
class Refinement:
    quad: np.ndarray
    sides: list[SideFit] = field(default_factory=list)
    initial: np.ndarray | None = None
    accepted: bool = True
    note: str = ""


class GradientField:
    """Colour gradients of an image, optionally computed on a downscaled copy."""

    def __init__(self, bgr: np.ndarray, max_side: int = 2400):
        h, w = bgr.shape[:2]
        self.scale = min(1.0, max_side / max(h, w))
        img = bgr if self.scale == 1.0 else cv2.resize(bgr, (round(w * self.scale), round(h * self.scale)),
                                                        interpolation=cv2.INTER_AREA)
        gx, gy, _ = color_gradients(lab_float(img), sigma=1.2)
        self.g = np.dstack([gx, gy]).astype(np.float32)
        self.shape = img.shape[:2]


def fit_side(field: GradientField, p: np.ndarray, q: np.ndarray, corner_zone: float,
             search: float, name: str, outward: float | None = None, max_turn: float = 90.0) -> SideFit:
    """Find edge points along one side (p -> q, clockwise) and fit a robust line.

    The normal search covers `search` px inwards and `outward` px (default: `search`)
    outwards, so a card border lying just outside an inner frame line can still be found.
    """
    s = field.scale
    p_s, q_s = p * s, q * s
    length = float(np.linalg.norm(q_s - p_s)) + 1e-9
    d = (q_s - p_s) / length
    n = np.array([d[1], -d[0]])  # outward normal
    k = int(np.clip(length / 3, 40, 240))
    t = np.linspace(corner_zone, 1 - corner_zone, k)
    base = p_s[None] + (t * length)[:, None] * d[None]
    half = max(3.0, search * s)
    out_half = max(3.0, (search if outward is None else outward) * s)
    offs = np.arange(-half, out_half + 0.5, 1.0)
    pts = base[:, None, :] + offs[None, :, None] * n[None, None, :]
    g = sample(field.g, pts[..., 0], pts[..., 1])
    across = np.abs(g[..., 0] * n[0] + g[..., 1] * n[1])
    along = np.abs(g[..., 0] * d[0] + g[..., 1] * d[1])
    val = across - 0.5 * along
    rows = np.arange(k)
    h, w = field.shape

    # Local maxima that are strong in absolute terms and relative to the row maximum.
    row_max = val.max(axis=1, keepdims=True)
    local = np.zeros_like(val, bool)
    local[:, 1:-1] = (val[:, 1:-1] >= val[:, :-2]) & (val[:, 1:-1] >= val[:, 2:])
    strong = local & (val > 0.4 * EDGE_UNIT) & (val >= 0.3 * row_max)
    any_strong = strong.any(axis=1)
    centre = np.abs(offs)[None, :]
    selections = {
        # strongest edge in the window
        "max": np.argmax(np.where(local, val, -np.inf), axis=1),
        # outermost strong edge: a card's true edge is its outer boundary, inner frame
        # lines (yellow border, art box) are often stronger
        "outer": np.where(strong, np.arange(len(offs))[None, :], -1).max(axis=1),
        # strong edge closest to the current estimate
        "near": np.argmin(np.where(strong, centre, np.inf), axis=1),
    }

    fits = {}
    for rule, idx in selections.items():
        idx = np.clip(idx, 0, len(offs) - 1)
        peak = val[rows, idx]
        # Parabolic sub-pixel interpolation of the peak position.
        left = val[rows, np.clip(idx - 1, 0, len(offs) - 1)]
        right = val[rows, np.clip(idx + 1, 0, len(offs) - 1)]
        denom = left - 2 * peak + right
        sub = np.where((idx > 0) & (idx < len(offs) - 1) & (denom < 0),
                       0.5 * (left - right) / np.where(denom == 0, -1, denom), 0)
        found = base + (offs[idx] + sub)[:, None] * n[None]
        inside = (found[:, 0] >= 0) & (found[:, 0] <= w - 1) & (found[:, 1] >= 0) & (found[:, 1] <= h - 1)
        valid = inside & any_strong & (peak > 0.4 * EDGE_UNIT) & (idx > 0) & (idx < len(offs) - 1)
        fits[rule] = _fit_points(name, found / s, valid, t, n, p, q, length / s, 1.0 / s)
        fits[rule].rule = rule
    # Discard hypotheses that rotate the side noticeably: candidate sides already follow real
    # edges, so a large angle change means a background line (window sill, table edge) won.
    ref_angle = line_angle(line_through(p, q))
    usable = {k: f for k, f in fits.items() if f.refined and angle_diff(line_angle(f.line), ref_angle) <= max_turn}
    usable = usable or fits
    # Most collinear hypothesis wins; the outermost one wins near-ties.
    best = max(usable.values(), key=lambda f: f.support)
    if "outer" in usable and usable["outer"].support >= best.support - 0.08:
        best = usable["outer"]
    return best


def _fit_points(name: str, points: np.ndarray, valid: np.ndarray, t: np.ndarray, n: np.ndarray,
                p: np.ndarray, q: np.ndarray, length: float, px: float) -> SideFit:
    """Robust line through the valid edge points plus support/rms/bend statistics."""
    k = len(points)
    side = SideFit(name, line_through(p, q), points, valid, np.zeros(k, bool), t, np.zeros(k))
    side.support = 0.0
    if valid.sum() < max(8, 0.2 * k):
        side.refined = False
        return side
    line, _ = fit_line_robust(points[valid])
    if line[:2] @ n < 0:  # orient so that positive distance points outward
        line = -line
    res = points @ line[:2] + line[2]
    sigma = 1.4826 * np.median(np.abs(res[valid]))
    tol = float(np.clip(2.5 * sigma, 1.5 * px, 4.0 * px))
    inlier = valid & (np.abs(res) < tol)
    side.line, side.residual, side.inlier = line, res, inlier
    side.support = float(inlier.mean())
    if inlier.sum() >= 6:
        r, tt = res[inlier], t[inlier]
        side.rms = float(np.sqrt(np.mean(r ** 2)))
        # Quadratic in t: the t^2 coefficient / 4 is the sagitta of the bulge over [0, 1].
        coef = np.polyfit(tt, r, 2)
        side.bend = float(-coef[0] / 4.0 / length)
    return side


def _ratio_dev(fits: list[SideFit], image_size: tuple[int, int]) -> float:
    quad = quad_from_lines(*(f.line for f in fits))
    if quad is None or not is_convex(quad):
        return float("inf")
    return abs(ratio_deviation(estimate_focal_and_ratio(quad, image_size)[1]))


def refine_quad(field: GradientField, quad: np.ndarray, image_size: tuple[int, int], passes: int = 2,
                ratio_ok: float = 0.015) -> Refinement:
    """Iteratively snap the quad's sides to the strongest nearby straight edges.

    The first pass searches further outwards than inwards (candidates often sit on an
    inner frame line). The card ratio referees that: if the result is clearly not 63:88,
    sides are swapped back to a symmetric-window fit where that restores the ratio
    (e.g. a top-loader or sleeve edge was taken for the card edge).
    """
    initial = np.asarray(quad, dtype=np.float64)
    cur = initial.copy()
    fits: list[SideFit] = []
    note = ""
    for it in range(passes):
        lens = side_lengths(cur)
        width = (lens[0] + lens[2]) / 2
        radius = CORNER_RADIUS_RATIO * width
        search = max(4.0, (0.02 if it == 0 else 0.007) * lens.max())
        outward = max(4.0, (0.06 if it == 0 else 0.007) * lens.max())
        zones = [float(np.clip(1.6 * radius / lens[i], 0.04, 0.2)) for i in range(4)]
        turn = 1.5 if it == 0 else 0.75
        fits = [fit_side(field, cur[i], cur[(i + 1) % 4], zones[i], search, SIDE_NAMES[i], outward, turn)
                for i in range(4)]
        if it == 0:
            dev = _ratio_dev(fits, image_size)
            if dev > ratio_ok:
                # Alternatives per side: a symmetric-window fit, and a tight fit on the candidate.
                alts = [[fit_side(field, cur[i], cur[(i + 1) % 4], zones[i], sr, SIDE_NAMES[i], None, turn)
                         for sr in (search, 3.0)] for i in range(4)]
                used = [False] * 4
                while dev > ratio_ok:  # greedy: take the swap that improves the ratio most
                    options = [(_ratio_dev(fits[:i] + [alt] + fits[i + 1:], image_size), i, k)
                               for i in range(4) if not used[i] for k, alt in enumerate(alts[i])
                               if alt.refined and alt.support > 0.5]
                    if not options or min(options)[0] >= dev - 0.005:
                        break
                    dev, i, k = min(options)
                    fits[i], used[i] = alts[i][k], True
                    note += f"{SIDE_NAMES[i]} kept near the candidate (ratio); "
        new = quad_from_lines(*(f.line for f in fits))
        if new is None or not is_convex(new):
            return Refinement(cur, fits, initial, False, "refined sides do not form a convex quad")
        cur = new
    moved = float(np.abs(cur - initial).max())
    diag = float(np.linalg.norm(initial[2] - initial[0]))
    if moved > 0.06 * diag:
        return Refinement(initial, fits, initial, False, f"refinement moved corners by {moved:.0f}px")
    return Refinement(cur, fits, initial, True, note.strip())
