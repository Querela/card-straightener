#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf", "opencv-python-headless", "numpy"]
# ///
"""Rarity symbols and energy logos from a card list (PDF) of pokemon.com, where they are vector drawings.

    uv run lab/icons/checklist.py                # all lists in data/collection/extra-data/cardlists/

The site does not answer scripts, so the file has to be saved with a browser, to `data/collection/extra-data/cardlists/`. Result: `out/icons/cutouts/vector/<set>/` with an
SVG and a transparent PNG (512 px) per symbol, and the overview `out/icons/cutouts-vector.png`. For private use, as all
cut-outs: the symbols belong to Nintendo, Creatures and GAME FREAK.

(An own environment because of PyMuPDF, which only this script needs.)
"""

import re
from pathlib import Path

import cv2
import numpy as np
import pymupdf

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out/icons/cutouts/vector"
LISTS = ROOT / "data/collection/extra-data/cardlists"
LARGEST = 16  # pt; larger drawings are the page's background and logos
SIZE = 512  # px of the PNG


def beside(shapes, x0, x1, y0, y1):
    """The drawings whose middle is inside a box."""
    found = []
    for shape in shapes:
        r = shape["rect"]
        if x0 <= (r.x0 + r.x1) / 2 <= x1 and y0 <= (r.y0 + r.y1) / 2 <= y1:
            found.append(shape)
    return found


def symbols(page):
    """All named symbols of a page: {name: (drawings, letters)}.

    Flow:
    1. small filled drawings, and the words with their places
    2. legend: "(symbol) = name", so the symbol is what stands left of each "="
    3. energy logos: what stands between "Basic" and "Energy", named by the order of the numbers
    """
    # 1. drawings and words
    shapes = [d for d in page.get_drawings() if d["fill"] and max(d["rect"].width, d["rect"].height) < LARGEST]
    words = page.get_text("words")
    found = {}

    # 2. legend; the line is cut at each "=", a name ends where the next symbol starts
    signs = sorted((w for w in words if w[4].startswith("=")), key=lambda w: w[0])
    for i, sign in enumerate(signs):
        end = signs[i + 1][0] if i + 1 < len(signs) else page.rect.x1
        line = [w for w in words if abs(w[1] - sign[1]) < 3 and sign[0] <= w[0] < end]
        name = " ".join(re.findall(r"[A-Za-z]{2,}", " ".join(w[4] for w in sorted(line, key=lambda w: w[0]))))
        symbol = beside(shapes, sign[0] - 17, sign[0], sign[1] - 1, sign[3] + 1)
        if symbol:
            found["rarity " + name] = symbol

    # 3. energy logos
    order = ["Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal"]
    basic = sorted((w for w in words if w[4].endswith("Basic")), key=lambda w: w[1])
    if len(basic) == len(order):
        for name, w in zip(order, basic, strict=True):
            found["type " + name] = beside(shapes, w[2], w[2] + 11, w[1] - 1, w[3] + 1)
    return found


def path_of(shape):
    """The SVG path of a drawing."""
    d, at = [], None
    for item in shape["items"]:
        kind, points = item[0], item[1:]
        if kind == "re":
            r = points[0]
            d.append(f"M{r.x0:.3f} {r.y0:.3f}H{r.x1:.3f}V{r.y1:.3f}H{r.x0:.3f}Z")
            at = None
            continue
        if kind == "qu":
            q = points[0]
            d.append("M" + "L".join(f"{p.x:.3f} {p.y:.3f}" for p in (q.ul, q.ur, q.lr, q.ll)) + "Z")
            at = None
            continue
        # a new part starts where the last one did not end
        if at is None or abs(at - points[0]) > 1e-3:
            d.append(f"M{points[0].x:.3f} {points[0].y:.3f}")
        d.append(("L" if kind == "l" else "C") + " ".join(f"{p.x:.3f} {p.y:.3f}" for p in points[1:]))
        at = points[-1]
    return "".join(d) + "Z"


def svg(shapes):
    """The drawings of a symbol as one SVG file."""
    box = pymupdf.Rect(shapes[0]["rect"])
    for shape in shapes:
        box |= shape["rect"]
    paths = "".join(
        '<path fill="#{:02x}{:02x}{:02x}" fill-rule="{}" d="{}"/>'.format(
            *(round(v * 255) for v in s["fill"]), "evenodd" if s.get("even_odd") else "nonzero", path_of(s)
        )
        for s in shapes
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box.x0:.3f} {box.y0:.3f} {box.width:.3f} {box.height:.3f}">'
        f"{paths}</svg>\n"
    )


def main():
    rows = []
    for file in sorted(LISTS.glob("*.pdf")):
        folder = OUT / file.name.split("_")[0]
        found = symbols(pymupdf.open(file)[0])
        if not found:
            print(f"{folder.name}: no drawings (lists up to 2022 use the letters of a symbol font)")
            continue
        folder.mkdir(parents=True, exist_ok=True)
        tiles = []
        for name, shapes in found.items():
            text = svg(shapes)
            target = folder / f"{name}.svg"
            target.write_text(text)
            drawing = pymupdf.open(stream=text.encode(), filetype="svg")[0]
            scale = SIZE / max(drawing.rect.width, drawing.rect.height)
            drawing.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=True).save(target.with_suffix(".png"))
            image = cv2.imread(str(target.with_suffix(".png")), cv2.IMREAD_UNCHANGED).astype(np.float32)
            tile = np.full((160, 160, 3), 170, np.float32)
            small = cv2.resize(image, None, fx=140 / SIZE, fy=140 / SIZE, interpolation=cv2.INTER_AREA)
            h, w = small.shape[:2]
            alpha = small[:, :, 3:] / 255
            part = tile[10 : 10 + h, 10 : 10 + w]
            part[:] = part * (1 - alpha) + small[:, :, :3] * alpha
            tiles.append(tile)
        print(f"{folder.name}: {', '.join(p.stem for p in sorted(folder.glob('*.svg')))}")
        rows.append(tiles)
    columns = max(map(len, rows), default=0)
    if columns:
        empty = np.full((160, 160, 3), 170, np.float32)
        sheet = np.vstack([np.hstack(tiles + [empty] * (columns - len(tiles))) for tiles in rows])
        cv2.imwrite(str(OUT.parent.parent / "cutouts-vector.png"), sheet.astype(np.uint8))


if __name__ == "__main__":
    main()
