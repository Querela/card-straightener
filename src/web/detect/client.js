// @ts-check
/* The page's side of the detection in the browser (plan 17): one module worker (detect/worker.js)
 * per page, started on the first call, with a promise API. Results are keyed by the picture's
 * sha256, so a picture opened from disk needs no upload. Layers come back as pixels and become
 * object URLs here (our OpenCV build has no PNG encoder).
 */
import { loadManifest, status } from './offline.js';

/** @typedef {import('./engine.js').Manifest} Manifest */
/** @typedef {'unknown' | 'none' | 'idle' | 'loading' | 'ready' | 'failed'} DetectorState */

/**
 * @param {{base?: URL, onState?: (s: {state: DetectorState, progress: number, error?: string}) => void,
 *   onModelFailed?: (name: string, error: string) => void, onModelRuns?: (name: string) => void, onStep?: (name: string) => void}} [opts]
 *   onModelRuns: the line art starts a model; onStep: the detection starts a step
 */
export function createLocalDetector(opts = {}) {
  const base = opts.base || new URL('./', document.baseURI);
  /** @type {Worker | null} */ let worker = null;
  /** @type {Manifest | null} */ let manifest = null;
  /** @type {Promise<Manifest | null> | null} */ let manifestPromise = null;
  /** @type {Promise<void> | null} */ let loading = null;
  /** @type {DetectorState} */ let state = 'unknown';
  let progress = 0;
  let jspi = false;
  let nextId = 1;
  /** @type {Map<number, {resolve: (v: any) => void, reject: (e: Error) => void}>} */
  const pending = new Map();
  /** @type {string[]} pictures the worker has for the line art, as many as it keeps (lineart/browser.py KEEP) */
  let lineartKeys = [];
  /** @type {Map<string, string>} object URLs of layers, by sha256 + name */
  const layerURLs = new Map();

  /** @param {DetectorState} s @param {string} [error] */
  function setState(s, error) {
    state = s;
    if (opts.onState) opts.onState({ state, progress, error });
  }

  /** The manifest (fetched once); null when this site has no browser detection. */
  function getManifest() {
    if (!manifestPromise) {
      manifestPromise = loadManifest(base).then((m) => {
        manifest = m;
        if (state === 'unknown') setState(m ? 'idle' : 'none');
        return m;
      }, () => { setState('none'); return null; });
    }
    return manifestPromise;
  }

  /** @param {string} type @param {any} [data] @param {Transferable[]} [transfer] @returns {Promise<any>} */
  function call(type, data = {}, transfer = []) {
    if (!worker) throw new Error('detection not started');
    const id = nextId++;
    const w = worker;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      w.postMessage({ id, type, ...data }, transfer);
    });
  }

  function startWorker() {
    worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' });
    worker.addEventListener('message', (e) => {
      const msg = e.data;
      if (msg.type === 'progress') {
        progress = msg.total ? msg.loaded / msg.total : 0;
        if (msg.phase !== 'ready') setState('loading');
        return;
      }
      if (msg.type === 'modelFailed') { if (opts.onModelFailed) opts.onModelFailed(msg.name, msg.error); return; }
      if (msg.type === 'modelRuns') { if (opts.onModelRuns) opts.onModelRuns(msg.name); return; }
      if (msg.type === 'step') { if (opts.onStep) opts.onStep(msg.name); return; }
      const p = pending.get(msg.id);
      if (!p) return;
      pending.delete(msg.id);
      if (msg.ok) p.resolve(msg.value); else p.reject(new Error(msg.error));
    });
    worker.addEventListener('error', (e) => {
      for (const p of pending.values()) p.reject(new Error(e.message || 'the detection worker failed'));
      pending.clear();
    });
  }

  /** Start the worker and load Pyodide (downloads what is not cached yet). */
  function load() {
    if (!loading) {
      loading = (async () => {
        const m = await getManifest();
        if (!m) throw new Error('this site has no detection in the browser');
        if (!worker) startWorker();
        setState('loading');
        jspi = (await call('init', { base: base.href, manifest: m })).jspi;
        await call('load');
        progress = 1;
        setState('ready');
      })().catch((err) => {
        loading = null;
        if (worker) { worker.terminate(); worker = null; }
        lineartKeys = [];
        setState('failed', err.message);
        throw err;
      });
    }
    return loading;
  }

  /** RGBA pixels of a decoded picture (orientation as shown). @param {ImageBitmap | HTMLImageElement} img */
  function pixels(img) {
    const w = 'naturalWidth' in img ? img.naturalWidth : img.width;
    const h = 'naturalHeight' in img ? img.naturalHeight : img.height;
    const canvas = typeof OffscreenCanvas !== 'undefined' ? new OffscreenCanvas(w, h) : Object.assign(document.createElement('canvas'), { width: w, height: h });
    const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d', { willReadFrequently: true }));
    ctx.drawImage(img, 0, 0);
    return { data: ctx.getImageData(0, 0, w, h).data, width: w, height: h };
  }

  /** Forget all layer images: a new detection replaces them (also of the same picture, e.g. other settings). */
  function dropLayers() {
    for (const url of layerURLs.values()) URL.revokeObjectURL(url);
    layerURLs.clear();
  }

  return {
    get state() { return state; },
    get progress() { return progress; },
    get jspi() { return jspi; },
    get base() { return base; },
    get manifest() { return manifest; },
    getManifest,
    /** Downloaded state of runtime and models. */
    async status() { const m = await getManifest(); return m ? status(base, m) : null; },
    load,
    /** Which models to use (complete and switched on). @param {string[]} names @param {boolean} [clearFailed] after a new download */
    async setModels(names, clearFailed = false) { if (worker && loading) { await loading; return call('models', { names, clear: clearFailed }); } return []; },
    /**
     * @param {string} sha @param {ImageBitmap | HTMLImageElement} img
     * @param {{models: string[], occlusion?: boolean, edgeModel?: boolean, name?: string, single?: boolean, check?: boolean, official?: boolean, card?: number}} o
     */
    async detect(sha, img, o) {
      await load();
      await call('models', { names: o.models });
      dropLayers();
      const px = pixels(img);
      const buf = px.data.buffer;
      return call('detect', { key: sha, pixels: buf, width: px.width, height: px.height,
        options: { occlusion: o.occlusion, edgeModel: o.edgeModel, name: o.name, single: o.single, check: o.check, official: o.official, card: o.card } }, [buf]);
    },
    /**
     * Another card of the last detection of this picture (plan 20), without detecting again.
     * @param {string} sha @param {{card: number, occlusion?: boolean, edgeModel?: boolean}} o
     */
    async select(sha, o) {
      await load();
      dropLayers();
      return call('select', { key: sha, options: o });
    },
    /**
     * The line art of a flat card (plan 30); see `lineart` in detect/engine.js for the answer.
     * @param {string} sha @param {ImageBitmap | HTMLImageElement} img @param {{models: string[], options: Record<string, any>, colors?: boolean, composition?: boolean}} o
     */
    async lineart(sha, img, o) {
      await load();
      await call('models', { names: o.models });
      const px = lineartKeys.includes(sha) ? null : pixels(img);
      lineartKeys = [...lineartKeys.filter((k) => k !== sha), sha].slice(-2);
      const options = { options: o.options, colors: o.colors, composition: o.composition, ...(px ? { width: px.width, height: px.height } : {}) };
      return call('lineart', { key: sha, options, ...(px ? { pixels: px.data.buffer } : {}) }, px ? [px.data.buffer] : []);
    },
    /** A picture of the last line art of this card. @param {string} sha @param {string} name @returns {Promise<ImageData>} */
    async lineartPicture(sha, name) {
      const px = await call('lineartPicture', { key: sha, name });
      return new ImageData(new Uint8ClampedArray(px.data.buffer), px.width, px.height);
    },
    /** The colours of colour by numbers and their pens. @param {string} sha @returns {Promise<any>} */
    async lineartLegend(sha) { return call('lineartLegend', { key: sha }); },
    /** @param {string} sha @param {string} name result, colors or numbers @param {number} dpi @returns {Promise<string>} */
    async lineartSVG(sha, name, dpi) { return call('lineartSVG', { key: sha, name, dpi }); },
    /** What a flat card shows and where (plan 34), and with the models which card it is (plan 44). @param {ImageBitmap | HTMLImageElement} img @param {string[]} [models] @returns {Promise<any>} */
    async info(img, models = []) {
      await load();
      await call('models', { names: models });
      const px = pixels(img);
      return call('info', { pixels: px.data.buffer, width: px.width, height: px.height }, [px.data.buffer]);
    },
    /** @param {string} sha */
    async outline(sha) { await load(); return call('outline', { key: sha }); },
    /** A debug layer as an object URL (PNG). @param {string} sha @param {string} name */
    async layerURL(sha, name) {
      const k = `${sha}/${name}`;
      const have = layerURLs.get(k);
      if (have) return have;
      await load();
      const px = await call('layer', { key: sha, name });
      const canvas = Object.assign(document.createElement('canvas'), { width: px.width, height: px.height });
      const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
      ctx.putImageData(new ImageData(new Uint8ClampedArray(px.data.buffer), px.width, px.height), 0, 0);
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
      const url = URL.createObjectURL(/** @type {Blob} */ (blob));
      layerURLs.set(k, url);
      return url;
    },
  };
}
