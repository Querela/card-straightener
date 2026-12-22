// Plan 13, phase 5: the Rust kernel of lab/port-eval/wasm/bgprob as a drop-in for `bgProbPixels`
// (signals.mjs). Plain wasm exports, no wasm-bindgen: inputs are copied into the module's memory.

const DEFAULT_PATH = '../../../../dist/port-eval/bgprob/bgprob-simd.wasm';

/** @param {string | URL | BufferSource} [source] the .wasm file (URL/path) or its bytes */
export async function loadBgProbWasm(source = new URL(DEFAULT_PATH, import.meta.url)) {
  let bytes;
  if (typeof source === 'string' || source instanceof URL) {
    const url = String(source);
    if (url.startsWith('file:') || typeof fetch === 'undefined') {
      const { readFile } = await import('node:fs/promises');
      const { fileURLToPath } = await import('node:url');
      bytes = await readFile(url.startsWith('file:') ? fileURLToPath(url) : url);
    } else bytes = await (await fetch(url)).arrayBuffer();
  } else bytes = source;
  const { instance } = await WebAssembly.instantiate(bytes, {});
  const ex = /** @type {any} */ (instance.exports);
  let cap = 0, featPtr = 0, outPtr = 0;
  const centersPtr = ex.alloc_f32(64 * 3);

  /** Same signature as bgProbPixels. Buffers are kept between calls and grown as needed.
   * @param {Float32Array} feat @param {number[][]} centers @param {number} t0f @param {number} wf @param {Float32Array} out */
  return function bgProbWasm(feat, centers, t0f, wf, out) {
    const n = out.length;
    if (n > cap) {
      if (cap) { ex.free_f32(featPtr, cap * 3); ex.free_f32(outPtr, cap); }
      featPtr = ex.alloc_f32(n * 3);
      outPtr = ex.alloc_f32(n);
      cap = n;
    }
    const mem = () => ex.memory.buffer; // re-read: memory.grow detaches old views
    new Float32Array(mem(), featPtr, n * 3).set(feat.subarray(0, n * 3));
    new Float32Array(mem(), centersPtr, centers.length * 3).set(centers.flat());
    ex.bg_prob(featPtr, n, centersPtr, centers.length, t0f, wf, outPtr);
    out.set(new Float32Array(mem(), outPtr, n));
  };
}
