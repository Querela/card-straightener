// Plan 14: py/sample_ab.py (the full pipeline with two `sample` variants, interleaved) inside Pyodide (Node).
// The PNGs are decoded here (pngjs), since our OpenCV 5.1 build has no imgcodecs.
//   PYODIDE_BUNDLE=pyodide-cv51 node lab/port-eval/bench/pyodide-sample-ab.mjs [--a int64] [--b package] [--rounds 3] [image07 ...]
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { PNG } from 'pngjs';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const OUT = join(ROOT, 'out', 'port-eval');
const base = pathToFileURL(join(ROOT, 'dist', 'port-eval', process.env.PYODIDE_BUNDLE || 'pyodide') + '/');
const { createDetector } = await import(new URL('detector.mjs', base).href);
const py = (await createDetector({ baseURL: base })).pyodide;
for (const f of ['sample_bench.py', 'sample_ab.py']) {
  py.FS.writeFile(`/home/pyodide/lab/${f}`, readFileSync(join(ROOT, 'lab', 'port-eval', 'py', f)));
}
py.FS.mkdirTree('/out');
py.FS.mount(py.FS.filesystems.NODEFS, { root: OUT }, '/out');
py.globals.set('argv', process.argv.slice(2));
py.runPython('import os; os.environ["PORT_EVAL_OUT"] = "/out"; import numpy as np, sample_ab; args = sample_ab.parse(list(argv)); images = {}');
const stems = py.runPython('args.stems').toJs();
for (const stem of stems) {
  const png = PNG.sync.read(readFileSync(join(OUT, 'python', stem, 'source.png')));
  py.globals.set('rgba', new Uint8Array(png.data.buffer, png.data.byteOffset, png.data.length)); // not a Buffer: Pyodide rejects it
  py.runPython(`images[${JSON.stringify(stem)}] = np.frombuffer(rgba.to_py(), np.uint8).reshape(${png.height}, ${png.width}, 4)[..., :3].copy()`);
}
py.runPython('sample_ab.ab(images, args.a, args.b, args.rounds)');
process.exit(0);
