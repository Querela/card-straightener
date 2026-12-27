// @ts-check
/* The side panel of the card info page: the values, each beside the piece of the card it was read from. */
import { createSettingHelp, esc, settingRow } from '../ui/components.js';
import { EYE_ICONS } from '../ui/icons.js';
import { CLEAR, GROUPS, LINE_WIDTH, notFound, shownOf, withBox } from './values.js';

/** @typedef {import('./values.js').Entry} Entry */

const PIECE = { w: 124, h: 40 }; // px

/** @param {string} what data attribute @param {string} name */
const eye = (what, name) => `<button type="button" class="info-eye" ${what} aria-label="Hide the box: ${esc(name)}">${EYE_ICONS}</button>`;

/**
 * The settings of the drawing, below the values.
 * @param {HTMLElement} root @param {(width: number) => void} onWidth
 */
export function createDrawing(root, onWidth) {
  root.innerHTML = `<h3 class="setting-heading">Drawing</h3>${settingRow({ name: 'width', label: 'Line width', kind: 'range', min: LINE_WIDTH.min, max: LINE_WIDTH.max, by: LINE_WIDTH.step,
    title: 'Of the boxes and the lines to their labels, e.g. thinner on a small card' })}`;
  const range = /** @type {HTMLInputElement} */ (root.querySelector('[name="width"]')), reset = /** @type {HTMLButtonElement} */ (root.querySelector('[data-reset]'));
  createSettingHelp(root);
  range.addEventListener('input', () => onWidth(Number(range.value)));
  reset.addEventListener('click', () => onWidth(1));
  return {
    /** @param {number} width */
    update(width) {
      if (Number(range.value) !== width) range.value = String(width);
      /** @type {HTMLOutputElement} */ (root.querySelector('output')).textContent = `${width}×`;
      reset.hidden = width === 1;
    },
  };
}

/** How clear a value is. @param {Entry} e */
function dot(e) {
  if (e.value === null) return '<span class="info-dot info-dot--none" title="Unknown"></span>';
  if (e.similarity === null) return '<span></span>';
  const clear = e.similarity >= CLEAR, text = `${clear ? 'Clear' : 'Less clear, better check it'}: similarity ${e.similarity.toFixed(2)} (1 = the same)`;
  return `<span class="info-dot info-dot--${clear ? 'clear' : 'weak'}" role="img" aria-label="${text}" title="${text}"></span>`;
}

/**
 * @param {HTMLElement} root
 * @param {{onChoose: (i: number) => void, onHover: (i: number) => void, onEye: (id: string) => void, onGroup: (group: string) => void}} on
 */
export function createPanel(root, on) {
  /** @type {Entry[] | null} */ let built = null;

  /** @param {Entry} e @param {number} i */
  function row(e, i) {
    const value = e.value === null ? '<i class="info-row__unknown">unknown</i>' : `${e.color ? `<span class="info-row__color" style="background:${esc(e.color)}"></span>` : ''}${esc(e.value)}`;
    return `<li class="info-row${e.group === 'card' ? ' info-row--short' : ''}" data-entry="${i}">
      <button type="button" class="info-row__main" data-choose="${i}" aria-pressed="false"${e.box ? '' : ' disabled'} title="${e.box ? 'Show only this one on the card' : ''}">
        ${e.group === 'card' ? '' : `<span class="info-row__piece">${e.box ? `<canvas data-piece="${i}"></canvas>` : '–'}</span>`}
        <span class="info-row__text"><span class="info-row__label">${esc(e.label)}</span><span class="info-row__value">${value}</span></span></button>
      ${dot(e)}${e.box ? eye(`data-eye="${esc(e.id)}"`, e.label) : '<span></span>'}</li>`;
  }

  /** The pieces of the card, as large as fits. @param {ImageBitmap} image @param {Entry[]} entries */
  function paintPieces(image, entries) {
    const dpr = window.devicePixelRatio || 1;
    for (const cv of /** @type {NodeListOf<HTMLCanvasElement>} */ (root.querySelectorAll('[data-piece]'))) {
      const [x0, y0, x1, y1] = /** @type {number[]} */ (entries[Number(cv.dataset.piece)].box);
      const sx = Math.max(0, x0) * image.width, sy = Math.max(0, y0) * image.height;
      const sw = Math.max(1, Math.min(1, x1) * image.width - sx), sh = Math.max(1, Math.min(1, y1) * image.height - sy);
      const f = Math.min(PIECE.w / sw, PIECE.h / sh), w = sw * f, h = sh * f;
      cv.width = Math.max(1, Math.round(w * dpr));
      cv.height = Math.max(1, Math.round(h * dpr));
      cv.style.width = `${w}px`;
      cv.style.height = `${h}px`;
      const ctx = /** @type {CanvasRenderingContext2D} */ (cv.getContext('2d'));
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(image, sx, sy, sw, sh, 0, 0, cv.width, cv.height);
    }
  }

  root.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('button'));
    if (!el) return;
    if (el.dataset.choose) on.onChoose(Number(el.dataset.choose));
    if (el.dataset.eye) on.onEye(el.dataset.eye);
    if (el.dataset.eyes) on.onGroup(el.dataset.eyes);
  });
  root.addEventListener('pointerover', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-entry]'));
    if (e.pointerType === 'mouse') on.onHover(el ? Number(el.dataset.entry) : -1);
  });
  root.addEventListener('pointerleave', () => on.onHover(-1));

  return {
    /** @param {{image: ImageBitmap, record: any, entries: Entry[], hidden: Set<string>, chosen: number} | null} s null: nothing recognised yet */
    update(s) {
      if (!s) {
        built = null;
        root.innerHTML = '<p class="hint">What the card shows appears here: its era, icons and texts, each beside the piece of the card it comes from.</p>';
        return;
      }
      if (built !== s.entries) { // once per card: a click needs the same button at press and release
        built = s.entries;
        const missing = notFound(s.record);
        root.innerHTML = s.record.warnings.map((/** @type {string} */ w) => `<p class="hint hint--warn">⚠ ${esc(w)}</p>`).join('')
          + GROUPS.map((g) => {
            const list = s.entries.flatMap((e, i) => (e.group === g.value ? [row(e, i)] : []));
            return `<section class="info-group" style="--group:var(${g.color})"><h3 class="info-group__title"><span class="info-group__key"></span>${g.label}
              ${withBox(s.entries, g.value).length ? eye(`data-eyes="${g.value}"`, g.label) : ''}</h3>
              ${list.length ? `<ul class="info-group__list">${list.join('')}</ul>` : '<p class="hint">Not known for this card.</p>'}
              ${g.value === 'icons' && missing.length ? `<p class="hint">Not found: ${missing.join(', ')}.</p>` : ''}</section>`;
          }).join('')
          + `<p class="hint info-legend"><span class="info-dot info-dot--clear"></span> clear <span class="info-dot info-dot--weak"></span> less clear, better check it
            <span class="info-dot info-dot--none"></span> unknown</p>`;
        paintPieces(s.image, s.entries);
      }
      for (const el of /** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll('[data-entry]'))) {
        const i = Number(el.dataset.entry);
        el.classList.toggle('info-row--on', i === s.chosen);
        el.classList.toggle('info-row--off', s.hidden.has(s.entries[i].id));
        el.querySelector('[data-choose]')?.setAttribute('aria-pressed', String(i === s.chosen));
      }
      /** @param {HTMLElement} el @param {'all' | 'some' | 'none'} state @param {string} what */
      const mark = (el, state, what) => {
        el.setAttribute('aria-pressed', String(state === 'none')); // the picture follows from this (block: toolbar__icon)
        el.classList.toggle('info-eye--some', state === 'some');
        el.title = `${state === 'all' ? 'Hide' : 'Show'} the ${what}`;
      };
      for (const el of root.querySelectorAll('[data-eye]')) mark(/** @type {HTMLElement} */ (el), s.hidden.has(/** @type {HTMLElement} */ (el).dataset.eye || '') ? 'none' : 'all', 'box on the card');
      for (const el of root.querySelectorAll('[data-eyes]')) mark(/** @type {HTMLElement} */ (el), shownOf(s.entries, /** @type {HTMLElement} */ (el).dataset.eyes || '', s.hidden), 'boxes of this group');
    },
    /** Bring an entry into view. @param {number} i */
    reveal(i) { root.querySelector(`[data-entry="${i}"]`)?.scrollIntoView({ block: 'nearest' }); },
  };
}
