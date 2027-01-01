"""Where a flat Pokémon card prints its texts: name, HP, attacks, weakness, illustrator, number …

    era = recognise(card)                          # Era("swsh", "Pokemon", …); None: not sure
    found = find(card, era.name, era.category)     # {"name": Field(…), "hp": Field(…), …}

Every era has its own places (PLACES). Each is narrowed to what is really printed there, so a text without a second line
gets a flatter box and an empty place gives no field. The era comes from a small linear model over the edges of the card,
`eras.npz`, made by lab/layouts/eras.py; it holds weights and no pictures.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cv2
import numpy as np

from .art import edge_maps, edge_vector

DATA = Path(__file__).with_name("eras.npz")
SIZE = (600, 825)  # px in which PLACES are given
SHIFT = 18.0  # px of SIZE that the print may be off …
SCALE = 0.04  # … and share by which it may be larger or smaller, where a scan is cropped otherwise
HIGHER = 90  # px of SIZE that the attacks may start higher on full art
ALIKE = 0.6  # similarity with the average print, below which a card has full art or another design
SAME = 2.0  # px of SIZE, how exactly the place of an icon is found
GAIN = 0.01  # similarity that a move has to gain
MAPS = (31, 42)  # width, height of the edge maps for the model
SURE = 0.05  # lead over the second best era from which an answer counts; EX and its first sets are one here
INK = 24.0  # how much darker or lighter (0..255) letters are than what is around them
CLEAR = 0.4  # share of the strongest contrast in the place that a letter has
STROKE = 15  # px of SIZE, thicker than any stroke of a letter
LEAST = 0.004  # share of a place that has to be letters
ROW = 3  # letters that make a row of text …
SURE_ROW = 7  # … and so many surely, also in front of artwork; shorter ones count up to …
BESIDE = 50  # … this far (px of SIZE) from a sure one
TALL = (7, 26)  # px of SIZE, height of the letters in a row
DIGITS = (17, 40)  # px of SIZE, height of the digits of the HP
LARGE = 30  # px of SIZE, height of the digits from which it is the larger print of full art
HP_WIDE = (0.66, 0.88)  # width of the small letters HP with the gap after them, in heights of a digit; in the larger print
LINE = 45  # px of SIZE, longer than any part of a digit
SMALL_HP = 34  # px of SIZE, width of the small letters HP before the digits
LEVEL = 2  # px of SIZE that their lower ends differ
ROOM = 3  # px of SIZE around the letters

# Left, top, right, bottom. "ex-e" are the first EX sets with a dot code at the lower edge.
_BOTTOM = {"illustrator": (33, 751, 190, 773), "set": (33, 773, 93, 801), "number": (94, 774, 182, 801)}
PLACES: dict[tuple[str, str], dict[str, tuple[int, int, int, int]]] = {
    ("base", "Pokemon"): {
        "evolves": (118, 24, 565, 47), "name": (120, 49, 385, 92), "hp": (360, 46, 508, 92), "species": (75, 446, 525, 472),
        "attacks": (22, 476, 578, 682), "weakness": (48, 685, 140, 737), "resistance": (255, 685, 352, 737), "retreat": (452, 685, 562, 737),
        "lore": (48, 741, 556, 784), "illustrator": (18, 786, 156, 807), "copyright": (158, 788, 505, 807), "number": (508, 786, 584, 807),
    },
    ("ecard", "Pokemon"): {
        "evolves": (180, 14, 560, 36), "name": (155, 37, 428, 86), "hp": (400, 37, 528, 86), "species": (235, 398, 575, 420), "attacks": (78, 422, 565, 692),
        "weakness": (66, 702, 146, 752), "resistance": (212, 702, 308, 752), "retreat": (358, 702, 468, 752), "copyright": (92, 758, 242, 777),
        "illustrator": (278, 756, 436, 777), "number": (438, 756, 520, 777), "set": (528, 716, 568, 754),
    },
    ("ex", "Pokemon"): {
        "name": (20, 24, 420, 68), "hp": (396, 20, 526, 68), "stage": (104, 386, 186, 412), "note": (318, 402, 562, 428), "evolves": (184, 402, 440, 430),
        "illustrator": (440, 386, 562, 404),
        "attacks": (22, 426, 566, 742), "weakness": (78, 742, 156, 793), "resistance": (246, 742, 330, 793), "retreat": (416, 742, 520, 793),
        "copyright": (222, 794, 385, 813), "number": (470, 793, 549, 813), "set": (550, 779, 588, 813),
    },
    ("dp", "Pokemon"): {
        "name": (36, 20, 440, 64), "hp": (426, 26, 526, 66), "evolves": (194, 74, 420, 95), "species": (90, 413, 510, 434), "attacks": (32, 438, 568, 664),
        "lore": (34, 666, 562, 714), "illustrator": (268, 720, 562, 744), "weakness": (86, 744, 182, 793), "resistance": (266, 744, 366, 793),
        "retreat": (440, 744, 540, 793), "copyright": (226, 790, 382, 809), "number": (478, 789, 551, 809), "set": (552, 778, 588, 809),
    },
    ("hgss", "Pokemon"): {
        "name": (28, 18, 440, 62), "hp": (424, 22, 528, 64), "evolves": (190, 66, 430, 87), "species": (90, 433, 510, 457), "attacks": (28, 458, 568, 698),
        "lore": (28, 700, 566, 736), "illustrator": (390, 725, 572, 747), "weakness": (70, 749, 164, 796), "resistance": (258, 749, 352, 796),
        "retreat": (440, 749, 540, 796), "copyright": (216, 796, 384, 813), "number": (490, 793, 553, 813), "set": (554, 779, 584, 813),
    },
    ("bw", "Pokemon"): {
        "name": (112, 30, 446, 74), "hp": (424, 34, 525, 76), "evolves": (116, 78, 380, 95), "species": (90, 411, 510, 429), "attacks": (42, 430, 568, 696),
        "weakness": (46, 700, 122, 744), "resistance": (150, 700, 240, 744), "retreat": (46, 756, 196, 783), "lore": (262, 700, 562, 770),
        "illustrator": (300, 778, 462, 797), "number": (464, 778, 531, 797), "set": (533, 766, 568, 799), "copyright": (28, 786, 122, 801),
    },
    ("sm", "Pokemon"): {
        "name": (104, 32, 440, 71), "hp": (420, 32, 527, 82), "evolves": (97, 77, 330, 93), "species": (88, 395, 512, 416), "attacks": (34, 418, 568, 704),
        "weakness": (24, 707, 186, 738), "resistance": (190, 707, 356, 738), "retreat": (376, 707, 580, 738), "lore": (262, 742, 566, 798),
        "illustrator": (36, 749, 200, 767), "set": (36, 768, 62, 791), "number": (64, 768, 184, 790), "copyright": (36, 790, 124, 802),
    },
    ("swsh", "Pokemon"): _BOTTOM | {
        "name": (108, 30, 434, 73), "hp": (408, 30, 526, 75), "evolves": (100, 78, 330, 96), "species": (88, 395, 512, 414), "attacks": (32, 416, 572, 703),
        "weakness": (26, 705, 160, 736), "resistance": (176, 705, 330, 736), "retreat": (360, 705, 574, 736), "lore": (212, 741, 572, 800),
        "copyright": (166, 804, 434, 821),
    },
}
PLACES["base", "Pokemon"]["set"] = (528, 440, 568, 474)  # Jungle and later; empty on the first set
PLACES["gym", "Pokemon"] = PLACES["base", "Pokemon"] | {  # cards of a gym leader, recognised by the portrait at the lower right
    "weakness": (24, 688, 148, 727), "resistance": (190, 688, 392, 727), "retreat": (24, 727, 250, 760), "lore": (24, 762, 240, 786),
}
PLACES["ex-e", "Pokemon"] = PLACES["ex", "Pokemon"] | {
    "attacks": (22, 426, 566, 698), "weakness": (78, 698, 156, 749), "resistance": (246, 698, 330, 749), "retreat": (416, 698, 520, 749),
    "copyright": (222, 757, 385, 777), "number": (486, 757, 552, 777), "set": (540, 732, 580, 764),
}
PLACES["neo", "Pokemon"] = PLACES["base", "Pokemon"] | {"name": (120, 49, 408, 92), "species": (90, 446, 502, 472), "hp": (360, 42, 508, 81)}
EVOLUTIONS_ART = (57, 191, 546, 462)  # the art window of PLACES["evolutions", "Trainer"]
_MARK_FIRST = {"regulation": (33, 771, 55, 799), "set": (54, 771, 98, 799)}  # Scarlet & Violet: the regulation mark, then the code of the set
PLACES["sv", "Pokemon"] = PLACES["swsh", "Pokemon"] | _MARK_FIRST | {"evolves": (110, 77, 360, 95)}
PLACES |= {
    ("base", "Trainer"): {"name": (50, 138, 558, 184), "text": (56, 508, 546, 742), "illustrator": (18, 784, 156, 808), "copyright": (158, 786, 498, 808),
                          "number": (500, 784, 584, 808)},
    ("ecard", "Trainer"): {"name": (80, 82, 548, 130), "text": (92, 449, 556, 735), "copyright": (92, 756, 242, 776), "illustrator": (278, 754, 436, 776),
                           "number": (438, 754, 520, 776), "set": (500, 692, 572, 738)},
    ("ex", "Trainer"): {"name": (60, 72, 562, 118), "illustrator": (430, 417, 562, 438), "text": (58, 446, 540, 744), "copyright": (222, 792, 380, 813),
                        "number": (466, 790, 547, 813), "set": (548, 780, 590, 813)},
    ("dp", "Trainer"): {"name": (60, 72, 566, 117), "text": (50, 450, 552, 748), "illustrator": (420, 752, 562, 775), "copyright": (38, 788, 200, 806),
                        "number": (470, 786, 551, 808), "set": (552, 778, 586, 808)},
    ("hgss", "Trainer"): {"name": (40, 70, 562, 114), "text": (56, 480, 544, 744), "illustrator": (400, 755, 562, 778), "copyright": (218, 790, 380, 812),
                          "number": (490, 790, 552, 812), "set": (554, 782, 584, 813)},
    ("bw", "Trainer"): {"name": (56, 84, 500, 125), "text": (70, 457, 532, 700), "rule": (56, 716, 520, 762), "illustrator": (300, 779, 452, 799),
                        "number": (454, 779, 530, 799), "set": (531, 768, 568, 801), "copyright": (28, 786, 122, 801)},
    ("sm", "Trainer"): {"name": (28, 60, 540, 107), "text": (48, 470, 550, 712), "rule": (186, 716, 580, 798), "illustrator": (30, 746, 182, 764),
                        "set": (30, 766, 60, 792), "number": (61, 768, 150, 792), "copyright": (30, 791, 122, 803)},
    ("swsh", "Trainer"): _BOTTOM | {"name": (28, 60, 540, 107), "text": (34, 470, 566, 724), "rule": (192, 724, 590, 800), "copyright": (166, 804, 434, 821)},
}
PLACES["ex-e", "Trainer"] = PLACES["ex", "Trainer"]
PLACES["neo", "Trainer"] = PLACES["base", "Trainer"] | {"set": (470, 735, 512, 770)}
PLACES["sv", "Trainer"] = PLACES["swsh", "Trainer"] | _MARK_FIRST | {"text": (34, 449, 566, 724)}
# XY Evolutions and the Gym Badge promos imitate the first set, with another lower right corner and a thick line below the text. Not an era of `recognise`: found by the bar.
PLACES["evolutions", "Trainer"] = PLACES["base", "Trainer"] | {"text": (56, 508, 546, 728), "number": (484, 780, 544, 802), "set": (545, 774, 579, 803)}
# Sword & Shield has the mark after the set: beside the symbol of other languages, or a little further right beside the longer
# code of Japanese cards. Where they cannot be told apart, as on a small image, one place holds both.
MARK = {"symbol": {"set": (33, 773, 66, 801), "regulation": (71, 771, 92, 799)}, "code": {"set": (33, 773, 78, 801), "regulation": (77, 771, 98, 799)},
        "either": {"set": (33, 773, 77, 801), "regulation": (71, 771, 98, 799)}}
MARK_END = {"symbol": 89, "code": 95}  # px of SIZE, right end of the mark, a straight line …
MARK_ROWS = (776, 795)  # … between these rows
MARK_OFF = 2  # px of SIZE that the line may be off
MARK_LEAD = (-0.1, 0.0)  # how much clearer the line is for "code": below for "symbol", above for "code"; of 180 cards each, 98 % and 97 % lie there and none on the wrong side
MARK_LEAST = 500  # px, width of an image that shows the line
# On a Basic Pokémon there is no portrait to the left of the name.
BASIC: dict[str, dict[str, tuple[int, int, int, int]]] = {
    "base": {"name": (26, 46, 385, 92)}, "gym": {"name": (26, 46, 385, 92)}, "neo": {"name": (26, 46, 385, 92), "stage": (430, 72, 560, 104)},
    "ecard": {"name": (60, 34, 428, 86), "stage": (440, 76, 590, 110)}, "ex": {"stage": (26, 386, 103, 412)}, "ex-e": {"stage": (26, 386, 103, 412)}}
# The small picture of the Pokémon it evolves from.
PREVIOUS = {
    "base": (25, 30, 130, 140), "gym": (25, 30, 130, 140), "neo": (16, 44, 98, 132), "ecard": (54, 32, 132, 102), "ex-e": (18, 368, 104, 445),
    "ex": (18, 368, 104, 445), "dp": (40, 64, 120, 142), "hgss": (3, 3, 90, 78), "bw": (20, 50, 114, 134), "sm": (20, 56, 102, 134),
    "swsh": (20, 60, 100, 133), "sv": (15, 54, 108, 153),
}
# The icons (icons.py finds which one it is, here is where exactly it is printed): era -> name -> place.
_LABEL, _MARK = (17, 34, 104, 61), {name: (204, 747, 585, 794) for name in ("V", "VMAX", "VSTAR")} | {"ex": (204, 736, 583, 797), "GX": (196, 745, 576, 792)}
ICONS: dict[str, dict[str, tuple[int, int, int, int]]] = {
    "base": {"type": (510, 44, 550, 84), "Basic": (50, 30, 172, 50), "Stage": (48, 37, 117, 56)},
    "neo": {"type": (509, 41, 550, 81), "Basic": (436, 76, 552, 98), "Stage": (22, 24, 90, 44)},
    "ecard": {"type": (529, 33, 568, 72), "Basic": (450, 82, 582, 101), "Stage": (62, 10, 134, 30)},
    "ex": {"type": (529, 19, 572, 62), "Delta Species": (262, 36, 362, 61)},
    "dp": {"type": (528, 20, 572, 64), "Basic": (41, 75, 98, 97), "Stage": (118, 72, 194, 95)},
    "hgss": {"type": (529, 16, 574, 60), "Basic": (35, 66, 125, 87), "Stage": (75, 66, 174, 88)},
    "bw": {"type": (525, 30, 569, 73), "Basic": (22, 27, 105, 50), "Stage": (22, 28, 116, 53)},
    "sm": {"type": (528, 32, 565, 68), "Basic": (15, 35, 101, 64), "Stage": (15, 35, 101, 64), "TAG TEAM": (8, 64, 240, 104)} | _MARK,
    "swsh": {"type": (527, 30, 567, 70), "Basic": _LABEL, "Stage": _LABEL, "VMAX-stage": _LABEL, "VSTAR-stage": _LABEL} | _MARK,
    "sv": {"type": (523, 26, 571, 73), "Basic": (13, 22, 116, 51), "Stage": (13, 22, 116, 51)} | _MARK,
}
ICONS["gym"], ICONS["ex-e"] = ICONS["base"], ICONS["ex"]
# The drawings hold more than the icon: from the middle of the icon to theirs, px of SIZE, as measured.
TYPE_OFF = {"base": (-3, 0), "neo": (-3, -8), "ecard": (12, 14), "ex": (0, -6), "ex-e": (0, -4), "dp": (-4, 4), "hgss": (-3, -1), "bw": (-1, 0), "sm": (4, -5),
            "swsh": (-3, -5), "sv": (1, -3)}
TEAM_OFF = (13, 7)
STAGE_OFF: dict[str, dict[str, tuple[int, int]]] = {
    "base": {"Basic": (-15, 14), "Stage": (13, 7)}, "neo": {"Basic": (-398, -33), "Stage": (39, 20)}, "ecard": {"Basic": (-420, -38), "Stage": (-5, 34)},
    "dp": {"Basic": (26, -32), "Stage": (-60, -30)}, "hgss": {"Basic": (15, -23), "Stage": (-29, -23)}, "bw": {"Basic": (32, 15), "Stage": (26, 13.5)},
    "sm": {"Basic": (37, 4), "Stage": (37, 6)}, "swsh": {"Basic": (35, 6), "Stage": (35, 6)}, "sv": {"Basic": (31, 17), "Stage": (31, 17)},
}
# Drawn on boxes of their own or in one piece, so a place is not narrowed to the letters.
WHOLE = {"weakness", "resistance", "retreat", "rule", "set", "regulation"}
UPPER = 104  # px of SIZE, lower end of the row with the name
PRINTED = {("base", "set"), ("gym", "set"), ("neo", "set"), ("ecard", "set")}  # empty on some cards of the era, or the size differs a lot
SMALLEST = 16  # px of SIZE, of a set symbol with the room around it
SMALL = ("dp", "hgss", "bw", "sm", "swsh", "sv")  # small letters HP to the left of the digits
OLD = ("base", "gym", "neo")  # a cost of three symbols has a second row, below the name of the attack
SCATTERED = {"attacks"}  # pieces of text far from each other; elsewhere what is further away than GAP does not belong to it
GAP = 45  # px of SIZE
CUT = ("bw", "swsh", "ex", "ex-e")  # what runs out of the place of the text at the top or bottom does not count: the last line of the header of Pokémon Tools, the symbol of a team
GAPS = {"hp": 16, "name": 24, "text": 130, "species": 130}  # near the HP are the curve of the frame and long names; trainer cards with an attack print the damage far right
LABEL = 0.15  # share of dark pixels in the place of a stage label; Basic cards have at most 0.08 there, evolved ones at least 0.24
NAME = 30  # px of SIZE, least height of a name with the room around it; on a bar that gets lighter the upper parts of white letters are missed
OLD_HP = 70  # px of SIZE, least width of the HP with the room around it in the OLD eras
BESIDE_TYPE = 25  # px of SIZE; in the OLD eras the HP ends at most this far from the right end of its place, beside the energy type
TWO_DIGITS = {"base": 102, "gym": 102, "neo": 82}  # px of SIZE, width of an HP such as 70 HP …
DIGIT = 30  # … and how much wider another digit makes it at most
DARK = {("bw", "evolves")}  # always dark letters, on a bar with a gradient that is a stronger contrast than they are
SHORTEST = {"hp": 45, "evolves": 65, "note": 120, "species": 180}  # px of SIZE; what is shorter is something in the artwork


@dataclass(frozen=True)
class Era:
    name: str  # base, neo, ecard, ex-e, ex, dp, hgss, bw (with XY), sm, swsh, sv (with Mega Evolution)
    category: str  # Pokemon, Trainer, Energy, Sideways (BREAK and LEGEND, whose places are not known)
    lead: float  # over the second best era


@dataclass(frozen=True)
class Field:
    name: str
    x: float  # left, top, width, height as shares of the card
    y: float
    w: float
    h: float


def features(card: np.ndarray) -> np.ndarray:
    """What the model sees: the edges of the card, coarse. Centred and of the same spread, as edges are weaker in a soft photo than in a scan."""
    x = np.concatenate([cv2.resize(e, MAPS, interpolation=cv2.INTER_AREA).ravel() for e in edge_maps(card)])
    x -= x.mean()
    return x / max(float(x.std()), 1e-3)


@cache
def _model() -> tuple[np.ndarray, list[tuple[str, str]], np.ndarray]:
    """Mean features, the classes (era, category) and their weights."""
    with np.load(DATA) as d:
        classes = [(era, category) for era, category in (str(n).split("/") for n in d["names"])]
        return d["mean"].astype(np.float32), classes, d["weights"] * d["scale"]


def recognise(card: np.ndarray, sure: float = SURE) -> Era | None:
    """Era and category of a card, or None. Each era has frames of its own for every category, so both are one answer."""
    mean, classes, weights = _model()
    score = (features(card) - mean) @ weights
    best = int(score.argmax())
    era, category = classes[best]
    same = {"ex", "ex-e"} if era in ("ex", "ex-e") else {era}
    lead = float(score[best] - max(s for s, c in zip(score, classes) if c[0] not in same))
    return Era(era, category, lead) if lead >= sure else None


@dataclass(frozen=True)
class Fit:
    """From px of SIZE to shares of the card."""

    scale: float = 1.0
    dx: float = 0.0  # px of SIZE
    dy: float = 0.0
    similarity: float = 1.0  # with the average print

    def box(self, place: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        """Left, top, width, height as shares of the card, of a place given by its corners."""
        x0, y0, x1, y1 = place
        return ((x0 * self.scale + self.dx) / SIZE[0], (y0 * self.scale + self.dy) / SIZE[1],
                (x1 - x0) * self.scale / SIZE[0], (y1 - y0) * self.scale / SIZE[1])


def _comparison(card: np.ndarray, era: Era) -> Callable[[float, float, float], float]:
    """A function that says how much the card is like the average print of its era, if that is moved by scale, dx and dy (px of SIZE).
    The edges of the card are moved instead of the card."""
    with np.load(DATA) as d:
        key = f"mean-{era.name}-{'Trainer' if era.category == 'Trainer' else 'Pokemon'}"
        mean = d[key].astype(np.float32)
    mean -= mean.mean()
    mean /= max(float(np.linalg.norm(mean)), 1e-6)
    maps = edge_maps(card)
    h, w = maps[0].shape
    fx, fy = w / SIZE[0], h / SIZE[1]

    def alike(scale: float, dx: float, dy: float) -> float:
        m = np.array([[scale, 0, dx * fx], [0, scale, dy * fy]], np.float32)
        a, b = (cv2.warpAffine(e, m, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP) for e in maps)
        return float(edge_vector(card, (a, b)) @ mean)

    return alike


def fit(card: np.ndarray, era: Era) -> Fit:
    """How the print of this card lies on the average print of its era: one scale and a shift. From coarse to fine, the best neighbour of the best move so far."""
    alike = _comparison(card, era)
    start = alike(1, 0, 0)
    best, at = start, (1.0, 0.0, 0.0)
    for step in (8.0, 4.0, 2.0, 1.0):
        for _ in range(4):
            scale, dx, dy = at
            tries = []
            for grow in (-step, 0, step):
                s = scale + grow / 500
                # Larger or smaller around the middle of the card.
                for x in (-step, 0, step):
                    for y in (-step, 0, step):
                        tries.append((s, dx + x - grow / 500 * SIZE[0] / 2, dy + y - grow / 500 * SIZE[1] / 2))
            tries = [(s, x, y) for s, x, y in tries if abs(s - 1) <= SCALE and abs(x + (s - 1) * SIZE[0] / 2) <= SHIFT and abs(y + (s - 1) * SIZE[1] / 2) <= SHIFT]
            score, move = max((alike(*t), t) for t in tries)
            if score <= best + 1e-5:
                break
            best, at = score, move
    return Fit(*at, best) if best >= start + GAIN else Fit(similarity=start)


def fit_to(card: np.ndarray, era: Era, pairs: list[tuple[tuple[float, float], tuple[float, float]]]) -> Fit:
    """Like `fit`, for cards with little to compare: only moves that bring places of the print to where they were found (`pairs`: place, found; px of SIZE).

    Flow:
      1. For each scale the shift that fits to the found places best, and how far they are off then.
      2. Of the scales for which that is about as good as for the best one, the one that is most like the average print.
    """
    alike = _comparison(card, era)
    places, found = (np.array(p, float) for p in zip(*pairs))
    # 1.
    tries = []
    for scale in np.arange(1 - SCALE, 1 + SCALE + 0.001, 0.005):
        shift = (found - scale * places).mean(0)
        tries.append((float(np.abs(scale * places + shift - found).max()), float(scale), *map(float, shift)))
    # 2.
    least = min(tries)[0]
    score, move = max((alike(*t[1:]), t[1:]) for t in tries if t[0] <= least + SAME)
    return Fit(*move, score)


def _narrowed(part: np.ndarray, gap: int | None = GAP, inside: bool = False, dark: bool = False, short: bool = False) -> tuple[int, int, int, int] | None:
    """The box of all letters in a place (grey, of SIZE). `inside`: what runs out of the place at the top or bottom does not count. `dark`: only dark letters.
    `short`: a short line counts beside a long text; not in front of artwork, whose lines look like letters.

    Flow:
      1. What is darker than its surroundings, and what is lighter: the letters are one of both, the gaps between them the other.
      2. Of each the pieces with the size of a letter; the one with the higher contrast is the text.
      3. The box around the rows and columns of letters, without single specks far from the others.
    """
    h, w = part.shape
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (STROKE, STROKE))
    padded = cv2.copyMakeBorder(part, STROKE, STROKE, STROKE, STROKE, cv2.BORDER_REPLICATE)
    best, found, letters, in_place = 0.0, None, np.empty(0), []
    for operation in (cv2.MORPH_BLACKHAT, cv2.MORPH_TOPHAT)[:1 if dark else 2]:
        # 1.
        strength = cv2.morphologyEx(padded, operation, kernel)[STROKE:-STROKE, STROKE:-STROKE]
        ink = strength > max(INK, CLEAR * float(np.percentile(strength, 99.8)))

        # 2.
        n, labels, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8))
        good = [i for i, (x, y, a, b, area) in enumerate(stats) if i and area >= 6 and a <= 0.35 * max(w, 150) and 4 <= b <= 40 and not (
            b < 6 and a > 20) and not (b >= h - 1 and h > 14) and not (inside and (y == 0 or y + b == h))]
        keep = np.isin(labels, good)
        weight = float(strength[keep].sum())
        if good and keep.mean() >= LEAST and (len(good) >= 2 or stats[good, 3].max() >= 14) and weight > best:
            best, found, letters, in_place = weight, keep, labels, good
    if found is None:
        return None

    # 3. Letters that are close become blocks of text.
    lines = np.ones((9 if gap is not None else 1, 25), np.uint8)
    blocks = cv2.morphologyEx(np.pad(found, STROKE).astype(np.uint8), cv2.MORPH_CLOSE, lines)[STROKE:-STROKE, STROKE:-STROKE]
    n, labels, stats, _ = cv2.connectedComponentsWithStats(blocks)
    ink_of = np.bincount(labels.ravel(), found.ravel().astype(np.float64), n)
    first = [np.unique(labels[letters == i]) for i in in_place]
    many = np.bincount(np.concatenate(first), minlength=n) if first else np.zeros(n)
    # A block with little ink is a speck, unless it has the letters of a word: the short last line of a long text.
    word = short & (many >= ROW) & (stats[:, 2] >= 40) & (stats[:, 3] <= TALL[1])
    text = [i for i in range(1, n) if ink_of[i] >= 20 and (ink_of[i] >= 0.04 * ink_of[1:].max() or word[i])]
    if gap is None:
        # Rows of letters only; the energy symbols and the damage are always beside one.
        text = [i for i in text if many[i] >= ROW and stats[i, 2] >= 40]
    b = np.array([(x, y, x + a, y + c) for x, y, a, c, _ in stats[text]])
    if not len(b):
        return None
    if gap is not None:
        # From the block with the most and the largest letters on to the next ones, as long as they are near.
        box, left = b[(ink_of[text] * stats[text, 3]).argmax()], list(range(len(b)))
        while near := [i for i in left if b[i, 0] < box[2] + gap and b[i, 2] > box[0] - gap and b[i, 1] < box[3] + gap and b[i, 3] > box[1] - gap]:
            box = np.concatenate([np.minimum(box[:2], b[near, :2].min(0)), np.maximum(box[2:], b[near, 2:].max(0))])
            left = [i for i in left if i not in near]
        b = box[None]
    return max(0, int(b[:, 0].min()) - ROOM), max(0, int(b[:, 1].min()) - ROOM), min(w, int(b[:, 2].max()) + ROOM), min(h, int(b[:, 3].max()) + ROOM)


def _rows(part: np.ndarray) -> tuple[int, int] | None:
    """Top and bottom of the rows of text in front of artwork, whose lines and dots look like letters one by one.

    Flow:
      1. The pieces with the height of a letter, darker or lighter than what is around them.
      2. A row: many of them side by side, their lower ends on one line, without large gaps.
      3. Shorter rows, such as the name of an attack, count beside a sure one.
    """
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (STROKE, STROKE))
    padded = cv2.copyMakeBorder(part, STROKE, STROKE, STROKE, STROKE, cv2.BORDER_REPLICATE)
    rows = []
    for operation in (cv2.MORPH_BLACKHAT, cv2.MORPH_TOPHAT):
        # 1.
        strength = cv2.morphologyEx(padded, operation, kernel)[STROKE:-STROKE, STROKE:-STROKE]
        ink = strength > max(INK, CLEAR * float(np.percentile(strength, 99.8)))
        s = cv2.connectedComponentsWithStats(ink.astype(np.uint8))[2][1:]
        s = s[(s[:, 3] >= TALL[0]) & (s[:, 3] <= TALL[1]) & (s[:, 2] <= 2 * TALL[1]) & (s[:, 4] >= 0.2 * s[:, 2] * s[:, 3])]

        # 2.
        ends = s[:, 1] + s[:, 3]
        for end in np.unique(ends):
            line = s[np.abs(ends - end) <= LEVEL / 2]
            line = line[np.argsort(line[:, 0])]
            for run in np.split(line, np.where(np.diff(line[:, 0]) > 2 * TALL[1])[0] + 1) if len(line) else []:
                if len(run) >= ROW:
                    rows.append((len(run), int(np.percentile(run[:, 1], 20)), int(end)))

    # 3.
    sure = [r for r in rows if r[0] >= SURE_ROW]
    if not sure:
        return None
    top, bottom = min(r[1] for r in sure), max(r[2] for r in sure)
    near = [r for r in rows if r[0] > ROW and top - BESIDE < r[1] and r[2] < bottom + BESIDE]
    return min(r[1] for r in near + sure), max(r[2] for r in near + sure)


def _value(parts: list[np.ndarray], small_hp: bool = False) -> tuple[int, int, int, int] | None:
    """The box of the HP (`parts`: its place in several channels, the clearest one counts): large digits and the letters HP, which stand on one line, from the right to the left.
    `small_hp`: the letters are small and to the left of the digits; in front of artwork they are easily missed.

    Flow:
      1. The pieces, darker or lighter than what is around them.
      2. The line on which the digits stand; the curve of the frame and dots of the foil are not on it.
      3. From the rightmost digit to the left, as long as the next piece is near.
      4. Room for the small letters, whose size follows from the digits.
    """
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (STROKE, STROKE))
    best, out = 0.0, None
    for part, operation in ((p, o) for p in parts for o in (cv2.MORPH_BLACKHAT, cv2.MORPH_TOPHAT)):
        padded = cv2.copyMakeBorder(part, STROKE, STROKE, STROKE, STROKE, cv2.BORDER_REPLICATE)
        # 1.
        strength = cv2.morphologyEx(padded, operation, kernel)[STROKE:-STROKE, STROKE:-STROKE]
        ink = strength > max(INK, CLEAR * float(np.percentile(strength, 99.8)))
        # Without long lines: a stripe of the frame may touch the digits.
        lines = cv2.morphologyEx(np.pad(ink, LINE).astype(np.uint8), cv2.MORPH_OPEN, np.ones((1, LINE), np.uint8))[LINE:-LINE, LINE:-LINE]
        _, labels, stats, _ = cv2.connectedComponentsWithStats((ink & (lines == 0)).astype(np.uint8))
        s = stats[1:]
        weight = np.bincount(labels.ravel(), strength.ravel(), len(stats))[1:]

        # 2.
        digit = (s[:, 3] >= DIGITS[0]) & (s[:, 3] <= DIGITS[1]) & (s[:, 2] <= 3 * DIGITS[1]) & (s[:, 1] > 0) & (s[:, 0] > 0)  # stripes of the frame run out of the place
        if not digit.any():
            continue
        ends = s[:, 1] + s[:, 3]
        line = max(ends[digit], key=lambda e: weight[digit & (np.abs(ends - e) <= 3)].sum())
        on = (s[:, 0] > 0) & (np.abs(ends - line) <= 4) & (s[:, 3] >= 7) & (s[:, 3] <= DIGITS[1]) & (s[:, 2] <= 3 * DIGITS[1])

        # 3.
        last = max(np.flatnonzero(on & digit), key=lambda i: s[i, 0] + s[i, 2])
        box = np.array([s[last, 0], s[last, 1], s[last, 0] + s[last, 2], ends[last]])
        first = int(s[last, 0])  # left end of the digits
        total, small = float(weight[last]), 0  # px, width of the small letters HP to the left of the digits
        for i in sorted(np.flatnonzero(on), key=lambda i: -(s[i, 0] + s[i, 2])):
            low = s[i, 3] < DIGITS[0]
            if small and not low or small + s[i, 2] * low > SMALL_HP:
                break  # beyond these letters is only the curve of the frame
            if i != last and box[0] - (s[i, 0] + s[i, 2]) <= GAPS["hp"] and s[i, 0] < box[2]:
                small += int(s[i, 2]) * low
                first = first if low else min(first, int(s[i, 0]))
                box = np.array([min(box[0], s[i, 0]), min(box[1], s[i, 1]), box[2], max(box[3], ends[i])])
                total += float(weight[i])

        # 4.
        if small_hp:
            tall = float(np.median(s[on & digit, 3]))
            box[0] = min(box[0], max(0, first - round(tall * HP_WIDE[tall >= LARGE])))
        if total > best and box[2] - box[0] >= SHORTEST["hp"]:
            best, out = total, box
    if out is None:
        return None
    h, _ = parts[0].shape
    return int(out[0]) - 2 * ROOM, max(0, int(out[1]) - ROOM), int(out[2]) + 2 * ROOM, min(h, int(out[3]) + ROOM)


def _mark(gray: np.ndarray, sharp: bool) -> dict[str, tuple[int, int, int, int]]:
    """Places of the set and the regulation mark on a Sword & Shield card (grey, of SIZE)."""
    if not sharp:
        return MARK["either"]
    x0, x1 = MARK["symbol"]["set"][0], MARK["code"]["regulation"][2]
    lines = np.median(np.abs(cv2.Sobel(gray[slice(*MARK_ROWS), x0 - 3:x1 + 6], cv2.CV_32F, 1, 0)), 0)  # high where a line runs through most rows
    symbol, code = (float(lines[e - MARK_OFF - x0 + 3:e + MARK_OFF + 1 - x0 + 3].max()) for e in (MARK_END["symbol"], MARK_END["code"]))
    lead = (code - symbol) / max(float(lines.max()), 1)
    return MARK["symbol" if lead < MARK_LEAD[0] else "code" if lead > MARK_LEAD[1] else "either"]


def icon_place(era: str, kind: str, name: str) -> tuple[int, int, int, int] | None:
    """Where an era prints an icon (px of SIZE); None if that is not known."""
    if kind not in ("type", "stage", "rule", "team", "delta"):
        return None
    key = "type" if kind == "type" else "Stage" if name.startswith("Stage") else f"{name}-stage" if kind == "stage" and name.startswith("V") else name
    return ICONS.get(era, {}).get(key)


def middle(era: str, kind: str, name: str = "") -> tuple[float, float] | None:
    """Where the middle of what icons.py finds is on a card of the era (px of SIZE); None if that is not known."""
    if (place := icon_place(era, kind, name)) is None:
        return None
    stage = STAGE_OFF.get(era, {}).get("Basic" if name == "Basic" else "Stage", (0, 0))
    dx, dy = {"stage": stage, "type": TYPE_OFF.get(era, (0, 0)), "team": TEAM_OFF}.get(kind, (0, 0))
    return (place[0] + place[2]) / 2 + dx, (place[1] + place[3]) / 2 + dy


def find(card: np.ndarray, era: str, category: str, basic: bool | None = None, full: bool = False, lies: Fit = Fit(), top: Fit | None = None) -> dict[str, Field]:
    """The texts of a card by name. `basic`: a Basic Pokémon, None = not known. `full`: the art covers
    the card, so the attacks start higher. `lies`: from `fit`; `top`: another one for the row with the name, if that is off by itself."""
    places = PLACES.get((era, category), {})
    if basic:
        places = places | BASIC.get(era, {})
    if basic is not False and era not in ("ex", "ex-e"):  # of these the stage is not recognised
        places = {n: p for n, p in places.items() if n != "evolves"}
    if full and category == "Pokemon" and "attacks" in places:
        x0, y0, x1, y1 = places["attacks"]
        places = places | {"attacks": (x0, y0 - HIGHER, x1, y1)}
    if full and era == "evolutions":
        x0, y0, x1, y1 = places["text"]
        places, full = places | {"text": (x0, y0 - 18, x1, y1)}, False  # the small print far below the text is no row next to it
    # The card as if it were cropped like the others.
    h, w = card.shape[:2]
    small = cv2.resize(card, SIZE, interpolation=cv2.INTER_AREA if w > SIZE[0] else cv2.INTER_CUBIC)
    whole = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

    def moved(f: Fit, whole: np.ndarray = whole) -> np.ndarray:
        m = np.array([[f.scale, 0, f.dx], [0, f.scale, f.dy]], np.float32)
        return cv2.warpAffine(whole, m, SIZE, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)

    colors = [cv2.convertScaleAbs(c, alpha=3, beta=-256) for c in cv2.split(cv2.cvtColor(small, cv2.COLOR_BGR2LAB))[1:]] if era in OLD else [small[..., 1]]
    lower, upper = moved(lies), moved(top) if top else None
    if era in ("ex", "ex-e") and category == "Pokemon":
        a, b, c, d = places["stage"]
        dark = cv2.morphologyEx(lower[b:d, a:c], cv2.MORPH_BLACKHAT, np.ones((1, 13), np.uint8)) > INK
        if dark.mean() < LABEL:  # no letters where evolved Pokémon have them
            places = {n: p for n, p in (places | BASIC[era]).items() if n != "evolves"}
    if era == "swsh":
        places = places | _mark(lower, w >= MARK_LEAST)
    out = {}
    for name, (x0, y0, x1, y1) in places.items():
        by, gray = (top, upper) if top and upper is not None and y1 <= UPPER else (lies, lower)
        if name not in WHOLE:
            part = gray[y0:y1, x0:x1]
            if name == "text" and "set" in places:  # the symbol of the set may stand in the corner of the text
                a, b, c, d = places["set"]
                if a < x1 and b < y1 and d > y0:
                    part = part.copy()
                    part[max(0, b - y0):d - y0, a - x0:c - x0] = np.median(part)
            if full and name in ("attacks", "text") and (rows := _rows(part)):
                y0, y1 = max(y0, y0 + rows[0] - 2 * ROOM), min(y1, y0 + rows[1] + 3 * ROOM)  # with the parts of letters below the line
                part = part[y0 - places[name][1]:y1 - places[name][1]]
            box = _narrowed(part, None if name in SCATTERED else GAPS["text"] if name == "evolves" and era in OLD else GAPS.get(name, GAP), inside=name == "text" and era in CUT and not full, dark=(era, name) in DARK, short=name == "text" and not full)  # in the OLD eras two sentences side by side
            if name == "hp":
                # The first sets print it in red, which differs from the card more in colour (Lab a, b) than in brightness. There
                # each channel may miss a letter, so all boxes count; later the clearest one.
                parts = [part] + [moved(by, tint)[y0:y1, x0:x1] for tint in colors]
                found = [b for b in (_value(p, era in SMALL) for p in ([[p] for p in parts] if era in OLD else [parts])) if b]
                if era in OLD:  # sparkles of the foil are shorter; with the end of a long name it is longer
                    found = [b for b in found if OLD_HP <= b[2] - b[0] <= TWO_DIGITS[era] + DIGIT]
                if found:
                    q = np.array(found)
                    box = int(q[:, 0].min()), int(q[:, 1].min()), int(q[:, 2].max()), int(q[:, 3].max())
                if era in OLD and (box is None or box[2] < x1 - x0 - BESIDE_TYPE or not OLD_HP <= box[2] - box[0] <= TWO_DIGITS[era] + DIGIT):  # hardly readable: where two digits usually are
                    box = x1 - x0 - TWO_DIGITS[era], 8, x1 - x0, y1 - y0
                if full and box and era not in OLD and box[2] < x1 - x0 - BESIDE_TYPE:
                    box = *box[:2], x1 - x0, box[3]  # a digit is joined with a line of the artwork
            if name == "name" and category == "Pokemon" and (other := _narrowed(part, GAPS["name"], inside=True)) and (box is None or other[0] < box[0]):
                box = other[0], max(0, min(other[1], other[3] - NAME)), other[2], other[3]  # the first one was the curve of the frame, right of the name
            if box is None:
                continue
            if name == "evolves" and "note" in out:
                x1 = places["note"][0]  # this box takes the right part of the line
                if (box := _narrowed(gray[y0:y1, x0:x1])) is None:
                    continue
            if name in SCATTERED:  # with the energy symbols to the left of the text and the damage to the right
                box = 0, max(0, box[1] - 5), x1 - x0, min(y1 - y0, box[3] + (22 if era in OLD else 5))
            x0, y0, x1, y1 = x0 + box[0], y0 + box[1], x0 + box[2], y0 + box[3]
            if name == "name":  # soft edges and shadows of large letters
                x0, y0, x1, y1 = x0 - ROOM, y0 - ROOM, x1 + ROOM, y1
            if x1 - x0 < SHORTEST.get(name, 0):
                continue
        elif (era, name) in PRINTED:
            box = _narrowed(gray[y0:y1, x0:x1])
            if box is None or min(box[2] - box[0], box[3] - box[1]) < SMALLEST:
                continue
            x0, y0, x1, y1 = x0 + box[0], y0 + box[1], x0 + box[2], y0 + box[3]
        out[name] = Field(name, *by.box((x0, y0, x1, y1)))
    if "evolves" in out and era in PREVIOUS:
        out["previous stage"] = Field("previous stage", *(top if top and PREVIOUS[era][3] <= UPPER + BESIDE else lies).box(PREVIOUS[era]))
    return out
