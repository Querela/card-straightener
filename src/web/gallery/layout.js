// @ts-check
/* The layout that all apps share, as a small working app: a picture gets a border. It is shown in
 * components.html, and is the template of a new app: copy layout.html, layout.css and this file, and leave
 * out the section "numbers". Rules: docs/ui-style-guide.md, Layout.
 */
import {
  acceptFiles, createAppSwitcher, createComboButton, createDialog, createHistoryButton, createSettingHelp, createSidePanel, createStatusBar, createToasts, settingRow,
} from '../ui/components.js';
import { createContinueIn, forgetItem, openItem } from '../ui/handover.js';
import { createPresets } from '../ui/presets.js';
import { createPanZoom } from '../ui/stage.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { createHistory } from '../lib/history.js';
import { buttonForKey, createKeyHints, keysTaken } from '../lib/keyhints.js';
import { maker } from '../lib/maker.js';
import { canvasPNG, downloadBlob, stem } from '../lib/warp.js';

/** The keys of the buttons, for the keyboard and the hints on Alt. @type {import('../lib/keyhints.js').ButtonKey[]} */
const KEYS = [
  { button: '[data-action="open"]', key: 'Ctrl+O', press: 'o' },
  { button: '[data-history="undo"]', key: 'Ctrl+Z', joined: { button: '[data-history="redo"]', key: 'Ctrl+Z / Y' } },
  { button: '[data-history="redo"]', key: 'Ctrl+Y' },
  { button: '[data-combo="numbers"]', key: 'N', press: 'n' },
  { button: '[data-action="fit"]', key: 'F', press: 'f' },
  { button: '[data-combo="continue"]', key: 'I', press: 'i' },
  { button: '[data-action="save"]', key: 'Ctrl+S', press: 's' },
  { button: '[data-action="presets"]', key: 'R', press: 'r' },
  { button: '[data-action="help"]', key: '?' },
  { button: '.side-panel [data-role="collapse"]', key: 'P', press: 'p' },
];
const BORDER = 40, MOST = 120; // px of the picture
const HELP = '<p>What the app does, a legend of what is drawn on the picture, how to use it, and the keys. The real apps have more here.</p>';

/** @param {string} sel @returns {any} */
const $ = (sel) => document.querySelector(sel);

// ==========================================================================
// Section: state — the picture, and the settings with their history
// ==========================================================================

/** @type {{image: CanvasImageSource, w: number, h: number, name: string, file?: File} | null} file: missing for the example */ let picture = null;
const history = createHistory({ border: BORDER });
/** @type {any} */ let about = null;

/** @param {CanvasImageSource} image @param {number} w @param {number} h @param {string} name @param {File} [file] */
function show(image, w, h, name, file) {
  picture = { image, w, h, name, file };
  history.reset({ border: BORDER });
  refresh();
  stage.fit();
}

/** @param {File} file */
async function openFile(file) {
  try {
    const image = await createImageBitmap(file);
    show(image, image.width, image.height, file.name, file);
  } catch {
    toasts.show(`Could not read ${file.name} as a picture`, 'error', 6000);
  }
}

/** @param {number} border @param {string} [key] changes with the same key are one step */
function setBorder(border, key) {
  const next = Math.max(0, Math.min(MOST, border));
  history.set({ border: next }, `border ${next} px`, '', key);
  refresh();
}

/** @param {'undo' | 'redo'} way @param {string} [steps] a number, or "all" */
function step(way, steps = '1') {
  history[way](steps === 'all' ? Infinity : Number(steps));
  refresh();
}

/** The picture with its border: for the screen, the minimap and the file. @param {CanvasRenderingContext2D} ctx @param {{scale: number, left: number, top: number}} view */
function paint(ctx, { scale, left, top }) {
  if (!picture) return;
  const b = history.state.border * scale, w = picture.w * scale, h = picture.h * scale;
  ctx.fillStyle = '#fff';
  ctx.fillRect(left, top, w + 2 * b, h + 2 * b);
  ctx.drawImage(picture.image, left + b, top + b, w, h);
}

/** @returns {Promise<File | null>} */
async function output() {
  if (!picture) return null;
  const name = `${stem(picture.name)}_border.png`;
  const canvas = document.createElement('canvas');
  canvas.width = picture.w + 2 * history.state.border;
  canvas.height = picture.h + 2 * history.state.border;
  paint(/** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d')), { scale: 1, left: 0, top: 0 });
  return new File([await canvasPNG(canvas)], name, { type: 'image/png' });
}

async function save() {
  const file = await output();
  if (!file) return;
  downloadBlob(file, file.name);
  toasts.show(`Saved ${file.name}`, 'ok');
}

/** What Continue in keeps and hands on. @returns {import('../ui/handover.js').Shown | null} */
function shown() {
  const { border } = history.state;
  return picture?.file ? { what: 'The picture with its border', noun: 'picture', source: picture.file, file: output, made: { key: `${border}`, label: `${border} px border` } } : null;
}

// ==========================================================================
// Section: components
// ==========================================================================

const toasts = createToasts($('[data-role="toasts"]'));
const dialog = createDialog($('[data-role="dialog"]'));
const statusBar = createStatusBar($('[data-role="status"]'));
createAppSwitcher($('[data-role="apps"]'), 'picker'); // a new app: its own entry in APPS (ui/components.js)
const continueIn = createContinueIn($('[data-combo="continue"]'), 'picker', { shown, toasts }); // its own id too
createSidePanel($('[data-role="side"]'), () => {});
const undoButton = createHistoryButton($('[data-history="undo"]'), () => history.pastSteps, (n) => step('undo', n));
const redoButton = createHistoryButton($('[data-history="redo"]'), () => history.futureSteps, (n) => step('redo', n));
/** @type {string | null} */ let kept = null;
const presets = createPresets($('[data-action="presets"]'), {
  app: 'picker', name: 'Layout of an app', dialog, toasts, inHistory: true, // a new app: its own id in APPS (lib/presets.js)
  fields: [{ name: 'border', label: 'Border', group: 'Settings', text: (v) => `${v} px` }],
  viewFields: [], defaults: { settings: { border: BORDER }, view: {} }, // what is only shown, if the app has something
  builtIn: [{ name: 'Wide', note: 'For a frame.', settings: { border: 100 } }],
  current: () => ({ settings: { ...history.state }, view: {} }),
  clean: ({ settings }) => ({ settings: { border: Number.isFinite(settings?.border) ? Math.max(0, Math.min(MOST, settings?.border)) : BORDER } }),
  apply({ settings }, label) { if (settings) { history.set({ border: settings.border }, label); refresh(); } },
  maker: () => maker('picker'), shown: '',
}, { getItem: () => kept, setItem: (_, value) => { kept = value; } }); // a new app: without this, so that the browser keeps them
const stage = createPanZoom($('[data-role="stage"]'), $('[data-role="canvas"]'), {
  get: () => (picture ? { key: `${picture.name} ${history.state.border}`, w: picture.w + 2 * history.state.border, h: picture.h + 2 * history.state.border, pixel: 1 } : null),
  paint,
});

const settings = $('[data-role="settings"]');
settings.innerHTML = settingRow({ kind: 'range', name: 'border', label: 'Border', title: 'The width of the white border, in px of the picture.', min: 0, max: MOST, by: 1 });
createSettingHelp(settings);
const slider = $('[name="border"]');
slider.addEventListener('input', () => setBorder(slider.valueAsNumber, 'border'));
slider.addEventListener('change', () => history.close());
$('[data-reset="border"]').addEventListener('click', () => setBorder(BORDER));

/** Everything that shows the state. */
function refresh() {
  const { border } = history.state;
  $('[data-role="file-name"]').textContent = picture?.name || '';
  $('[data-role="empty"]').hidden = !!picture;
  $('[data-role="panel"]').hidden = !picture;
  $('[data-action="save"]').disabled = !picture;
  continueIn.setDisabled(!shown());
  undoButton.update(history.pastLabels);
  redoButton.update(history.futureLabels);
  slider.value = border;
  $('output[for="field-border"]').textContent = `${border} px`;
  $('[data-reset="border"]').hidden = border === BORDER;
  $('[data-role="info"]').textContent = picture ? `Image size ${picture.w + 2 * border} × ${picture.h + 2 * border} px` : 'No picture yet.';
  statusBar.update(picture ? [[{ text: 'drag: move' }], [{ text: 'wheel: zoom' }], [{ kbd: 'F' }, { text: ' fit' }], [{ kbd: 'N' }, { text: ' numbers' }]]
    : [[{ text: 'Open, drop or paste a picture' }], [{ kbd: 'Ctrl' }, { text: '+' }, { kbd: 'O' }]]);
  stage.draw();
  hints.update();
}

// ==========================================================================
// Section: actions and keys
// ==========================================================================

/** @type {Record<string, () => void>} */
const ACTIONS = {
  open: () => $('[data-role="file"]').click(),
  undo: () => step('undo'),
  redo: () => step('redo'),
  save: () => { void save(); },
  thinner: () => setBorder(history.state.border - 10),
  thicker: () => setBorder(history.state.border + 10),
  help: () => { void dialog.info('Layout of an app', HELP); },
  about: () => { openAbout(about); },
};
document.addEventListener('click', (e) => {
  const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
  if (el) ACTIONS[el.dataset.action || '']?.();
});
acceptFiles($('[data-role="stage"]'), $('[data-role="file"]'), async (files) => {
  const [file] = await presets.takeFiles(files);
  if (file) { forgetItem(); void openFile(file); }
});

addEventListener('keydown', (e) => {
  const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (document.querySelector('dialog[open]') || (keysTaken(e.target) && !mod)) return;
  if (mod && (k === 'z' || k === 'y')) { e.preventDefault(); step(k === 'y' || e.shiftKey ? 'redo' : 'undo'); return; }
  if (e.key === '?') { ACTIONS.help(); return; }
  if (!mod && !e.altKey && (k === '+' || k === '-')) { stage.zoom(k === '+' ? 1.25 : 0.8); return; }
  const button = buttonForKey(e, KEYS);
  if (!button) return;
  e.preventDefault();
  if (!button.disabled) button.click();
});
const hints = createKeyHints(KEYS);
void openItem('picker', { open: openFile, toasts });
mountAbout($('[data-role="about"]')).then((a) => { about = a; });

// ==========================================================================
// Section: numbers — only for this page: the areas of the style guide, and a picture to start with
// ==========================================================================

const numbers = createComboButton($('[data-combo="numbers"]'), {
  label: 'Numbers', key: 'N',
  options: [{ value: 'on', label: 'On', title: 'The areas are numbered as in the style guide' }, { value: 'off', label: 'Off', title: 'As in a real app' }],
  onSelect: setNumbers,
});
$('.minimap').dataset.area = '4';

/** A number in the corner of each area that is visible now; they lie above the page, so nothing moves. */
function placeNumbers() {
  document.querySelectorAll('.layout-number').forEach((el) => el.remove());
  if (numbers.value === 'off') return;
  for (const area of /** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('[data-area]'))) {
    const n = area.dataset.area || '', r = area.getBoundingClientRect();
    if (!r.width || !r.height || area.matches('.minimap--hidden')) continue;
    const el = document.createElement('span');
    el.className = 'layout-number';
    el.textContent = n;
    // the picture in its middle, the bars on their inner edge, the side panel at its end, what floats at its right corner
    const [x, y] = { 1: [innerWidth * 0.8, r.bottom], 2: [r.left + r.width / 2, r.top + r.height / 2], 5: [r.right - 16, r.bottom - 16], 6: [innerWidth * 0.8, r.top] }[n] || [r.right, r.top];
    el.style.left = `${x - 10}px`;
    el.style.top = `${y - 10}px`;
    document.body.append(el);
  }
}

/** @param {string} value */
function setNumbers(value) {
  numbers.set(value);
  $('[data-role="toasts"]').replaceChildren();
  if (value === 'on') toasts.show('A message', 'info', 2 ** 31 - 1); // here it stays, to show its place
  placeNumbers();
}

const example = document.createElement('canvas');
example.width = 630;
example.height = 880;
const pen = /** @type {CanvasRenderingContext2D} */ (example.getContext('2d'));
['--edge-top', '--edge-right', '--edge-bottom', '--edge-left'].forEach((name, i) => {
  pen.fillStyle = getComputedStyle(document.documentElement).getPropertyValue(name);
  pen.fillRect(i * 40, i * 40, 630 - i * 80, 880 - i * 80);
});
show(example, 630, 880, 'example.png');
setNumbers('on');
const watch = new ResizeObserver(placeNumbers); // the window, a folded panel, the minimap with and without its overview
document.querySelectorAll('[data-area]').forEach((el) => watch.observe(el));

/** For the end-to-end test. */
/** @type {any} */ (globalThis).CS = { layout: { stage, history } };
