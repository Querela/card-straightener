"""Continue in ▾ in the end-to-end tests of the apps that need a backend; the whole way is in e2e_library.py."""

from __future__ import annotations

KEPT_JS = """async () => { const db = await new Promise((r) => { const q = indexedDB.open('cs-library'); q.onsuccess = () => r(q.result); });
  const all = await new Promise((r) => { const q = db.transaction('items').objectStore('items').getAll(); q.onsuccess = () => r(q.result); }); db.close();
  return all.filter((i) => !i.removed && i.made).map((i) => ({ ...i, source: all.find((p) => p.id === i.parent)?.name })); }"""


def keep_in_library(page) -> tuple[str, list]:
    """Continue in ▾ Only keep in library: what the menu said, and the results that are there then."""
    page.locator('.combo-button[data-combo="continue"] button').click()
    menu = page.locator('.combo-button__menu[data-combo="continue"]')
    menu.wait_for(state="visible")
    text = menu.inner_text()
    page.evaluate("() => document.querySelector('[data-role=\"toasts\"]').replaceChildren()")  # one of the time before says the same
    menu.locator('[data-value="keep"]').click()
    page.locator(".toast", has_text="in the library").last.wait_for()
    return text, page.evaluate(KEPT_JS)
