"""The page's copy of the settings (src/web/lineart/settings.js) must match options.py: a static page
shows its sliders before Python is loaded."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

from card_straightener.lineart import color_names, pens
from card_straightener.lineart.options import LIMITS, PRESETS, LineartOptions
from card_straightener.models import MODELS
from card_straightener.skeleton import KINDS

COLORS = Path(__file__).resolve().parents[1] / "fixtures" / "colors.json"
SETTINGS = Path(__file__).resolve().parents[2] / "src" / "web" / "lineart" / "settings.js"


@pytest.fixture(scope="module")
def page() -> dict:
    if not shutil.which("node"):
        pytest.skip("needs Node")
    code = f"import * as s from {json.dumps(SETTINGS.as_uri())}; console.log(JSON.stringify({{defaults: s.DEFAULTS, presets: s.PRESETS, fields: s.FIELDS}}))"
    return json.loads(subprocess.run(["node", "--input-type=module", "-e", code], check=True, capture_output=True, text=True).stdout)


def test_the_page_has_words_for_every_model():
    if not shutil.which("node"):
        pytest.skip("needs Node")
    maker = SETTINGS.parents[1] / "lib" / "maker.js"
    code = f"import * as m from {json.dumps(maker.as_uri())}; console.log(JSON.stringify(Object.keys(m.MODEL_NAMES)))"
    names = json.loads(subprocess.run(["node", "--input-type=module", "-e", code], check=True, capture_output=True, text=True).stdout)
    assert set(names) == {name for name, m in MODELS.items() if "lineart" in m["uses"]}


def test_the_colours_of_the_card_layout():
    if not shutil.which("node"):
        pytest.skip("needs Node")
    studies = SETTINGS.parent / "analysis" / "studies.js"
    code = f"import * as s from {json.dumps(studies.as_uri())}; console.log(JSON.stringify(s.LAYOUT_KINDS))"
    found = json.loads(subprocess.run(["node", "--input-type=module", "-e", code], check=True, capture_output=True, text=True).stdout)
    assert dict(found) == {k: v for k, v in KINDS.items() if k != "card"}


def test_defaults_and_presets(page):
    assert page["defaults"] == json.loads(json.dumps(asdict(LineartOptions())))
    assert page["presets"] == PRESETS


def test_sliders_stay_inside_the_limits(page):
    for f in page["fields"]:
        if f["kind"] == "range" and f["name"] in LIMITS:
            low, high = LIMITS[f["name"]]
            top = f["max"] - f["by"] if "last" in f else f["max"]  # that position stands for a value of its own
            assert low <= f["min"] < top <= high and ("last" not in f or low <= f["last"]["value"] <= high), f["name"]


def colors_fixture() -> dict:
    """Pairs of colours with what pens.py and color_names.py say about them, for tests/web/color-stats.test.js."""
    rng = np.random.default_rng(49)
    one = np.concatenate([[[0, 0, 0], [255, 255, 255], [128, 128, 128], [30, 60, 200], [200, 30, 30]], rng.integers(0, 256, (35, 3))]).astype(np.uint8)  # RGB
    two = np.concatenate([[[255, 255, 255], [250, 255, 250], [129, 128, 128], [60, 30, 200], [200, 30, 60]],
                          np.clip(one[5:].astype(int) + rng.integers(-40, 41, (35, 3)), 0, 255)]).astype(np.uint8)
    a, b = pens.lab(one[:, ::-1]), pens.lab(two[:, ::-1])
    apart, said = pens.difference(a, b), [color_names.names(c[None, ::-1])[0] for c in one]
    return {"pairs": [{"a": bytes(p).hex(), "b": bytes(q).hex(), "lab": np.round([v, w], 4).tolist(), "difference": round(float(d), 4), "name": n} for p, q, v, w, d, n in zip(one, two, a, b, apart, said)]}


def test_colors_fixture_is_current():
    """If pens.py or the names change: write json.dumps(colors_fixture()) to the file, then the page's port has to follow."""
    known, now = json.loads(COLORS.read_text(encoding="utf-8")), colors_fixture()
    for k, n in zip(known["pairs"], now["pairs"], strict=True):
        assert (k["a"], k["b"], k["name"]) == (n["a"], n["b"], n["name"])
        assert np.allclose(k["lab"], n["lab"], atol=0.02) and abs(k["difference"] - n["difference"]) < 0.02


def test_the_page_has_the_same_colour_names():
    if not shutil.which("node"):
        pytest.skip("needs Node")
    file = SETTINGS.parents[1] / "lib" / "color-names.js"
    code = f"import * as m from {json.dumps(file.as_uri())}; console.log(JSON.stringify(m.COLOR_NAMES))"
    assert list(json.loads(subprocess.run(["node", "--input-type=module", "-e", code], check=True, capture_output=True, text=True).stdout).items()) == list(color_names.NAMES.items())
