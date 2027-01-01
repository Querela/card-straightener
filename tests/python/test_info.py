"""The record of a card (info.py) and its command."""

import json
import sys

import cv2
import numpy as np
import pytest
from test_borders import drawn

from card_straightener import art, bars, borders, browser, fields, icons, stamps
from card_straightener.cli import info as cli
from card_straightener.cli import webapp
from card_straightener.info import CardInfo, draw, inspect


def test_an_unknown_picture_gives_no_guess():
    noise = np.random.default_rng(2).integers(0, 255, (336, 244, 3), np.uint8)
    info = inspect(noise)
    record = info.record()
    assert record["layout"] is None and record["border"] is None and record["stamps"] == []
    assert record["icons"] == dict.fromkeys(icons.ALL)
    assert info.summary() == "unknown layout, no known border"


def test_a_known_border_is_in_the_record():
    record = inspect(drawn("yellow")).record()
    assert record["border"]["kind"] == "yellow" and record["border"]["closed"]
    assert len(record["border"]["color"]) == 7
    json.dumps(record)


def found():
    mask = np.ones((4, 4), np.uint8)
    return CardInfo(None, borders.Border("silver", 0.04, 1.0, (190, 180, 170)), {"type": icons.Icon("Fire", 0.85, 0.02, 0.08, 0.05, 0.9)},
                    [stamps.Stamp("Logo", 0.6, 0.4, 0.3, 0.1, mask, 0.8)])


def test_places_are_corners_as_shares():
    record = found().record()
    assert record["icons"]["type"] == {"name": "Fire", "similarity": 0.9, "box": [0.85, 0.02, 0.93, 0.07]}
    assert record["border"]["color"] == "#aab4be"
    assert found().summary() == "unknown layout, silver border, type Fire, stamp Logo"


def test_a_trainer_card_that_imitates_the_first_sets_has_their_places(monkeypatch):
    """XY Evolutions and the Gym Badge promos: recognised as Black & White, which stays, but the bar tells where the texts are."""
    seen, windows = [], []
    bar = icons.Icon("Trainer", 0.07, 0.05, 0.86, 0.11, 0.9)
    monkeypatch.setattr(fields, "recognise", lambda card: fields.Era("bw", "Trainer", 1.0))
    monkeypatch.setattr(art, "recognise", lambda card: art.CardLayout((0.1, 0.16, 0.9, 0.56), np.zeros((2, 2)), 0.8))
    monkeypatch.setattr(fields, "find", lambda card, era, *rest: seen.append(era) or {})
    for design in ("Trainer bw", "Trainer evolutions"):
        monkeypatch.setattr(bars, "find", lambda card, era, category, design=design: (bar, design))
        info = inspect(drawn("yellow"))
        assert info.era.name == "bw" and info.icons["bar"] == bar
        windows.append(info.layout and info.layout.window)
    assert seen == ["bw", "evolutions"]
    assert windows[0] and windows[1] is None  # nothing of the frame is there: full art


def test_a_kind_beside_the_name_is_in_the_record(monkeypatch):
    """The box of the name ends where the kind starts, and a Trainer card has no energy type."""
    bar, kind = icons.Icon("Trainer", 0.07, 0.05, 0.86, 0.11, 0.9), icons.Icon("Stadium", 0.7, 0.17, 0.2, 0.03, 0.9)
    monkeypatch.setattr(fields, "recognise", lambda card: fields.Era("neo", "Trainer", 1.0))
    monkeypatch.setattr(fields, "find", lambda *a: {"name": fields.Field("name", 0.1, 0.17, 0.75, 0.04)})
    monkeypatch.setattr(icons, "find", lambda *a: {"type": icons.Icon("Darkness", 0.85, 0.02, 0.08, 0.05, 0.9)})
    monkeypatch.setattr(bars, "find", lambda *a: (bar, "Trainer base"))
    monkeypatch.setattr(bars, "beside", lambda *a: kind)
    info = inspect(drawn("yellow"))
    assert info.icons["bar"] == bar and info.icons["kind"] == kind and "type" not in info.icons
    assert info.fields["name"].x + info.fields["name"].w == pytest.approx(kind.x)
    assert "kind Stadium" in info.summary()


@pytest.mark.parametrize("width", [200, 900])
def test_the_drawing_leaves_the_card_alone(width):
    card = np.full((round(width * 1.4), width, 3), 128, np.uint8)
    before = card.copy()
    out = draw(card, found())
    assert out.shape[1] >= 600 and np.any(out != 128)
    assert np.array_equal(card, before)


def test_the_command(tmp_path, monkeypatch, capsys):
    cv2.imwrite(str(tmp_path / "card.png"), drawn("silver"))
    (tmp_path / "broken.png").write_bytes(b"no picture")
    monkeypatch.setattr(sys, "argv", ["info", str(tmp_path), "--json", "--check", "-o", str(tmp_path / "out")])
    assert cli.main() == 1  # the broken one; the other still runs
    output = capsys.readouterr()
    [line] = output.out.splitlines()
    assert json.loads(line)["border"]["kind"] == "silver"
    assert "broken.png" in output.err
    assert (tmp_path / "out" / "card.png").exists()


def test_the_page_gets_the_same_from_the_backend_and_in_the_browser(tmp_path):
    card = drawn("yellow")
    cv2.imwrite(str(tmp_path / "card.png"), card)
    bridge = webapp.Bridge([tmp_path], tmp_path / "ann.jsonl")
    try:
        found = bridge.info({"path": str(tmp_path / "card.png")})
        for wrong in ({}, {"path": "/etc/passwd"}, {"path": 5}):
            with pytest.raises(webapp.BridgeError):
                bridge.info(wrong)
    finally:
        bridge.cleanup()
    assert found["border"]["kind"] == "yellow"
    # Which card it is comes from the networks: here depends on what is installed, in the browser the worker adds it (test_identity.py).
    assert ("identity" in found.pop("missing_models")) == (found.pop("identity") is None)
    rgba = cv2.cvtColor(card, cv2.COLOR_BGR2RGBA)
    assert json.loads(browser.info(rgba.tobytes(), rgba.shape[1], rgba.shape[0])) == json.loads(json.dumps(found))
