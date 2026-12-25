// Run the line art of the browser's engine (src/web/detect/engine.js) in Node on a raw RGBA picture;
// driven by scripts/pyodide/smoke_lineart.py.
//   node scripts/pyodide/smoke_lineart.mjs <case.json> <out folder>
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { createEngine } from '../../src/web/detect/engine.js';

const [casePath, out] = process.argv.slice(2);
const c = JSON.parse(await readFile(casePath, 'utf8'));
const base = new URL('../../dist/offline/', import.meta.url);
const manifest = JSON.parse(await readFile(new URL('offline.json', base), 'utf8'));
const engine = createEngine({
  base, manifest,
  indexPath: fileURLToPath(new URL(manifest.runtime.index, base)),
  fetchFile: async (f) => new Uint8Array(await readFile(new URL(f.path, base))),
  onModelFailed: (name, err) => console.error(`model ${name} failed: ${err}`),
});
await engine.load();
engine.setModels(c.models);
const pixels = new Uint8Array(await readFile(c.file));
const runs = [];
for (const [i, options] of c.options.entries()) {
  const ran = [];
  let last = performance.now();
  const note = (next) => { const now = performance.now(); if (ran.length) ran.at(-1).seconds = (now - last) / 1000; last = now; if (next) ran.push({ model: next }); };
  const info = await engine.lineart('a', { options, colors: i > 0, ...(i ? {} : { pixels, width: c.width, height: c.height }) }, note);
  note();
  runs.push({ info, ran });
  if (info.error) continue;
  await writeFile(`${out}/${i}.rgba`, (await engine.lineartPicture('a', 'result')).data);
  if (info.pictures.includes('subject')) await writeFile(`${out}/${i}.subject.rgba`, (await engine.lineartPicture('a', 'subject')).data);
}
// two calls at once: the older one gives way
const both = await Promise.all([engine.lineart('a', { options: { colors: 9 } }), engine.lineart('a', { options: { colors: 10 } })]);
await writeFile(`${out}/out.json`, JSON.stringify({ runs, superseded: both.map((x) => !!x.superseded), gb: process.resourceUsage().maxRSS / 1e6 }));
