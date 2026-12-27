"""Average edge maps of the printed icons, from the card collection.

  uv run lab/icons/build.py               # -> src/card_straightener/icons.npz, out/icons/<kind>.jpg
  uv run lab/icons/build.py half [kind]   # from every other card -> out/icons/half-<kind>.npz
  uv run lab/icons/build.py test [kind]   # that file on the other half (about 10 s per kind)

What a card has is taken from its metadata, which has errors: look at the list of wrong answers.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from card_straightener import icons
from card_straightener.debug import titled

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import ROOT, Card
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "layouts"))
from eras import ERAS
from regions import CORNER, OUT, part, regions

SIZES = {"type": (20, 20), "stage": (68, 34), "rule": (134, 47), "trainer": (34, 36), "leader": (66, 44)}  # width, height
MOST = 30  # cards per template
FEWEST = 5
PLACES = {"trainer": (20, 12)}  # where to start in the region; else its middle
SAME = 0.92  # agreement from which two drawings of one name are one
ALIKE = 0.8  # the same for places without an icon
FOREIGN = 0.8  # agreement with the average card of another type from which a template fits it
STEP = 4  # edges are stored in steps of this, for a smaller file
STEADY = 9.0  # mean difference (0..60) from the median up to which an edge belongs to the icon
TESTED = 1200  # cards per kind
RULE_SERIES = {"bw", "xy", "sm", "swsh", "sv", "me", "SM", "S", "SV"}
DIFFERENT = 10.0  # edges (0..60) that tell two names apart


def mark(c: Card) -> str:
    """The rule mark: V, VMAX, ex …; "" for ordinary Pokémon."""
    stage, suffix = c.meta.get("stage") or "", c.meta.get("suffix") or ""
    # The name is more reliable: some promos lack the suffix, and some Japanese VSTAR are listed as VMAX.
    if c.series in RULE_SERIES and (named := next((m for m in ("VMAX", "VSTAR", "GX") if c.name.endswith(m)), None)):
        return named
    if c.series in ("S", "swsh") and c.name.endswith("V"):
        return "V"
    if stage in ("VMAX", "VSTAR"):
        return stage
    if suffix.lower() == "ex":  # "ex" since Scarlet & Violet and in the EX series, "EX" in Black & White and XY
        return "EX" if c.series in ("bw", "xy", "BW", "XY") else "ex"
    return "GX" if "GX" in suffix else suffix


def truth(kind: str, c: Card) -> str | None:
    """What the card has of this kind; "" nothing, None: cannot be told or not looked at."""
    if c.meta["category"] != "Pokemon":
        return ""
    if kind == "type":
        types = c.meta.get("types") or []
        return types[0] if len(types) == 1 else None
    if kind == "stage":
        if c.series == "ex":  # printed beside the art, not at the top left
            return ""
        if c.series in SMALL_DIGIT and c.meta.get("stage") in ("Stage1", "Stage2"):
            return icons.EITHER
        return {"Basic": "Basic", "Stage1": "Stage 1", "Stage2": "Stage 2", "VMAX": "VMAX", "VSTAR": "VSTAR", "MEGA": "MEGA", "BREAK": "BREAK",
                "LEVEL-UP": "LV.X", "RESTORED": "Restored"}.get(c.meta.get("stage") or "")
    if kind == "rule":
        # Before Black & White there was no box with the rule at the bottom.
        return mark(c) if c.series in RULE_SERIES or not mark(c) else None
    if kind == "leader":
        return (c.trainer or "") if c.series == "gym" else ""
    if c.meta.get("rarity") == "Promo" or c.folder != "data":  # some promos have one; Japanese names are not split
        return None
    return (c.trainer or "") if c.set["id"] in TRAINER_SETS and c.meta.get("rarity") not in FULL else ""


SMALL_DIGIT = {"base", "gym", "lc", "neo", "ecard", "dp", "pl", "pop", "tk"}  # one in four was read wrong
TRAINER_SETS = {"sv09", "sv10", "me02.5"}
# Full art: the icons have other places, and there is no portrait.
FULL = {"Illustration rare", "Special illustration rare", "Ultra Rare", "Secret Rare", "Hyper rare", "Shiny rare", "Shiny Ultra Rare", "Shiny rare V",
        "Shiny rare VMAX", "Full Art Trainer", "Character Rare", "Character Super Rare", "Mega Hyper Rare", "Black White Rare", "Mega Attack Rare"}


def half(found: list[Card]) -> np.ndarray:
    """Every other card of each set is used, the others are for the test."""
    n: Counter = Counter()
    out = []
    for c in found:
        key = c.uid.rsplit("/", 1)[0]
        n[key] += 1
        out.append(n[key] % 2 == 1)
    return np.array(out)


def average(stack: np.ndarray, size: tuple[int, int], at: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """The common drawing (0 = not compared) of the regions in `stack`, and where each card has it.

    Flow:
      1. The median at the first place; each card is moved to where it agrees best, twice.
      2. Kept are the pixels that hardly differ between the cards.
    """
    w, h = size
    places = np.tile(np.array(at), (len(stack), 1))
    for i in range(3):
        cut = np.stack([s[y:y + h, x:x + w] for s, (x, y) in zip(stack, places)]).astype(np.float32)
        middle = np.median(cut, axis=0)
        steady = np.abs(cut - middle).mean(0) < STEADY
        t = np.maximum(middle, 1) * steady
        if steady.sum() < 40 or i == 2:
            break
        m = icons.Matcher(t[None])
        for j, s in enumerate(stack):
            scores = m.scores(s)[0]
            y, x = np.unravel_index(scores.argmax(), scores.shape)
            if abs(x - at[0]) <= 4 and abs(y - at[1]) <= 4:
                places[j] = x, y
    return np.rint(t).astype(np.uint8), places


def faces(stack: np.ndarray, size: tuple[int, int], at: tuple[int, int]) -> list[list[int]]:
    """Cards with the same drawing: one name may have several (Team Rocket has six portraits)."""
    (w, h), (x, y) = size, at
    cut = stack[:, y:y + h, x:x + w].reshape(len(stack), -1).astype(np.float32)
    alike = np.corrcoef(cut)
    out: list[list[int]] = []
    for i in range(len(stack)):
        near = [g for g in out if np.mean([alike[i, j] for j in g]) > 0.5]
        if near:
            max(near, key=lambda g: np.mean([alike[i, j] for j in g])).append(i)
        else:
            out.append([i])
    return [g for g in out if len(g) >= 2]


def type_place(by: dict[str, np.ndarray], size: tuple[int, int]) -> tuple[int, int]:
    """Where the edges differ between the types but not within one."""
    middles = [np.median(s, axis=0) for s in by.values()]
    within = np.mean([np.abs(s - m).mean(0) for s, m in zip(by.values(), middles)], axis=0)
    heat = cv2.boxFilter((np.std(middles, axis=0) - within / 2).astype(np.float32), -1, (17, 17), borderType=cv2.BORDER_CONSTANT)
    y, x = np.unravel_index(heat.argmax(), heat.shape)
    return int(np.clip(x - size[0] // 2, 0, heat.shape[1] - size[0])), int(np.clip(y - size[1] // 2, 0, heat.shape[0] - size[1]))


def build_kind(kind: str, found: list[Card], files: dict[str, np.ndarray], used: np.ndarray) -> dict[str, np.ndarray]:
    """Templates of one kind: one per series, language and name, then without doubles."""
    x0, y0, w, h = icons.KINDS[kind].region
    size = SIZES[kind]
    edges = part(files, (x0, y0, w, h))
    groups: dict[tuple, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for i in np.flatnonzero(used):
        c = found[i]
        name = truth(kind, c)
        if name == "" and kind in ("type", "stage", "rule"):
            # What other cards have at this place, so that it is not taken for an icon.
            groups[c.series, c.lang, (c.meta["category"], c.type if c.meta["category"] != "Pokemon" else c.meta.get("stage"))][icons.NOTHING].append(i)
        elif name:
            # Shape and place also depend on the frame: a rule mark, full art.
            frame = (mark(c) if kind != "rule" else "", (c.meta.get("rarity") or "") in FULL) if kind != "leader" else ""
            key = ("", c.lang, "") if kind == "trainer" else (c.series, c.lang, frame)
            groups[key][name].append(i)
    made = []
    for key, by in sorted(groups.items(), key=str):
        stacks = {n: edges[sorted(v[:: max(1, len(v) // MOST)][:MOST])] for n, v in by.items() if len(v) >= (3 if kind == "trainer" else FEWEST)}
        if kind == "trainer":
            made += [(n, average(s[g], size, PLACES[kind])[0], np.zeros(2), len(g), key) for n, s in stacks.items() for g in faces(s, size, PLACES[kind])]
            continue
        nothing = icons.NOTHING in stacks
        if not stacks or (kind == "type" and len(stacks) < 2 and not nothing):
            continue
        at = type_place(stacks, size) if kind == "type" and not nothing else ((w - size[0]) // 2, (h - size[1]) // 2)
        middles = {n: np.median(q[:, at[1]:at[1] + size[1], at[0]:at[0] + size[0]], axis=0) for n, q in stacks.items()}
        for name, stack in stacks.items():
            t, places = average(stack, size, at)
            if kind == "stage" and len(stacks) > 1:
                # Only what differs from the other names, and its surroundings: Stage 1 and 2 differ in one digit.
                differs = np.max([np.abs(middles[name] - m) for n, m in middles.items() if n != name], axis=0) > DIFFERENT
                t = t * cv2.dilate(differs.astype(np.uint8), np.ones((5, 5), np.uint8))
            middle = t[size[1] // 4:-(size[1] // 4), size[0] // 4:-(size[0] // 4)] > 0
            if (t > 1).sum() < 60 or np.var(coarse(t)[t > 0]) < icons.PLAIN or (kind == "type" and middle.mean() < 0.5):
                continue  # too little or too plain to compare; of a type it must be the icon, not what surrounds it
            tint = np.zeros(2)
            if icons.KINDS[kind].tinted:
                rows = sorted(by[name][:: max(1, len(by[name]) // MOST)][:MOST])
                dx, dy = x0 - CORNER[0] + size[0] // 4, y0 - CORNER[1] + size[1] // 4
                tint = np.median([files["corner"][i][y + dy:y + dy + size[1] // 2, x + dx:x + dx + size[0] // 2, 1:].reshape(-1, 2).mean(0)
                                  for i, (x, y) in zip(rows, places)], axis=0)
            made.append((name, t, tint, len(stack), key))
    if kind == "type":
        # A template that also fits the cards of other types shows the frame and not the icon.
        wide = [(n, np.median(edges[sorted(v[:: max(1, len(v) // MOST)][:MOST])], axis=0)) for by in groups.values() for n, v in by.items()
                if len(v) >= FEWEST and n != icons.NOTHING]
        matcher = icons.Matcher(np.stack([m[1] for m in made]))
        fits = np.stack([matcher.scores(m).reshape(len(made), -1).max(1) for _, m in wide], axis=1) > FOREIGN
        foreign = [np.mean(fits[i, [n != m[0] for n, _ in wide]]) for i, m in enumerate(made)]
        dropped = [m[0] for m, f in zip(made, foreign) if m[0] != icons.NOTHING and f > 0.02]
        print(f"{len(dropped)} templates fit other types:", dict(Counter(dropped)))
        made = [m for m, f in zip(made, foreign) if m[0] == icons.NOTHING or f <= 0.02]
    # Without doubles: the template from the most cards stays.
    made.sort(key=lambda m: -m[3])
    pad = np.pad(np.stack([m[1] for m in made]), ((0, 0), (3, 3), (3, 3)))
    matcher = icons.Matcher(np.stack([m[1] for m in made]))
    alike = np.stack([matcher.scores(p).reshape(len(made), -1).max(1) for p in pad], axis=1)
    kept: list[int] = []
    eras: dict[int, set[str]] = defaultdict(set)  # in which each is printed; none: in any
    for i, m in enumerate(made):
        same = [j for j in kept if made[j][0] == m[0] and alike[j, i] > (ALIKE if m[0] == icons.NOTHING else SAME) and np.abs(made[j][2] - m[2]).max() < icons.NEAR]
        if not same:
            kept.append(i)
        if m[4][0]:
            eras[max(same, key=lambda j: alike[j, i]) if same else i].add(ERAS.get(m[4][0], m[4][0]))
    print(f"{kind}: {len(made)} drawings, {len(kept)} kept:", dict(Counter(made[i][0] for i in kept)), flush=True)
    sheet = [titled(cv2.resize(cv2.cvtColor(made[i][1] * 4, cv2.COLOR_GRAY2BGR), None, fx=3 if size[0] < 60 else 2, fy=3 if size[0] < 60 else 2,
                               interpolation=cv2.INTER_NEAREST), f"{made[i][0]} {made[i][4][0]} {made[i][3]}"[:26]) for i in sorted(kept, key=lambda i: made[i][0])]
    n = 16 if size[0] < 60 else 10
    sheet += [np.zeros_like(sheet[0])] * (-len(sheet) % n)
    cv2.imwrite(str(OUT / f"{kind}.jpg"), np.vstack([np.hstack(sheet[i:i + n]) for i in range(0, len(sheet), n)]))
    return {f"{kind}-names": np.array([made[i][0] for i in kept]), f"{kind}-edges": np.stack([coarse(made[i][1]) for i in kept]),
            f"{kind}-eras": np.array([" ".join(sorted(eras[i])) for i in kept]), f"{kind}-tints": np.rint([made[i][2] for i in kept]).astype(np.int16)}


def coarse(t: np.ndarray) -> np.ndarray:
    return np.where(t > 0, np.maximum(np.rint(t / STEP) * STEP, 1), 0).astype(np.uint8)


def half_file(kind: str) -> Path:
    return OUT / f"half-{kind}.npz"


def answers(job: tuple[str, np.ndarray]) -> list[tuple[str, float, float]]:
    kind, rows = job
    if icons.DATA != half_file(kind):
        icons.DATA = half_file(kind)
        icons.known.cache_clear()  # the main process has loaded the finished file
    cv2.setNumThreads(1)
    _, files = regions()
    x0, y0, w, h = icons.KINDS[kind].region
    edges, found = part(files, (x0, y0, w, h)), regions()[0]
    dx, dy = x0 - CORNER[0], y0 - CORNER[1]
    return [(icons.compare(kind, k, edges[i], files["corner"][i][dy:dy + h, dx:dx + w] if icons.KINDS[kind].tinted else None)[:3]
             if (k := icons.known(kind, ERAS.get(found[i].series))) else (icons.NOTHING, 0.0, 0.0)) for i in rows]


def correct(true: str | None, answer: str) -> bool:
    """An unclear digit is answered with "Stage 1 or 2", which is right for both."""
    return true == answer or (answer == icons.EITHER and true in icons.TWINS)


def test(kinds: list[str], found: list[Card], used: np.ndarray) -> None:
    """Per kind, at several limits: answered, wrong among the answers, and answers on cards without this icon."""
    rng = np.random.default_rng(0)
    jobs, rows = [], {}
    for kind in kinds:
        t = [truth(kind, c) for c in found]
        have = np.array([i for i in np.flatnonzero(~used) if t[i]], int)
        # Only cards of eras that print this kind; on others nothing is compared.
        without = np.array([i for i in np.flatnonzero(~used) if t[i] == "" and icons.known(kind, ERAS.get(found[i].series))], int)
        rows[kind] = np.concatenate([rng.permutation(have)[:TESTED], rng.permutation(without)[:TESTED // 2]]), min(len(have), TESTED), t
        jobs += [(kind, r) for r in np.array_split(rows[kind][0], 4)]
    with ProcessPoolExecutor(2) as pool:
        got = list(pool.map(answers, jobs))
    for k, kind in enumerate(kinds):
        ids, n, t = rows[kind]
        res = [a for part_ in got[4 * k:4 * k + 4] for a in part_]
        name, score, lead = np.array([r[0] for r in res]), np.array([r[1] for r in res]), np.array([r[2] for r in res])
        right = np.array([correct(t[i], a) for i, a in zip(ids, name)])
        own = np.arange(len(ids)) < n
        print(f"\n{kind}: {n} cards with, {len(ids) - n} without; best guess right {right[own].mean():.1%}")
        for sure in (0.6, 0.7, 0.8):
            for ahead in (0.0, 0.02, 0.05):
                a = (score >= sure) & (lead >= ahead) & (name != icons.NOTHING)
                print(f"  {sure} {ahead:4}: answered {a[own].mean():6.1%}, of these wrong {(~right[own & a]).mean():6.2%}, on cards without {a[~own].mean() if n < len(ids) else 0:6.2%}")
        a = np.array([icons.enough(icons.KINDS[kind], s, d) for s, d in zip(score, lead)]) & (name != icons.NOTHING)
        print(f"  as in icons.find: answered {a[own].mean():.1%}, of these wrong {(~right[own & a]).mean():.2%}, on cards without {a[~own].mean() if n < len(ids) else 0:.2%}")
        silent = Counter((found[i].series, mark(found[i])) for i in ids[own & ~a])
        print("  no answer:", dict(silent.most_common(8)))
        doubtful = [(found[i].uid, t[i] or "none", str(name[j]), float(score[j])) for j, i in enumerate(ids) if a[j] and not right[j]]
        (OUT / f"doubtful-{kind}.json").write_text(json.dumps(doubtful))  # to look at
        print("  wrong:", [(found[i].uid.split("/", 1)[1], t[i], str(name[j]), round(float(score[j]), 2)) for j, i in enumerate(ids) if own[j] and a[j] and not right[j]][:12])
        print("  on others:", [(found[i].uid.split("/", 1)[1], str(name[j]), round(float(score[j]), 2)) for j, i in enumerate(ids) if not own[j] and a[j]][:8])


def main() -> None:
    kinds = [a for a in sys.argv[1:] if a in SIZES] or list(SIZES)
    found, files = regions()
    used = half(found)
    if "test" in sys.argv:
        test(kinds, found, used)
        return
    if "half" in sys.argv:
        for kind in kinds:
            np.savez_compressed(half_file(kind), **build_kind(kind, found, files, used))
        return
    saved = dict(np.load(icons.DATA)) if icons.DATA.exists() else {}
    for kind in kinds:
        saved |= build_kind(kind, found, files, np.ones(len(found), bool))
    np.savez_compressed(icons.DATA, **saved)
    print(f"{icons.DATA.relative_to(ROOT)}: {icons.DATA.stat().st_size / 1000:.0f} kB")


if __name__ == "__main__":
    main()
