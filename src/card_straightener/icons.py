"""Printed icons of a flat Pokémon card: energy type, stage, rule mark (V, ex, GX …), portrait of the trainer, badges
(TAG TEAM, Delta Species …) and the 1st edition stamp.

    found = find(card)              # {"type": Icon("Fire", …), "stage": Icon("BASIC", …)}

Each kind of icon sits at a fixed place. `icons.npz` holds its known drawings as average edge maps (0 = not
compared), made by lab/icons from the user's collection of card images, and no pictures. The place on the card
is compared with all of them; an answer needs a good agreement and a lead over the second best.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cv2
import numpy as np

from .stamps import edge_map

DATA = Path(__file__).with_name("icons.npz")
SIZE = (245, 337)  # width, height at which cards are compared
PLAIN = 30.0  # variance of the edges below which a place is too plain to compare
NOTHING = "-"  # name of the templates of cards without an icon at that place
TINT = 0.01  # agreement lost per step (0..255, Lab a and b) of a wrong colour …
NEAR = 10.0  # … beyond this
TWINS = ("Stage 1", "Stage 2")  # their labels differ in one digit, so only its pixels decide between them
AT = 2.0  # px of SIZE that an icon may be off its known place …
NEARBY = 6.0  # px of SIZE around its known places, in which a type is looked for
LESS = 0.06  # … to need this much less agreement, and a third of it less lead
CLEAR = 0.85  # agreement from which a lead of …
LEAST = 0.02  # … this is enough
DIGIT = 0.4  # from how clearly, 1 = exactly like one of the two drawings; below, the answer is EITHER
EITHER = "Stage 1 or 2"


@dataclass(frozen=True)
class Icon:
    name: str
    x: float  # left, top, width, height as shares of the card
    y: float
    w: float
    h: float
    score: float  # agreement, up to 1


@dataclass(frozen=True)
class Kind:
    """One kind of icon: where to look, and from which agreement and lead an answer counts."""

    region: tuple[int, int, int, int]  # x, y, width, height, px of SIZE
    sure: float
    lead: float
    tinted: bool = False  # the colour counts as well
    second: tuple[int, int, int, int] | None = None  # another region, on trainer cards


KINDS = {
    "type": Kind((196, 2, 49, 40), 0.7, 0.05, tinted=True),
    "stage": Kind((0, 0, 78, 44), 0.7, 0.05),
    "rule": Kind((101, 280, 144, 57), 0.6, 0.05),
    "trainer": Kind((185, 128, 60, 66), 0.6, 0.05),
    "leader": Kind((160, 280, 85, 57), 0.6, 0.05),
    "team": Kind((14, 24, 88, 32), 0.6, 0.0),
    "badge": Kind((157, 28, 88, 54), 0.6, 0.05),
    "edition": Kind((4, 172, 40, 40), 0.6, 0.0, second=(32, 294, 40, 38)),
    "delta": Kind((102, 8, 60, 22), 0.6, 0.0),
}
ALL = (*KINDS, "rarity", "bar", "kind")  # with what rarity.py and bars.py find


class Matcher:
    """Compares templates of one size (n x h x w edge maps, 0 = not compared) with every place of a region, as
    one matrix product; one by one it took 30 times as long."""

    def __init__(self, templates: np.ndarray):
        self.shape = templates.shape[1:]
        t = templates.reshape(len(templates), -1).astype(np.float32)
        self.mask = (t > 0).astype(np.float32)
        self.count = self.mask.sum(1, keepdims=True)
        self.centred = (t - (t * self.mask).sum(1, keepdims=True) / self.count) * self.mask
        self.power = (self.centred ** 2).sum(1, keepdims=True)

    def scores(self, region: np.ndarray) -> np.ndarray:
        """Correlation (-1..1), template x row x column of the place."""
        w = np.lib.stride_tricks.sliding_window_view(region.astype(np.float32), self.shape)
        windows = w.reshape(-1, self.mask.shape[1])
        variance = self.mask @ (windows * windows).T - (self.mask @ windows.T) ** 2 / self.count
        r = self.centred @ windows.T / np.sqrt(np.maximum(variance, self.count * PLAIN) * self.power)
        return r.reshape(len(r), *w.shape[:2])


@dataclass(frozen=True)
class Known:
    names: list[str]
    templates: np.ndarray
    tints: np.ndarray  # Lab a and b of the icon
    matcher: Matcher


@cache
def known(kind: str, era: str | None = None) -> Known | None:
    """The templates of a kind; with an era (as in fields.py) only those printed in it, if there are any."""
    with np.load(DATA) as d:
        if f"{kind}-names" not in d:
            return None
        names, eras = [str(n) for n in d[f"{kind}-names"]], [str(e).split() for e in d[f"{kind}-eras"]]
        era = era and era.removesuffix("-e")
        rows = [i for i, e in enumerate(eras) if era in e or not e]
        if era is None:
            rows = list(range(len(names)))
        if all(names[i] == NOTHING for i in rows):
            return None  # not printed in this era
        t = d[f"{kind}-edges"][rows].astype(np.float32)
        return Known([names[i] for i in rows], t, d[f"{kind}-tints"][rows].astype(np.float32), Matcher(t))


def digit(k: Known, best: int, window: np.ndarray) -> tuple[str, float]:
    """Which of the TWINS is in `window` (the place of the template `best`), and how clearly (0..about 1)."""
    name = k.names[best]
    other = TWINS[1 - TWINS.index(name)]
    twins = k.templates[[n == other for n in k.names]]
    if not len(twins):
        return name, 0.0
    this = k.templates[best]
    both = (this > 0) & (twins > 0)
    apart = np.abs(twins - this) * both
    count = both.sum((1, 2))
    votes = []
    # The three drawings most like this one: the same print with the other digit.
    for i in np.where(count > 60, apart.sum((1, 2)) / np.maximum(count, 1), np.inf).argsort()[:3]:
        m = apart[i] > 8
        if m.sum() >= 6:
            step = this[m] - twins[i][m]  # from the middle of both drawings towards this one: +1, the other: -1
            votes.append(2 * float((step * (window[m] - (this[m] + twins[i][m]) / 2)).sum() / (step * step).sum()))
    vote = float(np.mean(votes)) if votes else 0.0
    return (name, vote) if vote >= 0 else (other, -vote)


def compare(kind: str, k: Known, edges: np.ndarray, lab: np.ndarray | None,
            nearby: list[tuple[float, float]] | None = None) -> tuple[str, float, float, tuple[int, int]]:
    """(best name, its agreement, lead over the best other name, place in the region) in the kind's region. `nearby`: only near these
    places of the middle (px in the region); elsewhere the frame may look like an icon."""
    scores = k.matcher.scores(edges)
    if nearby:
        rows, columns = np.ogrid[:scores.shape[1], :scores.shape[2]]
        near = np.any([np.maximum(abs(columns + k.templates.shape[2] / 2 - x), abs(rows + k.templates.shape[1] / 2 - y)) <= NEARBY for x, y in nearby], axis=0)
        if near.any():
            scores = np.where(near, scores, -1)
    flat = scores.reshape(len(scores), -1)
    at, best = flat.argmax(1), flat.max(1)
    h, w = k.templates.shape[1:]
    if KINDS[kind].tinted and lab is not None:
        # The mean colour of the template's middle at its best place.
        total = cv2.integral(lab[..., 1:].astype(np.float32))
        y, x = np.divmod(at, scores.shape[2])
        y0, y1, x0, x1 = y + h // 4, y + h - h // 4, x + w // 4, x + w - w // 4
        tint = (total[y1, x1] - total[y0, x1] - total[y1, x0] + total[y0, x0]) / ((h - 2 * (h // 4)) * (w - 2 * (w // 4)))
        best = best - TINT * np.maximum(np.abs(tint - k.tints).max(1) - NEAR, 0)
    i = int(best.argmax())
    name = k.names[i]
    row, column = divmod(int(at[i]), scores.shape[2])
    same = (*TWINS, EITHER) if name in (*TWINS, EITHER) else (name,)
    others = best[[n not in same for n in k.names]]
    lead = float(best[i] - others.max()) if len(others) else 1.0
    if name in TWINS:
        name, clear = digit(k, i, edges[row:row + h, column:column + w].astype(np.float32))
        name = name if clear >= DIGIT else EITHER
    return name, float(best[i]), lead, (column, row)


def enough(kind: Kind, score: float, lead: float, less: float = 0.0) -> bool:
    """Is an answer sure enough? `less`: how much less agreement is needed."""
    return score >= kind.sure - less and lead >= (min(kind.lead, LEAST) if score >= CLEAR - less else kind.lead - less / 3)


def find(card: np.ndarray, era: str | None = None, places: dict[str, list[tuple[float, float]]] | None = None) -> dict[str, Icon]:
    """The icons that are surely there, by kind. `era`: compares only with its drawings. `places`: where the middle of a kind may be, as shares of the card;
    one that is found right there may be a little less clear."""
    small = cv2.resize(card, SIZE, interpolation=cv2.INTER_AREA if card.shape[1] > SIZE[0] else cv2.INTER_CUBIC)
    edges, lab = edge_map(small), cv2.cvtColor(small, cv2.COLOR_BGR2LAB)
    out = {}
    for name, kind in KINDS.items():
        if (k := known(name, era)) is None:
            continue
        tries = []
        for x, y, w, h in filter(None, (kind.region, kind.second)):
            part = np.s_[y:y + h, x:x + w]
            only = [(a * SIZE[0] - x, b * SIZE[1] - y) for a, b in (places or {}).get(name, [])] if kind.tinted else None
            tries.append((compare(name, k, edges[part], lab[part], only), x, y))
        (found, score, lead, (dx, dy)), x, y = max(tries, key=lambda t: t[0][1])
        th, tw = k.templates.shape[1:]
        middle = ((x + dx + tw / 2) / SIZE[0], (y + dy + th / 2) / SIZE[1])
        there = any(max(abs(a - b) * s for a, b, s in zip(middle, at, SIZE)) <= AT for at in (places or {}).get(name, []))
        less = LESS if there else 0.0
        if found != NOTHING and enough(kind, score, lead, less):
            # The compared pixels of the template, not its whole rectangle.
            m = k.templates[[i for i, n in enumerate(k.names) if n == found or (found == EITHER and n in TWINS)]].max(0) > 0
            bx, by, bw, bh = cv2.boundingRect(m.astype(np.uint8))
            out[name] = Icon(found, (x + dx + bx) / SIZE[0], (y + dy + by) / SIZE[1], bw / SIZE[0], bh / SIZE[1], score)
    return out
