"""Clickable mockup of the mode Analysis (plan 49), one file with everything in it. Shows card art, so it stays on this computer.
  uv run lab/lineart-eval/study_mockup.py   ->  out/lineart-eval/mockup-analysis.html
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

import cv2
import numpy as np
from common import OUT, ROOT
from composition import greys, lines_picture, planes, shapes
from shading import light_shadow, show, tones
from study_cards import load

from card_straightener.boxes import boxes
from card_straightener.imageio import load_image
from card_straightener.info import inspect
from card_straightener.lineart import Lineart, LineartOptions, color_names, numbers, pens, pictures

KINDS = {"layout": (120, 160, 90), "text": (60, 170, 245), "stamp": (190, 90, 200)}  # BGR; everything else is an icon
ICON = (90, 90, 235)


def data(img: np.ndarray, quality: int = 85, lossless: bool = False) -> str:
    ok, buf = cv2.imencode(".png", img) if lossless else cv2.imencode(".webp", img, [cv2.IMWRITE_WEBP_QUALITY, quality])
    assert ok
    return f"data:image/{'png' if lossless else 'webp'};base64," + base64.b64encode(buf.tobytes()).decode()


def layout(card: np.ndarray) -> np.ndarray:
    """The card as flat areas: border, art, texts, icons, stamps."""
    w, h = 734, round(734 * card.shape[0] / card.shape[1])
    out = np.full((h, w, 3), (70, 64, 58), np.uint8)
    found = boxes(inspect(card).record(), w / h)

    def area(b: list[float], color: tuple[int, int, int]) -> None:
        cv2.rectangle(out, (round(b[0] * w), round(b[1] * h)), (round(b[2] * w), round(b[3] * h)), color, -1, cv2.LINE_AA)
    area(found.get("border", [0.03, 0.022, 0.97, 0.978]), (104, 97, 90))
    if "layout" in found:
        area(found["layout"], KINDS["layout"])
    for key, b in found.items():
        if key not in ("border", "layout"):
            area(b, KINDS.get(key.split(":")[0], ICON))
    return out


def card(name: str) -> dict:
    img = load_image(ROOT / "examples" / f"{name}.png").bgr
    d = load(name)
    line = Lineart(img)
    r = line.run(LineartOptions(window="art", remove_icons=True), colors=True)
    plane = planes(d, 0.6)
    ls, base = light_shadow(d, "planes", 60)

    def flat(what: str) -> np.ndarray:
        p = pictures.picture(r, what).astype(np.float32)
        under = cv2.resize(cv2.cvtColor(r.art, cv2.COLOR_BGR2RGB), p.shape[1::-1]) if what == "subject" else 255
        rgb = p[..., :3] * p[..., 3:] / 255 + under * (1 - p[..., 3:] / 255)
        return cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_RGB2BGR)
    return {"name": name, "window": list(line.art_window() or r.window), "pictures": {
        "card": data(img, lossless=True), "art": data(r.cut), "filled": data(r.art), "subject": data(flat("subject")), "flat": data(r.flat), "lines": data(flat("lines")),
        "light": data(show(d, ls, base)), "result": data(r.image), "numbers": data(numbers.picture(r.numbers())),
        "layout": data(layout(img)), "tones": data(tones(d["art"], 4, True)), "planes": data(greys(plane)), "shapes": data(shapes(plane)), "mainlines": data(lines_picture(d, plane))}}


if __name__ == "__main__":
    rgb = lambda h: [int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]  # noqa: E731
    palette = pens.load(ROOT / "data/pens/ohuhu-kahuku-120.json").pens
    names = [{"name": n, "rgb": rgb(h)} for n, h in color_names.NAMES.items()]
    kept = OUT / "cards" / "mockup.json"  # takes most of the time; delete it after changes to the pictures
    if not kept.exists():
        kept.write_text(json.dumps([card(n) for n in ("ME02_EN_42", "HGSS4_EN_63", "EX6_EN_63")]))
    out = {"cards": json.loads(kept.read_text()), "pens": [{"code": p.code, "name": p.name, "rgb": rgb(p.hex)} for p in palette], "names": names}
    css = "\n".join((ROOT / "src/web" / f).read_text() for f in ("ui/base.css", "ui/components.css", "lineart/lineart.css"))
    page = Path(__file__).with_suffix(".html").read_text().replace("/*CSS*/", css, 1).replace("/*DATA*/", json.dumps(out), 1)
    (OUT / "mockup-analysis.html").write_text(page)
    print(OUT / "mockup-analysis.html", len(page) // 1000, "kB")
