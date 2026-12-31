"""The composition of a picture: planes from far to near, basic shapes, main lines (plan 49).

`Scene` holds what the steps of the drawing already know about the picture. All settings are independent of those of the
drawing, so that these pictures do not change when its lines or colours do.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from . import planes as pl
from .flatten import flatten, merge_small, smooth
from .lines import BACKGROUND, SUBJECT, border_strength, close_gaps, ellipse, thin, trace
from .render import RIM as OUTLINE
from .shading import brightness
from .vector import trace_lines

JOIN = 70  # percent (see `planes.follow`): colours that join before their depth is measured
JOIN_PARTS = 60  # the same for the shapes from the lines: parts of a figure stay apart
SUBJECT_BLUR = 3  # px; the subject keeps its outline, whatever `simplify` says
FAR, NEAR = 235, 45  # greys of the farthest and the nearest plane
MOST = 0.4  # share of the picture; an area of the background, or its shape, larger than this is the ground
FITS = 0.45  # overlap (intersection by union) that a shape needs, except for the largest piece of the subject
POLYGON = (7, 0.08)  # corners at most, and how much better than the best simple shape it has to fit
RIM = 0.02  # share of the long side: lines along the edge of the picture are no main lines
BESIDE = 25  # px; a line mostly this close to a longer one is left out
DRAWN = 0.8  # weight of the length of a drawn line; that of a border of the planes counts fully
MARK = (40, 40, 200)  # BGR of the outlines and lines
LONG = 2048  # px, long side of the pictures, as large as a drawing
OUTLINE_WIDTH, LINE_WIDTH = 6, 12  # px of that


@dataclass
class Scene:
    art: np.ndarray  # BGR, printed text filled in
    subject: np.ndarray | None  # mask (0/1); None: not told apart
    lines: np.ndarray  # 1 px lines (0/1)
    depth: np.ndarray | None  # 0..1, 1 = near; None: without the model
    unknown: np.ndarray  # mask (0/1) of what is covered by print
    px: float  # one px of the reference size
    areas: np.ndarray  # number of the flat area per pixel
    flat: np.ndarray  # and the picture in flat colours


def drawn_lines(strength: np.ndarray, subject: np.ndarray | None, px: float) -> np.ndarray:
    """The lines of a drawing with the default settings: fewer in the background."""
    s = cv2.GaussianBlur(strength, (0, 0), 0.8)
    near = trace(s, SUBJECT, 50, px)
    if subject is not None:
        near = np.where(cv2.dilate(subject, ellipse(OUTLINE * px)) > 0, near, trace(s, BACKGROUND, 50, px))
    return close_gaps(near, 6 * px)


def scene(art: np.ndarray, subject: np.ndarray | None, edges: np.ndarray | None, depth: np.ndarray | None, unknown: np.ndarray, px: float) -> Scene:
    """`edges`: strength of the learned edges; without them the borders of the flat colours take their place."""
    if subject is not None and not subject.any():
        subject = None
    areas, flat = flatten(art, 14, 4, 800 * px * px, 50)
    return Scene(art, subject, drawn_lines(border_strength(areas, flat) if edges is None else edges, subject, px), depth, unknown, px, areas, flat)


def _spread(v: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Stretched to 0..1 by what is common in the picture, without its extremes."""
    lo, hi = np.percentile(v[known] if known.any() else v, [2, 98])
    return np.clip((v - lo) / max(float(hi - lo), 1e-6), 0, 1).astype(np.float32)


def _nearest(label: np.ndarray, known: np.ndarray) -> np.ndarray:
    """`label` with the unknown pixels taken from the nearest known one."""
    if known.all() or not known.any():
        return label
    _, near = cv2.distanceTransformWithLabels((~known).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    table = np.zeros(int(near.max()) + 1, label.dtype)
    table[near[known]] = label[known]
    return table[near]


def planes(s: Scene, count: int, by_depth: float, simplify: float, smallest: float, apart: bool) -> np.ndarray:
    """The number of the plane per pixel, 0 = far, `count` - 1 = near. `by_depth`: percent of the depth map against the darkness
    (dark = near), only the latter without the map; `smallest`: percent of the picture; `apart`: the subject is the nearest plane.

    Flow:
      1. Areas of similar colours that do not cross the subject's outline, and how near each is.
      2. Groups of similar nearness. With `apart` only the background is divided.
      3. Calm borders: each pixel joins the plane that has the most around it; what print covers follows its surroundings.
      4. Small areas join a neighbour, and the subject lies on top.
    """
    # 1. How near each area is.
    subject = np.zeros(s.lines.shape, np.uint8) if s.subject is None else s.subject
    areas, _ = pl.follow(s.art, s.areas, s.flat, subject.astype(np.int32), JOIN, s.px)
    known, n = s.unknown == 0, int(areas.max()) + 1
    size = np.bincount(areas.ravel(), minlength=n)
    near = 1 - _spread(brightness(smooth(s.art, 4), "lightness").astype(np.float32), known)
    if s.depth is not None:
        near = by_depth / 100 * _spread(s.depth, known) + (1 - by_depth / 100) * near
    value = (np.bincount(areas.ravel(), near.ravel(), n) / size)[areas].astype(np.float32)

    # 2. Groups. The fixed seed makes the result repeatable.
    alone = apart and s.subject is not None
    k = count - 1 if alone else count
    sample = value[(subject == 0) & known] if alone else value[known]
    sample = sample[::16].reshape(-1, 1)
    k_found = min(k, len(np.unique(sample)))
    if k_found:
        cv2.setRNGSeed(1)
        _, _, centers = cv2.kmeans(sample, k_found, None, (3, 30, 1e-3), 3, cv2.KMEANS_PP_CENTERS)  # type: ignore[call-overload]
        label = np.abs(value[..., None] - np.sort(centers.ravel())).argmin(-1).astype(np.uint8)
    else:
        label = np.zeros(value.shape, np.uint8)

    # 3. Calm borders. What lies behind the subject is not seen, so the subject does not pull on them.
    seen = known & (subject == 0) if alone else known
    label = _nearest(label, seen)
    sigma = (1 + simplify / 5) * s.px
    label = np.stack([cv2.GaussianBlur((label == i).astype(np.float32), (0, 0), sigma) for i in range(max(1, k_found))]).argmax(0).astype(np.uint8)

    # 4. Small areas, and the subject.
    if smallest > 0:
        ids = merge_small(label, smallest / 100 * label.size, np.zeros((256, 3)))
        votes = np.zeros((int(ids.max()) + 1, max(1, k_found)), np.int64)  # an area takes the plane of its largest part
        np.add.at(votes, (ids.ravel(), label.ravel()), 1)
        label = votes.argmax(1).astype(np.uint8)[ids]
    if alone:
        label[cv2.GaussianBlur(subject.astype(np.float32), (0, 0), SUBJECT_BLUR * s.px) > 0.5] = count - 1
    return label


def greys(count: int) -> np.ndarray:
    """The grey of each plane."""
    return np.linspace(FAR, NEAR, count).astype(np.uint8)


def _enlarged(shape: tuple[int, ...]) -> tuple[float, tuple[int, int]]:
    """Factor and size (width, height) of the picture for an array of this shape."""
    k = LONG / max(shape[:2])
    return k, (round(shape[1] * k), round(shape[0] * k))


def _at(points: np.ndarray, k: float) -> np.ndarray:
    """Points in the enlarged picture; whole numbers are the middle of a pixel."""
    return np.rint((points + 0.5) * k - 0.5).astype(np.int32)


def planes_picture(plane: np.ndarray, count: int) -> np.ndarray:
    """The planes in their greys (BGR), enlarged with smooth borders."""
    k, size = _enlarged(plane.shape)
    votes = [cv2.GaussianBlur(cv2.resize((plane == i).astype(np.float32), size, interpolation=cv2.INTER_LINEAR), (0, 0), k) for i in range(count)]
    return cv2.cvtColor(greys(count)[np.stack(votes).argmax(0)], cv2.COLOR_GRAY2BGR)


# ---------------------------------------------------------------------------- basic shapes


@dataclass(frozen=True)
class Shape:
    kind: str  # ellipse, box, triangle or polygon
    points: np.ndarray  # n x 2, x and y in px, whole numbers
    plane: int


def _ellipse(mask: np.ndarray) -> np.ndarray:
    """The ellipse with the same middle, direction and spread."""
    ys, xs = np.nonzero(mask)
    size, axes = np.linalg.eigh(np.cov(np.stack([xs, ys])))
    turn = np.linspace(0, 2 * np.pi, 60, endpoint=False)
    around = np.stack([np.cos(turn), np.sin(turn)]) * 2 * np.sqrt(np.maximum(size, 0.25))[:, None]
    return np.rint((axes @ around).T + (xs.mean(), ys.mean())).astype(np.int32)


def _overlap(mask: np.ndarray, points: np.ndarray) -> float:
    drawn = cv2.fillPoly(np.zeros_like(mask), [points], 1)
    return float((drawn & mask).sum() / max(1, (drawn | mask).sum()))


def fit(mask: np.ndarray, polygons: bool) -> tuple[str, np.ndarray, float] | None:
    """The ellipse, box or triangle that covers a mask (0/1) best, with its overlap; with `polygons` one of a few corners, if it is clearly better."""
    found, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    outline = max(found, key=cv2.contourArea, default=None)
    if outline is None or cv2.contourArea(outline) < 20:
        return None
    corners = cv2.minEnclosingTriangle(outline)[1]
    options = [("ellipse", _ellipse(mask)), ("box", np.rint(cv2.boxPoints(cv2.minAreaRect(outline))).astype(np.int32))]
    if corners is not None:
        options.append(("triangle", np.rint(corners).astype(np.int32).reshape(-1, 2)))
    kind, points, good = max(((kind, p, _overlap(mask, p)) for kind, p in options), key=lambda t: t[2])
    if polygons:
        most, better = POLYGON
        length = cv2.arcLength(outline, True)
        rough = next((p for p in (cv2.approxPolyDP(outline, e * length, True) for e in np.arange(0.01, 0.2, 0.005)) if len(p) <= most), None)
        if rough is not None and len(rough) > 2 and (fits := _overlap(mask, rough)) > good + better:
            return "polygon", rough.reshape(-1, 2), fits
    return kind, points, good


def shapes(s: Scene, plane: np.ndarray, count: int, from_lines: bool, polygons: bool, smallest: float) -> list[Shape]:
    """A shape for each area that is not too small (`smallest`: percent of the picture) nor the ground, the far ones first.
    The areas are the connected parts of the planes, or with `from_lines` what the lines enclose, similar colours in it joined."""
    if from_lines:
        areas, _ = pl.follow(s.art, s.areas, s.flat, pl.planes(s.lines, s.subject, s.px), JOIN_PARTS, s.px)
    else:
        areas = merge_small(plane, 0, np.zeros((256, 3)))  # numbers the connected parts
    n = int(areas.max()) + 1
    size = np.bincount(areas.ravel(), minlength=n)
    near = np.rint(np.bincount(areas.ravel(), plane.ravel(), n) / size).astype(int)
    hidden = np.bincount(areas.ravel(), s.unknown.ravel(), n) / size
    figure = np.zeros(n) if s.subject is None else np.bincount(areas.ravel(), s.subject.ravel(), n) / size
    least, out = smallest / 100 * plane.size, []
    main = int(np.argmax(size * (figure > 0.5))) if (figure > 0.5).any() else -1
    for i in sorted(np.flatnonzero(size > least), key=lambda i: (near[i], -size[i])):
        subject = figure[i] > 0.5
        if not subject and (size[i] > MOST * plane.size or hidden[i] > 0.5):
            continue
        mask = (areas == i).astype(np.uint8)
        if from_lines:  # without the thin parts along the lines
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, ellipse(9 * s.px))
        found = fit(mask, polygons) if mask.sum() >= 0.5 * least else None
        if found and (i == main or found[2] >= FITS and (subject or cv2.contourArea(found[1]) <= MOST * plane.size)):
            out.append(Shape(found[0], found[1], min(int(near[i]), count - 1)))
    return out


def shapes_picture(found: list[Shape], size: tuple[int, ...], count: int) -> np.ndarray:
    """The shapes in the greys of their planes; `size`: height and width of the picture in which they were found."""
    k, (w, h) = _enlarged(size)
    out, grey = np.full((h, w, 3), FAR, np.uint8), greys(count)
    for shape in found:
        cv2.fillPoly(out, [_at(shape.points, k)], (int(grey[shape.plane]),) * 3, cv2.LINE_AA)
        cv2.polylines(out, [_at(shape.points, k)], True, MARK, OUTLINE_WIDTH, cv2.LINE_AA)
    return out


# ---------------------------------------------------------------------------- main lines


def main_lines(s: Scene, plane: np.ndarray, most: int, smoothness: float, shortest: float) -> list[np.ndarray]:
    """The longest lines (n x 2 points each), at most `most`: borders of the planes and drawn lines. `smoothness`: 0..100; `shortest`: percent of the long side.

    Flow:
      1. The borders of the planes, and the drawn lines outside of the subject and on its outline.
      2. Without what runs along the edge of the picture or over print; as smooth paths.
      3. The longest first; one that runs beside a longer one is the same line seen twice.
    """
    # 1. Both kinds.
    h, w = plane.shape
    border = np.zeros((h, w), np.uint8)
    border[:, 1:] |= plane[:, 1:] != plane[:, :-1]
    border[1:] |= plane[1:] != plane[:-1]
    drawn = s.lines if s.subject is None else s.lines & (1 - cv2.erode(s.subject, ellipse(31 * s.px)))

    # 2. Paths.
    m = max(1, round(RIM * max(h, w)))
    use = np.zeros_like(border)
    use[m:h - m, m:w - m] = 1
    use &= 1 - cv2.dilate(s.unknown, ellipse(9 * s.px))
    found = []
    for lines, weight in ((thin(border), 1.0), (drawn, DRAWN)):
        for path in trace_lines(lines & use, (1 + 0.18 * smoothness) * s.px) if (lines & use).any() else ():
            points = np.concatenate([path.points, path.points[:1]]) if path.closed else path.points
            if len(points) > 2:
                found.append((float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum()) * weight, points))

    # 3. The longest.
    out: list[np.ndarray] = []
    taken = np.zeros_like(border)
    for length, points in sorted(found, key=lambda t: -t[0]):
        if len(out) == most or length < shortest / 100 * max(h, w):
            break
        one = cv2.polylines(np.zeros_like(border), [np.rint(points).astype(np.int32)], False, 1, 1)
        if (one & taken).sum() <= 0.5 * one.sum():
            taken |= cv2.dilate(one, ellipse(BESIDE * s.px))
            out.append(points)
    return out


def lines_picture(art: np.ndarray, lines: list[np.ndarray]) -> np.ndarray:
    """The lines over the pale picture."""
    k, size = _enlarged(art.shape)
    out = cv2.convertScaleAbs(cv2.resize(art, size, interpolation=cv2.INTER_CUBIC), alpha=0.3, beta=0.7 * 255)
    return cv2.polylines(out, [_at(p, k) for p in lines], False, MARK, LINE_WIDTH, cv2.LINE_AA)
