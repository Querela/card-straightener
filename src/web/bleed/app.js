// @ts-check
/* Print bleed page (bleed.html): open a flat card, tune the bleed, compare the methods, save it. The
 * algorithms are in lib/bleed.js; settings.js has the settings, panel.js the side panel.
 */
import {
  acceptFiles, anyPopupOpen, createAppSwitcher, createCheckButton, createComboButton, createDialog, createHistoryButton, createSidePanel, createStatusBar, createToasts, updateBusyLabel,
} from '../ui/components.js';
import { menuIcon, settingIcon } from '../ui/icons.js';
import { cardView, createMeasuring, measureHelp, MEASURE_KEYS } from '../ui/measure.js';
import { createPresets, presetsHelp } from '../ui/presets.js';
import { createPanZoom } from '../ui/stage.js';
import { CONTINUE_HELP, createContinueIn, forgetItem, idOf, openItem, sortFiles } from '../ui/handover.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { addBleed, CARD_W_MM, cardDpi, formatPad, MM_PER_INCH, parseLengths } from '../lib/bleed.js';
import { createHistory, same } from '../lib/history.js';
import { buttonForKey, createKeyHints, keysTaken } from '../lib/keyhints.js';
import { maker } from '../lib/maker.js';
import { boxOffset } from '../lib/measure.js';
import { settingsRecord, takenText, warningText } from '../lib/settings-record.js';
import { offerUpdates } from '../lib/update.js';
import { canvasPNG, CORNER_RADIUS_RATIO, downloadBlob, downloadJSON, stem } from '../lib/warp.js';
import './icons.js'; // registers them
import { createPanel } from './panel.js';
import {
  bleedSpec, chosenDpi, defaultFor, FIELDS, fromStored, GUIDES, guidesFromStored, methodName, METHODS, PRESETS, toOptions, toRecord, toStored, valueText, withChange, withPreset,
} from './settings.js';
import { BUILT_IN, cleanParts, PRESET_DEFAULTS, SETTING_FIELDS, TOGETHER, VIEW_FIELDS } from './presets.js';
// The modules as namespaces, only for the window.CS hook at the end.
import * as bleed from '../lib/bleed.js';
import * as warp from '../lib/warp.js';

const KEY = 'card-bleed-settings';
const VIEWS = [
  { value: 'single', label: 'Result', title: 'The card with the chosen method' },
  { value: 'compare', label: 'Compare methods', title: 'All methods side by side; click one to use it' },
];
const GUIDE_ENTRIES = [
  { value: 'cut', label: 'Cut line', title: 'Where the card is cut, with its rounded corners' },
  { value: 'safe', label: 'Safe area', title: 'Keep text inside, in case the cut is off' },
];
const SAVES = [
  { value: 'png', label: 'PNG', title: 'The card with its bleed; the file records the dpi' },
  { value: 'settings', label: 'Settings', title: 'These settings as JSON. Open or drop the file here to use them again, also for another card' },
];
/** The tiles of the compare view: label, method, colour mode. */
const VARIANTS = /** @type {[string, string, string | null][]} */ ([
  ['Automatic', 'auto', null], ['Replicate', 'replicate', null], ['Mirror', 'mirror', null],
  ['Colour, following the edge', 'color', 'along'], ['Colour, one per side', 'color', 'sides'],
  ['Smear', 'smear', null], ['Inpaint', 'inpaint', null],
]);
/** @type {import('../lib/keyhints.js').ButtonKey[]} */
const KEYS = [
  { button: '[data-action="open"]', key: 'Ctrl+O', press: 'o' },
  { button: '[data-history="undo"]', key: 'Ctrl+Z', joined: { button: '[data-history="redo"]', key: 'Ctrl+Z / Y' } },
  { button: '[data-history="redo"]', key: 'Ctrl+Y' },
  { button: '[data-combo="view"]', key: 'V', press: 'v' },
  { button: '[data-combo="guides"]', key: 'L', press: 'l' },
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

/** @typedef {{width: number, pixels: ImageData}} Card */
/** @type {{name: string, file: File, sha256: string, pixels: ImageData, bitmap: ImageBitmap} | null} */
let source = null;
/** @type {string | undefined} the kept version whose settings were loaded, or that was made last */ let startedFrom;
/** @type {Card | null} the source at the chosen resolution */
let card = null;
/** @type {ReturnType<typeof addBleed> | null} */
let result = null;
let resultOf = ''; // the options that it was made with
let tookMs = 0;
let problem = ''; // why there is no result for these settings
const outCanvas = document.createElement('canvas'); // the result, for drawing and saving
let view = 'single';
let guides = [...GUIDES];
let guidesBefore = [...GUIDES]; // what the button brings back
let busy = false;
let generation = 0; // of the computation asked for last
let done = 0; // the generation that is finished
let timer = 0;

/** @type {any} */ let stored = {};
try { stored = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch { /* defaults */ }
const history = createHistory(fromStored(stored));
guides = guidesFromStored(stored.guides);
if (guides.length) guidesBefore = guides;

function remember() {
  try { localStorage.setItem(KEY, JSON.stringify({ ...toStored(history.state), guides })); } catch { /* private mode */ }
}

/** Resolution and width of the card with these settings, for the units. */
function measure() {
  if (!source) return undefined;
  const dpi = chosenDpi(history.state);
  return dpi ? { dpi, width: Math.round(dpi * CARD_W_MM / MM_PER_INCH) } : { dpi: cardDpi(source.bitmap.width), width: source.bitmap.width };
}

// ==========================================================================
// Section: components
// ==========================================================================

const toasts = createToasts($('[data-role="toasts"]'));
const dialog = createDialog($('[data-role="dialog"]'));
const statusBar = createStatusBar($('[data-role="status"]'));
/** The card is measured, not the file: its corner is at 0, and the bleed around it is negative. */
const measuring = createMeasuring($('[data-role="measure"]'), $('[data-action="measure-panel-toggle"]'), {
  ready: () => !!source && view === 'single',
  subject() {
    if (!source || !result) return null;
    const [t, r, b, l] = result.pad, w = result.image.width - l - r, h = result.image.height - t - b;
    return { name: source.name, width: w, offset: (p) => boxOffset(p, [-0.5, -0.5, w - 0.5, h - 0.5], 'cut line', CORNER_RADIUS_RATIO * w) };
  },
  sheets({ scale, left, top }) {
    if (!result) return [];
    const [t, , , l] = result.pad, { width, height } = result.image;
    return [{ view: cardView(left + l * scale, top + t * scale, scale), area: [-l - 0.5, -t - 0.5, width - l - 0.5, height - t - 0.5] }];
  },
  marks: (ctx, { scale, left, top }) => { if (result) drawGuides(ctx, result, scale, left, top); },
  texts: { readout: 'Pixel of the result under the pointer, counted from the corner of the card, and its distance to the cut line, + = into the bleed', off: 'clicks set points on the card' },
  draw: () => stage.draw(), onChange: () => refresh(), toast: (text, kind) => toasts.show(text, kind),
});
const stage = createPanZoom($('[data-role="stage"]'), $('[data-role="canvas"]'), measuring.wrap({
  get: () => (view === 'single' && result ? { key: result, w: result.image.width, h: result.image.height, pixel: 1 } : null),
  paint(ctx, { scale, left, top }) {
    ctx.imageSmoothingEnabled = scale < 1; // enlarged, the pixels are shown as they are
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(outCanvas, left, top, outCanvas.width * scale, outCanvas.height * scale);
  },
  over(ctx, { scale, left, top }) { if (view === 'single' && result) drawGuides(ctx, result, scale, left, top); },
  ignoreClick: anyPopupOpen,
}));
const panel = createPanel($('[data-role="settings"]'), {
  onSetting: change,
  onReset: (name) => change(name, defaultFor(history.state, name, measure()), true),
  onPreset(i) { history.set(withPreset(history.state, PRESETS[i]), `preset ${PRESETS[i].label}`, 'preset'); schedule(); },
});
createSidePanel($('[data-role="side"]'), () => {}).show('settings');
// The settings are kept for the next visit, and the card is unchanged on the disk: leaving loses nothing.
createAppSwitcher($('[data-role="apps"]'), 'bleed');
const continueIn = createContinueIn($('[data-combo="continue"]'), 'bleed', { shown, toasts, onKept: (id) => { startedFrom = id; } });
const saveCombo = createComboButton($('[data-combo="save"]'), { label: 'Save', options: SAVES, split: true, key: 'Ctrl+S', more: 'the settings', onSelect: (v) => { if (v === 'settings') saveSettings(); else void save(); } });
const viewCombo = createComboButton($('[data-combo="view"]'), { label: 'View', options: VIEWS, key: 'V', onSelect: setView });
const guidesCheck = createCheckButton($('[data-combo="guides"]'), {
  label: 'Guides', title: 'Lines on the picture, not in the file: switch them all off or on (L)', options: GUIDE_ENTRIES, showValue: true,
  isChecked: (v) => guides.includes(v),
  onMain: () => setGuides(guides.length ? [] : guidesBefore),
  onToggle: (v) => setGuides(GUIDES.filter((g) => guides.includes(g) !== (g === v))),
});
const drawnSteps = (/** @type {{label: string, icon: string}[]} */ steps) => steps.map(({ label, icon }) => ({ label, icon: menuIcon('steps', icon) }));
const undoButton = createHistoryButton($('[data-history="undo"]'), () => drawnSteps(history.pastSteps), (v) => step('undo', v));
const redoButton = createHistoryButton($('[data-history="redo"]'), () => drawnSteps(history.futureSteps), (v) => step('redo', v));
const presets = createPresets($('[data-action="presets"]'), {
  app: 'bleed', name: 'Print bleed', dialog, toasts, inHistory: true, fields: SETTING_FIELDS, viewFields: VIEW_FIELDS, together: TOGETHER, defaults: PRESET_DEFAULTS, builtIn: BUILT_IN,
  current: () => ({ settings: toRecord(history.state), view: { view, guides: [...guides] } }), clean: cleanParts, apply: applyPreset, maker: () => maker('bleed'), shown: 'View and guides',
});

// ==========================================================================
// Section: changing the settings
// ==========================================================================

/** @param {string} name @param {any} value @param {boolean} done */
function change(name, value, done) {
  const label = name === 'method' ? 'fill' : (FIELDS.find((f) => f.name === name)?.label || name).toLowerCase();
  history.set(withChange(history.state, name, value, measure()), `${label}: ${valueText(name, value, history.state.unit)}`, settingIcon(name === 'method' ? 'select' : FIELDS.find((f) => f.name === name)?.kind, value), name);
  if (done) history.close();
  schedule(done ? 0 : 300);
}

/** Settings and view of a preset. @param {import('../lib/presets.js').Parts} parts @param {string} label of the step @param {import('../lib/presets.js').Preset | null} preset */
function applyPreset({ settings, view: look }, label, preset) {
  if (settings && !same(fromStored(settings), history.state)) history.set(fromStored(settings), label, 'preset');
  if (look) { view = look.view; setGuides(look.guides); }
  schedule();
  return settings && preset?.maker ? warningText({ app: 'bleed', maker: preset.maker }, maker('bleed'), 'bleed', false) : '';
}

/** @param {'undo' | 'redo'} which @param {string} [steps] a number, or "all" */
function step(which, steps = '1') {
  history[which](steps === 'all' ? Infinity : Number(steps));
  schedule();
}

/** @param {string} v */
function setView(v) {
  view = v;
  schedule();
}

/** @param {string[]} next */
function setGuides(next) {
  guides = next;
  if (next.length) guidesBefore = next;
  remember();
  refresh();
  stage.draw();
  if (view === 'compare') schedule(); // the tiles have them too
}

// ==========================================================================
// Section: opening a card
// ==========================================================================

/**
 * Use settings of a file or of a kept result. Those from before are one undo away. @param {import('../lib/library.js').Attachment['record']} record @param {string} from see `takenText`
 */
function takeSettings(record, from) {
  const next = fromStored(record.settings), changed = !same(next, history.state);
  history.set(next, `settings ${from}`, 'restore');
  toasts.show(takenText({ from, changed }), 'ok', 6000);
  const warning = warningText(record, maker('bleed'), 'bleed');
  if (warning) toasts.show(warning, 'info', 12000);
}

/** A picture, settings, or both in one drop. @param {File[]} files */
async function openFiles(files) {
  const others = await presets.takeFiles(files);
  if (!others.length) return;
  const { image, attached, unusable } = await sortFiles('bleed', others, source);
  if (unusable.length) toasts.show(`${unusable[0]} holds no settings of print bleed.`, 'error', 6000);
  if (image) { forgetItem(); await openFile(image, { attached }); return; }
  if (!attached.length) return;
  takeSettings(attached[0].record, `from ${attached[0].file}`);
  schedule();
}

/** @param {File} file @param {Partial<import('../ui/handover.js').Arrived>} [more] settings that came with it, or the result that they made */
async function openFile(file, { card: kept, attached = [], taken } = {}) {
  let bitmap, sha;
  try {
    [bitmap, sha] = await Promise.all([createImageBitmap(file, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' }), idOf(file)]);
  } catch {
    toasts.show(`Could not read ${file.name} as an image`, 'error');
    return;
  }
  source = { name: file.name, file, sha256: sha, bitmap, pixels: toPixels(bitmap, bitmap.width, bitmap.height) };
  card = null;
  result = null; // of the card before: must not be shown or saved as this one
  problem = '';
  measuring.reset();
  stage.reset();
  stage.draw();
  startedFrom = kept?.id;
  const fresh = attached.find((a) => !a.used);
  if (kept) takeSettings(kept.made?.record, `of ${kept.name}`);
  else if (fresh) { takeSettings(fresh.record, `from ${fresh.file || 'the JSON file'}`); taken?.(); }
  schedule();
}

/** @param {CanvasImageSource} img @param {number} w @param {number} h */
function toPixels(img, w, h) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const ctx = /** @type {CanvasRenderingContext2D} */ (c.getContext('2d', { willReadFrequently: true }));
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(img, 0, 0, w, h);
  return ctx.getImageData(0, 0, w, h);
}

/** The card at the chosen resolution (kept until it changes). @returns {Card | null} */
function currentCard() {
  const m = measure();
  if (!source || !m) return null;
  if (!card || card.width !== m.width) {
    card = { width: m.width, pixels: m.width === source.bitmap.width ? source.pixels
      : toPixels(source.bitmap, m.width, Math.round(source.bitmap.height * m.width / source.bitmap.width)) };
  }
  return card;
}

// ==========================================================================
// Section: computing
// ==========================================================================

/** Bring the page up to date after a change. @param {number} [delay] ms, while a number is typed */
function schedule(delay = 0) {
  generation++; // what is computed now is for the old settings
  remember();
  refresh();
  clearTimeout(timer);
  timer = window.setTimeout(() => { void run(); }, delay);
}

const nextFrame = () => new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));

async function run() {
  const mine = generation, c = currentCard();
  if (!c) { done = mine; return; }
  if (view === 'compare') {
    busy = false;
    await runCompare(c, mine);
    return;
  }
  $('[data-role="compare"]').hidden = true;
  busy = true;
  refresh();
  await nextFrame(); // shows that it is busy
  if (mine !== generation) return; // the newer run ends it
  compute(c);
  busy = false;
  done = mine;
  refresh();
}

/** The result for the current settings; it is kept until they change. @param {Card} c */
function compute(c) {
  const options = toOptions(history.state), key = JSON.stringify(options), old = result;
  if (result && resultOf === key) { stage.draw(); return; }
  try {
    const t0 = performance.now();
    result = addBleed(c.pixels, options);
    tookMs = performance.now() - t0;
    resultOf = key;
    problem = '';
  } catch (e) {
    result = null; // no output for these settings
    problem = /** @type {Error} */ (e).message;
    stage.draw();
    return;
  }
  outCanvas.width = result.image.width;
  outCanvas.height = result.image.height;
  /** @type {CanvasRenderingContext2D} */ (outCanvas.getContext('2d')).putImageData(/** @type {ImageData} */ (result.image), 0, 0);
  if (!old || stage.fitted) { stage.fit(); return; }
  // Moved by the user: the card stays where it is, with another bleed or resolution around it.
  const width = (/** @type {NonNullable<typeof result>} */ r) => r.image.width - r.pad[1] - r.pad[3];
  const { scale, left, top } = stage.view, next = scale * width(old) / width(result);
  stage.place({ scale: next, left: left + old.pad[3] * scale - result.pad[3] * next, top: top + old.pad[0] * scale - result.pad[0] * next });
}

/** Cut line (the outline of the card with its rounded corners) and safe area (as far inside as the bleed is wide).
 * @param {CanvasRenderingContext2D} ctx @param {NonNullable<typeof result>} r @param {number} s scale @param {number} x @param {number} y of the picture */
function drawGuides(ctx, r, s, x, y) {
  const [t, rt, b, l] = r.pad;
  const w = r.image.width - l - rt, h = r.image.height - t - b;
  const color = (/** @type {string} */ name) => getComputedStyle(document.documentElement).getPropertyValue(name);
  ctx.save();
  ctx.lineWidth = 1.5;
  if (guides.includes('cut')) {
    ctx.strokeStyle = color('--guide-cut');
    ctx.beginPath();
    ctx.roundRect(x + l * s, y + t * s, w * s, h * s, CORNER_RADIUS_RATIO * w * s);
    ctx.stroke();
  }
  if (guides.includes('safe')) {
    ctx.setLineDash([6, 4]);
    ctx.strokeStyle = color('--guide-safe');
    ctx.strokeRect(x + 2 * l * s, y + 2 * t * s, (w - l - rt) * s, (h - t - b) * s);
  }
  ctx.restore();
}

/**
 * Flow:
 *   1. All tiles at once, without a picture, so nothing moves later.
 *   2. The pictures one after the other, until something changes.
 * @param {Card} c @param {number} mine
 */
async function runCompare(c, mine) {
  const now = history.state, box = $('[data-role="compare"]');
  problem = ''; // each tile says its own

  // 1. The tiles.
  const tiles = VARIANTS.map(([label, method, mode]) => {
    const tile = document.createElement('button');
    tile.type = 'button';
    tile.className = 'bleed-compare__tile';
    tile.classList.toggle('bleed-compare__tile--selected', method === now.method && (method !== 'color' || mode === now.color_mode));
    tile.title = `Use ${label.toLowerCase()}`;
    tile.innerHTML = '<span class="bleed-compare__label"></span><canvas class="bleed-compare__canvas"></canvas>';
    /** @type {HTMLElement} */ (tile.firstChild).textContent = `${label} …`;
    tile.addEventListener('click', () => {
      history.set({ ...history.state, method, ...(mode ? { color_mode: mode } : {}) }, `fill: ${label.toLowerCase()}`, settingIcon('select'));
      setView('single');
    });
    return tile;
  });
  box.replaceChildren(...tiles);
  box.hidden = false;
  stage.draw();
  refresh();

  // 2. The pictures.
  for (const [i, [label, method, mode]] of VARIANTS.entries()) {
    await nextFrame();
    if (mine !== generation) return;
    const text = /** @type {HTMLElement} */ (tiles[i].firstChild);
    try {
      const t0 = performance.now();
      const r = addBleed(c.pixels, toOptions({ ...now, method, color_mode: mode ?? now.color_mode }));
      const ms = performance.now() - t0;
      text.textContent = `${label}${method === 'auto' ? `: ${methodName(r.method)}` : ''}${ms > 300 ? ` · ${(ms / 1000).toFixed(1)} s` : ''}`;
      drawThumb(/** @type {HTMLCanvasElement} */ (tiles[i].lastChild), r);
    } catch (e) {
      text.textContent = `${label}: ${/** @type {Error} */ (e).message}`;
    }
  }
  done = mine;
}

/** @param {HTMLCanvasElement} cv @param {NonNullable<typeof result>} r */
function drawThumb(cv, r) {
  const full = Object.assign(document.createElement('canvas'), { width: r.image.width, height: r.image.height });
  /** @type {CanvasRenderingContext2D} */ (full.getContext('2d')).putImageData(/** @type {ImageData} */ (r.image), 0, 0);
  const dpr = window.devicePixelRatio || 1, w = Math.min(300, full.width), s = w / full.width, h = full.height * s;
  cv.style.width = `${w}px`;
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  const ctx = /** @type {CanvasRenderingContext2D} */ (cv.getContext('2d'));
  ctx.imageSmoothingQuality = 'high';
  ctx.scale(dpr, dpr);
  ctx.drawImage(full, 0, 0, w, h);
  drawGuides(ctx, r, s, 0, 0);
}

// ==========================================================================
// Section: saving
// ==========================================================================

/** The card with its bleed as a file with the dpi; null: there is none, which is said. @returns {Promise<File | null>} */
async function output() {
  const c = currentCard();
  if (!source || !c) return null;
  clearTimeout(timer); // the file has the settings of now, also right after a change or in the compare view
  generation++;
  busy = false;
  compute(c);
  refresh();
  if (view === 'compare') schedule();
  if (!result) { toasts.show(`Nothing to save: ${problem}`, 'error'); return null; }
  const name = `${stem(source.name)}-bleed.png`;
  return new File([await canvasPNG(outCanvas, result.dpi)], name, { type: 'image/png' });
}

async function save() {
  try {
    const file = await output();
    if (!file) return;
    downloadBlob(file, file.name);
    toasts.show(`Saved ${file.name}`, 'ok');
  } catch (err) {
    toasts.show(`Could not save: ${/** @type {Error} */ (err).message}`, 'error', 9000);
  }
}

/** @returns {import('../lib/settings-record.js').SettingsRecord | null} what Save: Settings writes, and what is kept with the result */
const savedRecord = () => source && settingsRecord('bleed', { name: source.name, sha256: source.sha256, size: [source.bitmap.width, source.bitmap.height] }, toRecord(history.state), maker('bleed'));

function saveSettings() {
  const record = savedRecord();
  if (!record) return;
  const name = `${stem(record.name)}-bleed.json`;
  downloadJSON(record, name);
  toasts.show(`Saved ${name}`, 'ok');
}

/** For Continue in. @returns {import('../ui/handover.js').Shown | null} */
function shown() {
  const m = measure(), s = history.state;
  if (!source || !m) return null;
  return { what: 'The card with its bleed', noun: 'card', source: source.file, from: startedFrom, file: output,
    made: { record: savedRecord(), key: JSON.stringify(toOptions(s)), label: s.perSide ? 'bleed' : `${s.all ?? 0} ${s.unit} bleed`, about: `${s.perSide ? `${bleedSpec(s)}, ` : ''}${methodName(s.method)}, ${round(m.dpi)} dpi` } };
}

// ==========================================================================
// Section: the page around the picture
// ==========================================================================

const round = (/** @type {number} */ dpi) => dpi.toFixed(dpi % 1 ? 1 : 0);

/** The texts under the settings. */
function notes() {
  const s = history.state, m = measure();
  const original = source ? `Original (${cardDpi(source.bitmap.width).toFixed(0)} dpi)` : 'Original';
  const out = { original, card: m, bleed: '', bleedWrong: false, info: '', size: '' };
  if (!m) return out;
  try {
    out.bleed = problem || `${formatPad(parseLengths(bleedSpec(s), m.dpi, m.width))} at ${round(m.dpi)} dpi`;
    out.bleedWrong = !!problem;
  } catch (e) {
    out.bleed = /** @type {Error} */ (e).message;
    out.bleedWrong = true;
  }
  if (!result || resultOf !== JSON.stringify(toOptions(s))) return out;
  const { width: w, height: h } = result.image, [t, r, b, l] = result.pad, { dpi } = result;
  const mm = (/** @type {number} */ px) => (px / dpi * MM_PER_INCH).toFixed(1);
  out.size = `Card ${w - l - r} × ${h - t - b} px; with bleed ${w} × ${h} px = ${mm(w)} × ${mm(h)} mm at ${round(dpi)} dpi.`;
  out.info = [s.method === 'auto' ? `Automatic chose ${methodName(result.method)}: the border is ${result.method === 'color' ? 'plain' : 'not plain'}.` : '',
    tookMs > 300 ? `Took ${(tookMs / 1000).toFixed(1)} s.` : ''].filter(Boolean).join(' ');
  return out;
}

let queued = false;
/** Bring all controls up to date in the next frame. */
function refresh() {
  if (queued) return;
  queued = true;
  requestAnimationFrame(() => { queued = false; render(); });
}

function render() {
  const file = $('[data-role="file-name"]');
  file.textContent = source ? source.name : '';
  file.title = source ? `${source.name} · ${source.bitmap.width} × ${source.bitmap.height} px` : '';
  undoButton.update(history.pastLabels);
  redoButton.update(history.futureLabels);
  viewCombo.set(view);
  viewCombo.setDisabled(!source);
  guidesCheck.update();
  measuring.update();
  const nothing = !source || !!problem || (!result && view === 'single');
  saveCombo.setDisabled(nothing);
  continueIn.setDisabled(nothing);
  $('[data-role="empty"]').hidden = !!source;
  updateBusyLabel($('[data-role="busy"]'), { busy, text: 'Computing…' });
  panel.update(history.state, notes());
  statusBar.update(!source ? [[{ text: 'Open, drop or paste a flat card image' }], [{ kbd: 'Ctrl' }, { text: '+' }, { kbd: 'O' }]]
    : view === 'compare' ? [[{ text: 'Click a method to use it' }], [{ kbd: 'V' }, { text: ' back to the result' }], [{ kbd: 'L' }, { text: ' guides' }]]
      : measuring.hints || [[{ text: 'drag: move' }], [{ text: 'wheel: zoom' }], [{ kbd: 'F' }, { text: ' fit' }], [{ kbd: 'V' }, { text: ' compare methods' }], [{ kbd: 'L' }, { text: ' guides' }], [{ kbd: 'M' }, { text: ' measure' }]]);
  hints.update();
}

/** The help dialog's content. */
function helpHTML() {
  const entries = (/** @type {string} */ menu, /** @type {{value: string, label: string, title: string}[]} */ list) => list.map((o) =>
    `<li><span class="help__entry">${menuIcon(menu, o.value)}<b>${o.label}</b></span>: ${o.title}</li>`).join('');
  return `<div class="help"><div class="help__column">
    <p class="help__intro">Print shops cut cards from larger sheets, and the cut is never exact. The bleed is extra picture beyond the cut line, so that a cut that is a little off shows card and not white paper. It is made from the card itself.</p>
    <h3 class="help__heading">In short</h3><ul class="help__list help__list--plain">
    <li>Choose the size that your print shop asks for: a preset, or your own number and unit.</li>
    <li>The rounded corners of the card are squared: the cut makes them round again.</li>
    <li>Not sure about the method? <i>View: Compare methods</i> shows all of them; a click on one uses it.</li>
    <li>If a white or dark line remains between card and bleed, raise <i>Ignore edge</i>.</li>
    <li>The guides are only on the screen, not in the file. The file records its dpi, so it prints in the right size.</li>
    <li><i>Save: Settings</i> writes them as JSON. Open or drop that file here to use them again, also for another card. In the library every result keeps its settings: open it in print bleed to get its card with them.</li>
    ${presetsHelp('all settings', '<i>Apply</i> takes everything, its <b class="help__button">▾</b> only the changed settings, so that presets can be combined. ')}
    ${CONTINUE_HELP}</ul>
    <h3 class="help__heading">Guides</h3><ul class="help__list help__list--plain">${entries('guides', GUIDE_ENTRIES)}</ul>
    ${measureHelp(' of the result from the corner of the card (negative in the bleed), and how far from the cut line.')}</div>
    <div class="help__column"><h3 class="help__heading">Fill</h3><ul class="help__list help__list--plain">${entries('fill', METHODS)}</ul>
    <h3 class="help__heading">Mouse and keys</h3><ul class="help__list help__list--plain">
    <li>Drag or two fingers move · wheel or pinch zooms · <kbd>F</kbd> fits · <kbd>+</kbd>/<kbd>-</kbd> zoom</li>
    <li><kbd>V</kbd> compare methods · <kbd>L</kbd> guides · <kbd>R</kbd> presets · <kbd>P</kbd> side panel</li>
    <li><kbd>Ctrl</kbd>+<kbd>O</kbd> open · <kbd>Ctrl</kbd>+<kbd>S</kbd> save · <kbd>I</kbd> continue in · <kbd>Ctrl</kbd>+<kbd>Z</kbd> / <kbd>Ctrl</kbd>+<kbd>Y</kbd> undo / redo</li>
    <li>A tap on <kbd>Alt</kbd> shows the keys on the buttons</li></ul></div></div>`;
}

/** @type {any} */ let about = null;
/** @type {Record<string, () => void>} */
const ACTIONS = {
  open: () => $('[data-role="file"]').click(),
  undo: () => step('undo'),
  redo: () => step('redo'),
  help: () => { void dialog.info('Print bleed', helpHTML()); },
  about: () => { openAbout(about); },
};
document.addEventListener('click', (e) => {
  const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
  if (el) ACTIONS[el.dataset.action || '']?.();
});
acceptFiles($('[data-role="stage"]'), $('[data-role="file"]'), (files) => { void openFiles(files); });

addEventListener('keydown', (e) => {
  const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (document.querySelector('dialog[open]') || (keysTaken(e.target) && !mod)) return;
  if (mod && (k === 'z' || k === 'y')) { e.preventDefault(); step(k === 'y' || e.shiftKey ? 'redo' : 'undo'); return; }
  if (measuring.onKey(e)) return;
  if (e.key === '?') { ACTIONS.help(); return; }
  if (!mod && !e.altKey && (k === '+' || k === '-')) { stage.zoom(k === '+' ? 1.25 : 0.8); return; }
  const button = buttonForKey(e, KEYS);
  if (!button) return;
  e.preventDefault();
  if (!button.disabled) button.click();
});
const hints = createKeyHints(KEYS);

offerUpdates($('[data-role="toasts"]'));
void openItem('bleed', { open: openFile, toasts });
mountAbout($('[data-role="about"]')).then((a) => { about = a; });
refresh();

/** For the end-to-end test and the console. */
/** @type {any} */ (globalThis).CS = { bleed, warp, bleedApp: { openFile, stage, measuring, options: () => toOptions(history.state), get result() { return result; }, 
  get settled() { return done === generation && !queued; },
  get view() { return view; }, get guides() { return guides; }, get settings() { return history.state; } } };
