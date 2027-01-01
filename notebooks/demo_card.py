"""Draw a made-up card and a photo of it, for the demo notebook and the WebGPU trial: no real card is in git.

  uv run notebooks/demo_card.py            # out/demo/card.png (flat) and out/demo/photo.jpg (on a table, tilted)
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np

from card_straightener.synth import make_scene
from card_straightener.warp import card_size, rounded_alpha

INK = (40, 30, 30)  # all colours are BGR


def draw_card(width: int = 750) -> np.ndarray:
    """A card face (BGRA, rounded corners): yellow border, an art window with a creature in a landscape, lines of text."""
    w, h = card_size(width)
    img = np.full((h, w, 3), (60, 205, 245), np.uint8)
    s = width / 750  # the numbers below are for a card of 750 x 1048 px

    def at(*xy: float) -> tuple[int, ...]:
        return tuple(round(v * s) for v in xy)

    def shape(points: list[tuple[float, float]], color: tuple[int, int, int]) -> None:
        pts = np.array([at(*p) for p in points], np.int32)
        cv2.fillPoly(img, [pts], color, cv2.LINE_AA)
        cv2.polylines(img, [pts], True, INK, round(5 * s), cv2.LINE_AA)

    def oval(center: tuple[float, float], axes: tuple[float, float], color: tuple[int, int, int], angle: float = 0) -> None:
        cv2.ellipse(img, at(*center), at(*axes), angle, 0, 360, color, -1, cv2.LINE_AA)
        cv2.ellipse(img, at(*center), at(*axes), angle, 0, 360, INK, round(5 * s), cv2.LINE_AA)

    def text(what: str, xy: tuple[float, float], size: float, thick: float = 2) -> None:
        cv2.putText(img, what, at(*xy), cv2.FONT_HERSHEY_SIMPLEX, size * s, INK, max(1, round(thick * s)), cv2.LINE_AA)

    # the face and the art window with sky, sun, hills and grass
    cv2.rectangle(img, at(32, 32), at(718, 1016), (205, 225, 215), -1)
    left, top, right, bottom = 66, 112, 684, 490
    sky = np.linspace((235, 190, 120), (250, 235, 205), round((bottom - top) * s))
    img[round(top * s):round(top * s) + len(sky), round(left * s):round(right * s)] = sky[:, None]
    oval((590, 185), (38, 38), (90, 220, 255))
    shape([(66, 400), (190, 250), (300, 380), (430, 270), (684, 410), (684, 490), (66, 490)], (150, 170, 110))
    shape([(66, 430), (240, 405), (470, 425), (684, 400), (684, 490), (66, 490)], (90, 180, 110))

    # the creature: tail, ears, body, head, face
    shape([(455, 430), (540, 380), (520, 330), (590, 300), (565, 385), (480, 460)], (70, 120, 235))
    shape([(305, 245), (280, 150), (350, 215)], (70, 120, 235))
    shape([(405, 215), (475, 150), (450, 245)], (70, 120, 235))
    oval((380, 400), (88, 75), (80, 140, 245))
    oval((380, 415), (48, 50), (190, 225, 250))
    oval((378, 275), (88, 72), (80, 140, 245))
    for x in (345, 412):
        oval((x, 268), (13, 18), (50, 40, 40))
        cv2.circle(img, at(x + 4, 261), round(5 * s), (255, 255, 255), -1, cv2.LINE_AA)
    cv2.ellipse(img, at(378, 300), at(20, 14), 0, 10, 170, INK, round(5 * s), cv2.LINE_AA)
    for x in (325, 435):
        oval((x, 462), (30, 16), (70, 120, 235))
    cv2.rectangle(img, at(left, top), at(right, bottom), (60, 130, 160), round(8 * s))

    # title, attacks, small print
    text("Demofox", (66, 92), 1.5, 4)
    text("HP 60", (570, 90), 1.1, 3)
    for y, name, damage in ((590, "Quick Test", "20"), (720, "Flat Scan", "50")):
        text(name, (190, y), 1.2, 3)
        text(damage, (610, y), 1.2, 3)
        oval((105, y - 14), (22, 22), (70, 120, 235))
        text("This card is drawn by a program for the demo.", (70, y + 48), 0.75)
    cv2.line(img, at(66, 850), at(684, 850), INK, round(2 * s))
    text("Not a real card", (70, 985), 0.7)
    return np.dstack([img, rounded_alpha((w, h), 0)])


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-o", "--output", type=Path, default=Path("out/demo"), help="directory (default out/demo)")
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    card = draw_card()
    scene = make_scene(card, np.random.default_rng(12), (1200, 1600), difficulty=0.5)
    cv2.imwrite(str(args.output / "card.png"), card)
    cv2.imwrite(str(args.output / "photo.jpg"), scene.image, [cv2.IMWRITE_JPEG_QUALITY, 95])
    print(f"wrote   {args.output / 'card.png'} and {args.output / 'photo.jpg'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
