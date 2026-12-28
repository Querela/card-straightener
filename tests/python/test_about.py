"""about.json of the bridge (the build writes the same fields in vite.config.mjs)."""

from __future__ import annotations

import re

from card_straightener import PROJECT_ROOT, __version__
from card_straightener.about import about, homepage, repository


def test_repository_from_the_metadata_and_the_override(monkeypatch):
    monkeypatch.delenv("CS_REPOSITORY_URL", raising=False)
    assert repository() == "https://github.com/Querela/card-straightener"
    monkeypatch.setenv("CS_REPOSITORY_URL", "https://example.org/fork")
    assert repository() == "https://example.org/fork"
    monkeypatch.setenv("CS_REPOSITORY_URL", "")
    assert repository() is None  # set but empty: no link


def test_public_address_from_the_metadata_and_the_override(monkeypatch):
    monkeypatch.delenv("CS_PUBLIC_URL", raising=False)
    assert homepage() == "https://querela.github.io/card-straightener/"
    monkeypatch.setenv("CS_PUBLIC_URL", "https://cards.example.org/")
    assert homepage() == "https://cards.example.org/"
    monkeypatch.setenv("CS_PUBLIC_URL", "")
    assert homepage() is None


def test_about_has_the_version_and_the_checkout_commit(tmp_path):
    info = about(PROJECT_ROOT)
    assert info["version"] and set(info) == {"version", "commit", "date", "repository", "homepage"}
    if (PROJECT_ROOT / ".git").exists():
        assert info["commit"] and len(info["commit"]) == 40
    assert about(tmp_path)["commit"] is None  # not a checkout


def test_version_is_the_same_everywhere():
    """`__version__` is written out, since the package also runs without its metadata (the zip in the browser,
    build_offline.py with a plain python3). So a bump has to change it along with pyproject.toml and uv.lock."""
    # plain text search: tomllib needs Python 3.11
    project = re.search(r'^\[project\]$.*?^version = "(.+?)"$', (PROJECT_ROOT / "pyproject.toml").read_text("utf-8"), re.M | re.S)
    lock = re.search(r'^name = "card-straightener"\nversion = "(.+?)"$', (PROJECT_ROOT / "uv.lock").read_text("utf-8"), re.M)
    assert project and lock
    assert {"pyproject.toml": project[1], "uv.lock": lock[1]} == {"pyproject.toml": __version__, "uv.lock": __version__}
