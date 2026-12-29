"""How well official cards are recognised after `extract`: compares `info` with what TCGdex says about the card.

For photos of known cards without confirmed corners: if the outline is wrong, the design is not recognised. The
photos and their truth.jsonl (lab/miror) are private and not in git; without them the script says so and stops.

  # 57 cards of all languages, in two processes
  uv run scripts/official.py
  # all cards; the photo as it is; the photo cropped by 12 px on every side
  uv run scripts/official.py --all
  uv run scripts/official.py --input photo
  uv run scripts/official.py --input crop
  # extract --official, compared with the last run without it
  uv run scripts/official.py --official
  # keep the straightened cards: the first run takes about 40 min, later ones only need `info` (about 5 min)
  uv run scripts/official.py --official --all --keep examples_miror/straight
  # only the half for setting limits, or the one for the final numbers
  uv run scripts/official.py --official --half tune --keep examples_miror/straight

Runs are saved in the private folder (<photos>/runs/), as they name the cards, and compared with the last one of
the same kind, card by card.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from multiprocessing import get_context
from pathlib import Path

import cv2

from card_straightener.feedback import git_commit
from card_straightener.imageio import load_image, read_jsonl
from card_straightener.info import inspect
from card_straightener.pipeline import DetectionError, Options, process_image

ROOT = Path(__file__).resolve().parents[1]
EVERY, FIRST = 11, 4  # the sample: every 11th card
CROP = 12  # px per side for --input crop, the best plain crop in a trial (plan 43)
KINDS = ("era", "category", "type", "stage")


def answers(path: Path, source: str, official: bool = False, keep: Path | None = None) -> dict:
    """What is recognised on one photo; `source`: extract, photo or crop. `keep`: folder with the results of extract."""
    t = time.perf_counter()
    kept = keep / f"{path.stem}{'-official' if official else ''}.png" if keep and source == "extract" else None
    if kept and kept.exists():
        card = load_image(kept).bgr
    else:
        image = load_image(path)
        card = image.bgr
        if source == "crop":
            card = card[CROP:-CROP, CROP:-CROP]
        elif source == "extract":
            try:
                card = process_image(image, Options(classify=False, single=True, official=official)).output
            except DetectionError:
                return {"failed": True, "time": time.perf_counter() - t}
        if kept:
            # Under another name first, so that a run that is stopped leaves no half pictures.
            part = kept.with_suffix(".part.png")
            cv2.imwrite(str(part), card)
            part.rename(kept)
    found = inspect(card).record()
    icons = found["icons"]
    out = {"era": found["era"], "category": found["category"], "type": icons["type"], "stage": icons["stage"]}
    return {k: v["name"] if isinstance(v, dict) else v for k, v in out.items()} | {"time": time.perf_counter() - t}


def verdict(kind: str, truth: str | None, answer: str | None) -> str | None:
    """right, wrong or none; None: the card has no such thing."""
    if truth is None:
        return None
    if answer is None:
        return "none"
    a, b = (s.lower().replace(" ", "").replace("ex-e", "ex") for s in (answer, truth))
    return "right" if a == b or (kind == "stage" and a == "stage1or2" and b in ("stage1", "stage2")) else "wrong"


def table(rows: list[dict], results: dict[str, dict]) -> dict[str, dict[str, str]]:
    """Prints the shares per kind and per language; returns the verdicts per photo."""
    verdicts = {r["file"]: {k: v for k in KINDS if (v := verdict(k, r[k], results[r["file"]].get(k)))} for r in rows}
    print(f"\n{'':10s} {'cards':>5s} {'right':>6s} {'wrong':>6s} {'none':>6s}")
    for kind in KINDS:
        c = Counter(v[kind] for v in verdicts.values() if kind in v)
        n = sum(c.values())
        if n:
            print(f"{kind:10s} {n:5d} " + " ".join(f"{c[k] / n:6.0%}" for k in ("right", "wrong", "none")))
    by = defaultdict(list)
    for r in rows:
        by[r["language"]].append(verdicts[r["file"]].get("era") == "right")
    print("era right per language: " + ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in sorted(by.items(), key=lambda x: -len(x[1]))))
    return verdicts


def compare(verdicts: dict, previous: Path) -> None:
    old = json.loads(previous.read_text())
    both = [f for f in verdicts if f in old["verdicts"]]
    print(f"\ncompared with {previous.name} ({old['label']}), {len(both)} cards in both")
    for kind in KINDS:
        pairs = [(f, old["verdicts"][f].get(kind), verdicts[f].get(kind)) for f in both]
        better, worse = ([f for f, a, b in pairs if (a == "right", b == "right") == want] for want in ((False, True), (True, False)))
        if better or worse:
            print(f"  {kind:9s} now right: {len(better)}, no longer: {len(worse)}" + (f" ({', '.join(worse[:8])})" if worse else ""))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--photos", type=Path, default=ROOT / "examples_miror", help="folder with truth.jsonl and the photos")
    p.add_argument("--all", action="store_true", help="all cards instead of the sample")
    p.add_argument("--half", choices=("tune", "test"), help="every second of all cards: tune to set limits, test for the final numbers")
    p.add_argument("--keep", type=Path, help="folder for the straightened cards, used again by later runs without a check whether extract has changed (private, about 0.6 GB for all)")
    p.add_argument("--input", choices=("extract", "photo", "crop"), default="extract", help="what info gets to see")
    p.add_argument("--official", action="store_true", help="extract with the known designs of official cards")
    p.add_argument("--label", default="", help="short description of the change being measured")
    p.add_argument("--jobs", type=int, default=2, help="processes, about 0.5 GB each (default 2)")
    p.add_argument("--no-save", action="store_true")
    args = p.parse_args()

    rows = read_jsonl(args.photos / "truth.jsonl")
    if not rows:
        print(f"no {args.photos / 'truth.jsonl'}: the photos are private (see lab/miror/README.md)")
        return 0
    if args.half:
        rows = rows[args.half == "test"::2]
    elif not args.all:
        rows = rows[FIRST::EVERY]
    if args.keep:
        args.keep.mkdir(parents=True, exist_ok=True)
    # Each process computes on few threads, else they only get in each other's way. NumPy reads this when it is loaded.
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    start = time.perf_counter()
    with ProcessPoolExecutor(args.jobs, get_context("spawn"), initializer=cv2.setNumThreads, initargs=(3,)) as pool:
        found = pool.map(partial(answers, source=args.input, official=args.official, keep=args.keep), [args.photos / r["file"] for r in rows])
        results = {r["file"]: a for r, a in zip(rows, found)}
    print(f"{args.input}{' --official' if args.official else ''}: {len(rows)} cards in {time.perf_counter() - start:.0f} s, "
          f"{sum(a['time'] for a in results.values()) / len(rows):.1f} s per card, {sum('failed' in a for a in results.values())} without an outline")
    verdicts = table(rows, results)
    runs = args.photos / "runs"
    earlier = sorted(runs.glob(f"*-{args.input}.json"))
    if earlier:
        compare(verdicts, earlier[-1])
    if not args.no_save:
        runs.mkdir(exist_ok=True)
        out = runs / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{args.input}.json"
        out.write_text(json.dumps({"commit": git_commit(), "label": args.label, "results": results, "verdicts": verdicts}, indent=1))
        print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
