"""Mockups of the page lineart.html (plan 30) with the real stylesheet and real results.

Needs the results of text.py SM9_EN_53.
  uv run lab/lineart-eval/mockup.py   ->  out/lineart-eval/mockup/{a,b,c,d}.html (d: the chosen one, also for phone widths)
"""

from __future__ import annotations

import shutil

import cv2
import numpy as np
from common import OUT, ROOT, art, enlarge, flatten
from mix import CACHE

DIR = OUT / "mockup"
NAME = "SM9_EN_53"

CSS = """
.stage { position: relative; flex: 1; min-height: 0; display: flex; align-items: center; justify-content: center; }
.stage img { height: 94%; box-shadow: 0 2px 14px #0008; background: #fff; }
.click { position: absolute; padding: 2px 7px; border: 1px solid var(--color-accent); border-radius: 10px; background: color-mix(in srgb, var(--color-bg) 85%, transparent); font-size: 12px; }
.preset { display: flex; gap: 4px; margin-bottom: 10px; }
.preset button { flex: 1; padding: 5px 0; border: 1px solid var(--color-border); border-radius: var(--radius); background: var(--color-surface-2); }
.preset .on { border-color: var(--color-accent); background: color-mix(in srgb, var(--color-accent) 28%, var(--color-surface-2)); }
.row { display: grid; grid-template-columns: 1fr 120px 44px 22px; gap: 6px; align-items: center; min-height: 26px; font-size: 13px; }
.row output { color: var(--color-muted); text-align: right; font-variant-numeric: tabular-nums; }
.row input { width: 100%; }
.row .reset { padding: 0 4px; border: 1px solid var(--color-border); border-radius: 4px; background: var(--color-surface-2); }
.float { position: absolute; left: 14px; top: 14px; width: 330px; padding: 10px 12px; border: 1px solid var(--color-border); border-radius: var(--radius); background: color-mix(in srgb, var(--color-surface) 94%, transparent); }
.column { display: flex; flex: 1; flex-direction: column; min-width: 0; }
.steps { display: flex; gap: 8px; padding: 8px 12px; border-top: 1px solid var(--color-border); background: var(--color-surface); }
.step { flex: 1; min-width: 0; padding: 4px; border: 2px solid var(--color-border); border-radius: var(--radius); text-align: center; font-size: 12px; }
.step.on { border-color: var(--color-accent); }
.step img { display: block; width: 100%; height: 92px; object-fit: cover; object-position: 50% 30%; background: #fff; }
.step span { display: block; margin-top: 3px; }
fieldset p { margin: 0; }
details summary { cursor: pointer; font-weight: 600; margin: 8px 0; }
"""

# Mockup d: the steps stand between the picture and the panel; on a phone they are a tab of the panel.
CSS_D = """
.rail { display: flex; flex: none; flex-direction: column; gap: 6px; box-sizing: border-box; width: 104px; padding: 8px 6px; border-left: 1px solid var(--color-border); background: var(--color-surface); }
.rail .step { display: flex; flex: 1 1 0; flex-direction: column; width: 100%; min-height: 0; max-height: 104px; background: none; color: inherit; font: inherit; font-size: 12px; cursor: pointer; }
.step.on { border-color: var(--color-accent); }
.rail .step img { flex: 1; height: auto; min-height: 0; }
.rail__toggle { border: 0; background: none; color: var(--color-muted); font-size: 12px; cursor: pointer; }
.rail--collapsed { width: 40px; }
.rail--collapsed .step { flex: none; padding: 5px 0; }
.rail--collapsed .step img, .rail--collapsed .step b, .rail--collapsed .rail__toggle span { display: none; }
.step b { font-weight: inherit; }
.quick { margin-bottom: 8px; padding-bottom: 8px; border-bottom: 1px solid var(--color-border); }
.group { margin: 0; border-bottom: 1px solid var(--color-border); }
.group fieldset { margin: 0 0 8px; padding: 0; border: 0; }
.group legend { display: none; }
[data-page] { display: none; }
[data-page].on { display: block; }
.phone-only { display: none; }
@media (max-width: 800px) {
  .rail { display: none; }
  .phone-only { display: revert; }
  .stage img { width: 100%; height: 100%; box-shadow: none; background: none; object-fit: contain; }
  .toolbar { gap: 6px; }
  .wide-only { display: none; }
  .side-panel__tab { min-height: 44px; }
  .row { grid-template-columns: 1fr 45% 48px 34px; min-height: 40px; font-size: 14px; }
  .row .reset { height: 34px; }
  .preset button { min-height: 40px; }
  .group summary { padding: 8px 0; }
  .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .grid .step { background: none; color: inherit; font: inherit; font-size: 13px; }
  .grid .step img { height: 84px; }
}
"""

# Only what is needed to try the mockup: choose a step, switch tabs, fold the strip and the panel.
JS_D = """
const all = (s) => document.querySelectorAll(s);
let shown = 6;
function preview(step) {
  shown = Number(step);
  document.querySelector('.stage img').src = document.querySelector(`.step[data-step="${step}"] img`).src;
  all('.step').forEach((s) => s.classList.toggle('on', s.dataset.step === String(step)));
}
// A changed setting must be visible: if the shown step does not depend on it, show the setting's own step.
// (With learned edges the lines do not depend on the flat colours; the result always counts as affected.)
const visible = (step) => shown === 6 || shown === step || (shown > step && !(step === 4 && shown === 5));
all('.group').forEach((g) => g.oninput = () => { if (!visible(Number(g.dataset.step))) preview(g.dataset.step); });
document.querySelector('.quick').oninput = () => { if (shown < 5) preview(6); };
all('.step').forEach((b) => b.onclick = () => {
  preview(b.dataset.step);
  if (b.closest('.rail')) {
    show('settings');
    all('.group').forEach((g) => { g.open = g.dataset.step === b.dataset.step; });
    document.querySelector('.group[open]')?.scrollIntoView({ block: 'nearest' });
  }
});
function show(name) {
  all('[data-page]').forEach((p) => p.classList.toggle('on', p.dataset.page === name));
  all('[data-tab]').forEach((t) => t.classList.toggle('side-panel__tab--active', t.dataset.tab === name));
}
all('[data-tab]').forEach((t) => t.onclick = () => show(t.dataset.tab));
document.querySelector('.rail__toggle').onclick = () => document.querySelector('.rail').classList.toggle('rail--collapsed');
document.querySelector('.fold').onclick = () => {
  document.querySelector('.side-panel').classList.toggle('side-panel--collapsed');
  document.querySelector('.side-panel__section').hidden = !document.querySelector('.side-panel__section').hidden;
};
"""


def slider(name: str, value: str, at: int, changed: bool = False) -> str:
    reset = '<button class="reset" title="Back to the default">↺</button>' if changed else "<span></span>"
    return f'<label class="row"><span>{name}</span><input type="range" value="{at}"><output>{value}</output>{reset}</label>'


def group(title: str, *rows: str) -> str:
    return f'<fieldset class="bleed-panel__group"><legend class="bleed-panel__legend">{title}</legend>{"".join(rows)}</fieldset>'


def select(name: str, value: str) -> str:
    return f'<label class="bleed-panel__field">{name} <select class="bleed-panel__select"><option>{value}</option></select></label>'


def layer(name: str, info: str, on: bool, at: int) -> str:
    return (f'<div class="layer-panel__row"><label class="layer-panel__label"><input type="checkbox"{" checked" if on else ""}>'
            f'<span class="layer-panel__name">{name}</span></label><input class="layer-panel__opacity" type="range" value="{at}">'
            f'<p class="layer-panel__info">{info}</p></div>')


PRESET = '<div class="preset"><button>Simple</button><button class="on">Balanced</button><button>Detailed</button></div>'
G_ART = group("Art", select("Content", "Art only"), select("Art window", "Automatic: full art"), select("Printed text", "Fill in and leave out"))
G_SUBJECT = group("Subject", '<p class="bleed-panel__hint">2 objects: 1 found automatically, 1 added by click.</p>',
                  slider("Detail", "50 %", 50), slider("Outline", "5 px", 55))
G_BACK = group("Background", slider("Detail", "35 %", 35, True), slider("Line width", "2 px", 20))
G_LINES = group("Lines", slider("Drawing model", "100 %", 100), slider("Edges", "60 %", 60), slider("Colour borders", "0 %", 0),
                slider("Shortest line", "30 px", 30), slider("Close gaps", "6 px", 30))
G_COLOURS = group("Flat colours", slider("Colours", "14", 45), slider("Smoothing", "4", 50), slider("Smallest area", "500 px", 30))
LAYERS = ('<p class="layer-panel__hint">Drawn in this order, bottom to top.</p>'
          + layer("card", "the art itself; dim it to compare it with the lines", True, 0) + layer("flat colours", "the simplified colours", False, 60)
          + layer("subject", "the found and clicked objects", False, 40) + layer("lines", "the finished drawing", True, 100))


def page(key: str, title: str, main: str, tabs: str, side: str) -> str:
    links = " · ".join(f'<a href="{k}.html" style="color:{"var(--color-accent)" if k == key else "inherit"}">{k.upper()}</a>' for k in "abcd")
    combo = lambda label, value: (f'<div class="combo-button"><button class="combo-button__main"><span class="combo-button__label">{label}:</span> '  # noqa: E731
                                  f'{value}</button><button class="combo-button__toggle">▾</button></div>')
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Mockup {key.upper()}</title>
<link rel="stylesheet" href="style.css"><style>{CSS}</style></head><body class="app">
<header class="toolbar"><div class="toolbar__group"><button class="toolbar__button toolbar__button--primary">Open…</button>
<span class="bleed-app__file">SM9_EN_53.png</span><button class="toolbar__button">Undo</button><button class="toolbar__button">Redo</button></div>
<div class="toolbar__group">{combo("View", "Result")}{combo("Click", "Add object")}</div>
<div class="toolbar__group">{combo("Page", "Line art")}{combo("Save", "PNG")}<button class="toolbar__button toolbar__button--icon">?</button>
<button class="toolbar__button toolbar__button--icon">i</button></div></header>
<main class="app__main">{main}<aside class="side-panel"><nav class="side-panel__tabs">{tabs}</nav><section class="side-panel__section">{side}</section></aside></main>
<footer class="status-bar"><span class="status-bar__text">Mockup {links} — {title}. Click on a Pokémon or person to draw it as a subject; click it again to remove it.</span></footer>
</body></html>"""


def tab(name: str, on: bool = False) -> str:
    return f'<button class="side-panel__tab{" side-panel__tab--active" if on else ""}">{name}</button>'


def stage(extra: str = "") -> str:
    return (f'<div class="viewer stage"><img src="result.png" alt=""><span class="click" style="left:52%;top:9%">Object 2 ×</span>{extra}</div>')


def page_d() -> str:
    """The chosen layout: quick sliders first, one foldable group per step, the steps as a strip."""
    pictures = [("Art", "card"), ("Text", "filled"), ("Subject", "subject"), ("Colours", "flat"), ("Lines", "result"), ("Result", "result")]
    steps = "".join(f'<button class="step{" on" if n == "Result" else ""}" data-step="{i}" title="{n}"><img src="{f}.png" alt=""><span>{i}<b>. {n}</b></span></button>'
                    for i, (n, f) in enumerate(pictures, 1))
    quick = ('<div class="quick">' + PRESET + slider("Subject detail", "50 %", 50) + slider("Background detail", "35 %", 35, True)
             + slider("Line width", "100 %", 50) + slider("Card below", "0 %", 0) + "</div>")
    g_art = group("Art", select("Content", "Art only"), select("Art window", "Automatic: full art"))
    g_text = group("Text", select("Printed text", "Fill in and leave out"))
    g_subject = group("Subject", '<p class="bleed-panel__hint">2 objects: 1 found automatically, 1 added by click.</p>', select("Find with", "Small model"))
    g_result = group("Result", slider("Outline", "5 px", 55), slider("Inner lines", "3 px", 35), slider("Background", "2 px", 20))
    groups = "".join(f'<details class="group" data-step="{i}"><summary>{i}. {n}</summary>{g}</details>' for i, (n, g) in
                     enumerate([("Art", g_art), ("Text", g_text), ("Subject", g_subject), ("Colours", G_COLOURS), ("Lines", G_LINES), ("Result", g_result)], 1))
    rail = f'<nav class="rail"><button class="rail__toggle" title="Fold the steps">⇥ <span>Steps</span></button>{steps}</nav>'
    side = (f'<div data-page="settings" class="on">{quick}{groups}</div><div data-page="steps"><div class="grid">{steps}</div></div>'
            f'<div data-page="layers">{LAYERS}</div>')
    tabs = ('<button class="side-panel__tab side-panel__tab--active" data-tab="settings">Settings</button>'
            '<button class="side-panel__tab phone-only" data-tab="steps">Steps</button><button class="side-panel__tab" data-tab="layers">Layers</button>'
            '<button class="side-panel__collapse fold" title="Fold the panel"></button>')
    html = page("d", "the steps beside the picture; quick sliders first", stage() + rail, tabs, side)
    return (html.replace("</style>", CSS_D + "</style>").replace("<title>", '<meta name="viewport" content="width=device-width, initial-scale=1"><title>')
            .replace("</body>", f"<script>{JS_D}</script></body>").replace('class="bleed-app__file"', 'class="bleed-app__file wide-only"'))


def main() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "src" / "web" / "style.css", DIR)
    img = enlarge(art(NAME), 1024)
    filled, result = cv2.imread(str(CACHE / f"{NAME}-filled.png")), cv2.imread(str(CACHE / f"{NAME}-final.png"))
    mask = np.max([cv2.resize(cv2.imread(str(CACHE / f"{NAME}-{m}.png"), 0), img.shape[1::-1]) for m in ("isnet", "u2netp")], axis=0) > 110
    subject = np.where(mask[..., None], filled, (filled * 0.25 + np.array([30, 0, 90])).astype(np.uint8))
    h = img.shape[0]
    for name, picture in {"card": img, "filled": filled, "flat": flatten(filled)[1], "subject": subject, "result": result}.items():
        cv2.imwrite(str(DIR / f"{name}.png"), picture[round(0.07 * h):round(0.625 * h)])

    a = page("a", "all settings in the side panel, grouped, as in the picker and the bleed page", stage(), tab("Settings", True) + tab("Layers"),
             PRESET + G_ART + G_SUBJECT + G_BACK + G_LINES + G_COLOURS)
    steps = "".join(f'<div class="step{" on" if n == "Lines" else ""}"><img src="{f}.png" alt=""><span>{i}. {n}</span></div>' for i, (f, n) in
                    enumerate([("card", "Art"), ("filled", "Text filled"), ("subject", "Subject"), ("flat", "Flat colours"), ("result", "Lines"), ("result", "Result")], 1))
    b = page("b", "the steps as a strip; the side panel shows only the settings of the chosen step",
             f'<div class="column">{stage()}<div class="steps">{steps}</div></div>', tab("5. Lines", True),
             PRESET + '<p class="bleed-panel__hint">Shown: the result, with this step\'s picture below it.</p>'
             + layer("this step", "lines before they are drawn in their widths", True, 100) + "<br>" + G_LINES)
    quick = ('<section class="float">' + PRESET + slider("Subject detail", "50 %", 50) + slider("Background detail", "35 %", 35, True)
             + slider("Line width", "100 %", 50) + slider("Card below", "0 %", 0) + "</section>")
    c = page("c", "the four main sliders float over the picture; everything else is in the side panel", stage(quick), tab("Layers", True) + tab("All settings"), LAYERS)
    for key, html in (("a", a), ("b", b), ("c", c), ("d", page_d())):
        (DIR / f"{key}.html").write_text(html)
    print("wrote", DIR.relative_to(ROOT))


main()
