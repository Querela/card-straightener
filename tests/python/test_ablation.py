"""The ablation's per-card scoring (plan 25): every annotated card, not only the primary."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ablation.py"


@pytest.fixture(scope="module")
def ablation():
    sys.path.append(str(SCRIPT.parent))  # for the modules that the script imports from its own folder
    spec = importlib.util.spec_from_file_location("ablation_script", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def box(x: float, y: float, w: float = 100, h: float = 140) -> np.ndarray:
    return np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], float)


def test_card_errors_pair_one_to_one(ablation):
    refs = np.array([box(0, 0), box(300, 0), box(600, 0)])
    # found in another order, one slightly off, the third card missed, plus a found card on nothing
    found = [box(302, 1), box(0, 0), box(900, 500)]
    errs = ablation.card_errors(found, refs)
    assert errs[0] == pytest.approx(0.0)
    assert 0 < errs[1] < 0.05
    assert errs[2] is None


def test_card_rows_and_summary(ablation):
    full = [{"key": "real/a.jpg", "error": 0.01, "cards": [0.01, 0.02, None]},
            {"key": "real/b.jpg", "error": 0.003}, {"key": "real/c.jpg", "error": 1.0}]
    rows = ablation.card_rows(full)
    assert rows == {"real/a.jpg#1": 0.01, "real/a.jpg#2": 0.02, "real/a.jpg#3": None,
                    "real/b.jpg": 0.003, "real/c.jpg": None}
    base = rows
    s = ablation.summarize_cards(full, base)
    assert s["n"] == 5 and s["missed"] == 2 and s["found"] == pytest.approx(0.6)
    assert s["ok@2%"] == pytest.approx(0.4)  # 0.01 and 0.003 (0.02 is not below 2 %)
    assert s["worse"] == s["better"] == 0
    # a variant that loses card 2 and finds card 3
    var = [{"key": "real/a.jpg", "error": 0.01, "cards": [0.01, None, 0.004]},
           {"key": "real/b.jpg", "error": 0.003}, {"key": "real/c.jpg", "error": 1.0}]
    s = ablation.summarize_cards(var, base)
    assert s["worse"] == 1 and s["better"] == 1 and s["missed"] == 2


def test_masked_pass_is_a_variant(ablation):
    v = ablation.variants()
    assert v["-masked_pass"].masked_pass == "off"
    assert ablation.describe("-masked_pass") and ablation.describe("-inner_card")
