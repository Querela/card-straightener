"""What each part of the tests needs: time, processor, memory and threads, kept in tests/resources.json, so that
run_tests.py can tell which parts may run side by side on a small computer.

The parts are in test_parts.py. They run here one after the other, with the same few threads as in run_tests.py, since
parts that run at the same time disturb each other's numbers. Linux only (/proc).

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
from typing import Any

from test_parts import ROOT, TABLE, THREADS, add_children, environment, load, memory, parts, processes

PAUSE = 0.1  # s between two looks
LIMIT = 900  # s: a part that takes longer hangs
FIELDS = ("seconds", "cpu_seconds", "cores", "memory_mb", "threads")


def children() -> float:
    """Processor time in s of all children that have ended and were waited for."""
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return used.ru_utime + used.ru_stime


def measure(command: list[str]) -> dict[str, Any]:
    """Run a command and look at it and everything that it starts. Memory and threads are the most at one moment."""
    start, own, cpu = time.monotonic(), set[int](), dict[int, float]()
    most_memory, most_threads, before = 0.0, 0, children()
    with subprocess.Popen(
        command, cwd=ROOT, env=environment("limited"), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ) as process:
        own.add(process.pid)
        while process.poll() is None:
            if time.monotonic() - start > LIMIT:
                process.kill()
                break
            now = processes()
            add_children(own, now)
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
            f"Made by scripts/measure_tests.py on {platform.system()}, {os.cpu_count()} cores, {memory_gb:.0f} GB. Memory and threads: the most at one moment, with all child processes. With {', '.join(f'{k}={v}' for k, v in THREADS.items())}."
        )
        data["parts"][name] = found | {"date": date.today().isoformat()}
        data["parts"] = {n: data["parts"][n] for n in sorted(data["parts"]) if n in every}  # without parts that are gone
        TABLE.write_text(json.dumps(data, indent=1) + "\n")  # after each, so that nothing is lost if it is stopped
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
