// Load an opencv.js build in Node or a browser and wait until its runtime is ready (plan 13).
//
// opencv.js is an Emscripten UMD script, not an ES module. Depending on the build it exports
// the Module object (onRuntimeInitialized) or a factory returning a promise; both are handled.
// Default: the custom SIMD build of lab/port-eval/wasm/build_opencvjs.sh.

// The path sits in a variable, so a bundler does not inline the file as an asset.
const DEFAULT_PATH = '../../../../dist/port-eval/opencvjs-simd/bin/opencv.js';
const DEFAULT = () => new URL(DEFAULT_PATH, import.meta.url);

/** @param {string | URL} [url] */
export async function loadOpenCV(url = DEFAULT()) {
  const href = String(url);
  let mod;
  if (typeof window === 'undefined' && typeof importScripts === 'undefined') {
    const { createRequire } = await import('node:module');
    const { fileURLToPath } = await import('node:url');
    const require = createRequire(import.meta.url);
    mod = require(href.startsWith('file:') ? fileURLToPath(href) : href);
  } else {
    // Browser / worker: classic script that defines globalThis.cv. Its UMD wrapper calls the factory
    // with the global `Module`; without `locateFile`, Emscripten looks for opencv_js.wasm next to the
    // page or the worker script instead of next to opencv.js.
    const g = /** @type {any} */ (globalThis);
    g.Module = { ...(g.Module || {}), locateFile: (/** @type {string} */ p) => new URL(p, new URL(href, self.location.href)).href };
    if (typeof importScripts === 'function') importScripts(href);
    else await new Promise((ok, fail) => {
      const s = document.createElement('script');
      s.src = href;
      s.onload = ok;
      s.onerror = fail;
      document.head.append(s);
    });
    mod = globalThis.cv;
  }
  return ready(mod);
}

async function ready(mod) {
  if (typeof mod === 'function') mod = await mod();
  // opencv.js 5.1 (Emscripten 6, MODULARIZE): the UMD wrapper exports a real Promise of the Module.
  if (mod instanceof Promise) mod = (await mod.then((m) => ({ m }))).m;
  // Wrapped in { m }: an async function adopts a returned thenable (the Module) as a promise,
  // which can hang. For the same reason `then` is dropped before handing the module out.
  const { m } = await new Promise((ok) => {
    if (mod.Mat && mod.calledRun !== false) ok({ m: mod });
    else mod.onRuntimeInitialized = () => ok({ m: mod });
  });
  if (typeof m.then === 'function') delete m.then;
  return m;
}
