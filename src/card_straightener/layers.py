"""Debug layers for the web picker: each intermediate step as a transparent image.

Unlike the debug grid (`debug.py`), every layer is a BGRA image that covers the whole
photo, so the browser can stack layers over the photo like map layers (stretched to the
photo size, with an opacity slider each). Vector layers are drawn at the photo's
resolution capped to `MAX_SIDE`; raster signals keep their working resolution.
"""

from __future__ import annotations

import textwrap
from typing import Callable

import cv2
import numpy as np

from .analysis import analysis_size, glare_mask
from .cards import FOUND_NEAR, corners_apart, masked_quad
from .debug import (CYAN, FONT, GRAY, GREEN, MAGENTA, ORANGE, RANK_COLORS, RED, WHITE, YELLOW, card_outline, extend_line,
                    put_text)
from .info import inspect
from .outline import CORNERS, SIDES
from .pipeline import Result
from .prints import LEAST, PrintMatch, print_match, problem
from .steps import AnchorRecord, Frame, SnapRecord
from .warp import rectify

MAX_SIDE = 2048  # long side of vector layers
LAYER_INFO = {  # name -> short description for the layer panel
    "edges": "colour Canny edges (B/W)",
    "lines": "LSD segments (cyan) and extended major lines",
    "refined": "refined side lines and edge samples (inlier green, outlier red, none grey)",
    "foreground": "foreground probability (heat) and GrabCut outline (cyan)",
    "contours": "contours and hulls: edges cyan, grabcut yellow, fg magenta",
    "candidates": "top candidate quads (rank colours)",
    "decisions": "outlines the chosen one (green) came from or replaced (yellow), and why; dashed: side placed by the card ratio",
    "outlines compared": "the outlines that the check compared with the known designs, each with its similarity (0.2: not alike, 0.6: clearly alike); the thick one was taken, a dashed side lies beyond the photo",
    "known print": "lines of the most similar known design: green where the card has them, else red; art window as expected yellow and as found cyan, recognised parts magenta. Where the outline is right, most lines are green",
    "learned cards": "what the learned card finder saw (cyan, with its certainty); green: outline used as the start, else the edge search had about the same one",
    "cards": "the cards in the photo and the masked pass: each card in its colour, the area masked for it filled; "
             "labels say where it was found and in which rounds it was masked",
    "border snap": "sides moved onto the card edge: before yellow, after green; edge strength cyan, expected border line dashed, "
                   "other edges outside orange (red: runs on)",
    "align": "levelling by the print: inner lines from level (green) to tilted (red); before yellow, after green",
    "corner anchor": "side ends moved onto rounded corners: before yellow, after green; corner shape cyan (used) or grey",
    "fit": "fit check: card area white, background red",
    "glare": "clipped highlights on the card (cyan)",
    "depth": "relative depth (near = red)",
    "occlusion": "what covers the card (finger, stand): magenta; crossings of the outline yellow, edges crossing it orange",
}
LAYER_GROUPS = {  # name -> group heading in the layer panel (signals, then outlines, their adjustments, then masks)
    "edges": "signals",
    "lines": "signals",
    "foreground": "signals",
    "contours": "signals",
    "depth": "signals",
    "candidates": "outline",
    "decisions": "outline",
    "outlines compared": "outline",
    "known print": "outline",
    "learned cards": "outline",
    "cards": "outline",
    "refined": "outline",
    "border snap": "adjustments",
    "align": "adjustments",
    "corner anchor": "adjustments",
    "fit": "masks",
    "glare": "masks",
    "occlusion": "masks",
}


class Canvas:
    """A transparent BGRA canvas covering the photo; draws in original coordinates."""

    def __init__(self, size: tuple[int, int], max_side: int = MAX_SIDE):
        w, h = size
        self.s = min(1.0, max_side / max(w, h))
        self.img = np.zeros((max(1, round(h * self.s)), max(1, round(w * self.s)), 4), np.uint8)
        self.lw = 1  # line width unit in layer pixels

    def _pts(self, pts) -> np.ndarray:
        p = np.asarray(pts, np.float64).reshape(-1, 2)
        return np.round(p * self.s * 4).astype(np.int32)  # 2 bits sub-pixel

    def line(self, a, b, color, thickness=1):
        p = self._pts([a, b])
        cv2.line(self.img, tuple(p[0]), tuple(p[1]), (*color, 255), thickness * self.lw, cv2.LINE_AA, shift=2)

    def poly(self, pts, color, thickness=1, closed=True):
        cv2.polylines(self.img, [self._pts(pts)], closed, (*color, 255), thickness * self.lw, cv2.LINE_AA, shift=2)

    def dashed(self, a, b, color, thickness=1, dash=10):
        """A dashed line; `dash`: length of a dash and of a gap, in layer pixels."""
        a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
        n = max(1, round(float(np.linalg.norm(b - a)) * self.s / (2 * dash)))
        for k in range(n):
            self.line(a + (b - a) * (k / n), a + (b - a) * ((k + 0.5) / n), color, thickness)

    def status(self, lines, scale=0.8):
        """The short report at the top left, wrapped to the layer's width."""
        h, w = self.img.shape[:2]
        fs = max(0.45, w / 1400) * scale * 0.7  # as in `text`
        (tw, _), _ = cv2.getTextSize("x" * 40, FONT, fs, max(1, round(fs * 2)))
        wrapped = [part for s in lines for part in textwrap.wrap(s, max(20, int(0.96 * w / (tw / 40))), subsequent_indent="   ")]
        self.text(wrapped, (0.015 * w / self.s, 0.035 * max(w, h) / self.s), WHITE, scale)

    def dot(self, p, color, r=2):
        q = self._pts([p])[0]
        cv2.circle(self.img, tuple(q), r * self.lw * 4, (*color, 255), -1, cv2.LINE_AA, shift=2)

    def fill(self, pts, color, alpha=255):
        cv2.fillPoly(self.img, [self._pts(pts)], (*color, alpha), cv2.LINE_AA, shift=2)

    def text(self, lines, at, color, scale=1.0, center=False):
        """Lines of text with a dark outline; `at`: original coordinates of the first line (its
        centre with `center`); `scale`: relative to a font fitting a 1400 px wide layer."""
        h, w = self.img.shape[:2]
        fs = max(0.45, w / 1400) * scale * 0.7
        th = max(1, round(fs * 2))
        x0, y = (np.asarray(at, np.float64) * self.s).round().astype(int)
        step = round(30 * fs + 6)
        if center:
            y -= step * (len(lines) - 1) // 2
        for s in lines:
            (tw, _), _ = cv2.getTextSize(s, FONT, fs, th)
            put_text(self.img, s, (x0 - tw // 2 if center else x0, y), color, fs, th, outline=th)
            y += step


def _raster(bgr: np.ndarray, alpha: np.ndarray | float) -> np.ndarray:
    a = np.full(bgr.shape[:2], alpha, np.uint8) if np.isscalar(alpha) else np.asarray(alpha, np.uint8)
    return np.dstack([bgr, a])


# --------------------------------------------------------------------------- layers

def layer_edges(r: Result) -> np.ndarray:
    e = r.signals.canny
    return _raster(np.full((*e.shape, 3), 255, np.uint8), e)


def layer_lines(r: Result) -> np.ndarray:
    sig, sc, size = r.signals, r.image.scale, r.image.size
    c = Canvas(size)
    for x1, y1, x2, y2 in sig.segments:
        c.line(np.array([x1, y1]) / sc, np.array([x2, y2]) / sc, CYAN, 1)
    for m in sig.lines[:24]:
        l = m.line.copy()
        l[2] /= sc  # homogeneous line in working coordinates -> original coordinates
        seg = extend_line(l, size)
        if seg:
            hue = int(m.angle) % 180
            col = tuple(int(v) for v in cv2.cvtColor(np.uint8([[[hue, 200, 255]]]), cv2.COLOR_HSV2BGR)[0, 0])
            c.line(*seg, col, 1)
    return c.img


def layer_refined(r: Result) -> np.ndarray:
    c = Canvas(r.image.size)
    for s in r.refinement.sides:
        seg = extend_line(s.line, r.image.size)
        if seg:
            c.line(*seg, GREEN, 1)
        for q, v, inl in zip(s.points, s.valid, s.inlier):
            c.dot(q, GREEN if inl else (RED if v else GRAY), 2)
    if r.refinement.initial is not None:
        c.poly(r.refinement.initial, YELLOW, 1)
    return c.img


def layer_foreground(r: Result) -> np.ndarray:
    sig = r.signals
    heat = cv2.applyColorMap((sig.fg_prob * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    contours, _ = cv2.findContours(sig.grabcut, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in contours:
        if len(cnt) > 10:
            cv2.polylines(heat, [cnt], True, CYAN, 2, cv2.LINE_AA)
    return _raster(heat, 255)


def layer_contours(r: Result) -> np.ndarray:
    sig, sc = r.signals, r.image.scale
    c = Canvas(r.image.size)
    colors = {"edges": CYAN, "grabcut": YELLOW, "fg": MAGENTA}
    for item in sig.contours:
        col = colors.get(item["source"], WHITE)
        c.poly(item["contour"] / sc, col, 1)
        c.poly(item["hull"] / sc, col, 2)
    return c.img


def layer_candidates(r: Result, n: int = 6) -> np.ndarray:
    c = Canvas(r.image.size)
    shown = r.candidates[:n]
    for rank in reversed(range(len(shown))):
        c.poly(shown[rank].quad / r.image.scale, RANK_COLORS[rank], 3 if rank == 0 else 1)
    return c.img


def card_color(rank: int) -> tuple[int, int, int]:
    return RANK_COLORS[(rank - 1) % len(RANK_COLORS)]


def cards_text(r: Result) -> list[str]:
    """The masked pass round by round, as shown at the top of the "cards" layer."""
    if not r.mask_rounds:
        how = ("off" if r.options.masked_pass == "off" else
               "auto, fewer than 2 cards found" if r.options.masked_pass == "auto" else "not run")
        return [f"{len(r.cards)} cards, masked pass: {how}"]
    out = [f"{len(r.cards)} cards; masked pass ({r.options.masked_pass}):"]
    for m in r.mask_rounds:
        found = ", ".join(f"card {k}" for k in m.added) or "nothing"
        out.append(f"round {m.round}: masked {', '.join(map(str, m.masked))} -> {found} ({m.candidates} candidates)")
    return out


def layer_cards(r: Result) -> np.ndarray:
    """The cards of the photo (plan 20) and the masked pass (plan 21): each card's outline in its
    colour, the area masked for it filled (only if it was masked), a label at its centre."""
    c = Canvas(r.image.size)
    sc = r.image.scale
    for k in r.cards:
        if any(k.rank in m.masked for m in r.mask_rounds):
            c.fill(masked_quad(k.quad) / sc, card_color(k.rank), 70)
    for k in r.cards:
        c.poly(k.quad / sc, card_color(k.rank), 3 if k.rank == r.card else 2)
    for k in r.cards:
        rounds = [m.round for m in r.mask_rounds if k.rank in m.masked]
        found = ("chosen by a point" if k.source.endswith("(at)") else
                 "found: strict pass" if k.found_in == 0 else f"found: masked round {k.found_in}")
        lines = [f"Card {k.rank}" + (" (shown)" if k.rank == r.card and len(r.cards) > 1 else ""), found,
                 ("masked: round " + ", ".join(map(str, rounds))) if rounds else "not masked"]
        c.text(lines, k.quad.mean(axis=0) / sc, card_color(k.rank), 1.0, center=True)
    w, h = r.image.size
    c.text(cards_text(r), (0.015 * w, 0.035 * max(w, h)), WHITE, 0.8)
    return c.img


def found_text(r: Result) -> list[str]:
    own = sum(k.source == "finder" for k in r.cards)
    seen = f"card finder: {len(r.found or [])} card(s) seen, {own} of its outlines used as the start"
    extra = sum(all(corners_apart(k.quad, f.quad) > FOUND_NEAR for f in r.found or []) for k in r.cards)
    return [seen] + ([f"{extra} card(s) only from the edge search"] if extra else [])


def layer_found(r: Result) -> np.ndarray:
    c = Canvas(r.image.size)
    sc = r.image.scale
    used = [k.quad for k in r.cards if k.source == "finder"]
    for f in r.found or []:
        color = GREEN if any(f.quad is q for q in used) else CYAN
        c.poly(f.quad / sc, color, 3)
        c.text([f"{f.score:.2f}"], f.quad.mean(axis=0) / sc, color, 1.2, center=True)
    c.status(found_text(r))
    return c.img


# ------------------------------------------- outline adjustments and decisions (plan 27)

class View:
    """Where a step's drawing goes: over the photo (a picker layer), or over the rectified card of
    `base` (a panel of `debug.steps_image`), there with `margin` px around the card, or a part of
    it (`origin`, in px of that picture) enlarged by `zoom`."""

    def __init__(self, canvas: Canvas, base: Frame | None = None, margin: int = 0, origin=(0.0, 0.0), zoom: float = 1.0):
        self.c, self.base, self.margin, self.origin, self.zoom = canvas, base, margin, np.asarray(origin, float), zoom

    def photo(self, pts) -> np.ndarray:
        """Photo coordinates -> canvas coordinates."""
        pts = np.asarray(pts, np.float64).reshape(-1, 2)
        return pts if self.base is None else (self.base.to_card(pts) + self.margin - self.origin) * self.zoom

    def card(self, frame: Frame, pts) -> np.ndarray:
        """Card coordinates of a step's frame -> canvas coordinates."""
        return self.photo(frame.to_photo(np.asarray(pts, np.float64).reshape(-1, 2)))

    def outline(self, frame: Frame, color, thickness=1):
        self.c.poly(self.photo(frame.model().polygon(40, 8)), color, thickness)

    def text_scale(self, frame: Frame) -> float:
        """Label size: smaller when the card fills only a part of the photo."""
        if self.base is not None:
            return 1.4
        return float(np.clip(1.6 * np.linalg.norm(frame.quad[1] - frame.quad[0]) * self.c.s / self.c.img.shape[1], 0.45, 1.0))


def side_points(size: tuple[int, int], i: int, t, off: float) -> np.ndarray:
    """Card points at t along side i (clockwise, as `warp.Bend`), `off` px inside it."""
    w, h = size
    corners = np.array([[0, 0], [w, 0], [w, h], [0, h]], float)
    p, q = corners[i], corners[(i + 1) % 4]
    d = (q - p) / np.linalg.norm(q - p)
    return p + np.asarray(t, float).reshape(-1, 1) * (q - p) + off * np.array([-d[1], d[0]])


def snap_text(rec: SnapRecord) -> list[str]:
    w = rec.frame.size[0]
    shown = [SIDES[i] for i in range(4) if rec.inner[i]]
    out = [f"border width {rec.border:.1%} of the card width ({rec.border * w:.0f} px), from: {', '.join(shown)}"
           if rec.border is not None else f"no border width; inner line at: {', '.join(shown) or 'no side'}"]
    if rec.chosen:
        out.append("moved out: " + ", ".join(f"{SIDES[i]} +{-rec.proposals[i] * w:.0f} px" for i in rec.chosen)
                   + f"; ratio off by {rec.ratio_before:.1%}, now {rec.ratio_after:.1%} (limit {rec.ratio_limit:.1%})")
    else:
        out.append(f"nothing moved: {rec.reason}")
    return out + ([rec.note] if rec.note else [])


def draw_snap(v: View, rec: SnapRecord) -> None:
    f, w = rec.frame, rec.frame.size[0]
    along = np.linspace(0.15, 0.85, 12)  # the part of the side the profile is the median of
    step = float(rec.offsets[1] - rec.offsets[0]) * w if len(rec.offsets) > 1 else 1.0
    for i, prof in enumerate(rec.profiles):
        for off, s in zip(rec.offsets * w, prof):
            if s >= 0.2:
                strip = np.concatenate([side_points(f.size, i, along, off - step / 2),
                                        side_points(f.size, i, along[::-1], off + step / 2)])
                v.c.fill(v.card(f, strip), CYAN, int(150 * s * s))
    v.outline(f, YELLOW, 2)
    if rec.moved is not None:
        v.outline(Frame(f.to_photo(rec.moved), f.size, f.bend), GREEN, 2)
    ts = v.text_scale(f)
    for i in range(4):
        if rec.border is not None:
            v.c.dashed(*v.card(f, side_points(f.size, i, [0.1, 0.9], rec.border * w)), WHITE, 1)
        for off, longer, used in rec.outer_edges(i):
            if used:
                continue  # the green line
            t = [-0.12, 1.12] if longer else [0.1, 0.9]
            v.c.line(*v.card(f, side_points(f.size, i, t, off * w)), RED if longer else ORANGE, 2)
        if i in rec.chosen:
            label, color = f"{SIDES[i]} +{-rec.proposals[i] * w:.0f} px", GREEN
        elif i in rec.proposals:
            label, color = f"{SIDES[i]} +{-rec.proposals[i] * w:.0f} px: not used", ORANGE
        elif rec.outer[i]:
            label, color = f"{SIDES[i]}: edge runs on", RED
        else:
            continue
        v.c.text([label], v.card(f, side_points(f.size, i, [0.5], 0.17 * w if i % 2 == 0 else 0.25 * w))[0], color, ts, center=True)


def angle_color(deg: float) -> tuple[int, int, int]:
    """Green for a level line, over yellow to red for 1 degree or more."""
    k = min(abs(deg), 1.0)
    return (60, 220, int(60 + 390 * k)) if k < 0.5 else (60, int(220 - 320 * (k - 0.5)), 255)


def align_text(r: Result) -> list[str]:
    level, align = r.steps.level, r.steps.align
    out = []
    if level is not None:
        sup = f" (support {level.weak} {level.support[0]:.2f}, {level.strong} {level.support[1]:.2f})" if level.support else ""
        out.append(f"level: {level.weak} side turned {level.angle:+.2f} deg, top / bottom skew "
                   f"{level.before[0]:+.2f} / {level.before[1]:+.2f} -> {level.after[0]:+.2f} / {level.after[1]:+.2f}" + sup
                   if level.angle else f"level: unchanged, {level.reason}" + sup)
    if align is not None:
        sk = align.skew
        found = (f" ({sk['content_lines']} inner lines, mean {sk['content_skew_deg']:+.2f} deg"
                 + (f", top {sk['content_skew_top_deg']:+.2f}, bottom {sk['content_skew_bottom_deg']:+.2f})"
                    if "content_skew_top_deg" in sk else ")") if "content_skew_deg" in sk else "")
        out.append((f"align: rotated {align.angle:+.2f} deg" if align.angle else f"align: not rotated, {align.reason}") + found)
    return out


def draw_lines(v: View, frame: Frame, segments, angles, labels: int = 8) -> None:
    """Inner lines coloured by their angle, the longest ones with the number."""
    order = np.argsort(-np.hypot(segments[:, 2] - segments[:, 0], segments[:, 3] - segments[:, 1]))
    taken: list[float] = []  # card heights that have a label
    for k in order:
        ends = v.card(frame, segments[k].reshape(2, 2))
        v.c.line(*ends, angle_color(angles[k]), 2)
        y = float(segments[k][[1, 3]].mean())
        if len(taken) < labels and all(abs(y - other) > 0.06 * frame.size[1] for other in taken):
            taken.append(y)
            above = v.card(frame, [[segments[k][[0, 2]].mean(), y - 0.022 * frame.size[1]]])[0]  # clear of its line
            v.c.text([f"{angles[k]:+.2f} deg"], above, angle_color(angles[k]), v.text_scale(frame), center=True)


def draw_align(v: View, r: Result) -> None:
    """Before (yellow): the outline that came into levelling; after (green): the one that left the alignment."""
    level, align = r.steps.level, r.steps.align
    first = level or align
    shown = align if align is not None and align.lines is not None else level
    v.outline(first.frame, YELLOW, 2)
    turned = [x for x in (level, align) if x is not None and x.quad is not None]
    if turned:
        v.outline(Frame(turned[-1].quad, first.frame.size, first.frame.bend), GREEN, 2)
    if shown is not None and shown.lines is not None:
        w, h = shown.frame.size
        v.c.dashed(*v.card(shown.frame, [[0, h / 2], [w, h / 2]]), GRAY, 1)  # the top / bottom halves
        draw_lines(v, shown.frame, shown.lines.segments, shown.lines.angles)


def anchor_text(rec: AnchorRecord) -> list[str]:
    if rec.anchors:
        return ["side ends moved (outward +): " + ", ".join(a.describe() for a in rec.anchors)]
    return ["no side end moved"]


def draw_anchor(v: View, rec: AnchorRecord, corner: str | None = None) -> None:
    """`corner`: only this corner's shape and label (the enlarged crops)."""
    f, w = rec.frame, rec.frame.size[0]
    v.outline(f, YELLOW, 2)
    if rec.anchors:
        v.outline(Frame(f.quad, f.size, rec.bend), GREEN, 2)
    cw, ch = f.size
    for fit in rec.corners:
        if corner not in (None, fit.name):
            continue
        k = CORNERS.index(fit.name)
        color = CYAN if fit.moved else GRAY
        if fit.points is not None:
            for p in v.card(f, fit.points):
                v.c.dot(p, color, 3 if v.base is not None else 2)
        if corner is not None:
            continue  # the crop's title has the text
        # Inside the card next to the corner; the two reasons of one card half must not meet.
        at = np.array([[0.27 * w, 0.14 * w], [cw - 0.27 * w, 0.24 * w], [cw - 0.27 * w, ch - 0.14 * w], [0.27 * w, ch - 0.24 * w]][k])
        v.c.text(corner_label(rec, fit), v.card(f, at)[0], color if fit.moved else WHITE, 0.85 * v.text_scale(f), center=True)


def corner_label(rec: AnchorRecord, fit) -> list[str]:
    moved = [f"{SIDES[a.side]} {a.shift:+.0f} px" for a in rec.anchors if a.corner == fit.name]
    out = [f"{fit.name}: " + (", ".join(moved) if moved else fit.reason)]
    if fit.points is not None:
        out.append(f"arc {fit.arc:.1f}, lines {fit.lines:.1f}, gain {fit.gain:.1f}")
    return out


def draw_glare(v: View, r: Result) -> float:
    """Fills the clipped highlights; returns their share of the card."""
    f = Frame(r.quad, r.card_size, r.bend)
    mask = glare_mask(analysis_size(rectify(r.image.bgr, r.quad, r.card_size, 0, r.bend)[0]))
    scale = r.card_size[0] / mask.shape[1]
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    polys = [v.c._pts(v.card(f, (c.reshape(-1, 2) + 0.5) * scale)) for c in contours]
    if polys:
        cv2.fillPoly(v.c.img, polys, (*CYAN, 200), cv2.LINE_8, shift=2)  # all at once: holes stay open
        cv2.polylines(v.c.img, polys, True, (*CYAN, 255), 1, cv2.LINE_8, shift=2)  # keeps single pixels visible
    return float(mask.mean())


DECISIONS = {  # rule -> text for the status lines, with the candidate before
    "complete": "{side} side placed by the card ratio (hidden or without an edge)",
    "known_print": "outline taken instead under which the card looks like a known design (official cards)",
    "moved_to_print": "outline moved until the card looks like a known design (official cards)",
    "checked": "another outline taken that looks more like a known design (check)",
    "promote_outer": "larger outline with parallel sides taken instead (an inner frame of the card)",
    "single_card": "one card taken out of a pair side by side",
    "finder": "outline of the learned card finder taken instead",
    "inner_card": "card inside a card-shaped frame taken instead",
}


def decisions_text(r: Result) -> list[str]:
    out = []
    for n, d in enumerate(r.decisions, 1):
        what = DECISIONS[d.rule].format(side=SIDES[d.side] if d.side is not None else "")
        out.append(f"{n}: {what}; before: {d.before.source}, score {d.before.score:.3f}")
    c = r.candidates[0]
    return [*out, f"chosen: {c.source}, score {c.score:.3f}"]


def draw_decisions(c: Canvas, r: Result) -> None:
    sc = r.image.scale
    for d in r.decisions:
        c.poly(d.before.quad / sc, YELLOW, 2)
    final = r.decisions[-1].quad / sc
    inferred = {d.side for d in r.candidates[0].decisions if d.rule == "complete"}
    for i in range(4):
        a, b = final[i], final[(i + 1) % 4]
        if i in inferred:
            c.dashed(a, b, GREEN, 3, 14)
        else:
            c.line(a, b, GREEN, 3)
    w, h = r.image.size
    for n, d in enumerate(r.decisions, 1):  # numbers along the left side, so nested outlines keep theirs apart
        q = d.before.quad / sc
        at = q[0] + (q[3] - q[0]) * min(0.3 + 0.08 * n, 0.9)
        c.text([str(n)], np.clip(at, [0.02 * w, 0.03 * h], [0.98 * w, 0.98 * h]), YELLOW, 1.4, center=True)


def layer_decisions(r: Result) -> np.ndarray:
    c = Canvas(r.image.size)
    draw_decisions(c, r)
    c.status(decisions_text(r))
    return c.img


def print_text(r: Result, m: PrintMatch) -> list[str]:
    """What the known designs say about the final outline, and what was done because of it."""
    terms, c = r.candidates[0].terms, r.steps.check
    if c is not None:
        did = (f"outline '{c.tried[c.chosen].name}' taken instead of the normal one" if c.chosen else f"outline not changed: {c.reason}")
    elif "print_before" in terms:
        did = f"outline chosen or moved by the print: similarity {terms['print_before']:.2f} before, {terms['print']:.2f} after"
    elif m.similarity < LEAST:
        did = "outline not changed: no known design is clearly similar"
    else:
        did = "outline not changed: no other one fits the print clearly better"
    return [f"similarity of the final outline {m.similarity:.2f} (0.2: not alike, 0.6: clearly alike)",
            f"lines of the design: {m.share:.0%} are on the card (green), the others red; overlap of the lines (IoU) {m.iou:.2f}", did]


def box_iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    """IoU of two boxes x0, y0, x1, y1."""
    both = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return both / max((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both, 1e-9)


def draw_elements(v: View, final: Frame, card: np.ndarray) -> list[str]:
    """The parts of the card that `info` recognises: the art window where the layout has it (yellow) and where it is on this
    card (cyan), bars and icons (magenta). Returns the text for it."""
    w, h = final.size
    found, text = inspect(card), []

    def box(b: tuple[float, ...], color, thickness: int = 1) -> None:
        v.c.poly(v.card(final, [[b[0] * w, b[1] * h], [b[2] * w, b[1] * h], [b[2] * w, b[3] * h], [b[0] * w, b[3] * h]]), color, thickness)

    if found.layout and found.layout.window and found.layout.expected:
        box(found.layout.expected, YELLOW)
        box(found.layout.window, CYAN, 2)
        text.append(f"art window: expected yellow, found cyan, IoU {box_iou(found.layout.expected, found.layout.window):.2f}")
    for icon in found.icons.values():
        box((icon.x, icon.y, icon.x + icon.w, icon.y + icon.h), MAGENTA, 2)
    names = [f"{kind} {icon.name}" for kind, icon in found.icons.items()]
    return [*text, f"recognised parts (magenta): {', '.join(names) or 'none'}"]


def draw_print(v: View, r: Result) -> list[str]:
    """The edges of the most similar design on the final outline, green where the card has them, and the parts that `info`
    recognises; returns the text for it. The match is measured on the straightened card, bends included: it says how good the
    result is. On the photo the lines follow the perspective, but not the bends."""
    final = Frame(r.quad, r.card_size, r.bend)
    card = final.picture(r.image.bgr, 0)
    m = print_match(card, r.quad, r.image.size)
    w, h = r.card_size
    corners = v.photo(r.quad) * v.c.s
    to = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), corners.astype(np.float32))
    shape = (v.c.img.shape[1], v.c.img.shape[0])
    lines = cv2.resize(m.edges * m.seen, (w, h), interpolation=cv2.INTER_CUBIC)
    alpha = cv2.warpPerspective(np.clip(lines * 230, 0, 230).astype(np.uint8), to, shape)
    hit = cv2.warpPerspective(cv2.resize(m.hit.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST), to, shape, flags=cv2.INTER_NEAREST) > 0
    v.c.img[(alpha > 0) & hit] = (*GREEN, 0)
    v.c.img[(alpha > 0) & ~hit] = (*RED, 0)
    v.c.img[..., 3] = np.maximum(v.c.img[..., 3], alpha)
    v.outline(final, WHITE, 2)
    return print_text(r, m) + draw_elements(v, final, card)


def layer_print(r: Result) -> np.ndarray:
    c = Canvas(r.image.size)
    c.status(draw_print(View(c), r))
    return c.img


def compared_text(r: Result) -> list[str]:
    c = r.steps.check
    out = [f"{t.name}: similarity {t.similarity:.2f}{' <- taken' if i == c.chosen else ''}" for i, t in enumerate(c.tried)]
    if r.cut is not None:
        out.append(f"{SIDES[r.cut]} side placed beyond the photo (dashed), {r.analysis.metrics.get('missing_fraction', 0):.1%} of the card is missing")
    return out + ([c.reason] if c.reason else [])


def draw_compared(v: View, r: Result) -> None:
    """The outlines that the check compared, each in its colour with its similarity; the one taken is thick. A side beyond the
    photo is dashed."""
    tried = r.steps.check.tried
    for i in sorted(range(len(tried)), key=lambda i: i == r.steps.check.chosen):
        t, color, thick = tried[i], RANK_COLORS[i % len(RANK_COLORS)], 3 if i == r.steps.check.chosen else 1
        q = v.photo(t.outline.quad)
        for k in range(4):
            if k == t.outline.cut:
                v.c.dashed(q[k], q[(k + 1) % 4], color, max(2, thick), 12)
            else:
                v.c.line(q[k], q[(k + 1) % 4], color, thick)
        v.c.text([f"{t.name} {t.similarity:.2f}"], q[3] + (q[0] - q[3]) * (0.15 + 0.1 * i) + (q[2] - q[3]) * 0.04, color, 1.4)


def layer_compared(r: Result) -> np.ndarray:
    c = Canvas(r.image.size)
    draw_compared(View(c), r)
    c.status(compared_text(r))
    return c.img


def layer_snap(r: Result) -> np.ndarray:
    c = Canvas(r.image.size)
    draw_snap(View(c), r.steps.snap)
    c.status(snap_text(r.steps.snap))
    return c.img


def layer_align(r: Result) -> np.ndarray:
    c = Canvas(r.image.size)
    draw_align(View(c), r)
    c.status(align_text(r))
    return c.img


def layer_anchor(r: Result) -> np.ndarray:
    c = Canvas(r.image.size)
    draw_anchor(View(c), r.steps.anchor)
    c.status(anchor_text(r.steps.anchor))
    return c.img


def layer_glare(r: Result) -> np.ndarray:
    c = Canvas(r.image.size)
    share = draw_glare(View(c), r)
    c.status([f"clipped highlights: {share:.1%} of the card"])
    return c.img


def layer_fit(r: Result) -> np.ndarray:
    """Card area white, the rest red (like the fit-check tile, as a translucent overlay)."""
    c = Canvas(r.image.size)
    h, w = c.img.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    if r.flat:
        mask[:] = 1
    else:
        cv2.fillPoly(mask, [np.round(card_outline(r) * c.s * 4).astype(np.int32)], 1, cv2.LINE_AA, shift=2)
    inside = mask.astype(bool)
    out = np.zeros((h, w, 4), np.uint8)
    out[inside] = (255, 255, 255, 200)
    out[~inside] = (40, 40, 255, 110)
    return out


def layer_occlusion(r: Result) -> np.ndarray:
    """Covered parts magenta, the rest transparent; where occluders cross the outline yellow, the
    edges that cross it (clear stands) orange."""
    c = Canvas(r.image.size)
    h, w = c.img.shape[:2]
    mask = cv2.resize(r.occlusion.photo_mask, (w, h), interpolation=cv2.INTER_AREA)
    c.img[..., :3] = MAGENTA
    c.img[..., 3] = (mask.astype(np.float32) * (170 / 255)).astype(np.uint8)
    for line in r.occlusion.crossings:
        c.poly(line, YELLOW, 2, closed=False)
    for pts in r.occlusion.edges:
        for p in pts:
            c.dot(p, ORANGE, 1)
    return c.img


def layer_depth(r: Result) -> np.ndarray:
    heat = cv2.applyColorMap((r.signals.depth * 255).astype(np.uint8), cv2.COLORMAP_TURBO)
    return _raster(heat, 255)


LAYERS: dict[str, Callable[[Result], np.ndarray]] = {
    "edges": layer_edges, "lines": layer_lines, "refined": layer_refined, "foreground": layer_foreground,
    "contours": layer_contours, "candidates": layer_candidates, "cards": layer_cards, "fit": layer_fit, "depth": layer_depth,
    "decisions": layer_decisions, "outlines compared": layer_compared, "known print": layer_print, "learned cards": layer_found, "border snap": layer_snap, "align": layer_align, "corner anchor": layer_anchor,
    "glare": layer_glare, "occlusion": layer_occlusion,
}


def shows_print(r: Result) -> bool:
    """The known designs were used for this outline, and can be read."""
    return bool((r.options.official or r.steps.check is not None) and r.candidates and not problem())


def available_layers(r: Result) -> list[str]:
    """Layers that can be drawn for this result (flat inputs have no detection signals).

    In drawing order, grouped as in LAYER_GROUPS: the picker stacks them bottom to top as
    listed. The image signals come first, then the outlines found from them, then the adjustments
    made on the rectified card (listed when the step ran, also if it moved nothing: the layer says
    why), then the masks: the fit check of the final outline and, on top, glare and occlusion.
    """
    names = []
    if r.signals is not None:
        names = ["edges", "lines", "foreground", "contours"]
        if r.signals.depth is not None:
            names.append("depth")
        if r.candidates:
            names.append("candidates")
        if r.decisions:
            names.append("decisions")
        if r.steps.check is not None:
            names.append("outlines compared")
        if shows_print(r):
            names.append("known print")
        if r.found is not None:
            names.append("learned cards")
        if len(r.cards) > 1 or r.mask_rounds:
            names.append("cards")
    if r.refinement.sides or r.refinement.initial is not None:
        names.append("refined")
    if r.steps.snap is not None:
        names.append("border snap")
    if r.steps.level is not None or r.steps.align is not None:
        names.append("align")
    if r.steps.anchor is not None:
        names.append("corner anchor")
    names += ["fit", "glare"]
    if r.occlusion is not None:
        names.append("occlusion")
    return names


def render_layer(r: Result, name: str) -> np.ndarray:
    """BGRA image of one layer; raises KeyError for unknown or unavailable layers."""
    if name not in available_layers(r):
        raise KeyError(name)
    return LAYERS[name](r)


def candidates_legend(r: Result, n: int = 6) -> list[dict]:
    """Rank colour (CSS hex), score and terms of the candidates drawn by `layer_candidates`."""
    def num(v):  # most terms are numbers; some are per side (depth_support with --depth)
        return [num(x) for x in v] if isinstance(v, (list, tuple, np.ndarray)) else round(float(v), 3)
    out = []
    for rank, c in enumerate(r.candidates[:n]):
        b, g, rr = RANK_COLORS[rank]
        out.append({"rank": rank, "color": f"#{rr:02x}{g:02x}{b:02x}", "score": round(float(c.score), 4),
                    "source": c.source, "terms": {k: num(v) for k, v in c.terms.items()}})
    return out
