"""Card info in the browser's engine (Pyodide, onnxruntime-web) against CPython: the same record and the same card.

  uv run scripts/pyodide/smoke_info.py <flat cards>      # needs dist/offline/ and the models identity and print; about 20 s
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2

from card_straightener.identity import identify
from card_straightener.imageio import load_image
from card_straightener.info import inspect


def main() -> int:
    wrong = 0
    with tempfile.TemporaryDirectory() as tmp:
        cards, cases = [load_image(Path(p)).bgr for p in sys.argv[1:]], []
        for i, card in enumerate(cards):
            file = Path(tmp) / f"{i}.rgba"
            file.write_bytes(cv2.cvtColor(card, cv2.COLOR_BGR2RGBA).tobytes())
            cases.append({"file": str(file), "width": card.shape[1], "height": card.shape[0]})
        (Path(tmp) / "cases.json").write_text(json.dumps(cases))
        subprocess.run(["node", str(Path(__file__).with_name("smoke_info.mjs")), f"{tmp}/cases.json", f"{tmp}/out.json"], check=True)
        for name, card, found in zip(sys.argv[1:], cards, json.loads((Path(tmp) / "out.json").read_text())):
            record, which = found["record"], identify(card).record()
            there = record.pop("identity") or {"matches": [], "sure": None}
            missing = record.pop("missing_models")
            same = not missing and there["matches"] and there["matches"][0]["card"]["id"] == which["matches"][0]["card"]["id"] and there["sure"] == which["sure"]
            off = abs(there["matches"][0]["score"] - which["matches"][0]["score"]) if same else None
            same_places = record == json.loads(json.dumps(inspect(card).record()))
            wrong += not same or not same_places
            print(f"{name}: {which['matches'][0]['card']['id']}, the same card {bool(same)} (score off by {off}), the same places {same_places}, {found['seconds']:.1f} s")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
