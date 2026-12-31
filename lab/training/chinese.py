"""The Simplified Chinese cards, which TCGdex hardly has, from tcg.mik.moe through the catalogue of data/collection (its use was allowed by the user on
2026-12-29, until TCGdex has these sets). Added here: how the numbers of a set end, read from the scans.

    PYTHONPATH=out/cardcorpus/code/scanner lab/training/.venv/bin/python lab/training/chinese.py     # -> out/training/chinese.json (1 min)

Then `update.py vectors`, `link.py --register` and `export_known.py`, as for all new pictures. Each card names its English counterpart, but by its
effect, not its art: so only the name is taken, and link.py finds the art by the pictures.
"""

import json
import sys
from collections import Counter

import cv2
import onnxruntime as ort
from common import COLLECTION, query, records
from export_identity import MODELS
from gallery import OUT

from card_straightener.identity import number_input, read_freely

SAMPLE = 16  # cards per set whose number is read
CLEAR = 2  # times as many votes as the next one; some gem packs have several endings in one set, and then none is taken


def endings(sets: dict[str, list[dict]], known: dict[str, str]) -> dict[str, str | None]:
    """What is printed after the "/" of the number, for each set: read from some of its scans, as the data does not say it.
    `known`: looked up by eye, as the reader drops repeated digits (055 -> 05)."""
    so = ort.SessionOptions()
    so.intra_op_num_threads = 2
    net, out = ort.InferenceSession(str(MODELS / "number.onnx"), so), {}
    for code, cards in sets.items():
        if code in known:
            out[code] = known[code]
            continue
        votes: Counter[str] = Counter()
        cards = [c for c in cards if c["file"]]
        for c in cards[::max(1, len(cards) // SAMPLE)][:SAMPLE]:
            read = read_freely(net.run(None, {net.get_inputs()[0].name: number_input(cv2.imread(c["file"]))})[0])
            votes.update({t.split("/", 1)[1] for t in read if t.startswith(c["number"] + "/") and t.split("/", 1)[1]})
        best = votes.most_common(2)
        out[code] = best[0][0] if best and best[0][1] >= max(min(5, len(cards)), CLEAR * sum(n for _, n in best[1:])) else None
    return out


def main() -> None:
    # 1. The cards, as gallery.py has those of TCGdex. Basic energies have letters as number and are left out.
    files = dict(query("SELECT uid, path FROM images WHERE source = 'tcgmikmoe'"))
    sets: dict[str, list[dict]] = {}
    for c in records("tcgmikmoe"):
        if not c.number[0].isdigit():
            continue
        m, s = c.meta, c.set
        attacks = [[sorted(a["cost"]), a["damage"] or ""] for a in m.get("attacks") or []]
        types = m.get("types")
        card = {"number": c.number, "set": s["id"], "set_name": s["name"], "names": m["name"], "total": None, "langs": ["zh-cn"], "category": m["category"],
                "rules": [types, m.get("hp"), sorted(attacks) or None], "rarity": None, "mark": m.get("regulationMark"), "date": s["releaseDate"]["zh-cn"],
                "english": m["tcgmikmoe"].get("nameEn"), "kind": m.get("trainerType") or m.get("energyType"), "serie": s["serie"]["id"], "serie_name": s["serie"]["name"],
                "stage": m.get("stage"), "suffix": m["tcgmikmoe"].get("mechanic"), "types": types}
        file = files.get(c.uid)
        sets.setdefault(s["id"], []).append({"uid": c.uid, "file": str((COLLECTION / file).resolve()) if file else None, "number": c.number, "card": card})
    # 2. How their numbers end.
    ends = endings(sets, {s["id"]: s["numberEnding"] for (text,) in query("SELECT data FROM sets WHERE source = 'tcgmikmoe'") if "numberEnding" in (s := json.loads(text))})
    for code, cards in sets.items():
        for c in cards:
            c["card"]["ending"] = ends[code]
    (OUT / "chinese.json").write_text(json.dumps([{k: c[k] for k in ("uid", "file", "card")} for cards in sets.values() for c in cards], ensure_ascii=False))
    print(sum(map(len, sets.values())), "cards in", len(sets), "sets; the numbers end with", ends)


if __name__ == "__main__":
    sys.exit(main())
