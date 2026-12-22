// Port of src/card_straightener/signals.py without the depth branch (plan 13).
//
// Images are cv.Mat where OpenCV works on them, and typed arrays (row-major, like NumPy) for the
// NumPy parts. NumPy's float32 arithmetic is followed with Math.fround where the Python stays in
// float32 (NEP 50: a Python float does not promote a float32 array).
import { angleDiff, lineAngle } from './geometry.mjs';
import { choiceWithoutReplacement } from './nprandom.mjs';

export const EDGE_UNIT = 3.0;
const f32 = Math.fround;

/**
 * @typedef {{line: number[], p0: number[], p1: number[], support: number, coverage: number, source: string, angle: number}} MajorLine
 * @typedef {{w: number, h: number, lab: Float32Array, gx: Float32Array, gy: Float32Array, mag: Float32Array,
 *   canny: Uint8Array, segments: Float32Array[], lines: MajorLine[], bgCenters: number[][], fgProb: Float32Array,
 *   grabcut: Uint8Array, contours: {source: string, contour: number[][], hull: number[][]}[], fields: Float32Array}} Signals
 */

/** lab_float: BGR uint8 Mat -> Lab float32 Mat (L 0..100). */
export function labFloat(cv, bgr) {
  const src = new cv.Mat(bgr.rows, bgr.cols, cv.CV_32FC3);
  const a = bgr.data, o = src.data32F;
  for (let i = 0; i < a.length; i++) o[i] = f32(a[i] / 255.0); // float32 / 255.0 (exact as double then rounded)
  const lab = new cv.Mat();
  cv.cvtColor(src, lab, cv.COLOR_BGR2Lab);
  src.delete();
  return lab;
}

/** color_gradients: gradient of the Lab channel with the largest magnitude (units per px). */
export function colorGradients(cv, lab, sigma = 1.0) {
  const blurred = new cv.Mat();
  cv.GaussianBlur(lab, blurred, new cv.Size(0, 0), sigma, 0, cv.BORDER_DEFAULT);
  const gxm = new cv.Mat(), gym = new cv.Mat();
  cv.Scharr(blurred, gxm, cv.CV_32F, 1, 0, 1, 0, cv.BORDER_DEFAULT);
  cv.Scharr(blurred, gym, cv.CV_32F, 0, 1, 1, 0, cv.BORDER_DEFAULT);
  const n = lab.rows * lab.cols, X = gxm.data32F, Y = gym.data32F;
  const gx = new Float32Array(n), gy = new Float32Array(n), mag = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    let best = -1, bx = 0, by = 0;
    for (let c = 0; c < 3; c++) {
      const x = f32(X[3 * i + c] / 32.0), y = f32(Y[3 * i + c] / 32.0);
      const m2 = f32(f32(x * x) + f32(y * y));
      if (m2 > best) { best = m2; bx = x; by = y; } // argmax: first maximum
    }
    gx[i] = bx; gy[i] = by;
    mag[i] = f32(Math.sqrt(f32(f32(bx * bx) + f32(by * by))));
  }
  blurred.delete(); gxm.delete(); gym.delete();
  return { gx, gy, mag };
}

/** canny_from_gradients: Canny with hysteresis on the colour gradients (int16 derivatives x 100). */
export function cannyFromGradients(cv, gx, gy, w, h, low = 1.2, high = 3.0) {
  const s = 100.0;
  const dx = new cv.Mat(h, w, cv.CV_16S), dy = new cv.Mat(h, w, cv.CV_16S);
  const DX = dx.data16S, DY = dy.data16S;
  for (let i = 0; i < gx.length; i++) {
    DX[i] = Math.trunc(Math.min(32000, Math.max(-32000, f32(gx[i] * s))));
    DY[i] = Math.trunc(Math.min(32000, Math.max(-32000, f32(gy[i] * s))));
  }
  const edges = new cv.Mat();
  cannyDerivatives(cv, dx, dy, edges, low * s, high * s, true);
  const out = new Uint8Array(edges.data);
  dx.delete(); dy.delete(); edges.delete();
  return out;
}

/** cv2.Canny(dx, dy, ...) overload; the generated JS name depends on the binding generator. */
export function cannyDerivatives(cv, dx, dy, edges, t1, t2, l2) {
  const fn = cv.Canny1 ?? cv.Canny;
  fn(dx, dy, edges, t1, t2, l2);
}

/** detect_segments: LSD segments (x1 y1 x2 y2) at least min_len long. */
export function detectSegments(cv, gray, minLen) {
  // The binding generator turns createLineSegmentDetector into a constructor; the mode is an enum class.
  const lsd = new cv.LineSegmentDetector(cv.LineSegmentDetectorModes.LSD_REFINE_STD);
  const found = new cv.Mat();
  lsd.detect(gray, found);
  const d = found.data32F, out = [];
  for (let i = 0; i + 3 < d.length; i += 4) {
    const s = d.subarray(i, i + 4);
    if (f32(Math.hypot(s[2] - s[0], s[3] - s[1])) >= minLen) out.push(Float32Array.from(s));
  }
  found.delete(); lsd.delete();
  return out;
}

/** merge_segments: greedy collinear clustering (longest first) into major lines. */
export function mergeSegments(segments, diag, source, maxAngle = 2.0, maxDistFrac = 0.004) {
  if (!segments.length) return [];
  const len32 = segments.map((s) => f32(Math.hypot(s[2] - s[0], s[3] - s[1])));
  // np.argsort(-len) is not stable (introsort); a stable order is used here (ties are rare).
  const order = segments.map((_, i) => i).sort((i, j) => len32[j] - len32[i]);
  const clusters = [];
  const maxDist = Math.max(1.5, maxDistFrac * diag);
  for (const i of order) {
    const [x1, y1, x2, y2] = Array.from(segments[i]);
    const p = [x1, y1], q = [x2, y2];
    const segLen = Math.hypot(x2 - x1, y2 - y1);
    let l = [y1 - y2, x2 - x1, x1 * y2 - y1 * x2]; // cross((x1,y1,1), (x2,y2,1))
    const nrm = Math.hypot(l[0], l[1]);
    l = l.map((v) => v / nrm);
    const segAngle = lineAngle(l);
    let joined = false;
    for (const c of clusters) {
      if (angleDiff(segAngle, c.angle) > maxAngle) continue;
      const L = c.line;
      if (Math.abs(L[0] * x1 + L[1] * y1 + L[2]) < maxDist && Math.abs(L[0] * x2 + L[1] * y2 + L[2]) < maxDist) {
        c.pts.push(p, q);
        c.w.push(segLen, segLen);
        c.segs.push([p, q]);
        c.line = tlsLine(c.pts, c.w);
        c.angle = lineAngle(c.line);
        joined = true;
        break;
      }
    }
    if (!joined) clusters.push({ line: l, angle: segAngle, pts: [p, q], w: [segLen, segLen], segs: [[p, q]] });
  }
  const lines = clusters.map((c) => {
    const l = c.line;
    const dir = [l[1], -l[0]];
    const origin = [-l[2] * l[0], -l[2] * l[1]];
    const t = (a) => (a[0] - origin[0]) * dir[0] + (a[1] - origin[1]) * dir[1];
    const intervals = c.segs.map(([a, b]) => [t(a), t(b)].sort((u, v) => u - v))
      .sort((u, v) => u[0] - v[0] || u[1] - v[1]);
    let coverage = 0.0, [lo0, hi0] = intervals[0];
    for (const [lo, hi] of intervals.slice(1)) {
      if (lo > hi0) { coverage += hi0 - lo0; lo0 = lo; hi0 = hi; } else hi0 = Math.max(hi0, hi);
    }
    coverage += hi0 - lo0;
    const t0 = intervals[0][0], t1 = Math.max(...intervals.map((iv) => iv[1]));
    const support = c.segs.reduce((s, [a, b]) => s + Math.hypot(b[0] - a[0], b[1] - a[1]), 0);
    return { line: l, p0: [origin[0] + t0 * dir[0], origin[1] + t0 * dir[1]], p1: [origin[0] + t1 * dir[0], origin[1] + t1 * dir[1]],
      support, coverage, source, angle: lineAngle(l) };
  });
  lines.sort((a, b) => b.coverage - a.coverage);
  return lines;
}

/**
 * Weighted total least squares: normal = eigenvector of the smallest eigenvalue of the 2x2
 * scatter matrix (np.linalg.eigh in the Python; its sign is LAPACK's, so the line may come out
 * negated here: only |distance| and intersections use it downstream).
 */
function tlsLine(pts, w) {
  let sw = 0, mx = 0, my = 0;
  for (let i = 0; i < pts.length; i++) { sw += w[i]; mx += pts[i][0] * w[i]; my += pts[i][1] * w[i]; }
  mx /= sw; my /= sw;
  let a = 0, b = 0, c = 0;
  for (let i = 0; i < pts.length; i++) {
    const dx = pts[i][0] - mx, dy = pts[i][1] - my;
    a += dx * w[i] * dx; b += dx * w[i] * dy; c += dy * w[i] * dy;
  }
  // smallest eigenvalue of [[a, b], [b, c]] and its eigenvector
  const lam = (a + c) / 2 - Math.hypot((a - c) / 2, b);
  let n = Math.abs(b) > 1e-300 ? (Math.abs(a - lam) > Math.abs(c - lam) ? [-b, a - lam] : [c - lam, -b]) : (a <= c ? [1, 0] : [0, 1]);
  const nn = Math.hypot(n[0], n[1]);
  n = [n[0] / nn, n[1] / nn];
  return [n[0], n[1], -(n[0] * mx + n[1] * my)];
}

/** border_ring_mask as a flat Uint8Array (row-major). */
export function borderRingMask(h, w, frac = 0.03) {
  const r = Math.max(2, Math.trunc(pyRound(frac * Math.min(h, w))));
  const m = new Uint8Array(h * w);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if (y < r || y >= h - r || x < r || x >= w - r) m[y * w + x] = 1;
  }
  return m;
}

/** Python's round(): half to even. */
export function pyRound(x) {
  const r = Math.round(x);
  return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
}

/** The per-pixel part of background_probability: distance to the nearest centre, then the logistic.
 * float32 throughout, like NumPy; np.exp(float32) is a SIMD approximation (about 1 ulp off).
 * Swappable for the WebAssembly kernel of wasm/bgprob (see `setBgProbKernel`).
 * @param {Float32Array} feat n * 3 weighted Lab
 * @param {number[][]} centers
 * @param {number} t0f
 * @param {number} wf
 * @param {Float32Array} out n probabilities */
export function bgProbPixels(feat, centers, t0f, wf, out) {
  const norm3 = (a0, a1, a2) => f32(Math.sqrt(f32(f32(f32(a0 * a0) + f32(a1 * a1)) + f32(a2 * a2))));
  for (let i = 0; i < out.length; i++) {
    let d = Infinity;
    for (const c of centers) d = Math.min(d, norm3(f32(feat[3 * i] - c[0]), f32(feat[3 * i + 1] - c[1]), f32(feat[3 * i + 2] - c[2])));
    out[i] = f32(1.0 / f32(1.0 + f32(Math.exp(f32(-f32(f32(d - t0f) / wf))))));
  }
}

let bgProbKernel = bgProbPixels;
/** Plan 13, phase 5: replace the per-pixel loop (same signature as `bgProbPixels`), or reset with no argument. */
export function setBgProbKernel(kernel = bgProbPixels) {
  bgProbKernel = kernel;
}

/** background_probability: border colours by k-means, every pixel scored by its distance to them. */
export function backgroundProbability(cv, labMat, k = 5, seed = 0) {
  const h = labMat.rows, w = labMat.cols, n = h * w;
  const lab = labMat.data32F;
  const W = [f32(0.5), f32(1.0), f32(1.0)];
  const feat = new Float32Array(n * 3);
  for (let i = 0; i < n * 3; i++) feat[i] = f32(lab[i] * W[i % 3]);
  const ring = borderRingMask(h, w);
  const ringIdx = [];
  for (let i = 0; i < n; i++) if (ring[i]) ringIdx.push(i);
  let pick = ringIdx;
  if (ringIdx.length > 20000) {
    const idx = choiceWithoutReplacement(seed, ringIdx.length, 20000);
    pick = Array.from(idx, (j) => ringIdx[j]);
  }
  k = Math.min(k, pick.length);
  const samples = new cv.Mat(pick.length, 3, cv.CV_32F);
  const S = samples.data32F;
  pick.forEach((p, i) => { S[3 * i] = feat[3 * p]; S[3 * i + 1] = feat[3 * p + 1]; S[3 * i + 2] = feat[3 * p + 2]; });
  const labels = new cv.Mat(), centersM = new cv.Mat();
  const criteria = new cv.TermCriteria(cv.TermCriteria_EPS + cv.TermCriteria_MAX_ITER, 30, 0.5);
  cv.setRNGSeed(seed);
  cv.kmeans(samples, k, labels, criteria, 3, cv.KMEANS_PP_CENTERS, centersM);
  const L = labels.data32S, C = centersM.data32F;
  const count = new Array(k).fill(0);
  for (let i = 0; i < L.length; i++) count[L[i]]++;
  const centers = [];
  for (let j = 0; j < k; j++) if (count[j] / L.length >= 0.04) centers.push([C[3 * j], C[3 * j + 1], C[3 * j + 2]]);
  const norm3 = (a0, a1, a2) => f32(Math.sqrt(f32(f32(f32(a0 * a0) + f32(a1 * a1)) + f32(a2 * a2))));
  const dS = new Float32Array(pick.length);
  for (let i = 0; i < pick.length; i++) {
    let best = Infinity;
    for (const c of centers) best = Math.min(best, norm3(f32(S[3 * i] - c[0]), f32(S[3 * i + 1] - c[1]), f32(S[3 * i + 2] - c[2])));
    dS[i] = best;
  }
  const spread = percentile(dS, 90);
  const t0 = Math.max(2.0 * spread, 8.0), width = Math.max(0.4 * spread, 3.0);
  const t0f = f32(t0), wf = f32(width);
  const prob = new cv.Mat(h, w, cv.CV_32F);
  bgProbKernel(feat, centers, t0f, wf, prob.data32F);
  const blurred = new cv.Mat();
  cv.GaussianBlur(prob, blurred, new cv.Size(0, 0), 1.5, 0, cv.BORDER_DEFAULT);
  const fgProb = new Float32Array(blurred.data32F);
  samples.delete(); labels.delete(); centersM.delete(); prob.delete(); blurred.delete();
  return { fgProb, centers: centers.map((c) => [c[0] / W[0], c[1] / W[1], c[2] / W[2]]) };
}

/** np.percentile, linear interpolation. */
export function percentile(values, q) {
  const s = Float64Array.from(values).sort();
  const pos = (q / 100) * (s.length - 1);
  const lo = Math.floor(pos), hi = Math.min(lo + 1, s.length - 1);
  return s[lo] + (s[hi] - s[lo]) * (pos - lo);
}

/** grabcut_mask: GrabCut seeded with the border ring (background) and confident fg_prob. */
export function grabcutMask(cv, bgr, fgProb, maxSide = 420, iters = 4) {
  const h = bgr.rows, w = bgr.cols;
  const s = Math.min(1.0, maxSide / Math.max(h, w));
  const sw = Math.max(1, pyRound(w * s)), sh = Math.max(1, pyRound(h * s));
  const small = new cv.Mat();
  cv.resize(bgr, small, new cv.Size(sw, sh), 0, 0, cv.INTER_AREA);
  const probM = cv.matFromArray(h, w, cv.CV_32F, fgProb);
  const probS = new cv.Mat();
  cv.resize(probM, probS, new cv.Size(sw, sh), 0, 0, cv.INTER_AREA);
  const mask = new cv.Mat(sh, sw, cv.CV_8U);
  const M = mask.data, PS = probS.data32F;
  let anyFg = false;
  for (let i = 0; i < M.length; i++) {
    M[i] = PS[i] > 0.7 ? cv.GC_PR_FGD : cv.GC_PR_BGD;
    anyFg ||= M[i] === cv.GC_PR_FGD;
  }
  if (!anyFg) {
    for (let y = Math.floor(sh / 4); y < Math.floor((3 * sh) / 4); y++)
      for (let x = Math.floor(sw / 4); x < Math.floor((3 * sw) / 4); x++) M[y * sw + x] = cv.GC_PR_FGD;
  }
  const ring = borderRingMask(sh, sw, 0.02);
  for (let i = 0; i < M.length; i++) if (ring[i]) M[i] = cv.GC_BGD;
  const bgd = new cv.Mat(1, 65, cv.CV_64F, new cv.Scalar(0)), fgd = new cv.Mat(1, 65, cv.CV_64F, new cv.Scalar(0));
  const rect = new cv.Rect(0, 0, 0, 0);
  let out;
  try {
    cv.grabCut(small, mask, rect, bgd, fgd, iters, cv.GC_INIT_WITH_MASK);
    const fg = new cv.Mat(sh, sw, cv.CV_8U);
    for (let i = 0; i < M.length; i++) fg.data[i] = M[i] === cv.GC_FGD || M[i] === cv.GC_PR_FGD ? 255 : 0;
    const big = new cv.Mat();
    cv.resize(fg, big, new cv.Size(w, h), 0, 0, cv.INTER_LINEAR);
    out = Uint8Array.from(big.data, (v) => (v > 127 ? 255 : 0));
    fg.delete(); big.delete();
  } catch (e) {
    out = Uint8Array.from(fgProb, (v) => (v > 0.5 ? 255 : 0));
  }
  small.delete(); probM.delete(); probS.delete(); mask.delete(); bgd.delete(); fgd.delete();
  return out;
}

/** large_contours: external contours above a size threshold, with their convex hulls. */
export function largeContours(cv, maskArr, h, w, source, minAreaFrac = 0.03, limit = 4) {
  const mask = cv.matFromArray(h, w, cv.CV_8U, maskArr);
  const contours = new cv.MatVector(), hier = new cv.Mat();
  cv.findContours(mask, contours, hier, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE);
  const areaMin = minAreaFrac * h * w;
  const items = [];
  for (let i = 0; i < contours.size(); i++) {
    const c = contours.get(i);
    items.push({ c, area: cv.contourArea(c, false) });
  }
  const sorted = items.map((it, i) => /** @type {[{c: any, area: number}, number]} */ ([it, i])).sort((a, b) => b[0].area - a[0].area || a[1] - b[1]).map((x) => x[0]).slice(0, limit);
  const out = [];
  for (const { c, area } of sorted) {
    if (area < areaMin) break;
    const hull = new cv.Mat();
    cv.convexHull(c, hull, false, true);
    out.push({ source, contour: pairs(c.data32S), hull: pairs(hull.data32S) });
    hull.delete();
  }
  items.forEach((it) => it.c.delete());
  mask.delete(); contours.delete(); hier.delete();
  return out;
}

const pairs = (a) => Array.from({ length: a.length / 2 }, (_, i) => [a[2 * i], a[2 * i + 1]]);

/** compute_signals (no depth): every signal on the working image (BGR uint8 Mat). */
export function computeSignals(cv, work) {
  const h = work.rows, w = work.cols;
  const diag = Math.hypot(w, h);
  const labM = labFloat(cv, work);
  const { gx, gy, mag } = colorGradients(cv, labM);
  const canny = cannyFromGradients(cv, gx, gy, w, h);
  const { fgProb, centers } = backgroundProbability(cv, labM);
  const grab = grabcutMask(cv, work, fgProb);

  const g0 = new cv.Mat(), gray = new cv.Mat();
  cv.cvtColor(work, g0, cv.COLOR_BGR2GRAY);
  cv.GaussianBlur(g0, gray, new cv.Size(0, 0), 1.0, 0, cv.BORDER_DEFAULT);
  const minLen = 0.025 * diag;
  const segGray = detectSegments(cv, gray, minLen);
  const fgU8 = cv.matFromArray(h, w, cv.CV_8U, Uint8Array.from(fgProb, (v) => Math.trunc(f32(v * 255))));
  const segFg = detectSegments(cv, fgU8, minLen);
  const lines = mergeSegments(segGray, diag, 'gray').concat(mergeSegments(segFg, diag, 'fg'));
  lines.sort((a, b) => b.coverage - a.coverage);
  const segments = segGray.concat(segFg);

  const cannyM = cv.matFromArray(h, w, cv.CV_8U, canny), closed = new cv.Mat();
  const kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, new cv.Size(7, 7));
  cv.morphologyEx(cannyM, closed, cv.MORPH_CLOSE, kernel, new cv.Point(-1, -1), 1, cv.BORDER_CONSTANT, cv.morphologyDefaultBorderValue());
  const contours = largeContours(cv, new Uint8Array(closed.data), h, w, 'edges')
    .concat(largeContours(cv, grab, h, w, 'grabcut'))
    .concat(largeContours(cv, Uint8Array.from(fgProb, (v) => (v > 0.5 ? 255 : 0)), h, w, 'fg'));
  const lab = new Float32Array(labM.data32F);
  const n = h * w, fields = new Float32Array(n * 6);
  for (let i = 0; i < n; i++) {
    fields[6 * i] = gx[i]; fields[6 * i + 1] = gy[i]; fields[6 * i + 2] = fgProb[i];
    fields[6 * i + 3] = lab[3 * i]; fields[6 * i + 4] = lab[3 * i + 1]; fields[6 * i + 5] = lab[3 * i + 2];
  }
  labM.delete(); g0.delete(); gray.delete(); fgU8.delete(); cannyM.delete(); closed.delete(); kernel.delete();
  return { w, h, lab, gx, gy, mag, canny, segments, lines, bgCenters: centers, fgProb, grabcut: grab, contours, fields };
}
