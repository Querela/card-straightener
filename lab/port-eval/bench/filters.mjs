// Plan 13, phase 5b: bench/filters.py's operations in Pyodide (its cv2, OpenCV 4.11) and in
// opencv.js 5.1 (plain and SIMD), in Node. For opencv.js also with the copies a cv2 stand-in would
// make: the input from Pyodide's memory into a Mat, the result back out.
//   node lab/port-eval/bench/filters.mjs [opencvjs-simd | opencvjs-plain]
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { loadOpenCV } from '../opencvjs/src/cv.mjs';

const ROOT = fileURLToPath(new URL('../../../', import.meta.url));
const median = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];
const time = (fn, repeat = 5) => { fn(); const ms = []; for (let i = 0; i < repeat; i++) { const t = performance.now(); fn(); ms.push(performance.now() - t); } return Math.round(median(ms) * 10) / 10; };

// Pyodide
const base = pathToFileURL(join(ROOT, 'dist', 'port-eval', process.env.PYODIDE_BUNDLE || 'pyodide') + '/'); // PYODIDE_BUNDLE=pyodide-cv51
const { createDetector } = await import(new URL('detector.mjs', base).href);
const py = (await createDetector({ baseURL: base })).pyodide;
py.FS.writeFile('/home/pyodide/lab/filters.py', readFileSync(join(ROOT, 'lab', 'port-eval', 'bench', 'filters.py')));
py.runPython('import filters; filters.main()');

// opencv.js: same inputs (built in Pyodide, copied out once), timed with and without the copies
py.runPython(`
import filters, numpy as np, cv2
_c = filters.cases()
rng = np.random.default_rng(0)
src = cv2.GaussianBlur(rng.integers(0, 256, (1536, 2048, 3), np.uint8), (0, 0), 3)
l_card = src[:1048, :750, 0].copy()
lab_work = cv2.cvtColor(cv2.resize(src, (1024, 768)).astype(np.float32) / 255.0, cv2.COLOR_BGR2Lab)
yy, xx = np.mgrid[0:1048, 0:750].astype(np.float32)
mx = (200 + xx * 1.6 + 0.05 * yy).astype(np.float32); my = (100 + yy * 1.3 + 0.03 * xx).astype(np.float32)
`);
const arr = (name) => py.globals.get(name).getBuffer(); // a view on Pyodide's memory, no copy
// one opencv.js build per process (a second one in the same process aborts)
for (const build of [process.argv[2] || 'opencvjs-simd']) {
  const cv = await loadOpenCV(pathToFileURL(join(ROOT, 'dist', 'port-eval', build, 'bin', 'opencv.js')));
  const mat = (buf, type) => { const m = new cv.Mat(buf.shape[0], buf.shape[1], type); (type === cv.CV_32FC3 || type === cv.CV_32F ? m.data32F : m.data).set(buf.data); return m; };
  const B = { src: arr('src'), l: arr('l_card'), lab: arr('lab_work'), mx: arr('mx'), my: arr('my') };
  const M = { src: mat(B.src, cv.CV_8UC3), l: mat(B.l, cv.CV_8U), lab: mat(B.lab, cv.CV_32FC3), mx: mat(B.mx, cv.CV_32F), my: mat(B.my, cv.CV_32F) };
  const dst = new cv.Mat();
  const ops = {
    'cvtColor BGR2Lab u8 2048x1536': [['src'], () => cv.cvtColor(M.src, dst, cv.COLOR_BGR2Lab)],
    'GaussianBlur u8x3 2048x1536 s1': [['src'], () => cv.GaussianBlur(M.src, dst, new cv.Size(0, 0), 1.0, 0, cv.BORDER_DEFAULT)],
    'GaussianBlur u8 750x1048 s94': [['l'], () => cv.GaussianBlur(M.l, dst, new cv.Size(0, 0), 750 / 8, 0, cv.BORDER_DEFAULT)],
    'GaussianBlur f32x3 1024x768 s1.5': [['lab'], () => cv.GaussianBlur(M.lab, dst, new cv.Size(0, 0), 1.5, 0, cv.BORDER_DEFAULT)],
    'remap cubic u8x3 -> 750x1048': [['src', 'mx', 'my'], () => cv.remap(M.src, dst, M.mx, M.my, cv.INTER_CUBIC, cv.BORDER_CONSTANT, new cv.Scalar())],
  };
  const ms = {}, withCopies = {};
  for (const [name, [inputs, fn]] of Object.entries(ops)) {
    ms[name] = time(fn);
    withCopies[name] = time(() => {
      for (const k of inputs) (M[k].type() === cv.CV_8UC3 || M[k].type() === cv.CV_8U ? M[k].data : M[k].data32F).set(B[k].data);
      fn();
      new Uint8Array(dst.data); // the result out of opencv.js's memory (into Pyodide's would be one more copy)
    });
  }
  console.log(JSON.stringify({ runtime: `${build} (opencv.js ${cv.getBuildInformation().match(/General configuration for OpenCV ([^ ]+)/)?.[1]})`, ms, ms_with_copies: withCopies }));
}
process.exit(0);
