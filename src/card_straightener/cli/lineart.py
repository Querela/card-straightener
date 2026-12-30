"""Turn flat card images (scans, output of card-straightener extract) into line art to colour in.

Draws black lines on white from what the card shows. By default the full card without
its printed text; --window art draws only the art, whose place comes from the recognised card layout. Start with a preset (simple, balanced, detailed) and change single settings on top of it.

The learned edges (model `edges`) and the text detector (model `ocr`) are optional: without the
first, lines come from dark strokes and colour borders, without the second, text is drawn too.
Install them with: uv run card-straightener models edges ocr
The models `subject` (5 MB) and `figure` (176 MB) tell the subject from the background; without them all
lines are drawn alike. The model `click` (14 MB) finds the object at a point given with --mark. `upscale` (3 MB)
smooths small scans, `drawing` (9 MB) is another line source.

Examples:
  uv run card-straightener lineart examples/SM9_EN_53.png              # balanced -> out/lineart
  uv run card-straightener lineart card.png --preset simple --width 150
  uv run card-straightener lineart card.png --window 0.09,0.11,0.91,0.47 --colors-image
  uv run card-straightener lineart card.png --mark subject:0.57,0.2 --mark remove:0.88,0.55
  uv run card-straightener lineart examples/2M6P_Classic_EN_12-2x.png --remove-stamps
  uv run card-straightener lineart card.png --svg --numbers --colors 10       # paths, colour by numbers
  uv run card-straightener lineart card.png --numbers --pens data/pens/ohuhu-kahuku-120.json --pens-only   # paint with these pens
  uv run card-straightener lineart card.png --numbers --pens data/pens/ohuhu-kahuku-120.json --painted --no-numbered   # how it will look, with the pens below
  uv run card-straightener lineart examples --grid                     # compare the presets in out/lineart/grid.jpg
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

from card_straightener.debug import titled
from card_straightener.imageio import OutputNames, iter_images, load_image, save_image
from card_straightener.lineart import PRESETS, Lineart, LineartResult, Mark, numbers, pens, planes, preset

# option -> help; all are numbers and default to the preset's value
SETTINGS = {
    "text_fill": "0-100: how much printed text gives way to the colours around it, 0 = keep it (default 100)",
    "size": "long side of the working picture in px; the drawing is twice as large",
    "detail_subject": "0-100: how many lines are drawn",
    "detail_background": "0-100: the same for the background, once a subject is found",
    "edges": "percent of the learned edges, 0 = off",
    "drawing": "percent of lines as an illustrator would draw them, joined with the edges (default 0; needs the model `drawing`, 9 MB)",
    "ink": "percent of the dark drawn lines (default: only without the learned edges)",
    "borders": "percent of the borders between flat colours (default: only without the learned edges)",
    "shortest": "percent of the usual shortest line; more removes crumbs",
    "gap": "px: line ends closer than this to another line are joined to it",
    "colors": "number of flat colours",
    "smoothing": "rounds of smoothing before the flat colours",
    "min_area": "px: smaller flat areas join a neighbour",
    "small_details": "0-100: how easily small areas stay if they stand out (eyes, mouths)",
    "width": "percent, scales all line widths",
    "width_outline": "px around the subject",
    "width_inner": "px inside the subject",
    "width_background": "px in the background",
}
WHOLE = {"size", "gap", "colors", "smoothing", "min_area"}  # settings that are whole numbers


def parse_window(text: str) -> tuple[float, ...] | str:
    if text == "art":
        return text
    values = tuple(float(v) for v in text.split(","))
    if len(values) != 4:
        raise argparse.ArgumentTypeError("needs `art` or four values: x0,y0,x1,y1")
    return values


def parse_mark(text: str) -> Mark:
    try:
        kind, point, *size = text.split(":")
        x, y = (float(v) for v in point.split(","))
        return Mark(kind, x, y, *size)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError(f"needs kind:x,y or kind:x,y:size ({exc})") from exc


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="+", help="image files or directories")
    p.add_argument("-o", "--output", type=Path, default=Path("out/lineart"), help="output directory (default out/lineart)")
    p.add_argument("--preset", choices=list(PRESETS), default="balanced", help="starting point of all settings (default balanced)")
    p.add_argument("--subject-only", action="store_true", default=None, help="leave the background out")
    p.add_argument("--no-subject", dest="find_subject", action="store_false", default=None, help="do not tell the subject from the background")
    p.add_argument("--remove-stamps", action="store_true", default=None, help="fill printed stamps: the set logo on promo cards, the anniversary Pikachu")
    p.add_argument("--remove-icons", action="store_true", default=None,
                   help="fill icons and labels on the art, for full art cards: stage, energy types and costs, weakness row, rule box, set")
    p.add_argument("--overflow", action="store_true", default=None, help="draw the subject also where it leaves the art window")
    p.add_argument("--upscale", action=argparse.BooleanOptionalAction, default=None, help="enlarge with the model `upscale` (default: only small scans)")
    p.add_argument("--mark", dest="marks", type=parse_mark, action="append", default=None, metavar="KIND:X,Y[:SIZE]",
                   help="the object at this point (shares of the card) is `subject` (a cameo), `background`, or something to `remove` (a stamp); "
                        "size: small, medium, large; can be repeated; needs the model `click`")
    p.add_argument("--window", type=parse_window, default=None, metavar="art|X0,Y0,X1,Y1",
                   help="draw only a part of the card: `art` = its art window, from the recognised card layout, or shares of the card (default: the full card)")
    p.add_argument("--artwork-text", action="store_true", default=None, help="also fill lettering that belongs to the artwork, like the attack names of Mega Attack Rares")
    settings = p.add_argument_group("settings (default: from the preset)")
    for name, help_ in SETTINGS.items():
        settings.add_argument(f"--{name.replace('_', '-')}", type=int if name in WHOLE else float, default=None, help=help_)
    p.add_argument("--dpi", type=float, default=300, help="print resolution written to the files (default 300)")
    p.add_argument("--colors-image", action="store_true", help="also write <name>.colors.png: flat colours with the lines")
    p.add_argument("--svg", action="store_true", help="also write <name>.svg: the lines as paths; together with --colors-image and --numbers these as SVG, too")
    p.add_argument("--numbers", action="store_true", help="also write <name>.numbers.png: colour by numbers, with a legend; --colors sets how many colours")
    p.add_argument("--painted", action="store_true", default=None, help="with --numbers: the areas in the colours of the legend, as a preview")
    p.add_argument("--join-colors", type=float, default=None, metavar="PERCENT", help="with --colors-image or --numbers: join similar colours within what the lines enclose, 0-100: larger, flatter areas (default 0: the flat colours as they are)")
    p.add_argument("--numbered", action=argparse.BooleanOptionalAction, default=None, help="with --numbers: show the numbers in the areas and the legend (default: yes)")
    p.add_argument("--color-names", action="store_true", default=None, help="with --numbers: names of the colours in the legend")
    p.add_argument("--pens", type=Path, metavar="FILE", help="with --numbers: a palette of pens (JSON, see docs/lineart.md); the legend names the closest pen, `?` marks a poor match")
    p.add_argument("--pens-only", action="store_true", default=None, help="with --pens: paint only with their colours")
    p.add_argument("--compare-pens", action=argparse.BooleanOptionalAction, default=None, help="with --pens: show the card's colour beside the pen's in the legend (default: yes)")
    p.add_argument("--poor-match", type=float, default=None, help="with --pens: colour difference (CIEDE2000) from which a match is poor (default 9)")
    p.add_argument("--grid", action="store_true", help="write grid.jpg: one row per image, one column per preset")
    p.add_argument("--debug", action="store_true", help="also write <name>.steps.jpg: one picture per step")
    p.add_argument("--json", action="store_true", help="print one JSON record per image")
    return p.parse_args()


def row(pictures: list[tuple[str, np.ndarray]], height: int = 560) -> np.ndarray:
    """Pictures side by side with their titles."""
    tiles = []
    for title, img in pictures:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR) if img.ndim == 2 else img
        s = height / img.shape[0]
        tiles += [titled(cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), title), None]
    gap = np.full((tiles[0].shape[0], 6, 3), 40, np.uint8)
    return np.hstack([gap if t is None else t for t in tiles[:-1]])


def steps_row(card: Lineart, options, r: LineartResult) -> np.ndarray:
    pictures = [("art", card.art(options)), ("text filled", r.art)]
    pictures += [(f"{name} (strength)", 255 - np.clip(s * 400, 0, 255).astype(np.uint8)) for name, s in r.strengths.items()]
    if r.subject is not None:
        shade = np.where(r.subject[..., None] > 0, r.art, r.art // 4 + np.array([90, 0, 30], np.uint8)).astype(np.uint8)
        pictures.append(("subject", shade))
    pictures.append(("planes (what the lines enclose)", planes.tinted(r.planes())))
    return row([*pictures, ("flat colours", r.flat), ("result", r.image), ("colours + lines", r.colors)])


def main() -> int:
    args = parse_args()
    changes = {k: getattr(args, k) for k in ("subject_only", "window", "artwork_text", "find_subject", "remove_stamps", "remove_icons", "overflow", "upscale", "join_colors", "painted", "numbered", "color_names", "pens_only", "compare_pens", "poor_match", *SETTINGS)}
    changes["marks"] = tuple(args.marks) if args.marks else None
    try:
        changes["pens"] = pens.load(args.pens).pens if args.pens else None
        options = preset(args.preset, **changes)
    except (OSError, ValueError) as exc:
        print(f"error   {exc}", file=sys.stderr)
        return 2
    args.output.mkdir(parents=True, exist_ok=True)
    rows, failures = [], 0
    names = OutputNames()  # a.jpg and a.png: a and a_png
    for path in iter_images(args.inputs):
        try:
            card = Lineart(load_image(path).bgr)
            result = card.run(options, colors=args.colors_image or args.debug or args.numbers)
            if args.grid:
                variants = [(name, card.run(preset(name, **changes)).image) for name in PRESETS]
                rows.append(row([(path.stem, card.art(options)), *variants]))
        except (OSError, ValueError, cv2.error) as exc:  # the other images still run
            failures += 1
            print(f"error   {path}: {exc}", file=sys.stderr)
            continue
        stem = names(path)
        out = save_image(args.output / f"{stem}.png", result.image, dpi=args.dpi)
        record = {"input": str(path), "output": str(out), **result.to_json()}
        if args.colors_image:
            save_image(args.output / f"{stem}.colors.png", result.colors, dpi=args.dpi)
        if args.svg:
            (args.output / f"{stem}.svg").write_text(result.svg(args.dpi), encoding="utf-8")
            if args.colors_image:
                (args.output / f"{stem}.colors.svg").write_text(result.svg(args.dpi, colors=True), encoding="utf-8")
        if args.numbers:
            page, px, look = result.numbers(), options.px(1), {"painted": options.painted, "numbered": options.numbered}
            save_image(args.output / f"{stem}.numbers.png", numbers.picture(page, px, result.legend(), **look), dpi=args.dpi)
            if args.svg:
                (args.output / f"{stem}.numbers.svg").write_text(numbers.svg(page, px, args.dpi, result.legend(), **look), encoding="utf-8")
            if options.pens:
                record["legend"] = result.legend_json()
        if args.debug:
            save_image(args.output / f"{stem}.steps.jpg", steps_row(card, options, result), 90)
        if args.json:
            print(json.dumps(record))
        else:
            w, h = record["size"]
            print(f"wrote   {out}  {w}x{h} px, {record['layout']}, lines from {', '.join(result.sources) or 'nothing'}")
            if legend := record.get("legend"):
                bad = [f"{c['number']} ({c['pen']}, {c['difference']:.0f})" for c in legend["colors"] if c["poor"]]
                print(f"        {len({c['pen'] for c in legend['colors']})} pens for {len(legend['colors'])} colours; "
                      f"{'poor matches: ' + ', '.join(bad) if bad else 'all match well'}; {legend['poor_share']:.0%} of the picture without a good match")
    if rows:
        width = max(r.shape[1] for r in rows)
        rows = [np.hstack([r, np.full((r.shape[0], width - r.shape[1], 3), 40, np.uint8)]) for r in rows]
        print(f"grid    {save_image(args.output / 'grid.jpg', np.vstack(rows), 88)}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
