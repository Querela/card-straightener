#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
#   "pillow>=11.3",  # AVIF support
#   "onnxruntime>=1.18",
#   "pytest>=8",
# ]
# ///
"""Run the test suite: uv run scripts/run_tests.py [pytest args]"""

import sys
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
sys.exit(pytest.main([str(root / "tests"), "-q", "-p", "no:cacheprovider", *sys.argv[1:]]))
