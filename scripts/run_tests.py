"""Run the test suites from any folder: ruff (lint), pytest (tests/python) and, when
node is on the PATH, the web tests (tests/web). Ends with the unused code (scripts/unused.py), a
recommendation that does not change the exit code. uv run scripts/run_tests.py [pytest args]

pytest args (e.g. -k bleed) only filter the Python tests; the web tests always run in full.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
# the pyproject's testpaths (without the lab's tests: uv run pytest lab/port-eval/tests), given explicitly: pytest uses testpaths only when started in the project
testpaths = [str(root / "tests" / "python")]
print("lint (ruff check)", flush=True)
lint = subprocess.run([sys.executable, "-m", "ruff", "check", str(root)], cwd=root).returncode
py = pytest.main(["--rootdir", str(root), "-c", str(root / "pyproject.toml"), *testpaths, *sys.argv[1:]])
node = shutil.which("node")
if node:
    print("\nweb tests (node --test tests/web/*.test.js)", flush=True)
    js = subprocess.run([node, "--test", *map(str, sorted((root / "tests" / "web").glob("*.test.js")))], cwd=root).returncode
else:
    print("\nweb tests skipped: node is not on the PATH", flush=True)
    js = 0
print("\nunused code (scripts/unused.py)", flush=True)
subprocess.run([sys.executable, str(root / "scripts" / "unused.py")], cwd=root)
print(f"\nruff: {'passed' if lint == 0 else 'failed'}; pytest: {'passed' if py == 0 else f'failed ({py})'}; web: "
      f"{'skipped' if not node else 'passed' if js == 0 else f'failed ({js})'}")
sys.exit(lint or py or js)
