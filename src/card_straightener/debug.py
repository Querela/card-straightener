"""Debug grid: one row of tiles per image showing every intermediate step.

All overlays are drawn in original image coordinates (working-image signals are scaled
back), so every tile can be compared directly with the input photo.
"""

from __future__ import annotations

import math
import textwrap
from pathlib import Path

import cv2
import numpy as np

from .pipeline import Result, side_profile
from .warp import Bend, bend_displacement, card_rect, rectify
from .outline import OutlineModel, Representations, representations

TITLE_H = 26
FONT = cv2.FONT_HERSHEY_SIMPLEX
GREEN, RED, YELLOW, CYAN, MAGENTA, WHITE, GRAY = (60, 220, 60), (60, 60, 230), (0, 220, 255), (255, 220, 0), (255, 0, 255), (255, 255, 255), (150, 150, 150)
ORANGE = (0, 140, 255)
RANK_COLORS = [GREEN, YELLOW, ORANGE, MAGENTA, CYAN, (200, 120, 255)]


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


def put_text(img, s, org, color=WHITE, scale=0.45, thickness=1, outline: int = 1):
    """Text with a dark outline for contrast on any background: use this for all outlined text.

    The outline is the same text, shifted by `outline` px in each direction: a thicker stroke is
    drawn with wider glyphs by OpenCV 5, so a thick dark copy under the text would drift away from
    it along the line (ghost letters at the end). On a BGRA image (a picker layer) text and
    outline are opaque."""
    x, y = org
    opaque = (255,) if img.ndim == 3 and img.shape[2] == 4 else ()
    dark, color = (0, 0, 0) + opaque, tuple(color)[:3] + opaque
    for dx in (-outline, 0, outline):
        for dy in (-outline, 0, outline):
            if dx or dy:
                cv2.putText(img, s, (x + dx, y + dy), FONT, scale, dark, thickness, cv2.LINE_AA)
    cv2.putText(img, s, (x, y), FONT, scale, color, thickness, cv2.LINE_AA)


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


def occlusion_overlay(r: Result) -> np.ndarray:
    """Review image of the occlusion mask: the fit check (card whitened, background red, a
    little lighter) with covered parts magenta (crossings and edge crossings are drawn by the tile)."""
    img = fit_overlay(r, white=0.55)
    occ = r.occlusion
    if occ is None:
        return img
    m = occ.photo_mask > 127
    img[m] = (img[m] * 0.35 + np.array(MAGENTA, np.float32) * 0.65).astype(np.uint8)
    return img


def tile_occlusion(r: Result, h: int) -> np.ndarray:
    t = Tile(occlusion_overlay(r), h)
    occ = r.occlusion
    for line in occ.crossings:
        t.poly(line, YELLOW, 2, closed=False)
    for pts in occ.edges:
        for p in pts:
            t.dot(p, ORANGE, 1)
    lines = [f"{rg.name} " + (f"{rg.fraction:.1%}" if rg.fraction >= 0.001 else f"{rg.fraction:.2%}")
             + (" +depth" if rg.depth else "") + (" +edges" if "edges" in rg.cues else "")
             for rg in occ.regions[:5]] or ["nothing found"]
    for k, s in enumerate(lines):
        put_text(t.img, s, (6, 18 + 18 * k), WHITE, 0.5)
    hb = t.img.shape[0]
    put_text(t.img, "crossings: colour yellow,", (6, hb - 26), YELLOW, 0.45)
    put_text(t.img, "edges orange", (6, hb - 8), ORANGE, 0.45)
    depth = ", with depth" if occ.depth_used else ""
    return titled(t.img, f"1d occlusion: magenta{depth}")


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
    width = t.img.shape[1]  # the photo tile's own width (its height is rounded, so it can be a pixel narrower)
    strip = cv2.copyMakeBorder(strip, 2, 0, 0, max(0, width - strip.shape[1]), cv2.BORDER_CONSTANT, value=(0, 0, 0))
    return titled(np.vstack([t.img, strip[:, :width]]), title)


def outline_points_image(r: Result, width: int = 520, rep: Representations | None = None) -> np.ndarray:
    """Four outline representations side by side, each against the tile-1b outline (grey):
    key points, measured + Douglas–Peucker, Bézier, triangle mesh (see docs/outline.md)."""
    rep = rep or representations(r)
    st = rep.stats

    # One drawing function per representation (`big`: larger marks).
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

    # The four panels in a row.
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


def compare_image(bgr: np.ndarray, cmp, title: str = "", width: int = 900) -> np.ndarray:
    """Where a pipeline outline and a reference outline differ (`card-straightener extract --compare`):
    the dimmed photo, red where only the pipeline's outline covers it (background taken in),
    cyan where only the reference's does (card cut off), both outlines as thin lines; below,
    enlarged crops of the reference's four corners and of the largest deviation.
    `cmp` is a `picks.Comparison`."""
    from .picks import DIFF_PIPELINE, DIFF_REFERENCE

    base = dim(bgr, 0.5)
    for value, color in ((DIFF_PIPELINE, RED), (DIFF_REFERENCE, CYAN)):
        sel = cmp.mask == value
        base[sel] = (0.35 * base[sel] + 0.65 * np.array(color)).astype(np.uint8)
    h_img, w_img = bgr.shape[:2]

    def draw(t, thick=1):
        t.poly(cmp.reference, CYAN, thick)
        t.poly(cmp.pipeline, RED, thick)

    t = Tile(base, round(width * h_img / w_img), (w_img, h_img))
    draw(t)
    m = cmp.metrics
    R = cmp.reference
    # crop centres: the middle of each corner arc of the reference outline (it starts each of
    # the 4 equal parts of the polygon, see picks.compare), and the point of largest deviation
    from .picks import N_ARC

    per = len(R) // 4
    centres = [R[k * per + N_ARC // 2] for k in range(4)] + [np.asarray(m["at_xy"])]
    diag = float(np.linalg.norm(R.max(0) - R.min(0)))
    half = max(20.0, 0.035 * diag)
    side = width // 5 - 2
    pad = int(round(2 * half)) + 1
    padded = cv2.copyMakeBorder(base, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    crops = []
    for j, c in enumerate(centres):
        x0, y0 = int(round(c[0] - half)), int(round(c[1] - half))
        x1, y1 = x0 + int(round(2 * half)), y0 + int(round(2 * half))
        z = Tile(padded[y0 + pad:y1 + pad, x0 + pad:x1 + pad].copy(), side, (x1 - x0, y1 - y0))
        z.pt = lambda p, x0=x0, y0=y0, z=z: (int(round((p[0] - x0) * z.s)), int(round((p[1] - y0) * z.s)))
        draw(z)
        put_text(z.img, ("TL", "TR", "BR", "BL", f"max: {m['at']}")[j], (4, 14), WHITE, 0.4)
        cv2.rectangle(t.img, t.pt((x0, y0)), t.pt((x1, y1)), YELLOW if j == 4 else WHITE, 1)
        crops += [z.img, np.zeros((side, 2, 3), np.uint8)]
    strip = np.hstack(crops[:-1])
    width = t.img.shape[1]  # the photo tile's own width (its height is rounded, so it can be a pixel narrower)
    strip = cv2.copyMakeBorder(strip, 2, 0, 0, max(0, width - strip.shape[1]), cv2.BORDER_CONSTANT, value=(0, 0, 0))
    head = (f"{title}: " if title else "") + (f"corners max {m['corners_max_px']:.1f} px, outline max {m['outline_max_px']:.1f} px "
                                              f"at {m['at']}, IoU {m['iou']:.4f} | red: pipeline only, cyan: reference only")
    return titled(np.vstack([t.img, strip[:, :width]]), head)


def blend(base: np.ndarray, layer: np.ndarray) -> np.ndarray:
    """A BGRA layer over a picture of the same size."""
    a = layer[..., 3:4].astype(np.float32) / 255
    return (base.astype(np.float32) * (1 - a) + layer[..., :3].astype(np.float32) * a).astype(np.uint8)


def over_photo(r: Result, layer: np.ndarray, width: int) -> np.ndarray:
    """A picker layer over the dimmed photo, at most `width` wide."""
    h, w = layer.shape[:2]
    out = blend(cv2.resize(dim(r.image.bgr), (w, h), interpolation=cv2.INTER_AREA), layer)
    return cv2.resize(out, (width, round(h * width / w)), interpolation=cv2.INTER_AREA) if w > width else out


def cards_image(r: Result, width: int = 1400) -> np.ndarray | None:
    """The "cards" layer (the cards and the masked pass, plan 21) over the dimmed photo; None when
    the photo has one card and the masked pass did not run."""
    from .layers import available_layers, layer_cards  # layers imports this module

    if "cards" not in available_layers(r):
        return None
    return titled(over_photo(r, layer_cards(r), width), f"cards and masked pass: {r.path.name}")


def snap_plot(rec, i: int, w: int, h: int) -> np.ndarray:
    """Edge strength across side i of the border snap: outside the card left of 0, inside right."""
    img = np.full((h, w, 3), 25, np.uint8)
    lo, hi = float(rec.offsets[0]), float(rec.offsets[-1])
    top, bottom = 34, h - 24

    def at(off: float, s: float) -> tuple[int, int]:
        return round((off - lo) / (hi - lo) * (w - 1)), round(bottom - s * (bottom - top))

    # search windows: the inner border line, and (once the width is known) the edge outside it
    windows = [(0.02, 0.07, 0.8)] + ([(-rec.border - 0.016, -rec.border + 0.012, 0.5)] if rec.border is not None else [])
    for a, b, strength in windows:
        cv2.rectangle(img, at(max(a, lo), 1), at(min(b, hi), 0), (60, 60, 60), -1)
        cv2.line(img, at(max(a, lo), strength), at(min(b, hi), strength), GRAY, 1)
    cv2.line(img, at(0, 0), at(0, 1), YELLOW, 1)
    if rec.border is not None:
        for y in range(top, bottom, 10):  # dashed, as in the card picture
            x = at(rec.border, 0)[0]
            cv2.line(img, (x, y), (x, y + 4), WHITE, 1)
    cv2.polylines(img, [np.array([at(o, s) for o, s in zip(rec.offsets, rec.profiles[i])], np.int32)], False, CYAN, 2, cv2.LINE_AA)

    def strength_at(off: float) -> float:
        return float(rec.profiles[i][np.argmin(np.abs(rec.offsets - off))])

    for off in rec.inner[i]:
        cv2.circle(img, at(off, strength_at(off)), 5, WHITE, 1, cv2.LINE_AA)
    notes = []
    for off, longer, used in rec.outer_edges(i):
        color = GREEN if used else RED if longer else ORANGE
        cv2.circle(img, at(off, strength_at(off)), 6, color, -1, cv2.LINE_AA)
        notes.append((f"{-off * rec.frame.size[0]:+.0f} px " + ("moved here" if used else "runs on" if longer else "not used"), color))
    put_text(img, ("top", "right", "bottom", "left")[i], (8, 20), WHITE, 0.6)
    for k, (s, color) in enumerate(notes):
        put_text(img, s, (90 + 190 * k, 20), color, 0.5)
    for off in np.arange(math.ceil(lo * 50) / 50, hi, 0.02):
        x = at(off, 0)[0]
        cv2.line(img, (x, bottom), (x, bottom + 4), GRAY, 1)
        put_text(img, f"{off:+.0%}" if abs(off) > 1e-9 else "0", (min(max(x - 12, 2), w - 34), h - 6), GRAY, 0.4)
    return img


def steps_image(r: Result, max_width: int = 4700) -> np.ndarray | None:
    """`steps.jpg`: a large panel per step that adjusted the outline on the rectified card (or
    decided not to), the glare mask and the candidate decisions (plan 27). The drawings are those
    of the picker layers, here over the rectified card as the step saw it. None for a flat or given
    outline, where no step ran."""
    from . import layers as L  # layers imports this module
    from .analysis import content_lines, lines_skew
    from .steps import Frame

    st = r.steps
    if not any((st.snap, st.level, st.align, st.anchor)):
        return None
    w, h = r.card_size
    height = round(1.33 * h)  # of every panel

    def panel(frame: Frame, title: str, text: list[str], draw) -> np.ndarray:
        """The rectified card with `draw(view)` on it; the report lines are above the picture."""
        m = round(0.15 * w)
        img = frame.picture(r.image.bgr, m)
        c = L.Canvas((img.shape[1], img.shape[0]), max(img.shape))
        draw(L.View(c, frame, m))
        return framed(blend(dim(img, 0.7), c.img), title, text)

    def framed(img: np.ndarray, title: str, text: list[str]) -> np.ndarray:
        chars = max(20, int(img.shape[1] / 9.6))
        lines = [part for s in text for part in textwrap.wrap(s, chars, subsequent_indent="   ")]
        head = np.full((30 + 22 * len(lines), img.shape[1], 3), 25, np.uint8)
        for k, s in enumerate(lines):
            put_text(head, s, (8, 24 + 22 * k), WHITE, 0.5)
        return titled(np.vstack([head, img]), title)

    # Candidate decisions, on the photo.
    panels = []
    if r.decisions:
        c = L.Canvas(r.image.size)
        L.draw_decisions(c, r)
        photo = over_photo(r, c.img, 10**6)
        scale = min(height / photo.shape[0], 1400 / photo.shape[1])
        photo = cv2.resize(photo, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        panels.append(framed(photo, "candidate decisions: before yellow (numbered), chosen green", L.decisions_text(r)))

    # The check: the outlines compared, on the card as the final one shows it, and the most similar known design there.
    if st.check is not None:
        panels.append(panel(Frame(r.quad, r.card_size, r.bend), "outlines compared with the known designs: the thick one taken", L.compared_text(r),
                            lambda v: L.draw_compared(v, r)))
    if L.shows_print(r):
        text: list[str] = []
        shown = panel(Frame(r.quad, r.card_size, r.bend), "known print on the straightened card: lines of the most similar design green where the card has them", [],
                      lambda v: text.extend(L.draw_print(v, r)))
        panels.append(framed(shown, "", text))

    # What the learned card finder saw.
    if r.found is not None:
        photo = over_photo(r, L.layer_found(r), 10**6)
        scale = min(height / photo.shape[0], 1400 / photo.shape[1])
        photo = cv2.resize(photo, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        panels.append(framed(photo, "learned cards: seen cyan, used as the start green", L.found_text(r)))

    # Border snap: the moved sides, and the edge strength profiles they were chosen from.
    if st.snap is not None:
        panels.append(panel(st.snap.frame, "border snap: before yellow, after green, edge strength cyan", L.snap_text(st.snap),
                            lambda v: L.draw_snap(v, st.snap)))
        plots = np.vstack([snap_plot(st.snap, i, 640, height // 4) for i in range(4)])
        panels.append(titled(plots, "border snap: edge strength across each side (0 = the side, + = inside)"))

    # Alignment: the inner lines before it, and measured again on the final card.
    if st.level is not None or st.align is not None:
        first = (st.level or st.align).frame
        panels.append(panel(first, "align: inner lines, before yellow, after green", L.align_text(r), lambda v: L.draw_align(v, r)))
        final = Frame(r.quad, r.card_size, r.bend)
        lines = content_lines(final.picture(r.image.bgr, 0))
        skew = lines_skew(lines, h)
        text = ([f"{skew['content_lines']} inner lines, mean {skew['content_skew_deg']:+.2f} deg"] if "content_skew_deg" in skew
                else ["too few inner lines"])

        def after(v):
            v.outline(final, GREEN, 2)
            if lines:
                L.draw_lines(v, final, *lines)

        panels.append(panel(final, "inner lines of the final card", text, after))

    # Corner anchor: the four corners enlarged.
    if st.anchor is not None:
        panels.append(framed(corner_crops(r, height // 2), "corner anchor: corner shape cyan (used) or grey, before yellow, after green",
                             L.anchor_text(st.anchor)))
    final = Frame(r.quad, r.card_size, r.bend)

    # Glare, on the final card.
    share = r.analysis.metrics.get("lighting", {}).get("glare_frac", 0.0)
    panels.append(panel(final, "glare: clipped highlights cyan", [f"{share:.1%} of the card"], lambda v: L.draw_glare(v, r)))

    # Rows of panels, top aligned, no wider than max_width.
    rows, row, used = [], [], 0
    for p in panels:
        if row and used + p.shape[1] > max_width:
            rows.append(row)
            row, used = [], 0
        row.append(p)
        used += p.shape[1] + 6
    rows.append(row)

    # Pad the panels of a row to the same height and stack the rows.
    out = []
    for row in rows:
        tall = max(p.shape[0] for p in row)
        out.append(np.hstack([cv2.copyMakeBorder(p, 0, tall - p.shape[0], 0, 6, cv2.BORDER_CONSTANT) for p in row]))
    return stack_rows(out, max_width + 2000)


def corner_crops(r: Result, cell: int) -> np.ndarray:
    """2 x 2 enlarged corners of the card the corner anchor saw, each with its best corner shape."""
    from . import layers as L

    rec, (w, h) = r.steps.anchor, r.card_size
    m, half = round(0.15 * w), round(0.13 * w)
    img = rec.frame.picture(r.image.bgr, m)
    zoom = cell / (2 * half)
    cells = []
    for fit, (x, y), (sx, sy) in zip(rec.corners, ((0, 0), (w, 0), (w, h), (0, h)), ((1, 1), (-1, 1), (-1, -1), (1, -1))):
        x0, y0 = round(m + x + 0.03 * w * sx) - half, round(m + y + 0.03 * w * sy) - half
        crop = cv2.resize(img[y0:y0 + 2 * half, x0:x0 + 2 * half], (cell, cell), interpolation=cv2.INTER_CUBIC)
        c = L.Canvas((cell, cell), cell)
        L.draw_anchor(L.View(c, rec.frame, m, (x0, y0), zoom), rec, fit.name)
        cells.append(blend(dim(crop, 0.8), c.img))
        for k, s in enumerate(L.corner_label(rec, fit)):
            put_text(cells[-1], s, (8, 20 + 20 * k), CYAN if fit.moved else WHITE, 0.5)
    tl, tr, br, bl = cells
    return np.vstack([np.hstack([tl, tr]), np.hstack([bl, br])])


def edge_grid_image(r: Result, half: int = 40, zoom: int = 5, corner_context: int = 20) -> np.ndarray:
    """Zoomed crops of the de-bent card at its corners and at 1/4, 1/2 and 3/4 of each side,
    with a numbered pixel grid, for reporting where the real card edge is (`edge_grid.jpg`).

    The crops sit around the border of a 5 x 5 layout like their place on the card (TL top
    left, the left side's crops down the left column, ...); the legend fills the middle.
    Grid lines are 5 output px apart, labelled every 10 px. Across a side the (yellow)
    numbers are the distance from the output outline, positive outward: "BR: bottom -12,
    right -2" means the card's bottom edge is 12 px inside the outline there. Along a side
    the (white) numbers count from the crop's centre. Corner crops reach `corner_context` px
    further into the card, at a smaller zoom, to show the arc turning into both sides. Red: the output outline with its
    rounded corners; cyan: the straight sides' lines (offset 0).

    Flow:
    1. The rounded outline in the pixel coordinates of the padded card.
    2. The list of crops: point, outward direction, layout cell.
    3. Each crop: cut out, enlarge, grid lines, outline, numbers.
    4. The legend.
    5. The 5 x 5 layout.
    """
    w, h = r.card_size
    m = half + corner_context + 4
    img, _ = rectify(r.image.bgr, r.quad, r.card_size, m, r.bend)
    rad = OutlineModel.of(r).radius

    # 1. The rounded outline in the padded card's pixel coordinates (clockwise from the TL arc).
    outline = []
    for (cx, cy), a0 in (((rad, rad), 180), ((w - rad, rad), 270), ((w - rad, h - rad), 0), ((rad, h - rad), 90)):
        for a in np.radians(np.linspace(a0, a0 + 90, 16)):
            outline.append((m + cx + rad * math.cos(a), m + cy + rad * math.sin(a)))
    outline = np.array(outline)

    # 2. The crops: (name, point on the card, outward signs (sx, sy) with 0 = along the side, layout cell)
    spots = [("TL", (0, 0), (-1, -1), (0, 0)), ("TR", (w, 0), (1, -1), (0, 4)),
             ("BR", (w, h), (1, 1), (4, 4)), ("BL", (0, h), (-1, 1), (4, 0))]
    for k, f in enumerate((0.25, 0.5, 0.75)):
        pct = f"{round(f * 100)}%"
        spots += [(f"top {pct} from left", (f * w, 0), (0, -1), (0, k + 1)),
                  (f"bottom {pct} from left", (f * w, h), (0, 1), (4, k + 1)),
                  (f"left {pct} from top", (0, f * h), (-1, 0), (k + 1, 0)),
                  (f"right {pct} from top", (w, f * h), (1, 0), (k + 1, 4))]

    # 3. Draw each crop.
    cells = {}
    size = 2 * half * zoom  # every crop is drawn at this size
    for name, (px_, py_), (sx, sy), cell in spots:
        corner = bool(sx and sy)

        # Window per axis as offsets from the point: across a side `outer` px outward and
        # `inner` inward (corners get more of the card, to see the arc turn into the sides);
        # along a side symmetric. Corners are zoomed less so all crops have the same size.
        inner = half + (corner_context if corner else 0)
        outer = half
        z = size / (inner + outer)

        def span(sign: int) -> tuple[int, int]:  # pixel offsets (min, max) from the point on one axis
            if sign == 0:
                return -(inner + outer) // 2, (inner + outer) // 2
            return (-outer, inner) if sign < 0 else (-inner, outer)

        # Cut it out (black where it leaves the padded card) and enlarge it.
        (ax0, ax1), (ay0, ay1) = span(sx), span(sy)
        x0, y0 = int(round(m + px_)) + ax0, int(round(m + py_)) + ay0
        nx, ny = ax1 - ax0, ay1 - ay0
        crop = img[max(y0, 0):y0 + ny, max(x0, 0):x0 + nx]
        crop = cv2.copyMakeBorder(crop, max(-y0, 0), ny - crop.shape[0] - max(-y0, 0),
                                  max(-x0, 0), nx - crop.shape[1] - max(-x0, 0), cv2.BORDER_CONSTANT)
        t = cv2.resize(crop, (size, size), interpolation=cv2.INTER_CUBIC)

        def pos(k: int, a0: int) -> int:  # screen position of pixel offset k (the middle of its zoomed pixel)
            return int(round((k - a0 + 0.5) * z))

        # Grid lines every 5 px, blended in, brighter every 10 px.
        grid = t.copy()
        for k in range(ax0, ax1 + 1):
            if k % 5 == 0:
                cv2.line(grid, (pos(k, ax0), 0), (pos(k, ax0), size), (230, 230, 230) if k % 10 == 0 else (150, 150, 150), 1)
        for k in range(ay0, ay1 + 1):
            if k % 5 == 0:
                cv2.line(grid, (0, pos(k, ay0)), (size, pos(k, ay0)), (230, 230, 230) if k % 10 == 0 else (150, 150, 150), 1)
        t = cv2.addWeighted(grid, 0.35, t, 0.65, 0)

        # Offset 0 of the straight sides, then the rounded outline.
        if sx:
            cv2.line(t, (pos(0, ax0), 0), (pos(0, ax0), size), CYAN, 1)
        if sy:
            cv2.line(t, (0, pos(0, ay0)), (size, pos(0, ay0)), CYAN, 1)
        pts = (outline - [x0, y0] + 0.5) * z
        cv2.polylines(t, [pts.astype(np.int32)], True, RED, 2, cv2.LINE_AA)

        # Labels every 10 px: across a side the outward distance (yellow), along it from the centre (white).
        for k in range(ax0, ax1 + 1):
            if k % 10 == 0 and 8 < pos(k, ax0) < size - 8:
                put_text(t, f"{k * sx if sx else k:+d}" if k else "0", (pos(k, ax0) - 10, 14), YELLOW if sx else WHITE, 0.4)
        for k in range(ay0, ay1 + 1):
            if k % 10 == 0 and 20 < pos(k, ay0) < size - 4:
                put_text(t, f"{k * sy if sy else k:+d}" if k else "0", (3, pos(k, ay0) + 4), YELLOW if sy else WHITE, 0.4)
        cells[cell] = titled(t, name)

    # 4. The legend, as large as the 3 x 3 cells in the middle.
    th, tw = cells[(0, 0)].shape[:2]
    legend = np.full((3 * th, 3 * tw, 3), 40, np.uint8)
    rows_ = [Path(r.path).name,
             f"output px: card {w} x {h}; sides zoom x{zoom}: +-{half} px,",
             f"corners zoom x{2 * half * zoom / (2 * half + corner_context):.0f}: {half} px out, {half + corner_context} px in",
             "grid every 5 px, numbers every 10",
             "",
             "yellow numbers: distance from the outline across that side, + = outward",
             "white numbers: px along the side, from the crop's centre",
             "red: output outline (rounded corners)",
             "cyan: offset 0 of the straight sides",
             "",
             "report e.g. 'BR: bottom -12, right -2'",
             "or 'left 25% from top: -6 at +20'"]
    for i, s_ in enumerate(rows_):
        cv2.putText(legend, s_, (24, 60 + 34 * i), FONT, 0.7, WHITE, 1, cv2.LINE_AA)

    # 5. Put the 5 x 5 layout together: full rows at the top and bottom, the legend between the side columns.
    blank = np.zeros_like(cells[(0, 0)])
    rows = []
    for rw in range(5):
        if rw == 1:
            rows.append(np.hstack([np.vstack([cells[(k, 0)] for k in (1, 2, 3)]), legend,
                                   np.vstack([cells[(k, 4)] for k in (1, 2, 3)])]))
        elif rw in (0, 4):
            rows.append(np.hstack([cells.get((rw, c), blank) for c in range(5)]))
    return np.vstack(rows)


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
        put_text(img, "card-straightener models depth", (10, 55), GRAY, 0.4)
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
        (f"ratio {m.get('ratio', 0):.3f} ({m.get('ratio_deviation', 0):+.1%})  conf {'given' if m.get('confidence', 0) is None else format(m.get('confidence', 0), '.2f')}", WHITE),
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
    if r.occlusion is not None:
        tiles.append(tile_occlusion(r, height))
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
