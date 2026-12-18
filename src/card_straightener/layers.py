"""Debug layers for the web picker: each intermediate step as a transparent image.

Unlike the debug grid (`debug.py`), every layer is a BGRA image that covers the whole
photo, so the browser can stack layers over the photo like map layers (stretched to the
photo size, with an opacity slider each). Vector layers are drawn at the photo's
resolution capped to `MAX_SIDE`; raster signals keep their working resolution.
"""

from __future__ import annotations

from typing import Callable

import cv2
import numpy as np

from .debug import CYAN, GRAY, GREEN, MAGENTA, ORANGE, RANK_COLORS, RED, WHITE, YELLOW, card_outline, extend_line
from .pipeline import Result

MAX_SIDE = 2048  # long side of vector layers
LAYER_INFO = {  # name -> short description for the layer panel
    "edges": "colour Canny edges (B/W)",
    "lines": "LSD segments (cyan) and extended major lines",
    "refined": "refined side lines and edge samples (inlier green, outlier red, none grey)",
    "foreground": "foreground probability (heat) and GrabCut outline (cyan)",
    "contours": "contours and hulls: edges cyan, grabcut yellow, fg magenta",
    "candidates": "top candidate quads (rank colours)",
    "fit": "fit check: card area white, background red",
    "depth": "relative depth (near = red)",
    "occlusion": "what covers the card (finger, stand): magenta; crossings of the outline yellow, edges crossing it orange",
}
LAYER_GROUPS = {  # name -> group heading in the layer panel (signals, then outlines, then masks)
    "edges": "signals",
    "lines": "signals",
    "foreground": "signals",
    "contours": "signals",
    "depth": "signals",
    "candidates": "outline",
    "refined": "outline",
    "fit": "masks",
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

    def dot(self, p, color, r=2):
        q = self._pts([p])[0]
        cv2.circle(self.img, tuple(q), r * self.lw * 4, (*color, 255), -1, cv2.LINE_AA, shift=2)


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
    "contours": layer_contours, "candidates": layer_candidates, "fit": layer_fit, "depth": layer_depth,
    "occlusion": layer_occlusion,
}


def available_layers(r: Result) -> list[str]:
    """Layers that can be drawn for this result (flat inputs have no detection signals).

    In drawing order, grouped as in LAYER_GROUPS: the picker stacks them bottom to top as
    listed. The image signals come first, then the outlines found from them, then the masks: the
    fit check of the final outline and, on top, the occlusion mask, a diagnostic of that result.
    """
    names = []
    if r.signals is not None:
        names = ["edges", "lines", "foreground", "contours"]
        if r.signals.depth is not None:
            names.append("depth")
        if r.candidates:
            names.append("candidates")
    if r.refinement.sides or r.refinement.initial is not None:
        names.append("refined")
    names.append("fit")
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
