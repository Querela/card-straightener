"""A page to say by hand which printing 40 Japanese and Korean cards are, as the list of the Miror photos only names the western counterpart.

    PYTHONPATH=out/cardcorpus/code/scanner nice lab/training/.venv/bin/python lab/training/asian_check.py         # -> out/training/asian-check.html (1 min)
    PYTHONPATH=out/cardcorpus/code/scanner nice lab/training/.venv/bin/python lab/training/asian_check.py FILE     # compares the answers saved by the page with the recognition

The page has private photos in it: it stays in out/. The printings are ordered by date, and it does not say which one the recognition takes.
"""

import base64
import json
import re
import sys
from collections import defaultdict
from html import escape
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from export_identity import MODELS
from gallery import OUT, cards, listed, pictures
from identity_eval import queries
from quaddet_eval import CC

from card_straightener import identity
from card_straightener.identity import Known, decide

COUNT = 40
MOST = 12  # printings shown for a card


def chosen() -> list[dict]:
    """The same photos in every run: from each language in turn."""
    by = defaultdict(list)
    for q in queries():
        if q["lang"] in ("ja", "ko"):  # the list has hardly any Chinese set
            by[q["lang"]].append(q)
    rng = np.random.default_rng(44)
    for qs in by.values():
        rng.shuffle(qs)
    out = []
    while len(out) < COUNT and any(by.values()):
        out += [qs.pop() for qs in by.values() if qs]
    return out[:COUNT]


def recognise(qs: list[dict]) -> list[identity.Identity]:
    so = ort.SessionOptions()
    so.intra_op_num_threads = 2
    nets = [ort.InferenceSession(str(f), so) for f in (MODELS / "art-8bit.onnx", MODELS / "number.onnx", CC / "model" / "models" / "language-classifier.onnx")]
    known, out = Known((MODELS / "known-cards.npz").read_bytes()), []
    for q in qs:
        card = cv2.imread(str(q["image"]))
        inputs = (identity.art_input(card), identity.number_input(card), identity.language_input(card))
        out.append(decide(known, *(net.run(None, {net.get_inputs()[0].name: x})[0] for net, x in zip(nets, inputs))))
    return out


def picture(img: np.ndarray, width: int) -> str:
    small = cv2.resize(img, (width, round(img.shape[0] * width / img.shape[1])), interpolation=cv2.INTER_AREA)
    return "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()).decode()


def same(q: dict, language: str) -> bool:
    return identity.SAME_LANGUAGE.get(language, language)[:2] == q["lang"][:2]


def page(qs: list[dict]) -> str:
    uids = listed()
    asian = {u: f for u, lang, _, f in pictures() if u.startswith("data-asia")}
    parts = []
    for n, (q, found) in enumerate(zip(qs, recognise(qs)), 1):
        photo = cv2.imread(str(q["image"]))
        lower = photo[int(photo.shape[0] * 0.91):]
        fitting = [uids[m.card.row] for m in found.matches if any(same(q, x) for x in [*m.card.names, *m.card.also])][:MOST]
        options = []
        for uid in sorted(fitting, key=lambda u: cards()[u]["date"] or ""):
            c = cards()[uid]
            name = next((v for k, v in c["names"].items() if same(q, k)), next(iter(c["names"].values()), ""))
            shown = f'<img src="{picture(cv2.imread(str(asian[uid])), 130)}">' if uid in asian else "<i>no picture</i>"
            options.append(f'<label><input type="radio" name="{n}" value="{escape(uid)}">{shown}<b>{escape(c["set"])} · {escape(c["number"])}/{c["total"] or "?"}</b><span>{escape(name)}, {c["date"] or "?"}</span></label>')
        parts.append(f'''<section data-file="{escape(q["file"])}"><h2>{n}. {escape(q["lang"])}</h2><div class="photo"><img src="{picture(photo, 300)}"><img src="{picture(lower, 600)}"></div>
<div class="options">{"".join(options) or "<p>No printing in this language is in the list; please type set and number.</p>"}</div>
<p><label class="line"><input type="radio" name="{n}" value="none"> another one: <input type="text" placeholder="set and number as printed"></label>
<label class="line"><input type="radio" name="{n}" value="unclear"> cannot be told</label></p></section>''')
    return """<!doctype html><meta charset="utf-8"><title>Asian cards: which printing?</title><style>
body{font:15px system-ui;max-width:1200px;margin:1rem auto;padding:0 1rem;background:#f4f4f2;color:#222}section{background:#fff;padding:1rem;margin:1rem 0;border-radius:8px;display:grid;grid-template-columns:310px 1fr;gap:0 1rem}
h2,section>p{grid-column:1/-1;margin:.3rem 0}.photo img{width:300px;display:block;margin-bottom:.5rem}.photo img+img:hover{width:900px;position:relative;z-index:1}.options{display:flex;flex-wrap:wrap;gap:.6rem;align-content:start}
.options label{width:140px;border:2px solid #ddd;border-radius:6px;padding:4px;cursor:pointer}.options label:has(:checked){border-color:#06c;background:#eef5ff}.options img{width:130px;display:block}.options span{display:block;font-size:12px;color:#555}
.line{margin-right:2rem}header{position:sticky;top:0;background:#f4f4f2;padding:.5rem 0;z-index:2}</style>
<header><b>Which printing is on the photo?</b> Set and number are at the lower edge (point at it to enlarge). Answers are kept in this browser. <span id="n"></span> <button>Save answers</button></header>
""" + "\n".join(parts) + """<script>
const KEY = "asian-check", answers = JSON.parse(localStorage.getItem(KEY) || "{}"), sections = [...document.querySelectorAll("section")];
const count = () => document.getElementById("n").textContent = Object.keys(answers).length + " of " + sections.length;
for (const s of sections) {
  const text = s.querySelector("[type=text]"), old = answers[s.dataset.file];
  if (old) { text.value = old.printed; const r = [...s.querySelectorAll("[type=radio]")].find(r => r.value === old.card); if (r) r.checked = true; }
  text.onfocus = () => { s.querySelector("[value=none]").checked = true; };
  s.oninput = () => { const r = s.querySelector(":checked"); if (r) answers[s.dataset.file] = {card: r.value, printed: text.value}; localStorage.setItem(KEY, JSON.stringify(answers)); count(); };
}
count();
document.querySelector("button").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(answers, null, 1)])); a.download = "asian-check.json"; a.click(); };
</script>"""


def meant(answer: dict) -> str | None:
    """The card of the list that an answer names, also if it was typed; None: not in the list, or it cannot be told."""
    if answer["card"] not in ("none", "unclear"):
        return answer["card"]
    known = {(c["set"].lower(), c["number"].lstrip("0")): u for u, c in cards().items() if u.startswith("data-asia")}
    m = re.match(r"(\S+)\s+0*(\d+)/", answer["printed"])
    return known.get((m[1].lower(), m[2])) if m else None


def compare(file: Path) -> None:
    uids = listed()
    answers, qs = json.loads(file.read_text()), chosen()
    told = [(q, answers[q["file"]]) for q in qs if q["file"] in answers and meant(answers[q["file"]])]
    print(f"{len(told)} of {len(answers)} cards are in the list")
    right = sure = wrong = 0
    for (q, a), found in zip(told, recognise([q for q, _ in told])):
        mine = uids[found.best.card.row] if found.best else ""
        ok = mine == meant(a)
        right, sure, wrong = right + ok, sure + found.sure["printing"], wrong + (found.sure["printing"] and not ok)
        if not ok:
            print(f"{q['file']}: {a['card']} {a['printed']}, recognised as {mine}{' (sure)' if found.sure['printing'] else ''}")
    print(f"right printing on {right} of {len(told)}; certain on {sure}, of these {wrong} wrong")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        compare(Path(sys.argv[1]))
    else:
        (OUT / "asian-check.html").write_text(page(chosen()))
        print(OUT / "asian-check.html", f"{(OUT / 'asian-check.html').stat().st_size / 1e6:.1f} MB")
