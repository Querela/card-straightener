// @ts-check
/* Composition: creates the store and the components, loads images, talks to the bridge,
 * restores and autosaves picks, and handles global keyboard shortcuts.
 */
import {
  adoptedState, bendRecord, cardOf, cornerRecord, CORNERS, createStore, derive, EDGES, fromPicks, initialState, measureJSON, measureText,
  picks as picksOf, placesCorner, statusHint,
} from './picker.js';
import { maker } from '../lib/maker.js';
import { doubts, findRecord, overlappingCard, parseCornerFile, quadIoU, recordPicks } from '../lib/records.js';
import {
  countPoints, createBridge, loadLocal, LOCAL_BRIDGE, localKey, probe, removeLocal, saveLocal, sha256,
} from '../lib/storage.js';
import { appLibrary, versionOf, versionsOf } from '../lib/library.js';
import { downloadBlob, downloadJSON, imagePNG, sourcePixels, stem } from '../lib/warp.js';
import { acceptFiles, anyPopupOpen, createAppSwitcher, createDialog, createSidePanel, createStatusBar, createToasts } from '../ui/components.js';
import { createContinueIn, forgetItem, idOf, openItem } from '../ui/handover.js';
import {
  AIDS, aidValue, createEdgePanel, createHelperPanel, createInfoPanel, createPhotoMeasurePanel, createCardPreview, createPreviewPanel, createRadialMenu,
  createStatusChip, createToolbar, helpHTML,
} from './ui.js';
import { createImageMinimap, createViewer } from './viewer.js';
import { createLayerPanel } from './layers.js';
import { createEdgeGridPanel } from './edgegrid.js';
import { createDetection } from './detection.js';
import { cleanParts, PRESET_DEFAULTS, SETTING_FIELDS, TOGETHER, VIEW_FIELDS, viewActions, viewOf } from './settings.js';
import { createPresets } from '../ui/presets.js';
import { buttonForKey, createKeyHints, keysTaken } from '../lib/keyhints.js';
import { BUTTON_KEYS } from './keyhints.js';
import { isImageFile, isJSONFile } from '../lib/share.js';
import { offerUpdates } from '../lib/update.js';
import { mountAbout, openAbout } from '../lib/about.js';
// The modules as namespaces, only for the window.CS hook at the end.
import * as geometry from '../lib/geometry.js';
import * as bend from '../lib/bend.js';
import * as picker from './picker.js';
import * as storage from '../lib/storage.js';
import * as warp from '../lib/warp.js';

/** @param {string} sel @returns {any} */
const $ = (sel) => document.querySelector(sel);

// ==========================================================================
// Section: state and image source
// ==========================================================================

const store = createStore();
/** @type {ImageBitmap | HTMLImageElement | null} */
let bitmap = null;
/** @type {any} */
let sourcePx = null;
/** @type {any[]} */
let bridgeImages = [];
let loadToken = 0; // ignores results of loads that were superseded
/** @type {Blob | null} the picture opened from disk (uploaded to the bridge on demand) */
let currentFile = null;
/** @type {File | null} the open picture as it goes into the library: the file, or what the backend sent */
let original = null;
/** @type {string | undefined} the kept card whose points were loaded or that was made last; what is changed is another version of it */
let startedFrom;
/** @type {{sha: string, promise: Promise<string>} | null} */
let uploading = null;
/** @type {{key: string, card: number, promise: Promise<void>} | null} the detection running (key: bridge path or sha:<sha256>; card: rank asked for) */
let detecting = null;
const NUDGE_GROUP_MS = 1000;
/** @type {{target: string, at: number} | null} the arrow-key nudges being grouped into one undo step */
let nudgeGroup = null;

const getImage = () => bitmap;
const getSource = () => (bitmap ? (sourcePx ||= sourcePixels(bitmap)) : null);

/** Decode a blob, applying EXIF orientation (ImageBitmap, or an <img> as fallback). @param {Blob} blob */
async function decode(blob) {
  try {
    return await createImageBitmap(blob, { imageOrientation: 'from-image' });
  } catch {
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.src = url;
    try { await img.decode(); } finally { setTimeout(() => URL.revokeObjectURL(url), 1000); }
    return img;
  }
}

/** @param {ImageBitmap | HTMLImageElement} img */
const dims = (img) => ('naturalWidth' in img ? { w: img.naturalWidth, h: img.naturalHeight } : { w: img.width, h: img.height });

// ==========================================================================
// Section: components
// ==========================================================================

const toasts = createToasts($('[data-role="toasts"]'));
const dialog = createDialog($('[data-role="dialog"]'));
createAppSwitcher($('[data-role="apps"]'), 'picker'); // the points are saved while they are placed: leaving loses nothing
const viewerRoot = $('[data-role="viewer"]');
const menu = createRadialMenu(viewerRoot, store);

const bridge = createBridge({
  onStatus(b) {
    const prev = store.getState().bridge.status;
    store.dispatch({ type: 'setBridge', bridge: b });
    if (b.status === 'connected' && prev !== 'connected') onBridgeConnected();
    if (b.status === 'static' && prev !== 'static') onStatic();
    if (det) det.refresh();
  },
});
/** @type {ReturnType<typeof createDetection> | null} where the detection runs (created below, after the dialogs) */
let det = null;

/** @type {any} */
let minimap = null;
/** @type {any} */
let measurePanel = null;
/** @type {any} */
let statusBar = null;
/** @type {any} the view (replaced on every pan and zoom) in which the menu of a point was opened */
let menuView = null;
const viewer = createViewer(viewerRoot, store, {
  getImage,
  getOverlays: () => layerPanel.overlays(),
  onTapHit: (/** @type {any} */ hit, /** @type {any} */ at) => { menuView = viewer.getView(); menu.open(hit, at); },
  isMenuOpen: anyPopupOpen,
  onTapEmpty: () => {
    if (menu.isOpen) { menu.close(); return true; }
    return false;
  },
  onHiddenTap: () => toasts.show('Points and lines are hidden: press H or the eye to edit them again.', 'info'),
  onViewChange: () => {
    if (minimap) minimap.update();
    if (measurePanel) measurePanel.update();
    if (menu.isOpen && viewer.getView() !== menuView) menu.close(); // the point has moved away from under it
  },
  onPointer: (/** @type {any} */ p) => { if (measurePanel) measurePanel.setPointer(p); },
  onHintContext: () => scheduleUI(),
});
minimap = createImageMinimap(viewerRoot, store, viewer, getImage);

const edgePanel = createEdgePanel($('[data-role="edges"]'), store, onAction);
const helperPanel = createHelperPanel($('[data-role="helpers"]'), store, onAction);
measurePanel = createPhotoMeasurePanel($('[data-role="measure"]'), store, onAction, () => viewer.getView().scale);
statusBar = createStatusBar($('[data-role="status"]'));
const toolbar = createToolbar($('[data-role="toolbar"]'), $('[data-role="busy"]'), store, onAction);
const continueIn = createContinueIn($('[data-combo="continue"]'), 'picker', { shown, toasts, onKept: (id) => { startedFrom = id; } });
const chip = createStatusChip($('.backend-group'), () => checkBridge(true), (v) => onChipMenu(v), chipMenu);
// the backend's list entry of the open image (by path, or by content for a file opened from disk): its source links
const info = createInfoPanel($('.info-panel'), (/** @type {any} */ im) => bridgeImages.find((e) => (im.path && e.path === im.path) || e.sha256 === im.sha256) || null);
const preview = createPreviewPanel($('.preview-panel'), store, getSource);
const mini = createCardPreview($('.mini-preview'), store, getSource, () => preview.bend());
$('[name="debend"]').addEventListener('change', () => mini.update()); // the mini preview follows Straighten bends
// the Edges tab: the straightened card's edges at the Output tab's width; a click shows the spot in the photo
const edgeGrid = createEdgeGridPanel($('.edge-grid-panel'), store, {
  getSource,
  getSettings: () => preview.settings(),
  onLocate: (/** @type {{x: number, y: number}} */ p) => viewer.zoomTo(Math.max(viewer.getView().scale, 4), p),
  onCopy: (/** @type {string} */ text) => copyText(text),
});
const layerPanel = createLayerPanel($('.layer-panel'), store, {
  onChange: () => viewer.requestDraw(),
  onError: (/** @type {string} */ msg) => toasts.show(msg, 'error'),
  layerURL: async (/** @type {any} */ hint, /** @type {string} */ name) => (hint.source === 'browser'
    ? need(det).local.layerURL(hint.key.slice(4), name) : bridge.layerURL(hint.key, name, hint.choice)),
  emptyText: (/** @type {any} */ s) => (detecting ? 'Waiting for the detection…'
    : s.detect.source === null ? 'Debug layers come with the detection, which needs the backend (card-straightener webapp): this page is served without it.'
      : 'Debug layers come with the detection: press Hint or Adopt.'),
});
det = createDetection({ store, bridge, dialog, toasts, onChange: () => scheduleUI(), onSettingsChanged: () => settingsChanged() });
store.dispatch({ type: 'setCards', look: need(det).lookForCards });
store.dispatch({ type: 'setDetect', detect: { check: need(det).check, official: need(det).official } });
// the info panel's Cards row (plan 20): choose a card, show the other cards, single card mode
$('.info-panel').addEventListener('click', (/** @type {Event} */ e) => {
  const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
  if (el) onAction(/** @type {string} */ (el.dataset.action), el, el.dataset.value);
});

const presets = createPresets($('[data-action="presets"]'), {
  app: 'picker', name: 'Corner picker', dialog, toasts, fields: SETTING_FIELDS, viewFields: VIEW_FIELDS, together: TOGETHER, defaults: PRESET_DEFAULTS,
  current: () => ({ settings: { cards: need(det).lookForCards, check: need(det).check, official: need(det).official, occlusion: need(det).occlusion, ...preview.choices() }, view: viewOf(store.getState()) }),
  clean: cleanParts, apply: applyPreset, maker: () => maker('picker'),
  shown: 'Lines, aid, live preview, hidden points and lines, which cards', left: 'Points and guides belong to this picture and are not saved. Optional models are not either, as they need a download.',
});

/**
 * Settings and view of a preset; the points stay as they are. A setting of the detection that a shown result depends on runs it again, once for all of them.
 * @param {import('../lib/presets.js').Parts} parts
 */
function applyPreset({ settings, view }) {
  if (settings) {
    const d = need(det), { hint, image } = store.getState();
    const look = d.lookForCards !== settings.cards, designs = d.official !== settings.official || d.check !== settings.check, occlusion = d.occlusion !== settings.occlusion;
    d.lookForCards = settings.cards;
    d.check = settings.check;
    d.official = settings.official;
    d.occlusion = settings.occlusion;
    store.dispatch({ type: 'setCards', look: settings.cards });
    store.dispatch({ type: 'setDetect', detect: { check: settings.check, official: settings.official } });
    if (occlusion) settingsChanged();
    if (image && hint && (designs || (look && !hint.error))) void detectAgain(); // as with the switches in the Info tab
    preview.setFields(settings);
    edgeGrid.update();
  }
  if (view) for (const action of viewActions(store.getState(), view)) store.dispatch(action);
  mini.update();
}

/** The settings of the browser detection changed (models, occlusion): the open picture's result is from
 * before, so Detect is highlighted (it runs only when asked). */
function settingsChanged() {
  const s = store.getState();
  if (s.hint && s.hint.source === 'browser') store.dispatch({ type: 'setDetect', detect: { stale: true } });
}

/** @template T @param {T | null} x @returns {T} */
function need(x) {
  if (!x) throw new Error('not initialised');
  return x;
}
const side = createSidePanel($('[data-role="side"]'), (/** @type {string} */ tab) => {
  preview.setVisible(tab === 'output');
  edgeGrid.setVisible(tab === 'edges');
  scheduleUI();
});

/** The panels stand below each other: edges, helpers, measuring. One that was moved by hand stays where it is. */
function stackPanels() {
  /** @type {HTMLElement | null} */
  let above = null;
  for (const panel of ['edges', 'helpers', 'measure'].map((role) => $(`[data-role="${role}"]`))) {
    if (panel.hidden || panel.dataset.moved) continue;
    if (above || panel.dataset.role !== 'edges') panel.style.top = above ? `${above.offsetTop + above.offsetHeight + 6}px` : '';
    above = panel;
  }
}
const panelSizes = new ResizeObserver(() => stackPanels()); // they wrap on narrow screens
for (const role of ['edges', 'helpers']) panelSizes.observe($(`[data-role="${role}"]`));

// DOM updates are batched per frame (the canvas has its own loop)
let uiFrame = 0;
function scheduleUI() {
  if (!uiFrame) uiFrame = requestAnimationFrame(updateUI);
}
function updateUI() {
  uiFrame = 0;
  const s = store.getState();
  toolbar.update(s);
  continueIn.setDisabled(!canStraighten(s));
  edgePanel.update();
  helperPanel.update();
  measurePanel.update();
  statusBar.update(statusHint(s, viewer.getHintContext()));
  stackPanels();
  chip.update(s);
  if (side.current === 'info') info.update(s);
  if (side.current === 'layers') layerPanel.update(s);
  $('[data-role="empty"]').hidden = !!s.image;
  $('[data-role="hidden-badge"]').hidden = !s.image || s.showPicks;
  keyHints.update();
}

store.subscribe((/** @type {any} */ s, /** @type {any} */ prev, /** @type {any} */ action) => {
  if (!action || !action.nudge) nudgeGroup = null; // anything else (an undo too) ends the group
  scheduleUI();
  mini.update();
  const edited = s.points !== prev.points || s.pinned !== prev.pinned || s.arcs !== prev.arcs;
  if (edited || s.image !== prev.image) { preview.update(); edgeGrid.update(); }
  if (s.image && s.image === prev.image && edited) autosave();
  // a drag or an undo can move or remove the menu's point; measure mode edits nothing
  if (menu.isOpen && (edited || s.image !== prev.image || s.measure.on)) menu.close();
});

// ==========================================================================
// Section: loading images and restoring picks
// ==========================================================================

/** @param {any} info @param {ImageBitmap | HTMLImageElement} img */
function setImage(info, img) {
  flushAutosave(); // the last edit belongs to the image being left
  bitmap = img;
  sourcePx = null;
  layerPanel.clear();
  store.dispatch({ type: 'loadImage', image: info });
}

/**
 * @param {File} file @param {{offerRestore?: boolean} & Partial<import('../ui/handover.js').Arrived>} [opts] offerRestore: false when picks are imported right after;
 *   card: the one that is to be changed, kept in the library; attached, taken: JSON that came with the picture
 */
async function openFile(file, opts = {}) {
  const token = ++loadToken;
  try {
    const buf = await file.arrayBuffer();
    const [sha, img] = await Promise.all([sha256(buf), decode(file)]);
    if (token !== loadToken) return;
    const { w, h } = dims(img);
    currentFile = original = file;
    startedFrom = opts.card?.id;
    setImage({ name: file.name || 'pasted image', sha256: sha, width: w, height: h, source: 'file', path: null, orientation: 'browser' }, img);
    autoDetect();
    /** @type {any[]} */
    let annotations = [];
    if (bridge.connected) annotations = savedOf(await bridge.picks(sha).catch(() => ({ annotation: null })));
    if (token !== loadToken) return;
    store.dispatch({ type: 'setSavedCards', cards: annotations });
    const kept = await keptCards(file);
    if (token !== loadToken) return;
    if (opts.offerRestore !== false) {
      await offerRestore(sha, annotations, { kept, record: opts.card?.made?.record, attached: opts.attached });
      if (!opts.card && token === loadToken) opts.taken?.();
    }
  } catch (err) {
    toasts.show(`Could not open the image: ${/** @type {Error} */ (err).message}`, 'error', 6000);
  }
}

/** @param {string} path */
async function openBridgeImage(path) {
  if (!path) return;
  const token = ++loadToken;
  try {
    const entry = bridgeImages.find((im) => im.path === path) || (await refreshImages()).find((im) => im.path === path);
    if (!entry) throw new Error(`not offered by the backend: ${path}`);
    const blob = await bridge.image(path), img = await decode(blob);
    if (token !== loadToken) return;
    const { w, h } = dims(img);
    currentFile = null;
    original = new File([blob], `${stem(entry.name)}.png`, { type: 'image/png' }); // the backend sends every picture as PNG
    startedFrom = undefined;
    const file = original;
    setImage({ name: entry.name, sha256: entry.sha256, width: w, height: h, source: 'bridge', path, orientation: 'pipeline' }, img);
    history.replaceState(null, '', `?image=${encodeURIComponent(path)}`);
    autoDetect();
    store.dispatch({ type: 'setSavedCards', cards: savedOf(entry) });
    const kept = await keptCards(file);
    if (token !== loadToken) return;
    await offerRestore(entry.sha256, savedOf(entry), { kept });
  } catch (err) {
    toasts.show(`Could not open ${path}: ${/** @type {Error} */ (err).message}`, 'error', 6000);
  }
}

/** The current image's key for a source: its path on the bridge, or its content for the browser. @param {'bridge' | 'browser'} src */
function keyFor(src) {
  const s = store.getState();
  if (!s.image) return null;
  return src === 'browser' ? `sha:${s.image.sha256}` : s.image.path;
}

/**
 * Ask the pipeline for the detected quad, sides, warnings and layers (one run per image at a time).
 * The hint keeps its key and source, so a hint of another image or source is never shown.
 * `card`: which card of the photo (plan 20, rank; 1 = primary). Another card of the shown detection
 * does not detect again: the bridge caches the detection, the browser only re-runs the steps after it.
 * The hint keeps the choice (card, single card mode, check, official cards) for its outline and layers.
 * @param {string} key @param {'bridge' | 'browser'} src @param {number} [card]
 */
function detect(key, src, card = 1) {
  if (detecting && detecting.key === key && detecting.card === card) return detecting.promise;
  const prev = store.getState().hint;
  const reuse = src === 'browser' && prev && !prev.error && prev.key === key && prev.source === 'browser' && prev.card !== card;
  const choice = { card, single: !need(det).lookForCards, check: need(det).check, official: need(det).official };
  store.dispatch({ type: 'setHint', hint: null });
  /** @type {Promise<void> | undefined} */
  let promise; // declared first: the finally below compares against it
  promise = (async () => {
    try {
      const s = store.getState();
      const hint = src === 'bridge' ? await bridge.detect(key, choice)
        : reuse ? await need(det).select(key.slice(4), card)
          : await need(det).detect(key.slice(4), /** @type {ImageBitmap | HTMLImageElement} */ (bitmap), s.image ? s.image.name : 'picture', card);
      if (keyFor(src) === key) store.dispatch({ type: 'setHint', hint: { ...hint, key, source: src, choice } });
    } catch (err) {
      if (keyFor(src) === key) store.dispatch({ type: 'setHint', hint: { error: /** @type {Error} */ (err).message, layers: [], key, source: src } });
    } finally {
      if (detecting && detecting.promise === promise) detecting = null;
      if (!detecting) store.dispatch({ type: 'setDetect', detect: { running: false, step: '' } });
      scheduleUI();
    }
  })();
  detecting = { key, card, promise };
  layerPanel.clear(); // its images belong to the previous result
  store.dispatch({ type: 'setDetect', detect: { running: true, step: '', ...(src === 'browser' ? { stale: false } : {}) } });
  if (src === 'bridge') bridge.followSteps(key, () => !!detecting && detecting.promise === promise, (step) => store.dispatch({ type: 'setDetect', detect: { step } }));
  return promise;
}

/** Run the shown detection again, after one of its settings changed. */
async function detectAgain() {
  await onceAtATime('detect', async () => {
    const found = await detectionKey();
    if (!found) return;
    store.dispatch({ type: 'setHint', hint: null });
    await detect(found.key, found.src);
  });
}

/** Detect without asking on a connected backend (cheap there). In the browser it runs when asked: Detect
 * (highlighted while there is no current result), Hint or Adopt. */
function autoDetect() {
  if (need(det).source() === 'bridge' && bridge.connected) sendToBridge();
}

/** Hint and Adopt that wait for a detection (one each: a second click meanwhile only says so). @type {Set<string>} */
const waiting = new Set();

/** Run `fn` unless the same action already waits for the detection. @param {string} name @param {() => Promise<void>} fn */
async function onceAtATime(name, fn) {
  if (waiting.has(name)) { toasts.show('The detection is still running; this follows when it is done.', 'info'); return; }
  waiting.add(name);
  try { await fn(); } finally { waiting.delete(name); }
}

/** The source and key for a detection the user asked for (asks where needed: consent, backend gone). */
async function detectionKey() {
  const src = await need(det).ensure();
  if (!src) return null;
  const key = src === 'browser' ? keyFor('browser') : await ensureOnBridge();
  return key ? { key, src } : null;
}

/**
 * The current image's path on the bridge; a picture opened from disk is uploaded first.
 * @returns {Promise<string | null>} null without an image or backend
 */
async function ensureOnBridge() {
  const s = store.getState();
  if (!s.image) return null;
  if (s.image.path) return s.image.path;
  if (!currentFile || !(await requireBridge())) return null;
  const sha = s.image.sha256;
  if (!uploading || uploading.sha !== sha) {
    const file = currentFile;
    const promise = bridge.upload(file, s.image.name).then((r) => {
      const now = store.getState();
      if (now.image && now.image.sha256 === sha && !now.image.path) {
        store.dispatch({ type: 'setImagePath', path: r.path, uploaded: r.kept ? 'kept' : 'temporary' });
        if (r.kept) refreshImages();
      }
      return /** @type {string} */ (r.path);
    }).finally(() => { if (uploading && uploading.promise === promise) uploading = null; });
    uploading = { sha, promise };
  }
  try {
    return await uploading.promise;
  } catch (err) {
    toasts.show(`Could not send the picture to the backend: ${/** @type {Error} */ (err).message}`, 'error', 6000);
    return null;
  }
}

/** Upload a picture opened from disk and run the detection on it. */
async function sendToBridge() {
  const path = await ensureOnBridge();
  if (path) await detect(path, 'bridge');
}

/** @param {string} iso */
const when = (iso) => (iso ? new Date(iso).toLocaleString() : 'unknown date');

/** The saved cards of a bridge list entry or a /api/picks answer, by card id (plan 22). @param {any} x */
function savedOf(x) {
  if (!x) return [];
  const list = Array.isArray(x.annotations) ? x.annotations : x.annotation ? [x.annotation] : [];
  return list.filter((/** @type {any} */ r) => r && Array.isArray(r.quad)).sort((/** @type {any} */ a, /** @type {any} */ b) => cardOf(a) - cardOf(b));
}

/** The cards that were made from this photo and kept in the library, with the points of each. @param {File} photo @returns {Promise<Kept[]>} */
async function keptCards(photo) {
  try {
    const items = await (await appLibrary())?.items(), id = items?.length && await idOf(photo);
    return (items || []).flatMap((i) => (!i.removed && i.parent === id && i.made?.app === 'picker' && recordPicks(i.made.record)
      ? [{ id: i.id, version: versionOf(versionsOf(items || [], i), i), several: versionsOf(items || [], i).length > 1, record: i.made.record, card: i.made.card || 1, time: i.made.time }] : []));
  } catch {
    return []; // the picker works without the library
  }
}

/** @typedef {{id: string, version: number, several: boolean, record: any, card: number, time: string}} Kept several: there are other versions of this card */

/**
 * Offer earlier picks of the same image (same content hash): the local autosaves (one per card,
 * plan 22), the saved cards and those kept in the library; the newest is the default. Choosing one also sets the card being
 * edited. With `only` (Edit in the Saved cards list): that card's autosave and record, loaded
 * without asking when there is only one of them.
 * `record` is one of the kept cards, whose outline is to be changed: it is loaded without asking,
 * unless the last picks are not kept anywhere.
 * `attached`: JSON that came with the picture. What is new is the default, and loaded without asking if it is the only one
 * and surely belongs to this picture.
 * @param {string} sha @param {any[]} annotations the saved cards @param {{only?: number, kept?: Kept[], record?: any, attached?: import('../lib/library.js').Attachment[]}} [opts]
 * @returns {Promise<boolean>} whether something was loaded
 */
async function offerRestore(sha, annotations, { only, kept = [], record, attached = [] } = {}) {
  const saved = record ? [] : (annotations || []).filter((r) => only === undefined || cardOf(r) === only);
  const same = (/** @type {any} */ a, /** @type {any} */ b) => JSON.stringify(normalisePicks(a)) === JSON.stringify(normalisePicks(b));
  const several = (annotations || []).length > 1;
  const label = (/** @type {number | null} */ card) => (card === null ? 'a new card' : several || card > 1 ? `card ${card}` : '');
  /** @type {{label: string, value: string, primary?: boolean, time: number, picks?: any, apply: () => void}[]} */
  const options = [];
  /** @type {(number | null)[]} */
  const keys = only === undefined ? [null, ...new Set([1, ...saved.map(cardOf)])] : [only];
  for (const card of keys) {
    const local = loadLocal(localKey(sha, card));
    if (!local || countPoints(local) + Object.keys(local.pinned || {}).length === 0) continue;
    const rec = card === null ? null : saved.find((r) => cardOf(r) === card);
    if (rec && rec.points && same(local, rec)) continue; // = what was saved
    if (kept.some((k) => same(local, k.record))) continue;
    const which = label(card);
    options.push({ label: `My last picks (${which ? `${which}, ` : ''}${describePicks(local)}, ${when(local.savedAt)})`,
      value: `local:${card}`, time: Date.parse(local.savedAt) || 0, picks: local,
      apply: () => {
        store.dispatch({ type: 'setEditing', card: rec ? card : null }); // card 1's key also holds older autosaves of unsaved picks
        store.dispatch({ type: 'restorePicks', picks: local });
      } });
  }
  for (const rec of saved) {
    const card = cardOf(rec);
    const what = rec.points && countPoints(rec) ? describePicks(rec) : 'reference corners';
    const which = label(card);
    options.push({ label: `Saved ${which || 'annotation'} (${what}, ${rec.saved_at ? when(rec.saved_at) : rec.checked_by || 'checked'})`,
      value: `card:${card}`, time: Date.parse(rec.saved_at) || 0,
      apply: () => {
        store.dispatch({ type: 'setEditing', card });
        if (rec.points && countPoints(rec) > 0) store.dispatch({ type: 'restorePicks', picks: rec, dirty: false });
        else {
          store.dispatch({ type: 'adoptQuad', detected: false, quad: rec.quad.map((/** @type {number[]} */ p) => ({ x: p[0], y: p[1] })) });
          store.dispatch({ type: 'markSaved' });
        }
        toasts.show(which ? `Saved ${which} loaded: Annotate replaces it.` : 'Annotation loaded.', 'ok');
      } });
  }
  for (const [i, k] of kept.entries()) {
    if (record ? !same(k.record, record) : saved.some((r) => r.points && same(r, k.record))) continue;
    if (kept.slice(i + 1).some((e) => same(e.record, k.record))) continue; // a second version with other settings
    options.push({ label: `Kept in the library (${kept.some((x) => x.card !== k.card) ? `card ${k.card}, ` : ''}${k.several ? `version ${k.version}, ` : ''}${describePicks(k.record)}, ${when(k.time)})`,
      value: `kept:${i}`, time: Date.parse(k.time) || 0,
      apply: () => {
        startedFrom = k.id;
        store.dispatch({ type: 'setEditing', card: null }); // it is no annotation of the backend
        store.dispatch({ type: 'restorePicks', picks: k.record });
        preview.setFields(k.record.output);
      } });
  }
  /** @type {string[]} */ const warnings = [];
  for (const [i, a] of (record ? [] : attached).entries()) {
    const picks = recordPicks(a.record), image = store.getState().image;
    if (!picks || !image || options.some((o) => o.picks && same(o.picks, picks))) continue;
    if (!a.used) warnings.push(...doubts(a.record, a.match, image));
    const text = `${attached.length > 1 ? `card ${cardOf(a.record)}, ` : ''}${picks.fromQuad ? 'four corners' : describePicks(picks)}`, from = a.file || 'the JSON file';
    options.push({ label: `From ${from} (${text})`, value: `attached:${i}`, time: a.used ? 0 : Infinity, picks,
      apply: () => {
        store.dispatch({ type: 'restorePicks', picks, imported: true });
        toasts.show(`Imported ${text} from ${from}.`, 'ok');
      } });
  }
  if (!options.length) return false;
  options.sort((a, b) => (a.time === b.time ? 0 : b.time - a.time)); // Infinity - Infinity is no number
  options[0].primary = true;
  const news = options[0].time === Infinity && !warnings.length;
  if ((only !== undefined || record || news) && options.length === 1) { options[0].apply(); return true; }
  const choice = await dialog.ask({
    title: only === undefined ? (options.every((o) => o.value.startsWith('attached:')) ? 'Load points from JSON?' : 'Restore points?') : `Edit card ${only}`,
    message: only === undefined ? (options.every((o) => o.value.startsWith('attached:')) ? 'Points came with this image as JSON.' : 'This image was picked before (recognised by its content, whatever its file name).')
      : 'Your last picks of this card differ from the saved ones. Which do you want to edit?',
    warnings: [...new Set(warnings)],
    buttons: [...options.map(({ label: l, value, primary }) => ({ label: l, value, primary })),
      only === undefined ? { label: 'Start fresh', value: 'fresh' } : { label: 'Cancel', value: 'cancel' }],
  });
  const chosen = options.find((o) => o.value === choice);
  if (chosen) chosen.apply();
  return !!chosen;
}

/** "8 points + 1 pinned + 7 guides" @param {any} p picks */
function describePicks(p) {
  const pins = Object.values(p.pinned || {}).filter(Boolean).length;
  const g = normalisePicks(p).guides;
  const guides = countPoints({ points: g.bend }) + Object.keys(g.arc).length;
  return `${countPoints(p)} points${pins ? ` + ${pins} pinned` : ''}${guides ? ` + ${guides} guides` : ''}`;
}

/**
 * Import picks from a corner file (Save: JSON, or JSON Lines such as data/annotations.jsonl)
 * onto the open image: replace or add to the current picks, with a warning when the file
 * seems to belong to another image.
 * @param {File} file
 */
async function importPicks(file) {
  const s = store.getState();
  if (!s.image) {
    toasts.show(`Open the image first, then drop ${file.name} on it (or drop both together).`, 'info', 6000);
    return;
  }
  let found;
  try {
    found = findRecord(parseCornerFile(await file.text()), s.image);
  } catch (err) {
    toasts.show(`Could not read ${file.name}: ${/** @type {Error} */ (err).message}`, 'error', 6000);
    return;
  }
  if (!found) {
    toasts.show(`${file.name} holds no points or corners for ${s.image.name}.`, 'error', 6000);
    return;
  }
  const { record, picks, match } = found;
  const img = s.image;
  const warnings = doubts(record, match, img);
  const what = picks.fromQuad ? 'the four corners of a quad (placed as 2 points per edge)' : describePicks(picks);
  const date = record.created || record.saved_at;
  const current = picksOf(s);
  const currentN = countPoints(current) + Object.keys(current.pinned).length;
  let choice = 'replace';
  if (currentN > 0 || warnings.length) {
    choice = await dialog.ask({
      title: 'Import points?',
      message: `${file.name} holds ${what}${date ? `, from ${when(date)}` : ''}.`
        + (currentN > 0 ? ` The image already has ${describePicks(current)}: replace them, or add the imported ones?` : ''),
      warnings,
      buttons: currentN > 0
        ? [{ label: 'Replace', value: 'replace', primary: true }, { label: 'Add', value: 'add' }, { label: 'Cancel', value: '' }]
        : [{ label: 'Import', value: 'replace', primary: true }, { label: 'Cancel', value: '' }],
    });
  }
  const now = store.getState().image;
  if (!choice || !now || now.serial !== img.serial) return; // another image was opened meanwhile
  store.dispatch({ type: 'restorePicks', picks, imported: true, merge: choice === 'add' });
  toasts.show(`${choice === 'add' ? 'Added' : 'Imported'} ${what} from ${file.name}.`, 'ok');
}

/** Open an image and/or import a corner file (both may come in one drop); presets go into their list. @param {File[]} dropped */
async function openFiles(dropped) {
  const files = await presets.takeFiles(dropped);
  const image = files.find(isImageFile);
  if (image) forgetItem();
  const json = files.find(isJSONFile);
  if (image) await openFile(image, { offerRestore: !json });
  if (json) await importPicks(json);
  if (!image && !json && files.length) toasts.show(`Not an image or corner JSON: ${files[0].name}`, 'error');
}

/** Points, pins and guides, rounded like the saved form (to compare autosave and annotation).
 * The older `samples` key counts as bend guides. @param {any} picks */
function normalisePicks(picks) {
  const r = (/** @type {number[]} */ xy) => [Math.round(xy[0] * 100) / 100, Math.round(xy[1] * 100) / 100];
  /** @type {any} */
  const points = {};
  /** @type {any} */
  const pinned = {};
  /** @type {any} */
  const bend = {};
  /** @type {any} */
  const arc = {};
  const g = picks.guides || {};
  for (const e of EDGES) {
    points[e] = ((picks.points || {})[e] || []).map(r);
    bend[e] = [...((g.bend || {})[e] || []), ...((picks.samples || {})[e] || [])].map(r);
  }
  for (const c of CORNERS) {
    if (picks.pinned && picks.pinned[c]) pinned[c] = r(picks.pinned[c]);
    if (g.arc && g.arc[c]) arc[c] = r(g.arc[c]);
  }
  return { points, pinned, guides: { bend, arc } };
}

let autosaveTimer = /** @type {ReturnType<typeof setTimeout> | null} */ (null);
/** The picks of the card being edited, under its key (`localKey`: one autosave per card, plan 22). */
function writeAutosave() {
  autosaveTimer = null;
  const s = store.getState();
  if (!s.image) return;
  const picks = picksOf(s), { quad } = cornerRecord(s, derive(s));
  const key = localKey(s.image.sha256, s.editing);
  if (countPoints(picks) === 0 && !Object.keys(picks.pinned).length) removeLocal(key);
  else saveLocal(key, s.image.name, { ...picks, card: s.editing, ...(quad ? { quad } : {}) });
}
function autosave() {
  if (autosaveTimer) clearTimeout(autosaveTimer);
  autosaveTimer = setTimeout(writeAutosave, 400);
}
/** Write a pending autosave now (before the card being edited changes). */
function flushAutosave() {
  if (autosaveTimer) { clearTimeout(autosaveTimer); writeAutosave(); }
}
addEventListener('pagehide', flushAutosave); // the page is left right after a change

// ==========================================================================
// Section: bridge — connection, image list, saving
// ==========================================================================

async function refreshImages() {
  try {
    const data = await bridge.images();
    bridgeImages = data.images || [];
    const s = store.getState();
    toolbar.setImages(bridgeImages, s.image && s.image.path);
    scheduleUI(); // the info panel shows the open image's source links from this list
  } catch (err) {
    toasts.show(`Image list failed: ${/** @type {Error} */ (err).message}`, 'error');
  }
  return bridgeImages;
}

async function onBridgeConnected() {
  await refreshImages();
  const s = store.getState();
  const wanted = new URLSearchParams(location.search).get('image');
  if (!s.image && wanted) openBridgeImage(wanted);
  else if (need(det).source() !== 'bridge') return; // the user chose the browser
  else if (s.image && s.image.path && (!s.hint || s.hint.error)) detect(s.image.path, 'bridge');
  else if (s.image && !s.image.path && currentFile) sendToBridge();
}

/** Manual check (status chip). @param {boolean} verbose */
async function checkBridge(verbose) {
  if (!bridge.available) {
    if (verbose) staticModeHelp();
    return false;
  }
  const ok = await bridge.check();
  if (verbose) toasts.show(ok ? 'Backend connected.' : 'Backend not reachable.', ok ? 'ok' : 'error');
  return ok;
}

/** Make sure the bridge is there before a bridge feature runs (pings now if needed). */
async function requireBridge() {
  if (bridge.connected) return true;
  const ok = await checkBridge(false);
  if (!ok && bridge.available) toasts.show('Backend not reachable; this needs `card-straightener webapp`.', 'error');
  return ok;
}

/**
 * Save the picks as one card of the image's annotations (plan 22): the card being edited is
 * replaced; a new outline that overlaps a saved card asks whether to replace it.
 * @param {boolean} [askNote] ask for the note first (else the card's saved note stays)
 * @param {boolean} [asNew] always a new card (Annotate ▾ Annotate as new card)
 */
async function save(askNote = false, asNew = false) {
  const s = store.getState();
  const d = derive(s);
  if (!s.image || !d.quad) return;
  const path = await ensureOnBridge();
  if (!path) return;
  const image = store.getState().image;
  if (!image) return; // closed while the upload ran
  if (image.uploaded === 'temporary') {
    toasts.show('The backend keeps uploaded pictures only while it runs, so they cannot be annotated. '
      + 'Start it with `--uploads data/uploads` to keep them, or use Save: JSON.', 'error', 9000);
    return;
  }
  if (!d.convex && (await dialog.ask({ title: 'Save a non-convex quad?', message: 'The corners do not form a convex quadrilateral.',
    buttons: [{ label: 'Save anyway', value: 'yes' }, { label: 'Cancel', value: 'no', primary: true }] })) !== 'yes') return;
  const entry = bridgeImages.find((im) => im.path === path);
  const now = store.getState();
  const here = now.savedCards.filter((/** @type {any} */ r) => r.path === path); // the saved cards of this file
  /** @type {number | null} */
  let card = asNew || !here.some((/** @type {any} */ r) => cardOf(r) === now.editing) ? null : now.editing;
  /** @type {number | null} */
  let other = null; // the card being edited, when the outline is another card: it is not replaced
  if (card !== null) {
    const rec = here.find((/** @type {any} */ r) => cardOf(r) === card);
    if (quadIoU(d.quad, rec.quad.map((/** @type {number[]} */ p) => ({ x: p[0], y: p[1] }))) < 0.5) { other = card; card = null; }
  }
  if (card === null && !asNew) {
    const over = overlappingCard(d.quad, here);
    if (over) {
      const choice = await dialog.ask({ title: `Replace card ${cardOf(over)}?`,
        message: `This outline overlaps saved card ${cardOf(over)} of this photo. Replace that card, or save the outline as another card?`,
        buttons: [{ label: `Replace card ${cardOf(over)}`, value: 'replace', primary: true }, { label: 'Save as new card', value: 'new' }, { label: 'Cancel', value: 'cancel' }] });
      if (choice === 'replace') card = cardOf(over);
      else if (choice !== 'new') return;
    }
  }
  const target = here.find((/** @type {any} */ r) => cardOf(r) === card);
  let note = (target && target.note) || '';
  if (askNote) {
    const text = await dialog.prompt({ title: 'Annotate with note', confirm: 'Annotate', value: note,
      placeholder: 'e.g. top left corner hidden by a finger',
      message: 'Saved with the annotation in the "note" field. Enter saves, Shift+Enter starts a new line; empty removes the note.' });
    if (text === null) return;
    note = text;
  }
  try {
    const r2 = (/** @type {number} */ v) => Math.round(v * 100) / 100;
    const res = await bridge.save({ path, card, quad: d.quad.map((/** @type {any} */ p) => [r2(p.x), r2(p.y)]), ...picksOf(s), ...bendRecord(s), note });
    flushAutosave();
    const was = store.getState().editing;
    const saved = savedOf(res);
    store.dispatch({ type: 'setSavedCards', cards: saved });
    store.dispatch({ type: 'setEditing', card: cardOf(res.annotation) });
    if (was === null) removeLocal(localKey(image.sha256, null)); // the new card's autosave is saved now
    store.dispatch({ type: 'markSaved' });
    if (entry) { entry.annotations = saved; entry.annotation = saved[0] || null; toolbar.setImages(bridgeImages, path); }
    const which = saved.length > 1 || cardOf(res.annotation) > 1 ? `card ${cardOf(res.annotation)} ` : '';
    const kept = other !== null && cardOf(res.annotation) !== other ? ` (as a new card: the outline is not card ${other}, which stays)` : '';
    toasts.show(`Saved ${which}to ${res.file || 'the annotations'}${note ? ' with the note' : ''}${kept}.`, 'ok', kept ? 6000 : undefined);
  } catch (err) {
    toasts.show(`Save failed: ${/** @type {Error} */ (err).message}`, 'error', 6000);
  }
}

// ==========================================================================
// Section: static mode — explain, and hand over to a running backend
// ==========================================================================

/** The page itself is on this computer (vite preview, a local static server). */
const onLocalHost = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);

/** No backend at this origin. Look for one at the default address, but on its own only from a local
 * page: from a site like GitHub Pages, the browser may ask for permission to reach the local network,
 * so there the probe waits for a click on the status chip (staticModeHelp). */
function onStatic() {
  if (onLocalHost) probe().then((found) => { chip.setLocalFound(found); scheduleUI(); });
}

/** Static mode: say what is off, and offer a backend that is running at the default address. */
async function staticModeHelp() {
  const found = await probe();
  chip.setLocalFound(found);
  scheduleUI();
  const url = LOCAL_BRIDGE;
  if (!found) {
    const browser = need(det).browserAvailable;
    await dialog.ask({ title: 'No backend', buttons: [{ label: 'OK', value: '', primary: true }],
      message: `This page is served without the Python backend. Picking, the output and downloads work here`
        + (browser ? ', and the detection (hint, debug layers) runs in this browser. Saving annotations needs ' : '. The backend features (detection hint, debug layers, saving annotations) need ')
        + `the picker served by the backend: run \`uv run card-straightener webapp\` and open ${url}.` });
    return;
  }
  const s = store.getState();
  const has = s.image && (countPoints(picksOf(s)) > 0 || Object.keys(s.pinned).length > 0);
  const choice = await dialog.ask({ title: 'A backend is running', buttons: [
    { label: 'Open the picker there', value: 'open', primary: true }, { label: 'Stay here', value: '' }],
    message: `The backend answers at ${url}. The browser keeps this page's data separate from that address, so `
      + (has ? 'your points for this picture are handed over; open the picture again there to continue.' : 'open your picture again there.') });
  if (choice !== 'open') return;
  let hash = '';
  if (has && s.image) {
    const transfer = { sha256: s.image.sha256, name: s.image.name, picks: picksOf(s), savedAt: new Date().toISOString() };
    hash = `#transfer=${encodeURIComponent(JSON.stringify(transfer))}`;
  }
  location.href = new URL('picker.html', url).href + hash;
}

/** Points handed over from a static page: store them like an autosave, so opening the picture offers them. */
function receiveTransfer() {
  const m = /^#transfer=(.+)$/.exec(location.hash);
  if (!m) return;
  history.replaceState(null, '', location.pathname + location.search);
  try {
    const t = JSON.parse(decodeURIComponent(m[1]));
    if (typeof t.sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(t.sha256) || !t.picks) throw new Error('bad data');
    const picks = picksOf({ ...initialState(), ...fromPicks(t.picks, 1) }); // normalised through the model
    saveLocal(t.sha256, String(t.name || ''), picks, t.savedAt);
    toasts.show(`Points for ${t.name || 'your picture'} were handed over: open the picture to continue.`, 'ok', 7000);
  } catch {
    toasts.show('Could not take over the points from the other page.', 'error');
  }
}

// ==========================================================================
// Section: detection source — the status chip's ▾ (picker/detection.js)
// ==========================================================================

/** @param {any} s */
function chipMenu(s) {
  if (!s || !det) return [];
  const d = det;
  /** @type {{value: string, label: string, text?: string, mod?: string}[]} */
  const items = [];
  const staticMode = s.bridge.status === 'static';
  if (!staticMode) items.push({ value: 'check', label: 'Check the backend now', text: s.bridge.status });
  if (!staticMode && d.browserAvailable) {
    const browser = d.preference === 'browser';
    items.push({ value: '', label: 'Detection runs', mod: 'heading' },
      { value: 'source:auto', label: 'On the backend', text: 'the Python pipeline of card-straightener webapp', mod: browser ? undefined : 'selected' },
      { value: 'source:browser', label: 'In this browser', text: d.browserReady ? 'the same pipeline, loaded' : 'the same pipeline; loads when chosen (asks before a download)', mod: browser ? 'selected' : undefined });
  }
  if (d.browserAvailable && !d.browserReady && s.detect.browser !== 'loading' && (staticMode || d.preference === 'browser')) {
    items.push({ value: 'load', label: 'Load the detection in this browser', text: 'once (asks first); then Hint and Adopt run here, also offline' });
  }
  // the models of the detection in this browser: greyed out while the backend detects (it has its own models,
  // set on its command line), so nobody takes them for the backend's
  if (d.browserAvailable) {
    items.push(s.detect.source === 'browser'
      ? { value: 'models', label: 'Optional models…', text: 'download or remove the models of the detection in this browser' }
      : { value: 'models', label: 'Optional models…', text: 'only for the detection in this browser; the backend uses its own models (card-straightener models)', mod: 'disabled' });
  }
  return items;
}

/** @param {string} value */
async function onChipMenu(value) {
  const d = need(det);
  if (value === 'check') { checkBridge(true); return; }
  if (value === 'models') { d.openModels(); return; }
  if (value === 'load') { if (await d.load()) autoDetect(); return; }
  if (value.startsWith('source:')) {
    const src = /** @type {'auto' | 'browser'} */ (value.slice(7));
    if (!d.setSource(src)) return;
    store.dispatch({ type: 'setHint', hint: null }); // the hint of the other source goes
    layerPanel.clear();
    if (src === 'auto') { toasts.show('The detection runs on the backend again.', 'info'); autoDetect(); return; }
    if (await d.load()) autoDetect(); // asks first when the download is not there yet; Cancel keeps the choice
  }
}

// ==========================================================================
// Section: actions — toolbar buttons
// ==========================================================================

function togglePicks() {
  menu.close();
  store.dispatch({ type: 'setShowPicks', show: !store.getState().showPicks });
}
$('[data-role="hidden-badge"]').addEventListener('click', togglePicks);

/** The detection of the current image (runs it first if needed); null without one. */
async function detection() {
  const found = await detectionKey();
  if (!found) return null;
  const now = store.getState().hint;
  if (!now || now.key !== found.key) { toasts.show('Detecting the card…', 'info'); await detect(found.key, found.src); }
  const hint = store.getState().hint;
  if (!hint || !hint.quad || hint.key !== found.key) { toasts.show(hint && hint.error ? `No detection: ${hint.error}` : 'No detection.', 'info'); return null; }
  return { ...found, hint };
}

/**
 * The Adopt checklist. corners: 2 points per edge on the detected quad (they replace the
 * points; off removes them again); outline: the detected outline as guides (the points
 * stay): bend guides where a side curves, an arc guide on each rounded corner, and the
 * outline itself as a thin line (see docs/outline.md). The button itself is 'corners-on'.
 * @param {string} what 'corners' | 'outline' (toggle) or 'corners-on'
 */
async function adopt(what) {
  const on = adoptedState(store.getState());
  if (what === 'corners' && on.corners) { store.dispatch({ type: 'removeAdopted' }); return; }
  if (what === 'outline' && on.outline) { store.dispatch({ type: 'removeGuides' }); return; }
  const found = await detection();
  if (!found) return;
  if (what !== 'outline') {
    const quad = found.hint.quad.map((/** @type {number[]} */ p) => ({ x: p[0], y: p[1] }));
    // plan 22: the card being edited follows the adopted outline (the saved card it overlaps, else a
    // new card), so adopting another detected card never replaces the card edited before
    const now = store.getState();
    const over = overlappingCard(quad, now.savedCards);
    const target = over ? cardOf(over) : null;
    const switched = now.savedCards.length > 0 && target !== now.editing;
    if (switched) { flushAutosave(); store.dispatch({ type: 'setEditing', card: target }); }
    store.dispatch({ type: 'adoptQuad', quad, card: found.hint.card || 1 });
    toasts.show('Detected corners adopted: 2 points per edge.'
      + (switched ? ` Now editing ${target === null ? 'a new card (Annotate adds it)' : `saved card ${target}`}.` : '')
      + ' Undo with Ctrl+Z.', 'ok');
    return;
  }
  let res;
  try {
    res = found.src === 'browser' ? await need(det).local.outline(found.key.slice(4)) : await bridge.outline(found.key, found.hint.choice);
  } catch (err) {
    toasts.show(`Outline failed: ${/** @type {Error} */ (err).message}`, 'error');
    return;
  }
  if (res.error) { toasts.show(`No outline: ${res.error}`, 'info'); return; }
  const now = store.getState();
  if (!now.image || keyFor(found.src) !== found.key) return; // another image was opened meanwhile
  /** @param {number[] | {x: number, y: number}} p */
  const pt = (p) => (Array.isArray(p) ? { x: p[0], y: p[1] } : { x: p.x, y: p.y });
  /** @type {Record<string, {x: number, y: number}[]>} */
  const bend = {};
  /** @type {Record<string, {x: number, y: number}>} */
  const arc = {};
  for (const k of res.key || []) {
    if (k.kind === 'bend') (bend[k.where] = bend[k.where] || []).push(pt(k));
    else if (k.kind === 'corner') arc[k.where] = pt(k);
  }
  store.dispatch({ type: 'setGuides', bend, arc, outline: (res.outline || []).map(pt), card: found.hint.card || 1 });
  const nBend = Object.values(bend).reduce((a, l) => a + l.length, 0);
  const curved = Object.keys(bend).length;
  toasts.show(`Outline adopted: ${Object.keys(arc).length} corner guides`
    + (nBend ? `, ${nBend} bend guides on ${curved} curved ${curved === 1 ? 'edge' : 'edges'}` : ', all edges straight')
    + '. Undo with Ctrl+Z.', 'ok');
}

/** Copy the measurement, or the given pointer position, as text (feedback with exact numbers) or
 * as JSON (only the points).
 * @param {{x: number, y: number} | null} pointer @param {boolean} [pointerFirst] the pointer wins (key C)
 * @param {'text' | 'json'} [format] */
async function copyMeasure(pointer, pointerFirst = false, format = 'text') {
  const s = store.getState();
  const text = format === 'json' ? measureJSON(s, pointer, pointerFirst) : measureText(s, pointer, pointerFirst);
  if (!text) { toasts.show('Nothing to copy: point at the photo or measure first.', 'info'); return; }
  await copyText(text);
}

/** Put text on the clipboard and say so. @param {string} text */
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toasts.show(`Copied: ${text}`, 'ok');
  } catch {
    toasts.show(`Copy failed (clipboard not allowed). Text: ${text}`, 'error');
  }
}

/** Set the context aid by its combo value; without one, step to the next. @param {string} [value] */
function setAid(value) {
  const i = AIDS.findIndex((a) => a.value === aidValue(store.getState()));
  const aid = AIDS.find((a) => a.value === value) || AIDS[(i + 1) % AIDS.length];
  store.dispatch({ type: 'setAid', mask: aid.mask, preview: aid.preview });
}

/** @param {any} s */
const canStraighten = (s) => { const d = derive(s); return !!s.image && !!d.quad && d.convex; };

/** The straightened card as a file; null: there is none, which is said. @returns {Promise<File | null>} */
async function cardFile() {
  const { image } = store.getState(), out = preview.output();
  if (out && image) return new File([await imagePNG(out, preview.dpi())], `${stem(image.name)}_card.png`, { type: 'image/png' });
  toasts.show('No output yet: the quad is incomplete or not convex.', 'error');
  return null;
}

/** What Save: JSON writes. @param {any} s */
const savedRecord = (s) => ({ ...cornerRecord(s, derive(s)), output: preview.fields(), maker: maker('picker') });

/** For Continue in. @returns {import('../ui/handover.js').Shown | null} */
function shown() {
  const s = store.getState();
  if (!original || !canStraighten(s)) return null;
  flushAutosave(); // the points are also there when Back leads here
  const { width, margin, transparent, radiusRatio, bend: bent } = preview.settings(), filled = preview.filled();
  const about = [`${width} px wide (${Math.round(preview.dpi())} dpi)`, margin ? `margin ${margin} px` : '', transparent && radiusRatio ? 'rounded corners' : 'square corners', bent ? 'bends straightened' : '', filled ? 'missing strip filled' : ''];
  return {
    what: 'The straightened card', noun: 'card', source: original, from: startedFrom, file: cardFile,
    made: { key: JSON.stringify([picksOf(s), width, margin, transparent, transparent && radiusRatio, !!bent, ...(filled ? ['filled'] : [])]), about: about.filter(Boolean).join(', '), record: savedRecord(s) },
  };
}

/** @param {string} action @param {HTMLElement} el @param {string} [value] from a combo button */
async function onAction(action, el, value) {
  const s = store.getState();
  if (el.hasAttribute('data-bridge') && !(await requireBridge())) return;
  switch (action) {
    case 'open-file': $('[data-role="file"]').click(); break;
    case 'open-bridge-image': if (value) openBridgeImage(value); break;
    case 'slot': { // the edge or the corner, by the kind Add places
      const i = +(el.dataset.slot || 0);
      store.dispatch(placesCorner(store.getState()) ? { type: 'setActiveCorner', name: CORNERS[i] } : { type: 'setActiveEdge', edge: EDGES[i] });
      break;
    }
    case 'line-mode': store.dispatch(value ? { type: 'setLineMode', mode: value } : { type: 'toggleLineMode' }); break;
    case 'aid': setAid(value); break;
    case 'grid': store.dispatch(value ? { type: 'setGrid', grid: value } : { type: 'cycleGrid' }); break;
    case 'measure-toggle': store.dispatch({ type: 'setMeasureMode' }); break;
    case 'measure': store.dispatch({ type: 'setMeasureMode', mode: value }); break; // ▾: choose the kind, measuring on
    case 'measure-remove-last': store.dispatch({ type: 'removeMeasurePoint' }); break;
    case 'measure-clear': store.dispatch({ type: 'clearMeasure' }); break;
    case 'hover-loupe': store.dispatch({ type: 'setHoverLoupe' }); break;
    case 'cross-guides': store.dispatch({ type: 'setCrossGuides' }); break;
    case 'measure-panel-toggle': store.dispatch({ type: 'setShowMeasure', show: !s.showMeasure }); break;
    case 'measure-copy': copyMeasure(measurePanel.lastPointer, false, value === 'json' ? 'json' : 'text'); break;
    case 'help': dialog.info('Help', helpHTML()); break;
    case 'about': openAbout(aboutInfo); break;
    case 'picks-toggle': togglePicks(); break;
    case 'place': store.dispatch({ type: 'setPlace', kind: value }); break;
    case 'helpers-toggle': store.dispatch({ type: 'setHelpers', on: !s.helpers.on }); break;
    case 'helper': if (value) store.dispatch({ type: 'setHelpers', [value]: !s.helpers[/** @type {'expected'} */ (value)] }); break;
    case 'show-group': {
      const group = /** @type {import('./picker.js').ShowGroup} */ (value);
      if (group && group in s.show) store.dispatch({ type: 'setShow', group, on: !s.show[group] });
      break;
    }
    case 'export': onAction(`export-${value}`, el); break;
    case 'undo': case 'redo': // value from the ▾ list: number of steps or "all"
      store.dispatch({ type: action, steps: value === 'all' ? Infinity : Number(value) || 1 });
      break;
    case 'clear': store.dispatch({ type: 'clearPoints' }); break;
    case 'image-edges':
      if (!s.image) break;
      store.dispatch({ type: 'imageEdges' });
      toasts.show('All four edges are on the image border. Undo with Ctrl+Z.', 'ok');
      break;
    case 'hint-toggle':
      if (!s.image) break;
      await onceAtATime('hint', async () => {
        const found = await detectionKey();
        if (!found) return;
        const now = store.getState();
        if (!now.hint || now.hint.error || now.hint.key !== found.key) { store.dispatch({ type: 'setShowHint', show: true }); await detect(found.key, found.src); }
        else store.dispatch({ type: 'setShowHint', show: !now.showHint });
      });
      break;
    case 'detect': // in this browser, with the current models and settings (also again, e.g. after changing them)
      if (s.image) {
        await onceAtATime('detect', async () => {
          const found = await detectionKey();
          if (!found || found.src !== 'browser') return;
          store.dispatch({ type: 'setHint', hint: null });
          await detect(found.key, 'browser');
        });
      }
      break;
    case 'card-choose': { // the info panel's Cards row: detect this card of the photo (value: rank)
      const card = Number(value);
      if (!s.image || !card) break;
      await onceAtATime('detect', async () => {
        const found = await detectionKey();
        if (!found) return;
        store.dispatch({ type: 'setShowHint', show: true });
        await detect(found.key, found.src, card);
      });
      break;
    }
    case 'cards-show': store.dispatch({ type: 'setCards', show: /** @type {HTMLInputElement} */ (el).checked }); break;
    case 'open-models': need(det).openModels(); break; // from the note check_limited
    case 'cards-main': store.dispatch({ type: 'setCards', main: /** @type {HTMLInputElement} */ (el).checked }); break;
    case 'cards-look': { // look for other cards (off: single card mode); the shown detection is run again with it
      const on = /** @type {HTMLInputElement} */ (el).checked;
      need(det).lookForCards = on;
      store.dispatch({ type: 'setCards', look: on });
      if (s.image && s.hint && !s.hint.error) await detectAgain();
      break;
    }
    case 'detect-check': // compare outlines with the known designs (plan 59), or
    case 'detect-official': { // all cards are of a known design (plan 43); also after a detection that found nothing
      const on = /** @type {HTMLInputElement} */ (el).checked;
      const name = action === 'detect-check' ? 'check' : 'official';
      need(det)[name] = on;
      store.dispatch({ type: 'setDetect', detect: { [name]: on } });
      if (s.image && s.hint) await detectAgain();
      break;
    }
    case 'hint-adopt': // value: 'corners' | 'outline' (toggles from the list) or 'corners-on' (the button)
      if (s.image && value) await onceAtATime('adopt', () => adopt(value));
      break;
    case 'save': save(value === 'note', value === 'new'); break;
    case 'saved-edit': { // the Saved cards list: edit this saved card (its picks; Annotate then replaces it)
      const card = Number(value);
      if (!s.image || !card) break;
      flushAutosave();
      await offerRestore(s.image.sha256, s.savedCards, { only: card });
      break;
    }
    case 'saved-new': // start a new card: the points of the card being edited stay in its autosave
      if (!s.image) break;
      flushAutosave();
      store.dispatch({ type: 'setEditing', card: null });
      store.dispatch({ type: 'clearPoints' });
      store.dispatch({ type: 'markSaved' });
      toasts.show('New card: pick its edges (or Adopt a detected card), then Annotate.', 'ok');
      break;
    case 'saved-remove': {
      const card = Number(value);
      const rec = s.savedCards.find((/** @type {any} */ r) => cardOf(r) === card);
      if (!rec) break;
      const ok = await dialog.ask({ title: `Remove card ${card}?`,
        message: 'The record is moved to the history file next to the annotations (annotations.history.jsonl); its card number is not used again.',
        buttons: [{ label: `Remove card ${card}`, value: 'yes' }, { label: 'Cancel', value: 'no', primary: true }] });
      if (ok !== 'yes') break;
      try {
        const res = await bridge.remove(rec.path, card);
        const saved = savedOf(res);
        store.dispatch({ type: 'setSavedCards', cards: saved }); // editing it: now a new card
        const entry = bridgeImages.find((im) => im.path === rec.path);
        if (entry) { entry.annotations = saved; entry.annotation = saved[0] || null; toolbar.setImages(bridgeImages, rec.path); }
        toasts.show(`Card ${card} removed (kept in the history file).`, 'ok');
      } catch (err) {
        toasts.show(`Remove failed: ${/** @type {Error} */ (err).message}`, 'error', 6000);
      }
      break;
    }
    case 'export-png': {
      const file = await cardFile();
      if (!file) break;
      downloadBlob(file, file.name);
      const f = preview.upscale();
      if (f) toasts.show(`Note: the card is upscaled ×${f.toFixed(2)} over the photo's resolution; it gains no detail.`, 'info', 5000);
      break;
    }
    case 'export-json':
      if (s.image) downloadJSON(savedRecord(s), `${stem(s.image.name)}_corners.json`);
      break;
    default: break;
  }
}

// ==========================================================================
// Section: input — files, drag and drop, paste, keyboard
// ==========================================================================

acceptFiles(viewerRoot, $('[data-role="file"]'), openFiles);

/** Move the selection by (dx, dy) image px. @param {number} dx @param {number} dy */
function nudge(dx, dy) {
  const s = store.getState();
  const sel = s.selected;
  if (!sel) return false;
  // nudges of the same point within a second (a held key, or quick taps) are one undo step
  const target = sel.kind === 'point' ? `point ${sel.id}` : `${sel.kind} ${sel.name}`;
  const now = performance.now();
  if (!nudgeGroup || nudgeGroup.target !== target || now - nudgeGroup.at > NUDGE_GROUP_MS) {
    store.dispatch({
      type: 'checkpoint',
      label: sel.kind === 'point' ? `nudge point (${sel.edge})` : sel.kind === 'arc' ? `nudge arc guide ${sel.name}` : `nudge corner ${sel.name}`,
      of: sel.kind === 'point' ? { type: 'movePoint', edge: sel.edge, id: sel.id } : { type: sel.kind === 'arc' ? 'setArc' : 'pinCorner', name: sel.name },
    });
  }
  if (sel.kind === 'point') {
    const p = s.points[sel.edge].find((/** @type {any} */ q) => q.id === sel.id);
    if (p) store.dispatch({ type: 'movePoint', edge: sel.edge, id: sel.id, x: p.x + dx, y: p.y + dy, transient: true, nudge: true });
  } else if (sel.kind === 'arc') {
    const a = s.arcs[sel.name];
    if (a) store.dispatch({ type: 'setArc', name: sel.name, x: a.x + dx, y: a.y + dy, transient: true, nudge: true });
  } else {
    const c = derive(s).corners[sel.name];
    if (c) store.dispatch({ type: 'pinCorner', name: sel.name, x: c.x + dx, y: c.y + dy, transient: true, nudge: true });
  }
  nudgeGroup = { target, at: now };
  return true;
}

/**
 * Click the button that a key belongs to, like the mouse would.
 * @param {KeyboardEvent} e @param {HTMLButtonElement} button @returns {boolean} false: it cannot be clicked now
 */
function clickByKey(e, button) {
  const save = !!button.closest('[data-combo="export"]');
  if (button.disabled || !button.offsetParent) {
    if (save && !e.repeat) toasts.show('Nothing to save yet: the card needs all four corners.', 'info');
    return save; // Ctrl+S never opens the browser's dialog to save the page
  }
  if (e.repeat) return true; // a held key is one click
  const field = document.activeElement;
  if (keysTaken(field) && field instanceof HTMLElement) { // apply what was typed (its change event), then go on there
    field.blur();
    button.click();
    field.focus();
  } else button.click();
  return true;
}

document.addEventListener('keydown', (e) => {
  if (e.altKey && !e.ctrlKey) return; // the browser's and the system's keys
  const mod = e.ctrlKey || e.metaKey;
  const button = buttonForKey(e, BUTTON_KEYS);
  // Ctrl+O and Ctrl+S also work from a field, e.g. right after typing the card width; single keys do not
  if (keysTaken(e.target) && !(mod && button && !document.querySelector('dialog[open]'))) return;
  if (button) {
    if (clickByKey(e, button)) e.preventDefault();
    return;
  }
  const s = store.getState();
  const k = e.key;
  let handled = true;
  if (mod && (k === 'z' || k === 'Z')) store.dispatch({ type: e.shiftKey ? 'redo' : 'undo' });
  else if (mod && (k === 'y' || k === 'Y')) store.dispatch({ type: 'redo' });
  else if (mod) handled = false;
  else if (k >= '1' && k <= '4') { // the edge or the corner, by the kind Add places; no editing while measuring
    if (!s.measure.on) store.dispatch(placesCorner(s) ? { type: 'setActiveCorner', name: CORNERS[+k - 1] } : { type: 'setActiveEdge', edge: EDGES[+k - 1] });
  }
  else if (k === 'l' || k === 'L') store.dispatch({ type: 'toggleLineMode' });
  else if ((k === 'b' || k === 'B') && s.image) store.dispatch({ type: 'setPlace' });
  else if (k === 'a' || k === 'A') setAid();
  else if (k === 'p' || k === 'P') side.toggle();
  else if ((k === 'h' || k === 'H') && s.image) togglePicks();
  else if (k === '?') dialog.info('Help', helpHTML());
  else if (k === 'f' || k === 'F') viewer.fit();
  else if (k === '+' || k === '=') viewer.zoomTo(viewer.getView().scale * 1.5);
  else if (k === '-') viewer.zoomTo(viewer.getView().scale / 1.5);
  else if ((k === 'g' || k === 'G') && s.image) { store.dispatch({ type: 'setShowMeasure', show: true }); store.dispatch({ type: 'cycleGrid' }); }
  else if ((k === 'm' || k === 'M') && s.image) { store.dispatch({ type: 'setShowMeasure', show: true }); store.dispatch({ type: 'setMeasureMode' }); }
  else if ((k === 'z' || k === 'Z') && s.image) store.dispatch({ type: 'setHoverLoupe' });
  else if ((k === 'x' || k === 'X') && s.image) store.dispatch({ type: 'setCrossGuides' });
  else if ((k === 'c' || k === 'C') && edgeGrid.hovered) copyText(edgeGrid.hovered); // pointing at an Edges tile
  else if ((k === 'c' || k === 'C') && s.image) copyMeasure(viewer.getPointer(), true);
  else if (k === 'Escape' && s.measure.on) { // first the measurement, then measure mode
    store.dispatch(s.measure.points.length ? { type: 'clearMeasure' } : { type: 'setMeasureMode', on: false });
  } else if ((k === 'Delete' || k === 'Backspace') && s.measure.on) store.dispatch({ type: 'removeMeasurePoint' });
  else if (k === 'Escape') { menu.close(); store.dispatch({ type: 'select', selection: null }); }
  else if (k === 'Delete' || k === 'Backspace') {
    const sel = s.selected;
    if (sel && sel.kind === 'point') store.dispatch({ type: 'deletePoint', edge: sel.edge, id: sel.id });
    else if (sel && sel.kind === 'corner' && s.pinned[sel.name]) store.dispatch({ type: 'unpinCorner', name: sel.name });
    else if (sel && sel.kind === 'arc') store.dispatch({ type: 'removeArc', name: sel.name });
    else handled = false;
    menu.close();
  } else if (k.startsWith('Arrow')) {
    const step = e.shiftKey ? 0.1 : 1;
    const [dx, dy] = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[k] || [0, 0];
    handled = nudge(dx, dy);
    if (handled) menu.close(); // like a click elsewhere: the menu would only cover the point being nudged
  } else handled = false;
  if (handled) e.preventDefault();
});

// ==========================================================================
// Section: start
// ==========================================================================

const keyHints = createKeyHints(BUTTON_KEYS);
if (window.innerWidth < 800) side.toggle(false); // after scheduleUI's state exists
scheduleUI();
bridge.start();
receiveTransfer();
void openItem('picker', { open: openFile, toasts });
offerUpdates($('[data-role="toasts"]'));
// The app and the pure modules on window.CS: handy in the console, and the end-to-end tests use them (CS.app.store, CS.picker.derive, …).
/** Version and commit in the status bar's right end (lib/about.js); the i button opens the About dialog. */
/** @type {any} */ let aboutInfo = null;
mountAbout(document.querySelector('[data-role="about"]')).then((a) => { aboutInfo = a; });

/** @type {any} */ (globalThis).CS = { geometry, bend, picker, storage, warp, app: { store, viewer, bridge, det, edgeGrid, side, openFile, openFiles, importPicks, openBridgeImage, shown } };
