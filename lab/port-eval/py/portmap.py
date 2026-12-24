#!/usr/bin/env python3
"""Port map of plan 13: which JS function ports which Python function, and the Python's hash.

lab/port-eval/opencvjs/portmap.json lists entries {"py": "<module>:<name>", "js": "<file>#<name>",
"hash": "<sha256 of the normalised AST>"}. `<module>:<constants>` stands for the module-level
constants (without `__version__` and other dunder names). The hash ignores comments, docstrings and formatting, so only a change of code counts.

  python3 lab/port-eval/py/portmap.py            # report stale entries (exit 1 if any)
  python3 lab/port-eval/py/portmap.py --update   # accept the current Python (after updating the JS)

lab/port-eval/tests/test_portmap.py runs the check (not part of the standard test run or
CI, since the JS port is an experiment that is not shipped): uv run pytest lab/port-eval/tests
"""

from __future__ import annotations

import ast
import hashlib
import json
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
ROOT = LAB.parents[1]
MAP = LAB / "opencvjs" / "portmap.json"


def _strip_docstrings(node: ast.AST) -> ast.AST:
    for n in ast.walk(node):
        body = getattr(n, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) \
                and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            n.body = body[1:] or [ast.Pass()]
    return node


def _is_constant(node: ast.AST) -> bool:
    """A module-level assignment that the port could depend on: not `__version__` and the like,
    which would make every version bump look like a change of the ported code."""
    if not isinstance(node, (ast.Assign, ast.AnnAssign)):
        return False
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return not all(isinstance(t, ast.Name) and t.id.startswith("__") and t.id.endswith("__") for t in targets)


def source_hash(ref: str) -> str:
    """sha256 of the normalised AST of `module:name` (a function, class or `<constants>`)."""
    module, name = ref.split(":")
    path = ROOT / "src" / Path(*module.split("."))
    path = path / "__init__.py" if path.is_dir() else path.with_suffix(".py")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    if name == "<constants>":
        nodes = [n for n in tree.body if _is_constant(n)]
    else:
        nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name]
        if not nodes:
            raise KeyError(f"{ref}: not found in {path.relative_to(ROOT)}")
    # Python 3.13 leaves empty fields out of ast.dump by default; show them, so every version hashes alike
    opts = {"show_empty": True} if sys.version_info >= (3, 13) else {}
    dumped = "\n".join(ast.dump(_strip_docstrings(n), include_attributes=False, **opts) for n in nodes)
    return hashlib.sha256(dumped.encode()).hexdigest()[:16]


def stale(entries: list[dict]) -> list[str]:
    out = []
    for e in entries:
        now = source_hash(e["py"])
        if now != e.get("hash"):
            out.append(f"{e['py']} changed ({e.get('hash')} -> {now}): review {e['js']}")
    return out


def main() -> int:
    data = json.loads(MAP.read_text())
    if "--update" in sys.argv:
        for e in data["entries"]:
            e["hash"] = source_hash(e["py"])
        MAP.write_text(json.dumps(data, indent=1) + "\n")
        print(f"updated {len(data['entries'])} entries")
        return 0
    problems = stale(data["entries"])
    print("\n".join(problems) or f"all {len(data['entries'])} ported functions unchanged")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
