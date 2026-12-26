// @ts-check
/* App updates of the installable build (PWA). The build has a service worker (vite-plugin-pwa; the
 * registerSW.js it adds to each built page registers it). A new version installs in the background
 * and waits; this offers a reload in a toast that stays until answered. Picks are autosaved, so the
 * reload loses nothing. Unbuilt (the bridge, any static server of src/web/) there is no service
 * worker, and this does nothing.
 */

/** @typedef {{version?: string | null, commit?: string | null, date?: string | null}} Build the fields of about.json used here */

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

/**
 * What to do about a waiting service worker. A phone can get the files of a release from servers that are not all up to
 * date yet: then the same build is installed a second time, or even the one before.
 * @param {Build | null} here the running build @param {Build[]} installed the builds in the caches, the running one too
 * @returns {{action: 'offer' | 'take' | 'ignore', next: Build | null}} take: the same build, no need to ask or to reload
 */
export function whatWaits(here, installed) {
  if (!here?.date || !installed.length) return { action: 'offer', next: null }; // not known
  const now = here.date;
  const newer = installed.filter((b) => b.date && b.date > now).sort((a, b) => String(a.date).localeCompare(String(b.date)));
  if (newer.length) return { action: 'offer', next: newer[newer.length - 1] };
  return { action: installed.every((b) => b.date === now) ? 'take' : 'ignore', next: null };
}

/** about.json of this page's own build (its service worker answers), or null. @returns {Promise<Build | null>} */
async function runningBuild() {
  try {
    const r = await fetch('about.json');
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
}

/** about.json of all builds in the cache of the service workers. The waiting one has put its copy there, so this needs
 * no network. Other apps of the same address are left out. @param {string} scope @returns {Promise<Build[]>} */
async function installedBuilds(scope) {
  const out = [];
  for (const name of await caches.keys()) {
    if (!name.includes('precache')) continue;
    const cache = await caches.open(name);
    for (const req of await cache.keys()) {
      if (req.url.split('?')[0] === `${scope}about.json`) out.push(await (await cache.match(req))?.json());
    }
  }
  return out.filter(Boolean);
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

  /** A new worker waits. @param {ServiceWorkerRegistration} reg */
  async function waits(reg) {
    const here = await runningBuild();
    const { action, next } = whatWaits(here, await installedBuilds(reg.scope).catch(() => []));
    if (action === 'take') reg.waiting?.postMessage({ type: 'SKIP_WAITING' }); // nothing changes for the page
    if (action === 'offer') offer(reg, updateText(next, here));
  }

  /** @param {ServiceWorkerRegistration} reg @param {string} text */
  function offer(reg, text) {
    if (asked) return;
    const open = stack.querySelector('.toast--update [data-role="text"]');
    if (open) { open.textContent = text; return; } // one more release meanwhile
    const el = document.createElement('div');
    el.className = 'toast toast--update toast--actions';
    el.setAttribute('role', 'status');
    el.innerHTML = `<span data-role="text">${text}</span>`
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
    requestAnimationFrame(() => el.classList.add('toast--visible'));
  }

  sw.getRegistration().then((reg) => {
    if (!reg) return; // first visit (registered after load) or unbuilt: nothing to update
    if (reg.waiting && sw.controller) waits(reg);
    reg.addEventListener('updatefound', () => {
      const w = reg.installing;
      if (!w) return;
      w.addEventListener('statechange', () => {
        if (w.state === 'installed' && sw.controller) waits(reg); // installed while an older version runs this page
      });
    });
  }).catch(() => { /* no service worker access (e.g. a sandboxed frame) */ });
}
