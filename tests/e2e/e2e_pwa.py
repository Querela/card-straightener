"""End-to-end check of the installable build (PWA) in headless Chromium: dist/web from `npm run build`.

Not part of the pytest suite. Serves a copy of dist/web on a static server and checks: the manifest
and its icons, the service worker taking control, both pages working offline (reload with the
network off), and the update flow: a changed sw.js (a new release) installs in the background, the
page offers it in a toast that names the version, and *Reload* switches to it.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          npm run build && uv run --group e2e tests/e2e/e2e_pwa.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
from static_server import ROOT, StaticServer

DIST = ROOT / "dist" / "web"
results: dict[str, bool] = {}
errors: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""), flush=True)


def controlled(page) -> bool:
    return page.evaluate("() => !!navigator.serviceWorker.controller")


# Submits a form like the Android share sheet does (docs/plans/19-share-target.md): a navigation POST,
# multipart, the pictures in the field "image", JSON in "json". The pictures are drawn on a canvas: name, width, height, type
# (image/png or image/webp; Chromium cannot encode AVIF from a canvas).
SHARE_JS = """async ({ images, json }) => {
  const dt = new DataTransfer();
  for (const [name, w, h, type] of images) {
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const g = c.getContext('2d');
    g.fillStyle = '#c33'; g.fillRect(0, 0, w, h);
    const blob = await new Promise((r) => c.toBlob(r, type));
    if (blob.type !== type) throw new Error(`canvas made ${blob.type}, not ${type}`);
    dt.items.add(new File([blob], name, { type }));
  }
  const form = document.createElement('form'), more = new DataTransfer();
  for (const [name, text] of Object.entries(json)) more.items.add(new File([text], name, { type: 'application/json' }));
  form.method = 'post';
  form.enctype = 'multipart/form-data';
  form.action = 'share-target';
  for (const [field, { files }] of Object.entries({ image: dt, json: more })) {
    if (!files.length) continue;
    const input = document.createElement('input');
    input.type = 'file'; input.name = field; input.multiple = true;
    input.files = files;
    form.appendChild(input);
  }
  document.body.appendChild(form);
  form.submit();
}"""

OPENED_JS = "(name) => !!(window.CS && CS.app && CS.app.store.getState().image && CS.app.store.getState().image.name === name)"
INBOX_JS = "() => caches.open('cs-share-target').then((c) => c.keys()).then((k) => k.length)"


def share(page, images: list[tuple[str, int, int, str]], json_files: dict[str, dict] | None = None) -> None:
    """Share `images` and JSON from the current page; the library opens."""
    with page.expect_navigation(timeout=10000):
        page.evaluate(SHARE_JS, {"images": [list(i) for i in images], "json": {n: json.dumps(r) for n, r in (json_files or {}).items()}})
    page.wait_for_function("() => window.CS?.libraryApp?.ready", timeout=10000)


def open_with(page, app: str, name: str) -> bool:
    """Choose an app in the dialog; True when the picker shows the picture."""
    page.locator(f'dialog[open] button[value="{app}.html"]').click()
    page.wait_for_url(f"**/{app}.html*")
    try:
        page.wait_for_function(OPENED_JS, arg=name, timeout=10000)
        return True
    except PlaywrightTimeout:
        return False


def deploy(site: Path, version: str | None, later: int) -> None:
    """Another sw.js, as after a release; with `version` a new build. `later`: seconds, as the server compares whole ones."""
    sw = (site / "sw.js").read_text() + f"\n// {later}\n"
    if version:
        about = json.loads((site / "about.json").read_text())
        (site / "about.json").write_text(json.dumps({**about, "version": version, "commit": "f" * 40, "date": f"2099-01-01T00:00:{later:02d}.000Z"}))
        sw, n = re.subn(r'(url:"about\.json",revision:")[^"]*', rf"\g<1>{later}", sw)
        assert n == 1, "about.json is not in the list of sw.js"
    (site / "sw.js").write_text(sw)
    for name in ("sw.js", "about.json"):
        os.utime(site / name, (time.time() + later,) * 2)


def home(page, url: str, name: str) -> None:
    """The home screen (`./`, where installed apps start) leads to the apps; old links of the picker still arrive there."""
    page.goto(url)
    check(f"{name} shows a card for each app and the library", page.locator(".app-card").count() == 5 and page.url == url, page.url)
    page.wait_for_selector(".about-meta:not(:empty)")
    page.click('[data-action="about"]')
    page.wait_for_selector("dialog[open]")
    page.keyboard.press("Escape")
    page.click('.app-card[href="library.html"]')
    page.wait_for_function("() => !!(window.CS && CS.libraryApp && CS.libraryApp.ready)", timeout=10000)
    page.goto(url)
    check(f"{name}: the library opens", True)
    page.click('.app-card[href="bleed.html"]')
    page.wait_for_function("() => !!(window.CS && CS.bleedApp)", timeout=10000)
    page.click(".app-switcher__button")
    page.click('.combo-button__menu[data-combo="apps"] [data-value="home"]')
    page.wait_for_selector(".app-card")
    check(f"{name}: to an app and back", True)
    page.goto(url + "index.html?share-target#y")  # a query that the service worker ignores, so that it works offline too
    page.wait_for_function("() => location.pathname.endsWith('library.html') && !!window.CS?.libraryApp?.ready", timeout=10000)
    check(f"{name} forwards the old address of shared pictures to the library", True, page.url)


def gallery(browser, url: str) -> None:
    """The component gallery is in the build with its example app, but no part of the offline app, and nothing links to it."""
    page = browser.new_page()
    bad: list[str] = []
    page.on("response", lambda r: bad.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.on("pageerror", lambda e: bad.append(str(e)))
    page.goto(url + "components.html")
    page.wait_for_function("() => window.CS && CS.gallery")
    for name in ("wide", "phone"):
        frame = page.locator(f'[data-frame="{name}"]').element_handle().content_frame()
        frame.wait_for_function("() => window.CS && document.querySelector('.combo-button__main') && getComputedStyle(document.querySelector('.toolbar')).display === 'flex'")
    check("gallery: it works in the build, with the example app", not bad, str(bad))
    page.close()
    named = re.compile(r"components\.html|gallery/|assets/(components|layout)-")
    check("gallery: it is not kept for offline use", not named.search((DIST / "sw.js").read_text()))
    pages = [p for p in (*DIST.glob("*.html"), DIST / "manifest.webmanifest", *DIST.glob("assets/shared-*.js")) if p.name != "components.html"]
    linked = [p.name for p in pages if "components.html" in p.read_text()]
    check("gallery: nothing links to it", not linked, str(linked))


def share_target(page, url: str, manifest: dict, ctx) -> None:
    """The share target: the manifest entry, and shared files arriving in the library (also offline)."""
    st = manifest.get("share_target") or {}
    files = (st.get("params") or {}).get("files") or []
    check("manifest: share_target POSTs pictures and JSON to ./share-target",
          st.get("action") == "./share-target" and st.get("method") == "POST" and st.get("enctype") == "multipart/form-data"
          and [(f.get("name"), f.get("accept")[0]) for f in files] == [("image", "image/*"), ("json", "application/json")], json.dumps(st))

    page.goto(url + "picker.html")
    page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=10000)
    share(page, [("shared-a.png", 63, 88, "image/png")])
    page.wait_for_selector("dialog[open]")
    check("share target: one picture asks for the app", "Open shared-a.png" in page.inner_text("dialog[open]"))
    ok = open_with(page, "picker", "shared-a.png")
    size = page.evaluate("() => { const i = CS.app.store.getState().image; return i && [i.width, i.height]; }")
    check("share target: the picker opens it", ok and size == [63, 88], str(size))
    check("share target: the address is cleaned", page.evaluate("() => location.search") == "", page.url)
    check("share target: the inbox is emptied", page.evaluate(INBOX_JS) == 0)
    page.reload()
    page.wait_for_function("() => !!(window.CS && CS.app)", timeout=10000)
    page.wait_for_timeout(500)
    check("share target: a reload opens nothing", page.evaluate("() => !CS.app.store.getState().image"))

    record = {"name": "shared-d.webp", "quad": [[5, 5], [40, 5], [40, 58], [5, 58]]}
    share(page, [("shared-d.webp", 45, 63, "image/webp")], {"shared-d_corners.json": record})
    page.wait_for_selector("dialog[open] .open-in__app--fits")
    ok = open_with(page, "picker", "shared-d.webp")
    page.wait_for_selector("dialog[open]")  # it has no hash
    check("share target: a WebP picture with JSON; the picker offers its corners", ok and "shared-d_corners.json" in page.inner_text("dialog[open]"))
    page.keyboard.press("Escape")

    share(page, [("shared-b.png", 40, 56, "image/png"), ("shared-c.png", 30, 42, "image/png")])
    page.wait_for_selector("dialog[open]")
    asked = page.inner_text("dialog[open]")
    page.keyboard.press("Escape")
    page.wait_for_function(f"async () => (await ({INBOX_JS})()) === 0")
    check("share target: several are asked for once; Cancel leaves nothing", "Add 2 pictures" in asked and page.evaluate("() => CS.libraryApp.projects.length") == 0, asked)

    ctx.set_offline(True)
    share(page, [("shared-b.png", 40, 56, "image/png"), ("shared-c.png", 30, 42, "image/png")])
    page.locator('dialog[open] button[value="add"]').click()
    page.wait_for_function("() => CS.libraryApp.projects.length === 2")
    check("share target: offline, several are added", True)
    share(page, [], {"c.json": {**record, "name": "shared-c.png"}})
    page.wait_for_selector(".toast:has-text('Attached JSON to shared-c.png')")
    check("share target: JSON alone goes to its picture", True)
    share(page, [], {"b-bleed.json": {"app": "bleed", "name": "shared-b.png", "settings": {"width": 4}}})
    page.wait_for_selector(".toast:has-text('Attached JSON to shared-b.png')")
    check("share target: settings of print bleed go to their picture too", True)
    share(page, [])
    page.wait_for_selector(".toast:has-text('passed on no file')")
    check("share target: it says so if no file arrives", page.evaluate("() => location.search") == "", page.url)
    share(page, [("shared-offline.png", 50, 70, "image/png")])
    check("share target: one works offline", open_with(page, "picker", "shared-offline.png"))
    ctx.set_offline(False)


def main() -> int:
    if not (DIST / "sw.js").exists():
        print("needs the build: npm run build", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as td:
        site = Path(td) / "web"
        shutil.copytree(DIST, site)
        with StaticServer(site) as url, sync_playwright() as pw:
            browser = pw.chromium.launch()
            gallery(browser, url)
            ctx = browser.new_context(viewport={"width": 1300, "height": 850})
            page = ctx.new_page()
            # static mode: /api/ping answers 404 and the default backend address is probed; offline, requests fail
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" and not m.text.startswith("Failed to load resource:") else None)
            page.on("pageerror", lambda e: errors.append(str(e)))

            page.goto(url + "picker.html")
            manifest = json.loads((site / "manifest.webmanifest").read_text())
            check("manifest linked from the picker", page.locator('link[rel="manifest"]').count() == 1)
            icons = {i["src"]: (site / i["src"]).exists() for i in manifest["icons"]}
            check("manifest icons exist", all(icons.values()) and any(i.get("purpose") == "maskable" for i in manifest["icons"]), str(icons))
            check("manifest: standalone, starts at the home screen, scope and id ./ (the id keeps installed apps the same app)",
                  manifest["display"] == "standalone" and manifest["start_url"] == "./" and manifest["scope"] == "./" and manifest["id"] == "./")
            check("manifest: the pages of the shortcuts exist", all((site / s["url"]).is_file() for s in manifest["shortcuts"]), str([s["url"] for s in manifest["shortcuts"]]))
            home(page, url, "the home screen")
            page.evaluate("() => navigator.serviceWorker.ready")
            page.reload()  # the first load is not controlled (no clientsClaim): the reload is
            page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=10000)
            check("the service worker controls the page", controlled(page))
            page.goto(url + "bleed.html")
            check("manifest linked from the bleed page", page.locator('link[rel="manifest"]').count() == 1)
            page.goto(url + "lineart.html")
            check("manifest linked from the line art page", page.locator('link[rel="manifest"]').count() == 1)

            share_target(page, url, manifest, ctx)

            ctx.set_offline(True)
            home(page, url, "offline: the home screen")
            page.goto(url + "picker.html")
            page.wait_for_function("() => !!(window.CS && CS.app)", timeout=10000)
            check("offline: the picker loads", page.locator(".toolbar").count() > 0)
            check("offline: static mode at once (controlled by the service worker)", page.locator(".backend-group--static").count() == 1,
                  page.text_content(".backend-group__label") or "")
            page.goto(url + "bleed.html")
            page.wait_for_function("() => !!(window.CS && CS.bleedApp)", timeout=10000)
            check("offline: the bleed page loads", page.locator('[data-role="file"]').count() == 1)
            page.goto(url + "lineart.html")
            page.wait_for_function("() => !!(window.CS && CS.lineart)", timeout=10000)
            check("offline: the line art page loads", page.locator("details[data-step]").count() == 8, str(page.locator("details[data-step]").count()))
            page.goto(url + "info.html")
            page.wait_for_function("() => !!(window.CS && CS.info)", timeout=10000)
            check("offline: the card info page loads", page.locator('[data-tab="values"]').count() == 1)
            page.goto(url + "bleed.html?item=0")
            check("offline: an app opens with a picture of the library in its address", "not in the library" in (page.wait_for_selector(".toast", timeout=5000).text_content() or ""))
            ctx.set_offline(False)

            # any change to sw.js makes the browser install it next to the running one
            page.goto(url + "picker.html")
            page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=10000)
            before = page.evaluate("() => navigator.serviceWorker.controller.scriptURL")
            # the same build once more, e.g. from a server that got a file of the release later: no message
            deploy(site, None, 30)
            page.evaluate("() => navigator.serviceWorker.getRegistration().then((r) => { window.taken = new Promise((ok) => r.addEventListener('updatefound', () => {"
                          " const w = r.installing; w.addEventListener('statechange', () => w.state === 'activated' && ok(true)); })); return r.update(); })")
            page.wait_for_function("() => window.taken", timeout=10000)
            check("the same build again is taken without a message", page.locator(".toast--update").count() == 0)
            # a new release
            deploy(site, "99.1.0", 60)
            page.evaluate("() => navigator.serviceWorker.getRegistration().then((r) => r.update())")
            try:
                page.wait_for_selector(".toast--update", timeout=10000)
                offered = True
            except Exception:
                offered = False
            check("a new version is offered in a toast", offered)
            try:  # the new worker has put its about.json into the cache
                page.wait_for_selector(".toast--update:has-text('A new version is available: v99.1.0.')", timeout=5000)
                named = True
            except PlaywrightTimeout:
                named = False
            check("the toast names the new version", named, page.text_content(".toast--update") or "" if offered else "")
            if offered:
                # another release while the toast is open: it replaces the waiting worker, and Reload must reach the new one
                deploy(site, "99.2.0", 90)
                page.evaluate("() => navigator.serviceWorker.getRegistration().then((r) => { window.firstWaiting = r.waiting; return r.update(); })")
                page.wait_for_function("() => window.firstWaiting.state === 'redundant'", timeout=10000)
                page.wait_for_selector(".toast--update:has-text('v99.2.0.')", timeout=5000)
                check("a release after it: the open toast names that one", page.locator(".toast--update").count() == 1)
                with page.expect_navigation(timeout=10000):
                    page.click('.toast--update [data-update="reload"]')
                page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=10000)
                waiting = page.evaluate("() => navigator.serviceWorker.getRegistration().then((r) => !!r.waiting)")
                check("Reload switches to the new version", not waiting and controlled(page), before)
            browser.close()

    print("browser errors:", errors or "none")
    failed = [k for k, ok in results.items() if not ok]
    print(f"{len(results) - len(failed)}/{len(results)} passed" + (f"; failed: {failed}" if failed else ""))
    return 0 if not failed and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
