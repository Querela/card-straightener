"""Average edge maps of the bars at the top of Trainer and Energy cards, from the card collection.

  uv run lab/icons/bars.py          # -> src/card_straightener/bars.npz, out/icons/bars.png (about 1.5 min)
  uv run lab/icons/bars.py test     # made from every other card -> out/icons/half-bars.npz, tried on others (about 3 min)

Where a bar is and how it is shaped: DESIGNS in src/card_straightener/bars.py; badges.py cuts out the same shapes.
"""

from __future__ import annotations

import os
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # two processes with one thread each; with more they only wait for each other

import cv2
import numpy as np

from card_straightener import bars
from card_straightener.debug import titled
from card_straightener.fields import recognise
from card_straightener.icons import Matcher
from card_straightener.stamps import edge_map

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import COLLECTION, ROOT, Card, cards, load, loosened, records
sys.path.append(str(Path(__file__).resolve().parents[1] / "layouts"))  # at the end: it has a build.py as well, which runs when it is imported
from eras import cut, era, soft

OUT = ROOT / "out" / "icons"
HALF = OUT / "half-bars.npz"
MOST, FEWEST = 30, 3  # cards per drawing
STEADY = 9.0  # mean difference (0..60) from the median up to which an edge belongs to the bar
DIFFERENT = 10.0  # edges (0..60) that tell two kinds apart
TESTED = 7  # cards per design, language and kind
KITS = {"tk-bw": "bw", "tk-xy": "bw", "tk-sm": "sm"}  # trainer kits, the only German cards of these eras
WRONG = {("S", "th"), ("S", "zh-tw", "Energy"), ("SV", "zh-tw", "Energy"), ("SV", "th", "Energy", "-")}  # promos listed as another category

# Cards of Neo and the first promos with a kind beside the name, which the metadata does not say; read on the pictures.
PRINTED = dict.fromkeys(("neo1/84", "neo1/97", "neo3/61", "neo3/63", "neo4/92", "neo4/95", "neo4/99", "neo4/100", "basep/41", "basep/42"), "Stadium")
PRINTED |= dict.fromkeys(("neo1/86", "neo1/93", "neo1/94", "neo1/99", "neo3/60", "neo4/93", "neo4/97", "ex10/80"), "Pokémon Tool")
PRINTED |= {"ecard1/139": ""}  # an item that is listed as a stadium
WESTERN = ("fr", "de", "it", "es", "pt")  # with a sample of Trainer and Energy cards (plan 54)
ENGLISH = {"ecard3", "ex7"}  # sets whose "French" pictures show the English cards
FEW = 2  # cards from which a word is made
LIKE = 0.4  # agreement from which a card in another language is laid on the design: the letters differ, the plate is the same
WORKERS = 3
SHORTEST = 20  # px of bars.TWICE, a narrower piece is the edge of the bar
WORD_GAP = 12  # px of bars.TWICE, wider than between two words


def design(c: Card) -> str | None:
    """Which design a card has; None: not a Trainer or Energy card, or not known."""
    category = c.meta["category"]
    kind = c.meta.get("trainerType") or c.meta.get("energyType") or "-"
    key = (c.series, c.lang, category, kind)
    if category == "Pokemon" or c.uid.endswith("/S5a/065") or c.set["id"] == "S-P" or any(key[:n] in WRONG for n in (2, 3, 4)):
        return None
    name = era(c) or next((e for kit, e in KITS.items() if c.set["id"].startswith(kit)), None)
    if c.set["id"] == "xy12" or (c.set["id"] == "xyp" and c.name == "Gym Badge"):
        name = "evolutions"
    name = {"neo": "base", "ex-e": "ex"}.get(name or "", name)
    return f"{category} {name}" if f"{category} {name}" in bars.DESIGNS else None


def printed(c: Card, name: str) -> str:
    """The kind that is printed in the bar, which is not always what the metadata says; looked up on the median pictures."""
    category, style = name.split()
    kind = c.meta.get("trainerType") or c.meta.get("energyType") or "-"
    if (number := "/".join(c.uid.split("/")[-2:])) in PRINTED:
        return PRINTED[number]
    if category == "Energy":  # elsewhere it is not in the bar; some special ones are listed as "Normal"
        basic = kind == "Normal" and (c.lang not in ("en", *WESTERN) or c.name.startswith("Basic"))
        return ("Basic" if basic else "Special") if style == "sv" else ""
    if style == "evolutions":
        return "Supporter" if kind == "Supporter" else "Item"
    if style == "base":
        return "Stadium" if kind == "Stadium" else ""
    if style in ("ecard", "ex") and re.search("Cube|Sphere|Plate|Technical Machine", c.name):
        kind = "Technical Machine"
    if style in ("ecard", "ex", "dp", "hgss") and kind in ("Item", "-", "Special"):
        return ""
    return {"Tool": "Item" if style in ("bw", "sm", "swsh") else "Pokémon Tool"}.get(kind, kind)


def grouped(found: list[Card]) -> dict[str, dict[str, dict[str, list[Card]]]]:
    """Design -> language -> printed kind -> cards."""
    out: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for c in found:
        if name := design(c):
            out[name][c.lang][printed(c, name)].append(c)
    return out


def translated(there: list[Card]) -> list[Card]:
    """The Trainer and Energy cards in the other western languages, as `cards` gives one picture of each card, mostly the English one."""
    out, known = [], {(c.uid, c.lang) for c in there}
    for c in records():
        if c.folder == "data" and c.meta["category"] != "Pokemon":
            for lang in WESTERN:
                low = COLLECTION / f"cache/images/{lang}/{c.series}/{c.set['id']}/{c.number}.low.webp"
                if (c.uid, lang) not in known and low.exists():
                    out.append(replace(c, lang="en" if c.set["id"] in ENGLISH else lang, low=low))
    return out


def like_known(img: np.ndarray, name: str) -> np.ndarray | None:
    """The card moved and scaled so that its bar lies where the design says, by the drawings in `bars.DATA`; None if that is not sure.
    Scans of other languages are cut differently, and the small words would lie elsewhere."""
    score, _, _, (x, y, w, h) = bars.compare(img, [name])
    if score < LIKE:
        return None
    x0, y0, x1, y1 = bars.DESIGNS[name].box
    fx, fy = w * bars.SIZE[0] / (x1 - x0), h * bars.SIZE[1] / (y1 - y0)
    m = np.array([[fx, 0, x * bars.SIZE[0] - fx * x0], [0, fy, y * bars.SIZE[1] - fy * y0]], np.float32)
    return cv2.warpAffine(img, m, bars.SIZE, flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def word_patch(job: tuple[Card, str]) -> np.ndarray | None:
    """The strokes around the small word of a card; None if its bar is not found."""
    cv2.setNumThreads(1)
    c, name = job
    img = load(c.low)
    score, _, _, place = bars.compare(cv2.resize(img, bars.SIZE), [name])
    return bars.strokes(img, bars.DESIGNS[name], place)[0] if score >= bars.SURE else None


def build_words(found: list[Card], pool: ProcessPoolExecutor) -> dict[str, np.ndarray]:
    """The small words in which older cards print their kind, per design, language and kind. Uses the bars in `bars.DATA`.

    Flow:
      1. The median of the cards of a group, moved onto each other.
      2. The word: from the right end to the first wide gap, which leaves out a long name of the card.
    """
    out: dict[str, np.ndarray] = {}
    m = bars.WORD_MOVE
    for name, languages in sorted(grouped(found).items()):
        if bars.DESIGNS[name].word is None:
            continue
        kinds, places, drawings = [], [], []
        for by in languages.values():
            for kind, all_ in sorted(by.items()):
                if len(all_) < FEW or (not kind and name not in ("Trainer dp", "Trainer hgss")):  # those print "Trainer" where others have the kind
                    continue
                # 1.
                stack = [p for p in pool.map(word_patch, [(c, name) for c in all_[:: max(1, len(all_) // MOST)][:MOST]], chunksize=4) if p is not None]
                if len(stack) < FEW:
                    continue
                middle = np.median(stack, axis=0)
                for _ in range(2):
                    moved = []
                    for p in stack:
                        x, y = cv2.minMaxLoc(cv2.matchTemplate(p, middle[m:-m, m:-m], cv2.TM_CCOEFF_NORMED))[3]
                        moved.append(cv2.warpAffine(p, np.array([[1, 0, m - x], [0, 1, m - y]], np.float32), p.shape[::-1], borderMode=cv2.BORDER_REPLICATE))
                    middle = np.median(moved, axis=0).astype(np.float32)
                core = middle[m:-m, m:-m]

                # 2.
                ink = -core > 0.35 * np.percentile(-core, 99)
                columns, rows = np.flatnonzero(ink.any(0)), np.flatnonzero(ink.sum(1) > 2)
                pieces = [p for p in np.split(columns, np.flatnonzero(np.diff(columns) > WORD_GAP) + 1) if p[-1] - p[0] >= SHORTEST]
                if not pieces:
                    continue
                x0, y0, x1, y1 = max(0, pieces[-1][0] - 3), max(0, rows[0] - 2), min(core.shape[1], pieces[-1][-1] + 4), min(core.shape[0], rows[-1] + 3)
                part = core[y0:y1, x0:x1]
                kinds.append(kind)
                places.append((x0, y0, x1, y1))
                drawings.append(np.rint(part * 100 / np.abs(part).max()).astype(np.int8))
        if drawings:
            out |= {f"{name}/words": np.array(kinds), f"{name}/word-places": np.array(places)} | {f"{name}/word{i}": d for i, d in enumerate(drawings)}
    return out


def piece(job: tuple[Card, str]) -> np.ndarray | None:
    """The edge map of a card's bar with room around it; None if it cannot be laid on the design."""
    cv2.setNumThreads(1)
    c, name = job
    (x0, y0, x1, y1), m = bars.DESIGNS[name].box, bars.MOVE
    img = loosened(c, load(c.low))
    if c.lang in WESTERN and (img := like_known(img, name)) is None:
        return None
    return cv2.copyMakeBorder(edge_map(img), m, m, m, m, cv2.BORDER_REPLICATE)[y0:y1 + 2 * m, x0:x1 + 2 * m]


def aligned(stack: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """The pieces without their room, each moved to where it is most like the median."""
    (h, w), m = size, bars.MOVE
    out = stack[:, m:m + h, m:m + w]
    for _ in range(2):
        middle = np.maximum(np.median(out, axis=0), 1)
        matcher = Matcher(middle[None])
        moved = []
        for s in stack:
            scores = matcher.scores(s)[0]
            y, x = np.unravel_index(scores.argmax(), scores.shape)
            moved.append(s[y:y + h, x:x + w])
        out = np.stack(moved)
    return out


def build(found: list[Card], pool: ProcessPoolExecutor) -> dict[str, np.ndarray]:
    """The drawings of all designs.

    Flow, per design and language:
      1. The median per kind, from cards moved onto each other.
      2. Compared are the pixels that are steady on the cards of every kind, and those in which the kinds differ, on all of them the same
         ones, so that the kinds can be compared with each other.
    """
    out: dict[str, np.ndarray] = {}
    for name, languages in sorted(grouped(found).items()):
        box = bars.DESIGNS[name].box
        size = box[3] - box[1], box[2] - box[0]
        shape = np.zeros(size, np.uint8)
        inside = (np.array(bars.DESIGNS[name].outline) * np.array(bars.SIZE) / bars.FULL - box[:2]).round().astype(np.int32)
        cv2.fillPoly(shape, [inside], 1)
        shape = cv2.dilate(shape, np.ones((3, 3), np.uint8)) > 0
        kinds, groups, drawings, zones = [], [], [], []
        for by in languages.values():
            # 1.
            made = {}
            for kind, all_ in sorted(by.items()):
                if len(all_) >= FEWEST:
                    chosen = all_[:: max(1, len(all_) // MOST)][:MOST]
                    pieces = [p for p in pool.map(piece, [(c, name) for c in chosen], chunksize=8) if p is not None]
                    if len(pieces) < FEWEST:
                        continue
                    stack = aligned(np.stack(pieces), size)
                    middle = np.median(stack, axis=0)
                    made[kind] = middle, np.abs(stack - middle).mean(0) < STEADY
            if not made:
                continue
            # 2.
            middles = np.stack([m for m, _ in made.values()])
            differs = cv2.dilate((np.ptp(middles, axis=0) > DIFFERENT).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
            differs &= shape
            steady = np.all([s for _, s in made.values()], axis=0)
            compared = shape & (steady | differs)
            for kind, (middle, _) in made.items():
                kinds.append(kind)
                groups.append(len(zones))
                drawings.append(np.rint(np.maximum(middle, 1) * compared))
            zones.append(differs)
        if drawings:
            out |= {f"{name}/kinds": np.array(kinds), f"{name}/groups": np.array(groups, np.uint8), f"{name}/edges": np.stack(drawings).astype(np.uint8),
                    f"{name}/zones": np.stack(zones).astype(np.uint8)}
    return out


def sheet(data: dict[str, np.ndarray]) -> None:
    """All drawings with their names, to look at."""
    tiles = []
    for name in bars.DESIGNS:
        for kind, group, t in zip(data.get(f"{name}/kinds", []), data.get(f"{name}/groups", []), data.get(f"{name}/edges", [])):
            big = np.zeros((104, 500), np.uint8)
            t = cv2.resize(t * 4, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
            big[:t.shape[0], :t.shape[1]] = t[:104]
            tiles.append(titled(cv2.cvtColor(big, cv2.COLOR_GRAY2BGR), f"{name} {group}: {kind or '-'}"))
        for i, kind in enumerate(data.get(f"{name}/words", [])):
            big = np.full((104, 500), 128, np.uint8)
            t = cv2.resize(np.clip(128 + 1.2 * data[f"{name}/word{i}"].astype(np.float32), 0, 255).astype(np.uint8), None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
            big[:t.shape[0], :t.shape[1]] = t
            tiles.append(titled(cv2.cvtColor(big, cv2.COLOR_GRAY2BGR), f"{name}, word: {kind or '-'}"))
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 4)
    cv2.imwrite(str(OUT / "bars.png"), np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)]))


def answer(job: tuple[Card, str]) -> tuple[str | None, float, str, str]:
    """(name, agreement, design, era) that `bars.find` gives for a card, the era recognised as in info.py."""
    cv2.setNumThreads(1)
    if bars.DATA != HALF:
        bars.DATA = HALF
        bars.known.cache_clear()
        bars.words.cache_clear()
    c, view = job
    img = load(c.low)
    if view == "photo":
        rng = np.random.default_rng([ord(x) for x in c.uid])
        img = soft(cut(img, rng), rng)
    e = recognise(img)
    got = bars.find(img, e.name, e.category) if e and e.category in ("Trainer", "Energy") else None
    if got and (kind := bars.beside(img, *got)):
        return f"{got[0].name}, {kind.name}", got[0].score, got[1], str(e and f"{e.name}/{e.category}")
    return (got[0].name, got[0].score, got[1], str(e and f"{e.name}/{e.category}")) if got else (None, 0.0, "", str(e and f"{e.name}/{e.category}"))


def test(found: list[Card], pool: ProcessPoolExecutor) -> None:
    """How often the bar and its kind are right on cards that the drawings were not made from, as scans and softened like photos."""
    rng = np.random.default_rng(0)
    chosen = [(c, name, kind) for name, languages in grouped(found).items() for by in languages.values() for kind, all_ in by.items()
              for c in [all_[i] for i in rng.permutation(len(all_))[:TESTED]]]
    others = [c for c in found if c.meta["category"] == "Pokemon"]
    others = [others[i] for i in rng.permutation(len(others))[:500]]
    for view in ("scan", "photo"):
        got = list(pool.map(answer, [(c, view) for c, _, _ in chosen], chunksize=10))
        seen = Counter()
        wrong, missed, without = [], [], Counter()
        for (c, name, kind), (says, score, style, e) in zip(chosen, got):
            category = name.split()[0]
            seen["all"] += 1
            if says is None:
                missed.append((c.uid.split("/", 1)[1], name, e))
                continue
            seen["found"] += 1
            seen["design"] += style == name
            seen["category"] += says.split(",")[0] == category
            if kind:
                seen["with kind"] += 1
                seen["kind answered"] += "," in says
                without[f"{name}, {c.lang}"] += "," not in says
            if "," in says and says != f"{category}, {kind}":
                seen["kind wrong"] += 1
                wrong.append((c.uid.split("/", 1)[1], f"{name}, {kind}", says, round(score, 2)))
        print(f"\n{view}: {dict(seen)}\n  not found {len(missed)}: {missed[:14]}\n  most often: {Counter(m[1:] for m in missed).most_common(6)}\n  wrong kind: {wrong[:14]}\n  kind not told: {[w for w in without.most_common(14) if w[1]]}", flush=True)
    got = list(pool.map(answer, [(c, "scan") for c in others], chunksize=10))
    print(f"\non {sum(g[0] is not None for g in got)} of {len(others)} Pokémon cards:", [(c.uid.split("/", 1)[1], g) for c, g in zip(others, got) if g[0]][:8])


def use(path: Path) -> None:
    """For a new process: which drawings count as the known ones."""
    bars.DATA = path


def save(path: Path, found: list[Card], pool: ProcessPoolExecutor) -> dict[str, np.ndarray]:
    """The drawings of the bars, and with them, as they tell where a word is, the words."""
    bars.DATA = path
    first = [c for c in found if c.lang not in WESTERN]
    np.savez_compressed(path, **build(first, pool))
    # The other languages are laid on these, in processes that have not loaded anything yet.
    with ProcessPoolExecutor(WORKERS, initializer=use, initargs=(path,)) as second:
        data = build(found, second)
    np.savez_compressed(path, **data)
    with ProcessPoolExecutor(WORKERS, initializer=use, initargs=(path,)) as third:
        data |= build_words(found, third)
    np.savez_compressed(path, **data)
    return data


def main() -> None:
    cv2.setNumThreads(1)
    found = cards()
    found += translated(found)
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(2) as pool:
        if "test" in sys.argv:
            save(HALF, found[::2], pool)
        else:
            data = save(bars.DATA, found, pool)
            sheet(data)
            print(f"{bars.DATA.relative_to(ROOT)}: {bars.DATA.stat().st_size / 1000:.0f} kB,", {n: len(data[f'{n}/kinds']) for n in bars.DESIGNS if f"{n}/kinds" in data})
    if "test" in sys.argv:
        with ProcessPoolExecutor(WORKERS) as pool:
            test(found[1::2], pool)


if __name__ == "__main__":
    main()
