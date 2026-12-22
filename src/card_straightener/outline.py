"""Representations of the card outline: model key points, a thinned measured outline,
Bézier segments and a triangle mesh.

The reference is the outline the pipeline itself uses for the output (debug tile 1b): the
rounded card rectangle in output space, de-bent and mapped back into the photo. It is a
model with few parameters (`OutlineModel`):

* the quad (4 corners) and its homography to the 63:88 card rectangle,
* a `Bend` profile per side: a small polynomial displacement over t in [0, 1],
* the corner radius.

`key_points` returns the fewest points that pin down that model: 2 per straight side (edge
lines), a few on sides that bend, one on each rounded corner. `rebuild` turns such points
back into a model, so the points are checked by how well they reproduce the outline. The
other representations (`measured_outline` + `simplify`, `bezier_outline`, `mesh`) are for
comparison; docs/outline.md explains them with diagrams.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from . import CORNER_RADIUS_RATIO
from .geometry import line_through
from .refine import GradientField, normal_profile, peak_points, peak_selections
from .warp import Bend, bend_offset, homography

SIDES = ("top", "right", "bottom", "left")
CORNERS = ("TL", "TR", "BR", "BL")
INV_SQRT2 = 1 / math.sqrt(2)


# ---------------------------------------------------------------------------- the model

@dataclass
class OutlineModel:
    """The output's card shape in photo coordinates: quad + bend + corner radius.

    Card coordinates are output pixels without margin: x in [0, w], y in [0, h].
    """

    quad: np.ndarray  # (4, 2) photo coordinates, TL TR BR BL
    size: tuple[int, int]  # card size in output pixels (w, h)
    bend: Bend
    radius: float  # corner radius in card pixels

    @classmethod
    def of(cls, r) -> "OutlineModel":
        """The model of a pipeline `Result` (the same parameters `debug.card_outline` used)."""
        w, _ = r.card_size
        ratio = r.analysis.metrics.get("corner_radius") or CORNER_RADIUS_RATIO
        return cls(np.asarray(r.quad, np.float64), r.card_size, r.bend, float(ratio) * w)

    @property
    def hom(self) -> np.ndarray:
        """Photo -> card homography (3x3)."""
        return homography(self.quad, self.size, 0)

    def to_photo(self, pts: np.ndarray, bent: bool = True) -> np.ndarray:
        """Card coordinates (N, 2) -> photo coordinates. With `bent`, the point is first moved
        by the bend displacement, exactly as `warp.output_maps` does for output pixels."""
        pts = np.asarray(pts, np.float64).reshape(-1, 2)
        w, h = self.size
        if bent and self.bend.active:
            dx, dy = bend_offset(self.size, self.bend, pts[:, 0] / w, pts[:, 1] / h)
            pts = pts + np.stack([dx, dy], 1)
        # Homogeneous coordinates: append 1, multiply by the inverse homography, divide by
        # the third component (the perspective division).
        hp = np.c_[pts, np.ones(len(pts))] @ np.linalg.inv(self.hom).T
        return hp[:, :2] / hp[:, 2:3]

    def to_card(self, pts: np.ndarray) -> np.ndarray:
        """Photo -> card coordinates through the homography only (no bend)."""
        pts = np.asarray(pts, np.float64).reshape(-1, 2)
        hp = np.c_[pts, np.ones(len(pts))] @ self.hom.T
        return hp[:, :2] / hp[:, 2:3]

    def side_point(self, i: int, t: np.ndarray) -> np.ndarray:
        """Card coordinates of side i at parameter t (clockwise, as in `Bend`)."""
        w, h = self.size
        t = np.asarray(t, np.float64)
        x, y = [(t * w, 0 * t), (w + 0 * t, t * h), ((1 - t) * w, h + 0 * t), (0 * t, (1 - t) * h)][i]
        return np.stack([x, y], -1)

    def side_scale(self, i: int) -> float:
        """Photo px per card px along side i (to express card-space sizes in photo px)."""
        a, b = self.quad[i], self.quad[(i + 1) % 4]
        return float(np.linalg.norm(b - a)) / (self.size[0] if i % 2 == 0 else self.size[1])

    def arcs(self) -> list[tuple[np.ndarray, float, float]]:
        """(centre, start angle, end angle) of the rounded corners TL TR BR BL in card
        coordinates; angles in image orientation (y down), each arc running clockwise."""
        w, h, r = *self.size, self.radius
        return [(np.array([r, r]), math.pi, 1.5 * math.pi), (np.array([w - r, r]), 1.5 * math.pi, 2 * math.pi),
                (np.array([w - r, h - r]), 0.0, 0.5 * math.pi), (np.array([r, h - r]), 0.5 * math.pi, math.pi)]

    def polygon(self, n_side: int = 200, n_arc: int = 16) -> np.ndarray:
        """The outline (tile 1b) as a closed polygon in photo coordinates: each corner arc
        followed by the straight side to the next arc, clockwise from the TL arc."""
        arcs = self.arcs()
        pts = []
        for k, (c, a0, a1) in enumerate(arcs):
            a = np.linspace(a0, a1, n_arc)
            pts.append(c + self.radius * np.stack([np.cos(a), np.sin(a)], 1))
            c2, b0, _ = arcs[(k + 1) % 4]
            start, end = pts[-1][-1], c2 + self.radius * np.array([math.cos(b0), math.sin(b0)])
            t = np.linspace(0, 1, n_side)[1:-1, None]
            pts.append(start + t * (end - start))
        return self.to_photo(np.concatenate(pts))


# ---------------------------------------------------------------------------- key points

@dataclass
class KeyPoint:
    kind: str  # edge | bend | corner
    where: str  # side name (edge, bend) or corner name
    x: float
    y: float
    weight: float  # edge: 1; bend: displacement it explains (photo px); corner: radius (photo px)

    def to_json(self) -> dict:
        return {"kind": self.kind, "where": self.where, "x": round(self.x, 2), "y": round(self.y, 2),
                "weight": round(self.weight, 2)}


def fit_profile(t: np.ndarray, p: np.ndarray) -> np.ndarray:
    """A bend profile (polynomial coefficients, highest power first) through k samples.

    With few samples the shape family is restricted, so that each point count still fixes
    the profile: 1 point = a symmetric bulge c·t(1-t) (zero at both corners); 2 points = a
    bulge plus a lean, a·t(1-t) + b·t²(1-t); 3-4 points = a free polynomial of degree k-1
    (needed for a curled corner, whose profile does not return to zero). More points (guides
    placed by hand) give a least-squares cubic: a `Bend` profile is at most cubic.
    """
    t, p = np.asarray(t, np.float64), np.asarray(p, np.float64)
    if len(t) == 1:
        c = p[0] / max(t[0] * (1 - t[0]), 1e-9)
        return np.array([-c, c, 0.0])
    if len(t) == 2:
        basis = np.stack([t * (1 - t), t * t * (1 - t)], 1)
        a, b = np.linalg.lstsq(basis, p, rcond=None)[0]
        return np.array([-b, b - a, a, 0.0])  # a t - a t² + b t² - b t³, highest power first
    return np.polyfit(t, p, min(len(t) - 1, 3))


def _bend_samples(prof: np.ndarray, t0: float, t1: float, k: int) -> np.ndarray:
    """Where to put k bend points on a side, within [t0, t1] (outside the corner arcs)."""
    ts = np.linspace(t0, t1, 201)
    p = np.abs(np.polyval(prof, ts))
    if k == 1:
        return ts[[int(np.argmax(p))]]
    if k == 2:  # the two largest local maxima of |p|, if far enough apart; else thirds
        peaks = [i for i in range(len(ts)) if p[i] >= p[max(i - 1, 0)] and p[i] >= p[min(i + 1, len(ts) - 1)]]
        peaks.sort(key=lambda i: -p[i])
        for j in peaks[1:]:
            if abs(ts[j] - ts[peaks[0]]) >= 0.25:
                return np.sort(ts[[peaks[0], j]])
        return t0 + (t1 - t0) * np.array([1 / 3, 2 / 3])
    return np.linspace(t0, t1, k)


def key_points(model: OutlineModel, tol: float = 0.5) -> list[KeyPoint]:
    """The fewest points that rebuild the model outline within `tol` photo px.

    * edge: 2 per side at t = 0.25 / 0.75 on the quad's side lines (homography only); the
      four lines meet in the quad corners, so these 8 points fix the quad.
    * bend: only on sides whose profile moves the edge by more than `tol`; as few points as
      the restricted shape families of `fit_profile` need to stay within `tol`.
    * corner: the 45° point of each rounded corner. The arc touches both sides, so this one
      point fixes its radius.
    """
    out: list[KeyPoint] = []
    for i, name in enumerate(SIDES):
        for t in (0.25, 0.75):
            x, y = model.to_photo(model.side_point(i, np.array([t])), bent=False)[0]
            out.append(KeyPoint("edge", name, float(x), float(y), 1.0))
    for i, name in enumerate(SIDES):
        scale = model.side_scale(i)
        if model.bend.max_abs(i) * scale <= tol:
            continue
        length = model.size[i % 2]  # width for top/bottom, height for left/right
        t0 = min(0.45, model.radius / length)  # keep off the corner arcs
        prof = np.asarray(model.bend.profiles[i], np.float64)
        # Points go between the corner arcs, but the arcs move with the profile near the side
        # ends too, so the fit is checked over the whole side. Profiles are at most cubic, so
        # 4 points always reproduce them exactly.
        ts = np.linspace(0, 1, 201)
        for k in range(1, 5):
            tk = _bend_samples(prof, t0, 1 - t0, k)
            err = np.abs(np.polyval(fit_profile(tk, np.polyval(prof, tk)), ts) - np.polyval(prof, ts)).max() * scale
            if err <= tol:
                break
        for x, y in model.to_photo(model.side_point(i, tk)):
            out.append(KeyPoint("bend", name, float(x), float(y), float(abs(np.polyval(prof, tk[0]))) * scale))
        # all points of a side share the side's largest displacement as weight
        peak = float(model.bend.max_abs(i)) * scale
        for kp in out[-len(tk):]:
            kp.weight = peak
    for k, ((c, a0, a1), name) in enumerate(zip(model.arcs(), CORNERS)):
        mid = (a0 + a1) / 2
        x, y = model.to_photo(c + model.radius * np.array([math.cos(mid), math.sin(mid)]))[0]
        out.append(KeyPoint("corner", name, float(x), float(y), model.radius * model.side_scale(k)))
    return out


def _side_coords(i: int, c: np.ndarray, size: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """Card points near side i -> (t along the side, clockwise; outward displacement)."""
    w, h = size
    return [(c[:, 0] / w, -c[:, 1]), (c[:, 1] / h, c[:, 0] - w), (1 - c[:, 0] / w, c[:, 1] - h),
            (1 - c[:, 1] / h, -c[:, 0])][i]


def fit_bend(quad: np.ndarray, size: tuple[int, int], bend_points: dict[str, np.ndarray]) -> Bend:
    """The bend profiles that bend points (photo coordinates, per side name) describe,
    relative to the quad. Sides without points stay straight.

    The points are mapped into card space through the quad's homography and fitted per side
    (`fit_profile`). A bent neighbour also shifts them *along* the side (the Coons blend moves
    x by the left/right profiles, y by top/bottom), which skews their t: two more rounds remove
    that shift with the current estimate and fit again, converging to well under 0.1 px.
    The picker's JS port (`src/web/lib/bend.js` fitBend) follows this step by step.
    """
    model = OutlineModel(np.asarray(quad, np.float64), size, Bend(), 0.0)
    w, h = size
    cards = {s: model.to_card(np.asarray(p, np.float64)) for s, p in bend_points.items() if len(p)}

    def fit(shift: bool) -> Bend:
        profiles = []
        for i, s in enumerate(SIDES):
            if s not in cards:
                profiles.append((0.0,))
                continue
            c = cards[s]
            if shift:
                dx, dy = bend_offset(size, model.bend, c[:, 0] / w, c[:, 1] / h)
                along = dx if i % 2 == 0 else dy  # the shift along the side (top/bottom: x)
                c = c - np.stack([along, 0 * along] if i % 2 == 0 else [0 * along, along], 1)
            t, off = _side_coords(i, c, size)
            profiles.append(tuple(fit_profile(t, off)))
        return Bend(tuple(profiles))

    model.bend = fit(False)
    for _ in range(2):
        model.bend = fit(True)
    return model.bend


def arc_radius(quad: np.ndarray, size: tuple[int, int], bend: Bend,
               corner_points: dict[str, np.ndarray]) -> float | None:
    """The corner radius (card px) that corner points (photo coordinates, per corner name)
    describe: on the 45° line through a corner, a point at distance d from the corner (along x
    and y) lies on an arc of radius d / (1 - 1/√2). Mean over the given corners; None without.
    """
    model = OutlineModel(np.asarray(quad, np.float64), size, bend, 0.0)
    w, h = size
    radii = []
    for k, name in enumerate(CORNERS):
        if name not in corner_points:
            continue
        bent = model.to_card(np.asarray(corner_points[name], np.float64))[0]
        # Undo the bend displacement: find q with q + offset(q) = bent (fixed-point iteration;
        # the offset changes slowly, so a few rounds converge).
        q = bent.copy()
        for _ in range(6):
            dx, dy = bend_offset(size, bend, np.array([q[0] / w]), np.array([q[1] / h]))
            q = bent - np.array([dx[0], dy[0]])
        corner = np.array([[0, 0], [w, 0], [w, h], [0, h]][k], np.float64)
        radii.append(float(np.mean(np.abs(q - corner))) / (1 - INV_SQRT2))
    return float(np.mean(radii)) if radii else None


def rebuild(points: list[KeyPoint], size: tuple[int, int], radius: float | None = None) -> OutlineModel:
    """The outline model that a set of key points describes (the inverse of `key_points`).

    The edge points give four lines, their intersections the quad. Bend points give each
    side's profile (`fit_bend`), corner points the radius (`arc_radius`; without them
    `radius`, else the standard ratio).
    """
    by = {(p.kind, p.where): [] for p in points}
    for p in points:
        by[(p.kind, p.where)].append([p.x, p.y])
    lines = [line_through(*np.asarray(by[("edge", s)], np.float64)[:2]) for s in SIDES]
    # A corner is where its two side lines meet: the cross product of two homogeneous lines.
    quad = []
    for a, b in ((0, 3), (0, 1), (2, 1), (2, 3)):
        x = np.cross(lines[a], lines[b])
        quad.append(x[:2] / x[2])
    quad = np.array(quad)
    bend = fit_bend(quad, size, {s: np.asarray(by[("bend", s)]) for s in SIDES if ("bend", s) in by})
    r = arc_radius(quad, size, bend, {c: np.asarray(by[("corner", c)]) for c in CORNERS if ("corner", c) in by})
    if r is None:
        r = radius if radius is not None else CORNER_RADIUS_RATIO * size[0]
    return OutlineModel(quad, size, bend, r)


# ---------------------------------------------------------------------------- comparison

def deviation(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """Symmetric (max, mean) distance between two closed polylines, in photo px: every
    vertex of one to the other polyline and vice versa."""
    (m1, s1), (m2, s2) = one_way(a, b), one_way(b, a)
    return max(m1, m2), (s1 * len(a) + s2 * len(b)) / (len(a) + len(b))


@dataclass
class Measured:
    base: np.ndarray  # (N, 2) model outline vertices the search started from
    points: np.ndarray  # (N, 2) edge found along each vertex's normal
    valid: np.ndarray  # (N,) a clear edge was found
    inlier: np.ndarray  # (N,) and it agrees with its neighbours


def measured_outline(model: OutlineModel, bgr: np.ndarray, field: GradientField | None = None,
                     n_side: int = 100, n_arc: int = 16) -> Measured:
    """The photo measured along the whole model outline, rounded corners included.

    For every vertex of the model polygon, the gradient-peak search of `refine.fit_side`
    runs along the outline's normal, picking the strong edge nearest to the model. A robust
    running median of the offsets then drops samples that jump away from their neighbours
    (reflections, background edges)."""
    base = model.polygon(n_side, n_arc)
    field = field or GradientField(bgr)
    s = field.scale
    # Outward normals from central differences of the clockwise polygon: n = (d.y, -d.x).
    d = np.roll(base, -1, 0) - np.roll(base, 1, 0)
    d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-12
    n = np.stack([d[:, 1], -d[:, 0]], 1)
    search = max(3.0, (0.01 * float(np.linalg.norm(model.quad[1] - model.quad[0])) + 3) * s)
    offs, val = normal_profile(field, base * s, n, search, search)
    sel, strong = peak_selections(val, offs)
    found, valid = peak_points(val, offs, sel["near"], base * s, n, strong, field.shape)
    found /= s
    off = np.einsum("ij,ij->i", found - base, n)  # signed offset along the normal (+ outward)
    # Running median over 15 neighbours (circular), ignoring invalid samples.
    m = len(off)
    med = np.full(m, np.nan)
    for i in range(m):
        window = [(i + j) % m for j in range(-7, 8)]
        vals = off[window][valid[window]]
        if len(vals):
            med[i] = np.median(vals)
    res = off - med
    ok = valid & np.isfinite(res)
    # Robust sigma: 1.4826 × median absolute deviation equals the standard deviation for
    # Gaussian noise, but outliers barely move it.
    sigma = 1.4826 * float(np.median(np.abs(res[ok]))) if ok.any() else 0.0
    local = np.abs(np.nan_to_num(res)) <= float(np.clip(3 * sigma, 0.75, 3.0))
    # A run of wrong edges (a background line, the inner frame) also agrees with its own
    # neighbours, so the offset must also stay near the typical offset from the model.
    centre = float(np.median(off[valid])) if valid.any() else 0.0
    spread = 1.4826 * float(np.median(np.abs(off[valid] - centre))) if valid.any() else 0.0
    near_model = np.abs(off - centre) <= max(3.0, 4 * spread)
    inlier = ok & local & near_model
    return Measured(base, found, valid, inlier)


def simplify(points: np.ndarray, tol: float = 1.0, closed: bool = True) -> np.ndarray:
    """Douglas–Peucker: keep a vertex only if dropping it would move the line by more than
    `tol` px. Straight runs collapse to their ends; curves keep more vertices."""
    pts = np.asarray(points, np.float32).reshape(-1, 1, 2)
    return cv2.approxPolyDP(pts, tol, closed).reshape(-1, 2).astype(np.float64)


def runs(mask: np.ndarray, bridge: int = 2, min_len: int = 3) -> list[np.ndarray]:
    """Index runs of a circular boolean mask: consecutive True entries, where gaps of up to
    `bridge` False entries are bridged. Returns index arrays in order along the outline;
    one run covering everything comes back whole."""
    m = len(mask)
    if mask.all():
        return [np.arange(m)]
    if not mask.any():
        return []
    # Start right after a real gap so that no run wraps around index 0 in two halves.
    idx = np.flatnonzero(mask)
    gaps = np.diff(np.r_[idx, idx[0] + m]) - 1
    start = idx[(int(np.argmax(gaps)) + 1) % len(idx)]
    order = (start + np.arange(m)) % m
    out, cur, miss = [], [], 0
    for i in order:
        if mask[i]:
            cur.append(i)
            miss = 0
        elif cur:
            miss += 1
            if miss > bridge:
                out.append(cur)
                cur, miss = [], 0
    if cur:
        out.append(cur)
    return [np.array(r) for r in out if len(r) >= min_len]


def simplify_measured(measured: Measured, tol: float = 1.0) -> list[np.ndarray]:
    """Douglas–Peucker per connected run of measured inliers. Where nothing was measured
    (hidden by a finger, a sleeve edge) the outline stays open instead of cutting across."""
    parts = runs(measured.inlier)
    if len(parts) == 1 and len(parts[0]) == len(measured.inlier):
        return [simplify(measured.points, tol, True)]
    return [simplify(measured.points[r], tol, False) for r in parts]


def one_way(pts: np.ndarray, poly: np.ndarray) -> tuple[float, float]:
    """(max, mean) distance from points to a closed polyline."""
    if len(pts) == 0:
        return float("nan"), float("nan")
    contour = np.asarray(poly, np.float32).reshape(-1, 1, 2)
    d = np.array([abs(cv2.pointPolygonTest(contour, (float(x), float(y)), True)) for x, y in pts])
    return float(d.max()), float(d.mean())


def densify(polyline: np.ndarray, step: float = 2.0, closed: bool = False) -> np.ndarray:
    """Points every `step` px along a polyline (to measure its segments, not just its vertices)."""
    p = np.asarray(polyline, np.float64)
    if closed:
        p = np.vstack([p, p[:1]])
    out = [p[:1]]
    for a, b in zip(p[:-1], p[1:]):
        n = max(1, int(np.linalg.norm(b - a) / step))
        out.append(a + (b - a) * (np.arange(1, n + 1) / n)[:, None])
    return np.concatenate(out)


def bezier_outline(model: OutlineModel, samples: int = 40) -> list[np.ndarray]:
    """The model outline as 8 cubic Bézier segments (each corner arc, then the side after it).

    Each segment keeps its end points (anchors) on the outline and its handles along the
    outline's tangent there, so neighbouring segments join smoothly. Only the two handle
    lengths are free; they are fitted by least squares to points along the true curve, which
    is linear in the lengths: B(u) = (B0+B1)·P0 + (B2+B3)·P3 + B1·α·T0 - B2·β·T3, with the
    Bernstein weights B0..B3 at chord-length parameters u. Returns (4, 2) control points each.
    """
    arcs = model.arcs()
    pieces = []
    for k, (c, a0, a1) in enumerate(arcs):
        pieces.append(lambda u, c=c, a0=a0, a1=a1: c + model.radius * np.stack(
            [np.cos(a0 + (a1 - a0) * u), np.sin(a0 + (a1 - a0) * u)], -1))
        c2, b0, _ = arcs[(k + 1) % 4]
        start = c + model.radius * np.array([math.cos(a1), math.sin(a1)])
        end = c2 + model.radius * np.array([math.cos(b0), math.sin(b0)])
        pieces.append(lambda u, s=start, e=end: s + np.asarray(u)[..., None] * (e - s))
    out = []
    for f in pieces:
        u = np.linspace(0, 1, samples)
        pts = model.to_photo(f(u))
        p0, p3 = pts[0], pts[-1]
        t0 = model.to_photo(f(np.array([1e-3])))[0] - p0
        t3 = p3 - model.to_photo(f(np.array([1 - 1e-3])))[0]
        t0 /= np.linalg.norm(t0) + 1e-12
        t3 /= np.linalg.norm(t3) + 1e-12
        chord = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        v = chord / max(chord[-1], 1e-9)
        b0, b1, b2, b3 = (1 - v) ** 3, 3 * v * (1 - v) ** 2, 3 * v * v * (1 - v), v ** 3
        a = np.concatenate([np.stack([b1 * t0[0], -b2 * t3[0]], 1), np.stack([b1 * t0[1], -b2 * t3[1]], 1)])
        rest = pts - (b0 + b1)[:, None] * p0 - (b2 + b3)[:, None] * p3
        alpha, beta = np.linalg.lstsq(a, np.concatenate([rest[:, 0], rest[:, 1]]), rcond=None)[0]
        out.append(np.array([p0, p0 + alpha * t0, p3 - beta * t3, p3]))
    return out


def bezier_points(segments: list[np.ndarray], n: int = 50) -> np.ndarray:
    """Dense points along Bézier segments (closed polyline)."""
    u = np.linspace(0, 1, n)[:-1, None]
    bern = [(1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3]
    return np.concatenate([sum(b * s[j] for j, b in enumerate(bern)) for s in segments])


def mesh(model: OutlineModel, boundary: np.ndarray, grid: tuple[int, int] = (3, 4)
         ) -> tuple[np.ndarray, np.ndarray]:
    """A triangle mesh of the card: Delaunay triangulation of the boundary points plus a few
    interior points (a grid in card space), keeping the triangles inside the boundary.

    Returns (vertices (N, 2), triangles (M, 3) vertex indices). Each triangle could be warped
    with its own affine map (a piecewise-affine warp), an alternative to homography + bend.
    """
    w, h = model.size
    gx, gy = grid
    inner = np.array([[w * i / gx, h * j / gy] for i in range(1, gx) for j in range(1, gy)], np.float64)
    verts = np.concatenate([np.asarray(boundary, np.float64), model.to_photo(inner)])
    lo, hi = verts.min(0) - 2, verts.max(0) + 2
    sub = cv2.Subdiv2D((int(lo[0]), int(lo[1]), int(hi[0] - lo[0]) + 2, int(hi[1] - lo[1]) + 2))
    for x, y in verts:
        sub.insert((float(x), float(y)))
    contour = np.asarray(boundary, np.float32).reshape(-1, 1, 2)
    tris = []
    for t in sub.getTriangleList().reshape(-1, 3, 2):
        # Subdiv2D adds three far-away helper vertices; triangles using them are dropped.
        idx = [int(np.argmin(np.linalg.norm(verts - p, axis=1))) for p in t]
        if any(np.linalg.norm(verts[i] - p) > 1e-3 for i, p in zip(idx, t)):
            continue
        cx, cy = t.mean(0)
        if cv2.pointPolygonTest(contour, (float(cx), float(cy)), False) >= 0:
            tris.append(idx)
    return verts, np.array(tris, np.int64).reshape(-1, 3)


@dataclass
class Representations:
    """All outline representations of one result, with their accuracy against the model."""

    model: OutlineModel
    outline: np.ndarray  # the model polygon (tile 1b)
    key: list[KeyPoint]
    key_rebuilt: np.ndarray
    measured: Measured
    simplified: list[np.ndarray]  # Douglas–Peucker per measured run (one closed run if no gaps)
    bezier: list[np.ndarray]
    mesh_vertices: np.ndarray
    mesh_triangles: np.ndarray
    stats: dict[str, dict]  # name -> {points, max, mean, ...}


def representations(r, tol: float = 0.5, dp_tol: float = 1.0) -> Representations:
    """Every representation of a pipeline result's outline, measured against tile 1b.

    Key points and Bézier are compared both ways (they describe the whole outline). The
    measured outline and its Douglas–Peucker thinning are compared one way, points to the
    outline, plus `coverage`: the share of the outline where a clear edge was measured.
    """
    model = OutlineModel.of(r)
    outline = model.polygon()
    key = key_points(model, tol)
    rebuilt = rebuild(key, model.size).polygon()
    if r.flat:  # a flat scan: the card is the image border, there is no edge to search
        ones = np.ones(len(outline), bool)
        measured = Measured(outline, outline, ones, ones)
    else:
        measured = measured_outline(model, r.image.bgr)
    simplified = simplify_measured(measured, dp_tol)
    bez = bezier_outline(model)
    # The mesh is built on the model outline (thinned): the measured one may have gaps.
    verts, tris = mesh(model, simplify(outline, dp_tol))

    def both(poly, count):
        mx, mean = deviation(poly, outline)
        return {"points": count, "max": round(mx, 2), "mean": round(mean, 2)}

    def one(pts, count):
        mx, mean = one_way(pts, outline)
        return {"points": count, "max": round(mx, 2), "mean": round(mean, 2)}

    coverage = round(float(measured.inlier.mean()), 3)
    dense = np.concatenate([densify(p, closed=len(simplified) == 1) for p in simplified]) if simplified else outline[:0]
    stats = {
        "key points": both(rebuilt, len(key)),
        "measured": one(measured.points[measured.inlier], int(measured.inlier.sum())) | {"coverage": coverage, "flat": bool(r.flat)},
        "Douglas–Peucker": one(dense, sum(len(p) for p in simplified)) | {"runs": len(simplified), "coverage": coverage},
        "Bézier": both(bezier_points(bez), len(bez) * 3),
        "mesh": {"points": len(verts), "triangles": len(tris)},
    }
    return Representations(model, outline, key, rebuilt, measured, simplified, bez, verts, tris, stats)
