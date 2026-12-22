// Plan 13, phase 5c: py/profile_full.py inside Pyodide (Node). The PNGs are decoded here (pngjs),
// since our OpenCV 5.1 build has no imgcodecs.
//   PYODIDE_BUNDLE=pyodide-cv51 node lab/port-eval/bench/pyodide-profile.mjs [--top 40] [image07 ...]
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { PNG } from 'pngjs';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const OUT = join(ROOT, 'out', 'port-eval');
const args = process.argv.slice(2);
const ti = args.indexOf('--top');
const top = ti < 0 ? 40 : Number(args.splice(ti, 2)[1]);
const stems = args.length ? args : readdirSync(join(OUT, 'python')).filter((s) => existsSync(join(OUT, 'python', s, 'source.png'))).sort();
const base = pathToFileURL(join(ROOT, 'dist', 'port-eval', process.env.PYODIDE_BUNDLE || 'pyodide') + '/');
const { createDetector } = await import(new URL('detector.mjs', base).href);
const py = (await createDetector({ baseURL: base })).pyodide;
py.FS.mkdirTree('/out');
py.FS.mount(py.FS.filesystems.NODEFS, { root: OUT }, '/out');
py.FS.writeFile('/home/pyodide/lab/profile_full.py', readFileSync(join(ROOT, 'lab', 'port-eval', 'py', 'profile_full.py')));
py.runPython('import os; os.environ["PORT_EVAL_OUT"] = "/out"; import numpy as np, profile_full; images = {}');
for (const stem of stems) {
  const png = PNG.sync.read(readFileSync(join(OUT, 'python', stem, 'source.png')));
  py.globals.set('rgba', new Uint8Array(png.data.buffer, png.data.byteOffset, png.data.length)); // not a Buffer: Pyodide rejects it
  py.runPython(`images[${JSON.stringify(stem)}] = np.frombuffer(rgba.to_py(), np.uint8).reshape(${png.height}, ${png.width}, 4)[..., :3].copy()`);
}
py.runPython(`profile_full.profile(images, ${top})`);
process.exit(0);
