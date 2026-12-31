#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["fonttools", "potracer", "pymupdf", "opencv-python-headless", "numpy"]
# ///
"""The set codes from Scarlet & Violet on ("SVP EN") as SVG and as large PNG, redrawn. For private use only.

    uv run lab/icons/codes.py        # after badges.py set; about 15 s

Result: `out/icons/cutouts/set-svg/<code>.svg` and `.png` (1000 px wide), the traced letters in `set-svg/letters/`, and the
overview `out/icons/cutouts-set-svg.png`: each cut-out and what is drawn from it.

A code is only about 45 px wide on the sharpest images, too small to trace. But all are built the same way: the box is
always the same and is drawn, and the letters are a font (it looks like Futura Condensed Extra Bold). Their outlines are
traced from the codes of the Simplified Chinese sets, which use the same font three times as large: a page of
tcg.mik.moe that the user saved to `data/collection/extra-data/cardlists/` (the site excludes Claude). Letters that these do not have (T, K, W), or only blurred (R, 3),
come from a similar free font, Oswald, which is loaded once to `out/fonts/` (OFL, 170 kB); without the page all do.
Width, height and place of each letter are measured on the English cut-outs, and the edges of its strokes are moved until it
is most like all its prints there; lines stay straight, corners sharp and curves smooth whatever the blurred prints show.
"""

import re
import shutil
import urllib.request
from functools import cache

import cv2
import numpy as np
import pymupdf
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from vectors import FOLDER, SIZE, tile, titled

FONTS = FOLDER.parents[1] / "fonts"
OSWALD = "https://raw.githubusercontent.com/google/fonts/main/ofl/oswald/Oswald%5Bwght%5D.ttf"
WEIGHT = 600
LARGE = FOLDER.parents[2] / "data/collection/extra-data/cardlists"  # the saved page: a picture of 126 x 72 px per set
# Where the letters are in these: names of the sets, and which letter from the left. The sharp pictures only, if there are any.
SAMPLES = {
    "A": (r"CSAC", 2), "B": (r"CBB\dC", 1), "D": (r"CS[15]DC", 3), "E": (r"CSVE\dC", 3), "F": (r"CSFC", 2),
    "H": (r"CSVH\dC", 3), "I": (r"CSIC", 2), "J": (r"CSJC", 2), "L": (r"CSVL\dC|CS0LC", 3), "M": (r"CSMC", 2), "N": (r"CSNC", 2), "O": (r"CSOC", 2),
    "P": (r"CSMP[a-i]C", 3), "S": (r"CSVSC", 3), "V": (r"CSV\dC", 2), "0": (r"CS0LC", 2),
}  # fmt: skip
# Drawn by hand, in 420 x 600. G: on its only sample (CSGC), where the blur hides the corners of the bar. C: the Chinese one is
# more closed than the English prints; there the arms open inside, while their outer edges end level (fitted to 30C, ASC, CRI, SCR).
DRAWN = {
    "C": "M0 300C0 96 189 0 420 0L420 101C298 139 168 114 168 300C168 486 298 461 420 499L420 600C189 600 0 504 0 300Z",
    "c": "M0 300C0 87 204 0 420 0L420 114C307 114 168 126 168 300C168 474 307 486 420 486L420 600C204 600 0 513 0 300Z",
    "G": "M216 0C300 0 372 50 415 140L284 190C268 140 248 112 216 112C172 112 150 190 150 300C150 410 176 490 224 490C258 490 280 462 280 415"
    "L280 374L202 374L202 254L420 254L420 330C420 490 340 600 212 600C80 600 0 480 0 300C0 120 82 0 216 0Z"
}
OTHER = {("30C", "C"): "c"}  # codes with another form of a letter: this C is more closed
APART = 0.07  # of the width or height of a letter, between two edges of strokes
HOLD = 0.4  # how much a moved edge costs, less with more prints
TRACED = 600  # px, height of a letter while it is traced; the following are px of this
STEP, REACH = 2, 26  # between two points of an outline; how far beside a point its direction is measured
SHARP = 38  # degrees from which it is a corner
STRAIGHT, EVEN = 5.0, 22  # how far a line may be off; over how much of its length a curve is smoothed
# Where the blur hides which corners are real: how many the outline and each inner shape have.
CORNERS = {"B": (3, 2), "D": (2, 2), "O": (0, 0), "P": (4, 2), "0": (0, 0)}
BOWLS = "BDP"  # their curves leave the stem level
WIDER = {"0": 1.5, "O": 1.5}  # times EVEN, for letters with large curves from softer pictures
SHORT = 170  # up to this length a line that is nearly level is made so, as the ends of the arms of an F

FINE = 8  # px in which is measured, per px of the cut-out
UNIT = 20  # units of the SVG per px of the cut-out
WIDTH, HEIGHT = 42.2, 22.8  # px of the cut-out, between the middles of the white lines
RADIUS, LINE, HAIR = 3.0, 0.9, 0.9  # px, of the corner, the white line and the black one around it
EDGE = 1.5  # px beside the middle of the white line that it still brightens
SOFT = 0.45  # px, how soft the print is
GAP = 0.3  # px, between two letters at least, if there is as much
MEGA = ("MEG", "PFL", "ASC", "POR", "CRI", "PBL", "30C", "DLR", "MEP")  # codes of the Mega Evolution series; add new ones
REST = 0.3  # how much it costs if a code is wider or narrower than its series
ROOMY = 0.5  # how much it costs if the room beside a letter differs from the usual
ROOM = 30  # px around the picture of a letter
USUAL = {"I": 2.6, "J": 4.5, "S": 5.6, "E": 5.3, "F": 5.2, "L": 5.4, "T": 5.6, "D": 7.2, "O": 8.0, "G": 8.0, "M": 9.3, "W": 10.4}  # px, rough width
OTHERS = 6.6  # the same, of all other letters
CODE = re.compile(r"([A-Z0-9]{3})-([A-Z]{2})")


@cache
def font():
    """The similar free font."""
    file = FONTS / "Oswald.ttf"
    if not file.exists():
        FONTS.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(OSWALD, timeout=30) as answer:
            file.write_bytes(answer.read())
    return instantiateVariableFont(TTFont(file), {"wght": WEIGHT})


def pieces(file):
    """The letters of a large picture from left to right, 0..1, each cut out tightly and enlarged to the height TRACED."""
    image = cv2.imdecode(np.frombuffer(file.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    f = 8
    grey = cv2.resize(image[..., :3].mean(axis=2).astype(np.float32) * (image[..., 3] / 255).astype(np.float32), None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
    dark, light = np.percentile(grey[20 * f : -20 * f, 12 * f : -12 * f], (5, 99))
    grey = ((grey - dark) / (light - dark)).clip(0, 1)
    count, labels, stats, _ = cv2.connectedComponentsWithStats((grey > 0.5).astype(np.uint8))
    found = []
    for k in range(1, count):
        x, y, w, h, area = stats[k]
        if h > 50 * f or area < 40 * f * f or x < 6 * f:  # the white line; points
            continue
        m = 2 * f  # with its soft edge, but nothing of its neighbours
        near = cv2.dilate((labels == k).astype(np.uint8), np.ones((m, m), np.uint8))
        found.append((x, cv2.resize((grey * near)[y : y + h, x : x + w], (round(w * TRACED / h), TRACED), interpolation=cv2.INTER_CUBIC)))
    return [letter for _, letter in sorted(found, key=lambda p: p[0])]


def cleaned(contour, letter, hole):
    """The outline of a letter as a font has it: straight lines, sharp corners and even curves. As an SVG path.

    Flow:
    1. points at equal distances; corners are where the direction changes most
    2. the part between two corners is a line if it is almost straight, otherwise an even curve; its ends are left out, as
       the soft picture has rounded the corners
    3. the corners again: where the two parts beside them meet
    """
    # 1. points and corners
    closed = np.vstack([contour, contour[:1]]).astype(np.float64)
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))])
    n = int(along[-1] / STEP)
    points = np.stack([np.interp(np.linspace(0, along[-1], n, endpoint=False), along, closed[:, k]) for k in (0, 1)], axis=1)
    k = round(REACH / STEP)
    before, after = points - np.roll(points, k, axis=0), np.roll(points, -k, axis=0) - points
    turn = np.degrees(np.abs(np.arctan2(before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0], (before * after).sum(axis=1))))
    corners = [i for i in range(n) if turn[i] > SHARP and turn[i] >= turn[np.arange(i - k, i + k + 1) % n].max() - 1e-9]
    corners = [c for i, c in enumerate(corners) if i == 0 or c - corners[i - 1] > k // 2]
    if letter in CORNERS:
        corners = sorted(sorted(corners, key=lambda i: -turn[i])[: CORNERS[letter][hole]])

    def curve(part, closed=False):
        """An even curve through points, as cubic pieces: [(control, control, end), ...] after its first point."""
        smooth = round(EVEN * WIDER.get(letter, 1) / STEP)
        ends = [part] * 3 if closed else [2 * part[0] - part[:0:-1], part, 2 * part[-1] - part[-2::-1]]
        wide = np.vstack(ends)
        kernel = np.exp(-0.5 * (np.arange(-3 * smooth, 3 * smooth + 1) / smooth) ** 2)
        wide = np.stack([np.convolve(wide[:, c], kernel / kernel.sum(), mode="same") for c in (0, 1)], axis=1)
        part = wide[len(ends[0]) : len(ends[0]) + len(part)]
        at = np.linspace(0, len(part) if closed else len(part) - 1, max(3, round(len(part) * STEP / 60) + 1)).round().astype(int)
        slope = np.gradient(np.vstack([part[-9:], part, part[:9]]), axis=0)[9:-9] if closed else np.gradient(part, axis=0)
        size = len(part)
        pieces = []
        for a, b in zip(at, at[1:], strict=False):
            pieces.append((part[a % size] + slope[a % size] * (b - a) / 3, part[b % size] - slope[b % size] * (b - a) / 3, part[b % size]))
        return part[0], pieces

    def text(p):
        return f"{p[0]:.1f} {p[1]:.1f}"

    if not corners:
        first, pieces = curve(points, closed=True)
        return f"M{text(first)}" + "".join("C" + " ".join(map(text, q)) for q in pieces) + "Z"

    # 2. the parts: first and last point with the direction there, and the pieces of a curve
    parts = []
    for a, b in zip(corners, [*corners[1:], corners[0] + n], strict=True):
        part = points[np.arange(a, b + 1) % n]
        cut = min(round(REACH / STEP), int(0.35 * len(part)))
        inner = part[cut : len(part) - cut]
        middle = inner.mean(axis=0)
        way = np.linalg.svd(inner - middle)[2][0]
        way = way if way @ (part[-1] - part[0]) > 0 else -way
        if np.abs((inner - middle) @ (-way[1], way[0])).max() < STRAIGHT:
            for level in ((1.0, 0.0), (0.0, 1.0)):  # upright and level lines exactly so
                if abs(way @ level) > (0.985 if level[1] == 0 and len(part) * STEP < SHORT else 0.998):
                    way = np.array(level) * np.sign(way @ level)
            parts.append((middle, way, middle, way, []))
        else:
            if letter in BOWLS and hole:  # more of the ends is drawn anew, see `level`
                cut = int(0.2 * len(part))
            first, pieces = curve(part[cut : len(part) - cut])
            parts.append((first, pieces[0][0] - first, pieces[-1][2], pieces[-1][2] - pieces[-1][1], pieces))

    # 3. corners and path
    met, bowls = [], set()
    for i, c in enumerate(corners):
        (_, _, p, u, _), (q, v, _, _, _) = parts[i - 1], parts[i]
        cross = u[0] * v[1] - u[1] * v[0]
        at = p + u * ((q - p)[0] * v[1] - (q - p)[1] * v[0]) / cross if abs(cross) > 1e-6 else points[c]
        stem = next(((s, o) for s, o in ((parts[i - 1], parts[i]), (parts[i], parts[i - 1])) if letter in BOWLS and not s[4] and o[4] and s[1][0] == 0), None)
        if stem:  # the curve starts at its highest or lowest point
            (line, *_), other = stem
            away = np.arange(REACH // STEP, 60 // STEP) * (1 if other is parts[i] else -1)  # behind the rounded corner
            near, above = points[(c + away) % n][:, 1], points[c][1] < (points[:, 1].min() + points[:, 1].max()) / 2
            met.append(np.array([line[0], near.min() if above else near.max()]))
            bowls.add(i)
            continue
        met.append(at if np.linalg.norm(at - points[c]) < 1.5 * REACH else points[c])
    d = f"M{text(met[0])}"

    def level(corner, end, way):
        """The control points between a corner that is left level and the end of a curve with its direction."""
        x = corner[0] + (end[0] - corner[0]) * 0.6
        back = (corner[1] - end[1]) / way[1] if abs(way[1]) > 1e-6 else 0
        meet = end + way * back
        meet = meet if min(corner[0], end[0]) <= meet[0] <= max(corner[0], end[0]) else np.array([x, corner[1]])
        return (np.array([(corner[0] + 2 * meet[0]) / 3, corner[1]]), (end + 2 * meet) / 3)

    for i, (first, way, last, away, pieces) in enumerate(parts):
        after = (i + 1) % len(met)
        if pieces:
            d += "C" + " ".join(map(text, (*level(met[i], first, way), first))) if i in bowls else f"L{text(first)}"
            d += "".join("C" + " ".join(map(text, q)) for q in pieces)
            if after in bowls:
                b, a = level(met[after], last, away)
                d += "C" + " ".join(map(text, (a, b, met[after])))
                continue
        d += f"L{text(met[after])}"
    return d + "Z"


@cache
def outline(letter):
    """The SVG path of a letter and its width and height: drawn by hand, traced from the mean of its samples, or None without any."""
    if letter in DRAWN:
        return DRAWN[letter], 0, 0, 420, 600
    pattern, place = SAMPLES.get(letter, ("-", 0))
    files = [f for f in sorted(LARGE.glob("*_files/*.webp")) if re.fullmatch(pattern, f.stem.rsplit("_", 1)[0])]
    samples = [p[place] for f in files if len(p := pieces(f)) > place]
    if not samples:
        return None
    w = round(np.median([s.shape[1] for s in samples]))
    mean = np.mean([cv2.resize(s, (w, TRACED), interpolation=cv2.INTER_CUBIC) for s in samples], axis=0).astype(np.float32)
    mean = cv2.copyMakeBorder(mean, 20, 20, 20, 20, cv2.BORDER_CONSTANT)
    contours, tree = cv2.findContours((cv2.GaussianBlur(mean, (0, 0), 6) > 0.5).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    return "".join(cleaned(c[:, 0], letter, int(h[3] >= 0)) for c, h in zip(contours, tree[0], strict=True) if cv2.contourArea(c) > 400), 20, 20, w, TRACED


@cache
def shape_of(letter):
    """The outline of a letter in a box of 1 x 1: a list of contours, each a list of (command, points), without its warp."""
    if traced := outline(letter):
        path, x0, y0, w, h = traced
    else:
        glyphs = font()
        drawn = glyphs.getGlyphSet()[glyphs.getBestCmap()[ord(letter)]]
        bounds = BoundsPen(None)
        drawn.draw(bounds)
        x0, bottom, right, y0 = bounds.bounds
        w, h = right - x0, bottom - y0
        pen = SVGPathPen(None)
        drawn.draw(pen)
        path = pen.getCommands()
    contours, at = [], np.zeros(2)
    for command, numbers in re.findall(r"([MLHVCQZ])([^MLHVCQZ]*)", path):
        values = [float(v) for v in re.findall(r"-?[\d.]+", numbers)]
        if command == "Z":
            continue
        if command in "HV":
            points = [np.array([(values[0] - x0) / w, at[1]] if command == "H" else [at[0], (values[0] - y0) / h])]
        else:
            points = [np.array([(a - x0) / w, (b - y0) / h]) for a, b in zip(values[::2], values[1::2], strict=True)]
        if command == "M":
            contours.append([])
        if command == "Q":  # as a cubic curve, so that there is only one kind
            contours[-1].append(("C", [at + (points[0] - at) * 2 / 3, points[1] + (points[0] - points[1]) * 2 / 3, points[1]]))
        elif command == "C":
            contours[-1].append(("C", points))
        else:  # further points after "M" or "L" are lines
            contours[-1].extend(("M" if command == "M" and k == 0 else "L", [p]) for k, p in enumerate(points))
        at = points[-1]
    return contours


def curve_through(knots, values):
    """A rising curve without kinks through a few points, as a table over 0..1 (monotone cubic interpolation)."""
    gaps, slopes = np.diff(knots), np.diff(values) / np.diff(knots)
    inner = np.where(slopes[1:] * slopes[:-1] > 0, 2 * slopes[1:] * slopes[:-1] / np.maximum(slopes[1:] + slopes[:-1], 1e-9), 0)
    m = np.concatenate([slopes[:1], inner, slopes[-1:]])
    x = np.linspace(0, 1, 401)
    k = np.clip(np.searchsorted(knots, x, side="right") - 1, 0, len(gaps) - 1)
    s = (x - knots[k]) / gaps[k]
    ends = values[k] * (1 + 2 * s) * (1 - s) ** 2 + values[k + 1] * s**2 * (3 - 2 * s)
    return ends + gaps[k] * (m[k] * s * (1 - s) ** 2 + m[k + 1] * s**2 * (s - 1))


def knots_of(letter):
    """The places across and down a letter where its strokes begin and end: for each axis, from 0 to 1."""
    found = []
    for axis in (0, 1):
        values = []
        for contour in shape_of(letter):
            last = contour[-1][1][-1]
            for _, points in contour:
                # The ends of level and upright lines, and where a curve turns back.
                if abs(points[0][axis] - last[axis]) < 0.02:
                    values.append(last[axis])
                last = points[-1]
        knots = [0.0]
        for v in sorted(values):
            if v - knots[-1] > APART and v < 1 - APART:
                knots.append(float(v))
        found.append(np.array([*knots, 1.0]))
    return found


def warped(letter, warp):
    """The outline with its strokes moved. Lines stay lines, and directions change alike on both sides of a point, so no kinks."""
    if warp is None:
        return shape_of(letter)
    tables = [curve_through(np.asarray(k), np.asarray(v)) for k, v in warp]
    steps = [np.gradient(table, 1 / 400) for table in tables]
    grid = np.linspace(0, 1, 401)

    def at(p):
        return np.array([np.interp(p[a], grid, tables[a]) for a in (0, 1)])

    def beside(control, p):
        return at(p) + (control - p) * [np.interp(p[a], grid, steps[a]) for a in (0, 1)]

    out = []
    for contour in shape_of(letter):
        new, last = [], contour[-1][1][-1]
        for command, points in contour:
            end = points[-1]
            controls = [beside(points[0], last), beside(points[1], end)] if command == "C" else []
            new.append((command, [*controls, at(end)]))
            last = end
        out.append(new)
    return out


WARPS = {}  # letter -> its fitted warp: for each axis the knots and where they are moved to


def glyph(letter, x, y, w, h):
    """The SVG path of a letter that fills a box."""
    return "".join(
        "".join(c + " ".join(f"{x + p[0] * w:.2f} {y + p[1] * h:.2f}" for p in points) for c, points in contour) + "Z"
        for contour in warped(letter, WARPS.get(letter))
    )


def filled(contours, size=(80, 160)):
    """The picture of an outline, 0..1."""
    lines = []
    s = np.linspace(0, 1, 9)[1:, None]
    for contour in contours:
        points, last = [], None
        for command, p in contour:
            if command == "C":
                points.extend((1 - s) ** 3 * last + 3 * s * (1 - s) ** 2 * p[0] + 3 * s**2 * (1 - s) * p[1] + s**3 * p[2])
            else:
                points.append(p[0])
            last = p[-1]
        lines.append((np.array(points) * size * 3 * 16 - 8).round().astype(np.int32))
    image = np.zeros((size[1] * 3, size[0] * 3), np.uint8)
    cv2.fillPoly(image, lines, 255, shift=4)
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA).astype(np.float32) / 255


def picture_of(svg, longer):
    """An SVG text as BGRA picture."""
    page = pymupdf.open(stream=svg.encode(), filetype="svg")[0]
    f = longer / max(page.rect.width, page.rect.height)
    data = page.get_pixmap(matrix=pymupdf.Matrix(f, f), alpha=True).tobytes("png")
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)


@cache
def mask_of(letter):
    """The letter filling a picture, 0..1."""
    return filled(warped(letter, WARPS.get(letter)))


def lines(profile, length):
    """The places of the two white lines in a brightness profile, whose distance is known."""
    x = np.arange(len(profile))
    first = np.arange(0, len(profile) - length, 0.1)
    # Both lines are to be seen, so a letter that is brighter than one of them does not count.
    a = max(first, key=lambda a: min(np.interp(a, x, profile), np.interp(a + length, x, profile)))
    return a, a + length


def inside(image):
    """The brightness (0..1) of the box, its white lines moved to the edges and removed, enlarged by FINE."""
    a = image[..., 3:].astype(np.float32) / 255
    grey = (image[..., :3] * a).mean(axis=2).astype(np.float32)
    x0, _ = lines(np.median(grey[5:-5], axis=0), WIDTH)
    y0, _ = lines(np.median(grey[:, 5:-5], axis=1), HEIGHT)
    to = np.float32([[1 / FINE, 0, x0], [0, 1 / FINE, y0]])
    size = (round(WIDTH * FINE), round(HEIGHT * FINE))
    fine = cv2.warpAffine(grey, to, size, flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    e = round(EDGE * FINE)
    dark, light = np.percentile(fine[e:-e, e:-e], (15, 98))
    fine[:e] = fine[-e:] = fine[:, :e] = fine[:, -e:] = dark
    return ((fine - dark) / (light - dark)).clip(0, 1).astype(np.float32)


def soft(m, w, h):
    """The picture of a letter as soft as on the print when it is `w` x `h` px of the cut-out, with room around it."""
    wide = cv2.copyMakeBorder(m, ROOM, ROOM, ROOM, ROOM, cv2.BORDER_CONSTANT)
    return cv2.GaussianBlur(wide, (0, 0), sigmaX=SOFT * m.shape[1] / w, sigmaY=SOFT * m.shape[0] / h)


@cache
def softened(letter, w, h):
    return soft(mask_of(letter), w, h)


def shown(letter, place, shape, m=None):
    """A letter at a place (x, y, width, height in px of the cut-out) as soft as on the print. `m`: another picture of it."""
    x, y, w, h = (v * FINE for v in place)
    size = round(place[2]), round(place[3])
    m = softened(letter[0], *size) if m is None else soft(m, *size)
    fx, fy = w / (m.shape[1] - 2 * ROOM), h / (m.shape[0] - 2 * ROOM)
    return cv2.warpAffine(m, np.float32([[fx, 0, x - ROOM * fx], [0, fy, y - ROOM * fy]]), shape[::-1], flags=cv2.INTER_LINEAR)


def error(letters, places, boxes):
    """How much the drawn codes differ from the prints: mean over the pixels, 0..1."""
    parts = [np.abs(sum(shown(c, p, boxes[n].shape) for c, p in zip(letters[n], places[n], strict=True)).clip(0, 1) - boxes[n]).mean() for n in boxes]
    return float(np.mean(parts))


def adjusted(letter, letters, places, boxes):
    """The warp with which a letter is most like all its prints together.

    Flow:
    1. each print: the window around it, and what the letters beside it already cover
    2. move one edge of a stroke at a time, in ever smaller steps, and keep what lowers the error; large moves cost a little,
       so that noise in a letter with few prints does not change it
    """
    # 1. prints
    prints = []
    for n, box in boxes.items():
        for i, c in enumerate(letters[n]):
            if c[0] != letter:
                continue
            others = sum(shown(d, p, box.shape) for k, (d, p) in enumerate(zip(letters[n], places[n], strict=True)) if k != i)
            x, _, w, _ = places[n][i]
            window = np.s_[:, max(0, round((x - 1) * FINE)) : round((x + w + 1) * FINE)]
            prints.append((c, places[n][i], box.shape, window, box[window], others[window]))

    # 2. edges
    knots = knots_of(letter)
    warp = [(k, np.array(WARPS[letter][a][1]) if letter in WARPS else k.copy()) for a, k in enumerate(knots)]

    def cost(warp):
        m = filled(warped(letter, warp))
        off = sum((((others + shown(c, p, shape, m)[window]).clip(0, 1) - box) ** 2).mean() for c, p, shape, window, box, others in prints)
        return off / len(prints) + HOLD / len(prints) * sum(((v - k) ** 2).sum() for k, v in warp)

    best = cost(warp)
    for step in (0.04, 0.02, 0.01, 0.005):
        for axis, (k, _) in enumerate(warp):
            for i in range(1, len(k) - 1):
                for d in (-step, step):
                    values = warp[axis][1].copy()
                    values[i] += d
                    if np.diff(values).min() < APART / 2:
                        continue
                    new = [(k, values) if a == axis else warp[a] for a in (0, 1)]
                    if (now := cost(new)) < best:
                        best, warp = now, new
    return warp


def fitted(box, letters, places, widths=None):
    """The places at which the letters look most like the box, starting from `places`. `widths`: if they are known.

    Flow:
    1. in ever smaller steps: move each letter, and make it wider or narrower
    2. move and stretch the large letters, and those of the language, up and down together: they stand on one line
    """
    places = [list(p) for p in places]
    if widths:
        for p, letter in zip(places, letters, strict=True):
            p[0], p[2] = p[0] + (p[2] - widths[letter]) / 2, widths[letter]
    pictures = [shown(c, p, box.shape) for c, p in zip(letters, places, strict=True)]

    def attempt(which, change):
        """Keeps a change of some letters if it makes the picture more like the box."""
        nonlocal pictures
        moved = [[v + d for v, d in zip(places[i], change, strict=True)] for i in which]
        if min(p[2] for p in moved) < 1.2 or min(p[3] for p in moved) < 6:
            return
        others = [shown(letters[i], p, box.shape) for i, p in zip(which, moved, strict=True)]
        new = list(pictures)
        for i, picture in zip(which, others, strict=True):
            new[i] = picture
        if ((sum(new).clip(0, 1) - box) ** 2).sum() < ((sum(pictures).clip(0, 1) - box) ** 2).sum():
            pictures = new
            for i, p in zip(which, moved, strict=True):
                places[i] = p

    for step in (0.8, 0.4, 0.4, 0.2, 0.2, 0.1, 0.1, 0.05):
        # 1. sideways
        for i in range(len(letters)):
            for d in (-step, step):
                attempt([i], (d, 0, 0, 0))
                if not widths:
                    attempt([i], (0, 0, d, 0))
                    attempt([i], (d, 0, -d, 0))
        # 2. up and down
        for which in ((0, 1, 2), (3, 4)):
            for d in (-step, step):
                attempt(which, (0, d, 0, 0))
                attempt(which, (0, 0, 0, d))
    return places


def start(box, code):
    """Rough places of the three large letters and the two of the language: as wide as usual, with equal gaps."""
    filled = np.flatnonzero(box.max(axis=0) > 0.5)
    rows = np.flatnonzero(box[:, filled[0] : filled[0] + 12 * FINE].max(axis=1) > 0.5)
    top, bottom = rows[0] / FINE, rows[-1] / FINE
    # The language is lower, so the upper rows show where the large letters end.
    upper = box[rows[0] : rows[0] + round(1.5 * FINE)].max(axis=0)
    x0, x1, end = filled[0] / FINE, (np.flatnonzero(upper > 0.5)[-1] + 1) / FINE, filled[-1] / FINE
    small = end - 10.5
    x1 = max(x1, small - 2.5)
    wide = [USUAL.get(c, OTHERS) for c in code]
    gap, s = (x1 - x0 - sum(wide)) / 2, (end - small) / 2
    return [(x0 + sum(wide[:i]) + i * gap, top, w, bottom - top) for i, w in enumerate(wide)] + [(small + i * s, top + 3.5, s - 0.7, bottom - top - 3.5) for i in range(2)]


def widths_of(letters, places):
    """The width of each letter in each code. The large letters are set wider since Mega Evolution, at the same height, and
    narrower in crowded codes: width of the letter x width of the series x a small rest of the code. Those of the language
    are the same everywhere."""
    names, codes = sorted({c for code in letters.values() for c in code[:3]}), list(places)
    rows, logs = [], []
    for k, n in enumerate(codes):
        for c, p in zip(letters[n][:3], places[n][:3], strict=True):
            row = np.zeros(len(names) + 1 + len(codes))
            row[[names.index(c), len(names) + 1 + k]] = 1
            row[len(names)] = n[:3] in MEGA
            rows.append(row)
            logs.append(np.log(p[2]))
    a, b = np.array(rows), np.array(logs)
    hold = np.diag([1e-6] * (len(names) + 1) + [REST] * len(codes))
    letter, series, rest = np.split(np.linalg.solve(a.T @ a + hold, a.T @ b), [len(names), len(names) + 1])
    print(f"Mega Evolution is set {np.exp(series[0]):.2f} times as wide; codes: " + ", ".join(f"{n[:3]} {np.exp(r):.2f}" for n, r in zip(codes, rest, strict=True)))
    out = {n: {c: float(np.exp(letter[names.index(c)] + series[0] * (n[:3] in MEGA) + rest[k])) for c in letters[n][:3]} for k, n in enumerate(codes)}
    for c in {c for code in letters.values() for c in code[3:]}:
        middle = float(np.median([p[2] for n in codes for d, p in zip(letters[n], places[n], strict=True) if d == c]))
        for n in codes:
            if c in letters[n]:
                out[n][c] = middle
    return out


def spaced(letters, places):
    """The large letters with the gaps of a font: each letter has its own room on the left and right (more beside an upright
    line than beside a slant), and each code its own spacing. Single gaps are too small to measure; the first and the last
    letter stay where they are."""
    names = sorted({c for code in letters.values() for c in code[:3]})
    codes = list(places)
    rows, gaps = [], []
    for k, n in enumerate(codes):
        for a in (0, 1):
            p, q = places[n][a], places[n][a + 1]
            row = np.zeros(len(codes) + 2 * len(names))
            row[[k, len(codes) + names.index(letters[n][a]), len(codes) + len(names) + names.index(letters[n][a + 1])]] = 1
            rows.append(row)
            gaps.append(q[0] - p[0] - p[2])
    # Least squares, in which room that differs from the usual costs a little, so that letters with one print do not follow it.
    a, b = np.array(rows), np.array(gaps)
    usual = np.median(b)
    hold = np.diag([0.05] * len(codes) + [ROOMY] * (2 * len(names)))
    fitted_gaps = usual + a @ np.linalg.solve(a.T @ a + hold, a.T @ (b - usual))
    out = {}
    for k, n in enumerate(codes):
        p = [list(q) for q in places[n]]
        first, second = fitted_gaps[2 * k : 2 * k + 2]
        free = p[2][0] - p[0][0] - p[0][2] - p[1][2]
        first = float(np.clip(first + (free - first - second) / 2, min(GAP, free / 2), free - min(GAP, free / 2)))
        p[1][0] = p[0][0] + p[0][2] + first
        out[n] = p
    return out


def drawing(letters, places):
    """The SVG text of a code: a black hairline, the white line, black inside, and the letters."""
    w, h, r, o = WIDTH * UNIT, HEIGHT * UNIT, RADIUS * UNIT, (LINE / 2 + HAIR) * UNIT
    path = "".join(glyph(c[0], *(v * UNIT for v in p)) for c, p in zip(letters, places, strict=True))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-o:g} {-o:g} {w + 2 * o:g} {h + 2 * o:g}">'
        f'<rect x="{-o:g}" y="{-o:g}" width="{w + 2 * o:g}" height="{h + 2 * o:g}" rx="{r + o:g}"/>'
        f'<rect width="{w:g}" height="{h:g}" rx="{r:g}" stroke="#ffffff" stroke-width="{LINE * UNIT:g}"/>'
        f'<path fill="#ffffff" fill-rule="evenodd" d="{path}"/></svg>\n'
    )


def main():
    """Flow:
    1. straighten the box of each cut-out, and fit the letters to it
    2. one width per letter and per code, and the gaps of a font; fit the places again
    3. move the strokes of each letter so that it is most like all its prints, and fit the places again, twice
    4. draw
    """
    # 1. free fit; the letters of the language are smaller and count as others
    images = {f.stem: cv2.imread(str(f), cv2.IMREAD_UNCHANGED) for f in sorted((FOLDER / "set").glob("*.png")) if CODE.fullmatch(f.stem)}
    letters = {n: [*(OTHER.get((n[:3], c), c) for c in n[:3]), *(c + " small" for c in CODE.fullmatch(n)[2])] for n in images}
    boxes = {n: inside(i) for n, i in images.items()}
    places = {n: fitted(boxes[n], letters[n], start(boxes[n], n[:3])) for n in images}

    # 2. widths and gaps
    widths = widths_of(letters, places)
    places = spaced(letters, {n: fitted(boxes[n], letters[n], places[n], widths[n]) for n in images})
    print(f"difference to the prints: {error(letters, places, boxes):.4f}", end="")

    # 3. the strokes
    names = sorted({c[0] for code in letters.values() for c in code})
    for _ in range(2):
        WARPS.update({c: adjusted(c, letters, places, boxes) for c in names})
        mask_of.cache_clear()
        softened.cache_clear()
        places = spaced(letters, {n: fitted(boxes[n], letters[n], places[n], widths[n]) for n in images})
        print(f" -> {error(letters, places, boxes):.4f}", end="")
    print()

    # 4. files and overview
    out = FOLDER / "set-svg"
    shutil.rmtree(out, ignore_errors=True)  # only what this script made
    (out / "letters").mkdir(parents=True)
    for letter in sorted({c for code in letters.values() for c in code if len(c) == 1}):
        w, h = np.median([widths[n][letter] for n in letters if letter in letters[n]]) * UNIT, 15.2 * UNIT
        text = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}"><path fill-rule="evenodd" d="{glyph(letter, 0, 0, w, h)}"/></svg>\n'
        (out / "letters" / f"{letter if letter.isupper() or letter.isdigit() else letter.upper() + '-closed'}.svg").write_text(text)
    print("not traced:", ", ".join(sorted({c[0] for code in letters.values() for c in code if not outline(c[0])})))
    tiles = []
    for name, image in images.items():
        text = drawing(letters[name], places[name])
        (out / f"{name}.svg").write_text(text)
        picture = picture_of(text, SIZE)
        cv2.imwrite(str(out / f"{name}.png"), picture)
        tiles.append(titled(np.hstack([tile(image, 220), tile(picture, 220)])[:130].astype(np.uint8), name))
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 4)
    cv2.imwrite(str(FOLDER.parent / "cutouts-set-svg.png"), np.vstack([np.hstack(tiles[i : i + 4]) for i in range(0, len(tiles), 4)]))
    print(len(images), "codes")


if __name__ == "__main__":
    main()
