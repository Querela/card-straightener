"""Debug grid: one row of tiles per image showing every intermediate step.

All overlays are drawn in original image coordinates (working-image signals are scaled
back), so every tile can be compared directly with the input photo.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

from .pipeline import Result, side_profile
from .warp import Bend, bend_displacement, card_rect, rectify
from .outline import OutlineModel, Representations, representations

TITLE_H = 26
FONT = cv2.FONT_HERSHEY_SIMPLEX
GREEN, RED, YELLOW, CYAN, MAGENTA, WHITE, GRAY = (60, 220, 60), (60, 60, 230), (0, 220, 255), (255, 220, 0), (255, 0, 255), (255, 255, 255), (150, 150, 150)
RANK_COLORS = [GREEN, YELLOW, (0, 140, 255), MAGENTA, CYAN, (200, 120, 255)]


class Tile:
    """An image resized to a fixed height plus a mapping from original coordinates."""

    def __init__(self, img: np.ndarray, height: int, orig_size: tuple[int, int] | None = None):
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        h, w = img.shape[:2]
        self.s_img = height / h
        self.img = cv2.resize(img, (max(1, round(w * self.s_img)), height), interpolation=cv2.INTER_AREA)
        ow = orig_size[0] if orig_size else w
        self.s = self.img.shape[1] / ow  # original coordinates -> tile pixels

    def pt(self, p) -> tuple[int, int]:
        return int(round(p[0] * self.s)), int(round(p[1] * self.s))

    def poly(self, pts, color, thickness=2, closed=True):
        arr = np.array([self.pt(p) for p in pts], np.int32)
        cv2.polylines(self.img, [arr], closed, color, thickness, cv2.LINE_AA)

    def line(self, a, b, color, thickness=1):
        cv2.line(self.img, self.pt(a), self.pt(b), color, thickness, cv2.LINE_AA)

    def dot(self, p, color, r=2):
        cv2.circle(self.img, self.pt(p), r, color, -1, cv2.LINE_AA)

    def text(self, s: str, p, color=WHITE, scale=0.45):
        put_text(self.img, s, self.pt(p), color, scale)


def put_text(img, s, org, color=WHITE, scale=0.45, thickness=1):
    cv2.putText(img, s, org, FONT, scale, (0, 0, 0), thickness + 2, cv2.LINE_AA)
    cv2.putText(img, s, org, FONT, scale, color, thickness, cv2.LINE_AA)


def titled(img: np.ndarray, title: str) -> np.ndarray:
    bar = np.full((TITLE_H, img.shape[1], 3), 40, np.uint8)
    put_text(bar, title, (6, 18), WHITE, 0.5)
    return np.vstack([bar, img])


def extend_line(l: np.ndarray, size: tuple[int, int]) -> tuple[np.ndarray, np.ndarray] | None:
    """Clip an infinite homogeneous line to the image rectangle."""
    w, h = size
    pts = []
    for border in ([1, 0, 0], [1, 0, -w], [0, 1, 0], [0, 1, -h]):
        p = np.cross(l, border)
        if abs(p[2]) > 1e-9:
            x, y = p[0] / p[2], p[1] / p[2]
            if -1 <= x <= w + 1 and -1 <= y <= h + 1:
                pts.append(np.array([x, y]))
    if len(pts) < 2:
        return None
    pts.sort(key=lambda q: (q[0], q[1]))
    return pts[0], pts[-1]


def dim(img: np.ndarray, f: float = 0.45) -> np.ndarray:
    return (img.astype(np.float32) * f).astype(np.uint8)


def checkerboard(h: int, w: int, cell: int = 12) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    c = (((yy // cell) + (xx // cell)) % 2).astype(np.uint8)
    return np.dstack([np.where(c, 200, 150)] * 3).astype(np.uint8)


def on_checkerboard(img: np.ndarray) -> np.ndarray:
    if img.ndim == 3 and img.shape[2] == 4:
        a = img[..., 3:4].astype(np.float32) / 255
        bg = checkerboard(*img.shape[:2])
        return (img[..., :3] * a + bg * (1 - a)).astype(np.uint8)
    return img


# --------------------------------------------------------------------------- tiles

def tile_input(r: Result, h: int) -> np.ndarray:
    t = Tile(r.image.bgr, h)
    if r.refinement.initial is not None and not r.flat:
        t.poly(r.refinement.initial, YELLOW, 1)
    t.poly(r.quad, GREEN, 2)
    for name, p in zip(("TL", "TR", "BR", "BL"), r.quad):
        t.dot(p, RED, 4)
        t.text(name, p + np.array([6, -6]) / t.s)
    return titled(t.img, "1 input: final quad (green), candidate (yellow)")


def card_outline(r: Result, n_side: int = 200) -> np.ndarray:
    """The exact output crop (rounded card, de-bent) as a polygon in photo coordinates.

    Points along the rounded rectangle of the output are mapped through the same transform
    the output uses (homography + bend, see `outline.OutlineModel`), so the outline includes
    bend correction and content alignment.
    """
    return OutlineModel.of(r).polygon(n_side)


def fit_overlay(r: Result, white: float = 0.7, tint_background: bool = True) -> np.ndarray:
    """Review image: the photo with the extracted card area whitened (the card shows
    faintly through) and the rest tinted red, so missed card parts (unwhitened card
    border) and included background (whitened background) stand out."""
    img = r.image.bgr.astype(np.float32)
    mask = np.zeros(img.shape[:2], np.uint8)
    if r.flat:
        mask[:] = 1
    else:
        cv2.fillPoly(mask, [np.round(card_outline(r) * 4).astype(np.int32)], 1, cv2.LINE_AA, shift=2)
    inside = mask.astype(bool)[..., None]
    card = img * (1 - white) + 255 * white
    bg = img * 0.65 + np.array([40, 40, 255], np.float32) * 0.35 if tint_background else img
    return np.where(inside, card, bg).clip(0, 255).astype(np.uint8)


def tile_fit(r: Result, h: int) -> np.ndarray:
    return titled(Tile(fit_overlay(r), h).img, "1b fit check: card whitened, background red")


KIND_COLORS = {"edge": GREEN, "bend": (0, 160, 255), "corner": MAGENTA}


def draw_key_points(t: Tile, rep: Representations, big: int = 4) -> None:
    """Key points by kind (colour) and weight (size, brightness): edge points are the
    baseline; bend and corner points grow with the displacement / radius they explain."""
    for kp in rep.key:
        base = np.array(KIND_COLORS[kp.kind], np.float64)
        f = 1.0 if kp.kind == "edge" else float(np.clip(0.55 + kp.weight / 20, 0.55, 1.0))
        r = big if kp.kind == "edge" else round(big * (0.8 + 0.6 * f))
        cv2.circle(t.img, t.pt((kp.x, kp.y)), r + 1, (0, 0, 0), -1, cv2.LINE_AA)
        cv2.circle(t.img, t.pt((kp.x, kp.y)), r, tuple(int(c) for c in base * f), -1, cv2.LINE_AA)


def tile_outline_points(r: Result, h: int) -> np.ndarray:
    rep = representations(r)
    t = Tile(dim(r.image.bgr, 0.5), h)
    t.poly(rep.outline, GRAY, 1)
    draw_key_points(t, rep)
    st = rep.stats["key points"]
    return titled(t.img, f"1c key points: {st['points']}, rebuilt within {st['max']:.1f} px")


def _panel(r: Result, rep: Representations, width: int, title: str, draw, crop_corners=(0, 2)) -> np.ndarray:
    """One panel of `outline_points_image`: the photo (dimmed) with `draw(tile)` on top and,
    below it, enlarged crops of two corners drawn with the same function."""
    img = r.image.bgr
    t = Tile(dim(img, 0.5), round(width * img.shape[0] / img.shape[1]), (img.shape[1], img.shape[0]))
    t.poly(rep.outline, GRAY, 1)
    draw(t)
    arc_points = [kp for kp in rep.key if kp.kind == "corner"]
    crops = []
    for k in crop_corners:
        # Centred on the arc's 45° point, wide enough to show the arc and a bit of both sides.
        c = np.array([arc_points[k].x, arc_points[k].y])
        half = max(24.0, 1.6 * arc_points[k].weight)
        x0, y0 = int(round(c[0] - half)), int(round(c[1] - half))
        x1, y1 = x0 + int(round(2 * half)), y0 + int(round(2 * half))
        # Square crop; parts outside the photo (corners at the image border) are padded black.
        pad = int(round(2 * half)) + 1
        padded = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0))
        side = width // len(crop_corners) - 2
        z = Tile(dim(padded[y0 + pad:y1 + pad, x0 + pad:x1 + pad], 0.5), side, (x1 - x0, y1 - y0))
        z.pt = lambda p, x0=x0, y0=y0, z=z: (int(round((p[0] - x0) * z.s)), int(round((p[1] - y0) * z.s)))
        z.poly(rep.outline, GRAY, 1)
        draw(z, big=True)
        cv2.rectangle(t.img, t.pt((x0, y0)), t.pt((x1, y1)), WHITE, 1)
        crops += [z.img, np.zeros((side, 2, 3), np.uint8)]
    strip = np.hstack(crops[:-1])
    strip = cv2.copyMakeBorder(strip, 2, 0, 0, max(0, width - strip.shape[1]), cv2.BORDER_CONSTANT, value=(0, 0, 0))
    return titled(np.vstack([t.img, strip[:, :width]]), title)


def outline_points_image(r: Result, width: int = 520, rep: Representations | None = None) -> np.ndarray:
    """Four outline representations side by side, each against the tile-1b outline (grey):
    key points, measured + Douglas–Peucker, Bézier, triangle mesh (see docs/outline.md)."""
    rep = rep or representations(r)
    st = rep.stats
    def key(t, big=False):
        t.poly(rep.key_rebuilt, (0, 200, 255), 1)
        draw_key_points(t, rep, 6 if big else 4)

    def measured(t, big=False):
        m = rep.measured
        for p, ok, inl in zip(m.points, m.valid, m.inlier):
            if ok:
                t.dot(p, (90, 140, 90) if inl else (60, 60, 160), 2 if big else 1)
        for part in rep.simplified:
            t.poly(part, CYAN, 1, closed=len(rep.simplified) == 1)
            for p in part:
                t.dot(p, CYAN, 4 if big else 2)

    def bezier(t, big=False):
        from .outline import bezier_points
        t.poly(bezier_points(rep.bezier), YELLOW, 1)
        for seg in rep.bezier:
            t.line(seg[0], seg[1], GRAY)
            t.line(seg[3], seg[2], GRAY)
            for hp in seg[1:3]:
                cv2.circle(t.img, t.pt(hp), 4 if big else 2, YELLOW, 1, cv2.LINE_AA)
            a = t.pt(seg[0])
            k = 4 if big else 3
            cv2.rectangle(t.img, (a[0] - k, a[1] - k), (a[0] + k, a[1] + k), WHITE, -1)

    def meshed(t, big=False):
        v = rep.mesh_vertices
        for tri in rep.mesh_triangles:
            t.poly(v[tri], (200, 160, 60), 1)
        for p in v:
            t.dot(p, WHITE, 3 if big else 2)

    def fmt(name):
        return f"{st[name]['points']} pts, max {st[name]['max']:.1f} / mean {st[name]['mean']:.2f} px"

    dp = st["Douglas–Peucker"]
    measured_title = ("flat scan (image border) -> " if st["measured"]["flat"] else
                      f"measured ({dp['coverage']:.0%} covered) -> ")
    panels = [
        _panel(r, rep, width, f"key points (orange line: rebuilt): {fmt('key points')}", key),
        _panel(r, rep, width, f"{measured_title}Douglas-Peucker {fmt('Douglas–Peucker')}", measured),
        _panel(r, rep, width, f"Bezier: 8 segments, {fmt('Bézier')}", bezier),
        _panel(r, rep, width, f"mesh: {st['mesh']['points']} vertices, {st['mesh']['triangles']} triangles", meshed),
    ]
    sep = np.zeros((panels[0].shape[0], 4, 3), np.uint8)
    return np.hstack([panels[0], sep, panels[1], sep, panels[2], sep, panels[3]])


def tile_edges(r: Result, h: int) -> np.ndarray:
    t = Tile(r.signals.canny, h)
    return titled(t.img, "2 edges: colour Canny (B/W)")


def tile_lines(r: Result, h: int) -> np.ndarray:
    sig, sc = r.signals, r.image.scale
    t = Tile(dim(r.image.bgr), h, r.image.size)
    for x1, y1, x2, y2 in sig.segments:
        t.line(np.array([x1, y1]) / sc, np.array([x2, y2]) / sc, CYAN, 1)
    size = r.image.size
    for m in sig.lines[:24]:
        l = m.line.copy()
        l[2] /= sc  # scale homogeneous line to original coordinates
        seg = extend_line(l, size)
        if seg:
            hue = int(m.angle) % 180
            col = tuple(int(c) for c in cv2.cvtColor(np.uint8([[[hue, 200, 255]]]), cv2.COLOR_HSV2BGR)[0, 0])
            t.line(*seg, col, 1)
    for s in r.refinement.sides:
        seg = extend_line(s.line, size)
        if seg:
            t.line(*seg, GREEN, 2)
    for p in r.quad:
        t.dot(p, RED, 5)
    return titled(t.img, f"3 lines: {len(sig.segments)} LSD segs, {len(sig.lines)} major (extended)")


def tile_background(r: Result, h: int) -> np.ndarray:
    sig, sc = r.signals, r.image.scale
    heat = cv2.applyColorMap((sig.fg_prob * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    blend = cv2.addWeighted(r.image.work, 0.35, heat, 0.65, 0)
    t = Tile(blend, h, r.image.size)
    contours, _ = cv2.findContours(sig.grabcut, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for c in contours:
        if len(c) > 10:
            t.poly(c.reshape(-1, 2) / sc, CYAN, 1)
    w, hh = r.image.size
    ring = 0.03 * min(w, hh)
    t.poly([(ring, ring), (w - ring, ring), (w - ring, hh - ring), (ring, hh - ring)], WHITE, 1)
    return titled(t.img, "4 background model: fg prob (heat), GrabCut (cyan)")


def tile_contours(r: Result, h: int) -> np.ndarray:
    sig, sc = r.signals, r.image.scale
    t = Tile(dim(r.image.bgr), h, r.image.size)
    colors = {"edges": CYAN, "grabcut": YELLOW, "fg": MAGENTA}
    for item in sig.contours:
        t.poly(item["contour"] / sc, colors.get(item["source"], WHITE), 1)
        t.poly(item["hull"] / sc, colors.get(item["source"], WHITE), 2)
    return titled(t.img, "5 contours+hulls: edges/grabcut/fg")


def tile_candidates(r: Result, h: int, n: int = 6) -> np.ndarray:
    sc = r.image.scale
    t = Tile(dim(r.image.bgr, 0.6), h, r.image.size)
    shown = r.candidates[:n]
    for rank in reversed(range(len(shown))):
        c = shown[rank]
        t.poly(c.quad / sc, RANK_COLORS[rank], 3 if rank == 0 else 1)
    y = 14
    for rank, c in enumerate(shown):
        tm = c.terms
        put_text(t.img, f"#{rank} {c.score:.3f} {c.source[:12]} e{tm['edge']:.2f} r{tm['ratio_dev']:+.2f} "
                        f"bg{tm['bg_out']:.2f}", (4, y + TITLE_H * 0), RANK_COLORS[rank], 0.38)
        y += 14
    return titled(t.img, f"6 candidates: top {len(shown)} of {len(r.candidates)}")


def tile_corners(r: Result, h: int) -> np.ndarray:
    """2x2 zoomed crops around the final corners with refined lines and edge samples."""
    img = r.image.bgr
    lens = np.linalg.norm(np.roll(r.quad, -1, 0) - r.quad, axis=1)
    half = int(max(24, 0.09 * lens.mean()))
    cell = h // 2
    out = np.zeros((2 * cell, 2 * cell, 3), np.uint8)
    for i, p in enumerate(r.quad):
        x0, y0 = int(p[0]) - half, int(p[1]) - half
        crop = np.zeros((2 * half, 2 * half, 3), np.uint8)
        sx0, sy0 = max(0, x0), max(0, y0)
        sx1, sy1 = min(img.shape[1], x0 + 2 * half), min(img.shape[0], y0 + 2 * half)
        if sx1 > sx0 and sy1 > sy0:
            crop[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = img[sy0:sy1, sx0:sx1]
        z = cell / (2 * half)
        crop = cv2.resize(crop, (cell, cell), interpolation=cv2.INTER_CUBIC)
        off = np.array([x0, y0])
        for s in r.refinement.sides:
            for q, v, inl in zip(s.points, s.valid, s.inlier):
                c = GREEN if inl else (RED if v else GRAY)
                qq = (q - off) * z
                if 0 <= qq[0] < cell and 0 <= qq[1] < cell:
                    cv2.circle(crop, (int(qq[0]), int(qq[1])), 2, c, -1)
        a, b = (r.quad[(i - 1) % 4] - off) * z, (r.quad[(i + 1) % 4] - off) * z
        c0 = (p - off) * z
        for e in (a, b):
            cv2.line(crop, (int(c0[0]), int(c0[1])), (int(e[0]), int(e[1])), YELLOW, 1, cv2.LINE_AA)
        cv2.circle(crop, (int(c0[0]), int(c0[1])), 4, RED, 1, cv2.LINE_AA)
        put_text(crop, ("TL", "TR", "BR", "BL")[i], (4, 16))
        row, col = (0, 0) if i == 0 else (0, 1) if i == 1 else (1, 1) if i == 2 else (1, 0)
        out[row * cell:(row + 1) * cell, col * cell:(col + 1) * cell] = crop
    return titled(out, "7 corners: edge samples inlier/outlier/none")


def tile_depth(r: Result, h: int) -> np.ndarray:
    sig = r.signals
    if sig is None or sig.depth is None:
        img = np.full((h, int(h * 0.75), 3), 30, np.uint8)
        put_text(img, "no depth map", (10, 30))
        put_text(img, "scripts/download_models.py depth", (10, 55), GRAY, 0.4)
        put_text(img, "then --depth", (10, 75), GRAY, 0.4)
        return titled(img, "8 depth (optional)")
    heat = cv2.applyColorMap((sig.depth * 255).astype(np.uint8), cv2.COLORMAP_TURBO)
    t = Tile(heat, h, r.image.size)
    t.poly(r.quad, WHITE, 1)
    dm = r.depth_metrics
    if dm:
        put_text(t.img, f"plane rms {dm.get('depth_plane_rms', 0):.3f}", (4, 16))
        put_text(t.img, f"card {dm.get('depth_card_mean', 0):.2f} ring {dm.get('depth_ring_mean', 0):.2f}", (4, 32))
    return titled(t.img, "8 depth (near = red)")


def tile_rectified(r: Result, h: int) -> np.ndarray:
    img = r.rectified_dbg.copy()
    m = r.dbg_margin
    w, hh = r.card_size
    cv2.rectangle(img, (m, m), (m + w, m + hh), GREEN, 1)
    # Measured (pre-correction) side profiles, exaggerated x5 to make bends visible.
    for s, (p, d, n) in zip(r.bend_sides, (((m, m), (1, 0), (0, -1)), ((m + w, m), (0, 1), (1, 0)),
                                           ((m + w, m + hh), (-1, 0), (0, 1)), ((m, m + hh), (0, -1), (-1, 0)))):
        length = w if s.name in ("top", "bottom") else hh
        for t_, res, inl in zip(s.t, s.residual, s.inlier):
            if inl:
                q = np.array(p) + np.array(d) * t_ * length + np.array(n) * res * 5
                cv2.circle(img, (int(q[0]), int(q[1])), 1, MAGENTA, -1)
    # Corner evaluator: expected rounded outline (colour = verdict) and best-fitting position (cyan).
    for c in r.corners:
        col = GREEN if c.verdict == "ok" else YELLOW if c.verdict in ("off", "hidden") else RED
        for q in c.template["points"]:
            cv2.circle(img, (int(q[0]), int(q[1])), 1, col, -1)
        if c.verdict != "ok":
            for q in c.template["best"]:
                cv2.circle(img, (int(q[0]), int(q[1])), 1, CYAN, -1)
    t = Tile(img, h)
    for c in r.corners:
        if c.verdict != "ok":
            put_text(t.img, f"{c.name} {c.verdict} shift {c.shift[0]:+.0f},{c.shift[1]:+.0f}",
                     (4, t.img.shape[0] - 8 - 14 * ("TL", "TR", "BR", "BL").index(c.name)), YELLOW, 0.38)
    bc = r.analysis.metrics.get("boundary_contrast", {})
    if bc:
        put_text(t.img, "edge dE " + " ".join(f"{k[0]}{v:.0f}" for k, v in bc.items()), (4, 16), WHITE, 0.4)
    return titled(t.img, "9 rectified + context, bend x5 (magenta)")


STRESS_FULL = 0.01  # displacement (fraction of the card width) shown at full intensity


def stress_bend(r: Result) -> tuple[Bend, list[str]]:
    """Bend to visualise and a per-side label: the applied (converged) correction where the
    card was de-bent, else the measured shape of well-supported sides (too small or not
    applied), so sub-threshold bending is visible too."""
    w, _ = r.card_size
    rect = card_rect(r.card_size, r.dbg_margin)
    profiles, labels = [], []
    for i, f in enumerate(r.bend_sides):
        if r.bend.max_abs(i) > 0:
            coef, kind = r.bend.profiles[i], "fixed"
        else:
            coef = side_profile(f, rect, i, w)
            coef, kind = ((0.0,), "n/a") if coef is None else (tuple(coef), "seen")
        profiles.append(coef)
        peak = float(np.abs(np.polyval(np.asarray(coef), np.linspace(0, 1, 41))).max())
        labels.append(f"{f.name[0]} {peak / w:.2%} {kind}")
    return Bend(tuple(profiles)), labels


def tile_stress(r: Result, h: int) -> np.ndarray:
    """Optional: bending as a heat overlay on the uncorrected rectified card.

    Only the four edges are observed; the interior is the Coons blend of their bulges,
    i.e. the displacement de-bending removes. Intensity is on a fixed scale (full at
    STRESS_FULL of the card width), so images can be compared; contours at 0.25/0.5/1 %.
    """
    w, ch = r.card_size
    m = r.dbg_margin
    if r.flat or not r.bend_sides:
        img = np.full((h, int(h * 0.75), 3), 30, np.uint8)
        put_text(img, "flat input: no bend measured", (10, 30))
        return titled(img, "9b bend stress")
    base, _ = rectify(r.image.bgr, r.quad, (w, ch), m)  # uncorrected: the bulges are visible
    bend, labels = stress_bend(r)
    dx, dy = bend_displacement((w, ch), m, bend)
    mag = np.hypot(dx, dy) / w  # fraction of the card width
    inside = np.zeros(mag.shape, bool)
    inside[m:m + ch, m:m + w] = True
    level = np.clip(mag / STRESS_FULL, 0, 1)
    heat = cv2.applyColorMap((level * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    alpha = (0.15 + 0.6 * level)[..., None] * inside[..., None] * (level[..., None] > 0.02)
    img = (dim(base, 0.8) * (1 - alpha) + heat * alpha).astype(np.uint8)
    for frac, col in ((0.0025, GRAY), (0.005, YELLOW), (0.01, RED)):
        cs, _ = cv2.findContours(((mag >= frac) & inside).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(img, cs, -1, col, 1)
    cv2.rectangle(img, (m, m), (m + w, m + ch), GREEN, 1)
    t = Tile(img, h)
    put_text(t.img, f"max {mag[inside].max():.2%} of width", (4, 16), WHITE, 0.4)
    for i, s_ in enumerate(labels):
        put_text(t.img, s_, (4, 32 + 15 * i), WHITE, 0.38)
    # Legend: 0 .. STRESS_FULL
    bar = cv2.applyColorMap(np.linspace(0, 255, t.img.shape[1] - 8).astype(np.uint8)[None].repeat(8, 0),
                            cv2.COLORMAP_INFERNO)
    t.img[-14:-6, 4:-4] = bar
    put_text(t.img, "0", (4, t.img.shape[0] - 18), WHITE, 0.35)
    put_text(t.img, f"{STRESS_FULL:.0%}", (t.img.shape[1] - 30, t.img.shape[0] - 18), WHITE, 0.35)
    return titled(t.img, "9b bend stress (contours .25/.5/1%)")


def tile_output(r: Result, h: int) -> np.ndarray:
    t = Tile(on_checkerboard(r.output), h)
    oh, ow = r.output.shape[:2]
    if r.layout is not None:  # detected text lines, in card coordinates (+ margin)
        m = r.options.margin
        cw, ch = r.card_size
        for b in r.layout.boxes:
            p0 = (m + b.x * cw, m + b.y * ch)
            p1 = (m + (b.x + b.w) * cw, m + (b.y + b.h) * ch)
            t.poly([p0, (p1[0], p0[1]), p1, (p0[0], p1[1])], CYAN, 1)
    put_text(t.img, f"{ow}x{oh}", (4, 16))
    label = f", layout: {r.layout.label}" if r.layout is not None else ""
    return titled(t.img, f"10 output{label}")


def tile_metrics(r: Result, h: int, width: int = 420) -> np.ndarray:
    img = np.full((h, width, 3), 25, np.uint8)
    m = r.analysis.metrics
    lines = [
        (f"{r.path.name}", WHITE),
        (f"ratio {m.get('ratio', 0):.3f} ({m.get('ratio_deviation', 0):+.1%})  conf {m.get('confidence', 0):.2f}", WHITE),
        (f"rot2d {m.get('rotation_2d_deg', 0):+.1f}  tilt3d {m.get('tilt_3d_deg', 0):.1f}  "
         f"f={m.get('focal_px', 0):.0f}{'' if m.get('focal_estimated') else ' (assumed)'}", WHITE),
    ]
    if "side_support" in m:
        lines.append(("support " + " ".join(f"{k[0]}{v:.2f}" for k, v in m["side_support"].items()), WHITE))
    if "bend" in m:
        lines.append(("bend    " + " ".join(f"{k[0]}{v:+.3f}" for k, v in m["bend"].items()), WHITE))
    if "frame_margins" in m:
        lines.append(("margins " + " ".join(f"{k[0]}{v:.2f}" for k, v in m["frame_margins"].items()), WHITE))
    li = m.get("lighting", {})
    if li:
        lines.append((f"L {li['brightness']:.0f} std {li['contrast']:.0f} glare {li['glare_frac']:.1%} "
                      f"sharp {li['sharpness']:.0f} uneven {li['illumination_range']:.2f}", WHITE))
    c = m.get("content", {})
    if "content_skew_deg" in c:
        lines.append((f"inner lines {c['content_lines']}: skew {c['content_skew_deg']:+.2f} deg "
                      f"(top {c.get('content_skew_top_deg', 0):+.2f} bottom {c.get('content_skew_bottom_deg', 0):+.2f})", WHITE))
    if r.layout is not None:
        lines.append((f"layout {r.layout.label}: {r.layout.text_lines} text lines, title {r.layout.title_lines}", WHITE))
    lines.append((f"time {r.timings.get('total', 0):.1f}s  bend fix {'yes' if r.bend.active else 'no'}", GRAY))
    lines.append(("", WHITE))
    if not r.analysis.warnings:
        lines.append(("no warnings", GREEN))
    for wr in r.analysis.warnings:
        col = YELLOW if wr["severity"] == "info" else RED
        msg = f"[{wr['code']}] {wr['message']}"
        while msg:
            lines.append((msg[:52], col))
            msg = "   " + msg[52:] if len(msg) > 52 else ""
    y = 20
    for s, col in lines:
        put_text(img, s, (8, y), col, 0.45)
        y += 19
    return titled(img, "11 measurements & warnings")


def build_row(r: Result, height: int = 420, stress: bool = False) -> np.ndarray:
    """All tiles for one result side by side (`stress`: add the optional bend-stress tile)."""
    tiles = [tile_input(r, height), tile_fit(r, height), tile_outline_points(r, height)]
    if r.signals is not None:
        tiles += [tile_edges(r, height), tile_lines(r, height), tile_background(r, height),
                  tile_contours(r, height), tile_candidates(r, height), tile_corners(r, height),
                  tile_depth(r, height)]
    tiles.append(tile_rectified(r, height))
    if stress:
        tiles.append(tile_stress(r, height))
    tiles += [tile_output(r, height), tile_metrics(r, height)]
    sep = np.full((height + TITLE_H, 4, 3), 0, np.uint8)
    parts = []
    for t in tiles:
        parts += [t, sep]
    return np.hstack(parts[:-1])


def stack_rows(rows: list[np.ndarray], max_width: int = 6000) -> np.ndarray:
    """Stack rows of different widths into one overview image (left aligned)."""
    width = max(r.shape[1] for r in rows)
    out = []
    for row in rows:
        out.append(cv2.copyMakeBorder(row, 0, 6, 0, width - row.shape[1], cv2.BORDER_CONSTANT, value=(0, 0, 0)))
    grid = np.vstack(out)
    if grid.shape[1] > max_width:
        s = max_width / grid.shape[1]
        grid = cv2.resize(grid, (max_width, math.ceil(grid.shape[0] * s)), interpolation=cv2.INTER_AREA)
    return grid
