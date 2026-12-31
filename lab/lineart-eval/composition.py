"""Trials for the composition pictures (plan 49): planes, basic shapes, main lines.
  uv run lab/lineart-eval/composition.py   ->  out/lineart-eval/{planes,shapes,shapes2}.jpg
"""

from __future__ import annotations

import cv2
import numpy as np
from depth_models import NAMES
from shading import lightness
from study_cards import load, sheet, tile

from card_straightener.lineart import planes as pl
from card_straightener.lineart.flatten import smooth
from card_straightener.lineart.lines import ellipse, thin
from card_straightener.lineart.vector import trace_lines


def ranked(v: np.ndarray) -> np.ndarray:
    lo, hi = np.percentile(v, [2, 98])
    return np.clip((v - lo) / max(hi - lo, 1e-6), 0, 1)


def planes(d: dict[str, np.ndarray], depth: float, count: int = 4, simplify: float = 50) -> np.ndarray:
    """Number of the plane per pixel, 0 = far. `depth`: weight of the depth map against the darkness (dark = near)."""
    subject = d["subject"].astype(np.int32)
    areas, _ = pl.follow(d["art"], d["areas"], d["flat"], subject, 70)
    n = int(areas.max()) + 1
    size = np.bincount(areas.ravel(), minlength=n)

    def mean(v: np.ndarray) -> np.ndarray:
        return np.bincount(areas.ravel(), v.ravel(), n) / size
    dark = 1 - ranked(lightness(smooth(d["art"], 4)).astype(np.float32))
    near = depth * mean(ranked(d["depth"])) + (1 - depth) * mean(dark)
    inside = mean(d["subject"].astype(float)) > 0.5
    # The background is divided, the subject is one plane in front of what lies behind it.
    value = near[areas].astype(np.float32)
    behind = value[::4, ::4][d["subject"][::4, ::4] == 0].reshape(-1, 1)
    cv2.setRNGSeed(1)
    k = count - 1 if inside.any() else count
    _, _, c = cv2.kmeans(behind, k, None, (3, 30, 1e-3), 3, cv2.KMEANS_PP_CENTERS)
    label = np.abs(value[..., None] - np.sort(c.ravel())).argmin(-1).astype(np.uint8)
    label[d["subject"] > 0] = k if inside.any() else label[d["subject"] > 0]
    # Large, calm shapes: the plane that has the most around a pixel.
    sigma = 1 + simplify / 5
    votes = np.stack([cv2.GaussianBlur((label == i).astype(np.float32), (0, 0), sigma if i < k else 3) for i in range(count)])
    if inside.any():
        votes[k] = (votes[k] > 0.5) * 2.0
    return votes.argmax(0)


def greys(plane: np.ndarray, count: int = 4) -> np.ndarray:
    return np.linspace(235, 45, count).astype(np.uint8)[plane]


def shape_of(mask: np.ndarray, polygon: bool = False) -> tuple[str, np.ndarray] | None:
    """The ellipse, box or triangle with the best overlap with a mask. With `polygon` one of at most 7 corners, if it fits clearly better."""
    found, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    big = max(found, key=cv2.contourArea)
    if len(big) < 20:
        return None
    ellipse_ = cv2.ellipse2Poly(*[(round(v[0]), round(v[1])) if isinstance(v, tuple) else v for v in _ellipse(mask)], 0, 360, 6)
    options = {"ellipse": ellipse_, "box": np.rint(cv2.boxPoints(cv2.minAreaRect(big))).astype(np.int32), "triangle": np.rint(cv2.minEnclosingTriangle(big)[1]).astype(np.int32).reshape(-1, 2)}
    best = None
    for name, p in options.items():
        m = cv2.fillPoly(np.zeros_like(mask), [p], 1)
        score = (m & mask).sum() / max(1, (m | mask).sum())
        if best is None or score > best[0]:
            best = (score, name, p)
    assert best
    if polygon:
        length = cv2.arcLength(big, True)
        p = next(q for q in (cv2.approxPolyDP(big, e * length, True) for e in np.arange(0.01, 0.2, 0.005)) if len(q) <= 7).reshape(-1, 2)
        if len(p) > 2:
            m = cv2.fillPoly(np.zeros_like(mask), [p], 1)
            if (m & mask).sum() / max(1, (m | mask).sum()) > best[0] + 0.08:
                return "polygon", p
    return best[1], best[2]


def _ellipse(mask: np.ndarray):
    """The ellipse with the same moments."""
    ys, xs = np.nonzero(mask)
    c = np.cov(np.stack([xs, ys]))
    w, v = np.linalg.eigh(c)
    return (float(xs.mean()), float(ys.mean())), (2 * float(w[1]) ** 0.5, 2 * float(w[0]) ** 0.5), round(float(np.degrees(np.arctan2(v[1, 1], v[0, 1]))))


def shapes(plane: np.ndarray, count: int = 4) -> np.ndarray:
    out = np.full((*plane.shape, 3), greys(np.zeros(1, int))[0], np.uint8)
    for i in range(1, count):
        n, lab, stats, _ = cv2.connectedComponentsWithStats((plane == i).astype(np.uint8), connectivity=4)
        for j in sorted(range(1, n), key=lambda j: -stats[j, cv2.CC_STAT_AREA])[:4]:
            if stats[j, cv2.CC_STAT_AREA] > 0.015 * plane.size and (found := shape_of((lab == j).astype(np.uint8))):
                cv2.fillPoly(out, [found[1]], (int(greys(np.array([i]))[0]),) * 3, cv2.LINE_AA)
                cv2.polylines(out, [found[1]], True, (40, 40, 200), 3, cv2.LINE_AA)
    return out


def shapes_in_lines(d: dict[str, np.ndarray], plane: np.ndarray, polygon: bool, percent: float = 60, smallest: float = 0.012) -> np.ndarray:
    """A shape for every area that the lines enclose, similar colours in it joined; the far ones first, each in the grey of its plane."""
    areas, _ = pl.follow(d["art"], d["areas"], d["flat"], d["planes"], percent)
    n = int(areas.max()) + 1
    size = np.bincount(areas.ravel(), minlength=n)
    near = np.rint(np.bincount(areas.ravel(), plane.ravel(), n) / size).astype(int)
    out = np.full((*plane.shape, 3), int(greys(np.zeros(1, int))[0]), np.uint8)
    for i in sorted(np.flatnonzero(size > smallest * plane.size), key=lambda i: (near[i], -size[i])):
        mask = cv2.morphologyEx((areas == i).astype(np.uint8), cv2.MORPH_OPEN, ellipse(9))
        if mask.sum() < 0.5 * smallest * plane.size or size[i] > 0.4 * plane.size:
            continue
        if found := shape_of(mask, polygon):
            cv2.fillPoly(out, [found[1]], (int(greys(near[i:i + 1])[0]),) * 3, cv2.LINE_AA)
            cv2.polylines(out, [found[1]], True, (40, 40, 200), 3, cv2.LINE_AA)
    return out


def calm_lines(d: dict[str, np.ndarray], plane: np.ndarray, most: int, smooth_: float = 10) -> np.ndarray:
    """Main lines, second try: the borders of the planes and the long lines of the drawing in one map, without what runs along
    the edge of the picture, without the inside of the subject, smoothed, and a line beside a longer one left out."""
    h, w = plane.shape
    border = np.zeros((h, w), np.uint8)
    border[:, 1:] |= plane[:, 1:] != plane[:, :-1]
    border[1:] |= plane[1:] != plane[:-1]
    m = round(0.02 * max(h, w))
    inside = np.zeros_like(border)
    inside[m:h - m, m:w - m] = 1
    drawn = d["lines"] & (1 - cv2.erode(d["subject"], ellipse(31)))
    found = []
    for lines, weight in ((thin(border), 1.0), (drawn, 0.8)):
        for path in trace_lines(lines & inside, smooth_):
            p = np.asarray(path.points, float)
            if len(p) > 2:
                found.append((np.linalg.norm(np.diff(p, axis=0), axis=1).sum() * weight, p))
    pale = cv2.addWeighted(d["art"], 0.3, np.full_like(d["art"], 255), 0.7, 0)
    taken, count = np.zeros_like(border), 0
    for score, p in sorted(found, key=lambda t: -t[0]):
        if count == most or score < 0.08 * max(h, w):
            break
        one = cv2.polylines(np.zeros_like(border), [np.rint(p).astype(np.int32)], False, 1, 1)
        if (one & taken).sum() > 0.5 * one.sum():
            continue
        taken |= cv2.dilate(one, ellipse(25))
        count += 1
        cv2.polylines(pale, [np.rint(p).astype(np.int32)], False, (40, 40, 200), 6, cv2.LINE_AA)
    return pale


def main_lines(d: dict[str, np.ndarray], plane: np.ndarray, most: int = 12) -> tuple[list[np.ndarray], tuple[float, float] | None]:
    """The longest calm lines: of the drawing (background and outline) and of the borders of the planes; and the vanishing point."""
    border = (cv2.morphologyEx(plane.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0).astype(np.uint8)
    inner = cv2.erode(d["subject"], ellipse(25))
    h, w = plane.shape
    pieces = []
    for lines, weight in ((d["lines"] & (1 - inner), 1.0), (thin(border), 0.8)):
        for path in trace_lines(lines, 6):
            p = np.asarray(path.points, float)
            if len(p) < 3:
                continue
            step = np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
            chord = np.linalg.norm(p[-1] - p[0])
            pieces.append((step * weight * (0.4 + 0.6 * chord / max(step, 1)), p))
    pieces.sort(key=lambda t: -t[0])
    kept = [p for s, p in pieces[:most] if s > 0.12 * max(h, w)]

    # Vanishing point: straight segments outside of the subject that meet in a point.
    lsd = cv2.createLineSegmentDetector()
    seg = lsd.detect(cv2.GaussianBlur(cv2.cvtColor(d["art"], cv2.COLOR_BGR2GRAY), (0, 0), 1.5))[0]
    if seg is None:
        return kept, None
    seg = seg.reshape(-1, 4)
    length = np.hypot(seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1])
    mid = np.rint((seg[:, :2] + seg[:, 2:]) / 2).astype(int).clip(0, [w - 1, h - 1])
    slope = np.abs(np.degrees(np.arctan2(seg[:, 3] - seg[:, 1], seg[:, 2] - seg[:, 0]))) % 90
    ok = (length > 0.06 * max(h, w)) & (d["subject"][mid[:, 1], mid[:, 0]] == 0) & (slope > 6) & (slope < 84)
    seg, length = seg[ok], length[ok]
    if len(seg) < 6:
        return kept, None
    a = np.c_[seg[:, :2], np.ones(len(seg))]
    b = np.c_[seg[:, 2:], np.ones(len(seg))]
    line = np.cross(a, b)
    line /= np.linalg.norm(line[:, :2], axis=1, keepdims=True)
    m = (seg[:, :2] + seg[:, 2:]) / 2
    direction = (seg[:, 2:] - seg[:, :2]) / length[:, None]
    best, at = 0.0, None
    for i in range(len(seg)):
        for j in range(i):
            p = np.cross(line[i], line[j])
            if abs(p[2]) < 0.05:
                continue
            x, y = p[:2] / p[2]
            if not (-w < x < 2 * w and -h < y < 2 * h):
                continue
            to = np.array([x, y]) - m
            off = np.abs(to[:, 0] * direction[:, 1] - to[:, 1] * direction[:, 0]) / np.maximum(np.linalg.norm(to, axis=1), 1)
            score = length[off < 0.035].sum() / length.sum()
            if score > best and (off < 0.035).sum() >= 6:
                best, at = score, (float(x), float(y))
    print(f"   {len(seg)} straight lines, best point has {best:.0%}")
    return kept, at if best > 0.5 else None


def lines_picture(d: dict[str, np.ndarray], plane: np.ndarray) -> np.ndarray:
    kept, point = main_lines(d, plane)
    pale = cv2.addWeighted(d["art"], 0.3, np.full_like(d["art"], 255), 0.7, 0)
    for p in kept:
        cv2.polylines(pale, [np.rint(p).astype(np.int32)], False, (40, 40, 200), 6, cv2.LINE_AA)
    if point:
        cv2.circle(pale, (round(point[0]), round(point[1])), 14, (200, 80, 0), 5, cv2.LINE_AA)
    return pale


if __name__ == "__main__":
    rows, rows2, rows3 = [], [], []
    for name in NAMES:
        print(name)
        d = load(name)
        mixed = planes(d, 0.6)
        rows.append([tile(d["art"], name), tile(greys(planes(d, 0)), "only brightness (no model)"), tile(greys(planes(d, 1)), "only depth"), tile(greys(mixed), "mix: 60 % depth"),
                     tile(greys(planes(d, 0.6, 4, 100)), "mix, simplify 100"), tile(greys(planes(d, 0.6, 6), 6), "mix, 6 planes")])
        rows2.append([tile(d["art"], name), tile(greys(mixed), "planes"), tile(shapes(mixed), "basic shapes"), tile(lines_picture(d, mixed), "main lines")])
        rows3.append([tile(d["art"], name), tile(shapes(mixed), "before: shapes from the planes"), tile(shapes_in_lines(d, mixed, False), "shapes from the lines"),
                      tile(shapes_in_lines(d, mixed, True), "the same, also polygons"), tile(calm_lines(d, mixed, 8), "main lines: 8, smooth"), tile(calm_lines(d, mixed, 20, 5), "main lines: 20, less smooth")])
    sheet("shapes2.jpg", rows3)
    sheet("planes.jpg", rows)
    sheet("shapes.jpg", rows2)
