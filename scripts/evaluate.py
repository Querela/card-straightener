#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from card_straightener.feedback import append_feedback, summarize_feedback


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Store or summarize human extraction evaluations."
    )
    parser.add_argument("--source", help="Source image path")
    parser.add_argument("--output", help="Extracted card image path")
    parser.add_argument("--rating", type=int, choices=range(1, 6))
    parser.add_argument("--category", default="", help="for example: border, tilt, distortion, background")
    parser.add_argument("--notes", default="")
    parser.add_argument("--detector", default="")
    parser.add_argument("--analysis-hash", default="")
    parser.add_argument(
        "--feedback",
        type=Path,
        default=PROJECT_ROOT / "out" / "evaluations" / "feedback.jsonl",
    )
    parser.add_argument("--summary", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.output and not args.output.startswith("/"):
        args.output = str((PROJECT_ROOT / args.output).resolve())
    if args.source and not args.source.startswith("/"):
        args.source = str((PROJECT_ROOT / args.source).resolve())

    if args.summary:
        print(json.dumps(summarize_feedback(args.feedback), ensure_ascii=False, indent=2))
        return 0

    if not args.source or not args.output or args.rating is None:
        print(
            "ERROR: --source, --output, and --rating are required unless --summary is used",
            file=sys.stderr,
        )
        return 2

    record = append_feedback(
        args.feedback,
        source=args.source,
        output=args.output,
        rating=args.rating,
        category=args.category,
        notes=args.notes,
        detector=args.detector,
        analysis_hash=args.analysis_hash,
    )
    print(json.dumps(record, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
