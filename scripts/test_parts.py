"""The parts of the tests, shared by run_tests.py (runs them) and measure_tests.py (measures them): the commands, what
each one needs (tests/resources.json), the limits of threads, and which parts a changed file can affect.

A part is what can be started on its own: a file of tests/python, a browser check or one of its sections, the web
tests, and the checks of the code.
"""

from __future__ import annotations

import ast
import functools
import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "tests" / "resources.json"
TICKS = os.sysconf("SC_CLK_TCK")
# The browser checks as in CI, without a model or an example photo; those with sections in parts. Not here, as they need the
# large browser bundle: e2e_pwa, e2e_detect and the sections "static".
BROWSER: dict[str, tuple[list[str], list[str]]] = {
    "e2e_gallery": ([], []),
    "e2e_home": ([], []),
    "e2e_bleed": (["--synthetic"], []),
    "e2e_library": ([], ["page", "structure", "handover", "settings", "sharing", "backup", "tags", "none", "full"]),
    "e2e_lineart": (["--synthetic"], ["backend", "analysis", "pipette", "shading", "numbers", "settings", "presets", "measuring"]),
    "e2e_info": (["--synthetic"], ["backend", "edit", "card", "measuring"]),
    "e2e_picker": (["--synthetic", "--skip-reconnect"], []),
}
# Threads inside the libraries. OpenBLAS waits actively, so on small matrices more threads only cost: test_icons takes 9
# instead of 141 s of processor time with one (plan 46).
THREADS = {"OPENBLAS_NUM_THREADS": "1", "OPENCV_FOR_THREADS_NUM": "2"}


def parts() -> dict[str, list[str]]:
    """Name -> command."""
    python = sys.executable
    out = {"lint": [python, "-m", "ruff", "check", "."]}
    if shutil.which("npm"):
        out |= {"web": ["npm", "test"]}
        if (ROOT / "node_modules").exists():
            out |= {"types": ["npm", "run", "check"]}
    out |= {"unused": [python, "scripts/unused.py"]}
    for path in sorted((ROOT / "tests" / "python").glob("test_*.py")):
        out[f"python/{path.stem}"] = [python, "-m", "pytest", "-q", str(path.relative_to(ROOT))]
    for name, (options, sections) in BROWSER.items():
        command = [python, f"tests/e2e/{name}.py", *options]
        if sections:
            out |= {f"{name}/{s}": [*command, "--sections", s] for s in sections}
        else:
            out[name] = command
    return out


def is_browser(name: str) -> bool:
    return name.startswith("e2e_")


def environment(threads: str) -> dict[str, str]:
    """For a part: with few threads ("limited"), or with what the libraries choose ("default"), as for users and in CI."""
    kept = {k: v for k, v in os.environ.items() if k not in THREADS}
    return kept | THREADS if threads == "limited" else kept


# --------------------------------------------------------------------------- what they need

class Needs(NamedTuple):
    seconds: float
    cores: float
    memory_mb: float


UNKNOWN = Needs(30, 2, 600)  # a part that is not measured yet


def load() -> dict[str, Any]:
    return json.loads(TABLE.read_text()) if TABLE.exists() else {"about": "", "parts": {}}


def needs(table: dict[str, Any], name: str) -> Needs:
    row = table["parts"].get(name)
    return Needs(row["seconds"], row["cores"], row["memory_mb"]) if row else UNKNOWN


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


def add_children(own: set[int], now: dict[int, tuple[int, float, int]]) -> None:
    """Add everything that the processes `own` started, also what their children started."""
    grew = True
    while grew:
        more = {pid for pid, (parent, _, _) in now.items() if parent in own} - own
        own |= more
        grew = bool(more)


def memory(pid: int) -> float:
    """MB of a process; what several share (the browser's) is divided among them, so that a sum counts it once."""
    try:
        for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
            if line.startswith("Pss:"):
                return int(line.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


# --------------------------------------------------------------------------- which parts a change affects

EVERYTHING = "*"
# What no import shows (checked in plan 46 against the files that the tests really open; the few that put all sources into the
# zip for the browser are left out, since they do not use the code). First match counts; the parts by the start of their name, EVERYTHING for all, () for none.
# A changed file without a rule here runs everything.
RULES: list[tuple[str, tuple[str, ...]]] = [
    ("docs/", ()),
    (".ai/", ()),
    (".github/", ()),
    ("CLAUDE.md", ()),
    ("notebooks/", ("python/test_demo", "lint")),
    ("lab/webgpu-eval/", ("lint",)),
    ("README.md", ()),
    ("data/benchmarks/", ()),
    ("tests/resources.json", ("python/test_run_tests",)),
    ("tests/web/", ("web",)),
    ("tests/fixtures/", ("web", "python/test_bleed", "python/test_boxes", "python/test_lineart", "python/test_outline")),
    # the web apps: the page itself, and the pages that hand over to it
    ("src/web/bleed", ("e2e_bleed", "e2e_library")),
    ("src/web/picker", ("e2e_picker", "e2e_library")),
    ("src/web/lineart", ("e2e_lineart", "e2e_library")),
    ("src/web/info", ("e2e_info", "e2e_library")),
    ("src/web/library", ("e2e_library",)),
    ("src/web/home", ("e2e_home",)),
    ("src/web/index.html", ("e2e_home",)),
    ("src/web/gallery", ("e2e_gallery",)),
    ("src/web/components.html", ("e2e_gallery",)),
    ("src/web/", ("e2e_",)),  # lib, ui, detect, public: used by all
]
# Besides the above: tests that read files of the web apps. All that match count.
WEB_READERS: list[tuple[str, tuple[str, ...]]] = [
    # the last two: the settings of the page in Node, and the hosts named in any web file
    ("src/web/", ("web", "types", "python/test_lineart_page", "python/test_models_optional")),
    ("src/web/index.html", ("python/test_webapp_bridge",)),
    ("src/web/lib/maker.js", ("python/test_lineart",)),
    ("src/web/public/", ("python/test_third_party",)),  # the list and the license files
]


def by_rule(path: str) -> tuple[str, ...]:
    """The starts of the names of the parts that a file affects which is no Python module."""
    found = next((names for start, names in RULES if path.startswith(start)), (EVERYTHING,))
    return sum((names for start, names in WEB_READERS if path.startswith(start)), found)


@functools.cache
def modules() -> dict[str, Path]:
    """Name -> file of the Python modules that the tests can reach. Scripts and tests are imported by their bare name."""
    out = {}
    for path in (ROOT / "src" / "card_straightener").rglob("*.py"):
        out[".".join(path.relative_to(ROOT / "src").with_suffix("").parts).removesuffix(".__init__")] = path
    for folder in ("scripts", "tests/python", "tests/e2e"):
        out |= {path.stem: path for path in (ROOT / folder).glob("*.py")}
    return out


@functools.cache
def imports(name: str) -> frozenset[str]:
    """The modules that a module uses: imports anywhere in it, also in functions, modules started with
    `python -m`, and scripts named by their file."""
    known, path = modules(), modules()[name]
    parents = name.split(".") if path.name == "__init__.py" else name.split(".")[:-1]
    used: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            used |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            start = parents[:len(parents) - node.level + 1] if node.level else []
            base = ".".join([*start, *([node.module] if node.module else [])])
            used |= {base, *(f"{base}.{a.name}" for a in node.names)}
        elif isinstance(node, (ast.List, ast.Tuple)):  # [sys.executable, "-m", "card_straightener", ...]
            texts = [e.value if isinstance(e, ast.Constant) else None for e in node.elts]
            started = {after for before, after in zip(texts, texts[1:]) if before == "-m"}
            used |= started | {f"{s}.__main__" for s in started}
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.endswith(".py"):
            used.add(node.value.rpartition("/")[2].removesuffix(".py"))
    if name == "card_straightener.__main__":  # starts the commands by name
        used |= {m for m in known if m.startswith("card_straightener.cli.")}
    # importing a.b.c also runs a and a.b
    used |= {".".join(u.split(".")[:i]) for u in used for i in range(1, u.count(".") + 1)}
    return frozenset(used & known.keys())


@functools.cache
def reached(name: str) -> frozenset[str]:
    """A module and all that it uses, directly or through others."""
    seen, todo = {name}, [name]
    while todo:
        new = imports(todo.pop()) - seen
        seen |= new
        todo += new
    return frozenset(seen)


def affected(changed: Iterable[str], every: Iterable[str]) -> dict[str, str]:
    """Part -> the changed file because of which it runs (the first one). Unsure means that it runs."""
    every, out = list(every), dict[str, str]()
    names = {str(p.relative_to(ROOT)): n for n, p in modules().items()}
    for path in sorted(changed):
        if path in names:
            module = names[path]
            # python/test_x -> test_x, e2e_x/section -> e2e_x
            starts_from = {p: p.removeprefix("python/").partition("/")[0] for p in every if p.startswith("python/") or is_browser(p)}
            hit = [p for p, first in starts_from.items() if module in reached(first)]
        else:
            starts = by_rule(path)
            if path.startswith("lab/"):
                starts = ()
            elif path.endswith(".py"):
                starts = (EVERYTHING,) if not (ROOT / path).exists() else ()  # deleted: who used it is not known any more
            hit = [p for p in every if EVERYTHING in starts or p.startswith(starts or ("\0",))]
        if path.endswith((".py", ".js", ".mjs", ".html")):
            hit += ["lint", "unused"]
        for part in hit:
            if part in every:
                out.setdefault(part, path)
    return out


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def changed_since(ref: str) -> list[str]:
    """Files that differ from where this branch left `ref`, with those not committed and new ones; a renamed one by both names."""
    base = git("merge-base", ref, "HEAD").strip()
    listed = git("diff", "--name-only", "--no-renames", "-z", base) + git("ls-files", "--others", "--exclude-standard", "-z")
    return sorted(set(filter(None, listed.split("\0"))))


def fingerprint() -> str:
    """Of the content of all files that a part may depend on, so that a result can be told from one of other code. Notes
    and documentation do not count, nor does a commit that changes no content."""
    total = hashlib.sha256()
    for path in sorted(set(filter(None, git("ls-files", "-co", "--exclude-standard", "-z").split("\0")))):
        if by_rule(path) == () or not (ROOT / path).is_file():
            continue
        total.update(f"{path}\0".encode() + hashlib.sha256((ROOT / path).read_bytes()).digest())
    return total.hexdigest()[:16]
