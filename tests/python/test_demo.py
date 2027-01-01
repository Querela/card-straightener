"""The demo on Colab (plan 58): nobody runs it in CI, so this checks what can go out of date, the commands, options,
files and versions that the notebook names."""

from __future__ import annotations

import ast
import json
import re
import shlex

import cv2
import numpy as np
import pytest

from card_straightener import PROJECT_ROOT
from card_straightener.cli import COMMANDS
from card_straightener.models import MODELS

NOTEBOOK = PROJECT_ROOT / "notebooks" / "colab-demo.ipynb"
CLI = PROJECT_ROOT / "src" / "card_straightener" / "cli"


@pytest.fixture(scope="module")
def cells() -> list[dict]:
    return json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]


@pytest.fixture(scope="module")
def code(cells) -> list[str]:
    return ["".join(c["source"]) for c in cells if c["cell_type"] == "code"]


def check_command(words: list[str]) -> None:
    """`card-straightener <words>`: the command and its options exist, and the named models."""
    name, *rest = words
    assert name in COMMANDS
    source = (CLI / f"{COMMANDS[name][0]}.py").read_text(encoding="utf-8")
    for word in rest:
        if word.startswith("-"):
            assert f'"{word}"' in source, f"{name} has no option {word}"
        elif name == "models":
            assert word in MODELS


def test_stored_without_outputs(cells):
    for c in cells:
        if c["cell_type"] == "code":
            assert c["outputs"] == [] and c["execution_count"] is None


def test_cells_are_python(code):
    for source in code:
        plain = re.sub(r"^(\s*)(\w+ = )?[!%].*$", r"\1pass", source, flags=re.M)  # lines for the shell and for IPython
        ast.parse(plain)


def test_commands_and_options_exist(code):
    text = "\n".join(code)
    commands = re.findall(r"card-straightener ((?:models|extract|info|lineart)\b[^|\n]*)", text)
    assert len(commands) >= 6
    for command in commands:
        check_command(shlex.split(command.replace("2>&1", "")))
    # the web apps are started from a list
    start = next(s for s in code if "subprocess.Popen" in s)
    words = ast.literal_eval(re.search(r"Popen\((\[.*?\])", start, re.S)[1].replace("str(PORT)", "'8765'"))
    check_command(words[1:])


def test_files_exist(code):
    named = set(re.findall(r"notebooks/\w+\.py", "\n".join(code)))
    assert named == {"notebooks/demo_card.py", "notebooks/demo_timing.py"}
    assert all((PROJECT_ROOT / f).is_file() for f in named)


def test_same_onnxruntime_as_in_the_lock_file(code):
    wanted = re.search(r'ONNXRUNTIME_GPU = "([^"]+)"', "\n".join(code))[1]
    locked = re.findall(r'^name = "onnxruntime"\nversion = "([^"]+)"', (PROJECT_ROOT / "uv.lock").read_text(encoding="utf-8"), re.M)
    assert wanted in locked


def test_gpu_packages_go_into_the_environment_of_the_project(code):
    """Colab sets UV_SYSTEM_PYTHON, and `uv pip install` then ignores .venv."""
    installs = re.findall(r"!uv pip install .*", "\n".join(code))
    assert installs and all("--python .venv/bin/python" in line for line in installs)


def test_the_drawn_card(monkeypatch, tmp_path):
    """The demo starts with it, so the detection has to find it."""
    monkeypatch.syspath_prepend(str(PROJECT_ROOT / "notebooks"))
    import demo_card

    from card_straightener.pipeline import Options, process
    monkeypatch.setattr("sys.argv", ["demo_card", "-o", str(tmp_path)])
    assert demo_card.main() == 0
    assert cv2.imread(str(tmp_path / "card.png"), cv2.IMREAD_UNCHANGED).shape == (1048, 750, 4)
    quad = process(tmp_path / "photo.jpg", Options()).quad
    assert np.abs(quad - [[267, 105], [942, 189], [840, 1117], [175, 1055]]).max() < 6  # px
