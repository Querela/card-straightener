// @ts-check
/* DOM components. Markup lives in ../index.html; components find their elements via data-*
 * hooks, re-render from the store state, and report user intent through callbacks.
 * Pattern: create(root, store, ...) -> {update(state), ...}.
 */
import { gridSteps, pathLength, polygonArea } from '../lib/geometry.js';
import { menuIcon, stepIcon } from './icons.js';
import {
  adoptedState, cardOf, cornerFilled, matchCards, CORNERS, derive, deriveBend, EDGES, mainCount, MIN_POINTS, offsetToOutline,
  PLACE_KINDS, placesCorner, SHOW_GROUPS,
} from './picker.js';
import { CORNER_RADIUS_RATIO, dpiWidth, nativeWidth, outputSize, putImage, rectify, widthDpi } from '../lib/warp.js';

/** @param {ParentNode} root @param {string} sel @returns {any} */
const $ = (root, sel) => root.querySelector(sel);
/** @param {ParentNode} root @param {string} sel @returns {any[]} */
const $$ = (root, sel) => [...root.querySelectorAll(sel)];
/** @param {string} s */
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] || c);
/** @param {number} v @param {number} [n] */
const fmt = (v, n = 1) => (Number.isFinite(v) ? v.toFixed(n) : '–');
const EDGE_LABEL = { top: 'Top', right: 'Right', bottom: 'Bottom', left: 'Left' };
const BRIDGE_ACTIONS = new Set(['hint-toggle', 'hint-adopt', 'save']);
/** @type {Record<string, string>} */
const MODEL_LABEL = { depth: 'depth', ocr: 'text detection', edges: 'edge detector' };

/** Help-line display modes. */
const LINE_MODES = [
  { value: 'fitted', label: 'Fitted', title: 'One fitted line per edge through all its points' },
  { value: 'segments', label: 'Neighbours', title: 'A line through every pair of neighbouring points: shows bends and outliers' },
];
/** Context aids: mask (darken outside/inside the quad) × live preview. */
const AIDS = [
  { value: 'off', label: 'Off', title: 'No context aid', mask: 'off', preview: false },
  { value: 'outside', label: 'Fade outside', title: 'Darken the photo outside the card', mask: 'outside', preview: false },
  { value: 'inside', label: 'Fade card', title: 'Darken the card, so the edges against the background stand out', mask: 'inside', preview: false },
  { value: 'preview', label: 'Preview', title: 'Small live preview of the straightened card', mask: 'off', preview: true },
  { value: 'outside+preview', label: 'Outside + preview', title: 'Darken outside the card, with the live preview', mask: 'outside', preview: true },
  { value: 'inside+preview', label: 'Card + preview', title: 'Darken the card, with the live preview', mask: 'inside', preview: true },
];
/** @param {{mask: string, preview: boolean}} s */
const aidValue = (s) => (AIDS.find((a) => a.mask === s.mask && a.preview === s.preview) || AIDS[0]).value;

/** The eye of the points-and-lines button: open, struck through while hidden, dashed strike while some groups are hidden (CSS picks). */
const EYE_ICONS = '<svg class="toolbar__icon toolbar__icon--shown" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" stroke-width="2"/></svg><svg class="toolbar__icon toolbar__icon--hidden" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" stroke-width="2"/><path d="M3 3l18 18" stroke="currentColor" stroke-width="2"/></svg><svg class="toolbar__icon toolbar__icon--partial" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" stroke-width="2"/><path d="M3 3l18 18" stroke="currentColor" stroke-width="2" stroke-dasharray="3 3"/></svg>';

/** Downloads offered by the save split button. */
/** Adopt checklist: what is taken over from the detection; each can be switched on and off. */
/** The ▾ of `Annotate`: the button itself saves at once, keeping the image's note. */
const ANNOTATES = [
  { value: 'note', label: 'Annotate with note…', title: 'Write or change the note saved with the annotation (e.g. what is unusual about this picture)' },
  { value: 'new', label: 'Annotate as new card', title: 'Save the outline as another card of this photo, never replacing a saved card (several cards in one photo)' },
];
const ADOPTS = [
  { value: 'corners', label: 'Corners', title: 'The detected outline as 2 points per edge, to correct by hand (replaces your points)' },
  { value: 'outline', label: 'Outline', title: 'The detected outline as guides: a thin line, a point on each rounded corner and a few where an edge curves. They show where the real edge runs; the lines use only the points' },
];
const EXPORTS = [
  { value: 'png', label: 'PNG', title: 'The straightened card as shown in the Output panel' },
  { value: 'json', label: 'JSON', title: 'Corners, edge points and pins of this image' },
];

// ==========================================================================
// Section: candidates — explaining the detector's candidate outlines (info panel, layer legend)
// ==========================================================================

const GENERATORS = {
  lines: 'two pairs of long straight lines, intersected',
  contour: 'a four-cornered shape traced from edge and foreground masks',
  snapped: 'a traced shape whose sides were moved onto nearby straight lines',
  'inner:lines': 'two pairs of straight lines inside the first winner, intersected (a card in a frame: image box, window, pocket)',
};

/** Tooltip of a candidate: generator and the parts of its score. @param {any} c */
function candidateTitle(c) {
  const t = c.terms || {};
  const [gen, ...rest] = String(c.source).split('+');
  const parts = [`#${c.rank}: score ${fmt(c.score, 3)} (higher = better)`,
    `from ${GENERATORS[/** @type {keyof typeof GENERATORS} */ (gen)] || gen}`];
  const hidden = rest.find((r) => r.startsWith('complete:'));
  if (hidden) parts.push(`${hidden.slice(9)} side not visible: inferred`);
  const term = (/** @type {string} */ k, /** @type {string} */ label, d = 2) => (k in t ? `${label} ${fmt(t[k], d)}` : '');
  parts.push([term('edge', 'edges'), term('min_side', 'weakest side'), term('overhang', 'edge past corners'),
    term('contrast', 'contrast'), term('fg_in', 'card inside'), term('bg_out', 'background outside')].filter(Boolean).join(' · '));
  if ('ratio_dev' in t) parts.push(`shape vs 63:88 ${t.ratio_dev >= 0 ? '+' : ''}${fmt(100 * t.ratio_dev, 1)} % · size ${fmt(100 * (t.area || 0), 0)} % of the photo`);
  return parts.join('\n');
}

/** Why #0 won although it may not have the best score, or ''. @param {any[]} cands */
function candidateNote(cands) {
  const t = (cands[0] && cands[0].terms) || {};
  if ('promoted_over' in t) {
    return `#0 was promoted over an inner outline with a higher score (${fmt(t.promoted_over, 3)}): cards contain nested rectangles `
      + '(border line, art box), so a larger card-shaped outline with parallel sides wins.';
  }
  if ('split_from' in t) return `#0 replaced a landscape outline (score ${fmt(t.split_from, 3)}) that held two cards side by side.`;
  if ('demoted' in t) {
    return `#0 replaced a larger card-shaped outline around it (score ${fmt(t.demoted, 3)}): a frame such as a page's image box `
      + 'or a window, with the card inside it.';
  }
  return '';
}

// ==========================================================================
// Section: combo-button — click cycles through options, ▾ opens the list (block: combo-button)
// ==========================================================================

/** The ▾ lists that are open now (any combo button, the image list, the detection menu). */
const openPopups = new Set();

/** True while a ▾ list is open: a tap on the photo then only closes it, it places nothing. */
function anyPopupOpen() {
  return openPopups.size > 0;
}

/**
 * The ▾ list of a combo button. It lives in <body>: the toolbar scrolls horizontally on
 * phones and would clip it.
 * @param {HTMLElement} root the .combo-button (anchor) @param {HTMLElement} toggle the ▾ button
 * @param {string} label @param {(value: string) => void} onPick
 * @param {() => {value: string, label: string, text?: string, mod?: string, icon?: string}[]} [itemsOnOpen] rebuild the items when opening
 * @param {HTMLElement} [head] fixed content above the items (e.g. filters); it stays when the list scrolls
 * @param {boolean} [keepOpen] a checklist: picking flips an entry, the menu stays open with the items rebuilt
 */
function createPopupMenu(root, toggle, label, onPick, itemsOnOpen, head, keepOpen) {
  const menu = document.createElement('div');
  menu.className = 'combo-button__menu';
  menu.setAttribute('role', 'menu');
  menu.setAttribute('aria-label', label);
  menu.dataset.combo = root.dataset.combo || '';
  menu.hidden = true;
  if (head) menu.appendChild(head);
  const list = document.createElement('div');
  list.className = 'combo-button__list';
  menu.appendChild(list);
  document.body.appendChild(menu);

  /**
   * Items; mod 'heading' is a group title and 'note' a line of text, both not choosable; mod 'disabled' is shown greyed out and cannot be
   * chosen (its text says why); `check` makes a checkbox entry; `icon` (HTML, from menuIcon) stands in front of the label.
   * @param {{value: string, label: string, text?: string, mod?: string, check?: boolean, icon?: string}[]} items
   */
  function setItems(items) {
    list.innerHTML = items.map((o) => o.mod === 'heading'
      ? `<div class="combo-button__heading" role="presentation">${o.icon || ''}${esc(o.label)}${o.text ? ` <span class="combo-button__heading-count">${esc(o.text)}</span>` : ''}</div>`
      : o.mod === 'note' ? `<div class="combo-button__note" role="presentation">${esc(o.label)}</div>`
      : `<button type="button" class="combo-button__option${o.mod ? ` combo-button__option--${o.mod}` : ''}"`
      + ` role="${o.check === undefined ? 'menuitemradio' : 'menuitemcheckbox'}" aria-checked="${!!o.check}" data-value="${esc(o.value)}"${o.mod === 'disabled' ? ' disabled aria-disabled="true"' : ''}>`
      + `<span class="combo-button__option-label">${o.icon || ''}${esc(o.label)}</span>${o.text ? `<span class="combo-button__option-text">${esc(o.text)}</span>` : ''}</button>`).join('');
  }

  /** @param {boolean} on */
  function open(on) {
    if (on && itemsOnOpen) setItems(itemsOnOpen());
    menu.hidden = !on;
    if (on) openPopups.add(menu); else openPopups.delete(menu);
    toggle.setAttribute('aria-expanded', String(on));
    root.classList.toggle('combo-button--open', on);
    if (!on) return;
    const r = root.getBoundingClientRect();
    menu.style.left = `${Math.max(4, Math.min(r.left, innerWidth - menu.offsetWidth - 4))}px`;
    menu.style.top = `${r.bottom + 4}px`;
    const sel = /** @type {HTMLElement | null} */ (menu.querySelector('.combo-button__option--selected') || menu.querySelector('[data-value]'));
    if (sel) sel.focus();
  }

  toggle.addEventListener('click', () => open(menu.hidden === true));
  menu.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement} */ (e.target).closest('[data-value]');
    if (!el || el.hasAttribute('disabled')) return;
    const v = /** @type {string} */ (/** @type {HTMLElement} */ (el).dataset.value);
    if (keepOpen && itemsOnOpen) { // flip it, show the new state, stay on the same entry
      onPick(v);
      setItems(itemsOnOpen());
      const again = /** @type {HTMLElement | null} */ ([...list.querySelectorAll('[data-value]')].find((x) => /** @type {HTMLElement} */ (x).dataset.value === v) || null);
      if (again) again.focus();
      return;
    }
    open(false);
    toggle.focus(); // not the hidden item: its keydown handler would swallow Esc meant for the app
    onPick(v);
  });
  menu.addEventListener('mousedown', (e) => { // a click on plain text keeps the focus, so the arrow keys go on working
    if (/** @type {HTMLElement} */ (e.target).closest('.combo-button__note, .combo-button__heading')) e.preventDefault();
  });
  menu.addEventListener('keydown', (e) => {
    if (menu.hidden) return;
    const items = $$(menu, '[data-value]:not([disabled])');
    const i = items.indexOf(document.activeElement);
    if (e.key === 'Escape') { open(false); toggle.focus(); }
    else if (e.key === 'ArrowDown') items[(i + 1) % items.length].focus();
    else if (e.key === 'ArrowUp') items[(i - 1 + items.length) % items.length].focus();
    else return;
    e.preventDefault();
    e.stopPropagation();
  });
  // The menu's own button keeps it open (its click handler decides). Not all of `root`: the detection menu's
  // root is the whole backend group, where Adopt and Annotate have menus of their own.
  const own = toggle.closest('[data-combo], [data-history]') || toggle;
  document.addEventListener('pointerdown', (e) => {
    if (!menu.hidden && !menu.contains(/** @type {Node} */ (e.target)) && !own.contains(/** @type {Node} */ (e.target))) open(false);
  });
  addEventListener('resize', () => open(false));
  return { menu, open, setItems };
}

/**
 * Undo or redo as a split button: the icon steps once (its data-action reaches the toolbar
 * handler), ▾ lists the history to jump several steps at once, or to either end.
 * @param {HTMLElement} root an empty .combo-button element with data-history="undo" | "redo"
 * @param {() => {label: string, icon?: string}[]} getSteps in order (the next one first), icon as HTML
 * @param {(steps: string) => void} onJump number of steps, or "all"
 */
function createHistoryButton(root, getSteps, onJump) {
  const undo = root.dataset.history === 'undo';
  const verb = undo ? 'Undo' : 'Redo';
  root.innerHTML = `<button type="button" class="combo-button__main combo-button__main--icon" data-role="main" data-action="${undo ? 'undo' : 'redo'}">${undo ? '↶' : '↷'}</button>`
    + `<button type="button" class="combo-button__toggle" data-role="toggle" aria-haspopup="menu" aria-expanded="false" title="${verb} several steps">▾</button>`;
  const main = $(root, '[data-role="main"]');
  const toggle = $(root, '[data-role="toggle"]');
  const LIST = 25;
  const popup = createPopupMenu(root, toggle, `${verb} history`, onJump, () => {
    const steps = getSteps();
    /** @type {{value: string, label: string, text?: string, mod?: string, icon?: string}[]} */
    const items = steps.slice(0, LIST).map(({ label, icon }, i) => ({ value: String(i + 1), label, text: i ? `${i + 1} steps` : '1 step', icon }));
    if (steps.length > LIST) items.push({ value: '', label: `… ${steps.length - LIST} older`, mod: 'note' });
    items.push({ value: 'all', label: undo ? 'Back to the start' : 'Redo all', text: `all ${steps.length} steps`, mod: 'end', icon: menuIcon('history', undo ? 'start' : 'end') });
    return items;
  });

  /** @param {string[]} labels the next step first */
  function update(labels) {
    const n = labels.length;
    main.disabled = !n;
    toggle.disabled = !n;
    root.classList.toggle('combo-button--disabled', !n);
    main.title = n ? `${verb}: ${labels[0]} (${undo ? 'Ctrl+Z' : 'Ctrl+Y'})` : `Nothing to ${verb.toLowerCase()}`;
    main.setAttribute('aria-label', main.title);
    if (!n) popup.open(false);
  }
  return { update, open: popup.open, menu: popup.menu };
}

/**
 * A button with a checklist: the button turns on the first entry, ▾ lists all entries with
 * their state (a check mark), and picking one switches it on or off, independently of the others.
 * @param {HTMLElement} root an empty .combo-button element
 * @param {{label: string, title: string, options: {value: string, label: string, title: string}[],
 *   isChecked: (value: string) => boolean, onMain?: () => void, onToggle: (value: string) => void,
 *   mainHTML?: string, mainAction?: string, keepOpen?: boolean}} opts
 *   `mainHTML`: an icon instead of the label; `mainAction`: the main part's data-action (the toolbar's handler runs it,
 *   instead of `onMain`); `keepOpen`: the list stays open while entries are switched
 */
function createCheckButton(root, opts) {
  const icon = opts.mainHTML !== undefined;
  root.innerHTML = `<button type="button" class="combo-button__main${icon ? ' combo-button__main--icon' : ''}" data-role="main"`
    + `${opts.mainAction ? ` data-action="${esc(opts.mainAction)}"` : ''}${icon ? ` aria-label="${esc(opts.label)}"` : ''}>${icon ? opts.mainHTML : esc(opts.label)}</button>`
    + `<button type="button" class="combo-button__toggle" data-role="toggle" aria-haspopup="menu" aria-expanded="false" title="${esc(opts.label)}: choose what">▾</button>`;
  const main = $(root, '[data-role="main"]');
  const toggle = $(root, '[data-role="toggle"]');
  main.title = opts.title;
  const popup = createPopupMenu(root, toggle, opts.label, opts.onToggle, () => opts.options.map((o) => {
    const on = opts.isChecked(o.value);
    return { value: o.value, label: o.label, text: o.title, mod: on ? 'selected' : undefined, check: on, icon: menuIcon(root.dataset.combo || '', o.value) };
  }), undefined, opts.keepOpen);
  if (opts.onMain) main.addEventListener('click', opts.onMain);
  /** @param {boolean} off */
  function setDisabled(off) {
    main.disabled = off;
    toggle.disabled = off;
    root.classList.toggle('combo-button--disabled', off);
    if (off) popup.open(false);
  }
  /** Mark the button while any entry is on. */
  function update() {
    root.classList.toggle('combo-button--on', opts.options.some((o) => opts.isChecked(o.value)));
  }
  return { setDisabled, update, open: popup.open, menu: popup.menu, main, toggle };
}

/**
 * Two kinds: a cycling toggle (click = next option) and, with `split`, a split button
 * (click = run the shown option; choosing one in the list runs it and makes it the default).
 * @param {HTMLElement} root an empty .combo-button element
 * @param {{label: string, options: {value: string, label: string, title?: string}[], onSelect: (value: string) => void, onMain?: (value: string) => void, key?: string, split?: boolean, more?: string}} opts
 *   `onMain`: the main part runs this instead (e.g. a toggle), the list still chooses
 */
function createComboButton(root, opts) {
  const keyHint = opts.key ? ` (${opts.key})` : '';
  if (opts.split) root.classList.add('combo-button--split');
  root.innerHTML = `<button type="button" class="combo-button__main" data-role="main"></button>`
    + `<button type="button" class="combo-button__toggle" data-role="toggle" aria-haspopup="menu" aria-expanded="false" title="${esc(opts.label)}: all options">▾</button>`;
  const main = $(root, '[data-role="main"]');
  const toggle = $(root, '[data-role="toggle"]');
  let value = opts.options[0].value;
  const popup = createPopupMenu(root, toggle, opts.label, (v) => {
    if (opts.split) set(v);
    opts.onSelect(v);
  });
  const { menu, open } = popup;
  popup.setItems(opts.options.map((o) => ({ value: o.value, label: o.label, text: o.title, icon: menuIcon(root.dataset.combo || '', o.value) })));

  main.addEventListener('click', () => {
    if (opts.onMain) { opts.onMain(value); return; } // the main part does something else than choosing (e.g. a toggle)
    if (opts.split) { opts.onSelect(value); return; }
    const i = opts.options.findIndex((o) => o.value === value);
    opts.onSelect(opts.options[(i + 1) % opts.options.length].value);
  });

  let shownLabel = '';
  /** @param {string} v */
  function set(v) {
    value = v;
    const o = opts.options.find((x) => x.value === v) || opts.options[0];
    // only when it changes: replacing the label while the button is pressed loses the click
    const html = `<span class="combo-button__label${opts.split ? ' combo-button__label--keep' : ''}">${esc(opts.label)}:</span> ${esc(o.label)}`;
    if (html !== shownLabel) { shownLabel = html; main.innerHTML = html; }
    main.title = opts.split ? `${opts.label} ${o.label}: ${o.title || ''}${keyHint}. ▾ for ${opts.more || 'other options'}.`
      : `${opts.label}: ${o.title || o.label}. Click for the next option${keyHint}.`;
    for (const el of $$(menu, '[data-value]')) {
      const on = el.dataset.value === v;
      el.classList.toggle('combo-button__option--selected', on);
      el.setAttribute('aria-checked', String(on));
    }
  }
  /** @param {boolean} off */
  function setDisabled(off) {
    main.disabled = off;
    toggle.disabled = off;
    root.classList.toggle('combo-button--disabled', off);
    if (off) open(false);
  }
  set(value);
  return { set, open, setDisabled, menu, get value() { return value; } };
}

// ==========================================================================
// Section: image-picker — the backend's images as a list (block: image-picker, menu from combo-button)
// ==========================================================================

/**
 * A button with the open image's name; its list shows every image of the backend with its
 * folder and annotation state, the open one marked. Replaces a native <select>, whose
 * highlight follows the mouse and hides which image is open.
 * @param {HTMLElement} root @param {(path: string) => void} onPick
 */
function createImagePicker(root, onPick) {
  root.innerHTML = `<button type="button" class="image-picker__button" data-role="toggle" aria-haspopup="menu" aria-expanded="false">`
    + `<span class="image-picker__name"></span><span class="image-picker__arrow" aria-hidden="true">▾</span></button>`;
  const button = $(root, '[data-role="toggle"]');
  const name = $(root, '.image-picker__name');
  /** @type {any[]} */
  let list = [];
  /** @type {string | null} */
  let current = null;
  const dir = (/** @type {string} */ p) => (p.includes('/') ? p.slice(0, p.lastIndexOf('/')) : '.');
  /** @param {any} im */
  const state = (im) => {
    const n = Array.isArray(im.annotations) ? im.annotations.length : im.annotation ? 1 : 0;
    if (!n) return 'not annotated';
    if (n > 1) return `annotated (${n} cards)`;
    return im.annotation && im.annotation.points ? 'annotated, with points' : 'reference corners';
  };
  // Filters (kept across reloads): kind = all | photo | official, state = all | annotated | open
  const KEY = 'cs.imageFilter';
  let filter = { kind: 'all', state: 'all' };
  try { filter = { ...filter, ...JSON.parse(localStorage.getItem(KEY) || '{}') }; } catch { /* default */ }
  const kindOf = (/** @type {any} */ im) => (im.official ? 'official' : 'photo');
  const GROUPS = [{ kind: 'photo', label: 'Photos' }, { kind: 'official', label: 'Official scans' }];
  const head = document.createElement('div');
  head.className = 'image-picker__filters';
  const chip = (/** @type {string} */ name, /** @type {string} */ value, /** @type {string} */ label, /** @type {number} */ n) => `<button type="button"`
    + ` class="image-picker__filter${filter[/** @type {'kind' | 'state'} */ (name)] === value ? ' image-picker__filter--on' : ''}"`
    + ` data-filter="${name}" data-filter-value="${value}" aria-pressed="${filter[/** @type {'kind' | 'state'} */ (name)] === value}">${esc(label)} <span class="image-picker__filter-count">${n}</span></button>`;
  function renderHead() {
    const count = (/** @type {(im: any) => boolean} */ f) => list.filter(f).length;
    const both = GROUPS.every((g) => list.some((im) => kindOf(im) === g.kind)); // one kind only: no kind filter
    const byKind = (/** @type {any} */ im) => filter.kind === 'all' || kindOf(im) === filter.kind;
    head.innerHTML = (both ? `<div class="image-picker__filter-row" role="group" aria-label="Kind">${chip('kind', 'all', 'All', list.length)}`
      + `${chip('kind', 'photo', 'Photos', count((im) => !im.official))}${chip('kind', 'official', 'Official', count((im) => im.official))}</div>` : '')
      + `<div class="image-picker__filter-row" role="group" aria-label="Annotation">${chip('state', 'all', 'All', count(byKind))}`
      + `${chip('state', 'annotated', 'Annotated', count((im) => byKind(im) && !!im.annotation))}`
      + `${chip('state', 'open', 'Not annotated', count((im) => byKind(im) && !im.annotation))}</div>`;
    head.hidden = !list.length;
  }
  const items = () => {
    renderHead();
    if (!list.length) return [{ value: '', label: 'No images', text: 'The backend serves none', mod: 'muted' }];
    const both = GROUPS.every((g) => list.some((im) => kindOf(im) === g.kind));
    const shown = list.filter((im) => (filter.kind === 'all' || !both || kindOf(im) === filter.kind)
      && (filter.state === 'all' || (filter.state === 'annotated') === !!im.annotation));
    if (!shown.length) return [{ value: '', label: 'No images match', text: 'Change the filters above', mod: 'muted' }];
    const row = (/** @type {any} */ im) => ({
      value: im.path, label: im.name, text: `${dir(im.path)} · ${state(im)}`,
      mod: im.path === current ? 'selected' : im.annotation ? 'annotated' : undefined,
    });
    if (!both || filter.kind !== 'all') return shown.map(row); // one kind shown: no headings
    return GROUPS.flatMap((g) => {
      const of = shown.filter((im) => kindOf(im) === g.kind);
      return of.length ? [{ value: '', label: g.label, text: String(of.length), mod: 'heading', icon: menuIcon('images', g.kind) }, ...of.map(row)] : [];
    });
  };
  const popup = createPopupMenu(root, button, 'Images from the backend', (v) => { if (v && v !== current) onPick(v); }, items, head);
  head.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-filter]'));
    if (!el) return;
    filter = { ...filter, [/** @type {string} */ (el.dataset.filter)]: el.dataset.filterValue };
    try { localStorage.setItem(KEY, JSON.stringify(filter)); } catch { /* private mode */ }
    popup.setItems(items());
    /** @type {HTMLElement} */ ($(head, `[data-filter="${el.dataset.filter}"][data-filter-value="${el.dataset.filterValue}"]`)).focus();
  });

  function render() {
    const im = list.find((x) => x.path === current);
    name.textContent = im ? im.name : 'Images';
    root.classList.toggle('image-picker--empty', !im);
    button.title = im ? `${im.path} (${state(im)}). Click for all images of the backend.` : 'Open an image from the backend';
  }
  /** @param {any[]} images @param {string | null} [cur] */
  function setImages(images, cur) {
    list = images;
    if (cur !== undefined) current = cur;
    render();
  }
  /** @param {string | null} path */
  function setCurrent(path) {
    if (path === current) return;
    current = path;
    render();
  }
  render();
  return { setImages, setCurrent, menu: popup.menu };
}

// ==========================================================================
// Section: toolbar — actions, modes, view toggles (block: toolbar)
// ==========================================================================

/**
 * @param {HTMLElement} root the .toolbar element
 * @param {any} store
 * @param {(action: string, el: HTMLElement, value?: string) => void} onAction
 */
function createToolbar(root, store, onAction) {
  root.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
    if (el && root.contains(el)) onAction(/** @type {string} */ (el.dataset.action), el);
  });
  const imagesEl = $(root, '[data-role="images"]');
  const images = createImagePicker(imagesEl, (path) => onAction('open-bridge-image', imagesEl, path));
  const lineEl = $(root, '[data-combo="line-mode"]'), aidEl = $(root, '[data-combo="aid"]');
  const lineCombo = createComboButton(lineEl, { label: 'Lines', key: 'L', options: LINE_MODES, onSelect: (v) => onAction('line-mode', lineEl, v) });
  const aidCombo = createComboButton(aidEl, { label: 'Aid', key: 'A', options: AIDS, onSelect: (v) => onAction('aid', aidEl, v) });
  const exportEl = $(root, '[data-combo="export"]');
  const exportCombo = createComboButton(exportEl, { label: 'Save', key: 'Ctrl+S', split: true, more: 'other formats', options: EXPORTS, onSelect: (v) => onAction('export', exportEl, v) });
  const adoptEl = $(root, '[data-combo="adopt"]');
  const adoptCombo = createCheckButton(adoptEl, {
    label: 'Adopt', options: ADOPTS,
    title: 'Take over the detected outline as 2 points per edge (▾: also the measured edge as guides) (T)',
    isChecked: (v) => adoptedState(store.getState())[/** @type {'corners' | 'outline'} */ (v)],
    onMain: () => onAction('hint-adopt', adoptEl, 'corners-on'),
    onToggle: (v) => onAction('hint-adopt', adoptEl, v),
  });
  const annotateEl = $(root, '[data-combo="annotate"]');
  const annotateCombo = createCheckButton(annotateEl, {
    label: 'Annotate', options: ANNOTATES, title: '',
    isChecked: () => false,
    onMain: () => onAction('save', annotateEl),
    onToggle: (v) => onAction('save', annotateEl, v),
  });
  annotateCombo.toggle.title = 'Annotate with a note';
  const showEl = $(root, '[data-combo="show"]');
  const showCombo = createCheckButton(showEl, {
    label: 'Points and lines', options: SHOW_GROUPS, keepOpen: true, mainAction: 'picks-toggle', mainHTML: EYE_ICONS,
    title: 'Hide points and lines (H)',
    isChecked: (v) => !!store.getState().show[v],
    onToggle: (v) => onAction('show-group', showEl, v),
  });
  showCombo.toggle.title = 'Choose what is shown: edge points, edge lines, bend guides, bend curves, detected outline';
  const jump = (/** @type {string} */ action) => (/** @type {string} */ v) => onAction(action, root, v);
  const drawn = (/** @type {{label: string, step: import('./picker.js').Step}[]} */ steps) => steps.map(({ label, step }) => ({ label, icon: stepIcon(step) }));
  const undoBtn = createHistoryButton($(root, '[data-history="undo"]'), () => drawn(store.history.pastSteps), jump('undo'));
  const redoBtn = createHistoryButton($(root, '[data-history="redo"]'), () => drawn(store.history.futureSteps), jump('redo'));

  /** @param {any} s */
  function update(s) {
    const d = derive(s);
    const eye = showCombo.main;
    const off = SHOW_GROUPS.filter((g) => !s.show[g.value]).map((g) => g.label.toLowerCase());
    eye.setAttribute('aria-pressed', String(!s.showPicks));
    showEl.classList.toggle('combo-button--pressed', !s.showPicks);
    showEl.classList.toggle('combo-button--filtered', s.showPicks && off.length > 0); // a partial view: the eye gets a dashed strike
    eye.title = (s.showPicks ? 'Hide points and lines, to look at the photo or the layers alone (H)' : 'Show points and lines (H)')
      + (off.length ? `. Hidden by ▾: ${off.join(', ')}` : '');
    const ruler = $(root, '[data-action="measure-panel-toggle"]');
    ruler.classList.toggle('toolbar__button--active', s.showMeasure);
    ruler.setAttribute('aria-pressed', String(s.showMeasure));
    ruler.title = s.showMeasure ? 'Hide the measuring panel (ends measure mode)'
      : 'Show the measuring panel: pointer position, grid, measure, copy (G, M)';
    lineCombo.set(s.lineMode);
    aidCombo.set(aidValue(s));
    undoBtn.update(store.history.pastLabels);
    redoBtn.update(store.history.futureLabels);
    const hasImage = !!s.image, hasQuad = !!d.quad;
    for (const btn of $$(root, '[data-needs="image"]')) btn.disabled = !hasImage;
    for (const btn of $$(root, '[data-needs="quad"]')) btn.disabled = !hasQuad;
    exportCombo.setDisabled(!hasQuad);
    adoptCombo.setDisabled(!hasImage);
    annotateCombo.setDisabled(!hasQuad);
    showCombo.setDisabled(!hasImage);
    adoptCombo.update();
    const connected = s.bridge.status === 'connected';
    const staticMode = s.bridge.status === 'static';
    for (const btn of $$(root, '[data-bridge]')) {
      btn.hidden = staticMode; // no backend at this origin: it cannot be used at all
      btn.classList.toggle('toolbar__button--unavailable', !connected);
      btn.title = connected ? btn.dataset.title || '' : 'Backend not connected (click to check)';
    }
    // detection: on the backend or in this browser (picker/detection.js decides, asking where needed)
    const src = s.detect ? s.detect.source : null;
    const ready = src === 'browser' || (src === 'bridge' && connected);
    // Detect: highlighted while the open picture has no current result in the browser (none yet, failed, or
    // the optional models or the occlusion changed since)
    const detectBtn = $(root, '[data-action="detect"]');
    const result = s.hint && s.hint.source === 'browser' ? s.hint : null;
    detectBtn.classList.toggle('toolbar__button--attention', src === 'browser' && hasImage && !(s.detect && s.detect.running)
      && (!result || !!result.error || !!(s.detect && s.detect.stale)));
    for (const btn of $$(root, '[data-detect]')) {
      // Detect only for the browser: the backend's result depends on its command line, not on this page
      btn.hidden = (src === null && staticMode) || (btn.dataset.action === 'detect' && src !== 'browser'); // no bundle: no detection
      btn.classList.toggle('toolbar__button--unavailable', !ready);
      btn.title = ready ? btn.dataset.title || '' : 'Backend not connected (click for the options)';
    }
    const hintBtn = $(root, '[data-action="hint-toggle"]');
    hintBtn.classList.toggle('toolbar__button--active', s.showHint && !!s.hint);
    // one indicator for the detection, around the chip's dot: a spinner while the pipeline runs,
    // a progress ring while the browser detection downloads
    const { busy, pct, text } = detectBusy(s.detect);
    const busyEl = $(root, '[data-role="detect-busy"]');
    busyEl.hidden = !busy;
    busyEl.classList.toggle('detect-busy--progress', pct !== null);
    if (pct !== null) busyEl.style.setProperty('--busy-progress', `${pct}%`);
    else busyEl.style.removeProperty('--busy-progress');
    busyEl.setAttribute('aria-label', text);
    for (const el of [hintBtn, adoptCombo.main]) el.setAttribute('aria-busy', String(busy));
    annotateCombo.main.title = connected ? annotateEl.dataset.title || '' : 'Backend not connected (click to check)';
    annotateEl.title = '';
    annotateEl.classList.toggle('toolbar__button--attention', s.dirty && hasQuad && connected && !!(s.image && s.image.path));
    imagesEl.hidden = staticMode;
    images.setCurrent(s.image && s.image.path);
  }

  return { update, setImages: images.setImages, adoptCombo };
}

// ==========================================================================
// Section: backend-group — bridge connection state around the backend buttons (block: backend-group)
// ==========================================================================

/** What the detection is doing now: `pct` only while it downloads, `text` for the tooltip ('' when idle). @param {any} [det] the state's `detect` */
function detectBusy(det = {}) {
  const loading = det.browser === 'loading';
  const pct = loading && det.progress < 1 ? Math.round(100 * (det.progress || 0)) : null;
  const text = pct !== null ? `Loading the detection into this browser: ${pct} %` : loading ? 'Starting the detection in this browser…'
    : det.running ? 'The detection is running…' : '';
  return { busy: !!text, pct, text };
}

/**
 * The status chip: the backend's connection (dot, underline) and where the detection runs. Its ▾
 * lists: check the backend, the detection's source (when both are possible), loading it, optional models.
 * @param {HTMLElement} el the .backend-group element @param {() => void} onCheck
 * @param {(value: string) => void} onMenu @param {(s: any) => {value: string, label: string, text?: string, mod?: string}[]} menuItems
 */
function createStatusChip(el, onCheck, onMenu, menuItems) {
  const button = $(el, '[data-action="bridge-check"]');
  button.addEventListener('click', onCheck);
  const label = $(el, '.backend-group__label');
  const toggle = $(el, '[data-role="detect-menu"]');
  /** @type {any} */
  let state = null;
  const popup = createPopupMenu(el, toggle, 'Detection and backend', onMenu, () => menuItems(state).map((o) => ({ ...o, icon: menuIcon('detect', o.value) })));
  const TEXT = { connected: 'backend', reconnecting: 'reconnecting…', offline: 'offline', static: 'static (no backend)' };
  let localFound = false;
  /** @param {any} s */
  function update(s) {
    state = s;
    const b = s.bridge, d = s.detect || {};
    for (const k of Object.keys(TEXT)) el.classList.toggle(`backend-group--${k}`, b.status === k);
    const browser = d.source === 'browser';
    el.classList.toggle('backend-group--browser', browser);
    label.textContent = browser ? 'in browser' // the progress is in the ring and the tooltip: a changing text would move the buttons
      : b.status === 'static' && localFound ? 'static · backend running ↗'
        : TEXT[/** @type {keyof typeof TEXT} */ (b.status)] || b.status;
    const when = b.lastCheck ? `last check ${new Date(b.lastCheck).toLocaleTimeString()}` : 'not checked yet';
    const { text } = detectBusy(s.detect);
    button.title = (text && `${text}\n`) + (browser
      ? `Detection runs in this browser (${d.browser === 'ready' ? 'loaded' : d.browser === 'loading' ? 'loading' : 'loads on first use'}). `
        + (b.status === 'static' ? 'Served without the backend: saving annotations is off. Click for details.' : `Python backend: ${b.status} (${when}).`)
      : b.status === 'static'
        ? 'Served without the backend: its features (hint, debug layers, annotations) are off. Click for details.'
        : `Python backend: ${b.status} (${when}). Click to check now.`);
    toggle.hidden = menuItems(s).length === 0;
  }
  return {
    update,
    /** Static page: a bridge answers at the default address. @param {boolean} on */
    setLocalFound(on) { localFound = on; },
    open: popup.open,
  };
}

// ==========================================================================
// Section: radial-menu — floating actions around a point or corner (block: radial-menu)
// ==========================================================================

/**
 * @param {HTMLElement} viewerRoot the element the menu is positioned in
 * @param {any} store
 */
function createRadialMenu(viewerRoot, store) {
  const el = document.createElement('div');
  el.className = 'radial-menu';
  el.setAttribute('role', 'menu');
  viewerRoot.appendChild(el);
  /** @type {any} */
  let target = null;

  function close() {
    el.classList.remove('radial-menu--open');
    el.innerHTML = '';
    target = null;
  }

  /**
   * @param {any} hit point, arc guide or corner hit from the viewer
   * @param {{x: number, y: number}} at position in viewer coordinates
   */
  function open(hit, at) {
    const s = store.getState();
    /** @type {{action: string, label: string, title: string, mod: string, edge?: string}[]} */
    const items = [];
    if (hit.kind === 'point' && hit.sample) { // a bend guide of the detected outline
      items.push({ action: 'menu-delete', label: '🗑', title: 'Delete this guide (Del)', mod: 'delete' });
      items.push({ action: 'menu-promote', label: '●', title: 'Use as a point of the edge line', mod: 'promote' });
      items.push({ action: 'menu-remove-samples', label: '⋯', title: 'Remove all outline guides', mod: 'promote' });
    } else if (hit.kind === 'point') {
      items.push({ action: 'menu-delete', label: '🗑', title: 'Delete point (Del)', mod: 'delete' });
      items.push({ action: 'menu-demote', label: '○', title: 'Use as bend guide: it shapes the curved edge instead of the straight line', mod: 'promote' });
      for (const e of EDGES) {
        items.push({ action: 'menu-edge', edge: e, label: e[0].toUpperCase(), title: `Move to the ${e} edge`,
          mod: e === hit.edge ? 'edge radial-menu__item--current' : 'edge' });
      }
    } else if (hit.kind === 'arc') { // an arc guide (Adopt ▾ Outline, or placed by hand)
      items.push({ action: 'menu-delete-arc', label: '🗑', title: 'Delete this arc guide (Del)', mod: 'delete' });
      items.push({ action: 'menu-remove-samples', label: '⋯', title: 'Remove all outline guides', mod: 'promote' });
    } else {
      if (s.pinned[hit.name]) items.push({ action: 'menu-unpin', label: '⌖', title: 'Unpin: back to the line intersection', mod: 'unpin' });
      items.push({ action: 'menu-pin', label: '◆', title: 'Pin here', mod: 'pin' });
    }
    items.push({ action: 'menu-close', label: '✕', title: 'Close (Esc)', mod: 'close' });
    const R = 52;
    el.innerHTML = items.map((it, i) => {
      const ang = -Math.PI / 2 + (2 * Math.PI * i) / items.length;
      const x = Math.cos(ang) * R, y = Math.sin(ang) * R;
      const mods = it.mod.split(' ').map((m) => (m.startsWith('radial-menu__') ? m : `radial-menu__item--${m}`)).join(' ');
      return `<button type="button" role="menuitem" class="radial-menu__item ${mods}" style="--x:${x.toFixed(1)}px;--y:${y.toFixed(1)}px"
        data-action="${it.action}"${it.edge ? ` data-edge="${it.edge}"` : ''} title="${esc(it.title)}" aria-label="${esc(it.title)}">${esc(it.label)}</button>`;
    }).join(''); // no ring in the middle: the viewer already marks the selected point
    const box = viewerRoot.getBoundingClientRect();
    const x = Math.min(Math.max(at.x, R + 24), box.width - R - 24);
    const y = Math.min(Math.max(at.y, R + 24), box.height - R - 24);
    el.style.left = `${x}px`;
    el.style.top = `${y}px`;
    target = hit;
    el.classList.add('radial-menu--open');
    store.dispatch({ type: 'select', selection: hit.kind === 'point' ? { kind: 'point', edge: hit.edge, id: hit.id } : { kind: hit.kind, name: hit.name } });
  }

  el.addEventListener('click', (e) => {
    const btn = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
    if (!btn || !target) return;
    const t = target;
    switch (btn.dataset.action) {
      case 'menu-delete': store.dispatch({ type: 'deletePoint', edge: t.edge, id: t.id }); break;
      case 'menu-promote': store.dispatch({ type: 'promoteSample', edge: t.edge, id: t.id }); break;
      case 'menu-demote': store.dispatch({ type: 'demotePoint', edge: t.edge, id: t.id }); break;
      case 'menu-remove-samples': store.dispatch({ type: 'removeGuides' }); break;
      case 'menu-edge': store.dispatch({ type: 'setPointEdge', edge: t.edge, id: t.id, to: btn.dataset.edge }); break;
      case 'menu-unpin': store.dispatch({ type: 'unpinCorner', name: t.name }); break;
      case 'menu-delete-arc': store.dispatch({ type: 'removeArc', name: t.name }); break;
      case 'menu-pin': store.dispatch({ type: 'pinCorner', name: t.name, x: t.x, y: t.y }); break;
      default: break;
    }
    close();
  });

  return { open, close, get isOpen() { return !!target; } };
}

// ==========================================================================
// Section: info-panel — picks, corners, detection details (block: info-panel)
// ==========================================================================

/**
 * Sets the HTML of a panel with controls in it that is rebuilt on every state change (a backend ping, a
 * finished detection). A click needs the same element at press and release, so nothing is replaced when
 * the HTML is the same, nor while a pointer is down in the panel (then after the click). Open <details>
 * stay open, and the keyboard focus stays on its control.
 * @param {HTMLElement} root @returns {(html: string) => void}
 */
function htmlUpdater(root) {
  let shown = '';
  /** @type {string | null} the newest HTML that waits for the release */
  let waiting = null;
  let pressed = false;
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let releasing;

  /** @param {string} html */
  function set(html) {
    if (pressed) { waiting = html; return; }
    if (html === shown) return;
    shown = html;
    const open = $$(root, 'details').map((d) => /** @type {any} */ (d).open);
    const active = /** @type {HTMLElement | null} */ (root.contains(document.activeElement) ? document.activeElement : null);
    root.innerHTML = html;
    $$(root, 'details').forEach((d, i) => { /** @type {any} */ (d).open = !!open[i]; });
    if (active && active.dataset.action) {
      const same = $$(root, '[data-action]').find((el) => el.dataset.action === active.dataset.action && el.dataset.value === active.dataset.value);
      if (same) same.focus({ preventScroll: true });
    }
  }

  /** @param {any} e */
  function release(e) {
    if (!pressed) return;
    clearTimeout(releasing);
    releasing = setTimeout(() => { // after the click, which on touch screens does not follow the release at once
      pressed = false;
      if (waiting !== null) { const html = waiting; waiting = null; set(html); }
    }, e.pointerType === 'mouse' ? 0 : 50);
  }
  root.addEventListener('pointerdown', () => { clearTimeout(releasing); pressed = true; });
  for (const type of ['pointerup', 'pointercancel']) window.addEventListener(type, release, true);
  return set;
}

/**
 * @param {HTMLElement} root the .info-panel element
 * @param {(image: any) => any} [getEntry] the backend's list entry of the open image (source links), or null
 */
function createInfoPanel(root, getEntry = () => null) {
  const setHTML = htmlUpdater(root);
  /** Where the picture came from (links.jsonl of its folder): only http(s) links. @param {any} entry */
  function source(entry) {
    const link = entry && entry.link;
    if (!link) return '';
    const a = (/** @type {string} */ label, /** @type {string | undefined} */ href) => {
      if (!href || !/^https?:\/\//i.test(href)) return '';
      let host = href;
      try { host = new URL(href).host; } catch { /* keep the text */ }
      return `${label} <a class="info-panel__link" href="${esc(href)}" title="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(host)}</a>`;
    };
    const parts = [a('image', link.url), a('found on', link.page)].filter(Boolean);
    return parts.length ? `<p class="info-panel__meta">Source: ${parts.join(' · ')}${entry.official ? ' · official scan' : ''}</p>` : '';
  }

  /** The tags of links.jsonl (bridge only), `multiple` with its card count; '' without tags. @param {any} entry */
  function tags(entry) {
    const list = entry && Array.isArray(entry.tags) ? entry.tags : [];
    if (!list.length) return '';
    const n = entry.number;
    const items = list.map((/** @type {string} */ t) => esc(t) + (t === 'multiple' && n ? ` (${n} cards)` : ''));
    return `<p class="info-panel__meta">Tags: ${items.join(' · ')}</p>`;
  }

  /** @param {any} s */
  function update(s) {
    if (!s.image) { setHTML('<p class="info-panel__empty">No image loaded.</p>' + shortcuts()); return; }
    const d = derive(s);
    const bent = deriveBend(s);
    const im = s.image;
    const edgeRows = EDGES.map((e, ei) => {
      const fit = d.lines[e];
      const pts = s.points[e];
      const main = fit ? fit.residuals.filter((/** @type {number} */ _r, /** @type {number} */ i) => !pts[i].sample) : [];
      const guide = fit ? fit.residuals.filter((/** @type {number} */ _r, /** @type {number} */ i) => pts[i].sample) : [];
      const nMain = mainCount(pts), nSamples = pts.length - nMain;
      const rms = main.length >= 3 ? Math.sqrt(main.reduce((a, r) => a + r * r, 0) / main.length) : NaN;
      // bend guides: how far the fitted curve strays from the line at most (+ outside, − inside);
      // without a complete quad, the farthest guide
      let spread = '';
      if (guide.length && bent && bent.rejected[ei]) {
        spread = ' · <strong class="info-panel__warn" title="The fitted curve would move the edge by more than 15 % of its length: check for a guide far off the edge">bend guides ignored</strong>';
      } else if (guide.length) {
        const peak = bent ? bent.peak[ei] : guide.reduce((a, r) => (Math.abs(r) > Math.abs(a) ? r : a), 0);
        spread = ` · bend ${peak >= 0 ? '+' : '−'}${fmt(Math.abs(peak), 1)} px`;
      }
      return `<tr><th scope="row"><span class="info-panel__swatch info-panel__swatch--${e}"></span>${EDGE_LABEL[e]}</th>
        <td>${nMain} pts${nSamples ? ` + ${nSamples} bend ${nSamples === 1 ? 'guide' : 'guides'}` : ''}</td><td>${fit ? (nMain >= 3 ? `rms ${fmt(rms, 2)} px` : 'exact') : 'needs 2'}${spread}</td></tr>`;
    }).join('');
    const cornerRows = CORNERS.map((c) => {
      const p = d.corners[c], dist = d.pinDistance[c];
      const status = s.pinned[c] ? 'pinned' : p ? 'intersection' : 'missing';
      const off = dist != null && dist >= 0.05
        ? `<span class="info-panel__offset${d.diagonal && dist / d.diagonal > 0.01 ? ' info-panel__offset--large' : ''}">${fmt(dist)} px${d.diagonal ? ` · ${fmt(100 * dist / d.diagonal, 2)} %` : ''} off</span>` : '';
      // arc guide: the 45° point of the rounded corner lies r·(√2 − 1) from the sharp corner
      const a = s.arcs && s.arcs[c];
      const arc = a && p ? ` · arc r ≈ ${fmt(Math.hypot(a.x - p.x, a.y - p.y) / (Math.SQRT2 - 1), 0)} px` : '';
      return `<tr><th scope="row">${c}</th><td>${p ? `${fmt(p.x)}, ${fmt(p.y)}` : '–'}</td><td>${status} ${off}${arc}</td></tr>`;
    }).join('');
    const quadState = !d.quad ? 'incomplete: every edge needs 2 points (or pin the corners)'
      : d.convex ? 'complete' : '<strong class="info-panel__warn">not convex: check the point order of the edges</strong>';
    setHTML(`
      <h3 class="info-panel__title">${esc(im.name)}</h3>
      <p class="info-panel__meta">${im.width} × ${im.height} px · sha256 ${esc(im.sha256.slice(0, 12))}… · ${im.source === 'bridge' ? 'from backend (EXIF applied by the pipeline)' : 'local file (EXIF applied by the browser)'}</p>
      ${source(getEntry(im))}${tags(getEntry(im))}
      <table class="info-panel__table"><tbody>${edgeRows}</tbody></table>
      <table class="info-panel__table"><tbody>${cornerRows}</tbody></table>
      <p class="info-panel__status">Quad: ${quadState}</p>
      ${savedInfo(s)}
      ${hintInfo(s.hint, s.cards || { show: false, main: true, look: true }, s.savedCards || [])}
      ${shortcuts()}`);
  }

  /**
   * Saved cards (plan 22, backend only): the photo's annotated cards, the one being edited marked,
   * Edit (its picks; Annotate then replaces it), Remove (to the history file) and New card.
   * @param {any} s
   */
  function savedInfo(s) {
    const list = s.savedCards || [];
    if (!list.length) return '';
    const date = (/** @type {string} */ iso) => (iso ? new Date(iso).toLocaleDateString() : '');
    // plan 24: the detected card of each saved card, with a current detection that lists cards
    const detected = s.hint && !s.hint.error && Array.isArray(s.hint.cards) && s.hint.cards.length ? s.hint.cards : null;
    const match = detected ? matchCards(detected, list).cardToRank : null;
    const found = (/** @type {number} */ card) => {
      if (!match) return '';
      const m = match.get(card);
      return m ? ` · <span class="info-panel__match" title="${esc(`the detection's card ${m.rank} (outlines overlap by ${Math.round(100 * m.iou)} %)`)}">detected as card ${m.rank}</span>`
        : ' · <span class="info-panel__match info-panel__match--none" title="the detection found no card there">not detected</span>';
    };
    const rows = list.map((/** @type {any} */ r) => {
      const card = cardOf(r);
      const on = card === s.editing;
      const pts = r.points ? Object.values(r.points).reduce((n, p) => n + /** @type {any[]} */ (p).length, 0) : 0;
      const what = [pts ? `${pts} points` : 'corners only', date(r.saved_at) || r.checked_by || '', r.note ? `“${r.note}”` : '']
        .filter(Boolean).join(' · ');
      return `<li class="info-panel__saved${on ? ' info-panel__saved--on' : ''}">
        <span><strong>Card ${card}</strong>${on ? ' (editing)' : ''} · ${esc(what)}${found(card)}</span>
        <span class="info-panel__saved-actions">
          <button type="button" class="info-panel__card" data-action="saved-edit" data-value="${card}"${on ? ' disabled' : ''}>Edit</button>
          <button type="button" class="info-panel__card" data-action="saved-remove" data-value="${card}">Remove</button>
        </span></li>`;
    }).join('');
    const editing = s.editing === null ? 'a new card (Annotate adds it)' : `card ${s.editing} (Annotate replaces it)`;
    return `<h4 class="info-panel__heading" title="several cards of one photo can be annotated; each record has its own card number">Saved cards (${list.length})</h4>
      <ul class="info-panel__saved-list">${rows}</ul>
      <p class="info-panel__meta">Editing ${editing}
        <button type="button" class="info-panel__card" data-action="saved-new"${s.editing === null ? ' disabled' : ''}>New card</button></p>`;
  }

  /**
   * The Cards row (plan 20): one button per card of the photo (choosing one detects that card), whether
   * the other cards' outlines are drawn, and the single card mode (Look for other cards off).
   * With saved cards (plan 24) each button names the saved card it matches, or "not saved".
   * @param {any} hint @param {{show: boolean, main: boolean, look: boolean}} view @param {any[]} saved
   */
  function cardsInfo(hint, view, saved) {
    const list = hint.cards || [];
    const look = (/** @type {boolean} */ on) => `<label class="info-panel__check"><input type="checkbox" data-action="cards-look"${on ? ' checked' : ''}> Look for other cards</label>`;
    if (!view.look) {
      return `<h4 class="info-panel__heading">Cards</h4>
        <p class="info-panel__meta">Single card mode: other cards in the photo are not looked for.</p>${look(false)}`;
    }
    if (list.length < 2) return '';
    const match = saved.length ? matchCards(list, saved).rankToCard : null;
    const buttons = list.map((/** @type {any} */ c) => {
      const m = match && match.get(c.rank);
      const tip = !match ? '' : m ? `\nmatches saved card ${m.card} (outlines overlap by ${Math.round(100 * m.iou)} %)`
        : '\nno saved card overlaps it: still to annotate';
      const suffix = !match ? '' : m ? ` <span class="info-panel__match">· saved card ${m.card}</span>`
        : ' <span class="info-panel__match info-panel__match--none">· not saved</span>';
      return `<button type="button" class="info-panel__card${c.rank === hint.card ? ' info-panel__card--on' : ''}"
      data-action="card-choose" data-value="${c.rank}" aria-pressed="${c.rank === hint.card}"
      title="${esc(`${c.source} · score ${fmt(c.rel_score, 2)} of card 1's${tip}`)}">Card ${c.rank}${c.rank === 1 ? ' (primary)' : ''}${suffix}</button>`;
    }).join(' ');
    return `<h4 class="info-panel__heading" title="choosing a card detects it: Hint, Adopt and the debug layers then use it">Cards (${list.length} in the photo)</h4>
      <p class="info-panel__cards">${buttons}</p>
      <label class="info-panel__check" title="the hint of card ${hint.card}: its side lines reach beyond the card and can cover the other cards'"><input type="checkbox" data-action="cards-main"${view.main !== false ? ' checked' : ''}> Show main card</label>
      <label class="info-panel__check"><input type="checkbox" data-action="cards-show"${view.show ? ' checked' : ''}> Show other cards</label>
      ${look(true)}`;
  }

  /** @param {any} hint @param {{show: boolean, main: boolean, look: boolean}} view the Cards row's settings @param {any[]} saved the saved cards */
  function hintInfo(hint, view, saved) {
    if (!hint) return '';
    if (hint.error) return `<h4 class="info-panel__heading">Detection</h4><p class="info-panel__warn">${esc(hint.error)}</p>`;
    const m = hint.metrics || {};
    const warn = (hint.warnings || []).map((/** @type {any} */ w) => `<li class="info-panel__item"><code>${esc(w.code)}</code> ${esc(w.message || '')}</li>`).join('');
    const cand = (hint.candidates || []).map((/** @type {any} */ c) =>
      `<li class="info-panel__item" title="${esc(candidateTitle(c))}"><span class="info-panel__dot" style="background:${esc(c.color)}"></span>#${c.rank} ${fmt(c.score, 3)} ${esc(c.source)}</li>`).join('');
    const used = hint.models ? Object.keys(hint.models).filter((k) => hint.models[k]).map((k) => MODEL_LABEL[k] || k) : [];
    const where = hint.source === 'browser' ? `in this browser${used.length ? `, with ${used.join(', ')}` : ', no optional models'}` : 'on the backend';
    return `<h4 class="info-panel__heading">Detection (pipeline, ${esc(where)})</h4>
      <p class="info-panel__meta">ratio ${fmt(m.ratio, 3)} · confidence ${fmt(m.confidence, 2)} · ${hint.timings ? `${fmt(hint.timings.browser_total || hint.timings.total, 1)} s` : ''}</p>
      ${warn ? `<ul class="info-panel__list">${warn}</ul>` : '<p class="info-panel__meta">no warnings</p>'}
      ${cardsInfo(hint, view, saved)}
      ${cand ? `<h4 class="info-panel__heading" title="rank · score (higher = better) · generator; hover a row for details">Candidate outlines</h4>
        <ul class="info-panel__list">${cand}</ul>` : ''}`;
  }

  function shortcuts() {
    return `<details class="info-panel__help"><summary>Shortcuts</summary><ul class="info-panel__list">
      <li><kbd>1</kbd>–<kbd>4</kbd> active edge (top, right, bottom, left), or corner (TL, TR, BR, BL) when <b>Add</b> places corners or arc guides</li>
      <li><kbd>L</kbd> help lines: fitted / neighbours · <kbd>A</kbd> next aid</li>
      <li><kbd>F</kbd> fit view · <kbd>+</kbd>/<kbd>-</kbd> zoom</li>
      <li>Tap <kbd>Alt</kbd>: show the keys on the buttons</li>
      <li><kbd>Ctrl</kbd>+<kbd>O</kbd> open · <kbd>Ctrl</kbd>+<kbd>S</kbd> save · <kbd>D</kbd> detect (in this browser) · <kbd>N</kbd> hint · <kbd>T</kbd> adopt · <kbd>E</kbd> image edges</li>
      <li><kbd>←↑→↓</kbd> nudge selection 1 px (<kbd>Shift</kbd> 0.1 px)</li>
      <li><kbd>Del</kbd> delete point / unpin corner · <kbd>Esc</kbd> deselect</li>
      <li><kbd>Ctrl</kbd>+<kbd>Z</kbd> / <kbd>Ctrl</kbd>+<kbd>Y</kbd> undo / redo</li>
      <li>Drag a corner to pin it; drag a point onto the trash to delete it; tap a point for its menu.</li>
      <li><kbd>H</kbd> hide / show points and lines · <kbd>P</kbd> side panel · <kbd>?</kbd> help and legend</li>
      <li><kbd>G</kbd> grid · <kbd>M</kbd> measure · <kbd>Backspace</kbd> last measure point off · <kbd>Z</kbd> loupe at the mouse · <kbd>X</kbd> guide lines while measuring · <kbd>C</kbd> copy the pointer position</li>
    </ul></details>`;
  }

  return { update };
}

// ==========================================================================
// Section: preview-panel — full-size output and downloads (block: preview-panel)
// ==========================================================================

/**
 * @param {HTMLElement} root the .preview-panel element
 * @param {any} store
 * @param {() => any} getSource source pixels or null
 */
function createPreviewPanel(root, store, getSource) {
  const canvas = $(root, '[data-role="output"]');
  const empty = $(root, '[data-role="empty"]');
  const inputs = { width: $(root, '[name="width"]'), margin: $(root, '[name="margin"]'), transparent: $(root, '[name="transparent"]'), radius: $(root, '[name="radius"]'), debend: $(root, '[name="debend"]') };
  const radiusInfo = $(root, '[data-role="radius-info"]');
  const debendField = $(root, '[data-role="debend-field"]');
  const debendInfo = $(root, '[data-role="debend-info"]');
  const resetRadius = $(root, '[data-reset="radius"]');
  const size = $(root, '[data-role="size"]');
  const warning = $(root, '[data-role="upscale"]');
  // the resolution select is the source of truth for the width: "original" follows the quad,
  // a dpi value fixes it, "custom" keeps what was typed (also after a browser form restore)
  const resolution = $(root, '[name="resolution"]');
  const originalOption = $(resolution, '[data-role="original"]');
  /** @type {number | null} card width in the photo, from the current quad */
  let native = null;
  /** @type {ImageData | null} */
  let last = null;
  /** @type {ReturnType<typeof setTimeout> | null} */
  let timer = null;
  let visible = true;

  function options() {
    return {
      width: Math.min(6000, Math.max(50, parseInt(inputs.width.value, 10) || native || 750)),
      margin: Math.min(500, Math.max(-500, parseInt(inputs.margin.value, 10) || 0)),
      transparent: inputs.transparent.checked,
      // corner radius in % of a standard card's (100 % ≈ 3 mm, 0 % = square)
      radiusRatio: CORNER_RADIUS_RATIO * Math.min(200, Math.max(0, Number(inputs.radius.value) || 0)) / 100,
      bend: bend(),
    };
  }

  /** The fitted bend for the output, or null (no bent edge, or Straighten bends is off). */
  function bend() {
    const b = deriveBend(store.getState());
    return b && b.active && inputs.debend.checked ? b.bend : null;
  }

  /**
   * The curved-edge controls: Straighten bends only when an edge is bent; the corner radius
   * defaults to the arc guides' radius when there are any (a value typed by hand is kept).
   */
  function syncBend() {
    const b = deriveBend(store.getState());
    debendField.hidden = !(b && b.active);
    if (b && b.active) {
      const bent = EDGES.filter((_, i) => b.maxAbs[i] >= 0.05);
      const peak = Math.max(...b.maxAbs);
      debendInfo.textContent = `up to ${peak.toFixed(1)} px: ${bent.join(', ')}`;
    }
    const pct = b && b.radiusRatio !== null ? String(Math.round(100 * b.radiusRatio / CORNER_RADIUS_RATIO)) : '100';
    const input = inputs.radius;
    if (input.defaultValue !== pct) {
      const following = input.value === input.defaultValue;
      input.defaultValue = pct;
      if (following) input.value = pct;
    }
    fromArcs = !!b && b.radiusRatio !== null;
    resetRadius.title = fromArcs ? `Back to ${pct} % (from the arc guides)` : 'Back to 100 % (standard card)';
    resetRadius.setAttribute('aria-label', `Reset the corner radius to ${pct} %`);
  }
  let fromArcs = false;

  /** Set the width from the chosen resolution. */
  function syncWidth() {
    const v = resolution.value;
    if (v === 'original') { if (native) inputs.width.value = String(native); }
    else if (v !== 'custom') inputs.width.value = String(dpiWidth(Number(v)));
  }

  /** Upscaling factor of the current width over the photo's own resolution, or null if none. */
  function upscale() {
    const f = native ? options().width / native : 0;
    return f > 1.02 ? f : null;
  }

  /** Width and corner radius follow the current quad and arc guides (also while the tab is hidden). */
  function sync() {
    const d = derive(store.getState());
    native = d.quad ? nativeWidth(d.quad) : null;
    originalOption.textContent = native ? `Original (${native} px)` : 'Original';
    syncWidth();
    syncBend();
    return d;
  }

  function render() {
    timer = null;
    const s = store.getState();
    const d = sync();
    updateResets(); // also catches fields the browser restored on reload without an input event
    const src = d.quad && d.convex ? getSource() : null;
    const o = options();
    const out = outputSize(o.width, o.margin);
    size.textContent = `Image size ${out.width} × ${out.height} px · ${Math.round(widthDpi(o.width))} dpi`;
    const f = upscale();
    warning.hidden = !f;
    inputs.radius.disabled = !o.transparent;
    const rpx = o.radiusRatio * o.width;
    const arcs = fromArcs && inputs.radius.value === inputs.radius.defaultValue ? ', from arc guides' : '';
    radiusInfo.textContent = o.transparent ? `= ${rpx.toFixed(rpx < 10 ? 1 : 0)} px · ${(o.radiusRatio * 63).toFixed(1)} mm${arcs}` : '';
    if (f) warning.textContent = `Upscaled ×${f.toFixed(2)}: the card is only ${native} px wide in the photo, so the extra pixels add no detail.`;
    last = src && d.quad ? rectify(src, d.quad, o) : null;
    canvas.hidden = !last;
    empty.hidden = !!last;
    empty.textContent = !s.image ? 'Open an image to start.' : !d.quad ? 'Place 2 points on every edge to see the straightened card.' : 'The quad is not convex.';
    if (last) putImage(canvas, last);
  }

  /** Re-render shortly after the last change (i.e. once a drag ends), not on every move. */
  function schedule() {
    if (!visible) return;
    if (timer) clearTimeout(timer);
    timer = setTimeout(render, 250);
  }

  for (const el of Object.values(inputs)) el.addEventListener('change', schedule);
  for (const el of [inputs.width, inputs.margin, inputs.radius]) el.addEventListener('input', schedule);

  resolution.addEventListener('change', () => { syncWidth(); updateResets(); schedule(); });
  // typing a width: the resolution becomes the matching preset, else "custom"
  inputs.width.addEventListener('input', () => {
    const w = Number(inputs.width.value);
    const preset = [...resolution.options].find((o) => o.value !== 'custom'
      && (o.value === 'original' ? w === native : w === dpiWidth(Number(o.value))));
    resolution.value = preset ? preset.value : 'custom';
  });

  // ↺ next to a field: back to the original resolution / no margin, shown only when changed
  const resets = $$(root, '[data-reset]');
  function updateResets() {
    for (const b of resets) {
      if (b.dataset.reset === 'width') {
        b.hidden = resolution.value === 'original';
        b.title = `Back to the original resolution${native ? ` (${native} px)` : ''}`;
      } else {
        const input = inputs[/** @type {'margin' | 'radius'} */ (b.dataset.reset)];
        b.hidden = Number(input.value) === Number(input.defaultValue) || input.disabled;
      }
    }
  }
  for (const b of resets) {
    b.addEventListener('click', (/** @type {Event} */ e) => {
      e.preventDefault(); // inside a <label>: do not forward the click to the input
      if (b.dataset.reset === 'width') { resolution.value = 'original'; syncWidth(); }
      else { const input = inputs[/** @type {'margin' | 'radius'} */ (b.dataset.reset)]; input.value = input.defaultValue; }
      updateResets();
      schedule();
      (b.dataset.reset === 'width' ? resolution : inputs[/** @type {'margin' | 'radius'} */ (b.dataset.reset)]).focus();
    });
  }
  for (const el of [inputs.width, inputs.margin, inputs.radius]) {
    el.addEventListener('input', updateResets);
    el.addEventListener('change', updateResets);
  }
  addEventListener('pageshow', updateResets);
  updateResets();

  return {
    update: schedule,
    bend,
    /** @param {boolean} on */
    setVisible(on) { visible = on; if (on) schedule(); },
    /** Current output, rendered now if needed. */
    output() { if (timer || !last) render(); return last; },
    options,
    /** The options for the current points, without rendering (for the Edges tab). */
    settings() { sync(); return options(); },
    upscale,
    /** Print resolution of the current card width. */
    dpi() { return widthDpi(options().width); },
  };
}

/**
 * Move a floating panel by dragging `handle` (not its buttons), kept inside its positioned parent.
 * Used by the mini preview (its header) and the measure panel (its grip).
 * @param {HTMLElement} root the panel (position: absolute) @param {HTMLElement} handle
 */
function draggable(root, handle) {
  /** @type {{x: number, y: number, left: number, top: number} | null} */
  let drag = null;
  handle.addEventListener('pointerdown', (/** @type {PointerEvent} */ e) => {
    if (/** @type {HTMLElement} */ (e.target).closest('button')) return;
    const r = root.getBoundingClientRect(), pr = /** @type {HTMLElement} */ (root.offsetParent || document.body).getBoundingClientRect();
    drag = { x: e.clientX, y: e.clientY, left: r.left - pr.left, top: r.top - pr.top };
    handle.setPointerCapture(e.pointerId);
  });
  handle.addEventListener('pointermove', (/** @type {PointerEvent} */ e) => {
    if (!drag) return;
    const pr = /** @type {HTMLElement} */ (root.offsetParent || document.body).getBoundingClientRect();
    const left = Math.min(Math.max(0, drag.left + e.clientX - drag.x), pr.width - root.offsetWidth);
    const top = Math.min(Math.max(0, drag.top + e.clientY - drag.y), pr.height - root.offsetHeight);
    Object.assign(root.style, { left: `${left}px`, top: `${top}px`, right: 'auto' });
    root.dataset.moved = 'true'; // placed by hand: automatic placement leaves it alone
  });
  const stop = () => { drag = null; };
  handle.addEventListener('pointerup', stop);
  handle.addEventListener('pointercancel', stop);
}

// ==========================================================================
// Section: mini-preview — small live rectified card while picking (block: mini-preview)
// ==========================================================================

/**
 * @param {HTMLElement} root the .mini-preview element (inside the viewer)
 * @param {any} store
 * @param {() => any} getSource
 * @param {() => any} [getBend] the bend to straighten (the output panel's choice), or null
 */
function createMiniPreview(root, store, getSource, getBend = () => null) {
  const canvas = $(root, '[data-role="mini"]');
  const header = $(root, '.mini-preview__header');
  const toggle = $(root, '[data-action="mini-toggle"]');
  let frame = 0;
  let collapsed = false;

  function render() {
    frame = 0;
    const s = store.getState();
    const on = s.preview;
    const d = derive(s);
    root.classList.toggle('mini-preview--visible', on && !!s.image);
    root.classList.toggle('mini-preview--collapsed', collapsed);
    if (!on || collapsed || !s.image) return;
    const src = d.quad && d.convex ? getSource() : null;
    const img = src && d.quad ? rectify(src, d.quad, { width: 160, bend: getBend() }) : null;
    root.classList.toggle('mini-preview--empty', !img);
    if (img) putImage(canvas, img);
  }

  function update() {
    if (!frame) frame = requestAnimationFrame(render);
  }

  toggle.addEventListener('click', () => {
    collapsed = !collapsed;
    toggle.textContent = collapsed ? '▸' : '▾';
    update();
  });

  draggable(root, header); // drag the preview around by its header

  return { update };
}

// ==========================================================================
// Section: edge-panel — active edge, Image edges and Clear, floating over the image (block: edge-panel)
// ==========================================================================

/**
 * Add (what a click places), the four slots (edges for edge points and bend guides, corners for
 * corner pins and arc guides, each with its count), Image edges and Clear. Shown with the points and lines (the
 * eye), hidden in measure mode, where clicks measure and nothing is edited.
 * @param {HTMLElement} root the .edge-panel element (inside the viewer)
 * @param {any} store
 * @param {(action: string, el: HTMLElement, value?: string) => void} onAction
 */
function createEdgePanel(root, store, onAction) {
  draggable(root, $(root, '[data-role="grip"]'));
  root.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
    if (el && root.contains(el)) onAction(/** @type {string} */ (el.dataset.action), el);
  });
  const placeEl = $(root, '[data-combo="place"]');
  const placeCombo = createComboButton(placeEl, { label: 'Add', key: 'B', options: PLACE_KINDS, onSelect: (v) => onAction('place', placeEl, v) });
  const EDGE_NAME = { top: 'Top', right: 'Right', bottom: 'Bottom', left: 'Left' };
  const CORNER_NAME = { TL: 'Top left', TR: 'Top right', BR: 'Bottom right', BL: 'Bottom left' };
  const SLOT_CLASSES = ['top', 'right', 'bottom', 'left', 'TL', 'TR', 'BR', 'BL'].map((m) => `edge-panel__button--${m}`);
  function update() {
    const s = store.getState();
    root.hidden = !s.image || !s.showPicks || s.measure.on;
    if (root.hidden) return;
    placeCombo.set(s.place);
    placeEl.classList.toggle('edge-panel__combo--guide', s.place !== 'point'); // not the default kind: stands out
    const corners = placesCorner(s);
    root.classList.toggle('edge-panel--corners', corners);
    $$(root, '[data-action="slot"]').forEach((btn, i) => {
      const e = EDGES[i], c = CORNERS[i];
      // edge kinds: the edge's points (≥ 2 done) or bend guides (≥ 1); corner kinds: its pin or arc guide (0/1)
      const n = s.place === 'point' ? mainCount(s.points[e])
        : s.place === 'guide' ? s.points[e].length - mainCount(s.points[e])
          : cornerFilled(s, s.place, c) ? 1 : 0;
      const done = s.place === 'point' ? n >= MIN_POINTS : n >= 1;
      const active = corners ? s.activeCorner === c : s.activeEdge === e;
      for (const cls of SLOT_CLASSES) btn.classList.toggle(cls, cls === `edge-panel__button--${corners ? c : e}`);
      btn.classList.toggle('edge-panel__button--active', active);
      btn.classList.toggle('edge-panel__button--done', done);
      btn.setAttribute('aria-pressed', String(active));
      $(btn, '[data-role="label"]').textContent = corners ? CORNER_NAME[c] : EDGE_NAME[e];
      $(btn, '[data-role="count"]').textContent = String(n);
      btn.title = corners ? `${CORNER_NAME[c]} corner (${i + 1})${n ? (s.place === 'arc' ? ': has its arc guide' : ': pinned') : ''}`
        : `${EDGE_NAME[e]} edge (${i + 1})`;
    });
  }
  return { update };
}

// ==========================================================================
// Section: measure-panel — pointer readout, grid, two-point measure (block: measure-panel)
// ==========================================================================

/** Measuring grid settings (G steps through them; Auto follows the zoom). */
const GRIDS = [
  { value: 'off', label: 'Off', title: 'No grid' },
  { value: 'auto', label: 'Auto', title: 'Spacing follows the zoom (at least 8 screen px)' },
  { value: 'fine', label: 'Auto (fine)', title: 'Spacing follows the zoom, twice as dense' },
  { value: '1', label: '1 px', title: 'Every photo pixel (shown when zoomed in far enough)' },
  { value: '5', label: '5 px', title: 'Every 5 photo pixels' },
  { value: '10', label: '10 px', title: 'Every 10 photo pixels' },
  { value: '50', label: '50 px', title: 'Every 50 photo pixels' },
  { value: '100', label: '100 px', title: 'Every 100 photo pixels' },
];

/** Measure kinds (the measure combo's list). */
const MEASURES = [
  { value: 'point', label: 'Point', title: 'one point: its coordinate and its distance to the outline' },
  { value: 'distance', label: 'Distance', title: 'two points: their distance (a third click starts over)' },
  { value: 'polygon', label: 'Polygon', title: 'any number of points, closed: perimeter and area' },
];

/** Copy formats (the copy combo's list). */
const COPY_FORMATS = [
  { value: 'text', label: 'Text', title: 'readable: points with their offsets, distance or perimeter and area' },
  { value: 'json', label: 'JSON', title: 'only the points, as [[x, y], …]' },
];

/** @param {number} v */
const signedPx = (v) => `${v < 0 ? '−' : '+'}${Math.abs(v).toFixed(1)} px`;

/**
 * @param {HTMLElement} root the .measure-panel element (inside the viewer)
 * @param {any} store
 * @param {(action: string, el: HTMLElement, value?: string) => void} onAction
 * @param {() => number} getScale the viewer's current scale (screen px per photo px)
 */
function createMeasurePanel(root, store, onAction, getScale) {
  const readout = $(root, '[data-role="readout"]');
  const stepEl = $(root, '[data-role="step"]');
  const removeLast = $(root, '[data-action="measure-remove-last"]');
  const clear = $(root, '[data-action="measure-clear"]');
  const gridEl = $(root, '[data-combo="grid"]');
  const measureEl = $(root, '[data-combo="measure"]');
  const copyEl = $(root, '[data-combo="copy"]');
  const grid = createComboButton(gridEl, { label: 'Grid', key: 'G', options: GRIDS, onSelect: (v) => onAction('grid', gridEl, v) });
  const measure = createComboButton(measureEl, {
    label: 'Measure', split: true, more: 'the other kinds', options: MEASURES,
    onSelect: (v) => onAction('measure', measureEl, v), onMain: () => onAction('measure-toggle', measureEl),
  });
  const copy = createComboButton(copyEl, {
    label: 'Copy', split: true, more: 'the other format', options: COPY_FORMATS,
    onSelect: (v) => onAction('measure-copy', copyEl, v),
  });
  const combos = [gridEl, measureEl, copyEl];
  root.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
    if (el && root.contains(el) && !combos.some((c) => c.contains(el))) onAction(/** @type {string} */ (el.dataset.action), el);
  });
  /** @type {{x: number, y: number} | null} */
  let pointer = null;
  /** @type {{x: number, y: number} | null} */
  let lastPointer = null;
  draggable(root, $(root, '[data-role="grip"]'));

  /** @param {any} s */
  function measurementText(s) {
    const { mode, points, on } = s.measure;
    const n = points.length;
    if (mode === 'polygon' && n) {
      return `${n} point${n === 1 ? '' : 's'} · perimeter ${pathLength(points, n > 2).toFixed(1)} px`
        + (n > 2 ? ` · area ${polygonArea(points).toFixed(0)} px²` : '');
    }
    if (mode === 'distance' && n === 2) {
      const [a, b] = points;
      const dx = b.x - a.x, dy = b.y - a.y;
      return `A→B ${Math.hypot(dx, dy).toFixed(1)} px (dx ${dx.toFixed(1)}, dy ${dy.toFixed(1)})`;
    }
    if (n) {
      const p = points[0], o = offsetToOutline(s, p);
      return `${mode === 'distance' ? 'A ' : ''}x ${p.x.toFixed(1)} · y ${p.y.toFixed(1)}` + (o ? ` · ${o.side} ${signedPx(o.d)}` : '');
    }
    if (!on) return 'Move over the photo';
    return mode === 'point' ? 'Click a point' : mode === 'distance' ? 'Click the first point' : 'Click to add points';
  }

  function render() {
    const s = store.getState();
    root.hidden = !s.image || !s.showMeasure;
    if (root.hidden) return;
    const p = pointer;
    let text;
    if (p) {
      const o = offsetToOutline(s, p);
      text = `x ${p.x.toFixed(1)} · y ${p.y.toFixed(1)}` + (o ? ` · ${o.side} ${signedPx(o.d)}` : '');
    } else text = measurementText(s);
    readout.textContent = text;
    grid.set(s.grid);
    if (s.grid === 'off') stepEl.textContent = '';
    else {
      const st = gridSteps(getScale(), s.grid === 'auto' || s.grid === 'fine' ? s.grid : Number(s.grid));
      stepEl.textContent = st.visible ? `${st.minor} px` : 'zoom in';
    }
    measure.set(s.measure.mode);
    measureEl.classList.toggle('measure-panel__combo--active', s.measure.on);
    const main = $(measureEl, '[data-role="main"]');
    main.setAttribute('aria-pressed', String(s.measure.on));
    main.title = s.measure.on ? `Measuring (${s.measure.mode}): click to stop (M). ▾ for the other kinds.`
      : `Measure ${s.measure.mode === 'point' ? 'a point' : s.measure.mode === 'distance' ? 'a distance' : 'a polygon'}: clicks add no edge points (M). ▾ for the other kinds.`;
    const hasPoints = s.measure.on && s.measure.points.length > 0;
    removeLast.hidden = !hasPoints;
    clear.hidden = !hasPoints;
    const loupe = $(root, '[data-action="hover-loupe"]');
    loupe.classList.toggle('measure-panel__button--active', s.hoverLoupe);
    loupe.setAttribute('aria-pressed', String(s.hoverLoupe));
    const guides = $(root, '[data-action="cross-guides"]');
    guides.classList.toggle('measure-panel__button--active', s.crossGuides);
    guides.setAttribute('aria-pressed', String(s.crossGuides));
  }

  return {
    update: render,
    /** Pointer over the photo (null: left the canvas). @param {{x: number, y: number} | null} p */
    setPointer(p) { pointer = p; if (p) lastPointer = p; render(); },
    /** The pointer position Copy uses without a measurement. */
    get lastPointer() { return lastPointer; },
    /** The chosen copy format. */
    get copyFormat() { return copy.value; },
  };
}

// ==========================================================================
// Section: status-bar — hints for what a click and the keys do now (block: status-bar)
// ==========================================================================

/**
 * The bar at the bottom of the page. `update` takes the segments of `picker.statusHint`.
 * @param {HTMLElement} root the .status-bar element
 */
function createStatusBar(root) {
  let last = '';
  return {
    /** @param {{text?: string, kbd?: string}[][]} segments */
    update(segments) {
      const html = segments.map((seg) => seg.map((x) => (x.kbd ? `<kbd>${esc(x.kbd)}</kbd>` : esc(x.text || ''))).join(''))
        .join('<span class="status-bar__sep"> · </span>');
      if (html === last) return;
      last = html;
      root.innerHTML = html;
      root.title = root.textContent || '';
    },
  };
}

// ==========================================================================
// Section: side-panel — tabs for output, info and layers (block: side-panel)
// ==========================================================================

/** @param {HTMLElement} root @param {(tab: string) => void} onTab */
function createSidePanel(root, onTab) {
  let current = 'output';
  /** @param {string} tab */
  function show(tab) {
    current = tab;
    for (const b of $$(root, '[data-tab-button]')) b.classList.toggle('side-panel__tab--active', b.dataset.tabButton === tab);
    for (const p of $$(root, '[data-tab]')) p.hidden = p.dataset.tab !== tab;
    onTab(tab);
  }
  const collapse = $(root, '[data-role="collapse"]');
  /** @param {boolean} [on] open or close; toggles without an argument */
  function toggle(on) {
    const open = on ?? root.classList.contains('side-panel--collapsed');
    root.classList.toggle('side-panel--collapsed', !open);
    collapse.title = open ? 'Hide the side panel (P)' : 'Show the side panel (P)';
    collapse.setAttribute('aria-expanded', String(open));
    onTab(open ? current : ''); // '' = nothing visible: the output stops re-rendering
  }
  root.addEventListener('click', (e) => {
    const t = /** @type {HTMLElement} */ (e.target);
    if (t.closest('[data-role="collapse"]')) { toggle(); return; }
    const b = /** @type {HTMLElement | null} */ (t.closest('[data-tab-button]'));
    if (!b) return;
    if (root.classList.contains('side-panel--collapsed')) { current = /** @type {string} */ (b.dataset.tabButton); toggle(true); }
    show(/** @type {string} */ (b.dataset.tabButton));
  });
  return {
    show,
    toggle,
    get current() { return current; },
    get open() { return !root.classList.contains('side-panel--collapsed'); },
  };
}

// ==========================================================================
// Section: toast — short messages (block: toast)
// ==========================================================================

/** @param {HTMLElement} root the .toast-stack element */
function createToasts(root) {
  /** @param {string} message @param {'info' | 'ok' | 'error'} [kind] @param {number} [ms] */
  function show(message, kind = 'info', ms = 3500) {
    const el = document.createElement('div');
    el.className = `toast toast--${kind}`;
    el.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    el.textContent = message;
    root.appendChild(el);
    requestAnimationFrame(() => el.classList.add('toast--visible'));
    setTimeout(() => { el.classList.remove('toast--visible'); setTimeout(() => el.remove(), 300); }, ms);
  }
  return { show };
}

// ==========================================================================
// Section: dialog — modal choices such as "restore points?" (block: dialog)
// ==========================================================================

/** @param {HTMLDialogElement} el the .dialog element */
function createDialog(el) {
  /**
   * @param {{title: string, message: string, warnings?: string[], buttons: {label: string, value: string, primary?: boolean}[]}} opts
   * @returns {Promise<string>} value of the chosen button ('' when dismissed)
   */
  function ask(opts) {
    el.innerHTML = `<form method="dialog" class="dialog__form">
      <h2 class="dialog__title">${esc(opts.title)}</h2>
      <p class="dialog__message">${esc(opts.message)}</p>
      ${(opts.warnings || []).map((w) => `<p class="dialog__warning">⚠ ${esc(w)}</p>`).join('')}
      <div class="dialog__buttons">${opts.buttons.map((b) =>
        `<button class="dialog__button${b.primary ? ' dialog__button--primary' : ''}" value="${esc(b.value)}">${esc(b.label)}</button>`).join('')}</div>
    </form>`;
    return new Promise((resolve) => {
      el.addEventListener('close', () => resolve(el.returnValue || ''), { once: true });
      el.returnValue = '';
      el.showModal();
      const primary = /** @type {HTMLElement | null} */ (el.querySelector('.dialog__button--primary'));
      if (primary) primary.focus();
    });
  }
  /** Show informational HTML (trusted, built by this file) with a close button. @param {string} title @param {string} html */
  function info(title, html) {
    el.classList.add('dialog--wide');
    el.innerHTML = `<form method="dialog" class="dialog__form">
      <header class="dialog__header"><h2 class="dialog__title">${esc(title)}</h2>
        <button class="dialog__close" value="close" title="Close (Esc)" aria-label="Close">✕</button></header>
      <div class="dialog__content">${html}</div>
    </form>`;
    // a click on the backdrop (outside the form) closes it
    /** @param {MouseEvent} e */
    const onClick = (e) => { if (e.target === el) el.close(); };
    el.addEventListener('click', onClick);
    return new Promise((resolve) => {
      el.addEventListener('close', () => { el.removeEventListener('click', onClick); el.classList.remove('dialog--wide'); resolve(''); }, { once: true });
      el.showModal();
      el.scrollTo(0, 0);
      /** @type {HTMLElement} */ (el.querySelector('.dialog__close')).focus({ preventScroll: true });
    });
  }
  /**
   * Ask for a line of text (e.g. a note). Enter or the primary button confirms; Shift+Enter makes a new line.
   * @param {{title: string, message: string, value?: string, placeholder?: string, confirm: string}} opts
   * @returns {Promise<string | null>} the text, or null when cancelled
   */
  function prompt(opts) {
    el.innerHTML = `<form method="dialog" class="dialog__form">
      <h2 class="dialog__title">${esc(opts.title)}</h2>
      <p class="dialog__message">${esc(opts.message)}</p>
      <textarea class="dialog__input" rows="3" placeholder="${esc(opts.placeholder || '')}" aria-label="${esc(opts.title)}"></textarea>
      <div class="dialog__buttons">
        <button class="dialog__button dialog__button--primary" value="ok">${esc(opts.confirm)}</button>
        <button class="dialog__button" value="">Cancel</button>
      </div>
    </form>`;
    const input = /** @type {HTMLTextAreaElement} */ (el.querySelector('.dialog__input'));
    input.value = opts.value || '';
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); el.close('ok'); }
    });
    return new Promise((resolve) => {
      el.addEventListener('close', () => resolve(el.returnValue === 'ok' ? input.value.trim() : null), { once: true });
      el.returnValue = '';
      el.showModal();
      input.focus();
      input.select();
    });
  }
  /**
   * A question with trusted HTML content (e.g. a checklist built by the caller) and buttons.
   * @param {{title: string, html: string, buttons: {label: string, value: string, primary?: boolean}[]}} opts
   * @returns {Promise<{value: string, checked: Set<string>}>} the button ('' when dismissed) and the names of the checked boxes
   */
  function form(opts) {
    el.classList.add('dialog--wide');
    el.innerHTML = `<form method="dialog" class="dialog__form">
      <h2 class="dialog__title">${esc(opts.title)}</h2>
      <div class="dialog__content">${opts.html}</div>
      <div class="dialog__buttons">${opts.buttons.map((b) =>
        `<button class="dialog__button${b.primary ? ' dialog__button--primary' : ''}" value="${esc(b.value)}">${esc(b.label)}</button>`).join('')}</div>
    </form>`;
    return new Promise((resolve) => {
      el.addEventListener('close', () => {
        el.classList.remove('dialog--wide');
        const checked = new Set(/** @type {HTMLInputElement[]} */ ($$(el, 'input[type="checkbox"]')).filter((c) => c.checked).map((c) => c.name));
        resolve({ value: el.returnValue || '', checked });
      }, { once: true });
      el.returnValue = '';
      el.showModal();
      const primary = /** @type {HTMLElement | null} */ (el.querySelector('.dialog__button--primary'));
      if (primary) primary.focus();
    });
  }
  /**
   * A panel that stays open while its buttons act: `render()` gives the trusted HTML, a click on an
   * element with data-panel-action (or a change of an input with it) calls `onAction`, then it renders again.
   * @param {{title: string, render: () => string, onAction: (action: string, el: HTMLElement) => Promise<void> | void}} opts
   * @returns {{done: Promise<void>, refresh: () => void}}
   */
  function panel(opts) {
    el.classList.add('dialog--wide');
    el.innerHTML = `<form method="dialog" class="dialog__form">
      <header class="dialog__header"><h2 class="dialog__title">${esc(opts.title)}</h2>
        <button class="dialog__close" value="close" title="Close (Esc)" aria-label="Close">✕</button></header>
      <div class="dialog__content" data-role="panel"></div>
    </form>`;
    const body = /** @type {HTMLElement} */ (el.querySelector('[data-role="panel"]'));
    const refresh = () => { if (el.open) body.innerHTML = opts.render(); };
    body.innerHTML = opts.render();
    /** @param {Event} e */
    const act = async (e) => {
      const t = /** @type {HTMLElement} */ (/** @type {HTMLElement} */ (e.target).closest('[data-panel-action]'));
      if (!t || (e.type === 'click' && t instanceof HTMLInputElement)) return;
      if (e.type === 'click') e.preventDefault();
      await opts.onAction(/** @type {string} */ (t.dataset.panelAction), t);
      refresh();
    };
    body.addEventListener('click', act);
    body.addEventListener('change', act);
    const done = new Promise((resolve) => {
      el.addEventListener('close', () => {
        body.removeEventListener('click', act);
        body.removeEventListener('change', act);
        el.classList.remove('dialog--wide');
        resolve(undefined);
      }, { once: true });
    });
    el.showModal();
    /** @type {HTMLElement} */ (el.querySelector('.dialog__close')).focus({ preventScroll: true });
    return { done: /** @type {Promise<void>} */ (done), refresh };
  }
  return { ask, info, prompt, form, panel };
}

// ==========================================================================
// Section: help — legend of the drawing and shortcuts (content for dialog.info)
// ==========================================================================

/** Small SVG symbols matching the canvas drawing. @param {string} kind @param {string} [color] */
function symbol(kind, color = 'currentColor') {
  const svg = (/** @type {string} */ body) => `<svg class="help__symbol" viewBox="0 0 40 20" aria-hidden="true">${body}</svg>`;
  switch (kind) {
    case 'point': return svg(`<line x1="0" y1="10" x2="40" y2="10" stroke="${color}" stroke-width="1.5"/><circle cx="20" cy="10" r="5" fill="${color}" stroke="#000" stroke-width="1.5"/>`);
    case 'residual': return svg(`<line x1="0" y1="14" x2="40" y2="14" stroke="${color}" stroke-width="1.5"/><circle cx="14" cy="8" r="4" fill="${color}" stroke="#000"/><text x="20" y="8" font-size="9" fill="${color}">+1.7</text>`);
    case 'ring': return svg('<circle cx="20" cy="10" r="7" fill="none" stroke="#fff" stroke-width="1.5"/><path d="M16 10h8M20 6v8" stroke="#fff"/>');
    case 'diamond': return svg('<path d="M20 2l8 8-8 8-8-8z" fill="rgba(255,255,255,.25)" stroke="#fff" stroke-width="1.5"/>');
    case 'pin': return svg('<path d="M10 2l6 6-6 6-6-6z" fill="none" stroke="#fff"/><line x1="10" y1="8" x2="32" y2="12" stroke="#fff" stroke-dasharray="3 2"/><circle cx="32" cy="12" r="3" fill="none" stroke="#fff"/>');
    case 'hint': return svg('<line x1="0" y1="10" x2="40" y2="10" stroke="var(--color-hint, #9cf)" stroke-width="1.5" stroke-dasharray="3 5"/>');
    case 'bad': return svg('<line x1="0" y1="10" x2="40" y2="10" stroke="var(--color-bad)" stroke-width="2" stroke-dasharray="8 4"/>');
    case 'edges': return svg('<line x1="0" y1="10" x2="40" y2="10" stroke="#888" stroke-width="1"/>'
      + ['top', 'right', 'bottom', 'left'].map((e, i) => `<circle cx="${5 + i * 10}" cy="10" r="4" fill="var(--edge-${e})" stroke="#000"/>`).join(''));
    case 'samples': return svg(`<path d="M2 11Q20 7 38 11" fill="none" stroke="#fff" stroke-width="1" stroke-dasharray="4 3" opacity=".75"/>`
      + [4, 12, 20, 28, 36].map((x) => `<circle cx="${x}" cy="${x === 20 ? 9 : x === 4 || x === 36 ? 11 : 9.8}" r="2.2" fill="rgba(0,0,0,.6)" stroke="${color}" stroke-width="1.2"/>`).join(''));
    case 'arc': return svg(`<path d="M4 18V12Q4 4 12 4H36" fill="none" stroke="${color}" stroke-width="1" opacity=".7"/>`
      + '<rect x="3.4" y="3.4" width="6" height="6" fill="rgba(0,0,0,.6)" stroke="#fff" stroke-width="1.2"/>');
    case 'segments': return svg(`<path d="M0 14L40 6M0 6L40 15" stroke="${color}" stroke-width="1.2"/>`);
    default: return '';
  }
}

/**
 * Controls drawn in the help's text as they look in the app; pictures only, a click does nothing.
 * `drawButton`: a plain button; `drawCombo`: one with ▾; `drawIconButton`: with the icon of the toolbar button that
 * has this data-action (taken from the toolbar, so the two cannot differ); CHIP: the connection dot with its ▾.
 */
const drawButton = (/** @type {string} */ html) => `<span class="help__button">${html}</span>`;
const drawCombo = (/** @type {string} */ label, value = '') => drawButton(`${value ? `<span class="help__button-label">${label}:</span> ${value}` : label}<span class="help__button-arrow">▾</span>`);
const drawIconButton = (/** @type {string} */ action) => drawButton(`<svg class="help__button-icon" viewBox="0 0 24 24" aria-hidden="true">${$(document, `[data-action="${action}"] svg`).innerHTML}</svg>`);
const CHIP = '<span class="help__chip"><span class="help__chip-dot"></span>▾</span>';

/** The help dialog's content. A box is a button, a key cap a key, an icon with a name in italics a menu entry. */
function helpHTML() {
  const row = (/** @type {string} */ sym, /** @type {string} */ text) => `<li class="help__item"><span class="help__symbols">${sym}</span><span>${text}</span></li>`;
  const edge = (/** @type {string} */ e) => `var(--edge-${e})`;
  // the name of a menu entry with its icon, kept on one line
  const entry = (/** @type {string} */ menu, /** @type {string} */ value, /** @type {string} */ html) => `<span class="help__entry">${menuIcon(menu, value)}${html}</span>`;
  return `<div class="help"><div class="help__column help__column--legend"><p class="help__intro">Click twice on every straight edge of the card (top, right, bottom, left). Each edge gets a line through its points; the corners are where neighbouring lines cross, so rounded or hidden corners do not matter.</p>
    <h3 class="help__heading">On the image</h3>
    <ul class="help__list">
      ${row(symbol('edges'), 'Points of the top, right, bottom and left edge, with the edge line through them. Points of the active edge have a white ring.')}
      ${row(symbol('residual', edge('top')), 'With 3 or more points on an edge: distance of each point from the edge\'s fitted line, in image pixels. <b>+</b> = outside the line (away from the card), <b>−</b> = inside. A point with a large value is probably off the edge.')}
      ${row(symbol('segments', edge('left')), `${drawCombo('Lines', 'Neighbours')} draws a line through each pair of neighbouring points instead. Lines that do not overlap show a bent edge or a stray point.`)}
      ${row(symbol('ring'), 'Corner at the intersection of two edge lines (TL, TR, BR, BL).')}
      ${row(symbol('diamond'), 'Pinned corner: dragged by hand, it no longer follows the edge lines. Unpin it from its menu (tap it) or drag it onto the trash.')}
      ${row(symbol('pin'), 'How far a pinned corner is from the intersection of its edge lines: pixels · % of the card diagonal.')}
      ${row(symbol('hint'), `Detected outline (${drawButton('Hint')}): from the backend, or from the same pipeline in this browser (the status ${CHIP} chooses where the detection runs). ${drawCombo('Adopt')} turns it into 2 points per edge; its ▾ switches these ${entry('adopt', 'corners', '<i>Corners</i>')} and the ${entry('adopt', 'outline', '<i>Outline</i>')} on and off separately.`)}
      ${row(symbol('samples', edge('bottom')), '<i>Outline</i>: the detected outline as a thin dashed line (a fixed reference: it does not follow your edits), with bend guides where an edge curves. The lines use only the points; the bend guides bend the edge: its fitted curve is drawn in the edge colour, and the output straightens it (<i>Straighten bends</i> in the Output tab). Tap a guide to use it as a point; tap a point and ○ to use it as a bend guide (also without the backend).')}
      ${row(symbol('arc', '#fff'), `Arc guide: one point on each rounded corner of the outline, from ${drawCombo('Adopt')} Outline or placed by hand (${drawCombo('Add', 'Arc guide')}). It sets the corner radius of the transparent output (and the info panel) and is saved with the points, but never moves a corner.`)}
      ${row(symbol('bad'), 'The corners do not form a convex shape: some point is on the wrong edge.')}
    </ul></div>
    <div class="help__column help__column--usage"><h3 class="help__heading">Aid and output</h3>
    <ul class="help__list help__list--plain">
      <li>${entry('aid', 'outside', '<b>Fade outside</b>')} darkens the photo around the card; ${entry('aid', 'inside', '<b>Fade card</b>')} darkens the card itself, so its border against the background is easier to see. ${entry('aid', 'preview', '<b>Preview</b>')} shows a small live straightened card.</li>
      <li>Output panel: <b>Card width</b> scales the straightened card (the height follows the 63:88 card ratio). <b>Margin</b> adds that many pixels of the photo around the card on every side; a negative margin cuts into the card.</li>
    </ul>
    <h3 class="help__heading">Mouse and touch</h3>
    <ul class="help__list help__list--plain">
      <li>Click or tap to add a point to the active edge; drag a point or corner to move it (a magnifier appears).</li>
      <li>The edges panel at the top left (drag it by ⠿) starts with ${drawCombo('Add')} (<kbd>B</kbd>): what a click adds. ${entry('place', 'point', '<i>Edge point</i>')} (the default) and ${entry('place', 'guide', '<i>Bend guide</i>')} go to the active edge; ${entry('place', 'corner', '<i>Corner</i>')} pins the active corner where you click, and ${entry('place', 'arc', '<i>Arc guide</i>')} places the active corner's arc guide (a point on its rounded edge). The four buttons after it follow that choice: the edges with their count of edge points or bend guides, or the corners with 0 or 1. After a corner gets its pin or arc guide, the next open corner becomes active; a corner that has one takes no second (drag it, or delete it first). ${drawButton('Image edges')} puts all four edges on the image border, for a scan that fills the image (it replaces points, pins and guides). ${drawButton('Clear')} removes all points. The panel shows and hides with the points (${drawIconButton('picks-toggle')}) and is hidden in measure mode, where clicks only measure.</li>
      <li>The eye ${drawIconButton('picks-toggle')} (<kbd>H</kbd>) hides or shows all points and lines. Its ▾ shows or hides ${entry('show', 'points', '<i>Edge points</i>')} (with the corners), ${entry('show', 'lines', '<i>Edge lines</i>')}, ${entry('show', 'guides', '<i>Bend guides</i>')} (with the arc guides), ${entry('show', 'curves', '<i>Bend curves</i>')} (the fitted bent edges with the corner arcs: the outline the output uses), the dashed ${entry('show', 'outline', '<i>Detected outline</i>')} and the ${entry('show', 'saved', '<i>Saved cards</i>')} on their own, e.g. to move bend guides without the edge lines on top. Hidden points cannot be dragged. Unticking <i>Edge points</i> (with the bend guides shown) switches the edges panel's ${drawCombo('Add')} to <i>Bend guide</i> (from <i>Corner</i>: to <i>Arc guide</i>), ticking them switches it back. With both off, ticking one of them switches ${drawCombo('Add')} to that kind. While ${drawCombo('Add')} is <i>Arc guide</i>, the corner markers do not catch clicks, so an arc guide can be placed right next to a corner. A click that adds a hidden kind shows it again.</li>
      <li><b>Layers</b> tab (also without the backend): fade out the <i>photo</i> to see the lines better, and set the width of all drawn lines with <i>Lines</i> (↺ back to 1×; the points keep their size). The pipeline's debug layers come with the detection, on the backend or in this browser.</li>
      <li><b>Edges</b> tab: one side of the straightened card (<i>Top</i>, <i>Right</i>, <i>Bottom</i>, <i>Left</i>) as 5 zoomed tiles, its two corners and its ¼, ½ and ¾ points, like <code>edge_grid.jpg</code> from <code>--debug</code>. The numbers are output pixels at the Output tab's card width: yellow the distance from the output outline (red; + = outward), white the position along the side from the tile's centre. Point at a tile to read both (e.g. <i>top 25% from left: -6 at +20</i>: the card's edge is 6 px inside the outline there); <kbd>C</kbd> copies it. A click keeps the value in the field (to select or ${drawButton('Copy')} it) and zooms the photo to that spot. <i>Window</i> sets how much a tile shows. The tiles follow the points.</li>
      <li>Click or tap a point or corner for its menu (delete, move to another edge, unpin), or drag it onto the trash at the bottom.</li>
      <li><b>Share</b> a photo from another app (gallery, camera) to <i>Card straightener</i>: it opens here. Only in the installed app on Android (Chrome, Edge, Samsung Internet), not on iPhone or iPad. Of several shared photos the first opens. HEIC photos do not open (the browser cannot decode them): set the camera to JPEG.</li>
      <li>Drop or open a JSON from ${drawCombo('Save', 'JSON')} to restore its points (replace or add); one of another picture is flagged.</li>
      <li>Measuring (ruler button ${drawIconButton('measure-panel-toggle')}; drag the panel by ⠿): the photo pixel under the pointer and its distance to the card outline (+ outward, − inside). ${drawCombo('Grid')} lines run through pixel centres (whole numbers, as in the pipeline); <i>Auto</i> follows the zoom. ${drawCombo('Measure')} (▾ chooses the kind): ${entry('measure', 'point', '<i>Point</i>')} gives one point's coordinate, ${entry('measure', 'distance', '<i>Distance</i>')} two points' distance, ${entry('measure', 'polygon', '<i>Polygon</i>')} any number of points as a closed shape with perimeter and area. Hold <kbd>Shift</kbd> to keep the next point horizontal or vertical to the last one. A right click or <kbd>Backspace</kbd> removes the last point (a right drag still pans), <kbd>Esc</kbd> clears all; on touch screens use ${drawButton('Remove last')} and ${drawButton('Clear')}. ${drawCombo('Copy')}: as text, for feedback, or (▾) the points as JSON. The bar at the bottom shows what a click and the keys do at the moment. ${drawButton('Loupe')} (<kbd>Z</kbd>): the magnifier follows the mouse, to place points precisely while zoomed out. ${drawButton('Guides')} (<kbd>X</kbd>): while measuring, dashed lines run horizontally and vertically through the pointer across the view, to line the next point up with landmarks of the photo; with <kbd>Shift</kbd> they follow the constrained point.</li>
      <li>Wheel or pinch zooms; drag with the right (or middle) mouse button, swipe the trackpad, or drag one or two fingers to pan. The minimap (bottom left) shows the visible area; its zoom label cycles fit / 100 % / 400 %.</li>
      <li><b>Detection in this browser</b>: without the backend (e.g. the installed app), ${drawButton('Hint')} and ${drawCombo('Adopt')} run the same Python pipeline here, after a one-time download (asked first; it then works offline). The status ${CHIP} › ${entry('detect', 'models', '<i>Optional models…</i>')} adds or removes the optional models (depth, text detection, edge detector), each with what it does and its license.</li>
    </ul></div>
    <div class="help__column help__column--keys"><h3 class="help__heading">Keys</h3>
    <ul class="help__list help__list--plain">
      <li>Tap <kbd>Alt</kbd> to show the keys on the buttons; the next key or click hides them</li>
      <li><kbd>1</kbd>–<kbd>4</kbd> active edge or corner · <kbd>B</kbd> what a click adds · <kbd>L</kbd> help lines · <kbd>A</kbd> next aid · <kbd>F</kbd> fit view · <kbd>+</kbd>/<kbd>-</kbd> zoom</li>
      <li><kbd>Ctrl</kbd>+<kbd>O</kbd> open · <kbd>Ctrl</kbd>+<kbd>S</kbd> save · <kbd>D</kbd> detect (in this browser) · <kbd>N</kbd> hint · <kbd>T</kbd> adopt · <kbd>E</kbd> image edges</li>
      <li><kbd>←↑→↓</kbd> nudge the selection 1 px (<kbd>Shift</kbd> 0.1 px) · <kbd>Del</kbd> delete point / unpin corner · <kbd>Esc</kbd> deselect</li>
      <li><kbd>Ctrl</kbd>+<kbd>Z</kbd> / <kbd>Ctrl</kbd>+<kbd>Y</kbd> undo / redo (hover to see what; ▾ lists the history to jump several steps)</li>
      <li><kbd>H</kbd> hide / show points and lines (the eye; its ▾ keeps its choice) · <kbd>P</kbd> side panel · <kbd>?</kbd> this help</li>
      <li><kbd>G</kbd> grid · <kbd>M</kbd> measure · <kbd>Backspace</kbd> last measure point off · <kbd>Z</kbd> loupe at the mouse · <kbd>X</kbd> guide lines while measuring · <kbd>C</kbd> copy the pointer position</li>
    </ul></div></div>`;
}

export { createToolbar, createStatusChip, createRadialMenu, createInfoPanel, createPreviewPanel, createMiniPreview,
  createSidePanel, createToasts, createDialog, createComboButton, createHistoryButton, createPopupMenu, createEdgePanel, createMeasurePanel, createStatusBar, anyPopupOpen, GRIDS, MEASURES, COPY_FORMATS, helpHTML, candidateTitle, candidateNote, BRIDGE_ACTIONS, LINE_MODES, AIDS, EXPORTS, ADOPTS, adoptedState, aidValue, esc };
