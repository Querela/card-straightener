"""Unused code, as a recommendation: lists it, never fails. uv run scripts/unused.py [python] [web]

- python: functions, classes, constants and attributes whose name occurs nowhere else (vulture; uses in
  scripts/, tests/ and lab/ count), and parameters a function never reads (ruff ARG001), in src/ and scripts/.
- web: unused names in src/web/ (tsc, with node_modules installed).

What to do with a finding: remove the code, or, if it has to stay, say why in a comment on its line or
directly above it, with the date and the context (a plan, an issue, an experiment):

    # unused (2026-12-25, plan 27): the limit is recorded for a debug image that is not drawn yet

Such code is not listed again (--all lists it too). Names that a library or the standard library calls
(do_POST, ...) go into `ignore_names` under [tool.vulture] in pyproject.toml. In GitHub Actions the
findings become warnings on the lines.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTED = ("src/", "scripts/")  # tests/ and lab/ only count as users
NOTE = re.compile(r"(?:#|//|\*)\s*unused \(\d{4}-\d{2}-\d{2}\b[^)]*\):\s*\S")
Finding = tuple[str, int, str]  # file (relative to the project), line, message


def explained(lines: list[str], line: int) -> bool:
    """Whether the code at `line` (from 1) has a note: on the line, or in the comment directly above."""
    if NOTE.search(lines[line - 1]):
        return True
    i = line - 2
    while i >= 0 and lines[i].lstrip().startswith(("#", "//", "/*", "*")):
        if NOTE.search(lines[i]):
            return True
        i -= 1
    return False


def output(cmd: list[str], ok: tuple[int, ...]) -> str:
    """The command's stdout; an exit code not in `ok` means the tool itself failed."""
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if r.returncode not in ok:
        raise RuntimeError(f"{' '.join(cmd[:4])} failed ({r.returncode}): {(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout


def python_findings() -> list[Finding]:
    found = []
    for ln in output([sys.executable, "-m", "vulture"], (0, 3)).splitlines():  # paths: pyproject.toml; 3: something found
        m = re.match(r"(.+?):(\d+): (.+?)(?: \(\d+% confidence.*\))?$", ln)
        if m:
            found.append((Path(m[1]).as_posix(), int(m[2]), m[3]))
    args = output([sys.executable, "-m", "ruff", "check", "src", "scripts", "--select", "ARG001", "--output-format", "json"], (0, 1))
    for d in json.loads(args):
        found.append((Path(d["filename"]).relative_to(ROOT).as_posix(), d["location"]["row"],
                      d["message"].replace("Unused function parameter: ", "unused parameter ").replace("`", "'")))
    return [f for f in found if f[0].startswith(REPORTED)]


def web_findings() -> list[Finding]:
    npx = shutil.which("npx")
    if not npx or not (ROOT / "node_modules" / "typescript").exists():
        print("web: skipped (needs node and npm ci)")
        return []
    out = output([npx, "tsc", "-p", "jsconfig.json", "--noUnusedLocals", "--pretty", "false"], (0, 1, 2))
    found = [re.match(r"(.+?)\((\d+),\d+\): error (TS6\d+): (.+)$", ln) for ln in out.splitlines()]
    return [(m[1], int(m[2]), m[4]) for m in found if m]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("parts", nargs="*", metavar="PART", help="python, web (default: both)")
    p.add_argument("--all", action="store_true", help="also list unused code that a note explains")
    args = p.parse_args()
    parts = {"python": python_findings, "web": web_findings}
    if unknown := set(args.parts) - set(parts):
        p.error(f"unknown part: {', '.join(sorted(unknown))}")

    # A tool that fails is reported, but does not fail the check either.
    found: list[Finding] = []
    for name in args.parts or parts:
        try:
            found += parts[name]()
        except (RuntimeError, OSError) as exc:
            print(f"{name}: not checked, {exc}")

    # Without a note: to do. With one: only counted.
    noted = 0
    for file, line, message in sorted(set(found)):
        ok = explained((ROOT / file).read_text(encoding="utf-8").splitlines(), line)
        noted += ok
        if ok and not args.all:
            continue
        print(f"{file}:{line}: {message}" + ("  (explained)" if ok else ""))
        if not ok and os.environ.get("GITHUB_ACTIONS"):
            print(f"::warning file={file},line={line},title=Unused code::{message}")
    todo = len(set(found)) - noted
    print(f"unused code: {todo} to look at, {noted} explained" + (" (remove it, or add a note: see scripts/unused.py)" if todo else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
