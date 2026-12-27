#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["potracer", "pymupdf", "opencv-python-headless", "numpy"]
# ///
"""Set symbols as SVG and as large PNG, traced from the cut-outs of symbols.py. For private use only.

    uv run lab/icons/vectors.py [set ...]        # after symbols.py; about 1 min for all

Result: `out/icons/cutouts/symbol-svg/<set>.svg` and `.png` (1000 px) from TCGdex's files, `symbol-print-svg/` from the
prints on the cards, `symbol-mixed-svg/` between the two: the file, corrected where the print clearly differs from it. The
overview `out/icons/cutouts-symbol-svg.png` shows per set the print, the print traced, mixed, the file traced.
A line lists the sets whose file is least like the print, so where the choice matters most.

A symbol is a few flat colours: the outline in white, and on it one shape per colour. A print is only about 35 px large on
the images, so its corners are rounder and its thinnest lines may be missing.

(An own environment because of potracer and PyMuPDF, which only the lab needs.)
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import potrace
import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from card_straightener.debug import titled

FOLDER = Path(__file__).resolve().parents[2] / "out/icons/cutouts"
SOURCES = ("symbol-print", "symbol-mixed", "symbol")
WORK = 600  # px in which is traced, longer side
SIZE = 1000  # px of the PNG
INK = ("base2", "base3", "base4", "base5")  # printed in black only, without white
REDRAWN = ("si1", "neo2")  # as in symbols.py: the file is another drawing, so `mixed` is the print
COLOURS = {"hgss1": 3, "dc1": 4, "neo4": 3, "ex4": 4, "sma": 3}  # flat colours of those that are not black and white
AS_FILE = (*INK, "gym1", "gym2", "neo1", "basep")  # same shape in the file; print and file have different edges, so they do not lie on each other
RIM = 25  # px of WORK, twice the width of the white rim
BLURS = range(4, 26, 3)  # px of WORK, how soft a print may be
SLIGHT, STRONG = 0.12, 3.0  # difference (of 0..1) between print and file that is ignored; how much the rest counts
SHARPEN = 1.5  # how much the soft edges of a print are steepened before it is cut into black and white


def path_of(mask, specks=35):
    """The outlines of a mask as an SVG path, smooth with corners where it turns sharply; without specks up to this many px."""
    d = []
    # The library traces what is False.
    for curve in potrace.Bitmap(~mask).trace(turdsize=specks, alphamax=1.0, opticurve=True, opttolerance=0.6):
        d.append(f"M{curve.start_point.x:.1f} {curve.start_point.y:.1f}")
        for s in curve.segments:
            points = (s.c, s.end_point) if s.is_corner else (s.c1, s.c2, s.end_point)
            d.append(("L" if s.is_corner else "C") + " ".join(f"{p.x:.1f} {p.y:.1f}" for p in points))
        d.append("Z")
    return "".join(d)


def mixed(file, printed):
    """The file, corrected where the print differs from it; None if they cannot be compared.

    Flow:
    1. both in the same size; the rim is left as it is, as what is behind it shows through on the print
    2. how soft the print is: the blur with which the file is most like it; and its contrast
    3. what the print has more or less than the blurred file is added to the file, small differences left out
    """
    # 1. The print was cut out with the outline of the file, so they lie on each other.
    f = WORK / max(file.shape[:2])
    file = cv2.resize(file, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC if f > 1 else cv2.INTER_AREA)
    printed = cv2.resize(printed, file.shape[1::-1], interpolation=cv2.INTER_CUBIC)
    whole = file[..., 3].astype(np.float32) / 255
    sharp = file[..., :3].mean(axis=2).astype(np.float32) / 255
    seen = printed[..., :3].mean(axis=2).astype(np.float32) / 255
    inner = cv2.erode((whole > 0.9).astype(np.uint8), np.ones((RIM, RIM), np.uint8), borderValue=0) > 0

    # 2. Softness and contrast.
    blurred = [cv2.GaussianBlur(sharp * whole + (1 - whole), (0, 0), s) for s in BLURS]
    soft = max(blurred, key=lambda b: np.corrcoef(b[inner], seen[inner])[0, 1])
    gain, offset = np.polyfit(seen[inner], soft[inner], 1)
    if gain <= 0:
        return None

    # 3. The correction.
    more = cv2.GaussianBlur((seen * gain + offset - soft) * inner, (0, 0), 3)
    more = np.sign(more) * np.maximum(np.abs(more) - SLIGHT, 0) * STRONG
    grey = ((sharp + more).clip(0, 1) * 255).astype(np.uint8)
    return np.dstack([grey, grey, grey, file[..., 3]])


def traced(image, name, printed, specks):
    """The SVG text of a cut-out.

    Flow:
    1. enlarge it; the outline is where it is half transparent
    2. black and white: cut in the middle between the ink and the white; colours: the nearest of a few
    3. one path for the outline, in the lightest colour, and one for each other colour
    """
    # 1. enlarged, colours weighted by the transparency
    f = WORK / max(image.shape[:2])
    a = image[..., 3:].astype(np.float32) / 255
    both = cv2.resize(np.dstack([image[..., :3] * a, a]), None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC if f > 1 else cv2.INTER_AREA)
    both = cv2.copyMakeBorder(both, 4, 4, 4, 4, cv2.BORDER_CONSTANT)
    whole = both[..., 3] > 0.5
    colour = (both[..., :3] / both[..., 3:].clip(1e-3, 1)).clip(0, 255)
    if printed:
        soft = cv2.GaussianBlur(colour, (0, 0), WORK / 40)
        colour = (colour + SHARPEN * (colour - soft)).clip(0, 255)

    # 2. which pixel has which colour
    layers = []
    if name in INK:  # the white rim of the file is not on the cards
        layers = [("#000000", whole & (printed | (colour.mean(axis=2) < 128)))]
    elif name in COLOURS:
        pixels = colour[whole].astype(np.float32)
        cv2.setRNGSeed(1)
        _, _, middles = cv2.kmeans(pixels[::7], COLOURS[name], None, (3, 50, 0.5), 5, cv2.KMEANS_PP_CENTERS)
        nearest = np.linalg.norm(colour[:, :, None] - middles, axis=3).argmin(axis=2)
        order = np.argsort(-middles.sum(axis=1))
        for i, k in enumerate(order):
            b, g, r = middles[k].round().astype(int)
            layers.append((f"#{r:02x}{g:02x}{b:02x}", whole if i == 0 else whole & (nearest == k)))
    else:
        grey = colour.mean(axis=2)
        dark, light = np.percentile(grey[whole], (4, 96))
        layers = [("#ffffff", whole), ("#000000", whole & (grey < (dark + light) / 2))]

    # 3. the file
    h, w = whole.shape
    paths = "".join(f'<path fill="{c}" fill-rule="evenodd" d="{path_of(m, specks)}"/>' for c, m in layers)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{paths}</svg>\n'


def tile(image, size=150):
    """The image on green."""
    out = np.full((size, size, 3), (90, 160, 90), np.float32)
    if image is not None:
        f = (size - 10) / max(image.shape[:2])
        small = cv2.resize(image, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC).astype(np.float32)
        h, w = small.shape[:2]
        a = small[..., 3:] / 255
        out[5 : 5 + h, 5 : 5 + w] = small[..., :3] * a + out[5 : 5 + h, 5 : 5 + w] * (1 - a)
    return out


def one(name):
    """Traces the versions of a set: its three tiles, and how much file and print are alike (None without a print)."""
    drawings = {}
    images = {k: cv2.imread(str(f), cv2.IMREAD_UNCHANGED) for k in SOURCES if (f := FOLDER / k / f"{name}.png").exists()}
    source = images.get("symbol-print")
    if source is not None and name in REDRAWN:
        images["symbol-mixed"] = source
    elif source is not None and "symbol" in images and name not in (*COLOURS, *AS_FILE) and (mix := mixed(images["symbol"], source)) is not None:
        images["symbol-mixed"] = mix
    elif "symbol" in images:  # so that `mixed` has every set
        images["symbol-mixed"] = images["symbol"]
    for kind, image in images.items():
        text = traced(image, name, image is source, 120 if kind == "symbol-mixed" else 35)  # only a print is soft
        target = FOLDER / f"{kind}-svg" / f"{name}.svg"
        target.write_text(text)
        page = pymupdf.open(stream=text.encode(), filetype="svg")[0]
        f = SIZE / max(page.rect.width, page.rect.height)
        page.get_pixmap(matrix=pymupdf.Matrix(f, f), alpha=True).save(target.with_suffix(".png"))
        drawings[kind] = cv2.imread(str(target.with_suffix(".png")), cv2.IMREAD_UNCHANGED)
    tiles = [tile(source), *(tile(drawings.get(kind)) for kind in SOURCES)]
    alike = None
    if source is not None and "symbol" in drawings:
        soft = [cv2.GaussianBlur(t.mean(axis=2), (0, 0), 2).ravel() for t in tiles]
        alike = float(np.corrcoef(soft[0], soft[-1])[0, 1])
    return titled(np.hstack(tiles).astype(np.uint8), name if alike is None else f"{name}  {alike:.2f}"), alike


def main():
    names = sys.argv[1:] or sorted({f.stem for kind in SOURCES for f in (FOLDER / kind).glob("*.png")})
    for kind in SOURCES:
        (FOLDER / f"{kind}-svg").mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(2) as pool:
        made = dict(zip(names, pool.map(one, names), strict=True))
    alike = {n: a for n, (_, a) in made.items() if a is not None}
    print(len(made), "sets; file least like the print:", ", ".join(f"{n} {alike[n]:.2f}" for n in sorted(alike, key=alike.get)[:15]))
    if not sys.argv[1:]:
        rows = [t for t, _ in made.values()]
        rows += [np.zeros_like(rows[0])] * (-len(rows) % 3)
        cv2.imwrite(str(FOLDER.parent / "cutouts-symbol-svg.png"), np.vstack([np.hstack(rows[i : i + 3]) for i in range(0, len(rows), 3)]))


if __name__ == "__main__":
    main()
