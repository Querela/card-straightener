// What an app can do: a panel below the row of its tile (features.js), one at a time. It stands directly after its tile in the
// document, also for the keyboard; the grid moves the later tiles of the row above it (grid-auto-flow: dense).
import { $$, APPS, esc, LIBRARY } from '../ui/components.js';
import { FEATURES } from './features.js';

/** @param {string[]} items */
const list = (items) => `<ul class="features__list">${items.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>`;

/** @param {typeof APPS[number]} app */
function panelHTML(app) {
  const { results, goodFor, also } = FEATURES[app.id];
  // on a phone three in a row, or two where three would leave one alone
  return `<button type="button" class="dialog__close features__close" title="Close (Esc)" aria-label="Close">✕</button>
    <h2 class="features__heading">What you can get</h2>
    <ul class="features__results${results.length % 3 ? ' features__results--pairs' : ''}">${results.map(([name, note, drawing]) =>
    `<li class="features__result"><span class="features__picture">${drawing}</span><strong>${esc(name)}</strong><span class="features__note">${esc(note)}</span></li>`).join('')}</ul>
    <div class="features__lists">
      <div><h2 class="features__heading">Good for</h2>${list(goodFor)}</div>
      <div><h2 class="features__heading">Also</h2>${list(also)}</div>
    </div>
    <a class="features__open" href="${app.page}">Open ${esc(app.name)}</a>`;
}

/** Connect the buttons of the tiles. @param {HTMLElement} root the grid with the tiles */
export function mountFeatures(root) {
  const panel = Object.assign(document.createElement('section'), { className: 'features', id: 'features' });
  /** @type {HTMLElement | null} the button whose panel is open */ let opened = null;

  /** The arrow below the middle of the button. */
  function point() {
    if (!opened) return;
    const b = opened.getBoundingClientRect();
    panel.style.setProperty('--tip', `${b.left + b.width / 2 - panel.getBoundingClientRect().left - panel.clientLeft}px`);
  }
  function close() {
    if (!opened) return;
    const focus = panel.contains(document.activeElement);
    panel.remove();
    opened.setAttribute('aria-expanded', 'false');
    opened.removeAttribute('aria-controls');
    if (focus) opened.focus({ preventScroll: true });
    opened = null;
  }
  /** @param {HTMLElement} button */
  function open(button) {
    const app = /** @type {typeof APPS[number]} */ ([...APPS, LIBRARY].find((a) => a.id === button.dataset.features));
    const before = button.getBoundingClientRect().top;
    close();
    opened = button;
    button.setAttribute('aria-expanded', 'true');
    button.setAttribute('aria-controls', panel.id);
    panel.setAttribute('aria-label', `What ${app.name} can do`);
    panel.innerHTML = panelHTML(app);
    /** @type {HTMLElement} */ (button.parentElement).after(panel);
    point();
    scrollBy(0, button.getBoundingClientRect().top - before); // a panel above is gone: the button stays below the mouse

    // show the panel, but never scroll its button away
    const space = 12, { top } = button.getBoundingClientRect();
    const by = Math.min(panel.getBoundingClientRect().bottom + space - innerHeight, top - space);
    if (by > 0) scrollBy({ top: by, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }

  for (const button of $$(root, '[data-features]')) button.addEventListener('click', () => (button === opened ? close() : open(button)));
  panel.addEventListener('click', (e) => { if (/** @type {Element} */ (e.target).closest('.features__close')) close(); });
  addEventListener('keydown', (e) => { if (e.key === 'Escape' && !document.querySelector('dialog[open]')) close(); });
  addEventListener('resize', point);
}
