#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
#   "pillow>=11.3",  # AVIF support
#   "onnxruntime>=1.18",  # only used for entries recorded with --depth
# ]
# ///
"""Guard results that are known to be good against regressions (data/regression.jsonl).

Each entry stores the final fit of one photo: the quad, the bend profiles, the corner
radius and the resulting outline (the exact output crop, as in debug tile 1b) sampled as
points in photo coordinates. `check` re-runs the current code and compares the outlines
point by point; the deviation is the largest distance between corresponding points.

  # record (or update) entries from the current code's results
  uv run scripts/regression.py record examples/image02.jpg examples/image03.avif ...
  uv run scripts/regression.py record --depth examples/image26.webp
  # re-run every entry and compare
  uv run scripts/regression.py check
  uv run scripts/regression.py check --only image10 --tolerance 3
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from card_straightener.feedback import git_commit, rel_path  # noqa: E402
from card_straightener.imageio import read_jsonl  # noqa: E402
from card_straightener.outline import OutlineModel  # noqa: E402
from card_straightener.pipeline import Options, Result, process  # noqa: E402

FILE = ROOT / "data" / "regression.jsonl"
# Outline sampling: points per straight side and per corner arc (stored, so the comparison
# does not depend on the sampling code of a later version).
N_SIDE, N_ARC = 12, 5


def outline(r: Result) -> np.ndarray:
    return OutlineModel.of(r).polygon(N_SIDE, N_ARC)


def entry(path: Path, depth: bool, r: Result, note: str) -> dict:
    return {
        "source": rel_path(path),
        "depth": depth,
        "quad": np.round(r.quad, 2).tolist(),
        "bend": [np.round(np.asarray(p, float), 5).tolist() for p in r.bend.profiles],
        "radius_ratio": r.analysis.metrics.get("corner_radius"),
        "outline": np.round(outline(r), 2).tolist(),
        "detector": r.candidates[0].source if r.candidates else "flat",
        "commit": git_commit(),
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "note": note,
    }


def load() -> list[dict]:
    return list(read_jsonl(FILE)) if FILE.exists() else []


def cmd_record(args) -> int:
    rows = {(e["source"], e["depth"]): e for e in load()}
    for path in args.images:
        r = process(path, Options(depth=args.depth))
        e = entry(path, args.depth, r, args.note)
        rows[(e["source"], e["depth"])] = e
        print(f"recorded {e['source']}{' (depth)' if args.depth else ''}: {e['detector']}")
    with FILE.open("w", encoding="utf-8") as f:
        for e in sorted(rows.values(), key=lambda e: (e["source"], e["depth"])):
            f.write(json.dumps(e) + "\n")
    return 0


def cmd_check(args) -> int:
    worst, failed = 0.0, []
    for e in load():
        if args.only and not any(o in e["source"] for o in args.only):
            continue
        path = ROOT / e["source"]
        if not path.exists():
            print(f"missing   {e['source']}")
            continue
        r = process(path, Options(depth=e["depth"]))
        old, new = np.array(e["outline"]), outline(r)
        quad = np.array(e["quad"])
        diag = math.hypot(*(quad[2] - quad[0]))
        dist = np.linalg.norm(new - old, axis=1)
        dev = float(dist.max())
        rel = dev / diag
        limit = max(args.tolerance, args.relative * diag)
        ok = dev <= limit
        worst = max(worst, rel)
        if not ok:
            failed.append(e["source"])
        # Where the largest deviation is: the side (or corner) of the outline point.
        n_part = len(old) // 4
        k = int(dist.argmax())
        part = ("TL", "top", "TR", "right", "BR", "bottom", "BL", "left")[2 * (k // n_part) + (k % n_part >= N_ARC)]
        tag = f"{e['source']}{' (depth)' if e['depth'] else ''}"
        print(f"{'ok' if ok else 'CHANGED':8s}  max {dev:6.2f} px ({rel:6.3%}) at {part:6s} mean {dist.mean():5.2f} px  {tag}")
    print(f"{len(failed)} changed beyond the tolerance" + (f": {', '.join(failed)}" if failed else "")
          + f"; worst {worst:.3%} of the diagonal")
    return 1 if failed else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record", help="store the current results of images as known good")
    r.add_argument("images", nargs="+", type=Path)
    r.add_argument("--depth", action="store_true", help="run with the depth model (stored per entry)")
    r.add_argument("--note", default="")
    r.set_defaults(func=cmd_record)
    c = sub.add_parser("check", help="re-run all entries and compare their outlines")
    c.add_argument("--only", nargs="+", help="substrings of the sources to check")
    c.add_argument("--tolerance", type=float, default=2.0, help="allowed deviation in photo px (default 2)")
    c.add_argument("--relative", type=float, default=0.0015,
                   help="or this fraction of the card diagonal, whichever is larger (default 0.15%%)")
    c.set_defaults(func=cmd_check)
    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
