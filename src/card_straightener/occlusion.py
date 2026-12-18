"""Occlusion mask: what covers the card (fingers, card stands, ...).

Diagnostic only: the mask does not change the outline or the output. Everything is computed
in card space (the de-bent card at a fixed working width, with a wide context margin), where
the card outline is a fixed rounded rectangle:

1. Rectify the card with context around it. Pixels from outside the photo are ignored, so a
   card cut off by the photo frame is not "occluded".
2. Outline samples: every few pixels along the outline, the median colour of a short profile
   just inside (the card's border strip) and just outside.
3. Crossings: something in front of the card changes both sides of the outline at the same
   place. The inside no longer looks like the card's strip nearby (*foreign*), and the outside
   changes too: it differs from the outside nearby, it continues the inside (the card's edge
   vanishes), or the depth map says it is nearer than the card. Glare changes only the inside,
   a changing background only the outside.
4. Depth (optional, `--depth`): the residual against a plane fitted to the card; nearer than
   the card is occluder evidence.
5. Growth into the card: GrabCut in a window around each crossing, seeded with "not card"
   outside the card and at the crossing, and "card" on the clean strip and far from the
   crossing. The window keeps the colour models local.
6. Beyond the outline: an occluder often hides the card's real edge, so the detected outline
   stops at it (a finger over a corner). With depth, nearer-than-card pixels in a narrow ring
   outside the outline that touch it are added.
7. Clean-up (components that touch a crossing or the outline and are not tiny), then the mask
   is mapped back to the photo through the outline model (exact, with bend).

Limits: clear acrylic stands change the card's strip about as much as the printed text in it,
so they are found only where they visibly alter the border.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field

import cv2
import numpy as np

from .outline import OutlineModel
from .signals import lab_float
from .warp import Bend, card_size, rectify, rounded_alpha

WORK_WIDTH = 600  # card width of the working canvas (px)
CONTEXT = 0.15  # context margin around the card, relative to the card width
STRIP = 0.03  # depth of the inside profile (the border strip), relative to the card width
STEP = 4.0  # spacing of the outline samples (working px)
NEIGHBOURS = 0.12  # outline length (relative to the card width) on each side compared with
REACH = 0.3  # how far an occluder may grow into the card from its crossing (relative to the width)
BEYOND = 0.06  # depth of the ring outside the outline where depth-near occluders count
MIN_AREA = 0.001  # smallest kept region, relative to the card area
MIN_REACH = 0.06  # a region without depth support must reach this far into the card (relative to the width) ...
MIN_CONTACT = 0.2  # ... or cross the outline over this length (relative to the width)
LONG_RUN = 0.5  # length (relative to the width) of an occluder along a side, such as a stand bar
FOREIGN = 12.0  # Lab distance from the usual strip colour nearby: something else covers the strip
OUTSIDE_CHANGE = 8.0  # the same for the colour just outside the outline
CONTINUOUS = 10.0  # Lab distance inside/outside below which the card's edge has vanished
NEAR = 0.06  # depth residual (0..1 relative depth) that counts as nearer than the card
SIDES = ("top", "right", "bottom", "left")


@dataclass
class Region:
    """One connected occluded part of the card."""

    name: str  # where it touches the card: "bottom edge", "bottom-left corner", "inside"
    fraction: float  # covered part of the card area
    beyond: float  # part beyond the detected outline (depth only), relative to the card area
    reach: float  # how far it reaches into the card, relative to the card width
    bbox: tuple[float, float, float, float]  # photo coordinates x0, y0, x1, y1
    depth: bool  # confirmed by the depth map (mostly nearer than the card)

    def to_json(self) -> dict:
        return {"name": self.name, "fraction": round(self.fraction, 4), "beyond": round(self.beyond, 4),
                "reach": round(self.reach, 3),
                "bbox": [round(v, 1) for v in self.bbox], "depth": self.depth}

    def describe(self) -> str:
        extra = ", continues beyond the outline" if self.beyond > 0.2 * max(self.fraction, 1e-9) else ""
        return f"{self.name} ({self.fraction:.1%}{extra})"


@dataclass
class Occlusion:
    photo_mask: np.ndarray  # uint8 0/255, photo size
    card_mask: np.ndarray  # uint8 0/255, output geometry (card size + output margin)
    regions: list[Region] = field(default_factory=list)
    crossings: list[np.ndarray] = field(default_factory=list)  # photo polylines where occluders cross the outline
    depth_used: bool = False

    @property
    def fraction(self) -> float:
        return float(sum(r.fraction for r in self.regions))

    def to_json(self) -> dict:
        return {"fraction": round(self.fraction, 4), "depth": self.depth_used,
                "regions": [r.to_json() for r in self.regions]}

    def describe(self) -> str:
        return "something covers the card at " + ", ".join(r.describe() for r in self.regions)


# --------------------------------------------------------------------------- helpers

def scaled_bend(bend: Bend, s: float) -> Bend:
    """The same bend for a card scaled by s (profiles are in card pixels)."""
    return Bend(tuple(tuple(np.asarray(c, np.float64) * s) for c in bend.profiles))


def outline_samples(size: tuple[int, int], margin: int, radius: float, step: float
                    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Points along the rounded card outline (canvas coordinates), their outward normals and
    side index (0 top .. 3 left; a corner arc counts to the side it leads into), clockwise
    from the top-left arc."""
    w, h = size
    m, r = float(margin), float(radius)
    centres = [(m + r, m + r), (m + w - r, m + r), (m + w - r, m + h - r), (m + r, m + h - r)]
    starts = [np.pi, 1.5 * np.pi, 0.0, 0.5 * np.pi]  # arc start angles (y down), each arc a quarter turn
    pts, nrm, side = [], [], []
    for k in range(4):
        c, a0 = np.array(centres[k]), starts[k]
        n_arc = max(2, int(np.ceil(0.5 * np.pi * r / step)))
        a = a0 + np.linspace(0, 0.5 * np.pi, n_arc, endpoint=False)
        d = np.stack([np.cos(a), np.sin(a)], 1)
        pts.append(c + r * d)
        nrm.append(d)
        side.append(np.full(n_arc, k))
        out = np.array([np.cos(a0 + 0.5 * np.pi), np.sin(a0 + 0.5 * np.pi)])  # normal of the following side
        p0 = c + r * out
        p1 = np.array(centres[(k + 1) % 4]) + r * out
        n_side = max(2, int(np.ceil(np.linalg.norm(p1 - p0) / step)))
        t = np.linspace(0, 1, n_side, endpoint=False)[:, None]
        pts.append(p0 + t * (p1 - p0))
        nrm.append(np.repeat(out[None], n_side, 0))
        side.append(np.full(n_side, k))
    return np.concatenate(pts), np.concatenate(nrm), np.concatenate(side)


def sample(img: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Nearest-pixel lookup at (..., 2) points, clipped to the image."""
    h, w = img.shape[:2]
    x = np.clip(np.round(pts[..., 0]).astype(int), 0, w - 1)
    y = np.clip(np.round(pts[..., 1]).astype(int), 0, h - 1)
    return img[y, x]


def local_difference(c: np.ndarray, ok: np.ndarray, side_idx: np.ndarray, win: int) -> np.ndarray:
    """Lab distance of each outline sample's colour from what is usual nearby: the median of
    its neighbours along the (closed) outline, up to `win` samples away with the closest two
    left out, or of its whole side, whichever is closer. An occluder covers only part of
    either, so one of them still shows the usual colour."""
    n = len(c)
    offsets = np.r_[-win:-2, 3:win + 1]
    nb = (np.arange(n)[:, None] + offsets[None]) % n  # (n, k) neighbour indices
    vals = np.where(ok[nb][..., None], c[nb], np.nan)
    usable = ok[nb].sum(1) >= 5
    with warnings.catch_warnings():  # rows without any usable neighbour give NaN (masked below)
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(vals, 1)
    out = np.where(usable, np.linalg.norm(c - med, axis=1), np.inf)
    for k in range(4):
        sk = ok & (side_idx == k)
        if sk.sum() >= 5:
            out = np.minimum(out, np.where(side_idx == k, np.linalg.norm(c - np.median(c[sk], 0), axis=1), np.inf))
    return out


def runs(flags: np.ndarray, min_len: int, gap: int) -> list[np.ndarray]:
    """Index runs of True on a closed loop: gaps up to `gap` are bridged, runs shorter than
    `min_len` dropped."""
    n = len(flags)
    if not flags.any():
        return []
    if flags.all():
        return [np.arange(n)]
    f = flags.copy()
    idx = np.nonzero(f)[0]
    for a, b in zip(idx, np.roll(idx, -1)):  # bridge small gaps (cyclic)
        d = (b - a) % n
        if 1 < d <= gap + 1:
            f[(a + np.arange(1, d)) % n] = True
    start = int(np.argmin(f))  # start scanning at a False position, so no run wraps around
    out, cur = [], []
    for i in (start + np.arange(n)) % n:
        if f[i]:
            cur.append(i)
        elif cur:
            out.append(np.array(cur))
            cur = []
    if cur:
        out.append(np.array(cur))
    return [r for r in out if len(r) >= min_len]


def group_boxes(boxes: list[list[int]]) -> list[list[int]]:
    """Indices of overlapping boxes (x0, y0, x1, y1), grouped transitively."""
    groups: list[list[int]] = []
    for i, b in enumerate(boxes):
        hit = [g for g in groups if any(b[0] < boxes[j][2] and boxes[j][0] < b[2] and b[1] < boxes[j][3]
                                        and boxes[j][1] < b[3] for j in g)]
        merged = [i] + [j for g in hit for j in g]
        groups = [g for g in groups if g not in hit] + [merged]
    return groups


def plane_residual(depth: np.ndarray, inside: np.ndarray) -> np.ndarray | None:
    """Depth minus a robust plane fitted over `inside` (positive = nearer than the card)."""
    ys, xs = np.nonzero(inside)
    if len(xs) < 200:
        return None
    sel = np.linspace(0, len(xs) - 1, min(len(xs), 20000)).astype(int)
    xs, ys = xs[sel], ys[sel]
    z = depth[ys, xs].astype(np.float64)
    a = np.column_stack([xs, ys, np.ones_like(xs)]).astype(np.float64)
    keep = np.ones(len(z), bool)
    for _ in range(3):  # trimmed fit: occluders are outliers of the card plane
        coef, *_ = np.linalg.lstsq(a[keep], z[keep], rcond=None)
        res = z - a @ coef
        mad = 1.4826 * float(np.median(np.abs(res[keep]))) + 1e-6
        keep = np.abs(res) < 2.5 * mad
    gy, gx = np.mgrid[0:depth.shape[0], 0:depth.shape[1]]
    return depth - (coef[0] * gx + coef[1] * gy + coef[2]).astype(np.float32)


def region_name(comp: np.ndarray, size: tuple[int, int], margin: int) -> str:
    """Where a component touches the card: an edge, a corner (two adjacent edges) or inside."""
    w, h = size
    ys, xs = np.nonzero(comp)
    tol = 0.06 * w
    touch = [ys.min() - margin < tol, margin + w - xs.max() < tol, margin + h - ys.max() < tol, xs.min() - margin < tol]
    names = [s for s, t in zip(SIDES, touch) if t]
    if not names:
        return "inside"
    vertical = [n for n in names if n in ("top", "bottom")]
    horizontal = [n for n in names if n in ("left", "right")]
    if len(vertical) == 1 and len(horizontal) == 1:
        return f"{vertical[0]}-{horizontal[0]} corner"
    return " and ".join(f"{n} edge" for n in names)


# --------------------------------------------------------------------------- detection

def detect_occlusion(bgr: np.ndarray, quad: np.ndarray, bend: Bend, radius_ratio: float,
                     out_size: tuple[int, int], out_margin: int = 0,
                     depth: np.ndarray | None = None, depth_quad: np.ndarray | None = None,
                     debug: dict | None = None) -> Occlusion:
    """Mask of whatever covers the card given by `quad` + `bend` (photo coordinates; the bend
    in output card pixels of `out_size`). `depth` with `depth_quad` (the quad in the depth
    map's coordinates) adds depth evidence. `debug` receives intermediate images."""
    # 1. Card space with context.
    size = card_size(WORK_WIDTH)
    w, h = size
    s = w / out_size[0]
    m = round(CONTEXT * w)
    wb = scaled_bend(bend, s)
    img, cov = rectify(bgr, quad, size, m, wb)
    valid = cv2.erode(cov, np.ones((5, 5), np.uint8)) > 127
    card = rounded_alpha(size, m, radius_ratio) > 127
    lab = lab_float(img)
    strip = STRIP * w

    # 4. Depth: nearer than the card's plane (computed first: it also confirms crossings).
    near = np.zeros_like(card)
    depth_used = False
    if depth is not None and depth_quad is not None:
        dd, dcov = rectify(depth.astype(np.float32), depth_quad, size, m, wb)
        inner = cv2.erode(card.astype(np.uint8), np.ones((int(2 * strip), int(2 * strip)), np.uint8)) > 0
        inner &= dcov > 127
        res = plane_residual(dd, inner)
        if res is not None:
            rms = float(np.sqrt(np.mean(res[inner] ** 2)))
            near = (res > max(NEAR, 3 * rms)) & (dcov > 127)
            depth_used = True

    # 2. Outline samples: colour just inside (the strip) and just outside.
    pts, nrm, side_idx = outline_samples(size, m, radius_ratio * w, STEP)
    k_in = np.arange(3, max(4, int(strip) - 1), 2.0)
    k_out = np.arange(3, 11, 2.0)
    p_in = pts[:, None] - nrm[:, None] * k_in[None, :, None]
    p_out = pts[:, None] + nrm[:, None] * k_out[None, :, None]
    ok = sample(valid, p_in).all(1) & sample(valid, p_out).all(1)
    c_in = np.median(sample(lab, p_in), 1)
    c_out = np.median(sample(lab, p_out), 1)
    near_in = sample(near, p_in).mean(1) >= 0.5
    near_out = sample(near, p_out).mean(1) >= 0.5

    # 3. Crossings: both sides of the outline change at the same place.
    win = int(round(NEIGHBOURS * w / STEP))
    foreign = ok & (local_difference(c_in, ok, side_idx, win) > FOREIGN)
    edge_gone = ok & (np.linalg.norm(c_in - c_out, axis=1) < CONTINUOUS)
    # The same with lightness counting half: an occluder is often lit differently inside and
    # outside (shading, glare on the card behind it), while its hue stays.
    hue_continues = ok & (np.linalg.norm((c_in - c_out) * [0.5, 1, 1], axis=1) < CONTINUOUS)
    outside_changes = ok & (local_difference(c_out, ok, side_idx, win) > OUTSIDE_CHANGE)
    # An occluder along a whole side (a stand bar) is not foreign to its neighbours, but the
    # card's edge vanishes under it, and its colour is not the card's usual strip colour.
    usual = np.median(c_in[ok], 0) if ok.any() else np.zeros(3, np.float32)
    # (lightness again half: a silver border under glare varies mostly in lightness)
    unusual = ok & (np.linalg.norm((c_in - usual) * [0.5, 1, 1], axis=1) > FOREIGN)
    crossing = foreign & (edge_gone | outside_changes | near_in | near_out)
    # Only long runs count for the second kind: a stand bar covers much of a side, while a dark
    # card on a dark background of a similar hue gives the same signal in short stretches.
    for run in runs(hue_continues & unusual, min_len=int(np.ceil(LONG_RUN * w / STEP)), gap=2):
        crossing[run] = True
    crossing_runs = runs(crossing, min_len=2, gap=2)

    # Seeds along the strip: the inside profile of crossing points (occluder) and of clean
    # points (card: the edge is visible and the strip looks like its neighbours).
    def strokes(prof: np.ndarray, sel: np.ndarray) -> np.ndarray:
        out = np.zeros(card.shape, np.uint8)
        for a, b in zip(prof[sel, 0], prof[sel, -1]):
            cv2.line(out, tuple(int(v) for v in np.round(a)), tuple(int(v) for v in np.round(b)), 1, 3)
        return out.astype(bool) & valid
    clean = ok & ~foreign & ~edge_gone & ~near_in
    occ_seed = strokes(p_in, crossing) & card
    card_seed = strokes(p_in, clean) & card
    # Just outside: the occluder continues at a crossing; elsewhere it is the background.
    occ_out_seed = strokes(p_out, crossing) & ~card
    bg_seed = strokes(p_out, clean & ~near_out) & ~card

    outside_dist = cv2.distanceTransform((~card).astype(np.uint8), cv2.DIST_L2, 5)
    ring = ~card & (outside_dist <= BEYOND * w) & valid
    beyond = np.zeros_like(card)

    # 5. Growth into the card: one GrabCut per group of crossings whose windows overlap, at half
    # resolution (an occluder is a large shape; this keeps the step fast).
    reach = REACH * w
    zones, boxes = [], []
    for run in crossing_runs:
        zone = np.zeros(card.shape, np.uint8)
        cv2.polylines(zone, [np.round(pts[run]).astype(np.int32)], False, 1, max(3, int(2 * strip)))
        ys, xs = np.nonzero(zone)
        zones.append(zone.astype(bool))
        boxes.append([max(0, int(xs.min() - reach)), max(0, int(ys.min() - reach)),
                      min(card.shape[1], int(xs.max() + reach)), min(card.shape[0], int(ys.max() + reach))])
    groups = group_boxes(boxes)
    zone_all = np.zeros(card.shape, bool)
    occ = np.zeros(card.shape, bool)
    for members in groups:
        zone = np.logical_or.reduce([zones[i] for i in members])
        zone_all |= zone
        x0, y0 = min(boxes[i][0] for i in members), min(boxes[i][1] for i in members)
        x1, y1 = max(boxes[i][2] for i in members), max(boxes[i][3] for i in members)
        roi = (slice(y0, y1), slice(x0, x1))
        far = cv2.distanceTransform((~zone[roi]).astype(np.uint8), cv2.DIST_L2, 5)
        c, v = card[roi], valid[roi]
        gc = np.full(c.shape, cv2.GC_PR_FGD, np.uint8)
        gc[~c & v] = cv2.GC_BGD
        gc[c & (far > 0.9 * reach)] = cv2.GC_FGD
        gc[card_seed[roi]] = cv2.GC_FGD
        gc[c & near[roi]] = cv2.GC_PR_BGD
        gc[occ_seed[roi] & zone[roi]] = cv2.GC_BGD
        small = (max(1, (x1 - x0) // 2), max(1, (y1 - y0) // 2))
        gc_s = cv2.resize(gc, small, interpolation=cv2.INTER_NEAREST)
        if not (gc_s == cv2.GC_BGD).any() or not np.isin(gc_s, (cv2.GC_FGD, cv2.GC_PR_FGD)).any():
            continue
        bgd_model, fgd_model = np.zeros((1, 65)), np.zeros((1, 65))
        try:
            cv2.grabCut(cv2.resize(img[roi], small, interpolation=cv2.INTER_AREA), gc_s, None,
                        bgd_model, fgd_model, 4, cv2.GC_INIT_WITH_MASK)
        except cv2.error:
            continue
        not_card = cv2.resize(np.isin(gc_s, (cv2.GC_BGD, cv2.GC_PR_BGD)).astype(np.uint8), (x1 - x0, y1 - y0),
                              interpolation=cv2.INTER_LINEAR) > 0
        found = not_card & c & v
        occ[roi] |= found
        # 6a. The same occluder just outside the outline: occluder (the part found inside and the
        # outside profile at the crossing) against the background (the outside profile elsewhere).
        if found.sum() < MIN_AREA * w * h:
            continue
        gc2 = np.full(c.shape, cv2.GC_PR_BGD, np.uint8)
        gc2[c] = cv2.GC_BGD
        gc2[found] = cv2.GC_FGD
        gc2[occ_out_seed[roi] & zone[roi]] = cv2.GC_PR_FGD
        gc2[bg_seed[roi]] = cv2.GC_BGD
        gc2[~v] = cv2.GC_BGD
        gc2_s = cv2.resize(gc2, small, interpolation=cv2.INTER_NEAREST)
        if not (gc2_s == cv2.GC_FGD).any() or not (gc2_s == cv2.GC_BGD).any():
            continue
        bgd_model, fgd_model = np.zeros((1, 65)), np.zeros((1, 65))
        try:
            cv2.grabCut(cv2.resize(img[roi], small, interpolation=cv2.INTER_AREA), gc2_s, None,
                        bgd_model, fgd_model, 4, cv2.GC_INIT_WITH_MASK)
        except cv2.error:
            continue
        occluder = cv2.resize(np.isin(gc2_s, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8), (x1 - x0, y1 - y0),
                              interpolation=cv2.INTER_LINEAR) > 0
        beyond[roi] |= occluder & ring[roi]

    # 6b. Beyond the outline with depth: depth-near pixels in a ring outside the card that touch it and
    # continue into the card (occluded or nearer there too). A table in front of a standing
    # card is nearer as well, but does not reach into the card.
    dist_in = cv2.distanceTransform(card.astype(np.uint8), cv2.DIST_L2, 5)
    if depth_used:
        n_b, lbl_b = cv2.connectedComponents((near & ring).astype(np.uint8), connectivity=8)
        rim = ring & (outside_dist <= 3)
        inner = occ | (near & card & (dist_in <= 2 * strip))
        for i in range(1, n_b):
            comp = lbl_b == i
            if (comp & rim).sum() >= 3 * STEP and (cv2.dilate(comp.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & inner).sum() >= 3 * STEP:
                beyond |= comp

    # 7. Clean-up: smooth, keep components that touch a crossing or (beyond) the outline.
    occ8 = cv2.morphologyEx(occ.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    occ8 = cv2.morphologyEx(occ8, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    occ8 = occ8.astype(bool) & card
    # Outside parts count only where they hang together with an occluded part inside.
    n_b, lbl_b = cv2.connectedComponents((occ8 | beyond).astype(np.uint8), connectivity=8)
    keep = np.unique(lbl_b[occ8 | (beyond & near)])
    occ8 = (occ8 | beyond) & np.isin(lbl_b, keep[keep > 0])
    n, lbl, stats, _ = cv2.connectedComponentsWithStats(occ8.astype(np.uint8), connectivity=8)
    card_area = float(card.sum())
    model = OutlineModel(np.asarray(quad, np.float64), out_size, bend, radius_ratio * out_size[0])
    photo_mask = np.zeros(bgr.shape[:2], np.uint8)
    canvas = np.zeros(card.shape, np.uint8)
    regions: list[Region] = []
    for i in range(1, n):
        comp = lbl == i
        if stats[i, cv2.CC_STAT_AREA] < MIN_AREA * card_area or not (comp & (zone_all | beyond)).any():
            continue
        contours, _ = cv2.findContours(comp.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        filled = (cv2.drawContours(np.zeros_like(canvas), contours, -1, 255, -1) > 0) & (card | ring)  # holes filled
        inside = filled & card
        reach_in = float(dist_in[inside].max() / w) if inside.any() else 0.0
        confirmed = bool(depth_used and near[filled].mean() > 0.3)
        grown = cv2.dilate(filled.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
        contact = float(sample(grown, pts[crossing]).sum() * STEP / w)
        # Art or foil reaching the card's edge can look foreign in the strip; an occluder is
        # nearer than the card, reaches well into it, or runs along the outline for a while.
        if not confirmed and reach_in < MIN_REACH and contact < MIN_CONTACT:
            continue
        canvas[filled] = 255
        # Card -> photo through the outline model (with bend, exactly as the output).
        polys = [model.to_photo((cnt.reshape(-1, 2).astype(np.float64) - m) / s) for cnt in contours]
        cv2.fillPoly(photo_mask, [np.round(p * 4).astype(np.int32) for p in polys], 255, cv2.LINE_AA, shift=2)
        allp = np.concatenate(polys)
        regions.append(Region(region_name(filled, size, m), float(inside.sum() / card_area),
                              float((filled & ~card).sum() / card_area), reach_in,
                              (*allp.min(0).tolist(), *allp.max(0).tolist()), confirmed))
    photo_mask = np.where(photo_mask > 127, 255, 0).astype(np.uint8)
    regions.sort(key=lambda r: -(r.fraction + r.beyond))

    # Output geometry: the canvas at the output scale, cropped to the card plus the output margin.
    ow, oh = out_size
    om = out_margin * s  # output margin in working px
    pad = max(0, int(np.ceil(om - m)) + 1)
    big = cv2.copyMakeBorder(canvas, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
    x0 = m + pad - om
    aff = np.float32([[1 / s, 0, -x0 / s], [0, 1 / s, -x0 / s]])
    cm = cv2.warpAffine(big, aff, (ow + 2 * out_margin, oh + 2 * out_margin), flags=cv2.INTER_LINEAR)
    card_mask = np.where(cm > 127, 255, 0).astype(np.uint8)
    # Crossings of the reported regions only (those of dropped candidates would only confuse).
    kept = cv2.dilate(canvas, np.ones((9, 9), np.uint8)) > 0
    crossings = [model.to_photo((pts[r] - m) / s) for r in crossing_runs if sample(kept, pts[r]).any()]
    if debug is not None:
        debug.update(img=img, card=card, near=near, mask=canvas, points=pts, crossing=crossing,
                     foreign=foreign, outside_changes=outside_changes, edge_gone=edge_gone, runs=crossing_runs,
                     occ_seed=occ_seed, card_seed=card_seed, margin=m, valid=valid, beyond=beyond)
    return Occlusion(photo_mask, card_mask, regions, crossings, depth_used)
