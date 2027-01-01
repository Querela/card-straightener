// @ts-check
/* Card info page (info.html, plan 34): open a flat card and see what it shows and where, save its art window or
 * the values. The card is examined in Python, on the backend or in this browser (engine.js); values.js has the
 * entries, stage.js the picture with its boxes and labels (labels.js), panel.js the list beside it. The boxes can be
 * corrected (plan 35): edits.js has what that means, the undo history holds the corrections as its state. Which card it is
 * (plan 44): answer.js has what the user can answer, card.js the tab, compare.js the official card beside the user's own.
 */
import {
  acceptFiles, anyPopupOpen, createAppSwitcher, createBackendChip, createCheckButton, createComboButton, createDialog, createHistoryButton, createMiniPreview, createSidePanel, createStatusBar, createToasts, updateBusyLabel, updateBusyRing,
} from '../ui/components.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { createHistory } from '../lib/history.js';
import { buttonForKey, createKeyHints, keysTaken } from '../lib/keyhints.js';
import { maker } from '../lib/maker.js';
import { attachRecords, doubts, readRecords } from '../lib/records.js';
import { isImageFile } from '../lib/share.js';
import { INFO_EDITS, loadInfoAnswer, loadInfoEdits, saveInfoAnswer, sha256 } from '../lib/storage.js';
import { createTcgdex } from '../lib/tcgdex.js';
import { offerUpdates } from '../lib/update.js';
import { canvasPNG, downloadBlob, stem } from '../lib/warp.js';
import { EYE_ICONS, menuIcon } from '../ui/icons.js';
import { CONTINUE_HELP, createContinueIn, forgetItem, idOf, openItem } from '../ui/handover.js';
import { measureHelp, MEASURE_KEYS } from '../ui/measure.js';
import { createPresets, presetsHelp } from '../ui/presets.js';
import './icons.js'; // registers them
import { answerText, cardJSON, cardNumber, chosenCard, languageName, sameAnswer, suggested, tcgdexCode, usableAnswer } from './answer.js';
import { pictured, createCardTab } from './card.js';
import { createCompare } from './compare.js';
import { createEngine } from './engine.js';
import { applyEdits, dragBox, editedEntries, editedOf, keepEdits, keptEdits, originals, savedEdits, startBox, usableEdits, withEdit, without } from './edits.js';
import { createCorrections, createDrawing, createPanel, paintPiece } from './panel.js';
import { cleanParts, PRESET_DEFAULTS, VIEW_FIELDS } from './presets.js';
import { createStage, NARROW, WHOLE } from './stage.js';
import { GROUPS, LABELS, LINE_WIDTH, shownOf, toggleGroup, toggleOne } from './values.js';

const KEY = 'cs.info';
const ONLINE = 'cs.tcgdex'; // "on": the user allows to load from TCGdex
const MALIE = 'cs.malie'; // "on": and pictures it lacks from malie.io
const PREVIEW = { wide: { w: 260, h: 190 }, narrow: { w: 150, h: 84 }, least: 120, around: 40 }; // px: the most and the least that the content of the selected box takes, and the panel around it
const NUDGE_GROUP_MS = 1000; // arrow keys within this time are one undo step
const SAVES = [
  { value: 'art', label: 'Art window', title: 'The picture inside the frame as PNG, in the resolution of the file' },
  { value: 'values', label: 'Values', title: 'Everything that was recognised as JSON, with your answer and corrections, and the places as shares of the card' },
];
/** @type {import('../lib/keyhints.js').ButtonKey[]} */
const KEYS = [
  { button: '[data-action="open"]', key: 'Ctrl+O', press: 'o' },
  { button: '[data-history="undo"]', key: 'Ctrl+Z', joined: { button: '[data-history="redo"]', key: 'Ctrl+Z / Y' } },
  { button: '[data-combo="places"]', key: 'H', press: 'h' },
  { button: '[data-combo="labels"]', key: 'L', press: 'l' },
  { button: '[data-action="compare"]', key: 'B', press: 'b' },
  { button: '[data-role="loupe"]', key: 'U', press: 'u' },
  { button: '[data-action="edit"]', key: 'E', press: 'e' },
  ...MEASURE_KEYS,
  { button: '[data-action="fit"]', key: 'F', press: 'f' },
  { button: '[data-combo="continue"]', key: 'I', press: 'i' },
  { button: '[data-combo="save"]', key: 'Ctrl+S', press: 's' },
  { button: '[data-action="presets"]', key: 'R', press: 'r' },
  { button: '[data-action="help"]', key: '?' },
  { button: '.side-panel [data-role="collapse"]', key: 'P', press: 'p' },
];

/** @param {string} sel @returns {any} */
const $ = (sel) => document.querySelector(sel);

// ==========================================================================
// Section: state
// ==========================================================================

/** @typedef {import('./engine.js').Card & {sha: string, restored: boolean, attached: import('../lib/library.js').Attachment[], url: string, taken?: () => void}} Card sha: of the file; url: its address in this page; restored: the corrections of the last visit were looked up; attached: JSON that came with it */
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
let tab = 'card'; // of the side panel, for the next visit
/** @type {import('./answer.js').Answer | null} which card it is, as the user confirmed */ let answer = null;
/** @type {import('./card.js').Draft} what would be confirmed */ let draft = { kind: null, card: null };
let online = false; // loading from TCGdex is allowed
let malie = false; // and pictures it lacks from malie.io
let beside = false; // the official card beside the user's
let loupe = false;
/** @type {string | null} id of the known card that the mouse points at */ let pointed = null;
const unfolded = new Set(/** @type {string[]} */ ([]));
/** @type {import('./card.js').CardState['more']} */ let more = null;
let working = false;
let keeping = false; // the boxes are sent as test data
let serial = 0; // of the card asked for last
/** @type {import('./engine.js').EngineState} */
let engineState = { status: 'offline', source: null, browser: 'unknown', progress: 0 };

try {
  const stored = JSON.parse(localStorage.getItem(KEY) || '{}') || {};
  if (Array.isArray(stored.hidden)) hidden = new Set(stored.hidden.map(String));
  if (LABELS.some((l) => l.value === stored.labels)) labels = stored.labels;
  if (stored.tab === 'values') tab = stored.tab;
  beside = stored.beside === true;
  loupe = stored.loupe === true;
  if (stored.width >= LINE_WIDTH.min && stored.width <= LINE_WIDTH.max) width = Number(stored.width);
  online = localStorage.getItem(ONLINE) === 'on';
  malie = localStorage.getItem(MALIE) === 'on';
} catch { /* defaults */ }
function remember() {
  try { localStorage.setItem(KEY, JSON.stringify({ hidden: [...hidden], labels, width, beside, loupe, tab })); } catch { /* private mode */ }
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
const side = createSidePanel($('[data-role="side"]'), (now) => { if (now && now !== tab) { tab = now; remember(); } refresh(); }); // '': folded
const stage = createStage($('[data-role="stage"]'), $('[data-action="measure-panel-toggle"]'), {
  onChoose: (i) => { choose(i); if (chosen) { if (side.open) side.show('values'); panel.reveal(chosenAt()); } },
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
const tcgdex = createTcgdex({ allowed: () => online });
const compare = createCompare($('[data-role="compare"]'), { onLoupe: () => { loupe = !loupe; remember(); refresh(); } });
const cardTab = createCardTab($('[data-role="card-tab"]'), {
  onKind: (kind) => { draft = { kind, card: kind === 'official' ? suggested(which(), record)?.card || null : null }; refresh(); },
  onChoose: (id) => { const c = knownCard(id); if (c) setAnswer({ kind: 'official', card: chosenCard(c, which()?.language || null), at: now() }); },
  onConfirm: () => {
    const { kind, card: c } = draft;
    if (kind && (kind !== 'official' || c)) setAnswer({ kind, ...(c ? { card: chosenCard(c, which()?.language || null) } : {}), at: now() });
  },
  onChange: () => { draft = { kind: answer?.kind || null, card: (answer?.card && knownCard(answer.card.id)) || null }; setAnswer(null); },
  onFold: (name) => { if (!unfolded.delete(name)) unfolded.add(name); loadMore(); refresh(); },
  onModels: () => chip.popup.open(true),
  onOnline: (on) => {
    online = on;
    try { if (on) localStorage.setItem(ONLINE, 'on'); else localStorage.removeItem(ONLINE); } catch { /* private mode: until the page closes */ }
    more = null;
    if (on) loadMore(); else void tcgdex.clear();
    refresh();
  },
  onMalie: (on) => {
    malie = on;
    try { if (on) localStorage.setItem(MALIE, 'on'); else localStorage.removeItem(MALIE); } catch { /* private mode: until the page closes */ }
    refresh();
  },
  onPoint: (id) => { if (pointed !== id) { pointed = id; refresh(); } },
  onSign: (i) => stage.hover(i < 0 ? -1 : entries.findIndex((e) => e.key === SIGNS[i])),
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
const presets = createPresets($('[data-action="presets"]'), {
  app: 'info', name: 'Card info', dialog, toasts, fields: [], viewFields: VIEW_FIELDS, defaults: PRESET_DEFAULTS, clean: cleanParts, maker: () => maker('info'), shown: '',
  current: () => ({ settings: {}, view: { width, labels, hidden: [...hidden].sort(), beside, loupe } }),
  apply({ view }) {
    if (!view) return;
    ({ width, labels, beside, loupe } = view);
    if (beside && editing) setEditing(false);
    setHidden(new Set(view.hidden));
  },
  left: 'Kept is what the page shows. Corrections and which card it is belong to this card.',
});
const labelsCombo = createComboButton($('[data-combo="labels"]'), { label: 'Labels', options: LABELS, key: 'L', onSelect: (v) => { labels = v; remember(); refresh(); } });
const continueIn = createContinueIn($('[data-combo="continue"]'), 'info', { shown, toasts });
const saveCombo = createComboButton($('[data-combo="save"]'), { label: 'Save', options: SAVES, split: true, key: 'Ctrl+S', more: 'other files', onSelect: (v) => { void save(v); } });
const engine = createEngine({ dialog, toasts, onState: (s) => { engineState = s; refresh(); }, onChanged: () => { if (card && !working) void examine(); } });
const chip = createBackendChip($('.backend-group'), $('[data-role="engine-menu"]'), {
  label: 'Where the card is examined', onCheck: () => { engine.check(); },
  onMenu: (v) => { if (v === 'check') engine.check(); else if (v === 'models') void engine.openModels(); else if (v === 'auto' || v === 'browser') { engine.setSource(v); if (card) void examine(); } },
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
    s.source === 'browser' ? { value: 'models', label: 'Optional models…', text: 'Download or remove what recognises the card in this browser' }
      : { value: 'models', label: 'Optional models…', text: s.source ? 'Only for this browser; the backend has its own' : 'This copy cannot examine cards', mod: 'disabled' },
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
// Section: which card it is (plan 44)
// ==========================================================================

const SIGNS = ['layout', 'text:number', 'text:name']; // the keys of the entries that show the place of each sign
const now = () => new Date().toISOString();
/** @returns {import('./answer.js').Which | null} null: without the models */
const which = () => record?.identity || null;

/** A card of the lists. @param {string | null | undefined} id @returns {import('./answer.js').KnownCard | null} */
function knownCard(id) {
  const w = which();
  return (id && w && [...w.matches.map((m) => m.card), ...w.similar.map((m) => m.card), ...w.drawn].find((c) => c.id === id)) || null;
}

/** @param {import('./answer.js').Answer | null} next */
function setAnswer(next) {
  if (!card || !record) return;
  answer = next;
  if (!saveInfoAnswer(card.sha, next) && next) toasts.show('Your answer could not be kept in this browser. Save: Values keeps it in a file.', 'error', 6000);
  refresh();
}

/** What the recognition is based on, and where that is printed. */
function signs() {
  const w = which(), box = (/** @type {string} */ key) => entries.find((e) => e.key === key)?.box || null;
  if (!w) return [];
  const best = w.matches[0], like = best?.likeness ?? null, fits = !!best && !!w.number && w.sure.printing;
  /** @type {import('./card.js').CardState['signs']} */
  const out = [{ label: 'Picture', value: like === null ? 'the list has no picture of it' : `${Math.round(100 * Math.max(0, like))} % like the closest one`, dot: w.sure.art ? 'clear' : like !== null && like > 0.6 ? 'weak' : 'none', box: box('layout') }];
  if (w.language === null) return out; // the second model is missing
  out.push({ label: 'Number', value: w.number || (w.sure.printing ? `fits ${cardNumber(best.card)}` : 'not readable'), dot: fits || w.sure.printing ? 'clear' : w.number ? 'weak' : 'none', box: box('text:number') });
  out.push({ label: 'Language', value: languageName(w.language), dot: w.sure.language ? 'clear' : 'weak', box: box('text:name') });
  return out;
}

/** What TCGdex says about the recognised card, once its part is unfolded. */
function loadMore() {
  const c = which()?.matches[0]?.card, mine = serial;
  if (!online || !c || c.source || !unfolded.has('data') || (more?.id === c.id && more.state !== 'failed')) return;
  const answered = (/** @type {any} */ data, /** @type {'there' | 'none' | 'failed'} */ state) => { if (mine === serial && online) { more = { id: c.id, state, data }; refresh(); } };
  more = { id: c.id, state: 'loading', data: null };
  tcgdex.card(c, tcgdexCode(which()?.language || null)).then((data) => answered(data, data ? 'there' : 'none'), () => answered(null, 'failed'));
}

/** The known card that is shown beside the user's, or larger while the mouse points at it. */
function comparison() {
  const w = which(), c = knownCard(pointed) || (beside ? knownCard(answer?.card?.id) || draft.card || w?.matches[0]?.card || null : null);
  if (!card || !w || !online || !c) return null;
  const printings = w.matches.map((m) => m.card), same = printings.includes(c) ? printings : [];
  return { mine: card.url, name: 'Your card', side: beside, loupe, card: pictured(c, same, w.language, { tcgdex: online, malie }) };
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
    localStorage.setItem(INFO_EDITS, JSON.stringify(keepEdits(JSON.parse(localStorage.getItem(INFO_EDITS) || '{}'), card.sha, history.state)));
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
  let edits = usableEdits(loadInfoEdits(c.sha), from), text = 'Your corrections of this card are back', label = 'corrections of the last visit';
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

/**
 * Take over the corrections of JSON that came with the card. What was there before is one undo away. Asks if it may belong
 * to another picture. @param {Card} c @param {any} found its record @param {import('../lib/library.js').Attachment[]} attached
 */
async function takeOver(c, found, attached) {
  const from = originals(found, c.bitmap.width / c.bitmap.height);
  for (const { record: saved, match, file } of attached) {
    const edits = savedEdits(saved, from), n = Object.keys(edits).length, name = file || 'the JSON file', theirs = usableAnswer(saved?.card?.answer);
    if (theirs && !sameAnswer(theirs, answer) && c === card) { // stands for itself, beside the boxes
      if (!doubts(saved, match, { name: c.name, width: c.bitmap.width, height: c.bitmap.height }).length || await dialog.ask({ title: 'Import the answer?', message: `${name} says: ${answerText(theirs)}. It may belong to another picture.`,
        buttons: [{ label: 'Import', value: 'import', primary: true }, { label: 'Cancel', value: '' }] }) === 'import') {
        if (c !== card) return;
        answer = theirs;
        saveInfoAnswer(c.sha, answer);
        toasts.show(`Your answer from ${name}: ${answerText(theirs)}`, 'ok', 6000);
      }
    }
    if (!n && theirs) continue;
    if (!n) { toasts.show(`${name} has no corrected boxes, so there is nothing to take over.`, 'info', 6000); continue; }
    const warnings = doubts(saved, match, { name: c.name, width: c.bitmap.width, height: c.bitmap.height }), what = n === 1 ? '1 correction' : `${n} corrections`;
    if (warnings.length && await dialog.ask({ title: 'Import corrections?', message: `${name} holds ${what}.`, warnings,
      buttons: [{ label: 'Import', value: 'import', primary: true }, { label: 'Cancel', value: '' }] }) !== 'import') continue;
    if (c !== card) return; // another card was opened meanwhile
    history.set(edits, `corrections of ${name}`, 'restore');
    toasts.show(`Imported ${what} from ${name}. Undo takes them away.`, 'ok', 6000);
  }
}

/** JSON for the card that is open. @param {File[]} files */
async function importFiles(files) {
  const c = card, found = record;
  if (!c || !found) { toasts.show(`Open the card first, then drop ${files[0].name} on it (or drop both together).`, 'info', 6000); return; }
  const { records, names, unusable } = await readRecords(files);
  const attached = (attachRecords(records, [{ name: c.name, sha256: c.sha }], names).attached.get(c.sha) || []).filter((a) => a.app === 'info');
  if (!attached.length) { toasts.show(`${unusable[0] || files[0].name} holds no boxes for ${c.name}.`, 'error', 6000); return; }
  await takeOver(c, found, attached);
  if (c === card) corrected();
}

// ==========================================================================
// Section: opening and examining a card
// ==========================================================================

/** @param {File} file @param {Partial<import('../ui/handover.js').Arrived>} [more] JSON that came with it */
async function openFile(file, { attached = [], taken } = {}) {
  let bitmap, sha;
  try {
    sha = await sha256(await file.arrayBuffer());
    bitmap = await createImageBitmap(file, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
  } catch {
    toasts.show(`Could not read ${file.name} as an image`, 'error');
    return;
  }
  if (card) URL.revokeObjectURL(card.url);
  card = { name: file.name, file, bitmap, sha, url: URL.createObjectURL(file), restored: false, attached: attached.filter((a) => !a.used), taken };
  history.reset({}); // those of the card before are kept under its hash
  answer = usableAnswer(loadInfoAnswer(sha));
  stage.reset();
  await examine();
}

/** A picture, JSON, or both in one drop; presets go into their list. @param {File[]} dropped */
async function openFiles(dropped) {
  const files = await presets.takeFiles(dropped);
  if (!files.length) return;
  const image = files.find(isImageFile), others = files.filter((f) => !isImageFile(f));
  if (!image) { await importFiles(others); return; }
  forgetItem();
  const sha256 = await idOf(image), { records, names, unusable } = await readRecords(others);
  if (unusable.length) toasts.show(`${unusable[0]} holds no boxes of a card.`, 'error', 6000);
  await openFile(image, { attached: (attachRecords(records, [{ name: image.name, sha256 }], names).attached.get(sha256) || []).filter((a) => a.app === 'info') });
}

async function examine() {
  const mine = ++serial, c = /** @type {import('./engine.js').Card} */ (card);
  record = null; // of the card before: must not be shown or saved as this one
  entries = [];
  chosen = '';
  pointed = null;
  more = null;
  unfolded.delete('all');
  working = true;
  refresh();
  try {
    const found = await engine.inspect(c);
    if (mine !== serial || !found) return;
    const own = /** @type {Card} */ (c);
    await restore(own, found);
    if (mine !== serial) return;
    const { attached } = own;
    own.attached = []; // examined again: they are taken over already
    if (attached.length) await takeOver(own, found, attached);
    if (mine !== serial) return;
    own.taken?.();
    record = found;
    draft = suggested(which(), record) || { kind: null, card: null };
    loadMore();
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
  const { name, bitmap } = card, edits = history.state, { identity: _, missing_models: __, ...found } = applyEdits(record, edits);
  try {
    if (what === 'values') {
      const text = JSON.stringify({ file: name, sha256: card.sha, size: [bitmap.width, bitmap.height], ...(which() || answer ? { card: cardJSON(which(), answer) } : {}), ...found, ...(Object.keys(edits).length ? { edited: editedOf(edits, originals(record, ratio())) } : {}), maker: maker('info') }, null, 2);
      done(new Blob([text], { type: 'application/json' }), `${stem(name)}-info.json`);
      return;
    }
    if (!found.layout?.window) {
      toasts.show(edits.layout === null ? 'You removed the art window, so there is none to save.'
        : `${found.layout ? 'This is a full art card: the art fills it, there is no window to save.' : 'No art window was found on this card.'} With Edit you can add one.`, 'error', 6000);
      return;
    }
    const file = await artFile(card, found.layout.window);
    done(file, file.name);
  } catch (err) {
    toasts.show(`Could not save: ${/** @type {Error} */ (err).message}`, 'error', 9000);
  }
}

/** The art window in pixels: left, top, width, height. @param {Card} c @param {number[]} window shares of the card */
function artPixels({ bitmap }, [x0, y0, x1, y1]) {
  const left = Math.round(x0 * bitmap.width), top = Math.round(y0 * bitmap.height);
  return [left, top, Math.round(x1 * bitmap.width) - left, Math.round(y1 * bitmap.height) - top];
}

/** @param {Card} c @param {number[]} window @returns {Promise<File>} */
async function artFile(c, window) {
  const [left, top, w, h] = artPixels(c, window), canvas = Object.assign(document.createElement('canvas'), { width: w, height: h });
  /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d')).drawImage(c.bitmap, -left, -top);
  return new File([await canvasPNG(canvas)], `${stem(c.name)}-art.png`, { type: 'image/png' });
}

/** For Continue in: the art window, or the card itself if there is none. @returns {import('../ui/handover.js').Shown | null} */
function shown() {
  if (!card || working) return null;
  const c = card, window = record && applyEdits(record, history.state).layout?.window;
  if (!window) return { what: 'The card (no art window)', noun: 'card', source: c.file, made: null, file: async () => c.file };
  const [, , w, h] = artPixels(c, window);
  return { what: 'The art window', noun: 'picture', source: c.file, made: { key: JSON.stringify(window), about: `${w} × ${h} px of the card` }, file: () => artFile(c, window) };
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
  const compareButton = $('[data-action="compare"]'), comparable = !!which() && online;
  compareButton.disabled = !comparable;
  compareButton.classList.toggle('toolbar__button--active', comparable && beside);
  compareButton.setAttribute('aria-pressed', String(comparable && beside));
  compareButton.title = comparable ? 'Show the official card beside yours (B)' : 'The official card beside yours: needs a recognised card, and Load from TCGdex in the tab Card';
  undoButton.update(record ? history.pastLabels : []);
  redoButton.update(record ? history.futureLabels : []);
  labelsCombo.set(labels);
  labelsCombo.setDisabled(!record);
  saveCombo.setDisabled(!record);
  continueIn.setDisabled(!card || working);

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
  updateBusyLabel($('[data-role="busy"]'), { busy: working, text: 'Examining…', loading: loading ? s.progress : null });
  const at = chosenAt();
  stage.show(card && { name: card.name, image: card.bitmap, entries, chosen: at, editing: editing && !!record, part, labels: labelsShow() && !!record, width, hidden: boxes ? hidden : new Set(entries.map((e) => e.id)) });

  // list; before the other tab, as it needs no models and must not depend on them
  panel.update(card && record ? { image: card.bitmap, record: applyEdits(record, history.state, true), entries, hidden: boxes ? hidden : new Set(entries.map((e) => e.id)), chosen: at, editing } : null);
  corrections.update(card && record ? { entries, chosen: at, editing, keeping, backend: s.status === 'static' ? 'none' : s.status === 'connected' ? 'connected' : 'offline' } : null);
  $('[data-role="drawing"]').hidden = !record;
  drawing.update(width);
  stage.measuring.update();

  // which card
  cardTab.update(card && record ? { image: card.bitmap, which: which(), missing: record.missing_models || [], source: s.source, signs: signs(), draft, answer, online, malie, open: unfolded, more } : null);
  compare.update(comparison());

  statusBar.update(!$('[data-role="compare"]').hidden ? [[{ text: 'Point at another card in the list: it is shown beside yours' }], ...(loupe ? [[{ text: 'move over a card: magnify both' }], [{ text: 'wheel: how much' }]] : []), [{ kbd: 'U' }, { text: loupe ? ' loupe off' : ' loupe' }], [{ kbd: 'B' }, { text: ' only your card' }]]
    : stage.measuring.hints || (record && editing ? editHints(entries[at]) : !card ? [[{ text: 'Open, drop or paste a flat card image' }], [{ kbd: 'Ctrl' }, { text: '+' }, { kbd: 'O' }]]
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
  <li>The eyes hide boxes: at a value its own box, at a heading those of the group. The eye in the toolbar hides all, its ▾ chooses ${entry('places', 'card', 'Card')}, ${entry('places', 'structure', 'Structure')}, ${entry('places', 'icons', 'Icons')} or ${entry('places', 'texts', 'Texts')}. What is hidden stays hidden for the next card.</li>
  <li>Labels: the names and values beside the card. ${entry('labels', 'auto', 'Auto')} shows them while the side panel is closed, ${entry('labels', 'on', 'On')} always, ${entry('labels', 'off', 'Off')} never.</li>
  <li>Below the values, <i>Line width</i> makes the boxes thinner or thicker.</li>
  <li>The dots: <span class="info-dot info-dot--clear"></span> a clear match, <span class="info-dot info-dot--weak"></span> a weaker one that is better checked, <span class="info-dot info-dot--none"></span> unknown. Values without a dot have no measure.</li>
  <li>A <span class="info-row__edited">✎</span> marks a box that was corrected by hand.</li>
  <li>Texts are only located, not read, except for the number.</li>
    ${CONTINUE_HELP}</ul></div>
  <div class="help__column"><h3 class="help__heading">Which card it is</h3><ul class="help__list help__list--plain">
  <li>The tab <i>Card</i> tells the card, its set, number and language. It compares the picture with a list of about 50,000 cards and reads the number. This needs two models, see <i>Optional models…</i> in the menu of the connection dot.</li>
  <li><i>Possibly custom</i> is a hint and no proof: new sets are missing in the list, and about a third of the cards have no picture there.</li>
  <li><b class="help__button">✓ Confirm</b> keeps your answer for this picture, also without checking the boxes. If the card is wrong, choose another one from the lists.</li>
  <li><i>Load from TCGdex</i> adds pictures of the cards and more data. It is off until you switch it on; only then the page asks tcgdex.net, and never sends your picture. <i>Missing pictures from malie.io</i> fills gaps, and has a switch of its own.</li>
  <li><b class="help__button">Side by side</b> (<kbd>B</kbd>) shows the official card beside yours; pointing at another one in a list swaps it. There, <b class="help__button">Loupe</b> (<kbd>U</kbd>) magnifies the same place on both, and the wheel changes how much.</li>
  ${presetsHelp('what is shown (line width, labels, hidden boxes, side by side)', 'Corrections stay. ')}</ul>
  <h3 class="help__heading">Correcting the boxes</h3><ul class="help__list help__list--plain">
  <li><b class="help__button">Edit</b> (<kbd>E</kbd>) switches from looking to editing. A click then selects a box. Only the selected box can be dragged: inside it moves, at a side or corner it changes its size. The dashed line is where it was recognised.</li>
  <li>The preview at the top left shows what is in the selected box, also while it is dragged. It can be moved by its header, and ▾ folds it.</li>
  <li>While dragging, <kbd>Shift</kbd> keeps to one direction, and <kbd>Ctrl</kbd> moves the opposite side as well, so that the middle stays. The border has one width all around.</li>
  <li><kbd>←</kbd> <kbd>→</kbd> <kbd>↑</kbd> <kbd>↓</kbd> move the box, or the side or corner used last, by 1 px, with <kbd>Shift</kbd> by 0.1 px. <kbd>Del</kbd> removes it: nothing is printed there.</li>
  <li>In the side panel: <b class="help__button">Add ▾</b> for what was not found, and ↺ to bring a box back. The corrections of a card are kept in this browser; without any, those kept as test data are used.</li>
  <li>Both saved files use the corrected boxes; the JSON lists them under <i>edited</i>. Open or drop that JSON, alone or together with the card, and the corrections are back.</li>
  <li><b class="help__button">Keep as test data</b> (with the backend) says that <em>all</em> boxes of the card are right. They are used to check the recognition; the picture is not kept.</li></ul>
  ${measureHelp(' of the file, and how far from the chosen box, or without one from the edge of the card.')}
  <h3 class="help__heading">Mouse and keys</h3><ul class="help__list help__list--plain">
  <li>Click shows a value alone · drag or two fingers move · wheel or pinch zooms · <kbd>F</kbd> fits</li>
  <li><kbd>H</kbd> boxes · <kbd>L</kbd> labels · <kbd>E</kbd> edit · <kbd>B</kbd> side by side · <kbd>U</kbd> loupe · <kbd>R</kbd> presets · <kbd>P</kbd> side panel · <kbd>Esc</kbd> show all</li>
  <li><kbd>Ctrl</kbd>+<kbd>O</kbd> open · <kbd>Ctrl</kbd>+<kbd>S</kbd> save · <kbd>I</kbd> continue in · <kbd>Ctrl</kbd>+<kbd>Z</kbd> undo · <kbd>Ctrl</kbd>+<kbd>Y</kbd> redo</li>
  <li>A tap on <kbd>Alt</kbd> shows the keys on the buttons</li></ul></div></div>`;

/** @type {any} */ let about = null;
/** @type {Record<string, () => void>} */
const ACTIONS = {
  open: () => $('[data-role="file"]').click(),
  start: () => { if (card) void examine(); },
  help: () => { void dialog.info('Card info', HELP); },
  about: () => { openAbout(about); },
  edit: () => { if (!editing) { beside = false; side.show('values'); } setEditing(!editing); },
  compare: () => { beside = !beside; if (beside && editing) setEditing(false); remember(); refresh(); },
  undo: () => step('undo'),
  redo: () => step('redo'),
};
document.addEventListener('click', (e) => {
  const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
  if (el) ACTIONS[el.dataset.action || '']?.();
});
acceptFiles($('[data-role="stage"]'), $('[data-role="file"]'), (files) => { void openFiles(files); });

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
side.show(tab);
engine.start();
void openItem('info', { open: openFile, toasts });
refresh();

/** For the end-to-end test and the console. */
/** @type {any} */ (globalThis).CS = { info: { openFile, engine, stage, measuring: stage.measuring, get record() { return record; }, get entries() { return entries; }, get answer() { return answer; }, get online() { return online; }, get working() { return working; }, get opened() { return serial; },
  get chosen() { return chosenAt(); }, get editing() { return editing; }, get edits() { return history.state; }, get steps() { return history.pastLabels; }, get part() { return part; }, get hidden() { return [...hidden]; }, get boxes() { return boxes; }, get labels() { return labelsShow(); }, get width() { return width; } } };
