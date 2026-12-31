"""Link reprints the art groups do not know: cards with the same name (translated), the same rules, and scans that our network finds alike.
Alike, but with other rules: the same drawing on different cards, which is kept separately.

    lab/training/.venv/bin/python lab/training/link.py             # how alike such pairs are, and a sheet of pairs around the limit (30 s)
    lab/training/.venv/bin/python lab/training/link.py --register  # -> out/training/links.json (art -> art), more-drawings.json, used by gallery.py

The translation of a name is learned from the groups: the names their members have in the other languages.
"""

import json
import sys
from collections import defaultdict
from collections.abc import Callable

import cv2
import numpy as np
from art_train import cards as pictured, load_index
from gallery import OUT, cards, groups

from card_straightener.debug import put_text

LIMIT = 0.80  # likeness of the scans; of 40 pairs above it that were looked at, only a basic energy was not the same drawing
TILE = (150, 210)


def art(uid: str) -> str:
    """The art group without the links of an earlier run (gallery.art has them), so every run finds all links again."""
    return groups().get(uid, uid)


def all_names(uid: str) -> set[str]:
    """The names on the card, and the English one if only the list has it."""
    return {*cards()[uid]["names"].values(), *filter(None, [cards()[uid].get("english")])}


def translations() -> dict[str, set[str]]:
    """Name in any language -> all names that cards with the same art or in the same record have."""
    out: dict[str, set[str]] = defaultdict(set)
    members = defaultdict(set)
    for uid in cards():
        members[art(uid)].update(all_names(uid))
    for names in members.values():
        for n in names:
            out[n] |= names
    return out


def same_rules(a: str, b: str) -> bool:
    """Type, HP and attacks are the same, as far as the list has them. A Snover of type Grass and one of type Water with one drawing are two cards."""
    return cards()[a]["category"] == cards()[b]["category"] and all(x is None or y is None or x == y for x, y in zip(cards()[a]["rules"], cards()[b]["rules"]))


def pairs(group: Callable[[str], str] = art) -> list[tuple[float, int, int]]:
    """(likeness, row, row) of pictures with a common name in different groups (`group`: card -> group), only the best partner group of each picture."""
    items, index, names = pictured(), load_index(), translations()
    rows = defaultdict(list)
    for i, (u, _) in enumerate(items):
        if cards()[u]["category"] != "Energy":  # one frame and name for different pictures
            for name in {m for n in all_names(u) for m in names[n]}:
                rows[name].append(i)
    arts, out = [group(u) for u, _ in items], []
    for i, (u, _) in enumerate(items):
        others = [j for j in {j for n in all_names(u) for j in rows[n]} if arts[j] != arts[i]]
        if others:
            s = index[others] @ index[i]
            k = int(s.argmax())
            out.append((float(s[k]), i, others[k]))
    return sorted(out, reverse=True)


def sheet(found: list[tuple[float, int, int]], name: str) -> None:
    items, tiles = pictured(), []
    for s, i, j in found:
        two = np.hstack([cv2.resize(cv2.imread(str(items[k][1])), TILE, interpolation=cv2.INTER_AREA) for k in (i, j)])
        put_text(two, f"{s:.2f}", (6, 20), scale=0.5)
        for x, k in ((4, i), (TILE[0] + 4, j)):
            put_text(two, "/".join(items[k][0].split("/")[-2:]), (x, TILE[1] - 6), scale=0.4)
        tiles.append(cv2.copyMakeBorder(two, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=(255, 255, 255)))
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 5)
    cv2.imwrite(str(OUT / name), np.vstack([np.hstack(tiles[i:i + 5]) for i in range(0, len(tiles), 5)]))


def main() -> None:
    found = pairs()
    s = np.array([p[0] for p in found])
    print(len(found), "pictures with a partner of the same name in another group; alike above", {t: int((s > t).sum()) for t in (.95, .9, .85, .8, .75, .7, .65, .6)})
    if "--register" not in sys.argv:
        rng = np.random.default_rng(0)
        for a, b in ((.9, 1.01), (.8, .9), (.7, .8), (.6, .7)):
            band = [p for p in found if a <= p[0] < b]
            sheet([band[i] for i in sorted(rng.permutation(len(band))[:20])], f"links-{a}.png")
        return
    # 1. The same card if the rules are the same, too. Joined one by one, and again with the groups made so far until nothing is new: else two equal
    #    scans only find each other, and not the group both belong to.
    items, parent, other, rounds = pictured(), {}, {}, 0

    def root(a: str) -> str:
        while a in parent:
            a = parent[a]
        return a

    while True:
        before, rounds = len(parent), rounds + 1
        for _, i, j in [p for p in found if p[0] >= LIMIT]:
            if not same_rules(items[i][0], items[j][0]):
                other[i, j] = None
                continue
            a, b = sorted((root(art(items[i][0])), root(art(items[j][0]))))
            if a != b:
                parent[b] = a
        if len(parent) == before:
            break
        found = pairs(lambda uid: root(art(uid)))
    (OUT / "links.json").write_text(json.dumps({a: root(a) for a in parent}))
    # 2. Else only the same drawing, for all cards of both groups.
    members, drawn = defaultdict(set), json.loads((OUT / "drawings.json").read_text())  # without those of an earlier run
    for uid in cards():
        members[root(art(uid))].add(uid)
    for i, j in other:
        if root(art(items[i][0])) == root(art(items[j][0])):  # joined by way of another card
            continue
        uids = members[root(art(items[i][0]))] | members[root(art(items[j][0]))]
        old = sorted({drawn[u] for u in uids if u in drawn})
        name = old[0] if old else "d-" + min(uids)
        for u, d in list(drawn.items()):
            if d in old:
                drawn[u] = name
        drawn |= dict.fromkeys(uids, name)
    (OUT / "more-drawings.json").write_text(json.dumps(drawn, sort_keys=True))
    print(len(parent), "groups joined to another one in", rounds, "rounds;", len(other), "pairs are different cards with the same drawing;", len(set(drawn.values())), "such drawings")


if __name__ == "__main__":
    main()
