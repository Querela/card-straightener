// @ts-check
/* The official card beside the user's own (plan 44), over the stage of the card info page, with a loupe that magnifies the
 * same region of both. If it is off, only a larger preview of the card that the mouse points at. The pictures are plain
 * addresses: `low` is shown at once, `high` replaces it once the mouse has rested on a card, so that moving over a list
 * does not load large pictures.
 */
import { $ } from '../ui/components.js';

/** @typedef {{key: string, low: string | null, high: string | null, caption: string}} Picture low: null if there is none */
/** @typedef {{mine: string, name: string, card: Picture | null, side: boolean, loupe: boolean}} Shown mine: address of the user's picture; side: beside each other */

const REST_MS = 400;
const LOUPE = { size: 190, zoom: 3, least: 1.5, most: 8, step: 1.25 }; // px, times

/** Where the background of a round loupe lies, so that the point (x, y as shares) is in its middle. @param {number} x @param {number} y @param {{w: number, h: number}} shown px @param {number} zoom @param {number} size px */
export const lens = (x, y, { w, h }, zoom, size) => ({ size: [w * zoom, h * zoom], position: [size / 2 - x * w * zoom, size / 2 - y * h * zoom] });

/** @param {HTMLElement} root @param {{onLoupe: () => void}} on */
export function createCompare(root, on) {
  root.innerHTML = `<div class="compare__bar"><button type="button" class="toolbar__button" data-role="loupe" aria-pressed="false" title="Magnify the same place on both cards (U); the wheel changes how much">Loupe</button></div>
    ${['mine', 'known'].map((who) => `<figure class="compare__figure" data-who="${who}"><div class="compare__card"><img alt="" draggable="false" referrerpolicy="no-referrer"><span class="compare__none">no picture</span><span class="compare__lens" hidden></span></div><figcaption></figcaption></figure>`).join('')}`;
  const peek = Object.assign(document.createElement('div'), { className: 'compare-peek', hidden: true, innerHTML: '<img alt="" referrerpolicy="no-referrer"><p></p>' });
  root.after(peek);
  const loupeButton = $(root, '[data-role="loupe"]'), figures = { mine: $(root, '[data-who="mine"]'), known: $(root, '[data-who="known"]') };
  /** @type {Shown | null} */ let shown = null;
  /** @type {ReturnType<typeof setTimeout> | undefined} */ let resting;
  let current = ''; // the known card whose picture is there
  let zoom = LOUPE.zoom;
  /** @type {{x: number, y: number} | null} of the pointer, as shares of the card */ let at = null;

  loupeButton.addEventListener('click', on.onLoupe);

  function drawLoupe() {
    const active = !!shown?.side && shown.loupe && !!at;
    for (const f of Object.values(figures)) {
      const img = /** @type {HTMLImageElement} */ (f.querySelector('img')), el = $(f, '.compare__lens');
      el.hidden = !active || img.hidden || !img.complete || !img.naturalWidth;
      if (el.hidden || !at) continue;
      const size = Math.min(LOUPE.size, img.clientWidth * 0.8), l = lens(at.x, at.y, { w: img.clientWidth, h: img.clientHeight }, zoom, size);
      Object.assign(el.style, { width: `${size}px`, height: `${size}px`, left: `${at.x * 100}%`, top: `${at.y * 100}%`, backgroundImage: `url("${CSS.escape(img.currentSrc || img.src)}")`,
        backgroundSize: `${l.size[0]}px ${l.size[1]}px`, backgroundPosition: `${l.position[0]}px ${l.position[1]}px` });
    }
  }
  /** @param {PointerEvent} e */
  function follow(e) {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('.compare__card')), box = el?.getBoundingClientRect();
    at = box ? { x: Math.max(0, Math.min(1, (e.clientX - box.left) / box.width)), y: Math.max(0, Math.min(1, (e.clientY - box.top) / box.height)) } : null;
    drawLoupe();
  }
  root.addEventListener('pointermove', follow);
  root.addEventListener('pointerdown', follow); // a finger
  root.addEventListener('pointerleave', () => { at = null; drawLoupe(); });
  root.addEventListener('wheel', (e) => {
    if (!shown?.loupe) return;
    e.preventDefault();
    zoom = Math.max(LOUPE.least, Math.min(LOUPE.most, zoom * (e.deltaY < 0 ? LOUPE.step : 1 / LOUPE.step)));
    drawLoupe();
  }, { passive: false });
  for (const f of Object.values(figures)) {
    const img = /** @type {HTMLImageElement} */ (f.querySelector('img'));
    img.addEventListener('load', drawLoupe);
    img.addEventListener('error', () => { if (f === figures.known) { img.hidden = true; $(f, '.compare__none').hidden = false; } });
  }

  /** @param {Picture} card */
  function showKnown(card) {
    const img = /** @type {HTMLImageElement} */ (figures.known.querySelector('img'));
    $(figures.known, 'figcaption').textContent = card.caption;
    if (current === card.key) return;
    current = card.key;
    img.hidden = !card.low;
    $(figures.known, '.compare__none').hidden = !!card.low;
    if (card.low) img.src = card.low;
    clearTimeout(resting);
    const { high } = card;
    if (high) resting = setTimeout(() => { // first loaded beside it, so that the small one stays until then
      const large = Object.assign(new Image(), { referrerPolicy: 'no-referrer', src: high });
      large.decode().then(() => { if (current === card.key) img.src = high; }, () => {});
    }, REST_MS);
  }

  return {
    /** @param {Shown | null} s null: nothing */
    update(s) {
      shown = s;
      const side = !!s?.side && !!s.card;
      root.hidden = !side;
      loupeButton.setAttribute('aria-pressed', String(!!s?.loupe));
      loupeButton.classList.toggle('toolbar__button--active', !!s?.loupe);
      root.classList.toggle('compare--loupe', !!s?.loupe);
      if (s && side && s.card) {
        const mine = /** @type {HTMLImageElement} */ (figures.mine.querySelector('img'));
        if (mine.getAttribute('src') !== s.mine) mine.src = s.mine;
        $(figures.mine, '.compare__none').hidden = true;
        $(figures.mine, 'figcaption').textContent = s.name;
        showKnown(s.card);
      } else { clearTimeout(resting); current = ''; at = null; }
      const small = !side && s?.card?.low ? s.card : null;
      peek.hidden = !small;
      if (small) {
        const img = /** @type {HTMLImageElement} */ (peek.querySelector('img'));
        if (img.getAttribute('src') !== small.low) img.src = /** @type {string} */ (small.low);
        /** @type {HTMLElement} */ (peek.querySelector('p')).textContent = small.caption;
      }
      drawLoupe();
    },
    get zoom() { return zoom; },
  };
}
