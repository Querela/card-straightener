"""about.json of the bridge (the build writes the same fields in vite.config.mjs)."""

from __future__ import annotations

from card_straightener import PROJECT_ROOT
from card_straightener.about import about, repository


def test_repository_from_the_metadata_and_the_override(monkeypatch):
    monkeypatch.delenv("CS_REPOSITORY_URL", raising=False)
    assert repository() == "https://github.com/Querela/card-straightener"
    monkeypatch.setenv("CS_REPOSITORY_URL", "https://example.org/fork")
    assert repository() == "https://example.org/fork"
    monkeypatch.setenv("CS_REPOSITORY_URL", "")
    assert repository() is None  # set but empty: no link


def test_about_has_the_version_and_the_checkout_commit(tmp_path):
    info = about(PROJECT_ROOT)
    assert info["version"] and set(info) == {"version", "commit", "date", "repository"}
    if (PROJECT_ROOT / ".git").exists():
        assert info["commit"] and len(info["commit"]) == 40
    assert about(tmp_path)["commit"] is None  # not a checkout
