"""Browser check of the component gallery (src/web/components.html): every section draws without an error and
its component reacts. It also is the quickest check of the shared components after a change of them.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_gallery.py [--shots DIR]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from page_clock import follow_page
from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeout, sync_playwright
from static_server import StaticServer

results: dict[str, bool] = {}
errors: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)


def says(page: Page, section: str, text: str) -> bool:
    """Until the demo of a section reports `text`."""
    try:
        page.locator(f'#{section} [data-role="report"]', has_text=text).wait_for(timeout=5000)
        return True
    except PlaywrightTimeout:
        return False


def says_in(found: Locator) -> bool:
    """Until it is there."""
    try:
        found.first.wait_for(timeout=5000)
        return True
    except PlaywrightTimeout:
        return False


def layout(browser, page: Page, url: str) -> None:
    """The layout of an app: both frames of the gallery, then the page on its own as a working template."""
    boxes = """() => Object.fromEntries([['bar', '.toolbar'], ['picture', '.viewer'], ['side', '.side-panel'], ['status', '.status-bar'], ['map', '.minimap'], ['tool', '.layout-app__panel']]
      .map(([k, sel]) => { const r = document.querySelector(sel).getBoundingClientRect(); return [k, { x: r.left, y: r.top, right: r.right, bottom: r.bottom }]; }))"""
    numbers = "() => [...document.querySelectorAll('.layout-number')].map((e) => e.textContent).sort().join('')"
    ready = "() => !!(window.CS && CS.layout) && document.querySelectorAll('.layout-number').length === 7"
    legend = page.locator("#layout .gallery__legend li").count()
    for name in ("wide", "phone"):
        frame = page.locator(f'[data-frame="{name}"]').element_handle().content_frame()
        frame.wait_for_function(ready)
        b = frame.evaluate(boxes)
        check(f"layout, {name}: every number of the legend is on the page", frame.evaluate(numbers) == "".join(str(i + 1) for i in range(legend)), frame.evaluate(numbers))
        beside, below = b["side"]["x"] >= b["picture"]["right"] - 1, b["side"]["y"] >= b["picture"]["bottom"] - 1
        check(f"layout, {name}: the side panel is {'beside' if name == 'wide' else 'below'} the picture", (beside, below) == ((True, False) if name == "wide" else (False, True)), str(b))
        check(f"layout, {name}: bars at the edges, tools at the top left, minimap at the bottom left",
              b["bar"]["y"] == 0 and b["bar"]["bottom"] <= b["picture"]["y"] and b["status"]["y"] >= b["side"]["bottom"] - 1
              and b["tool"]["x"] == b["map"]["x"] and b["tool"]["bottom"] < b["map"]["y"], str(b))
        check(f"layout, {name}: the page itself never scrolls", frame.evaluate("() => { const e = document.documentElement; return e.scrollWidth <= innerWidth && e.scrollHeight <= innerHeight; }"))
        frame.click('.side-panel [data-role="collapse"]')
        c = frame.evaluate(boxes)
        check(f"layout, {name}: the folded panel gives its space to the picture", c["picture"]["right"] > b["picture"]["right"] + 200 if name == "wide" else c["picture"]["bottom"] > b["picture"]["bottom"] + 100, str(c))
        frame.click('.side-panel [data-role="collapse"]')

    app = browser.new_page()
    follow_page(app)
    app.on("pageerror", lambda e: errors.append(str(e)))
    app.goto(url + "gallery/layout.html")
    app.wait_for_function(ready)
    app.keyboard.press("n")
    check("layout: without numbers it is a plain app", app.evaluate(numbers) == "" and app.locator(".toast").count() == 0)
    app.click('[data-action="thicker"]')
    app.click('[data-action="thicker"]')
    app.keyboard.press("Control+z")
    check("layout: undo, and the setting follows", app.input_value('[name="border"]') == "50" and app.inner_text('output[for="field-border"]') == "50 px")
    app.click('[data-reset="border"]')
    check("layout: the setting can be reset", app.input_value('[name="border"]') == "40" and not app.locator('[data-reset="border"]').is_visible())
    app.click('[data-action="thicker"]')
    app.keyboard.press("r")
    app.click('dialog[open] [data-panel-action="save"]')
    check("layout: presets, without a choice for an app that has only settings", app.locator('dialog[open] input[type="checkbox"]').count() == 0)
    app.fill('dialog[open] [name="name"]', "Fifty")
    app.click('dialog[open] [value="ok"]')
    app.locator("dialog[open] .presets__use").wait_for()
    app.click('dialog[open] [data-panel-action="built-in"]')
    app.locator(".toast", has_text="Applied Wide").wait_for()
    wide = app.input_value('[name="border"]')
    app.keyboard.press("r")
    app.locator("dialog[open] .presets__row", has_text="Fifty").locator('[data-panel-action="apply"]').click()
    app.locator(".toast", has_text="Applied Fifty").wait_for()
    check("layout: presets are applied, and nothing is kept in the browser", [wide, app.input_value('[name="border"]')] == ["100", "50"] and app.evaluate("() => localStorage.getItem('cs.presets')") is None, wide)
    app.keyboard.press("?")
    check("layout: the help opens", app.locator("dialog[open]").count() == 1)
    app.keyboard.press("Escape")
    with app.expect_download() as got:
        app.keyboard.press("Control+s")
    check("layout: Save", got.value.suggested_filename == "example_border.png", got.value.suggested_filename)

    app.goto(url + "components.html")
    frame = app.locator('[data-frame="wide"]').element_handle().content_frame()
    frame.wait_for_function(ready)
    frame.click('.app-switcher [data-role="toggle"]')
    frame.click('a[data-value="bleed"]')
    try:
        app.wait_for_url(url + "bleed.html", timeout=5000)
    except PlaywrightTimeout:
        pass
    check("layout: links to the apps leave the frame", app.url == url + "bleed.html", app.url)
    app.close()


def follows(browser, url: str) -> None:
    """An open list stays at its button while the page, or the toolbar on a phone, scrolls, and closes with it out of sight."""
    page = browser.new_page(viewport={"width": 900, "height": 700})
    page.goto(url + "components.html")
    page.wait_for_function("() => window.CS && CS.gallery")
    gap = """(sel) => { const m = document.querySelector('.combo-button__menu:not([hidden])'), b = document.querySelector(sel).getBoundingClientRect(); if (!m) return null;
        const r = m.getBoundingClientRect(); return [Math.round(r.left - b.left), Math.round(r.top >= b.bottom ? r.top - b.bottom : b.top - r.bottom)]; }"""
    for name, button, anchor in (("a list", '#combo [data-combo="aid"] [data-role="toggle"]', '#combo [data-combo="aid"]'), ("a menu of an object", '[data-fruit="Pear"]', '[data-fruit="Pear"]')):
        page.locator(button).evaluate("(e) => scrollTo(0, scrollY + e.getBoundingClientRect().top - 300)")
        page.locator(button).click()
        before = page.evaluate(gap, anchor)
        page.evaluate("() => scrollBy(0, 60)")
        page.wait_for_timeout(100)
        after = page.evaluate(gap, anchor)
        check(f"scrolling: {name} stays at its button", before is not None and after == before and before[1] == 4, f"{before} {after}")
        page.evaluate("() => scrollBy(0, 600)")
        try:
            page.wait_for_function("() => !document.querySelector('.combo-button__menu:not([hidden])')", timeout=2000)
            closed = True
        except PlaywrightTimeout:
            closed = False
        check(f"scrolling: {name} closes with its button out of sight", closed)

    page.set_viewport_size({"width": 390, "height": 780})
    page.goto(url + "bleed.html")
    page.click('[data-role="apps"] [data-role="toggle"]')
    left = page.evaluate("() => document.querySelector('[data-role=\"apps\"]').getBoundingClientRect().left")
    page.evaluate("() => { document.querySelector('.toolbar').scrollLeft = 1000; }")
    page.wait_for_timeout(100)
    check("scrolling: a list closes when the toolbar on a phone moves its button away", page.locator(".combo-button__menu:not([hidden])").count() == 0
          and page.evaluate("() => document.querySelector('[data-role=\"apps\"]').getBoundingClientRect().left") < left)
    page.close()


def presets_at_start(browser, url: str) -> None:
    """Every app starts with a preset that was saved earlier: the list is there before the app has its settings."""
    entry = {"description": "", "created": "2026-12-31T10:00:00.000Z", "updated": "2026-12-31T10:00:00.000Z", "settings": {}, "view": {}}
    data = {"format": 1, "defaults": [], "presets": [{**entry, "id": f"preset-{app}", "app": app, "name": f"Mine {app}"} for app in ("picker", "bleed", "lineart", "info")]}
    for app in ("picker", "bleed", "lineart", "info"):
        context = browser.new_context(viewport={"width": 1280, "height": 760})
        context.add_init_script(f"localStorage.setItem('cs.presets', {json.dumps(json.dumps(data))})")
        page, broken = context.new_page(), []
        page.on("pageerror", lambda e, broken=broken: broken.append(str(e)))
        page.goto(f"{url}{app}.html")
        button = page.locator('[data-action="presets"]')
        button.hover()
        title = button.get_attribute("title") or ""
        button.click()
        name = page.locator("dialog[open] .presets__name", has_text=f"Mine {app}")
        try:
            name.wait_for(timeout=10_000)
        except Exception:  # noqa: BLE001 - the check says so
            pass
        check(f"presets: {app} starts with a saved preset", not broken and name.count() == 1 and f"In use: Mine {app}" in title, f"{title} {broken}")
        context.close()


def presets(browser, url: str, shots: Path | None) -> None:
    """The window with the presets of an app, with the example of the gallery."""
    page = browser.new_page(viewport={"width": 1280, "height": 760})
    follow_page(page)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url + "components.html")
    page.wait_for_function("() => window.CS && CS.gallery")
    window, menu = page.locator("dialog[open] .presets"), page.locator("dialog[open] .combo-button__menu:not([hidden])")
    row = lambda name: window.locator(".presets__row", has=page.locator(".presets__name", has_text=name))  # noqa: E731
    note = lambda text: says_in(window.locator(".presets__note", has_text=text))  # noqa: E731
    values = lambda: [page.input_value('#presets [name="border"]'), page.input_value('#presets [name="colour"]'), page.is_checked('#presets [name="grid"]')]  # noqa: E731

    def keep(name: str, view: bool = False, settings: bool = True) -> None:
        window.locator('[data-panel-action="save"]').click()
        page.fill('dialog[open] [name="name"]', name)
        page.set_checked('dialog[open] [name="settings"]', settings)
        page.set_checked('dialog[open] [name="view"]', view)
        page.click('dialog[open] [value="ok"]')

    # saving
    page.click("#presets [data-presets]")
    check("presets: an empty list says what a preset is for", "keeps the settings under a name" in window.inner_text())
    page.keyboard.press("Escape")
    page.fill('#presets [name="border"]', "9")
    page.check('#presets [name="grid"]')
    page.click("#presets [data-presets]")
    window.locator('[data-panel-action="save"]').click()
    check("presets: the name has the focus", page.evaluate("() => document.activeElement.name") == "name")
    page.click('dialog[open] [value="ok"]')
    check("presets: it needs a name", page.locator("dialog[open]", has_text="It needs a name.").count() == 1)
    page.keyboard.press("Escape")
    window.locator('[data-panel-action="save"]').wait_for()
    keep("Calm", view=True)
    check("presets: a saved one is in use, unfolded with what it changes", note("Saved Calm") and row("Calm").locator(".presets__use").count() == 1
          and "4 px" in row("Calm").inner_text() and "9 px" in row("Calm").inner_text() and "Look" not in row("Calm").inner_text(), window.inner_text())
    row("Calm").locator('[data-panel-action="values"]').click()
    check("presets: all values on request, and the focus stays", "Look" in row("Calm").inner_text() and page.evaluate("() => document.activeElement.dataset.panelAction") == "values")
    window.locator('[data-panel-action="save"]').click()
    page.fill('dialog[open] [name="name"]', "calm")
    page.click('dialog[open] [value="ok"]')
    check("presets: each name once", page.locator("dialog[open]", has_text="a preset with this name").count() == 1)
    page.keyboard.press("Escape")
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=shots / "presets.png")

    # applying
    window.locator('[data-panel-action="reset"]').click()
    check("presets: Reset all closes the window and leaves the view", says(page, "presets", "Set: all settings reset") and values() == ["4", "black", True] and window.count() == 0, str(values()))
    page.uncheck('#presets [name="grid"]')
    page.fill('#presets [name="colour"]', "red")
    page.click("#presets [data-presets]")
    row("Calm").locator('[data-panel-action="fold"]').click()
    lines = [row(n).inner_text() for n in ("Calm", "Wide")]
    check("presets: a folded row says how many values are different now", "3 different now" in lines[0] and "Border" not in lines[0] and "1 different now" in lines[1], str(lines))
    if shots:
        page.screenshot(path=shots / "presets-folded.png")
    row("Calm").locator('[data-panel-action="fold"]').click()
    row("Calm").locator('[data-panel-action="how"]').click()
    check("presets: the parts to apply, in the open window", menu.locator('[data-value]').count() == 4 and "Only the 1 changed setting" in menu.inner_text(), menu.inner_text())
    texts = [e.inner_text() for e in menu.locator("[data-value]").all()]
    counts = ["Changes 3 values now", "Changes 1 value now", "Changes 2 values now", "Changes 1 value now"]
    check("presets: each says how many values it changes now", all(c in t for c, t in zip(counts, texts, strict=True)), str(texts))
    if shots:
        page.screenshot(path=shots / "presets-apply.png")
    page.keyboard.press("Escape")
    check("presets: Escape closes only the list", menu.count() == 0 and window.count() == 1)
    marks = row("Calm").locator(".presets__now").all_inner_texts()
    check("presets: how many values are different, also those not listed", marks == ["3 different now", "1 of the 3 different now only under Show all values", "now 4 px", "now off"], str(marks))
    row("Calm").locator('[data-panel-action="values"]').click()
    marks = row("Calm").locator(".presets__now").all_inner_texts()
    check("presets: with all values, each current one that is another", marks == ["3 different now", "now 4 px", "now red", "now off"], str(marks))
    row("Calm").locator('[data-panel-action="how"]').click()
    menu.locator('[data-value="changed"]').click()
    check("presets: only what is changed, over the other settings", says(page, "presets", "Set: changes of preset Calm") and values() == ["9", "red", False], str(values()))
    page.click('.toast--actions .toast__button >> nth=-1')
    check("presets: Undo in the message", says(page, "presets", "Set: earlier settings") and values() == ["4", "red", False], str(values()))
    page.click("#presets [data-presets]")
    row("Calm").locator('[data-panel-action="apply"]').click()
    check("presets: Apply takes everything", says(page, "presets", "Set: preset Calm") and values() == ["9", "black", True], str(values()))
    page.click("#presets [data-presets]")
    row("Calm").locator('[data-panel-action="how"]').click()
    check("presets: nothing to change once it is applied", menu.inner_text().count("Changes nothing now") == 4 and row("Calm").locator(".presets__now").count() == 0, menu.inner_text())
    page.keyboard.press("Escape")
    row("Wide").locator('[data-panel-action="built-in"]').click()
    check("presets: a built-in one", says(page, "presets", "Set: preset Wide") and values() == ["12", "black", True], str(values()))

    # changing the list
    page.click("#presets [data-presets]")
    keep("Only a grid", view=True, settings=False)
    check("presets: one with only the view", note("Saved Only a grid") and "only the view" in row("Only a grid").inner_text() and row("Only a grid").locator('[data-panel-action="how"]').count() == 0)
    row("Calm").locator('[data-panel-action="more"]').click()
    menu.locator('[data-value="remove"]').click()
    check("presets: delete", note("Deleted Calm") and row("Calm").count() == 0)
    window.locator('[data-panel-action="undo"]').click()
    row("Calm").wait_for()
    check("presets: and undo", "1 changed" in row("Calm").inner_text(), window.inner_text())
    row("Calm").locator('[data-panel-action="more"]').click()
    menu.locator('[data-value="rename"]').click()
    page.fill('dialog[open] [name="name"]', "Quiet <b>")
    page.fill('dialog[open] [name="description"]', "For old cards")
    page.click('dialog[open] [value="ok"]')
    row("Quiet <b>").wait_for()
    check("presets: rename and describe", row("Quiet <b>").count() == 1 and row("Calm").count() == 0)
    row("Quiet <b>").locator('[data-panel-action="more"]').click()
    menu.locator('[data-value="update"]').click()
    check("presets: update with the current settings", note("has the current settings now") and row("Quiet <b>").locator(".presets__use").count() == 1)
    row("Quiet <b>").locator('[data-panel-action="more"]').click()
    with page.expect_download() as got:
        menu.locator('[data-value="file"]').click()
    path = got.value.path()
    check("presets: save as file", got.value.suggested_filename == "Quiet _b_-preset.json", got.value.suggested_filename)

    # files
    saved = {"name": "copy.json", "mimeType": "application/json", "buffer": path.read_bytes()}
    page.locator('[data-role="preset-file"]').set_input_files(saved)
    check("presets: a file with what is here already adds nothing", note("No new presets; one is here already"))
    page.locator('[data-role="preset-file"]').set_input_files({"name": "other.json", "mimeType": "application/json", "buffer": b'{"a": 1}'})
    check("presets: a file without presets", note("other.json holds no presets"))
    row("Quiet <b>").locator('[data-panel-action="more"]').click()
    menu.locator('[data-value="remove"]').click()
    note("Deleted")
    page.locator('[data-role="preset-file"]').set_input_files(saved)
    check("presets: a file brings one back", note("Added the preset Quiet <b>") and row("Quiet <b>").count() == 1)

    # a phone
    page.set_viewport_size({"width": 390, "height": 780})
    check("presets: the window fits a phone", page.evaluate("() => { const d = document.querySelector('dialog[open]'); return d.scrollWidth <= d.clientWidth && d.getBoundingClientRect().right <= innerWidth; }"))
    if shots:
        page.screenshot(path=shots / "presets-phone.png")
    page.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shots", type=Path, default=None, help="write a screenshot to this directory")
    args = ap.parse_args()
    with StaticServer() as url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        follow_page(page)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "components.html")
        page.wait_for_function("() => window.CS && CS.gallery")
        ids = page.evaluate("() => CS.gallery.ids")
        empty = [i for i in ids if not page.locator(f"#{i} .gallery__demo > *").count()]
        check("every section has a demo", len(ids) >= 15 and not empty, str(empty))

        layout(browser, page, url)
        follows(browser, url)
        presets(browser, url, args.shots)
        presets_at_start(browser, url)

        page.click('#combo [data-combo="aid"] [data-role="main"]')
        check("combo button: a click takes the next option", says(page, "combo", "Aid: outside"))
        page.click('#combo [data-combo="aid"] [data-role="toggle"]')
        page.click('.combo-button__menu:not([hidden]) [data-value="inside"]')
        check("combo button: the list chooses", says(page, "combo", "Aid: inside"))
        page.click('#combo [data-combo="export"] [data-role="toggle"]')
        menu = page.locator('.combo-button__menu:not([hidden])')
        menu.locator(".combo-button__heading", has_text="Data").click()
        check("split button: a heading cannot be chosen", menu.count() == 1 and says(page, "combo", "Aid: inside"))
        menu.locator('[data-value="settings"]').click()
        check("split button: an entry below a heading can", says(page, "combo", "Saved as settings (not really)") and "Settings" in page.inner_text('#combo [data-combo="export"] [data-role="main"]'))
        page.click('#mode [data-value="look"]')
        check("mode switch: a click chooses", says(page, "mode", "Mode: look"))
        page.keyboard.press("ArrowRight")  # after the last one comes the first
        check("mode switch: the arrow keys too, and the focus goes along", says(page, "mode", "Mode: draw")
              and page.evaluate("() => [document.activeElement.dataset.value, document.activeElement.getAttribute('aria-checked')].join()") == "draw,true")
        page.click('#check [data-role="toggle"]')
        page.click('.combo-button__menu:not([hidden]) [data-value="lines"]')
        check("checklist: stays open", says(page, "check", "points, lines") and page.locator(".combo-button__menu:not([hidden])").count() == 1)
        page.keyboard.press("Escape")
        page.click('#history [data-action="undo"]')
        check("undo: one step", says(page, "history", "2 steps back, 1 forward"))
        busy = page.locator('#busy [data-role="label"]')
        at = lambda: page.evaluate("""() => { const v = document.querySelector('#busy .viewer').getBoundingClientRect(), l = document.querySelector('#busy .viewer__busy').getBoundingClientRect();
            return `${l.top + l.height / 2 < v.top + v.height / 2 ? 'top' : 'bottom'} ${l.left + l.width / 2 > v.left + v.width / 2 ? 'right' : 'left'}`; }""")  # noqa: E731
        first = busy.inner_text(), at()
        page.check('#busy [data-role="loading"]')
        page.check('#busy [data-role="preview"]')
        check("busy label: at the top right, and at the bottom right with a preview there", (first, busy.inner_text(), at()) == (("Drawing…", "top right"), "Loading: 40 %", "bottom right"),
              f"{first} {busy.inner_text()} {at()}")
        page.uncheck('#busy [data-role="working"]')
        check("busy label: hidden when nothing runs", busy.is_hidden())
        page.click('#panel [data-tab-button="two"]')
        check("side panel: the other tab", page.locator('#panel [data-tab="two"]').is_visible() and not page.locator('#panel [data-tab="one"]').is_visible())
        tab = lambda name: page.locator(f'#panel [data-tab-button="{name}"]')  # noqa: E731
        page.keyboard.press("ArrowRight")  # after the last one comes the first
        check("side panel: the arrow keys change the tab", page.locator('#panel [data-tab="one"]').is_visible() and tab("one").evaluate("(e) => e === document.activeElement"))
        check("side panel: a screen reader hears which tab is chosen", [tab(t).get_attribute("aria-selected") for t in ("one", "two")] == ["true", "false"]
              and page.locator('#panel [role="tablist"] > :not([role="tab"])').count() == 0)
        check("the keyboard focus is visible", tab("one").evaluate("(e) => getComputedStyle(e).outlineStyle") == "solid")
        page.click('#stage canvas', position={"x": 60, "y": 60})
        check("movable picture: a click", says(page, "stage", "Click at 60, 60"))
        shown = page.locator(".combo-button__menu:not([hidden])")
        page.keyboard.press("Escape")
        page.click('#object-menu [data-fruit="Apple"]')
        page.click('#object-menu [data-fruit="Pear"]')
        check("menu of an object: the next one replaces it", shown.count() == 1 and "pear" in shown.inner_text(), str(shown.count()))
        page.click('#object-menu [data-fruit="Pear"]')
        check("menu of an object: a second click closes it", shown.count() == 0)
        page.click('#object-menu [data-fruit="Pear"]')
        shown.locator('[data-value="keep"]').click()
        check("menu of an object: reports the object and the entry, and the focus is back", says(page, "object-menu", "Pear: keep") and page.evaluate("() => document.activeElement.dataset.fruit") == "Pear")
        page.click('#toast [data-undo]')
        page.click('.toast--actions .toast__button')
        check("message: its button acts", says(page, "toast", "Brought back"))
        page.click('#toast [data-toast="error"]')
        page.wait_for_selector(".toast--error")
        check("message: announced as an alert", page.locator('.toast--error[role="alert"]').count() == 1)
        page.click('#dialog [data-dialog="ask"]')
        page.click('dialog[open] [value="yes"]')
        check("dialog: the answer arrives", says(page, "dialog", "Answer: yes"))

        apps = browser.new_page()
        follow_page(apps)
        for name in ("picker", "bleed", "lineart", "info", "index"):
            apps.goto(f"{url}{name}.html")
            apps.wait_for_selector('[role="tab"][aria-selected="true"], .app-card', state="attached")
            apps.wait_for_function("() => ![...document.querySelectorAll('[data-history] [data-role=main]')].some((b) => !b.ariaLabel)")  # named with the first drawing
            silent = apps.evaluate("""() => [...document.querySelectorAll('button')].filter((b) => !b.ariaLabel && !/[a-z0-9]{2}/i.test(b.textContent)).map((b) => b.outerHTML.slice(0, 120))""")
            check(f"{name}: every button has a name for screen readers", not silent, str(silent))
            if name != "index":
                gap = lambda: apps.evaluate("() => { const t = document.querySelector('.toolbar'), end = document.querySelector('[data-action=about]').getBoundingClientRect().right; return [Math.round(t.getBoundingClientRect().right - end), t.scrollWidth > t.clientWidth]; }")  # noqa: E731
                wide = gap()
                apps.set_viewport_size({"width": 390, "height": 800})
                narrow = gap()
                apps.set_viewport_size({"width": 1280, "height": 720})
                check(f"{name}: ? and i are at the right end, and scroll with the toolbar on a phone", 0 < wide[0] <= 8 and not wide[1] and narrow[0] < 0 and narrow[1], f"{wide} {narrow}")
        apps.close()

        # a slow or missing server must not delay a dialog, or it opens on top of the next one
        slow = browser.new_page()
        follow_page(slow)
        slow.route("**/third-party.json", lambda route: None)  # never answered
        slow.goto(url + "lineart.html")
        slow.wait_for_function("() => !!(window.CS && CS.lineart)")
        slow.click('[data-action="about"]')
        check("About opens at once, also while its list is loading", slow.locator("dialog.about-dialog[open]").count() == 1 and "Loading" in slow.inner_text("dialog.about-dialog"))
        slow.keyboard.press("Escape")
        slow.click('[data-action="help"]')
        check("the help is then the only dialog", slow.locator("dialog[open]").count() == 1)
        slow.close()
        answers = page.evaluate("""async () => {
          const { createDialog } = await import('./ui/components.js');
          const el = document.body.appendChild(document.createElement('dialog')), dialog = createDialog(el);
          const ask = (title) => dialog.ask({ title, message: '', buttons: [{ label: 'Yes', value: 'yes' }] });
          const all = [dialog.info('Help', ''), ask('First'), ask('Second')];
          const text = el.textContent, wide = el.classList.contains('dialog--wide');
          el.querySelector('button').click();
          const third = ask('Third'); // before the close event of the second one
          await new Promise((r) => setTimeout(r, 50));
          const open = el.open;
          el.querySelector('button').click();
          const out = [...await Promise.all(all), await third, text.includes('Second'), wide, open];
          el.remove();
          return out;
        }""")
        check("a dialog that replaces another one: only its own answer counts", answers == ["", "", "yes", "yes", True, False, True], str(answers))

        page.set_viewport_size({"width": 390, "height": 800})
        check("nothing is wider than a phone", page.evaluate("() => document.documentElement.scrollWidth <= innerWidth"))
        if args.shots:
            args.shots.mkdir(parents=True, exist_ok=True)
            page.set_viewport_size({"width": 1280, "height": 900})
            page.screenshot(path=args.shots / "gallery.png", full_page=True)
        browser.close()
    check("no browser errors", not errors, "; ".join(errors))
    failed = [n for n, ok in results.items() if not ok]
    print(f"{len(results) - len(failed)}/{len(results)} passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
