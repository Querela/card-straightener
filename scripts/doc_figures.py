"""Draw the schematic figures of docs/outline.md, docs/occlusion.md, docs/approach.md and docs/lineart-methods.md (docs/img/*.svg).

The figures are schematic: bends, radii and noise are exaggerated so they can be seen. Curves
are computed here (and Douglas–Peucker / the mesh use the real OpenCV calls, the areas of the line art its real functions), so the drawings
agree with the maths they explain. Run: uv run scripts/doc_figures.py
"""

from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np

from card_straightener.lineart import numbers, planes, vector

OUT = Path(__file__).resolve().parents[1] / "docs" / "img"

EDGE = {"top": "#e5484d", "right": "#3e8ed0", "bottom": "#d4a000", "left": "#30a46c"}
KEY = {"edge": "#2f9e44", "bend": "#f08c00", "corner": "#c2255c"}
CARD, CARD_LINE, GUIDE, INK, MUTED = "#f6eccf", "#6b6250", "#9a9a9a", "#222", "#666"
ACCENT = "#1971c2"

STYLE = f"""<style>
text {{ font: 13px system-ui, -apple-system, 'Segoe UI', sans-serif; fill: {INK}; }}
.s {{ font-size: 11px; fill: {MUTED}; }}
.h {{ font-size: 14px; font-weight: 600; }}
.m {{ font-family: ui-monospace, monospace; font-size: 12px; }}
</style>
<defs>
<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
<path d="M0 0L10 5L0 10z" fill="{INK}"/></marker>
<marker id="dim" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
<path d="M0 0L10 5L0 10z" fill="{INK}"/></marker>
<marker id="arrow-muted" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
<path d="M0 0L10 5L0 10z" fill="{MUTED}"/></marker>
</defs>"""


def svg(name: str, w: int, h: int, body: list[str]) -> None:
    doc = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">', STYLE,
           f'<rect width="{w}" height="{h}" rx="8" fill="#fff"/>', *body, "</svg>"]
    (OUT / name).write_text("\n".join(doc) + "\n")
    print("wrote", OUT / name)


def f(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def path(pts, closed=False) -> str:
    pts = np.asarray(pts, float)
    d = "M" + " L".join(f"{f(x)} {f(y)}" for x, y in pts)
    return d + ("Z" if closed else "")


def poly(pts, stroke=INK, width=1.5, fill="none", closed=False, extra="") -> str:
    return f'<path d="{path(pts, closed)}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round" {extra}/>'


def line(a, b, stroke=INK, width=1.2, extra="") -> str:
    return f'<line x1="{f(a[0])}" y1="{f(a[1])}" x2="{f(b[0])}" y2="{f(b[1])}" stroke="{stroke}" stroke-width="{width}" {extra}/>'


def arrow(a, b, stroke=INK, width=1.3, muted=False, extra="") -> str:
    return line(a, b, stroke, width, f'marker-end="url(#{"arrow-muted" if muted else "arrow"})" {extra}')


def dot(p, r=4.5, fill=INK, stroke="#fff", sw=1.2) -> str:
    return f'<circle cx="{f(p[0])}" cy="{f(p[1])}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'


def ring(p, r=6, stroke=INK, sw=1.5) -> str:
    return f'<circle cx="{f(p[0])}" cy="{f(p[1])}" r="{r}" fill="none" stroke="{stroke}" stroke-width="{sw}"/>'


def square(p, k=4.5, fill="#fff", stroke=INK, sw=1.4) -> str:
    return f'<rect x="{f(p[0] - k)}" y="{f(p[1] - k)}" width="{f(2 * k)}" height="{f(2 * k)}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'


def text(p, s, cls="", anchor="start") -> str:
    c = f' class="{cls}"' if cls else ""
    return f'<text x="{f(p[0])}" y="{f(p[1])}" text-anchor="{anchor}"{c}>{s}</text>'


def lines(p, rows, cls="", anchor="start", step=16, space=3.4) -> list[str]:
    """Text rows; leading spaces indent a row (SVG drops them), `space` px each at 11 px text:
    two spaces hang under the text after a "· " bullet, three under "2. "."""
    out = []
    for i, r in enumerate(rows):
        n = len(r) - len(r.lstrip(" "))
        out.append(text((p[0] + n * space, p[1] + i * step), r.lstrip(" "), cls, anchor))
    return out


def rounded_rect(x0, y0, x1, y1, r, n=10, top=None):
    """Clockwise rounded rectangle from the TL arc; `top(t)` bends the top side upwards."""
    pts = []
    arcs = [((x0 + r, y0 + r), math.pi, 1.5 * math.pi), ((x1 - r, y0 + r), 1.5 * math.pi, 2 * math.pi),
            ((x1 - r, y1 - r), 0, 0.5 * math.pi), ((x0 + r, y1 - r), 0.5 * math.pi, math.pi)]
    for k, (c, a0, a1) in enumerate(arcs):
        for a in np.linspace(a0, a1, n):
            pts.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a)))
        if k == 0 and top is not None:
            for t in np.linspace(0, 1, 40)[1:-1]:
                x = x0 + r + t * (x1 - x0 - 2 * r)
                pts.append((x, y0 - top((x - x0) / (x1 - x0))))
    return np.array(pts)


# ---------------------------------------------------------------------------- outline.md

def fig_edge_lines():
    x0, y0, x1, y1, r = 190, 50, 380, 315, 13
    b = []
    b.append(poly(rounded_rect(x0, y0, x1, y1, r), CARD_LINE, 1.5, CARD, True))
    b.append('<path d="M150 330 Q170 270 215 268 Q250 275 240 330 Z" fill="#d9b99b" stroke="#b08968"/>')  # a thumb
    b.append(text((150, 345), "hidden corner", "s"))
    sides = {"top": ((x0, y0), (x1, y0)), "right": ((x1, y0), (x1, y1)), "bottom": ((x1, y1), (x0, y1)),
             "left": ((x0, y1), (x0, y0))}
    for e, (a, c) in sides.items():
        a, c = np.array(a, float), np.array(c, float)
        d = (c - a) / np.linalg.norm(c - a)
        b.append(line(a - 45 * d, c + 45 * d, EDGE[e], 1.4, 'stroke-dasharray="6 4"'))
        b.append(line(a, c, EDGE[e], 1.6))
        for t in (0.25, 0.75):
            b.append(dot(a + t * (c - a), 6, EDGE[e], "#000", 1.2))
    for p in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        b.append(ring(p, 7, INK))
    b += lines((430, 70), ["<tspan class='h'>Edge lines → corners</tspan>"])
    b += lines((430, 100), ["2 points on each straight edge", "(more points: a least-squares line)."], "s")
    b += lines((430, 150), ["The lines are extended (dashed);", "each corner is where two lines", "cross (rings)."], "s")
    b += lines((430, 216), ["The rounded corner is never clicked,", "so hidden or chipped corners", "do not matter."], "s")
    b.append(arrow((425, 222), (388, 316), MUTED, muted=True))
    svg("outline-edge-lines.svg", 680, 370, b)


def bulge(t, c=18):
    """A smooth schematic bulge (flat where it meets the corner arcs)."""
    return c * (4 * t * (1 - t)) ** 2


def fig_model():
    b = []
    # photo side: a perspective quad with a bent top, drawn by mapping the card-space shape
    src = np.float32([[0, 0], [190, 0], [190, 265], [0, 265]])
    dst = np.float32([[70, 80], [262, 58], [286, 320], [48, 306]])
    hom = cv2.getPerspectiveTransform(src, dst)
    shape = rounded_rect(0, 0, 190, 265, 12, top=lambda t: bulge(t))
    photo = cv2.perspectiveTransform(shape.reshape(-1, 1, 2).astype(np.float32), hom).reshape(-1, 2)
    quad = dst
    b.append(text((40, 32), "photo", "h"))
    b.append(poly(photo, CARD_LINE, 1.5, CARD, True))
    b.append(poly(quad, GUIDE, 1, closed=True, extra='stroke-dasharray="4 3"'))
    for p, n in zip(quad, ["TL", "TR", "BR", "BL"]):
        b.append(ring(p, 5, INK, 1.3))
        b.append(text((p[0] + (-22 if n in ("TL", "BL") else 9), p[1] + (-6 if n[0] == "T" else 16)), n, "s"))
    b += lines((40, 350), ["quad: 4 corners (dashed);", "the card bulges at the top"], "s")
    # arrow H
    b.append(arrow((310, 180), (400, 180)))
    b += lines((355, 166), ["H"], "h", "middle")
    b += lines((355, 200), ["homography:", "perspective removed"], "s", "middle")
    # card space
    x0, y0, w, h = 440, 70, 190, 265
    b.append(text((440, 32), "card space (rectified)", "h"))
    b.append(poly(rounded_rect(x0, y0, x0 + w, y0 + h, 12, top=lambda t: bulge(t)), CARD_LINE, 1.5, CARD, True))
    b.append(poly([(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)], GUIDE, 1, closed=True, extra='stroke-dasharray="4 3"'))
    # profile annotation on top
    b.append(arrow((x0 + w / 2, y0), (x0 + w / 2, y0 - bulge(0.5) + 2), KEY["bend"], 1.5))
    b.append(text((x0 + w / 2 + 10, y0 - 4), "p(t)", "m"))
    b.append(text((x0 - 4, y0 - 6), "t = 0", "s", "end"))
    b.append(text((x0 + w + 4, y0 - 6), "t = 1", "s"))
    # radius at BR
    c = (x0 + w - 12, y0 + h - 12)
    b.append(line(c, (c[0] + 12 / math.sqrt(2), c[1] + 12 / math.sqrt(2)), ACCENT, 1.3))
    b.append(dot(c, 2, ACCENT, ACCENT, 0))
    b.append(text((x0 + w + 8, y0 + h + 2), "radius r", "s"))
    b += lines((660, 90), ["<tspan class='h'>The model of tile 1b</tspan>"])
    b += lines((660, 118), [
        "1. quad → homography H",
        "2. per side a bend profile p(t):",
        "   the outward shift of the edge",
        "   over t ∈ [0, 1], clockwise",
        "   (a polynomial, at most cubic)",
        "3. corner radius r",
    ], "s")
    b += lines((660, 230), [
        "The output warp maps every card",
        "pixel back to the photo: first the",
        "bend shift (the 4 profiles blended",
        "across the card), then H⁻¹.",
        "The outline of tile 1b is that",
        "mapping of the rounded rectangle.",
    ], "s")
    b.append(f'<path d="M535 350 Q380 400 230 352" fill="none" stroke="{MUTED}" stroke-width="1.2" stroke-dasharray="5 4" marker-end="url(#arrow-muted)"/>')
    b.append(text((355, 392), "bend shift, then H⁻¹: card pixel → photo", "s", "middle"))
    svg("outline-model.svg", 900, 405, b)


def fig_key_points():
    b = []
    x0, y0, w, h, r = 70, 60, 190, 265, 14
    top = lambda t: bulge(t, 16)  # noqa: E731
    b.append(poly(rounded_rect(x0, y0, x0 + w, y0 + h, r, top=top), CARD_LINE, 1.5, CARD, True))
    b.append(poly([(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)], GUIDE, 1, closed=True, extra='stroke-dasharray="4 3"'))
    corners = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
    for i in range(4):
        a, c = np.array(corners[i], float), np.array(corners[(i + 1) % 4], float)
        for t in (0.25, 0.75):
            b.append(dot(a + t * (c - a), 5, KEY["edge"], "#000"))
    b.append(dot((x0 + w / 2, y0 - top(0.5)), 6, KEY["bend"], "#000"))
    s = 1 / math.sqrt(2)
    for (cx, cy), (dx, dy) in zip([(x0 + r, y0 + r), (x0 + w - r, y0 + r), (x0 + w - r, y0 + h - r), (x0 + r, y0 + h - r)],
                                  [(-1, -1), (1, -1), (1, 1), (-1, 1)]):
        b.append(dot((cx + dx * r * s, cy + dy * r * s), 5, KEY["corner"], "#000"))
    # legend
    lx = 300
    b.append(dot((lx, 80), 5, KEY["edge"], "#000"))
    b += lines((lx + 14, 84), ["edge: 2 per side, on the quad's side line", "(the straight dashed rectangle)"], "s")
    b.append(dot((lx, 126), 6, KEY["bend"], "#000"))
    b += lines((lx + 14, 130), ["bend: only where a side curves,", "1 to 4 points on the curve"], "s")
    b.append(dot((lx, 172), 5, KEY["corner"], "#000"))
    b += lines((lx + 14, 176), ["corner: the 45° point of each", "rounded corner"], "s")
    b += lines((lx, 226), ["straight card: 8 + 4 = 12 points", "each curved side adds 1–4"], "", step=18)
    # corner zoom
    zx, zy, R = 600, 70, 150
    cx, cy = zx + R, zy + R
    b.append(text((zx, 40), "one corner, enlarged", "h"))
    b.append(line((zx, zy), (zx + 230, zy), EDGE["top"], 1.5))
    b.append(line((zx, zy), (zx, zy + 230), EDGE["left"], 1.5))
    arc = [(cx + R * math.cos(a), cy + R * math.sin(a)) for a in np.linspace(math.pi, 1.5 * math.pi, 40)]
    b.append(poly(arc, CARD_LINE, 2))
    b.append(line((zx, zy), (cx, cy), GUIDE, 1, 'stroke-dasharray="4 3"'))
    b.append(line((cx, cy), (cx - R * s, cy - R * s), ACCENT, 1.4))
    b.append(text(((cx + cx - R * s) / 2 + 8, (cy + cy - R * s) / 2 + 14), "r", "m"))
    b.append(dot((cx, cy), 2.5, ACCENT, ACCENT, 0))
    b.append(text((cx + 6, cy + 14), "centre", "s"))
    q = (cx - R * s, cy - R * s)
    b.append(dot(q, 6, KEY["corner"], "#000"))
    d = R * (1 - s)
    b.append(line((zx, zy - 12), (zx + d, zy - 12), INK, 1, 'marker-start="url(#dim)" marker-end="url(#dim)"'))
    b.append(line((zx + d, zy - 16), (zx + d, q[1]), GUIDE, 0.8, 'stroke-dasharray="2 3"'))
    b.append(text((zx + d / 2, zy - 18), "d", "m", "middle"))
    b.append(ring((zx, zy), 6, INK))
    b += lines((zx - 10, zy + 270), ["The arc touches both side lines, so its", "centre lies on the 45° line from the corner.",
                                          "The 45° point is d = r(1 − 1/√2) from the corner", "along each side: r = d / (1 − 1/√2)."], "s")
    svg("outline-key-points.svg", 900, 410, b)


def fig_profiles():
    b = []
    w, h, gap, x0, base = 230, 120, 50, 30, 150
    t = np.linspace(0, 1, 101)
    tr = 0.07
    cases = [
        ("1 point: a bulge", "c·t(1−t)", 4 * t * (1 - t), [0.5]),
        ("2 points: bulge + lean", "a·t(1−t) + b·t²(1−t)", 3.5 * t * (1 - t) + 3.2 * t * t * (1 - t), [1 / 3, 2 / 3]),
        ("3–4 points: free cubic", "e.g. a curled corner", 0.9 - 2.6 * t + 4.1 * t * t - 2.3 * t ** 3 + 0.3, [tr, 0.36, 0.64, 1 - tr]),
    ]
    for k, (title, formula, p, ts) in enumerate(cases):
        ox = x0 + k * (w + gap)
        scale = 70 / max(np.abs(p).max(), 1e-9)
        b.append(text((ox, 40), title, "h"))
        b.append(text((ox, 58), formula, "m"))
        b.append(f'<rect x="{ox}" y="{base - h + 40}" width="{f(tr * w)}" height="{h}" fill="#eee"/>')
        b.append(f'<rect x="{f(ox + (1 - tr) * w)}" y="{base - h + 40}" width="{f(tr * w)}" height="{h}" fill="#eee"/>')
        b.append(line((ox, base + 40), (ox + w, base + 40), GUIDE, 1))
        b.append(poly(np.c_[ox + t * w, base + 40 - p * scale], KEY["bend"], 2))
        for ti in ts:
            pi = np.interp(ti, t, p)
            b.append(dot((ox + ti * w, base + 40 - pi * scale), 5, KEY["bend"], "#000"))
        b.append(text((ox, base + 58), "t = 0", "s"))
        b.append(text((ox + w, base + 58), "t = 1", "s", "end"))
    b += lines((x0, 245), [
        "Each side gets the fewest points whose curve rebuilds its profile within 0.5 photo px over the whole side.",
        "The points sit between the corner arcs (grey); the restricted shapes for 1 and 2 points return to 0 at the",
        "corners, so few points still fix the curve. Profiles are at most cubic, so 4 points are always enough.",
    ], "s")
    svg("outline-profiles.svg", 880, 300, b)


def fig_douglas_peucker():
    rng = np.random.default_rng(4)
    b = []
    # a side with a rounded corner at each end and a slight bend, measured with noise
    xs = np.linspace(40, 560, 110)
    def true_y(x):
        u = (x - 40) / 520
        y = 120 - 30 * 4 * u * (1 - u)
        return y
    pts = np.c_[xs, true_y(xs)]
    noisy = pts + np.c_[np.zeros(len(xs)), rng.normal(0, 0.5, len(xs))]
    outl = [17, 18, 60]
    noisy[outl, 1] += np.array([16, 17, -14])
    inl = np.ones(len(noisy), bool)
    inl[outl] = False
    keep = cv2.approxPolyDP(noisy[inl].astype(np.float32).reshape(-1, 1, 2), 2.5, False).reshape(-1, 2)
    b.append(text((40, 32), "measured points → Douglas–Peucker", "h"))
    for p, ok in zip(noisy, inl):
        b.append(dot(p, 2.2, "#8fbf8f" if ok else "#d77", "none", 0))
    # tolerance band around the kept polyline
    for a, c in zip(keep[:-1], keep[1:]):
        d = (c - a) / np.linalg.norm(c - a)
        n = np.array([-d[1], d[0]]) * 2.5
        b.append(poly([a + n, c + n, c - n, a - n], "none", 0, "rgba(25,113,194,0.10)", True))
    b.append(poly(keep, ACCENT, 1.6))
    for p in keep:
        b.append(dot(p, 4, ACCENT, "#fff"))
    b += lines((40, 175), [
        f"{inl.sum()} measured edge points (green; red: dropped, they jump away from their neighbours)",
        f"→ {len(keep)} vertices (blue). A vertex is kept only where dropping it would move the line by more than",
        "the tolerance (the blue band, ±2.5 px here). Straight stretches collapse to their two ends.",
    ], "s")
    # gap: open run
    ox = 620
    b.append(text((ox, 32), "a hidden stretch stays open", "h"))
    arc = [(ox + 40 + 60 + 60 * math.cos(a), 70 + 60 + 60 * math.sin(a)) for a in np.linspace(math.pi, 1.5 * math.pi, 20)]
    full = np.vstack([np.c_[np.full(8, ox + 40), np.linspace(250, 135, 8)], arc, np.c_[np.linspace(ox + 105, ox + 240, 8), np.full(8, 70)]])
    b.append(poly(full, GUIDE, 1, extra='stroke-dasharray="3 3"'))
    b.append(f'<path d="M{ox + 20} 50 q40 -10 70 30 q20 40 -20 70 q-40 10 -50 -20z" fill="#d9b99b" stroke="#b08968"/>')
    b.append(poly(full[:6], ACCENT, 1.6))
    b.append(poly(full[-6:], ACCENT, 1.6))
    b.append(line(full[5], full[-6], "#d33", 1.2, 'stroke-dasharray="4 3"'))
    b.append(text(((full[5][0] + full[-6][0]) / 2 + 10, (full[5][1] + full[-6][1]) / 2 + 22), "✗ no shortcut", "s"))
    b += lines((ox, 280), ["Each run of measured points is thinned", "on its own; coverage = share of the", "outline where an edge was found."], "s")
    svg("outline-douglas-peucker.svg", 900, 330, b)


def fig_bezier():
    b = []
    ox, oy, R = 80, 70, 120
    cx, cy = ox + R, oy + R
    arc_a, arc_b = (ox, cy), (cx, oy)  # arc from the left side's end to the top side's start
    k = 0.5523 * R
    side_end = (cx + 300, oy + 6)
    b.append(text((40, 36), "a corner and the side after it: two cubic Bézier segments", "h"))
    # the curve
    b.append(f'<path d="M{f(ox)} {f(cy + 120)} L{f(arc_a[0])} {f(arc_a[1])} C{f(ox)} {f(cy - k)} {f(cx - k)} {f(oy)} {f(cx)} {f(oy)} '
             f'C{f(cx + 100)} {f(oy - 8)} {f(cx + 200)} {f(oy - 6)} {f(side_end[0])} {f(side_end[1])}" fill="none" stroke="{CARD_LINE}" stroke-width="2"/>')
    handles = [(arc_a, (ox, cy - k)), (arc_b, (cx - k, oy)), (arc_b, (cx + 100, oy - 8)), (side_end, (cx + 200, oy - 6))]
    for a, hp in handles:
        b.append(line(a, hp, GUIDE, 1))
        b.append(ring(hp, 4, "#e8590c", 1.4))
    for a in (arc_a, arc_b, side_end):
        b.append(square(a, 4.5, "#fff", INK))
    b.append(text((ox - 12, cy + 4), "anchor", "s", "end"))
    b.append(text((cx - k - 8, oy - 12), "handle", "s", "end"))
    b.append(text((ox + 10, cy - k / 2), "≈ 0.55·r", "s"))
    b += lines((560, 120), [
        "8 segments: 4 corner arcs and 4 sides.",
        "Anchors (squares) lie on the outline where",
        "an arc meets a side; handles (circles) point",
        "along the outline's direction there, so the",
        "segments join without a kink.",
        "Only the handle lengths are fitted (least",
        "squares on points of the true curve); for a",
        "quarter circle they come out near 0.55·r.",
    ], "s")
    svg("outline-bezier.svg", 900, 270, b)


def fig_mesh():
    b = []
    shape = rounded_rect(60, 60, 250, 325, 14, n=5, top=lambda t: bulge(t, 10))
    boundary = cv2.approxPolyDP(shape.astype(np.float32).reshape(-1, 1, 2), 1.5, True).reshape(-1, 2).astype(float)
    inner = np.array([[60 + 190 * i / 3, 60 + 265 * j / 4] for i in range(1, 3) for j in range(1, 4)], float)
    verts = np.vstack([boundary, inner])
    sub = cv2.Subdiv2D((0, 0, 400, 400))
    for p in verts:
        sub.insert((float(p[0]), float(p[1])))
    contour = boundary.astype(np.float32).reshape(-1, 1, 2)
    tris = []
    for t in sub.getTriangleList().reshape(-1, 3, 2):
        if t.min() < 0 or t.max() > 400:
            continue
        cxy = t.mean(0)
        if cv2.pointPolygonTest(contour, (float(cxy[0]), float(cxy[1])), False) >= 0:
            tris.append(t)
    # the mesh is built in card space; the left drawing shows it on a "photo" (in perspective)
    src = np.float32([[60, 60], [250, 60], [250, 325], [60, 325]])
    photo = cv2.getPerspectiveTransform(src, np.float32([[70, 80], [262, 58], [286, 320], [48, 306]]))
    card = cv2.getPerspectiveTransform(src, np.float32([[470, 60], [660, 60], [660, 325], [470, 325]]))

    def to(hom, pts):
        return cv2.perspectiveTransform(np.asarray(pts, np.float32).reshape(-1, 1, 2), hom).reshape(-1, 2)

    hi = max(range(len(tris)), key=lambda i: -abs(tris[i].mean(0)[0] - 190) - abs(tris[i].mean(0)[1] - 130))
    b.append(text((40, 36), "photo", "h"))
    b.append(text((470, 36), "card space", "h"))
    for hom, faint in ((photo, False), (card, True)):
        b.append(poly(to(hom, boundary), CARD_LINE, 1, CARD, True))
        for i, t in enumerate(tris):
            b.append(poly(to(hom, t), ACCENT, 0.6 if faint else 0.8, "rgba(25,113,194,0.22)" if i == hi else "none", True,
                          'opacity="0.55"' if faint and i != hi else ""))
        for p in to(hom, boundary):
            b.append(dot(p, 2.4, INK, "#fff", 0.8))
        for p in to(hom, inner):
            b.append(dot(p, 2.4, "#888", "#fff", 0.8))
    t1, t2 = to(photo, tris[hi]), to(card, tris[hi])
    b.append(f'<path d="M{f(t1.mean(0)[0] + 12)} {f(t1.mean(0)[1])} Q370 100 {f(t2.mean(0)[0] - 14)} {f(t2.mean(0)[1])}" fill="none" stroke="{INK}" stroke-width="1.2" marker-end="url(#arrow)"/>')
    b.append(text((370, 96), "one affine map per triangle", "s", "middle"))
    b += lines((700, 90), [
        "Vertices: the thinned outline (black)",
        "plus a few points inside (grey),",
        "connected by Delaunay triangulation;",
        "triangles outside the outline dropped.",
        "",
        "Each triangle could be warped with its",
        "own affine map (a piecewise-affine",
        "warp): an alternative to homography +",
        "bend for strongly bent cards (later).",
    ], "s")
    svg("outline-mesh.svg", 960, 360, b)


# ---------------------------------------------------------------------------- approach.md

def fig_pipeline_overview():
    b = []
    steps = [
        ("Signals", "colour edges, LSD lines,", "background model, depth", "tiles 2 3 4 5 8"),
        ("Candidates", "quads from contours, line", "pairs; scored and ranked", "tiles 6 · 1 (yellow)"),
        ("Refine", "each side: search along", "its normal, robust line", "tile 7"),
        ("Rectify", "border snap, bend, content", "alignment, corner anchor", "tiles 9 9b · 1b 1c"),
        ("Corner check", "rounded-corner template", "per corner: ok/cut/off…", "tile 9 (colours)"),
        ("Analyse", "pose, ratio, glare,", "sharpness, text layout", "tiles 11 · 10"),
    ]
    bw, bh, gap, y = 175, 104, 26, 60
    b.append(text((20, 34), "From photo to card: the steps and the debug-grid tiles that show them", "h"))
    for i, (name, l1, l2, tiles) in enumerate(steps):
        x = 20 + i * (bw + gap)
        b.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="8" fill="#f1f3f5" stroke="#adb5bd"/>')
        b.append(text((x + 12, y + 24), f"{i + 1}. {name}", "h"))
        b += lines((x + 12, y + 46), [l1, l2], "s")
        b.append(text((x + 12, y + 92), tiles, "m"))
        if i:
            b.append(arrow((x - gap + 2, y + bh / 2), (x - 3, y + bh / 2)))
    b += lines((20, 200), [
        "Tile 1 shows the final quad on the photo, 1b the exact output area mapped back (fit check), 1c the outline key points,",
        "10 the output and 11 all measurements and warnings. Run: <tspan class='m'>uv run card-straightener extract PHOTO --debug</tspan> (grid.jpg).",
    ], "s")
    svg("pipeline-overview.svg", 20 + 6 * bw + 5 * gap + 20, 240, b)


def fig_pipeline_candidates():
    b = []
    b.append(text((20, 32), "1–2. Signals and candidates", "h"))
    # photo: background lines, card, an inner frame, a stand edge
    b.append('<rect x="20" y="50" width="340" height="300" fill="#e9ecef"/>')
    b.append(line((20, 300), (360, 290), "#868e96", 2))  # table edge
    card = np.array([[110, 80], [270, 70], [285, 300], [100, 305]], float)
    b.append(poly(card, CARD_LINE, 1.5, CARD, True))
    inner = card + np.array([[14, 14], [-14, 14], [-14, -14], [14, -14]])
    b.append(poly(inner, "#bfa76a", 1.2, "none", True))
    # candidates
    b.append(poly(card + 0.0, KEY["edge"], 2.2, "none", True))
    b.append(poly(inner, "#f59f00", 1.6, "none", True, 'stroke-dasharray="6 3"'))
    b.append(poly([[20, 310], [360, 300]], "#e03131", 1.4, extra='stroke-dasharray="2 3"'))
    b.append(text((372, 300), "overhang: an edge that runs on past", "s"))
    b.append(text((372, 315), "the corners is a table or stand", "s"))
    b.append(text((372, 90), "#0 the card (green)", "s"))
    b.append(text((372, 140), "#1 inner frame (orange): often", "s"))
    b.append(text((372, 155), "scores as well; replaced by", "s"))
    b.append(text((372, 170), "“the same rectangle, larger”", "s"))
    # side support inset
    ox = 600
    b += lines((ox, 70), ["<tspan class='h'>Score = product of terms</tspan>"])
    b += lines((ox, 96), [
        "· edge support: gradient across each side",
        "  (texture along the side does not count)",
        "· 63:88 ratio after perspective",
        "· background outside, foreground inside",
        "· colour contrast across the sides",
        "· area, corner angles, overhang",
        "",
        "One hidden side is completed from the",
        "other three and the card ratio.",
    ], "s")
    svg("pipeline-candidates.svg", 880, 370, b)


def fig_pipeline_refine():
    b = []
    b.append(text((20, 32), "3. Refine: each side searched along its normal", "h"))
    x0, x1, y = 60, 520, 170
    rng = np.random.default_rng(2)
    b.append(f'<rect x="{x0 - 40}" y="{y}" width="{x1 - x0 + 80}" height="120" fill="{CARD}"/>')
    b.append(line((x0 - 40, y), (x1 + 40, y), CARD_LINE, 1.5))
    b.append(line((x0 - 40, y + 18), (x1 + 40, y + 18), "#bfa76a", 1.2))  # inner border line
    b.append(text((x1 + 44, y + 22), "inner line", "s"))
    b.append(text((x1 + 44, y + 4), "card edge", "s"))
    zone = 50
    b.append(f'<rect x="{x0 - 40}" y="{y - 60}" width="{zone}" height="200" fill="rgba(0,0,0,0.05)"/>')
    b.append(f'<rect x="{x1 + 40 - zone}" y="{y - 60}" width="{zone}" height="200" fill="rgba(0,0,0,0.05)"/>')
    b.append(text((x0 - 36, y - 66), "corner zone: skipped", "s"))
    pts = []
    for i, x in enumerate(np.linspace(x0 + 20, x1 - 20, 16)):
        b.append(line((x, y - 40), (x, y + 30), GUIDE, 0.8))
        off = rng.normal(0, 1.2)
        bad = i in (4, 11)
        if bad:
            off = 18
        pts.append((x, y + off, bad))
    for x, yy, bad in pts:
        b.append(dot((x, yy), 3.2, "#e03131" if bad else KEY["edge"], "#fff", 0.8))
    b.append(line((x0, y + 0.3), (x1, y - 0.3), ACCENT, 1.5, 'stroke-dasharray="7 3"'))
    b.append(text((x0 + 4, y - 48), "normal search lines", "s"))
    b.append(text((pts[4][0] + 8, pts[4][1] + 16), "outlier (inner line)", "s"))
    # profile inset
    ox, oy, w, h = 620, 90, 220, 120
    b.append(text((ox, oy - 30), "gradient along one normal", "h"))
    xs = np.linspace(0, 1, 120)
    g = 1.0 * np.exp(-((xs - 0.45) / 0.03) ** 2) + 0.75 * np.exp(-((xs - 0.62) / 0.03) ** 2) + 0.35 * np.exp(-((xs - 0.2) / 0.04) ** 2)
    b.append(line((ox, oy + h), (ox + w, oy + h), GUIDE))
    b.append(poly(np.c_[ox + xs * w, oy + h - g * (h - 10)], INK, 1.4))
    for xpk, lbl in ((0.2, "outer"), (0.45, "max · near"), (0.62, "")):
        b.append(text((ox + xpk * w, oy + h - (np.interp(xpk, xs, g)) * (h - 10) - 8), lbl, "s", "middle"))
    b.append(text((ox, oy + h + 16), "outside", "s"))
    b.append(text((ox + w, oy + h + 16), "inside", "s", "end"))
    b += lines((ox, oy + h + 44), [
        "Peak rules per sample: strongest (max),",
        "outermost strong one (outer), nearest to",
        "the estimate (near). Each hypothesis gets",
        "a robust (Tukey) line fit; the best supported",
        "wins. Support, rms and bend are reported.",
    ], "s")
    svg("pipeline-refine.svg", 880, 360, b)


def fig_pipeline_rectify():
    b = []
    b.append(text((20, 32), "4. Rectify: warp, border as a ruler, bend", "h"))
    # warp
    quad = np.array([[50, 80], [200, 60], [220, 290], [30, 280]])
    b.append(poly(quad, CARD_LINE, 1.5, CARD, True))
    b.append(arrow((235, 180), (285, 180)))
    b.append(text((260, 170), "H", "h", "middle"))
    x0, y0, w, h = 300, 60, 160, 224
    b.append(poly([(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)], CARD_LINE, 1.5, CARD, True))
    bw = 18
    b.append(poly([(x0 + bw, y0 + bw), (x0 + w - bw, y0 + bw), (x0 + w - bw, y0 + h - bw), (x0 + bw, y0 + h - bw)], "#bfa76a", 1.2, closed=True))
    # dimension line from the outer edge to the inner border line (the heads end on the lines)
    b.append(line((x0 + 0.8, y0 + 40), (x0 + bw - 0.6, y0 + 40), INK, 1, 'marker-start="url(#dim)" marker-end="url(#dim)"'))
    b.append(text((x0 + bw / 2, y0 + 34), "b", "m", "middle"))
    b += lines((x0, y0 + h + 24), ["63:88 card; the border has about", "the same width b on every side"], "s")
    # border snap
    ox = 520
    b.append(text((ox, 60), "border as a ruler", "h"))
    b += lines((ox, 84), [
        "A side placed correctly has the border's",
        "inner line b inside. A side without it, but",
        "with an edge b outside, sat on the inner",
        "line and is moved out (if the outer edge",
        "stops at the corners and 63:88 still holds).",
    ], "s")
    # bend
    b.append(text((ox, 190), "bend", "h"))
    t = np.linspace(0, 1, 60)
    bx, by, bwid = ox, 250, 260
    b.append(line((bx, by), (bx + bwid, by), GUIDE, 1, 'stroke-dasharray="4 3"'))
    b.append(poly(np.c_[bx + t * bwid, by - 16 * 4 * t * (1 - t) - 6 * t ** 3], KEY["bend"], 2))
    b += lines((ox, 280), [
        "Measured again on the rectified card: per side a",
        "smooth profile (cubic if well supported, else",
        "quadratic). The 4 profiles are blended across the",
        "card (Coons patch) and removed by a remap;",
        "iterated until the edges are straight.",
    ], "s")
    svg("pipeline-rectify.svg", 840, 370, b)


def fig_pipeline_corners():
    b = []
    b.append(text((20, 32), "5. Corner check on the rectified card", "h"))
    verdicts = [("ok", KEY["edge"], 0), ("off: curled / chipped", "#f08c00", 8), ("hidden: finger", "#f08c00", 0),
                ("cut: outside the photo", "#e03131", 0)]
    for k, (name, col, shift) in enumerate(verdicts):
        ox, oy, s, r = 30 + k * 200, 60, 150, 40
        b.append(f'<rect x="{ox}" y="{oy}" width="{s}" height="{s}" fill="#e9ecef"/>')
        card = rounded_rect(ox + 40 + shift, oy + 40 + shift, ox + 400, oy + 400, r, n=16)
        clip = f'<clipPath id="c{k}"><rect x="{ox}" y="{oy}" width="{s}" height="{s}"/></clipPath>'
        b.append(clip)
        b.append(f'<g clip-path="url(#c{k})">' + poly(card, CARD_LINE, 1.5, CARD, True) + "</g>")
        tmpl = [(ox + 40 + r + r * math.cos(a), oy + 40 + r + r * math.sin(a)) for a in np.linspace(math.pi, 1.5 * math.pi, 14)]
        b.append(poly(tmpl, col, 2, extra='stroke-dasharray="3 3"'))
        if k == 2:
            b.append(f'<path d="M{ox} {oy + 30} q50 -10 75 30 q10 40 -30 55 q-30 5 -45 -10z" fill="#d9b99b" stroke="#b08968"/>')
        if k == 3:
            b.append(f'<rect x="{ox}" y="{oy}" width="{s}" height="58" fill="#343a40"/>')
            b.append(text((ox + 6, oy + 20), "image border", "s"))
        b.append(text((ox, oy + s + 20), name, "s"))
    b += lines((30, 270), [
        "A rounded-corner template (dashed) is searched over radius and small shifts. When three corners agree on",
        "a radius, it is used for the transparent output and for the outline (tile 1b). The verdicts do not move the quad.",
    ], "s")
    svg("pipeline-corners.svg", 830, 310, b)


def fig_pipeline_anchor():
    b = []
    b.append(text((20, 32), "Corner anchor: move a side's end onto a clearly visible corner", "h"))
    # panel A: a curled bottom-left corner on the rectified card (outward: down is out)
    ox, oy, s = 30, 60, 230
    xl, yb, r, m, span = ox + 50, oy + 160, 34, 22, 200
    b.append(f'<clipPath id="anc"><rect x="{ox}" y="{oy}" width="{s}" height="{s - 30}"/></clipPath>')
    b.append(f'<rect x="{ox}" y="{oy}" width="{s}" height="{s - 30}" fill="#e9ecef"/>')

    def bottom(x):  # real bottom edge: rises by m towards the left corner, fading as (1 - u)^3
        u = np.clip((x - xl - r) / span, 0, 1)
        return yb - m * (1 - u) ** 3

    def outline(yc):  # left side, the corner arc at height yc, then the bottom edge
        pts = [(xl, oy - 20), (xl, yc - r)]
        pts += [(xl + r + r * math.cos(a), yc - r + r * math.sin(a)) for a in np.linspace(math.pi, 0.5 * math.pi, 16)]
        return pts

    real = outline(yb - m) + [(x, bottom(x)) for x in np.linspace(xl + r, ox + s + 20, 40)]
    fit = outline(yb) + [(ox + s + 20, yb)]
    b.append('<g clip-path="url(#anc)">')
    # the old outline's area, tinted: what the card does not cover is background inside the outline
    b.append(poly(fit + [(ox + s + 20, oy - 20)], "none", 0, "#f4c7c7", True))
    b.append(poly(real + [(ox + s + 20, oy - 20)], CARD_LINE, 1.5, CARD, True))
    b.append(poly(fit, "#e03131", 1.6, extra='stroke-dasharray="5 4"'))
    b.append("</g>")
    # the template found at the real corner: arc plus a straight piece on each side
    c = (xl + r, yb - m - r)
    arc = [(c[0] + r * math.cos(a), c[1] + r * math.sin(a)) for a in np.linspace(math.pi, 0.5 * math.pi, 16)]
    b.append(poly([(xl, c[1] - 30)] + arc + [(c[0] + 30, yb - m)], ACCENT, 2.4))
    p0 = (xl + r - r * math.sqrt(0.5), yb - r + r * math.sqrt(0.5))
    p1 = (p0[0], p0[1] - m)
    b.append(arrow(p0, (p1[0], p1[1] + 2)))
    b.append(text((p0[0] - 6, p0[1] - m / 2 + 4), "m", "m", "end"))
    b += lines((ox, oy + s - 6), [
        "dashed: the outline after bending",
        "blue: the corner template (arc + 2 edges)",
        "red: background inside the outline",
    ], "s")
    # panel B: the correction along the side
    bx, by, bw, bh = 320, 110, 230, 90
    b.append(text((bx, 70), "the correction along the side", "h"))
    b.append(line((bx, by + bh), (bx + bw, by + bh), GUIDE, 1))
    t = np.linspace(0, 1, 60)
    b.append(poly(np.c_[bx + bw - t * bw, by + bh - bh * t ** 3], KEY["bend"], 2.2))
    b.append(text((bx, by + bh + 18), "BL (t = 1)", "s"))
    b.append(text((bx + bw, by + bh + 18), "BR (t = 0)", "s", "end"))
    b.append(text((bx + 6, by + 4), "m", "m"))
    b += lines((bx, by + bh + 46), [
        "m·t³ (or m·(1−t)³ at the other end) is added to",
        "the side's bend profile: the full shift at the",
        "corner, fading out before the other corner.",
        "Repeated up to 3 times on the new rectification.",
    ], "s")
    # panel C: the colour test for inward moves
    cx, cy = 610, 90
    b.append(text((cx, 70), "moving in: is the strip background?", "h"))
    bands = [("outside", "#ced4da"), ("strip", "#ced4da"), ("card", CARD)]
    for k, (name, col) in enumerate(bands):
        b.append(f'<rect x="{cx}" y="{cy + k * 34}" width="120" height="26" fill="{col}" stroke="#adb5bd"/>')
        b.append(text((cx + 130, cy + k * 34 + 18), name, "s"))
    b.append(text((cx + 175, cy + 52), "≈ outside → move", "s"))
    b += lines((cx, cy + 126), [
        "Colours sampled along the side, next to the",
        "corner. A strip like the card means the arc",
        "found is an inner frame line (rounded print",
        "frame, image23): the side stays. Outward",
        "moves need no colour test.",
    ], "s")
    b += lines((30, 350), [
        "Gates: the template scores clearly better at the shift than at the outline (both straight parts and the arc), the corner is visible,",
        "and 4 px ≤ |m| ≤ 3 % of the card width. On the 23 confirmed photos of data/regression.jsonl it fires only on curled corners.",
    ], "s")
    svg("pipeline-anchor.svg", 880, 390, b)


def fig_pipeline_analyse():
    b = []
    b.append(text((20, 32), "6. Analyse the result", "h"))
    x0, y0, w, h = 40, 60, 160, 224
    b.append(poly([(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)], CARD_LINE, 1.5, CARD, True))
    b.append(f'<rect x="{x0 + 14}" y="{y0 + 30}" width="{w - 28}" height="90" fill="#dee2e6"/>')
    for i in range(5):
        b.append(f'<rect x="{x0 + 18}" y="{y0 + 135 + i * 16}" width="{w - 50 - (i % 2) * 30}" height="7" fill="none" stroke="#1098ad"/>')
    b.append(f'<rect x="{x0 + 18}" y="{y0 + 10}" width="{w - 70}" height="10" fill="none" stroke="#1098ad"/>')
    b.append(f'<ellipse cx="{x0 + 110}" cy="{y0 + 70}" rx="22" ry="12" fill="#fff" opacity="0.9"/>')
    b.append(text((x0 + 110, y0 + 97), "glare", "s", "middle"))
    b += lines((240, 80), [
        "· pose: rotation and 3D tilt from the homography; measured ratio vs 63:88",
        "· edges: cut off at the image border, hidden sides, bent edges, extra content",
        "· light: brightness, contrast, clipped highlights (glare), sharpness, uneven light",
        "· layout: text lines (cyan boxes, PP-OCR detector)",
        "  · few lines: an art card",
        "  · no title line: a non-standard layout",
        "",
        "Everything lands in tile 11 (measurements &amp; warnings) and analysis.json.",
    ], "s", step=18)
    svg("pipeline-analyse.svg", 860, 310, b)


# ---------------------------------------------------------------------------- occlusion.md

OCC, SKIN, BG = "#c2255c", "#e8b896", "#cfd8dc"


def _edge_panel(ox, title, verdict, ok):
    """A stretch of the card's bottom edge: card strip above the outline, background below,
    with inside (blue) and outside (grey) sample profiles."""
    b = [text((ox, 32), title, "h")]
    x0, x1, y = ox, ox + 190, 140
    b.append(f'<rect x="{x0}" y="60" width="190" height="{y - 60}" fill="{CARD}"/>')
    b.append(f'<rect x="{x0}" y="{y - 22}" width="190" height="22" fill="#e9c46a"/>')  # border strip
    b.append(f'<rect x="{x0}" y="{y}" width="190" height="80" fill="{BG}"/>')
    return b, (x0, x1, y), [text((ox, 250), verdict, "", "start"), text((ox + 180, 250), "✓" if ok else "✗", "h", "end")]


def _profiles(b, x0, x1, y, marks=()):
    for x in np.arange(x0 + 10, x1, 16):
        hit = any(a <= x <= c for a, c in marks)
        b.append(line((x, y - 4), (x, y - 20), ACCENT if not hit else OCC, 2.4 if hit else 1.4))
        b.append(line((x, y + 4), (x, y + 18), MUTED if not hit else OCC, 2.4 if hit else 1.4))


def fig_occlusion_crossings():
    b = []
    # 1. finger over the edge: both sides change at the same place
    p, (x0, x1, y), v = _edge_panel(20, "finger over the edge", "inside foreign, outside too", True)
    p.append(f'<path d="M{x0 + 70} 230 C{x0 + 66} 150 {x0 + 80} 100 {x0 + 105} 98 C{x0 + 130} 100 {x0 + 136} 150 {x0 + 132} 230Z" fill="{SKIN}" stroke="#b08968"/>')
    p.append(line((x0, y), (x1, y), INK, 1.6))
    _profiles(p, x0, x1, y, [(x0 + 68, x0 + 134)])
    b += p + v
    # 2. glare: inside only
    p, (x0, x1, y), v = _edge_panel(240, "glare", "inside only", False)
    p.append(f'<ellipse cx="{x0 + 100}" cy="{y - 14}" rx="38" ry="12" fill="#fff" opacity="0.92"/>')
    p.append(line((x0, y), (x1, y), INK, 1.6))
    _profiles(p, x0, x1, y)
    b += p + v
    # 3. background changes: outside only
    p, (x0, x1, y), v = _edge_panel(460, "background changes", "outside only", False)
    p.append(f'<rect x="{x0 + 70}" y="{y}" width="70" height="80" fill="#607d8b"/>')
    p.append(line((x0, y), (x1, y), INK, 1.6))
    _profiles(p, x0, x1, y)
    b += p + v
    # 4. stand bar along the whole side: no neighbour shows the card, but the edge vanishes
    p, (x0, x1, y), v = _edge_panel(680, "stand bar along the side", "edge gone, unusual colour", True)
    p.append(f'<rect x="{x0 - 2}" y="{y - 26}" width="194" height="46" fill="#5c7cfa" opacity="0.95"/>')
    p.append(line((x0, y), (x1, y), INK, 1.6))
    _profiles(p, x0, x1, y, [(x0, x1)])
    b += p + v
    b += lines((20, 285), [
        "Blue ticks: the colour just inside the outline (the border strip), grey: just outside. A crossing (magenta) needs both: the inside",
        "differs from the strip nearby (foreign), and the outside differs from the outside nearby, continues the inside, or is nearer in depth.",
        "A bar covering a whole side has no clean neighbours; there the card edge vanishes (same hue inside and outside) over a long run,",
        "in a colour that is not the card's usual strip colour.",
    ], "s")
    svg("occlusion-crossings.svg", 900, 360, b)


def fig_occlusion_edges():
    b = []
    chain = KEY["bend"]
    # 1. clear stand: two hooks cross the outline at a slant; each hook (between its flanks) is the mask
    p, (x0, x1, y), v = _edge_panel(20, "clear stand", "hooks cross", True)
    for hx in (x0 + 40, x0 + 142):
        p.append(f'<path d="M{hx} {y} L{hx} {y - 30} L{hx + 8} {y - 30} L{hx + 8} {y}Z" fill="{OCC}" opacity="0.5"/>')
    p.append(f'<path d="M{x0 + 36} 230 L{x0 + 40} {y - 30} L{x0 + 48} {y - 30} L{x0 + 48} {y - 14} L{x0 + 142} {y - 14} L{x0 + 142} {y - 30} L{x0 + 150} {y - 30} L{x0 + 156} 230Z" fill="#e3f2fd" opacity="0.55" stroke="#90a4ae"/>')
    p.append(line((x0, y), (x1, y), INK, 1.6))
    p.append(line((x0 + 36, 228), (x0 + 40, y - 30), chain, 2.6))
    p.append(line((x0 + 156, 228), (x0 + 150, y - 30), chain, 2.6))
    p.append(line((x0 + 48, 228), (x0 + 48, y - 30), chain, 2.6))
    p.append(line((x0 + 142, 228), (x0 + 142, y - 30), chain, 2.6))
    b += p + v
    # 2. printed lines and holo texture end at the card's edge
    p, (x0, x1, y), v = _edge_panel(240, "printed lines, holo", "end at the edge", False)
    for k, xx in enumerate(range(x0 + 20, x1 - 10, 22)):
        p.append(line((xx, y - 2), (xx + 8, y - 40 + 6 * (k % 3)), "#8d6e63", 1.4))
    p.append(line((x0, y), (x1, y), INK, 1.6))
    b += p + v
    # 3. background lines end where the card covers them
    p, (x0, x1, y), v = _edge_panel(460, "background lines", "end at the card", False)
    for xx in range(x0 + 25, x1, 45):
        p.append(line((xx, 220), (xx - 10, y + 2), "#607d8b", 2))
    p.append(line((x0, y), (x1, y), INK, 1.6))
    b += p + v
    # 4. an edge along the outline (a sleeve, the stand's base, the card's frame line)
    p, (x0, x1, y), v = _edge_panel(680, "lines along the outline", "not across it", False)
    p.append(line((x0, y + 26), (x1, y + 26), "#607d8b", 2))
    p.append(line((x0, y - 30), (x1, y - 30), "#8d6e63", 1.4))
    p.append(line((x0, y), (x1, y), INK, 1.6))
    b += p + v
    b += lines((20, 285), [
        "Orange: colour Canny edges that cross the outline at a slant (at least 30°) and continue on both sides of it. Printed lines",
        "end at the card's edge, background lines where the card covers it, and edges along the outline are removed first. Two crossings",
        "close together are the flanks of a thin hook or foot; the area between them (magenta) is the mask. The stand's lip between the",
        "hooks is not marked.",
    ], "s")
    svg("occlusion-edges.svg", 900, 360, b)


def fig_occlusion_growth():
    b = []
    b.append(text((20, 32), "seeds and growth around one crossing", "h"))
    x0, y0, x1, y1 = 60, 60, 420, 300
    b.append(f'<rect x="20" y="50" width="440" height="310" fill="{BG}"/>')
    b.append(poly(rounded_rect(x0, y0, x1, y1 + 120, 18), CARD_LINE, 1.5, CARD, True))
    b.append(f'<rect x="210" y="170" width="250" height="170" fill="none" stroke="{ACCENT}" stroke-dasharray="5 4"/>')
    b.append(text((300, 186), "GrabCut window", "s"))
    # finger from the right
    finger = 'M460 230 C400 228 352 240 340 262 C330 285 352 300 380 300 L460 300Z'
    b.append(f'<path d="{finger}" fill="{SKIN}" stroke="#b08968"/>')
    for yy in (240, 252, 264, 276, 288):  # occluder seeds on the strip at the crossing
        b.append(line((404, yy), (418, yy), OCC, 3))
    for yy in (190, 202, 214, 318, 330):  # card seeds on the clean strip
        b.append(line((404, yy), (418, yy), "#2f9e44", 3))
    for yy in (240, 256, 272, 288):  # outside profile at the crossing
        b.append(line((424, yy), (440, yy), OCC, 1.6, 'stroke-dasharray="2 2"'))
    b.append(f'<path d="M420 236 L452 236 L452 300 L420 300Z" fill="none" stroke="{OCC}" stroke-dasharray="3 3"/>')
    b += lines((480, 80), [
        "1. Inside (card vs. not card): seeds 'not card' outside the card and on the strip",
        "  at the crossing (magenta), 'card' on the clean strip (green) and far from the",
        "  crossing; depth-near pixels are 'probably not card'. The window keeps the",
        "  colour models local.",
        "2. Outside (occluder vs. background), in a ring of 6 % of the card width beyond",
        "  the outline (dashed): the part found inside and the outside profile at the",
        "  crossing against the outside profile elsewhere. With --depth, nearer-than-card",
        "  pixels in the ring are added too.",
        "3. Keep regions that touch a crossing and either are nearer in depth, reach 6 %",
        "  of the width into the card, or cross the outline over 20 % of the width.",
    ], "s", step=18)
    svg("occlusion-growth.svg", 960, 360, b)


def fig_lineart_areas():
    """Lines -> enclosed areas -> joined colours, on a small scene run through the functions of `lineart`."""
    # The scene: a green body in four shades on a hill of one of these greens, before a sky in two blues.
    w, h = 300, 230
    ys, xs = np.indices((h, w))
    colors = np.array([(235, 206, 160), (222, 184, 130), (96, 150, 88), (150, 214, 160), (120, 184, 122), (96, 150, 88), (70, 116, 62)], np.uint8)  # BGR
    label = np.where(ys < 70, 0, 1)
    label[ys > 165 + 0.06 * xs] = 2
    body = (xs - 150) ** 2 + (ys - 120) ** 2 < 78 ** 2
    shade = np.digitize((xs - 150) * 0.6 + (ys - 120) * 0.8, (-25, 10, 40))
    label = np.where(body, 3 + shade, label).astype(np.int32)
    flat = colors[label]

    # Lines with a gap of 10 px at the top of the body.
    drawing = np.zeros((h, w), np.uint8)
    cv2.ellipse(drawing, (150, 120), (78, 78), 0, -86, 266, 1, 1)
    hill = ((ys == (165 + 0.06 * xs).astype(int)) & ~body).astype(np.uint8)
    drawing |= hill
    plane = planes.planes(drawing, None)
    areas = numbers._connected(label)[0]
    joined, joined_flat = planes.follow(flat, areas, flat, plane, 50)

    def panel(k: int, title: str, note: list[str], number: np.ndarray, picture: np.ndarray, drawn: bool) -> list[str]:
        per = np.zeros((int(number.max()) + 1, 3), np.uint8)
        per[number.ravel()] = picture.reshape(-1, 3)
        body = [vector.fill_group(f"areas{k}", number, per)]
        if drawn:
            body.append(vector.line_group(f"lines{k}", vector.trace_lines(drawing), 2.5))
        x = 20 + k * (w * 0.68 + 18)
        return [f'<g transform="translate({f(x)} 40) scale(0.68)">', *body, "</g>", text((x, 27), title, "h")] + lines((x, 218), note, "s")
    b = panel(0, "Flat colours and lines", ["Body and hill share one green.", "The outline has a gap at the top."], areas, flat, True)
    b += panel(1, "What the lines enclose", ["Every enclosed area, one tint each.", "The gap is bridged."], plane, planes.tinted(plane), True)
    b += panel(2, "Colours joined, 50 %", ["The sky is one colour, the four", "shades of the body are two."], joined, joined_flat, False)
    b += panel(3, "With the lines", ["Body and hill stay apart,", "as the line runs between them."], joined, joined_flat, True)
    svg("lineart-areas.svg", 925, 250, b)


def fig_lineart_fringes():
    """The three steps that take fringes and specks out of a highlighted colour, on a grid of pixels."""
    rows = ["...................",
            "..#######..........",
            "..#######.....#....",
            "..########.........",
            "..#############....",
            "..#######........##",
            "..#######........##",
            "...................",
            "###################",
            "..................."]
    mask = np.array([[c == "#" for c in r] for r in rows], np.uint8)
    square = np.ones((2, 2), np.uint8)
    core = cv2.dilate(cv2.erode(mask, square, anchor=(0, 0), borderValue=0), square, anchor=(1, 1))
    grown = cv2.dilate(core, np.ones((3, 3), np.uint8)) & mask
    count, lab, stats, _ = cv2.connectedComponentsWithStats(grown, connectivity=4)
    keep = stats[:, cv2.CC_STAT_AREA] >= 12
    keep[0] = False
    kept = keep[lab].astype(np.uint8)
    cell, b = 10.5, []
    steps = [("Pixels of one colour", ["a shape, a thin line that hangs", "on it, a fringe, two specks"], mask, mask), ("1. Drop what is thinner", ["only what holds a square", "of 2 x 2 px stays"], core, mask),
             ("2. Grow back by 1 px", ["within the old pixels, so", "shapes keep their corners"], grown, mask), ("3. Drop small pieces", ["connected pieces below", "the smallest area (12 px)"], kept, mask)]
    for k, (title, note, now, before) in enumerate(steps):
        x0 = 20 + k * (19 * cell + 24)
        b.append(text((x0, 27), title, "h"))
        for (y, x), v in np.ndenumerate(before):
            fill = ACCENT if now[y, x] else "#e3e6ea" if v else "#fafafa"
            b.append(f'<rect x="{f(x0 + x * cell)}" y="{f(40 + y * cell)}" width="{f(cell - 1)}" height="{f(cell - 1)}" fill="{fill}"/>')
        b += lines((x0, 168), note, "s")
    svg("lineart-fringes.svg", 912, 200, b)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for fn in (fig_edge_lines, fig_model, fig_key_points, fig_profiles, fig_douglas_peucker, fig_bezier, fig_mesh,
               fig_pipeline_overview, fig_pipeline_candidates, fig_pipeline_refine, fig_pipeline_rectify,
               fig_pipeline_corners, fig_pipeline_anchor, fig_pipeline_analyse, fig_occlusion_crossings,
               fig_occlusion_edges, fig_occlusion_growth, fig_lineart_areas, fig_lineart_fringes):
        fn()
