// @ts-check
/* Where a card is examined (plan 34): on the backend (POST /api/info) or in this browser (detect/client.js), with
 * the same Python code. No model is needed. As in the other apps, a static page can only use the browser, after the
 * user agreed to the download; with a backend the browser is a choice.
 */
import { createLocalDetector } from '../detect/client.js';
import { megabytes, missingBytes } from '../detect/offline.js';
import { createBridge } from '../lib/storage.js';

/** @typedef {{name: string, file: File, bitmap: ImageBitmap}} Card */
/** @typedef {{status: string, source: 'bridge' | 'browser' | null, browser: string, progress: number}} EngineState */

const KEY = 'cs.info.engine';

/** @param {{dialog: any, toasts: any, onState: (s: EngineState) => void}} env */
export function createEngine({ dialog, toasts, onState }) {
  /** @type {'auto' | 'browser'} */ let preference = 'auto';
  try { if (localStorage.getItem(KEY) === 'browser') preference = 'browser'; } catch { /* the default */ }
  let status = 'offline', progress = 0;
  const bridge = createBridge({ onStatus: (s) => { status = s.status; report(); } });
  const local = createLocalDetector({ onState: (s) => { progress = s.progress; report(); } });

  const browserOK = () => !['none', 'unknown'].includes(local.state);
  /** @returns {'bridge' | 'browser' | null} */
  function source() {
    if (status === 'static') return browserOK() ? 'browser' : null;
    return preference === 'browser' && browserOK() ? 'browser' : 'bridge';
  }
  const report = () => onState({ status, source: source(), browser: local.state, progress });

  /** @param {'auto' | 'browser'} value */
  function setSource(value) {
    preference = value;
    try { localStorage.setItem(KEY, value); } catch { /* private mode */ }
    report();
  }

  /** Load the runtime; asks before the first download. */
  async function ensureBrowser() {
    if (local.state === 'ready') return true;
    const m = await local.getManifest();
    if (!m) return false;
    const missing = await missingBytes(local.base, [...m.runtime.files, m.runtime.package]);
    if (missing) {
      const answer = await dialog.ask({
        title: 'Examine cards in this browser?',
        message: `This runs the same Python code as the backend, here in your browser. It needs a one-time download of ${megabytes(missing)}, which the browser keeps, so it then works offline too. Your pictures stay on this device.`,
        buttons: [{ label: 'Download', value: 'yes', primary: true }, { label: 'Cancel', value: '' }],
      });
      if (answer !== 'yes') return false;
    }
    try {
      await local.load();
      return true;
    } catch (err) {
      toasts.show(`Could not load what is needed: ${/** @type {Error} */ (err).message}`, 'error', 9000);
      return false;
    }
  }

  /** Make the place to compute ready, with the questions that needs. @returns {Promise<'bridge' | 'browser' | null>} */
  async function ensure() {
    if (status !== 'static' && !bridge.connected) await bridge.check();
    if (status === 'static' || preference === 'browser') await local.getManifest();
    const src = source();
    if (src === 'browser') return (await ensureBrowser()) ? 'browser' : null;
    if (src === null) {
      toasts.show('This copy cannot examine cards: it has neither the backend (card-straightener webapp) nor the browser files.', 'error', 9000);
      return null;
    }
    while (!bridge.connected && !(await bridge.check())) {
      const m = await local.getManifest();
      const choice = await dialog.ask({
        title: 'Backend not reachable',
        message: `The Python backend (card-straightener webapp) does not answer. You can try again${m ? ', or examine the card here in the browser, with the same code.' : '.'}`,
        buttons: [{ label: 'Try again', value: 'retry', primary: true }, ...(m ? [{ label: 'Use this browser', value: 'browser' }] : []), { label: 'Cancel', value: '' }],
      });
      if (choice === 'browser') { setSource('browser'); return (await ensureBrowser()) ? 'browser' : null; }
      if (choice !== 'retry') return null;
    }
    return 'bridge';
  }

  local.getManifest().then(report);

  return {
    start: () => bridge.start(),
    check: () => bridge.check(),
    source,
    setSource,
    get preference() { return preference; },
    get browserAvailable() { return browserOK(); },
    /** What the card shows (`CardInfo.record`); null if the user did not agree to what that needs. @param {Card} card @returns {Promise<any>} */
    async inspect(card) {
      const src = await ensure();
      if (!src) return null;
      if (src === 'browser') return local.info(card.bitmap);
      return bridge.info((await bridge.upload(card.file, card.name)).path);
    },
    /** The record of a picture whose boxes were kept; null if there is none, or no backend. @param {string} sha @returns {Promise<any>} */
    async keptBoxes(sha) {
      if (status === 'static' || !bridge.connected) return null;
      try { return (await bridge.keptBoxes(sha)).record; } catch { return null; } // e.g. an older backend: the card shows without them
    },
    /** Keep the checked boxes of a card as test data (plan 35), only with the backend. @param {Card} card @param {Record<string, number[]>} boxes @returns {Promise<{file: string}>} */
    async keepBoxes(card, boxes) {
      const { path } = await bridge.upload(card.file, card.name);
      return bridge.keepBoxes({ path, name: card.name, boxes });
    },
  };
}
