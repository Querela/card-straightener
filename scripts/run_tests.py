"""Run the test suite from any folder; same as uv run pytest in the project: uv run scripts/run_tests.py [pytest args]"""

import sys
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
sys.exit(pytest.main(["--rootdir", str(root), "-c", str(root / "pyproject.toml"), str(root / "tests"), *sys.argv[1:]]))
