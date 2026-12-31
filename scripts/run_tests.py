"""Run the tests side by side, as far as memory and processor allow: lint (ruff), tests/python, tests/web, the types of
the web code, and the list of unused code (scripts/unused.py, a recommendation that never fails). The browser checks
(tests/e2e) only on request. CI does not use this script. Side by side on Linux only.

  # all but the browser checks
  uv run scripts/run_tests.py
  # while working: only what the changes since main can affect, or since the last commit
  uv run scripts/run_tests.py --changed
  uv run scripts/run_tests.py --since HEAD
  # parts by a piece of their name; what would run and why
  uv run scripts/run_tests.py cards e2e_library/page
  uv run scripts/run_tests.py --changed --browser --list
  # what the last run left open, with up to 2 hours of waiting: only if memory will get free by itself, such as after a training
  uv run scripts/run_tests.py --resume --wait 2h
  # options of pytest: one pytest process for tests/python, then the web tests, one after the other
  uv run scripts/run_tests.py -k bleed

Exit code: 0 all passed, 1 something failed, 2 wrong use, 75 nothing failed, but parts were not run for lack of memory
or because another run is active (--resume later), 130 interrupted. The same in out/tests/last-run.json, with every
part, renewed after each one; the output of the parts is beside it.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

import test_parts as tp
from test_parts import ROOT, Needs

OUT = ROOT / "out" / "tests"
RESULT = OUT / "last-run.json"
# held while a large part runs, by all worktrees and sessions of this user
LARGE_LOCK = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "card-straightener" / "large-test.lock"
RESERVE = 700  # MB that stay free
LARGE = 1200  # MB: of parts above this, only one runs at a time on this computer
LIMIT = 900  # s: a part that takes longer hangs
TICK = 0.25  # s between two looks
PASSED, FAILED, LATER, INTERRUPTED = 0, 1, 75, 130  # exit codes; 75 is EX_TEMPFAIL, "try again later"


# --------------------------------------------------------------------------- which part starts next

class State(NamedTuple):
    """The computer at one moment."""

    free_mb: float  # available memory
    busy: float  # cores that other programs use
    cores: int
    running: dict[str, tuple[Needs, float]]  # own parts: what they need, MB that they use now
    large_free: bool  # nobody runs a large part


def choose(waiting: dict[str, Needs], now: State, jobs: int) -> tuple[str | None, str]:
    """The part to start now, or None with the reason: "jobs", "cores", "large" or "memory". Of those that fit, a large one
    comes first, since they run one after the other and would else be left at the end, then the longest."""
    if len(now.running) >= jobs:
        return None, "jobs"

    # What the running parts will still take is not free, although it looks like it
    room = now.free_mb - RESERVE - sum(max(0.0, n.memory_mb - used) for n, used in now.running.values())
    cores = now.cores - now.busy - sum(n.cores for n, _ in now.running.values())
    reasons = set()
    for name, n in sorted(waiting.items(), key=lambda e: (e[1].memory_mb <= LARGE, -e[1].seconds, e[0])):
        if n.memory_mb > room:
            reasons.add("memory")
        elif n.memory_mb > LARGE and not now.large_free:
            reasons.add("large")
        elif now.running and n.cores > cores:  # one part may always run: slower, but not harmful
            reasons.add("cores")
        else:
            return name, ""
    return None, next(r for r in ("cores", "large", "memory") if r in reasons)


def free_memory() -> float:
    """MB that programs can still take."""
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1024
    raise OSError("no MemAvailable in /proc/meminfo")


class Lock:
    """A lock on a file that ends with this process at the latest."""

    def __init__(self, path: Path):
        self.path, self.file = path, None

    def take(self) -> bool:
        if self.file:
            return True
        self.path.parent.mkdir(parents=True, exist_ok=True)
        file = self.path.open("a")
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            file.close()
            return False
        self.file = file
        return True

    def release(self) -> None:
        if self.file:
            self.file.close()
            self.file = None


class Busy:
    """The cores that other programs use, averaged over a few seconds. Those that step back (nice, as trainings do) count half."""

    def __init__(self) -> None:
        self.cores, self.own, self.before = 0.0, 0.0, self.read()

    @staticmethod
    def read() -> tuple[float, float, float]:
        user, nice, system = map(int, Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:4])
        return time.monotonic(), (user + system) / tp.TICKS, nice / tp.TICKS

    def look(self, own: float) -> float:
        """`own`: seconds of processor time that the own parts used since the last look."""
        self.own += own
        now, then = self.read(), self.before
        passed = now[0] - then[0]
        if passed < 0.1:
            return self.cores
        others = max(0.0, now[1] - then[1] + (now[2] - then[2]) / 2 - self.own) / passed
        weight = min(1.0, passed / 3)
        self.cores += weight * (others - self.cores)
        self.own, self.before = 0.0, now
        return self.cores


# --------------------------------------------------------------------------- one part

class Running:
    """A part that runs, with everything it started."""

    def __init__(self, name: str, command: list[str], threads: str, alone: bool, log: str = ""):
        self.name, self.alone = name, alone
        self.log = OUT / (log or f"{name.replace('/', '-')}.log")
        self.start, self.pids, self.cpu = time.monotonic(), set[int](), 0.0
        self.memory_mb = self.most_mb = 0.0
        self.timeout = False
        # a session of its own: Ctrl+C reaches only this script, which then ends the parts
        with self.log.open("wb") as log:
            self.process = subprocess.Popen(command, cwd=ROOT, env=tp.environment(threads), stdin=subprocess.DEVNULL,
                                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        self.pids.add(self.process.pid)

    def look(self, now: dict[int, tuple[int, float, int]]) -> float:
        """Renew memory; the processor time in s since the last look."""
        tp.add_children(self.pids, now)
        here = [pid for pid in self.pids if pid in now]
        self.memory_mb = sum(map(tp.memory, here))
        self.most_mb = max(self.most_mb, self.memory_mb)
        cpu, before = sum(now[pid][1] for pid in here), self.cpu
        self.cpu = cpu
        if time.monotonic() - self.start > LIMIT:
            self.timeout = True
            self.end()
        return max(0.0, cpu - before)

    def end(self) -> None:
        """Stop it and all it started; a browser is in process groups of its own."""
        tp.add_children(self.pids, now := tp.processes())
        for pid in self.pids & now.keys():
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGKILL)
        self.process.wait()

    def row(self) -> dict[str, Any]:
        code = self.process.returncode
        out = {"status": "passed" if code == 0 else "failed", "seconds": round(time.monotonic() - self.start, 1),
               "memory_mb": round(self.most_mb), "log": str(self.log.relative_to(ROOT))}
        return out if code == 0 else out | {"exit_code": code} | ({"reason": "timeout"} if self.timeout else {})


# --------------------------------------------------------------------------- the run

class Stop:
    """Ctrl+C and SIGTERM only set a flag, and the loops stop at one safe place. As exceptions, two in a row would also stop
    the ending of the parts, which would then go on alone."""

    def __init__(self) -> None:
        self.asked = False

    def __enter__(self) -> Stop:
        self.before = {s: signal.signal(s, self.ask) for s in (signal.SIGINT, signal.SIGTERM)}
        return self

    def __exit__(self, *_: object) -> None:
        for s, handler in self.before.items():
            signal.signal(s, handler)

    def ask(self, *_: object) -> None:
        self.asked = True

    def check(self) -> None:
        if self.asked:
            raise KeyboardInterrupt


def write(data: dict[str, Any]) -> None:
    """In one step, so that a reader never finds half a file."""
    part = RESULT.with_suffix(".part")
    part.write_text(json.dumps(data, indent=1) + "\n")
    part.replace(RESULT)


def run(data: dict[str, Any], todo: list[str], commands: dict[str, list[str]], table: dict[str, Any], jobs: int, wait: float, stop: Stop) -> None:
    """Run the parts `todo` and write their rows into `data["parts"]`.

    Flow:
      1. Look at the computer and at the running parts.
      2. Take the results of those that have ended.
      3. Start the longest part that fits, one per look, so that the next look sees it.
      4. Nothing fits and nothing runs: wait, at most `wait` seconds, then leave the rest for later.
    """
    rows, running, large, busy = data["parts"], dict[str, Running](), Lock(LARGE_LOCK), Busy()
    waiting = {n: tp.needs(table, n) for n in todo}
    since, told = time.monotonic(), ""
    least = free_memory()
    try:
        while waiting or running:
            stop.check()

            # 1. The computer and the running parts
            now = tp.processes()
            others = busy.look(sum(r.look(now) for r in running.values()))
            free = free_memory()
            least = min(least, free)

            # 2. Those that have ended
            for name, r in list(running.items()):
                if r.process.poll() is None:
                    continue
                del running[name]
                rows[name] = r.row() | {"alone": r.alone}
                data["least_free_mb"] = round(least)
                write(data)
                report(name, rows[name], len(waiting) + len(running))
                since = time.monotonic()
            if not any(tp.needs(table, n).memory_mb > LARGE for n in running):
                large.release()

            # 3. The next one
            state = State(free, others, os.cpu_count() or 1, {n: (tp.needs(table, n), r.memory_mb) for n, r in running.items()},
                          not any(tp.needs(table, n).memory_mb > LARGE for n in running))
            name, reason = choose(waiting, state, jobs) if waiting else (None, "")
            if name and waiting[name].memory_mb > LARGE and not large.take():
                # another session runs a large one: is there a smaller one meanwhile?
                name, reason = choose(waiting, state._replace(large_free=False), jobs)
            if name:
                del waiting[name]
                for r in running.values():
                    r.alone = False
                running[name] = Running(name, commands[name], data["threads"], alone=not running)
                rows[name] = {"status": "running"}
                write(data)
                since, told = time.monotonic(), ""

            # 4. Nothing fits
            elif waiting and not running:
                if time.monotonic() - since > wait:
                    for n, need in waiting.items():
                        rows[n] = {"status": "not_run", "reason": reason, "needs_mb": round(need.memory_mb), "free_mb": round(free)}
                    break
                if reason != told:
                    why = "another session runs a large part" if reason == "large" else \
                        f"{free:.0f} MB are free, {RESERVE} of them stay free, and the smallest part needs {min(n.memory_mb for n in waiting.values()):.0f}"
                    print(f"waiting up to {wait / 60:.0f} min: {why}", flush=True)
                    told = reason
            if running or not name:
                time.sleep(TICK)
    finally:
        for name, r in running.items():
            r.end()
            rows[name] = {"status": "interrupted"}
        large.release()


def report(name: str, row: dict[str, Any], left: int) -> None:
    print(f"{row['status']:7} {name:34} {row['seconds']:6.1f} s {row['memory_mb']:5} MB   {left} left", flush=True)


def failed_tests(log: Path) -> list[str]:
    """The names of the failed tests in the output of pytest."""
    found = re.findall(r"^FAILED (\S+::.+?)(?: - .*)?$", log.read_text(errors="replace"), re.M)
    return list(dict.fromkeys(found))


def try_alone(data: dict[str, Any], commands: dict[str, list[str]], stop: Stop) -> None:
    """Run what failed beside others once more alone, of pytest files only the failed tests: tells a problem of timing from
    a real one. It stays failed. Many failures are no problem of timing and are not repeated."""
    for name, row in data["parts"].items():
        if row["status"] != "failed" or row.get("alone") or row.get("reason"):
            continue
        command = commands[name]
        if name.startswith("python/"):
            tests = failed_tests(ROOT / row["log"])
            if not 0 < len(tests) <= 5:
                continue
            command = [*command[:-1], *tests]
        again = Running(name, command, data["threads"], alone=True, log=f"{name.replace('/', '-')}.alone.log")
        try:
            while again.process.poll() is None:
                stop.check()
                again.look(tp.processes())
                time.sleep(TICK)
        finally:
            again.end()
        row["passes_alone"] = again.process.returncode == 0
        write(data)


def finish(data: dict[str, Any]) -> int:
    """State and exit code from the rows of the parts."""
    for row in data["parts"].values():
        if row["status"] == "running":  # never "passed" because something stopped the ending of a part
            row["status"] = "interrupted"
    status = {r["status"] for r in data["parts"].values()}
    data["state"], code = ("interrupted", INTERRUPTED) if "interrupted" in status else ("failed", FAILED) if "failed" in status else \
        ("incomplete", LATER) if "not_run" in status else ("passed", PASSED)
    data["exit_code"] = code
    data["ended"] = datetime.now().astimezone().isoformat(timespec="seconds")
    if status == {"passed"}:
        data.pop("resume", None)
    write(data)
    return code


def summary(data: dict[str, Any], table: dict[str, Any], seconds: float) -> None:
    """The output of what failed, the unused code, what is wrong in the table of needs, and one line for all."""
    rows = data["parts"]
    for name, row in rows.items():
        if row["status"] == "failed":
            alone = "" if row.get("passes_alone") is None else \
                " (passes alone: a problem of timing or load, find its cause)" if row["passes_alone"] else " (fails alone, too)"
            print(f"\n===== {name} failed{alone}, {row['log']}\n{(ROOT / row['log']).read_text(errors='replace').rstrip()}")
    if rows.get("unused", {}).get("status") == "passed":
        print(f"\n{(ROOT / rows['unused']['log']).read_text().rstrip()}")

    if data["threads"] == "limited":
        old = outdated(rows, table)
        if old:
            print(f"\ntests/resources.json is outdated for {', '.join(old)}. When the computer is quiet:\n"
                  f"  uv run --group e2e scripts/measure_tests.py measure {' '.join(old)}")
    if data["code"] != tp.fingerprint():
        print("\nThe code has changed during the run: these results are of a mixed state.")
    count = {s: [n for n, r in rows.items() if r["status"] == s] for s in ("passed", "failed", "not_run", "interrupted")}
    print(f"\n{len(count['passed'])} of {len(rows)} parts passed in {seconds:.0f} s"
          + "".join(f"; {label}: {', '.join(count[s])}" for s, label in (("failed", "failed"), ("not_run", "not run"), ("interrupted", "interrupted")) if count[s]))
    if data["state"] in ("incomplete", "interrupted"):
        print(f"go on later with: {data['resume']}")


def outdated(rows: dict[str, Any], table: dict[str, Any]) -> list[str]:
    """Parts that are missing in the table, or that needed much more memory than it says."""
    out = []
    for name, row in rows.items():
        known, now = table["parts"].get(name), row.get("memory_mb", 0)
        if known is None or now > max(1.25 * known["memory_mb"], known["memory_mb"] + 50):
            out.append(name)
    return out


# --------------------------------------------------------------------------- command line

def one_after_the_other(options: list[str]) -> int:
    """With options of pytest: lint, one pytest process, the web tests, unused code."""
    print("lint (ruff check)", flush=True)
    lint = subprocess.run([sys.executable, "-m", "ruff", "check", str(ROOT)], cwd=ROOT).returncode
    # the pyproject's testpaths, given explicitly unless the options name files
    files = [] if any("::" in o or o.endswith(".py") for o in options) else [str(ROOT / "tests" / "python")]
    py = subprocess.run([sys.executable, "-m", "pytest", "--rootdir", str(ROOT), "-c", str(ROOT / "pyproject.toml"), *files, *options]).returncode
    node = shutil.which("node")
    print(f"\nweb tests {'(node --test tests/web/*.test.js)' if node else 'skipped: node is not on the PATH'}", flush=True)
    js = subprocess.run([node, "--test", *map(str, sorted((ROOT / "tests" / "web").glob("*.test.js")))], cwd=ROOT).returncode if node else 0
    print("\nunused code (scripts/unused.py)", flush=True)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "unused.py")], cwd=ROOT)
    print(f"\nruff: {'passed' if lint == 0 else 'failed'}; pytest: {'passed' if py == 0 else f'failed ({py})'}; web: "
          f"{'skipped' if not node else 'passed' if js == 0 else f'failed ({js})'}")
    return lint or py or js


def duration(text: str) -> float:
    """90, 90s, 5m or 2h in seconds."""
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([smh]?)", text)
    if not match:
        raise argparse.ArgumentTypeError(f"not a duration such as 90s, 5m or 2h: {text}")
    return float(match[1]) * {"": 1, "s": 1, "m": 60, "h": 3600}[match[2]]


def by_name(names: list[str], every: dict[str, list[str]], browser: bool) -> dict[str, str]:
    """Part -> the name that chose it: the part of exactly this name, else all that contain it. Browser checks only if the
    name says so (e2e_…) or with --browser."""
    out = {}
    for name in names:
        hit = [name] if name in every else [p for p in every if name in p and (browser or name.startswith("e2e") or not tp.is_browser(p))]
        if not hit:
            raise ValueError(f"no part is called {name!r}; all parts: {', '.join(every)}")
        out |= dict.fromkeys(hit, name)
    return out


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    ap.add_argument("names", nargs="*", help="only parts whose name contains this")
    ap.add_argument("--changed", action="store_true", help="only what the changes since main can affect, also those not committed")
    ap.add_argument("--since", metavar="REF", help="like --changed, since another commit or branch; HEAD: only what is not committed")
    ap.add_argument("--browser", action="store_true", help="with the browser checks (needs uv run --group e2e)")
    ap.add_argument("--resume", action="store_true", help="only what the last run left open; everything of it if the code has changed since")
    ap.add_argument("--wait", type=duration, default=300, metavar="TIME", help="how long to wait for free memory, such as 90s, 5m, 2h (default 5m)")
    ap.add_argument("--jobs", type=int, default=6, help="at most so many parts at once (default 6)")
    ap.add_argument("--threads", choices=("limited", "default"), help="default: as many as the libraries want, as for users and in CI")
    ap.add_argument("--list", action="store_true", help="only list what would run, why, and what it needs")
    ap.add_argument("--json", action="store_true", help="print the result file at the end")
    return ap


def main() -> int:
    """Flow:
      1. Options; those of pytest take the plain way.
      2. Choose the parts: by the last run, by changes, by name, or all.
      3. Run them, and once more alone what failed beside others.
      4. Results.
    """
    # 1. Options
    ap = parser()
    args, unknown = ap.parse_known_args()
    if unknown or any("::" in n or n.endswith(".py") for n in args.names) or not sys.platform.startswith("linux"):
        mixed = args.changed or args.since or args.browser or args.resume or args.list or args.json
        if mixed:
            ap.error(f"options of pytest do not go together with choosing parts: {' '.join(unknown)}")
        return one_after_the_other(sys.argv[1:])

    # 2. Parts
    every, table = tp.parts(), tp.load()
    before: dict[str, Any] = {}
    if args.resume:
        if args.names or args.changed or args.since or args.browser:
            ap.error("--resume takes the parts of the last run")
        if not RESULT.exists():
            ap.error("there is no last run")
        before = json.loads(RESULT.read_text())
        chosen = dict.fromkeys((n for n in before["parts"] if n in every), "last run")
    elif args.names:
        try:
            chosen = by_name(args.names, every, args.browser)
        except ValueError as e:
            ap.error(str(e))
    else:
        chosen = {n: "all" for n in every if args.browser or not tp.is_browser(n)}
    if args.changed or args.since:
        try:
            why = tp.affected(tp.changed_since(args.since or "main"), chosen)
        except subprocess.CalledProcessError as e:
            ap.error(e.stderr.strip())
        chosen = {n: why[n] for n in chosen if n in why}
    code = tp.fingerprint()
    kept = {}
    if before and before["code"] == code:
        kept = {n: r for n, r in before["parts"].items() if r["status"] == "passed" and n in every}
    elif before:
        print("the code has changed since the last run: all its parts run again")
    todo = [n for n in chosen if n not in kept]
    if args.list or not todo:
        for n in sorted(todo, key=lambda n: -tp.needs(table, n).seconds):
            need = tp.needs(table, n)
            print(f"{n:34} {need.seconds:6.1f} s {need.cores:5.1f} cores {need.memory_mb:5.0f} MB   {chosen[n]}{'' if n in table['parts'] else ' (not measured)'}")
        print(f"{len(todo)} parts" if todo else "nothing to run")
        return PASSED

    # 3. Run
    if any(map(tp.is_browser, todo)) and not importlib.util.find_spec("playwright"):
        ap.error("the browser checks need Playwright: uv run --group e2e scripts/run_tests.py …")
    OUT.mkdir(parents=True, exist_ok=True)
    here = Lock(OUT / "run.lock")
    if not here.take():
        print(f"another run is active in this folder, see {RESULT.relative_to(ROOT)}")
        return LATER
    group = "--group e2e " if any(map(tp.is_browser, chosen)) else ""
    data = {"format": 1, "state": "running", "exit_code": None, "pid": os.getpid(), "resume": f"uv run {group}scripts/run_tests.py --resume",
            "code": code, "threads": args.threads or before.get("threads", "limited"),
            "started": datetime.now().astimezone().isoformat(timespec="seconds"),
            "parts": {n: kept.get(n, {"status": "not_run", "reason": "not started"}) for n in chosen}}
    write(data)
    start = time.monotonic()
    with Stop() as stop:
        try:
            run(data, todo, every, table, max(1, args.jobs), args.wait, stop)
            try_alone(data, every, stop)
        except KeyboardInterrupt:
            for row in data["parts"].values():
                if row["status"] == "not_run":
                    row["status"] = "interrupted"

    # 4. Results
    result = finish(data)
    summary(data, table, time.monotonic() - start)
    if args.json:
        print(RESULT.read_text())
    return result


if __name__ == "__main__":
    sys.exit(main())
