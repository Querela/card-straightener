"""The local TCGdex image collection with its metadata, shared by the experiments in lab/.

The collection is a separate project of the user, linked as data/collection (see README.md), or the folder in
the environment variable CARD_COLLECTION. Only fetch.py writes to it, and only new images.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from card_straightener import borders

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "layouts"
COLLECTION = Path(os.environ.get("CARD_COLLECTION", ROOT / "data" / "collection"))
IMAGES = COLLECTION / "cache" / "images"
MANIFEST = COLLECTION / "cache" / "manifest.sqlite"
W, H = 245, 337  # px of a small image


@dataclass
class Card:
    """A card of the collection with its metadata (`meta`, `set`: as in TCGdex) and its images, if there are any."""

    uid: str  # folder/series/set/number, the key in the collection's manifest
    folder: str  # "data" (mostly western languages) or "data-asia"
    number: str
    set: dict[str, Any]
    meta: dict[str, Any]
    lang: str | None = None  # of the images
    low: Path | None = None  # 245 px wide
    high: Path | None = None  # 600 px wide

    @property
    def series(self) -> str:
        return self.set["serie"]["id"]

    @cached_property
    def name(self) -> str:
        names = self.meta.get("name") or {}
        return names.get("en") or names.get("ja") or next(iter(names.values()), "")

    @property
    def type(self) -> str:
        """Energy type of a Pokémon, else the kind of trainer or energy card."""
        return (self.meta.get("types") or [self.meta.get("trainerType") or self.meta.get("energyType") or "-"])[0]

    @cached_property
    def trainer(self) -> str | None:
        """Whose Pokémon it is, from the English name ("N's Zorua" -> "N")."""
        found = re.match(r"(.+?)['’]s? ", self.name) if self.meta["category"] == "Pokemon" else None
        return found.group(1) if found else None


def cards(images: bool = True) -> list[Card]:
    """All cards, or only those with a small image. Images are looked up in the manifest, as some are stored
    under another set than the card's (galleries, shiny vaults)."""
    db = sqlite3.connect(f"file:{MANIFEST}?mode=ro", uri=True)
    found: dict[str, dict[str, tuple[str, str]]] = defaultdict(dict)
    for uid, quality, lang, path in db.execute("SELECT uid, quality, lang, path FROM images WHERE status = 200 AND error IS NULL"):
        # A card may have several languages: the western or Japanese image first.
        if quality not in found[uid] or lang in ("en", "ja"):
            found[uid][quality] = (lang, path)
    db.close()
    out = []
    with (COLLECTION / "output" / "cards.jsonl").open() as f:
        for line in f:
            d = json.loads(line)
            if d["_type"] != "card" or (images and "low" not in found.get(d["uid"], {})):
                continue
            c = Card(d["uid"], d["folder"], str(d["localId"]), d["set"], d["card"])
            for quality, (lang, path) in found.get(c.uid, {}).items():
                # Some Japanese sets have the id of another English one (SM10 and sm10, neo4): that image shows another card.
                if (c.folder, lang) != ("data-asia", "en"):
                    c.lang = lang
                    setattr(c, quality, IMAGES / path)
            if c.low or not images:
                out.append(c)
    return out


def groups() -> dict[tuple, list[Path]]:
    """(language, series, category, rarity, stage or trainer type) -> images, for the cards with a local image."""
    out = defaultdict(list)
    with (COLLECTION / "output" / "cards.jsonl").open() as f:
        for line in f:
            d = json.loads(line)
            if d["_type"] != "card":
                continue
            c, s = d["card"], d["set"]
            lang = "en" if d["folder"] == "data" else "ja"
            p = COLLECTION / "cache/images" / lang / s["serie"]["id"] / s["id"] / f"{d['localId']}.low.webp"
            if p.exists():
                kind = "basic" if c.get("stage") == "Basic" else c.get("trainerType") or ("evolved" if c.get("stage") else None)
                out[(lang, s["serie"]["id"], c["category"], c.get("rarity"), kind)].append(p)
    return out


def named(sign: str) -> list[Path]:
    """Images of the Pokémon cards whose English name contains `sign`, for layouts that no metadata field names."""
    out = []
    with (COLLECTION / "output" / "cards.jsonl").open() as f:
        for line in f:
            d = json.loads(line)
            if d["_type"] == "card" and d["card"]["category"] == "Pokemon" and sign in d["card"]["name"].get("en", ""):
                out.append(COLLECTION / "cache/images/en" / d["set"]["serie"]["id"] / d["set"]["id"] / f"{d['localId']}.low.webp")
    return [p for p in out if p.exists()]


def load(p: Path) -> np.ndarray:
    im = cv2.imread(str(p), cv2.IMREAD_COLOR)
    return im if im.shape[:2] == (H, W) else cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA)


# Some scans are cut about 14 px (of 600) tighter on every side than others of the same series; measured by the width
# of the border, 9 of 244 px or 4. The series from EX to HeartGold & SoulSilver are all cut like that.
MIXED = {"sm", "bw"}
TIGHT = {"sm1", "sm2", "sm3", "sm4", "sm5", "sm6", "sm7", "smp", "bwp"}  # for cards without a border
TIGHTER = 0.028  # border width, share of the card
LOOSEN = np.array([[0.9529, 0, 13.5 / 600], [0, 0.9696, 13.5 / 825]])  # from the tight to the usual cut, shares of the card


def loosened(card: Card, img: np.ndarray) -> np.ndarray:
    """The card's image with the usual cut, so that the same print is at the same place on all cards of a series.
    What is missing at the edges is continued."""
    if card.series not in MIXED:
        return img
    border = borders.recognise(img)
    if not (border.width < TIGHTER if border and border.kind == "yellow" else card.set["id"] in TIGHT):
        return img
    h, w = img.shape[:2]
    return cv2.warpAffine(img, LOOSEN * [[1, 1, w], [1, 1, h]], (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
