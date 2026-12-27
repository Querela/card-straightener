"""Compare what `card-straightener info` recognises now with the boxes that a person has checked (data/info-boxes.jsonl).

The records come from the card info page (*Edit*, *Keep as test data*). A picture is found by its content, in the given
folders. Each box is compared as it was recognised when it was kept ("then") and as it is recognised now. px: the
largest difference of a side on a card 600 px wide; IoU: the shared area, 1 is the same. It only reports.

  # the pictures in examples/, about 0.4 s each
  uv run scripts/info_boxes.py check
  # other folders, and every box instead of only those that differ
  uv run scripts/info_boxes.py check examples ~/cards --all
"""

from __future__ import annotations

import argparse
import statistics
from collections import defaultdict
from pathlib import Path

from card_straightener.boxes import INFO_BOXES_FILE, boxes, compare
from card_straightener.imageio import file_sha256, iter_images, load_image, read_jsonl
from card_straightener.info import inspect

ROOT = Path(__file__).resolve().parents[1]
FINE = 3.0  # px; a box that is nearer is not listed


def text(row: dict | None) -> str:
    if row is None:
        return "-"
    return f"{row['px']:5.1f} px  IoU {row['iou']:.2f}" if row["state"] == "found" else row["state"]


def cmd_check(args: argparse.Namespace) -> int:
    records = read_jsonl(args.file)
    if not records:
        print(f"nothing kept yet in {args.file}")
        return 0
    wanted = {r["sha256"] for r in records}
    paths = {sha: p for p in iter_images(args.dirs) if (sha := file_sha256(p)) in wanted}
    kinds: dict[str, list[tuple[dict | None, dict | None]]] = defaultdict(list)
    for r in records:
        path = paths.get(r["sha256"])
        if path is None:
            print(f"{r['file']}: not in the given folders")
            continue
        w, h = r["size"]
        now = boxes(inspect(load_image(path).bgr).record(), w / h)
        before, after = ({row["key"]: row for row in compare(r["boxes"], r["recognised"], found, w / h)} for found in (r["recognised"], now))
        print(f"{r['file']}: {len(r['boxes'])} boxes")
        for key in sorted(before.keys() | after.keys()):
            a, b = before.get(key), after.get(key)
            kinds["stamp" if key.startswith("stamp") else key].append((a, b))
            if args.all or any(x is None or x["state"] != "found" or x["px"] > FINE for x in (a, b)):
                print(f"  {key:22s} then {text(a):22s} now {text(b)}")
    if kinds:
        print(f"\n{'kind':22s} {'boxes':>5s}  {'median px then':>14s} {'now':>5s}  not found or wrong: then, now")
    for key, pairs in sorted(kinds.items()):
        px = [[row["px"] for pair in pairs if (row := pair[i]) and row["state"] == "found"] for i in (0, 1)]
        bad = [sum(1 for pair in pairs if pair[i] and pair[i]["state"] in ("missing", "wrong")) for i in (0, 1)]
        then, now = (f"{statistics.median(v):.1f}" if v else "-" for v in px)
        print(f"{key:22s} {len(pairs):5d}  {then:>14s} {now:>5s}  {bad[0]}, {bad[1]}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="compare the recognition with the kept boxes")
    c.add_argument("dirs", nargs="*", type=Path, default=[ROOT / "examples"], help="folders with the pictures (default examples)")
    c.add_argument("--file", type=Path, default=INFO_BOXES_FILE)
    c.add_argument("--all", action="store_true", help="list every box, not only those that differ")
    c.set_defaults(run=cmd_check)
    args = p.parse_args()
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
