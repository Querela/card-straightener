// Plan 13, JS variant: the detection slice (signals + candidates) ported to JS on opencv.js.
//
//   import { createDetector } from './detector.mjs';
//   const det = await createDetector({ cvURL });        // a custom opencv.js (LSD bound), see wasm/
//   const out = await det.detect({ data, width, height }, { stage: 'slice' });   // RGBA pixels
//
// The output has the shape of lab/port-eval/py/portlab.py run_slice, so the reports compare it
// key by key with the CPython and Pyodide runs.
import { loadOpenCV } from './cv.mjs';
import { computeSignals } from './signals.mjs';
import { generateCandidates } from './candidates.mjs';

const pyRound = (x) => {
  const r = Math.round(x);
  return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
};
/** np.round(x, d) (half to even on the scaled value), recursively.
 * @param {any} v
 * @returns {any} */
export function r(v, d = 4) {
  if (Array.isArray(v) || ArrayBuffer.isView(v)) return Array.from(/** @type {ArrayLike<any>} */ (v), (x) => r(x, d));
  if (typeof v !== 'number') return v;
  const f = 10 ** d;
  return pyRound(v * f) / f;
}

/** np.linspace(a, b, n).astype(int) */
function linspaceInt(a, b, n) {
  const step = (b - a) / (n - 1);
  return Array.from({ length: n }, (_, i) => Math.trunc(i === n - 1 ? b : a + i * step));
}

/** @param {{cvURL?: string | URL, cv?: any}} [options] */
export async function createDetector(options = {}) {
  const t0 = performance.now();
  const cv = options.cv ?? (await loadOpenCV(options.cvURL));
  const init = { load: performance.now() - t0 };
  return {
    cv,
    init,
    async detect(image, { stage = 'slice' } = {}) {
      if (stage !== 'slice') throw new Error('the JS port covers the slice only (signals + candidates)');
      const work = toWorkBGR(cv, image);
      const t1 = performance.now();
      const sig = computeSignals(cv, work);
      const t2 = performance.now();
      const cands = generateCandidates(cv, sig);
      const t3 = performance.now();
      work.delete();
      return { ...sliceJSON(cv, sig, cands), timings: { signals: (t2 - t1) / 1000, candidates: (t3 - t2) / 1000 } };
    },
  };
}

/** RGBA pixels -> BGR working image (long side <= workSize, INTER_AREA), as portlab.loaded_from_rgb. */
export function toWorkBGR(cv, { data, width, height }, workSize = 1024) {
  const rgba = cv.matFromArray(height, width, cv.CV_8UC4, data);
  const bgr = new cv.Mat();
  cv.cvtColor(rgba, bgr, cv.COLOR_RGBA2BGR);
  rgba.delete();
  const scale = Math.min(1.0, workSize / Math.max(height, width));
  if (scale === 1.0) return bgr;
  const work = new cv.Mat();
  cv.resize(bgr, work, new cv.Size(pyRound(width * scale), pyRound(height * scale)), 0, 0, cv.INTER_AREA);
  bgr.delete();
  return work;
}

function sliceJSON(cv, sig, cands, top = 10) {
  const { w, h } = sig;
  const xs = linspaceInt(0.05 * w, 0.95 * w, 8), ys = linspaceInt(0.05 * h, 0.95 * h, 8);
  const probes = ys.flatMap((y) => xs.map((x) => [x, y]));
  const at = (arr, ch) => probes.map(([x, y]) => (ch ? r(Array.from(arr.subarray((y * w + x) * ch, (y * w + x + 1) * ch))) : r(arr[y * w + x])));
  let magSum = 0;
  for (const v of sig.mag) magSum += v;
  const count = (a, f = (v) => v !== 0) => a.reduce((s, v) => s + (f(v) ? 1 : 0), 0);
  return {
    size: [w, h],
    diag: r(Math.hypot(w, h)),
    signals: {
      probes,
      lab: at(sig.lab, 3), gx: at(sig.gx), gy: at(sig.gy), mag: at(sig.mag), fg_prob: at(sig.fgProb),
      mag_mean: r(magSum / sig.mag.length),
      canny_count: count(sig.canny), grabcut_count: count(sig.grabcut), fg_count: count(sig.fgProb, (v) => v > 0.5),
      bg_centers: r(sig.bgCenters),
      segments: sig.segments.map((s) => r(s, 2)),
      lines: sig.lines.map((m) => ({ line: r(m.line, 6), p0: r(m.p0, 2), p1: r(m.p1, 2), support: r(m.support, 2), coverage: r(m.coverage, 2), source: m.source })),
      contours: sig.contours.map((c) => {
        const m = cv.matFromArray(c.contour.length, 1, cv.CV_32FC2, c.contour.flat());
        const area = cv.contourArea(m, false);
        m.delete();
        return { source: c.source, points: c.contour.length, area: r(area, 1), hull: r(c.hull, 2) };
      }),
    },
    n_candidates: cands.length,
    candidates: cands.slice(0, top).map((c) => ({
      quad: r(c.quad, 3), source: c.source, score: r(c.score, 5),
      terms: Object.fromEntries(Object.entries(c.terms).map(([k, v]) => [k, r(v, 5)])), side_support: r(c.side_support, 4),
    })),
  };
}
