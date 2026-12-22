// Plan 13, Pyodide variant: the whole Python pipeline, unchanged, from self-hosted static files.
//
//   import { createDetector } from './detector.mjs';
//   const det = await createDetector({ baseURL: new URL('./', import.meta.url) });
//   const result = await det.detect({ data, width, height }, { stage: 'full' });  // RGBA pixels
//
// Every file comes from baseURL (built by build.py): no CDN. Works in a browser (main thread or
// module worker) and in Node (baseURL as a file: URL). init timings: load (runtime), packages
// (numpy + cv2), code (our zip), import (Python imports).

/** @param {{baseURL: URL | string, packages?: string[]}} options */
export async function createDetector({ baseURL, packages = ['numpy', 'opencv-python'] }) {
  const base = new URL(String(baseURL));
  const node = base.protocol === 'file:';
  const timings = {};
  let t = performance.now();
  const { loadPyodide } = await import(new URL('pyodide.mjs', base).href);
  const indexURL = node ? (await import('node:url')).fileURLToPath(base) : base.href;
  const py = await loadPyodide({ indexURL, lockFileURL: indexURL + 'pyodide-lock.json', checkAPIVersion: true });
  timings.load = performance.now() - t;

  t = performance.now();
  await py.loadPackage(packages, { messageCallback: () => {} });
  timings.packages = performance.now() - t;

  t = performance.now();
  const zip = await readBytes(new URL('card_straightener.zip', base), node);
  py.unpackArchive(zip, 'zip', { extractDir: '/home/pyodide/lab' });
  py.runPython("import sys; sys.path.insert(0, '/home/pyodide/lab')");
  timings.code = performance.now() - t;

  t = performance.now();
  const entry = py.pyimport('entry');
  timings.import = performance.now() - t;

  return {
    pyodide: py,
    init: timings,
    /**
     * @param {{data: Uint8Array | Uint8ClampedArray, width: number, height: number}} image RGBA
     * @param {{stage?: 'slice' | 'full', name?: string}} [opts]
     */
    async detect(image, { stage = 'full', name = 'pixels' } = {}) {
      const t0 = performance.now();
      const json = entry.detect(image.data, image.width, image.height, stage, name);
      const out = JSON.parse(json);
      out.timings.call = (performance.now() - t0) / 1000;
      return out;
    },
  };
}

async function readBytes(url, node) {
  if (node) {
    const { readFile } = await import('node:fs/promises');
    return new Uint8Array(await readFile(url));
  }
  return new Uint8Array(await (await fetch(url)).arrayBuffer());
}
