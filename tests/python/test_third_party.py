"""The About dialog's list of third-party parts (src/web/public/third-party.json) matches the code."""

from __future__ import annotations

import json
from pathlib import Path

from card_straightener.models import MODELS

PUBLIC = Path(__file__).resolve().parents[2] / "src" / "web" / "public"
DATA = json.loads((PUBLIC / "third-party.json").read_text())


def test_every_model_is_listed_with_its_registry_facts():
    listed = {m["model"]: m for m in DATA["models"]}
    assert set(listed) == set(MODELS)
    for name, m in MODELS.items():
        entry = listed[name]
        assert entry["name"] == m["title"]
        for key in ("homepage", "project", "paper", "license", "license_url"):
            assert entry[key] == m[key], (name, key)


def test_every_license_file_exists():
    for entry in DATA["components"] + DATA["models"]:
        assert (PUBLIC / entry["license_file"]).is_file(), entry["license_file"]
        assert (PUBLIC / entry.get("notice_file", entry["license_file"])).is_file(), entry["notice_file"]
        assert entry["license"] and entry["license_url"].startswith("https://")


def test_the_data_sources_are_named():
    assert [s["name"] for s in DATA["sources"]] == ["TCGdex", "malie.io", "tcg.mik.moe"]
    assert all(s["role"] and s["homepage"].startswith("https://") for s in DATA["sources"])
