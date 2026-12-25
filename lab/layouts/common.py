"""Shared by the layout experiments of plan 30: the local TCGdex image collection with its metadata.

The collection is a separate project of the user (read only here): ~/privat/pkmn/cards-database-grouper,
or the folder in the environment variable CARD_COLLECTION.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "layouts"
COLLECTION = Path(os.environ.get("CARD_COLLECTION", Path.home() / "privat/pkmn/cards-database-grouper"))
W, H = 245, 337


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
