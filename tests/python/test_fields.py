"""Era and places of the texts (fields.py)."""

import cv2
import numpy as np
import pytest

from card_straightener import fields
from card_straightener.debug import put_text


def printed(era: str, category: str) -> np.ndarray:
    """A plain card with a word in the middle of each place."""
    card = np.full((fields.SIZE[1], fields.SIZE[0], 3), 200, np.uint8)
    for x0, y0, _, y1 in fields.PLACES[era, category].values():
        put_text(card, "Mimikyu", (x0 + 8, (y0 + y1) // 2 + 4), scale=0.4, thickness=1)
    return card


def test_every_era_has_places_on_the_card_and_an_average():
    with np.load(fields.DATA) as d:
        eras = {str(n).split("/")[0] for n in d["names"]}
        assert {k.split("-")[-1] for k in d if k.startswith("mean-")} == {"Pokemon", "Trainer"}
        assert all(d[k].ndim <= 2 for k in d)  # weights and edges, no pictures
        for era in eras:
            for category in ("Pokemon", "Trainer"):
                assert f"mean-{era}-{category}" in d and fields.PLACES[era, category]
    for places in fields.PLACES.values():
        for x0, y0, x1, y1 in places.values():
            assert 0 <= x0 < x1 <= fields.SIZE[0] and 0 <= y0 < y1 <= fields.SIZE[1]


@pytest.mark.parametrize(("era", "category"), fields.PLACES)
def test_a_box_goes_around_the_letters_and_stays_in_its_place(era, category):
    found = fields.find(printed(era, category), era, category)
    assert "name" in found
    x0, y0, x1, y1 = fields.PLACES[era, category]["name"]
    f = found["name"]
    left, top, right, bottom = f.x * 600, f.y * 825, (f.x + f.w) * 600, (f.y + f.h) * 825
    assert x0 - 1 <= left and right <= x1 + 1 and y0 - 1 <= top and bottom <= y1 + 1
    assert right - left < 120  # the word, not the whole place


def test_an_empty_card_has_no_texts():
    empty = np.full((825, 600, 3), 128, np.uint8)
    assert set(fields.find(empty, "sv", "Pokemon")) <= fields.WHOLE


def test_a_shifted_print_moves_the_boxes():
    card = printed("sv", "Pokemon")
    moved = cv2.warpAffine(card, np.array([[1, 0, 9], [0, 1, 6]], np.float32), fields.SIZE, borderMode=cv2.BORDER_REPLICATE)
    a, b = fields.find(card, "sv", "Pokemon")["name"], fields.find(moved, "sv", "Pokemon", lies=fields.Fit(1, 9, 6))["name"]
    assert (b.x - a.x) * 600 == pytest.approx(9, abs=1) and (b.y - a.y) * 825 == pytest.approx(6, abs=1)


def test_noise_has_no_era_or_a_weak_one():
    noise = np.random.default_rng(4).integers(0, 255, (825, 600, 3), np.uint8)
    era = fields.recognise(noise)
    assert era is None or era.lead < 0.5


def test_rows_of_text_are_told_from_a_pattern():
    rng = np.random.default_rng(1)
    part = np.full((375, 540), 60, np.uint8)
    for x, y in rng.integers((0, 0), (520, 360), (150, 2)):
        cv2.line(part, (int(x), int(y)), (int(x + rng.integers(-14, 14)), int(y + rng.integers(4, 14))), 200, 1)
    assert fields._rows(part) is None
    color = cv2.cvtColor(part, cv2.COLOR_GRAY2BGR)
    for y in (220, 245):
        cv2.rectangle(color, (0, y - 18), (540, y + 6), (60, 60, 60), -1)
        put_text(color, "This attack does damage to a Pokemon", (10, y), scale=0.5, thickness=1)
    top, bottom = fields._rows(color[..., 0])
    assert 195 < top < 215 and 240 < bottom < 252


def test_a_short_last_line_belongs_to_a_long_text():
    """Its few letters have little ink beside the lines above it, but it is no speck."""
    part = np.full((220, 490, 3), 200, np.uint8)
    for y in range(20, 161, 20):
        put_text(part, "Once during each player's turn, that player may draw a card into", (6, y), scale=0.45, thickness=1)
    for i, letter in enumerate("hand"):  # apart, as in print
        put_text(part, letter, (6 + 13 * i, 185), scale=0.45, thickness=1)
    cv2.circle(part, (300, 200), 3, (60, 60, 60), -1)  # a speck
    gray = cv2.cvtColor(part, cv2.COLOR_BGR2GRAY)
    bottom = [fields._narrowed(gray, fields.GAPS["text"], short=short)[3] for short in (False, True)]
    assert bottom[0] < 175 and 184 <= bottom[1] < 197


@pytest.mark.parametrize("era", ["bw", "swsh"])
def test_the_header_above_the_text_is_not_part_of_it(era):
    """The last line of the header of a Pokémon Tool runs into the place from above."""
    card = np.full((825, 600, 3), 200, np.uint8)
    x0, y0, _, _ = fields.PLACES[era, "Trainer"]["text"]
    put_text(card, "Attach a Pokemon Tool to one of your Pokemon", (x0 + 10, y0 + 5), scale=0.45, thickness=1)
    for y in (70, 92):
        put_text(card, "The Pokemon this card is attached to has no", (x0 + 10, y0 + y), scale=0.45, thickness=1)
    assert y0 + 45 < fields.find(card, era, "Trainer")["text"].y * 825 < y0 + 65


def test_a_curve_at_the_edge_of_the_place_is_not_part_of_the_hp():
    card = np.full((825, 600, 3), 200, np.uint8)
    x0, y0, x1, y1 = fields.PLACES["ex", "Pokemon"]["hp"]
    cv2.line(card, (x0 + 2, y1), (x0 + 22, y0 - 2), (90, 90, 90), 2)
    put_text(card, "120 HP", (x0 + 46, y1 - 14), scale=0.6, thickness=1)
    assert fields.find(card, "ex", "Pokemon")["hp"].x * 600 > x0 + 30


def test_the_row_with_the_name_can_lie_by_itself():
    card = printed("sm", "Pokemon")
    a = fields.find(card, "sm", "Pokemon")
    b = fields.find(card, "sm", "Pokemon", top=fields.Fit(1, 0, -4))
    assert b["name"].y * 825 == pytest.approx(a["name"].y * 825, abs=1)  # both around the letters
    assert b["weakness"] == a["weakness"]


def test_red_hp_on_purple_is_found():
    """As bright as the card, only of another colour; a dark letter of the name reaches into the place."""
    card = np.full((825, 600, 3), (190, 120, 190), np.uint8)
    x0, _, _, y1 = fields.PLACES["base", "Pokemon"]["hp"]
    put = np.zeros((825, 600), np.uint8)
    cv2.putText(put, "50 HP", (x0 + 50, y1 - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.9, 255, 2, cv2.LINE_AA)
    card[put > 100] = (90, 100, 250)
    cv2.rectangle(card, (x0 - 6, y1 - 30), (x0 + 8, y1 - 12), (20, 20, 20), 3)
    f = fields.find(card, "base", "Pokemon")["hp"]
    assert x0 + 30 < f.x * 600 < x0 + 56 and (f.x + f.w) * 600 > x0 + 115


def test_a_stripe_that_touches_the_digits_is_not_part_of_the_hp():
    part = np.full((39, 148), 40, np.uint8)
    cv2.putText(part, "100 HP", (52, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2)
    cv2.rectangle(part, (0, 9), (90, 13), 255, -1)  # runs into the place from the left
    box = fields._value([part])
    assert box is not None and 40 <= box[0] <= 56 and box[2] > 130


def test_an_unreadable_hp_of_the_first_sets_gets_its_usual_place():
    card = np.full((fields.SIZE[1], fields.SIZE[0], 3), 40, np.uint8)
    x0, y0, x1, _ = fields.PLACES["neo", "Pokemon"]["hp"]
    for x in (x0 + 24, x0 + 40, x0 + 60):  # sparkles of the foil, left of the HP
        cv2.circle(card, (x, y0 + 20), 5, (255, 255, 255), -1)
    f = fields.find(card, "neo", "Pokemon")["hp"]
    assert (f.x + f.w) * 600 == pytest.approx(x1, abs=2) and f.w * 600 == pytest.approx(fields.TWO_DIGITS["neo"], abs=2)


def test_found_icons_determine_the_move():
    era = fields.Era("sm", "Pokemon", 1.0)
    card = np.random.default_rng(3).integers(0, 255, (fields.SIZE[1], fields.SIZE[0], 3), np.uint8)  # nothing to compare
    places = [(50.0, 50.0), (550.0, 45.0)]
    found = [(1.03 * x - 9, 1.03 * y - 8) for x, y in places]
    lies = fields.fit_to(card, era, list(zip(places, found)))
    for (x, y), (a, b) in zip(places, found):
        assert abs(x * lies.scale + lies.dx - a) <= 2 * fields.SAME and abs(y * lies.scale + lies.dy - b) <= 2 * fields.SAME


def test_the_small_letters_hp_are_in_the_box_even_if_artwork_hides_them():
    part = np.full((50, 107), 200, np.uint8)
    cv2.putText(part, "240", (40, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.1, 0, 3)  # only the digits are to be seen
    without, with_room = fields._value([part]), fields._value([part], small_hp=True)
    assert without is not None and with_room is not None
    tall = np.count_nonzero((part < 100).any(axis=1))
    assert without[0] - with_room[0] == pytest.approx(fields.HP_WIDE[0] * tall, abs=3) and without[2] == with_room[2]


@pytest.mark.parametrize("which", ["symbol", "code"])
def test_set_and_regulation_mark_of_sword_and_shield_are_apart(which):
    card = printed("swsh", "Pokemon")
    x0, y0, x1, y1 = fields.MARK[which]["regulation"]
    card[768:804, 30:100] = 120
    end = fields.MARK_END[which]
    cv2.rectangle(card, (end - 15, y0 + 2), (end, y1 - 2), (250, 250, 250), -1)  # the white field behind the letter
    found = fields.find(card, "swsh", "Pokemon")
    assert found["regulation"].x * 600 == pytest.approx(x0) and found["set"].x + found["set"].w <= found["regulation"].x + 0.002
    small = fields.find(cv2.resize(card, (245, 337), interpolation=cv2.INTER_AREA), "swsh", "Pokemon")["regulation"]
    assert small.x * 600 <= x0 and (small.x + small.w) * 600 >= x1  # not told apart, so it holds both


def test_the_model_answers_era_and_category_together():
    mean, classes, weights = fields._model()
    places = 2 * fields.MAPS[0] * fields.MAPS[1]
    assert mean.shape == (places,) and weights.shape == (places, len(classes))
    assert {c for _, c in classes} == {"Pokemon", "Trainer", "Energy", "Sideways"}
    assert {(e, c) for e in fields.ICONS if e != "gym" for c in ("Pokemon", "Trainer", "Energy")} <= set(classes)


def test_a_soft_picture_has_the_features_of_a_sharp_one():
    """Half the contrast, as in a photo in a sleeve. Weak edges looked like an energy card before."""
    card = np.full((840, 600, 3), 100, np.uint8)
    cv2.rectangle(card, (60, 90), (540, 400), (128, 128, 128), 6)
    weak = (card.astype(np.float32) * 0.5 + 50).astype(np.uint8)
    a, b = fields.features(card), fields.features(weak)
    assert abs(a.mean()) < 1e-4 and abs(a.std() - 1) < 1e-3
    assert float(np.corrcoef(a, b)[0, 1]) > 0.99 and abs(b.std() - 1) < 1e-3
    assert np.isfinite(fields.features(np.zeros((840, 600, 3), np.uint8))).all()


def test_the_lead_is_over_another_era(monkeypatch):
    """Two categories of the same era, or EX and its first sets, do not make the era unsure."""
    card = np.zeros((840, 600, 3), np.uint8)

    def era(**scores):
        classes = [tuple(k.replace("_", "-").split("0")) for k in scores]
        monkeypatch.setattr(fields, "features", lambda _: np.ones(1, np.float32))
        monkeypatch.setattr(fields, "_model", lambda: (np.zeros(1, np.float32), classes, np.array([list(scores.values())], np.float32)))
        return fields.recognise(card, sure=0.1)

    assert era(sv0Trainer=0.5, sv0Pokemon=0.49, dp0Energy=0.2) == fields.Era("sv", "Trainer", pytest.approx(0.3))
    assert era(ex0Trainer=0.5, ex_e0Trainer=0.49, dp0Energy=0.2) == fields.Era("ex", "Trainer", pytest.approx(0.3))
    assert era(sv0Trainer=0.5, swsh0Trainer=0.45, dp0Energy=0.2) is None
