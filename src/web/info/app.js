// @ts-check
/* Card info page (info.html, plan 34): open a flat card and see what it shows and where, save its art window or
 * the values. The card is examined in Python, on the backend or in this browser (engine.js); values.js has the
 * entries, stage.js the picture with its boxes and labels (labels.js), panel.js the list beside it. The boxes can be
 * corrected (plan 35): edits.js has what that means, the undo history holds the corrections as its state.
 */
import {
  acceptFiles, anyPopupOpen, createAppSwitcher, createBackendChip, createCheckButton, createComboButton, createDialog, createHistoryButton, createMiniPreview, createSidePanel, createStatusBar, createToasts, updateBusyRing,
} from '../ui/components.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { createHistory } from '../lib/history.js';
import { buttonForKey, createKeyHints, keysTaken } from '../lib/keyhints.js';
import { sha256 } from '../lib/storage.js';
import { offerUpdates } from '../lib/update.js';
import { downloadBlob, stem } from '../lib/warp.js';
import { EYE_ICONS, menuIcon } from '../ui/icons.js';
import { measureHelp, MEASURE_KEYS } from '../ui/measure.js';
import './icons.js'; // registers them
import { createEngine } from './engine.js';
import { applyEdits, dragBox, editedEntries, editedOf, keepEdits, keptEdits, originals, startBox, usableEdits, withEdit, without } from './edits.js';
import { createCorrections, createDrawing, createPanel, paintPiece } from './panel.js';
import { createStage, NARROW, WHOLE } from './stage.js';
import { GROUPS, LABELS, LINE_WIDTH, shownOf, toggleGroup, toggleOne } from './values.js';

const KEY = 'cs.info', KEY_EDITS = 'cs.info.edits';
const PREVIEW = { wide: { w: 260, h: 190 }, narrow: { w: 150, h: 84 }, least: 120, around: 40 }; // px: the most and the least that the content of the selected box takes, and the panel around it
const NUDGE_GROUP_MS = 1000; // arrow keys within this time are one undo step
const SAVES = [
  { value: 'art', label: 'Art window', title: 'The picture inside the frame as PNG, in the resolution of the file' },
  { value: 'values', label: 'Values', title: 'Everything that was recognised as JSON, with the places as shares of the card' },
];
/** @type {import('../lib/keyhints.js').ButtonKey[]} */
const KEYS = [
  { button: '[data-action="open"]', key: 'Ctrl+O', press: 'o' },
  { button: '[data-history="undo"]', key: 'Ctrl+Z', joined: { button: '[data-history="redo"]', key: 'Ctrl+Z / Y' } },
  { button: '[data-combo="places"]', key: 'H', press: 'h' },
  { button: '[data-combo="labels"]', key: 'L', press: 'l' },
  { button: '[data-action="edit"]', key: 'E', press: 'e' },
  ...MEASURE_KEYS,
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

/** @typedef {import('./engine.js').Card & {sha: string, restored: boolean}} Card sha: of the file; restored: the corrections of the last visit were looked up */
/** @type {Card | null} */ let card = null;
/** @type {any} what was recognised (`CardInfo.record`), without the corrections; null before */ let record = null;
/** @type {import('./values.js').Entry[]} with the corrections */ let entries = [];
let chosen = ''; // the key of the entry that is shown alone, or selected while editing
let editing = false;
let part = WHOLE; // of the selected box, for the arrow keys
let room = { w: 0, h: 0 }; // px, for the preview
let nudged = 0; // when an arrow key moved it last
const history = createHistory(/** @type {import('./edits.js').Edits} */ ({}));
let boxes = true; // the eye of the toolbar
/** @type {Set<string>} ids of entries whose boxes are hidden */ let hidden = new Set();
let labels = 'auto';
let width = 1; // factor of the drawn lines
let working = false;
let keeping = false; // the boxes are sent as test data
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

const chosenAt = () => (chosen ? entries.findIndex((e) => e.key === chosen) : -1);
const ratio = () => (card ? card.bitmap.width / card.bitmap.height : 1);
const labelsShow = () => labels === 'on' || (labels === 'auto' && !side.open);

// ==========================================================================
// Section: components
// ==========================================================================

const toasts = createToasts($('[data-role="toasts"]'));
const dialog = createDialog($('[data-role="dialog"]'));
const statusBar = createStatusBar($('[data-role="status"]'));
createAppSwitcher($('[data-role="apps"]'), 'info');
const side = createSidePanel($('[data-role="side"]'), () => refresh());
const stage = createStage($('[data-role="stage"]'), $('[data-action="measure-panel-toggle"]'), {
  onChoose: (i) => { choose(i); if (chosen) panel.reveal(chosenAt()); },
  onPart: (p) => { part = p; refresh(); },
  onBox: (i, box, p) => { part = p; correct(entries[i], box, p.x || p.y ? 'resize' : 'move'); },
  onDraw: () => preview.update(),
  onMeasure: () => refresh(),
  toast: (text, kind) => toasts.show(text, kind),
  ignoreClick: anyPopupOpen,
});
const preview = createMiniPreview($('.mini-preview'), (canvas) => {
  const at = chosenAt(), root = $('.mini-preview');
  if (!card || !editing || !entries[at]?.box) return null;
  $('[data-role="preview-name"]').textContent = entries[at].label;
  // As large as there is room beside the card, and at the right if it would cover the selected box; not while that is dragged.
  if (!stage.dragging) {
    const area = $('[data-role="stage"]'), most = area.clientWidth <= NARROW ? PREVIEW.narrow : PREVIEW.wide, box = stage.rect(at);
    room = { w: Math.max(PREVIEW.least, Math.min(most.w, stage.card().x - PREVIEW.around)), h: most.h };
    const under = $('[data-role="measure"]'), top = under.hidden ? 0 : under.offsetTop + under.offsetHeight; // below the measuring panel, which starts at the same place
    if (!root.dataset.moved) root.style.top = top && !under.dataset.moved ? `${top + 6}px` : '';
    const covers = (/** @type {boolean} */ right) => box.y < room.h + PREVIEW.around + (under.dataset.moved ? 0 : top) && (right ? box.x + box.w > area.clientWidth - room.w - PREVIEW.around : box.x < room.w + PREVIEW.around);
    root.classList.toggle('mini-preview--left', !covers(false) || covers(true));
  }
  paintPiece(canvas, card.bitmap, stage.boxOf(at), room);
  return true;
});
const panel = createPanel($('[data-role="values"]'), {
  onChoose: choose,
  onHover: (i) => stage.hover(i),
  onReset: reset,
  onEye: (id) => setHidden(boxes ? toggleOne(hidden, id) : new Set([...hidden].filter((h) => h !== id))),
  onGroup: (group) => setHidden(boxes ? toggleGroup(entries, group, hidden) : new Set([...hidden].filter((id) => !entries.some((e) => e.id === id && e.group === group)))),
});
const corrections = createCorrections($('[data-role="corrections"]'), {
  onAdd: add,
  onRemove: removeChosen,
  onReset: () => reset(chosen),
  onResetAll: () => commit({}, 'reset all boxes', 'reset'),
  onKeep: () => { void keep(); },
});
const drawnSteps = (/** @type {{label: string, icon: string}[]} */ steps) => steps.map(({ label, icon }) => ({ label, icon: menuIcon('steps', icon) }));
const undoButton = createHistoryButton($('[data-history="undo"]'), () => drawnSteps(history.pastSteps), (v) => step('undo', v));
const redoButton = createHistoryButton($('[data-history="redo"]'), () => drawnSteps(history.futureSteps), (v) => step('redo', v));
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

/** Show one entry alone, or select its box while editing; the same one again, or -1, ends that. @param {number} i */
function choose(i) {
  chosen = !entries[i]?.box || entries[i].key === chosen ? '' : entries[i].key;
  part = WHOLE;
  refresh();
}

/** @param {Set<string>} next */
function setHidden(next) {
  hidden = next;
  boxes = true; // the eye that was clicked must have an effect
  if (chosen && hidden.has(entries[chosenAt()].id)) chosen = '';
  remember();
  refresh();
}

// ==========================================================================
// Section: correcting the boxes (plan 35)
// ==========================================================================

/** @param {boolean} on */
function setEditing(on) {
  editing = on && !!record;
  if (editing) stage.measuring.stop(); // clicks choose boxes again
  part = WHOLE;
  if (editing) boxes = true; // what is edited must be seen
  refresh();
}

/** The entries and what is kept for the next visit follow from the corrections. */
function corrected() {
  if (!card || !record) return;
  entries = editedEntries(record, history.state, ratio());
  if (!entries.find((e) => e.key === chosen)?.box) { chosen = ''; part = WHOLE; }
  try {
    localStorage.setItem(KEY_EDITS, JSON.stringify(keepEdits(JSON.parse(localStorage.getItem(KEY_EDITS) || '{}'), card.sha, history.state)));
  } catch { /* private mode, or full: best effort */ }
  refresh();
}

/** @param {import('./edits.js').Edits} next @param {string} label @param {string} icon @param {string} [key] of a step that goes on, see `createHistory` */
function commit(next, label, icon, key) {
  if (!record || stage.dragging) return;
  history.set(next, label, icon, key);
  corrected();
}

/** @param {import('./values.js').Entry} e @param {import('./values.js').Box | null} box @param {'move' | 'resize' | 'remove' | 'add'} what @param {string} [key] */
function correct(e, box, what, key) {
  commit(withEdit(history.state, originals(record, ratio()), e.key, box), `${what} ${e.label}`, what, key);
}

function removeChosen() {
  const e = entries[chosenAt()];
  if (editing && e?.box) correct(e, null, 'remove');
}

/** @param {string} key */
function reset(key) {
  const e = entries.find((x) => x.key === key);
  if (e?.edited) commit(without(history.state, key), `reset ${e.label}`, 'reset');
}

/** @param {string} key of something that has no box yet */
function add(key) {
  const next = withEdit(history.state, originals(record, ratio()), key, startBox(key, stage.seen(), ratio()));
  const e = editedEntries(record, next, ratio()).find((x) => x.key === key);
  if (!e) return;
  commit(next, `add ${e.label}`, 'add');
  hidden = new Set([...hidden].filter((id) => id !== e.id)); // a new box must be seen
  remember();
  boxes = true;
  chosen = key;
  part = WHOLE;
  refresh();
  requestAnimationFrame(() => requestAnimationFrame(() => panel.reveal(chosenAt()))); // its row is made in the next frame
}

/** Move the selected box, or its side or corner, with the arrow keys. @param {number} dx @param {number} dy px of the picture @param {boolean} mirror */
function nudge(dx, dy, mirror) {
  const e = entries[chosenAt()];
  if (!card || !e?.box) return;
  const now = Date.now(), whole = !part.x && !part.y;
  if (now - nudged > NUDGE_GROUP_MS) history.close();
  nudged = now;
  if (e.around && whole) return; // a border cannot be moved
  const box = dragBox(e.box, part, dx / card.bitmap.width, dy / card.bitmap.height, ratio(), { mirror, border: e.around });
  correct(e, box, whole ? 'move' : 'resize', `${e.key} ${part.x} ${part.y}`);
}

/** @param {'undo' | 'redo'} which @param {string} [steps] a number, or "all" */
function step(which, steps = '1') {
  if (!record || stage.dragging) return;
  history[which](steps === 'all' ? Infinity : Number(steps));
  corrected();
}

/** The corrections of an earlier visit, else those kept as test data; one undo takes them away. @param {Card} c @param {any} found its record */
async function restore(c, found) {
  if (c.restored) return;
  c.restored = true;
  const from = originals(found, c.bitmap.width / c.bitmap.height);
  let stored = null;
  try { stored = JSON.parse(localStorage.getItem(KEY_EDITS) || '{}')?.[c.sha]; } catch { /* nothing usable */ }
  let edits = usableEdits(stored, from), text = 'Your corrections of this card are back', label = 'corrections of the last visit';
  if (!Object.keys(edits).length) {
    edits = keptEdits(await engine.keptBoxes(c.sha), from);
    text = 'The boxes that you kept as test data are back';
    label = 'boxes kept as test data';
  }
  const n = Object.keys(edits).length;
  if (!n || c !== card) return; // another card was opened meanwhile
  history.set(edits, label, 'restore');
  toasts.show(`${text} (${n === 1 ? '1 correction' : `${n} corrections`}). Undo takes them away.`, 'info', 6000);
}

// ==========================================================================
// Section: opening and examining a card
// ==========================================================================

/** @param {File} file */
async function openFile(file) {
  let bitmap, sha;
  try {
    sha = await sha256(await file.arrayBuffer());
    bitmap = await createImageBitmap(file, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
  } catch {
    toasts.show(`Could not read ${file.name} as an image`, 'error');
    return;
  }
  card = { name: file.name, file, bitmap, sha, restored: false };
  history.reset({}); // those of the card before are kept under its hash
  stage.reset();
  await examine();
}

async function examine() {
  const mine = ++serial, c = /** @type {import('./engine.js').Card} */ (card);
  record = null; // of the card before: must not be shown or saved as this one
  entries = [];
  chosen = '';
  working = true;
  refresh();
  try {
    const found = await engine.inspect(c);
    if (mine !== serial || !found) return;
    await restore(/** @type {Card} */ (c), found);
    if (mine !== serial) return;
    record = found;
    corrected();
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
  const { name, bitmap } = card, edits = history.state, found = applyEdits(record, edits);
  try {
    if (what === 'values') {
      const text = JSON.stringify({ file: name, size: [bitmap.width, bitmap.height], ...found, ...(Object.keys(edits).length ? { edited: editedOf(edits, originals(record, ratio())) } : {}) }, null, 2);
      done(new Blob([text], { type: 'application/json' }), `${stem(name)}-info.json`);
      return;
    }
    if (!found.layout?.window) {
      toasts.show(edits.layout === null ? 'You removed the art window, so there is none to save.'
        : `${found.layout ? 'This is a full art card: the art fills it, there is no window to save.' : 'No art window was found on this card.'} With Edit you can add one.`, 'error', 6000);
      return;
    }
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

/** All boxes as they are now, as test data for the recognition: this says that they are right. */
async function keep() {
  if (!card || !record || keeping) return;
  const { name } = card, boxes = Object.fromEntries(entries.flatMap((e) => (e.box ? [[e.key, e.box]] : []))), n = Object.keys(boxes).length;
  keeping = true;
  refresh();
  try {
    const { file } = await engine.keepBoxes(card, boxes);
    toasts.show(`Kept as test data in ${file}: ${n === 1 ? 'the only box' : `all ${n} boxes`} of ${name}`, 'ok', 5000);
  } catch (err) {
    toasts.show(`Could not keep the boxes: ${/** @type {Error} */ (err).message}`, 'error', 9000);
  } finally {
    keeping = false;
    refresh();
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
  const editButton = $('[data-action="edit"]');
  editButton.disabled = !record;
  editButton.classList.toggle('toolbar__button--active', editing);
  editButton.setAttribute('aria-pressed', String(editing));
  undoButton.update(record ? history.pastLabels : []);
  redoButton.update(record ? history.futureLabels : []);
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
  const at = chosenAt();
  stage.show(card && { name: card.name, image: card.bitmap, entries, chosen: at, editing: editing && !!record, part, labels: labelsShow() && !!record, width, hidden: boxes ? hidden : new Set(entries.map((e) => e.id)) });

  // list
  panel.update(card && record ? { image: card.bitmap, record: applyEdits(record, history.state, true), entries, hidden: boxes ? hidden : new Set(entries.map((e) => e.id)), chosen: at, editing } : null);
  corrections.update(card && record ? { entries, chosen: at, editing, keeping, backend: s.status === 'static' ? 'none' : s.status === 'connected' ? 'connected' : 'offline' } : null);
  $('[data-role="drawing"]').hidden = !record;
  drawing.update(width);
  stage.measuring.update();
  statusBar.update(stage.measuring.hints || (record && editing ? editHints(entries[at]) : !card ? [[{ text: 'Open, drop or paste a flat card image' }], [{ kbd: 'Ctrl' }, { text: '+' }, { kbd: 'O' }]]
    : [[{ text: at >= 0 ? `Only ${entries[at].label}: click again to show all` : 'Click a box or a value: show it alone' }], ...(at >= 0 ? [[{ kbd: 'Esc' }, { text: ' show all' }]] : []),
      [{ text: 'drag: move' }], [{ text: 'wheel: zoom' }], [{ kbd: 'H' }, { text: ' boxes' }], [{ kbd: 'L' }, { text: ' labels' }], [{ kbd: 'E' }, { text: ' edit' }], [{ kbd: 'M' }, { text: ' measure' }]]));
  hints.update();
}

/** What a click and the keys do while editing. @param {import('./values.js').Entry | undefined} e the selected one */
function editHints(e) {
  const done = [{ kbd: 'Esc' }, { text: e ? ' deselect' : ' done' }];
  if (!e) return [[{ text: 'Click a box or a value: select it' }], [{ text: 'drag: move the picture' }], done];
  if (e.around) return [[{ text: `${e.label}: drag a side, all change alike` }], [{ kbd: 'Del' }, { text: ' remove' }], done];
  return [[{ text: `${e.label}: drag it, a side or a corner` }], [{ kbd: 'Shift' }, { text: ' one direction' }], [{ kbd: 'Ctrl' }, { text: ' opposite side too' }],
    [{ kbd: '←' }, { kbd: '→' }, { text: ' 1 px (' }, { kbd: 'Shift' }, { text: ' 0.1)' }], [{ kbd: 'Del' }, { text: ' remove' }], done];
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
  <li>A <span class="info-row__edited">✎</span> marks a box that was corrected by hand.</li>
  <li>Texts are only located, not read. The set is not recognised.</li></ul></div>
  <div class="help__column"><h3 class="help__heading">Correcting the boxes</h3><ul class="help__list help__list--plain">
  <li><b class="help__button">Edit</b> (<kbd>E</kbd>) switches from looking to editing. A click then selects a box. Only the selected box can be dragged: inside it moves, at a side or corner it changes its size. The dashed line is where it was recognised.</li>
  <li>The preview at the top left shows what is in the selected box, also while it is dragged. It can be moved by its header, and ▾ folds it.</li>
  <li>While dragging, <kbd>Shift</kbd> keeps to one direction, and <kbd>Ctrl</kbd> moves the opposite side as well, so that the middle stays. The border has one width all around.</li>
  <li><kbd>←</kbd> <kbd>→</kbd> <kbd>↑</kbd> <kbd>↓</kbd> move the box, or the side or corner used last, by 1 px, with <kbd>Shift</kbd> by 0.1 px. <kbd>Del</kbd> removes it: nothing is printed there.</li>
  <li>In the side panel: <b class="help__button">Add ▾</b> for what was not found, and ↺ to bring a box back. The corrections of a card are kept in this browser; without any, those kept as test data are used.</li>
  <li>Both saved files use the corrected boxes; the JSON lists them under <i>edited</i>.</li>
  <li><b class="help__button">Keep as test data</b> (with the backend) says that <em>all</em> boxes of the card are right. They are used to check the recognition; the picture is not kept.</li></ul>
  ${measureHelp(' of the file, and how far from the chosen box, or without one from the edge of the card.')}
  <h3 class="help__heading">Mouse and keys</h3><ul class="help__list help__list--plain">
  <li>Click shows a value alone · drag or two fingers move · wheel or pinch zooms · <kbd>F</kbd> fits</li>
  <li><kbd>H</kbd> boxes · <kbd>L</kbd> labels · <kbd>E</kbd> edit · <kbd>P</kbd> side panel · <kbd>Esc</kbd> show all</li>
  <li><kbd>Ctrl</kbd>+<kbd>O</kbd> open · <kbd>Ctrl</kbd>+<kbd>S</kbd> save · <kbd>Ctrl</kbd>+<kbd>Z</kbd> undo · <kbd>Ctrl</kbd>+<kbd>Y</kbd> redo</li>
  <li>A tap on <kbd>Alt</kbd> shows the keys on the buttons</li></ul></div></div>`;

/** @type {any} */ let about = null;
/** @type {Record<string, () => void>} */
const ACTIONS = {
  open: () => $('[data-role="file"]').click(),
  start: () => { if (card) void examine(); },
  help: () => { void dialog.info('Card info', HELP); },
  about: () => { openAbout(about); },
  edit: () => setEditing(!editing),
  undo: () => step('undo'),
  redo: () => step('redo'),
};
document.addEventListener('click', (e) => {
  const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
  if (el) ACTIONS[el.dataset.action || '']?.();
});
acceptFiles($('[data-role="stage"]'), $('[data-role="file"]'), ([file]) => { void openFile(file); });

addEventListener('keydown', (e) => {
  const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (keysTaken(e.target) && !mod || document.querySelector('dialog[open]')) return;
  if (stage.dragging) return; // Shift and Ctrl belong to the drag
  if (stage.measuring.onKey(e)) return;
  if (e.key === 'Escape') { if (!anyPopupOpen()) { if (chosen) choose(-1); else if (editing) setEditing(false); } return; }
  if (mod && (k === 'z' || k === 'y')) { e.preventDefault(); step(k === 'y' || e.shiftKey ? 'redo' : 'undo'); return; }
  if (editing && chosen && !e.altKey && !anyPopupOpen() && !keysTaken(e.target)) {
    const by = e.shiftKey ? 0.1 : 1, to = { ArrowLeft: [-by, 0], ArrowRight: [by, 0], ArrowUp: [0, -by], ArrowDown: [0, by] }[e.key];
    if (to) { e.preventDefault(); nudge(to[0], to[1], mod); return; }
    if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); removeChosen(); return; }
  }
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
/** @type {any} */ (globalThis).CS = { info: { openFile, engine, stage, measuring: stage.measuring, get record() { return record; }, get entries() { return entries; }, get working() { return working; }, get opened() { return serial; },
  get chosen() { return chosenAt(); }, get editing() { return editing; }, get edits() { return history.state; }, get steps() { return history.pastLabels; }, get part() { return part; }, get hidden() { return [...hidden]; }, get boxes() { return boxes; }, get labels() { return labelsShow(); }, get width() { return width; } } };
