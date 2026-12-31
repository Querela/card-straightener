"""Which energy cards are missing in our data? Compares the special energies linked on a saved wiki page with the metadata and the
pictures, and lists the basic energies per set.

    lab/training/.venv/bin/python lab/training/energies.py "data/collection/extra-data/webpages/bulbapedia/Energy card (TCG) … .htm"
    lab/training/.venv/bin/python lab/training/energies.py --register data/collection/extra-data/webpages/bulbapedia   # basic energies we lack -> out/training/energies.json

The pages are saved by hand: the site does not let programs in. The pictures stay on this computer.
"""

import argparse
import json
import re
import urllib.parse
from collections import defaultdict
from pathlib import Path

import numpy as np
from gallery import OUT, all_hashes, art, cards, extra, pictures

TYPES = ("grass", "fire", "water", "lightning", "psychic", "fighting", "darkness", "metal", "fairy")
SAME = 0.9  # so alike in the picture hash that it is the same art (Brilliant Stars and Crown Zenith: 0.90-0.95, next lower 0.84)


def key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def known() -> tuple[dict, set]:
    """(set name, number) -> uids, and all set names, both as `key`."""
    by, names = defaultdict(list), set()
    for uid, c in cards().items():
        name = c["set_name"]
        name = name.get("en") if isinstance(name, dict) else name
        if name:
            by[key(name), c["number"].lstrip("0").lower()].append(uid)
            names.add(key(name))
    return by, names


def register(folder: Path) -> None:
    """Flow: largest copy of each picture in the saved pages of the nine types -> set and number from its file name -> a card that
    TCGdex has with a picture only checks the picture hash, any other becomes a card of its own (energies.json, energies-phash16.npz)."""
    from identity_eval import ART_BOX, art_vectors
    from PIL import Image

    (OUT / "energies.json").unlink(missing_ok=True)  # made anew: the ones of the last time must not count as known
    (by, _), seen = known(), {u for u, *_ in pictures()} | {u for u, *_ in extra()}
    (uids, full), (_, window) = all_hashes("full", added=False), all_hashes("art", added=False)
    # 1. the largest copy of each picture; files are named like 400px-FireEnergyFusionStrike284_GOs1.jpg
    best: dict[str, tuple[int, Path]] = {}
    for f in folder.glob("Basic * Energy (TCG)*_files/*.jpg"):
        m = re.match(r"(?:\d+px-)?((?:Basic)?[A-Z][a-z]+Energy.*?)(?:_[\w-]{4})?\.jpg$", f.name)
        if m and "_back_" not in m[1]:
            with Image.open(f) as im:
                best[m[1]] = max(best.get(m[1], (0, f)), (im.width, f))
    # 2. known card or a new one
    rows, hashes, right, checked = [], [], 0, 0
    for name, (_, file) in sorted(best.items()):
        m = re.match(r"(?:Basic)?([A-Z][a-z]+)Energy(.*?)(\d*)$", name)
        place, number = m[2].removeprefix("EX"), m[3]
        place = {"SVEEnergy": "sve", "MEEEnergy": "mee", "Expedition": "Expedition Base Set"}.get(place, place)
        if not number and place == "SunMoon" or (place.startswith("207") and number == "151"):
            continue  # sm1 and sv03.5 have them, but these file names have no number at the end
        hit = [u for u in by.get((key(place), number), []) if u in seen] if number else []
        hit = hit or [u for u in (f"data/{place[:2]}/{place}/{number.zfill(3)}", f"data/{place[:2]}/{place}/{number}") if u in seen]
        with Image.open(file) as im:
            card = im.convert("RGB")
        w, h = card.size
        v = art_vectors([card, card.crop(tuple(round(k * n) for k, n in zip(ART_BOX, (w, h, w, h))))], "phash16")
        score = (v[:1] @ full.T + v[1:] @ window.T)[0] / 2
        near = uids[int(score.argmax())]
        if hit:
            checked += 1
            right += near in hit
            if near not in hit:
                print(f"  {name}: listed as {hit}, looks like {near} ({score.max():.2f})")
            continue
        print(f"  new: {name} (nearest known: {near}, {score.max():.2f})")
        rows.append({"uid": f"wiki/{name}", "art": art(near) if score.max() >= SAME else f"wiki/{name}", "file": str(file.resolve()),
                     "card": {"number": number, "set": f"wiki-{key(place)}", "set_name": re.sub(r"(?<=[a-z])(?=[A-Z])", " ", place), "names": {"en": f"Basic {m[1]} Energy"},
                              "total": None, "langs": ["en"], "category": "Energy", "rarity": None, "mark": None}})
        hashes.append(v)
    (OUT / "energies.json").write_text(json.dumps(rows))
    np.savez(OUT / "energies-phash16.npz", full=np.stack(hashes)[:, 0], art=np.stack(hashes)[:, 1])
    print(f"{len(best)} pictures: {checked} known cards, {right} of them found again by the picture hash; {len(rows)} new")


def compare(file: Path) -> None:
    page = file.read_text(encoding="utf8")
    (by, names), seen = known(), {u for u, *_ in pictures()} | {u for u, *_ in extra()}
    links = sorted({urllib.parse.unquote(m).replace("_", " ") for m in re.findall(r'wiki/([^"#]*_\([^"]*_[A-Z]*\d+[a-z]?\))"', page)})
    ok, problems = 0, []
    for link in links:
        m = re.match(r"(.*) \((.*) ([A-Z]*\d+[a-z]?)\)$", link)
        if not m or "Energy" not in m[1]:
            continue
        sets = [k for k in (key(m[2]), key(m[2].removeprefix("EX "))) if k in names]
        hit = by.get((sets[0], m[3].lstrip("0").lower())) if sets else None
        if hit and seen & set(hit):
            ok += 1
        else:
            problems.append(f"{'no picture' if hit else 'card missing' if sets else 'set unknown'}: {link}")
    print(f"special energies on the page: {ok} with picture, {len(problems)} not", *problems, sep="\n  ")
    basic = defaultdict(list)
    for uid, c in cards().items():
        name = (c["names"].get("en") or "").lower().replace("basic ", "")
        if c["category"] == "Energy" and name.split(" ")[0] in TYPES and name.endswith("energy") and len(name.split()) == 2:
            basic[c["set"]].append(uid)
    print("basic energies per set (cards, with picture):")
    print(", ".join(f"{s} {len(u)}/{len(seen & set(u))}" for s, u in basic.items()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("page", type=Path)
    p.add_argument("--register", action="store_true", help="`page` is the folder with the saved pages of the basic energies")
    a = p.parse_args()
    register(a.page) if a.register else compare(a.page)
