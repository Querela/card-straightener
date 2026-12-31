// @ts-check
/* Line art page (lineart.html, plan 30): open a flat card, tune the drawing step by step, save it as PNG,
 * SVG or colour by numbers. The drawing is computed in Python, on the backend or in this browser
 * (engine.js); settings.js has the settings, stage.js the picture, panel.js the side panel.
 */
import {
  acceptFiles, anyPopupOpen, createAppSwitcher, createBackendChip, createCheckButton, createComboButton, createDialog, createHistoryButton, createModeSwitch, createSidePanel, createStatusBar, createToasts, esc, fitToolbar, updateBusyLabel, updateBusyRing,
} from '../ui/components.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { createHistory, same } from '../lib/history.js';
import { buttonForKey, createKeyHints, keysTaken } from '../lib/keyhints.js';
import { settingsRecord, takenText, warningText } from '../lib/settings-record.js';
import { maker } from '../lib/maker.js';
import { sha256 } from '../lib/storage.js';
import { offerUpdates } from '../lib/update.js';
import { canvasPNG, downloadBlob, downloadJSON, stem } from '../lib/warp.js';
import { EYE_ICONS, menuIcon, settingIcon } from '../ui/icons.js';
import { CONTINUE_HELP, createContinueIn, forgetItem, openItem, sortFiles } from '../ui/handover.js';
import { measureHelp, MEASURE_KEYS } from '../ui/measure.js';
import { createPresets, presetsHelp } from '../ui/presets.js';
import './icons.js'; // registers them
import { colorCard } from './analysis/color-card.js';
import { createColors } from './analysis/colors.js';
import { createAnalysisPanel } from './analysis/panel.js';
import { readPicks } from './analysis/picks.js';
import { coverOf } from './analysis/highlight.js';
import { LAYOUT_KINDS, MODES, readView, STUDIES } from './analysis/studies.js';
import { createEngine } from './engine.js';
import { GUIDES, guideLines, mirrorsFor, readGuides } from './guides.js';
import { countText, createPalettes, paletteHTML } from './palettes.js';
import { createPanel } from './panel.js';
import { BUILT_IN, cleanParts, presetOfPage, PRESET_DEFAULTS, SETTING_FIELDS, TOGETHER, viewOfPage, VIEW_FIELDS } from './presets.js';
import { DEFAULTS, FIELDS, fromRecord, fromStored, keptWindow, modeOfChange, numberOf, optionsOf, otherTones, PER_CARD, shadingAfterChange, stepAfterChange, STEPS, storedGroups, studyOfChange, toOptions, toRecord, toStored, usesPens, valueText, withPreset } from './settings.js';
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
  { value: 'tones', label: 'Tones', title: 'The picture in a few greys (step 6)' },
  { value: 'light', label: 'Light and shadow', title: 'Where something is lighter or darker than its own colour (step 6)' },
];
const SHADES = ['tones', 'light']; // the views that are pictures of the step Shading
const CLICKS = [
  { value: 'subject', label: 'Subject', title: 'A click adds the object there to the subject, e.g. a second Pokémon' },
  { value: 'background', label: 'Background', title: 'A click puts the object there into the background' },
  { value: 'remove', label: 'Remove', title: 'A click takes the object there out of the picture, e.g. a stamp' },
  { value: 'off', label: 'Off', title: 'A click does nothing. Marks stay.' },
];
/** The same button in Analysis. */
const PICKS = [
  { value: 'pick', label: 'Pick a colour', title: 'A click picks the colour there' },
  { value: 'off', label: 'Off', title: 'A click only chooses the markers of picked colours' },
];
/** With a `note` below the name only where the name does not explain itself; the `title` is the tooltip. */
const SAVES = [
  { group: 'Drawing', value: 'result.png', label: 'PNG', title: 'The drawing, black on white' },
  { group: 'Drawing', value: 'result.svg', label: 'SVG', title: 'The drawing as paths, for any size' },
  { group: 'Drawing', value: 'colors.png', label: 'Colours PNG', title: 'The drawing on the flat colours' },
  { group: 'Drawing', value: 'colors.svg', label: 'Colours SVG', title: 'The same as paths' },
  { group: 'Drawing', value: 'numbers.png', label: 'Numbers PNG', title: 'Colour by numbers with the legend' },
  { group: 'Drawing', value: 'numbers.svg', label: 'Numbers SVG', title: 'The same as paths' },
  { group: 'Shading and composition', value: 'tones.png', label: 'Tones PNG', title: 'The picture in a few greys; in Analysis with the settings there' },
  { group: 'Shading and composition', value: 'light.png', label: 'Light and shadow PNG', title: 'Where something is lighter or darker than its own colour', note: 'Where something is lighter or darker than its own colour' },
  { group: 'Shading and composition', value: 'layout.png', label: 'Card layout PNG', title: 'Border, art, texts, icons and stamps as flat areas' },
  { group: 'Shading and composition', value: 'layout.svg', label: 'Card layout SVG', title: 'The same as rectangles and text, one per area' },
  { group: 'Shading and composition', value: 'study_planes.png', label: 'Planes PNG', title: 'The picture in a few planes, from far (light) to near (dark)', note: 'From far (light) to near (dark)' },
  { group: 'Shading and composition', value: 'study_shapes.png', label: 'Basic shapes PNG', title: 'The simple shapes that fit subject and large areas best' },
  { group: 'Shading and composition', value: 'study_lines.png', label: 'Main lines PNG', title: 'The longest lines, on the pale picture' },
  { group: 'Colour analysis', value: 'picks.png', label: 'Picked colours PNG', title: 'The colours picked in Analysis as a colour card' },
  { group: 'Colour analysis', value: 'picks.json', label: 'Picked colours JSON', title: 'The same as data, with the settings. Open or drop the file here to have them back on their card', note: 'Open it to have them back' },
  { group: 'Colour analysis', value: 'stats.json', label: 'Statistics JSON', title: 'Brightness, channels, hues and main colours of the card, as in Analysis' },
  { group: 'This page', value: 'shown.png', label: 'Picture as shown', title: 'What the picture area shows now, also with your own layers, as PNG', note: 'With your own layers, as PNG' },
  { group: 'This page', value: 'settings', label: 'Settings', title: 'These settings as JSON. Open or drop the file here to use them again, also for another card', note: 'JSON, open it to use them again' },
];
const FILE_PART = /** @type {Record<string, string>} */ ({ result: 'lineart', colors: 'colours', numbers: 'numbers', tones: 'tones', study_tones: 'tones', light: 'light-and-shadow', layout: 'card-layout', study_planes: 'planes', study_shapes: 'basic-shapes', study_lines: 'main-lines' });
/** What *Continue in* says about a picture, and how the library calls its version. @type {Record<string, [string, string]>} */
const KINDS = {
  result: ['The drawing', 'line art'], colors: ['The drawing on its colours', 'colours'], numbers: ['Colour by numbers', 'by numbers'],
  tones: ['The picture in tones', 'tones'], study_tones: ['The picture in tones', 'tones (analysis)'], layout: ['The card layout', 'card layout'], light: ['Light and shadow', 'light and shadow'],
  study_planes: ['The planes', 'planes'], study_shapes: ['The basic shapes', 'basic shapes'], study_lines: ['The main lines', 'main lines'],
  picks: ['The picked colours', 'picked colours'],
};
/** What the page waits for, by model. */
const RUNS = /** @type {Record<string, string>} */ ({
  upscale: 'Enlarging the small picture…', ocr: 'Finding printed text…', edges: 'Finding the lines…', subject: 'Finding the subject…',
  figure: 'Finding the figure (about 20 s, once)…', drawing: 'Drawing the lines (about 20 s, once)…', click: 'Finding the marked object (about 10 s, once)…', depth: 'Estimating near and far…',
});
/** @type {import('../lib/keyhints.js').ButtonKey[]} */
const KEYS = [
  { button: '[data-action="open"]', key: 'Ctrl+O', press: 'o' },
  { button: '[data-history="undo"]', key: 'Ctrl+Z', joined: { button: '[data-history="redo"]', key: 'Ctrl+Z / Y' } },
  { button: '[data-history="redo"]', key: 'Ctrl+Y' },
  { button: '[data-action="marks-toggle"]', key: 'H', press: 'h' },
  { button: '[data-role="mode"] [aria-checked="false"]', key: 'A', press: 'a' },
  { button: '[data-combo="view"]', key: 'V', press: 'v' },
  { button: ':is([data-combo="click"], [data-combo="pick"]):not([hidden])', key: 'K', press: 'k' },
  ...MEASURE_KEYS,
  { button: '[data-action="fit"]', key: 'F', press: 'f' },
  { button: '[data-combo="continue"]', key: 'I', press: 'i' },
  { button: '[data-combo="save"]', key: 'Ctrl+S', press: 's' },
  { button: '[data-action="presets"]', key: 'R', press: 'r' },
  { button: '[data-action="help"]', key: '?' },
  ...STEPS.map((_, i) => ({ button: `.step-strip .step-strip__list:not([hidden]) > :nth-child(${i + 1})`, key: String(i + 1), press: String(i + 1) })),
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
let shown = 'result'; // step
let view = 'result'; // of the step Result
let shade = 'tones'; // of the step Shading: or 'light'
let mode = 'lineart'; // or 'analysis'
let study = 'card'; // the picture of Analysis
/** @type {Record<string, number> | null} own choice in the Layers tab; null: the shown step's */ let ownLayers = null;
let below = 0; // opacity of the card below the result
let clicks = 'subject';
let picking = 'pick'; // the same in Analysis: or 'off'
let keptPicks = '[[],""]'; // the picked colours that were saved or kept last
let marksShown = true; // the tags on the picture; hidden marks still count
let picksShown = true; // the same for the picked colours of Analysis
let tags = true; // the entry of the eye's list for marks and picked colours, apart from the guides
let { guides, mirrors } = readGuides(null); // lines of composition over the picture, the current one last; how each is mirrored, also those that are off
let strip = true; // unfolded
let working = false;
let serial = 0; // of the drawing asked for last
let phase = '';
/** @type {import('./engine.js').EngineState} */
let engineState = { status: 'offline', source: null, browser: 'unknown', progress: 0 };

/** @type {any} */ let stored = {};
try { stored = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch { /* defaults */ }
const history = createHistory(fromStored(stored.settings));
if (VIEWS.some((v) => v.value === stored.view && !SHADES.includes(v.value))) view = stored.view;
if (CLICKS.some((c) => c.value === stored.clicks)) clicks = stored.clicks;
if (PICKS.some((c) => c.value === stored.picking)) picking = stored.picking;
({ mode, study } = readView(stored));
({ guides, mirrors } = readGuides(stored));
if (typeof stored.tags === 'boolean') tags = stored.tags;
if (typeof stored.strip === 'boolean') strip = stored.strip;
if (typeof stored.marksShown === 'boolean') marksShown = stored.marksShown;
if (typeof stored.picksShown === 'boolean') picksShown = stored.picksShown;

function remember() {
  const settings = toStored(history.state);
  for (const k of PER_CARD) delete settings[k];
  if (keptWindow(history.state)) settings.window = 'art';
  try { localStorage.setItem(KEY, JSON.stringify({ settings, view, mode, study, clicks, picking, colors: colors.tools, marksShown, picksShown, tags, guides, mirrors, strip, groups: panel.groups, studyGroups: analysisPanel.groups })); } catch { /* private mode */ }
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
  guides: () => (guides.length && overlayShown() ? { lines: (ratio) => guideLines(guides, mirrors, ratio), box: artBox() } : null),
  toast: (text, kind) => toasts.show(text, kind),
  ignoreClick: anyPopupOpen,
  tool: () => (mode === 'analysis' ? colors.tool : null),
});
const panel = createPanel($('[data-role="settings"]'), $('[data-role="layers"]'), {
  onSetting: change,
  onPreset: (name) => { history.set(withPreset(history.state, name), `preset ${name}`, 'preset'); if (!byNumbers()) showFor('quick'); draw(); },
  onBelow: (v) => { below = v; if (shown !== 'result' || ownLayers) { ownLayers = null; shown = 'result'; } if (view !== 'result') view = 'result'; compose(); refresh(); },
  onWindow: setWindow,
  onMarkSize: (i, size) => { setMarks(history.state.marks.map((/** @type {any} */ m, /** @type {number} */ k) => (k === i ? { ...m, size } : m)), 'size of a mark', 'choice'); },
  onRemoveMark: removeMark,
  onLayer: (name, opacity) => { ownLayers = { ...currentLayers(), [name]: opacity }; compose(); refresh(); },
  onModel: getModel,
  onPalette: setPalette,
  onShowPalette: () => { void showPalette(); },
  onStep: (id) => panel.openGroup(id),
  onShade: setView,
  onCopyTones: copyTones,
});
panel.groups = storedGroups(stored.groups);
const analysisPanel = createAnalysisPanel($('[data-role="study-settings"]'), { onWindow: setWindow, onSetting: change, onCopyTones: copyTones,
  onKinds: (hidden, label, icon) => { history.set({ ...history.state, study_hidden: hidden }, label, icon); study = 'layout'; compose(); draw(); },
  onPeekKind: (kind) => { void highlightKind(kind); }, onModel: getModel });
analysisPanel.groups = Array.isArray(stored.studyGroups) ? stored.studyGroups : [study];
const modeSwitch = createModeSwitch($('[data-role="mode"]'), { label: 'Mode', key: 'A', options: MODES, onSelect: setMode });
const side = createSidePanel($('[data-role="side"]'), () => { if (started) { compose(); refresh(); } }); // the frame has its handles only with Settings
/** The part of the card is being set: its frame can be dragged, so a click must not pick a colour. */
const framing = () => mode === 'analysis' && study === 'card' && !!history.state.window && side.current === 'settings';
/** The eye is open: it hides all that lies over the picture, in each mode for itself. */
const overlayShown = () => (mode === 'analysis' ? picksShown : marksShown);
/** @param {boolean} on */
const showOverlay = (on) => { if (mode === 'analysis') picksShown = on; else marksShown = on; };
/** Where the art is, the frame of the guides. @returns {[number, number, number, number]} */
const artBox = () => info?.study_window || (Array.isArray(history.state.window) ? history.state.window : WHOLE);
const eyeMenu = createCheckButton($('[data-combo="overlay"]'), {
  label: 'What lies over the picture', title: '', keepOpen: true, mainAction: 'marks-toggle', mainHTML: EYE_ICONS,
  options: [{ value: 'tags', label: 'Marks and picked colours', title: 'Marks in Line art, the picked colours in Analysis' }, ...GUIDES],
  isChecked: (v) => overlayShown() && (v === 'tags' ? tags : guides.includes(v)),
  onToggle: (v) => {
    const on = !(overlayShown() && (v === 'tags' ? tags : guides.includes(v)));
    if (on && !overlayShown()) { tags = false; guides = []; showOverlay(true); } // all was hidden: only this one comes back
    if (v === 'tags') tags = on; else guides = [...guides.filter((g) => g !== v), ...(on ? [v] : [])];
    colors.tool.hide();
    remember();
    refresh();
  },
});
const mirrorCombo = createComboButton($('[data-combo="mirror"]'), { label: 'Mirror', options: mirrorsFor('spiral'), onSelect: (/** @type {string} */ v) => { mirrors = readGuides({ mirrors: { ...mirrors, [/** @type {string} */ (guides.at(-1))]: v } }).mirrors; remember(); refresh(); } });
const viewCombo = createComboButton($('[data-combo="view"]'), { label: 'View', options: VIEWS, key: 'V', onSelect: setView });
const clickCombo = createComboButton($('[data-combo="click"]'), { label: 'Click', options: CLICKS, key: 'K', onSelect: (/** @type {string} */ v) => { clicks = v; remember(); refresh(); } });
const pickCombo = createComboButton($('[data-combo="pick"]'), { label: 'Click', options: PICKS, key: 'K', onSelect: (/** @type {string} */ v) => { picking = v; colors.tool.hide(); remember(); refresh(); } });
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
  onModelRuns: (name) => { phase = engine.source() === 'browser' ? RUNS[name] || '' : (RUNS[name] || '').replace(/ \(.*\)/, ''); refresh(); }, // the times are those of the browser
});
const palettes = createPalettes({ fetch: () => engine.palettes(), onError: (text) => toasts.show(text, 'error', 9000) });
const presets = createPresets($('[data-action="presets"]'), {
  app: 'lineart', name: 'Line art', dialog, toasts, inHistory: true, fields: SETTING_FIELDS, viewFields: VIEW_FIELDS, together: TOGETHER, defaults: PRESET_DEFAULTS, builtIn: BUILT_IN,
  current: () => presetNow(), clean: cleanParts, apply: applyPreset, maker: () => info?.maker || maker('lineart'),
  shown: 'View, card below, own layers, poor matches, guides', left: 'Marks, a frame set by hand and picked colours belong to this card and are not saved.',
});
const colors = createColors($('[data-role="stage"]'), $('[data-role="stats"]'), $('[data-role="colors"]'), stored.colors, {
  card: () => card,
  enabled: () => mode === 'analysis' && picking === 'pick' && !framing() && !stage.measuring.on,
  tab: () => (mode === 'analysis' ? side.current : ''),
  showTab: (tab) => side.show(tab),
  stage: () => stage,
  shownPicture() {
    const { thumb = '', whole = false, composed = false } = STUDIES.find((s) => s.id === study) || {}, image = pictures.get(thumb);
    return image && info ? { study, image, box: whole ? WHOLE : composed ? info.study_window : info.window } : null;
  },
  drawn: () => (Array.isArray(history.state.window) ? /** @type {[number, number, number, number]} */ (history.state.window) : (history.state.window && info?.window) || WHOLE),
  palettes,
  onLoadPalette: () => { paletteFor = 'colors'; $('[data-role="palette-file"]').click(); },
  onShowPalette: (id) => { void showPalette(id); },
  cover: () => (mode === 'analysis' && study === 'layout' && layoutCover?.of === pictures ? layoutCover : null),
  markers: () => picksShown && tags,
  onPicked: () => { picksShown = tags = true; }, // to see where it was taken
  onChange: () => { remember(); refresh(); stage.draw(); },
  toast: (...a) => toasts.show(...a),
});
let paletteFor = 'legend'; // or 'colors': who gets the palette of the next file
let started = false;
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
const lost = () => [...(history.state.marks.length ? ['the marks'] : []), ...(Array.isArray(history.state.window) ? ['the frame'] : []), ...(colors.count && colors.key !== keptPicks ? ['the picked colours'] : [])];
const mayLeave = async () => !card || !lost().length
  || await dialog.ask({ title: 'Leave the line art?', message: `Of this card ${lost().join(' and ')} would be lost. The other settings are kept.`,
    buttons: [{ label: 'Leave', value: 'leave', primary: true }, { label: 'Stay here', value: '' }] }) === 'leave';
createAppSwitcher($('[data-role="apps"]'), 'lineart', mayLeave);
const continueIn = createContinueIn($('[data-combo="continue"]'), 'lineart', { shown: handOn, toasts, mayLeave, onKept: (id) => { startedFrom = id; if (handed === 'picks') keptPicks = colors.key; } });
let handed = ''; // the kind that was handed on last

for (const el of document.querySelectorAll('[data-role="steps"]')) {
  el.innerHTML = STEPS.map((s) => `<button type="button" class="step-strip__step" data-step="${s.id}" title="${esc(s.title)}">
    <canvas class="step-strip__picture" data-thumb="${s.id}"></canvas><span>${numberOf(s.id)}<b>. ${s.name}</b></span></button>`).join('');
}
for (const el of document.querySelectorAll('[data-role="studies"]')) {
  el.innerHTML = STUDIES.map((s, i) => `<button type="button" class="step-strip__step" data-study="${s.id}" title="${esc(s.title)}">
    <canvas class="step-strip__picture" data-thumb="study-${s.id}"></canvas><span>${i + 1}<b>. ${s.name}</b></span></button>`).join('');
}

// ==========================================================================
// Section: changing the settings
// ==========================================================================

/** The flat colours show in the drawing or in the view. */
const colorsShow = () => (shown === 'shading' ? shade === 'light' : (view === 'colors' && !history.state.tones_as_colors) || !!(info && info.sources.includes('borders')));

/** Colour by numbers is what the picture shows. */
const byNumbers = () => shown === 'numbers' && history.state.numbers;

/** Show the step that a change of a setting of step `step` can be seen in. @param {string} step @param {string} [name] */
function showFor(step, name) {
  if (ownLayers) return; // chosen by hand
  const now = shown === 'numbers' && step !== 'numbers' && !byNumbers() ? 'result' : shown; // switched off, that step shows the result
  // the line width is a quick slider, too, but belongs to the result
  const next = stepAfterChange(name === 'width' && now === 'numbers' ? 'result' : step, now, colorsShow(), history.state.join_colors > 0, history.state.tones_as_colors);
  if (next !== shown) { shown = next; compose(); }
}

/** @param {string} name @param {any} value @param {string} label @param {string} step @param {boolean} done */
function change(name, value, label, step, done) {
  const field = FIELDS.find((f) => f.name === name);
  history.set({ ...history.state, [name]: value }, `${label.toLowerCase()}: ${field ? valueText(field, value) : value}`, settingIcon(field?.kind, value), name);
  if (done) history.close();
  if (step === 'analysis') { study = field?.study || study; compose(); }
  else if (step === 'shading') {
    if (!ownLayers || name.includes('_on_') || name === 'tones_as_colors') { ({ shown, view, shade } = shadingAfterChange(name, history.state, { shown, view, shade })); ownLayers = null; compose(); }
  } else if (step === 'numbers') { shown = name === 'numbers' && !value ? 'result' : 'numbers'; ownLayers = null; } // seen nowhere else
  else if (name === 'join_colors') { if (!byNumbers()) { shown = 'result'; view = 'colors'; } ownLayers = null; compose(); } // the drawing alone does not show it
  else showFor(step, name);
  if (name === 'mark_poor') { remember(); compose(); refresh(); return; } // only on the screen
  draw(done ? 0 : 80);
}

/** The tones of Analysis for the step Shading; both modes have a button for it. */
function copyTones() {
  const analysis = mode === 'analysis';
  history.set({ ...history.state, ...otherTones(history.state) }, analysis ? 'tones: used in line art' : 'tones: taken from analysis', 'copy');
  if (analysis) toasts.show(`Step ${numberOf('shading')} of Line art has these tones now.`, 'ok'); else { shown = 'shading'; shade = 'tones'; ownLayers = null; }
  draw();
}

/** @param {string} id see `palette` in settings.js, or "load" for a file */
function setPalette(id) {
  if (id === 'load') { refresh(); paletteFor = 'legend'; $('[data-role="palette-file"]').click(); return; } // refresh: the list shows the old choice again
  const label = id === '' ? (history.state.numbered ? 'numbers only' : 'colours only') : id === 'names' ? 'colour names' : palettes.get(id)?.name || id;
  history.set({ ...history.state, numbers: true, palette: id }, `legend: ${label}`, 'legend');
  shown = 'numbers';
  ownLayers = null;
  draw();
}

/** @param {File} file */
async function loadPalette(file) {
  try {
    const p = palettes.load(await file.text());
    toasts.show(p.id.startsWith('file:') ? `Loaded ${p.name}: ${p.colors.length} pens, kept in this browser` : `${p.name} is in the list already`, 'ok');
    if (paletteFor === 'colors') colors.compareWith(p.id); else setPalette(p.id);
  } catch (err) {
    toasts.show(`Could not use ${file.name} as a palette: ${/** @type {Error} */ (err).message}`, 'error', 9000);
  }
}

/** The window with the palette of the legend, or with the one that picked colours are compared with. The ticks count when it closes. @param {string} [compare] its id */
async function showPalette(compare) {
  const p = palettes.get(compare ?? history.state.palette), el = $('[data-role="dialog"]');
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
  await dialog.info(p.name, paletteHTML(p, new Set(before), working || (compare !== undefined && compare !== history.state.palette) ? null : legend, history.state.numbered));
  el.removeEventListener('click', onClick);
  el.removeEventListener('change', count);
  if (removed) {
    palettes.remove(p.id);
    if (colors.tools.compare === p.id) colors.compareWith('');
    if (history.state.palette === p.id) setPalette('');
    return;
  }
  const missing = boxes().filter((b) => !b.checked).map((b) => b.dataset.pen || '');
  if (p.colors.length - missing.length === before.length && !missing.some((c) => before.includes(c))) return;
  palettes.setMissing(p.id, missing);
  colors.update();
  if (history.state.palette === p.id) draw();
}

/** @param {string} how */
function setWindow(how) {
  const now = history.state.window ? info && info.art_window : info && info.layout_window; // by hand starts from what is there
  history.set({ ...history.state, window: how === 'full' ? null : how === 'art' ? 'art' : [...(now || [0.1, 0.1, 0.9, 0.9])] }, `part of the card: ${{ full: 'all', art: 'art window', hand: 'by hand' }[how]}`, 'frame');
  if (how === 'hand') { if (mode === 'analysis') { study = 'card'; side.show('settings'); } else { shown = 'card'; ownLayers = null; } toasts.show('Drag the frame in the picture.'); }
  draw();
}

/** @param {any[]} marks @param {string} label @param {string} [icon] */
function setMarks(marks, label, icon = 'mark') {
  history.set({ ...history.state, marks }, label, icon);
  draw();
}

/** @param {number} x @param {number} y shares of the card */
async function addMark(x, y) {
  if (!card || !info || clicks === 'off' || mode === 'analysis') return;
  if (!info.models.click) {
    if (!(await engine.offer('click', 'To find the object at a clicked point the line art needs the model SlimSAM.')) || !card) return;
    info.models.click = true;
  }
  const round = (/** @type {number} */ v) => Math.round(v * 1e4) / 1e4;
  if (numberOf(shown) < numberOf('result') && clicks !== 'remove') { shown = 'subject'; ownLayers = null; }
  marksShown = tags = true; // to see where it was placed
  setMarks([...history.state.marks, { kind: clicks, x: round(x), y: round(y) }], `mark (${clicks})`);
}

/** @param {number} i */
function removeMark(i) { setMarks(history.state.marks.filter((/** @type {any} */ _, /** @type {number} */ k) => k !== i), 'remove a mark', 'unmark'); }

/** @param {string} name */
async function getModel(name) {
  if (await engine.offer(name, 'This setting needs a model that is not here yet.')) draw();
}

/** @param {'undo' | 'redo'} which @param {string} [steps] a number, or "all" */
function step(which, steps = '1') {
  const before = history.state;
  history[which](steps === 'all' ? Infinity : Number(steps));
  const changed = modeOfChange(before, history.state);
  if (changed === 'analysis') study = studyOfChange(before, history.state) || study;
  if (changed && changed !== mode) { // go where the change can be seen
    if (changed === 'lineart' && ['tones', 'tone_area', 'tone_from'].some((k) => before[k] !== history.state[k])) { shown = 'shading'; shade = 'tones'; ownLayers = null; }
    setMode(changed);
  }
  if (shown === 'numbers' && !history.state.numbers) shown = 'result';
  draw();
}

/** Line art or Analysis. What was shown in the other one stays for the way back. @param {string} v */
function setMode(v) {
  mode = v;
  colors.tool.hide();
  saveCombo.set(v === 'analysis' ? 'shown.png' : 'result.png'); // what the button saves without its list
  showTabs();
  remember();
  if (v === 'analysis' && !working) { if (info && !composed()) draw(); else studyThumbs(); }
  compose();
  refresh();
}

/** The parts of the page that belong to one mode. */
function showTabs() {
  const analysis = mode === 'analysis';
  for (const [role, on] of /** @type {[string, boolean][]} */ ([['steps', !analysis], ['studies', analysis], ['settings', !analysis], ['study-settings', analysis]])) {
    for (const el of document.querySelectorAll(`[data-role="${role}"]`)) /** @type {HTMLElement} */ (el).hidden = !on;
  }
  for (const sel of ['[data-combo="view"]', '[data-combo="click"]', '[data-tab-button="layers"]']) $(`.toolbar ${sel}, .side-panel ${sel}`).hidden = analysis;
  for (const sel of ['.toolbar [data-combo="pick"]', '[data-tab-button="stats"]', '[data-tab-button="colors"]']) $(sel).hidden = !analysis;
  if ((analysis ? ['layers'] : ['stats', 'colors']).includes(side.current)) side.show('settings');
  const name = analysis ? 'Pictures' : 'Steps';
  $('[data-action="strip"] span').textContent = $('[data-tab-button="steps"]').textContent = name;
  for (const el of [$('[data-role="strip"]'), $('[data-action="strip"]')]) el.setAttribute('aria-label', name);
}

/** @param {string} id of a picture of Analysis */
function showStudy(id) {
  study = id;
  colors.tool.hide();
  analysisPanel.openGroup(id);
  $(`.step-strip [data-study="${id}"]`).scrollIntoView({ block: 'nearest' }); // chosen by key, it may be scrolled out
  remember();
  compose();
  refresh();
}

/** @param {string} v */
function setView(v) {
  if (SHADES.includes(v)) { shade = v; shown = 'shading'; } else { view = v; shown = 'result'; }
  ownLayers = null;
  remember();
  if (needsColors() && info && !info.pictures.includes('colors')) draw(); else { compose(); resultThumb(); shadeThumb(); }
  refresh();
}

/** @param {string} id */
function showStep(id) {
  shown = id;
  ownLayers = null;
  panel.openGroup(id);
  $(`.step-strip [data-step="${id}"]`).scrollIntoView({ block: 'nearest' }); // chosen by key, it may be scrolled out
  compose();
  refresh();
}

// ==========================================================================
// Section: opening a card
// ==========================================================================

/** The palette with the pens of saved settings: the same one, or they become one of their own. @param {Settings} settings gets its id @param {any} saved @returns {Promise<string>} the name of a new one */
async function fitPens(settings, saved) {
  if (!usesPens(settings)) return '';
  await askPalettes();
  try {
    const { id, added } = palettes.fitting(settings.palette, String(saved.palette_name || ''), saved.pens);
    settings.palette = id;
    return added;
  } catch { settings.palette = ''; return ''; } // no valid pens: numbers only
}

/** The settings and the view of the page. */
const presetNow = () => {
  const p = palettes.get(history.state.palette);
  return { settings: presetOfPage(history.state, p && { name: p.name, colors: palettes.pens(p.id) }),
    view: viewOfPage({ view: shown === 'shading' && !ownLayers ? shade : view, below, layers: ownLayers, mark_poor: history.state.mark_poor, guides, mirrors }) };
};

/**
 * Settings and view of a preset. What belongs to the card stays: its marks and a frame set by hand.
 * @param {import('../lib/presets.js').Parts} parts @param {string} label of the step @param {import('../lib/presets.js').Preset | null} preset
 */
async function applyPreset(parts, label, preset) {
  const { settings, view: look } = parts, next = settings ? fromRecord(settings, false).settings : { ...history.state };
  const added = settings ? await fitPens(next, settings) : '', now = history.state;
  next.marks = now.marks;
  if (Array.isArray(now.window)) next.window = now.window;
  next.mark_poor = look ? look.mark_poor : now.mark_poor;
  if (!same(next, now)) history.set(next, label, 'preset');
  if (settings) {
    shown = next.numbers ? 'numbers' : 'result';
    ownLayers = null;
    if (preset?.maker) loaded = { app: 'lineart', maker: preset.maker, name: '', sha256: '', size: [0, 0], created: '', settings }; // of no picture: only what can be said about any
  }
  if (look) {
    if (SHADES.includes(look.view)) { shade = look.view; shown = 'shading'; } else { view = look.view; if (shown !== 'numbers') shown = 'result'; }
    ({ below, layers: ownLayers } = look);
    guides = [...look.guides];
    mirrors = readGuides({ mirrors: { ...mirrors, ...Object.fromEntries(guides.map((g) => [g, 'off'])), ...look.mirrors } }).mirrors;
    if (guides.length) showOverlay(true);
  }
  remember();
  compose();
  void draw(); // the message does not wait for it
  return added ? `Its pens are here now as the palette ${added}.` : '';
}

/**
 * Use settings of a file or of a kept drawing. Those from before are one undo away.
 * Flow:
 *   1. What belongs to one picture, its marks and its frame, only counts for the same one.
 *   2. The pens: the same palette, or they become one of their own.
 *   3. Set them, and say so; for the same picture also the mode that they were saved in. Whether the drawing may differ is said when it is there (`compute`), as that depends on the models.
 * @param {any} record @param {string} from see `takenText` @param {boolean} own for the open picture
 */
async function takeSettings(record, from, own) {
  // 1. the picture
  const { settings, left: others } = fromRecord(record.settings, own), picks = readPicks(record.view).length;
  const left = [others, !own && picks ? 'the picked colours' : ''].filter(Boolean).join(', ');

  // 2. the pens
  const added = await fitPens(settings, record.settings);

  // 3. the settings
  settings.mark_poor = history.state.mark_poor; // only on the screen
  const changed = !same(settings, history.state);
  history.set(settings, `settings ${from}`, 'restore');
  loaded = record;
  shown = settings.numbers ? 'numbers' : 'result';
  ownLayers = null;
  const lines = readGuides(record.view);
  if (lines.guides.length) { guides = lines.guides; mirrors = readGuides({ mirrors: { ...mirrors, ...Object.fromEntries(guides.map((g) => [g, 'off'])), ...lines.mirrors } }).mirrors; }
  if (own) {
    const saved = readView(record.view);
    if (saved.mode === 'analysis') study = saved.study;
    if (picks) { colors.open(record.view); keptPicks = colors.key; }
    modeSwitch.set(saved.mode);
    setMode(saved.mode);
  }
  toasts.show(`${takenText({ from, changed, left })}${added ? ` Its pens are here now as the palette ${added}.` : ''}`, 'ok', 8000);
}

/** A picture, settings, or both in one drop. @param {File[]} files */
async function openFiles(files) {
  const others = await presets.takeFiles(files);
  if (!others.length) return;
  const { image, attached, unusable } = await sortFiles('lineart', others, card && { name: card.name, sha256: card.sha });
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
  colors.open();
  keptPicks = colors.key;
  startedFrom = kept?.id;
  loaded = null;
  const mine = card, fresh = attached.find((a) => !a.used), { record, kind } = kept?.made || {};
  if (record) {
    await takeSettings(record, `of ${kept?.name}`, true);
    if (kind === 'colors') view = 'colors';
  } else if (fresh) { await takeSettings(fresh.record, `from ${fresh.file || 'the JSON file'}`, fresh.match === 'sha256'); taken?.(); }
  if (card !== mine) return; // another one was opened meanwhile
  const first = history.state.numbers ? 'numbers' : 'result'; // what is ticked is also shown
  if (shown !== first) { shown = first; ownLayers = null; }
  if (record && kind && SHADES.includes(kind)) { shown = 'shading'; shade = kind; }
  if (record && kind === 'picks') { study = 'card'; if (mode !== 'analysis') setMode('analysis'); side.show('colors'); }
  clearThumbs();
  thumb('study-card', bitmap);
  compose();
  refresh();
  await draw();
}

// ==========================================================================
// Section: drawing
// ==========================================================================

let timer = 0;
/** @type {Promise<any> | null} */ let ensuring = null;

const needsColors = () => mode === 'lineart' && (shown === 'colors' || (shown === 'result' && view === 'colors') || (shown === 'shading' && shade === 'light') || byNumbers() || !!(ownLayers && (ownLayers.flat || ownLayers.light)));

/** The pictures of the composition are there; they need a run of their own, with the depth model. */
const composed = () => !!info && info.pictures.includes('study_planes');
const needsComposition = () => mode === 'analysis' && !!STUDIES.find((s) => s.id === study)?.composed;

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
 *   4. The pictures of Analysis if it is open, then those of all steps for the strip, with the flat colours if they were not needed before.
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
    let next = await engine.run(c, options, needsColors(), needsComposition());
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
    const analysis = mode === 'analysis';
    if (!info.pictures.includes('colors') || (analysis && !composed())) {
      phase = analysis ? 'Pictures…' : 'Colours…';
      refresh();
      next = await engine.run(c, options, true, analysis);
      if (outdated() || next.superseded) return;
      if (!next.error) info = next;
    }
    if (analysis) { await studyThumbs(); if (outdated()) return; }
    for (const s of STEPS) {
      if (s.id === 'numbers' && history.state.numbers) { phase = 'Numbers…'; refresh(); }
      if (s.id === 'result') { await resultThumb(); if (outdated()) return; continue; }
      if (s.id === 'shading') { await shadeThumb(); if (outdated()) return; continue; }
      const image = info.pictures.includes(s.thumb) && (s.id !== 'numbers' || history.state.numbers) ? await picture(s.thumb) : null;
      if (outdated()) return;
      thumb(s.id, image);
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
  if (shown === 'shading') return { [shade]: 1 };
  const { tones_as_colors: toned, light_on_colors: lit } = history.state;
  if (['result', 'numbers'].includes(shown)) return view === 'colors' ? { [lit ? 'light' : toned ? 'tones' : 'flat']: 1, result: 1 } : { ...(below ? { art: below } : {}), result: 1 };
  return /** @type {Record<string, Record<string, number>>} */ ({ card: { art: 1 }, text: { filled: 1 }, subject: { filled: 1, subject: 1 }, colors: { flat: 1 }, lines: { lines: 1 } })[shown];
}

let composing = 0;
let fetching = false; // pictures for the stage; colour by numbers takes a few seconds
/** Put the pictures of the shown step on the stage; the old ones stay until the new ones are there. */
async function compose() {
  const mine = ++composing;
  if (fetching) { fetching = false; refresh(); } // an earlier call was overtaken: it no longer resets this itself
  if (!card) return;
  const marks = mode === 'analysis' ? [] : history.state.marks; // there a click has another meaning
  const whole = { layers: [{ image: card.bitmap, opacity: 1 }], box: WHOLE };
  if (!info) { stage.show({ panes: [whole], frame: null, marks }); return; }
  const by = ownLayers || mode === 'analysis' ? '' : byNumbers() ? 'numbers' : ['result', 'numbers'].includes(shown) ? view : '';
  const looking = mode === 'analysis' ? STUDIES.find((s) => s.id === study) : null, looked = looking?.thumb || '';
  if (mode === 'analysis' ? !looked : !ownLayers && shown === 'card') { stage.show({ panes: [whole], frame: history.state.window ? info.art_window : null, fixed: mode === 'analysis' && !framing(), marks }); return; }

  const ORDER = ['art', 'filled', 'flat', 'tones', 'study_tones', 'layout', 'study_planes', 'study_shapes', 'study_lines', 'light', 'subject', 'edges', 'drawing', 'ink', 'borders', 'planes', 'lines', 'result', 'colors', 'numbers', 'poor'];
  const wanted = looked ? { [looked]: 1 } : by === 'colors' ? { colors: 1 } : by === 'numbers' ? { numbers: 1, ...(history.state.mark_poor ? { poor: 1 } : {}) } : currentLayers();
  const names = ORDER.filter((n) => /** @type {Record<string, number>} */ (wanted)[n] > 0 && info.pictures.includes(n));
  try {
    fetching = names.some((n) => !pictures.has(n));
    refresh();
    const images = await Promise.all(names.map(picture));
    const art = by === 'side' ? await picture('art') : null;
    if (mine !== composing || !info) return;
    const layers = images.map((image, i) => ({ image, opacity: /** @type {Record<string, number>} */ (wanted)[names[i]] }));
    if (!layers.length) return; // flat colours that are still to come
    const panes = [looking?.whole ? { layers, box: WHOLE } : looking?.composed ? { layers, box: info.study_window, ratio: images[0].height / images[0].width } : { layers, box: info.window, ratio: info.size[1] / info.size[0] }];
    if (art) panes.unshift({ layers: [{ image: art, opacity: 1 }], box: info.window, ratio: info.size[1] / info.size[0] });
    stage.show({ panes, frame: null, marks });
    if (peekKind) void highlightKind(peekKind); // the pointer is still on it
  } catch (err) {
    if (mine === composing) toasts.show(`Could not show the picture: ${/** @type {Error} */ (err).message}`, 'error');
  } finally {
    if (mine === composing) { fetching = false; refresh(); }
  }
}

let peekKind = ''; // the kind of area in Card layout that the pointer is on in the panel
/** @type {{canvas: HTMLCanvasElement, box: [number, number, number, number], of: any} | null} of: the pictures it belongs to */ let layoutCover = null;
/** @type {{of: any, svg: Promise<string>} | null} */ let layoutSVG = null;
/** Highlight a kind of area in Card layout, '' for none. @param {string} kind */
async function highlightKind(kind) {
  peekKind = kind;
  const of = pictures, color = LAYOUT_KINDS.find(([k]) => k === kind)?.[1];
  if (!color || !card || !info || study !== 'layout') { if (layoutCover) { layoutCover = null; stage.draw(); } return; }
  try {
    if (layoutSVG?.of !== of) layoutSVG = { of, svg: engine.svg(card, drawn, 'layout', DPI).then((b) => b.text()) };
    const canvas = coverOf(await layoutSVG.svg, color);
    if (peekKind !== kind || of !== pictures) return; // the pointer or the picture has changed meanwhile
    layoutCover = canvas && { canvas, box: [0, 0, 1, 1], of };
    stage.draw();
  } catch { layoutSVG = null; /* only a highlight; the picture itself reports errors */ }
}

/** @param {string} id of a step @param {ImageBitmap | null} image */
function thumb(id, image) {
  for (const cv of /** @type {NodeListOf<HTMLCanvasElement>} */ (document.querySelectorAll(`[data-thumb="${id}"]`))) {
    const w = 200, h = image ? Math.round(w * image.height / image.width) : w;
    cv.width = w; cv.height = h;
    const ctx = /** @type {CanvasRenderingContext2D} */ (cv.getContext('2d'));
    ctx.imageSmoothingQuality = 'high';
    if (!image) continue;
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, w, h);
    const filled = pictures.get('filled');
    if (id === 'subject' && filled) ctx.drawImage(filled, 0, 0, w, h); // the subject is a shade over it
    ctx.drawImage(image, 0, 0, w, h);
  }
}
/** The strip's picture of the result, with its colours if the view has them. */
async function resultThumb() {
  const name = view === 'colors' ? 'colors' : 'result', of = info;
  if (!of || !of.pictures.includes(name)) return;
  try {
    const image = await picture(name);
    if (of.pictures === info?.pictures && name === (view === 'colors' ? 'colors' : 'result')) thumb('result', image);
  } catch { /* the stage shows the same picture and reports it */ }
}
/** That of Shading: tones, or light and shadow while that is chosen. */
async function shadeThumb() {
  const name = shade, of = info;
  if (!of || !of.pictures.includes(name)) return;
  try {
    const image = await picture(name);
    if (of.pictures === info?.pictures && name === shade) thumb('shading', image);
  } catch { /* the stage reports it */ }
}
/** Those of Analysis. */
async function studyThumbs() {
  const of = info;
  for (const { id, thumb: name } of STUDIES) {
    if (!name || !of?.pictures.includes(name)) continue;
    try {
      const image = await picture(name);
      if (of.pictures === info?.pictures) thumb(`study-${id}`, image);
    } catch { /* the stage reports it */ }
  }
}
const clearThumbs = () => { STEPS.forEach((s) => thumb(s.id, null)); STUDIES.forEach((s) => thumb(`study-${s.id}`, null)); };

// ==========================================================================
// Section: saving
// ==========================================================================

/** What Save: Settings writes, and what is kept with the drawing. @param {Card} c */
function savedRecord(c) {
  const p = palettes.get(history.state.palette), { depth, ...others } = info.maker.models || {}; // the depth only counts for Analysis
  return settingsRecord('lineart', { name: c.name, sha256: c.sha, size: [c.bitmap.width, c.bitmap.height] },
    toRecord(history.state, p && { name: p.name, colors: palettes.pens(p.id) }), mode === 'lineart' && depth ? { ...info.maker, models: others } : info.maker, { mode, study, ...(guides.length ? { guides, mirrors: Object.fromEntries(Object.entries(mirrors).filter(([g]) => guides.includes(g))) } : {}), ...colors.view });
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
  if (what === 'stats.json' || what.startsWith('picks.')) { await saveColors(what); return; }
  const [part, kind] = what.split('.'), name = part === 'tones' && mode === 'analysis' ? 'study_tones' : part;
  if (name === 'shown') {
    const image = stage.snapshot(), to = `${stem(card.name)}-shown.png`;
    if (!image) return;
    downloadBlob(await canvasPNG(image, DPI), to);
    toasts.show(`Saved ${to}`, 'ok');
    return;
  }
  if (name === 'numbers' && !history.state.numbers) { showStep('numbers'); toasts.show(`Switch on Colour by numbers first (step ${numberOf('numbers')}).`); return; }
  const file = `${stem(card.name)}-${FILE_PART[name]}.${kind}`;
  try {
    if (STUDIES.some((s) => s.composed && s.thumb === name) && !composed()) { // saved from the mode Line art
      const next = await engine.run(card, drawn, true, true);
      if (next.superseded) return;
      if (next.error) throw new Error(next.error);
      info = next;
    }
    const blob = kind === 'svg' ? await engine.svg(card, drawn, name, DPI) : await png(await picture(name));
    downloadBlob(blob, file);
    toasts.show(`Saved ${file}`, 'ok');
  } catch (err) {
    toasts.show(`Could not save ${file}: ${/** @type {Error} */ (err).message}`, 'error', 9000);
  }
}

/** The colour card. @param {Card} c @returns {Promise<Blob>} */
function picksPNG(c) {
  const { list, paint } = colors.file([c.bitmap.width, c.bitmap.height]);
  return canvasPNG(colorCard(stem(c.name), list, paint), DPI);
}

/** What the tabs Statistics and Colours save. @param {string} what */
async function saveColors(what) {
  const c = /** @type {Card} */ (card), record = savedRecord(c);
  if (what === 'stats.json') {
    const { settings: _, view: __, ...about } = record, to = `${stem(c.name)}-statistics.json`;
    downloadJSON({ ...about, statistics: colors.statistics() }, to);
    toasts.show(`Saved ${to}`, 'ok');
    return;
  }
  if (!colors.count) { toasts.show('No colours are picked yet: click on the picture in Analysis.'); return; }
  const to = `${stem(c.name)}-picked-colours.${what.split('.')[1]}`;
  if (what === 'picks.png') downloadBlob(await picksPNG(c), to);
  else { downloadJSON({ ...record, view: { ...record.view, mode: 'analysis' }, picked: colors.file([c.bitmap.width, c.bitmap.height]).list }, to); keptPicks = colors.key; }
  toasts.show(`Saved ${to}`, 'ok');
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
  handed = mode === 'analysis' && side.current === 'colors' && colors.count ? 'picks' : '';
  if (handed) {
    const c = card;
    return { what: KINDS.picks[0], noun: 'colours', source: c.file, from: startedFrom, made: { record: savedRecord(c), kind: 'picks', key: colors.key, label: KINDS.picks[1] },
      file: async () => new File([await picksPNG(c)], `${stem(c.name)}-picked-colours.png`, { type: 'image/png' }) };
  }
  if (mode === 'analysis' && study === 'card') { const { file } = card; return { what: 'The card', noun: 'card', source: file, made: null, file: async () => file }; }
  const kind = mode === 'analysis' ? STUDIES.find((s) => s.id === study)?.thumb || 'study_tones' : byNumbers() ? 'numbers' : shown === 'shading' ? shade : shown === 'result' && view === 'colors' ? 'colors' : 'result', { file, name } = card;
  return {
    what: KINDS[kind][0], noun: 'drawing', source: file, from: startedFrom,
    made: { record: savedRecord(card), kind, key: JSON.stringify(optionsOf(kind, drawn)), label: KINDS[kind][1] },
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
  const eye = eyeMenu.main, looking = mode === 'analysis', visible = overlayShown(), tagged = looking ? 'markers of the picked colours' : 'marks on the picture', current = guides.at(-1), ways = mirrorsFor(current);
  modeSwitch.set(mode);
  eyeMenu.setDisabled(!card);
  eye.parentElement.classList.toggle('combo-button--pressed', !visible);
  eye.parentElement.classList.toggle('combo-button--filtered', visible && !tags); // a dashed strike: a part is hidden
  eye.setAttribute('aria-pressed', String(!visible));
  eye.title = `${visible ? 'Hide' : 'Show'} the ${guides.length ? `${tagged} and the guides` : tagged} (H)${visible && !tags ? `. Hidden by ▾: ${tagged}` : ''}`;
  eye.setAttribute('aria-label', eye.title);
  $('[data-role="marks"]').hidden = !marksShown || !tags || looking;
  $('[data-combo="mirror"]').hidden = !guides.length || !visible;
  mirrorCombo.setOptions(ways, `Mirror ${(GUIDES.find((g) => g.value === current)?.label || '').replace(/^[A-Z](?=[a-z])/, (c) => c.toLowerCase())}`.trim(), menuIcon('overlay', current || ''));
  mirrorCombo.set((current && mirrors[current]) || 'off');
  mirrorCombo.setDisabled(!card || ways.length < 2);
  viewCombo.set(shown === 'shading' && !ownLayers ? shade : view);
  clickCombo.set(clicks);
  pickCombo.set(picking);
  $('[data-role="marks"]').classList.toggle('lineart-stage__marks--off', clicks === 'off' || stage.measuring.on);
  for (const c of [viewCombo, clickCombo]) c.setDisabled(!card);
  pickCombo.setDisabled(!card || framing());
  $('.toolbar [data-combo="pick"]').title = framing() ? 'While the frame can be dragged, a click picks no colour. The tabs Statistics and Colours, or another picture, end that.' : '';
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
  fitToolbar($('.toolbar'));

  // stage
  $('[data-role="empty"]').hidden = !!card;
  $('[data-action="start"]').hidden = !card || !!info || working;
  updateBusyLabel($('[data-role="busy"]'), { busy: working || fetching, text: phase || 'Drawing…', loading: loading ? s.progress : null });

  // steps
  $('[data-role="strip"]').classList.toggle('step-strip--folded', !strip);
  $('[data-action="strip"]').setAttribute('aria-expanded', String(strip));
  $('[data-action="strip"]').title = strip ? 'Hide the pictures' : 'Show the pictures';
  for (const b of /** @type {NodeListOf<HTMLButtonElement>} */ (document.querySelectorAll('.step-strip__step'))) {
    b.disabled = !info;
    const on = b.dataset.study ? b.dataset.study === study : !ownLayers && b.dataset.step === shown;
    b.classList.toggle('step-strip__step--off', b.dataset.step === 'numbers' && !history.state.numbers);
    b.classList.toggle('step-strip__step--on', on);
    b.setAttribute('aria-pressed', String(on));
  }

  panel.update({ settings: history.state, shade, below, info, layers: currentLayers(), canModels: true,
    palettes: palettes.all(history.state.palette), pens: palettes.pens(history.state.palette).length, legend });
  analysisPanel.update({ settings: history.state, info });
  colors.update();
  stage.draw(); // the highlighting may have changed
  stage.measuring.update();
  statusBar.update(stage.measuring.hints || (!card ? [[{ text: 'Open, drop or paste a flat card image' }], [{ kbd: 'Ctrl' }, { text: '+' }, { kbd: 'O' }]]
    : mode === 'analysis' ? [[{ text: framing() ? 'Drag the frame to change the part of the card' : picking === 'off' ? 'Click: off' : 'Click: pick a colour' }],
      ...(framing() || picking === 'off' ? [] : [[{ kbd: 'Shift' }, { text: ' + wheel: sampled area' }]]), ...(colors.count > 1 ? [[{ kbd: '←' }, { text: ' ' }, { kbd: '→' }, { text: ' picked colours' }]] : []), [{ text: 'drag: move' }], [{ text: 'wheel: zoom' }], [{ kbd: 'A' }, { text: ' line art' }], [{ kbd: 'M' }, { text: ' measure' }]]
    : [[{ text: !ownLayers && shown === 'card' && history.state.window ? 'Drag the frame to change the part that is drawn'
      : clicks === 'off' ? 'Click: off' : `Click: ${clicks === 'subject' ? 'add an object to the subject' : clicks === 'background' ? 'put an object into the background' : 'remove an object'}` }],
    [{ text: 'drag: move' }], [{ text: 'wheel: zoom' }], [{ kbd: '1' }, { text: ' to ' }, { kbd: String(STEPS.length) }, { text: ' steps' }], [{ kbd: 'V' }, { text: ' view' }], [{ kbd: 'M' }, { text: ' measure' }]]));
  hints.update();
}

/** The name of a menu entry with its icon. @param {string} menu @param {string} value @param {string} label */
const entry = (menu, value, label) => `<span class="help__entry">${menuIcon(menu, value)}<i>${label}</i></span>`;
const HELP = `<div class="help"><div class="help__column">
  <p class="help__intro">Turns a flat card into a drawing to print and colour in. It draws what the card shows; it does not complete what the text or the frame covers.</p>
  <h3 class="help__heading">In short</h3><ul class="help__list help__list--plain">
  <li><b class="help__button">Line art</b> <b class="help__button">Analysis</b>: two modes for the same card. <i>Line art</i> makes the drawing; <i>Analysis</i> has pictures to look at. The part of the card, the removed text and the subject count for both.</li>
  <li>Start with a preset and the sliders at the top. The steps below them are for more control.</li>
  <li>A click on a step's picture shows that step and opens its settings. Changing a setting shows its own step if the shown one does not depend on it.</li>
  <li>Click: ${entry('click', 'subject', 'Subject')} adds an object to the subject, ${entry('click', 'background', 'Background')} takes it out, ${entry('click', 'remove', 'Remove')} deletes it from the picture. A click on a mark removes the mark. ${entry('click', 'off', 'Off')} switches all of this off. The eye hides the marks and the guides on the picture; the marks still count, and the next one you add shows them again.</li>
  <li>View: ${entry('view', 'result', 'Result')} is the drawing, ${entry('view', 'side', 'Side by side')} has the art beside it, ${entry('view', 'colors', 'Colours and lines')} puts it on the flat colours. <i>Join colours within the lines</i> (step ${numberOf('result')}) makes larger, flatter areas there and in <i>Colour by numbers</i>.</li>
  <li><i>Shading</i> (step ${numberOf('shading')}) has two pictures. ${entry('view', 'tones', 'Tones')} is the card in a few greys; with <i>Use the tones as colours</i> you colour it in greys. ${entry('view', 'light', 'Light and shadow')} shows where something is lighter or darker than its own colour:
    a place for a white pen, or for a second layer of the same pen. Switches show it on <i>Colours and lines</i> and on <i>Colour by numbers</i>.</li>
  <li><i>Tones</i> in <b class="help__button">Analysis</b> have settings of their own, so that trying them changes no drawing. <i>Use in line art</i> and <i>Take from Analysis</i> copy them; the buttons show while the two differ.</li>
  <li><i>Card layout</i> in <b class="help__button">Analysis</b> shows where border, art, texts, icons and stamps are, as flat areas of the full card, as far as the card is recognised. Point at a kind in its settings to highlight it, click to hide or show it, also in what is saved.</li>
  <li><i>Planes</i>, <i>Basic shapes</i> and <i>Main lines</i> in <b class="help__button">Analysis</b> show how the picture is built: what is far (light) and near (dark), the simple shapes in it, and its longest lines. They help to start a sketch. Of a full card they show the art window. The depth model makes the planes better; wrong ones can often be corrected by marking the subject.</li>
  <li><b class="help__button">Analysis</b>: a click picks a colour. The loupe shows the sampled area, whose average counts; its size is a slider in the tab <i>Colours</i>, for the chosen colour, or for the next ones if none is chosen (a second click deselects). There are also the closest names or pens in per cent (100 % is the same colour, below 55 % is a poor match), and <i>Highlight it</i>, which shows where on the card that colour is.
    While the part of the card is set by hand, the frame comes first and a click picks nothing.</li>
  <li>The tab <i>Statistics</i> has brightness, channels, hues and the main colours of the card. Point at a main colour to see where it is, click to keep that; picked colours work in the same way. <i>Leave out fringes</i> hides thin edges and specks of a colour there.</li>
  <li>Picked colours can be saved as a colour card or as JSON, which brings them back on their card, and be kept in the library with <i>Continue in</i> while the tab <i>Colours</i> is open.</li>
  <li>The full card is drawn. To draw only a part, choose the art window or a frame of your own in step 1 and drag its sides.</li>
  <li><i>Colour by numbers</i> (step ${numberOf('numbers')}) makes a page with a number in every area and a legend. The number of a very small area is beside it, with a line to it.
    With a palette of pens the legend says which pen to take; <i>?</i> and stripes mark colours that no pen comes close to.
    <i>Colour it in</i> shows how the finished page will look, and without <i>Show the numbers</i> the legend is a plain palette. What is saved looks the same, but without the stripes.</li>
  <li>The eye's <b class="help__button">▾</b> also lays guides over the picture: ${GUIDES.map((g) => entry('overlay', g.value, g.label)).join(', ')}. They stand on the art window or the chosen frame. <i>Mirror</i> turns the one that you switched on last, where that makes a difference; the others keep theirs. For an earlier one, switch it off and on again.</li>
  <li><i>Save: Picture as shown</i> is what you see, also with your own layers and the guides. The other pictures are saved without guides.</li>
  <li><i>Save: Settings</i> writes them as JSON, with the marks, the frame and the pens. Open or drop that file here to use them again; for another card without marks and frame. In the library every drawing keeps its settings: open it in line art to get its card with them.</li>
    ${presetsHelp('the settings of all steps', '<i>Apply</i> takes everything, its <b class="help__button">▾</b> only the changed settings, so that presets can be combined. Marks and a frame set by hand stay. ')}
    ${CONTINUE_HELP}</ul></div>
  <div class="help__column">${measureHelp(' of the opened card (also when the drawing is larger, and in both pictures of <i>Side by side</i>), and how far from the edge of the card.')}
  <h3 class="help__heading">Mouse and keys</h3><ul class="help__list help__list--plain">
  <li>Click marks an object, or picks a colour in Analysis · drag or two fingers move · wheel or pinch zooms · <kbd>F</kbd> fits</li>
  <li><kbd>1</kbd> to <kbd>${STEPS.length}</kbd> steps · <kbd>A</kbd> line art / analysis · <kbd>H</kbd> hide what lies over the picture: marks, picked colours, guides · <kbd>V</kbd> view · <kbd>K</kbd> what a click does · <kbd>R</kbd> presets · <kbd>P</kbd> side panel</li>
  <li>Analysis: <kbd>Shift</kbd> + wheel sampled area of the next colours, or of the chosen one over its marker · <kbd>←</kbd> <kbd>→</kbd> picked colours, while <i>Statistics</i> or <i>Colours</i> is open</li>
  <li><kbd>Ctrl</kbd>+<kbd>O</kbd> open · <kbd>Ctrl</kbd>+<kbd>S</kbd> save · <kbd>I</kbd> continue in · <kbd>Ctrl</kbd>+<kbd>Z</kbd> / <kbd>Ctrl</kbd>+<kbd>Y</kbd> undo / redo</li>
  <li>A tap on <kbd>Alt</kbd> shows the keys on the buttons</li></ul></div></div>`;

/** @type {any} */ let about = null;
/** @type {Record<string, () => void>} */
const ACTIONS = {
  open: () => $('[data-role="file"]').click(),
  undo: () => step('undo'),
  redo: () => step('redo'),
  start: () => { draw(); },
  'marks-toggle': () => {
    showOverlay(!overlayShown());
    colors.tool.hide();
    remember();
    refresh();
  },
  strip: () => { strip = !strip; remember(); refresh(); },
  help: () => { dialog.info('Line art', HELP); },
  about: () => { openAbout(about); },
};
document.addEventListener('click', (e) => {
  const el = /** @type {HTMLElement} */ (e.target);
  const action = /** @type {HTMLElement | null} */ (el.closest('[data-action]')), at = /** @type {HTMLElement | null} */ (el.closest('.step-strip__step'));
  if (action && ACTIONS[action.dataset.action || '']) ACTIONS[action.dataset.action || '']();
  if (at) { if (at.dataset.study) showStudy(at.dataset.study); else showStep(at.dataset.step || ''); }
});
for (const role of ['settings', 'study-settings']) $(`[data-role="${role}"]`).addEventListener('toggle', remember, true);

acceptFiles($('[data-role="stage"]'), $('[data-role="file"]'), (files) => { void openFiles(files); });
$('[data-role="palette-file"]').addEventListener('change', (/** @type {Event} */ e) => {
  const input = /** @type {HTMLInputElement} */ (e.target);
  if (input.files?.[0]) loadPalette(input.files[0]);
  input.value = '';
});

addEventListener('resize', () => fitToolbar($('.toolbar')));
addEventListener('keydown', (e) => {
  const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (document.querySelector('dialog[open]')) return;
  const inSlider = e.target instanceof HTMLInputElement && e.target.type !== 'text'; // sliders and boxes use no letters
  if (keysTaken(e.target) && !inSlider && !mod) return;
  if (mod && (k === 'z' || k === 'y')) { e.preventDefault(); step(k === 'y' || e.shiftKey ? 'redo' : 'undo'); return; }
  if (stage.measuring.onKey(e)) return;
  if (mode === 'analysis' && ['stats', 'colors'].includes(side.current) && colors.onKey(e)) return;
  if (e.key === '?') { ACTIONS.help(); return; }
  if (!mod && !e.altKey && (k === '+' || k === '-')) { stage.zoom(k === '+' ? 1.25 : 0.8); return; }
  const button = buttonForKey(e, KEYS);
  if (!button) return;
  e.preventDefault();
  if (!button.disabled && !button.closest('[hidden]')) button.click(); // hidden: it belongs to the other mode
});
const hints = createKeyHints(KEYS);

offerUpdates($('[data-role="toasts"]'));
mountAbout($('[data-role="about"]')).then((a) => { about = a; });
if (mode === 'analysis') saveCombo.set('shown.png');
side.show('settings');
started = true;
showTabs();
engine.start();
void openItem('lineart', { open: openFile, toasts });
refresh();

/** For the end-to-end test and the console. */
/** @type {any} */ (globalThis).CS = { lineart: { openFile, engine, stage, measuring: stage.measuring, engineMenu: chip.popup, get info() { return info; }, get working() { return working || fetching; }, get settings() { return history.state; },
  get shown() { return shown; }, get view() { return view; }, get shade() { return shade; }, get mode() { return mode; }, get study() { return study; }, get marksShown() { return marksShown; }, get picksShown() { return picksShown; }, get tags() { return tags; }, get guides() { return guides; }, get mirrors() { return mirrors; }, get layoutCover() { return !!layoutCover && layoutCover.of === pictures; }, get legend() { return legend; }, get colors() { return colors.state; }, palettes, get pictures() { return [...pictures.keys()]; } } };
