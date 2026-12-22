"""Version, commit and repository of this copy, for the web apps' status bar and About dialog.

The build writes the same fields into dist/web/about.json (vite.config.mjs); the picker's bridge
serves them live from here. The repository is `[project.urls] Repository` of pyproject.toml (the
installed metadata); the environment variable CS_REPOSITORY_URL overrides it, and an empty value
means no repository link.
"""

from __future__ import annotations

import os
import subprocess
from importlib import metadata
from pathlib import Path
from typing import Any


def repository() -> str | None:
    env = os.environ.get("CS_REPOSITORY_URL")
    if env is not None:
        return env or None
    try:
        urls = metadata.metadata("card-straightener").get_all("Project-URL") or []
    except metadata.PackageNotFoundError:
        return None
    for entry in urls:
        label, _, url = entry.partition(",")
        if label.strip().lower() == "repository":
            return url.strip() or None
    return None


def commit(root: Path) -> str | None:
    """HEAD of the checkout at root (None outside a git checkout)."""
    if not (root / ".git").exists():
        return None
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None if out.returncode == 0 else None


def about(root: Path) -> dict[str, Any]:
    try:
        version = metadata.version("card-straightener")
    except metadata.PackageNotFoundError:
        version = None
    return {"version": version, "commit": commit(root), "date": None, "repository": repository()}


__all__ = ["about", "commit", "repository"]
