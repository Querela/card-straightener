// Plan 13, phase 5: the JS per-pixel loop of background_probability vs. the Rust kernel
// (wasm/bgprob, scalar and simd128) on the real inputs of each photo.
//
//   node lab/port-eval/bench/kernel.mjs [--repeat 7] [image07 ...]
//
// Captures the kernel's inputs during a JS slice run, then times each kernel on them and compares
// the outputs with the JS loop. Then times the whole slice with the JS and the wasm kernel.
// Results: out/port-eval/results/bgprob-kernel-node.jsonl.
import { readFileSync, readdirSync, existsSync, writeFileSync, appendFileSync, mkdirSync, statSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { PNG } from 'pngjs';
import { createDetector } from '../opencvjs/src/detector.mjs';
import { bgProbPixels, setBgProbKernel } from '../opencvjs/src/signals.mjs';
import { loadBgProbWasm } from '../opencvjs/src/bgprob-wasm.mjs';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const OUT = join(ROOT, 'out', 'port-eval');
const args = process.argv.slice(2);
const ri = args.indexOf('--repeat');
const repeat = ri < 0 ? 7 : Number(args.splice(ri, 2)[1]);
const stems = args.length ? args : readdirSync(join(OUT, 'python')).filter((s) => existsSync(join(OUT, 'python', s, 'work.png'))).sort();
const WASM = join(ROOT, 'dist', 'port-eval', 'bgprob');
const kernels = {
  js: bgProbPixels,
  'wasm-scalar': await loadBgProbWasm(pathToFileURL(join(WASM, 'bgprob.wasm'))),
  'wasm-simd': await loadBgProbWasm(pathToFileURL(join(WASM, 'bgprob-simd.wasm'))),
};
const median = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];
const det = await createDetector();
const results = join(OUT, 'results', 'bgprob-kernel-node.jsonl');
mkdirSync(join(OUT, 'results'), { recursive: true });
writeFileSync(results, '');
console.log('wasm bytes', { scalar: statSync(join(WASM, 'bgprob.wasm')).size, simd: statSync(join(WASM, 'bgprob-simd.wasm')).size });

for (const stem of stems) {
  const png = PNG.sync.read(readFileSync(join(OUT, 'python', stem, 'work.png')));
  const img = { data: new Uint8Array(png.data.buffer, png.data.byteOffset, png.data.length), width: png.width, height: png.height };
  let captured;
  setBgProbKernel((feat, centers, t0f, wf, out) => {
    captured = { feat: feat.slice(), centers, t0f, wf, n: out.length };
    bgProbPixels(feat, centers, t0f, wf, out);
  });
  await det.detect(img, { stage: 'slice' });
  const { feat, centers, t0f, wf, n } = captured;
  const ref = new Float32Array(n);
  bgProbPixels(feat, centers, t0f, wf, ref);
  const row = { image: stem, pixels: n, centers: centers.length, runtime: `Node ${process.version}` };
  for (const [name, k] of Object.entries(kernels)) {
    const out = new Float32Array(n);
    const ms = [];
    for (let i = 0; i < repeat; i++) {
      const t = performance.now();
      k(feat, centers, t0f, wf, out);
      ms.push(performance.now() - t);
    }
    let maxDiff = 0, differ = 0;
    for (let i = 0; i < n; i++) {
      const d = Math.abs(out[i] - ref[i]);
      if (d > 0) differ++;
      if (d > maxDiff) maxDiff = d;
    }
    row[name] = { ms: median(ms), first_ms: ms[0], max_diff: maxDiff, pixels_differ: differ };
  }
  // the whole slice with each kernel (the kernel is a small share; this shows what it buys end to end)
  for (const name of ['js', 'wasm-simd']) {
    setBgProbKernel(kernels[name]);
    const ws = [];
    for (let i = 0; i < Math.min(repeat, 3); i++) {
      const t = performance.now();
      await det.detect(img, { stage: 'slice' });
      ws.push(performance.now() - t);
    }
    row[`slice_ms_${name}`] = median(ws);
  }
  setBgProbKernel();
  appendFileSync(results, JSON.stringify(row) + '\n');
  console.log(stem.padEnd(9), ...Object.keys(kernels).map((k) => `${k} ${row[k].ms.toFixed(1)} ms (Δ≤${row[k].max_diff.toExponential(1)}, ${row[k].pixels_differ} px)`), `| slice js ${row.slice_ms_js.toFixed(0)} wasm ${row['slice_ms_wasm-simd'].toFixed(0)} ms`);
}
process.exit(0);
