"""Plan 13: the JS port must be reviewed when a ported Python function changes (port map)."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB / "py"))

import portmap  # noqa: E402


def test_ported_functions_unchanged():
    entries = json.loads(portmap.MAP.read_text())["entries"]
    problems = portmap.stale(entries)
    assert not problems, ("ported Python code changed; update the JS port, then run "
                          "`python3 lab/port-eval/py/portmap.py --update`:\n" + "\n".join(problems))


def test_a_version_bump_is_not_a_change_of_the_constants():
    tree = ast.parse('CARD_W_MM = 63.0\nWIDTH: int = 750\n__version__ = "1.2.3"\n__all__ = ["CARD_W_MM"]\nprint(1)\n')
    assert [portmap._is_constant(n) for n in tree.body] == [True, True, False, False, False]
