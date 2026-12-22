// Run the browser's detection engine (src/web/detect/engine.js) in Node on raw RGBA pictures, with
// the files of dist/offline/ (scripts/build_offline.py). Driven by scripts/pyodide/smoke.py, which
// writes the pictures and compares the hints with CPython's.
//   node scripts/pyodide/smoke.mjs <cases.json> <out.json> [--models depth,ocr,edges] [--occlusion]
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { createEngine } from '../../src/web/detect/engine.js';

const [casesPath, outPath, ...rest] = process.argv.slice(2);
const flag = (name) => rest.indexOf(name);
const models = flag('--models') >= 0 ? rest[flag('--models') + 1].split(',').filter(Boolean) : [];
const occlusion = flag('--occlusion') >= 0;
const base = new URL('../../dist/offline/', import.meta.url);
const manifest = JSON.parse(await readFile(new URL('offline.json', base), 'utf8'));
const engine = createEngine({
  base, manifest,
  indexPath: fileURLToPath(new URL(manifest.runtime.index, base)),
  fetchFile: async (f) => new Uint8Array(await readFile(new URL(f.path, base))),
  onModelFailed: (name, err) => console.error(`model ${name} failed: ${err}`),
});
let t = performance.now();
await engine.load();
const init = (performance.now() - t) / 1000;
engine.setModels(models);
const cases = JSON.parse(await readFile(casesPath, 'utf8'));
const out = { init, jspi: engine.jspi, results: [] };
for (const c of cases) {
  const rgba = new Uint8Array(await readFile(c.file));
  t = performance.now();
  const hint = await engine.detect(c.name, rgba, c.width, c.height, { occlusion, edgeModel: occlusion && models.includes('edges'), name: c.name });
  const seconds = (performance.now() - t) / 1000;
  const layers = [];
  for (const l of hint.layers || []) {
    const px = await engine.layer(c.name, l.name);
    layers.push([l.name, px.width, px.height, px.data.length]);
  }
  const outline = hint.error ? null : await engine.outline(c.name);
  out.results.push({ name: c.name, seconds, hint, layers, outline_points: outline ? outline.outline.length : 0 });
  console.error(`${c.name}: ${seconds.toFixed(2)} s`);
}
await writeFile(outPath, JSON.stringify(out));
