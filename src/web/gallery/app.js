// @ts-check
/* The component gallery: builds the page from the sections in sections.js. */
import { createDialog, createToasts, esc } from '../ui/components.js';
import { SECTIONS } from './sections.js';

/** @param {string} sel @returns {any} */
const $ = (sel) => document.querySelector(sel);
const page = { toasts: createToasts($('[data-role="toasts"]')), dialog: createDialog($('[data-role="dialog"]')) };

$('[data-role="nav"]').innerHTML = SECTIONS.map((s) => `<a class="gallery__link" href="#${s.id}">${esc(s.name)}</a>`).join('');
for (const s of SECTIONS) {
  const el = document.createElement('section');
  el.className = 'gallery__section';
  el.id = s.id;
  el.innerHTML = `<h2 class="gallery__heading">${esc(s.name)}</h2><p class="gallery__when">${s.when}</p>
    <div class="gallery__demo">${s.html}</div>${s.code ? `<pre class="gallery__code">${esc(s.code)}</pre>` : ''}`;
  $('[data-role="sections"]').append(el);
  const demo = /** @type {HTMLElement} */ (el.querySelector('.gallery__demo'));
  if (s.run) s.run(demo, page);
}
if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView(); // the sections were not there yet

/** For the end-to-end test. */
/** @type {any} */ (globalThis).CS = { gallery: { ids: SECTIONS.map((s) => s.id) } };
