"""Compare ways to find the outline of a card on all photos with known corners: is another way better, and for which cards worse?

Ways: normal, check (Options.check, plan 59), official (--official), finder (--card-model), both (the last two). The error is the
largest corner distance as a share of the card's diagonal, per annotated card; a card that was not found is *missed*.

  uv run scripts/outline_ways.py --quick                          # a fixed sample, about 1 min
  uv run scripts/outline_ways.py --part tune --save before        # all cards for setting limits -> out/ways/before.jsonl
  uv run scripts/outline_ways.py --part tune --against before     # which cards changed since then
  uv run scripts/outline_ways.py --part tune --cut 0.05           # one side of the card cut off by 5 % of its width

Parts: limits are set on `tune`; `test` is for the final numbers only. The photos of examples_* are private, so results stay in out/.
"""

from __future__ import annotations

import argparse
import gc
import json
import multiprocessing as mp
import time
from pathlib import Path

import few_threads  # before NumPy

import cv2
import numpy as np

from card_straightener import finder
from card_straightener.imageio import LoadedImage, from_pixels, load_image, read_jsonl
from card_straightener.picks import pair_cards
from card_straightener.pipeline import DetectionError, Options, corner_error, detect, finish

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "ways"
WAYS = {"normal": {"check": False}, "check": {"check": True}, "check-alone": {"check": True}, "official": {"check": False, "official": True},
        "finder": {"check": False, "finder": True}, "both": {"check": False, "official": True, "finder": True}}
INSTALLED = finder.available  # the way check-alone runs as if the card finder's model were not installed
SIDES = ("top", "right", "bottom", "left")
# Seen in the trial before plan 59, so no longer good for the final numbers.
SEEN = {"30th-12", "30th-14", "dp1-82", "ex7-82", "me3-108", "g1-68", "gym1-93", "bw9-116", "base5-57", "base1-50", "gym1-24"}
# One of each kind: good, inner frame, overlapping, custom with and without a known frame, tight crop.
QUICK = {"foto02.jpg", "foto03.jpg", "foto09.jpg", "image08.jpg", "image10.jpg", "image13.jpg", "image22.webp", "image25.webp", "me3-108.jpg", "gym1-93.jpg"}


def photos(part: str, synthetic: Path | None) -> list[tuple[str, str, list]]:
    """(set, path, quads of all annotated cards) of the photos of a part that exist here."""
    out: dict[str, tuple[str, str, list]] = {}

    def add(name: str, file: Path, wanted=lambda stem: True) -> None:
        for row in read_jsonl(file) if file.exists() else []:
            if (ROOT / row["path"]).exists() and wanted(Path(row["path"]).stem):
                out.setdefault(row["path"], (name, row["path"], []))[2].append(row["quad"])

    miror = ROOT / "examples_miror"
    test = {ln.split(".jpg")[0] for ln in (miror / "annotate.txt").read_text().splitlines() if ln.endswith(" test")} if miror.exists() else set()
    test -= SEEN
    if part != "test":
        add("examples", ROOT / "data" / "annotations.jsonl")
        add("official", ROOT / "examples_official" / "annotations.jsonl")
        add("miror", miror / "annotations.jsonl", lambda s: s not in test)
    if part != "tune":
        add("miror-test", miror / "annotations.jsonl", lambda s: s in test)
        if synthetic:
            for row in read_jsonl(synthetic / "truth.jsonl"):
                p = str((synthetic / row["name"]).resolve())
                out[p] = ("synthetic", p, [row["quad"]])
    return [v for v in out.values() if part != "quick" or Path(v[1]).name in QUICK]


def cut_off(image: LoadedImage, quad: np.ndarray, side: int, share: float) -> tuple[LoadedImage, np.ndarray]:
    """The photo without what lies beyond a line through the card, `share` of its width inside one side, and the corners there."""
    (x0, y0), (x1, y1), (w, h) = quad.min(0), quad.max(0), image.size
    d = share * min(x1 - x0, y1 - y0)
    a, b, c, e = 0, 0, w, h
    if side == 0:
        b = int(max(y0 + d, 0))
    elif side == 1:
        c = int(min(x1 - d, w))
    elif side == 2:
        e = int(min(y1 - d, h))
    else:
        a = int(max(x0 + d, 0))
    return from_pixels(image.bgr[b:e, a:c, ::-1], name=image.path.name), quad - (a, b)


def run(task: tuple[str, str, list, list[str], float]) -> list[dict]:
    """All ways on one photo, a row per way and annotated card. One card at a time is kept, as some photos have 40 megapixels."""
    cv2.setNumThreads(2)
    name, path, quads, ways, cut = task
    image, refs = load_image(ROOT / path), [np.array(q, float) for q in quads]
    label = Path(path).name
    if cut:
        # The side changes from photo to photo, always the same one for the same photo.
        side = sum(map(ord, label)) % 4
        image, ref = cut_off(image, refs[0], side, cut)
        refs, label = [ref], f"{label} ({SIDES[side]} cut)"
    rows = []
    for way in ways:
        t = time.perf_counter()
        found: list[tuple[np.ndarray, dict]] = []
        finder.available = INSTALLED if way != "check-alone" else lambda: False
        try:
            det = detect(image, Options(classify=False, single=bool(cut), **WAYS[way]))
            for k in det.cards or [None]:
                r = finish(det, k.candidate if k else None, k.rank if k else 1)
                found.append((r.quad, {"codes": r.analysis.codes, "check": r.steps.to_json().get("check")}))
                del r
            del det
        except DetectionError:
            pass
        gc.collect()
        seconds = round(time.perf_counter() - t, 2)
        pairs = {j: i for i, j, _ in pair_cards([f[0] for f in found], refs)}
        for j, ref in enumerate(refs):
            hit = pairs.get(j)
            rows.append({"set": name, "card": f"{label}#{j + 1}", "way": way, "found": len(found), "s": seconds,
                         "error": None if hit is None else round(corner_error(found[hit][0], ref), 5), **(found[hit][1] if hit is not None else {})})
    return rows


def table(rows: list[dict], ways: list[str]) -> None:
    for name in dict.fromkeys(r["set"] for r in rows):
        print(f"\n{name}")
        for way in ways:
            mine = [r for r in rows if r["set"] == name and r["way"] == way]
            e = np.array([r["error"] for r in mine if r["error"] is not None] or [np.nan])
            times = {r["card"].split("#")[0]: r["s"] for r in mine}
            print(f"  {way:9} {len(mine):3} cards  missed {sum(r['error'] is None for r in mine):2}  mean {e.mean():6.2%}  median {np.median(e):6.2%}  "
                  f"< 1 %: {(e < 0.01).sum():3}  < 2 %: {(e < 0.02).sum():3}  worst {e.max():6.1%}  {np.mean(list(times.values())):5.1f} s per photo")


def changes(old: dict[str, dict], new: dict[str, dict], what: str, least: float = 0.001) -> None:
    """The cards whose error differs, those that got worse first."""
    num = {True: 9.0}
    diff = [(num.get(n["error"] is None, n["error"]) - num.get(old[k]["error"] is None, old[k]["error"]), k) for k, n in new.items() if k in old]
    diff = sorted((d for d in diff if abs(d[0]) > least), reverse=True)
    print(f"\n{what}: {sum(d > 0 for d, _ in diff)} worse, {sum(d < 0 for d, _ in diff)} better, {len(new) - len(diff)} the same")
    show = lambda r: "missed" if r["error"] is None else f"{r['error']:.2%}"  # noqa: E731
    for d, k in diff:
        print(f"  {'WORSE ' if d > 0 else 'better'} {k}: {show(old[k])} -> {show(new[k])}  {new[k].get('check') or ''}")


def details(rows: list[dict]) -> None:
    for r in sorted(rows, key=lambda r: -(r["error"] or 9)):
        c = r.get("check") or {}
        print(f"  {r['card'][:34]:34} {r['way']:7} {'missed' if r['error'] is None else format(r['error'], '.2%'):>7}  {r['s']:4.1f} s  {c.get('chosen')}  {c.get('similarity')}")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--part", choices=("tune", "test", "all"), default="tune")
    p.add_argument("--quick", action="store_true", help="only a fixed sample of 10 photos")
    p.add_argument("--ways", default="normal,check", help=f"comma-separated, of {', '.join(WAYS)}")
    p.add_argument("--only", help="photos whose name contains this")
    p.add_argument("--cut", type=float, default=0.0, metavar="SHARE", help="cut off one side of the (first) card by this share of its width")
    p.add_argument("--synthetic", type=Path, help="folder with truth.jsonl (card-straightener synth), for the part test")
    p.add_argument("--jobs", type=int, default=2, help="processes; each needs up to 1.5 GB for large photos")
    p.add_argument("--save", metavar="NAME", help="write out/ways/NAME.jsonl")
    p.add_argument("--resume", action="store_true", help="with --save: only the photos that are not in the file yet")
    p.add_argument("--against", metavar="NAME", help="list the changes since out/ways/NAME.jsonl")
    p.add_argument("--details", action="store_true", help="a line per card with the similarities the check compared")
    few_threads.add_option(p)
    a = p.parse_args()
    ways = a.ways.split(",")
    todo = [(*t, ways, a.cut) for t in photos("quick" if a.quick else a.part, a.synthetic) if not a.only or a.only in Path(t[1]).name]
    todo.sort(key=lambda t: -Path(ROOT / t[1]).stat().st_size)  # large ones first, so that none is left for the end
    rows: list[dict] = []
    saved = OUT / f"{a.save}.jsonl" if a.save else None
    if saved:
        OUT.mkdir(parents=True, exist_ok=True)
        if a.resume and saved.exists():
            rows = [json.loads(line) for line in saved.read_text().splitlines()]
            done = {r["card"].split("#")[0].split(" (")[0] for r in rows}
            todo = [t for t in todo if Path(t[1]).name not in done]
        else:
            saved.write_text("")
    with mp.get_context("spawn").Pool(min(a.jobs, len(todo) or 1)) as pool:
        for part in pool.imap_unordered(run, todo):
            rows += part
            if saved:  # as they come, so a long run can be watched and continued
                with saved.open("a") as fh:
                    fh.writelines(json.dumps(r) + "\n" for r in part)
    table(rows, ways)
    by = {w: {r["card"]: r for r in rows if r["way"] == w} for w in ways}
    if a.details:
        details(rows)
    for w in ways[1:]:
        changes(by[ways[0]], by[w], f"{w} against {ways[0]}")
    if a.against:
        old = [json.loads(line) for line in (OUT / f"{a.against}.jsonl").read_text().splitlines()]
        for w in ways:
            changes({r["card"]: r for r in old if r["way"] == w}, by[w], f"{w} against {w} of {a.against}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
