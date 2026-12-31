"""Browser check of the component gallery (src/web/components.html): every section draws without an error and
its component reacts. It also is the quickest check of the shared components after a change of them.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_gallery.py [--shots DIR]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from page_clock import follow_page
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout, sync_playwright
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
