"""The runner of the tests (scripts/run_tests.py, scripts/test_parts.py): which part starts next, what a change affects, what a
later run can continue. With invented parts and memory; /proc and the locks are of Linux."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

if not sys.platform.startswith("linux"):
    pytest.skip("runs side by side on Linux only", allow_module_level=True)

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import run_tests as rt  # noqa: E402
import test_parts as tp  # noqa: E402

sys.path.remove(str(SCRIPTS))
N = tp.Needs


def state(free=5000.0, busy=0.0, running=None, large_free=True):
    return rt.State(free, busy, 12, running or {}, large_free)


# --------------------------------------------------------------------------- which part starts next

def test_the_longest_part_that_fits_starts():
    waiting = {"a": N(10, 1, 100), "b": N(90, 1, 300), "c": N(200, 1, 900)}
    assert rt.choose(waiting, state(), 4) == ("c", "")
    assert rt.choose(waiting, state(free=rt.RESERVE + 350), 4) == ("b", "")
    assert rt.choose(waiting, state(free=rt.RESERVE + 50), 4) == (None, "memory")


def test_memory_that_running_parts_will_still_take_is_not_free():
    waiting, need = {"a": N(10, 1, 300)}, N(50, 1, 600)
    free = rt.RESERVE + 500
    assert rt.choose(waiting, state(free, running={"r": (need, 50.0)}), 4) == (None, "memory")  # it will take 550 more
    assert rt.choose(waiting, state(free, running={"r": (need, 580.0)}), 4) == ("a", "")
    assert rt.choose(waiting, state(free, running={"r": (need, 900.0)}), 4) == ("a", "")  # more than expected: nothing comes back


def test_processor_and_number_of_parts():
    waiting = {"a": N(10, 4, 100)}
    assert rt.choose(waiting, state(running={"r": (N(5, 9, 100), 100)}), 4) == (None, "cores")
    assert rt.choose(waiting, state(busy=9, running={"r": (N(5, 1, 100), 100)}), 4) == (None, "cores")
    assert rt.choose(waiting, state(busy=12), 4) == ("a", "")  # one may always run
    assert rt.choose(waiting, state(running={"r": (N(5, 1, 100), 100)}), 1) == (None, "jobs")


def test_only_one_large_part_at_a_time():
    waiting = {"big": N(90, 1, rt.LARGE + 1), "small": N(1, 1, 100)}
    assert rt.choose(waiting, state(large_free=False), 4) == ("small", "")
    assert rt.choose({"long": N(500, 1, 100), **waiting}, state(), 4) == ("big", "")  # first, as they wait for each other
    assert rt.choose({"big": waiting["big"]}, state(large_free=False), 4) == (None, "large")


def test_two_locks_on_one_file(tmp_path):
    a, b = rt.Lock(tmp_path / "x" / "lock"), rt.Lock(tmp_path / "x" / "lock")
    assert a.take() and a.take() and not b.take()
    a.release()
    assert b.take()
    b.release()


# --------------------------------------------------------------------------- what a change affects

@pytest.mark.parametrize("path, yes, no", [
    ("src/card_straightener/pipeline.py", {"python/test_cards", "python/test_picks", "lint", "e2e_picker"}, {"python/test_unused", "web", "e2e_gallery"}),
    ("src/card_straightener/bleed.py", {"python/test_bleed", "python/test_picks"}, {"python/test_icons", "python/test_lineart"}),
    ("src/card_straightener/cli/extract.py", {"python/test_cards", "python/test_picks"}, {"python/test_icons"}),  # started as a command
    ("src/card_straightener/icons.npz", {"python/test_icons", "python/test_cards"}, set()),
    ("scripts/ablation.py", {"python/test_ablation", "unused"}, {"python/test_cards", "web"}),  # loaded by its path
    ("scripts/test_parts.py", {"python/test_run_tests"}, {"python/test_cards"}),
    ("tests/python/test_lineart.py", {"python/test_lineart", "python/test_lineart_browser", "e2e_lineart/backend"}, {"python/test_cards"}),
    ("src/web/bleed/app.js", {"web", "types", "e2e_bleed", "e2e_library/page"}, {"python/test_cards", "python/test_webapp_bridge", "e2e_picker"}),
    ("src/web/lib/maker.js", {"web", "python/test_lineart", "e2e_bleed", "e2e_picker"}, {"python/test_cards"}),
    ("src/web/index.html", {"python/test_webapp_bridge", "e2e_home"}, {"python/test_lineart"}),
    ("src/card_straightener/lineart/steps.py", {"python/test_threads", "python/test_lineart"}, {"python/test_cards", "python/test_steps"}),
    ("tests/web/qr.test.js", {"web"}, {"types", "python/test_cards"}),
])
def test_what_a_change_affects(path, yes, no):
    found = tp.affected([path], tp.parts()).keys()
    every = tp.parts().keys()
    assert yes & every <= found and not no & found


def test_unknown_files_run_everything_and_notes_nothing():
    every = tp.parts()
    assert tp.affected(["uv.lock"], every).keys() == every.keys()
    assert tp.affected(["src/card_straightener/no_longer_there.py"], every).keys() == every.keys()
    assert not tp.affected(["docs/approach.md", ".ai/sessions/x.md"], every)


def test_names():
    every = dict.fromkeys(["web", "python/test_webapp_bridge", "python/test_lineart", "e2e_lineart/backend"], [])
    assert list(rt.by_name(["web"], every, False)) == ["web"]
    assert list(rt.by_name(["lineart"], every, False)) == ["python/test_lineart"]
    assert list(rt.by_name(["lineart"], every, True)) == ["python/test_lineart", "e2e_lineart/backend"]
    assert list(rt.by_name(["e2e_line"], every, False)) == ["e2e_lineart/backend"]
    with pytest.raises(ValueError):
        rt.by_name(["nothing"], every, False)
    assert [rt.duration(d) for d in ("90", "90s", "5m", "2h")] == [90, 90, 300, 7200]


# --------------------------------------------------------------------------- whole runs with invented parts

@pytest.fixture
def runner(tmp_path, monkeypatch):
    """`main` with invented parts and its files in a temporary folder: call it with the arguments, get exit code and result file."""
    out = tmp_path / "out"
    monkeypatch.setattr(rt, "ROOT", tmp_path)
    monkeypatch.setattr(rt, "OUT", out)
    monkeypatch.setattr(rt, "RESULT", out / "last-run.json")
    monkeypatch.setattr(rt, "LARGE_LOCK", tmp_path / "large.lock")
    monkeypatch.setattr(rt, "free_memory", lambda: 5000.0)
    monkeypatch.setattr(tp, "fingerprint", lambda: "one")
    python = [sys.executable, "-c"]
    every = {"good": [*python, "print('fine')"], "bad": [*python, "print('what went wrong'); raise SystemExit(3)"], "big": [*python, ""]}
    monkeypatch.setattr(tp, "parts", lambda: every)
    row = {"seconds": 1, "cores": 1, "memory_mb": 100}
    monkeypatch.setattr(tp, "load", lambda: {"parts": {"good": row, "bad": row, "big": row | {"memory_mb": 3000}}})

    def call(*args):
        monkeypatch.setattr(sys, "argv", ["run_tests.py", *args])
        code = rt.main()
        return code, json.loads(rt.RESULT.read_text())

    return call, every, monkeypatch


def test_a_failed_part_shows_its_output(runner, capsys):
    call, _, _ = runner
    code, data = call()
    assert code == data["exit_code"] == 1 and data["state"] == "failed"
    assert {n: r["status"] for n, r in data["parts"].items()} == {"good": "passed", "bad": "failed", "big": "passed"}
    assert "what went wrong" in capsys.readouterr().out


def test_a_run_goes_on_when_there_is_memory(runner):
    call, _, monkeypatch = runner
    monkeypatch.setattr(rt, "free_memory", lambda: 1500.0)
    code, data = call("good", "big", "--wait", "0")
    assert code == 75 and data["state"] == "incomplete" and data["resume"].endswith("--resume")
    assert data["parts"]["big"] == {"status": "not_run", "reason": "memory", "needs_mb": 3000, "free_mb": 1500}

    # The memory is back: only the open part runs
    monkeypatch.setattr(rt, "free_memory", lambda: 5000.0)
    first = data["parts"]["good"]
    code, data = call("--resume")
    assert code == 0 and data["state"] == "passed" and data["parts"]["good"] == first and "resume" not in data

    # Other code: earlier results do not count
    (rt.OUT / "good.log").unlink()
    monkeypatch.setattr(tp, "fingerprint", lambda: "two")
    assert call("--resume")[0] == 0 and (rt.OUT / "good.log").exists()


def test_a_second_run_in_the_same_folder_does_not_start(runner):
    call, _, monkeypatch = runner
    assert call("good")[0] == 0
    other = rt.Lock(rt.OUT / "run.lock")
    assert other.take()
    assert call("good")[0] == 75
    other.release()


def test_a_problem_of_timing_is_told_from_a_real_one(runner, tmp_path):
    """The first start fails beside another part, the second one passes."""
    call, every, _ = runner
    mark = tmp_path / "mark"
    every["bad"] = [sys.executable, "-c", f"import pathlib, time; m = pathlib.Path({str(mark)!r}); seen = m.exists(); m.touch(); time.sleep(.5); raise SystemExit(not seen)"]
    every["good"] = [sys.executable, "-c", "import time; time.sleep(.5)"]
    code, data = call("good", "bad")
    assert code == 1 and data["parts"]["bad"]["status"] == "failed" and data["parts"]["bad"]["passes_alone"] is True


def test_an_interrupted_run_ends_its_parts(runner, tmp_path):
    call, every, monkeypatch = runner
    pid = tmp_path / "pid"
    every["good"] = [sys.executable, "-c", f"import os, pathlib, time; pathlib.Path({str(pid)!r}).write_text(str(os.getpid())); time.sleep(60)"]
    look = rt.free_memory

    def interrupt():
        if pid.exists() and pid.read_text():
            raise KeyboardInterrupt
        return look()

    monkeypatch.setattr(rt, "free_memory", interrupt)
    start = time.monotonic()
    code, data = call("good")
    assert code == 130 and data["parts"]["good"]["status"] == "interrupted" and time.monotonic() - start < 30
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


def test_two_interruptions_in_a_row(runner, tmp_path):
    """Both are there before the first one is dealt with: the parts end all the same, and the run has not passed."""
    call, every, monkeypatch = runner
    pid = tmp_path / "pid"
    every["good"] = [sys.executable, "-c", f"import os, pathlib, time; pathlib.Path({str(pid)!r}).write_text(str(os.getpid())); time.sleep(60)"]

    def interrupt():
        if pid.exists() and pid.read_text():
            signal.pthread_sigmask(signal.SIG_BLOCK, both := {signal.SIGINT, signal.SIGTERM})
            for s in both:
                os.kill(os.getpid(), s)
            signal.pthread_sigmask(signal.SIG_UNBLOCK, both)
        return 5000.0

    monkeypatch.setattr(rt, "free_memory", interrupt)
    code, data = call("good")
    assert code == 130 and data["state"] == "interrupted" and data["parts"]["good"]["status"] == "interrupted"
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


def test_failed_tests_of_an_output(tmp_path):
    log = tmp_path / "x.log"
    log.write_text("F.\nFAILED tests/python/test_x.py::test_a[1 - 2] - assert 1 == 2\nFAILED tests/python/test_x.py::test_b\n1 failed\n")
    assert rt.failed_tests(log)[-1] == "tests/python/test_x.py::test_b" and len(rt.failed_tests(log)) == 2


def test_options_of_pytest_do_not_mix(monkeypatch):
    out = subprocess.run([sys.executable, str(SCRIPTS / "run_tests.py"), "--changed", "-k", "bleed"], capture_output=True, text=True)
    assert out.returncode == 2 and "do not go together" in out.stderr
