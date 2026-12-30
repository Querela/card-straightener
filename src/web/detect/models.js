// @ts-check
/* The optional models of a page (plan 17, 30): which are downloaded (per model, in the Cache API), which
 * are switched on, the question before the first download, and the dialog to download, download again or
 * remove them. The picker's detection and the line art page use it, each for its own models; the
 * downloaded files are shared. A missing model never blocks anything; the work only runs without it.
 */
import { esc } from '../ui/components.js';
import { download, megabytes, missingBytes, modelFiles, modelsFor, removeModel } from './offline.js';

/** @typedef {import('./engine.js').OfflineModel} OfflineModel @typedef {import('./offline.js').FileState} FileState */

/**
 * The words that differ between the pages.
 * @typedef {object} Texts
 * @property {string} from when a downloaded model is used, e.g. "used from the next detection on"
 * @property {string} without what goes on without a failed model, e.g. "detecting without it"
 * @property {string} where where the dialog is opened, e.g. "▾ › Optional models…"
 * @property {string} noneHere shown when this copy has no browser bundle
 * @property {string} panel the first paragraph of the dialog up to the runtime (HTML)
 * @property {string} backend its last sentence, about the models of the backend (HTML)
 */

const STATE_TEXT = { complete: 'downloaded', partial: 'incomplete', missing: 'not downloaded', outdated: 'outdated (a new version is available)' };

/** @param {{size: number}[]} files */
const bytesOf = (files) => files.reduce((n, f) => n + f.size, 0);

/**
 * @param {{use: 'detection' | 'lineart' | 'info', local: any, dialog: any, toasts: any, settings: {use: Record<string, boolean>}, save: () => void,
 *   text: Texts, onFiles: () => void, onChanged: () => void, extra?: () => string,
 *   onAction?: (action: string, el: HTMLElement) => boolean}} env
 *   settings.use: the switched off models (false), kept by the page; onFiles: the downloaded files changed;
 *   onChanged: a result made now would differ (after the dialog closes, or a finished download);
 *   extra: more HTML below the list; onAction: its actions, true if they change what a result gives
 */
export function createModels(env) {
  const { local, dialog, toasts, settings, save, text } = env;
  /** @type {{runtime: FileState, ort: FileState, models: Record<string, FileState>} | null} */
  let files = null;
  /** @type {Record<string, {loaded: number, total: number}>} downloads in progress, by model */
  const downloading = {};
  /** @type {boolean} something in the dialog changed what a result gives */
  let changedInPanel = false;
  /** @type {{done: Promise<void>, refresh: () => void} | null} */
  let panel = null;
  /** @type {Set<string>} models that failed to run in this session (offered for a new download) */
  const failedModels = new Set();

  /** Something changed: tell the page now, or when the dialog closes (one note, not one per click). */
  const changed = () => { if (panel) changedInPanel = true; else env.onChanged(); };
  const mine = () => modelsFor(local.manifest, env.use);
  /** @param {string} name */
  const title = (name) => mine().find((m) => m.name === name)?.title || name;
  /** What the model does for this page. @param {OfflineModel} m */
  const summary = (m) => (env.use === 'lineart' && m.lineart ? m.lineart.summary : m.summary);

  async function refresh() {
    files = await local.status().catch(() => null);
    env.onFiles();
  }

  /** The models to use: downloaded completely, switched on. @returns {string[]} */
  const inUse = () => mine().filter((m) => files && files.models[m.name] === 'complete' && settings.use[m.name] !== false).map((m) => m.name);

  /** A model failed to run: note it, say so. @param {string} name @param {string} error */
  function onFailed(name, error) {
    failedModels.add(name);
    toasts.show(`${title(name)} failed, ${text.without} (${error.slice(0, 120)}). Download it again in ${text.where}`, 'error', 9000);
    refresh();
  }

  /** The model checklist of the question before the first download. */
  function checklist() {
    const ort = local.manifest?.ort ? bytesOf(local.manifest.ort.files) : 0;
    return `<ul class="detect-dialog__models">${mine().map((x) => {
      const have = files && files.models[x.name] === 'complete';
      const on = env.use === 'lineart' && x.lineart && x.lineart.standard;
      return `<li class="detect-dialog__model"><label><input type="checkbox" name="model:${esc(x.name)}"${have ? ' checked disabled' : on ? ' checked' : ''}>
        <b>${esc(x.title)}</b> · ${have ? 'downloaded' : megabytes(bytesOf(x.files))}${env.use === 'detection' && x.changes_outline ? ' · <em>changes the outline</em>' : ''}</label>
        <p class="detect-dialog__text">${esc(summary(x))} <a href="${esc(x.homepage)}" target="_blank" rel="noopener noreferrer">Model</a> · license
        <a href="${esc(x.license_url)}" target="_blank" rel="noopener noreferrer">${esc(x.license)}</a></p></li>`;
    }).join('')}</ul>
      <p class="detect-dialog__text">The models run with onnxruntime-web (${megabytes(ort)}, MIT), downloaded with the first model. Add, download again or remove them later in the status ▾ › <i>Optional models…</i></p>`;
  }

  /**
   * Agree to the first download; no question if the runtime is there already.
   * @param {(missing: string) => {title: string, intro: string, models: string, button: string}} ask the page's words, given the runtime's size
   * @returns {Promise<{agreed: boolean, models: string[]}>} the chosen models that are still to download
   */
  async function askConsent(ask) {
    const m = await local.getManifest();
    if (!m) return { agreed: false, models: [] };
    const missing = await missingBytes(local.base, [...m.runtime.files, m.runtime.package]);
    if (missing === 0) return { agreed: true, models: [] };
    const words = ask(megabytes(missing));
    const { value, checked } = await dialog.form({
      title: words.title,
      html: `<p class="detect-dialog__text">${words.intro}</p>
        <h3 class="detect-dialog__heading">Optional models</h3>
        <p class="detect-dialog__text">${words.models}</p>
        ${checklist()}`,
      buttons: [{ label: words.button, value: 'yes', primary: true }, { label: 'Cancel', value: '' }],
    });
    return { agreed: value === 'yes', models: mine().map((x) => x.name).filter((n) => checked.has(`model:${n}`) && files?.models[n] !== 'complete') };
  }

  /** Download models (their missing files only). @param {string[]} names @param {boolean} [quiet] the caller waits for them: only failures are told */
  async function downloadModels(names, quiet = false) {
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
        if (!quiet) toasts.show(`${title(name)} downloaded; ${text.from}.`, 'ok');
        downloaded = true;
      } catch (err) {
        toasts.show(`Download of ${title(name)} failed: ${/** @type {Error} */ (err).message}. Try again in ${text.where}`, 'error', 9000);
      } finally {
        delete downloading[name];
      }
      await refresh();
      await local.setModels(inUse(), true);
      if (panel) panel.refresh();
    }
    if (downloaded && !quiet) changed();
  }

  // ---------------------------------------------------------------- the Optional models dialog

  function panelHTML() {
    const m = local.manifest;
    if (!m) return `<p class="detect-dialog__text">${text.noneHere}</p>`;
    const rows = mine().map((x) => {
      const st = files ? files.models[x.name] : 'missing';
      const dl = downloading[x.name];
      const use = settings.use[x.name] !== false;
      const failed = failedModels.has(x.name);
      const action = dl ? `<span class="detect-dialog__progress">downloading ${megabytes(dl.loaded)} of ${megabytes(dl.total)}</span>`
        : st === 'complete' && !failed ? `<button type="button" class="dialog__button" data-panel-action="remove" data-model="${esc(x.name)}">Remove</button>`
          : `<button type="button" class="dialog__button dialog__button--primary" data-panel-action="${failed ? 'redownload' : 'download'}" data-model="${esc(x.name)}">${st === 'missing' ? 'Download' : 'Download again'}</button>`
            + (st !== 'missing' ? ` <button type="button" class="dialog__button" data-panel-action="remove" data-model="${esc(x.name)}">Remove</button>` : '');
      return `<li class="detect-dialog__model detect-dialog__model--${st}">
        <div class="detect-dialog__row"><label><input type="checkbox" data-panel-action="use" data-model="${esc(x.name)}"${use ? ' checked' : ''}${st === 'complete' ? '' : ' disabled'}>
          <b>${esc(x.title)}</b></label> <span class="detect-dialog__state">${failed ? 'failed to run' : esc(STATE_TEXT[st])} · ${megabytes(bytesOf(x.files))}</span> ${action}</div>
        <p class="detect-dialog__text">${esc(summary(x))}</p>
        <p class="detect-dialog__text"><a href="${esc(x.homepage)}" target="_blank" rel="noopener noreferrer">model</a> ·
          <a href="${esc(x.project)}" target="_blank" rel="noopener noreferrer">project</a> ·
          <a href="${esc(x.paper)}" target="_blank" rel="noopener noreferrer">paper</a> · license
          <a href="${esc(x.license_url)}" target="_blank" rel="noopener noreferrer">${esc(x.license)}</a></p></li>`;
    }).join('');
    const rest = mine().filter((x) => files && files.models[x.name] !== 'complete' && !downloading[x.name]);
    return `<p class="detect-dialog__text">${text.panel} They run with onnxruntime-web (${megabytes(m.ort ? bytesOf(m.ort.files) : 0)}, MIT,
        ${files ? esc(STATE_TEXT[files.ort]) : 'not downloaded'}), which comes with the first model and goes with the last.
        ${text.backend}</p>
      <ul class="detect-dialog__models">${rows}</ul>
      ${rest.length > 1 ? `<p><button type="button" class="dialog__button" data-panel-action="download-all">Download all missing (${megabytes(rest.reduce((n, x) => n + bytesOf(x.files), 0))})</button></p>` : ''}
      ${env.extra ? env.extra() : ''}`;
  }

  async function open() {
    const m = await local.getManifest();
    await refresh();
    const opened = dialog.panel({
      title: 'Optional models',
      render: panelHTML,
      onAction: async (/** @type {string} */ action, /** @type {HTMLElement} */ el) => {
        const name = el.dataset.model || '';
        if (action === 'download') { downloadModels([name]); return; }
        if (action === 'redownload' && m) { await removeModel(local.base, m, name); changedInPanel = true; downloadModels([name]); return; }
        if (action === 'download-all' && m) { downloadModels(mine().map((x) => x.name).filter((n) => files && files.models[n] !== 'complete')); return; }
        if (action === 'remove' && m) {
          await removeModel(local.base, m, name);
          await refresh();
          await local.setModels(inUse());
          changedInPanel = true;
          return;
        }
        if (action === 'use') { settings.use[name] = /** @type {HTMLInputElement} */ (el).checked; save(); await local.setModels(inUse()); changedInPanel = true; return; }
        if (env.onAction && env.onAction(action, el)) changedInPanel = true;
      },
    });
    panel = opened;
    changedInPanel = false;
    await opened.done;
    panel = null;
    if (changedInPanel) { changedInPanel = false; env.onChanged(); }
  }

  return { refresh, inUse, onFailed, askConsent, download: downloadModels, open };
}
