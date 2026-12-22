// Plan 14: py/sample_bench.py (candidates.sample and its variants) inside Pyodide (Node).
//   PYODIDE_BUNDLE=pyodide-cv51 node lab/port-eval/bench/pyodide-sample.mjs [--repeat 200]
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const base = pathToFileURL(join(ROOT, 'dist', 'port-eval', process.env.PYODIDE_BUNDLE || 'pyodide') + '/');
const { createDetector } = await import(new URL('detector.mjs', base).href);
const py = (await createDetector({ baseURL: base })).pyodide;
py.FS.writeFile('/home/pyodide/lab/sample_bench.py', readFileSync(join(ROOT, 'lab', 'port-eval', 'py', 'sample_bench.py')));
py.globals.set('argv', process.argv.slice(2));
py.runPython('import sample_bench; sample_bench.main(list(argv))');
process.exit(0);
