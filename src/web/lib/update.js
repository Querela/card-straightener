// @ts-check
/* App updates of the installable build (PWA). The build has a service worker (vite-plugin-pwa; the
 * registerSW.js it adds to each built page registers it). A new version installs in the background
 * and waits; this offers a reload in a toast that stays until answered. Picks are autosaved, so the
 * reload loses nothing. Unbuilt (the bridge, any static server of src/web/) there is no service
 * worker, and this does nothing.
 */

/** Watch for a waiting new version and offer to switch to it. @param {Element} stack the page's .toast-stack */
export function offerUpdates(stack) {
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator)) return;
  const sw = navigator.serviceWorker;
  let asked = false;
  let reloading = false;
  sw.addEventListener('controllerchange', () => {
    if (asked && !reloading) { reloading = true; location.reload(); }
  });

  /** @param {ServiceWorker} waiting */
  function offer(waiting) {
    if (asked || stack.querySelector('.toast--update')) return;
    const el = document.createElement('div');
    el.className = 'toast toast--update toast--actions';
    el.setAttribute('role', 'status');
    el.innerHTML = '<span>A new version is available.</span>'
      + '<button type="button" class="toast__button toast__button--primary" data-update="reload">Reload</button>'
      + '<button type="button" class="toast__button" data-update="later">Later</button>';
    el.addEventListener('click', (e) => {
      const action = /** @type {HTMLElement} */ (e.target).dataset.update;
      if (!action) return;
      if (action === 'reload') {
        asked = true;
        waiting.postMessage({ type: 'SKIP_WAITING' }); // the new worker takes over, then controllerchange reloads
      }
      el.classList.remove('toast--visible');
      setTimeout(() => el.remove(), 300);
    });
    stack.append(el);
    requestAnimationFrame(() => el.classList.add('toast--visible'));
  }

  sw.getRegistration().then((reg) => {
    if (!reg) return; // first visit (registered after load) or unbuilt: nothing to update
    if (reg.waiting && sw.controller) offer(reg.waiting);
    reg.addEventListener('updatefound', () => {
      const w = reg.installing;
      if (!w) return;
      w.addEventListener('statechange', () => {
        if (w.state === 'installed' && sw.controller) offer(w); // installed while an older version runs this page
      });
    });
  }).catch(() => { /* no service worker access (e.g. a sandboxed frame) */ });
}
