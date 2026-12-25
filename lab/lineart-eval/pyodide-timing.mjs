// The classic steps (what a slider recomputes) in Pyodide, at preview and full size, on a synthetic picture of flat shapes
// with noise. Needs dist/offline/ (uv run scripts/build_offline.py).   node lab/lineart-eval/pyodide-timing.mjs
import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';

const root = resolve('dist/offline/pyodide');
const dir = `${root}/${readdirSync(root).find((d) => !d.endsWith('.zip'))}/`;
const { loadPyodide } = await import(`${dir}pyodide.mjs`);
const py = await loadPyodide({ indexURL: dir, lockFileURL: `${dir}pyodide-lock.json` });
await py.loadPackage(['numpy', 'opencv-python'], { messageCallback: () => {} });
// only the steps: without the parts that need the models or files
const code = readFileSync('lab/lineart-eval/common.py', 'utf8');
const steps = code.slice(code.indexOf('# weights of the 8 neighbours'), code.indexOf('def sheet('));
py.runPython(`import cv2, numpy as np\nfrom __future__ import annotations\n`.split('\n').reverse().join('\n') + '\n' + steps);
console.log(py.runPython(`
import time
def picture(h, w):
    rng = np.random.default_rng(1)
    img = np.full((h, w, 3), 200, np.uint8)
    for _ in range(140):
        c = tuple(int(v) for v in rng.integers(0, 255, 3))
        p = (rng.random((5, 2)) * 0.25 + rng.random((1, 2)) * 0.9) * [w, h]
        cv2.fillPoly(img, [p.astype(np.int32)], c)
    return np.clip(img + rng.normal(0, 9, img.shape), 0, 255).astype(np.uint8)
out = []
for side in (700, 1024, 1400):
    img = picture(side, round(side * 0.71))
    row = [f"{side} px:"]
    def T(name, f):
        f(); t = time.perf_counter(); r = f(); row.append(f"{name} {(time.perf_counter() - t) * 1000:.0f} ms"); return r
    areas, flat = T("flatten", lambda: flatten(img))
    edge = T("borders", lambda: borders(areas))
    s = T("dark lines", lambda: ink_strength(img))
    a = T("threshold + thin + short", lambda: drop_short(thin(hysteresis(s, 0.12, 0.06)), 30))
    j = T("join", lambda: join([a, edge]))
    T("draw", lambda: draw(j))
    out.append("  ".join(row))
"\\n".join(out)`));
