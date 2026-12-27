"""Checked boxes of cards as test data (boxes.py, scripts/info_boxes.py) and their route."""

import json
from pathlib import Path

import cv2
import pytest
from test_borders import drawn

from card_straightener import boxes
from card_straightener.cli import webapp
from card_straightener.imageio import read_jsonl

A, B, C = [0.1, 0.1, 0.3, 0.2], [0.5, 0.5, 0.7, 0.6], [0.5, 0.8, 0.7, 0.9]


def test_the_names_are_those_of_the_page():
    for case in json.loads((Path(__file__).parents[1] / "fixtures" / "info-boxes.json").read_text()):
        got = boxes.boxes(case["record"], case["ratio"])
        assert got.keys() == case["boxes"].keys(), case["name"]
        assert all(b == pytest.approx(case["boxes"][k]) for k, b in got.items())
        assert boxes.checked(got).keys() == got.keys()


@pytest.mark.parametrize("wrong", [None, [], {"x": A}, {"stamp:0": A}, {"text:": A}, {"layout": A[:3]}, {"layout": None}, {"layout": [0, 0, True, 1]},
                                   {"layout": [0, 0, float("nan"), 1]}, {"layout": [0.3, 0, 0.1, 1]}, {"layout": [0, 0, 5, 1]}, {f"text:{'a' * i}": A for i in range(1, 200)}])
def test_what_is_no_box_is_refused(wrong):
    with pytest.raises(ValueError):
        boxes.checked(wrong)


def test_compare_pairs_stamps_by_place_and_tells_mistakes_from_new_ones():
    right = {"layout": A, "stamp": A, "stamp:2": B, "text:hp": C}
    was = {"layout": A, "stamp": C, "badge": A}  # the person removed the stamp at C and the badge
    moved = [0.1, 0.1, 0.32, 0.2]
    rows = {(r["key"], r["state"]): r for r in boxes.compare(right, was, {"layout": moved, "stamp": B, "stamp:2": A, "stamp:3": C, "badge": A, "rule": A}, 0.72)}
    assert set(rows) == {("layout", "found"), ("stamp", "found"), ("stamp:2", "found"), ("text:hp", "missing"), ("stamp:3", "wrong"), ("badge", "wrong"), ("rule", "new")}
    assert rows["layout", "found"]["px"] == pytest.approx(12) and rows["layout", "found"]["iou"] == pytest.approx(1 / 1.1)
    assert rows["stamp", "found"]["px"] == 0


def test_the_route_keeps_one_record_per_picture(tmp_path, monkeypatch, capsys):
    card, file = tmp_path / "card.png", tmp_path / "boxes.jsonl"
    cv2.imwrite(str(card), drawn("yellow"))
    bridge = webapp.Bridge([tmp_path], tmp_path / "a.jsonl", info_boxes=file)
    try:
        for right in ({"border": A}, {"border": B, "stamp": A}):
            answer = bridge.keep_boxes({"path": str(card), "name": "my card.png", "boxes": right})
        for bad in ({"boxes": {"x": A}}, {"name": ""}, {"name": 3}, {"path": "/etc/passwd"}):
            with pytest.raises(webapp.BridgeError):
                bridge.keep_boxes({"path": str(card), "name": "card.png", "boxes": {}} | bad)
        assert bridge.kept_boxes(answer["record"]["sha256"]) == {"record": answer["record"]} and bridge.kept_boxes("") == {"record": None}
    finally:
        bridge.cleanup()
    (row,) = read_jsonl(file)
    assert row == answer["record"] and row["boxes"] == {"border": B, "stamp": A} and "border" in row["recognised"] and str(tmp_path) not in json.dumps(row)
    assert [r["boxes"] for r in read_jsonl(tmp_path / "boxes.history.jsonl")] == [{"border": A}]

    monkeypatch.syspath_prepend(str(Path(__file__).parents[2] / "scripts"))
    import info_boxes

    monkeypatch.setattr("sys.argv", ["info_boxes.py", "check", str(tmp_path), "--file", str(file)])
    assert info_boxes.main() == 0
    out = capsys.readouterr().out
    assert "my card.png: 2 boxes" in out and "missing" in out and "median px" in out
