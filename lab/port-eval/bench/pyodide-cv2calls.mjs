// Plan 13, phase 5b: py/cv2calls.py inside Pyodide (Node), to see how much of Pyodide's time is cv2.
//   node lab/port-eval/bench/pyodide-cv2calls.mjs [--stage slice|full] [image07 ...]
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const base = pathToFileURL(join(ROOT, 'dist', 'port-eval', process.env.PYODIDE_BUNDLE || 'pyodide') + '/'); // PYODIDE_BUNDLE=pyodide-cv51
const { createDetector } = await import(new URL('detector.mjs', base).href);
const det = await createDetector({ baseURL: base });
const py = det.pyodide;
py.FS.mkdirTree('/out');
py.FS.mount(py.FS.filesystems.NODEFS, { root: join(ROOT, 'out', 'port-eval') }, '/out');
py.FS.writeFile('/home/pyodide/lab/cv2calls.py', readFileSync(join(ROOT, 'lab', 'port-eval', 'py', 'cv2calls.py')));
py.globals.set('argv', py.toPy(['cv2calls', ...process.argv.slice(2)]));
py.runPython(`
import os, sys
os.environ["PORT_EVAL_OUT"] = "/out"
sys.argv = list(argv)
import cv2calls
cv2calls.main()
`);
process.exit(0);
