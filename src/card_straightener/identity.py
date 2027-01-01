"""Which card is it? The exact printing (set, number, language) of a flat card, from a list of known cards.

    identity = identify(card)
    identity.best.card.name        # "Acerola's Mischief"
    json.dumps(identity.record())

Three small networks give the signs, and a list of about 53,700 cards (`Known`) puts them together:

- *Picture:* our own network turns the card into 128 numbers that are alike for cards with the same art. Reprints and
  translations have the same art, so this alone does not tell the printing.
- *Number:* a reader says how well the small print fits to each of the few numbers that are still possible, which works
  on strips that are too blurry to be read freely.
- *Language:* a classifier looks at the name, the text and the lower edge.

The first needs the model `identity`, the other two `print`; without `print` the printing is a guess among the reprints.
A card may be unknown: about a third of the listed ones have no picture, and new sets are missing. So a low likeness is
a hint at a custom card, never a proof. See lab/training/README.md for the measurements.
"""

from __future__ import annotations

import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from . import models

# The networks' inputs.
ART_SIZE = (160, 224)  # w, h
VALUES = 128  # numbers that describe a picture
MEAN, STD = np.array((0.485, 0.456, 0.406), np.float32), np.array((0.229, 0.224, 0.225), np.float32)  # RGB
STRIP = (384, 48)  # w, h
SLOTS = ((0.2183, 0.9585, 0.1000, 0.0149), (0.8300, 0.9566, 0.0984, 0.0159), (0.1610, 0.9497, 0.1866, 0.0254))
"""Where numbers are printed: middle x, y, width, height as shares of the card; the three most common of the reader's six places."""
AROUND = (1.55, 2.1)  # the strips are larger than the number by this
SCALES = (0.92, 1.12)
LETTERS = "0123456789/No.-ABCDEFGHIJKLMOPQRSTUVWXYZ"
LANGUAGES = ("en", "fr", "de", "es", "it", "pt", "ja", "ko", "zh-Hans", "zh-Hant", "th", "id")
LANGUAGE_PARTS = (((0.0, 0.02, 0.75, 0.11), 80), ((0.0, 0.88, 0.75, 0.99), 80), ((0.04, 0.58, 0.96, 0.84), 176))  # x0, y0, x1, y1 and height in px
LANGUAGE_WIDTH = 448  # px
SAME_LANGUAGE = {"pt-br": "pt", "pt-pt": "pt", "es-mx": "es", "zh-cn": "zh-Hans", "zh-tw": "zh-Hant"}  # the list -> the classifier

# How the signs are added up; set on the tune half of our photos (lab/training/identity_tune.py).
ARTS = 5  # most similar arts whose printings are compared
NUMBER_WEIGHT = 0.01  # of the log-likelihood of a number, against the likeness of the picture (0..1)
NUMBER_LEAST = -25.0  # as if a number were not there at all
LANGUAGE_WEIGHT = 0.02  # of the log of the language's probability
LANGUAGE_LEAST = -7.0
NO_PICTURE = 0.45  # likeness that a card without a picture starts with: what a photo reaches with a wrong art
VOTES = 2  # strips that must agree on a number before cards of other names are considered
SENT = 24  # printings in the record; a basic energy has more than a hundred
COMMON = 30  # a number that is on more cards than this says nothing by itself

# What counts as certain.
ALIKE = 0.72  # 95 % of cards that are not in the list stay below it
UNLIKE = 0.60
CLEAR = 0.05  # lead over the next printing
LANGUAGE_SURE = 0.9


# Since Sun & Moon the Korean sets have the codes of the Japanese ones and nearly always their numbers for Pokémon, but TCGdex lists hardly any Korean card.
# Trainers and energies often have others (checked by the user: Premium Power Pro in M1L 082, Japanese 081; Jet Energy in SV8a 187, Japanese 185), so the
# number must be read. Promotional cards are counted separately.
AS_JAPANESE = ("SM", "S", "SV", "M")  # series


def first_day(date: str | dict[str, str] | None) -> str | None:
    """The first day a set was sold: the list has one date, or for Asian sets one per language. 0001-01-01 stands for unknown."""
    days = date.values() if isinstance(date, dict) else [date]
    return min((d for d in days if d and not d.startswith("0001")), default=None)


@dataclass(frozen=True)
class Card:
    """A printing in the list. Its languages share number and set."""

    row: int
    art: int
    number: str
    names: dict[str, str]  # by language
    english: str | None  # name, also of cards that were never printed in English, if the list knows it
    set: dict[str, Any]  # id, name (by language), total, date (see `first_day`), serie, serie_name, asian; and if TCGdex does not have it: source, ending (of the printed number)
    kind: tuple[str, str | None]  # category, kind of trainer or energy
    stage: str | None
    suffix: str | None  # EX, V …
    types: list[str]
    rarity: str | None
    pictures: list[str]  # languages in which TCGdex has a picture
    also: list[str]  # languages the list does not have, but in which the card has the same set and number

    @property
    def id(self) -> str:
        return f"{self.set['id']}-{self.number}"

    def record(self) -> dict[str, Any]:
        s = self.set
        return {"id": self.id, "serie": s["serie"], "set": s["id"], "number": self.number, "total": s["total"], "date": first_day(s["date"]), "asian": s["asian"],
                "names": self.names, "english": self.english, "set_names": s["name"], "serie_names": s["serie_name"], "category": self.kind[0], "kind": self.kind[1],
                "stage": self.stage, "suffix": self.suffix, "types": self.types, "rarity": self.rarity, "pictures": self.pictures, "also": self.also, "source": s.get("source")}


def printed(number: str, total: int | None, set_id: str = "", ending: str | None = None) -> list[str]:
    """How the number may be printed on the card."""
    n = re.sub(r"\s", "", number).upper()
    if ending:  # Simplified Chinese sets: 020/072, 1106/07
        return [f"{n}/{ending}", n]
    if n.isdigit() and set_id.endswith("-P"):  # Asian promotional cards: 232/SV-P
        return [f"{int(n):03}/{set_id.upper()}", f"{int(n):03}"]
    if n.isdigit():
        i = int(n)
        return [f"{i}/{total}", f"{i:03}/{total:03}", f"{i:03}"] if total else [f"{i:03}", str(i)]
    out = [n]
    if m := re.fullmatch(r"(TG|GG|RC|SV|H)(\d+)", n):  # part of a set, with its own count
        counts = {"TG": (30,), "GG": (70,), "RC": (25, 32), "SV": (94, 122), "H": (32,)}[m[1]]
        out += [f"{n}/{m[1]}{total}", *(f"{n}/{m[1]}{t}" for t in counts)]
    return out


class Known:
    """The list of known cards (made by lab/training/export_known.py)."""

    def __init__(self, data: bytes):
        with np.load(io.BytesIO(data)) as z:
            v = z["vectors"].astype(np.float32)
            self.rows = z["rows"]  # picture -> card
            cards = json.loads(z["cards"].tobytes())
        self.vectors = v / np.linalg.norm(v, axis=1, keepdims=True)
        self._tables, self._columns = cards["tables"], cards["columns"]
        self.arts = np.array(self._columns["art"])
        self.pictured = set(self.arts[self.rows].tolist())  # arts with a picture
        self.of_art: dict[int, list[int]] = defaultdict(list)
        self.of_drawing: dict[int, list[int]] = defaultdict(list)  # the same drawing on different cards; 0: on this card only
        for row, (a, d) in enumerate(zip(self._columns["art"], self._columns["drawing"])):
            self.of_art[a].append(row)
            if d:
                self.of_drawing[d].append(row)
        self.by_number: dict[str, list[int]] = defaultdict(list)  # with the total, as without it a number is on many cards
        for row in range(len(self.arts)):
            for text in self.numbers(row):
                if "/" in text:
                    self.by_number[text].append(row)

    def _value(self, column: str, row: int) -> Any:
        return self._tables[column][self._columns[column][row]]

    def numbers(self, row: int) -> list[str]:
        s = self._value("set", row)
        return printed(self._columns["number"][row], s["total"], s["id"], s.get("ending"))

    def english(self, row: int) -> str | None:
        return self._value("english", row)

    def same_drawing(self, row: int) -> list[int]:
        """One printing of each other card (type, HP or attacks differ) with the drawing of this one."""
        asian = self._value("set", row)["asian"]
        rows = sorted(self.of_drawing.get(self._columns["drawing"][row], []), key=lambda r: self._value("set", r)["asian"] == asian)
        return list({int(self.arts[r]): r for r in rows if self.arts[r] != self.arts[row]}.values())  # the last of an art counts

    def may_be(self, row: int, other: int, language: str | None) -> bool:
        """Can `row`, a card without a picture whose English name the list does not know, be a printing of `other` in this language?"""
        return (int(self.arts[row]) not in self.pictured and self.english(row) is None and language in self.languages(row)
                and all(self._value(c, row) == self._value(c, other) for c in ("kind", "types", "stage")))

    def also(self, row: int) -> list[str]:
        """Languages of a printing that the list does not have, but that follow from another one."""
        s, names = self._value("set", row), self._value("names", row) or {}
        return ["ko"] if s["asian"] and s["serie"] in AS_JAPANESE and "ja" in names and "ko" not in names and not s["id"].endswith("-P") else []

    def languages(self, row: int) -> list[str]:
        return [SAME_LANGUAGE.get(x, x) for x in self._value("names", row) or {}] + self.also(row)

    def card(self, row: int) -> Card:
        v = {c: self._value(c, row) for c in self._tables}
        return Card(row, int(self.arts[row]), self._columns["number"][row], v["names"] or {}, v["english"], v["set"], tuple(v["kind"]), v["stage"], v["suffix"],
                    v["types"] or [], v["rarity"], v["pictures"] or [], self.also(row))


@dataclass(frozen=True)
class Match:
    card: Card
    score: float  # all signs together
    likeness: float | None  # of the art, 0..1; None: the list has no picture of it


@dataclass
class Identity:
    matches: list[Match]  # printings, the best first
    similar: list[Match]  # one printing of each of the next arts
    language: str | None  # None: not looked at
    language_share: float  # 0..1
    number: str | None  # as read freely, only if several strips agree
    drawn: list[Card] = field(default_factory=list)  # other cards with the drawing of the best one, e.g. of another type
    sure: dict[str, bool] = field(default_factory=dict)  # art, printing, language
    reasons: list[str] = field(default_factory=list)  # why it may be a card that is not in the list, for people

    @property
    def best(self) -> Match | None:
        return self.matches[0] if self.matches else None

    @property
    def suggestion(self) -> str | None:
        """What the page preselects: "official", "custom", or None if it is not clear."""
        return "custom" if self.reasons else "official" if self.sure.get("art") else None

    def record(self) -> dict[str, Any]:
        def match(m: Match) -> dict[str, Any]:
            return {"card": m.card.record(), "score": round(m.score, 3), "likeness": None if m.likeness is None else round(m.likeness, 3)}

        return {"matches": [match(m) for m in self.matches[:SENT]], "printings": len(self.matches), "drawn": [c.record() for c in self.drawn], "similar": [match(m) for m in self.similar], "language": self.language,
                "language_share": round(self.language_share, 3), "number": self.number, "sure": self.sure, "suggestion": self.suggestion, "reasons": self.reasons}

    def summary(self) -> str:
        """One line for people."""
        if not self.best or not (self.sure.get("art") or self.sure.get("printing")):
            return "not recognised" + (f" (closest: {name_of(self.best.card, self.language)}, {self.best.card.id})" if self.best else "")
        c, unsure = self.best.card, [k for k in ("printing", "language") if not self.sure.get(k)]
        return f"{name_of(c, self.language)}, {c.id}, {self.language or 'unknown language'}" + (f" (uncertain: {', '.join(unsure)})" if unsure else "")


def name_of(card: Card, language: str | None) -> str:
    """In this language, else in English, else in any."""
    names = {SAME_LANGUAGE.get(k, k): v for k, v in card.names.items()}
    return names.get(language or "en") or card.english or next(iter(names.values()), card.id)


# ---------------------------------------------------------------------------- the networks' inputs

def _standard(rgb: np.ndarray) -> np.ndarray:
    return ((rgb.astype(np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1)[None]


def _resize(img: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    smaller = size[0] * size[1] < img.shape[0] * img.shape[1]
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA if smaller else cv2.INTER_CUBIC)


def art_input(card: np.ndarray) -> np.ndarray:
    return _standard(_resize(card, ART_SIZE)[..., ::-1])


def number_input(card: np.ndarray) -> np.ndarray:
    """Grey strips around the places of the number (n, 1, 48, 384), 0..1; the rest of a strip is grey, what is outside the card black."""
    grey = cv2.cvtColor(card, cv2.COLOR_BGR2GRAY)
    h, w = grey.shape
    out = np.full((len(SLOTS) * len(SCALES), 1, STRIP[1], STRIP[0]), 0.5, np.float32)
    for i, ((cx, cy, sw, sh), scale) in enumerate((s, f) for s in SLOTS for f in SCALES):
        bw, bh = sw * w * AROUND[0] * scale, sh * h * AROUND[1] * scale
        x0, y0, x1, y1 = (int(v) for v in (cx * w - bw / 2, cy * h - bh / 2, cx * w + bw / 2, cy * h + bh / 2))
        x1, y1 = max(x1, x0 + 1), max(y1, y0 + 1)
        strip = np.zeros((y1 - y0, x1 - x0), np.uint8)
        inside = grey[max(y0, 0):y1, max(x0, 0):x1]
        strip[max(-y0, 0):, max(-x0, 0):][:inside.shape[0], :inside.shape[1]] = inside
        width = min(STRIP[0], max(16, int(strip.shape[1] * STRIP[1] / strip.shape[0])))
        out[i, 0, :, :width] = _resize(strip, (width, STRIP[1])).astype(np.float32) / 255
    return out


def language_input(card: np.ndarray) -> np.ndarray:
    """Name, lower edge and text, below each other."""
    h, w = card.shape[:2]
    parts = [_resize(card[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)], (LANGUAGE_WIDTH, height)) for (x0, y0, x1, y1), height in LANGUAGE_PARTS]
    return _standard(np.vstack(parts)[..., ::-1])


# ---------------------------------------------------------------------------- reading the number

def _log_softmax(x: np.ndarray) -> np.ndarray:
    x = x - x.max(-1, keepdims=True)
    return x - np.log(np.exp(x).sum(-1, keepdims=True))


def read_freely(letters: np.ndarray) -> Counter[str]:
    """What the strips say, and how many of them. `letters`: the reader's output (strips, steps, 1 + letters), 0 is "no letter"."""
    out: Counter[str] = Counter()
    for best in letters.argmax(-1):
        keep = (best != 0) & (best != np.concatenate([[0], best[:-1]]))
        out["".join(LETTERS[k - 1] for k in best[keep])] += 1
    return out


def fit(letters: np.ndarray, texts: list[str]) -> np.ndarray:
    """How well the strips show each text: log-likelihood on the best strip (CTC, all texts and strips at once)."""
    if not texts:
        return np.zeros(0)
    logs = _log_softmax(letters.astype(np.float64))  # strips, steps, letters
    # Each text as its letters with "no letter" before, between and after them. Shorter ones are filled up at the end.
    longest = 2 * max(map(len, texts)) + 1
    states, last = np.zeros((len(texts), longest), int), np.array([2 * len(t) for t in texts])
    for i, t in enumerate(texts):
        states[i, 1:2 * len(t):2] = [LETTERS.index(c) + 1 for c in t]
    # A letter may follow the one before it directly, unless it is the same.
    skip = np.zeros_like(states, bool)
    skip[:, 3::2] = states[:, 3::2] != states[:, 1:-2:2]
    p = logs[:, :, states]  # strips, steps, texts, states
    a = np.full((len(letters), len(texts), longest), -np.inf)
    a[..., :2] = p[:, 0, :, :2]
    for step in range(1, letters.shape[1]):
        one = np.concatenate([np.full_like(a[..., :1], -np.inf), a[..., :-1]], -1)
        two = np.where(skip, np.concatenate([np.full_like(a[..., :2], -np.inf), a[..., :-2]], -1), -np.inf)
        a = np.logaddexp(np.logaddexp(a, one), two) + p[:, step]
    rows = np.arange(len(texts))
    return np.logaddexp(a[:, rows, last], a[:, rows, last - 1]).max(0)


# ---------------------------------------------------------------------------- putting it together

def decide(known: Known, vector: np.ndarray, letters: np.ndarray | None = None, languages: np.ndarray | None = None) -> Identity:
    """The networks' outputs -> the card.

    Flow:
      1. How alike the known pictures are; the best ones give the arts whose printings are compared.
      2. The language, and how well the strips show each number that is possible.
         A number that was read freely also brings in cards without a picture.
      3. The mark of each printing.
      4. What is certain, and what speaks for a card that is not in the list.
    """
    # 1. The arts.
    v = vector.reshape(-1)
    likeness = known.vectors @ (v / max(float(np.linalg.norm(v)), 1e-9))
    arts: dict[int, float] = {}
    for i in np.argsort(-likeness)[:200]:
        arts.setdefault(int(known.arts[known.rows[i]]), float(likeness[i]))
        if len(arts) == ARTS:
            break
    rows = {row: s for a, s in arts.items() for row in known.of_art[a]}  # card -> likeness of its art
    same = {row: a for a in arts for row in known.of_art[a]}  # card -> the art it is listed with

    # 2. Language and number.
    share = np.exp(_log_softmax(languages.reshape(-1).astype(np.float64))) if languages is not None else None
    logs = dict(zip(LANGUAGES, np.maximum(np.log(np.maximum(share, 1e-9)), LANGUAGE_LEAST))) if share is not None else {}
    spoken = LANGUAGES[int(share.argmax())] if share is not None and share.max() >= LANGUAGE_SURE else None
    read = read_freely(letters) if letters is not None else Counter()
    agreed = [t for t, votes in read.most_common() if votes >= VOTES and len(known.by_number.get(t, ())) in range(1, COMMON + 1)]
    names = {known.english(known.of_art[a][0]): a for a in reversed(arts) if known.english(known.of_art[a][0])}
    for t in read:
        for row in known.by_number.get(t, ()):
            if row in rows:
                continue
            if (a := names.get(known.english(row))) is not None:  # number and name fit: a reprint that is not linked, or has no picture
                rows[row], same[row] = arts[a], a
            elif t in agreed and (a := next((a for a in arts if known.may_be(row, known.of_art[a][0], spoken)), None)) is not None:
                rows[row], same[row] = arts[a], a  # the list cannot translate its name, but all else fits
            elif t in agreed and int(known.arts[row]) not in known.pictured:
                rows[row], same[row] = NO_PICTURE, int(known.arts[row])
    texts = sorted({t for row in rows for t in known.numbers(row) if t and set(t) <= set(LETTERS)})
    fits = dict(zip(texts, fit(letters, texts).tolist())) if letters is not None else {}

    # 3. The printings.
    def mark(row: int) -> float:
        out = rows[row]
        if letters is not None:
            out += NUMBER_WEIGHT * max(NUMBER_LEAST, max(fits.get(t, NUMBER_LEAST) for t in known.numbers(row)))
        if logs:
            out += LANGUAGE_WEIGHT * max((logs.get(x, LANGUAGE_LEAST) for x in known.languages(row)), default=LANGUAGE_LEAST)
        return out

    marks = {row: mark(row) for row in rows}
    order = sorted(rows, key=lambda r: -marks[r])
    if not order:
        return Identity([], [], None, 0.0, None)
    first = same[order[0]]
    matches = [Match(known.card(r), marks[r], arts.get(same[r])) for r in order if same[r] == first]
    others: dict[int, Match] = {}
    for r in order:
        if same[r] != first:
            others.setdefault(same[r], Match(known.card(r), marks[r], arts.get(same[r])))

    # 4. Certainty.
    language, held = (LANGUAGES[int(share.argmax())], float(share.max())) if share is not None else (None, 0.0)
    best, seen = matches[0], agreed[0] if agreed else None
    fits_number = bool(fits) and any(t in read for t in known.numbers(best.card.row))
    listed = language in known.languages(best.card.row) and (fits_number or language not in best.card.also)
    lead = best.score - marks[order[1]] if len(order) > 1 else 1.0
    alike = best.likeness is not None and best.likeness >= ALIKE
    # Another number that is on a card in this language: perhaps a printing without a picture.
    other_number = bool(seen) and not fits_number and any(language in known.languages(r) for r in known.by_number[seen or ""])
    sure = {"art": alike or best.likeness is not None and best.likeness >= UNLIKE and fits_number,
            "printing": bool((alike or fits_number) and listed and lead >= CLEAR and not other_number), "language": held >= LANGUAGE_SURE}
    reasons = []
    if not sure["art"] and not fits_number:  # a number alone may be misread, so it is no reason by itself
        if best.likeness is None or best.likeness < UNLIKE:
            reasons.append("no known card looks like it")
        if seen:
            other = known.card(known.by_number[seen][0])
            reasons.append(f"the number {seen} belongs to another card, such as {name_of(other, language)} ({other.id})")
    return Identity(matches, list(others.values()), language, held, seen, [known.card(r) for r in known.same_drawing(best.card.row)], sure, reasons)


@cache
def _known(path: Path, changed: int) -> Known:  # unused (2026-12-29, plan 44): `changed` only makes the cache read a renewed file again
    return Known(path.read_bytes())


def known_cards() -> Known:
    path = models.model_path("identity", 1)
    return _known(path, path.stat().st_mtime_ns)


def available() -> bool:
    return models.available("identity")


def by_picture(card: np.ndarray) -> Match | None:
    """The most alike known card of a flat card (BGR), by the picture alone and whichever way up it is, about 0.05 s. For the
    hint of `extract` (pipeline.note_known); which printing it is stays open. Needs the model `identity`."""
    both = [decide(known_cards(), models.run("identity", 0, art_input(c))).best for c in (card, np.ascontiguousarray(card[::-1, ::-1]))]
    return max((m for m in both if m is not None and m.likeness is not None), key=lambda m: m.likeness or 0.0, default=None)


def identify(card: np.ndarray) -> Identity:
    """Which card a flat card (BGR) is, about 0.1 s. Needs the model `identity`; `print` makes it exact."""
    vector, letters, languages = models.run("identity", 0, art_input(card)), None, None
    if models.available("print"):
        try:
            letters, languages = models.run("print", 0, number_input(card)), models.run("print", 1, language_input(card))
        except models.ModelFailed:
            letters = languages = None
    return decide(known_cards(), vector, letters, languages)
