"""A local page to look through everything that was cut out or made: frames, icons, set symbols, borders, own cards.

  # the frames of all kinds with 20 or more cards, about 125 (4 to 9 s each; what is there is skipped, so it can be stopped)
  uv run lab/icons/catalogue.py --frames
  # half of them, for two processes side by side: 0/2 and 1/2
  uv run lab/icons/catalogue.py --frames 0/2
  # the page, 5 s
  uv run lab/icons/catalogue.py

  ->  out/catalogue/index.html, to be opened in the browser; it links to the files in out/

For private use only: the pictures are the publisher's designs. Nothing of this is published.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

from card_straightener import borders

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "layouts"))
from common import ROOT, cards
from eras import era
from frame import file_of, files, kinds, made

OUT = ROOT / "out" / "catalogue"
FRAMES = ROOT / "out" / "frames" / "all"
CUTOUTS = ROOT / "out" / "icons" / "cutouts"
OWN = ROOT / "out" / "own"
LEAST = 20  # cards of a kind, for a clean frame
ERAS = {"base": "Base", "gym": "Gym", "neo": "Neo", "lc": "Legendary Collection", "ecard": "e-Card", "ex": "EX", "dp": "Diamond & Pearl", "pl": "Platinum",
        "hgss": "HeartGold & SoulSilver", "col": "Call of Legends", "bw": "Black & White", "xy": "XY", "sm": "Sun & Moon", "swsh": "Sword & Shield",
        "sv": "Scarlet & Violet", "me": "Mega Evolution", "pop": "POP and promos", "tk": "Trainer kits", "S": "Sword & Shield (Japanese)", "SV": "Scarlet & Violet (Japanese)"}
GROUPS = {"stage": "Stages", "type": "Energy types", "rule": "Rule marks", "ability": "Ability labels", "badge": "Badges", "stamp": "Stamps", "trainer": "Trainer portraits",
          "bar": "Trainer and Energy bars", "row": "Weakness rows", "regulation": "Regulation marks", "rarity": "Rarity symbols, cut out", "set": "Set codes, cut out", "set-svg": "Set codes, SVG",
          "symbol-mixed-svg": "Set symbols, SVG", "symbol-print": "Set symbols, cut out", "vector": "Drawings from the card lists"}


def wanted() -> list[tuple[str, ...]]:
    """The kinds of `frame.py` that are worth a frame, common and uncommon cards together."""
    found = defaultdict(list)
    for k, group in kinds().items():
        if k[0] == "en" and k[2] in ("Pokemon", "Trainer") and k[5] in ("Common", "Uncommon") and k[3] != "-" and (k[2] == "Trainer" or k[4] != "-"):
            found[(*k[:5], "Common/Uncommon")] += group
    # Without a known era, such as the trainer kits, the places of the texts are not known.
    return [k for k, group in found.items() if max(len(files(group)), len(files([replace(c, high=None) for c in group]))) >= LEAST and era(group[0])]


def frames(part: str) -> None:
    """Makes the missing ones of a part such as 0/2."""
    k, n = (int(v) for v in part.split("/"))
    todo = [w for w in wanted()[k::n] if not file_of(w, FRAMES).exists()]
    for i, w in enumerate(todo, 1):
        print(f"{i}/{len(todo)} ", end="", flush=True)
        try:
            made(w, FRAMES)
        except (SystemExit, ValueError, cv2.error) as e:  # too few cards of one design
            print(f"{' '.join(w)}: {e}")


def swatches() -> list[dict[str, str]]:
    """The known borders as empty cards with the colours of their profiles."""
    out = []
    folder = OUT / "borders"
    folder.mkdir(parents=True, exist_ok=True)
    for i, (kind, profile) in enumerate(zip(*borders.known())):
        sides = cv2.cvtColor(profile.reshape(4, -1, 3).round().astype(np.uint8), cv2.COLOR_LAB2BGR)
        w, h, b = 300, 412, 14
        card = np.zeros((h, w, 4), np.uint8)
        card[..., :3], card[..., 3] = 60, 255
        for s, (length, side) in enumerate(zip((w, h, w, h), sides)):  # top, right, bottom, left
            strip = cv2.resize(side[None], (length, b), interpolation=cv2.INTER_LINEAR)
            if s % 2:
                card[:, -b:, :3] = strip.transpose(1, 0, 2) if s == 1 else card[:, -b:, :3]
                card[:, :b, :3] = strip.transpose(1, 0, 2) if s == 3 else card[:, :b, :3]
            else:
                card[(slice(None, b) if s == 0 else slice(-b, None)), :, :3] = strip
        card[b:-b, b:-b, 3] = 0
        file = folder / f"{i:02}-{kind.replace(' ', '-')}.png"
        cv2.imwrite(str(file), card)
        out.append(entry(file, "Borders", f"{kind} {i + 1}"))
    return out


def entry(file: Path, group: str, name: str, era: str = "", kind: str = "", svg: Path | None = None) -> dict[str, str]:
    def link(f: Path) -> str:
        return os.path.relpath(f, OUT).replace(os.sep, "/")
    return {"file": link(file), "group": group, "name": name, "era": ERAS.get(era, ""), "kind": kind, "svg": link(svg) if svg else ""}


def collect() -> list[dict[str, str]]:
    """Everything that is there, one entry per picture."""
    out = []
    for w in wanted():
        file = file_of(w, FRAMES)
        for f, more in ((file, ""), (file.with_name(f"{file.stem}-piece.png"), ", piece")):
            if f.exists():
                stage = "" if w[4] == "-" else f" {w[4].replace('Stage', 'Stage ')}"
                out.append(entry(f, "Frames" if not more else "Frames, evolved pieces", f"{w[3]}{stage}{more}", w[1], w[3]))
    sets = {c.set["id"]: c for c in cards(images=False) if c.folder == "data"}
    for folder, group in GROUPS.items():
        for file in sorted((CUTOUTS / folder).rglob("*.png")):
            svg = file.with_suffix(".svg")
            stem, era = file.stem.replace("-sharp", ""), ""
            if folder.startswith("symbol") and stem in sets:
                name, era = f"{sets[stem].set['name'].get('en', stem)} ({stem})", sets[stem].series
            elif folder == "row":
                name, era = "Row", stem
            else:
                if (m := re.fullmatch(r"(.+)-(\w+)", stem)) and m[2] in ERAS:
                    stem, era = m[1], m[2]
                name = stem.replace("-", " ") if folder != "vector" else f"{file.parent.name}: {stem}"
            if "-sharp" in file.stem:
                name += ", sharp"
            out.append(entry(file, group, name, era, stem if folder == "type" else "", svg if svg.exists() else None))
    out += [entry(f, "Own cards", f.stem.replace("_", " ")) for f in sorted(OWN.glob("*.png"))]
    order = list(ERAS.values())
    out.sort(key=lambda i: order.index(i["era"]) if i["era"] else -1)
    groups = list(dict.fromkeys(["Own cards", "Frames", "Frames, evolved pieces", *GROUPS.values()]))
    return sorted(out, key=lambda i: groups.index(i["group"])) + swatches()


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Catalogue of card parts</title>
<style>
:root { --bg: #16171b; --surface: #212329; --border: #3a3e48; --text: #eef0f4; --muted: #9aa1ad; --accent: #7aa2ff; --size: 150px; color-scheme: dark; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 14px system-ui, sans-serif; }
header { position: sticky; top: 0; z-index: 1; display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; padding: 8px 16px; background: var(--surface); border-bottom: 1px solid var(--border); }
h1 { margin: 0; font-size: 16px; } h2 { margin: 24px 16px 8px; font-size: 14px; } h2 span, .count { color: var(--muted); font-weight: normal; }
label { display: flex; gap: 6px; align-items: center; color: var(--muted); }
select, input[type=search] { height: 34px; padding: 0 8px; background: var(--bg); color: var(--text); border: 1px solid var(--border); border-radius: 6px; font: inherit; }
:focus-visible { outline: 2px solid var(--accent); }
section { display: grid; grid-template-columns: repeat(auto-fill, minmax(var(--size), 1fr)); gap: 8px; padding: 0 16px; }
figure { margin: 0; padding: 8px; background: var(--surface); border: 1px solid var(--border); border-radius: 6px; }
figure > a { display: flex; align-items: center; justify-content: center; height: var(--size); border-radius: 4px; }
figure img { max-width: 100%; max-height: 100%; }
body[data-back=checker] figure > a { background: repeating-conic-gradient(#a9a9ad 0 25%, #c3c3c8 0 50%) 0 0 / 16px 16px; }
body[data-back=white] figure > a { background: #fff; } body[data-back=black] figure > a { background: #000; }
figcaption { margin-top: 6px; overflow-wrap: anywhere; } figcaption small { display: block; color: var(--muted); } figcaption a { color: var(--accent); }
</style></head>
<body data-back="checker">
<header><h1>Catalogue of card parts</h1>
<label>Kind <select id="group"></select></label><label>Era <select id="era"></select></label><label>Energy or trainer type <select id="kind"></select></label>
<label>Search <input type="search" id="text"></label>
<label>Background <select id="back"><option value="checker">checkered</option><option>white</option><option>black</option></select></label>
<label>Size <input type="range" id="size" min="80" max="420" value="150"></label><span class="count" id="count" role="status"></span></header>
<main id="main"></main>
<script>
const items = DATA;
const $ = (id) => document.getElementById(id);
const make = (tag, props = {}, ...children) => { const el = Object.assign(document.createElement(tag), props); el.append(...children); return el; };
for (const key of ['group', 'era', 'kind']) {
  const values = [...new Set(items.map((i) => i[key]).filter(Boolean))];
  if (key === 'era') values.sort((a, b) => ERAS.indexOf(a) - ERAS.indexOf(b));
  if (key === 'kind') values.sort();
  $(key).append(make('option', { value: '' }, 'all'), ...values.map((v) => make('option', { value: v }, v)));
}
function show() {
  const [group, era, kind] = ['group', 'era', 'kind'].map((k) => $(k).value), words = $('text').value.toLowerCase().split(/\\s+/).filter(Boolean);
  const found = items.filter((i) => (!group || i.group === group) && (!era || i.era === era) && (!kind || i.kind === kind)
    && words.every((w) => `${i.name} ${i.era} ${i.group}`.toLowerCase().includes(w)));
  $('count').textContent = `${found.length} of ${items.length}`;
  $('main').replaceChildren(...[...new Set(found.map((i) => i.group))].flatMap((g) => {
    const some = found.filter((i) => i.group === g);
    return [make('h2', {}, `${g} `, make('span', {}, String(some.length))), make('section', {}, ...some.map((i) => {
      const small = make('small', {}, i.era);
      if (i.svg) small.append(i.era ? ' · ' : '', make('a', { href: i.svg, target: '_blank' }, 'SVG'));
      return make('figure', {}, make('a', { href: i.file, target: '_blank', title: 'Open the file' }, make('img', { src: i.file, alt: i.name, loading: 'lazy' })), make('figcaption', {}, i.name, small));
    }))];
  }));
}
for (const id of ['group', 'era', 'kind', 'text']) $(id).addEventListener('input', show);
$('back').addEventListener('input', () => { document.body.dataset.back = $('back').value; });
$('size').addEventListener('input', () => document.documentElement.style.setProperty('--size', `${$('size').value}px`));
show();
</script></body></html>
"""


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--frames", nargs="?", const="0/1", metavar="K/N", help="make the missing frames instead, all or a part of them")
    a = p.parse_args()
    if a.frames:
        frames(a.frames)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    items = collect()
    data = json.dumps(items, ensure_ascii=False).replace("<", "\\u003c")
    (OUT / "index.html").write_text(PAGE.replace("DATA;", data + ";", 1).replace("ERAS.indexOf", json.dumps(list(ERAS.values())) + ".indexOf"))
    print(f"wrote {(OUT / 'index.html').relative_to(ROOT)}: {len(items)} pictures")


if __name__ == "__main__":
    main()
