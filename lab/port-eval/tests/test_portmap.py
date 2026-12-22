"""Plan 13: the JS port must be reviewed when a ported Python function changes (port map)."""

from __future__ import annotations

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
