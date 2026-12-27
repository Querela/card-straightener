"""Targeted download of sharp card images (733 x 1024 px, transparent corners) from malie.io. Rules: README.md.

  uv run lab/collection/malie.py lists              # the English card lists (33 files, about 20 MB)
  uv run lab/collection/malie.py cards --dry-run    # what the selection holds and how much space it takes
  uv run lab/collection/malie.py cards              # load it -> out/collection/malie/, stops at the size limit

A selection and never everything: a few cards of each kind of frame and of each new rarity symbol, all trainers'
Pokémon up to a number, and the sets that TCGdex has no images of. Stop with Ctrl-C and start again at any time.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from fetch import OUT, Http, only_one, write

BASE = "https://cdn.malie.io/file/malie-io/tcgl"
FOLDER = OUT / "malie"
PAUSE = 1.5  # s after each file; never less
PER_KIND = 5  # cards of one kind of frame
FULL_ART = 1  # the same for full art, which has hardly any frame
PER_TRAINER = 8
PER_RARITY = 24  # cards of each rarity since Scarlet & Violet whose symbol is not one of the three old ones
OLD_SYMBOLS = {"SOLID_CIRCLE", "SOLID_DIAMOND", "SOLID_STAR", "BLACK_STAR_PROMO", ""}
WHOLE = {"me5-5"}  # 30th Celebration: new, with frames of its own
LIMIT = 2000  # MB in FOLDER at most (user, 2026-12-26)
SIZE = 0.6  # MB of an image, until enough are there to measure


def lists(http: Http) -> dict[str, list[dict]]:
    """The cards of each English set, loaded once."""
    index = FOLDER / "index.json"
    if not index.exists():
        write(index, http.get("export/index.json").body)
    out = {}
    for name, entry in json.loads(index.read_text())["en-US"].items():
        file = FOLDER / "lists" / Path(entry["path"]).name
        if not file.exists():
            answer = http.get(f"export/{entry['path']}")
            if answer.status != 200:
                raise SystemExit(f"{entry['path']}: HTTP {answer.status}, stopped")
            write(file, answer.body)
        out[name] = json.loads(file.read_text())
    return out


def image(card: dict) -> str | None:
    """Path of the card's picture on the server, below BASE."""
    url = card.get("images", {}).get("tcgl", {}).get("png", {}).get("front", "")
    return url.removeprefix(BASE + "/") if url.startswith(BASE + "/") else None


def kind(name: str, card: dict) -> tuple:
    """What decides the look of the frame."""
    rarity = card.get("rarity", {}).get("designation", "")
    plain = rarity in ("COMMON", "UNCOMMON", "RARE", "PROMO", "DOUBLE_RARE", "")
    return (name[:2], card.get("card_type"), card.get("subtype"), tuple(card.get("types") or ()), card.get("stage"),
            tuple(sorted(set(card.get("tags") or ()) - {"TRAINERS_POKEMON", "PLAYABLE_TRAINER"})), "" if plain else rarity)


def selection(sets: dict[str, list[dict]]) -> dict[str, tuple[str, dict]]:
    """Path of each chosen picture -> (why, card). The foil variants of a card share its picture."""
    out: dict[str, tuple[str, dict]] = {}
    kinds, trainers, symbols = defaultdict(dict), defaultdict(dict), defaultdict(dict)
    for name, cards in sets.items():
        for c in cards:
            if not (path := image(c)):
                continue
            if name in WHOLE:
                out.setdefault(path, ("whole set", c))
            if c.get("card_type") == "POKEMON" and ("'s " in c["name"] or "’s " in c["name"]):
                trainers[c["name"].replace("’", "'").split("'s ")[0]][path] = c
            kinds[kind(name, c)][path] = c
            if (symbol := (c.get("rarity") or {}).get("icon", "")) not in OLD_SYMBOLS:
                symbols[symbol][path] = c
    for why, groups in (("trainer", trainers), ("kind", kinds), ("rarity", symbols)):
        for key, paths in groups.items():
            names = sorted(paths)
            most = {"trainer": PER_TRAINER, "rarity": PER_RARITY}.get(why) or (FULL_ART if key[-1] else PER_KIND)
            # Spread over the sets.
            for i in np.unique(np.linspace(0, len(names) - 1, min(most, len(names))).astype(int)):
                out.setdefault(names[i], (why, paths[names[i]]))
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("lists", "cards"))
    p.add_argument("--dry-run", action="store_true", help="only count")
    args = p.parse_args()
    http = Http(BASE, PAUSE)
    with only_one("lock-malie"):
        sets = lists(http)
    every = {path for cards in sets.values() for c in cards if (path := image(c))}
    there = list((FOLDER / "cards").rglob("*.png"))
    size = sum(f.stat().st_size for f in there) / 1e6
    each = size / len(there) if len(there) >= 30 else SIZE
    print(f"{len(sets)} sets, {sum(map(len, sets.values()))} entries, {len(every)} pictures: all would be about {len(every) * each / 1000:.1f} GB ({each:.2f} MB each)")
    if args.what == "lists":
        return

    chosen = selection(sets)
    todo = [path for path in chosen if not (FOLDER / path).exists()]
    print(f"chosen: {len(chosen)} ({dict(Counter(why for why, _ in chosen.values()))}); {len(todo)} to load, about {len(todo) * each:.0f} MB, "
          f"{len(todo) * (PAUSE + 0.5) / 60:.0f} min; {size:.0f} MB there", flush=True)
    if args.dry_run:
        return
    with only_one("lock-malie"):
        for n, path in enumerate(todo, 1):
            if size > LIMIT:
                raise SystemExit(f"stopped at the limit of {LIMIT} MB")
            answer = http.get(path)
            if answer.status == 200 and answer.body.startswith(b"\x89PNG"):
                write(FOLDER / path, answer.body)
                size += len(answer.body) / 1e6
            elif answer.status != 404:
                raise SystemExit(f"{path}: HTTP {answer.status}, stopped; start again later")
            if n % 50 == 0:
                print(f"{n} of {len(todo)}, {size:.0f} MB", flush=True)
    print("done")


if __name__ == "__main__":
    main()
