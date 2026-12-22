"""Plan 13: the committed slice fixture for the JS port (lab/port-eval/fixtures/).

`slice-synthetic.png` is a synthetic photo (synth.make_scene, fixed seed), and
`slice-synthetic.json` is `portlab.run_slice` on it: the signals' intermediate results and the
top candidates. The JS port's tests compare against it. This test fails when the Python
slice changes its output: rerun with UPDATE_PORT_FIXTURES=1, then update the JS port until its
tests pass again.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB / "py"))  # portlab; card_straightener is installed

import portlab  # noqa: E402
from card_straightener.synth import make_scene  # noqa: E402
from card_straightener.warp import card_size, rounded_alpha  # noqa: E402

PNG = LAB / "fixtures" / "slice-synthetic.png"
JSON = LAB / "fixtures" / "slice-synthetic.json"


def fake_card(width: int = 630) -> np.ndarray:
    """A card-like face: yellow border, art box, text bars (BGRA with rounded corners)."""
    w, h = card_size(width)
    img = np.full((h, w, 3), (40, 200, 240), np.uint8)
    cv2.rectangle(img, (25, 25), (w - 26, h - 26), (200, 180, 170), -1)
    cv2.rectangle(img, (50, 90), (w - 51, int(h * 0.5)), (90, 60, 160), -1)
    for i in range(8):
        y = int(h * 0.56) + i * 38
        cv2.rectangle(img, (60, y), (w - 60 - (i % 3) * 70, y + 14), (30, 30, 30), -1)
    return np.dstack([img, rounded_alpha((w, h), 0)])


def build() -> dict:
    if os.environ.get("UPDATE_PORT_FIXTURES") or not PNG.exists():
        scene = make_scene(fake_card(), np.random.default_rng(13), (480, 640), difficulty=0.6)
        cv2.imwrite(str(PNG), scene.image)
    work = cv2.imread(str(PNG), cv2.IMREAD_COLOR)
    out = portlab.run_slice(work)
    out.pop("timings")
    return {"generated_by": "lab/port-eval/tests/test_port_fixtures.py (portlab.run_slice)",
            "image": PNG.name, "opencv": cv2.__version__} | out


def test_slice_fixture_up_to_date():
    fresh = json.loads(json.dumps(build()))
    if os.environ.get("UPDATE_PORT_FIXTURES") or not JSON.exists():
        JSON.write_text(json.dumps(fresh, indent=1) + "\n")
    stored = json.loads(JSON.read_text())
    stored.pop("opencv", None), fresh.pop("opencv", None)
    assert stored == fresh, "lab/port-eval/fixtures/slice-synthetic.json is stale: rerun with UPDATE_PORT_FIXTURES=1"
