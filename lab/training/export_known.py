"""The list of known cards for card info: their vectors, art groups, names and numbers in one file (`known-cards.npz`).

    lab/training/.venv/bin/python lab/training/export_known.py      # after export_identity.py; about 10 s

Only what TCGdex and malie.io have: not the pictures of basic energies that the user saved from a wiki, and no pictures at all.
The vectors come from the training (art_train.py, 32 bits); with the 8-bit network of the page they find the same cards (export_identity.py).
"""

import json
import zipfile
from collections import Counter, defaultdict

import numpy as np
from art_train import cards as pictured, load_index
from export_identity import MODELS
from gallery import COLLECTION, art, cards, chinese, drawings, extra, listed, pictures


ENOUGH = 0.85  # likeness


def english_names() -> dict[str, str]:
    """Name in another language -> the English one that cards of the same art have most often."""
    english, found = {}, defaultdict(Counter)
    for uid, c in cards().items():
        if name := c["names"].get("en"):
            english.setdefault(art(uid), name)
    for uid, c in cards().items():
        for lang, name in c["names"].items():
            if lang != "en" and art(uid) in english:
                found[name][english[art(uid)]] += 1
    return {name: n.most_common(1)[0][0] for name, n in found.items()}


def main() -> None:
    items, v = pictured(), load_index()
    paper = [i for i, (u, _) in enumerate(items) if "/tcgp/" not in u]
    items, v = [items[i] for i in paper], v[paper]
    # A Chinese scan that looks like another picture of its art adds nothing but size.
    others, extra_ones = defaultdict(list), []
    for i, (u, _) in enumerate(items):
        if u.startswith("tcgmikmoe") and others[art(u)] and (v[others[art(u)]] @ v[i]).max() >= ENOUGH:
            extra_ones.append(i)
        else:
            others[art(u)].append(i)
    kept = sorted(set(range(len(items))) - set(extra_ones))
    items, v = [items[i] for i in kept], v[kept]
    v = np.round(v / np.abs(v).max() * 127).astype(np.int8)
    shown = defaultdict(set)
    english = english_names()
    ours = {u for u, *_ in extra()}
    for uid, lang, *_ in pictures():
        shown[uid].add(lang)
    # 1. Every card: a row of numbers into tables of what repeats.
    tables: dict[str, dict[str, int]] = {k: {"null": 0} for k in ("set", "names", "english", "kind", "stage", "suffix", "rarity", "types", "pictures")}
    columns: dict[str, list] = defaultdict(list)

    def add(column: str, value) -> None:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        columns[column].append(tables[column].setdefault(text, len(tables[column])))

    arts: dict[str, int] = {}
    drawn: dict[str, int] = {}
    uids = {}

    def place(uid: str, number: str) -> None:
        columns["number"].append(number)
        columns["drawing"].append(0 if uid not in drawings() else drawn.setdefault(drawings()[uid], len(drawn) + 1))  # 0: on this card only
        columns["art"].append(arts.setdefault(art(uid), len(arts)))

    with (COLLECTION / "output" / "cards.jsonl").open() as f:
        for line in f:
            d = json.loads(line)
            if d["_type"] != "card" or d["uid"] in uids or "/tcgp/" in d["uid"]:  # tcgp: only in the app, not on paper
                continue
            c, s, uid = d["card"], d["set"], d["uid"]
            uids[uid] = len(uids)
            serie = s["serie"]
            add("set", {"id": s["id"], "name": s.get("name"), "total": (s.get("cardCount") or {}).get("official"), "date": s.get("releaseDate"),
                        "serie": serie["id"], "serie_name": serie.get("name"), "asian": uid.startswith("data-asia")})
            add("names", c.get("name") or {})
            names = c.get("name") or {}
            add("english", names.get("en") or next((english[n] for n in names.values() if n in english), None))
            add("kind", [c["category"], c.get("trainerType") or c.get("energyType")])
            for column, key in (("stage", "stage"), ("suffix", "suffix"), ("rarity", "rarity"), ("types", "types")):
                add(column, c.get(key))
            add("pictures", sorted(shown[uid]))
            place(uid, str(d["localId"]))
    for e in chinese():
        c, uid = e["card"], e["uid"]
        uids[uid] = len(uids)
        add("set", {"id": c["set"], "name": c["set_name"], "total": None, "ending": c["ending"], "date": c["date"], "serie": c["serie"], "serie_name": c["serie_name"], "asian": True, "source": "tcgmikmoe"})
        for column, value in (("names", c["names"]), ("english", c["english"]), ("kind", [c["category"], c["kind"]]), ("stage", c["stage"]), ("suffix", c["suffix"]),
                              ("rarity", None), ("types", c["types"]), ("pictures", [])):
            add(column, value)
        place(uid, c["number"])
    assert list(uids) == listed()
    # 2. One file. The date of its parts is fixed, so the same content gives the same checksum.
    data = {"tables": {k: [json.loads(x) for x in t] for k, t in tables.items()}, "columns": columns}
    file = MODELS / "known-cards.npz"
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, a in (("vectors", v), ("rows", np.array([uids[u] for u, _ in items], np.int32)),
                        ("cards", np.frombuffer(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode(), np.uint8))):
            entry = zipfile.ZipInfo(name + ".npy")
            entry.compress_type = zipfile.ZIP_DEFLATED
            with z.open(entry, "w") as out:
                np.lib.format.write_array(out, a)
    with zipfile.ZipFile(file) as z:
        print({i.filename: f"{i.compress_size / 1e6:.2f} of {i.file_size / 1e6:.2f} MB" for i in z.infolist()})
    print(f"{file.stat().st_size / 1e6:.1f} MB; {len(uids)} cards, {len(arts)} arts, {len(items)} pictures, of them {sum(u in ours for u, _ in items)} from malie.io;",
          {k: len(t) for k, t in tables.items()})
    langs = defaultdict(int)
    for u, i in uids.items():
        for lang in data["tables"]["names"][columns["names"][i]] or {}:
            langs[u.split("/")[0], lang] += 1
    print(dict(langs))


if __name__ == "__main__":
    main()
