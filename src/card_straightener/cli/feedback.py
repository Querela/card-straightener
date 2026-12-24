"""Record and re-check human feedback on extraction results (data/feedback.jsonl).

  # rate the result of an image (snapshot from out/cards/manifest.jsonl, else a fresh run)
  uv run card-straightener feedback add examples/image09.jpg bad --notes "bottom cut by stand" --tags stand
  # give corrected corners (TL TR BR BL); also stored as benchmark ground truth
  uv run card-straightener feedback add examples/image09.jpg bad --corners 238,76 967,91 961,1130 225,1128
  uv run card-straightener feedback list
  # re-run the current code on every rated image and show what changed
  uv run card-straightener feedback check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from card_straightener import PROJECT_ROOT
from card_straightener.feedback import (RATINGS, add_feedback, latest_by_source, load_feedback,
                                        upsert_annotation)
from card_straightener.imageio import read_jsonl
from card_straightener.pipeline import Options, corner_error, process


def manifest_record(image: Path, manifest: Path) -> dict | None:
    """Latest record for an image in a card-straightener extract manifest (what the user looked at)."""
    found = None
    for row in read_jsonl(manifest):
        if Path(row.get("source", "")).resolve() == image.resolve():
            found = row
    return found


def cmd_add(args) -> int:
    record = manifest_record(args.image, args.manifest)
    if record is None:  # not extracted yet: snapshot the current code's result
        record = process(args.image, Options()).to_json()
    entry = add_feedback(args.image, args.rating, record, args.notes, args.tags.split(",") if args.tags else [])
    print(f"saved {entry['rating']} for {entry['source']} (commit {entry['commit']})")
    if args.corners:
        quad = [[float(v) for v in c.split(",")] for c in args.corners]
        if len(quad) != 4:
            print("--corners needs 4 points: TL TR BR BL as x,y", file=sys.stderr)
            return 2
        upsert_annotation(args.image, quad, args.notes, card=args.card)
        print(f"reference corners updated; current result is off by {corner_error(np.array(record['quad']), np.array(quad)):.2%}")
    return 0


def cmd_list(args) -> int:
    for e in load_feedback():
        if args.rating and e["rating"] != args.rating:
            continue
        if args.source and args.source not in e["source"]:
            continue
        tags = f" [{','.join(e['tags'])}]" if e["tags"] else ""
        print(f"{e['time']}  {e['rating']:4s}  {e['source']}{tags}  {e['notes']}  ({e['commit']})")
    return 0


# unused (2026-12-25, args): main calls every subcommand's function with the parsed arguments
def cmd_check(args) -> int:
    """Re-run every rated image: a changed 'bad' result needs a new look, a changed 'good' one may be a regression."""
    for source, e in sorted(latest_by_source(load_feedback()).items()):
        path = PROJECT_ROOT / source
        if not path.exists():
            print(f"missing  {source}")
            continue
        now = process(path, Options()).to_json()
        old_quad = e["result"].get("quad")
        shift = corner_error(np.array(now["quad"]), np.array(old_quad)) if old_quad else float("nan")
        changed = shift > 0.01
        if e["rating"] == "good":
            status = "REGRESSION?" if changed else "same"
        elif e["rating"] == "bad":
            status = "changed, re-rate" if changed else "still bad"
        else:
            status = "changed" if changed else "same"
        warn_old = set(e["result"].get("warnings", []))
        warn_new = {w["code"] for w in now["warnings"]}
        wdiff = ""
        if warn_old != warn_new:
            wdiff = f"  warnings +{sorted(warn_new - warn_old)} -{sorted(warn_old - warn_new)}"
        print(f"{e['rating']:4s} {status:17s} shift {shift:6.2%}  {source}{wdiff}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="rate the current result for an image")
    a.add_argument("image", type=Path)
    a.add_argument("rating", choices=RATINGS)
    a.add_argument("--notes", default="")
    a.add_argument("--tags", default="", help="comma separated, e.g. stand,glare,corner")
    a.add_argument("--manifest", type=Path, default=PROJECT_ROOT / "out/cards/manifest.jsonl",
                   help="take the rated result from this manifest (default: out/cards/manifest.jsonl)")
    a.add_argument("--corners", nargs=4, metavar="X,Y", help="correct corners TL TR BR BL in original pixels")
    a.add_argument("--card", type=int, default=1, metavar="N",
                   help="with --corners: which card of the photo they belong to (default 1; the record of that "
                        "card is replaced, the old one goes to annotations.history.jsonl)")
    a.set_defaults(func=cmd_add)
    ls = sub.add_parser("list", help="show stored feedback")
    ls.add_argument("--rating", choices=RATINGS)
    ls.add_argument("--source", help="substring filter on the image path")
    ls.set_defaults(func=cmd_list)
    c = sub.add_parser("check", help="re-run rated images with the current code and compare")
    c.set_defaults(func=cmd_check)
    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
