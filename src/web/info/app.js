// @ts-check
/* Card info page (info.html, plan 34): open a flat card and see what it shows and where, save its art window or
 * the values. The card is examined in Python, on the backend or in this browser (engine.js); values.js has the
 * entries, stage.js the picture with its boxes and labels (labels.js), panel.js the list beside it.
 */
import {
  acceptFiles, anyPopupOpen, createAppSwitcher, createBackendChip, createCheckButton, createComboButton, createDialog, createSidePanel, createStatusBar, createToasts, updateBusyRing,
} from '../ui/components.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { buttonForKey, createKeyHints, keysTaken } from '../lib/keyhints.js';
import { offerUpdates } from '../lib/update.js';
import { downloadBlob, stem } from '../lib/warp.js';
import { EYE_ICONS, menuIcon } from '../ui/icons.js';
import './icons.js'; // registers them
import { createEngine } from './engine.js';
import { createDrawing, createPanel } from './panel.js';
import { createStage } from './stage.js';
import { entries as toEntries, GROUPS, LABELS, LINE_WIDTH, shownOf, toggleGroup, toggleOne } from './values.js';

const KEY = 'cs.info';
const SAVES = [
  { value: 'art', label: 'Art window', title: 'The picture inside the frame as PNG, in the resolution of the file' },
  { value: 'values', label: 'Values', title: 'Everything that was recognised as JSON, with the places as shares of the card' },
];
/** @type {import('../lib/keyhints.js').ButtonKey[]} */
const KEYS = [
  { button: '[data-action="open"]', key: 'Ctrl+O', press: 'o' },
  { button: '[data-combo="places"]', key: 'H', press: 'h' },
  { button: '[data-combo="labels"]', key: 'L', press: 'l' },
  { button: '[data-action="fit"]', key: 'F', press: 'f' },
  { button: '[data-combo="save"]', key: 'Ctrl+S', press: 's' },
  { button: '[data-action="help"]', key: '?' },
  { button: '.side-panel [data-role="collapse"]', key: 'P', press: 'p' },
];

/** @param {string} sel @returns {any} */
const $ = (sel) => document.querySelector(sel);

// ==========================================================================
// Section: state
// ==========================================================================

/** @type {import('./engine.js').Card | null} */ let card = null;
/** @type {any} what the card shows (`CardInfo.record`), null before */ let record = null;
/** @type {import('./values.js').Entry[]} */ let entries = [];
let chosen = -1; // the entry that is shown alone, by its index
let boxes = true; // the eye of the toolbar
/** @type {Set<string>} ids of entries whose boxes are hidden */ let hidden = new Set();
let labels = 'auto';
let width = 1; // factor of the drawn lines
let working = false;
let serial = 0; // of the card asked for last
/** @type {import('./engine.js').EngineState} */
let engineState = { status: 'offline', source: null, browser: 'unknown', progress: 0 };

try {
  const stored = JSON.parse(localStorage.getItem(KEY) || '{}') || {};
  if (Array.isArray(stored.hidden)) hidden = new Set(stored.hidden.map(String));
  if (LABELS.some((l) => l.value === stored.labels)) labels = stored.labels;
  if (stored.width >= LINE_WIDTH.min && stored.width <= LINE_WIDTH.max) width = Number(stored.width);
} catch { /* defaults */ }
function remember() {
  try { localStorage.setItem(KEY, JSON.stringify({ hidden: [...hidden], labels, width })); } catch { /* private mode */ }
}

const labelsShow = () => labels === 'on' || (labels === 'auto' && !side.open);

// ==========================================================================
// Section: components
// ==========================================================================

const toasts = createToasts($('[data-role="toasts"]'));
const dialog = createDialog($('[data-role="dialog"]'));
const statusBar = createStatusBar($('[data-role="status"]'));
createAppSwitcher($('[data-role="apps"]'), 'info');
const side = createSidePanel($('[data-role="side"]'), () => refresh());
const stage = createStage($('[data-role="stage"]'), {
  onChoose: (i) => { choose(i); if (chosen >= 0) panel.reveal(chosen); },
  ignoreClick: anyPopupOpen,
});
const panel = createPanel($('[data-role="values"]'), {
  onChoose: choose,
  onHover: (i) => stage.hover(i),
  onEye: (id) => setHidden(boxes ? toggleOne(hidden, id) : new Set([...hidden].filter((h) => h !== id))),
  onGroup: (group) => setHidden(boxes ? toggleGroup(entries, group, hidden) : new Set([...hidden].filter((id) => !entries.some((e) => e.id === id && e.group === group)))),
});
const drawing = createDrawing($('[data-role="drawing"]'), (v) => { width = v; remember(); refresh(); });
const placesButton = createCheckButton($('[data-combo="places"]'), {
  label: 'Boxes', title: '', options: GROUPS.map((g) => ({ ...g })), keepOpen: true, mainHTML: EYE_ICONS,
  isChecked: (group) => boxes && shownOf(entries, group, hidden) !== 'none',
  onMain: () => { boxes = !boxes; refresh(); },
  onToggle: (group) => {
    // Ticked stands for some or all of them, so a click first hides what is left.
    const next = new Set(hidden), hide = boxes && shownOf(entries, group, hidden) !== 'none';
    for (const e of entries) if (e.group === group && e.box) { if (hide) next.add(e.id); else next.delete(e.id); }
    setHidden(next);
  },
});
const labelsCombo = createComboButton($('[data-combo="labels"]'), { label: 'Labels', options: LABELS, key: 'L', onSelect: (v) => { labels = v; remember(); refresh(); } });
const saveCombo = createComboButton($('[data-combo="save"]'), { label: 'Save', options: SAVES, split: true, key: 'Ctrl+S', more: 'other files', onSelect: (v) => { void save(v); } });
const engine = createEngine({ dialog, toasts, onState: (s) => { engineState = s; refresh(); } });
const chip = createBackendChip($('.backend-group'), $('[data-role="engine-menu"]'), {
  label: 'Where the card is examined', onCheck: () => { engine.check(); },
  onMenu: (v) => { if (v === 'check') engine.check(); else if (v === 'auto' || v === 'browser') { engine.setSource(v); if (card) void examine(); } },
  items: () => engineItems().map((o) => ({ ...o, icon: menuIcon('detect', { auto: 'source:auto', browser: 'source:browser' }[o.value] || o.value) })),
});

/** The entries of the status ▾. */
function engineItems() {
  const s = engineState, both = s.status !== 'static' && engine.browserAvailable;
  return [
    ...(s.status !== 'static' ? [{ value: 'check', label: 'Check the backend', text: 'Ask the Python backend again' }] : []),
    ...(both ? [{ value: 'auto', label: 'Use the backend', text: 'Faster', mod: engine.preference === 'browser' ? '' : 'selected' },
      { value: 'browser', label: 'Use this browser', text: 'The same code, also without the backend', mod: engine.preference === 'browser' ? 'selected' : '' }] : []),
    ...(s.status === 'static' ? [{ value: 'browser', label: 'Use this browser', text: engine.browserAvailable ? 'This page has no backend' : 'This copy cannot examine cards', mod: engine.browserAvailable ? 'selected' : 'disabled' }] : []),
  ];
}

// ==========================================================================
// Section: what is shown
// ==========================================================================

/** Show one entry alone; the same one again, or -1, shows all. @param {number} i */
function choose(i) {
  chosen = i === chosen || !entries[i]?.box ? -1 : i;
  refresh();
}

/** @param {Set<string>} next */
function setHidden(next) {
  hidden = next;
  boxes = true; // the eye that was clicked must have an effect
  if (chosen >= 0 && hidden.has(entries[chosen].id)) chosen = -1;
  remember();
  refresh();
}

// ==========================================================================
// Section: opening and examining a card
// ==========================================================================

/** @param {File} file */
async function openFile(file) {
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
  } catch {
    toasts.show(`Could not read ${file.name} as an image`, 'error');
    return;
  }
  card = { name: file.name, file, bitmap };
  stage.reset();
  await examine();
}

async function examine() {
  const mine = ++serial, c = /** @type {import('./engine.js').Card} */ (card);
  record = null; // of the card before: must not be shown or saved as this one
  entries = [];
  chosen = -1;
  working = true;
  refresh();
  try {
    const found = await engine.inspect(c);
    if (mine !== serial || !found) return;
    record = found;
    entries = toEntries(found, c.bitmap.width / c.bitmap.height);
  } catch (err) {
    if (mine === serial) toasts.show(`Could not examine the card: ${/** @type {Error} */ (err).message}`, 'error', 9000);
  } finally {
    if (mine === serial) { working = false; refresh(); }
  }
}

// ==========================================================================
// Section: saving
// ==========================================================================

/** @param {string} what art or values */
async function save(what) {
  if (!card || !record) return;
  const { name, bitmap } = card, found = record;
  try {
    if (what === 'values') {
      const text = JSON.stringify({ file: name, size: [bitmap.width, bitmap.height], ...found }, null, 2);
      done(new Blob([text], { type: 'application/json' }), `${stem(name)}-info.json`);
      return;
    }
    if (!found.layout?.window) { toasts.show(found.layout ? 'This is a full art card: the art fills it, there is no window to save.' : 'No art window was found on this card.', 'error', 6000); return; }
    const [x0, y0, x1, y1] = found.layout.window, left = Math.round(x0 * bitmap.width), top = Math.round(y0 * bitmap.height);
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(x1 * bitmap.width) - left;
    canvas.height = Math.round(y1 * bitmap.height) - top;
    /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d')).drawImage(bitmap, -left, -top);
    const blob = await /** @type {Promise<Blob | null>} */ (new Promise((resolve) => canvas.toBlob(resolve, 'image/png')));
    if (!blob) throw new Error('the PNG could not be encoded');
    done(blob, `${stem(name)}-art.png`);
  } catch (err) {
    toasts.show(`Could not save: ${/** @type {Error} */ (err).message}`, 'error', 9000);
  }
}

/** @param {Blob} blob @param {string} name */
function done(blob, name) {
  downloadBlob(blob, name);
  toasts.show(`Saved ${name}`, 'ok');
}

// ==========================================================================
// Section: the page around the picture
// ==========================================================================

let queued = false;
/** Bring everything up to date in the next frame. */
function refresh() {
  if (queued) return;
  queued = true;
  requestAnimationFrame(() => { queued = false; render(); });
}

const STATUS_TEXT = /** @type {Record<string, string>} */ ({ connected: 'backend', reconnecting: 'reconnecting…', offline: 'offline', static: 'static (no backend)' });

function render() {
  // toolbar
  $('[data-role="file-name"]').textContent = card ? card.name : '';
  $('[data-role="file-name"]').title = card ? `${card.name} · ${card.bitmap.width} × ${card.bitmap.height} px` : '';
  const some = boxes && GROUPS.some((g) => shownOf(entries, g.value, hidden) !== 'all');
  placesButton.setDisabled(!record);
  placesButton.main.setAttribute('aria-pressed', String(!boxes));
  placesButton.main.title = `${boxes ? 'Hide' : 'Show'} the boxes on the card (H)`;
  $('[data-combo="places"]').classList.toggle('combo-button--filtered', some);
  labelsCombo.set(labels);
  labelsCombo.setDisabled(!record);
  saveCombo.setDisabled(!record);

  // where the card is examined
  const s = engineState, browser = s.source === 'browser', loading = browser && s.browser === 'loading';
  chip.update({
    status: s.status, browser, text: browser ? 'in browser' : STATUS_TEXT[s.status] || s.status,
    title: browser ? `The card is examined in this browser (${s.browser === 'ready' ? 'loaded' : loading ? 'loading' : 'loads on first use'}).`
      : s.source ? `The card is examined by the Python backend: ${s.status}. Click to check now.` : 'This copy cannot examine cards.',
  });
  updateBusyRing($('[data-role="ring"]'), { busy: working, pct: loading && s.progress > 0 && s.progress < 1 ? Math.round(100 * s.progress) : null });

  // stage
  $('[data-role="empty"]').hidden = !!card;
  $('[data-action="start"]').hidden = !card || !!record || working;
  const busy = $('[data-role="busy"]');
  busy.hidden = !working;
  busy.textContent = loading ? (s.progress < 1 ? `Loading: ${Math.round(100 * s.progress)} %` : 'Starting…') : 'Examining…';
  stage.show(card && { image: card.bitmap, entries, chosen, labels: labelsShow() && !!record, width, hidden: boxes ? hidden : new Set(entries.map((e) => e.id)) });

  // list
  panel.update(card && record ? { image: card.bitmap, record, entries, hidden: boxes ? hidden : new Set(entries.map((e) => e.id)), chosen } : null);
  $('[data-role="drawing"]').hidden = !record;
  drawing.update(width);
  statusBar.update(!card ? [[{ text: 'Open, drop or paste a flat card image' }], [{ kbd: 'Ctrl' }, { text: '+' }, { kbd: 'O' }]]
    : [[{ text: chosen >= 0 ? `Only ${entries[chosen].label}: click again to show all` : 'Click a box or a value: show it alone' }], ...(chosen >= 0 ? [[{ kbd: 'Esc' }, { text: ' show all' }]] : []),
      [{ text: 'drag: move' }], [{ text: 'wheel: zoom' }], [{ kbd: 'H' }, { text: ' boxes' }], [{ kbd: 'L' }, { text: ' labels' }]]);
  hints.update();
}

/** The name of a menu entry with its icon. @param {string} menu @param {string} value @param {string} label */
const entry = (menu, value, label) => `<span class="help__entry">${menuIcon(menu, value)}<i>${label}</i></span>`;
const HELP = `<div class="help"><div class="help__column">
  <p class="help__intro">Tells what a flat card shows and where it is printed. It compares the card with averages of many known cards, so <i>unknown</i> is a normal answer, and a value can be wrong.</p>
  <h3 class="help__heading">In short</h3><ul class="help__list help__list--plain">
  <li>Each value stands beside the piece of the card it comes from. On a phone the list has only the values.</li>
  <li>A click on a value or on its box shows it alone and fades out the rest. Click it again, or press <kbd>Esc</kbd>, to see all.</li>
  <li>The eyes hide boxes: at a value its own box, at a heading those of the group. The eye in the toolbar hides all, its ▾ chooses ${entry('places', 'card', 'Card')}, ${entry('places', 'icons', 'Icons')} or ${entry('places', 'texts', 'Texts')}. What is hidden stays hidden for the next card.</li>
  <li>Labels: the names and values beside the card. ${entry('labels', 'auto', 'Auto')} shows them while the side panel is closed, ${entry('labels', 'on', 'On')} always, ${entry('labels', 'off', 'Off')} never.</li>
  <li>Below the values, <i>Line width</i> makes the boxes thinner or thicker.</li>
  <li>The dots: <span class="info-dot info-dot--clear"></span> a clear match, <span class="info-dot info-dot--weak"></span> a weaker one that is better checked, <span class="info-dot info-dot--none"></span> unknown. Values without a dot have no measure.</li>
  <li>Texts are only located, not read. The set is not recognised.</li></ul></div>
  <div class="help__column"><h3 class="help__heading">Mouse and keys</h3><ul class="help__list help__list--plain">
  <li>Click shows a value alone · drag or two fingers move · wheel or pinch zooms · <kbd>F</kbd> fits</li>
  <li><kbd>H</kbd> boxes · <kbd>L</kbd> labels · <kbd>P</kbd> side panel · <kbd>Esc</kbd> show all</li>
  <li><kbd>Ctrl</kbd>+<kbd>O</kbd> open · <kbd>Ctrl</kbd>+<kbd>S</kbd> save</li>
  <li>A tap on <kbd>Alt</kbd> shows the keys on the buttons</li></ul></div></div>`;

/** @type {any} */ let about = null;
/** @type {Record<string, () => void>} */
const ACTIONS = {
  open: () => $('[data-role="file"]').click(),
  start: () => { if (card) void examine(); },
  help: () => { void dialog.info('Card info', HELP); },
  about: () => { openAbout(about); },
};
document.addEventListener('click', (e) => {
  const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
  if (el) ACTIONS[el.dataset.action || '']?.();
});
acceptFiles($('[data-role="stage"]'), $('[data-role="file"]'), ([file]) => { void openFile(file); });

addEventListener('keydown', (e) => {
  const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (keysTaken(e.target) && !mod || document.querySelector('dialog[open]')) return;
  if (e.key === 'Escape') { if (chosen >= 0 && !anyPopupOpen()) choose(-1); return; }
  if (e.key === '?') { ACTIONS.help(); return; }
  if (!mod && !e.altKey && (k === '+' || k === '-')) { stage.zoom(k === '+' ? 1.25 : 0.8); return; }
  const button = buttonForKey(e, KEYS);
  if (!button) return;
  e.preventDefault();
  if (!button.disabled) button.click();
});
const hints = createKeyHints(KEYS);

offerUpdates($('[data-role="toasts"]'));
mountAbout($('[data-role="about"]')).then((a) => { about = a; });
engine.start();
refresh();

/** For the end-to-end test and the console. */
/** @type {any} */ (globalThis).CS = { info: { openFile, engine, stage, get record() { return record; }, get entries() { return entries; }, get working() { return working; }, get opened() { return serial; },
  get chosen() { return chosen; }, get hidden() { return [...hidden]; }, get boxes() { return boxes; }, get labels() { return labelsShow(); }, get width() { return width; } } };
