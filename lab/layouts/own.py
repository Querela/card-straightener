"""Your own card: an empty frame with your picture, and your texts where cards of that kind print them.

Needs the local card collection and, for the energy symbols, the cut-outs (lab/icons/README.md). For private use only: the
frames and symbols are the publisher's design. So the set code and the copyright line are taken out, and the card says that
it is a custom one.

  uv run lab/layouts/own.py --series sv --type Grass --art picture.png --name Mossling --hp 60 --species "Moss Pokémon" \\
      --attack "GC | Leaf Tap | 30 | Flip a coin. If heads, draw a card." --weakness "R ×2" --retreat 1 --lore "It naps in the shade."
  uv run lab/layouts/own.py --series swsh --type Supporter --rarity Uncommon --art picture.png --name "Card Sleever" --text "Draw 2 cards."

  ->  out/own/<name>.png (1200 x 1650 px). `--stage any`: for old sets with fewer than 12 Basic cards of a type.

Energy symbols, also inside of texts as {R}: G grass, R fire, W water, L lightning, P psychic, F fighting, D darkness,
M metal, Y fairy, N dragon, C colourless. The font is Cabin (OFL), loaded once to out/fonts/ (170 kB).
"""

from __future__ import annotations

import argparse
import re
import urllib.request
from functools import cache
from pathlib import Path

import cv2
import numpy as np
from eras import era
from frame import FIELDS, ROOT, VALUES, file_of, kinds, made, matches, with_art
from PIL import Image, ImageDraw, ImageFont

from card_straightener import fields
from card_straightener.art import FULL_ART

CARDS = ROOT / "out" / "own"
CABIN = "https://raw.githubusercontent.com/google/fonts/main/ofl/cabin/Cabin%5Bwdth%2Cwght%5D.ttf"
TYPES = ROOT / "out" / "icons" / "cutouts" / "type"
ENERGIES = {"G": "Grass", "R": "Fire", "W": "Water", "L": "Lightning", "P": "Psychic", "F": "Fighting", "D": "Darkness", "M": "Metal",
            "Y": "Fairy", "N": "Dragon", "C": "Colorless"}
SERIES = {"base": "base", "gym": "base", "neo": "neo", "ecard": "ecard", "ex-e": "ex", "ex": "ex", "dp": "dp", "hgss": "hgss", "bw": "bw", "sm": "sm",
          "swsh": "swsh", "sv": "sv"}  # era -> the drawing of the energy symbols
U = 2  # px of the card per px of fields.SIZE, in which all sizes below are given
INK = (24, 24, 28, 255)
COST, SMALL = 28, 14.5  # px, energy symbols of an attack and in a text
APART = 14  # px, between two attacks
NOTE = "Custom card for private use, not an official product"


@cache
def font(size: float, weight: int = 400, width: int = 100) -> ImageFont.FreeTypeFont:
    file = ROOT / "out" / "fonts" / "Cabin.ttf"
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(CABIN, timeout=30) as answer:
            file.write_bytes(answer.read())
    f = ImageFont.truetype(str(file), round(size * U))
    values = {b"Weight": weight, b"Width": width}
    f.set_variation_by_axes([values[a["name"]] for a in f.get_variation_axes()])
    return f


@cache
def energy(letter: str, design: str, size: int) -> Image.Image:
    """An energy symbol, `size` px of the card high."""
    name = ENERGIES.get(letter.upper())
    file = next((f for f in (TYPES / f"{name}-{SERIES[design]}.png", TYPES / f"{name}-sv.png", TYPES / f"{name}-sm.png") if f.exists()), None)
    if file is None:
        raise SystemExit(f"no symbol for {letter!r}: one of {', '.join(ENERGIES)}, made by lab/icons/cutouts.py")
    image = Image.open(file).convert("RGBA")
    image = image.crop(image.getchannel("A").point(lambda v: 255 * (v > 40)).getbbox())
    return image.resize((round(image.width * size / image.height), size), Image.Resampling.LANCZOS)


class Page:
    """The card while texts are set on it. Places and sizes are px of fields.SIZE."""

    def __init__(self, image: np.ndarray, design: str):
        self.image = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB)).convert("RGBA")
        self.pen, self.design = ImageDraw.Draw(self.image), design

    def line(self, text: str, x: float, y: float, size: float, weight: int = 400, anchor: str = "ls", room: float | None = None) -> float:
        """One line with its baseline at `y`; narrower letters, then smaller ones, if there is not enough `room`. Returns its width."""
        f = font(size, weight)
        if room:
            for width, share in ((100, 1), (88, 1), (75, 1), (75, 0.9), (75, 0.8), (75, 0.7)):
                f = font(size * share, weight, width)
                if f.getlength(text) <= room * U:
                    break
        self.pen.text((x * U, y * U), text, INK, f, anchor)
        return f.getlength(text) / U

    def symbol(self, letter: str, x: float, middle: float, size: float) -> float:
        """An energy symbol; returns its width."""
        image = energy(letter, self.design, round(size * U))
        self.image.alpha_composite(image, (round(x * U), round(middle * U - image.height / 2)))
        return image.width / U

    def label(self, name: str, x: float, middle: float, size: float) -> float:
        """The cut-out of a label such as Ability, if this era has one; returns its width."""
        file = TYPES.with_name("ability") / f"{name}-{SERIES[self.design]}.png"
        if not file.exists():
            return 0
        image = Image.open(file).convert("RGBA")
        image = image.resize((round(image.width * size * U / image.height), round(size * U)), Image.Resampling.LANCZOS)
        self.image.alpha_composite(image, (round(x * U), round(middle * U - image.height / 2)))
        return image.width / U

    def words(self, text: str, size: float, room: float) -> list[list[str]]:
        """The text in lines that fit into `room`; {R} is an energy symbol."""
        f, lines = font(size), []
        for paragraph in text.replace("\\n", "\n").split("\n"):
            line: list[str] = []
            for word in paragraph.split():
                if line and self.length([*line, word], f) > room * U:
                    lines.append(line)
                    line = []
                line.append(word)
            lines.append(line)
        return lines

    def length(self, line: list[str], f: ImageFont.FreeTypeFont) -> float:
        return f.getlength(re.sub(r"\{\w\}", "M", " ".join(line)))  # a symbol takes the room of an M

    def text(self, lines: list[list[str]], x: float, y: float, size: float, anchor: str = "l", room: float = 0) -> None:
        """Lines from `words`, the first baseline at `y`; `anchor` "r": aligned to the right end of `room`."""
        f = font(size)
        for k, line in enumerate(lines):
            at, base = x + (room - self.length(line, f) / U if anchor == "r" else 0), y + k * size * 1.17
            for part in re.split(r"(\{\w\})", " ".join(line)):
                if re.fullmatch(r"\{\w\}", part):
                    self.symbol(part[1], at, base - 0.33 * size, SMALL * size / 17)
                    at += f.getlength("M") / U
                else:
                    self.pen.text((at * U, base * U), part, INK, f, "ls")
                    at += f.getlength(part) / U


def attacks(page: Page, place: tuple[int, int, int, int], blocks: list[tuple[str, str, str, str]]) -> None:
    """The attacks (cost, name, damage, text) one below the other, in the middle of their place; with much text in smaller letters."""
    x0, y0, x1, y1 = place
    for size in (17, 16, 15, 14, 13, 12):
        texts = [page.words(text, size, x1 - x0 - 16) if text else [] for *_, text in blocks]
        heights = [COST + 4 + len(t) * size * 1.17 for t in texts]
        if sum(heights) + APART * (len(blocks) + 1) <= y1 - y0:
            break
    else:
        raise SystemExit("too much text for the attacks")
    y = y0 + (y1 - y0 - sum(heights) - APART * (len(blocks) - 1)) * 0.45
    for (cost, name, damage, _), lines, height in zip(blocks, texts, heights):
        middle, x = y + COST / 2, x0 + 8.0
        if cost.lower() == "ability":
            x += page.label("Ability", x, middle, COST - 4)
            cost = ""
        for letter in cost:
            x += page.symbol(letter, x, middle, COST) + 3
        left = max(x + 12, x0 + 150) if cost else x + 10 if x > x0 + 8 else x
        page.line(name, left, middle + 8, 24, 650, room=x1 - 90 - left)
        page.line(damage, x1 - 8, middle + 9, 27, 600, "rs")
        page.text(lines, x0 + 8, y + COST + 2 + size, size)
        y += height + APART


def split(text: str, parts: int) -> tuple[str, ...]:
    """`a | b | c`, filled up with empty parts."""
    found = [p.strip() for p in text.split("|", parts - 1)]
    return (*found, *[""] * (parts - len(found)))


def emptied(image: np.ndarray, places: dict[str, tuple[int, int, int, int]]) -> np.ndarray:
    """The frame (BGRA) without the set, the number and the copyright line of the cards it is made from. Everything there runs
    level, also the edge of the border, so each row is filled with its own colours beside the place."""
    out, f = image.copy(), image.shape[1] / fields.SIZE[0]
    beside = max(2, round(8 * f))
    for name in ("number", "set", "copyright"):
        if name not in places:
            continue
        x0, y0, x1, y1 = (round(v * f) for v in places[name])
        rows = out[y0 - round(f):y1 + round(f)]
        left, right = (np.median(rows[:, a:b], axis=1, keepdims=True) for a, b in ((x0 - beside, x0), (x1, x1 + beside)))
        # At the side of the card only the inner colours: the border is on the other side.
        a, b = (left, right) if name == "copyright" else (right, right) if places[name][0] < fields.SIZE[0] / 2 else (left, left)
        share = np.linspace(0, 1, x1 - x0)[None, :, None]
        rows[:, x0:x1] = np.rint(a * (1 - share) + b * share)
    return out


def main() -> None:
    """Flow:
      1. The frame of the kind, made if it is not there, without the marks of the set.
      2. The picture behind it, all twice as large, so that the letters are sharp.
      3. The texts: the head, the attacks or the text of a trainer card, the row with weakness, the lower end.
    """
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in FIELDS:
        p.add_argument(f"--{n}", default={"lang": "en", "stage": None}.get(n))
    p.add_argument("--art", type=Path, required=True, help="your picture")
    p.add_argument("--previous", type=Path, help="picture of the previous stage")
    for n, text in {"name": "name of the card", "hp": "HP", "evolves": "name of the previous stage", "species": "the line below the art",
                    "weakness": '"R ×2"', "resistance": '"F -30"', "lore": "text at the lower right", "illustrator": "who made the picture",
                    "number": "your own numbering", "text": "text of a trainer card"}.items():
        p.add_argument(f"--{n}", default="", help=text)
    p.add_argument("--retreat", type=int, default=0, help="number of energies")
    p.add_argument("--attack", action="append", default=[], metavar="COST|NAME|DAMAGE|TEXT", help="may be given several times; COST: letters, or `ability`")
    p.add_argument("--fresh", action="store_true", help="make the frame again")
    a = p.parse_args()
    trainer = bool(a.text)
    if not trainer:
        a.stage, a.rarity = a.stage or "Basic", a.rarity or "Common"
    a.stage = None if a.stage == "any" else a.stage  # for kinds with few cards

    # 1. The frame.
    wanted = [getattr(a, n) for n in FIELDS]
    file = file_of(wanted)
    if a.fresh or not file.exists() or file.stat().st_mtime < Path(__file__).with_name("frame.py").stat().st_mtime:
        file = made(wanted)[0]
    framed = cv2.imread(str(file), cv2.IMREAD_UNCHANGED)
    some = next(c for k, v in kinds().items() if matches(wanted, k) for c in v)
    design = era(some) or "sv"
    places = fields.PLACES[design, "Trainer" if trainer else "Pokemon"]
    framed = emptied(framed, places)

    # 2. The picture. The window is the largest transparent piece, the one of the previous stage a smaller one.
    size = (fields.SIZE[0] * U, fields.SIZE[1] * U)
    framed = cv2.resize(framed, size, interpolation=cv2.INTER_CUBIC)
    _, _, stats, _ = cv2.connectedComponentsWithStats((framed[..., 3] < 128).astype(np.uint8))
    holes = sorted((tuple(int(v) for v in s) for s in stats[1:] if s[4] > 2000), key=lambda s: -s[4])

    def window(s: tuple[int, ...]) -> tuple[float, float, float, float]:
        return s[0] / size[0], s[1] / size[1], (s[0] + s[2]) / size[0], (s[1] + s[3]) / size[1]

    def read(path: Path) -> np.ndarray:
        if (image := cv2.imread(str(path), cv2.IMREAD_COLOR)) is None:
            raise SystemExit(f"cannot read {path}")
        return image

    card = with_art(framed, window(holes[0]) if holes else FULL_ART, read(a.art))
    if a.previous and len(holes) > 1:
        small = with_art(framed, window(holes[1]), read(a.previous))
        x, y, w, h, _ = holes[1]
        card[y:y + h, x:x + w] = small[y:y + h, x:x + w]
    page = Page(card, design)

    # 3. The texts.
    x0, y0, x1, y1 = places["name"]
    page.line(a.name, x0 + 6, (y0 + y1) / 2 + 9, 30 if trainer else 28, 650, room=(x1 - x0) - 20)
    if trainer:
        x0, y0, x1, y1 = places["text"]
        page.text(page.words(a.text, 19, x1 - x0 - 24), x0 + 12, y0 + 40, 19)
    else:
        if a.hp:
            x0, y0, x1, y1 = places["hp"]
            wide = page.line(a.hp, x1 - 6, (y0 + y1) / 2 + 12, 35, 600, "rs")
            page.line("HP", x1 - 9 - wide, (y0 + y1) / 2 + 12, 13, 700, "rs")
        if a.evolves and "evolves" in places:
            x0, y0, x1, y1 = places["evolves"]
            page.line(f"Evolves from {a.evolves}", x0 + 6, y1 - 4, 14, 500, room=x1 - x0 - 12)
        if a.species:
            x0, y0, x1, y1 = places["species"]
            page.line(a.species, (x0 + x1) / 2, (y0 + y1) / 2 + 4, 12.5, anchor="ms", room=x1 - x0)
        if a.attack:
            attacks(page, places["attacks"], [split(t, 4) for t in a.attack])  # type: ignore[misc]
        for (x0, y0, _, y1), text in zip(VALUES.get(design, []), (a.weakness, a.resistance, "C" * a.retreat)):
            middle, x = (y0 + y1) / 2 + 1, float(x0)
            symbols, _, value = text.partition(" ")
            for letter in symbols:
                x += page.symbol(letter, x, middle, 20) + 2
            page.line(value, x + 3, middle + 7, 20, 600)
        if a.lore and "lore" in places:
            x0, y0, x1, y1 = places["lore"]
            page.text(page.words(a.lore, 12.5, x1 - x0 - 10), x0, y0 + 18, 12.5, "r", x1 - x0 - 6)
    if a.illustrator:
        x0, _, x1, y1 = places["illustrator"]
        page.line(f"Illus. {a.illustrator}", x0 + 2, y1 - 6, 11.5, 500, room=x1 - x0)
    if a.number:
        x0, y0, x1, y1 = places["number"]
        page.line(a.number, x0 + 2, (y0 + y1) / 2 + 5, 14, 600)
    page.line(NOTE, fields.SIZE[0] / 2, fields.SIZE[1] - 9, 9, anchor="ms")
    CARDS.mkdir(parents=True, exist_ok=True)
    out = CARDS / ((re.sub(r"[^\w-]+", "_", a.name) or "card") + ".png")
    page.image.convert("RGB").save(out, dpi=(1200 / 63 * 25.4,) * 2)
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
