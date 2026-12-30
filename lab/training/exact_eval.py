"""How often is the exact card right (set and number, western cards), from the art, and with the number that was read?

    lab/training/.venv/bin/python lab/training/exact_eval.py      # after identity_eval.py art and print
"""

import json
import re
from collections import Counter, defaultdict

import numpy as np
from gallery import OUT, art, cards, groups, vectors
from identity_eval import WEST, queries


def fits(uid: str, read: dict | None) -> int:
    """2: number and total as read, 1: the number, 0: neither."""
    if not read:
        return 0
    digits, c = re.sub(r"\D", "", cards()[uid]["number"]), cards()[uid]
    if read["n"] is not None:
        return 0 if not digits or int(digits) != read["n"] else 2 if read["d"] == c["total"] else 1
    code = re.sub(r"\D", "", read["code"].split("/")[0])
    return int(bool(digits and code and int(digits) == int(code)))


def main() -> None:
    members = defaultdict(set)
    for u, g in groups().items():
        members[g].add(u)
    qs = queries()
    scores, uids = 0, None
    for view in ("full", "art"):
        uids, gallery = vectors("phash16", view)
        scores = scores + np.load(OUT / f"miror-phash16-{view}.npy") @ gallery.T / 2
    read = {r["file"]: r for r in json.loads((OUT / "identity-print.json").read_text())}
    count, wrong = Counter(), []
    for i, q in enumerate(qs):
        if q["lang"] not in WEST:
            continue
        order = np.argsort(-scores[i])[:10]
        top = uids[order[0]]
        # western printings of the best art, also those without a picture; and, if the art is not known, of the ten most similar
        same = [u for u in members.get(art(top), {top}) if u.startswith("data/")] or [top]
        count["all"] += 1
        count["picture only: art right"] += art(top) == art(q["uid"])
        count["picture only: exact"] += top == q["uid"]
        count["printings of that art"] += len(same)
        if q["file"] in read:
            r = read[q["file"]]
            count["sample"] += 1
            count["sample, picture only: exact"] += top == q["uid"]
            near = [uids[j] for j in order]
            pool = same + [u for n in near for u in members.get(art(n), {n}) if u.startswith("data/") and u not in same]
            best = max(dict.fromkeys(pool), key=lambda u: (fits(u, r["number"]) if u not in same else fits(u, r["number"]) + 1, u == top))
            count["sample, with number: exact"] += best == q["uid"]
            if best != q["uid"] or fits(q["uid"], r["number"]) == 0:
                c = cards()[q["uid"]]
                n = r["number"] or {}
                wrong.append(f"{q['uid']:24} {c['number']}/{c['total']}  read {n.get('text')} ({n.get('votes')})  corner {r['corner']['text']}  picture {top}  chosen {best}")
    print(*(f"{k}: {v}" for k, v in count.items()), sep="\n")
    print("\nnumber not read right, or the card wrong", *wrong, sep="\n")


if __name__ == "__main__":
    main()
