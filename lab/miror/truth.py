"""What the photos of the Miror app show, from TCGdex: joins miror_cards.jsonl with the local card collection.

  uv run lab/miror/truth.py            # -> examples_miror/truth.jsonl, read by scripts/official.py
  uv run lab/miror/truth.py --choose   # also examples_miror/annotate.txt: which cards to annotate

`miror_cards.jsonl` is made from the app's miror_cards.csv if it does not exist, and then edited by hand: a corrected row keeps the
app's id as `app_card` and says why in `note`; lines with # are comments. The csv stays as the app wrote it.

The folder is private and not in git; see README.md.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "lab" / "collection"), str(ROOT / "lab" / "layouts")]
from common import Card, cards  # noqa: E402
from eras import era  # noqa: E402

from card_straightener.imageio import read_jsonl  # noqa: E402

PHOTOS = ROOT / "examples_miror"
# The app's names of sets that differ from TCGdex in more than zeros and "pt5".
SETS = {"swsh45": "swsh4.5", "pgo": "swsh10.5", "zsv10pt5": "sv10.5b", "rsv10pt5": "sv10.5w", "sm35": "sm3.5", "30thc": "30th-c"}
# Cards to annotate per era; more of the newer ones, of which there are most.
QUOTA = {"base": 3, "neo": 2, "ecard": 2, "ex": 3, "dp": 2, "hgss": 2, "bw": 3, "sm": 4, "swsh": 7, "sv": 8}


def set_key(name: str) -> str:
    """The name of a set without leading zeros: sv05 and sv5, sv4pt5 and sv04.5 are the same."""
    name = name.lower()
    return re.sub(r"(?<=[a-z])0+(?=\d)", "", SETS.get(name, name).replace("pt5", ".5"))


def number_key(number: str) -> str:
    return re.sub(r"(?<!\d)0+(?=\d)", "", number.lower())


def app_cards() -> list[dict]:
    """The rows of miror_cards.jsonl: file, card, printing, condition, language, and app_card and note where corrected."""
    file = PHOTOS / "miror_cards.jsonl"
    if not file.exists():
        with (PHOTOS / "miror_cards.csv").open(newline="") as f:
            rows = [{"file": r["localImagePath"], "card": r["cardId"], "printing": r["printingType"], "condition": r["rawCondition"],
                     "language": r["language"]} for r in csv.DictReader(f)]
        file.write_text("# From miror_cards.csv (the app Miror). Corrected rows: `app_card` is what the app said.\n"
                        + "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return read_jsonl(file)


def join() -> tuple[list[dict], list[str]]:
    """One row per photo with what TCGdex says about the card, and the ids that were not found."""
    known: dict[tuple[str, str], Card] = {}
    for c in cards(images=False):
        if c.folder == "data":  # the ids of Asian cards are those of their western counterparts as well
            known.setdefault((set_key(c.set["id"]), number_key(c.number)), c)
    rows, missing = [], []
    for r in app_cards():
        name, number = r["card"].rsplit("-", 1)
        c = known.get((set_key(name), number_key(number)))
        if c is None:
            missing.append(r["card"])
            continue
        m = c.meta
        rows.append({"file": r["file"], "card": r["card"], "name": c.name, "language": r["language"], "era": era(c),
                     "category": m["category"], "type": (m.get("types") or [None])[0], "stage": m.get("stage")})
    return rows, missing


def choose(rows: list[dict]) -> list[tuple[str, str]]:
    """(file, half) of the cards to annotate: per era in a fixed, arbitrary order, taking the language chosen
    least so far. The halves alternate within an era: `tune` for setting limits, `test` for the final numbers only."""
    used: Counter[str] = Counter()
    groups = defaultdict(list)
    for r in sorted(rows, key=lambda r: hashlib.sha256(r["file"].encode()).hexdigest()):
        groups["ex" if r["era"] == "ex-e" else r["era"]].append(r)
    out = []
    for name, n in QUOTA.items():
        for _ in range(min(n, len(groups[name]))):
            r = min(groups[name], key=lambda r: used[r["language"]])
            groups[name].remove(r)
            used[r["language"]] += 1
            out.append((r["file"], ("tune", "test")[len(out) % 2]))
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--choose", action="store_true", help="write the list of cards to annotate, if there is none yet")
    args = p.parse_args()
    rows, missing = join()
    (PHOTOS / "truth.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(f"{len(rows)} cards -> {PHOTOS / 'truth.jsonl'}; not found: {', '.join(missing) or '-'}")
    print("eras:", dict(Counter(r["era"] for r in rows)))
    chosen = PHOTOS / "annotate.txt"
    if args.choose and not chosen.exists():  # the halves must not change after tuning has begun
        chosen.write_text("# cards to annotate, and the half they belong to\n" + "".join(f"{f} {half}\n" for f, half in choose(rows)))
        print(f"-> {chosen}")


if __name__ == "__main__":
    main()
