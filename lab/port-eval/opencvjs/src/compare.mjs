// Tolerant comparison of two run_slice dumps (Python reference vs. a port), plan 13.
// Returns a list of problems (empty = parity). Each tolerance names why it is not zero.

const TOL = {
  // float32 per-pixel fields: OpenCV's SIMD paths (AVX2 native, SIMD128 in wasm) sum in other orders
  field: 2e-3,
  // fg_prob: np.exp(float32) is a SIMD approximation (about 1 ulp) and the mean/percentile differ in the last bits
  fgProb: 2e-3,
  // counts of mask pixels: a pixel exactly at a threshold may flip
  countRel: 2e-3,
  // candidate corners (working px) and scores
  cornerPx: 0.05,
  score: 1e-3,
  // segments and line geometry (px): eigh vs. the closed form (2x2)
  segPx: 0.05,
  // LSD in WebAssembly vs. native (same OpenCV version; Pyodide shows it too): a few segments
  // end elsewhere (seen: 3 of 153, up to 1.4 px), so a merge may differ. Allowed share of
  // segments beyond segPx, their largest shift, and unmatched major lines:
  segOutliers: 0.05,
  segOutlierPx: 3.0,
  linesUnmatched: 3,
};

const maxAbs = (a, b) => {
  const fa = [a].flat(Infinity), fb = [b].flat(Infinity);
  if (fa.length !== fb.length) return Infinity;
  return Math.max(0, ...fa.map((x, i) => Math.abs(x - fb[i])));
};

/** A major line up to sign: (line, p0, p1) and (-line, p1, p0) describe the same line. */
function canonLine(m) {
  const flip = m.line[0] < 0 || (m.line[0] === 0 && m.line[1] < 0);
  return flip ? { ...m, line: m.line.map((v) => -v), p0: m.p1, p1: m.p0 } : m;
}

export function compareSlice(ref, got) {
  const out = [];
  const check = (name, ok, detail) => { if (!ok) out.push(`${name}: ${detail}`); };
  check('size', maxAbs(ref.size, got.size) === 0, `${ref.size} vs ${got.size}`);
  const rs = ref.signals, gs = got.signals;
  for (const k of ['lab', 'gx', 'gy', 'mag']) {
    const d = maxAbs(rs[k], gs[k]);
    check(`probe ${k}`, d <= TOL.field, `max diff ${d}`);
  }
  const dp = maxAbs(rs.fg_prob, gs.fg_prob);
  check('probe fg_prob', dp <= TOL.fgProb, `max diff ${dp}`);
  check('bg_centers', maxAbs(rs.bg_centers, gs.bg_centers) <= 0.01, `${JSON.stringify(rs.bg_centers)} vs ${JSON.stringify(gs.bg_centers)}`);
  for (const k of ['canny_count', 'grabcut_count', 'fg_count']) {
    const rel = Math.abs(rs[k] - gs[k]) / Math.max(1, rs[k]);
    check(k, rel <= TOL.countRel, `${rs[k]} vs ${gs[k]}`);
  }
  const segOff = rs.segments.length === gs.segments.length
    ? rs.segments.map((s, i) => maxAbs(s, gs.segments[i])) : null;
  check('segments', segOff !== null
    && segOff.filter((d) => d > TOL.segPx).length <= TOL.segOutliers * rs.segments.length
    && Math.max(0, ...segOff) <= TOL.segOutlierPx,
  segOff ? `${segOff.filter((d) => d > TOL.segPx).length} of ${rs.segments.length} beyond ${TOL.segPx} px, max ${Math.max(...segOff)}`
    : `${rs.segments.length} vs ${gs.segments.length}`);
  // Major lines matched by nearest neighbour (up to sign): a differing LSD segment can split or join one.
  const rl = rs.lines.map(canonLine), gl = gs.lines.map(canonLine);
  const dist = (a, b) => (a.source === b.source ? maxAbs([a.p0, a.p1], [b.p0, b.p1]) : Infinity);
  const unmatched = (xs, ys) => xs.filter((a) => !ys.some((b) => dist(a, b) <= TOL.segPx)).length;
  const um = Math.max(unmatched(rl, gl), unmatched(gl, rl));
  check('lines', um <= TOL.linesUnmatched, `${rl.length} vs ${gl.length}, ${um} without a match`);
  check('contours', rs.contours.length === gs.contours.length
    && rs.contours.every((c, i) => c.source === gs.contours[i].source && maxAbs(c.hull, gs.contours[i].hull) <= TOL.segPx),
  `${rs.contours.map((c) => `${c.source}:${c.points}`)} vs ${gs.contours.map((c) => `${c.source}:${c.points}`)}`);
  check('n_candidates', ref.n_candidates === got.n_candidates, `${ref.n_candidates} vs ${got.n_candidates}`);
  // Candidates rank by score; equal scores (the same quad from two generators) may swap.
  const n = Math.min(ref.candidates.length, got.candidates.length);
  for (let i = 0; i < n; i++) {
    const a = ref.candidates[i];
    const same = got.candidates.filter((b) => Math.abs(a.score - b.score) <= TOL.score && b.source === a.source);
    const b = same.find((c) => maxAbs(a.quad, c.quad) <= TOL.cornerPx) ?? got.candidates[i];
    check(`candidate ${i} source`, a.source === b.source, `${a.source} vs ${b.source}`);
    const dq = maxAbs(a.quad, b.quad);
    check(`candidate ${i} quad`, dq <= TOL.cornerPx, `max diff ${dq}`);
    check(`candidate ${i} score`, Math.abs(a.score - b.score) <= TOL.score, `${a.score} vs ${b.score}`);
    check(`candidate ${i} rank`, Math.abs(got.candidates.indexOf(b) - i) <= 1 || got.candidates.indexOf(b) < 0, `${got.candidates.indexOf(b)}`);
  }
  return out;
}
