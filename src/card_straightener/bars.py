"""The bar at the top of Trainer and Energy cards: the word TRAINER or ENERGY on a plate, and in many eras also the kind of card.

    find(card, "sm", "Trainer")     # Icon("Trainer, Supporter", …), "Trainer sm"; None: no known bar
    beside(card, icon, design)      # Icon("Stadium", …): the kind, where it is printed below the bar, right of the name

Every era has a design of its own (DESIGNS). `bars.npz` holds average edge maps of them per language and printed kind, made by
lab/icons/bars.py, and no pictures. The whole bar tells the design, so a bar in an unknown language is still found. The kind
comes from the colour in which it is printed, the same in all languages, else from the letters. Before Black & White it is a small
word (`Design.word`) that is compared by itself. It is what is printed: Pokémon Tools say *Item* from Black & White to Sword &
Shield, and many older cards print no kind.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from itertools import product
from pathlib import Path

import cv2
import numpy as np

from .icons import SIZE, Icon, Matcher
from .stamps import edge_map

DATA = Path(__file__).with_name("bars.npz")
FULL = (600, 825)  # px in which the outlines are given
SCALES = (1.0, 0.955, 1.045)  # scans are cropped differently, and the outline of a photo is never exact
MOVE = 7  # px of SIZE that the bar may be off
SURE = 0.5  # agreement from which it is a bar of the recognised era; Pokémon cards, for which none is looked for, have mostly less …
ELSEWHERE = 0.7  # … and of another one
TILTS = (-1.5, 1.5)  # degrees by which the bar on a photo may be turned; tried if nothing is found without …
TILTED = 0.45  # … with this agreement: a photo is softer, and foil covers parts of the bar
KIND = 0.65  # agreement of the printed kind alone …
LEAD = 0.1  # … and its lead over the next one

# Since Black & White each kind has a colour of its own, the same in all languages: from, to in degrees (hue in Lab).
COLORS = {"Supporter": (25, 62), "Stadium": (115, 165), "Item": (235, 285), "Pokémon Tool": (290, 325)}
CAST = 0.5  # share of the colour of the plate that is taken for the light of a photo; all of it would also remove the kind where its letters are wide
FAINT = 10.0  # colourfulness (Lab) up to which a pixel is grey
COLORED = 0.04  # share of the place that is in one of the colours, weighted by how colourful …
CLEARLY = 4  # … and how many times the next one, from which it counts

# The small word of older cards, compared at twice SIZE, as its letters are only 5 px high there.
TWICE = (490, 674)
STROKES = 5.0  # px, sigma: what is darker or lighter than the mean of this much around it
WORD_MOVE = 8  # px of TWICE that the word may be off, seen from the bar
WORD_LEAD = 0.15  # over the next kind

Points = list[tuple[float, float]]


@dataclass(frozen=True)
class Design:
    """One look of the bar."""

    eras: tuple[str, ...]  # as fields.py recognises them
    category: str  # Trainer or Energy
    outline: Points  # px of FULL
    colored: tuple[int, int, int, int] | None = None  # px of FULL, where the kind is printed in its colour
    kind: float = KIND
    word: tuple[int, int, int, int] | None = None  # px of FULL, where the kind is printed as a small word, whatever its length …
    sure: float = 0.65  # … and from which agreement it counts: the right one has 0.8 and more, the others up to 0.57

    @property
    def outside(self) -> bool:
        """Whether that word is below the bar."""
        return self.word is not None and self.word[1] > max(y for _, y in self.outline)

    @property
    def box(self) -> tuple[int, int, int, int]:
        """Left, top, right, bottom on a card of SIZE px."""
        f = np.array(SIZE) / FULL
        p = np.array(self.outline)
        (x0, y0), (x1, y1) = np.floor(p.min(0) * f).astype(int), np.ceil(p.max(0) * f).astype(int)
        return int(x0), int(y0), int(x1), int(y1)


def plate(x0: float, y0: float, x1: float, y1: float, narrower: float = 0) -> Points:
    """A plate, whose lower side may be `narrower` at both ends."""
    return [(x0, y0), (x1, y0), (x1 - narrower, y1), (x0 + narrower, y1)]


_SM: Points = [(21, 18.2), (575, 18.2), (582, 24.5), (582, 48), (574.5, 54.8), (21, 54.8), (13.5, 48), (13.5, 24.5)]
_SV: Points = [(33, 17.9), (580.5, 17.9), (587, 20), (590.2, 26), (589.8, 34), (584, 45.5), (577, 52.5), (567, 56.9), (22.5, 56.9), (15, 52), (12.6, 45.5),
               (13, 38), (17.5, 29), (24, 21.5)]
_SWSH: Points = [(20, 55.7), (15.5, 52), (14.4, 46), (15, 37), (18, 28), (22, 21.5), (27, 18.5), (579, 18.5), (584, 20), (586.2, 24)]
# Measured on the median pictures of many cards (lab/icons/bars.py).
DESIGNS = {
    "Trainer base": Design(("base", "neo"), "Trainer", plate(44, 48, 559, 131), word=(380, 140, 564, 176)),
    "Trainer evolutions": Design(("bw",), "Trainer", plate(43, 44, 555, 134), word=(405, 142, 556, 170), sure=0.5),  # XY Evolutions and the Gym Badge promos imitate the first sets
    "Trainer ecard": Design(("ecard",), "Trainer", plate(66, 13, 586, 73), word=(376, 32, 576, 66)),
    "Trainer ex": Design(("ex-e", "ex"), "Trainer", plate(14, 14, 588, 71), word=(342, 34, 576, 64)),
    "Trainer dp": Design(("dp",), "Trainer", plate(14, 13, 588, 69), word=(352, 36, 566, 62)),
    "Trainer hgss": Design(("hgss",), "Trainer", plate(8, 10, 591, 70, 13), word=(370, 34, 574, 62)),
    "Trainer bw": Design(("bw",), "Trainer", plate(20, 24, 580, 77, 8), (345, 26, 572, 58)),
    "Trainer sm": Design(("sm",), "Trainer", _SM, (418, 19, 578, 54)),
    "Trainer swsh": Design(("swsh",), "Trainer", [*_SWSH, (585.5, 34), (581, 45), (574, 52), (565.5, 55.7)], (425, 20, 578, 54)),
    "Trainer sv": Design(("sv",), "Trainer", _SV, (24, 20, 250, 55)),
    "Energy base": Design(("base", "neo"), "Energy", plate(21, 21, 581, 125)),
    "Energy evolutions": Design(("bw",), "Energy", plate(24, 24, 577, 127)),
    "Energy ecard": Design(("ecard",), "Energy", plate(66, 13, 585, 66)),
    "Energy ex": Design(("ex-e", "ex"), "Energy", plate(14, 13, 588, 75)),
    "Energy dp": Design(("dp",), "Energy", plate(13, 13, 588, 69)),
    "Energy hgss": Design(("hgss",), "Energy", plate(8, 10, 591, 68, 5)),
    "Energy bw": Design(("bw",), "Energy", plate(19, 24, 580, 78, 5)),
    "Energy sm": Design(("sm",), "Energy", _SM),
    "Energy swsh": Design(("swsh",), "Energy", [*_SWSH, (587, 40), (584, 58), (573, 74), (555, 80), (535, 77), (522, 64), (510, 56)]),
    # All known basic ones are golden, so a golden special one is a little like them: a kind has to agree better here.
    "Energy sv": Design(("sv",), "Energy", _SV, kind=0.9),
}


@dataclass(frozen=True)
class Word:
    """A printed kind in one language."""

    kind: str  # "": a word that is no kind, such as the second "Trainer" of Diamond & Pearl
    at: tuple[int, int, int, int]  # px of TWICE, from the corner of `Design.word`
    strokes: np.ndarray


@cache
def words(name: str) -> list[Word]:
    with np.load(DATA) as d:
        if f"{name}/words" not in d:
            return []
        return [Word(str(kind), tuple(int(v) for v in at), d[f"{name}/word{i}"].astype(np.float32)) for i, (kind, at) in enumerate(zip(d[f"{name}/words"], d[f"{name}/word-places"]))]


@dataclass(frozen=True)
class Known:
    """The drawings of one design."""

    kinds: list[str]  # "": none printed
    groups: np.ndarray  # number of the language of each drawing
    matcher: Matcher
    zones: np.ndarray  # per language: where its kinds differ
    templates: np.ndarray


@cache
def known(name: str) -> Known | None:
    with np.load(DATA) as d:
        if f"{name}/edges" not in d:
            return None
        t = d[f"{name}/edges"].astype(np.float32)
        return Known([str(k) for k in d[f"{name}/kinds"]], d[f"{name}/groups"], Matcher(t), d[f"{name}/zones"] > 0, t)


def alike(a: np.ndarray, b: np.ndarray) -> float:
    """Correlation of two rows of pixels; 0 if one of them is plain."""
    a, b = a - a.mean(), b - b.mean()
    power = float(np.sqrt((a @ a) * (b @ b)))
    return float(a @ b) / power if power > len(a) * 4 else 0.0


def printed(k: Known, window: np.ndarray, sure: float) -> str:
    """The kind printed in the bar that `window` shows; "" if there is none or it is not clear."""
    scores: dict[str, float] = {}
    for i, (kind, group) in enumerate(zip(k.kinds, k.groups)):
        if (zone := k.zones[group]).any():
            # The letters are often one pixel off, as the rest of the bar holds the place.
            score = max(alike(np.roll(window, (dy, dx), (0, 1))[zone], k.templates[i][zone]) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
            scores[kind] = max(score, scores.get(kind, -1.0))
    if not scores:
        return ""
    first, second = [*sorted(scores.values(), reverse=True), 0.0][:2]  # kinds of all languages: some words are alike in two of them
    return max(scores, key=lambda n: scores[n]) if first >= sure and first - second >= LEAD else ""


def colored(card: np.ndarray, design: Design, place: tuple[float, float, float, float]) -> str:
    """The kind by the colour in which it is printed; "" if that is not clear. `card`: BGR of SIZE px, `place`: of its bar."""
    if design.colored is None:
        return ""
    # From the design to this card, by the places of both bars.
    x0, y0, x1, y1 = design.box
    f = np.array(SIZE) / FULL
    corners = (np.array(design.colored, float).reshape(2, 2) * f - (x0, y0)) / (x1 - x0, y1 - y0)
    (a, b), (c, d) = (np.clip((corners * place[2:] + place[:2]) * SIZE, 0, SIZE)).round().astype(int)
    if c - a < 4 or d - b < 4:
        return ""
    lab = cv2.cvtColor(card[b:d, a:c].astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    a_, b_ = np.moveaxis(lab[..., 1:] - CAST * np.median(lab[..., 1:].reshape(-1, 2), axis=0), 2, 0)
    strength, hue = np.hypot(a_, b_), np.degrees(np.arctan2(b_, a_)) % 360
    clear = strength > max(FAINT, 0.35 * float(np.percentile(strength, 98)))
    shares = {kind: float(strength[clear & (hue >= low) & (hue < high)].sum()) / max(float(strength.max()), 1e-6) / strength.size for kind, (low, high) in COLORS.items()}
    first, second = sorted(shares.values(), reverse=True)[:2]
    return max(shares, key=lambda n: shares[n]) if first >= COLORED and first >= CLEARLY * second else ""


def strokes(card: np.ndarray, design: Design, place: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    """What is darker or lighter than its surroundings where the word is, with WORD_MOVE px of room, and the way (2 × 3) from there to shares of the card.
    `card`: BGR of any size, `place`: of its bar."""
    assert design.word
    x0, y0, x1, y1 = design.box  # px of SIZE
    a, b, c, d = np.array(design.word) * TWICE[0] / FULL[0]
    room = WORD_MOVE + round(2 * STROKES)
    size = round(c - a) + 2 * room, round(d - b) + 2 * room
    # From the patch to shares of the card, as the bar lies.
    f = np.array([place[2] / (x1 - x0), place[3] / (y1 - y0)]) * SIZE[0] / TWICE[0]
    start = np.array(place[:2]) + f * (np.array([a, b]) - room) - np.array([place[2] / (x1 - x0) * x0, place[3] / (y1 - y0) * y0])
    way = np.array([[f[0], 0, start[0]], [0, f[1], start[1]]])
    big = cv2.resize(card, TWICE, interpolation=cv2.INTER_AREA if card.shape[1] > TWICE[0] else cv2.INTER_CUBIC)
    m = (way * np.array(TWICE)[:, None]).astype(np.float32)
    grey = cv2.warpAffine(cv2.cvtColor(big, cv2.COLOR_BGR2GRAY).astype(np.float32), m, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    cut = room - WORD_MOVE
    out = (grey - cv2.GaussianBlur(grey, (0, 0), STROKES))[cut:-cut, cut:-cut]
    way[:, 2] += f * cut
    return out, way


def written(card: np.ndarray, name: str, place: tuple[float, float, float, float]) -> Icon | None:
    """The small word of a design, with its place; None: none is printed, or it is not known."""
    design = DESIGNS[name]
    if design.word is None or not (all_ := words(name)):
        return None
    patch, way = strokes(card, design, place)
    best: dict[str, tuple[float, tuple[int, int], Word]] = {}
    for w in all_:
        x0, y0, x1, y1 = w.at
        scores = cv2.matchTemplate(patch[y0:y1 + 2 * WORD_MOVE, x0:x1 + 2 * WORD_MOVE], w.strokes, cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, y) = cv2.minMaxLoc(scores)
        if w.kind not in best or score > best[w.kind][0]:
            best[w.kind] = score, (x + x0, y + y0), w
    (score, (x, y), w), *others = sorted(best.values(), key=lambda b: -b[0])
    if not w.kind or score < design.sure or (others and score - others[0][0] < WORD_LEAD):
        return None
    (left, top), (right, bottom) = (way @ (*corner, 1) for corner in ((x, y), (x + w.strokes.shape[1], y + w.strokes.shape[0])))
    return Icon(w.kind, float(left), float(top), float(right - left), float(bottom - top), float(score))


def beside(card: np.ndarray, bar: Icon, name: str) -> Icon | None:
    """The kind where it is printed below the bar, right of the name of the card (first sets and their imitations)."""
    return written(card, name, (bar.x, bar.y, bar.w, bar.h)) if DESIGNS[name].outside else None


def compare(card: np.ndarray, names: list[str], tilts: tuple[float, ...] = (0.0,)) -> tuple[float, str, str, tuple[float, float, float, float]]:
    """(agreement, design, kind, place as shares of the card) of the best of these designs. `card`: BGR of SIZE px.

    Flow:
      1. The upper part of the card in a few sizes, and turned by `tilts`, with room around it.
      2. The drawing that agrees best, near its place.
      3. The kind printed there, unless it is a small word (`written`).
    """
    edges = edge_map(card)
    best = (-1.0, "", "", (0.0, 0.0, 0.0, 0.0))
    found: tuple[Known, np.ndarray] | None = None
    for scale, tilt in product(SCALES, tilts):
        # 1. Around the middle of the upper side.
        m = cv2.getRotationMatrix2D((SIZE[0] / 2, 0), tilt, scale)
        m[:, 2] += MOVE
        area = (SIZE[0] + 2 * MOVE, max(DESIGNS[n].box[3] for n in names) + 2 * MOVE)
        part = cv2.warpAffine(edges, m, area, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        for name in names:
            if (k := known(name)) is None:
                continue
            # 2.
            x0, y0, x1, y1 = DESIGNS[name].box
            region = part[y0:y1 + 2 * MOVE, x0:x1 + 2 * MOVE]
            scores = k.matcher.scores(region)
            i, dy, dx = (int(v) for v in np.unravel_index(scores.argmax(), scores.shape))
            if scores[i, dy, dx] > best[0]:
                x, y = cv2.invertAffineTransform(m) @ (dx + (x0 + x1) / 2, dy + (y0 + y1) / 2, 1)  # its middle on the card
                w, h = (x1 - x0) / scale, (y1 - y0) / scale
                place = float(x - w / 2) / SIZE[0], float(y - h / 2) / SIZE[1], w / SIZE[0], h / SIZE[1]
                best = float(scores[i, dy, dx]), name, "", place
                found = k, region[dy:dy + y1 - y0, dx:dx + x1 - x0]
    # 3.
    if found is None:
        return best
    design = DESIGNS[best[1]]
    kind = "" if design.word else colored(card, design, best[3]) or (printed(*found, design.kind) if best[0] >= SURE else "")  # letters of a faint bar are not readable
    return best[0], best[1], kind, best[3]


def find(card: np.ndarray, era: str, category: str) -> tuple[Icon, str] | None:
    """The bar of a card and the name of its design. Compares with the designs of the era first, then with all others of the category,
    then with those of the era again, turned a little."""
    small = cv2.resize(card, SIZE, interpolation=cv2.INTER_AREA if card.shape[1] > SIZE[0] else cv2.INTER_CUBIC)
    of = [n for n, d in DESIGNS.items() if category == d.category]
    own = [n for n in of if era in DESIGNS[n].eras]
    for names, sure, tilts in ((own, SURE, (0.0,)), ([n for n in of if n not in own], ELSEWHERE, (0.0,)), (own, TILTED, TILTS)):
        if names and (got := compare(small, names, tilts))[0] >= sure:
            score, design, kind, place = got
            if DESIGNS[design].word and not DESIGNS[design].outside and (word := written(card, design, place)):
                kind = word.name
            return Icon(DESIGNS[design].category + (f", {kind}" if kind else ""), *place, score), design
    return None
