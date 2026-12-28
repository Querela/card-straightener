"""The page's copy of the settings (src/web/lineart/settings.js) must match options.py: a static page
shows its sliders before Python is loaded."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

import pytest

from card_straightener.lineart.options import LIMITS, PRESETS, LineartOptions
from card_straightener.models import MODELS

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


def test_defaults_and_presets(page):
    assert page["defaults"] == json.loads(json.dumps(asdict(LineartOptions())))
    assert page["presets"] == PRESETS


def test_sliders_stay_inside_the_limits(page):
    for f in page["fields"]:
        if f["kind"] == "range" and f["name"] in LIMITS:
            low, high = LIMITS[f["name"]]
            assert low <= f["min"] < f["max"] <= high, f["name"]
