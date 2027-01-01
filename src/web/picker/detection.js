// @ts-check
/* Where the picker's detection runs (plan 17): on the backend (the bridge's /api/detect) or in this
 * browser (detect/client.js: Pyodide in a worker). Static pages (the installed app, GitHub Pages) can
 * only use the browser, after the user agreed to the download; with a backend the browser is a
 * fallback the user chooses, e.g. when the backend does not answer. Both give the same hint.
 *
 * The optional models and their dialog are in detect/models.js. A missing model never blocks the
 * detection; it only runs without it.
 */
import { createLocalDetector } from '../detect/client.js';
import { createModels } from '../detect/models.js';
import { megabytes, missingBytes } from '../detect/offline.js';
import { DETECTION } from './settings.js';

const KEY = 'cs.detect';
/** @typedef {{source: 'auto' | 'browser', use: Record<string, boolean>, occlusion: boolean, cards: boolean, check: boolean, official: boolean}} Settings
 *  cards: look for other cards in the photo (plan 20); off is the forced single card mode, for bridge and browser alike;
 *  check: compare outlines with the known designs and take a clearly better one (plan 59);
 *  official: all cards are official ones, their known designs help to find the outline (plan 43) */

/** @returns {Settings} */
function loadSettings() {
  /** @type {Settings} */
  const s = { source: 'auto', use: {}, ...DETECTION };
  try { Object.assign(s, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch { /* defaults */ }
  return s;
}

/**
 * @param {{store: any, bridge: any, dialog: any, toasts: any, onChange: () => void, onSettingsChanged?: () => void}} env
 *   onSettingsChanged: models or the occlusion changed (after the Optional models dialog, or a finished download); the app says to press Detect
 */
export function createDetection(env) {
  const { store, bridge, dialog, toasts } = env;
  const settings = loadSettings();
  const local = createLocalDetector({
    onState: ({ state, progress }) => { store.dispatch({ type: 'setDetect', detect: { browser: state, progress } }); update(); },
    onModelFailed: (name, error) => models.onFailed(name, error),
    onStep: (step) => { if (store.getState().detect.running) store.dispatch({ type: 'setDetect', detect: { step } }); },
  });

  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(settings)); } catch { /* private mode */ } };
  const models = createModels({
    use: 'detection', local, dialog, toasts, settings, save,
    text: {
      from: 'used from the next detection on', without: 'detecting without it', where: '▾ › Optional models…',
      noneHere: 'This copy has no detection in the browser.',
      panel: 'Optional models for the detection in this browser. The detection runs without them; each adds something on its own and can be removed again.',
      backend: 'The backend uses its own models (<code>card-straightener models</code>).',
    },
    onFiles: () => update(),
    onChanged: () => { if (env.onSettingsChanged) env.onSettingsChanged(); },
    extra: () => `<h3 class="detect-dialog__heading">Detection in this browser</h3>
      <label class="detect-dialog__row detect-dialog__row--check"><input type="checkbox" data-panel-action="occlusion"${settings.occlusion ? ' checked' : ''}>
        Occlusion layer: mark what covers the card (fingers, stands); about 1 s more per photo</label>
      <p class="detect-dialog__text">${local.jspi || local.state !== 'ready' ? '' : 'This browser cannot run the edge detector inside the pipeline (no JavaScript Promise Integration): the occlusion layer runs without it.'}</p>`,
    onAction: (action, el) => {
      if (action !== 'occlusion') return false;
      settings.occlusion = /** @type {HTMLInputElement} */ (el).checked;
      save();
      return true;
    },
  });

  /** Where the detection runs now; null: nowhere (static page without the browser bundle). */
  function source() {
    const s = store.getState();
    const browserOK = !['none', 'unknown'].includes(local.state);
    if (s.bridge.status === 'static') return browserOK ? 'browser' : null;
    return settings.source === 'browser' && browserOK ? 'browser' : 'bridge';
  }

  function update() {
    const src = source();
    if (store.getState().detect.source !== src) store.dispatch({ type: 'setDetect', detect: { source: src } });
    if (src === 'browser') preload();
    env.onChange();
  }

  /** Agree to the download (static page, first time). @returns {Promise<boolean>} */
  async function askConsent() {
    const { agreed, models: chosen } = await models.askConsent((size) => ({
      title: 'Detect the card in this browser?',
      intro: `The detection runs the same Python pipeline as the backend, here in your browser
        (Pyodide with NumPy and OpenCV). It needs a one-time download of <b>${size}</b>; it is kept by the browser, so it
        then works offline too. Start-up takes a few seconds, each photo about 8–14 s. Your pictures stay on this device.`,
      models: 'Not needed for the detection; each adds something on its own:',
      button: 'Download and detect',
    }));
    if (agreed && chosen.length) models.download(chosen); // in parallel with the runtime; detection does not wait for them
    return agreed;
  }

  /** Make the browser detection ready (asks first where needed). @param {boolean} [agreed] the user chose it just now */
  async function ensureBrowser(agreed = false) {
    if (local.state === 'ready') return true;
    if (!agreed && !(await askConsent())) return false;
    if (local.state !== 'loading') toasts.show('Loading the detection into this browser…', 'info');
    try {
      await local.load();
      toasts.show('Detection in this browser is ready.', 'ok');
      return true;
    } catch (err) {
      toasts.show(`Could not load the detection: ${/** @type {Error} */ (err).message}`, 'error', 9000);
      return false;
    } finally {
      models.refresh();
    }
  }

  /** The backend does not answer: retry, use the browser, or cancel. @returns {Promise<'bridge' | 'browser' | null>} */
  async function unreachable() {
    for (;;) {
      const m = await local.getManifest();
      const missing = m ? await missingBytes(local.base, [...m.runtime.files, m.runtime.package]) : 0;
      const choice = await dialog.ask({
        title: 'Backend not reachable',
        message: 'The Python backend (card-straightener webapp) does not answer. You can try again, or run the detection here in the browser: '
          + (m ? `the same pipeline, a bit slower (${missing ? `loads ${megabytes(missing)} first` : 'already downloaded'}). Annotations still need the backend.`
            : 'this copy has no browser detection (build it with `uv run scripts/build_offline.py`).'),
        buttons: [{ label: 'Try again', value: 'retry', primary: true },
          ...(m ? [{ label: 'Detect in this browser', value: 'browser' }] : []), { label: 'Cancel', value: '' }],
      });
      if (choice === 'browser') { setSource('browser'); return (await ensureBrowser(true)) ? 'browser' : null; }
      if (choice !== 'retry') return null;
      if (await bridge.check()) return 'bridge';
    }
  }

  /** @param {'auto' | 'browser'} value */
  function setSource(value) {
    const before = source();
    settings.source = value;
    save();
    update();
    return before !== source();
  }

  /**
   * The source for a detection the user asked for, with the dialogs that need (consent, backend gone).
   * @returns {Promise<'bridge' | 'browser' | null>}
   */
  async function ensure() {
    const src = source();
    if (src === 'browser') return (await ensureBrowser()) ? 'browser' : null;
    if (src === null) {
      toasts.show('Detection needs the backend (card-straightener webapp); this copy has no detection in the browser.', 'info', 7000);
      return null;
    }
    if (bridge.connected || (await bridge.check())) return 'bridge';
    return unreachable();
  }

  // ---------------------------------------------------------------- start

  let preloadChecked = false;
  /**
   * The detection runs in this browser and its runtime is cached already (the user agreed and it was
   * downloaded before): start it in idle time, so the first Detect does not wait for the start-up.
   * Nothing is downloaded without the question; nothing happens when the runtime is not complete.
   */
  async function preload() {
    if (preloadChecked || local.state !== 'idle') return;
    preloadChecked = true;
    const m = await local.getManifest();
    if (!m || (await missingBytes(local.base, [...m.runtime.files, m.runtime.package])) > 0) return;
    const idle = /** @type {any} */ (globalThis).requestIdleCallback || ((/** @type {() => void} */ f) => setTimeout(f, 1000));
    idle(() => {
      if (local.state !== 'idle') return;
      local.load().then(() => models.refresh(), () => models.refresh()); // a failure shows when the user asks for a detection
    }, { timeout: 5000 });
  }

  local.getManifest().then((m) => { if (m) models.refresh(); else update(); });

  return {
    refresh: update,
    source,
    ensure,
    /** @param {'auto' | 'browser'} value @returns {boolean} whether the source changed */
    setSource,
    get preference() { return settings.source; },
    get browserAvailable() { return !['none', 'unknown'].includes(local.state); },
    get browserReady() { return local.state === 'ready'; },
    get local() { return local; },
    modelsInUse: models.inUse,
    openModels: models.open,
    /** Load the detection into this browser now (asks first where needed), without an image. */
    load: () => ensureBrowser(),
    /** Run the browser detection. @param {string} sha @param {ImageBitmap | HTMLImageElement} img @param {string} name @param {number} [card] rank */
    detect(sha, img, name, card = 1) {
      const use = models.inUse();
      return local.detect(sha, img, { models: use, occlusion: settings.occlusion, edgeModel: settings.occlusion && use.includes('edges'), name,
        single: !settings.cards, check: settings.check, official: settings.official, card });
    },
    /** Another card of the browser's last detection of this picture. @param {string} sha @param {number} card rank */
    select(sha, card) {
      const use = models.inUse();
      return local.select(sha, { card, occlusion: settings.occlusion, edgeModel: settings.occlusion && use.includes('edges') });
    },
    /** Look for other cards in the photo (off: forced single card mode); kept in localStorage. */
    get lookForCards() { return settings.cards !== false; },
    set lookForCards(on) { settings.cards = !!on; save(); },
    /** Check with known designs: outlines are compared, a clearly better one is taken; kept in localStorage. */
    get check() { return settings.check === true; },
    set check(on) { settings.check = !!on; save(); },
    /** Official cards only: compare the outline with the known designs; kept in localStorage. */
    get official() { return settings.official === true; },
    set official(on) { settings.official = !!on; save(); },
    /** The occlusion layer, only of the detection in this browser; kept in localStorage. */
    get occlusion() { return settings.occlusion === true; },
    set occlusion(on) { settings.occlusion = !!on; save(); },
  };
}
