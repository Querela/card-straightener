"""Tests for `--fill-missing` (pipeline.fill_missing) and the fixture it shares with the corner picker.

`tests/fixtures/fill-fixtures.json` holds the made-up pixels of a drawn card; `tests/web/fill.test.js` draws the same card and
checks src/web/lib/fill.js against them. Regenerate after an intended change:
    UPDATE_FILL_FIXTURES=1 uv run scripts/run_tests.py -k fill
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest

from card_straightener.pipeline import FILL_MOST, fill_missing

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "fill-fixtures.json"
SIZE = (60, 84)
# name, missing px at the right end of the first and of the last row, missing px at the bottom
CASES = [("right", 3, 3, 0), ("slanted", 0, 3, 0), ("bottom", 0, 0, 2), ("corner", 2, 3, 3)]


def drawn(first: int, last: int, bottom: int) -> tuple[np.ndarray, np.ndarray]:
    """A card with a pattern of whole numbers, and its coverage (255: in the photo)."""
    w, h = SIZE
    y, x = np.mgrid[:h, :w]
    card = np.stack([(x * 9) % 256, (y * 7) % 256, (x * y) % 256], -1).astype(np.uint8)
    seen = (x < w - (first + (last - first) * y // (h - 1))) & (y < h - bottom)
    card[~seen] = 0
    return card, np.where(seen, 255, 0).astype(np.uint8)


def test_fixture_up_to_date():
    fresh = {"size": list(SIZE), "most": FILL_MOST, "cases": []}
    for name, *gap in CASES:
        card, coverage = drawn(*gap)
        made = fill_missing(card, coverage, SIZE, 0)
        assert made is not None and made[coverage == 0].all()
        fresh["cases"].append({"name": name, "gap": gap, "made": np.flatnonzero(made).tolist(), "colors": card[made].ravel().tolist()})
    if os.environ.get("UPDATE_FILL_FIXTURES"):
        FIXTURE.write_text(json.dumps(fresh) + "\n")
    assert json.loads(FIXTURE.read_text()) == fresh, "tests/fixtures/fill-fixtures.json is stale: rerun with UPDATE_FILL_FIXTURES=1"


@pytest.mark.parametrize("gap", [(0, 0, 0), (4, 4, 0), (0, 0, 9)])
def test_nothing_or_too_much_missing_changes_nothing(gap):
    card, coverage = drawn(*gap)
    before = card.copy()
    assert fill_missing(card, coverage, SIZE, 0) is None
    assert (card == before).all()


def test_margin_stays_and_the_edge_is_continued():
    w, h = SIZE
    card = np.full((h + 10, w + 10, 3), 90, np.uint8)
    coverage = np.full(card.shape[:2], 255, np.uint8)
    coverage[:, w + 3:] = 0  # the card's last 2 columns and the margin
    card[coverage == 0] = 0
    made = fill_missing(card, coverage, SIZE, 5)
    assert made is not None and (card[5:5 + h, 5:5 + w] == 90).all()
    assert not made[:, w + 5:].any() and (card[:, w + 5:] == 0).all()
