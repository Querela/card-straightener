// The card info of the browser (src/web/detect/engine.js, with the models that recognise the card) in Node, with the files of
// dist/offline/. Compared with CPython by scripts/pyodide/smoke_info.py.
//   node scripts/pyodide/smoke_info.mjs <cases.json> <out.json>
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { createEngine } from '../../src/web/detect/engine.js';

const [casesPath, outPath] = process.argv.slice(2);
const base = new URL('../../dist/offline/', import.meta.url);
const manifest = JSON.parse(await readFile(new URL('offline.json', base), 'utf8'));
const engine = createEngine({
  base, manifest, indexPath: fileURLToPath(new URL(manifest.runtime.index, base)),
  fetchFile: async (f) => new Uint8Array(await readFile(new URL(f.path, base))),
  onModelFailed: (name, err) => console.error(`model ${name} failed: ${err}`),
});
await engine.load();
engine.setModels(['identity', 'print']);
const out = [];
for (const c of JSON.parse(await readFile(casesPath, 'utf8'))) {
  const t = performance.now();
  out.push({ record: await engine.info(new Uint8Array(await readFile(c.file)), c.width, c.height), seconds: (performance.now() - t) / 1000 });
}
await writeFile(outPath, JSON.stringify(out));
