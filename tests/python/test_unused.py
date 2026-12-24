"""The notes that explain unused code (scripts/unused.py)."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("unused", Path(__file__).resolve().parents[2] / "scripts" / "unused.py")
unused = importlib.util.module_from_spec(spec)
spec.loader.exec_module(unused)


@pytest.mark.parametrize("source, line, ok", [
    ("X = 1  # unused (2026-12-25, plan 27): for the debug image", 1, True),
    ("# unused (2026-12-25): kept for the port\n# (second line)\nX = 1", 3, True),
    ("// unused (2026-12-25, plan 9): curve editing\nconst x = 1;", 2, True),
    ("X = 1  # unused", 1, False),  # no date, no reason
    ("X = 1  # unused (2026-12-25):", 1, False),
    ("# unused (2026-12-25): another one\nY = 2\nX = 1", 3, False),  # belongs to Y
])
def test_note(source, line, ok):
    assert unused.explained(source.splitlines(), line) is ok
