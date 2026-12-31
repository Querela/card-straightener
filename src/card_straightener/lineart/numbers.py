"""Colour by numbers: areas of a few colours, a number in each, and a legend."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence
from xml.sax.saxutils import escape

import cv2
import numpy as np

from . import vector as vc
from .flatten import merge_small, shared_borders
from .pens import Pen, colors as pen_colors, difference, lab as to_lab, match
from .render import SCALE, over_colors

SMALLEST_NUMBER = 9.0  # px at the working size, height of the digits: about 1.5 mm in print
LARGEST_NUMBER = 20.0
STANDS_OUT = 28.0  # Lab difference to every neighbour from which a small area stays, with its number beside it
PAINTABLE = 3.0  # px, radius: a narrower area (1 mm in print) is too small for a pen
BESIDE = 70  # px, how far beside it
SAME = 9.0  # Lab difference below which two colours are one
GREY = 150  # of the borders, so that they vanish under the colour
TEXT = 85  # grey of the numbers on white
ON_LIGHT, ON_DARK = 30, 255  # and on a painted area
DARK = 140  # brightness (0-255) of a colour below which it counts as dark
LEGEND = 46  # px, height of a row of the legend
BOX = 0.72  # of the row: side of the coloured boxes in the legend
STRIKING = 36.0  # Lab difference (lightness counts half) to the whole palette from which a small colour gets its own entry
STRIKING_SHARE = 0.005  # of the picture that it and its shades have to cover
STRIPES = 9  # px, distance of the stripes over poor matches
POOR = (220, 0, 160)  # RGB, their colour
SHADES = 16.0  # Lab difference up to which colours count as shades of one


@dataclass
class Numbers:
    areas: np.ndarray  # area number per pixel
    color: np.ndarray  # per area: index of its colour, 0..n-1; the printed number is one more
    palette: np.ndarray  # n x 3, BGR
    places: list[tuple[int, float, float, float]]  # area, x, y, height of the digits
    leaders: list[tuple[int, float, float, float, float]]  # small areas: the line from the number beside it into the area
    card: np.ndarray  # n x 3, BGR: the card's colour for each entry of the palette
    share: np.ndarray  # n: of the picture
    pens: np.ndarray | None = None  # n: index of the pen, if painted with pens only
    area_card: np.ndarray | None = None  # per area: the card's colour, if painted with pens only


@dataclass
class Legend:
    """What stands beside the numbers; everything per entry of the palette. The last box is the colour to paint with."""
    texts: list[str]
    boxes: np.ndarray | None = None  # n x 1 or 2 x 3, BGR: the colours shown; None: the palette


def _label(n: int) -> str:
    return str(n + 1)


def _width(text: str) -> float:
    return 0.62 * len(text)  # of the digits' height


def _paint(n: Numbers, legend: Legend | None) -> np.ndarray:
    """n x 3, BGR: what each entry of the palette is painted with, as the legend shows it."""
    return legend.boxes[:, -1] if legend and legend.boxes is not None else n.palette


def _ink(color: np.ndarray) -> int:
    """The grey of a number that can be read on this colour (BGR)."""
    return ON_DARK if float(color @ np.array([0.114, 0.587, 0.299])) < DARK else ON_LIGHT


def _inks(n: Numbers, paint: np.ndarray | None) -> tuple[dict[int, int], dict[int, int]]:
    """Per area the grey of its number and of its leader's line, and that of the dot at the leader's
    end. The number of a small area stands in another one, whose colour counts for it."""
    if paint is None:
        return {a: TEXT for a, *_ in n.places}, {a: TEXT for a, *_ in n.leaders}
    return ({a: _ink(paint[n.color[n.areas[int(y), int(x)]]]) for a, x, y, _ in n.places},
            {a: _ink(paint[n.color[a]]) for a, *_ in n.leaders})


def _palette(flat: np.ndarray, colors: int) -> np.ndarray:
    """The main colours of the flat picture (Lab, float32), similar ones joined.

    k-means goes by area, so a small striking colour (red eyes in a dark picture) would be lost: it
    gets an entry of its own, if the palette is full in place of the two most similar ones."""
    sample = cv2.cvtColor(flat[::4, ::4], cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    cv2.setRNGSeed(1)
    count = min(colors, len(np.unique(sample, axis=0)))
    _, label, centers = cv2.kmeans(sample, count, None, (3, 30, 0.5), 2, cv2.KMEANS_PP_CENTERS)  # type: ignore[call-overload]
    size = np.bincount(label.ravel(), minlength=count)
    keep: list[np.ndarray] = []
    for i in np.argsort(-size):
        if all(np.linalg.norm(centers[i] - k) >= SAME for k in keep):
            keep.append(centers[i])

    shades, share = np.unique(sample, axis=0, return_counts=True)
    half = np.array([0.5, 1, 1], np.float32)
    around = np.linalg.norm(shades[:, None] - shades[None], axis=2) <= SHADES
    shades = shades[around @ share >= STRIKING_SHARE * len(sample)]
    for _ in range(3):
        far = np.linalg.norm((shades[:, None] - np.stack(keep)[None]) * half, axis=2).min(1)
        if not len(far) or far.max() < STRIKING:
            break
        if len(keep) >= colors:
            apart = np.linalg.norm((np.stack(keep)[:, None] - np.stack(keep)[None]) * half, axis=2) + 1e3 * np.eye(len(keep))
            a, b = np.unravel_index(apart.argmin(), apart.shape)
            if apart[a, b] >= far.max():
                break
            keep.pop(max(a, b))  # sorted by size: the larger one stays
        keep.append(shades[far.argmax()])
    return np.stack(keep)


def _connected(label: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(area number per pixel, label per area)."""
    areas, of, n = np.zeros(label.shape, np.int32), [], 0
    for k in np.unique(label):
        c, cc = cv2.connectedComponents((label == k).astype(np.uint8), connectivity=4)
        areas[cc > 0] = cc[cc > 0] + n - 1
        n += c - 1
        of += [int(k)] * (c - 1)
    return areas, np.array(of)


def _sides(color: np.ndarray, plane: np.ndarray) -> np.ndarray:
    """0, 1, … per pixel, so that neighbours of the same colour in different planes differ: a colouring
    of the map, where each part takes the lowest value that no such neighbour has."""
    colors = int(color.max()) + 1
    codes, part = np.unique(plane.astype(np.int64) * colors + color, return_inverse=True)
    part = part.reshape(color.shape)
    side = np.full(len(codes), -1)
    for a, near in enumerate(shared_borders(part, len(codes))):
        used = {int(side[b]) for b in near if codes[b] % colors == codes[a] % colors}
        side[a] = next(i for i in range(len(used) + 1) if i not in used)
    return side[part]


def _widest(areas: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per area the largest circle in it: radius, and its middle (x, y); and the distance to a border per pixel."""
    edge = np.zeros(areas.shape, np.uint8)
    edge[:, 1:] |= areas[:, 1:] != areas[:, :-1]
    edge[:, :-1] |= areas[:, 1:] != areas[:, :-1]
    edge[1:] |= areas[1:] != areas[:-1]
    edge[:-1] |= areas[1:] != areas[:-1]
    inside = np.pad(1 - edge, 1)  # the picture's edge counts as a border
    distance = cv2.distanceTransform(inside, cv2.DIST_L2, 5)[1:-1, 1:-1]
    order = np.argsort(distance, axis=None, kind="stable")
    last = np.zeros(n, np.int64)
    last[areas.ravel()[order]] = order  # the largest distance of each area is written last
    y, x = np.unravel_index(last, areas.shape)
    return distance.ravel()[last], np.stack([x, y], 1), distance


def _boxes(areas: np.ndarray, count: int) -> np.ndarray:
    """Per area y0, y1, x0, x1 (y1 and x1 not included)."""
    out = np.empty((count, 4), np.int64)
    flat = areas.ravel()
    ys, xs = (v.ravel() for v in np.indices(areas.shape, np.int32))
    for i, v in ((0, ys), (2, xs)):
        out[:, i], out[:, i + 1] = areas.size, -1
        np.minimum.at(out[:, i], flat, v)
        np.maximum.at(out[:, i + 1], flat, v)
    return out + (0, 1, 0, 1)


def make(areas: np.ndarray, flat: np.ndarray, colors: int, px: float = 1.0, pens: tuple[Pen, ...] = (), plane: np.ndarray | None = None) -> Numbers:
    """`px`: size of the working picture relative to the usual one. `pens`: paint only with their colours.
    `plane`: what the lines enclose, per pixel; between two of them a border stays, also where the colour is the same.

    Flow:
      1. Reduce the flat colours to a palette, or to the pens closest to it; neighbours of one colour become one area,
         unless they lie in different planes.
      2. Areas too narrow for a number: those that stand out stay, the others join the neighbour with
         the longest shared border; so do strips at the picture's edge, which are mostly leftovers of
         the card's frame. Repeated, as joining changes the shapes.
      3. A place and size for each number: the middle of the largest circle that fits. The narrow areas
         get theirs beside them, with a line. Those without room there join a neighbour, too, and
         everything is placed again.
      4. Number the colours that are left from light to dark.
    """
    # 1. Palette.
    centers = _palette(flat, colors)
    lab = cv2.cvtColor(flat, cv2.COLOR_BGR2LAB).astype(np.float32)
    first = np.unique(areas, return_index=True)[1]
    nearest = np.linalg.norm(lab.reshape(-1, 3)[first][:, None] - centers[None], axis=2).argmin(1)
    chosen = None
    if pens:
        bgr = cv2.cvtColor(np.rint(centers)[None].astype(np.uint8), cv2.COLOR_LAB2BGR)[0]
        chosen, position = np.unique(match(bgr, pens)[0], return_inverse=True)
        centers = cv2.cvtColor(pen_colors([pens[k] for k in chosen])[None], cv2.COLOR_BGR2LAB)[0].astype(np.float32)
        position = position.reshape(-1)
        before = nearest[areas]
        nearest = position[nearest]
    widest = _width("0" * (1 + (len(centers) > 9)))  # the numbers are not known yet
    label = nearest[areas]
    kept = len(centers)
    if plane is not None:  # a colour has several labels then, `kept` apart, so that such neighbours differ
        side = _sides(label, plane)
        label = label + kept * side
        centers = np.tile(centers, (int(side.max()) + 1, 1))
    first_label = label
    label = merge_small(label, (2 * px * SMALLEST_NUMBER) ** 2 / 4, centers, 1)
    areas, of = _connected(nearest_label(label, first_label))

    need = 0.5 * px * SMALLEST_NUMBER * float(np.hypot(1, widest))

    def join(narrow: list[int], radius: np.ndarray, keep: bool) -> np.ndarray:
        """The colour per pixel after these areas joined a neighbour; with `keep` not those that stand out."""
        picture = of[areas]
        changed = picture.copy()
        boxes = _boxes(areas, len(of))
        for a in narrow:
            top, bottom, left, right = boxes[a].tolist()
            y0, y1, x0, x1 = max(0, top - 1), bottom + 1, max(0, left - 1), right + 1
            own = (areas[y0:y1, x0:x1] == a).astype(np.uint8)
            around = picture[y0:y1, x0:x1][cv2.dilate(own, np.ones((3, 3), np.uint8)) > own]
            if not len(around):
                continue
            kinds, counts = np.unique(around, return_counts=True)
            at_rim = top == 0 or left == 0 or bottom == areas.shape[0] or right == areas.shape[1]
            if keep and radius[a] >= PAINTABLE * px and not at_rim and np.linalg.norm(centers[kinds] - centers[of[a]], axis=1).min() >= STANDS_OUT:
                continue
            changed[y0:y1, x0:x1][own > 0] = kinds[counts.argmax()]
        return changed

    # 2. Too narrow.
    for _ in range(3):
        radius = _widest(areas, len(of))[0]
        changed = join(np.flatnonzero(radius < need).tolist(), radius, keep=True)
        if np.array_equal(changed, of[areas]):
            break
        areas, of = _connected(changed)

    # 3. Places.
    for last in (False, False, True):
        radius, middle, distance = _widest(areas, len(of))
        places, leaders, without = [], [], []
        taken = np.zeros(areas.shape, np.uint8)  # numbers and lines that are already there
        for a in np.flatnonzero(radius >= need).tolist():
            height = float(np.clip(2 * radius[a] / np.hypot(1, widest) * 0.9, 0.7 * px * SMALLEST_NUMBER, px * LARGEST_NUMBER))
            x, y = middle[a].tolist()
            places.append((a, x + 0.5, y + 0.5, height))
            cv2.circle(taken, (x, y), round(0.5 * height * np.hypot(1, widest)), 1, -1)
        for a in np.flatnonzero(radius < need).tolist():
            x, y = middle[a].tolist()
            found = _beside(distance, taken, x, y, need, px)
            if found is None:
                without.append(a)
                if last:
                    places.append((a, x + 0.5, y + 0.5, 0.7 * px * SMALLEST_NUMBER))
                continue
            u, v = found
            places.append((a, u + 0.5, v + 0.5, 0.9 * px * SMALLEST_NUMBER))
            t = 0.95 * need / max(1e-6, float(np.hypot(x - u, y - v)))  # the line starts beside the digits
            leaders.append((a, u + t * (x - u) + 0.5, v + t * (y - v) + 0.5, x + 0.5, y + 0.5))
            cv2.circle(taken, (u, v), round(need), 1, -1)
            cv2.line(taken, (u, v), (x, y), 1, 2)
        if not without or last:
            break
        areas, of = _connected(join(without, radius, keep=False))

    # 4. The numbers.
    of, centers = of % kept, centers[:kept]
    kinds = sorted({int(k) for k in of}, key=lambda k: -centers[k][0])
    number = np.zeros(len(centers), np.int64)
    number[kinds] = np.arange(len(kinds))
    palette = cv2.cvtColor(np.rint(centers[kinds])[None].astype(np.uint8), cv2.COLOR_LAB2BGR)[0]
    color = number[of]
    size = np.bincount(areas.ravel(), minlength=len(of))
    share = np.bincount(color, size, len(kinds)) / areas.size
    if chosen is None:
        return Numbers(areas, color, palette, places, leaders, palette, share)

    # What the card shows where a pen paints, per area and per pen: the one of its colours with the
    # largest share. Not the mean, as small areas of quite other colours have joined.
    count = np.bincount(areas.ravel().astype(np.int64) * len(bgr) + before.ravel(), minlength=len(of) * len(bgr)).reshape(len(of), -1)
    count = count * (position[None] == of[:, None])
    summed = np.zeros((len(kinds), len(bgr)))
    np.add.at(summed, color, count)
    area_card, card = bgr[count.argmax(1)], bgr[summed.argmax(1)]
    return Numbers(areas, color, pen_colors([pens[k] for k in chosen[kinds]]), places, leaders, card, share, chosen[kinds], area_card)


def matches(n: Numbers, pens: tuple[Pen, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The pen per entry of the palette, its difference to the card's colour, and the same difference per area."""
    if n.pens is None or n.area_card is None:
        pen, apart = match(n.palette, pens)
        return pen, apart, apart[n.color]
    paint = to_lab(n.palette)
    return n.pens, difference(to_lab(n.card), paint), difference(to_lab(n.area_card), paint[n.color])


def poor(n: Numbers, bad: np.ndarray, px: float = 1.0, legend: Legend | None = None, numbered: bool = True) -> np.ndarray:
    """Stripes over the areas in `bad` (per area), RGBA, as large as `picture` with this legend and `numbered`."""
    h, w = n.areas.shape
    below = _legend(n, w, px, legend, numbered)[1]
    out = np.zeros((SCALE * h + SCALE * below, SCALE * w, 4), np.uint8)
    inside = cv2.resize(bad[n.areas].astype(np.uint8), None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_NEAREST)
    ys, xs = np.indices(inside.shape, np.int32)
    period = max(6, round(STRIPES * px * SCALE))
    stripe = (xs + ys) % period < period // 3
    rim = inside - cv2.erode(inside, np.ones((3, 3), np.uint8), iterations=max(1, round(px * SCALE)))
    out[:SCALE * h][inside > 0] = (*POOR, 45)
    out[:SCALE * h][(inside > 0) & (stripe | (rim > 0))] = (*POOR, 200)
    return out


def _beside(distance: np.ndarray, taken: np.ndarray, x: int, y: int, need: float, px: float) -> tuple[int, int] | None:
    """The nearest free place for a number near a small area: away from borders, other numbers and lines."""
    reach = round(BESIDE * px)
    top, left = max(0, y - reach), max(0, x - reach)
    part = slice(top, y + reach + 1), slice(left, x + reach + 1)
    free = cv2.distanceTransform(1 - taken[part], cv2.DIST_L2, 5) if taken[part].any() else np.full(taken[part].shape, 1e3, np.float32)
    ys, xs = np.nonzero((distance[part] >= need) & (free >= need))
    if not len(ys):
        return None
    away = np.hypot(xs + left - x, ys + top - y)
    i = int(away.argmin())
    return (int(xs[i]) + left, int(ys[i]) + top) if away[i] <= reach else None


def nearest_label(areas: np.ndarray, label: np.ndarray) -> np.ndarray:
    """Per pixel the label that most of its area has."""
    n, k = int(areas.max()) + 1, int(label.max()) + 1
    counts = np.bincount(areas.ravel().astype(np.int64) * k + label.ravel(), minlength=n * k).reshape(n, k)
    return counts.argmax(1)[areas]


@dataclass
class _Entry:
    """A colour in the legend; places in px of the working picture, `y` of the row's boxes."""
    number: str  # empty: without numbers
    text: str
    boxes: np.ndarray  # colours side by side, BGR
    x: float  # left edge of the boxes
    y: float
    number_right: float  # the numbers are aligned to the right
    text_left: float

    def border(self, box: float) -> list[list[tuple[float, float]]]:
        """The open lines around the boxes: white paper touches the colour as well, as a dark line all
        around makes it look lighter. One box: left and bottom; two: around the lower half and
        between them there, so that above it they touch each other, too."""
        right, bottom = self.x + len(self.boxes) * box, self.y + box
        if len(self.boxes) == 1:
            return [[(self.x, self.y), (self.x, bottom), (right, bottom)]]
        half, middle = self.y + box / 2, self.x + box
        return [[(self.x, half), (self.x, bottom), (right, bottom), (right, half)], [(middle, half), (middle, bottom)]]


def _legend(n: Numbers, width: int, px: float, legend: Legend | None, numbered: bool = True) -> tuple[list[_Entry], int]:
    """Every colour that is painted, and the height of the legend. Without numbers, entries that
    look the same (one pen for two colours) are listed once."""
    row = LEGEND * px
    used = sorted({int(n.color[a]) for a, *_ in n.places})
    texts = {k: legend.texts[k] if legend else "" for k in used}
    boxes = legend.boxes if legend and legend.boxes is not None else n.palette[:, None]
    if not numbered:
        used = list({(texts[k], boxes[k].tobytes()): k for k in reversed(used)}.values())[::-1]  # the first of each
    labels = {k: _label(k) if numbered else "" for k in used}
    number_right = BOX * boxes.shape[1] + (0.25 + 0.39 * max((len(v) for v in labels.values()), default=0) if numbered else 0)
    longest = max((sum(0.37 if c.islower() or c == " " else 0.41 for c in t) for t in texts.values()), default=0)
    cell = number_right + 0.35 + (longest + 0.3 if longest else 0)
    columns = max(1, int((width - 10 * px) // (cell * row)))
    entries = []
    for i, k in enumerate(used):
        x, y = 10 * px + (i % columns) * cell * row, 10 * px + (i // columns) * row
        entries.append(_Entry(labels[k], texts[k], boxes[k], x, y, x + number_right * row, x + (number_right + 0.35) * row))
    return entries, round((10 + LEGEND * -(-len(used) // columns)) * px)


def svg(n: Numbers, px: float = 1.0, dpi: float = 300, legend: Legend | None = None, painted: bool = False, numbered: bool = True, hints: Sequence[str] = ()) -> str:
    """The page to paint, with the solution as a group (`colours`) that is hidden unless `painted`; `hints` lie on the colours."""
    h, w = n.areas.shape
    borders = vc.trace_borders(n.areas)
    paint = _paint(n, legend)
    ink, dot = _inks(n, paint if painted else None)
    entries, below = _legend(n, w, px, legend, numbered)
    grey = f"#{GREY:02x}{GREY:02x}{GREY:02x}"

    def tone(value: int) -> str:
        """The colour as an attribute, where it is not the group's."""
        return "" if value == TEXT else f' fill="#{value:02x}{value:02x}{value:02x}"'

    def text(x: float, y: float, height: float, label: str, more: str = "") -> str:
        return f'<text{more} x="{x:.1f}" y="{y + 0.36 * height:.1f}" font-size="{height / 0.72:.1f}">{label}</text>'
    fills, lines = vc.fill_group("colours", n.areas, paint[n.color], borders), vc.line_group("borders", borders, 1.6 * px, grey)
    # Painted, the borders look like print under ink; a program that cannot blend shows them in grey.
    body = [fills, *hints, f'<g style="mix-blend-mode:multiply">{lines}</g>'] if painted else [f'<g display="none">{fills}</g>', *hints, lines]
    if n.leaders and numbered:
        body.append(f'<g id="leaders" stroke="#555" stroke-width="{px:.1f}" fill="#555">')
        for a, x0, y0, x1, y1 in n.leaders:
            body.append(f'<path d="M{x0:.1f} {y0:.1f}L{x1:.1f} {y1:.1f}"{tone(ink[a]).replace("fill", "stroke")}/>'
                        f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="{1.3 * px:.1f}" stroke="none"{tone(dot[a])}/>')
        body.append("</g>")
    if numbered:
        body.append('<g id="numbers" font-family="Arial, Helvetica, sans-serif" text-anchor="middle" fill="#555">')
        body += [text(x, y, size, _label(n.color[a]), tone(ink[a])) for a, x, y, size in n.places] + ["</g>"]
    body.append('<g id="legend" font-family="Arial, Helvetica, sans-serif" text-anchor="start" fill="#000">')
    box = BOX * LEGEND * px
    for one in entries:
        for i, color in enumerate(one.boxes):
            body.append(f'<rect x="{one.x + i * box:.1f}" y="{h + one.y:.1f}" width="{box:.1f}" height="{box:.1f}" fill="{vc.hex_color(color)}"/>')
        for points in one.border(box):
            line = " ".join(f"{x:.1f},{h + y:.1f}" for x, y in points)
            body.append(f'<polyline points="{line}" fill="none" stroke="#000" stroke-width="{1.2 * px:.1f}"/>')
        if one.number:
            body.append(text(one.number_right, h + one.y + box / 2, 0.5 * LEGEND * px, one.number, ' text-anchor="end"'))
        if one.text:
            body.append(text(one.text_left, h + one.y + box / 2, 0.5 * LEGEND * px, escape(one.text)))
    return vc.document([*body, "</g>"], (w, h + below), dpi)


def picture(n: Numbers, px: float = 1.0, legend: Legend | None = None, painted: bool = False, numbered: bool = True,
            hints: np.ndarray | None = None) -> np.ndarray:
    """The same page as pixels, `SCALE` times the working size.

    Flow:
      1. The borders on white paper, above the `hints` (BGRA, size of the picture) if there are any.
      2. If `painted`: the colours on top, through which the borders show as print does under ink.
      3. If `numbered`: the lines to small areas, and the numbers.
      4. The legend.
    """
    h, w = n.areas.shape
    entries, below = _legend(n, w, px, legend, numbered)
    out = np.full((SCALE * h + SCALE * below, SCALE * w, 3), 255, np.uint8)
    page = out[:SCALE * h]
    fine = 16  # the coordinates are given in 1/16 px

    # 1. Borders.
    if hints is not None and not painted:
        page[hints[..., 3] > 0] = hints[hints[..., 3] > 0][:, :3]
    for b in vc.trace_borders(n.areas):
        points = np.rint(b.points * SCALE * fine).astype(np.int32)
        cv2.polylines(page, [points], b.closed, (GREY,) * 3, max(1, round(1.6 * px * SCALE)), cv2.LINE_AA, 4)

    # 2. Colours.
    paint = _paint(n, legend)
    if painted:
        page[:] = over_colors(paint[n.color][n.areas], cv2.cvtColor(page, cv2.COLOR_BGR2GRAY), hints)

    # 3. Numbers.
    ink, dot = _inks(n, paint if painted else None)
    for a, x0, y0, x1, y1 in n.leaders if numbered else ():
        start, end = ((round(SCALE * x * fine), round(SCALE * y * fine)) for x, y in ((x0, y0), (x1, y1)))
        cv2.line(page, start, end, (ink[a],) * 3, max(1, round(SCALE * px)), cv2.LINE_AA, 4)
        cv2.circle(page, end, round(1.3 * px * SCALE * fine), (dot[a],) * 3, -1, cv2.LINE_AA, 4)

    def text(x: float, y: float, height: float, label: str, color: int, before: float = 0.5) -> None:
        """`before`: how much of the text stands left of x."""
        # thickness 1 at every size: OpenCV 5 takes the bold font for more
        scale = SCALE * height / 21  # the capitals of this font are 21 px high at scale 1
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
        cv2.putText(out, label, (round(SCALE * x - before * tw), round(SCALE * y + th / 2)), cv2.FONT_HERSHEY_SIMPLEX, scale, (color,) * 3, 1, cv2.LINE_AA)

    for a, x, y, size in n.places if numbered else ():
        text(x, y, size, _label(n.color[a]), ink[a])

    # 4. Legend.
    box = BOX * LEGEND * px
    for one in entries:
        for i, color in enumerate(one.boxes):
            corner = [(round(SCALE * (one.x + (i + d) * box)), round(SCALE * (h + one.y + d * box))) for d in (0, 1)]
            cv2.rectangle(out, *corner, [int(v) for v in color], -1)
        lines = [np.array([(round(SCALE * x), round(SCALE * (h + y))) for x, y in points], np.int32) for points in one.border(box)]
        cv2.polylines(out, lines, False, (0, 0, 0), max(1, round(1.2 * SCALE * px)))
        if one.number:
            text(one.number_right, h + one.y + box / 2, 0.5 * LEGEND * px, one.number, 0, before=1)
        if one.text:
            text(one.text_left, h + one.y + box / 2, 0.5 * LEGEND * px, one.text, 0, before=0)
    return out
