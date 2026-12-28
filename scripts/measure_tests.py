"""What each part of the tests needs: time, processor, memory and threads, kept in tests/resources.json, so that
one can tell which parts may run side by side on a small computer.

A part is what can be started on its own: a file of tests/python, a browser check or one of its sections, the web
tests, and the checks of the code. They run one after the other, since parts that run at the same time disturb each
other's numbers. Linux only (/proc).

  # measure everything that is not in the list yet
  uv run --group e2e scripts/measure_tests.py measure
  # measure some parts again, by a piece of their name
  uv run --group e2e scripts/measure_tests.py measure lineart e2e_library
  # the list, the largest first
  uv run scripts/measure_tests.py show --by memory_mb
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "resources.json"
PAUSE = 0.1  # s between two looks
TICKS = os.sysconf("SC_CLK_TCK")
LIMIT = 900  # s: a part that takes longer hangs
FIELDS = ("seconds", "cpu_seconds", "cores", "memory_mb", "threads")
# The browser checks as in CI, without a model or an example photo; those with sections in parts. Not here, as they need the
# large browser bundle: e2e_pwa, e2e_detect and the sections "static".
BROWSER: dict[str, tuple[list[str], list[str]]] = {
    "e2e_gallery": ([], []),
    "e2e_home": ([], []),
    "e2e_bleed": (["--synthetic"], []),
    "e2e_library": ([], ["page", "structure", "handover", "settings", "sharing", "backup", "none", "full"]),
    "e2e_lineart": (["--synthetic"], ["backend", "numbers", "settings", "measuring"]),
    "e2e_info": (["--synthetic"], ["backend", "edit", "measuring"]),
    "e2e_picker": (["--synthetic", "--skip-reconnect"], []),
}


def parts() -> dict[str, list[str]]:
    """Name -> command."""
    python = sys.executable
    out = {
        "lint": [python, "-m", "ruff", "check", "."],
        "types": ["npm", "run", "check"],
        "web": ["npm", "test"],
        "unused": [python, "scripts/unused.py"],
    }
    for path in sorted((ROOT / "tests" / "python").glob("test_*.py")):
        out[f"python/{path.stem}"] = [python, "-m", "pytest", "-q", str(path.relative_to(ROOT))]
    for name, (options, sections) in BROWSER.items():
        command = [python, f"tests/e2e/{name}.py", *options]
        if sections:
            out |= {f"{name}/{s}": [*command, "--sections", s] for s in sections}
        else:
            out[name] = command
    return out


def processes() -> dict[int, tuple[int, float, int]]:
    """All processes: parent, processor time so far in s, threads."""
    found = {}
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            fields = Path(entry.path, "stat").read_text().rpartition(")")[2].split()
        except OSError:
            continue  # it has just ended
        found[int(entry.name)] = (int(fields[1]), (int(fields[11]) + int(fields[12])) / TICKS, int(fields[17]))
    return found


def memory(pid: int) -> float:
    """MB of a process; what several share (the browser's) is divided among them, so that a sum counts it once."""
    try:
        for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
            if line.startswith("Pss:"):
                return int(line.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


def children() -> float:
    """Processor time in s of all children that have ended and were waited for."""
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return used.ru_utime + used.ru_stime


def measure(command: list[str]) -> dict[str, Any]:
    """Run a command and look at it and everything that it starts. Memory and threads are the most at one moment."""
    start, own, cpu = time.monotonic(), set[int](), dict[int, float]()
    most_memory, most_threads, before = 0.0, 0, children()
    with subprocess.Popen(
        command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ) as process:
        own.add(process.pid)
        while process.poll() is None:
            if time.monotonic() - start > LIMIT:
                process.kill()
                break
            now = processes()
            grew = True
            while grew:  # children of children
                more = {pid for pid, (parent, _, _) in now.items() if parent in own} - own
                own |= more
                grew = bool(more)
            here = [pid for pid in own if pid in now]
            cpu |= {pid: now[pid][1] for pid in here}
            most_threads = max(most_threads, sum(now[pid][2] for pid in here))
            most_memory = max(most_memory, sum(map(memory, here)))
            time.sleep(PAUSE)
    seconds = time.monotonic() - start
    # Looking misses the end of a process, the system misses those that nobody waited for (the browser's): the larger one
    total = max(sum(cpu.values()), children() - before)
    return {
        "seconds": round(seconds, 1),
        "cpu_seconds": round(total, 1),
        "cores": round(total / seconds, 1),
        "memory_mb": round(most_memory),
        "threads": most_threads,
        "passed": process.returncode == 0,
    }


def load() -> dict[str, Any]:
    return json.loads(OUT.read_text()) if OUT.exists() else {"about": "", "parts": {}}


def show(data: dict[str, Any], by: str) -> None:
    print(f"{'part':34}" + "".join(f"{f:>13}" for f in FIELDS))
    for name, p in sorted(data["parts"].items(), key=lambda e: -e[1][by]):
        print(f"{name:34}" + "".join(f"{p[f]:>13}" for f in FIELDS) + ("" if p["passed"] else "  FAILED"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="what", required=True)
    m = sub.add_parser("measure", help="run parts and keep what they need")
    m.add_argument("names", nargs="*", help="pieces of names; without: every part that is not in the list")
    s = sub.add_parser("show", help="print the list")
    s.add_argument("--by", choices=FIELDS, default="seconds")
    args = ap.parse_args()
    data = load()
    if args.what == "show":
        show(data, args.by)
        return 0
    every = parts()
    chosen = {n: c for n, c in every.items() if (any(x in n for x in args.names) if args.names else n not in data["parts"])}
    if not chosen:
        print("nothing to measure")
    memory_gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    failed = False
    for name, command in chosen.items():
        found = measure(command)
        failed |= not found["passed"]
        print(f"{name:34} {found}", flush=True)
        data["about"] = (
            f"Made by scripts/measure_tests.py on {platform.system()}, {os.cpu_count()} cores, {memory_gb:.0f} GB. Memory and threads: the most at one moment, with all child processes."
        )
        data["parts"][name] = found | {"date": date.today().isoformat()}
        data["parts"] = {n: data["parts"][n] for n in sorted(data["parts"]) if n in every}  # without parts that are gone
        OUT.write_text(json.dumps(data, indent=1) + "\n")  # after each, so that nothing is lost if it is stopped
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
