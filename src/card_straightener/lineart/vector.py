"""Paths from line maps and area maps, and the SVG files made of them. Own code, as Potrace is GPL."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Sequence

import cv2
import numpy as np

from .render import SCALE, WIDER

TOLERANCE = 0.45  # px, how far a simplified path may be from the traced one
MM_PER_INCH = 25.4


@dataclass
class Path:
    points: np.ndarray  # n x 2, x and y in px of the working picture
    closed: bool
    pair: tuple[int, int] = (-1, -1)  # border of areas: the areas left and right of it


# ---------------------------------------------------------------------------- tracing


def chains(edges: np.ndarray) -> list[tuple[list[int], bool]]:
    """Join edges (n x 2 point numbers) to runs of points that end at a loose end or a junction.
    True = closed, without its first point repeated.

    Flow:
      1. The neighbours of every point.
      2. From every end and junction along each edge until the next one.
      3. What is left are loops without a junction.
    """
    # 1. Neighbours.
    near: dict[int, list[int]] = defaultdict(list)
    for a, b in edges.tolist():
        near[a].append(b)
        near[b].append(a)
    used: set[tuple[int, int]] = set()

    def walk(a: int, b: int) -> list[int]:
        run = [a, b]
        used.update(((a, b), (b, a)))
        while len(near[b]) == 2 and b != run[0]:
            c = near[b][0] if near[b][0] != a else near[b][1]
            a, b = b, c
            used.update(((a, b), (b, a)))
            run.append(b)
        return run

    # 2. Runs between ends and junctions.
    out = []
    for a in list(near):
        if len(near[a]) != 2:
            for b in near[a]:
                if (a, b) not in used:
                    out.append((walk(a, b), False))

    # 3. Loops.
    for a in list(near):
        if len(near[a]) == 2 and (a, near[a][0]) not in used:
            out.append((walk(a, near[a][0])[:-1], True))
    return out


def smooth(points: np.ndarray, closed: bool, sigma: float) -> np.ndarray:
    """Average along the path, which rounds the pixel steps; open ends stay where they are."""
    n = len(points)
    if n < 4:
        return points
    r = min(round(3 * sigma), n - 1)
    weight = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    weight /= weight.sum()
    if closed:
        wide = np.concatenate([points[-r:], points, points[:r]])
    else:  # mirrored at the ends, so these do not move
        wide = np.concatenate([2 * points[0] - points[r:0:-1], points, 2 * points[-1] - points[-2:-r - 2:-1]])
    out = np.stack([np.convolve(wide[:, i], weight, "valid") for i in (0, 1)], 1)
    if not closed:
        out[[0, -1]] = points[[0, -1]]  # exactly, as borders are joined at equal ends
    return out


def simplify(points: np.ndarray, closed: bool) -> np.ndarray:
    return cv2.approxPolyDP(points.astype(np.float32)[:, None], TOLERANCE, closed)[:, 0]


def trace_lines(lines: np.ndarray, sigma: float = 2) -> list[Path]:
    """Paths of a map of 1 px lines (0/1)."""
    h, w = lines.shape
    m = np.pad(lines > 0, 1)
    number = np.arange((h + 2) * (w + 2)).reshape(h + 2, w + 2)
    edges = []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = m[:-1, 1:-1] if dy else m[1:, :-1]
        at = number[:-1, 1:-1] if dy else number[1:, :-1]
        there = (m[1:, 1 + dx:w + 1 + dx] if dy else m[1:, 1:]) & a
        if dy and dx:  # not across a corner that has a pixel: the line goes through that one
            there &= ~(m[:-1, 1 + dx:w + 1 + dx] | m[1:, 1:-1])
        edges.append(np.stack([at[there], at[there] + dy * (w + 2) + dx], 1))
    out = []
    for run, closed in chains(np.concatenate(edges)):
        p = np.array(run)
        xy = np.stack([p % (w + 2) - 0.5, p // (w + 2) - 0.5], 1)  # the pixel's middle
        out.append(Path(simplify(smooth(xy, closed, sigma), closed), closed))
    return out


def trace_borders(areas: np.ndarray, sigma: float = 2) -> list[Path]:
    """The borders between areas, each one once, so that neighbours fit exactly; -1 = outside of the picture."""
    h, w = areas.shape
    wide = np.pad(areas, 1, constant_values=-1)  # point (y, x) is the upper left corner of pixel (y, x)
    size = w + 1
    ys, xs = np.nonzero(wide[1:-1, :-1] != wide[1:-1, 1:])  # vertical pieces
    down = np.stack([ys * size + xs, (ys + 1) * size + xs], 1)
    yt, xt = np.nonzero(wide[:-1, 1:-1] != wide[1:, 1:-1])  # horizontal pieces
    right = np.stack([yt * size + xt, yt * size + xt + 1], 1)
    out = []
    for run, closed in chains(np.concatenate([down, right])):
        p = np.array(run)
        xy = np.stack([p % size, p // size], 1).astype(np.float64)

        # The areas on both sides of the first piece.
        (ax, ay), (bx, by) = xy[0].astype(int), xy[1].astype(int)
        x, y = min(ax, bx), min(ay, by)
        pair = (wide[y + 1, x], wide[y + 1, x + 1]) if ax == bx else (wide[y, x + 1], wide[y + 1, x + 1])
        rim = -1 in pair  # the picture's own edge stays straight
        fine = xy if rim else smooth(xy, closed, sigma)
        out.append(Path(simplify(fine, closed), closed, (int(pair[0]), int(pair[1]))))
    return out


# ---------------------------------------------------------------------------- SVG


def _curve(points: np.ndarray, closed: bool, start: bool = True) -> str:
    """Path data: a Catmull-Rom curve through the points as Bézier pieces; sharp corners stay sharp."""
    n = len(points)
    data = [f"M{points[0][0]:.1f} {points[0][1]:.1f}"] if start else []
    if n < 3:
        return "".join(data + [f"L{x:.1f} {y:.1f}" for x, y in points[1:]])
    step = np.diff(points, axis=0, append=points[:1])
    length = np.hypot(*step.T) + 1e-6
    unit = step / length[:, None]
    slope = np.zeros((n, 2))
    for i in range(n):
        if closed or 0 < i < n - 1:
            before, after = unit[i - 1], unit[i]
            if before @ after > 0.35:  # a bend, not a corner
                both = before + after
                slope[i] = both / np.hypot(*both)
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        a, b = points[i] + slope[i] * length[i] / 3, points[j] - slope[j] * length[i] / 3
        data.append(f"C{a[0]:.1f} {a[1]:.1f} {b[0]:.1f} {b[1]:.1f} {points[j][0]:.1f} {points[j][1]:.1f}")
    return "".join(data) + ("Z" if closed else "")


def area_paths(borders: list[Path]) -> dict[int, str]:
    """Path data per area, to be filled with the even-odd rule: its borders joined to rings."""
    of: dict[int, list[np.ndarray]] = defaultdict(list)
    out: dict[int, str] = defaultdict(str)
    for b in borders:
        for area in set(b.pair) - {-1}:
            if b.closed or np.array_equal(b.points[0], b.points[-1]):
                out[area] += _curve(b.points, b.closed) + "Z" * (not b.closed)
            else:
                of[area].append(b.points)
    for area, pieces in of.items():
        while pieces:
            ring = pieces.pop()
            first, end = tuple(ring[0]), tuple(ring[-1])
            data = _curve(ring, False)
            while end != first:
                k = next((i for i, p in enumerate(pieces) if end in (tuple(p[0]), tuple(p[-1]))), None)
                if k is None:
                    break
                p = pieces.pop(k)
                p = p if tuple(p[0]) == end else p[::-1]
                data += _curve(p, False, start=False)
                end = tuple(p[-1])
            out[area] += data + "Z"
    return dict(out)


def document(body: list[str], size: tuple[float, float], dpi: float) -> str:
    """The SVG file; `size` in px of the working picture, printed as large as the PNG."""
    w, h = size
    mm = SCALE / dpi * MM_PER_INCH
    head = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" width="{w * mm:.2f}mm" height="{h * mm:.2f}mm">'
    return "\n".join([head, f'<rect width="{w:g}" height="{h:g}" fill="#fff"/>', *body, "</svg>", ""])


def line_group(name: str, paths: list[Path], width: float, color: str = "#000") -> str:
    data = "".join(_curve(p.points, p.closed) for p in paths)
    return (f'<g id="{name}" fill="none" stroke="{color}" stroke-width="{width:.2f}" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="{data}"/></g>')


def hex_color(bgr: np.ndarray) -> str:
    b, g, r = (int(v) for v in bgr)
    return f"#{r:02x}{g:02x}{b:02x}"


def fill_group(name: str, areas: np.ndarray, colors: np.ndarray, borders: list[Path] | None = None) -> str:
    """The areas in their colours (`colors`: BGR per area). A thin stroke hides the seams between them."""
    paths = area_paths(borders if borders is not None else trace_borders(areas))
    shapes = [f'<path d="{d}" fill="{hex_color(colors[a])}" stroke="{hex_color(colors[a])}"/>' for a, d in sorted(paths.items())]
    return "\n".join([f'<g id="{name}" fill-rule="evenodd" stroke-width="0.6">', *shapes, "</g>"])


def lines_svg(parts: list[np.ndarray], widths: list[float], dpi: float = 300,
              areas: np.ndarray | None = None, flat: np.ndarray | None = None, between: Sequence[str] = ()) -> str:
    """The drawing as SVG with one group per role; with `areas` and `flat` the flat colours below it, and `between` on them."""
    h, w = parts[0].shape
    body = []
    if areas is not None and flat is not None:
        colors = np.zeros((int(areas.max()) + 1, 3), np.uint8)
        colors[areas.ravel()] = flat.reshape(-1, 3)
        body.append(fill_group("colours", areas, colors))
    body += between
    for name, part, width in reversed(list(zip(("outline", "subject", "background"), parts, widths))):
        if part.any():
            body.append(line_group(name, trace_lines(part), width + WIDER))
    return document(body, (w, h), dpi)
