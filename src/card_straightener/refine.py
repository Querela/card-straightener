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
    # When the ratio referee swapped sides: the same refinement without the swaps. The border
    # snap (pipeline) can explain a wrong ratio better (sides on the inner border line), and
    # then this one is used instead.
    alternative: "Refinement | None" = None


class GradientField:
    """Colour gradients of an image, optionally computed on a downscaled copy."""

    def __init__(self, bgr: np.ndarray, max_side: int = 2400):
        h, w = bgr.shape[:2]
        self.scale = min(1.0, max_side / max(h, w))
        img = bgr if self.scale == 1.0 else cv2.resize(bgr, (round(w * self.scale), round(h * self.scale)),
                                                        interpolation=cv2.INTER_AREA)
        gx, gy, _ = color_gradients(lab_float(img), sigma=1.2)
        # (H, W, 2) gradient vectors; sample at original coordinates * scale.
        self.g = np.dstack([gx, gy]).astype(np.float32)
        self.shape = img.shape[:2]


def normal_profile(field: GradientField, base: np.ndarray, n: np.ndarray, inward: float, outward: float
                   ) -> tuple[np.ndarray, np.ndarray]:
    """Edge strength across the edge, sampled along the normal of each base point.

    `base` (K, 2) and `n` ((2,) or (K, 2), unit outward normals) are in field coordinates;
    the search covers `inward` px inside and `outward` px outside, at 1 px steps. Returns
    (offs, val): the offsets and a (K, len(offs)) strength. The strength is the gradient
    component across the edge (along n) minus half the component along it, so a crossing
    line or texture running across the side does not look like an edge.
    """
    n = np.broadcast_to(np.asarray(n, np.float64), base.shape)
    d = np.stack([-n[:, 1], n[:, 0]], 1)  # the side direction (n = [d.y, -d.x])
    offs = np.arange(-inward, outward + 0.5, 1.0)
    pts = base[:, None, :] + offs[None, :, None] * n[:, None, :]
    g = sample(field.g, pts[..., 0], pts[..., 1])
    across = np.abs(g[..., 0] * n[:, None, 0] + g[..., 1] * n[:, None, 1])
    along = np.abs(g[..., 0] * d[:, None, 0] + g[..., 1] * d[:, None, 1])
    return offs, across - 0.5 * along


def peak_selections(val: np.ndarray, offs: np.ndarray) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Per row of `val`, the index of the edge chosen by each rule, and whether the row has a
    strong edge at all. Rules: max (strongest), outer (outermost strong), near (strong edge
    closest to the base point)."""
    # Local maxima that are strong in absolute terms and relative to the row maximum.
    row_max = val.max(axis=1, keepdims=True)
    local = np.zeros_like(val, bool)
    local[:, 1:-1] = (val[:, 1:-1] >= val[:, :-2]) & (val[:, 1:-1] >= val[:, 2:])
    strong = local & (val > 0.4 * EDGE_UNIT) & (val >= 0.3 * row_max)
    centre = np.abs(offs)[None, :]
    return {
        # strongest edge in the window
        "max": np.argmax(np.where(local, val, -np.inf), axis=1),
        # outermost strong edge: a card's true edge is its outer boundary, inner frame
        # lines (yellow border, art box) are often stronger
        "outer": np.where(strong, np.arange(len(offs))[None, :], -1).max(axis=1),
        # strong edge closest to the current estimate
        "near": np.argmin(np.where(strong, centre, np.inf), axis=1),
    }, strong.any(axis=1)


def peak_points(val: np.ndarray, offs: np.ndarray, idx: np.ndarray, base: np.ndarray, n: np.ndarray,
                any_strong: np.ndarray, shape: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """Sub-pixel edge positions (field coordinates) for the chosen indices, and validity.

    A parabola through the peak and its two neighbours gives the sub-pixel offset: for
    values l, c, r at -1, 0, +1 its vertex is at 0.5 (l - r) / (l - 2c + r), valid where the
    curvature (denominator) is negative, i.e. c really is a maximum.
    """
    rows = np.arange(len(val))
    idx = np.clip(idx, 0, len(offs) - 1)
    peak = val[rows, idx]
    left = val[rows, np.clip(idx - 1, 0, len(offs) - 1)]
    right = val[rows, np.clip(idx + 1, 0, len(offs) - 1)]
    denom = left - 2 * peak + right
    sub = np.where((idx > 0) & (idx < len(offs) - 1) & (denom < 0),
                   0.5 * (left - right) / np.where(denom == 0, -1, denom), 0)
    n = np.broadcast_to(np.asarray(n, np.float64), base.shape)
    found = base + (offs[idx] + sub)[:, None] * n
    h, w = shape
    inside = (found[:, 0] >= 0) & (found[:, 0] <= w - 1) & (found[:, 1] >= 0) & (found[:, 1] <= h - 1)
    # A peak at the window's border is no peak: the real edge may lie beyond the window.
    valid = inside & any_strong & (peak > 0.4 * EDGE_UNIT) & (idx > 0) & (idx < len(offs) - 1)
    return found, valid


def fit_side(field: GradientField, p: np.ndarray, q: np.ndarray, corner_zone: float,
             search: float, name: str, outward: float | None = None, max_turn: float = 90.0) -> SideFit:
    """Find edge points along one side (p -> q, clockwise) and fit a robust line.

    The normal search covers `search` px inwards and `outward` px (default: `search`)
    outwards, so a card border lying just outside an inner frame line can still be found.
    Each peak rule (see `peak_selections`) gives one line hypothesis; the most collinear
    one wins.

    Flow:
    1. Sample points along the side, without the corner zones.
    2. Edge strength along each sample's normal, and the edge each peak rule picks there.
    3. One robust line per rule.
    4. Drop lines turned too far from the side, then choose the winner.
    """
    # 1. Sample points along the side in field coordinates (the field may be downscaled).
    s = field.scale
    p_s, q_s = p * s, q * s
    length = float(np.linalg.norm(q_s - p_s)) + 1e-9
    d = (q_s - p_s) / length
    n = np.array([d[1], -d[0]])  # outward normal (the quad runs clockwise in image coordinates)
    k = int(np.clip(length / 3, 40, 240))  # about one sample per 3 px, 40..240
    t = np.linspace(corner_zone, 1 - corner_zone, k)
    base = p_s[None] + (t * length)[:, None] * d[None]

    # 2. Edge strength along each sample's normal, then the edge chosen by each rule.
    half = max(3.0, search * s)
    out_half = max(3.0, (search if outward is None else outward) * s)
    offs, val = normal_profile(field, base, n, half, out_half)
    selections, any_strong = peak_selections(val, offs)

    # 3. One robust line per rule.
    fits = {}
    for rule, idx in selections.items():
        found, valid = peak_points(val, offs, idx, base, n, any_strong, field.shape)
        fits[rule] = _fit_points(name, found / s, valid, t, n, p, q, length / s, 1.0 / s)
        fits[rule].rule = rule

    # 4. Discard hypotheses that rotate the side noticeably: candidate sides already follow real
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
    """Robust line through the valid edge points plus support/rms/bend statistics.

    `points` and `length` are in original coordinates; `px` is one field pixel in original
    pixels, so the inlier band scales with the field's downsampling.
    """
    k = len(points)
    side = SideFit(name, line_through(p, q), points, valid, np.zeros(k, bool), t, np.zeros(k))
    side.support = 0.0
    if valid.sum() < max(8, 0.2 * k):
        side.refined = False
        return side
    line, _ = fit_line_robust(points[valid])  # total least squares with Tukey reweighting
    if line[:2] @ n < 0:  # orient so that positive distance points outward
        line = -line
    res = points @ line[:2] + line[2]  # signed point-line distance (|(a, b)| = 1)
    # Robust sigma (1.4826 * median absolute residual, the std for Gaussian noise); inliers lie
    # within 2.5 sigma, but at least 1.5 and at most 4 field pixels.
    sigma = 1.4826 * np.median(np.abs(res[valid]))
    tol = float(np.clip(2.5 * sigma, 1.5 * px, 4.0 * px))
    inlier = valid & (np.abs(res) < tol)
    side.line, side.residual, side.inlier = line, res, inlier
    side.support = float(inlier.mean())
    if inlier.sum() >= 6:
        r, tt = res[inlier], t[inlier]
        side.rms = float(np.sqrt(np.mean(r ** 2)))
        # Quadratic in t: the t^2 coefficient / 4 is the sagitta of the bulge over [0, 1].
        # (For r = a t^2 + b t + c the middle lies a / 4 below the chord from t = 0 to 1, so a
        # bulge outward has a < 0, hence the minus sign.)
        coef = np.polyfit(tt, r, 2)
        side.bend = float(-coef[0] / 4.0 / length)
    return side


def _ratio_dev(fits: list[SideFit], image_size: tuple[int, int]) -> float:
    """Perspective-corrected deviation from 63:88 of the quad formed by the four side lines."""
    quad = quad_from_lines(*(f.line for f in fits))
    if quad is None or not is_convex(quad):
        return float("inf")
    return abs(ratio_deviation(estimate_focal_and_ratio(quad, image_size)[1]))


def refine_quad(field: GradientField, quad: np.ndarray, image_size: tuple[int, int], passes: int = 2,
                ratio_ok: float = 0.015, referee: bool = True, reach: float = 0.06) -> Refinement:
    """Iteratively snap the quad's sides to the strongest nearby straight edges.

    The first pass searches further outwards than inwards (candidates often sit on an
    inner frame line). The card ratio referees that: if the result is clearly not 63:88,
    sides are swapped back to a symmetric-window fit where that restores the ratio
    (e.g. a top-loader or sleeve edge was taken for the card edge). Its swaps are a guess:
    a wrong ratio can also come from sides on the inner border line, which the pipeline's
    border snap fixes later. So when it swaps, the result carries the refinement without the
    swaps as `alternative` (`referee=False` computes that one). `reach`: how far outwards the first
    pass searches, as a share of the longer side.

    Flow:
    1. Per pass: fit a line to each side, with wide search windows first and tight ones after.
    2. First pass only: the ratio referee swaps sides while that improves the card ratio.
    3. The corners are the intersections of the side lines; the next pass starts from them.
    4. Reject a result that moved too far; add the alternative without the referee's swaps.
    """
    initial = np.asarray(quad, dtype=np.float64)
    cur = initial.copy()
    fits: list[SideFit] = []
    note = ""
    for it in range(passes):
        # 1. Fit the sides.
        lens = side_lengths(cur)
        width = (lens[0] + lens[2]) / 2
        radius = CORNER_RADIUS_RATIO * width
        # Search windows (px across the side): wide in the first pass, tight in the second one.
        search = max(4.0, (0.02 if it == 0 else 0.007) * lens.max())
        outward = max(4.0, (reach if it == 0 else 0.007) * lens.max())
        # Skip the rounded corners: 1.6 corner radii at each end, as a fraction of the side length.
        zones = [float(np.clip(1.6 * radius / lens[i], 0.04, 0.2)) for i in range(4)]
        turn = 1.5 if it == 0 else 0.75  # max side rotation in degrees (see fit_side)
        fits = [fit_side(field, cur[i], cur[(i + 1) % 4], zones[i], search, SIDE_NAMES[i], outward, turn)
                for i in range(4)]

        # 2. Ratio referee.
        if it == 0 and referee:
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
                    how = "searched symmetrically" if k == 0 else "kept on the candidate"
                    note += f"{SIDE_NAMES[i]} {how} (ratio); "

        # 3. New corners.
        new = quad_from_lines(*(f.line for f in fits))  # corners = intersections of adjacent side lines
        if new is None or not is_convex(new):
            return Refinement(cur, fits, initial, False, "refined sides do not form a convex quad")
        cur = new

    # 4. A large jump means the refinement locked onto something else: keep the candidate then.
    moved = float(np.abs(cur - initial).max())
    diag = float(np.linalg.norm(initial[2] - initial[0]))
    if moved > 0.06 * diag:
        return Refinement(initial, fits, initial, False, f"refinement moved corners by {moved:.0f}px")
    alternative = refine_quad(field, initial, image_size, passes, ratio_ok, referee=False, reach=reach) if note else None
    if alternative is not None and not alternative.accepted:
        alternative = None
    return Refinement(cur, fits, initial, True, note.strip(), alternative)
