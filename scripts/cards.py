"""Count the cards found in each example photo and compare with the expected count (plan 20).

Expected counts come from the tags in examples/links.jsonl: `"number"` for photos tagged
`multiple` (cards more than 70 % visible), else 1. Official scans (`"official": true`) are left
out. These tags are evaluation metadata only; the pipeline never sees them.

Only the detection stage runs (signals, candidates, card list; no refinement or output), so a
run over all photos takes a few minutes. The main guard is the number of extra cards found on
single-card photos: it must stay 0, since a false warning there hurts the main use case.

  uv run scripts/cards.py --label "baseline"
  uv run scripts/cards.py --no-save image24.webp foto11.jpg   # a few photos, not saved

Each run is saved to data/cards/ (tracked in git) and compared photo by photo with the previous one.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

import few_threads  # before NumPy

from card_straightener.candidates import Candidate, generate_candidates
from card_straightener.cards import find_cards
from card_straightener.feedback import git_commit
from card_straightener.imageio import load_image, read_jsonl
from card_straightener.pipeline import looks_flat
from card_straightener.signals import Signals, compute_signals

ROOT = Path(__file__).resolve().parents[1]
CARDS_DIR = ROOT / "data" / "cards"


def photos(links: Path, examples: Path, names: list[str]) -> list[tuple[Path, int, list[str]]]:
    """(photo, expected card count, tags) for every non-official entry whose file exists."""
    out = []
    for row in read_jsonl(links):
        if row.get("official") is True:
            continue
        path = examples / str(row.get("name"))
        if not path.exists() or (names and path.name not in names):
            continue
        tags = list(row.get("tags", []))
        out.append((path, int(row.get("number", 1)) if "multiple" in tags else 1, tags))
    return out


def found_cards(cands: list[Candidate], sig: Signals, masked: str = "auto") -> list[dict]:
    """The card list of the pipeline (`cards.find_cards`, with its masked pass), primary first."""
    h, w = sig.mag.shape
    return [k.to_json() | {"quad": None} for k in find_cards(cands, math.hypot(w, h), sig, masked)]


def count(path: Path, masked: str = "auto") -> dict:
    t = time.perf_counter()
    image = load_image(path, 1024)
    if looks_flat(image):
        cards = [{"rank": 1, "source": "flat", "rel_score": 1.0}]
    else:
        sig = compute_signals(image.work)
        cards = found_cards(generate_candidates(sig), sig, masked)
    return {"found": len(cards), "cards": cards, "time": round(time.perf_counter() - t, 2)}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="*", help="only these photo file names (default: all)")
    p.add_argument("--links", type=Path, default=ROOT / "examples" / "links.jsonl")
    p.add_argument("--examples", type=Path, default=ROOT / "examples")
    p.add_argument("--label", default="", help="short description of the change being measured")
    p.add_argument("--masked-pass", choices=("auto", "always", "off"), default="auto",
                   help="the masked pass of the card list (as extract --masked-pass; default auto)")
    p.add_argument("--no-save", action="store_true")
    p.add_argument("--compare", type=Path, help="run file to compare with (default: latest)")
    few_threads.add_option(p)
    args = p.parse_args()

    todo = photos(args.links, args.examples, args.names)
    if not todo:
        print("no photos", file=sys.stderr)
        return 1
    results = {}
    for path, expected, tags in todo:
        r = count(path, args.masked_pass) | {"expected": expected, "tags": tags}
        results[path.name] = r
        mark = "" if r["found"] == expected else ("  <-- extra" if r["found"] > expected else "  <-- missed")
        srcs = ", ".join(f"{c['rank']}:{c['source']} ({c['rel_score']:.2f})" for c in r["cards"][1:])
        print(f"{r['found']:2d}/{expected:<2d} {path.name:14s} {r['time']:5.1f}s  [{','.join(tags)}]"
              + (f"  extra: {srcs}" if srcs else "") + mark)

    singles = {k: v for k, v in results.items() if v["expected"] == 1}
    multi = {k: v for k, v in results.items() if v["expected"] > 1}
    summary = {
        "photos": len(results),
        "singles": len(singles),
        "false_extra": sum(max(0, v["found"] - 1) for v in singles.values()),  # must stay 0
        "singles_with_extra": [k for k, v in singles.items() if v["found"] > 1],
        "multi": len(multi),
        "multi_found": sum(min(v["found"], v["expected"]) for v in multi.values()),
        "multi_expected": sum(v["expected"] for v in multi.values()),
        "multi_extra": sum(max(0, v["found"] - v["expected"]) for v in multi.values()),
        "exact": sum(v["found"] == v["expected"] for v in results.values()),
        "time": round(sum(v["time"] for v in results.values()), 1),
    }
    s = summary
    print(f"\nsingles  n={s['singles']}: false extra cards {s['false_extra']}"
          + (f" ({', '.join(s['singles_with_extra'])})" if s["singles_with_extra"] else ""))
    print(f"multi    n={s['multi']}: found {s['multi_found']}/{s['multi_expected']}, extra {s['multi_extra']}")
    print(f"exact count {s['exact']}/{s['photos']}, time {s['time']}s")

    record = {"date": dt.datetime.now().isoformat(timespec="seconds"), "commit": git_commit(), "label": args.label,
              "masked_pass": args.masked_pass,
              "summary": summary, "results": results}
    runs = sorted(CARDS_DIR.glob("*.json")) if CARDS_DIR.exists() else []
    previous = args.compare or (runs[-1] if runs else None)
    if previous:
        old = json.loads(previous.read_text())
        o = old["summary"]
        print(f"\ncompared with {previous.name} ({old.get('label', '')}):")
        print(f"  false extra {o['false_extra']} -> {s['false_extra']}   multi found {o['multi_found']}/{o['multi_expected']} "
              f"-> {s['multi_found']}/{s['multi_expected']}   exact {o['exact']} -> {s['exact']}")
        for k, v in results.items():
            ov = old["results"].get(k)
            if ov and ov["found"] != v["found"]:
                tag = "better" if abs(v["found"] - v["expected"]) < abs(ov["found"] - v["expected"]) else "WORSE"
                print(f"  {tag:6s} {k}: {ov['found']} -> {v['found']} (expected {v['expected']})")
    if not args.no_save and not args.names:
        CARDS_DIR.mkdir(parents=True, exist_ok=True)
        out = CARDS_DIR / f"{dt.datetime.now():%Y%m%d-%H%M%S}.json"
        out.write_text(json.dumps(record, indent=1))
        print(f"\nsaved {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
