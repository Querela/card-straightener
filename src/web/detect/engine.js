// @ts-check
/* The detection in the browser (plan 17): Pyodide with our OpenCV build runs the unchanged Python
 * pipeline (src/card_straightener/browser.py), onnxruntime-web runs the optional models around it.
 * No DOM and no bundler magic, so the same module runs in the page's worker (detect/worker.js),
 * unbuilt or built, and in Node (scripts/pyodide/smoke.mjs). All files come from the offline
 * bundle (scripts/build_offline.py, manifest offline.json) at `base`.
 *
 * Model steps: depth runs before the pipeline (its map goes in), text detection after it (its
 * notes are added), TEED inside the occlusion step through JSPI (pyodide.ffi.run_sync), which only
 * some browsers have. Every model is optional: a missing or failing one is skipped and noted.
 */

/**
 * @typedef {{path: string, size: number, sha256: string, index?: number}} OfflineFile
 * @typedef {{name: string, title: string, summary: string, changes_outline: boolean, needs_jspi?: boolean,
 *   homepage: string, project: string, license: string, license_url: string, paper: string, files: OfflineFile[]}} OfflineModel
 * @typedef {{format: number, version: string, built: string,
 *   runtime: {pyodide: string, index: string, numpy: string, opencv: string, files: OfflineFile[], package: OfflineFile},
 *   ort?: {version: string, index: string, files: OfflineFile[]}, models: OfflineModel[]}} Manifest
 * @typedef {(file: OfflineFile, onBytes?: (n: number) => void) => Promise<Uint8Array>} FetchFile
 * @typedef {{phase: string, loaded: number, total: number}} Progress
 */

/** The URL of a bundle file; files outside the hashed folders carry their hash as a query. @param {URL} base @param {OfflineFile} f */
export function fileURL(base, f) {
  const hashed = /^(pyodide|ort)\/[^/]+\//.test(f.path); // pyodide/<hash8>/…, ort/<version>/…; Pyodide fetches these without a query
  return new URL(hashed ? f.path : `${f.path}?v=${f.sha256.slice(0, 8)}`, base).href;
}

/**
 * Answer fetches of these URLs from memory until the returned function is called. Pyodide fetches its
 * files itself (the standard library, the lock, the wheels); the engine has just read them from the
 * Cache API, so the start works offline without relying on the service worker (a dedicated worker
 * is not always controlled by it, e.g. when the page was not when it started).
 * @param {Map<string, Uint8Array>} held
 */
function serveFrom(held) {
  const real = globalThis.fetch;
  if (typeof real !== 'function') return () => {};
  /** @type {Record<string, string>} */
  const TYPES = { wasm: 'application/wasm', json: 'application/json', mjs: 'text/javascript', js: 'text/javascript' };
  globalThis.fetch = (input, init) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    const data = held.get(new URL(url, globalThis.location ? globalThis.location.href : undefined).href);
    if (!data) return real(input, init);
    const ext = url.split('?')[0].split('.').pop() || '';
    return Promise.resolve(new Response(/** @type {BodyInit} */ (/** @type {unknown} */ (data)), { headers: { 'Content-Type': TYPES[ext] || 'application/octet-stream' } }));
  };
  return () => { globalThis.fetch = real; held.clear(); };
}

/**
 * @param {{base: URL, manifest: Manifest, fetchFile: FetchFile, onProgress?: (p: Progress) => void,
 *   onModelFailed?: (name: string, error: string) => void, indexPath?: string}} opts
 *   indexPath: Pyodide's indexURL as a path (Node); default the URL of runtime.index
 */
export function createEngine(opts) {
  const { base, manifest } = opts;
  const progress = opts.onProgress || (() => {});
  /** @type {any} */ let py = null;
  /** @type {any} */ let browser = null;
  /** @type {Promise<void> | null} */ let loading = null;
  /** @type {any} */ let ort = null;
  /** @type {Map<string, Promise<any>>} */ const sessions = new Map();
  /** @type {Set<string>} */ let enabled = new Set();
  /** @type {Set<string>} */ const failed = new Set();
  const jspi = typeof WebAssembly !== 'undefined' && 'Suspending' in WebAssembly;

  /** Fetch every runtime file first (byte progress, and they land in the cache), then start Pyodide. */
  async function load() {
    if (!loading) loading = (async () => {
      const rt = manifest.runtime;
      const files = [...rt.files, rt.package];
      const total = files.reduce((n, f) => n + f.size, 0);
      let done = 0;
      /** @type {Uint8Array} */ let pkg = new Uint8Array(0);
      /** @type {Map<string, Uint8Array>} the runtime's bytes by URL, for Pyodide's own fetches during the start */
      const held = new Map();
      await Promise.all(files.map(async (f) => {
        let last = 0;
        const data = await opts.fetchFile(f, (n) => { done += n - last; last = n; progress({ phase: 'download', loaded: done, total }); });
        done += f.size - last;
        progress({ phase: 'download', loaded: done, total });
        if (f === rt.package) pkg = data;
        else held.set(fileURL(base, f), data);
      }));
      progress({ phase: 'start', loaded: total, total });
      const restore = serveFrom(held);
      const index = opts.indexPath || new URL(rt.index, base).href;
      const { loadPyodide } = await import(/* @vite-ignore */ new URL(`${rt.index}pyodide.mjs`, base).href);
      py = await loadPyodide({ indexURL: index, lockFileURL: `${index}pyodide-lock.json`, checkAPIVersion: true });
      try {
        await py.loadPackage(['numpy', 'opencv-python'], { messageCallback: () => {} });
      } finally {
        restore();
      }
      py.unpackArchive(pkg, 'zip', { extractDir: '/home/pyodide/cs' });
      py.runPython("import sys; sys.path.insert(0, '/home/pyodide/cs')");
      browser = py.pyimport('card_straightener.browser');
      /** @type {any} */ (globalThis).csRunModel = async (/** @type {string} */ name, /** @type {number} */ index, /** @type {Uint8Array} */ data, /** @type {any} */ dims) => {
        const out = await runModel(name, index, floats(data), Array.from(dims));
        return { data: bytes(out.data), dims: out.dims };
      };
      progress({ phase: 'ready', loaded: total, total });
    })().catch((err) => { loading = null; throw err; });
    return loading;
  }

  /** @param {Uint8Array} b */
  const floats = (b) => new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
  /** @param {Float32Array} f */
  const bytes = (f) => new Uint8Array(f.buffer, f.byteOffset, f.byteLength);

  /** @param {string} name */
  const model = (name) => manifest.models.find((m) => m.name === name);

  async function loadOrt() {
    if (ort) return ort;
    const o = /** @type {any} */ (manifest.ort);
    if (!o) throw new Error('onnxruntime-web is not in this build');
    const mod = await import(/* @vite-ignore */ new URL(`${o.index}ort.wasm.min.mjs`, base).href);
    const lib = mod.default && mod.default.InferenceSession ? mod.default : mod;
    const wasm = o.files.find((/** @type {OfflineFile} */ f) => f.path.endsWith('.wasm'));
    lib.env.wasm.numThreads = 1; // threads need cross-origin isolation, which static hosting cannot give
    lib.env.wasm.wasmPaths = new URL(o.index, base).href;
    lib.env.wasm.wasmBinary = await opts.fetchFile(wasm);
    ort = lib;
    return ort;
  }

  /** @param {string} name @param {number} index */
  function session(name, index) {
    const key = `${name}/${index}`;
    if (!sessions.has(key)) {
      sessions.set(key, (async () => {
        const m = model(name);
        const f = m && m.files.find((x) => (x.index ?? 0) === index);
        if (!f) throw new Error(`no file ${index} of model ${name} in this build`);
        const lib = await loadOrt();
        return lib.InferenceSession.create(await opts.fetchFile(f), { executionProviders: ['wasm'], logSeverityLevel: 3 });
      })());
      sessions.get(key)?.catch(() => sessions.delete(key));
    }
    return /** @type {Promise<any>} */ (sessions.get(key));
  }

  /** Run a model; a failure marks it unusable for this session (the page offers a new download).
   * @param {string} name @param {number} index @param {Float32Array} data @param {number[]} dims */
  async function runModel(name, index, data, dims) {
    try {
      const s = await session(name, index);
      const out = await s.run({ [s.inputNames[0]]: new ort.Tensor('float32', data, dims) });
      const t = out[s.outputNames[0]];
      return { data: /** @type {Float32Array} */ (t.data), dims: Array.from(/** @type {number[]} */ (t.dims)) };
    } catch (err) {
      const msg = String(/** @type {any} */ (err)?.message || err).slice(0, 300);
      failed.add(name);
      sessions.delete(`${name}/${index}`);
      if (browser) browser.mark_failed(name, msg);
      if (opts.onModelFailed) opts.onModelFailed(name, msg);
      throw err;
    }
  }

  /** @param {string} name */
  const usable = (name) => enabled.has(name) && !failed.has(name) && !!model(name);

  /** Call a Python function and convert its (bytes, shape) result. @param {any} fn @param {...any} args */
  function pair(fn, ...args) {
    const res = fn(...args);
    if (res === undefined || res === null) return null;
    const [data, shape] = res.toJs();
    res.destroy();
    return { data: /** @type {Uint8Array} */ (data), shape: /** @type {number[]} */ (shape) };
  }

  return {
    load,
    get loaded() { return !!browser; },
    jspi,
    /** Models the page has complete and switched on (others are skipped). @param {string[]} names */
    setModels(names) {
      enabled = new Set(names);
      if (browser) browser.set_models(py.toPy([...enabled].filter((n) => !failed.has(n))));
    },
    /** Models that failed in this session. */
    get failed() { return [...failed]; },
    /** Forget failures (after a new download). @param {string} [name] */
    clearFailed(name) { if (name) failed.delete(name); else failed.clear(); },
    /**
     * @param {string} key the picture's sha256 @param {Uint8Array | Uint8ClampedArray} rgba @param {number} width @param {number} height
     * @param {{occlusion?: boolean, edgeModel?: boolean, name?: string, single?: boolean, card?: number}} [o]
     *   single: forced single card mode; card: rank of the card to give (plan 20)
     */
    async detect(key, rgba, width, height, o = {}) {
      await load();
      browser.set_models(py.toPy([...enabled].filter((n) => !failed.has(n))));
      const t0 = Date.now();
      browser.prepare(new Uint8Array(rgba.buffer, rgba.byteOffset, rgba.byteLength), width, height, key, o.name || 'picture');
      /** @type {{data: Float32Array, dims: number[]} | null} */ let depth = null;
      /** @type {Record<string, number>} the model steps around the pipeline, in s */
      const steps = {};
      if (usable('depth')) {
        const t = Date.now();
        const x = /** @type {{data: Uint8Array, shape: number[]}} */ (pair(browser.depth_input, key));
        depth = await runModel('depth', 0, floats(x.data), x.shape).catch(() => null);
        if (depth) steps.depth = (Date.now() - t) / 1000;
      }
      const optsJSON = JSON.stringify({ occlusion: !!o.occlusion, edge_model: !!o.edgeModel, single: !!o.single, card: o.card || 1 });
      const args = [key, optsJSON, depth ? bytes(depth.data) : undefined, depth ? depth.dims : undefined]; // undefined: Python None
      // TEED runs inside the pipeline: only with stack switching (JSPI); otherwise it is skipped and noted
      const hint = JSON.parse(o.occlusion && o.edgeModel && usable('edges') && jspi
        ? await browser.run.callPromising(...args) : browser.run(...args));
      return afterRun(key, hint, steps, t0);
    },
    /**
     * Another card of the last detection of this picture (plan 20): no new detection, only the steps
     * after it (refinement, output, occlusion) and the text detector.
     * @param {string} key @param {{card: number, occlusion?: boolean, edgeModel?: boolean}} o
     */
    async select(key, o) {
      await load();
      const t0 = Date.now();
      const args = [key, JSON.stringify({ card: o.card })];
      const hint = JSON.parse(o.occlusion && o.edgeModel && usable('edges') && jspi
        ? await browser.select.callPromising(...args) : browser.select(...args));
      return afterRun(key, hint, {}, t0);
    },
    /** @param {string} key */
    async outline(key) { await load(); return JSON.parse(browser.outline(key)); },
    /** A debug layer as RGBA pixels. @param {string} key @param {string} name */
    async layer(key, name) {
      await load();
      const x = /** @type {{data: Uint8Array, shape: number[]}} */ (pair(browser.layer, key, name));
      return { data: x.data, width: x.shape[1], height: x.shape[0] };
    },
  };

  /**
   * The steps after the pipeline: the text detector on the straightened card, the timings.
   * @param {string} key @param {any} hint @param {Record<string, number>} steps @param {number} t0
   */
  async function afterRun(key, hint, steps, t0) {
    if (!hint.error) {
      let prob = null;
      if (usable('ocr')) {
        const x = pair(browser.layout_input, key);
        const t = Date.now();
        if (x) prob = await runModel('ocr', 0, floats(x.data), x.shape).catch(() => null);
        if (prob) steps.layout_model = (Date.now() - t) / 1000;
      }
      hint = JSON.parse(prob ? browser.apply_layout(key, bytes(prob.data), prob.dims) : browser.apply_layout(key));
    }
    hint.timings = { ...(hint.timings || {}), ...steps, browser_total: (Date.now() - t0) / 1000 };
    return hint;
  }
}
