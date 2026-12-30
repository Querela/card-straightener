"""The known cards for the identity: metadata, art groups, and the image vectors of the grouping project (read only).

    lab/training/.venv/bin/python lab/training/gallery.py      # -> out/training/cards.json, groups.json, drawings.json (about 20 s)
"""

import json
import sqlite3
import sys
from functools import cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "lab" / "collection"), str(ROOT / "lab" / "layouts"), str(ROOT / "lab" / "miror")]
from common import COLLECTION, MANIFEST  # noqa: E402

OUT = ROOT / "out" / "training"


def rules(c: dict) -> list:
    """What a reprint shares in every language: type, HP, and cost and damage of the attacks."""
    return [c.get("types"), c.get("hp"), sorted([sorted(a.get("cost") or []), str(a.get("damage") or "")] for a in c.get("attacks") or []) or None]


def released(s: dict) -> str:
    """The first day a set was sold in any language ("" if unknown)."""
    day = s.get("releaseDate") or ""
    return min(day.values(), default="") if isinstance(day, dict) else day


def build() -> None:
    """The parts of the two large files that are needed here, read piece by piece, as memory is short."""
    cards = {}
    with (COLLECTION / "output" / "cards.jsonl").open() as f:
        for line in f:
            d = json.loads(line)
            if d["_type"] == "card":
                c, s = d["card"], d["set"]
                cards[d["uid"]] = {"number": str(d["localId"]), "set": s["id"], "set_name": s.get("name"), "names": c.get("name") or {},
                                   "total": (s.get("cardCount") or {}).get("official"), "langs": sorted(c.get("name") or {}),
                                   "date": released(s), "category": c["category"], "rules": rules(c), "rarity": c.get("rarity"), "mark": c.get("regulationMark")}
    (OUT / "cards.json").write_text(json.dumps(cards, ensure_ascii=False))
    text = (COLLECTION / "output" / "fuse" / "all" / "groups.json").read_text()
    decoder, at, groups, drawings = json.JSONDecoder(), text.index("[") + 1, {}, {}
    while True:
        while text[at] in ", \n\r\t":
            at += 1
        if text[at] == "]":
            break
        g, at = decoder.raw_decode(text, at)
        if g["level"] == "identity":
            groups |= {m["uid"]: g["id"] for m in g["members"]}
        if g["level"] == "art_reuse":  # the same drawing on different cards, e.g. of another type
            drawings |= {m["uid"]: g["id"] for m in g["members"]}
    (OUT / "groups.json").write_text(json.dumps(groups))
    (OUT / "drawings.json").write_text(json.dumps(drawings))
    print(len(cards), "cards,", len(groups), "in", len(set(groups.values())), "art groups")


@cache
def cards() -> dict[str, dict]:
    return json.loads((OUT / "cards.json").read_text()) | {e["uid"]: e["card"] for e in energies() + chinese()}


@cache
def groups() -> dict[str, str]:
    return json.loads((OUT / "groups.json").read_text()) | {u: a for u, _, a in extra()} | {e["uid"]: e["art"] for e in energies()}  # those of chinese() are alone until link.py finds their art


@cache
def drawings() -> dict[str, str]:
    """Card -> group of cards with the same drawing, only where these are different cards; by the grouping project and link.py."""
    file = OUT / "more-drawings.json"
    return json.loads((OUT / "drawings.json").read_text()) | (json.loads(file.read_text()) if file.exists() else {})


@cache
def extra() -> list[list[str]]:
    """[uid, file, art] of the pictures from malie.io (missing.py --register). The list has the files relative to the project."""
    file = OUT / "extra.json"
    return [[uid, str(ROOT / f), a] for uid, f, a in json.loads(file.read_text())] if file.exists() else []


@cache
def energies() -> list[dict]:
    """Basic energies that TCGdex does not have (energies.py --register): uid, file, card, art. Not used for training."""
    file = OUT / "energies.json"
    return json.loads(file.read_text()) if file.exists() else []


@cache
def chinese() -> list[dict]:
    """Simplified Chinese cards that TCGdex does not have (chinese.py): uid, file (None: no picture), card."""
    file = OUT / "chinese.json"
    return json.loads(file.read_text()) if file.exists() else []


def listed() -> list[str]:
    """The cards of known-cards.npz, in its order: not those of the app on phones, nor the energies from a wiki page."""
    return [u for u in cards() if not u.startswith("wiki") and "/tcgp/" not in u]


def all_hashes(view: str, added: bool = True) -> tuple[list[str], np.ndarray]:
    """`vectors` of the picture hash, with the pictures from malie.io and (`added`) those of the energies TCGdex does not have."""
    uids, v = vectors("phash16", view)
    uids, v = uids + [u for u, *_ in extra()], [v]
    for name in ("extra", *(["energies"] if added and energies() else [])):
        with np.load(OUT / f"{name}-phash16.npz") as z:
            v.append(z[view])
    return uids + [e["uid"] for e in energies() if added], np.concatenate(v)


@cache
def links() -> dict[str, str]:
    """Groups that show the same art as another one (link.py --register): group -> that one."""
    file = OUT / "links.json"
    return json.loads(file.read_text()) if file.exists() else {}


def art(uid: str) -> str:
    """The art group; a card alone is a group of its own."""
    group = groups().get(uid, uid)
    return links().get(group, group)


@cache
def first_seen() -> dict[str, str]:
    """Art -> the day its first card was sold."""
    days: dict[str, str] = {}
    for uid, c in cards().items():
        if day := c.get("date"):
            days[art(uid)] = min(days.get(art(uid), day), day)
    return days


def pictures() -> list[tuple[str, str, str, Path]]:
    """(uid, language, sha1, file) of the small images; Japanese cards with an English image are wrong and left out."""
    db = sqlite3.connect(f"file:{MANIFEST}?mode=ro", uri=True)
    rows = db.execute("SELECT uid, lang, content_sha1, path FROM images WHERE status = 200 AND error IS NULL AND quality = 'low'").fetchall()
    db.close()
    return [(u, lang, sha, COLLECTION / "cache" / "images" / p) for u, lang, sha, p in rows if not (u.startswith("data-asia") and lang == "en")]


def vectors(method: str, view: str) -> tuple[list[str], np.ndarray]:
    """uid per row, and the vectors (length 1)."""
    with np.load(COLLECTION / "cache" / "embeddings" / f"{method}__{view}.npz", allow_pickle=False) as z:
        row = {k: i for i, k in enumerate(z["keys"].tolist())}
        known = [(u, row[sha]) for u, _, sha, _ in pictures() if sha in row]
        return [u for u, _ in known], z["vecs"][[i for _, i in known]]


if __name__ == "__main__":
    build()
