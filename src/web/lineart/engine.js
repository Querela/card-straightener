// @ts-check
/* Where the line art is computed (plan 30): on the backend (POST /api/lineart) or in this browser
 * (detect/client.js), with the same Python code. As in the picker, a static page can only use the
 * browser, after the user agreed to the download; with a backend the browser is a choice.
 */
import { createLocalDetector } from '../detect/client.js';
import { createModels } from '../detect/models.js';
import { missingBytes } from '../detect/offline.js';
import { maker, usedModels } from '../lib/maker.js';
import { createBridge } from '../lib/storage.js';

/** @typedef {{name: string, sha: string, file: File, bitmap: ImageBitmap, path?: string}} Card path: on the backend, once uploaded */
/** @typedef {{status: string, source: 'bridge' | 'browser' | null, browser: string, progress: number}} EngineState */

const KEY = 'cs.lineart.engine';

/**
 * @param {{dialog: any, toasts: any, onState: (s: EngineState) => void, onChanged: () => void, onModelRuns: (name: string) => void}} env
 *   onChanged: other models or another place to compute, so the drawing may change
 */
export function createEngine(env) {
  const { dialog, toasts } = env;
  /** @type {{source: 'auto' | 'browser', use: Record<string, boolean>}} */
  const settings = { source: 'auto', use: {} };
  try { Object.assign(settings, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch { /* defaults */ }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(settings)); } catch { /* private mode */ } };

  let status = 'offline';
  let progress = 0;
  const bridge = createBridge({ onStatus: (s) => { status = s.status; report(); } });
  const local = createLocalDetector({
    onState: (s) => { progress = s.progress; report(); },
    onModelFailed: (name, error) => models.onFailed(name, error),
    onModelRuns: env.onModelRuns,
  });
  const models = createModels({
    use: 'lineart', local, dialog, toasts, settings, save,
    text: {
      from: 'the drawing uses it now', without: 'drawing without it', where: 'the status ▾ › Optional models…',
      noneHere: 'This copy cannot draw in the browser (build it with <code>uv run scripts/build_offline.py</code>).',
      panel: 'Models for the line art in this browser. It works without them; each adds something on its own and can be removed again. The corner picker shares some of them.',
      backend: 'The backend uses its own models (<code>card-straightener models</code>).',
    },
    onFiles: () => report(),
    onChanged: () => { if (source() === 'browser') env.onChanged(); },
  });

  const browserOK = () => !['none', 'unknown'].includes(local.state);
  /** @returns {'bridge' | 'browser' | null} */
  function source() {
    if (status === 'static') return browserOK() ? 'browser' : null;
    return settings.source === 'browser' && browserOK() ? 'browser' : 'bridge';
  }
  const report = () => env.onState({ status, source: source(), browser: local.state, progress });

  /** Load the runtime and the chosen models; asks before the first download. @param {boolean} agreed the user chose the browser just now */
  async function ensureBrowser(agreed) {
    if (local.state === 'ready') return true;
    const answer = await models.askConsent((size) => ({
      title: 'Draw in this browser?',
      intro: `The line art runs the same Python code as the backend, here in your browser (Pyodide with NumPy and OpenCV).
        It needs a one-time download of <b>${size}</b>; it is kept by the browser, so it then works offline too.
        The first drawing of a card takes about 10 s, later changes about 1 s. Your pictures stay on this device.`,
      models: 'The ticked ones are recommended: without them the drawing is much busier.',
      button: agreed ? 'Download' : 'Download and draw',
    }));
    if (!answer.agreed) return false;
    try {
      await Promise.all([local.load(), answer.models.length ? models.download(answer.models, true) : null]);
      await models.refresh();
      return true;
    } catch (err) {
      toasts.show(`Could not load the line art: ${/** @type {Error} */ (err).message}`, 'error', 9000);
      return false;
    }
  }

  /** Make the place to compute ready, with the questions that needs. @returns {Promise<'bridge' | 'browser' | null>} */
  async function ensure() {
    if (status !== 'static' && !bridge.connected) await bridge.check();
    if (status === 'static') await local.getManifest();
    const src = source();
    if (src === 'browser') return (await ensureBrowser(false)) ? 'browser' : null;
    if (src === null) {
      toasts.show('This copy cannot draw: it has neither the backend (card-straightener webapp) nor the browser files.', 'error', 9000);
      return null;
    }
    while (!bridge.connected && !(await bridge.check())) {
      const m = await local.getManifest();
      const choice = await dialog.ask({
        title: 'Backend not reachable',
        message: `The Python backend (card-straightener webapp) does not answer. You can try again${m ? ', or draw here in the browser: the same code, a bit slower.' : '.'}`,
        buttons: [{ label: 'Try again', value: 'retry', primary: true }, ...(m ? [{ label: 'Draw in this browser', value: 'browser' }] : []), { label: 'Cancel', value: '' }],
      });
      if (choice === 'browser') { settings.source = 'browser'; save(); report(); return (await ensureBrowser(true)) ? 'browser' : null; }
      if (choice !== 'retry') return null;
    }
    return 'bridge';
  }

  /** @param {Card} card */
  async function path(card) {
    if (!card.path) card.path = (await bridge.upload(card.file, card.name)).path;
    return card.path;
  }

  /** @type {Promise<unknown>} the backend works on one drawing at a time */
  let last = Promise.resolve();
  let turn = 0;

  local.getManifest().then((m) => { if (m) models.refresh(); else report(); });

  return {
    start: () => bridge.start(),
    check: () => bridge.check(),
    source,
    ensure,
    get local() { return local; },
    get preference() { return settings.source; },
    /** @param {'auto' | 'browser'} value */
    setSource(value) { settings.source = value; save(); report(); env.onChanged(); },
    get browserAvailable() { return browserOK(); },
    /** Is the runtime here already, so that drawing needs no question? */
    async ready() {
      if (source() !== 'browser') return true;
      const m = await local.getManifest();
      return !!m && (await missingBytes(local.base, [...m.runtime.files, m.runtime.package])) === 0;
    },
    openModels: models.open,
    /** Offer the download of one model that a control needs. @param {string} name @param {string} why @returns {Promise<boolean>} started */
    async offer(name, why) {
      if (source() !== 'browser') {
        await dialog.ask({ title: 'Model not installed', message: `${why} Install it for the backend: uv run card-straightener models ${name}`, buttons: [{ label: 'OK', value: '', primary: true }] });
        return false;
      }
      const m = local.manifest && local.manifest.models.find((x) => x.name === name);
      if (!m) return false;
      const size = (m.files.reduce((n, f) => n + f.size, 0) / 1e6).toFixed(0);
      const yes = await dialog.ask({ title: 'Download a model?', message: `${why} It is a one-time download of ${size} MB, kept by the browser.`,
        buttons: [{ label: 'Download', value: 'yes', primary: true }, { label: 'Cancel', value: '' }] });
      if (yes !== 'yes') return false;
      await models.download([name], true);
      return models.inUse().includes(name);
    },
    /**
     * The drawing: `pictures.info` of the backend with what made it (`maker`), or {superseded: true} if a newer call replaced this one.
     * @param {Card} card @param {Record<string, any>} options @param {boolean} colors @param {boolean} [composition] also what the pictures of the composition need @returns {Promise<any>}
     */
    async run(card, options, colors, composition = false) {
      const mine = ++turn;
      if (source() === 'browser') {
        const here = await local.lineart(card.sha, card.bitmap, { models: models.inUse(), options, colors, composition });
        return { ...here, maker: maker('lineart', { where: 'browser', models: usedModels(here.used, local.manifest?.models) }) };
      }
      const p = /** @type {string} */ (await path(card));
      await last.catch(() => {});
      if (mine !== turn) return { superseded: true };
      const job = bridge.lineart({ path: p, options, colors, composition });
      let done = false;
      last = job.catch(() => {}).then(() => { done = true; });
      bridge.followSteps(p, () => !done && mine === turn, env.onModelRuns); // in the browser the worker tells
      const info = await job;
      return mine === turn ? { ...info, maker: maker('lineart', { where: 'backend', models: usedModels(info.used) }) } : { superseded: true };
    },
    /** A picture of that drawing. @param {Card} card @param {Record<string, any>} options @param {string} name @returns {Promise<ImageBitmap>} */
    async picture(card, options, name) {
      if (source() === 'browser') return createImageBitmap(await local.lineartPicture(card.sha, name));
      return createImageBitmap(await bridge.lineartFile({ path: await path(card), options, picture: name }));
    },
    /** Its colours by number, with their pens: {colors: [{number, color, share, pen, pen_color, difference, poor}], poor_share}.
     * @param {Card} card @param {Record<string, any>} options @returns {Promise<any>} */
    async legend(card, options) {
      if (source() === 'browser') return local.lineartLegend(card.sha);
      return bridge.lineart({ path: await path(card), options, legend: true });
    },
    /** The palettes of pens: of the backend, on a static page those of the build. @returns {Promise<{palettes: any[], errors: {file: string, error: string}[]}>} */
    async palettes() {
      if (status === 'static') {
        const res = await fetch('palettes.json');
        return res.ok ? res.json() : { palettes: [], errors: [] };
      }
      return bridge.connected ? bridge.palettes() : { palettes: [], errors: [] };
    },
    /** @param {Card} card @param {Record<string, any>} options @param {string} name result, colors or numbers @param {number} dpi @returns {Promise<Blob>} */
    async svg(card, options, name, dpi) {
      if (source() === 'browser') return new Blob([await local.lineartSVG(card.sha, name, dpi)], { type: 'image/svg+xml' });
      return bridge.lineartFile({ path: await path(card), options, svg: name, dpi });
    },
  };
}
