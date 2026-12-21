"""Read title, HP, collector number and illustrator from rectified card images.

Run on the output of card-straightener extract (flat, portrait cards). Models: download once with
`uv run card-straightener models ocr` (stored in .models/ocr).

  uv run card-straightener title out/cards
  uv run card-straightener title out/cards/image08.jpg --full-text
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2

from card_straightener.imageio import iter_images
from card_straightener.ocr import extract_metadata, make_engine


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="+", help="rectified card images or directories")
    p.add_argument("-o", "--output", type=Path, help="write all records to this JSONL file")
    p.add_argument("--full-text", action="store_true", help="also OCR the whole card")
    args = p.parse_args()

    engine = make_engine()
    out = args.output.open("w", encoding="utf-8") if args.output else None
    for path in iter_images(args.inputs):
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:
            print(f"error   {path}: unreadable", file=sys.stderr)
            continue
        record = {"source": str(path)} | extract_metadata(img, engine, args.full_text)
        line = json.dumps(record, ensure_ascii=False)
        print(line)
        if out:
            out.write(line + "\n")
    if out:
        out.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
