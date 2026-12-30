"""Card quad hypotheses and their scoring.

Candidates come from four generators, all in working-image coordinates; the ``source``
string names the generator and, for masks, the mask:

* ``contour:<mask>``: convex hulls of the large contours of a mask (edges, foreground,
  GrabCut; with a depth map also ``depthN``, silhouettes of the posterized depth map),
  approximated to four points,
* ``minrect:<mask>``: the minimum-area rectangle around each of those contours,
* ``lines``: two pairs of roughly parallel major lines intersected into a quad
  (corners from line intersections are immune to the card's rounded corners),
* ``snapped``: contour quads whose sides were replaced by a nearby major line,
* ``inner:lines``: line quads from only the major lines inside the first winner (plan 23): a
  card in a frame (a page's image box, a slab bag's window, a stand's pocket) loses its sides
  to the frame's and the page's longer lines among the strongest lines and the best quads.

Then ``generate_candidates`` adds completions (``<source>+complete:<side>``: one side
re-placed from the other three and the card ratio, for a hidden side) and checks the
winner twice: a larger rectangle with parallel sides replaces an inner one
(``promote_outer``), and a portrait card replaces a landscape pair of cards
(``single_card``). Then a card-shaped candidate well inside the winner replaces a winner that
is a card-shaped frame around it (``inner_card``, plan 23: a screenshot's image box, a slab bag's
window), the reverse of ``promote_outer`` for frames much larger than a card border.

Each candidate gets one score, a product of named terms (see ``score_quad``), so the debug
grid can explain why it won or lost. With a depth map, a side's edge support is the larger
of its colour edge and its depth step (inside nearer than outside), so a dark border on a
dark table still counts.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import CARD_RATIO
from .geometry import (_cross3, angle_diff, corner_angles, default_focal, estimate_focal_and_ratio, intersect, is_convex,
                       line_through, order_corners, quad_area, quad_from_lines, ratio_deviation, sides)
from .signals import EDGE_UNIT, MajorLine, Signals

DEPTH_STEP = 0.12  # relative depth step across a side that counts as full support
DEPTH_WEIGHT = 0.6  # depth support counts less than a colour edge: the depth map is blurry, so a side a few px off still steps
DEPTH_ENOUGH = 0.6  # depth support of the third-best side above which a quad is not penalised
DEPTH_FLOOR = 0.4  # score factor of a quad without any depth step (1.0 with a full step)


@dataclass
class Decision:
    """A rule that put this candidate in the place of another one (for the debug pictures)."""

    rule: str  # complete | promote_outer | single_card | inner_card; prints.py: known_print | moved_to_print; cards.py: finder
    before: Candidate  # the candidate it came from or replaced
    quad: np.ndarray  # the outline chosen instead
    side: int | None = None  # complete: the side placed by the card ratio (top, right, bottom, left)


@dataclass
class Candidate:
    quad: np.ndarray  # working coordinates, TL TR BR BL
    source: str
    score: float = 0.0
    terms: dict[str, float] = field(default_factory=dict)
    side_support: list[float] = field(default_factory=list)  # top, right, bottom, left
    # Oldest first. Replaced, never appended to: copies made with dataclasses.replace share the list.
    decisions: list[Decision] = field(default_factory=list, repr=False)


# --------------------------------------------------------------------------- sampling

def sample(img: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Bilinear sampling of a float image (H, W[, C]) at arbitrary points; 0 outside.

    Plain numpy gathering: much faster than cv2.remap for a few thousand points. It is the most called
    function of the pipeline, hence two details: the indices are `np.intp`, NumPy's own index type
    (int32 in Pyodide, where int64 indices cost a conversion on every gather), and each axis is
    clipped once for both neighbours instead of once per corner.
    """
    h, w = img.shape[:2]
    xs = np.asarray(xs, np.float64)
    ys = np.asarray(ys, np.float64)
    x0 = np.floor(xs)
    y0 = np.floor(ys)
    fx, fy = xs - x0, ys - y0
    x0 = x0.astype(np.intp)
    y0 = y0.astype(np.intp)
    # per axis: the two neighbours, clipped into the image, and their weights (0 where a neighbour is outside)
    cols = (np.clip(x0, 0, w - 1), np.clip(x0 + 1, 0, w - 1))
    rows = (np.clip(y0, 0, h - 1), np.clip(y0 + 1, 0, h - 1))
    wx = (np.where((x0 >= 0) & (x0 < w), 1 - fx, 0.0), np.where((x0 >= -1) & (x0 < w - 1), fx, 0.0))
    wy = (np.where((y0 >= 0) & (y0 < h), 1 - fy, 0.0), np.where((y0 >= -1) & (y0 < h - 1), fy, 0.0))
    out = 0.0
    for j in (0, 1):  # the corners in the order (0, 0), (1, 0), (0, 1), (1, 1), as the sum's rounding depends on it
        for i in (0, 1):
            wgt = wx[i] * wy[j]
            out = out + img[rows[j], cols[i]] * (wgt[..., None] if img.ndim == 3 else wgt)
    return out


def inside_image(xs: np.ndarray, ys: np.ndarray, shape: tuple[int, ...], border: float = 3.0) -> np.ndarray:
    """Points safely inside the image; the outermost pixels carry no usable edge evidence."""
    h, w = shape[:2]
    return (xs >= border) & (xs <= w - 1 - border) & (ys >= border) & (ys <= h - 1 - border)


# unused (2026-12-25, todo cleanup): kept as a helper for work on single sides
def side_frame(p: np.ndarray, q: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """Length, unit direction and outward unit normal of a clockwise quad side."""
    d = q - p
    length = float(np.linalg.norm(d)) + 1e-9
    d = d / length
    return length, d, np.array([d[1], -d[0]])


# --------------------------------------------------------------------------- scoring

def score_quad(quad: np.ndarray, sig: Signals, source: str, completed: int | None = None) -> Candidate:
    """Evaluate a quad against the signals: the named terms in `Candidate.terms` and their product.

    All measurements sample each side at 40 points between 10 % and 90 % of its length
    (the rounded corners are skipped), vectorised over the four sides:
    1. Edge support per side: share of points with a strong gradient across the side within
       +-3 px (optionally raised by a depth step from inside to outside).
    2. Overhang: edge evidence that continues past both corners (the side is a longer line).
    3. Ring evidence: background outside, foreground inside and the colour change across.
    4. Shape terms: geometric mean of the side supports, perspective-corrected ratio vs 63:88,
       area, smallest corner angle and how far corners lie outside the frame.
    5. Score: a product of all terms. Most enter with a floor (e.g. 0.25 + 0.75 * ratio_term),
       so one weak term damps the score; only a corner angle below 35 deg zeroes it. With a
       depth map, a missing depth step multiplies it by down to DEPTH_FLOOR.

    `completed` is the index of a side that was re-placed by `complete_side`: it is assumed
    hidden and left out of the edge and overhang terms.
    """
    h, w = sig.mag.shape
    diag = math.hypot(w, h)
    fields = sig.fields
    cand = Candidate(quad=quad, source=source)
    ts = np.linspace(0.1, 0.9, 40)
    offs = np.arange(-3, 4, dtype=np.float64)
    ring = max(4.0, 0.006 * diag)

    # 1. Side frames for all four sides at once: base points (4, T, 2), directions/normals (4, 2).
    p = quad
    q = np.roll(quad, -1, axis=0)
    lengths = np.linalg.norm(q - p, axis=1) + 1e-9
    d = (q - p) / lengths[:, None]
    n = np.stack([d[:, 1], -d[:, 0]], 1)  # outward for clockwise quads
    base = p[:, None, :] + (ts[None, :, None] * lengths[:, None, None]) * d[:, None, :]

    # Edge evidence: strongest across-edge gradient within +-3 px of the side.
    pts = base[:, :, None, :] + offs[None, None, :, None] * n[:, None, None, :]
    g = sample(fields[..., :2], pts[..., 0], pts[..., 1])
    across = np.abs(g[..., 0] * n[:, None, None, 0] + g[..., 1] * n[:, None, None, 1])
    along = np.abs(g[..., 0] * d[:, None, None, 0] + g[..., 1] * d[:, None, None, 1])
    val = np.where(across > along, across, 0.0).max(axis=2)  # (4, T)
    valid = inside_image(base[..., 0], base[..., 1], sig.mag.shape)
    supports = list((np.clip(val / EDGE_UNIT, 0, 1) * valid).mean(axis=1))
    depth_sup = None
    if sig.depth is not None and sig.depth_plateau:
        # Depth step across the side: the card is a near plateau, so its inside is nearer
        # (larger) than its outside. The depth map is blurry, so compare a few px apart.
        k = max(5.0, 0.012 * diag)
        din = sample(sig.depth, base[..., 0] - k * n[:, None, 0], base[..., 1] - k * n[:, None, 1])
        dout = sample(sig.depth, base[..., 0] + k * n[:, None, 0], base[..., 1] + k * n[:, None, 1])
        depth_sup = (np.clip((din - dout) / DEPTH_STEP, 0, 1) * valid).mean(axis=1)
        # A side with a clear depth step counts as supported even with weak colour contrast.
        supports = [max(c, DEPTH_WEIGHT * float(dz)) for c, dz in zip(supports, depth_sup)]
    outside_frac = list(1.0 - valid.mean(axis=1))

    # 2. Overhang: a card edge stops at the (rounded) corner. Edge evidence that continues
    # along the side beyond both corners means the side lies on a longer line (stand bar,
    # table edge, box) rather than on the card outline.
    ext_t = np.concatenate([np.linspace(-0.16, -0.05, 6), np.linspace(1.05, 1.16, 6)])
    ext_base = p[:, None, :] + (ext_t[None, :, None] * lengths[:, None, None]) * d[:, None, :]
    ext_pts = ext_base[:, :, None, :] + offs[None, None, :, None] * n[:, None, None, :]
    ge = sample(fields[..., :2], ext_pts[..., 0], ext_pts[..., 1])
    e_across = np.abs(ge[..., 0] * n[:, None, None, 0] + ge[..., 1] * n[:, None, None, 1])
    e_along = np.abs(ge[..., 0] * d[:, None, None, 0] + ge[..., 1] * d[:, None, None, 1])
    # Only coherent edges count (texture has random gradient directions).
    e_val = np.where(e_across > 2.0 * e_along, e_across, 0.0).max(axis=2)
    e_ok = inside_image(ext_base[..., 0], ext_base[..., 1], sig.mag.shape)
    overhang = [float(np.clip(e_val[i, e_ok[i]] / EDGE_UNIT, 0, 1).mean()) if e_ok[i].any() else 0.0
                for i in range(4)]

    # 3. Ring evidence just inside / outside each side: foreground probability and colour change.
    # Offsets along the outward normal: [0] far outside (background), [1] far inside (foreground),
    # [2] / [3] just outside / inside (colour difference across the edge).
    ring_offs = np.array([1.5 * ring, -1.5 * ring, ring, -ring])
    rp = base[:, :, None, :] + ring_offs[None, None, :, None] * n[:, None, None, :]
    rv = sample(fields[..., 2:], rp[..., 0], rp[..., 1])  # (4, T, 4, 4): fg, L, a, b
    ok = valid & inside_image(rp[:, :, 0, 0], rp[:, :, 0, 1], sig.mag.shape)
    de = np.linalg.norm(rv[:, :, 2, 1:] - rv[:, :, 3, 1:], axis=2)  # Lab colour difference (delta E)
    bg_out, fg_in_side, contrast = [], [], []
    for i in range(4):
        bg_out.append(float(1 - rv[i, ok[i], 0, 0].mean()) if ok[i].any() else 0.5)
        fg_in_side.append(float(rv[i, valid[i], 1, 0].mean()) if valid[i].any() else 0.0)
        contrast.append(float(np.clip(de[i, ok[i]] / 15.0, 0, 1).mean()) if ok[i].any() else 0.0)

    # 4. Shape terms.
    sup = np.array(supports)
    if completed is not None:
        # The completed side is assumed hidden (stand, finger): judge the other three,
        # with a fixed penalty for the missing evidence.
        sup_used = np.delete(sup, completed)
        overhang = [o for i, o in enumerate(overhang) if i != completed]
        edge = 0.8 * float(np.exp(np.mean(np.log(np.maximum(sup_used, 0.02)))))
    else:
        sup_used = sup
        edge = float(np.exp(np.mean(np.log(np.maximum(sup, 0.02)))))  # geometric mean: all four sides matter
    _, ratio = estimate_focal_and_ratio(quad, (w, h))
    dev = ratio_deviation(ratio)
    ratio_term = math.exp(-0.5 * (dev / 0.06) ** 2)  # Gaussian in the relative ratio error (sigma 6 %)
    area_frac = quad_area(quad) / (w * h)
    min_angle = float(corner_angles(quad).min())
    angle_term = float(np.clip((min_angle - 35.0) / 25.0, 0.0, 1.0))  # 0 below 35 deg, 1 from 60 deg
    # Corners far outside the frame are implausible; slightly outside is allowed (cut-off cards).
    out_dist = max(0.0, float(max(-quad[:, 0].min(), -quad[:, 1].min(), quad[:, 0].max() - w, quad[:, 1].max() - h)))
    frame_term = math.exp(-out_dist / (0.03 * diag))
    bg = float(np.mean(bg_out))
    fg_in = float(np.mean(fg_in_side))
    con = float(np.mean(contrast))

    # 5. Combined score.
    over = float(np.mean(overhang))
    score = ((1.0 - 0.6 * over) * edge ** 1.2 * (0.25 + 0.75 * ratio_term) * (0.45 + 0.55 * bg) * (0.7 + 0.3 * con)
             * (0.8 + 0.2 * fg_in) * area_frac ** 0.25 * angle_term * frame_term)
    cand.side_support = [round(s, 3) for s in supports]
    cand.terms = {"edge": edge, "min_side": float(sup_used.min()), "ratio": ratio, "ratio_dev": dev,
                  "ratio_term": ratio_term, "bg_out": bg, "fg_in": fg_in, "contrast": con,
                  "area": area_frac, "min_angle": min_angle, "frame": frame_term,
                  "outside": float(np.mean(outside_frac)),
                  "overhang": over}
    if depth_sup is not None:
        cand.terms["depth_support"] = [round(float(x), 3) for x in depth_sup]
        # The card's outline is where the near plateau ends; an inner frame line or a print
        # edge has no depth step. A veto, not a ranking: the term saturates, so quads that
        # step on three sides are left to the colour evidence (the depth map is coarse). The
        # weakest side is ignored: behind it may be something as near as the card (the
        # holding hand, a stand).
        dz = np.sort(np.delete(depth_sup, completed) if completed is not None else depth_sup)[::-1]  # descending
        depth_term = float(min(1.0, dz[2] / DEPTH_ENOUGH))
        cand.terms["depth"] = depth_term
        score *= DEPTH_FLOOR + (1 - DEPTH_FLOOR) * depth_term
    cand.score = float(score)
    return cand


# --------------------------------------------------------------------------- generators

def _valid_quad(quad: np.ndarray | None, shape: tuple[int, int], min_area: float = 0.03) -> bool:
    if quad is None or not np.all(np.isfinite(quad)) or not is_convex(quad):
        return False
    h, w = shape
    if quad_area(quad) < min_area * w * h:
        return False
    pad = 0.15 * max(w, h)
    return bool(quad[:, 0].min() > -pad and quad[:, 1].min() > -pad
                and quad[:, 0].max() < w + pad and quad[:, 1].max() < h + pad)


def contour_quads(sig: Signals, contours: list[dict] | None = None) -> list[tuple[np.ndarray, str]]:
    """Quads from the contours of the signals (or the given ones: `cards.masked_candidates`)."""
    out = []
    for item in sig.contours if contours is None else contours:
        hull = item["hull"].astype(np.float32)
        peri = cv2.arcLength(hull, True)
        for eps in (0.01, 0.02, 0.03, 0.05, 0.08):
            approx = cv2.approxPolyDP(hull, eps * peri, True).reshape(-1, 2)
            if len(approx) == 4:
                out.append((order_corners(approx), f"contour:{item['source']}"))
                break
            if len(approx) < 4:
                break
        box = cv2.boxPoints(cv2.minAreaRect(item["contour"].astype(np.float32)))
        out.append((order_corners(box), f"minrect:{item['source']}"))
    return out


def line_quads(lines: list[MajorLine], shape: tuple[int, int], max_lines: int = 32,
               limit: int = 600, prescore: str = "area") -> list[tuple[np.ndarray, str]]:
    """Intersect two pairs of near-parallel major lines.

    prescore: which quads are kept up to `limit`: "area" (line coverage of the perimeter x sqrt of
    the area: the whole image, where the card is usually the large object) or "card" (coverage x
    a card-like aspect of the side lengths: inside a frame, `inner_quads`, where the card is
    smaller than the frame and the area would favour the frame-sized quads).

    Vectorised over all pairs of pairs (plan 23; was a Python loop of ~4 000 quads, ~0.4 s): the
    same quads, filters (`_valid_quad`), pre-score and order (stable, in generation order).

    Flow:
    1. Pairs of near-parallel lines that could be opposite sides.
    2. Pairs of such pairs in clearly different directions.
    3. Corners: the intersections of their lines.
    4. Filters: convex, large enough, not far outside the image.
    5. Pre-score (see `prescore`).
    6. The best `limit` quads.
    """
    h, w = shape
    min_dim = min(h, w)

    # 1. Pairs of near-parallel lines, far enough apart to be opposite sides.
    use = [m for m in lines if m.coverage > 0.04 * min_dim][:max_lines]
    pairs = []
    for a, b in itertools.combinations(range(len(use)), 2):
        la, lb = use[a], use[b]
        if angle_diff(la.angle, lb.angle) > 20:
            continue
        mid = (la.p0 + la.p1) / 2
        # Normalised line: dot with homogeneous (x, y, 1) is the distance; too close = same edge.
        if abs(lb.line @ [mid[0], mid[1], 1.0]) < 0.12 * min_dim:
            continue
        # Mean direction of the pair (angles wrap at 180, where averaging fails: take one of them).
        pairs.append((a, b, (la.angle + lb.angle) / 2 if abs(la.angle - lb.angle) < 90 else la.angle))
    if len(pairs) < 2:
        return []

    # 2. Pairs of such pairs: four different lines, the two directions at least 50 degrees apart.
    pa = np.array([p[0] for p in pairs])
    pb = np.array([p[1] for p in pairs])
    pg = np.array([p[2] for p in pairs], np.float64)
    i, j = np.triu_indices(len(pairs), 1)  # all pairs of pairs, in itertools.combinations order
    a1, b1, a2, b2 = pa[i], pb[i], pa[j], pb[j]
    d = np.abs(pg[i] - pg[j]) % 180.0
    keep = ((a1 != a2) & (a1 != b2) & (b1 != a2) & (b1 != b2)
            & (np.minimum(d, 180.0 - d) >= 50))
    a1, b1, a2, b2 = a1[keep], b1[keep], a2[keep], b2[keep]
    L = np.array([m.line for m in use], np.float64)  # (n, 3)
    cov = np.array([m.coverage for m in use], np.float64)

    def meet(u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Intersections of the lines u[k] and v[k] (as `geometry.intersect`), and which exist."""
        lu, lv = L[u], L[v]
        z = lu[:, 0] * lv[:, 1] - lu[:, 1] * lv[:, 0]
        ok = np.abs(z) >= 1e-9
        zs = np.where(ok, z, 1.0)
        pt = np.stack([(lu[:, 1] * lv[:, 2] - lu[:, 2] * lv[:, 1]) / zs,
                       (lu[:, 2] * lv[:, 0] - lu[:, 0] * lv[:, 2]) / zs], axis=1)
        return pt, ok

    # 3. Corners: quad_from_lines(top=a1, right=a2, bottom=b1, left=b2): TL, TR, BR, BL
    corners = [meet(a1, b2), meet(a1, a2), meet(b1, a2), meet(b1, b2)]
    q = np.stack([c[0] for c in corners], axis=1)  # (k, 4, 2)
    ok = corners[0][1] & corners[1][1] & corners[2][1] & corners[3][1]
    ok &= np.isfinite(q).all(axis=(1, 2))
    q = np.where(ok[:, None, None], q, 0.0)

    # 4. Filters of `_valid_quad`: convex, large enough, not far outside the image.
    nxt = [1, 2, 3, 0]
    e1 = q[:, nxt] - q
    e2 = e1[:, nxt]
    cross = e1[..., 0] * e2[..., 1] - e1[..., 1] * e2[..., 0]
    ok &= (cross > 0).all(axis=1) | (cross < 0).all(axis=1)  # convex
    x, y = q[..., 0], q[..., 1]
    area = 0.5 * np.abs((x * y[:, nxt]).sum(axis=1) - (y * x[:, nxt]).sum(axis=1))
    pad = 0.15 * max(w, h)
    ok &= (area >= 0.03 * w * h) & (x.min(axis=1) > -pad) & (y.min(axis=1) > -pad) \
        & (x.max(axis=1) < w + pad) & (y.max(axis=1) < h + pad)

    # 5. Cheap pre-score: how much of the perimeter is covered by the line support
    # (the corners are already in cyclic order; sorted to TL TR BR BL only if kept).
    perim = np.linalg.norm(e1, axis=2).sum(axis=1)
    cover = (cov[a1] + cov[b1] + cov[a2] + cov[b2]) / np.where(perim > 0, perim, 1.0)
    if prescore == "card":
        sl = np.linalg.norm(e1, axis=2)  # top, right, bottom, left
        a, b = sl[:, 0] + sl[:, 2], sl[:, 1] + sl[:, 3]
        aspect = np.minimum(a, b) / np.maximum(np.maximum(a, b), 1e-9)
        pre = np.minimum(cover, 1.0) * np.exp(-0.5 * ((aspect / CARD_RATIO - 1) / 0.15) ** 2)
    else:
        pre = np.minimum(cover, 1.0) * np.sqrt(area)

    # 6. The best `limit` valid quads.
    idx = np.flatnonzero(ok)
    order = idx[np.argsort(-pre[idx], kind="stable")][:limit]
    return [(order_corners(q[k]), "lines") for k in order]


def inner_quads(outer: np.ndarray, lines: list[MajorLine], shape: tuple[int, int], diag: float,
                limit: int = 300) -> list[tuple[np.ndarray, str]]:
    """`line_quads` from only the major lines lying inside `outer` (both ends, 1 % of the diagonal
    of slack): the sides of a card inside a frame, which the frame's and the page's longer lines
    push out of the strongest lines and the best quads of the whole image."""
    inside = [m for m in lines if contains(outer, np.array([m.p0, m.p1]), 0.01 * diag)]
    return [(q, "inner:lines") for q, _ in line_quads(inside, shape, limit=limit, prescore="card")]


def snap_to_lines(quad: np.ndarray, lines: list[MajorLine], diag: float,
                  max_angle: float = 6.0, max_dist: float = 0.02) -> np.ndarray | None:
    """Replace each side by the best-supported major line lying close to it."""
    new_lines, changed = [], False
    for p, q in sides(quad):
        side_line = line_through(p, q)
        side_angle = math.degrees(math.atan2(-side_line[0], side_line[1])) % 180  # as geometry.line_angle
        best, best_cov = side_line, 0.0
        for m in lines:
            if angle_diff(m.angle, side_angle) > max_angle:
                continue
            dp, dq = abs(m.line @ [p[0], p[1], 1]), abs(m.line @ [q[0], q[1], 1])
            if max(dp, dq) < max_dist * diag and m.coverage > best_cov:
                best, best_cov = m.line, m.coverage
        changed |= best_cov > 0
        new_lines.append(best)
    if not changed:
        return None
    top, right, bottom, left = new_lines
    snapped = quad_from_lines(top, right, bottom, left)
    return None if snapped is None else order_corners(snapped)


def complete_side(quad: np.ndarray, side: int, image_size: tuple[int, int]) -> np.ndarray | None:
    """Re-place one side so the perspective-corrected ratio becomes exactly 63:88.

    The opposite side and the two adjacent sides are kept. The new side must meet the
    opposite side at their common vanishing point: in 3D its direction is orthogonal to the
    adjacent sides' direction and lies in the plane of the opposite side's line (assumed
    focal length). It slides along the adjacent sides; the position is found by bisection
    on the estimated true ratio.

    Flow:
    1. The kept sides as lines, and the vanishing point the new side must pass through.
    2. The quad (and its true ratio) with the side at a given distance.
    3. Bisection of that distance until the ratio is 63:88; None if the range does not contain it.
    """
    # 1. Kept sides and the vanishing point of the new one.
    q = np.asarray(quad, np.float64)
    opp = (side + 2) % 4
    a0, a1 = q[opp], q[(opp + 1) % 4]  # opposite side, clockwise
    # Adjacent sides as lines from the opposite side's endpoints through the current side.
    adj_a = line_through(q[(opp + 1) % 4], q[(opp + 2) % 4])  # from a1 towards the side
    adj_b = line_through(q[(opp + 3) % 4], q[opp])  # from the side towards a0
    w_img, h_img = image_size
    f = default_focal(image_size)
    k = np.array([[f, 0, w_img / 2], [0, f, h_img / 2], [0, 0, 1.0]])

    # Back-projection with the intrinsics K: an image point v is the 3D ray K^-1 v, and an image line l
    # is the plane through the camera centre with normal K^T l.
    v_adj = np.cross(adj_a, adj_b)  # vanishing point of the adjacent sides (may be at infinity)
    d_adj = np.linalg.solve(k, v_adj)
    plane = k.T @ line_through(a0, a1)  # normal of the plane through the camera and the opposite side
    # Direction orthogonal to the adjacent sides and inside that plane, projected back to the image.
    vanish = k @ np.cross(d_adj, plane)  # vanishing point shared by the opposite and the new side
    cur_mid = (q[side] + q[(side + 1) % 4]) / 2
    opp_mid = (a0 + a1) / 2
    span = cur_mid - opp_mid
    long_side = side in (1, 3)  # moving left/right changes the width, top/bottom the height

    # 2. The quad with the side at distance `f`, and its true ratio.
    def quad_at(f: float) -> np.ndarray | None:
        # f = 1 is the current side, f < 1 moves it towards the opposite side.
        p = opp_mid + f * span
        new_line = _cross3([p[0], p[1], 1.0], vanish)  # line through p and the vanishing point
        pa, pb = intersect(new_line, adj_a), intersect(new_line, adj_b)
        if pa is None or pb is None:
            return None
        # Side i runs from corner i to corner i+1 (labels unchanged, so TL stays TL).
        out = q.copy()
        out[side], out[(side + 1) % 4] = pa, pb
        return out if is_convex(out) else None

    def ratio_at(f: float) -> float | None:
        qq = quad_at(f)
        if qq is None:
            return None
        return estimate_focal_and_ratio(qq, image_size)[1]

    # 3. Bisection.
    lo, hi = 0.4, 2.5
    r_lo, r_hi = ratio_at(lo), ratio_at(hi)
    if r_lo is None or r_hi is None:
        return None
    # Width/height falls as a top/bottom side moves away; rises for left/right.
    sign = 1.0 if long_side else -1.0
    if not (sign * (r_lo - CARD_RATIO) <= 0 <= sign * (r_hi - CARD_RATIO)):
        return None
    for _ in range(30):
        mid = (lo + hi) / 2
        r = ratio_at(mid)
        if r is None:
            return None
        if sign * (r - CARD_RATIO) < 0:
            lo = mid
        else:
            hi = mid
    return quad_at((lo + hi) / 2)


def dedupe(quads: list[tuple[np.ndarray, str]], tol: float) -> list[tuple[np.ndarray, str]]:
    kept: list[tuple[np.ndarray, str]] = []
    for quad, src in quads:
        if all(np.abs(quad - k).max() > tol for k, _ in kept):
            kept.append((quad, src))
    return kept


def contains(outer: np.ndarray, inner: np.ndarray, tol: float) -> bool:
    poly = outer.astype(np.float32).reshape(-1, 1, 2)
    return all(cv2.pointPolygonTest(poly, (float(x), float(y)), True) >= -tol for x, y in inner)


def side_angles(quad: np.ndarray) -> np.ndarray:
    d = np.roll(quad, -1, axis=0) - quad
    return np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180.0


def overlap(inner: np.ndarray, outer: np.ndarray) -> float:
    """Fraction of `inner`'s area that lies inside `outer` (both convex)."""
    area, _ = cv2.intersectConvexConvex(inner.astype(np.float32), outer.astype(np.float32))
    return float(area) / max(quad_area(inner), 1e-9)


def landscape(quad: np.ndarray) -> bool:
    """The card's long sides (1 and 3 in portrait order) run more horizontally than vertically."""
    d = quad[2] - quad[1]
    return abs(d[0]) > abs(d[1])


def prefer_single_card(cands: list[Candidate]) -> list[Candidate]:
    """Two cards side by side form a 126:88 rectangle, which turned by 90 deg is close to the
    card ratio, so the pair can win as one landscape card. If the winner is landscape and
    contains a fully outlined portrait card of about half its area, that card wins instead
    (the best scored one: usually the card in front). Portrait winners are never touched.
    """
    if not cands or not landscape(cands[0].quad):
        return cands
    best = cands[0]
    pool = [c for c in cands[1:300]
            if not landscape(c.quad) and "complete:" not in c.source
            and 0.35 <= c.terms["area"] / best.terms["area"] <= 0.65
            and abs(c.terms["ratio_dev"]) < 0.03 and c.terms["min_side"] >= 0.85
            and c.score >= 0.4 * best.score and overlap(c.quad, best.quad) >= 0.85]
    if not pool:
        return cands
    single = max(pool, key=lambda c: c.score)
    single.terms["split_from"] = best.score
    single.decisions = [*single.decisions, Decision("single_card", best, single.quad)]
    return [single] + [c for c in cands if c is not single]


def promote_outer(cands: list[Candidate], diag: float, rel_score: float = 0.75) -> list[Candidate]:
    """Prefer the outermost plausible card rectangle.

    Cards contain many rectangles nested in the outline (inner edge of the border, art box,
    text boxes) that can outscore the real outline. A candidate replaces the winner if it is
    the *same rectangle, larger*: it contains the winner, every side is nearly parallel to
    the winner's, it is card-shaped and all four sides have edge evidence. The largest such
    candidate wins.
    """
    if not cands:
        return cands
    best = cands[0]
    b = best.terms
    b_angles = side_angles(best.quad)
    pool = []
    for c in cands[1:120]:
        t = c.terms
        if c.score < rel_score * best.score or t["area"] < 1.015 * b["area"]:
            continue
        if "complete:" in c.source and "complete:" not in best.source:
            continue  # its extra side is inferred, not observed: no evidence for "larger"
        parallel = all(angle_diff(x, y) <= 2.0 for x, y in zip(side_angles(c.quad), b_angles))
        # The ratio must stay as good as the winner's (a sleeve or a sill line breaks it). A card
        # border coloured like the background lowers fg_in; accept that when the outside got
        # cleaner (bg_out up) and all sides are well supported.
        ratio_ok = abs(t["ratio_dev"]) <= max(0.015, abs(b["ratio_dev"]) + 0.005)
        fg_ok = t["fg_in"] >= b["fg_in"] - 0.15 or (t["bg_out"] >= b["bg_out"] + 0.05 and t["min_side"] >= 0.9)
        if (parallel and ratio_ok and t["min_side"] >= 0.7 and fg_ok
                and t["bg_out"] >= b["bg_out"] - 0.05 and contains(c.quad, best.quad, 0.01 * diag)):
            pool.append(c)
    if not pool:
        return cands
    outer = max(pool, key=lambda c: c.terms["area"])
    outer.terms["promoted_over"] = best.score
    outer.decisions = [*outer.decisions, Decision("promote_outer", best, outer.quad)]
    return [outer] + [c for c in cands if c is not outer]


def prefer_inner_card(cands: list[Candidate], diag: float, rel_score: float = 0.75, rel_score_framed: float = 0.6,
                      max_area: float = 0.8) -> list[Candidate]:
    """The card inside a card-shaped frame (plan 23).

    A page's image box, a slab bag's window or an info panel can have the card's ratio and
    clean, straight sides all round, and so outscore the card inside it. A candidate replaces the
    winner when it lies inside it, covers at most `max_area` of it (a card's inner border frame
    covers ~86 %: that case is `promote_outer`'s), is card-shaped (ratio within 3 %) in the same
    orientation (short sides within 30 deg of the winner's: the ratio alone also takes a landscape
    part of a card, such as its lower half below the art box), lies clearly inside it on at least
    two sides (side midpoints >= 2 % of the diagonal from the frame: a line inside the card, such as
    the weakness bar of a tilted card, moves only one side), has strong
    edges on every side (weakest side and mean edge support >= 0.9) and scores at least
    `rel_score` of the winner (`rel_score_framed` when three or four sides lie inside: a frame
    all round is stronger evidence than a strip on two sides), and the ring outside it is still
    background-like (`bg_out` at least half the winner's: a frame's inside is background to the card,
    while around a rectangle inside a card, such as the text box below its name bar, lies card print). Not after `promote_outer` moved the winner out (its inner
    candidate is the border frame). The best-scoring such candidate wins.
    """
    if not cands or "promoted_over" in cands[0].terms:
        return cands
    best = cands[0]
    b = best.terms
    short = side_angles(best.quad)[0]  # the TL-TR side: a short side (order_corners, portrait)
    pool = [c for c in cands[1:200]
            if c.score >= rel_score_framed * best.score and angle_diff(side_angles(c.quad)[0], short) <= 30 and c.terms["area"] <= max_area * b["area"]
            and abs(c.terms["ratio_dev"]) <= 0.03 and c.terms["min_side"] >= 0.9 and c.terms["edge"] >= 0.9
            and c.terms["bg_out"] >= 0.5 * b["bg_out"]
            and "complete:" not in c.source and contains(best.quad, c.quad, 0.01 * diag)]
    if not pool:
        return cands
    poly = best.quad.astype(np.float32).reshape(-1, 1, 2)

    def moved(c: Candidate) -> int:  # sides of c whose midpoint lies clearly inside the winner
        mids = (c.quad + c.quad[[1, 2, 3, 0]]) / 2
        return sum(cv2.pointPolygonTest(poly, (float(x), float(y)), True) >= 0.02 * diag for x, y in mids)

    pool = [c for c in pool if (m := moved(c)) >= 3 or (m == 2 and c.score >= rel_score * best.score)]
    if not pool:
        return cands
    inner = max(pool, key=lambda c: c.score)
    inner.terms["demoted"] = best.score
    inner.decisions = [*inner.decisions, Decision("inner_card", best, inner.quad)]
    return [inner] + [c for c in cands if c is not inner]


def generate_candidates(sig: Signals, skip: frozenset[str] | set[str] = frozenset()) -> list[Candidate]:
    """All candidate generators, scored and sorted best first.

    skip (ablation): "completion", "promote_outer", "single_card", "inner_pass", "inner_card".
    """
    h, w = sig.mag.shape
    diag = math.hypot(w, h)
    raw = contour_quads(sig)
    raw += [(s, "snapped") for q, _ in list(raw)
            if (s := snap_to_lines(q, sig.lines, diag)) is not None]
    raw += line_quads(sig.lines, (h, w))
    raw = [(q, s) for q, s in raw if _valid_quad(q, (h, w), 0.02)]
    raw = dedupe(raw, 0.006 * diag)
    cands = [score_quad(q, sig, s) for q, s in raw]
    cands.sort(key=lambda c: -c.score)

    # Inner pass: the lines inside the winner, intersected again (only quads not seen yet).
    if "inner_pass" not in skip and cands:
        inner = dedupe([(q, s) for q, s in inner_quads(cands[0].quad, sig.lines, (h, w), diag)
                        if _valid_quad(q, (h, w), 0.02)], 0.006 * diag)
        if inner and raw:
            seen = np.array([q for q, _ in raw])  # (N, 4, 2)
            inner = [(q, s) for q, s in inner if np.abs(seen - q).max(axis=(1, 2)).min() > 0.006 * diag]
        cands += [score_quad(q, sig, s) for q, s in inner]
        cands.sort(key=lambda c: -c.score)

    # Occlusion completion: for the best hypotheses, re-place each side by the card ratio.
    completed = []
    for c in ([] if "completion" in skip else cands[:20]):
        for side in range(4):
            q = complete_side(c.quad, side, (w, h))
            if q is not None and _valid_quad(q, (h, w), 0.02):
                done = score_quad(q, sig, f"{c.source}+complete:{('top', 'right', 'bottom', 'left')[side]}", side)
                done.decisions = [Decision("complete", c, q, side)]
                completed.append(done)
    cands += completed
    cands.sort(key=lambda c: -c.score)
    if "promote_outer" not in skip:
        cands = promote_outer(cands, diag)
    if "single_card" not in skip:
        cands = prefer_single_card(cands)
    if "inner_card" not in skip:
        cands = prefer_inner_card(cands, diag)
    return cands


# unused (2026-12-25, todo cleanup): kept as a helper for a plain check against 63:88
def card_ratio_ok(ratio: float, tolerance: float) -> bool:
    return abs(ratio / CARD_RATIO - 1) <= tolerance
