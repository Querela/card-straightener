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
# multipart, the files in the field "image". The pictures are drawn on a canvas: name, width, height, type
# (image/png or image/webp; Chromium cannot encode AVIF from a canvas).
SHARE_JS = """async ({ images }) => {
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
  const form = document.createElement('form');
  form.method = 'post';
  form.enctype = 'multipart/form-data';
  form.action = 'share-target';
  const input = document.createElement('input');
  input.type = 'file'; input.name = 'image'; input.multiple = true;
  input.files = dt.files;
  form.appendChild(input);
  document.body.appendChild(form);
  form.submit();
}"""

OPENED_JS = "(name) => !!(window.CS && CS.app && CS.app.store.getState().image && CS.app.store.getState().image.name === name)"
INBOX_JS = "() => caches.open('cs-share-target').then((c) => c.keys()).then((k) => k.length)"


def share(page, images: list[tuple[str, int, int, str]], opened: str) -> bool:
    """Share `images` from the current page; True when the picker opened `opened`."""
    with page.expect_navigation(timeout=10000):
        page.evaluate(SHARE_JS, {"images": [list(i) for i in images]})
    try:
        page.wait_for_function(OPENED_JS, arg=opened, timeout=10000)
        return True
    except Exception:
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
    check(f"{name} shows a card for each app", page.locator(".app-card").count() == 4 and page.url == url, page.url)
    page.wait_for_selector(".about-meta:not(:empty)")
    page.click('[data-action="about"]')
    page.wait_for_selector("dialog[open]")
    page.keyboard.press("Escape")
    page.click('.app-card[href="bleed.html"]')
    page.wait_for_function("() => !!(window.CS && CS.bleedApp)", timeout=10000)
    page.click(".app-switcher__button")
    page.click('.combo-button__menu[data-combo="apps"] [data-value="home"]')
    page.wait_for_selector(".app-card")
    check(f"{name}: to an app and back", True)
    page.goto(url + "index.html?share-target#y")  # a query that the service worker ignores, so that it works offline too
    page.wait_for_function("() => location.pathname.endsWith('picker.html') && !!(window.CS && CS.app)", timeout=10000)
    check(f"{name} forwards old links to the picker", True, page.url)


def share_target(page, url: str, manifest: dict, ctx) -> None:
    """The share target: the manifest entry, and a shared picture opening in the picker (also offline)."""
    st = manifest.get("share_target") or {}
    files = (st.get("params") or {}).get("files") or []
    check("manifest: share_target POSTs multipart images to ./share-target",
          st.get("action") == "./share-target" and st.get("method") == "POST" and st.get("enctype") == "multipart/form-data"
          and len(files) == 1 and files[0].get("name") == "image" and files[0].get("accept") == ["image/*"], json.dumps(st))

    page.goto(url + "picker.html")
    page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=10000)
    gallery = [page.evaluate("(u) => fetch(u).then((r) => r.status)", url + p) for p in ("components.html", "gallery/layout.html")]
    check("the build leaves the component gallery out", gallery == [404, 404], str(gallery))
    ok = share(page, [("shared-a.png", 63, 88, "image/png")], "shared-a.png")
    size = page.evaluate("() => { const i = CS.app.store.getState().image; return i && [i.width, i.height]; }")
    check("share target: the shared picture opens in the picker", ok and size == [63, 88], str(size))
    check("share target: the address is cleaned", page.evaluate("() => location.search") == "", page.url)
    check("share target: the inbox is emptied", page.evaluate(INBOX_JS) == 0)
    page.reload()
    page.wait_for_function("() => !!(window.CS && CS.app)", timeout=10000)
    page.wait_for_timeout(500)
    check("share target: a reload opens nothing", page.evaluate("() => !CS.app.store.getState().image"))

    ok = share(page, [("shared-b.png", 40, 56, "image/png"), ("shared-c.png", 30, 42, "image/png")], "shared-b.png")
    try:
        page.wait_for_selector(".toast:has-text('2 pictures were shared; opened the first (shared-b.png)')", timeout=5000)
        toast = True
    except Exception:
        toast = False
    check("share target: of several pictures the first opens, with a note", ok and toast)

    ok = share(page, [("shared-d.webp", 45, 63, "image/webp")], "shared-d.webp")
    size = page.evaluate("() => { const i = CS.app.store.getState().image; return i && [i.width, i.height]; }")
    check("share target: a WebP picture opens", ok and size == [45, 63], str(size))

    ctx.set_offline(True)
    ok = share(page, [("shared-offline.png", 50, 70, "image/png")], "shared-offline.png")
    check("share target: works offline", ok)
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
            check("offline: the line art page loads", page.locator("details[data-step]").count() == 7, str(page.locator("details[data-step]").count()))
            page.goto(url + "info.html")
            page.wait_for_function("() => !!(window.CS && CS.info)", timeout=10000)
            check("offline: the card info page loads", page.locator('[data-tab="values"]').count() == 1)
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
