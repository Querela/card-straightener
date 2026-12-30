"""Which card it is (identity.py), with a small list and made-up answers of the networks."""

import io
import json
import sys

import cv2
import numpy as np
import pytest

from card_straightener import identity, models
from card_straightener.cli import info as cli
from card_straightener.identity import LANGUAGES, LETTERS, Known, decide, first_day

CARDS = [  # serie, set, total, asian, number, names, english, art, with a picture
    ("me", "me01", 132, False, "113", {"en": "Acerola's Mischief", "de": "Lolas Streich"}, "Acerola's Mischief", 0, True),
    ("me", "me02.5", 217, False, "180", {"en": "Acerola's Mischief", "de": "Lolas Streich"}, "Acerola's Mischief", 0, True),
    ("sv", "sv04.5", 91, False, "232", {"en": "Mew ex"}, "Mew ex", 1, True),
    ("S", "S8b", 184, True, "171", {"ja": "アロマ草エネルギー"}, "Aromatic Grass Energy", 2, False),
    ("swsh", "swsh4", 185, False, "162", {"en": "Aromatic Grass Energy"}, "Aromatic Grass Energy", 3, True),
    ("sm", "sm10", 214, False, "TG8", {"en": "Without Picture"}, "Without Picture", 4, False),
]


def axis(*parts: tuple[int, float]) -> np.ndarray:
    v = np.zeros(identity.VALUES, np.float32)
    for at, x in parts:
        v[at] = x
    return v


@pytest.fixture(scope="module")
def data() -> bytes:
    tables = {k: [None] for k in ("set", "names", "english", "kind", "stage", "suffix", "rarity", "types", "pictures")}
    columns: dict[str, list] = {k: [] for k in (*tables, "number", "art", "drawing")}
    for serie, name, total, asian, number, names, english, art, _ in CARDS:
        values = {"set": {"id": name, "name": {"en": name}, "total": total, "date": {"zh-tw": "2021-12-24", "ja": "2021-12-03"} if asian else "2025-09-26", "serie": serie, "serie_name": {"en": serie}, "asian": asian},
                  "names": names, "english": english, "kind": ["Trainer", None], "pictures": ["en"]}
        for k in tables:
            tables[k].append(values.get(k))
            columns[k].append(len(tables[k]) - 1)
        columns["number"].append(number)
        columns["art"].append(art)
        columns["drawing"].append(1 if art in (1, 3) else 0)
    rows = [i for i, c in enumerate(CARDS) if c[-1]]
    vectors = np.array([axis((CARDS[i][-2], 127)) for i in rows]).astype(np.int8)
    out = io.BytesIO()
    np.savez(out, vectors=vectors, rows=np.array(rows, np.int32), cards=np.frombuffer(json.dumps({"tables": tables, "columns": columns}).encode(), np.uint8))
    return out.getvalue()


@pytest.fixture(scope="module")
def known(data) -> Known:
    return Known(data)


def strips(text: str = "", votes: int = 2) -> np.ndarray:
    """What the reader answers when `votes` of the six strips show the text."""
    out = np.zeros((6, 96, len(LETTERS) + 1), np.float32)
    out[..., 0] = 12
    for s in range(votes if text else 0):
        for i, c in enumerate(text):
            out[s, 4 + 5 * i] = 0
            out[s, 4 + 5 * i, LETTERS.index(c) + 1] = 12
    return out


def spoken(language: str) -> np.ndarray:
    return np.array([[9.0 if x == language else 0.0 for x in LANGUAGES]], np.float32)


def test_the_number_tells_the_reprint(known):
    for text, want in (("113/132", "me01-113"), ("180/217", "me02.5-180")):
        found = decide(known, axis((0, 0.9), (9, 0.3)), strips(text), spoken("de"))
        assert found.best.card.id == want and found.language == "de" and found.number == text
        assert found.sure == {"art": True, "printing": True, "language": True} and found.suggestion == "official"
        assert len(found.matches) == 2 and "Lolas Streich" in found.summary()


def test_other_cards_with_the_same_drawing_are_named_but_are_no_printings(known):
    found = decide(known, axis((1, 1)), strips("232/091"), spoken("en"))
    assert [m.card.id for m in found.matches] == ["sv04.5-232"] and [c.id for c in found.drawn] == ["swsh4-162"]
    assert found.record()["drawn"][0]["id"] == "swsh4-162" and not decide(known, axis((0, 1))).drawn


def test_without_the_number_the_set_is_uncertain(known):
    for more in ((), (strips(), spoken("en"))):
        found = decide(known, axis((0, 1)), *more)
        assert found.sure["art"] and not found.sure["printing"] and len(found.matches) == 2


def test_number_and_translated_name_find_a_card_without_a_picture(known):
    found = decide(known, axis((3, 0.9), (9, 0.3)), strips("171/184", 1), spoken("ja"))
    assert found.best.card.id == "S8b-171" and found.sure["printing"] and not found.reasons


def test_a_korean_card_is_named_by_the_japanese_one_if_its_number_was_read(known):
    card = known.card(3)
    assert card.id == "S8b-171" and list(card.names) == ["ja"] and card.also == ["ko"] and "ko" in known.languages(3)
    assert known.card(0).also == []  # not of western cards
    read, unread = (decide(known, axis((3, 1)), strips(text), spoken("ko")) for text in ("171/184", ""))
    assert read.best.card.id == "S8b-171" and read.sure["printing"] and read.record()["matches"][0]["card"]["also"] == ["ko"]
    assert not unread.sure["printing"]


def test_asian_promotional_cards_are_numbered_with_the_code_of_the_set():
    assert identity.printed("232", 0, "SV-P")[0] == "232/SV-P" and identity.printed("7", 99, "SV8")[0] == "7/99"


def test_a_number_that_is_read_brings_in_a_card_whose_name_is_not_translated(data):
    known = Known(data)  # changed below
    japanese = known._columns["english"][3]
    known._tables["english"][japanese] = None
    for language, text, found in (("ja", "171/184", True), ("de", "171/184", False), ("ja", "", False)):
        best = decide(known, axis((3, 1)), strips(text), spoken(language)).best.card.id
        assert (best == "S8b-171") == found


def test_simplified_chinese_sets_have_their_own_ending():
    assert identity.printed("1106", None, "CBB3C", "07") == ["1106/07", "1106"]


def test_the_page_gets_one_date_for_each_card(known):
    """TCGdex has a date per language for Asian sets; the page once drew nothing at all because of them."""
    assert {c.record()["set"]: c.record()["date"] for c in map(known.card, range(len(CARDS)))} == \
        {name: "2021-12-03" if asian else "2025-09-26" for _, name, _, asian, *_ in CARDS}
    assert [first_day(d) for d in ("0001-01-01", {"ja": "0001-01-01", "th": "2022-05-01"}, {}, None)] == [None, "2022-05-01", None, None]


def test_a_picture_like_none_is_a_hint_and_no_more(known):
    found = decide(known, axis((0, 0.3), (9, 0.95)), strips("232/091"), spoken("en"))
    assert found.suggestion == "custom" and len(found.reasons) == 2 and "Mew ex" in found.reasons[1]
    assert not any(found.sure[k] for k in ("art", "printing"))
    assert "not recognised" in found.summary()


def test_a_wrong_number_alone_is_no_hint(known):
    found = decide(known, axis((0, 1)), strips("232/091"), spoken("en"))
    assert not found.reasons and found.suggestion == "official" and not found.sure["printing"]


def test_a_read_number_beats_only_cards_that_look_different(known):
    """A card without a picture is found by its number, unless a known picture fits."""
    assert decide(known, axis((9, 1)), strips("TG8"), spoken("en")).best.card.id != "sm10-TG8"  # without a total it is on too many cards
    assert decide(known, axis((9, 1)), strips("171/184"), spoken("ja")).best.card.id == "S8b-171"
    assert decide(known, axis((0, 1)), strips("171/184"), spoken("en")).best.card.set["serie"] == "me"


def test_fit_prefers_what_is_written():
    texts = ["113/132", "180/217", "11/132", "1"]
    fits = identity.fit(strips("113/132"), texts)
    assert fits.argmax() == 0 and fits[0] > -1 and identity.fit(strips("113/132"), []).size == 0
    assert identity.read_freely(strips("113/132", 3))["113/132"] == 3


def test_inputs_have_the_shape_of_the_networks():
    for size in ((880, 630), (120, 86), (30, 20)):
        card = np.random.default_rng(1).integers(0, 255, (*size, 3), np.uint8)
        assert identity.art_input(card).shape == (1, 3, 224, 160)
        assert identity.number_input(card).shape == (6, 1, 48, 384)
        assert identity.language_input(card).shape == (1, 3, 336, 448)


def test_it_runs_through_the_registry_and_without_the_second_model(known, monkeypatch):
    answers = {("identity", 0): axis((0, 1))[None], ("print", 0): strips("180/217"), ("print", 1): spoken("en")}
    card = np.zeros((880, 630, 3), np.uint8)
    monkeypatch.setattr(identity, "known_cards", lambda: known)
    try:
        models.set_runner(lambda name, i, x: answers[name, i], lambda name: True)
        record = identity.identify(card).record()
        json.dumps(record)
        assert record["matches"][0]["card"]["id"] == "me02.5-180" and record["sure"]["printing"]
        models.set_runner(lambda name, i, x: answers[name, i], lambda name: name == "identity")
        assert identity.identify(card).record()["language"] is None

        def broken(name, i, x):
            if name == "print":
                raise ValueError("broken file")
            return answers[name, i]

        models.set_runner(broken, lambda name: True)
        assert identity.identify(card).sure["art"]
    finally:
        models.set_runner(None)


def test_the_browser_gives_the_same_answer(known, data):
    from card_straightener import browser

    browser.load_known(data)
    letters = strips("113/132")
    out = json.loads(browser.identity(axis((0, 1)).tobytes(), letters.tobytes(), letters.shape, spoken("en").tobytes()))
    assert out == json.loads(json.dumps(decide(known, axis((0, 1)), letters, spoken("en")).record()))
    pixels = np.full((88, 63, 4), 200, np.uint8)
    assert browser.identity_input("number", pixels.tobytes(), 63, 88)[1] == [6, 1, 48, 384]


def test_the_command_says_what_is_missing(monkeypatch, tmp_path, capsys):
    cv2.imwrite(str(tmp_path / "a.png"), np.zeros((88, 63, 3), np.uint8))
    monkeypatch.setattr(identity, "available", lambda: False)
    monkeypatch.setattr(sys, "argv", ["info", str(tmp_path / "a.png"), "--identity"])
    with pytest.raises(SystemExit):
        cli.main()
    assert "models identity print" in capsys.readouterr().err
