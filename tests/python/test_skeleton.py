"""The layout of a card as flat areas (plan 49)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import numpy as np

from card_straightener import skeleton as sk
from card_straightener.art import CardLayout
from card_straightener.borders import Border
from card_straightener.boxes import boxes
from card_straightener.fields import Era, Field
from card_straightener.icons import Icon
from card_straightener.info import CardInfo
from card_straightener.stamps import Stamp

RATIO = 245 / 342


def info(window=(0.1, 0.1, 0.9, 0.5), **changes) -> CardInfo:
    parts = {"layout": CardLayout(window, np.zeros((2, 2)), 0.7), "border": Border("silver", 0.04, 1.0, (190, 180, 170)),
             "icons": {"type": Icon("Fire", 0.86, 0.04, 0.08, 0.05, 0.9)}, "stamps": [Stamp("Logo", 0.6, 0.35, 0.3, 0.1, np.ones((4, 4), np.uint8), 0.8)],
             "era": Era("sv", "Pokemon", 0.1), "fields": {"name": Field("name", 0.1, 0.05, 0.4, 0.04), "hp": Field("hp", 0.6, 0.05, 0.2, 0.04),
                                                         "attacks": Field("attacks", 0.1, 0.6, 0.8, 0.2), "rule": Field("rule", 0.3, 0.85, 0.6, 0.06), "set": Field("set", 0.1, 0.95, 0.01, 0.01)}}
    return CardInfo(**{**parts, **changes})


def rgb(kind: str) -> list[int]:
    return [int(sk.KINDS[kind][i:i + 2], 16) for i in (1, 3, 5)]


def at(picture: np.ndarray, x: float, y: float) -> list[int]:
    h, w = picture.shape[:2]
    return picture[int(y * h), int(x * w), ::-1].tolist()


def test_every_box_becomes_an_area_of_its_kind():
    s = sk.skeleton(info(), RATIO)
    assert {a.name: a.kind for a in s.areas} == {"border": "border", "card": "card", "art": "art", "name": "text", "HP": "text", "attacks": "text", "rule": "structure", "set": "small print", "type": "icon", "stamp": "stamp"}
    found = boxes(info().record(), RATIO)
    assert next(a for a in s.areas if a.name == "attacks").box == found["text:attacks"]
    assert next(a for a in s.areas if a.name == "card").box == found["border"]
    plain = sk.picture(s, names=False)
    assert plain.shape == (sk.HEIGHT, round(sk.HEIGHT * RATIO), 3)
    # The stamp lies on the art.
    for kind, x, y in (("border", 0.01, 0.5), ("card", 0.5, 0.55), ("art", 0.3, 0.3), ("text", 0.5, 0.7), ("structure", 0.4, 0.88), ("icon", 0.9, 0.06), ("stamp", 0.7, 0.4)):
        assert at(plain, x, y) == rgb(kind), kind
    assert len(np.unique(plain.reshape(-1, 3), axis=0)) == len(sk.KINDS)


def test_the_bar_and_the_rule_box_are_structure():
    trainer = info(icons={"bar": Icon("Trainer, Item", 0.03, 0.02, 0.94, 0.05, 0.9), "rule": Icon("ex", 0.3, 0.85, 0.6, 0.06, 0.9)}, fields={}, stamps=[])
    assert [a.kind for a in sk.skeleton(trainer, RATIO).areas if a.name in ("bar", "rule")] == ["structure"] * 2


def test_names_lie_on_their_own_area():
    s = sk.skeleton(info(), RATIO)
    plain, named = sk.picture(s, names=False), sk.picture(s)
    labels = {a.name: a.label for a in s.areas}
    assert labels["set"] is None and labels["card"] is None  # too small; not named
    assert np.allclose(labels["attacks"][:2], [0.5 * s.size[0], 0.7 * s.size[1]], atol=1)
    for a in s.areas:
        if a.label:
            x, y, letters = a.label
            around = sk._around(x, y, letters, a.name)
            assert (named[around] != plain[around]).any(), a.name
            assert (plain[around] == rgb(a.kind)[::-1]).all(), a.name


def test_a_name_makes_way_for_what_lies_on_its_area():
    middle = Field("attacks", 0.3, 0.2, 0.4, 0.2)  # over the middle of the art
    s = sk.skeleton(info(fields={"attacks": middle}, stamps=[]), RATIO)
    x, y, _ = next(a for a in s.areas if a.name == "art").label
    assert not (0.3 < x / s.size[0] < 0.7 and 0.2 < y / s.size[1] < 0.4)


def test_full_art_an_art_set_by_hand_and_an_unknown_card():
    whole = sk.skeleton(info(window=None, border=None), RATIO)
    assert next(a for a in whole.areas if a.name == "art").box == [0, 0, 1, 1] and not whole.note
    by_hand = sk.skeleton(info(), RATIO, [0.2, 0.2, 0.8, 0.4])
    assert next(a for a in by_hand.areas if a.name == "art").box == [0.2, 0.2, 0.8, 0.4]
    unknown = sk.skeleton(CardInfo(None, None, {}, []), RATIO)
    assert unknown.note == "not recognised: art and texts" and [a.kind for a in unknown.areas] == ["card"]
    assert len(np.unique(sk.picture(unknown, names=False).reshape(-1, 3), axis=0)) > 1  # the note is always there
    assert sk.skeleton(info(era=None, fields={}), RATIO).note == "not recognised: texts"


def test_hidden_kinds_are_left_out():
    s = sk.skeleton(info(), RATIO, hidden=("stamp", "border"))
    assert {a.kind for a in s.areas} == {"card", "art", "text", "small print", "structure", "icon"}
    plain = sk.picture(s, names=False)
    assert at(plain, 0.01, 0.5) == rgb("card") and at(plain, 0.7, 0.4) == rgb("art")
    x, y, _ = next(a for a in s.areas if a.name == "art").label
    assert np.allclose([x, y], [0.5 * s.size[0], 0.3 * s.size[1]], atol=1)  # its name is in the middle again
    assert not sk.skeleton(info(), RATIO, hidden=sk.HIDEABLE).note  # hidden is not the same as not recognised


def test_svg():
    s = sk.skeleton(info(), RATIO)
    for names in (True, False):
        root = ET.fromstring(sk.svg(s, names))
        rects = root.findall("{*}rect")
        assert [r.get("id") for r in rects] == [a.name for a in s.areas] and len(rects) == 10
        assert {t.text for t in root.findall("{*}text")} == ({a.name for a in s.areas if a.label} if names else set())
    assert root.get("viewBox") == f"0 0 {s.size[0]} {s.size[1]}"
