"""End-to-end check of the installable build (PWA) in headless Chromium: dist/web from `npm run build`.

Not part of the pytest suite. Serves a copy of dist/web on a static server and checks: the manifest
and its icons, the service worker taking control, both pages working offline (reload with the
network off), and the update flow: a changed sw.js (a new release) installs in the background, the
page offers it in a toast, and *Reload* switches to it.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          npm run build && uv run --group e2e tests/e2e/e2e_pwa.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright
from static_server import ROOT, StaticServer

DIST = ROOT / "dist" / "web"
results: dict[str, bool] = {}
errors: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""), flush=True)


def controlled(page) -> bool:
    return page.evaluate("() => !!navigator.serviceWorker.controller")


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

            page.goto(url + "index.html")
            manifest = json.loads((site / "manifest.webmanifest").read_text())
            check("manifest linked from the picker", page.locator('link[rel="manifest"]').count() == 1)
            icons = {i["src"]: (site / i["src"]).exists() for i in manifest["icons"]}
            check("manifest icons exist", all(icons.values()) and any(i.get("purpose") == "maskable" for i in manifest["icons"]), str(icons))
            check("manifest: standalone, start and scope ./", manifest["display"] == "standalone" and manifest["start_url"] == "./" and manifest["scope"] == "./")
            page.evaluate("() => navigator.serviceWorker.ready")
            page.reload()  # the first load is not controlled (no clientsClaim): the reload is
            page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=10000)
            check("the service worker controls the page", controlled(page))
            page.goto(url + "bleed.html")
            check("manifest linked from the bleed page", page.locator('link[rel="manifest"]').count() == 1)

            ctx.set_offline(True)
            page.goto(url + "index.html")
            page.wait_for_function("() => !!(window.CS && CS.app)", timeout=10000)
            check("offline: the picker loads", page.locator(".toolbar").count() > 0)
            check("offline: static mode at once (controlled by the service worker)", page.locator(".backend-group--static").count() == 1,
                  page.text_content(".backend-group__label") or "")
            page.goto(url + "bleed.html")
            page.wait_for_function("() => !!(window.CS && CS.bleedApp)", timeout=10000)
            check("offline: the bleed page loads", page.locator('[data-role="file"]').count() == 1)
            ctx.set_offline(False)

            # a new release: any change to sw.js makes the browser install it next to the running one
            page.goto(url + "index.html")
            page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=10000)
            before = page.evaluate("() => navigator.serviceWorker.controller.scriptURL")
            (site / "sw.js").write_text((site / "sw.js").read_text() + "\n// next release\n")
            page.evaluate("() => navigator.serviceWorker.getRegistration().then((r) => r.update())")
            try:
                page.wait_for_selector(".toast--update", timeout=10000)
                offered = True
            except Exception:
                offered = False
            check("a new version is offered in a toast", offered)
            if offered:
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
