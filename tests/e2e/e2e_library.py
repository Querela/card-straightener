"""End-to-end check of the library page (src/web/library.html, on a static server) in headless Chromium.

Not part of the pytest suite (needs a browser). Uses pictures made here. Checks: adding (several, the same again, no
picture, a full storage), groups, star, search and order, notes with their previous text, details, the menu of a project,
removing and undo, results of a project, a second tab, a reload, the phone layout, and the home screen and the app
switcher, which say what is waiting. Then the way through the apps: a photo with two cards is opened from the library in
the corner picker, and goes on with Continue in. Shared files and JSON: the dialogs, and which app loads what. The backup: saved, read by Python, loaded in another browser. Tags: given to projects and pictures, in the search and order, their window; line art and card info need a backend and are checked in their scripts. The rules behind it are tested in tests/web/library.test.js.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_library.py [--shots DIR] [--sections page handover sharing ...]
              E2E_WEB_ROOT=dist/web uv run --group e2e tests/e2e/e2e_library.py   # the build (npm run build)
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw
from page_clock import follow_page
from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
from static_server import StaticServer

NOT_HERE = ("/about.json", "/api/ping", "/offline.json", "/palettes.json")  # the pages ask for them; a static copy of the source has none
READY = "() => !!(window.CS && CS.libraryApp && CS.libraryApp.ready)"

# one picture is marked, and it is the chosen one, which Del removes
CHOSEN = "() => { const m = [...document.querySelectorAll('.picture--chosen')]; return m.length === 1 && m[0].dataset.value === CS.libraryApp.chosen; }"

SECTIONS = ("page", "structure", "handover", "settings", "sharing", "backup", "tags", "none", "full")
results: dict[str, bool] = {}
errors: list[str] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail != "" and not ok else ""), flush=True)


def until(page, condition: str, arg=None) -> bool:
    """Whether a condition on the page becomes true."""
    try:
        page.wait_for_function(condition, arg=arg, timeout=5000)
        return True
    except PlaywrightTimeout:
        return False


def picture(name: str, size: tuple[int, int], colour: str) -> dict:
    img = Image.new("RGB", size, "#6b5a48")
    w, h = size
    ImageDraw.Draw(img).rectangle((w * 0.2, h * 0.15, w * 0.8, h * 0.85), fill=colour)
    out = io.BytesIO()
    img.save(out, "PNG")
    return {"name": name, "mimeType": "image/png", "buffer": out.getvalue()}


PHOTO, SCAN, OTHER = picture("IMG_10.png", (600, 800), "#f2c84b"), picture("scan <1>.png", (630, 880), "#7aa2ff"), picture("IMG_9.png", (800, 600), "#81c784")


def open_page(context, url: str, path: str = "library.html"):
    page = context.new_page()
    follow_page(page)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and not any(n in m.location.get("url", "") for n in NOT_HERE) else None)
    # messages go by themselves: keep what they said
    page.add_init_script("""window.said = []; new MutationObserver((l) => l.forEach((m) => m.target.dataset?.role === 'toasts' && m.addedNodes.forEach((n) => said.push(n.textContent))))
      .observe(document, { childList: true, subtree: true });""")
    page.goto(url + path)
    if path == "library.html":
        page.wait_for_function(READY)
    return page


def said(page, text: str) -> bool:
    return until(page, "(t) => said.some((s) => s.includes(t))", text)


def add(page, *files: dict) -> None:
    """Add pictures and wait for them."""
    page.evaluate("() => { said.length = 0; }")
    page.locator('[data-role="file"]').set_input_files(list(files))
    page.wait_for_function("() => said.length > 0 && CS.libraryApp.ready")


def names(page) -> list[str]:
    """The projects as they are shown, with their groups."""
    return page.evaluate("() => [...document.querySelectorAll('.library__group, .project__name')].map((e) => (e.matches('h2') ? '# ' + e.firstChild.textContent.trim() : e.textContent))")


def shown(page, expected: list[str]) -> bool:
    return until(page, """(x) => JSON.stringify([...document.querySelectorAll('.library__group, .project__name')]
      .map((e) => (e.matches('h2') ? '# ' + e.firstChild.textContent.trim() : e.textContent))) === JSON.stringify(x)""", expected)


def project(page, name: str):
    return page.locator(".project", has=page.locator(".project__name", has_text=name))


def choose(page, combo: str, value: str) -> None:
    page.locator(f'.combo-button[data-combo="{combo}"] [data-role="toggle"]').click()
    page.locator(f'.combo-button__menu[data-combo="{combo}"] [data-value="{value}"]').click()


def in_menu(page, name: str, value: str) -> None:
    """An entry of the ⋮ of a project."""
    project(page, name).locator(".project__menu").click()
    page.locator(f'.combo-button__menu[data-combo="project"] [data-value="{value}"]').click()


def shot(page, args, name: str) -> None:
    if args.shots:
        page.screenshot(path=str(args.shots / f"library-{name}.png"))


def dropping(context, url: str) -> None:
    """Files dragged from the desktop, as the browser itself reports them. Leaves the library as it was."""
    page = open_page(context, url)
    cdp = context.new_cdp_session(page)
    before = len(names(page))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "dropped.png"
        path.write_bytes(picture("", (300, 400), "#ff6b6b")["buffer"])

        def drag(selector: str, *kinds: str) -> None:
            box = page.locator(selector).bounding_box()
            for kind in kinds:
                cdp.send("Input.dispatchDragEvent", {"type": kind, "x": box["x"] + box["width"] / 2, "y": box["y"] + box["height"] / 2,
                                                     "data": {"items": [], "files": [str(path)], "dragOperationsMask": 1}})

        page.evaluate("() => { window.stopped = []; for (const t of ['dragover', 'drop']) addEventListener(t, (e) => stopped.push(e.defaultPrevented)); }")
        drag(".toolbar", "dragEnter", "dragOver")
        check("drop: beside the area the browser does not open the file", page.evaluate("stopped.length > 0 && stopped.every(Boolean)") and page.locator(".viewer--drop").count() == 0)
        drag(".library", "dragEnter", "dragOver", "dragOver")  # as the mouse goes on moving
        check("drop: the area is marked", until(page, "() => document.querySelectorAll('.app__main.viewer--drop').length === 1"))
        drag(".library", "drop")
        check("drop: the picture is added", said(page, "Added 1 picture") and until(page, "(n) => document.querySelectorAll('.project').length === n", before), page.evaluate("said"))
    in_menu(page, "dropped", "remove")
    until(page, "(n) => document.querySelectorAll('.project').length === n", before - 1)
    page.close()


def main_page(context, url: str, args) -> None:
    # 1. Before there is a library
    home = open_page(context, url, "index.html")
    home.wait_for_load_state("networkidle")
    tile = home.locator('[data-role="library"]')
    check("home: says what the library is for, and makes none", "Starts with" in tile.inner_text() and home.evaluate("async () => (await indexedDB.databases()).length") == 0)
    page = open_page(context, url)
    check("empty: says what to do, and to which address it belongs", page.locator('[data-role="empty"]').inner_text().startswith("Add, drop or paste") and "127.0.0.1" in page.locator(".library__address").inner_text())
    check("the details are folded at the start", page.locator(".side-panel--collapsed").count() == 1)
    shot(page, args, "empty")

    # 2. Adding
    add(page, PHOTO, SCAN, {"name": "text.png", "mimeType": "image/png", "buffer": b"no picture"})
    check("add: two pictures, and what is none is named", said(page, "Added 2 pictures") and said(page, "text.png"), page.evaluate("said"))
    check("add: both are new, the last one first", shown(page, ["# New · 2", "scan <1>.png", "IMG_10.png"]), names(page))
    check("add: previews with the shape of the picture", page.evaluate("""async () => { const i = [...document.querySelectorAll('.picture__image')]; await Promise.all(i.map((x) => x.decode()));
      return i.every((x) => Math.abs(x.clientWidth / x.clientHeight - x.naturalWidth / x.naturalHeight) < 0.03); }"""))
    add(page, {**PHOTO, "name": "copy.png"})
    check("add: the same file under another name is not added again", said(page, "already in the library") and len(names(page)) == 3, page.evaluate("said"))

    dropping(context, url)

    # 3. Details: a click opens them, a second one closes them
    photo = project(page, "IMG_10.png").locator(".picture")
    photo.click()
    details = page.locator(".details")
    check("details: open with a click, with the facts", details.is_visible() and "600 × 800 px" in details.inner_text() and "today" in details.inner_text(), details.inner_text())
    photo.click()
    check("details: a second click closes them", page.locator(".side-panel--collapsed").count() == 1 and page.locator(".picture--chosen").count() == 0)
    photo.click()

    # 4. Notes
    note, previous = page.locator('[data-role="note"]'), page.locator('[data-role="previous"]')
    stored = "(t) => CS.libraryApp.projects.some((p) => p.head.note === t)"
    note.click()
    page.keyboard.type("Pokémon")
    check("note: saved by itself while it is written", until(page, stored, "Pokémon"))
    page.keyboard.type(" for Ash")
    check("note: a pause is no new change", until(page, stored, "Pokémon for Ash") and previous.is_hidden())
    page.keyboard.press("Tab")
    note.fill("print twice")
    page.locator(".details__name").click()  # leaves the field
    check("note: saved when the field is left", until(page, stored, "print twice"))
    previous.wait_for(state="visible")
    check("previous note: says what it brings back", "Pokémon for Ash" in previous.get_attribute("title"))
    previous.click()
    check("previous note: back", until(page, stored, "Pokémon for Ash") and until(page, "() => document.querySelector('.details__note').value === 'Pokémon for Ash'"))
    previous.click()
    check("previous note: a second click swaps back", until(page, stored, "print twice"))
    previous.click()
    until(page, stored, "Pokémon for Ash")
    note.click()
    page.keyboard.type("x")
    page.keyboard.press("Backspace")
    page.keyboard.press("Tab")
    page.wait_for_timeout(100)
    check("note: a visit without a change keeps the previous one", page.evaluate("() => CS.libraryApp.projects.find((p) => p.head.note)?.head.previousNote") == "print twice")

    # 5. Search and order
    page.keyboard.press("Escape")
    page.evaluate("() => document.activeElement.blur()")
    page.keyboard.press("/")
    page.keyboard.type("ash POKEMON img")
    check("search: every word, without case and accents", shown(page, ["# New · 1", "IMG_10.png"]) and until(page, "() => document.querySelector('[data-role=\"status\"]').textContent.includes('1 of 2 projects')"), names(page))
    page.locator('[data-role="search"]').fill("nothing like this")
    check("search: nothing found", "Nothing found" in page.locator('[data-role="empty"]').inner_text())
    add(page, OTHER)
    check("add: a new picture is not hidden by the search", shown(page, ["# New · 3", "IMG_9.png", "scan <1>.png", "IMG_10.png"]), names(page))
    choose(page, "order", "oldest")
    check("order: the oldest first", shown(page, ["# New · 3", "IMG_10.png", "scan <1>.png", "IMG_9.png"]), names(page))
    choose(page, "order", "name-reversed")
    check("order: by name, backwards", shown(page, ["# New · 3", "scan <1>.png", "IMG_10.png", "IMG_9.png"]), names(page))
    page.locator('.combo-button[data-combo="order"] [data-role="toggle"]').click()
    shot(page, args, "order")
    page.keyboard.press("Escape")
    choose(page, "order", "name")
    check("order: by name, numbers as numbers", shown(page, ["# New · 3", "IMG_9.png", "IMG_10.png", "scan <1>.png"]), names(page))

    # 6. Star, and the menu of a project
    project(page, "scan").locator(".project__star").click()
    check("star: is on", until(page, "() => document.querySelectorAll('.project__star--on').length === 1"))
    choose(page, "groups", "starred")
    check("show: only the starred ones", shown(page, ["# New · 1", "scan <1>.png"]), names(page))
    choose(page, "groups", "all")
    in_menu(page, "scan", "group:finished")
    check("menu: puts it into another group", shown(page, ["# New · 2", "IMG_9.png", "IMG_10.png", "# Finished · 1", "scan <1>.png"]), names(page))
    in_menu(page, "scan", "group:")
    check("menu: back to automatic", shown(page, ["# New · 3", "IMG_9.png", "IMG_10.png", "scan <1>.png"]), names(page))
    in_menu(page, "IMG_9", "remove")
    check("remove a project", shown(page, ["# New · 2", "IMG_10.png", "scan <1>.png"]), names(page))
    page.locator(".toast__button", has_text="Undo").click()
    check("undo brings it back", shown(page, ["# New · 3", "IMG_9.png", "IMG_10.png", "scan <1>.png"]), names(page))

    # 7. What the apps have saved, and results (the apps store them from phase 4 on; here through the page's own functions)
    page.evaluate("""async () => {
      const { library, projects } = CS.libraryApp, by = (n) => projects.find((p) => p.head.name.startsWith(n)).id;
      localStorage.setItem(`cs-picker:${by('IMG_9')}`, JSON.stringify({ points: { top: [[1, 1], [2, 1]] }, savedAt: new Date().toISOString() }));
      const make = async (w, h, colour, name) => { const c = Object.assign(document.createElement('canvas'), { width: w, height: h }), x = c.getContext('2d'); x.fillStyle = colour; x.fillRect(0, 0, w, h);
        return new File([await new Promise((r) => c.toBlob(r))], name, { type: 'image/png' }); };
      const quad = (x) => ({ quad: [[x, 0], [x + 63, 0], [x + 63, 88], [x, 88]] });
      const photo = await library.file(by('IMG_10')), one = await make(630, 880, '#f2c84b', 'one.png'), two = await make(630, 881, '#7aa2ff', 'two.png');
      await library.keep({ source: photo, file: one, made: { app: 'picker', key: '1', record: quad(0), about: '302 dpi, rounded corners' } });
      await library.keep({ source: photo, file: two, made: { app: 'picker', key: '1', record: quad(100) } });
      await library.keep({ source: one, file: await make(690, 940, '#f2c84b', 'wide.png'), made: { app: 'bleed', key: '1', label: '3 mm bleed' } });
      await library.keep({ source: one, file: await make(630, 880, '#ffffff', 'lines.png'), made: { app: 'lineart', key: '1' } });
    }""")
    check("groups follow from the work", shown(page, ["# New · 1", "scan <1>.png", "# In progress · 1", "IMG_9.png", "# Finished · 1", "IMG_10.png"]), names(page))
    check("the picture shows the app that has points for it", page.locator('.annotated img[title="Corner picker: 2 points"]').count() == 1)
    tree = project(page, "IMG_10")
    check("tree: the photo, its two cards, and what was made from them", tree.locator(".picture").all_inner_texts() == ["original", "card 1", "3 mm bleed", "line art", "card 2"], tree.locator(".picture").all_inner_texts())
    tree.locator(".picture").nth(1).click()
    text = details.inner_text()
    check("details of a result: from what, with what", "IMG_10.png" in text and "Corner picker" in text and "302 dpi, rounded corners" in text, text)
    shot(page, args, "details")
    with page.expect_download() as dl:
        page.locator('[data-action="download"]').click()
    check("download: the file under its name", dl.value.suggested_filename == "one.png" and Image.open(dl.value.path()).size == (630, 880))
    page.locator('[data-action="remove"]').click()
    left = "(n) => [...document.querySelectorAll('.project')].find((p) => p.textContent.includes('IMG_10')).querySelectorAll('.picture').length === n"
    check("remove one picture: what was made from it stays", until(page, left, 4) and said(page, "what was made from it stays"))
    page.locator(".toast__button", has_text="Undo").last.click()
    check("undo: complete again", until(page, left, 5))
    tree.locator(".picture").last.click()
    note.fill("abc")
    note.press("Backspace")
    note.press("Delete")
    page.wait_for_timeout(100)
    check("Del in the note belongs to the text", page.evaluate(left, 5) and note.input_value() == "ab")
    note.fill("")
    # View: only the originals; a single project can be unfolded
    line_art = tree.locator(".picture").nth(3)
    line_art.click()
    choose(page, "layout", "originals")
    check("originals: one picture per project, and in words what was made", until(page, "() => document.querySelectorAll('.picture').length === 3")
          and all(t in tree.inner_text() for t in ("2 cards", "bleed", "line art")), tree.inner_text())
    check("originals: the hidden choice moves to the original", tree.locator(".picture--chosen").count() == 1 and "made from" not in details.inner_text().lower(), details.inner_text())
    room = tree.locator(".picture--chosen").evaluate("(el) => { const a = el.getBoundingClientRect(), b = el.querySelector('.picture__image').getBoundingClientRect(); return [a.right - b.right, b.top - a.top]; }")
    check("originals: the border of the chosen one is around the whole stack", min(room) > 12, room)
    shot(page, args, "originals")
    tree.locator(".project__fold").click()
    check("originals: one project unfolded, the focus stays", until(page, left, 5) and page.evaluate("() => document.activeElement.className") == "project__fold")
    shot(page, args, "originals-one-open")
    # The arrow is in the area that is drawn only after a mouse click, so the choice must not depend on what is drawn already
    check("originals: the chosen one stays marked when its project is unfolded", page.evaluate(CHOSEN))
    tree.locator(".picture").nth(3).click()
    tree.locator(".project__fold").click()
    check("originals: folded with the mouse, the choice moves from the hidden picture to the original", until(page, left, 1) and page.evaluate(CHOSEN), page.evaluate("() => CS.libraryApp.chosen"))
    tree.locator(".project__fold").click()
    until(page, left, 5)
    page.reload()
    page.wait_for_function(READY)
    check("originals: kept for the next visit", until(page, left, 1))
    page.keyboard.press("v")
    check("V: back to the steps", until(page, left, 5))
    line_art.click()
    page.keyboard.press("Delete")
    check("Del removes the chosen picture", until(page, left, 4))
    page.keyboard.press("Delete")
    page.wait_for_timeout(100)
    check("Del again: nothing is chosen, nothing is removed", page.evaluate(left, 4))
    page.locator(".toast__button", has_text="Undo").last.click()
    check("Del: undone like the button", until(page, left, 5))

    # 8. Another tab, the home screen, a reload
    other = open_page(context, url)
    project(other, "scan").locator(".project__star").click()
    check("a change in another tab is shown here", until(page, "() => document.querySelectorAll('.project__star--on').length === 0"))
    other.close()
    home.reload()
    waiting = "1 new, 1 in progress"
    check("home: says what is waiting", until(home, "(t) => document.querySelectorAll('.home-library__group').length === 2 && [...document.querySelectorAll('.home-library__group')].map((e) => e.textContent).join(', ') === t", waiting), tile.inner_text())
    home.close()
    page.reload()
    page.wait_for_function(READY)
    check("everything is there after a reload, also the order", shown(page, ["# New · 1", "scan <1>.png", "# In progress · 1", "IMG_9.png", "# Finished · 1", "IMG_10.png"]), names(page))
    page.locator(".app-switcher__button").click()
    entry = page.locator('.combo-button__menu[data-combo="apps"] [data-value="library"]')
    check("app switcher: the library is marked and says what is waiting", entry.get_attribute("aria-current") == "page"
          and until(page, "(t) => document.querySelector('.combo-button__menu[data-combo=\"apps\"] [data-value=\"library\"]').textContent.includes(t)", waiting), entry.inner_text())
    page.keyboard.press("Escape")

    # 9. Keys, help, sizes
    page.evaluate("() => document.activeElement.blur()")
    page.keyboard.press("p")
    check("P opens the panel, which says what to do", page.locator('[data-role="none"]').is_visible())
    page.keyboard.press("p")
    page.keyboard.press("Alt")
    keys = page.locator(".key-hints__key").all_inner_texts()
    check("Alt shows the keys", {"Ctrl+O", "S", "V", "O", "/", "B", "?", "P"} <= set(keys), keys)
    page.keyboard.press("Escape")
    page.keyboard.press("?")
    check("help", "Previous note" in page.locator("dialog[open]").inner_text())
    shot(page, args, "help")
    page.keyboard.press("Escape")
    shot(page, args, "wide")
    fits = "() => { const e = document.documentElement, b = document.querySelector('.toolbar'); return [e.scrollWidth <= innerWidth && e.scrollHeight <= innerHeight, b.scrollWidth <= b.clientWidth]; }"
    check("1280 px: the page does not scroll, the toolbar fits", page.evaluate(fits) == [True, True], page.evaluate(fits))
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator(".picture").first.click()
    panel, rows = page.locator(".side-panel").bounding_box(), page.locator(".library").bounding_box()
    check("phone: the details are below the rows, and the page does not scroll", panel["y"] >= rows["y"] + rows["height"] - 1 and page.evaluate(fits)[0], (panel, rows))
    shot(page, args, "phone")
    page.close()


# How far the pictures of a row are from standing on one line: for each row the lower edges and the first lines of text below
UNEVEN = """() => [...document.querySelectorAll('.project__tree')].flatMap((tree) => {
  const rows = [...tree.querySelectorAll('.project__node, .project__branches--leaves')].map((n) => [...n.children].flatMap((c) => c.matches('.project__branches:not(.project__branches--leaves)') ? [c.firstElementChild.lastElementChild] : [c]))
    .map((list) => list.filter((e) => !e.matches('.project__arrow')).map((e) => e.matches('.picture') ? e : e.querySelector('.picture')));
  return [...rows, [...tree.children].filter((e) => e.matches('.picture, .versions, .project__node')).map((e) => e.matches('.picture') ? e : e.querySelector('.picture'))].filter((r) => r.length > 1);
}).map((row) => { const at = row.map((e) => e.querySelector('.picture__image').getBoundingClientRect().bottom); return Math.max(...at) - Math.min(...at); })"""
ASIDE = "() => [...document.querySelectorAll('.project')].find((p) => p.textContent.includes('photo.png')).querySelectorAll('.picture--aside').length"


def structure(browser, url: str, args) -> None:
    """How a project with several branches looks, and what happens to them when a picture is removed and comes back."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = open_page(context, url)
    add(page, picture("photo.png", (800, 600), "#6d5a4a"), picture("other.png", (600, 800), "#345"))
    page.evaluate("""async () => {
      const { library } = CS.libraryApp, items = await library.items(), photo = await library.file(items.find((i) => i.name === 'photo.png').id);
      const make = async (colour, name, lines) => { const c = Object.assign(document.createElement('canvas'), { width: 630, height: 880 }), x = c.getContext('2d');
        x.fillStyle = lines ? '#fff' : '#f2d04b'; x.fillRect(0, 0, 630, 880); x.fillStyle = lines ? '#fff' : colour; x.fillRect(35, 35, 560, 810); x.strokeStyle = lines ? '#222' : '#fff'; x.lineWidth = 12;
        for (let i = 0; i < 5; i++) { x.beginPath(); x.arc(315 + 40 * i * (name.length % 3 - 1), 250 + 90 * i, 60 + 25 * i, 0, 7); x.stroke(); }
        x.strokeText(name, 60, 800); // no two are the same file
        return new File([await new Promise((r) => c.toBlob(r))], name, { type: 'image/png' }); };
      const quad = (x, y = 0) => ({ quad: [[x, y], [x + 63, y], [x + 63, y + 88], [x, y + 88]] });
      const card = async (x, n, colour, more = {}) => { const file = await make(colour, `card${x}-v${n}.png`); await library.keep({ source: photo, file, made: { app: 'picker', key: String(n), record: quad(x, n) }, version: true, ...more }); return file; };
      const from = (source, file, app, more = {}) => library.keep({ source, file, made: { app, key: '1', ...more } });
      const v1 = await card(0, 1, '#28c'), v2 = await card(0, 2, '#29d');
      await from(v1, await make('', 'lines v1.png', true), 'lineart');
      const wide = await make('#29d', 'wide.png');
      await from(v2, wide, 'bleed', { label: '0.125 in bleed' });
      await from(wide, await make('', 'lines v2.png', true), 'lineart');
      for (let n = 1; n <= 3; n++) await card(100, n, '#c43');
      await from(await library.file((await library.items()).find((i) => i.name === 'card100-v3.png').id), await make('', 'lines 2.png', true), 'lineart');
      for (let n = 1; n <= 6; n++) await card(200, n, '#8ab');
      await card(300, 1, '#537');
    }""")
    row = project(page, "photo.png")
    texts = lambda: [t.split("\n")[0] for t in row.locator(".picture").all_inner_texts()]  # noqa: E731
    count_is = "(n) => [...document.querySelectorAll('.project')].find((p) => p.textContent.includes('photo.png') || p.textContent.includes('card')).querySelectorAll('.picture').length === n"
    whole = ["original", "card 1", "0.125 in bleed", "line art", "card 1", "line art", "card 2", "line art", "card 3", "card 4"]
    check("structure: the branches of a photo", until(page, count_is, len(whole)) and texts() == whole, texts())
    page.wait_for_function("() => [...document.querySelectorAll('.picture__image')].every((i) => i.complete && i.naturalWidth)")
    uneven = page.evaluate(UNEVEN)
    check("rows: the pictures stand on one line, whatever is above and below them", len(uneven) >= 5 and max(uneven) < 0.6, uneven)
    shot(page, args, "structure")

    # The way to the chosen picture
    pictures = row.locator(".picture")
    for i, name, aside in ((2, "one in the middle", 6), (0, "the original", 0), (5, "the last of a branch", 7)):
        pictures.nth(i).click()
        check(f"chosen: {name}, what does not belong to it is faded", until(page, f"(n) => ({ASIDE})() === n", aside), page.evaluate(ASIDE))
    check("chosen: the arrows of the other branches too, other projects not", row.locator(".project__arrow--aside").count() == 7 and project(page, "other.png").locator(".picture--aside").count() == 0, row.locator(".project__arrow--aside").count())
    shot(page, args, "structure-chosen")
    check("rows: also on one line with the side panel", max(page.evaluate(UNEVEN)) < 0.6)

    # Without the photo each branch is a workflow of its own; its backup, or the file itself, brings the order back
    with page.expect_download() as dl:
        choose(page, "backup", "all")
    pictures.nth(0).click()
    page.keyboard.press("Delete")
    row = page.locator(".project", has=page.locator(".picture", has_text="card 4"))
    check("without the photo: a line between the workflows", until(page, count_is, len(whole) - 1) and row.locator(".project__divider").count() == 4 and texts() == whole[1:], (row.locator(".project__divider").count(), texts()))
    page.keyboard.press("p")
    page.wait_for_timeout(200)
    check("without the photo: the workflows stand on one line", max(page.evaluate(UNEVEN)) < 0.6, page.evaluate(UNEVEN))
    shot(page, args, "structure-without-photo")
    page.locator('[data-role="file"]').set_input_files([{"name": "card-library.zip", "mimeType": "application/zip", "buffer": Path(dl.value.path()).read_bytes()}])
    check("backup: the photo is back with its branches", said(page, "back in their place") and until(page, count_is, len(whole)) and texts() == whole and row.locator(".project__divider").count() == 0, (page.evaluate("said"), texts()))

    choose(page, "layout", "originals")
    until(page, count_is, 1)
    shot(page, args, "structure-originals")
    choose(page, "layout", "steps")
    page.set_viewport_size({"width": 390, "height": 844})
    until(page, count_is, len(whole))
    check("phone: on one line", max(page.evaluate(UNEVEN)) < 0.6, page.evaluate(UNEVEN))
    shot(page, args, "structure-phone")
    context.close()


# The menu Continue in, which the apps share
def continue_in(page) -> str:
    """Open it; its text."""
    page.locator('.combo-button[data-combo="continue"] button').click()
    menu = page.locator('.combo-button__menu[data-combo="continue"]')
    menu.wait_for(state="visible")
    return menu.inner_text()


def pick(page, value: str) -> None:
    page.locator(f'.combo-button__menu[data-combo="continue"] [data-value="{value}"]').click()


def outline(page, x: int, dy: int = 0) -> None:
    """Points on the sides of a card at (x, 60), 252 x 352 px."""
    page.evaluate("""([x, dy]) => CS.app.store.dispatch({ type: 'restorePicks', picks: { pinned: {}, points: {
      top: [[x + 40, 60 + dy], [x + 210, 60 + dy]], right: [[x + 252, 100], [x + 252, 380]], bottom: [[x + 40, 412], [x + 210, 412]], left: [[x, 100], [x, 380]] } } })""", [x, dy])


STORED = "async () => (await indexedDB.databases()).length"
ITEMS = """async () => { const db = await new Promise((r) => { const q = indexedDB.open('cs-library'); q.onsuccess = () => r(q.result); });
  const all = await new Promise((r) => { const q = db.transaction('items').objectStore('items').getAll(); q.onsuccess = () => r(q.result); }); db.close(); return all.filter((i) => !i.removed); }"""


def opened(page, name: str) -> bool:
    return until(page, "(n) => document.querySelector('[data-role=\"file-name\"], .toolbar__file, .info-panel')?.textContent.includes(n) || window.CS?.app?.store.getState().image?.name === n", name)


def points(page) -> list:
    return page.evaluate("() => CS.app.store.getState().points.top.map((p) => [p.x, p.y])")


def handover(context, url: str, args) -> None:
    img = Image.new("RGB", (800, 500), "#6b5a48")
    for x, colour in ((60, "#f2c84b"), (440, "#7aa2ff")):
        ImageDraw.Draw(img).rectangle((x, 60, x + 252, 412), fill=colour)
        for y in range(70, 412, 10):  # so that every change of the outline gives another card
            ImageDraw.Draw(img).line((x, y, x + 252, y + 4), fill=(y // 2, 60, 90))
    out = io.BytesIO()
    img.save(out, "PNG")
    photo = {"name": "two cards.png", "mimeType": "image/png", "buffer": out.getvalue()}

    # 1. The apps on their own: a file is opened, its result made and saved, and nothing is in a library
    for path in ("picker.html", "bleed.html", "lineart.html", "info.html"):
        page = open_page(context, url, path)
        check(f"{path}: nothing to hand on yet", page.locator('.combo-button[data-combo="continue"] button').is_disabled())
        page.locator('[data-role="file"]').set_input_files([photo])
        opened(page, photo["name"])
        if path in ("bleed.html", "info.html"):
            if path == "info.html" and until(page, "() => document.querySelector('dialog[open]') || said.length") and page.locator("dialog[open]").count():
                page.keyboard.press("Escape")  # the build can examine cards in the browser, and asks before the download
            until(page, "() => !document.querySelector('.combo-button[data-combo=\"continue\"] button').disabled")
            check(f"{path}: the menu says that it would be kept", "And stay here" in continue_in(page))
            page.keyboard.press("Escape")
        check(f"{path}: opening a file and looking into the menu stores nothing", page.evaluate(STORED) == 0)
        check(f"{path}: the toolbar fits at 1280 px", page.evaluate("() => { const t = document.querySelector('.toolbar'); return t.scrollWidth <= t.clientWidth; }"))
        page.close()

    # 2. From the library into the picker
    page = open_page(context, url)
    add(page, photo)
    page.locator(".picture").click()
    links = page.locator(".open-in__app")
    check("open in: the four apps; a photo starts in the picker", links.all_inner_texts() == ["Corner picker", "Print bleed", "Line art", "Card info"], links.all_inner_texts())
    shot(page, args, "open-in")
    links.first.click()
    page.wait_for_url("**/picker.html?item=*")
    check("picker: opens the picture of the address", opened(page, photo["name"]))
    outline(page, 60)
    text = continue_in(page)
    check("continue in: what it is about, the other apps, the library", text.startswith("The straightened card") and all(t in text for t in ("Print bleed", "Line art", "Card info", "Keep it there and choose", "Only keep in library")) and "Corner picker" not in text, text)
    shot(page, args, "continue-in")

    # 3. Keep it here, undo, keep it again: not twice
    pick(page, "keep")
    check("only keep: stays, says so", said(page, "Kept two cards_card.png in the library") and "picker.html" in page.url)
    check("only keep: the card with its record and settings", [i["made"]["app"] + str(i["made"]["card"]) + i["made"]["about"][:13] for i in page.evaluate(ITEMS) if i.get("made")] == ["picker1252 px wide ("], page.evaluate(ITEMS))
    page.locator(".toast__button", has_text="Undo").last.click()
    check("undo: it is gone again", until(page, f"async () => (await ({ITEMS})()).length === 1"))
    continue_in(page)
    pick(page, "keep")
    until(page, f"async () => (await ({ITEMS})()).length === 2")
    text = continue_in(page)
    check("continue in: already there, unchanged", "Already there, unchanged" in text and page.locator('.combo-button__menu[data-combo="continue"] [data-value="keep"]').is_disabled(), text)
    page.keyboard.press("Escape")

    # 4. Changed: update or a second version. Also while another tab of the panel is shown
    page.locator(".side-panel__tab", has_text="Info").click()
    outline(page, 60, 4)
    text = continue_in(page)
    check("continue in: changed since", "Only update in library" in text and "changed since" in text and "Only keep as version 2" in text, text)
    shot(page, args, "continue-in-changed")
    pick(page, "keep")
    check("update: takes the place of the earlier one, with the new points", said(page, "Updated two cards_card.png") and
          until(page, f"async () => {{ const c = (await ({ITEMS})()).filter((i) => i.made); return c.length === 1 && c[0].made.record.quad[0][1] === 64; }}"), page.evaluate(ITEMS))

    # Versions: a stack, the newest in front
    for n, dy in ((2, 8), (3, 12)):
        outline(page, 60, dy)
        text = continue_in(page)
        check(f"version {n}: the menu says its number", f"Only keep as version {n}" in text and ("Only update version 2" in text) == (n == 3), text)
        pick(page, "version")
        until(page, f"async (n) => (await ({ITEMS})()).length === n", n + 1)
    lib = open_page(context, url)
    texts = lambda: lib.locator(".picture").all_inner_texts()  # noqa: E731
    check("versions: the newest is in front, the others are behind it", len(texts()) == 2 and "version 3 · newest" in texts()[1] and lib.locator(".versions__toggle").inner_text() == "+ 2 earlier versions", texts())
    shot(lib, args, "stack")
    lib.locator(".versions__toggle").click()
    check("versions: unfolded, the newest first", ["version 3" in texts()[1], "version 2" in texts()[2], "version 1" in texts()[3]] == [True] * 3 and lib.evaluate("() => document.activeElement.className") == "versions__toggle", texts())
    lib.locator(".picture").nth(2).click()
    check("versions: the details say which one it is", "2 (the newest is 3)" in lib.locator(".details").inner_text())
    shot(lib, args, "stack-open")
    # An earlier one is changed: the newest one is not its predecessor, so it is not replaced
    lib.locator(".open-in__app").last.click()
    lib.wait_for_url("**/picker.html?item=*")
    until(lib, "() => CS.app.store.getState().points.top.length")
    check("an earlier version opens with its points", points(lib) == [[100, 68], [270, 68]], points(lib))
    outline(lib, 60, 16)
    text = continue_in(lib)
    check("an earlier version changed: only a new version is offered", "Only keep as version 4" in text and "Only update" not in text and "as version 4 and choose" in text, text)
    shot(lib, args, "from-earlier")
    pick(lib, "version")
    said(lib, "as version 4")
    outline(lib, 60, 20)
    text = continue_in(lib)
    check("the new version can be updated", "Only update version 4" in text and "Only keep as version 5" in text, text)
    lib.goto(url + "library.html")
    lib.wait_for_function(READY)
    lib.locator(".versions__toggle").click()
    lib.locator(".picture").nth(2).click()
    lib.locator(".versions__toggle").click()
    check("versions: folded with the mouse, the choice moves from a hidden one to the newest", until(lib, "() => document.querySelectorAll('.picture').length === 2")
          and lib.evaluate(CHOSEN) and lib.locator(".picture").nth(1).get_attribute("aria-pressed") == "true", texts())
    lib.locator(".versions__toggle").click()
    check("versions: the chosen one stays marked when they are unfolded", lib.evaluate(CHOSEN))
    lib.locator(".picture").nth(2).click()
    for left in (4, 3, 2):  # back to one version, for what follows
        lib.locator(".picture").nth(1).click()
        lib.keyboard.press("Delete")
        until(lib, "(n) => document.querySelectorAll('.picture').length === n", left)
    lib.close()

    # 5. The second card of the photo, then on to the bleed
    outline(page, 440)
    check("another card of the photo is not kept yet", "Only keep in library" in continue_in(page))
    pick(page, "bleed")
    page.wait_for_url("**/bleed.html?item=*")
    check("bleed: opens the straightened card and says that it was kept", opened(page, "two cards_card.png") and said(page, "Kept two cards_card.png"))
    until(page, "() => CS.bleedApp.settled && CS.bleedApp.result")
    text = continue_in(page)
    check("bleed: hands on the card with its bleed", text.startswith("The card with its bleed"), text)
    pick(page, "library")
    page.wait_for_url("**/library.html")
    page.wait_for_function(READY)
    tree = project(page, "two cards").locator(".picture").all_inner_texts()
    check("library: a branch for each card, the bleed after the second", tree[:3] == ["original", "card 1", "card 2"] and "bleed" in tree[3] and shown(page, ["# Finished · 1", "two cards.png"]), tree)
    shot(page, args, "after")

    # 6. Back leads to what was open; a reload opens it again
    page.go_back()
    page.wait_for_url("**/bleed.html?item=*")
    check("back: the card is open again", opened(page, "two cards_card.png"))
    page.reload()
    check("reload: opens it again, and does not repeat the message", opened(page, "two cards_card.png") and page.evaluate("() => said.every((s) => !s.includes('Kept'))"))
    page.locator('[data-role="file"]').set_input_files([SCAN])
    opened(page, SCAN["name"])
    check("another file: the address no longer names the picture", until(page, "() => !location.search"))

    # 7. The outline of a kept card is changed: the photo with the points of this card
    page.goto(url + "library.html")
    page.wait_for_function(READY)
    page.locator(".picture", has_text="card 1").click()
    last = page.locator(".open-in__app").last
    check("open in: a straightened card, the picker is the last and changes its outline", "change its outline" in last.inner_text())
    last.click()
    page.wait_for_url("**/picker.html?item=*")
    page.wait_for_function("() => CS.app.store.getState().image")
    if until(page, "() => document.querySelector('dialog[open]') || CS.app.store.getState().points.top.length") and page.locator("dialog[open]").count():
        check("no question: all points are kept", False, page.locator("dialog[open]").inner_text())
    check("picker: the photo with the points of the first card", page.evaluate("() => CS.app.store.getState().image.name") == photo["name"] and points(page) == [[100, 64], [270, 64]], points(page))
    outline(page, 60, 9)
    until(page, "() => Object.keys(localStorage).some((k) => k.startsWith('cs-picker:') && localStorage[k].includes(',69]'))")
    page.goto(url + "library.html")
    page.wait_for_function(READY)
    marks = page.locator(".picture", has_text="points changed since")
    check("library: marks the card whose points changed, and only that one", marks.count() == 1 and "card 1" in marks.inner_text(), page.locator(".picture").all_inner_texts())
    shot(page, args, "points-changed")

    # 8. Last points that are kept nowhere are not replaced without a question; the photo offers every card
    page.locator(".picture", has_text="card 2").click()
    page.locator(".open-in__app").last.click()
    page.wait_for_selector("dialog[open]")
    text = page.locator("dialog[open]").inner_text()
    check("picker: asks, if the last points are not kept", "My last picks" in text and "card 2" in text and "card 1" not in text, text)
    page.locator("dialog[open] button", has_text="card 2").click()
    check("picker: the points of the second card", until(page, "() => CS.app.store.getState().points.top[0]?.x === 480"), points(page))
    page.goto(url + "picker.html")
    page.locator('[data-role="file"]').set_input_files([photo])
    page.wait_for_selector("dialog[open]")
    text = page.locator("dialog[open]").inner_text()
    check("picker: the file opened directly offers every kept card", "card 1" in text and "card 2" in text and "Start fresh" in text, text)
    shot(page, args, "restore")

    # 9. An arc guide moved alone is saved too
    page.locator("dialog[open] button", has_text="card 2").click()
    until(page, "() => CS.app.store.getState().points.top.length")
    page.evaluate("() => CS.app.store.dispatch({ type: 'setArc', name: 'TL', x: 445, y: 65 })")
    check("picker: a moved arc guide alone is saved", until(page, "() => Object.keys(localStorage).some((k) => k.startsWith('cs-picker:') && localStorage[k].includes('[445,65]'))"))

    # 10. An address of a picture that is not there
    page.goto(url + "bleed.html?item=0123")
    check("unknown picture: a message and the empty app", said(page, "not in the library") and page.locator('[data-role="empty"]').is_visible())
    page.close()


def corners(file: dict, **more) -> dict:
    """What the picker saves for a picture."""
    record = {"name": file["name"], "sha256": hashlib.sha256(file["buffer"]).hexdigest(), "size": list(Image.open(io.BytesIO(file["buffer"])).size),
              "points": {"top": [[60, 40], [200, 40]], "right": [[250, 60], [250, 300]], "bottom": [[60, 340], [200, 340]], "left": [[40, 60], [40, 300]]}, "pinned": {}} | more
    return {"name": file["name"].rsplit(".")[0] + "_corners.json", "mimeType": "application/json", "buffer": json.dumps(record).encode()}


INBOX = "() => caches.open('cs-share-target').then((c) => c.keys()).then((k) => k.length)"
PICKED = "() => CS.app?.store.getState().points.top.length"


def share(page, url: str, *files: dict) -> None:
    """What the service worker does with shared files (the real one: e2e_pwa.py)."""
    page.goto(url + "library.html")
    page.evaluate("""async (files) => { const c = await caches.open('cs-share-target');
      for (const [i, f] of files.entries()) await c.put(`./share-target/inbox/${i}`, new Response(Uint8Array.from(atob(f.data), (x) => x.charCodeAt(0)), { headers: { 'content-type': f.type, 'x-file-name': encodeURIComponent(f.name) } })); }""",
                  [{"name": f["name"], "type": f["mimeType"], "data": base64.b64encode(f["buffer"]).decode()} for f in files])
    page.goto(url + "library.html?share-target")


def sharing(browser, url: str, args) -> None:
    """Shared files, and JSON that belongs to pictures."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page = open_page(context, url)
    kept = lambda: page.evaluate("() => CS.libraryApp.projects.flatMap((p) => p.items).length")  # noqa: E731
    asked = page.locator("dialog[open]")
    photo, card, other = picture("photo.png", (300, 400), "#f2c84b"), picture("card.png", (630, 880), "#7aa2ff"), picture("other.png", (320, 400), "#ff6b6b")

    # 1. One picture with JSON: the app that fits is the default, and nothing is stored
    share(page, url, photo, corners(photo))
    asked.wait_for()
    text = asked.inner_text()
    check("share one: the dialog names the picture and its JSON", "Open photo.png" in text and "300 × 400 px" in text and "With photo_corners.json: 8 points" in text, text)
    check("share one: the app that fits the JSON is the default", page.evaluate("() => document.activeElement.textContent") == "Corner pickerfits the JSON file", page.evaluate("() => document.activeElement.textContent"))
    shot(page, args, "share-one-json")
    page.reload()
    asked.wait_for()
    check("share one: a reload asks again", "Open photo.png" in asked.inner_text())
    page.keyboard.press("Enter")
    page.wait_for_url("**/picker.html*")
    check("share one: the picker opens it with the points of the JSON", until(page, PICKED) and page.evaluate("() => CS.app.store.getState().image.name") == "photo.png" and said(page, "Imported 8 points from photo_corners.json"))
    check("share one: the inbox is empty and the address clean", page.evaluate(INBOX) == 0 and "share" not in page.url, page.url)
    page.go_back()
    page.wait_for_function(READY)
    check("share one: Back asks nothing, and nothing was kept", asked.count() == 0 and kept() == 0)

    # 2. A flat card; Cancel; into the library
    share(page, url, card)
    asked.wait_for()
    apps = asked.locator(".open-in__app").all_inner_texts()
    check("share a flat card: a hint, and the picker is the last", "shape of a card" in asked.inner_text() and apps[-1] == "Corner picker" and apps[0] == "Print bleed", apps)
    shot(page, args, "share-card-shaped")
    page.keyboard.press("Escape")
    check("share: Cancel empties the inbox and keeps nothing", until(page, f"async () => (await ({INBOX})()) === 0") and kept() == 0 and "share" not in page.url)
    for name in ("bleed", "lineart"):
        share(page, url, card)
        asked.locator(f'button[value="{name}.html"]').click()
        page.wait_for_url(f"**/{name}.html*")
        enabled = "() => { const b = document.querySelector('[data-combo=\"continue\"] button'); return !!b && !b.disabled; }"
        opened_it = until(page, enabled) if name == "bleed" else until(page, "() => window.CS?.lineart && document.querySelector('[data-role=\"empty\"]').hidden")
        check(f"share: {name} opens it", opened_it and page.evaluate(INBOX) == 0)
    share(page, url, card)
    asked.locator('button[value="add"]').click()
    check("share one: added to the library", until(page, "() => CS.libraryApp.projects.length === 1") and until(page, f"async () => (await ({INBOX})()) === 0"))
    share(page, url, card)
    asked.wait_for()
    check("share: says that it is in the library already", "Already in the library" in asked.inner_text())
    page.keyboard.press("Escape")

    # 3. Several, with a JSON file for one of them and one that is none
    junk = {"name": "notes.txt", "mimeType": "text/plain", "buffer": b"hello"}
    fresh = picture("fresh.png", (310, 400), "#81c784")
    share(page, url, fresh, other, corners(fresh), junk)
    asked.wait_for()
    text = asked.inner_text()
    check("share several: asks once, with the JSON", "Add 2 pictures to the library?" in text and "1 JSON file with annotations for 1 of them" in text and "notes.txt holds nothing" in text
          and asked.locator(".annotated img").count() == 1, text)
    shot(page, args, "share-several")
    page.set_viewport_size({"width": 390, "height": 844})
    shot(page, args, "share-several-phone")
    page.set_viewport_size({"width": 1280, "height": 800})
    page.keyboard.press("Enter")
    check("share several: all are there", shown(page, ["# New · 3", "other.png", "fresh.png", "card.png"]), names(page))
    row = project(page, "fresh")
    check("attached JSON: the icon of its app, and it is still new", row.locator('.annotated img[title="Corner picker: 8 points from JSON"]').count() == 1, row.inner_html())
    row.locator(".picture").click()
    fits = page.locator(".open-in__app--fits")
    check("attached JSON: the details mark the app", fits.count() == 1 and "fits the attached JSON" in fits.inner_text())
    shot(page, args, "attached")
    fits.click()
    page.wait_for_url("**/picker.html?item=*")
    check("attached JSON: the app loads it", until(page, PICKED) and said(page, "Imported 8 points"))
    until(page, "() => Object.keys(localStorage).some((k) => k.startsWith('cs-picker:'))")
    page.evaluate("() => { const s = CS.app.store; s.dispatch({ type: 'movePoint', edge: 'top', id: s.getState().points.top[0].id, x: 61, y: 45 }); }")
    page.reload()
    asked.wait_for()
    text = asked.inner_text()
    check("attached JSON: later it is one of the choices, the last picks come first", "From fresh_corners.json" in text and "My last picks" in page.evaluate("() => document.activeElement.textContent"), text)
    page.keyboard.press("Escape")

    # 4. JSON alone: to the picture that it fits, with Undo
    page.goto(url + "library.html")
    page.wait_for_function(READY)
    add(page, corners(other))
    check("JSON alone: attached to the picture that it fits", said(page, "Attached JSON to other.png") and until(page, "() => document.querySelectorAll('.annotated img').length === 2"))
    page.locator(".toast__button", has_text="Undo").last.click()
    check("JSON alone: undone", until(page, "() => document.querySelectorAll('.annotated img').length === 1"))
    lost = corners(picture("lost.png", (200, 300), "#123456"))
    add(page, lost)
    check("JSON alone: fits nothing", said(page, "lost_corners.json: 1 annotation fits no picture"))
    add(page, junk)
    check("a file that is neither", said(page, "Neither a picture nor JSON of the apps: notes.txt"))
    share(page, url, corners(other))
    check("share JSON alone: attached without a question", said(page, "Attached JSON to other.png") and until(page, f"async () => (await ({INBOX})()) === 0") and asked.count() == 0)

    # 5. JSON that may belong to another picture is not loaded without asking
    wrong = {**corners(photo, sha256="0" * 64), "name": "wrong.json"}
    share(page, url, {**picture("", (320, 420), "#ff6b6b"), "name": "another.png"}, wrong)
    asked.locator('button[value="picker.html"]').click()
    page.wait_for_url("**/picker.html*")
    asked.wait_for()
    text = asked.inner_text()
    check("doubtful JSON: the picker asks and says why", "different picture" in text and "300 × 400 px" in text, text)
    shot(page, args, "doubtful")
    page.keyboard.press("Escape")
    check("doubtful JSON: not loaded", page.evaluate("() => CS.app.store.getState().points.top.length") == 0)

    # 6. Errors, and the old address
    page.goto(url + "library.html?share-target=error")
    check("share: a failed one is said", said(page, "could not be received") and "share" not in page.url)
    page.goto(url + "index.html?share-target")
    page.wait_for_url("**/library.html*")
    check("share: the old address leads to the library", True)
    context.close()


def backup(browser, url: str, args) -> None:
    """Save everything, and load it in another browser."""
    here = browser.new_context(viewport={"width": 1280, "height": 800})
    page = open_page(here, url)
    button = lambda p: p.locator('.combo-button[data-combo="backup"] [data-role="main"]')  # noqa: E731
    tree = lambda p, name: project(p, name).locator(".picture").all_inner_texts()  # noqa: E731
    saved_points = "(id) => JSON.parse(localStorage.getItem(`cs-picker:${id}`) || 'null')?.points.top[0][0]"
    check("backup: an empty library offers Load first", "Load" in button(page).inner_text(), button(page).inner_text())
    photo, other = picture("Pokémon.png", (300, 400), "#f2c84b"), picture("other.png", (320, 400), "#ff6b6b")
    photo_id = hashlib.sha256(photo["buffer"]).hexdigest()
    add(page, photo, other, corners(other))
    page.evaluate("""async ([id, other]) => {
      localStorage.setItem(`cs-picker:${id}`, JSON.stringify({ points: { top: [[10, 1], [20, 1]] }, pinned: {}, name: 'x', savedAt: '2026-12-01T10:00:00.000Z' }));
      localStorage.setItem('cs.info.edits', JSON.stringify({ [other]: { layout: [0.1, 0.1, 0.9, 0.5] } }));
      const { library } = CS.libraryApp;
      const make = async (colour, name) => { const c = Object.assign(document.createElement('canvas'), { width: 63, height: 88 }), x = c.getContext('2d'); x.fillStyle = colour; x.fillRect(0, 0, 63, 88);
        return new File([await new Promise((r) => c.toBlob(r))], name, { type: 'image/png' }); };
      const card = await make('#f2c84b', 'card.png');
      await library.keep({ source: await library.file(id), file: card, made: { app: 'picker', key: '1', record: { quad: [[0, 0], [63, 0], [63, 88], [0, 88]] } } });
      await library.keep({ source: card, file: await make('#fff', 'lines.png'), made: { app: 'lineart', key: '1' } });
      await library.note(id, 'swap with Ash', {});
      await library.project(id, { star: true });
    }""", [photo_id, hashlib.sha256(other["buffer"]).hexdigest()])
    until(page, "() => document.querySelectorAll('.picture').length === 4 && document.querySelector('.project__star--on')")
    before = page.evaluate(ITEMS)
    choose(page, "backup", "project")
    check("backup: one project needs a chosen picture", said(page, "Click a picture of the project first"))
    page.locator('.combo-button[data-combo="backup"] [data-role="toggle"]').click()
    shot(page, args, "backup-menu")
    page.keyboard.press("Escape")
    with page.expect_download() as dl:
        choose(page, "backup", "all")
    with page.expect_download() as one:
        in_menu(page, "Pokémon", "backup")
    check("backup: the names of the files", dl.value.suggested_filename.startswith("card-library-20") and one.value.suggested_filename.startswith("Pokémon-library-20"), (dl.value.suggested_filename, one.value.suggested_filename))
    with zipfile.ZipFile(dl.value.path()) as z:
        entries = {i.filename: z.read(i) for i in z.infolist()}
        check("backup: Python reads it, the pictures are untouched", z.testzip() is None and entries["Pokémon/Pokémon.png"] == photo["buffer"] and entries["other/other.png"] == other["buffer"], list(entries))
    check("backup: a folder for each project, with the JSON of the apps", set(entries) == {"library.json", "Pokémon/Pokémon.png", "Pokémon/Pokémon_corners.json", "Pokémon/card.png", "Pokémon/lines.png", "other/other.png", "other/other-info.json", "Pokémon/project.json", "other/project.json"}
          and json.loads(entries["Pokémon/Pokémon_corners.json"])["points"]["top"] == [[10, 1], [20, 1]], list(entries))
    with zipfile.ZipFile(one.value.path()) as z:
        check("backup: of one project only its pictures", len([n for n in z.namelist() if n.endswith(".png")]) == 3, z.namelist())
    whole = {"name": "card-library.zip", "mimeType": "application/zip", "buffer": Path(dl.value.path()).read_bytes()}

    # Another browser: everything is there, and in the picker too
    there = open_page(browser.new_context(viewport={"width": 1280, "height": 800}), url)
    with there.expect_file_chooser() as chooser:
        button(there).click()
    chooser.value.set_files([whole])
    check("load: says how many", said(there, "Loaded 4 pictures"))
    keys = lambda items: sorted((i["id"], i["name"], i["added"], i.get("note") or "", i.get("star") or False, i["project"], i["parent"], json.dumps(i.get("made"), sort_keys=True), len(i.get("attached") or [])) for i in items)  # noqa: E731
    check("load: the same library, with notes, star, history and attached JSON", keys(there.evaluate(ITEMS)) == keys(before), (keys(there.evaluate(ITEMS)), keys(before)))
    check("load: the tree and the icons", tree(there, "Pokémon") == ["original", "straight", "line art"] and until(there, "() => document.querySelectorAll('.annotated img').length === 3"), tree(there, "Pokémon"))
    check("load: the points are in the picker", there.evaluate(saved_points, photo_id) == 10)
    shot(there, args, "loaded")
    there.evaluate("() => { said.length = 0; }")
    there.locator('[data-role="file"]').set_input_files([whole])
    check("load again: nothing new, also with Add", said(there, "Nothing new, 4 were here already") and len(there.evaluate(ITEMS)) == 4)

    # Newer points here stay, those of the backup become a choice
    newer = {"points": {"top": [[99, 1], [120, 1]]}, "pinned": {}, "name": "x", "savedAt": "2027-01-01T10:00:00.000Z"}
    there.evaluate("([id, p]) => localStorage.setItem(`cs-picker:${id}`, JSON.stringify(p))", [photo_id, newer])
    there.locator('[data-role="file"]').set_input_files([whole])
    check("load: newer points stay", said(there, "the points or corrections of this browser stay") and there.evaluate(saved_points, photo_id) == 99)
    there.goto(f"{url}picker.html?item={photo_id}")
    there.locator("dialog[open]").wait_for()
    text = there.locator("dialog[open]").inner_text()
    check("load: the picker offers both", "My last picks" in text and "From Pokémon_corners.json (2 points)" in text, text)
    there.close()

    # Packed again by hand: compressed, in a folder; older points here give way, and Undo takes everything back
    again = io.BytesIO()
    with zipfile.ZipFile(again, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(f"my backup/{name}", data[:-9] if name.endswith("lines.png") else data)
    third = open_page(browser.new_context(viewport={"width": 1280, "height": 800}), url)
    third.evaluate("([id, p]) => localStorage.setItem(`cs-picker:${id}`, JSON.stringify(p))", [photo_id, newer | {"savedAt": "2026-01-01T10:00:00.000Z"}])
    third.locator('[data-role="file"]').set_input_files([whole | {"buffer": again.getvalue()}])
    check("load: a ZIP packed again, without its damaged picture", said(third, "Loaded 3 pictures") and said(third, "1 picture of the backup is damaged") and third.evaluate(saved_points, photo_id) == 10)
    third.locator(".toast__button", has_text="Undo").last.click()
    check("load: Undo takes everything back, also the points", until(third, "() => document.querySelectorAll('.picture').length === 0") and third.evaluate(saved_points, photo_id) == 99)

    # Edited by hand: one project deleted, the list still names it
    fewer = io.BytesIO()
    with zipfile.ZipFile(fewer, "w") as z:
        for name, data in entries.items():
            if name == "Pokémon/project.json":
                listed = json.loads(data)
                card = next(p for p in listed["pictures"] if p.get("made"))
                card["made"]["record"] = (card["made"].get("record") or {}) | {"maker": {"version": "99.0.0", "output": 99}}
                data = json.dumps(listed)
            if not name.startswith("other/"):
                z.writestr(name, data)
    third.locator('[data-role="file"]').set_input_files([whole | {"buffer": fewer.getvalue()}])
    check("load: a folder deleted by hand is said, not as damage", said(third, "Loaded 3 pictures") and said(third, "Not in this file, though its list names it: other.png") and tree(third, "Pokémon") == ["original", "straight", "line art"], third.evaluate("said"))
    check("load: a picture of a version that works differently is said", said(third, "1 picture was made by a version of the app that works differently"), third.evaluate("said"))
    third.locator('[data-role="file"]').set_input_files([{"name": "x.zip", "mimeType": "application/zip", "buffer": b"nothing"}])
    check("load: no backup", said(third, "x.zip cannot be loaded: not a ZIP file"))
    third.close()
    here.close()


def backup_extras(browser, url: str, args) -> None:
    """Presets, palettes and how the models are set up: with everything, on their own, and in another browser (plan 50)."""
    here = browser.new_context(viewport={"width": 1280, "height": 800})
    page = open_page(here, url)
    choose(page, "backup", "presets")
    check("extras: nothing to save yet", said(page, "There are no presets and no palettes of your own to save yet"))
    pens = [{"code": "A", "hex": "112233"}, {"code": "B", "hex": "445566"}]
    page.evaluate("""([presets, palettes]) => {
      localStorage.setItem('cs.presets', JSON.stringify(presets));
      localStorage.setItem('cs.lineart.palettes', JSON.stringify(palettes));
      localStorage.setItem('cs.lineart.engine', JSON.stringify({ use: { ocr: false } }));
    }""", [{"format": 1, "defaults": [{"id": "defaults01", "app": "bleed", "version": "0.1", "values": {"settings": {"all": 1}}}],
            "presets": [{"id": "preset01", "app": "bleed", "name": "Shop", "defaults": "defaults01", "settings": {"all": 3, "unit": "mm"}}, {"id": "preset02", "app": "lineart", "name": "Calm", "view": {"view": "colors"}}]},
           {"loaded": [{"id": "file:Own", "name": "Own", "colors": pens}], "missing": {"file:Own": ["B"], "built-in": ["X"]}}])
    choose(page, "backup", "all")
    check("extras: Save all without a picture says where they are saved", said(page, "Save presets and palettes, in the same list, saves the rest"))
    with page.expect_download() as dl:
        choose(page, "backup", "presets")
    check("extras: saved on their own", dl.value.suggested_filename.startswith("card-presets-20") and said(page, "Saved 2 presets and 1 palette as"), dl.value.suggested_filename)
    data = Path(dl.value.path()).read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = {n: json.loads(z.read(n)) for n in z.namelist()}
    check("extras: the files", list(files) == ["presets.json", "palettes/Own.json", "palettes/ticks.json", "models.json"], list(files))
    check("extras: a palette in its normal format, and which models are switched off", files["palettes/Own.json"] == {"name": "Own", "colors": pens} and files["models.json"]["enabled"]["lineart"] == {"ocr": False}, files)
    add(page, picture("a.png", (300, 400), "#f2c84b"))
    with page.expect_download() as dl:
        choose(page, "backup", "all")
    whole = Path(dl.value.path()).read_bytes()
    with zipfile.ZipFile(io.BytesIO(whole)) as z:
        check("extras: they are in Save all", {"library.json", *files} <= set(z.namelist()), z.namelist())
    with page.expect_download() as dl:
        in_menu(page, "a", "backup")
    with zipfile.ZipFile(dl.value.path()) as z:
        check("extras: but not in the backup of a project", not set(files) & set(z.namelist()), z.namelist())

    # another browser, with a preset of the same name
    there = open_page(browser.new_context(viewport={"width": 1280, "height": 800}), url)
    kept = "() => [JSON.parse(localStorage['cs.presets']).presets.map((p) => p.name).join(), JSON.parse(localStorage['cs.lineart.palettes'] || '{\"loaded\":[]}').loaded.map((p) => p.name).join()].join(' | ')"
    mine = {"format": 1, "presets": [{"id": "other001", "app": "bleed", "name": "Shop", "settings": {"all": 9}}]}
    load = lambda name, kind, content: there.locator('[data-role="backup-file"]').set_input_files({"name": name, "mimeType": kind, "buffer": content})  # noqa: E731
    load("shop-preset.json", "application/json", json.dumps(mine).encode())
    check("extras: a single file with a preset", said(there, "Added the preset Shop (Print bleed)") and there.evaluate(kept) == "Shop | ")
    load("card-presets.zip", "application/zip", data)
    check("extras: a backup without pictures, nothing here is replaced", said(there, "Loaded 2 presets, 1 palette") and there.evaluate(kept) == "Shop,Shop (2),Calm | Own", there.evaluate(kept))
    check("extras: pens that are not there, and no model is switched", there.evaluate("() => JSON.stringify(JSON.parse(localStorage['cs.lineart.palettes']).missing) + localStorage['cs.lineart.engine']") == '{"file:Own":["B"],"built-in":["X"]}undefined')
    there.locator(".toast__button", has_text="Undo").last.click()
    check("extras: Undo takes them back", until(there, f"() => ({kept})() === 'Shop | '"), there.evaluate(kept))
    there.evaluate("() => { said.length = 0; }")
    there.locator('[data-role="file"]').set_input_files({"name": "card-library.zip", "mimeType": "application/zip", "buffer": whole})
    check("extras: with the pictures, also with Add", said(there, "Loaded 1 picture, 2 presets, 1 palette"), there.evaluate("said"))
    there.goto(url + "bleed.html")
    there.locator('[data-action="presets"]').click()
    there.locator(".presets__name", has_text="Shop (2)").click()
    text = there.locator(".presets__row--open").inner_text()
    check("extras: the app has the preset, with the defaults of its time", "3 mm" in text and "Other defaults since then: All sides 0.125 in" in text, text)
    there.close()
    here.close()


def settings(browser, url: str, args) -> None:
    """The settings of print bleed: as a file, and with a kept result."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page = open_page(context, url, "bleed.html")
    ready = lambda p: until(p, "() => CS.bleedApp.settled && CS.bleedApp.result")  # noqa: E731
    now = lambda p: p.evaluate("() => { const s = CS.bleedApp.settings; return [s.all, s.unit, s.method, s.inset]; }")  # noqa: E731
    is_now = lambda p, x: until(p, "(x) => { const s = CS.bleedApp.settings; return CS.bleedApp.settled && JSON.stringify([s.all, s.unit, s.method, s.inset]) === JSON.stringify(x); }", x)  # noqa: E731

    def change(p, preset: str, inset: str) -> None:
        p.locator(".quick-settings, .side-panel").get_by_role("button", name=preset).first.click()
        p.locator('[name="inset"]').fill(inset)
        p.locator('[name="inset"]').dispatch_event("change")
        ready(p)

    # as a file
    page.locator('[data-role="file"]').set_input_files([SCAN])
    ready(page)
    change(page, "3 mm", "2")
    mine = now(page)
    with page.expect_download() as dl:
        choose(page, "save", "settings")
    data = Path(dl.value.path()).read_bytes()
    record, file = json.loads(data), {"name": "print shop.json", "mimeType": "application/json", "buffer": data}
    check("settings: the name of the file", dl.value.suggested_filename.endswith("-bleed.json"), dl.value.suggested_filename)
    check("settings: its fields", record["app"] == "bleed" and record["maker"]["output"] >= 1 and record["sha256"] == hashlib.sha256(SCAN["buffer"]).hexdigest() and record["size"] == [630, 880]
          and record["settings"]["all"] == 3 and record["settings"]["inset"] == 2 and record["settings"]["smear_radius"] == 2, record)
    change(page, "None", "0")
    other = now(page)
    page.locator('[data-role="file"]').set_input_files([file])
    check("settings: a file brings them back", is_now(page, mine) and said(page, "Settings from print shop.json loaded"), now(page))
    page.keyboard.press("Control+z")
    check("settings: one undo brings back the others", is_now(page, other), now(page))
    page.locator('[data-role="file"]').set_input_files([OTHER, file])
    check("settings: with another card in one drop", is_now(page, mine) and until(page, "() => document.querySelector('[data-role=\"file-name\"]').textContent === 'IMG_9.png'"), now(page))
    page.locator('[data-role="file"]').set_input_files([corners(SCAN)])
    check("settings: JSON of another app is refused", said(page, "holds no settings of print bleed") and now(page) == mine)
    newer = record | {"maker": {"version": "99.0.0", "output": 99}}
    page.locator('[data-role="file"]').set_input_files([file | {"buffer": json.dumps(newer).encode()}])
    check("settings: a warning if the app works differently now", said(page, "made by a newer version of print bleed (99.0.0)"), page.evaluate("said"))

    # with a kept result
    page.locator('[data-role="file"]').set_input_files([SCAN])
    until(page, "() => document.querySelector('[data-role=\"file-name\"]').textContent.startsWith('scan') && CS.bleedApp.settled && CS.bleedApp.result")
    continue_in(page)
    pick(page, "keep")
    said(page, "Kept")
    change(page, "None", "0")
    page.goto(url + "library.html")
    page.wait_for_function(READY)
    page.locator(".picture").last.click()
    link = page.locator('.open-in__app[href^="bleed.html"]')
    check("settings: the library says that the bleed opens with its settings", "with its settings" in link.inner_text() and "with its settings" not in page.locator('.open-in__app[href^="lineart.html"]').inner_text(), link.inner_text())
    shot(page, args, "with-settings")
    link.click()
    page.wait_for_url("**/bleed.html**")
    check("settings: it opens its card with them", is_now(page, mine) and until(page, "() => document.querySelector('[data-role=\"file-name\"]').textContent === 'scan <1>.png'"), now(page))
    check("settings: that is said", said(page, "Settings of scan"), page.evaluate("said"))
    check("settings: nothing has changed, so it is in the library already", "Already there, unchanged" in continue_in(page))
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    check("settings: undo brings back those from before", is_now(page, other), now(page))
    page.close()

    # before a card is open, and as JSON in the library
    page = open_page(context, url, "bleed.html")
    page.locator('[data-role="file"]').set_input_files([file])
    check("settings: without a card they count for the next one", is_now(page, mine) and said(page, "Settings from print shop.json loaded"), now(page))
    change(page, "None", "0") if page.evaluate("() => !!CS.bleedApp.result") else page.keyboard.press("Control+z")
    page.goto(url + "library.html")
    page.wait_for_function(READY)
    add(page, OTHER, file | {"buffer": json.dumps(record | {"name": OTHER["name"], "sha256": hashlib.sha256(OTHER["buffer"]).hexdigest()}).encode()})
    page.locator(".picture", has=page.locator('img[title="Print bleed: settings from JSON"]')).click()
    link = page.locator('.open-in__app[href^="bleed.html"]')
    check("settings: attached JSON is for print bleed", "fits the attached JSON" in link.inner_text(), link.inner_text())
    link.click()
    page.wait_for_url("**/bleed.html**")
    check("settings: and is loaded there", is_now(page, mine) and said(page, "Settings from print shop.json"), now(page))
    page.close()

    # the output of the corner picker
    page = open_page(context, url, "picker.html")
    page.locator('[data-role="file"]').first.set_input_files([PHOTO])
    until(page, "() => CS.app.store.getState().image")
    outline(page, 60)
    fields = "() => ['resolution', 'margin', 'transparent', 'radius'].map((n) => { const e = document.querySelector(`[name=\"${n}\"]`); return e.type === 'checkbox' ? e.checked : e.value; })"
    set_fields = """([dpi, margin, transparent, radius]) => { for (const [n, v] of Object.entries({ resolution: dpi, margin, transparent, radius })) {
      const e = document.querySelector(`[name="${n}"]`); if (e.type === 'checkbox') e.checked = v; else e.value = v; e.dispatchEvent(new Event('change', { bubbles: true })); } }"""
    page.evaluate(set_fields, ["600", "12", True, "80"])
    wanted = page.evaluate(fields)
    continue_in(page)
    pick(page, "keep")
    said(page, "Kept")
    page.evaluate(set_fields, ["original", "0", False, "100"])
    straight = page.evaluate("async () => { const i = (await " + "(" + ITEMS + ")()" + ").find((x) => x.made?.app === 'picker'); return i.id; }")
    page.goto(f"{url}picker.html?item={straight}")
    check("settings: a straightened card brings back its output", until(page, f"(w) => JSON.stringify(({fields})()) === JSON.stringify(w)", wanted), (page.evaluate(fields), wanted))
    context.close()


TAGS = """(x) => { const p = CS.libraryApp.projects.find((p) => p.head.name === x[0]); return !!p && JSON.stringify([p.tags, p.items.flatMap((i) => i.ownTags || [])]) === JSON.stringify(x[1]); }"""
TWO_CARDS = """async () => {
  const { library, projects } = CS.libraryApp, { head } = projects.find((p) => p.head.name === 'IMG_10.png'), source = await library.file(head.id);
  for (const [i, colour] of ['#28c', '#c43'].entries()) {
    const c = new OffscreenCanvas(630, 880), x = c.getContext('2d'); x.fillStyle = colour; x.fillRect(0, 0, 630, 880);
    await library.keep({ source, file: new File([await c.convertToBlob()], `card${i + 1}.png`, { type: 'image/png' }), made: { app: 'picker', key: String(i), record: { quad: [[i * 100, 0], [i * 100 + 63, 0], [i * 100 + 63, 88], [i * 100, 88]] } } });
  }
}"""
PICKER = '.combo-button__menu[data-combo="tags"]'


def has_tags(page, name: str, of_project: list[str], of_pictures: list[str] | None = None) -> bool:
    """What is stored, as the chips may leave some out."""
    return until(page, TAGS, [name, [of_project, of_pictures or []]])


def tags(browser, url: str, args) -> None:
    """Tags: the list to add them, details, search and order, the window, a reload, and the phone."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page = open_page(context, url)
    page.set_default_timeout(8000)
    add(page, PHOTO, SCAN, OTHER)
    page.evaluate(TWO_CARDS)
    page.wait_for_function("() => CS.libraryApp.projects.some((p) => p.items.length === 3)")
    check("toolbar: fits at 1280 px", page.evaluate("() => { const t = document.querySelector('.toolbar'); return t.scrollWidth <= t.clientWidth; }"))
    field, search = page.locator(f"{PICKER} input"), page.locator('[data-role="search"]')
    photo, other = project(page, "IMG_10.png"), project(page, "IMG_9.png")

    # 1. The list on a project: suggestions, a new tag, and it stays open
    photo.locator('.project__head [data-action="tag-add"]').click()
    check("list: the field has the focus, and there are suggestions without any tag", until(page, f"() => document.activeElement === document.querySelector('{PICKER} input')") and page.locator(f'{PICKER} [data-value="full art"]').count() == 1)
    field.fill("hol")
    shot(page, args, "tags-list-typed")
    page.locator(f'{PICKER} [data-value="holo"]').click()
    check("list: a tag of the word list, with its description", has_tags(page, "IMG_10.png", ["holo"]) and until(page, "() => !!JSON.parse(localStorage.getItem('cs.tags')).tags[0].description"))
    field.fill("To Sell")
    field.press("Enter")
    check("list: Enter makes a new one, the list stays open and the field is empty", has_tags(page, "IMG_10.png", ["holo", "To Sell"]) and page.locator(PICKER).is_visible() and field.input_value() == "")
    shot(page, args, "tags-list")
    page.keyboard.press("Escape")
    check("list: Esc gives the focus back to the button, which was drawn again", until(page, "() => document.activeElement.dataset.action === 'tag-add'") and not page.locator(PICKER).is_visible())
    other.locator('[data-action="tag-add"]').click()
    field.fill("holo")
    field.press("Enter")
    check("list: what is often there together", has_tags(page, "IMG_9.png", ["holo"]))
    page.keyboard.press("Escape")
    other.locator('[data-action="tag-add"]').click()
    check("list: its own first, then what is often there together", page.locator(f"{PICKER} .combo-button__heading").all_text_contents()[:2] == ["On this project", "Often together with them"], page.locator(f"{PICKER} .combo-button__heading").all_text_contents())
    page.keyboard.press("Escape")

    # 2. In the details: a picture of its own, while a note is half written
    photo.locator(".picture").nth(1).click()
    note = page.locator('.details [data-role="note"]')
    note.fill("half a no")
    page.locator('.details [data-action="tag-add"][data-value^="picture"]').click()
    check("details: what the project has cannot be given to a picture again", page.locator(f'{PICKER} [data-value="holo"]').is_disabled())
    field.fill("fire")
    field.press("Enter")
    check("details: a tag for one picture", has_tags(page, "IMG_10.png", ["holo", "To Sell"], ["fire"]))
    page.keyboard.press("Escape")
    check("details: the note is still there", note.input_value() == "half a no")
    check("rows: the tag stands below its picture", until(page, "() => document.querySelectorAll('.picture .tag').length === 1"))
    shot(page, args, "tags-details")
    page.locator('.details .tag__off[data-value^="project"][data-value$="/to-sell"]').click()
    check("details: × takes one off", has_tags(page, "IMG_10.png", ["holo"], ["fire"]))
    page.locator(".toast", has_text="Took To Sell off").get_by_role("button", name="Undo").click()
    check("details: Undo brings it back", has_tags(page, "IMG_10.png", ["holo", "To Sell"], ["fire"]))

    # 3. Searching
    other.locator(".tag", has_text="holo").click()
    check("search: a click on a tag filters", search.input_value() == "#holo" and shown(page, ["# New · 1", "IMG_9.png", "# Finished · 1", "IMG_10.png"]), names(page))
    other.locator(".tag", has_text="holo").click()
    check("search: a second click takes it out", search.input_value() == "" and until(page, "() => document.querySelectorAll('.project').length === 3"))
    page.locator(".details__name").click()
    page.evaluate("() => document.activeElement.blur()")
    page.keyboard.press("#")
    page.keyboard.type("fi")
    check("search: # begins a tag and lists what fits", until(page, "() => document.querySelectorAll('.tag-search [data-key]').length === 1") and search.input_value() == "#fi", search.input_value())
    shot(page, args, "tags-search")
    page.keyboard.press("Enter")
    check("search: Enter completes it", search.input_value() == "#fire " and until(page, "() => document.querySelectorAll('.project').length === 1"), search.input_value())
    photo.locator(".picture").nth(1).click()  # closes the details
    check("search: the other card fades, the photo does not", until(page, "() => [...document.querySelectorAll('.picture')].map((p) => p.matches('.picture--aside')).join() === 'false,false,true'"))
    search.fill("-#holo")
    check("search: -# leaves out", until(page, "() => document.querySelectorAll('.project').length === 1") and project(page, "scan").count() == 1)
    search.fill("")
    choose(page, "groups", "untagged")
    check("show: without tags", until(page, "() => document.querySelectorAll('.project').length === 1") and project(page, "scan").count() == 1)
    choose(page, "groups", "all")
    choose(page, "order", "tags")
    check("order: without tags last", shown(page, ["# New · 2", "IMG_9.png", "scan <1>.png", "# Finished · 1", "IMG_10.png"]), names(page))

    # 4. The window
    page.evaluate("() => document.activeElement.blur()")
    page.keyboard.press("t")
    window, line = page.locator(".tag-window"), lambda key: page.locator(f'.tag-window [data-panel-action="tag-fold"][data-value="{key}"]')
    check("window: T opens it, the most used first", until(page, "() => document.querySelector('.tag-window .tag')?.textContent === 'holo'"))
    check("window: tagged projects and pictures are counted each for itself", page.locator(".tag-window .presets__count").all_text_contents() == ["2 projects", "1 picture", "1 project"], page.locator(".tag-window .presets__count").all_text_contents())
    line("to-sell").click()
    text, name = window.locator('[data-field="description"]'), window.locator('[data-field="name"]')
    check("window: a new tag that the word list knows has its description", text.input_value() == "For sale.", text.input_value())
    text.fill("")
    text.press_sequentially("For the market")
    page.evaluate("() => dispatchEvent(new Event('storage'))")  # as if another tab had changed something
    page.wait_for_timeout(1000)
    text.press_sequentially(" in May")
    shot(page, args, "tags-window")
    check("window: what is typed stays when the page reads again", text.input_value() == "For the market in May")
    window.locator('[data-panel-action="tag-color"]').nth(4).click()
    check("window: colour and description are saved", until(page, "() => JSON.parse(localStorage.getItem('cs.tags')).tags.some((t) => t.name === 'To Sell' && t.color === '#3da35a' && t.description === 'For the market in May')"), page.evaluate("localStorage.getItem('cs.tags')"))
    name.fill("Sell")
    name.press("Enter")
    check("window: another name, on the projects too, and the window stays open", has_tags(page, "IMG_10.png", ["holo", "Sell"], ["fire"]) and line("sell").count() == 1 and window.is_visible())
    name.fill("HOLO")
    name.press("Enter")
    merge = window.locator('[data-panel-action="tag-note"]')
    merge.click()
    check("window: the name of another tag offers to merge", has_tags(page, "IMG_10.png", ["holo"], ["fire"]) and until(page, "() => !document.querySelector('.tag-window [data-value=\"sell\"]')"))
    window.locator('[data-panel-action="tag-note"]', has_text="Undo").click()
    check("window: Undo of the merge, with its definition", has_tags(page, "IMG_10.png", ["holo", "Sell"], ["fire"]) and until(page, "() => JSON.parse(localStorage.getItem('cs.tags')).tags.some((t) => t.name === 'Sell' && t.color === '#3da35a')"))
    if line("fire").get_attribute("aria-expanded") == "false":
        line("fire").click()
    window.locator('[data-panel-action="tag-remove"]').click()
    check("window: removing takes it off the pictures", has_tags(page, "IMG_10.png", ["holo", "Sell"]))
    window.locator('[data-panel-action="tag-note"]', has_text="Undo").click()
    check("window: and Undo brings it back", has_tags(page, "IMG_10.png", ["holo", "Sell"], ["fire"]))
    window.locator('[data-field="find"]').fill("My <b>new</b> tag")
    window.locator('[data-field="find"]').press("Enter")
    check("window: Enter makes a tag, whose name is only text", until(page, "() => [...document.querySelectorAll('.tag-window .tag')].some((t) => t.textContent === 'My <b>new</b> tag')"))
    page.keyboard.press("Escape")

    # 5. The backup into an empty browser, where Undo takes the tags back too
    with page.expect_download() as dl:
        choose(page, "backup", "all")
    there = open_page(browser.new_context(viewport={"width": 1280, "height": 800}), url)
    there.locator('[data-role="file"]').set_input_files([{"name": "all.zip", "mimeType": "application/zip", "buffer": Path(dl.value.path()).read_bytes()}])
    check("backup: the tags come along, with colour and description", said(there, "Loaded 5 pictures, 4 tags") and has_tags(there, "IMG_10.png", ["holo", "Sell"], ["fire"])
          and until(there, "() => JSON.parse(localStorage.getItem('cs.tags')).tags.some((t) => t.name === 'Sell' && t.color === '#3da35a' && t.description === 'For the market in May')"), there.evaluate("said"))
    there.locator(".toast", has_text="Loaded 5 pictures").get_by_role("button", name="Undo").click()
    check("backup: Undo takes them back", until(there, "() => document.querySelectorAll('.project').length === 0 && JSON.parse(localStorage.getItem('cs.tags')).tags.length === 0"), there.evaluate("localStorage.getItem('cs.tags')"))
    there.close()

    # 6. After a reload, and on a phone
    page.reload()
    page.wait_for_function(READY)
    check("reload: the tags are still there", has_tags(page, "IMG_10.png", ["holo", "Sell"], ["fire"]))
    page.evaluate("""async () => { const { library, projects } = CS.libraryApp; for (const p of projects) if (p.head.name !== 'scan <1>.png') await library.tag({ project: p.id }, { add: ['full art', 'to print', 'gift', 'favourite', 'a tag with quite a long name', 'another one of them', 'swap', 'played', 'reverse holo', 'promo'] }); }""")
    check("rows: what does not fit is a number", until(page, "() => { const m = document.querySelector('.project__head .tags__more'), h = m?.closest('.project__head'); return !!m && !m.hidden && /^\\+\\d+$/.test(m.textContent) && h.scrollWidth <= h.clientWidth; }"))
    check("rows: a small project has six and a number", project(page, "IMG_9.png").locator(".project__none .tag").count() == 6 and project(page, "IMG_9.png").locator(".tags__more").inner_text() == "+5")
    shot(page, args, "tags-rows")
    page.locator(".project__head .tags__more").click()
    check("rows: the number opens the details with all of them", until(page, "() => document.querySelectorAll('.details .tag').length === 12"))
    page.keyboard.press("p")
    page.set_viewport_size({"width": 390, "height": 844})
    check("phone: all tags are on lines of their own, and nothing is wider than the screen", until(page, "() => [...document.querySelectorAll('.project__head .tag')].every((t) => !t.hidden) && document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.project')].every((p) => p.getBoundingClientRect().right <= innerWidth)"))
    shot(page, args, "tags-phone")
    page.locator('.toolbar [data-action="tags"]').click()
    line("holo").click()
    check("phone: the window fits", until(page, "() => { const d = document.querySelector('dialog[open]'); return d.getBoundingClientRect().width <= innerWidth && document.querySelector('.tag-window').scrollWidth <= document.querySelector('.tag-window').clientWidth; }"))
    shot(page, args, "tags-phone-window")
    context.close()


def no_library(browser, url: str) -> None:
    """The apps work where the browser allows no storage, and say why nothing is kept."""
    context = browser.new_context()
    context.add_init_script("IDBFactory.prototype.open = () => { throw new DOMException('denied', 'SecurityError'); };")
    page = open_page(context, url, "bleed.html")
    page.locator('[data-role="file"]').set_input_files([SCAN])
    until(page, "() => CS.bleedApp.settled && CS.bleedApp.result")
    continue_in(page)
    pick(page, "lineart")
    check("no storage: says that it is not kept, and stays", said(page, "Not kept in the library: denied") and "bleed.html" in page.url)
    context.close()


def full_storage(browser, url: str) -> None:
    """The browser reports little space, or refuses while writing."""
    context = browser.new_context()
    context.add_init_script("navigator.storage.estimate = async () => ({ quota: 1000, usage: 990 });")
    page = open_page(context, url)
    add(page, PHOTO, SCAN)
    check("full storage: says how many were not added, and keeps nothing half", said(page, "2 pictures not added") and page.evaluate("async () => (await CS.libraryApp.library.items()).length") == 0, page.evaluate("said"))
    context.close()

    context = browser.new_context()
    context.add_init_script("""const put = IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = function (...a) {
      if (this.name === 'thumbs') { const t = this.transaction; Object.defineProperty(t, 'error', { value: new DOMException('full', 'QuotaExceededError') }); t.abort(); return; } return put.apply(this, a); };""")
    page = open_page(context, url)
    add(page, PHOTO)
    check("full storage while writing: the same", said(page, "1 picture not added") and page.evaluate("async () => (await CS.libraryApp.library.items()).length") == 0, page.evaluate("said"))
    context.close()

    context = browser.new_context()
    context.add_init_script("IDBFactory.prototype.open = () => { throw new DOMException('denied', 'SecurityError'); };")
    page = context.new_page()
    page.goto(url + "library.html")
    page.wait_for_selector('[data-role="empty"]:not([hidden])')
    check("no storage at all: says so, and nothing can be added", until(page, "() => document.querySelector('[data-role=\"empty\"]').textContent.includes('cannot be used')") and page.locator('[data-action="add"]').is_disabled())
    context.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--shots", type=Path, help="write screenshots to this directory")
    ap.add_argument("--sections", nargs="+", choices=SECTIONS, default=SECTIONS, metavar="NAME", help=f"run only these: {', '.join(SECTIONS)}")
    args = ap.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with StaticServer() as url, sync_playwright() as p:
        browser = p.chromium.launch()
        if "page" in args.sections:
            main_page(browser.new_context(viewport={"width": 1280, "height": 800}), url, args)
        if "structure" in args.sections:
            structure(browser, url, args)
        if "handover" in args.sections:
            handover(browser.new_context(viewport={"width": 1280, "height": 800}), url, args)
        if "settings" in args.sections:
            settings(browser, url, args)
        if "sharing" in args.sections:
            sharing(browser, url, args)
        if "backup" in args.sections:
            backup(browser, url, args)
            backup_extras(browser, url, args)
        if "tags" in args.sections:
            tags(browser, url, args)
        if "none" in args.sections:
            no_library(browser, url)
        if "full" in args.sections:
            full_storage(browser, url)
        browser.close()
    check("no browser errors", not errors, errors[:5])
    print(f"{sum(results.values())}/{len(results)} passed")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
