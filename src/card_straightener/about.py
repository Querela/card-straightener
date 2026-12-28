"""Version, commit, repository and public address of this copy, for the web apps' status bar, About dialog and QR code.

The build writes the same fields into dist/web/about.json (vite.config.mjs); the picker's bridge
serves them live from here. The repository is `[project.urls] Repository` of pyproject.toml (the
installed metadata); the environment variable CS_REPOSITORY_URL overrides it, and an empty value
means no repository link. The public address is `[project.urls] Homepage`, overridden by CS_PUBLIC_URL
in the same way.
"""

from __future__ import annotations

import os
import subprocess
from importlib import metadata
from pathlib import Path
from typing import Any


def _project_url(name: str, variable: str) -> str | None:
    """An entry of `[project.urls]`, or the environment variable if it is set (empty: None)."""
    env = os.environ.get(variable)
    if env is not None:
        return env or None
    try:
        urls = metadata.metadata("card-straightener").get_all("Project-URL") or []
    except metadata.PackageNotFoundError:
        return None
    for entry in urls:
        label, _, url = entry.partition(",")
        if label.strip().lower() == name:
            return url.strip() or None
    return None


def repository() -> str | None:
    return _project_url("repository", "CS_REPOSITORY_URL")


def homepage() -> str | None:
    """Where the web apps are published: the QR code of a copy on localhost leads there."""
    return _project_url("homepage", "CS_PUBLIC_URL")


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
    return {"version": version, "commit": commit(root), "date": None, "repository": repository(), "homepage": homepage()}


__all__ = ["about", "commit", "homepage", "repository"]
