"""Mockups of the library page (plan 37), with the real stylesheets and example pictures.

Needs out/cards/ (extract) and, as made below, a bleed and a line art of image02:
  uv run card-straightener bleed out/cards/image02.jpg out/cards/image04.jpg -o out/library-mockup/tmp/bleed
  uv run card-straightener lineart out/cards/image02.jpg -o out/library-mockup/tmp/lines
  uv run --group e2e lab/library/mockup.py   ->  out/library-mockup/*.html and *.png

The mockups are static: nothing reacts to a click. The last one is the real picker with the new button added.
"""

from __future__ import annotations

import functools
import http.server
import shutil
import threading
from pathlib import Path

import cv2
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "src" / "web"
OUT = ROOT / "out" / "library-mockup"
HERE = Path(__file__).parent

APPS = {
    "picker": ("favicon.svg", "Corner picker"),
    "bleed": ("favicon-bleed.svg", "Print bleed"),
    "lineart": ("favicon-lineart.svg", "Line art"),
    "info": ("favicon-info.svg", "Card info"),
}
PICTURES = {
    "photo2": "examples/image02.jpg", "card2": "out/cards/image02.jpg", "photo8": "examples/image08.jpg",
    "photo10": "examples/foto10.jpg", "photo4": "examples/image04.webp", "card4": "out/cards/image04.jpg",
    "photo5": "examples/image05.jpg", "card5": "out/cards/image05.jpg", "scan": "examples/SM9_EN_53.png",
    "bleed4": "out/library-mockup/tmp/bleed/image04.png", "bleed2": "out/library-mockup/tmp/bleed/image02.png", "lines2": "out/library-mockup/tmp/lines/image02.png",
}


def app_icons(marks: dict[str, str]) -> str:
    """The apps that a picture has annotations of, on its right border. marks: app -> what there is."""
    return '<span class="annotated">' + "".join(
        f'<img src="{APPS[a][0]}" alt="{APPS[a][1]}" title="{APPS[a][1]}: {text}">' for a, text in marks.items()) + "</span>"


def picture(name: str, text: str, marks: dict[str, str] | None = None, chosen: bool = False) -> str:
    return (f'<button type="button" class="picture{" picture--chosen" if chosen else ""}"><span class="picture__frame">'
            f'<img class="picture__image" src="img/{name}.jpg" alt="">{app_icons(marks or {})}</span>{text}</button>')


def node(own: str, children: list[str] | None = None, leaves: bool = False) -> str:
    if not children:
        return own
    if leaves:  # one arrow, then all of them side by side
        inner = f'<span class="project__arrow">→</span><div class="project__branches project__branches--leaves">{"".join(children)}</div>'
    else:
        inner = '<div class="project__branches">' + "".join(
            f'<div class="project__branch"><span class="project__arrow">→</span>{c}</div>' for c in children) + "</div>"
    return f'<div class="project__node">{own}{inner}</div>'


def project(name: str, facts: str, tree: str, star: bool = False, none: str = "") -> str:
    return f"""<article class="project">
  <header class="project__head"><button type="button" class="project__star{' project__star--on' if star else ''}" title="Star">{'★' if star else '☆'}</button>
    <span class="project__name">{name}</span><span class="project__facts">{facts}</span><button type="button" class="project__menu" title="Group, backup, remove">⋮</button></header>
  <div class="project__tree">{tree}{f'<span class="project__none">{none}</span>' if none else ''}</div>
</article>"""


def group(kind: str, title: str, n: int, text: str) -> str:
    return f'<h2 class="library__group library__group--{kind}">{title} · {n} <small>{text}</small></h2>'


def small(projects: str) -> str:
    return f'<div class="library__small">{projects}</div>'


def open_in(fits: str = "", last: str = "", texts: dict[str, str] | None = None) -> str:
    texts = {fits: "fits the JSON file"} if fits else texts or {}
    names = [n for n in APPS if n != last] + ([last] if last else [])
    if fits:
        names = [fits] + [n for n in names if n != fits]
    return '<div class="open-in">' + "".join(
        f'<a href="#" class="open-in__app{" open-in__app--fits" if n == fits else ""}"><img src="{APPS[n][0]}" width="26" height="26" alt="">'
        f'<span>{APPS[n][1]}{f"<small>{texts[n]}</small>" if n in texts else ""}</span></a>' for n in names) + "</div>"


def combo(label: str, value: str) -> str:
    text = f'<span class="combo-button__label">{label}</span> {value}' if label else value
    return f'<div class="combo-button"><button class="combo-button__main">{text}</button><button class="combo-button__toggle">▾</button></div>'


def page(main: str, side: str, status: str, dialog: str = "", more: str = "") -> str:
    """side: the details, empty: the panel is folded"""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Library (mockup)</title>
<link rel="stylesheet" href="ui/base.css"><link rel="stylesheet" href="ui/components.css"><link rel="stylesheet" href="library.css"></head>
<body class="app">
<header class="toolbar">
  <div class="toolbar__group"><div class="app-switcher"><button class="app-switcher__button"><img class="app-switcher__icon" src="icon.svg" width="26" height="26" alt=""><span>▾</span></button></div>
    <button class="toolbar__button toolbar__button--primary">Add…</button></div>
  <div class="toolbar__group">{combo('Show:', 'All')}{combo('Order:', 'Newest')}<input class="library__search" type="search" placeholder="Search" title="Names and notes; every word has to occur, upper and lower case and accents do not matter"></div>
  <div class="toolbar__group">{combo('Backup:', 'Save all')}</div>
  <div class="toolbar__group toolbar__group--end"><button class="toolbar__button toolbar__button--icon">?</button><button class="toolbar__button toolbar__button--icon">i</button></div>
</header>
<main class="app__main"><div class="library">{main}</div>
<aside class="side-panel{"" if side else " side-panel--collapsed"}"><div class="side-panel__tabs"><button class="side-panel__collapse"></button><div class="side-panel__tab-list"><button class="side-panel__tab side-panel__tab--active">Details</button></div></div>
<section class="side-panel__section">{side}</section></aside></main>
<footer class="status-bar"><span class="status-bar__text">{status}</span><span class="about-meta">v0.13.0</span></footer>
{f'<dialog class="dialog">{dialog}</dialog><script>document.querySelector("dialog").showModal(); document.querySelector(".open-in__app--fits, dialog .toolbar__button--primary, dialog .open-in__app").focus()</script>' if dialog else ''}
{more}
</body></html>"""


def rows(chosen: bool = False) -> str:
    return (
        group("new", "New", 2, "not opened yet")
        + small(project("SM9_EN_53.png", "", picture("scan", "original"), none="734 × 1024 px<br>added today 14:20")
                + project("foto10.jpg", "", picture("photo10", "original"), none="3072 × 4096 px<br>added today 14:20"))
        + group("progress", "In progress", 1, "opened or marked, nothing made yet")
        + small(project("image08.jpg", "", picture("photo8", "original", {"picker": "8 points"}), star=True, none="1200 × 1600 px<br>changed today 14:12<br>8 points in the corner picker"))
        + group("finished", "Finished", 2, "something was made from them")
        + project("image02.jpg", "1536 × 2048 px · changed today 14:10 · birthday present", node(
            picture("photo2", "original", {"picker": "8 points"}), [node(picture("card2", "straight", {"info": "2 corrections"}, chosen=chosen), [
                picture("bleed2", "3 mm bleed"), picture("lines2", "line art")], leaves=True)]), star=True)
        + project("image04.webp", "2 cards · changed yesterday", node(picture("photo4", "original", {"picker": "2 cards, 8 points each"}), [
            node(picture("card4", "card 1"), [picture("bleed4", "3 mm bleed")], leaves=True), picture("card5", "card 2")]))
    )


SIDE = f"""<div class="details"><img class="details__image" src="img/card2.jpg" alt="">
<h3 class="details__name">image02_card.png</h3>
<dl class="details__facts"><dt>Size</dt><dd>750 × 1048 px · 1.4 MB</dd><dt>Made from</dt><dd>image02.jpg</dd><dt>With</dt><dd>Corner picker, today 14:10</dd><dt>Settings</dt><dd>302 dpi, rounded corners</dd></dl>
<h4 class="details__heading">Open in</h4>{open_in(last='picker', texts={'picker': 'change its outline'})}
<h4 class="details__heading">Note</h4><textarea class="details__note" rows="2">For the birthday present, print twice</textarea>
<p class="details__saved"><span>Saved automatically</span><button class="toolbar__button" title="Put back: “For the birthday present” (click again to swap back)">↺ Previous note</button></p>
<h4 class="details__heading">File</h4><div class="details__actions"><button class="toolbar__button" title="Save image02_card.png as a file on this device (the library keeps it too)">Download picture</button><button class="toolbar__button" title="Remove this picture from the library. What was made from it stays. Can be undone.">Remove</button></div></div>"""
STATUS = "2 new, 1 in progress · 9 pictures, 31 MB of 12 GB"
# the ⋮ of a project, open
MENU = """<script>
const at = document.querySelectorAll('.project__menu')[3].getBoundingClientRect(), menu = document.createElement('div');
menu.className = 'combo-button__menu';
const entry = (label, text, on) => `<button class="combo-button__option${on ? ' combo-button__option--selected' : ''}"><span class="combo-button__option-label">${label}</span>${text ? `<span class="combo-button__option-text">${text}</span>` : ''}</button>`;
menu.innerHTML = '<div class="combo-button__heading">Group</div>' + entry('Automatic', 'now Finished, as something was made from it', true) + entry('New') + entry('In progress') + entry('Finished')
  + '<div class="combo-button__heading">Project</div>' + entry('Save a backup', 'the photo, its results, annotations and notes as one ZIP') + entry('Remove project', 'the photo and its 3 results; can be undone');
document.body.append(menu);
menu.style.left = `${at.right - menu.offsetWidth}px`; menu.style.top = `${Math.min(at.bottom + 2, innerHeight - menu.offsetHeight - 30)}px`;
</script>"""
EMPTY = """<div class="viewer__empty" style="position:static;height:100%"><p class="viewer__empty-title">Add, drop or paste pictures</p>
<p class="viewer__empty-text">The library keeps photos and scans in this browser, with everything you make from them, and opens them in the other apps. Nothing is uploaded. JSON files of the corner picker and card info are attached to the pictures that they belong to.</p>
<p class="viewer__empty-text library__address">The library belongs to this address (127.0.0.1:8765). Used another one before? Save a backup there and load it here.</p></div>"""


def arrival_one() -> str:
    return f"""<div class="arrival"><h2 class="dialog__title">Open image02.jpg</h2>
<div class="arrival__top"><img src="img/photo2.jpg" alt=""><div class="arrival__facts"><p>1536 × 2048 px · 0.9 MB</p><p class="arrival__fits">With image02_corners.json: 8 points</p></div></div>
{open_in(fits='picker')}<div class="arrival__buttons"><button class="toolbar__button">Cancel</button><button class="toolbar__button">Add to library</button></div></div>"""


def arrival_flat() -> str:
    return f"""<div class="arrival"><h2 class="dialog__title">Open SM9_EN_53.png</h2>
<div class="arrival__top"><img src="img/scan.jpg" alt=""><div class="arrival__facts"><p>734 × 1024 px · 1.5 MB</p><p class="arrival__hint">Already has the shape of a card, so it probably needs no straightening.</p></div></div>
{open_in(last='picker')}<div class="arrival__buttons"><button class="toolbar__button">Cancel</button><button class="toolbar__button">Add to library</button></div></div>"""


def arrival_many() -> str:
    fits = {"photo2": ["picker"], "photo8": ["picker"], "photo10": [], "photo4": ["picker"], "scan": ["picker", "info"]}
    images = "".join(
        f'<span class="arrival__picture"><img class="arrival__image" src="img/{n}.jpg" alt="">{app_icons(dict.fromkeys(apps, "annotations attached"))}</span>' for n, apps in fits.items())
    return f"""<div class="arrival"><h2 class="dialog__title">Add 5 pictures to the library?</h2><div class="arrival__pictures">{images}</div>
<div class="arrival__facts"><p>14 MB together</p><p class="arrival__fits">2 JSON files with annotations for 4 of them are attached.</p></div>
<div class="arrival__buttons"><button class="toolbar__button">Cancel</button><button class="toolbar__button toolbar__button--primary">Add to library</button></div></div>"""


# The real picker (without a backend) with the new menu before Save, open
CONTINUE_JS = """(kept) => {
  document.querySelectorAll('.mock').forEach((x) => x.remove());
  const save = document.querySelector('[data-combo="export"]').closest('.toolbar__group');
  const g = document.createElement('div');
  g.className = 'mock combo-button combo-button--open';
  g.innerHTML = '<button class="combo-button__main" style="padding-right:8px">Continue in <span class="combo-button__label">▾</span></button>';
  save.prepend(g);
  const entry = (icon, label, text) => `<a class="combo-button__option"><img class="app-switcher__icon" src="${icon}" width="30" height="30"><span class="combo-button__option-label">${label}</span><span class="combo-button__option-text">${text}</span></a>`;
  const menu = document.createElement('div');
  menu.className = 'mock combo-button__menu';
  menu.dataset.combo = 'apps';
  menu.innerHTML = '<div class="combo-button__note">The straightened card</div>' + entry('favicon-bleed.svg', 'Print bleed', 'Add a margin for printing and cutting') + entry('favicon-lineart.svg', 'Line art', 'Turn a card into a drawing to colour in')
    + entry('favicon-info.svg', 'Card info', 'See what a card shows, and where') + (kept ? entry('/mock/icon.svg', 'Library', 'Update the card there and choose the next picture') + entry('/mock/icon.svg', 'Only update in library', 'Kept today 14:10, changed since') + entry('/mock/icon.svg', 'Only keep as a second version', 'The card of 14:10 stays too')
      : entry('/mock/icon.svg', 'Library', 'Keep it there and choose the next picture') + entry('/mock/icon.svg', 'Only keep in library', 'And stay here'));
  document.body.append(menu);
  const r = g.getBoundingClientRect();
  menu.style.left = `${Math.min(r.left, innerWidth - menu.offsetWidth - 8)}px`; menu.style.top = `${r.bottom + 4}px`;
}"""


# The real home screen with the library in the free place beside the fourth app: a photo with two cards, its cards, and
# what was made from them. Wide from left to right, on a phone from top to bottom.
HOME_JS = """(fifth) => {
  const style = document.createElement('style');
  style.textContent = `/* the last tile fills its row */ .home-library:nth-child(3n+2) { grid-column: span 2; } .home-library:nth-child(3n+1) { grid-column: span 3; }
    .home-library .app-card__picture { padding-inline: 10px; } .home-library__tree { height: 170px; max-width: 100%; } .home-library__tree--phone { display: none; }
    .home-library__lines { fill: none; stroke: var(--color-muted); stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
    .home-library__second { --card-border: #6cb6e8; --card-sky: #ffe3a3; --card-figure: #e0705a; }
    .home-library__groups { display: flex; gap: 16px; } .home-library__groups b { font-weight: 600; } .home-library__groups i { display: inline-block; width: 9px; height: 9px; margin-right: 6px; border-radius: 50%; }
    @media (max-width: 800px) { .home-library.home-library { grid-column: auto; } .home-library .app-card__picture { padding: 0; } .home-library__tree { display: none; height: auto; width: 126px; } .home-library__tree--phone { display: block; } }`;
  document.head.append(style);
  // the example card in a second colour: its fills become properties
  for (const id of ['home-card', 'home-bleed']) for (const el of document.querySelectorAll(`#${id} [fill]`)) {
    const name = { '#f2c84b': '--card-border', '#6cb6e8': '--card-sky', '#7b5bb5': '--card-figure' }[el.getAttribute('fill')];
    if (name) el.style.fill = `var(${name}, ${el.getAttribute('fill')})`;
  }
  // x, y: the centre; h: the height of the card
  const card = (id, x, y, h, turn = 0, second = false) => `<g transform="translate(${x} ${y}) rotate(${turn}) scale(${h / 88}) translate(-31.5 -44)"${second ? ' class="home-library__second"' : ''}><use href="#${id}"/></g>`;
  const photo = (x, y, k) => `<g transform="translate(${x} ${y}) scale(${k})"><rect x="-48" y="-38" width="96" height="76" rx="4" fill="#6b5a48"/>${card('home-card', -22, -1, 56, -9)}${card('home-card', 23, 2, 56, 7, true)}</g>`;
  const wide = `<svg class="home-library__tree" viewBox="8 0 362 170"><path class="home-library__lines" d="M116 85H132M132 85V43H148M144 39l4 4-4 4M132 85V127H148M144 123l4 4-4 4M214 43H238M234 39l4 4-4 4M214 127H238M234 123l4 4-4 4"/>
    ${photo(62, 85, 1.05)}${card('home-card', 181, 43, 72)}${card('home-card', 181, 127, 72, 0, true)}${card('home-bleed', 273, 43, 68)}${card('home-lines', 341, 43, 72)}${card('home-info', 273, 127, 72, 0, true)}</svg>`;
  const phone = `<svg class="home-library__tree home-library__tree--phone" viewBox="0 0 126 160"><path class="home-library__lines" d="M63 56V64M34 72V64H92V72M31 69l3 3 3-3M89 69l3 3 3-3M34 114V120M31 117l3 3 3-3M92 114V120M89 117l3 3 3-3"/>
    ${photo(63, 28, .72)}${card('home-card', 34, 93, 38)}${card('home-card', 92, 93, 38, 0, true)}${card('home-bleed', 19, 140, 35)}${card('home-lines', 49, 140, 37)}${card('home-info', 92, 140, 37, 0, true)}</svg>`;
  if (fifth) { // what if there is another app?
    const more = document.querySelector('.app-card').cloneNode(true);
    more.querySelector('.app-card__name').lastChild.textContent = 'Another app';
    document.querySelector('.home__apps').append(more);
  }
  const el = document.createElement('a');
  el.className = 'app-card home-library';
  el.innerHTML = `<span class="app-card__picture">${wide}${phone}</span>
    <span class="app-card__text"><strong class="app-card__name"><img class="app-card__icon" src="/mock/icon.svg" width="28" height="28">Library</strong>
      <span>Keep photos in this browser with everything you make from them, and open them in the apps.</span>
      <small class="app-card__needs home-library__groups"><span><i style="background:var(--color-accent)"></i><b>2</b> new</span><span><i style="background:var(--color-warn)"></i><b>1</b> in progress</span></small></span>`;
  document.querySelector('.home__apps').append(el);
}"""
SWITCHER_JS = """() => {
  document.querySelector('.app-switcher__button').click();
  const home = document.querySelector('.combo-button__menu[data-combo="apps"] [data-value="home"]'), el = home.cloneNode(true);
  el.querySelector('.app-switcher__icon').outerHTML = '<img class="app-switcher__icon" src="/mock/icon.svg" width="26" height="26">';
  el.querySelector('.combo-button__option-label').textContent = 'Library';
  el.querySelector('.combo-button__option-text').textContent = '2 new, 1 in progress';
  home.before(el);
}"""


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:  # /mock/… the mockups, else the web apps
        self.directory = str(OUT.parent if path.startswith("/mock/") else WEB if (WEB / path.split("?")[0].lstrip("/")).exists() else WEB / "public")
        return super().translate_path(path.replace("/mock/", "/library-mockup/", 1))

    def log_message(self, *_: object) -> None: ...


def main() -> None:
    # 1. Files beside the pages, so that they also open without a server
    (OUT / "img").mkdir(parents=True, exist_ok=True)
    shutil.copytree(WEB / "ui", OUT / "ui", dirs_exist_ok=True)
    for f in (HERE / "library.css", HERE / "icon.svg", *(WEB / "public" / icon for icon, _ in APPS.values())):
        shutil.copy(f, OUT)
    for name, path in PICTURES.items():
        img = cv2.imread(str(ROOT / path))
        k = 480 / max(img.shape[:2])
        cv2.imwrite(str(OUT / "img" / f"{name}.jpg"), cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA))

    # 2. The pages
    pages = {
        "library": page(rows(), "", STATUS),
        "library-details": page(rows(chosen=True), SIDE, STATUS),
        "library-menu": page(rows(), "", STATUS, more=MENU),
        "empty": page(EMPTY, "", "No pictures yet"),
        "share-one-with-json": page(rows(), "", STATUS, arrival_one()),
        "share-one-card-shaped": page(rows(), "", STATUS, arrival_flat()),
        "share-several": page(rows(), "", STATUS, arrival_many()),
    }
    for name, html in pages.items():
        (OUT / f"{name}.html").write_text(html, encoding="utf-8")

    # 3. Pictures of them
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for size, w, h in (("wide", 1280, 800), ("phone", 390, 844)):
            tab = browser.new_page(viewport={"width": w, "height": h})
            for name in pages:
                tab.goto(f"{base}/mock/{name}.html")
                tab.screenshot(path=OUT / f"{name}-{size}.png")
                if name == "library":  # below the visible part: a photo with two cards
                    tab.locator(".project").last.screenshot(path=OUT / f"library-two-cards-{size}.png")
            tab.goto(f"{base}/index.html")
            tab.evaluate(HOME_JS)
            tab.wait_for_timeout(200)
            tab.screenshot(path=OUT / f"home-{size}.png", full_page=True)
        for w in (1280, 820):
            tab = browser.new_page(viewport={"width": w, "height": 800})
            tab.goto(f"{base}/index.html")
            tab.evaluate(HOME_JS, True)
            tab.wait_for_timeout(200)
            tab.screenshot(path=OUT / f"home-five-apps-{w}.png", full_page=True)
        # the icon beside the others, in the sizes in which it is used (four times enlarged)
        icons = [*(icon for icon, _ in APPS.values()), "icon.svg"]
        tab = browser.new_page(viewport={"width": 260, "height": 110}, device_scale_factor=4)
        tab.goto(f"{base}/mock/library.html")
        tab.set_content('<body style="margin:0;padding:8px;background:#212329">' + "".join(
            '<div style="display:flex;gap:10px;margin-bottom:8px;align-items:center">' + "".join(f'<img src="{base}/mock/{i}" width="{px}" height="{px}">' for i in icons) + "</div>" for px in (30, 20, 16)))
        tab.wait_for_timeout(200)
        tab.screenshot(path=OUT / "icons.png")
        tab = browser.new_page(viewport={"width": 1280, "height": 800})
        tab.goto(f"{base}/picker.html")
        tab.wait_for_function("() => !!(window.CS && CS.app)")
        tab.set_input_files('[data-role="file"]', ROOT / PICTURES["photo2"])
        tab.wait_for_function("() => !!CS.app.store.getState().image")
        tab.evaluate("""() => CS.app.store.dispatch({ type: 'adoptQuad', detected: false, quad: [[430, 420], [1130, 420], [1130, 1400], [430, 1400]].map(([x, y]) => ({ x, y })) })""")
        tab.evaluate(SWITCHER_JS)
        tab.wait_for_timeout(200)
        tab.screenshot(path=OUT / "app-switcher.png", clip={"x": 0, "y": 0, "width": 480, "height": 440})
        tab.keyboard.press("Escape")
        for name, kept in (("picker-continue-in", False), ("picker-continue-in-kept", True)):
            tab.evaluate(CONTINUE_JS, kept)
            tab.wait_for_timeout(300)
            tab.screenshot(path=OUT / f"{name}.png")
        browser.close()
    server.shutdown()
    print(f"wrote   {OUT}")


if __name__ == "__main__":
    main()
