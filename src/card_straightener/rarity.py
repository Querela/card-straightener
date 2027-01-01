"""The rarity symbol of a flat Pokémon card, printed right after the number: a circle, a diamond, one to three stars …

    found = find(card, era, lies)    # Icon("Uncommon", …); None: no symbol, or not sure

The shapes are so plain that they are drawn here instead of averaged from cards; only where they are and how large is
measured per era (lab/icons/rarity.py). A star before Scarlet & Violet is "Rare" for every kind of rare card (Holo, Ultra,
Secret …), as the symbol does not tell more. Since then the number and the colour of the stars do, and whether they are
hollow; signs of several parts are drawn and compared as a whole (SIGNS). Japanese cards of the last eras print letters
instead (C, U, RR …), which are not looked for.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache

import cv2
import numpy as np

from .fields import SIZE, Era, Fit
from .icons import Icon, Matcher

# Per era the middle of the symbol, and how large a circle, a diamond and a star are (px of SIZE).
PLACES: dict[str, tuple[tuple[int, int], tuple[float, float, float]]] = {
    "base": ((567, 793), (5.8, 5.6, 5.0)), "neo": ((565, 793), (5.6, 5.2, 4.6)), "ecard": ((508, 763), (5.8, 5.0, 4.4)), "ex-e": ((541, 768), (4.4, 4.4, 4.4)),
    "ex": ((540, 800), (4.4, 4.4, 4.4)), "dp": ((546, 800), (4.6, 4.8, 4.4)), "hgss": ((544, 803), (4.8, 4.8, 4.4)), "bw": ((522, 787), (5.0, 5.2, 4.8)),
    "evolutions": ((543, 791), (4.4, 4.4, 4.4)),  # its Trainer cards, see fields.PLACES
    "sm": ((134, 779), (5.6, 5.8, 4.4)), "swsh": ((161, 790), (5.4, 5.8, 5.8)), "sv": ((174, 789), (6.0, 6.2, 7.0)),
}
TRAINER = {"ex-e": (495, 795)}  # where it is on trainer cards, if somewhere else
SHAPES = ("circle", "diamond", "star")
NAMES = {"circle": "Common", "diamond": "Uncommon", "star": "Rare"}
# Since Scarlet & Violet, of one star by its colour. White is also what black symbols are on dark cards.
STARS = {"black": "Rare", "white": "Rare", "gold": "Illustration rare", "pink": "ACE SPEC Rare"}
UNKNOWN = ""  # a symbol, but not which one
AMAZING = "Amazing Rare"
INNER = 0.42  # inner by outer radius of a star
LINE = 1.8  # px of SIZE, width of the white line around a star
ZOOM = 8  # the drawings are made larger, then reduced
HALF = 10  # px of SIZE, half the side of the compared square …
AROUND = 2.5  # … of which this much around the shape counts
LEFT, RIGHT, UP = 8, 40, 9  # px of SIZE that it may be off; a longer number moves it to the right
NEAR = 4  # px of SIZE that are usual; beyond, some agreement is lost
FURTHER = 0.005  # per px
# Only there in these eras, as Japanese cards have letters beside these places, which are as large as a shape.
REACH = {"swsh": ((-2, 5), (14, RIGHT)), "sv": ((-3, 3),)}
BLUR = (0.7, 1.2)  # px of SIZE, of a large image, and of a small one
SHARP = 500  # px, width of a large image
SURE, LEAD = (0.8, 0.85), (0.02, 0.01)  # agreement and lead over the next shape (large, small image) from which an answer counts
PLAIN = 0.9  # agreement of a circle, a diamond or a black star since Scarlet & Violet
COLORED = 0.74  # of a coloured star, which has more behind and around it
COLORFUL = (23.0, 16.5)  # least spread of Lab a and b in the sign of Amazing Rare (large, small image) …
CALM = 12.0  # … and largest spread of the card beside it


@dataclass(frozen=True)
class Sign:
    """A symbol of Scarlet & Violet and later that is more than a plain shape. Lengths are px of SIZE."""

    parts: tuple[tuple[str, float, float, float], ...]  # what (see `_layer`), its middle from the place of the era, and its size
    names: dict[tuple[str, ...], str]  # by the colours of the parts; (): in any colour
    least: tuple[float, float]  # agreement (large, small image) from which it counts
    darker: bool = False  # the ink is darker than its white line, in blue and green; otherwise a hollow star is like a lined one
    placed: float = 2.0  # agreement from which another colour gets a place without a name


# A filled golden pair has no name: a hyper rare that was missed looks like that. On small images a golden line on blue turns green.
SIGNS = (
    Sign((("head", 5.5, -1.2, 8),), {("black",): "Pikachu Rare"}, (0.84, 0.9)),
    Sign((("lined", -0.8, 1.2, 5), ("lined", 14.2, 1.2, 5), ("lined", 6.7, -9.2, 5)), {("gold",) * 3: "Hyper rare"}, (0.66, 0.58), True),
    Sign((("hollow", 0.3, -9.5, 10.5), ("hollow", 16.8, -3.4, 10.5)), {("gold",) * 2: "Shiny Ultra Rare"}, (0.6, 0.6)),
    Sign((("lined", -0.3, -3.5, 5.2), ("lined", 13, 0.6, 5.2)), {("gold",) * 2: "Special illustration rare", ("black",) * 2: "Double rare"}, (0.7, 0.73), True),
    Sign((("filled", -0.3, -3.5, 7.2), ("filled", 13, 0.6, 7.2)), {("black",) * 2: "Double rare", ("white",) * 2: "Ultra Rare", ("rose", "green"): "Mega Attack Rare", ("gold",) * 2: UNKNOWN},
         (0.62, 0.64), placed=0.8),
    Sign((("filled", -0.3, -5.3, 10.6), ("hollow", 13, -0.8, 9.5)), {(): "Black White Rare"}, (0.78, 0.82)),
    Sign((("hollow", 3.2, -3.7, 10.3),), {("gold",): "Shiny rare", ("green",): "Shiny rare"}, (0.65, 0.84)),
    Sign((("spark", 2, -2.6, 11),), {("black",): "Mega Hyper Rare"}, (0.76, 0.86)),
    Sign((("lined", 5, -5, 9.6),), {("purple",): "Futuristic Rare", ("teal",): "Futuristic Rare"}, (0.7, 0.75)),
)
HEAD = np.array([(-8, -6.5), (-6, -6), (-3.4, -3), (3.4, -3), (6, -6), (8, -6.5), (5, -0.5), (4.3, 4), (2.5, 5.6), (-2.5, 5.6), (-4.3, 4), (-5, -0.5)]) / 8  # of Pikachu, ear to ear 2
SPAN = (-15, 31, -24, 15)  # px of SIZE around the place that the signs take: left, right, up, down
OFF = 4  # px of SIZE that a sign may be off
RING = ((0, -7), (-7, 3), (7, 3))  # px of SIZE from its middle: the red, green and blue part of the ring of RGB rare
RING_AT = (8, -4)  # the middle of the ring from the place of the era
DOUBT = 0.1  # a single coloured star has no name if a sign lacks no more than this
STRONG = 60  # 0..255, how much its own colour leads in each part of the ring


def _outline(name: str, r: float) -> np.ndarray:
    """Px of SIZE around the middle."""
    if name == "circle":
        a = np.linspace(0, 2 * np.pi, 40, endpoint=False)
        return np.c_[np.cos(a), np.sin(a)] * r
    if name == "diamond":
        return np.array([[0, -r], [r, 0], [0, r], [-r, 0]])
    return _points(5, r, INNER)


def _points(tips: int, r: float, inner: float) -> np.ndarray:
    """A star with its first tip at the top."""
    a = np.arange(2 * tips) * np.pi / tips - np.pi / 2
    return np.c_[np.cos(a), np.sin(a)] * np.where(np.arange(2 * tips) % 2, inner * r, r)[:, None]


def drawing(name: str, r: float, blur: float) -> np.ndarray:
    """A shape as a template for `Matcher`: 0 = not compared, 1 = around the shape, 100 = the shape. "outlined": a star with a line
    around it; what lies behind that may be as dark as the star, and does not count."""
    zoom, side = ZOOM, 2 * HALF + 1
    ink = np.zeros((side * zoom, side * zoom), np.uint8)
    cv2.fillPoly(ink, [np.rint((_outline(name, r) + HALF + 0.5) * zoom).astype(np.int32)], 255)
    y, x = np.mgrid[-HALF:HALF + 1, -HALF:HALF + 1]
    near = np.hypot(x, y) <= r + AROUND
    if name == "outlined":
        line = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (round(2 * LINE * zoom) + 1,) * 2)
        near = cv2.resize(cv2.dilate(ink, line), (side, side), interpolation=cv2.INTER_AREA) > 127
    ink = cv2.resize(ink, (side, side), interpolation=cv2.INTER_AREA).astype(np.float32)
    return np.where(near, 1 + cv2.GaussianBlur(ink, (0, 0), blur) * 99 / 255, 0)


@cache
def _known(era: str, sharp: bool) -> Matcher:
    circle, diamond, star = PLACES[era][1]
    shapes = [("circle", circle), ("diamond", diamond), ("star", star), *([("outlined", star)] if era == "sv" else [])]
    return Matcher(np.stack([drawing(n, r, BLUR[not sharp]) for n, r in shapes]))


def _layer(what: str, x: float, y: float, r: float) -> tuple[np.ndarray, np.ndarray]:
    """(its ink, what is compared) of one part of a sign, in SPAN, enlarged by ZOOM.

    lined: a star with a white line, beyond which nothing counts; filled: a star; hollow: the broad outline of one; spark: four
    points as a thin outline with a small one inside; head: Pikachu's."""
    size = ((SPAN[3] - SPAN[2] + 1) * ZOOM, (SPAN[1] - SPAN[0] + 1) * ZOOM)

    def area(points: np.ndarray, value: int = 255, line: float = 0) -> np.ndarray:
        out, at = np.zeros(size, np.uint8), [np.rint((points + (x - SPAN[0] + 0.5, y - SPAN[2] + 0.5)) * ZOOM).astype(np.int32)]
        return cv2.polylines(out, at, True, value, round(line * ZOOM)) if line else cv2.fillPoly(out, at, value)

    def wider(ink: np.ndarray, by: float) -> np.ndarray:
        return cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (round(2 * by * ZOOM) + 1,) * 2))

    if what == "hollow":
        star = area(_points(5, r, 0.6))
        return star & ~area(_points(5, 0.57 * r, 0.45)), wider(star, 1.6)
    if what == "spark":
        outline = _points(4, r, 0.38)
        return np.maximum(area(outline, 150, 2.2), area(_points(4, 0.42 * r, 0.4))), wider(area(outline), 2.2)
    ink = area(HEAD * r) if what == "head" else area(_points(5, r, INNER))
    return ink, wider(ink, {"lined": LINE, "filled": 2.2, "head": 1.6}[what])


@cache
def _signs(sharp: bool) -> tuple[Matcher, list[list[np.ndarray]]]:
    """The drawings of SIGNS, and where in them each part has its colour."""
    drawings, inks = [], []
    for sign in SIGNS:
        layers = [_layer(*part) for part in sign.parts]
        width, height = SPAN[1] - SPAN[0] + 1, SPAN[3] - SPAN[2] + 1
        ink, near = (cv2.resize(np.max(m, axis=0), (width, height), interpolation=cv2.INTER_AREA) for m in zip(*layers))
        drawings.append(np.where(near > 127, 1 + cv2.GaussianBlur(ink.astype(np.float32), (0, 0), BLUR[not sharp]) * 99 / 255, 0))
        each = [cv2.GaussianBlur(cv2.resize(m, (width, height), interpolation=cv2.INTER_AREA).astype(np.float32), (0, 0), BLUR[not sharp]) for m, _ in layers]
        inks.append([np.argwhere(m > 0.85 * m.max()) for m in each])
    return Matcher(np.stack(drawings)), inks


def flattened(card: np.ndarray, lies: Fit) -> np.ndarray:
    """The card in SIZE, with the print where PLACES expects it."""
    small = cv2.resize(card, SIZE, interpolation=cv2.INTER_AREA if card.shape[1] > SIZE[0] else cv2.INTER_CUBIC)
    move = np.array([[lies.scale, 0, lies.dx], [0, lies.scale, lies.dy]], np.float32)
    return cv2.warpAffine(small, move, SIZE, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def _color(pixels: np.ndarray) -> str:
    """Of the ink of a symbol (n x 3); "" for others than those that are used."""
    b, g, r = np.median(pixels, axis=0)
    if max(b, g, r) < 110:
        return "black"
    if min(b, g, r) > 215:
        return "white"
    if r > 190 and 110 < g < 215 and r - b > 80:
        return "gold"
    if r > 150 and b > 80 and min(b, r) > g + 10:
        return "pink" if g < 110 else "rose"
    if g > max(b, r) + 15:
        return "teal" if r < 60 else "green"
    return "purple" if min(b, r) > g + 40 else ""


def _amazing(flat: np.ndarray, sharp: bool) -> tuple[int, int, int, int] | None:
    """The coloured sign of Amazing Rare (Sword & Shield): many colours on a card that has one there."""
    x, y = PLACES["swsh"][0]
    lab = cv2.cvtColor(flat[y - 16:y + 12, x - 8:x + 40], cv2.COLOR_BGR2LAB)[..., 1:].astype(np.float32)
    spread, beside = float(lab[4:22, 4:22].std((0, 1)).min()), float(lab[4:22, 28:].std((0, 1)).max())
    return (x - 6, y - 14, x + 17, y + 9) if spread >= COLORFUL[not sharp] and beside < CALM else None


def _sign(flat: np.ndarray, sharp: bool) -> tuple[str, float, tuple[float, float, float, float]] | bool:
    """What `look` gives, for the signs of several parts; otherwise whether there is a doubt that the symbol is one of them.

    Flow:
      1. Every sign at every place around its own, in each colour channel.
      2. The one furthest above what it needs, of those whose colours have a name; else a place without a name.
      3. The ring of three colours.
    """
    # 1.
    x, y = PLACES["sv"][0]
    matcher, inks = _signs(sharp)
    left, up = x + SPAN[0] - OFF, y + SPAN[2] - OFF
    part = cv2.copyMakeBorder(flat, 0, OFF, 0, 0, cv2.BORDER_REPLICATE)[up:y + SPAN[3] + OFF + 1, left:x + SPAN[1] + OFF + 1]
    scores = np.stack([matcher.scores(part[..., c]) for c in range(3)])

    # 2.
    best, doubt, unnamed = None, False, None
    for k, sign in enumerate(SIGNS):
        s = -scores[:2, k].min(0) if sign.darker else np.abs(scores[:, k]).max(0)
        j, i = (int(v) for v in np.unravel_index(s.argmax(), s.shape))
        score, over = float(s[j, i]), float(s[j, i]) - sign.least[not sharp]
        colors = tuple(_color(part[ink[:, 0] + j, ink[:, 1] + i]) for ink in inks[k])
        name = sign.names.get((), sign.names.get(colors))
        doubt |= name is not None and over > -DOUBT
        a = np.array([(px, py, r + (LINE + 0.5 if what == "lined" else 0)) for what, px, py, r in sign.parts]) + (i - OFF, j - OFF, 0)
        place = (x + float((a[:, 0] - a[:, 2]).min()), y + float((a[:, 1] - a[:, 2]).min()), x + 1 + float((a[:, 0] + a[:, 2]).max()), y + 1 + float((a[:, 1] + a[:, 2]).max()))
        if name and over >= 0 and (best is None or over > best[0]):
            best = over, (name, score, place)
        elif name is None and score >= sign.placed:
            unnamed = UNKNOWN, score, place
    if best or unnamed:
        return best[1] if best else unnamed

    # 3.
    cx, cy = x + RING_AT[0], y + RING_AT[1]
    colors = np.array([np.median(flat[cy + b - 1:cy + b + 2, cx + a - 1:cx + a + 2].reshape(-1, 3), axis=0) for a, b in RING])
    own = colors[np.arange(3), (2, 1, 0)]
    colors[np.arange(3), (2, 1, 0)] = 0
    return ("RGB Rare", 1.0, (cx - 11, cy - 11, cx + 12, cy + 12)) if (own - colors.max(1) >= STRONG).all() else doubt


def look(flat: np.ndarray, era: Era, sharp: bool) -> tuple[str, float, tuple[float, float, float, float]] | None:
    """(name, agreement, place in px of SIZE) of the symbol on a card from `flattened`; None: none, or not sure.

    Flow:
      1. Since Scarlet & Violet the signs of several parts come first, as a part of one is like a single star.
      2. Each shape at every place around the usual one, in each colour channel: a white star on yellow shows only in blue.
      3. The best place of all shapes; there the shapes compete.
      4. Before Scarlet & Violet the shape is the answer.
      5. Since then a star has the name of its colour.
    """
    x, y = TRAINER.get(era.name, PLACES[era.name][0]) if era.category == "Trainer" else PLACES[era.name][0]
    radius = PLACES[era.name][1][2]

    # 1.
    sign = _sign(flat, sharp) if era.name == "sv" else False
    if isinstance(sign, tuple):
        return sign

    # 2. A symbol lighter than the card counts like a darker one.
    more = LEFT + RIGHT + HALF
    x0, y0 = x - LEFT - HALF, y - UP - HALF
    part = cv2.copyMakeBorder(flat, 0, more, 0, more, cv2.BORDER_REPLICATE)[y0:y + UP + HALF + 1, x0:x + RIGHT + HALF + 1]
    scores = np.max([np.abs(_known(era.name, sharp).scores(part[..., c])) for c in range(3)], axis=0)
    columns, rows = np.arange(scores.shape[2]) - LEFT, np.arange(scores.shape[1]) - UP
    far = scores - FURTHER * (np.maximum(np.abs(columns) - NEAR, 0) + np.maximum(np.abs(rows) - NEAR, 0)[:, None])
    if era.name in REACH:
        far[:, :, ~np.any([(columns >= a) & (columns <= b) for a, b in REACH[era.name]], axis=0)] = -1

    # 3. A place counts with those right beside it.
    j, i = (int(v) for v in np.unravel_index(far.max(0).argmax(), scores.shape[1:]))
    beside = np.stack([cv2.dilate(s, np.ones((3, 3), np.uint8)) for s in scores.astype(np.float32)])
    here = np.array([*beside[:2, j, i], beside[2:, j, i].max()])
    best, second = np.argsort(-here)[:2]
    score, lead = float(here[best]), float(here[best] - here[second])
    shape = SHAPES[best]

    def place(stars: list[tuple[int, int]], r: float) -> tuple[float, float, float, float]:
        a = np.array(stars) + (x - LEFT, y - UP)
        return (*(a.min(0) - r - 1).tolist(), *(a.max(0) + r + 2).tolist())

    # 4.
    if era.name != "sv":
        sure = score >= SURE[not sharp] and lead >= LEAD[not sharp]
        return (NAMES[shape], score, place([(i, j)], PLACES[era.name][1][best])) if sure else None

    # 5.
    inside = np.median(flat[y - UP + j - 1:y - UP + j + 2, x - LEFT + i - 1:x - LEFT + i + 2].reshape(-1, 3), axis=0)
    color = _color(inside[None])
    if color in ("black", "white"):
        return (NAMES[shape], score, place([(i, j)], PLACES[era.name][1][best])) if score >= PLAIN and lead >= LEAD[not sharp] else None
    if here[2] < COLORED:
        return None
    return UNKNOWN if sign else STARS.get(color, UNKNOWN), score, place([(i, j)], radius)


def find(card: np.ndarray, era: Era, lies: Fit) -> Icon | None:
    """The rarity symbol of a card whose print lies as `lies` says; without a name if it is like no known one."""
    if era.name not in PLACES or era.category == "Sideways":
        return None
    flat, sharp = flattened(card, lies), card.shape[1] >= SHARP
    if era.name == "swsh" and (sign := _amazing(flat, sharp)):
        return Icon(AMAZING, *lies.box(sign), 1.0)
    found = look(flat, era, sharp)
    return Icon(found[0], *lies.box(found[2]), found[1]) if found else None
