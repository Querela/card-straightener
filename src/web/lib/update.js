// @ts-check
/* App updates of the installable build (PWA). The build has a service worker (vite-plugin-pwa; the
 * registerSW.js it adds to each built page registers it). A new version installs in the background
 * and waits; this offers a reload in a toast that stays until answered. Picks are autosaved, so the
 * reload loses nothing. Unbuilt (the bridge, any static server of src/web/) there is no service
 * worker, and this does nothing.
 */

/** @typedef {{version?: string | null, commit?: string | null}} Build the fields of about.json used here */

/**
 * The toast's text: the new version, with its commit when the version number is the same as here (a release
 * without a bump). Without the information, or when it describes this very build, no version is named.
 * @param {Build | null} next @param {Build | null} here
 */
export function updateText(next, here) {
  const same = !!here && !!next && next.version === here.version;
  if (!next || !next.version || (same && (!next.commit || next.commit === here.commit))) return 'A new version is available.';
  return `A new version is available: v${next.version}${same && next.commit ? ` (${next.commit.slice(0, 7)})` : ''}.`;
}

/** about.json, or null (offline, not served). @param {string} url @param {RequestCache} cache @returns {Promise<Build | null>} */
async function build(url, cache) {
  try {
    const r = await fetch(url, { cache });
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
}

/** Watch for a waiting new version and offer to switch to it. @param {Element} stack the page's .toast-stack */
export function offerUpdates(stack) {
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator)) return;
  const sw = navigator.serviceWorker;
  let asked = false;
  let reloading = false;
  sw.addEventListener('controllerchange', () => {
    if (asked && !reloading) { reloading = true; location.reload(); }
  });

  /** @param {ServiceWorkerRegistration} reg */
  function offer(reg) {
    if (asked || stack.querySelector('.toast--update')) return;
    const el = document.createElement('div');
    el.className = 'toast toast--update toast--actions';
    el.setAttribute('role', 'status');
    el.innerHTML = `<span data-role="text">${updateText(null, null)}</span>`
      + '<button type="button" class="toast__button toast__button--primary" data-update="reload">Reload</button>'
      + '<button type="button" class="toast__button" data-update="later">Later</button>';
    el.addEventListener('click', (e) => {
      const action = /** @type {HTMLElement} */ (e.target).dataset.update;
      if (!action) return;
      if (action === 'reload') {
        asked = true;
        // The new worker takes over, then controllerchange reloads. Looked up now: a release after the one that
        // opened the toast has replaced its worker.
        reg.waiting?.postMessage({ type: 'SKIP_WAITING' });
      }
      el.classList.remove('toast--visible');
      setTimeout(() => el.remove(), 300);
    });
    stack.append(el);
    // Name the version once it is known (the toast does not wait for it). This page's service worker answers
    // about.json with its own, old copy; the query is not in its cache, so that request reaches the server.
    Promise.all([build('about.json?latest', 'no-store'), build('about.json', 'default')]).then(([next, here]) => {
      const text = el.querySelector('[data-role="text"]');
      if (text) text.textContent = updateText(next, here);
    });
    requestAnimationFrame(() => el.classList.add('toast--visible'));
  }

  sw.getRegistration().then((reg) => {
    if (!reg) return; // first visit (registered after load) or unbuilt: nothing to update
    if (reg.waiting && sw.controller) offer(reg);
    reg.addEventListener('updatefound', () => {
      const w = reg.installing;
      if (!w) return;
      w.addEventListener('statechange', () => {
        if (w.state === 'installed' && sw.controller) offer(reg); // installed while an older version runs this page
      });
    });
  }).catch(() => { /* no service worker access (e.g. a sandboxed frame) */ });
}
