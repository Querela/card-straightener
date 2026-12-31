"""The Simplified Chinese cards, which TCGdex hardly has, from the user's copy of tcg.mik.moe (data/tcgmikmoe; its use was allowed by the user on
2026-12-29, until TCGdex has these sets). Nothing is downloaded.

    PYTHONPATH=out/cardcorpus/code/scanner lab/training/.venv/bin/python lab/training/chinese.py     # -> out/training/chinese.json (1 min)

Then `update.py vectors`, `link.py --register` and `export_known.py`, as for all new pictures. Each card names its English counterpart, but by its
effect, not its art: so only the name is taken, and link.py finds the art by the pictures.
"""

import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta

import cv2
import onnxruntime as ort
from export_identity import MODELS
from gallery import OUT, ROOT

from card_straightener.identity import number_input, read_freely

SOURCE = ROOT / "data" / "tcgmikmoe"
MEGA = ("M", "Mega Evolution")  # TCGdex has the sets of the 30th anniversary in this series, too
SERIES = {"Sun & Moon": ("SM", "Sun & Moon"), "Sword & Shield": ("S", "Sword & Shield"), "Scarlet & Violet": ("SV", "Scarlet & Violet"), "Mega": MEGA, "30th": MEGA}  # there -> id and name of TCGdex
ENERGY = {"G": "Grass", "R": "Fire", "W": "Water", "L": "Lightning", "P": "Psychic", "F": "Fighting", "D": "Darkness", "M": "Metal", "Y": "Fairy", "N": "Dragon", "C": "Colorless"}
KINDS = {"Pokemon": ("Pokemon", None), "Supporter": ("Trainer", "Supporter"), "Item": ("Trainer", "Item"), "Tool": ("Trainer", "Tool"), "Stadium": ("Trainer", "Stadium"),
         "Basic Energy": ("Energy", "Normal"), "Special Energy": ("Energy", "Special")}
SAMPLE = 16  # cards per set whose number is read
# What is printed after the "/", looked up on two cards of each set (2026-12-31), where the reader is wrong or undecided: it drops repeated digits (055 -> 05). In capitals, as it knows no others.
PRINTED = {
    "CSM1DC": "324", "CSMLC": "005", "CSMYC": "008", "CSM2DC": "342", "CSMJC": "010", "CSM2.5C": "061", "CSMAC": "019", "CSM2.1C": "045",
    **dict.fromkeys(("CSMPjC", "CSMPkC", "CSMPlC", "CSMPmC", "CSMPnC", "CSMPoC", "CSMPpC", "CSMPqC"), "010"),
    "CS1.5C": "055", "CS2aC": "115", "CS2bC": "115", "CS3DC": "170", "CS3bC": "122", "CSBC": "019", "CSCC": "019", "CS2.1C": "010", "CSGC": "008", "CSHC": "009", "CSIC": "007",
    "CS4DaC": "414", "CSJC": "011", "CSMC": "012", "CSOC": "019", "CS5.1C": "004", "CS6.1C": "004", "CSUC": "012", "CSYC": "011", "CS0LC": "004",
    **dict.fromkeys(("CSVH1pC", "CSVH2pC", "CSVH3pC", "CSVH4pC", "CSVH5pC", "CSVH6pC"), "006"),
    "CSVE1C": "177", "CSVH2C": "058", "CSV4C": "129", "CSV5C": "129", "CSVM1aC": "033", "CSVM1bC": "033", "CSVNC": "040", "CSV10C": "222", "CSVH5C": "058",
    "CSVM2aC": "031", "CSVM2bC": "034", "CSVM2cC": "032", "30thDC": "040", "30thP": "30TH-P", "MP": "M-P",
}
CLEAR = 2  # times as many votes as the next one; some gem packs have several endings in one set, and then none is taken


def day(utc: str) -> str:
    """The day in China: the copy has midnight there as 16:00 UTC of the day before. 0001-01-01 stands for unknown."""
    return (datetime.fromisoformat(utc.replace("Z", "+00:00")) + timedelta(hours=8)).date().isoformat()


def endings(sets: dict[str, list[dict]]) -> dict[str, str | None]:
    """What is printed after the "/" of the number, for each set: read from some of its scans, as the data does not say it."""
    so = ort.SessionOptions()
    so.intra_op_num_threads = 2
    net, out = ort.InferenceSession(str(MODELS / "number.onnx"), so), {}
    for code, cards in sets.items():
        if code in PRINTED:
            out[code] = PRINTED[code]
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
    about = {s["setId"]: s for s in json.loads((SOURCE / "sets.json").read_text())}
    # 1. The cards, as gallery.py has those of TCGdex.
    sets: dict[str, list[dict]] = {}
    for code, s in about.items():
        serie, serie_name = SERIES[s["series"]]
        for file in sorted((SOURCE / "sets" / code / "details").glob("*-detail.json")):
            d, number = json.loads(file.read_text()), file.name.split("-")[0]
            picture = SOURCE / "sets" / code / "images" / f"{number}.webp"
            if not number[0].isdigit() or d["cardType"] not in KINDS:  # basic energies named FIG or NaN
                continue
            there = picture.exists() and picture.stat().st_size > 1000  # some files only say "Image not found"
            p, (category, kind) = d.get("pokemonAttr") or {}, KINDS[d["cardType"]]
            types = [ENERGY[x] for x in re.findall("[A-Z]", p.get("energyType") or "") if x in ENERGY] or None
            attacks = [{"cost": [ENERGY[x] for x in a.get("cost") or "" if x in ENERGY], "damage": a.get("damage") or ""} for a in p.get("attack") or []]
            rules = [types, p.get("hp"), sorted([sorted(a["cost"]), a["damage"]] for a in attacks) or None]
            card = {"number": number, "set": code, "set_name": {"zh-cn": s["name"]}, "names": {"zh-cn": d["name"]}, "total": None, "langs": ["zh-cn"], "category": category, "rules": rules,
                    "rarity": None, "mark": d.get("regulationMark"), "date": day(s["releaseDate"]), "english": d.get("nameEn") or None, "kind": kind, "serie": serie,
                    "serie_name": {"en": serie_name}, "stage": (p.get("stage") or "").replace(" ", "") or None, "suffix": d.get("mechanic"), "types": types}
            sets.setdefault(code, []).append({"uid": f"tcgmikmoe/{serie}/{code}/{number}", "file": str(picture.resolve()) if there else None, "number": number, "card": card})
    # 2. How their numbers end.
    ends = endings(sets)
    for code, cards in sets.items():
        for c in cards:
            c["card"]["ending"] = ends[code]
    (OUT / "chinese.json").write_text(json.dumps([{k: c[k] for k in ("uid", "file", "card")} for cards in sets.values() for c in cards], ensure_ascii=False))
    print(sum(map(len, sets.values())), "cards in", len(sets), "sets; the numbers end with", ends)


if __name__ == "__main__":
    sys.exit(main())
