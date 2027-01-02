"""The number of threads inside OpenBLAS and OpenCV does not change a result.

The tests run here with few threads (scripts/test_parts.py) while users have as many as their computer offers, so the
same work is done with one and with several, in processes of their own: the libraries read the number when they start.
"""

import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

from card_straightener.lineart import Lineart, LineartOptions
from card_straightener.pipeline import Options, process
from card_straightener.synth import make_scene

from test_card_straightener import fake_card
from test_lineart import make_card


def work(out: str) -> None:
    """A photo and a drawing, into `out`.npz."""
    scene = make_scene(fake_card(), np.random.default_rng(3), (900, 1200), difficulty=0.6)
    cv2.imwrite(f"{out}.png", scene.image)
    found = process(f"{out}.png", Options(classify=False))
    drawing = Lineart(make_card()).run(LineartOptions(size=1024), colors=True)
    np.savez(out, threads=cv2.getNumThreads(), quad=found.quad, card=found.output, lines=drawing.image, colors=drawing.colors)


def results(folder: Path, threads: int) -> dict[str, np.ndarray]:
    """Of `work` with so many threads, also if the computer has fewer cores."""
    out = folder / f"threads{threads}"
    env = os.environ | {"OPENBLAS_NUM_THREADS": str(threads), "OPENCV_FOR_THREADS_NUM": str(threads)}
    subprocess.run([sys.executable, __file__, str(out)], check=True, env=env)
    with np.load(f"{out}.npz") as data:
        return dict(data)


def test_one_and_several_threads_give_the_same_result(tmp_path):
    one, several = results(tmp_path, 1), results(tmp_path, 4)
    assert (one["threads"], several["threads"]) == (1, 4)
    assert np.abs(one["quad"] - several["quad"]).max() <= 0.01  # px, as scripts/regression.py
    for name in ("card", "lines", "colors"):
        share = float((cv2.absdiff(one[name], several[name]) > 16).mean())
        assert share <= 0.0002, f"{name}: {share:.3%} of the values differ"


if __name__ == "__main__":  # as `results` starts it
    work(sys.argv[1])


@pytest.mark.parametrize("given, options, threads", [
    (None, [], "1"),
    (None, ["--threads", "default"], "None"),
    (None, ["--threads=3"], "3"),
    ("4", [], "4"),  # set by the user or by the test runner
])
def test_scripts_use_one_thread_unless_told_otherwise(given, options, threads):
    env = {k: v for k, v in os.environ.items() if k != "OPENBLAS_NUM_THREADS"} | ({"OPENBLAS_NUM_THREADS": given} if given else {})
    code = "import os, few_threads; print(os.environ.get(few_threads.NAME))"
    scripts = Path(__file__).resolve().parents[2] / "scripts"
    done = subprocess.run([sys.executable, "-c", code, *options], env=env, cwd=scripts, capture_output=True, text=True, check=True)
    assert done.stdout.strip() == threads
