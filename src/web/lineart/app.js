// @ts-check
/* Line art page (lineart.html, plan 30): open a flat card, tune the drawing step by step, save it as PNG,
 * SVG or colour by numbers. The drawing is computed in Python, on the backend or in this browser
 * (engine.js); settings.js has the settings, stage.js the picture, panel.js the side panel.
 */
import {
  acceptFiles, anyPopupOpen, createAppSwitcher, createBackendChip, createComboButton, createDialog, createHistoryButton, createSidePanel, createStatusBar, createToasts, esc, updateBusyRing,
} from '../ui/components.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { createHistory, same } from '../lib/history.js';
import { buttonForKey, createKeyHints, keysTaken } from '../lib/keyhints.js';
import { settingsRecord, takenText, warningText } from '../lib/settings-record.js';
import { sha256 } from '../lib/storage.js';
import { offerUpdates } from '../lib/update.js';
import { canvasPNG, downloadBlob, downloadJSON, stem } from '../lib/warp.js';
import { EYE_ICONS, menuIcon } from '../ui/icons.js';
import { CONTINUE_HELP, createContinueIn, forgetItem, openItem, sortFiles } from '../ui/handover.js';
import { measureHelp, MEASURE_KEYS } from '../ui/measure.js';
import './icons.js'; // registers them
import { createEngine } from './engine.js';
import { countText, createPalettes, paletteHTML } from './palettes.js';
import { createPanel } from './panel.js';
import { DEFAULTS, FIELDS, fromRecord, fromStored, keptWindow, PER_CARD, stepAfterChange, STEPS, toOptions, toRecord, toStored, usesPens, valueText, withPreset } from './settings.js';
import { createStage } from './stage.js';

/** @typedef {import('./settings.js').Settings} Settings @typedef {import('./engine.js').Card} Card */

const KEY = 'cs.lineart';
const DPI = 300; // recorded in the files: a drawing is then about 17 cm on its long side
/** @type {[number, number, number, number]} */
const WHOLE = [0, 0, 1, 1];

const VIEWS = [
  { value: 'result', label: 'Result', title: 'The drawing' },
  { value: 'side', label: 'Side by side', title: 'The art beside the drawing' },
  { value: 'colors', label: 'Colours and lines', title: 'The drawing on the flat colours' },
];
const CLICKS = [
  { value: 'subject', label: 'Subject', title: 'A click adds the object there to the subject, e.g. a second Pokémon' },
  { value: 'background', label: 'Background', title: 'A click puts the object there into the background' },
  { value: 'remove', label: 'Remove', title: 'A click takes the object there out of the picture, e.g. a stamp' },
  { value: 'off', label: 'Off', title: 'A click does nothing. Marks stay.' },
];
const SAVES = [
  { value: 'result.png', label: 'PNG', title: 'The drawing, black on white' },
  { value: 'result.svg', label: 'SVG', title: 'The drawing as paths, for any size' },
  { value: 'colors.png', label: 'Colours PNG', title: 'The drawing on the flat colours' },
  { value: 'colors.svg', label: 'Colours SVG', title: 'The same as paths' },
  { value: 'numbers.png', label: 'Numbers PNG', title: 'Colour by numbers with the legend' },
  { value: 'numbers.svg', label: 'Numbers SVG', title: 'The same as paths' },
  { value: 'settings', label: 'Settings', title: 'These settings as JSON. Open or drop the file here to use them again, also for another card' },
];
const FILE_PART = /** @type {Record<string, string>} */ ({ result: 'lineart', colors: 'colours', numbers: 'numbers' });
/** What the page waits for, by model. */
const RUNS = /** @type {Record<string, string>} */ ({
  upscale: 'Enlarging the small picture…', ocr: 'Finding printed text…', edges: 'Finding the lines…', subject: 'Finding the subject…',
  figure: 'Finding the figure (about 20 s, once)…', drawing: 'Drawing the lines (about 20 s, once)…', click: 'Finding the marked object (about 10 s, once)…',
});
/** @type {import('../lib/keyhints.js').ButtonKey[]} */
const KEYS = [
  { button: '[data-action="open"]', key: 'Ctrl+O', press: 'o' },
  { button: '[data-history="undo"]', key: 'Ctrl+Z', joined: { button: '[data-history="redo"]', key: 'Ctrl+Z / Y' } },
  { button: '[data-history="redo"]', key: 'Ctrl+Y' },
  { button: '[data-action="marks-toggle"]', key: 'H', press: 'h' },
  { button: '[data-combo="view"]', key: 'V', press: 'v' },
  { button: '[data-combo="click"]', key: 'K', press: 'k' },
  ...MEASURE_KEYS,
  { button: '[data-action="fit"]', key: 'F', press: 'f' },
  { button: '[data-combo="continue"]', key: 'I', press: 'i' },
  { button: '[data-combo="save"]', key: 'Ctrl+S', press: 's' },
  { button: '[data-action="help"]', key: '?' },
  ...STEPS.map((s) => ({ button: `.step-strip [data-step="${s.n}"]`, key: String(s.n), press: String(s.n) })),
  { button: '.side-panel [data-role="collapse"]', key: 'P', press: 'p' },
];

/** @param {string} sel @returns {any} */
const $ = (sel) => document.querySelector(sel);

// ==========================================================================
// Section: state
// ==========================================================================

/** @type {Card | null} */ let card = null;
/** @type {any} what the last drawing found (pictures.info), null before the first */ let info = null;
/** @type {Record<string, any>} the options of that drawing */ let drawn = {};
/** @type {import('../lib/settings-record.js').SettingsRecord | null} settings that were loaded, until their drawing is compared with the kept one */ let loaded = null;
/** @type {string | undefined} the kept version whose settings were loaded, or that was made last */ let startedFrom;
/** @type {Map<string, ImageBitmap>} its pictures, fetched when needed */ let pictures = new Map();
/** @type {import('./palettes.js').Legend | null} its colours by number, once colour by numbers is made */ let legend = null;
let shown = 6; // step
let view = 'result'; // of step 6
/** @type {Record<string, number> | null} own choice in the Layers tab; null: the shown step's */ let ownLayers = null;
let below = 0; // opacity of the card below the result
let clicks = 'subject';
let marksShown = true; // the tags on the picture; hidden marks still count
let strip = true; // unfolded
let working = false;
let serial = 0; // of the drawing asked for last
let phase = '';
/** @type {import('./engine.js').EngineState} */
let engineState = { status: 'offline', source: null, browser: 'unknown', progress: 0 };

/** @type {any} */ let stored = {};
try { stored = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch { /* defaults */ }
const history = createHistory(fromStored(stored.settings));
if (VIEWS.some((v) => v.value === stored.view)) view = stored.view;
if (CLICKS.some((c) => c.value === stored.clicks)) clicks = stored.clicks;
if (typeof stored.strip === 'boolean') strip = stored.strip;
if (typeof stored.marksShown === 'boolean') marksShown = stored.marksShown;

function remember() {
  const settings = toStored(history.state);
  for (const k of PER_CARD) delete settings[k];
  if (keptWindow(history.state)) settings.window = 'art';
  try { localStorage.setItem(KEY, JSON.stringify({ settings, view, clicks, marksShown, strip, groups: panel.groups })); } catch { /* private mode */ }
}

// ==========================================================================
// Section: components
// ==========================================================================

const toasts = createToasts($('[data-role="toasts"]'));
const dialog = createDialog($('[data-role="dialog"]'));
const statusBar = createStatusBar($('[data-role="status"]'));
const stage = createStage($('[data-role="stage"]'), $('[data-action="measure-panel-toggle"]'), {
  onPoint: addMark,
  onFrame: (box) => { history.set({ ...history.state, window: box }, 'frame moved', 'frame'); draw(); },
  onRemoveMark: removeMark,
  card: () => card,
  onMeasure: () => refresh(),
  toast: (text, kind) => toasts.show(text, kind),
  ignoreClick: anyPopupOpen,
});
const panel = createPanel($('[data-role="settings"]'), $('[data-role="layers"]'), {
  onSetting: change,
  onPreset: (name) => { history.set(withPreset(history.state, name), `preset ${name}`, 'preset'); if (!byNumbers()) showFor(0); draw(); },
  onBelow: (v) => { below = v; if (shown !== 6 || ownLayers) { ownLayers = null; shown = 6; } if (view !== 'result') view = 'result'; compose(); refresh(); },
  onWindow: setWindow,
  onMarkSize: (i, size) => { setMarks(history.state.marks.map((/** @type {any} */ m, /** @type {number} */ k) => (k === i ? { ...m, size } : m)), 'size of a mark'); },
  onRemoveMark: removeMark,
  onLayer: (name, opacity) => { ownLayers = { ...currentLayers(), [name]: opacity }; compose(); refresh(); },
  onModel: getModel,
  onPalette: setPalette,
  onShowPalette: showPalette,
  onStep: (n) => panel.openGroup(n),
});
panel.groups = Array.isArray(stored.groups) ? stored.groups : [];
const side = createSidePanel($('[data-role="side"]'), () => {});
side.show('settings');
$('[data-action="marks-toggle"]').innerHTML = EYE_ICONS;
const viewCombo = createComboButton($('[data-combo="view"]'), { label: 'View', options: VIEWS, key: 'V', onSelect: setView });
const clickCombo = createComboButton($('[data-combo="click"]'), { label: 'Click', options: CLICKS, key: 'K', onSelect: (/** @type {string} */ v) => { clicks = v; remember(); refresh(); } });
const saveCombo = createComboButton($('[data-combo="save"]'), { label: 'Save', options: SAVES, split: true, key: 'Ctrl+S', more: 'other files', onSelect: save });
const drawnSteps = (/** @type {{label: string, icon: string}[]} */ steps) => steps.map(({ label, icon }) => ({ label, icon: menuIcon('steps', icon) }));
const undoButton = createHistoryButton($('[data-history="undo"]'), () => drawnSteps(history.pastSteps), (v) => step('undo', v));
const redoButton = createHistoryButton($('[data-history="redo"]'), () => drawnSteps(history.futureSteps), (v) => step('redo', v));
const engine = createEngine({
  dialog, toasts,
  onState: (s) => {
    engineState = s;
    if (s.status !== connection) { connection = s.status; paletteList = null; if (['connected', 'static'].includes(s.status)) askPalettes(); }
    refresh();
  },
  onChanged: () => { if (card) draw(); },
  onModelRuns: (name) => { phase = RUNS[name] || ''; refresh(); },
});
const palettes = createPalettes({ fetch: () => engine.palettes(), onError: (text) => toasts.show(text, 'error', 9000) });
/** @type {Promise<void> | null} */ let paletteList = null; // asked for once per connection
let connection = ''; // the engine's last status
function askPalettes() {
  if (!paletteList) paletteList = palettes.refresh().then(refresh);
  return paletteList;
}
const chip = createBackendChip($('.backend-group'), $('[data-role="engine-menu"]'), {
  label: 'Where it is computed', onCheck: () => { engine.check(); }, onMenu: onEngineMenu,
  items: () => engineItems().map((o) => ({ ...o, icon: menuIcon('detect', { auto: 'source:auto', browser: 'source:browser' }[o.value] || o.value) })),
});
// The settings are kept for the next visit; marks and a frame set by hand belong to the open card.
const mayLeave = async () => !card || !(history.state.marks.length || Array.isArray(history.state.window))
  || await dialog.ask({ title: 'Leave the line art?', message: 'The marks and the frame of this card are not kept. The other settings are.',
    buttons: [{ label: 'Leave', value: 'leave', primary: true }, { label: 'Stay here', value: '' }] }) === 'leave';
createAppSwitcher($('[data-role="apps"]'), 'lineart', mayLeave);
const continueIn = createContinueIn($('[data-combo="continue"]'), 'lineart', { shown: handOn, toasts, mayLeave, onKept: (id) => { startedFrom = id; } });

for (const el of document.querySelectorAll('[data-role="steps"]')) {
  el.innerHTML = STEPS.map((s) => `<button type="button" class="step-strip__step" data-step="${s.n}" title="${esc(s.title)}">
    <canvas class="step-strip__picture" data-thumb="${s.n}"></canvas><span>${s.n}<b>. ${s.name}</b></span></button>`).join('');
}

// ==========================================================================
// Section: changing the settings
// ==========================================================================

/** The flat colours show in the drawing or in the view. */
const colorsShow = () => view === 'colors' || !!(info && info.sources.includes('borders'));

/** Colour by numbers is what the picture shows. */
const byNumbers = () => shown === 7 && history.state.numbers;

/** Show the step that a change of a setting of step `step` can be seen in. @param {number} step @param {string} [name] */
function showFor(step, name) {
  if (ownLayers) return; // chosen by hand
  const now = shown === 7 && step !== 7 && !byNumbers() ? 6 : shown; // switched off, step 7 shows the result
  // the line width is a quick slider, too, but belongs to the result
  const next = stepAfterChange(name === 'width' && now === 7 ? 6 : step, now, colorsShow(), history.state.join_colors > 0);
  if (next !== shown) { shown = next; compose(); }
}

/** @param {string} name @param {any} value @param {string} label @param {number} step @param {boolean} done */
function change(name, value, label, step, done) {
  const field = FIELDS.find((f) => f.name === name);
  history.set({ ...history.state, [name]: value }, `${label.toLowerCase()}: ${field ? valueText(field, value) : value}`, 'setting', name);
  if (done) history.close();
  if (step === 7) { shown = name === 'numbers' && !value ? 6 : 7; ownLayers = null; } // seen nowhere else
  else if (name === 'join_colors') { if (!byNumbers()) { shown = 6; view = 'colors'; } ownLayers = null; compose(); } // the drawing alone does not show it
  else showFor(step, name);
  if (name === 'mark_poor') { remember(); compose(); refresh(); return; } // only on the screen
  draw(done ? 0 : 80);
}

/** @param {string} id see `palette` in settings.js, or "load" for a file */
function setPalette(id) {
  if (id === 'load') { refresh(); $('[data-role="palette-file"]').click(); return; } // refresh: the list shows the old choice again
  const label = id === '' ? (history.state.numbered ? 'numbers only' : 'colours only') : id === 'names' ? 'colour names' : palettes.get(id)?.name || id;
  history.set({ ...history.state, numbers: true, palette: id }, `legend: ${label}`, 'legend');
  shown = 7;
  ownLayers = null;
  draw();
}

/** @param {File} file */
async function loadPalette(file) {
  try {
    const p = palettes.load(await file.text());
    toasts.show(`Loaded ${p.name}: ${p.colors.length} pens, kept in this browser`, 'ok');
    setPalette(p.id);
  } catch (err) {
    toasts.show(`Could not use ${file.name} as a palette: ${/** @type {Error} */ (err).message}`, 'error', 9000);
  }
}

/** The window with the chosen palette. The ticks count when it closes. */
async function showPalette() {
  const p = palettes.get(history.state.palette), el = $('[data-role="dialog"]');
  if (!p) return;
  const before = palettes.pens(p.id).map((c) => c.code);
  const boxes = () => /** @type {HTMLInputElement[]} */ ([...el.querySelectorAll('[data-pen]')]);
  let removed = false;
  const count = () => { el.querySelector('[data-role="pen-count"]').textContent = countText(boxes().filter((b) => b.checked).length, p.colors.length); };
  /** @param {Event} e */
  const onClick = (e) => {
    const what = /** @type {HTMLElement} */ (e.target).dataset.pens;
    if (what === 'remove') { removed = true; el.close(); } else if (what) { for (const b of boxes()) b.checked = what === 'all'; count(); }
  };
  el.addEventListener('click', onClick);
  el.addEventListener('change', count);
  await dialog.info(p.name, paletteHTML(p, new Set(before), working ? null : legend, history.state.numbered));
  el.removeEventListener('click', onClick);
  el.removeEventListener('change', count);
  if (removed) {
    palettes.remove(p.id);
    setPalette('');
    return;
  }
  const missing = boxes().filter((b) => !b.checked).map((b) => b.dataset.pen || '');
  if (p.colors.length - missing.length === before.length && !missing.some((c) => before.includes(c))) return;
  palettes.setMissing(p.id, missing);
  draw();
}

/** @param {string} how */
function setWindow(how) {
  const now = history.state.window ? info && info.art_window : info && info.layout_window; // by hand starts from what is there
  history.set({ ...history.state, window: how === 'full' ? null : how === 'art' ? 'art' : [...(now || [0.1, 0.1, 0.9, 0.9])] }, `part of the card: ${{ full: 'all', art: 'art window', hand: 'by hand' }[how]}`, 'frame');
  if (how === 'hand') { shown = 1; ownLayers = null; toasts.show('Drag the frame in the picture.'); }
  draw();
}

/** @param {any[]} marks @param {string} label */
function setMarks(marks, label) {
  history.set({ ...history.state, marks }, label, 'mark');
  draw();
}

/** @param {number} x @param {number} y shares of the card */
async function addMark(x, y) {
  if (!card || !info || clicks === 'off') return;
  if (!info.models.click) {
    if (!(await engine.offer('click', 'To find the object at a clicked point the line art needs the model SlimSAM.')) || !card) return;
    info.models.click = true;
  }
  const round = (/** @type {number} */ v) => Math.round(v * 1e4) / 1e4;
  if (shown < 6 && clicks !== 'remove') { shown = 3; ownLayers = null; }
  marksShown = true; // to see where it was placed
  setMarks([...history.state.marks, { kind: clicks, x: round(x), y: round(y) }], `mark (${clicks})`);
}

/** @param {number} i */
function removeMark(i) { setMarks(history.state.marks.filter((/** @type {any} */ _, /** @type {number} */ k) => k !== i), 'remove a mark'); }

/** @param {string} name */
async function getModel(name) {
  if (await engine.offer(name, 'This setting needs a model that is not here yet.')) draw();
}

/** @param {'undo' | 'redo'} which @param {string} [steps] a number, or "all" */
function step(which, steps = '1') {
  history[which](steps === 'all' ? Infinity : Number(steps));
  if (shown === 7 && !history.state.numbers) shown = 6;
  draw();
}

/** @param {string} v */
function setView(v) {
  view = v;
  shown = 6;
  ownLayers = null;
  remember();
  if (needsColors() && info && !info.pictures.includes('colors')) draw(); else { compose(); resultThumb(); }
  refresh();
}

/** @param {number} n */
function showStep(n) {
  shown = n;
  ownLayers = null;
  panel.openGroup(n);
  $(`.step-strip [data-step="${n}"]`).scrollIntoView({ block: 'nearest' }); // chosen by key, it may be scrolled out
  compose();
  refresh();
}

// ==========================================================================
// Section: opening a card
// ==========================================================================

/**
 * Use settings of a file or of a kept drawing. Those from before are one undo away.
 * Flow:
 *   1. What belongs to one picture, its marks and its frame, only counts for the same one.
 *   2. The pens: the same palette, or they become one of their own.
 *   3. Set them, and say so. Whether the drawing may differ is said when it is there (`compute`), as that depends on the models.
 * @param {any} record @param {string} from see `takenText` @param {boolean} own for the open picture
 */
async function takeSettings(record, from, own) {
  // 1. the picture
  const { settings, left } = fromRecord(record.settings, own);
  let added = '';

  // 2. the pens
  if (usesPens(settings)) {
    await askPalettes();
    try {
      ({ id: settings.palette, added } = palettes.fitting(settings.palette, String(record.settings.palette_name || ''), record.settings.pens));
    } catch { settings.palette = ''; } // no valid pens: numbers only
  }

  // 3. the settings
  settings.mark_poor = history.state.mark_poor; // only on the screen
  const changed = !same(settings, history.state);
  history.set(settings, `settings ${from}`, 'restore');
  loaded = record;
  shown = settings.numbers ? 7 : 6;
  ownLayers = null;
  toasts.show(`${takenText({ from, changed, left })}${added ? ` Its pens are here now as the palette ${added}.` : ''}`, 'ok', 8000);
}

/** A picture, settings, or both in one drop. @param {File[]} files */
async function openFiles(files) {
  const { image, attached, unusable } = await sortFiles('lineart', files, card && { name: card.name, sha256: card.sha });
  if (unusable.length) toasts.show(`${unusable[0]} holds no settings of line art.`, 'error', 6000);
  if (image) { forgetItem(); await openFile(image, { attached }); return; }
  if (!attached.length) return;
  await takeSettings(attached[0].record, `from ${attached[0].file}`, attached[0].match === 'sha256');
  await draw();
}

/** @param {File} file @param {Partial<import('../ui/handover.js').Arrived>} [more] settings that came with it, or the drawing that they made */
async function openFile(file, { card: kept, attached = [], taken } = {}) {
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
  } catch {
    toasts.show(`Could not read ${file.name} as an image`, 'error');
    return;
  }
  const sha = await sha256(await file.arrayBuffer());
  card = { name: file.name, file, bitmap, sha };
  info = null; // of the card before: must not be shown or saved as this one
  pictures = new Map();
  legend = null;
  serial++;
  working = false;
  history.reset({ ...history.state, window: keptWindow(history.state), marks: DEFAULTS.marks });
  stage.reset();
  startedFrom = kept?.id;
  loaded = null;
  const mine = card, fresh = attached.find((a) => !a.used), { record, kind } = kept?.made || {};
  if (record) {
    await takeSettings(record, `of ${kept?.name}`, true);
    if (kind === 'colors') view = 'colors';
  } else if (fresh) { await takeSettings(fresh.record, `from ${fresh.file || 'the JSON file'}`, fresh.match === 'sha256'); taken?.(); }
  if (card !== mine) return; // another one was opened meanwhile
  const first = history.state.numbers ? 7 : 6; // what is ticked is also shown
  if (shown !== first) { shown = first; ownLayers = null; }
  clearThumbs();
  compose();
  refresh();
  await draw();
}

// ==========================================================================
// Section: drawing
// ==========================================================================

let timer = 0;
/** @type {Promise<any> | null} */ let ensuring = null;

const needsColors = () => shown === 4 || (shown === 6 && view === 'colors') || byNumbers() || !!(ownLayers && ownLayers.flat);

/** Compute the drawing with the current settings. @param {number} [delay] ms, while a slider moves @returns {Promise<void>} */
function draw(delay = 0) {
  refresh();
  if (!card) return Promise.resolve();
  clearTimeout(timer);
  return new Promise((resolve) => { timer = window.setTimeout(() => { compute().then(resolve); }, delay); });
}

/**
 * Flow:
 *   1. Make the place to compute ready (asks once; without an answer the start button stays).
 *   2. Compute, and stop if a newer call replaced this one.
 *   3. Show the result.
 *   4. The pictures of all steps for the strip, with the flat colours if they were not needed before.
 *      Colour by numbers comes last, with its legend, and only if it is switched on: it takes a few seconds.
 */
async function compute() {
  const mine = ++serial, c = /** @type {Card} */ (card);
  const outdated = () => mine !== serial;
  working = true;
  phase = '';
  refresh();
  try {
    // 1. One question at a time, however many settings change meanwhile.
    if (!ensuring) ensuring = engine.ensure().finally(() => { ensuring = null; });
    if (!(await ensuring) || outdated()) return;

    // 2. The drawing.
    if (usesPens(history.state)) await askPalettes();
    if (outdated()) return;
    const options = toOptions(history.state, palettes.pens(history.state.palette));
    let next = await engine.run(c, options, needsColors());
    if (outdated() || next.superseded) return;
    if (next.error) throw new Error(next.error);
    info = next;
    drawn = options;
    pictures = new Map();
    remember();
    const warning = loaded && warningText(loaded, info.maker, 'drawing', loaded.sha256 === c.sha);
    loaded = null;
    if (warning) toasts.show(warning, 'info', 12000);

    // 3. The picture.
    await compose();
    if (outdated()) return;

    // 4. The strip.
    if (!info.pictures.includes('colors')) {
      phase = 'Colours…';
      refresh();
      next = await engine.run(c, options, true);
      if (outdated() || next.superseded) return;
      if (!next.error) info = next;
    }
    for (const s of STEPS) {
      if (s.n === 7 && history.state.numbers) { phase = 'Numbers…'; refresh(); }
      if (s.n === 6) { await resultThumb(); if (outdated()) return; continue; }
      const image = info.pictures.includes(s.thumb) && (s.n !== 7 || history.state.numbers) ? await picture(s.thumb) : null;
      if (outdated()) return;
      thumb(s.n, image);
    }
    const found = history.state.numbers ? await engine.legend(c, options) : null;
    if (outdated()) return;
    legend = found;
  } catch (err) {
    if (outdated()) return;
    info = null; // no result for these settings
    toasts.show(`No drawing: ${/** @type {Error} */ (err).message}`, 'error', 9000);
    compose();
  } finally {
    if (!outdated()) { working = false; phase = ''; refresh(); }
  }
}

/** A picture of the last drawing. @param {string} name @returns {Promise<ImageBitmap>} */
async function picture(name) {
  const have = pictures.get(name);
  if (have) return have;
  const into = pictures;
  const image = await engine.picture(/** @type {Card} */ (card), drawn, name);
  into.set(name, image);
  return image;
}

/** The layers of the shown step, with their opacity. @returns {Record<string, number>} */
function currentLayers() {
  if (ownLayers) return ownLayers;
  if (shown >= 6) return view === 'colors' ? { flat: 1, result: 1 } : { ...(below ? { art: below } : {}), result: 1 };
  return /** @type {Record<string, number>[]} */ ([{ art: 1 }, { filled: 1 }, { filled: 1, subject: 1 }, { flat: 1 }, { lines: 1 }])[shown - 1];
}

let composing = 0;
let fetching = false; // pictures for the stage; colour by numbers takes a few seconds
/** Put the pictures of the shown step on the stage; the old ones stay until the new ones are there. */
async function compose() {
  const mine = ++composing;
  if (fetching) { fetching = false; refresh(); } // an earlier call was overtaken: it no longer resets this itself
  if (!card) return;
  const marks = history.state.marks;
  const whole = { layers: [{ image: card.bitmap, opacity: 1 }], box: WHOLE };
  if (!info) { stage.show({ panes: [whole], frame: null, marks }); return; }
  const by = ownLayers ? '' : byNumbers() ? 'numbers' : shown >= 6 ? view : '';
  if (!ownLayers && shown === 1) { stage.show({ panes: [whole], frame: history.state.window ? info.art_window : null, marks }); return; }

  const ORDER = ['art', 'filled', 'flat', 'subject', 'edges', 'drawing', 'ink', 'borders', 'planes', 'lines', 'result', 'colors', 'numbers', 'poor'];
  const wanted = by === 'colors' ? { colors: 1 } : by === 'numbers' ? { numbers: 1, ...(history.state.mark_poor ? { poor: 1 } : {}) } : currentLayers();
  const names = ORDER.filter((n) => /** @type {Record<string, number>} */ (wanted)[n] > 0 && info.pictures.includes(n));
  try {
    fetching = names.some((n) => !pictures.has(n));
    refresh();
    const images = await Promise.all(names.map(picture));
    const art = by === 'side' ? await picture('art') : null;
    if (mine !== composing || !info) return;
    const layers = images.map((image, i) => ({ image, opacity: /** @type {Record<string, number>} */ (wanted)[names[i]] }));
    if (!layers.length) return; // flat colours that are still to come
    const panes = [{ layers, box: info.window, ratio: info.size[1] / info.size[0] }];
    if (art) panes.unshift({ layers: [{ image: art, opacity: 1 }], box: info.window, ratio: info.size[1] / info.size[0] });
    stage.show({ panes, frame: null, marks });
  } catch (err) {
    if (mine === composing) toasts.show(`Could not show the picture: ${/** @type {Error} */ (err).message}`, 'error');
  } finally {
    if (mine === composing) { fetching = false; refresh(); }
  }
}

/** @param {number} n @param {ImageBitmap | null} image */
function thumb(n, image) {
  for (const cv of /** @type {NodeListOf<HTMLCanvasElement>} */ (document.querySelectorAll(`[data-thumb="${n}"]`))) {
    const w = 200, h = image ? Math.round(w * image.height / image.width) : w;
    cv.width = w; cv.height = h;
    const ctx = /** @type {CanvasRenderingContext2D} */ (cv.getContext('2d'));
    ctx.imageSmoothingQuality = 'high';
    if (!image) continue;
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, w, h);
    const filled = pictures.get('filled');
    if (n === 3 && filled) ctx.drawImage(filled, 0, 0, w, h); // the subject is a shade over it
    ctx.drawImage(image, 0, 0, w, h);
  }
}
/** The strip's picture of the result, with its colours if the view has them. */
async function resultThumb() {
  const name = view === 'colors' ? 'colors' : 'result', of = info;
  if (!of || !of.pictures.includes(name)) return;
  try {
    const image = await picture(name);
    if (of.pictures === info?.pictures && name === (view === 'colors' ? 'colors' : 'result')) thumb(6, image);
  } catch { /* the stage shows the same picture and reports it */ }
}
const clearThumbs = () => STEPS.forEach((s) => thumb(s.n, null));

// ==========================================================================
// Section: saving
// ==========================================================================

/** What Save: Settings writes, and what is kept with the drawing. @param {Card} c */
function savedRecord(c) {
  const p = palettes.get(history.state.palette);
  return settingsRecord('lineart', { name: c.name, sha256: c.sha, size: [c.bitmap.width, c.bitmap.height] },
    toRecord(history.state, p && { name: p.name, colors: palettes.pens(p.id) }), info.maker);
}

/** @param {string} what e.g. "colors.svg" */
async function save(what) {
  if (!card || !info || working) { toasts.show(card ? 'Wait until the drawing is finished.' : 'Open a card first.'); return; }
  if (what === 'settings') {
    const to = `${stem(card.name)}-lineart.json`;
    downloadJSON(savedRecord(card), to);
    toasts.show(`Saved ${to}`, 'ok');
    return;
  }
  const [name, kind] = what.split('.');
  if (name === 'numbers' && !history.state.numbers) { showStep(7); toasts.show('Switch on Colour by numbers first (step 7).'); return; }
  const file = `${stem(card.name)}-${FILE_PART[name]}.${kind}`;
  try {
    const blob = kind === 'svg' ? await engine.svg(card, drawn, name, DPI) : await png(await picture(name));
    downloadBlob(blob, file);
    toasts.show(`Saved ${file}`, 'ok');
  } catch (err) {
    toasts.show(`Could not save ${file}: ${/** @type {Error} */ (err).message}`, 'error', 9000);
  }
}

/** On white paper, with the print resolution. @param {ImageBitmap} image @returns {Promise<Blob>} */
async function png(image) {
  const c = Object.assign(document.createElement('canvas'), { width: image.width, height: image.height });
  const ctx = /** @type {CanvasRenderingContext2D} */ (c.getContext('2d'));
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, c.width, c.height);
  ctx.drawImage(image, 0, 0);
  return canvasPNG(c, DPI);
}

/** For Continue in: the drawing as it is shown. @returns {import('../ui/handover.js').Shown | null} */
function handOn() {
  if (!card || !info || working) return null;
  const kind = byNumbers() ? 'numbers' : shown === 6 && view === 'colors' ? 'colors' : 'result', { file, name } = card;
  return {
    what: { result: 'The drawing', colors: 'The drawing on its colours', numbers: 'Colour by numbers' }[kind], noun: 'drawing', source: file, from: startedFrom,
    made: { record: savedRecord(card), kind, key: JSON.stringify(drawn), label: { result: 'line art', colors: 'colours', numbers: 'by numbers' }[kind] },
    file: async () => new File([await png(await picture(kind))], `${stem(name)}-${FILE_PART[kind]}.png`, { type: 'image/png' }),
  };
}

// ==========================================================================
// Section: the page around the picture
// ==========================================================================

/** The entries of the status ▾. */
function engineItems() {
  const s = engineState, both = s.status !== 'static' && engine.browserAvailable;
  return [
    ...(s.status !== 'static' ? [{ value: 'check', label: 'Check the backend', text: 'Ask the Python backend again' }] : []),
    ...(both ? [{ value: 'auto', label: 'Draw on the backend', text: 'Faster, with its own models', mod: engine.preference === 'browser' ? '' : 'selected' },
      { value: 'browser', label: 'Draw in this browser', text: 'The same code, also without the backend', mod: engine.preference === 'browser' ? 'selected' : '' }] : []),
    s.source === 'browser' ? { value: 'models', label: 'Optional models…', text: 'Download, switch off or remove models of this browser' }
      : { value: 'models', label: 'Optional models…', text: s.source ? 'Only for drawing in this browser; the backend has its own' : 'This copy cannot draw in the browser', mod: 'disabled' },
  ];
}

/** @param {string} v */
function onEngineMenu(v) {
  if (v === 'check') engine.check();
  if (v === 'auto' || v === 'browser') engine.setSource(v);
  if (v === 'models') engine.openModels();
}

let queued = false;
/** Bring all controls up to date in the next frame. */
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
  undoButton.update(history.pastLabels);
  redoButton.update(history.futureLabels);
  const eye = $('[data-action="marks-toggle"]');
  eye.disabled = !card;
  eye.classList.toggle('toolbar__button--active', !marksShown);
  eye.setAttribute('aria-pressed', String(!marksShown));
  eye.title = `${marksShown ? 'Hide' : 'Show'} the marks on the picture (H)`;
  $('[data-role="marks"]').hidden = !marksShown;
  viewCombo.set(view);
  clickCombo.set(clicks);
  $('[data-role="marks"]').classList.toggle('lineart-stage__marks--off', clicks === 'off' || stage.measuring.on);
  for (const c of [viewCombo, clickCombo]) c.setDisabled(!card);
  saveCombo.setDisabled(!info || working);
  continueIn.setDisabled(!info || working);

  // where it is computed
  const s = engineState, browser = s.source === 'browser', loading = browser && s.browser === 'loading';
  chip.update({
    status: s.status, browser, text: browser ? 'in browser' : STATUS_TEXT[s.status] || s.status,
    title: browser ? `The line art is computed in this browser (${s.browser === 'ready' ? 'loaded' : loading ? 'loading' : 'loads on first use'}).`
      : s.source ? `The line art is computed by the Python backend: ${s.status}. Click to check now.` : 'This copy cannot compute line art.',
  });
  const partly = loading && s.progress > 0 && s.progress < 1;
  updateBusyRing($('[data-role="ring"]'), { busy: working || fetching, pct: partly ? Math.round(100 * s.progress) : null });

  // stage
  $('[data-role="empty"]').hidden = !!card;
  $('[data-action="start"]').hidden = !card || !!info || working;
  const busy = $('[data-role="busy"]');
  busy.hidden = !working && !fetching;
  busy.textContent = loading ? (s.progress < 1 ? `Loading: ${Math.round(100 * s.progress)} %` : 'Starting…') : phase || 'Drawing…';

  // steps
  $('[data-role="strip"]').classList.toggle('step-strip--folded', !strip);
  $('[data-action="strip"]').setAttribute('aria-expanded', String(strip));
  $('[data-action="strip"]').title = strip ? 'Hide the pictures of the steps' : 'Show the pictures of the steps';
  for (const b of /** @type {NodeListOf<HTMLButtonElement>} */ (document.querySelectorAll('.step-strip__step'))) {
    b.disabled = !info;
    const on = !ownLayers && Number(b.dataset.step) === shown;
    b.classList.toggle('step-strip__step--off', b.dataset.step === '7' && !history.state.numbers);
    b.classList.toggle('step-strip__step--on', on);
    b.setAttribute('aria-pressed', String(on));
  }

  panel.update({ settings: history.state, below, info, layers: currentLayers(), canModels: true,
    palettes: palettes.all, pens: palettes.pens(history.state.palette).length, legend });
  stage.measuring.update();
  statusBar.update(stage.measuring.hints || (!card ? [[{ text: 'Open, drop or paste a flat card image' }], [{ kbd: 'Ctrl' }, { text: '+' }, { kbd: 'O' }]]
    : [[{ text: !ownLayers && shown === 1 && history.state.window ? 'Drag the frame to change the part that is drawn'
      : clicks === 'off' ? 'Click: off' : `Click: ${clicks === 'subject' ? 'add an object to the subject' : clicks === 'background' ? 'put an object into the background' : 'remove an object'}` }],
    [{ text: 'drag: move' }], [{ text: 'wheel: zoom' }], [{ kbd: '1' }, { text: ' to ' }, { kbd: '7' }, { text: ' steps' }], [{ kbd: 'V' }, { text: ' view' }], [{ kbd: 'M' }, { text: ' measure' }]]));
  hints.update();
}

/** The name of a menu entry with its icon. @param {string} menu @param {string} value @param {string} label */
const entry = (menu, value, label) => `<span class="help__entry">${menuIcon(menu, value)}<i>${label}</i></span>`;
const HELP = `<div class="help"><div class="help__column">
  <p class="help__intro">Turns a flat card into a drawing to print and colour in. It draws what the card shows; it does not complete what the text or the frame covers.</p>
  <h3 class="help__heading">In short</h3><ul class="help__list help__list--plain">
  <li>Start with a preset and the sliders at the top. The steps below them are for more control.</li>
  <li>A click on a step's picture shows that step and opens its settings. Changing a setting shows its own step if the shown one does not depend on it.</li>
  <li>Click: ${entry('click', 'subject', 'Subject')} adds an object to the subject, ${entry('click', 'background', 'Background')} takes it out, ${entry('click', 'remove', 'Remove')} deletes it from the picture. A click on a mark removes the mark. ${entry('click', 'off', 'Off')} switches all of this off. The eye hides the marks on the picture; they still count, and the next one you add shows them again.</li>
  <li>View: ${entry('view', 'result', 'Result')} is the drawing, ${entry('view', 'side', 'Side by side')} has the art beside it, ${entry('view', 'colors', 'Colours and lines')} puts it on the flat colours. <i>Join colours within the lines</i> (step 6) makes larger, flatter areas there and in <i>Colour by numbers</i>.</li>
  <li>The full card is drawn. To draw only a part, choose the art window or a frame of your own in step 1 and drag its sides.</li>
  <li><i>Colour by numbers</i> (step 7) makes a page with a number in every area and a legend. The number of a very small area is beside it, with a line to it.
    With a palette of pens the legend says which pen to take; <i>?</i> and stripes mark colours that no pen comes close to.
    <i>Colour it in</i> shows how the finished page will look, and without <i>Show the numbers</i> the legend is a plain palette. What is saved looks the same, but without the stripes.</li>
  <li><i>Save: Settings</i> writes them as JSON, with the marks, the frame and the pens. Open or drop that file here to use them again; for another card without marks and frame. In the library every drawing keeps its settings: open it in line art to get its card with them.</li>
    ${CONTINUE_HELP}</ul></div>
  <div class="help__column">${measureHelp(' of the opened card (also when the drawing is larger, and in both pictures of <i>Side by side</i>), and how far from the edge of the card.')}
  <h3 class="help__heading">Mouse and keys</h3><ul class="help__list help__list--plain">
  <li>Click marks an object · drag or two fingers move · wheel or pinch zooms · <kbd>F</kbd> fits</li>
  <li><kbd>1</kbd> to <kbd>7</kbd> steps · <kbd>H</kbd> hide the marks · <kbd>V</kbd> view · <kbd>K</kbd> what a click does · <kbd>P</kbd> side panel</li>
  <li><kbd>Ctrl</kbd>+<kbd>O</kbd> open · <kbd>Ctrl</kbd>+<kbd>S</kbd> save · <kbd>I</kbd> continue in · <kbd>Ctrl</kbd>+<kbd>Z</kbd> / <kbd>Ctrl</kbd>+<kbd>Y</kbd> undo / redo</li>
  <li>A tap on <kbd>Alt</kbd> shows the keys on the buttons</li></ul></div></div>`;

/** @type {any} */ let about = null;
/** @type {Record<string, () => void>} */
const ACTIONS = {
  open: () => $('[data-role="file"]').click(),
  undo: () => step('undo'),
  redo: () => step('redo'),
  start: () => { draw(); },
  'marks-toggle': () => { marksShown = !marksShown; remember(); refresh(); },
  strip: () => { strip = !strip; remember(); refresh(); },
  help: () => { dialog.info('Line art', HELP); },
  about: () => { openAbout(about); },
};
document.addEventListener('click', (e) => {
  const el = /** @type {HTMLElement} */ (e.target);
  const action = /** @type {HTMLElement | null} */ (el.closest('[data-action]')), at = /** @type {HTMLElement | null} */ (el.closest('.step-strip__step'));
  if (action && ACTIONS[action.dataset.action || '']) ACTIONS[action.dataset.action || '']();
  if (at) showStep(Number(at.dataset.step));
});
$('[data-role="settings"]').addEventListener('toggle', remember, true);

acceptFiles($('[data-role="stage"]'), $('[data-role="file"]'), (files) => { void openFiles(files); });
$('[data-role="palette-file"]').addEventListener('change', (/** @type {Event} */ e) => {
  const input = /** @type {HTMLInputElement} */ (e.target);
  if (input.files?.[0]) loadPalette(input.files[0]);
  input.value = '';
});

addEventListener('keydown', (e) => {
  const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (document.querySelector('dialog[open]')) return;
  const inSlider = e.target instanceof HTMLInputElement && e.target.type !== 'text'; // sliders and boxes use no letters
  if (keysTaken(e.target) && !inSlider && !mod) return;
  if (mod && (k === 'z' || k === 'y')) { e.preventDefault(); step(k === 'y' || e.shiftKey ? 'redo' : 'undo'); return; }
  if (stage.measuring.onKey(e)) return;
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
void openItem('lineart', { open: openFile, toasts });
refresh();

/** For the end-to-end test and the console. */
/** @type {any} */ (globalThis).CS = { lineart: { openFile, engine, stage, measuring: stage.measuring, engineMenu: chip.popup, get info() { return info; }, get working() { return working || fetching; }, get settings() { return history.state; },
  get shown() { return shown; }, get view() { return view; }, get marksShown() { return marksShown; }, get legend() { return legend; }, palettes, get pictures() { return [...pictures.keys()]; } } };
