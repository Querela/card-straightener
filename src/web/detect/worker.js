// @ts-check
/* Module worker for the detection in the browser (plan 17): runs detect/engine.js off the page's
 * thread. Created by detect/client.js with new Worker(new URL('./worker.js', import.meta.url),
 * {type: 'module'}), which works unbuilt and in the Vite build. Messages: {id, type, ...} in,
 * {id, ok, value | error} out, plus {type: 'progress' | 'modelFailed' | 'modelRuns' | 'step'} events.
 */
import { createEngine } from './engine.js';
import { cachedFetch, cleanup } from './offline.js';

/** @type {ReturnType<typeof createEngine> | null} */
let engine = null;
const post = (/** @type {any} */ msg, /** @type {Transferable[]} */ transfer = []) => /** @type {any} */ (self).postMessage(msg, transfer);

/** The detection starts a step; arrives while Python still computes. @param {string} name */
const onStep = (name) => post({ type: 'step', name });

/** @param {any} msg */
async function handle(msg) {
  switch (msg.type) {
    case 'init': {
      const base = new URL(msg.base);
      engine = createEngine({
        base, manifest: msg.manifest, fetchFile: cachedFetch(base),
        onProgress: (p) => post({ type: 'progress', ...p }),
        onModelFailed: (name, error) => post({ type: 'modelFailed', name, error }),
      });
      cleanup(base, msg.manifest).catch(() => {});
      return { jspi: engine.jspi };
    }
    case 'load': await need().load(); return true;
    case 'models': need().setModels(msg.names); if (msg.clear) need().clearFailed(); return need().failed;
    case 'detect': return need().detect(msg.key, new Uint8Array(msg.pixels), msg.width, msg.height, msg.options || {}, onStep);
    case 'select': return need().select(msg.key, msg.options, onStep);
    case 'outline': return need().outline(msg.key);
    case 'lineart': return need().lineart(msg.key, { ...msg.options, ...(msg.pixels ? { pixels: new Uint8Array(msg.pixels) } : {}) },
      (model) => post({ type: 'modelRuns', name: model }));
    case 'lineartPicture': return need().lineartPicture(msg.key, msg.name);
    case 'lineartLegend': return need().lineartLegend(msg.key);
    case 'lineartSVG': return need().lineartSVG(msg.key, msg.name, msg.dpi);
    case 'info': return need().info(new Uint8Array(msg.pixels), msg.width, msg.height);
    case 'layer': return need().layer(msg.key, msg.name);
    default: throw new Error(`unknown message ${msg.type}`);
  }
}

function need() {
  if (!engine) throw new Error('the detection worker was not initialised');
  return engine;
}

self.addEventListener('message', async (e) => {
  const msg = /** @type {MessageEvent} */ (e).data;
  try {
    const value = await handle(msg);
    post({ id: msg.id, ok: true, value }, value && value.data instanceof Uint8Array ? [value.data.buffer] : []);
  } catch (err) {
    post({ id: msg.id, ok: false, error: String(/** @type {any} */ (err)?.message || err) });
  }
});
