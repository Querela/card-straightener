// Plan 13 bench runner (Node): one variant over the baseline's images.
//
//   node lab/port-eval/bench/run.mjs pyodide [--stage slice|full|both] [--repeat 3] [image07 ...]
//   node lab/port-eval/bench/run.mjs opencvjs --stage slice [--build opencvjs-plain] [--kernel wasm]
//
// Inputs: out/port-eval/python/<stem>/{work,source}.png (lab/port-eval/baseline.py).
// Outputs: out/port-eval/<variant>/<stem>/{slice,full}.json and one row per image to
// out/port-eval/results/<variant>-node.jsonl (compare with lab/port-eval/bench/report.py).
import { mkdirSync, readFileSync, readdirSync, writeFileSync, appendFileSync, existsSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { PNG } from 'pngjs';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const OUT = join(ROOT, 'out', 'port-eval');
const args = process.argv.slice(2);
const variant = args.shift();
const opt = (name, dflt) => {
  const i = args.indexOf(`--${name}`);
  if (i < 0) return dflt;
  const v = args[i + 1];
  args.splice(i, 2);
  return v;
};
const stage = opt('stage', 'both');
const repeat = Number(opt('repeat', '1'));
const build = opt('build', ''); // opencv.js build folder under dist/port-eval (default opencvjs-simd)
const kernel = opt('kernel', ''); // 'wasm': background_probability's loop from wasm/bgprob (phase 5)
const name = (build ? `${variant}-${build.replace(/^(opencvjs|pyodide)-/, '')}` : variant) + (kernel ? `-${kernel}` : '');
const stems = args.length ? args : readdirSync(join(OUT, 'python')).filter((s) => existsSync(join(OUT, 'python', s, 'slice.json'))).sort();

function readRGBA(path) {
  const png = PNG.sync.read(readFileSync(path));
  return { data: new Uint8Array(png.data.buffer, png.data.byteOffset, png.data.length), width: png.width, height: png.height };
}

async function makeDetector() {
  if (variant === 'pyodide') {
    const base = pathToFileURL(join(ROOT, 'dist', 'port-eval', build || 'pyodide') + '/'); // --build pyodide-cv51
    const { createDetector } = await import(new URL('detector.mjs', base).href);
    return createDetector({ baseURL: base });
  }
  if (variant === 'opencvjs') {
    const { createDetector } = await import('../opencvjs/src/detector.mjs');
    if (kernel === 'wasm') {
      const { setBgProbKernel } = await import('../opencvjs/src/signals.mjs');
      const { loadBgProbWasm } = await import('../opencvjs/src/bgprob-wasm.mjs');
      setBgProbKernel(await loadBgProbWasm(pathToFileURL(join(ROOT, 'dist', 'port-eval', 'bgprob', 'bgprob-simd.wasm'))));
    }
    return createDetector(build ? { cvURL: pathToFileURL(join(ROOT, 'dist', 'port-eval', build, 'bin', 'opencv.js')) } : {});
  }
  throw new Error(`unknown variant ${variant}`);
}

const median = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];
const t0 = performance.now();
const det = await makeDetector();
const initMs = performance.now() - t0;
const results = join(OUT, 'results', `${name}-node.jsonl`);
mkdirSync(join(OUT, 'results'), { recursive: true });
writeFileSync(results, '');
const mem0 = process.memoryUsage().rss;
console.log(`${variant}: init ${(initMs / 1000).toFixed(2)} s`, det.init ?? '');
let first = true;
for (const stem of stems) {
  const dir = join(OUT, name, stem);
  mkdirSync(dir, { recursive: true });
  const row = { variant: name, runtime: `Node ${process.version}`, image: stem, init_s: first ? initMs / 1000 : undefined, init: first ? det.init : undefined };
  for (const st of stage === 'both' ? ['slice', 'full'] : [stage]) {
    if (st === 'full' && variant !== 'pyodide') continue;
    const img = readRGBA(join(OUT, 'python', stem, st === 'slice' ? 'work.png' : 'source.png'));
    const walls = [];
    let out;
    for (let i = 0; i < repeat; i++) {
      const t = performance.now();
      out = await det.detect(img, { stage: st, name: stem });
      walls.push((performance.now() - t) / 1000);
    }
    if (first) row.first_detect_s = walls[0];
    first = false;
    const timings = out.timings;
    delete out.timings;
    writeFileSync(join(dir, `${st}.json`), JSON.stringify(out) + '\n');
    row[`${st}_s`] = median(walls);
    row[`${st}_timings`] = timings;
  }
  row.rss_mb = process.memoryUsage().rss / 1e6;
  appendFileSync(results, JSON.stringify(row) + '\n');
  console.log(stem.padEnd(10), ['slice_s', 'full_s'].map((k) => (row[k] !== undefined ? `${k} ${row[k].toFixed(2)}` : '')).join('  '));
}
console.log(`rss ${(mem0 / 1e6).toFixed(0)} -> ${(process.memoryUsage().rss / 1e6).toFixed(0)} MB`);
process.exit(0);
