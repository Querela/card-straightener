"""Detect a Pokemon card in photos and write a flat, perspective-corrected scan.

Examples:
  uv run card-straightener extract examples/s-l1600.jpg
  uv run card-straightener extract examples --margin 20 --transparent --debug
  uv run card-straightener extract examples/image15.jpg --occlusion --depth --debug
  uv run card-straightener extract examples/foto11.jpg --cards all    # every card of the photo: foto11.jpg, foto11-2.jpg, ...
  uv run card-straightener extract examples/foto11.jpg --at 400,1000  # the card at this point (photo px)
  uv run card-straightener extract --picks image10_corners.json          # render a picker download
  uv run card-straightener extract --picks out/manifest.jsonl --width 1500  # re-render an earlier run
  uv run card-straightener extract examples --compare data/annotations.jsonl
  uv run card-straightener extract --compare data/annotations.jsonl --results out/manifest.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from card_straightener.imageio import OutputNames, iter_images, load_image, official_names, save_image, to_jsonable
from card_straightener.picks import Reference, best_reference, compare, describe, load_records, match, model_of
from card_straightener.pipeline import DetectionError, Options, process, process_cards
from card_straightener.warp import card_size


def parse_args() -> argparse.Namespace:
    """The command line: the options, then the checks argparse cannot do (options that exclude or need
    each other, `--at` and `--cards` values) and the options that imply others."""
    # Input, output and how the card is straightened.
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="*", help="image files or directories (with --picks optional: then the records' own paths)")
    p.add_argument("-o", "--output", type=Path, default=Path("out/cards"),
                   help="output directory; inputs with the same name (a.jpg, a.png) are written as a and a_png")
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

    # Debug images and optional models.
    p.add_argument("--debug", action="store_true", help="write a debug grid + analysis.json per image")
    p.add_argument("--debug-dir", type=Path, default=Path("out/debug"))
    p.add_argument("--stress", action="store_true",
                   help="add a bend-stress heat map to the debug grid (implies --debug)")
    p.add_argument("--official", action="store_true",
                   help="the photos show official cards only: compare the outline with the known card designs and correct it where "
                        "that is clear (~1-2 s). Not for custom or painted cards. (--skip-official is about scans, not photos)")
    p.add_argument("--check", action=argparse.BooleanOptionalAction, default=Options.check,
                   help="compare several outlines with the known card designs and take another one only if it fits clearly better, also for custom "
                        "cards; completes a side that lies outside the photo (a few s; better with: card-straightener models finder identity)")
    p.add_argument("--fill-missing", action="store_true",
                   help="continue the card into a narrow strip that lies outside the photo (up to 6 %% of the width; these pixels are made up)")
    p.add_argument("--card-model", action="store_true",
                   help="use a learned card finder: finds cards that the edge search misses or outlines wrongly, such as overlapping cards "
                        "and cards in frames (needs: card-straightener models finder; ~0.3 s)")
    p.add_argument("--depth", action="store_true", help="use a depth map as extra outline evidence, shown in the debug grid (needs: card-straightener models depth; ~0.7 s)")
    p.add_argument("--occlusion", action="store_true",
                   help="detect what covers the card (fingers, stands): writes <name>_occlusion.png if something is found (white = covered, "
                        "aligned with the card image), an 'occluded' note and, with --debug, a grid tile and the photo mask; "
                        "better with --depth")
    p.add_argument("--edge-model", action="store_true",
                   help="occlusion (implies --occlusion): filter the edge crossings with a learned edge detector, which "
                        "also keeps small edge shapes such as a clear stand's hooks (needs: card-straightener models edges; ~0.3 s)")
    p.add_argument("--json", action="store_true", help="print one JSON record per image to stdout")

    # Which card(s) of a photo.
    cards = p.add_argument_group("several cards in one photo", "cards are numbered by rank: 1 is the primary card (the one "
                                 "extracted by default), then by score; a card other than 1 is written as NAME-RANK")
    cards.add_argument("--card", type=int, default=1, metavar="N", help="extract card N of the photo's card list")
    cards.add_argument("--at", metavar="X,Y", help="extract the card at this point (photo px, EXIF orientation applied); "
                       "also finds cards the list leaves out (partly hidden, weaker edges)")
    cards.add_argument("--cards", metavar="all|N", help="extract every card of the list, or the first N")
    cards.add_argument("--single", action="store_true",
                       help="forced single card mode: do not look for other cards (no card list, no multiple_cards warning)")
    cards.add_argument("--masked-pass", choices=("auto", "always", "off"), default="auto",
                       help="look for more cards again with the found ones masked out (weaker edges allowed): auto = when "
                            "at least two cards were found (default), always = also after one card (~0.3-1 s)")

    # Recorded outlines: render them, or compare with them.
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

    # Options that exclude or need each other.
    if args.picks and args.compare:
        p.error("--picks and --compare exclude each other")
    if args.results and not args.compare:
        p.error("--results needs --compare")
    if not args.inputs and not (args.picks or args.compare):
        p.error("give image files or directories (or --picks / --compare FILE)")
    chosen = [name for name, on in (("--card", args.card != 1), ("--at", args.at is not None), ("--cards", args.cards is not None)) if on]
    if len(chosen) > 1:
        p.error(f"{' and '.join(chosen)} exclude each other")
    if chosen and args.picks:
        p.error(f"{chosen[0]} does not work with --picks (the recorded cards are rendered)")
    if args.single and chosen and chosen[0] != "--at":
        p.error(f"{chosen[0]} needs the card list, which --single switches off")
    if args.single and args.masked_pass != "auto":
        p.error("--masked-pass needs the card list, which --single switches off")

    # Values: --at becomes (x, y), --cards "all" or a number.
    if args.card < 1:
        p.error("--card counts from 1")
    if args.at is not None:
        try:
            x, y = (float(v) for v in args.at.split(","))
        except ValueError:
            p.error(f"--at X,Y: two numbers, got {args.at!r}")
        args.at = (x, y)
    if args.cards is not None and args.cards != "all":
        if not args.cards.isdigit() or int(args.cards) < 1:
            p.error(f"--cards: all or a number from 1, got {args.cards!r}")
        args.cards = int(args.cards)

    # Options that imply others.
    args.debug = args.debug or args.stress
    args.occlusion = args.occlusion or args.edge_model
    return args


def jobs(args) -> list[tuple[Path, list[Reference] | None]]:
    """The images to process, each with its records (the outlines to use with --picks, the
    references with --compare; one per card, plan 22) or None."""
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

    def __init__(self, args, names: OutputNames):
        self.args = args
        self.names = names
        self.size = card_size(args.width)
        self.rows: list[dict] = []
        self.file = (args.output / "compare.jsonl").open("w", encoding="utf-8")

    def __call__(self, path: Path, refs: list[Reference], pipe_model, bgr, pipe_origin: str = "pipeline",
                 card: int = 1) -> dict | None:
        """Compare one detected card (`card`, its outline `pipe_model`) with the reference card it
        overlaps most (plan 22). Card 1 writes NAME_diff.png, another card NAME-CARD_diff.png."""
        from card_straightener.debug import compare_image

        ref = best_reference(pipe_model.quad, refs)
        stem = self.names(path, card)

        h, w = bgr.shape[:2]
        if ref.size and tuple(ref.size) != (w, h):
            print(f"note    {path.name}: reference {ref.origin} was made on a {ref.size[0]}x{ref.size[1]} image, "
                  f"this one is {w}x{h}: not compared", file=sys.stderr)
            return None
        cmp = compare(pipe_model, model_of(ref, self.size), (w, h))
        mask_path = save_image(self.args.output / f"{stem}_diff.png", cmp.mask)
        ddir = self.args.debug_dir / stem
        ddir.mkdir(parents=True, exist_ok=True)
        overlay = save_image(ddir / "compare.jpg", compare_image(bgr, cmp, path.name), 90)
        row = {"source": str(path), "card": card, "reference": ref.origin, "reference_card": ref.card,
               "detected": pipe_origin, **cmp.metrics,
               "diff_mask": str(mask_path), "overlay": str(overlay)}
        if ref.note:
            row["reference_note"] = ref.note
        self.file.write(json.dumps(row) + "\n")
        self.rows.append(row)
        label = path.name if card == 1 and len(refs) == 1 else f"{path.name} card {card} (reference card {ref.card})"
        print(f"compare {label}: {describe(cmp.metrics)}", file=sys.stderr)
        return cmp.metrics | {"reference_card": ref.card}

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
        print(f"compare {len(self.rows)} cards -> {self.args.output / 'compare.jsonl'}", file=sys.stderr)


def compare_records(args) -> int:
    """--compare with --results: compare two record files, nothing is run."""
    comparer = Comparer(args, OutputNames())
    results = load_records(args.results)
    failures = 0
    for path, refs in jobs(args):
        found, _ = match(results, [path], args.results)
        if not found:
            print(f"note    {path.name}: no record in {args.results}", file=sys.stderr)
            continue
        try:
            image = load_image(path)
        except OSError as exc:
            failures += 1
            print(f"error   {path}: {exc}", file=sys.stderr)
            continue
        for res in found[0][1]:  # every card of the results (a manifest of --cards all has several)
            if res.note:
                print(f"warn    {path.name}: {res.note}", file=sys.stderr)
            if res.size and tuple(res.size) != image.size:
                print(f"note    {path.name}: {res.origin} was made on a {res.size[0]}x{res.size[1]} image: not compared",
                      file=sys.stderr)
                continue
            comparer(path, refs, model_of(res, comparer.size), image.bgr, res.origin, res.card)
    comparer.close()
    return 1 if failures else 0


ONCE = ("check_limited", "check_unavailable")  # warnings that are printed for the first card only; the manifest has them all


def main() -> int:
    """Run the command: options, then per image extract its card(s) and write them, then the overview."""
    # Options shared by all images, and the outputs that collect them.
    args = parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    args.told = set()  # codes of the warnings printed so far
    if args.results:
        return compare_records(args)
    official = official_names(args.links) if args.links else set()
    base = Options(width=args.width, margin=args.margin, transparent=args.transparent,
                   ratio_tolerance=args.ratio_tolerance, dewarp=args.dewarp, align=args.align,
                   rotate=args.rotate // 90,
                   flat=args.flat, depth=args.depth, occlusion=args.occlusion,
                   edge_model=args.edge_model, single=args.single, card=args.card, at=args.at,
                   masked_pass=args.masked_pass, official=args.official, finder=args.card_model,
                   check=args.check, fill_missing=args.fill_missing)
    rows = []
    failures = 0
    manifest = (args.output / "manifest.jsonl").open("a", encoding="utf-8")
    names = OutputNames()
    comparer = Comparer(args, names) if args.compare else None

    # Per image: recorded outlines, several cards, or one card. A failed image does not stop the others.
    for path, refs in jobs(args):
        if refs is None and path.name in official and args.skip_official:
            continue
        flat = "yes" if path.name in official else base.flat
        for ref in refs or []:
            if ref.note:
                print(f"warn    {path.name}: {ref.note}", file=sys.stderr)
        try:
            if args.picks:  # every recorded card, as it is (card 1: NAME.EXT, others NAME-CARD.EXT)
                results = []
                for ref in refs:
                    r = process(path, Options(**{**base.__dict__, "flat": flat, "given": ref.given()}))
                    r.card = ref.card
                    results.append(r)
            elif args.cards is not None:
                opts = Options(**{**base.__dict__, "flat": flat})
                t0 = time.perf_counter()
                image = load_image(path, opts.work_size)
                results = process_cards(image, opts, args.cards, load_s=time.perf_counter() - t0)
            else:
                results = [process(path, Options(**{**base.__dict__, "flat": flat}))]
        except (DetectionError, OSError, ValueError, cv2.error) as exc:  # the other images still run
            failures += 1
            print(f"error   {path}: {exc}", file=sys.stderr)
            continue
        for result in results:
            rows += write_result(args, path, refs, result, manifest, comparer, names)

    # Finish the collected outputs.
    manifest.close()
    if comparer is not None:
        comparer.close()
    if args.debug and len(rows) > 1:
        from card_straightener.debug import stack_rows

        overview = save_image(args.debug_dir / "overview.jpg", stack_rows(rows), 85)
        print(f"debug   {overview}", file=sys.stderr)
    return 1 if failures else 0


def write_result(args, path: Path, refs, result, manifest, comparer, names: OutputNames) -> list:
    """Write one card: the image, its manifest row, warnings and debug files. Card 1 is NAME.EXT,
    another card NAME-RANK.EXT (and NAME-RANK in the debug folder); see `OutputNames` for inputs with
    the same name. Returns the debug row (or none)."""
    rows = []
    stem = names(path, result.card)
    label = path.name if result.card == 1 else f"{path.name} card {result.card}"
    ext = ".png" if (args.format == "png" or (args.format == "auto" and args.transparent)) else ".jpg"
    out_path = save_image(args.output / f"{stem}{ext}", result.output)
    record = result.to_json() | {"output": str(out_path)}
    if result.occlusion is not None:
        mask_file = args.output / f"{stem}_occlusion.png"
        if result.occlusion.regions:
            record["occlusion_mask"] = str(save_image(mask_file, result.occlusion.card_mask))
        else:
            mask_file.unlink(missing_ok=True)  # nothing covers the card: no mask (and none left from an earlier run)
    if comparer is not None:
        from card_straightener.outline import OutlineModel

        metrics = comparer(path, refs, OutlineModel.of(result), result.image.bgr, card=result.card)
        if metrics is not None:
            ref = next(r for r in refs if r.card == metrics["reference_card"])
            record["compare"] = metrics | {"reference": ref.origin}
    manifest.write(json.dumps(record, default=to_jsonable) + "\n")

    for w in result.analysis.warnings:
        if w["code"] in ONCE and w["code"] in args.told:
            continue  # about the installation, so the same for every photo
        args.told.add(w["code"])
        print(f"{w['severity']:7s} {label}: [{w['code']}] {w['message']}", file=sys.stderr)
    if args.debug:
        from card_straightener.debug import build_row, cards_image, edge_grid_image, outline_points_image, steps_image

        ddir = args.debug_dir / stem
        ddir.mkdir(parents=True, exist_ok=True)
        row = build_row(result, stress=args.stress)
        save_image(ddir / "grid.jpg", row, 90)
        save_image(ddir / "outline_points.jpg", outline_points_image(result), 90)
        save_image(ddir / "edge_grid.jpg", edge_grid_image(result), 90)
        if (steps := steps_image(result)) is not None:  # not for flat scans and given outlines
            save_image(ddir / "steps.jpg", steps, 90)
        if (cards := cards_image(result)) is not None:  # several cards or the masked pass ran
            save_image(ddir / "cards.jpg", cards, 90)
        if result.occlusion is not None:
            save_image(ddir / "occlusion.png", result.occlusion.photo_mask)
        (ddir / "analysis.json").write_text(json.dumps(record, indent=2, default=to_jsonable))
        rows.append(row)
    if args.json:
        print(json.dumps(record, default=to_jsonable))
    else:
        print(f"wrote   {out_path}")
    return rows


if __name__ == "__main__":
    raise SystemExit(main())
