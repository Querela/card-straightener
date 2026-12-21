#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
#   "pillow>=11.3",  # AVIF support
#   "onnxruntime>=1.18",  # only used with --depth and --edge-model
# ]
# ///
"""Detect a Pokemon card in photos and write a flat, perspective-corrected scan.

Examples:
  uv run scripts/extract_card.py examples/s-l1600.jpg
  uv run scripts/extract_card.py examples --margin 20 --transparent --debug
  uv run scripts/extract_card.py examples/image15.jpg --occlusion --depth --debug
  uv run scripts/extract_card.py --picks image10_corners.json          # render a picker download
  uv run scripts/extract_card.py --picks out/manifest.jsonl --width 1500  # re-render an earlier run
  uv run scripts/extract_card.py examples --compare data/annotations.jsonl
  uv run scripts/extract_card.py --compare data/annotations.jsonl --results out/manifest.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np  # noqa: E402

from card_straightener.imageio import iter_images, load_image, official_names, save_image, to_jsonable  # noqa: E402
from card_straightener.picks import Reference, compare, describe, load_records, match, model_of  # noqa: E402
from card_straightener.pipeline import DetectionError, Options, process  # noqa: E402
from card_straightener.warp import card_size  # noqa: E402


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="*", help="image files or directories (with --picks optional: then the records' own paths)")
    p.add_argument("-o", "--output", type=Path, default=Path("out/cards"), help="output directory")
    p.add_argument("--width", type=int, default=750, help="card width in px; height follows 63:88 (default 750)")
    p.add_argument("--margin", type=int, default=0, help="extra px around the card (photo surroundings)")
    p.add_argument("--transparent", action="store_true", help="PNG with transparent background/margin/corners")
    p.add_argument("--ratio-tolerance", type=float, default=0.04, help="warn above this ratio deviation (0.04 = 4%%)")
    p.add_argument("--dewarp", choices=["auto", "on", "off"], default="auto", help="correct bent card edges")
    p.add_argument("--align", choices=["auto", "edges", "content"], default="auto",
                   help="level the card outline, the printed layout (misprinted/metal cards), "
                        "or auto: the layout only when it is clearly and consistently skewed")
    p.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0, help="rotate output content clockwise")
    p.add_argument("--flat", choices=["auto", "yes", "no"], default="auto",
                   help="treat input as an already-cropped scan (auto: card ratio + transparent or filled corners)")
    p.add_argument("--links", type=Path, help="links JSONL; entries with \"official\": true are treated as flat scans")
    p.add_argument("--skip-official", action="store_true", help="skip official entries from --links entirely")
    p.add_argument("--format", choices=["auto", "png", "jpg"], default="auto", help="auto: png if transparent")
    p.add_argument("--debug", action="store_true", help="write a debug grid + analysis.json per image")
    p.add_argument("--debug-dir", type=Path, default=Path("out/debug"))
    p.add_argument("--stress", action="store_true",
                   help="add a bend-stress heat map to the debug grid (implies --debug)")
    p.add_argument("--depth", action="store_true", help="use a depth map as extra outline evidence, shown in the debug grid (needs: download_models.py depth; ~0.7 s)")
    p.add_argument("--occlusion", action="store_true",
                   help="detect what covers the card (fingers, stands): writes <name>_occlusion.png if something is found (white = covered, "
                        "aligned with the card image), an 'occluded' note and, with --debug, a grid tile and the photo mask; "
                        "better with --depth")
    p.add_argument("--edge-model", action="store_true",
                   help="occlusion (implies --occlusion): filter the edge crossings with a learned edge detector, which "
                        "also keeps small edge shapes such as a clear stand's hooks (needs: download_models.py edges; ~0.3 s)")
    p.add_argument("--json", action="store_true", help="print one JSON record per image to stdout")
    p.add_argument("--picks", type=Path, metavar="FILE",
                   help="render the outlines in FILE instead of detecting them: a picker download (Save: JSON), "
                        "data/annotations.jsonl or a manifest.jsonl (JSON, JSON array or JSON Lines). Images are matched "
                        "by content, path or file name; without inputs the records' paths are used. The quad, the bend "
                        "(rescaled to --width) and the corner radius are used as they are; the corner order already "
                        "includes any earlier rotation (--rotate adds to it)")
    p.add_argument("--compare", type=Path, metavar="FILE",
                   help="detect as usual and compare each result with its reference outline in FILE (same formats as "
                        "--picks; only images with a reference are processed): metrics in OUTPUT/compare.jsonl and on "
                        "stderr, a diff mask OUTPUT/<name>_diff.png (255: only in the detected outline, 128: only in the "
                        "reference) and an overlay DEBUG_DIR/<name>/compare.jpg")
    p.add_argument("--results", type=Path, metavar="FILE",
                   help="with --compare: take the detected outlines from FILE (e.g. an earlier manifest.jsonl) instead "
                        "of running the pipeline; writes only the comparison")
    args = p.parse_args()
    if args.picks and args.compare:
        p.error("--picks and --compare exclude each other")
    if args.results and not args.compare:
        p.error("--results needs --compare")
    if not args.inputs and not (args.picks or args.compare):
        p.error("give image files or directories (or --picks / --compare FILE)")
    args.debug = args.debug or args.stress
    args.occlusion = args.occlusion or args.edge_model
    return args


def jobs(args) -> list[tuple[Path, Reference | None]]:
    """The images to process, each with its record (the outline to use with --picks, the
    reference with --compare) or None."""
    images = list(iter_images(args.inputs)) if args.inputs else None
    records = args.picks or args.compare
    if not records:
        return [(p, None) for p in images or []]
    pairs, msgs = match(load_records(records), images, records)
    unrecorded = [m[:-len(": no record")] for m in msgs if m.endswith(": no record")]
    for m in msgs:
        if not m.endswith(": no record"):
            print(f"note    {m}", file=sys.stderr)
    if unrecorded:  # one line, a directory often holds many images without a record
        names = ", ".join(Path(u).name for u in unrecorded[:3]) + (", ..." if len(unrecorded) > 3 else "")
        print(f"note    {len(unrecorded)} images without a record in {records}, skipped: {names}", file=sys.stderr)
    return pairs


class Comparer:
    """Writes the comparison of detected outlines with references (--compare)."""

    def __init__(self, args):
        self.args = args
        self.size = card_size(args.width)
        self.rows: list[dict] = []
        self.file = (args.output / "compare.jsonl").open("w", encoding="utf-8")

    def __call__(self, path: Path, ref: Reference, pipe_model, bgr, pipe_origin: str = "pipeline") -> dict | None:
        from card_straightener.debug import compare_image

        h, w = bgr.shape[:2]
        if ref.size and tuple(ref.size) != (w, h):
            print(f"note    {path.name}: reference {ref.origin} was made on a {ref.size[0]}x{ref.size[1]} image, "
                  f"this one is {w}x{h}: not compared", file=sys.stderr)
            return None
        cmp = compare(pipe_model, model_of(ref, self.size), (w, h))
        mask_path = save_image(self.args.output / f"{path.stem}_diff.png", cmp.mask)
        ddir = self.args.debug_dir / path.stem
        ddir.mkdir(parents=True, exist_ok=True)
        overlay = save_image(ddir / "compare.jpg", compare_image(bgr, cmp, path.name), 90)
        row = {"source": str(path), "reference": ref.origin, "detected": pipe_origin, **cmp.metrics,
               "diff_mask": str(mask_path), "overlay": str(overlay)}
        if ref.note:
            row["reference_note"] = ref.note
        self.file.write(json.dumps(row) + "\n")
        self.rows.append(row)
        print(f"compare {path.name}: {describe(cmp.metrics)}", file=sys.stderr)
        return cmp.metrics

    def close(self) -> None:
        self.file.close()
        if not self.rows:
            print("compare: nothing compared", file=sys.stderr)
            return
        for key, worst in (("outline_max_px", max), ("corners_max_px", max), ("iou", min)):
            vals = [r[key] for r in self.rows]
            bad = worst(self.rows, key=lambda r: r[key])
            print(f"compare {key}: median {float(np.median(vals)):.4g}, worst {bad[key]:.4g} ({Path(bad['source']).name})",
                  file=sys.stderr)
        print(f"compare {len(self.rows)} images -> {self.args.output / 'compare.jsonl'}", file=sys.stderr)


def compare_records(args) -> int:
    """--compare with --results: compare two record files, nothing is run."""
    comparer = Comparer(args)
    results = load_records(args.results)
    failures = 0
    for path, ref in jobs(args):
        found, _ = match(results, [path], args.results)
        if not found:
            print(f"note    {path.name}: no record in {args.results}", file=sys.stderr)
            continue
        res = found[0][1]
        if res.note:
            print(f"warn    {path.name}: {res.note}", file=sys.stderr)
        try:
            image = load_image(path)
        except OSError as exc:
            failures += 1
            print(f"error   {path}: {exc}", file=sys.stderr)
            continue
        if res.size and tuple(res.size) != image.size:
            print(f"note    {path.name}: {res.origin} was made on a {res.size[0]}x{res.size[1]} image: not compared", file=sys.stderr)
            continue
        comparer(path, ref, model_of(res, comparer.size), image.bgr, res.origin)
    comparer.close()
    return 1 if failures else 0


def main() -> int:
    args = parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.results:
        return compare_records(args)
    official = official_names(args.links) if args.links else set()
    base = Options(width=args.width, margin=args.margin, transparent=args.transparent,
                   ratio_tolerance=args.ratio_tolerance, dewarp=args.dewarp, align=args.align,
                   rotate=args.rotate // 90,
                   flat=args.flat, depth=args.depth, occlusion=args.occlusion,
                   edge_model=args.edge_model)
    rows = []
    failures = 0
    manifest = (args.output / "manifest.jsonl").open("a", encoding="utf-8")
    comparer = Comparer(args) if args.compare else None
    for path, ref in jobs(args):
        if ref is None and path.name in official and args.skip_official:
            continue
        opts = Options(**{**base.__dict__, "flat": "yes" if path.name in official else base.flat,
                          "given": ref.given() if ref is not None and args.picks else None})
        if ref is not None and ref.note:
            print(f"warn    {path.name}: {ref.note}", file=sys.stderr)
        try:
            result = process(path, opts)
        except (DetectionError, OSError, ValueError) as exc:
            failures += 1
            print(f"error   {path}: {exc}", file=sys.stderr)
            continue
        ext = ".png" if (args.format == "png" or (args.format == "auto" and args.transparent)) else ".jpg"
        out_path = save_image(args.output / f"{path.stem}{ext}", result.output)
        record = result.to_json() | {"output": str(out_path)}
        if result.occlusion is not None:
            mask_file = args.output / f"{path.stem}_occlusion.png"
            if result.occlusion.regions:
                record["occlusion_mask"] = str(save_image(mask_file, result.occlusion.card_mask))
            else:
                mask_file.unlink(missing_ok=True)  # nothing covers the card: no mask (and none left from an earlier run)
        if comparer is not None:
            from card_straightener.outline import OutlineModel

            metrics = comparer(path, ref, OutlineModel.of(result), result.image.bgr)
            if metrics is not None:
                record["compare"] = metrics | {"reference": ref.origin}
        manifest.write(json.dumps(record, default=to_jsonable) + "\n")

        for w in result.analysis.warnings:
            print(f"{w['severity']:7s} {path.name}: [{w['code']}] {w['message']}", file=sys.stderr)
        if args.debug:
            from card_straightener.debug import build_row, edge_grid_image, outline_points_image

            ddir = args.debug_dir / path.stem
            ddir.mkdir(parents=True, exist_ok=True)
            row = build_row(result, stress=args.stress)
            save_image(ddir / "grid.jpg", row, 90)
            save_image(ddir / "outline_points.jpg", outline_points_image(result), 90)
            save_image(ddir / "edge_grid.jpg", edge_grid_image(result), 90)
            if result.occlusion is not None:
                save_image(ddir / "occlusion.png", result.occlusion.photo_mask)
            (ddir / "analysis.json").write_text(json.dumps(record, indent=2, default=to_jsonable))
            rows.append(row)
        if args.json:
            print(json.dumps(record, default=to_jsonable))
        else:
            print(f"wrote   {out_path}")
    manifest.close()
    if comparer is not None:
        comparer.close()
    if args.debug and len(rows) > 1:
        from card_straightener.debug import stack_rows

        overview = save_image(args.debug_dir / "overview.jpg", stack_rows(rows), 85)
        print(f"debug   {overview}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
