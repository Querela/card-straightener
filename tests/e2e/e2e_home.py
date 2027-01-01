"""Browser check of the home screen (src/web/index.html): what the apps can do (plan 56), and the QR code (plan 38). The
code in a screenshot is read like a phone would, and must hold the address that the page is opened at.

With the backend (card-straightener webapp on a free port) and with a static server; another domain is simulated by a
browser that resolves every example.org name to this computer.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_home.py [--shots DIR]
"""

from __future__ import annotations

import argparse
import io
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import zxingcpp
from page_clock import follow_page
from PIL import Image
from playwright.sync_api import Page, sync_playwright
from static_server import StaticServer

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = "https://cards.example.net/app/"  # CS_PUBLIC_URL of the backend here
BUTTON = '[data-action="share-address"]'
DIALOG = "dialog.share-dialog[open]"
results: dict[str, bool] = {}
errors: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)


def start_backend(folder: Path) -> tuple[subprocess.Popen, int]:
    """The bridge with an empty picture folder, once it answers."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cmd = [sys.executable, "-m", "card_straightener", "webapp", str(folder), "--port", str(port), "--annotations", str(folder / "a.jsonl")]
    proc = subprocess.Popen(cmd, cwd=ROOT, env=os.environ | {"CS_PUBLIC_URL": PUBLIC}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/about.json", timeout=2).close()
            return proc, port
        except OSError:
            time.sleep(0.2)
    proc.kill()
    raise RuntimeError("the backend did not start")


def read_code(page: Page) -> str:
    """The text of the QR code in a screenshot of the window ('' if it cannot be read)."""
    found = zxingcpp.read_barcodes(Image.open(io.BytesIO(page.screenshot())).convert("RGB"))
    return found[0].text if len(found) == 1 else ""


def open_dialog(page: Page, url: str) -> None:
    with page.expect_response("**/about.json"):
        page.goto(url)
    page.click(BUTTON)
    page.wait_for_selector(DIALOG)


def shows(page: Page, name: str, address: str, note: str) -> None:
    """The dialog has the address as code, text and link, and the note."""
    page.locator(f"{DIALOG} .share-dialog__address", has_text=address).wait_for(timeout=5000)
    link = page.locator(f"{DIALOG} .share-dialog__address")
    check(f"{name}: the text and the link are the address", (link.inner_text(), link.get_attribute("href")) == (address, address), link.inner_text())
    got = read_code(page)
    check(f"{name}: the code can be read and has the same address", got == address, got)
    notes = " ".join(page.locator(f"{DIALOG} .share-dialog__note").all_inner_texts())
    check(f"{name}: {'says why' if note else 'no note'}", (note in notes) if note else not notes, notes)


def opening_and_closing(page: Page) -> None:
    page.keyboard.press("Escape")
    check("Esc closes, and the focus is back on the button", page.locator(DIALOG).count() == 0 and page.evaluate(f"() => document.activeElement.matches('{BUTTON}')"))
    page.keyboard.press("Enter")
    check("the keyboard opens it", page.locator(DIALOG).count() == 1)
    page.click(f"{DIALOG} .dialog__close")
    check("✕ closes", page.locator(DIALOG).count() == 0)
    page.click(BUTTON)
    page.mouse.click(5, 5)
    check("a click outside closes", page.locator(DIALOG).count() == 0)


def lengths(page: Page) -> None:
    """Addresses of every kind of code: with the card (levels H, Q), without it (M, L), and one that is too long."""
    show = """async (href) => {
      const [{ openShareAddress }, { createDialog }] = await Promise.all([import('./home/share-address.js'), import('./ui/components.js')]);
      openShareAddress(createDialog(document.querySelector('.share-dialog')), href, null);
    }"""
    for n in (20, 44, 58, 84, 119, 151, 213, 271):
        address = ("https://example.org/" + "a1-" * 100)[:n - 1] + "/" if n > 20 else "https://example.org/"
        page.evaluate(show, address)
        page.wait_for_function("(a) => document.querySelector('.share-dialog__address')?.textContent === a", arg=address)
        got, card = read_code(page), page.locator(f"{DIALOG} use").count() == 1
        check(f"an address of {n} bytes can be read, {'with' if n <= 151 else 'without'} the card", got == address and card == (n <= 151), f"{got!r}, card {card}")
    page.evaluate(show, "https://example.org/" + "a" * 300 + "/")
    check("too long: only the address, with a note", page.locator(f"{DIALOG} svg").count() == 0 and "too long" in page.inner_text(DIALOG))
    page.keyboard.press("Escape")


def layout(page: Page, shots: Path | None) -> None:
    """The place in the footer and the size of the dialog, wide and on a phone."""
    boxes = """() => { const r = (s) => document.querySelector(s).getBoundingClientRect(), b = r('.home__qr'), m = r('.home__made'), f = r('.home__footer');
      return { right: f.right - b.right, centre: Math.abs((m.left + m.right) / 2 - innerWidth / 2), below: b.top >= m.bottom, sideways: document.documentElement.scrollWidth > innerWidth }; }"""
    fits = """() => { const d = document.querySelector('.share-dialog'), c = d.querySelector('svg').getBoundingClientRect(), a = d.querySelector('.share-dialog__address').getBoundingClientRect();
      const r = d.getBoundingClientRect();
      return { code: c.width, all: c.top >= 0 && a.bottom <= innerHeight && d.scrollHeight <= d.clientHeight + 1, full: r.width === innerWidth && r.height === innerHeight, colour: getComputedStyle(d).backgroundColor }; }"""
    for name, width, height, least in (("wide", 1280, 720, 380), ("low window", 1000, 480, 200), ("phone", 390, 800, 320)):
        page.set_viewport_size({"width": width, "height": height})
        b = page.evaluate(boxes)
        if name == "phone":
            check("phone: the button is below the other lines, nothing sticks out", b["below"] and not b["sideways"], str(b))
        else:
            check(f"{name}: the button is at the right end, the line stays in the middle", abs(b["right"]) < 1 and b["centre"] < 8, str(b))
        if shots:
            page.screenshot(path=shots / f"home-{name.split()[0]}.png", full_page=True)
        page.click(BUTTON)
        f = page.evaluate(fits)
        check(f"{name}: the code is large, and the address is visible without scrolling", f["code"] >= least and f["all"], str(f))
        check(f"{name}: the code can be read", read_code(page) != "")
        if name == "phone":
            check("phone: the dialog fills the screen in white", f["full"] and f["colour"] == "rgb(255, 255, 255)", str(f))
        if shots:
            page.screenshot(path=shots / f"dialog-{name.split()[0]}.png")
        page.keyboard.press("Escape")


TILES = "() => [...document.querySelectorAll('.app-tile')].map((t) => { const r = t.getBoundingClientRect(); return [r.left, r.width, r.height].map(Math.round); })"
PANEL = """() => { const b = document.querySelector('[data-features][aria-expanded="true"]').getBoundingClientRect(), e = document.querySelector('.features'), p = e.getBoundingClientRect();
  const tip = p.left + e.clientLeft + parseFloat(getComputedStyle(e, '::before').left), tile = e.previousElementSibling.getBoundingClientRect();
  return { below: p.top >= b.bottom, gap: p.top - tile.bottom, off: tip - (b.left + b.width / 2), middle: tip - (p.left + p.width / 2), button: b.top >= 0 && b.bottom <= innerHeight,
    bottom: innerHeight - p.bottom, wide: p.width, sideways: document.documentElement.scrollWidth > innerWidth }; }"""
SETTLED = "() => new Promise((done) => { let last = -1, same = 0; const step = () => { same = scrollY === last ? same + 1 : 0; last = scrollY; if (same > 8) done(true); else requestAnimationFrame(step); }; step(); })"


def features(page: Page, url: str, shots: Path | None) -> None:
    """The panel with what an app can do: its place, one at a time, keyboard, and the tiles around it."""
    page.goto(url)
    button, panel = (lambda app: page.locator(f'[data-features="{app}"]')), page.locator(".features")
    apps = [b.get_attribute("data-features") for b in page.locator("[data-features]").all()]
    for name, width, height in (("wide", 1280, 800), ("between", 1000, 800), ("narrow", 860, 800), ("phone", 390, 800)):
        page.set_viewport_size({"width": width, "height": height})
        covered = page.evaluate("""() => [...document.querySelectorAll('.app-tile')].filter((t) => { const r = document.createRange(); r.selectNodeContents(t.querySelector('.app-card__needs'));
          const a = r.getBoundingClientRect(), b = t.querySelector('button').getBoundingClientRect(); return a.right > b.left && a.left < b.right && a.bottom > b.top && a.top < b.bottom; }).length""")
        check(f"{name}: no button covers the text", covered == 0, str(covered))
        before = page.evaluate(TILES)
        for app in apps:
            button(app).click()
            page.evaluate(SETTLED)
            p = page.evaluate(PANEL)
            good = panel.count() == 1 and p["below"] and abs(p["gap"] - (12 if name == "phone" else 18)) < 1 and p["button"] and not p["sideways"]
            check(f"{name}, {app}: the panel is below its row, and the button stays in sight", good, str(p))
            check(f"{name}, {app}: the arrow is {'in the middle' if name == 'phone' else 'below the button'}", abs(p["middle" if name == "phone" else "off"]) < 1.5, str(p))
            check(f"{name}, {app}: the tiles keep their places and sizes", page.evaluate(TILES) == before)
            if shots:
                page.screenshot(path=shots / f"features-{app}-{name}.png", full_page=True)
        check(f"{name}: the panel fits into the window" if name == "wide" else f"{name}: the last panel is open", name != "wide" or p["bottom"] >= 0, str(p))
        button(apps[-1]).click()
        check(f"{name}: a second click closes it", panel.count() == 0)

    page.set_viewport_size({"width": 1280, "height": 800})
    button("lineart").focus()
    page.keyboard.press("Enter")
    check("features: the keyboard opens it, and the page stays", panel.count() == 1 and page.url == url)
    page.keyboard.press("Tab")
    check("features: Tab goes on into the panel", page.evaluate("() => document.activeElement.matches('.features__close')"))
    page.keyboard.press("Escape")
    check("features: Esc closes, and the focus is back on the button", panel.count() == 0 and page.evaluate("() => document.activeElement.dataset.features") == "lineart")
    button("info").click()
    page.locator(".features__close").click()
    check("features: ✕ closes", panel.count() == 0 and button("info").get_attribute("aria-expanded") == "false")
    button("lineart").click()
    page.keyboard.press("Tab")
    page.click(BUTTON)
    page.keyboard.press("Escape")
    check("features: Esc in a dialog closes only the dialog", page.locator(DIALOG).count() == 0 and panel.count() == 1)

    # on a page of its own: without a backend the apps log that they found none
    other = page.context.browser.new_page()
    other.goto(url)
    other.click('[data-features="lineart"]')
    other.click(".features__open")
    other.wait_for_url("**/lineart.html")
    other.goto(url)
    other.click('.app-card[href="bleed.html"]')
    other.wait_for_url("**/bleed.html")
    other.close()
    check("features: the panel and the tile open the app", True)


def wake_lock(page: Page) -> None:
    """The screen stays on while the dialog is open (the browser's part is replaced by a counter)."""
    page.evaluate("""() => { window.locks = []; Object.defineProperty(navigator, 'wakeLock', { configurable: true, value: { request: async (kind) => {
      const lock = { kind, held: true, release: async () => { lock.held = false; } }; locks.push(lock); return lock; } } }); }""")
    page.click(BUTTON)
    page.wait_for_function("() => locks.length === 1 && locks[0].held && locks[0].kind === 'screen'")
    page.keyboard.press("Escape")
    page.wait_for_function("() => !locks[0].held")
    page.evaluate("() => { navigator.wakeLock.request = async () => { throw new DOMException('no', 'NotAllowedError'); }; }")
    page.click(BUTTON)
    check("the screen is kept on until the dialog closes; a refusal changes nothing", page.locator(f"{DIALOG} svg").count() == 1)
    page.keyboard.press("Escape")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shots", type=Path, help="save screenshots in this folder")
    args = ap.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp, StaticServer() as static, sync_playwright() as p:
        backend, port = start_backend(Path(tmp))
        browser = p.chromium.launch(args=["--host-resolver-rules=MAP *.example.org 127.0.0.1"])
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            follow_page(page)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "about.json" not in m.location.get("url", "") else None)

            open_dialog(page, f"http://127.0.0.1:{port}/")
            shows(page, "on this computer", PUBLIC, "public site")
            opening_and_closing(page)
            layout(page, args.shots)
            page.set_viewport_size({"width": 1280, "height": 720})
            wake_lock(page)

            address = f"http://cards.example.org:{port}/"
            open_dialog(page, address + "index.html?utm_x=1#top")
            shows(page, "another domain", address, "")
            check("another domain: no wake lock over http, and no error", not page.evaluate("() => isSecureContext || 'wakeLock' in navigator"))

            page.keyboard.press("Escape")
            open_dialog(page, static)
            built = page.request.get(static + "about.json").ok  # only with E2E_WEB_ROOT=dist/web
            shows(page, "static server", "https://querela.github.io/card-straightener/" if built else static, "public site" if built else "only works on this computer")
            page.keyboard.press("Escape")
            features(page, static, args.shots)
            page.goto(static)
            if not built:  # the build has no modules of its own to import
                lengths(page)
        finally:
            browser.close()
            backend.terminate()
            backend.wait(timeout=10)
    check("no browser errors", not errors, "; ".join(errors))
    failed = [n for n, ok in results.items() if not ok]
    print(f"{len(results) - len(failed)}/{len(results)} passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
