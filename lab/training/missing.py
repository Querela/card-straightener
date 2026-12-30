"""Which English cards since Scarlet & Violet have no picture in the collection, and what loading them from malie.io takes. Counts with the
lists that lab/collection/malie.py has cached; loads with its pause, one connection, its rules (lab/collection/README.md).

    lab/training/.venv/bin/python lab/training/missing.py [--main ../card-straightener]     # counts only, about 10 s
    lab/training/.venv/bin/python lab/training/missing.py --load                            # about 7 min -> out/collection/malie/
    lab/training/.venv/bin/python lab/training/missing.py --register                        # then: make them known to gallery.py
"""

import argparse
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from gallery import art, cards, pictures

LEFT_OUT = {"svalt", "mealt"}  # the same cards with a stamp or another foil: their art is known
SAME = 0.6  # likeness of two scans of the same art (a photo of it has about 0.3 and more)
LIMIT = 300  # MB that --load may add

# malie's sets that TCGdex names differently
SETS = {"svbsp": "svp", "mebsp": "mep", "rsv10-5": "sv10.5w", "zsv10-5": "sv10.5b", "me5-5": "30th"}


def tcgdex(name: str) -> str:
    """"sv3-5" -> "sv03.5"."""
    m = re.fullmatch(r"(sv|me)(\d+)(?:-(\d))?", name)
    return SETS.get(name) or (f"{m[1]}{int(m[2]):02}" + (f".{m[3]}" if m[3] else "") if m else name)


def missing(folder: Path) -> tuple[dict[str, dict], Counter]:
    """Path of each picture to load -> card; and what the others are."""
    by_number = defaultdict(list)
    for uid, c in cards().items():
        if uid.startswith("data/"):
            by_number[c["set"].lower(), c["number"].lstrip("0")].append(uid)
    have = {u for u, *_ in pictures()}
    arts = {art(u) for u in have}
    out, seen = {}, Counter()
    for file in sorted((folder / "lists").glob("*.json")):
        name = file.name.split(".")[0]
        if name in LEFT_OUT:
            continue
        for c in json.loads(file.read_text()):
            url = c.get("images", {}).get("tcgl", {}).get("png", {}).get("front", "")
            path = url.split("/tcgl/", 1)[-1]
            if not url or path in out:
                continue
            number = str((c.get("collector_number") or {}).get("numeric", "") or "").lstrip("0")
            uids = by_number.get((tcgdex(name), number), [])
            why = "not in TCGdex" if not uids else "no picture of this card" if not have & set(uids) else ""
            if not why:
                seen["picture there"] += 1
                continue
            if uids and art(uids[0]) in arts:
                why = "only another printing has a picture"
            out[path] = {"set": name, "number": number, "name": c["name"], "uids": uids, "why": why}
    return out, seen


def load(paths: list[str]) -> None:
    from fetch import Http, only_one, write
    from malie import BASE, FOLDER, PAUSE

    http, size = Http(BASE, PAUSE), 0.0
    with only_one("lock-malie"):
        for n, path in enumerate(paths, 1):
            if not (FOLDER / path).exists():
                answer = http.get(path)
                if answer.status == 200 and answer.body.startswith(b"\x89PNG"):
                    write(FOLDER / path, answer.body)
                    size += len(answer.body) / 1e6
                elif answer.status != 404:
                    raise SystemExit(f"{path}: HTTP {answer.status}, stopped; start again later")
                if size > LIMIT:
                    raise SystemExit(f"stopped at the limit of {LIMIT} MB")
            if n % 50 == 0:
                print(f"{n} of {len(paths)}, {size:.0f} MB", flush=True)
    print(f"done, {size:.0f} MB")


def register(todo: dict[str, dict], main: Path) -> None:
    """Writes extra.json for gallery.py: [uid, file, art] of the loaded pictures. A card that looks like a known one (picture hash,
    whole card and art window) gets its art: it is a reprint."""
    from gallery import OUT, vectors
    from identity_eval import ART_BOX, art_vectors
    from PIL import Image

    (uids, full), (_, window) = vectors("phash16", "full"), vectors("phash16", "art")
    rows, joined, hashes = [], 0, []
    for path, c in todo.items():
        file = next((f for f in (OUT.parent / "collection" / "malie" / path, main / path) if f.exists()), None)
        if not c["uids"] or not file:
            continue
        with Image.open(file) as im:
            card = Image.new("RGB", im.size, (128, 128, 128))
            card.paste(im, mask=im.getchannel("A") if im.mode == "RGBA" else None)
        w, h = card.size
        views = [card, card.crop(tuple(round(k * n) for k, n in zip(ART_BOX, (w, h, w, h))))]
        hashes.append(art_vectors(views, "phash16"))
        score = (hashes[-1][:1] @ full.T + hashes[-1][1:] @ window.T)[0] / 2
        same = c["why"].startswith("only another") or score.max() >= SAME
        joined += same
        rows.append([c["uids"][0], os.path.relpath(file.resolve(), OUT.parents[1]), art(uids[int(score.argmax())]) if score.max() >= SAME else art(c["uids"][0])])
    (OUT / "extra.json").write_text(json.dumps(rows))
    np.savez(OUT / "extra-phash16.npz", full=np.stack(hashes)[:, 0], art=np.stack(hashes)[:, 1])
    print(f"registered {len(rows)}, {joined} of them with an art that is known")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--main", type=Path, default=Path("../card-straightener"), help="the folder with out/collection/malie")
    p.add_argument("--load", action="store_true")
    p.add_argument("--register", action="store_true", help="add the loaded pictures to the known cards (extra.json)")
    args = p.parse_args()
    folder = args.main / "out" / "collection" / "malie"
    todo, seen = missing(folder)
    there = {k for k in todo if (folder / k).exists()}
    size = [f.stat().st_size for f in (folder / "cards").rglob("*.png")]
    print(dict(seen), "| missing:", len(todo), "already loaded:", len(there), "to load:", len(todo) - len(there))
    table = defaultdict(Counter)
    for k, c in todo.items():
        table[c["set"]][c["why"]] += 1
        table[c["set"]]["already loaded"] += k in there
    for name, row in table.items():
        print(f"  {name:8} {tcgdex(name):8} {dict(row)}")
    each = sum(size) / len(size) / 1e6
    n = len(todo) - len(there)
    print(f"{n} pictures of {each:.2f} MB: {n * each / 1000:.2f} GB, {n * 2 / 60:.0f} min at 2 s each; there: {sum(size) / 1e9:.2f} GB")
    if args.load:
        load([k for k in todo if k not in there])
    if args.register:
        register(todo, folder)
