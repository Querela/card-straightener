// @ts-check
/* The side panel of the card info page: the values, each beside the piece of the card it was read from, and above
 * them the corrections of their boxes (plan 35).
 */
import { $, createPopupMenu, createSettingHelp, esc, settingRow } from '../ui/components.js';
import { EYE_ICONS, menuIcon } from '../ui/icons.js';
import { missing } from './edits.js';
import { CLEAR, GROUPS, LINE_WIDTH, notFound, shownOf, withBox } from './values.js';

/** @typedef {import('./values.js').Entry} Entry */

const PIECE = { w: 124, h: 40 }; // px

/** A piece of the card, as large as fits. @param {HTMLCanvasElement} cv @param {ImageBitmap} image @param {number[]} box @param {{w: number, h: number}} most px */
export function paintPiece(cv, image, [x0, y0, x1, y1], most) {
  const dpr = window.devicePixelRatio || 1;
  const sx = Math.max(0, x0) * image.width, sy = Math.max(0, y0) * image.height;
  const sw = Math.max(1, Math.min(1, x1) * image.width - sx), sh = Math.max(1, Math.min(1, y1) * image.height - sy);
  const f = Math.min(most.w / sw, most.h / sh), w = sw * f, h = sh * f;
  cv.width = Math.max(1, Math.round(w * dpr));
  cv.height = Math.max(1, Math.round(h * dpr));
  cv.style.width = `${w}px`;
  cv.style.height = `${h}px`;
  const ctx = /** @type {CanvasRenderingContext2D} */ (cv.getContext('2d'));
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(image, sx, sy, sw, sh, 0, 0, cv.width, cv.height);
}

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

/**
 * The corrections: how many there are, add, remove and reset boxes.
 * @param {HTMLElement} root @param {{onAdd: (key: string) => void, onRemove: () => void, onReset: () => void, onResetAll: () => void, onKeep: () => void}} on onRemove, onReset: the chosen box
 */
export function createCorrections(root, on) {
  /** @type {Entry[]} */ let entries = [];
  const button = (/** @type {string} */ role, /** @type {string} */ text) => `<button type="button" class="toolbar__button" data-role="${role}">${text}</button>`;
  root.innerHTML = `<h3 class="setting-heading">Corrections</h3><p class="hint" data-role="count"></p>
    <div class="info-corrections__buttons"><button type="button" class="toolbar__button" data-role="add" data-combo="add-box" aria-haspopup="menu" aria-expanded="false" title="A box for something that was not found">Add ▾</button>
      ${button('remove', 'Remove')}${button('reset', 'Reset')}${button('reset-all', 'Reset all')}</div>
    <div class="info-corrections__buttons">${button('keep', 'Keep as test data')}</div>`;
  const [count, add, remove, reset, resetAll, keep] = ['count', 'add', 'remove', 'reset', 'reset-all', 'keep'].map((role) => $(root, `[data-role="${role}"]`));
  createPopupMenu(add, add, 'Add a box', on.onAdd, () => {
    const list = missing(entries);
    return GROUPS.flatMap((g) => {
      const items = list.filter((m) => m.group === g.value);
      // What is not offered, and why: else the list looks cut off.
      const placed = entries.filter((e) => e.group === g.value && e.box).map((e) => e.label), removed = entries.filter((e) => e.group === g.value && e.removed).map((e) => e.label);
      const notes = [...(placed.length ? [`Have a box already: ${placed.join(', ')}`] : []), ...(removed.length ? [`Removed, back with ↺ in the list: ${removed.join(', ')}`] : [])];
      return [{ value: '', label: g.label, mod: 'heading', icon: menuIcon('places', g.value) }, ...items.map((m) => ({ value: m.key, label: m.label })),
        ...notes.map((label) => ({ value: '', label, mod: 'note' }))];
    });
  });
  remove.addEventListener('click', on.onRemove);
  reset.addEventListener('click', on.onReset);
  resetAll.addEventListener('click', on.onResetAll);
  keep.addEventListener('click', on.onKeep);
  return {
    /** @param {{entries: Entry[], chosen: number, editing: boolean, backend: 'none' | 'offline' | 'connected', keeping: boolean} | null} s backend: none: this page never has one */
    update(s) {
      const n = s ? s.entries.filter((e) => e.edited).length : 0, e = s && s.editing ? s.entries[s.chosen] : undefined;
      root.hidden = !s || !(s.editing || n);
      if (!s) return;
      entries = s.entries;
      count.textContent = `${n === 1 ? '1 box' : `${n || 'No'} boxes`} corrected.${s.editing ? ` Selected: ${e ? e.label : 'none'}.` : ''}`;
      remove.disabled = !e?.box;
      reset.disabled = !e?.edited;
      resetAll.disabled = !n;
      remove.title = e ? `${e.label}: nothing is printed there (Delete)` : 'Select a box first: nothing is printed there (Delete)';
      reset.title = e?.edited ? (e.original ? `${e.label}: back to where it was recognised` : `${e.label}: take the added box away`) : 'Select a corrected box first';
      keep.hidden = s.backend === 'none';
      keep.disabled = s.backend !== 'connected' || s.keeping;
      keep.title = s.backend === 'connected' ? 'All boxes on this card are right: keep them, without the picture, to test the recognition with them'
        : 'Needs the Python backend (card-straightener webapp), which does not answer now';
      resetAll.title = 'All boxes back to where they were recognised';
    },
  };
}

/** How clear a value is. @param {Entry} e */
function dot(e) {
  if (e.edited) return '<span class="info-row__edited" role="img" aria-label="Corrected by hand" title="Corrected by hand">✎</span>';
  if (e.value === null) return '<span class="info-dot info-dot--none" title="Unknown"></span>';
  if (e.similarity === null) return '<span></span>';
  const clear = e.similarity >= CLEAR, text = `${clear ? 'Clear' : 'Less clear, better check it'}: similarity ${e.similarity.toFixed(2)} (1 = the same)`;
  return `<span class="info-dot info-dot--${clear ? 'clear' : 'weak'}" role="img" aria-label="${text}" title="${text}"></span>`;
}

/**
 * @param {HTMLElement} root
 * @param {{onChoose: (i: number) => void, onHover: (i: number) => void, onEye: (id: string) => void, onGroup: (group: string) => void, onReset: (key: string) => void}} on
 */
export function createPanel(root, on) {
  let built = ''; // the entries that have a row
  /** @type {ImageBitmap | null} */ let builtOf = null; // the picture they are from
  /** @type {Entry[] | null} */ let filled = null;

  /** A row without what a correction changes, see `fill`. @param {Entry} e @param {number} i */
  function row(e, i) {
    return `<li class="info-row${e.group === 'card' ? ' info-row--short' : ''}" data-entry="${i}">
      <button type="button" class="info-row__main" data-choose="${i}" aria-pressed="false">
        ${e.group === 'card' ? '' : `<span class="info-row__piece"><canvas data-piece="${i}"></canvas><span data-role="none">–</span></span>`}
        <span class="info-row__text"><span class="info-row__label"></span><span class="info-row__value"></span></span></button>
      <span class="info-row__mark"></span><button type="button" class="info-row__reset" data-reset-box="${esc(e.key)}">↺</button>${eye(`data-eye="${esc(e.id)}"`, e.label)}</li>`;
  }

  /** The rest of a row, in place: a click needs the same button at press and release. @param {HTMLElement} el @param {Entry} e @param {ImageBitmap} image */
  function fill(el, e, image) {
    const value = e.removed ? 'removed' : e.value === null ? '<i class="info-row__unknown">unknown</i>'
      : `${e.color ? `<span class="info-row__color" style="background:${esc(e.color)}"></span>` : ''}${esc(e.value)}`;
    $(el, '.info-row__label').textContent = e.label;
    $(el, '.info-row__value').innerHTML = value;
    $(el, '.info-row__mark').innerHTML = dot(e);
    el.classList.toggle('info-row--removed', !!e.removed);
    el.classList.toggle('info-row--edited', !!e.edited);
    $(el, '.info-eye').classList.toggle('info-eye--none', !e.box);
    const reset = $(el, '.info-row__reset');
    reset.title = !e.original ? 'Take the added box away' : e.removed ? 'Bring the box back' : 'Back to where it was recognised';
    reset.setAttribute('aria-label', `${reset.title}: ${e.label}`);
    /** @type {HTMLButtonElement} */ ($(el, '.info-row__main')).disabled = !e.box;
    const cv = /** @type {HTMLCanvasElement | null} */ (el.querySelector('canvas'));
    if (!cv) return;
    cv.hidden = !e.box;
    $(el, '[data-role="none"]').hidden = !!e.box;
    if (e.box) paintPiece(cv, image, e.box, PIECE);
  }

  root.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('button'));
    if (!el) return;
    if (el.dataset.choose) on.onChoose(Number(el.dataset.choose));
    if (el.dataset.eye) on.onEye(el.dataset.eye);
    if (el.dataset.eyes) on.onGroup(el.dataset.eyes);
    if (el.dataset.resetBox) on.onReset(el.dataset.resetBox);
  });
  root.addEventListener('pointerover', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-entry]'));
    if (e.pointerType === 'mouse') on.onHover(el ? Number(el.dataset.entry) : -1);
  });
  root.addEventListener('pointerleave', () => on.onHover(-1));

  return {
    /**
     * Flow:
     *   1. Nothing recognised yet: say what will appear.
     *   2. Another card, or an entry more or less: the rows and their groups.
     *   3. After a correction: what it changes in the rows.
     *   4. Which one is chosen, which ones are hidden.
     * @param {{image: ImageBitmap, record: any, entries: Entry[], hidden: Set<string>, chosen: number, editing: boolean} | null} s null: nothing recognised yet; record: with the added boxes
     */
    update(s) {
      // 1. Nothing yet.
      root.classList.toggle('info-values--editing', !!s?.editing);
      if (!s) {
        built = '';
        filled = null;
        root.innerHTML = '<p class="hint">What the card shows appears here: its era, icons and texts, each beside the piece of the card it comes from.</p>';
        return;
      }

      // 2. The rows.
      const keys = s.entries.map((e) => e.key).join('\n');
      if (built !== keys || builtOf !== s.image) { // seldom: a click needs the same button at press and release
        built = keys;
        builtOf = s.image;
        filled = null;
        const missing = notFound(s.record);
        root.innerHTML = s.record.warnings.map((/** @type {string} */ w) => `<p class="hint hint--warn">⚠ ${esc(w)}</p>`).join('')
          + GROUPS.map((g) => {
            const list = s.entries.flatMap((e, i) => (e.group === g.value ? [row(e, i)] : []));
            return `<section class="info-group" style="--group:var(${g.color})"><h3 class="info-group__title"><span class="info-group__key"></span>${g.label}
              ${eye(`data-eyes="${g.value}"`, g.label)}</h3>
              ${list.length ? `<ul class="info-group__list">${list.join('')}</ul>` : '<p class="hint">Not known for this card.</p>'}
              ${g.value === 'icons' && missing.length ? `<p class="hint">Not found: ${missing.join(', ')}.</p>` : ''}</section>`;
          }).join('')
          + `<p class="hint info-legend"><span class="info-dot info-dot--clear"></span> clear <span class="info-dot info-dot--weak"></span> less clear, better check it
            <span class="info-dot info-dot--none"></span> unknown</p>`;
      }

      // 3. What they say.
      if (filled !== s.entries) {
        filled = s.entries;
        for (const el of /** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll('[data-entry]'))) fill(el, s.entries[Number(el.dataset.entry)], s.image);
        for (const el of /** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll('[data-eyes]'))) el.classList.toggle('info-eye--none', !withBox(s.entries, el.dataset.eyes || '').length);
      }

      // 4. Chosen and hidden.
      for (const el of /** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll('[data-entry]'))) {
        const i = Number(el.dataset.entry);
        el.classList.toggle('info-row--on', i === s.chosen);
        el.classList.toggle('info-row--off', s.hidden.has(s.entries[i].id));
        const main = /** @type {HTMLElement} */ (el.querySelector('[data-choose]'));
        main.setAttribute('aria-pressed', String(i === s.chosen));
        main.title = !s.entries[i].box ? '' : s.editing ? 'Select this box' : 'Show only this one on the card';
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
