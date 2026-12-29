"""Mockup of the placement aids (plan 42): one self-contained page that can be tried out.

  uv run lab/placement-aids/build.py   ->  out/placement-mockup/index.html

Needs examples/image24.webp (not in git). The page is mockup.html with the picker's real stylesheets and
geometry.js put in, and two scenes: the photo around both cards, and the same picture seen at an angle.
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "src" / "web"
OUT = ROOT / "out" / "placement-mockup"

CROP_Y = (840, 2020)  # rows of the photo around both cards; the full width is kept
# On the visible sides of the left card, from line fits to its edges (image px)
POINTS = {
    "top": [[300, 956.57], [650, 925.91]],
    "right": [],
    "bottom": [[700, 1897.46], [360, 1927.33]],
    "left": [[187.8, 1680], [145.74, 1200]],
}
SAVED = [[816.6, 912.27], [1504.43, 942.27], [1461.06, 1913.65], [774.84, 1882.98]]  # card 1, data/annotations.jsonl
VISIBLE = [[811.6, 915.0], [814.5, 948.0]]  # the short piece of the hidden side in the gap between the cards
CORNERS = [[811.5, 911.8], [896.4, 1880.4]]  # the hidden side: from the visible corner, parallel to the left side
TILT = (24.0, 20.0)  # degrees around the horizontal and the vertical axis


def tilt(w: int, h: int) -> np.ndarray:
    """Homography of a camera that looks at the picture at an angle, scaled to stay inside w x h."""
    f = 1.4 * w
    k = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]])
    ax, ay = np.radians(TILT)
    rx = np.array([[1, 0, 0], [0, np.cos(ax), -np.sin(ax)], [0, np.sin(ax), np.cos(ax)]])
    ry = np.array([[np.cos(ay), 0, np.sin(ay)], [0, 1, 0], [-np.sin(ay), 0, np.cos(ay)]])
    # the picture plane at distance f, turned around its centre
    plane = np.array([[1, 0, -w / 2], [0, 1, -h / 2], [0, 0, 0]], float)
    m = k @ (ry @ rx @ plane + np.array([[0, 0, 0], [0, 0, 0], [0, 0, f]]))
    c = cv2.perspectiveTransform(np.float64([[[100, 40], [w - 60, 40], [w - 60, h - 40], [100, h - 40]]]), m)[0]
    lo, hi = c.min(0), c.max(0)
    s = min(w / (hi[0] - lo[0]), h / (hi[1] - lo[1]))
    return np.array([[s, 0, -s * lo[0]], [0, s, -s * lo[1]], [0, 0, 1]]) @ m


def scene(img: np.ndarray, move, check: list, label: str) -> dict:
    """A picture as JPEG with its points; `move` maps points of the photo to it."""
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    assert ok
    return {
        "src": "data:image/jpeg;base64," + base64.b64encode(jpg.tobytes()).decode(),
        "w": img.shape[1], "h": img.shape[0],
        "points": {e: move(p) for e, p in POINTS.items()},
        "saved": move(SAVED), "check": move(check), "checkLabel": label,
    }


def main() -> None:
    photo = cv2.imread(str(ROOT / "examples" / "image24.webp"))
    if photo is None:
        raise SystemExit("examples/image24.webp is missing (the example photos are not in git)")
    crop = photo[CROP_Y[0]:CROP_Y[1]]
    h, w = crop.shape[:2]
    m = tilt(w, h)

    def shift(pts: list) -> list:
        return [[round(x, 2), round(y - CROP_Y[0], 2)] for x, y in pts]

    def turn(pts: list) -> list:
        if not pts:
            return []
        return np.round(cv2.perspectiveTransform(np.float64([shift(pts)]), m)[0], 2).tolist()

    scenes = {
        "photo": scene(crop, shift, VISIBLE, "the visible piece at the top right corner"),
        "tilt": scene(cv2.warpPerspective(crop, m, (w, h), flags=cv2.INTER_AREA, borderValue=(40, 36, 34)), turn, CORNERS, "the true side"),
    }
    # the shared code: a page of one file has no modules to import from
    geometry = re.sub(r"export \{.*?\};", "", (WEB / "lib" / "geometry.js").read_text(), flags=re.S)
    picker = (WEB / "picker" / "picker.css").read_text()
    css = "\n".join([(WEB / "ui" / "base.css").read_text(), (WEB / "ui" / "components.css").read_text(), picker])
    page = (Path(__file__).parent / "mockup.html").read_text()
    for mark, text in {"/*CSS*/": css, "/*GEOMETRY*/": geometry, "/*SCENES*/": f"const SCENES = {json.dumps(scenes)};"}.items():
        page = page.replace(mark, text)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "index.html").write_text(page)
    print(f"{OUT / 'index.html'}: {len(page) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
