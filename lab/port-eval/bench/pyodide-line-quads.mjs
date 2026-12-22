// Plan 14: py/line_quads_vec.py (the looped and the vectorised line_quads) inside Pyodide (Node).
// The working images are decoded here (pngjs), since our OpenCV 5.1 build has no imgcodecs.
//   PYODIDE_BUNDLE=pyodide-cv51 node lab/port-eval/bench/pyodide-line-quads.mjs [image07 ...]
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { PNG } from 'pngjs';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const OUT = join(ROOT, 'out', 'port-eval');
const args = process.argv.slice(2);
const stems = args.length ? args : readdirSync(join(OUT, 'python')).filter((s) => existsSync(join(OUT, 'python', s, 'work.png'))).sort();
const base = pathToFileURL(join(ROOT, 'dist', 'port-eval', process.env.PYODIDE_BUNDLE || 'pyodide') + '/');
const { createDetector } = await import(new URL('detector.mjs', base).href);
const py = (await createDetector({ baseURL: base })).pyodide;
py.FS.writeFile('/home/pyodide/lab/line_quads_vec.py', readFileSync(join(ROOT, 'lab', 'port-eval', 'py', 'line_quads_vec.py')));
py.runPython('import numpy as np, line_quads_vec; images = {}');
for (const stem of stems) {
  const png = PNG.sync.read(readFileSync(join(OUT, 'python', stem, 'work.png')));
  py.globals.set('rgba', new Uint8Array(png.data.buffer, png.data.byteOffset, png.data.length)); // not a Buffer: Pyodide rejects it
  // RGBA -> BGR, as cv2.imread gives it
  py.runPython(`images[${JSON.stringify(stem)}] = np.frombuffer(rgba.to_py(), np.uint8).reshape(${png.height}, ${png.width}, 4)[..., 2::-1].copy()`);
}
py.runPython('line_quads_vec.compare(images)');
process.exit(0);
