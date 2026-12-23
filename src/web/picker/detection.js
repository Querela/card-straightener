// @ts-check
/* Where the picker's detection runs (plan 17): on the backend (the bridge's /api/detect) or in this
 * browser (detect/client.js: Pyodide in a worker). Static pages (the installed app, GitHub Pages) can
 * only use the browser, after the user agreed to the download; with a backend the browser is a
 * fallback the user chooses, e.g. when the backend does not answer. Both give the same hint.
 *
 * Also the optional models: which are downloaded (per model, in the Cache API), which are switched
 * on, and the dialog to download, download again or remove them. A missing model never blocks the
 * detection; it only runs without it.
 */
import { createLocalDetector } from '../detect/client.js';
import { download, megabytes, missingBytes, modelFiles, removeModel } from '../detect/offline.js';
import { esc } from './ui.js';

/** @typedef {import('../detect/engine.js').Manifest} Manifest @typedef {import('../detect/offline.js').FileState} FileState */

const KEY = 'cs.detect';
/** @typedef {{source: 'auto' | 'browser', use: Record<string, boolean>, occlusion: boolean, cards: boolean}} Settings
 *  cards: look for other cards in the photo (plan 20); off is the forced single card mode, for bridge and browser alike */

/** @returns {Settings} */
function loadSettings() {
  /** @type {Settings} */
  const s = { source: 'auto', use: {}, occlusion: false, cards: true };
  try { Object.assign(s, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch { /* defaults */ }
  return s;
}

const STATE_TEXT = { complete: 'downloaded', partial: 'incomplete', missing: 'not downloaded', outdated: 'outdated (a new version is available)' };

/**
 * @param {{store: any, bridge: any, dialog: any, toasts: any, onChange: () => void, onSettingsChanged?: () => void}} env
 *   onSettingsChanged: models or the occlusion changed (after the Optional models dialog, or a finished download); the app says to press Detect
 */
export function createDetection(env) {
  const { store, bridge, dialog, toasts } = env;
  const settings = loadSettings();
  /** @type {{runtime: FileState, ort: FileState, models: Record<string, FileState>} | null} */
  let files = null;
  /** @type {Record<string, {loaded: number, total: number}>} downloads in progress, by model */
  const downloading = {};
  /** @type {boolean} something in the Optional models dialog changed what a detection gives */
  let changedInPanel = false;
  /** A setting changed: tell the app now, or when the dialog closes (one note, not one per click). */
  const settingsChanged = () => {
    if (panel) changedInPanel = true;
    else if (env.onSettingsChanged) env.onSettingsChanged();
  };
  /** @type {Set<string>} models that failed to run in this session (offered for a new download) */
  const failedModels = new Set();
  const local = createLocalDetector({
    onState: ({ state, progress }) => { store.dispatch({ type: 'setDetect', detect: { browser: state, progress } }); update(); },
    onModelFailed: (name, error) => {
      failedModels.add(name);
      const m = model(name);
      toasts.show(`${m ? m.title : name} failed, detecting without it (${error.slice(0, 120)}). Download it again in ▾ › Optional models…`, 'error', 9000);
      refreshFiles();
    },
  });

  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(settings)); } catch { /* private mode */ } };
  /** @param {string} name */
  const model = (name) => (local.manifest ? local.manifest.models.find((m) => m.name === name) : undefined);

  async function refreshFiles() {
    files = await local.status().catch(() => null);
    update();
  }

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

  /** The models to use: downloaded completely, switched on, and not failed. */
  function modelsInUse() {
    if (!files || !local.manifest) return [];
    return local.manifest.models.filter((m) => files && files.models[m.name] === 'complete' && settings.use[m.name] !== false).map((m) => m.name);
  }

  /** @param {number} bytes */
  const size = (bytes) => megabytes(bytes);

  /** The model checklist of the first-use dialog. @param {Manifest} m */
  function modelChecklist(m) {
    const ort = m.ort ? m.ort.files.reduce((n, f) => n + f.size, 0) : 0;
    return `<ul class="detect-dialog__models">${m.models.map((x) => {
      const bytes = x.files.reduce((n, f) => n + f.size, 0);
      const have = files && files.models[x.name] === 'complete';
      return `<li class="detect-dialog__model"><label><input type="checkbox" name="model:${esc(x.name)}"${have ? ' checked disabled' : ''}>
        <b>${esc(x.title)}</b> · ${have ? 'downloaded' : size(bytes)}${x.changes_outline ? ' · <em>changes the outline</em>' : ''}</label>
        <p class="detect-dialog__text">${esc(x.summary)} <a href="${esc(x.homepage)}" target="_blank" rel="noopener noreferrer">Model</a> · license
        <a href="${esc(x.license_url)}" target="_blank" rel="noopener noreferrer">${esc(x.license)}</a></p></li>`;
    }).join('')}</ul>
      <p class="detect-dialog__text">The models run with onnxruntime-web (${size(ort)}, MIT), downloaded with the first model. Add, download again or remove them later in the status ▾ › <i>Optional models…</i></p>`;
  }

  /** Agree to the download (static page, first time). @returns {Promise<boolean>} */
  async function askConsent() {
    const m = await local.getManifest();
    if (!m) return false;
    const rt = [...m.runtime.files, m.runtime.package];
    const missing = await missingBytes(local.base, rt);
    if (missing === 0) return true; // downloaded before: no question
    const { value, checked } = await dialog.form({
      title: 'Detect the card in this browser?',
      html: `<p class="detect-dialog__text">The detection runs the same Python pipeline as the backend, here in your browser
        (Pyodide with NumPy and OpenCV). It needs a one-time download of <b>${size(missing)}</b>; it is kept by the browser, so it
        then works offline too. Start-up takes a few seconds, each photo about 5–10 s. Your pictures stay on this device.</p>
        <h3 class="detect-dialog__heading">Optional models</h3>
        <p class="detect-dialog__text">Not needed for the detection; each adds something on its own:</p>
        ${modelChecklist(m)}`,
      buttons: [{ label: 'Download and detect', value: 'yes', primary: true }, { label: 'Cancel', value: '' }],
    });
    if (value !== 'yes') return false;
    const names = m.models.map((x) => x.name).filter((n) => checked.has(`model:${n}`));
    if (names.length) downloadModels(names); // in parallel with the runtime; detection does not wait for them
    return true;
  }

  /** Download models (their missing files only). @param {string[]} names */
  async function downloadModels(names) {
    const m = await local.getManifest();
    if (!m) return;
    let downloaded = false;
    for (const name of names) {
      downloading[name] = { loaded: 0, total: 1 };
      try {
        await download(local.base, modelFiles(m, name), (loaded, total) => {
          downloading[name] = { loaded, total };
          if (panel) panel.refresh();
        });
        settings.use[name] = true;
        failedModels.delete(name);
        save();
        toasts.show(`${model(name)?.title || name} downloaded; used from the next detection on.`, 'ok');
        downloaded = true;
      } catch (err) {
        toasts.show(`Download of ${model(name)?.title || name} failed: ${/** @type {Error} */ (err).message}. Try again in ▾ › Optional models…`, 'error', 9000);
      } finally {
        delete downloading[name];
      }
      await refreshFiles();
      await local.setModels(modelsInUse(), true);
      if (panel) panel.refresh();
    }
    if (downloaded) settingsChanged();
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
      refreshFiles();
    }
  }

  /** The backend does not answer: retry, use the browser, or cancel. @returns {Promise<'bridge' | 'browser' | null>} */
  async function unreachable() {
    for (;;) {
      const m = await local.getManifest();
      const missing = m ? await missingBytes(local.base, [...m.runtime.files, m.runtime.package]) : 0;
      const choice = await dialog.ask({
        title: 'Backend not reachable',
        message: 'The Python backend (card-straightener picker) does not answer. You can try again, or run the detection here in the browser: '
          + (m ? `the same pipeline, a bit slower (${missing ? `loads ${size(missing)} first` : 'already downloaded'}). Annotations still need the backend.`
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
      toasts.show('Detection needs the backend (card-straightener picker); this copy has no detection in the browser.', 'info', 7000);
      return null;
    }
    if (bridge.connected || (await bridge.check())) return 'bridge';
    return unreachable();
  }

  // ---------------------------------------------------------------- the Optional models panel

  /** @type {{done: Promise<void>, refresh: () => void} | null} */
  let panel = null;

  function panelHTML() {
    const m = local.manifest;
    if (!m) return '<p class="detect-dialog__text">This copy has no detection in the browser.</p>';
    const ortSize = m.ort ? m.ort.files.reduce((n, f) => n + f.size, 0) : 0;
    const rows = m.models.map((x) => {
      const st = files ? files.models[x.name] : 'missing';
      const dl = downloading[x.name];
      const bytes = x.files.reduce((n, f) => n + f.size, 0);
      const use = settings.use[x.name] !== false;
      const failed = failedModels.has(x.name);
      const action = dl ? `<span class="detect-dialog__progress">downloading ${size(dl.loaded)} of ${size(dl.total)}</span>`
        : st === 'complete' && !failed ? `<button type="button" class="dialog__button" data-panel-action="remove" data-model="${esc(x.name)}">Remove</button>`
          : `<button type="button" class="dialog__button dialog__button--primary" data-panel-action="${failed ? 'redownload' : 'download'}" data-model="${esc(x.name)}">${st === 'missing' ? 'Download' : 'Download again'}</button>`
            + (st !== 'missing' ? ` <button type="button" class="dialog__button" data-panel-action="remove" data-model="${esc(x.name)}">Remove</button>` : '');
      return `<li class="detect-dialog__model detect-dialog__model--${st}">
        <div class="detect-dialog__row"><label><input type="checkbox" data-panel-action="use" data-model="${esc(x.name)}"${use ? ' checked' : ''}${st === 'complete' ? '' : ' disabled'}>
          <b>${esc(x.title)}</b></label> <span class="detect-dialog__state">${failed ? 'failed to run' : esc(STATE_TEXT[st])} · ${size(bytes)}</span> ${action}</div>
        <p class="detect-dialog__text">${esc(x.summary)}</p>
        <p class="detect-dialog__text"><a href="${esc(x.homepage)}" target="_blank" rel="noopener noreferrer">model</a> ·
          <a href="${esc(x.project)}" target="_blank" rel="noopener noreferrer">project</a> ·
          <a href="${esc(x.paper)}" target="_blank" rel="noopener noreferrer">paper</a> · license
          <a href="${esc(x.license_url)}" target="_blank" rel="noopener noreferrer">${esc(x.license)}</a></p></li>`;
    }).join('');
    const sel = m.models.filter((x) => files && files.models[x.name] !== 'complete' && !downloading[x.name]);
    return `<p class="detect-dialog__text">Optional models for the detection in this browser. The detection runs without them; each adds
        something on its own and can be removed again. They run with onnxruntime-web (${size(ortSize)}, MIT,
        ${files ? esc(STATE_TEXT[files.ort]) : 'not downloaded'}), which comes with the first model and goes with the last.
        The backend uses its own models (\`card-straightener models\`).</p>
      <ul class="detect-dialog__models">${rows}</ul>
      ${sel.length > 1 ? `<p><button type="button" class="dialog__button" data-panel-action="download-all">Download all missing (${size(sel.reduce((n, x) => n + x.files.reduce((k, f) => k + f.size, 0), 0))})</button></p>` : ''}
      <h3 class="detect-dialog__heading">Detection in this browser</h3>
      <label class="detect-dialog__row"><input type="checkbox" data-panel-action="occlusion"${settings.occlusion ? ' checked' : ''}>
        Occlusion layer: mark what covers the card (fingers, stands); about 1 s more per photo</label>
      <p class="detect-dialog__text">${local.jspi || local.state !== 'ready' ? '' : 'This browser cannot run the edge detector inside the pipeline (no JavaScript Promise Integration): the occlusion layer runs without it.'}</p>`;
  }

  async function openModels() {
    const m = await local.getManifest();
    await refreshFiles();
    const open = dialog.panel({
      title: 'Optional models',
      render: panelHTML,
      onAction: async (/** @type {string} */ action, /** @type {HTMLElement} */ el) => {
        const name = el.dataset.model || '';
        if (action === 'download') { downloadModels([name]); return; }
        if (action === 'redownload' && m) { await removeModel(local.base, m, name); changedInPanel = true; downloadModels([name]); return; }
        if (action === 'download-all' && m) {
          downloadModels(m.models.map((x) => x.name).filter((n) => files && files.models[n] !== 'complete'));
          return;
        }
        if (action === 'remove' && m) {
          await removeModel(local.base, m, name);
          await refreshFiles();
          await local.setModels(modelsInUse());
          changedInPanel = true;
          return;
        }
        if (action === 'use') { settings.use[name] = /** @type {HTMLInputElement} */ (el).checked; save(); await local.setModels(modelsInUse()); changedInPanel = true; return; }
        if (action === 'occlusion') { settings.occlusion = /** @type {HTMLInputElement} */ (el).checked; save(); changedInPanel = true; }
      },
    });
    panel = open;
    changedInPanel = false;
    await open.done;
    panel = null;
    if (changedInPanel) { changedInPanel = false; settingsChanged(); }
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
      local.load().then(() => refreshFiles(), () => refreshFiles()); // a failure shows when the user asks for a detection
    }, { timeout: 5000 });
  }

  local.getManifest().then((m) => { if (m) refreshFiles(); else update(); });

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
    modelsInUse,
    openModels,
    /** Load the detection into this browser now (asks first where needed), without an image. */
    load: () => ensureBrowser(),
    /** Run the browser detection. @param {string} sha @param {ImageBitmap | HTMLImageElement} img @param {string} name @param {number} [card] rank */
    detect(sha, img, name, card = 1) {
      const use = modelsInUse();
      return local.detect(sha, img, { models: use, occlusion: settings.occlusion, edgeModel: settings.occlusion && use.includes('edges'), name,
        single: !settings.cards, card });
    },
    /** Another card of the browser's last detection of this picture. @param {string} sha @param {number} card rank */
    select(sha, card) {
      const use = modelsInUse();
      return local.select(sha, { card, occlusion: settings.occlusion, edgeModel: settings.occlusion && use.includes('edges') });
    },
    /** Look for other cards in the photo (off: forced single card mode); kept in localStorage. */
    get lookForCards() { return settings.cards !== false; },
    set lookForCards(on) { settings.cards = !!on; save(); },
  };
}
