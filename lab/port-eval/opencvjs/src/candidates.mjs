// Port of src/card_straightener/candidates.py without the depth terms (plan 13).
import {
  CARD_RATIO, angleDiff, cornerAngles, cross3, defaultFocal, estimateFocalAndRatio, intersect, isConvex, lineThrough,
  orderCorners, pmod, quadArea, quadFromLines, ratioDeviation, sideLengths, sides,
} from './geometry.mjs';
import { EDGE_UNIT } from './signals.mjs';

/** @typedef {{quad: number[][], source: string, score: number, terms: Record<string, number>, side_support: number[]}} Candidate */

const linspace = (a, b, n) => Array.from({ length: n }, (_, i) => (n === 1 ? a : a + ((b - a) * i) / (n - 1)));
const mean = (xs) => xs.reduce((s, x) => s + x, 0) / xs.length;
const clip = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
const pyRound = (x, d) => {
  const f = 10 ** d, v = x * f, r = Math.round(v);
  return (Math.abs(v % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r) / f;
};

/**
 * sample: bilinear sampling of `ch` channels (offset `c0`) of an interleaved float image; 0 outside.
 * Same accumulation order as the Python (four corners, float64).
 */
export function sample(img, w, h, stride, c0, ch, x, y, out) {
  const x0 = Math.floor(x), y0 = Math.floor(y), fx = x - x0, fy = y - y0;
  for (let c = 0; c < ch; c++) out[c] = 0.0;
  const corners = [[0, 0, (1 - fx) * (1 - fy)], [1, 0, fx * (1 - fy)], [0, 1, (1 - fx) * fy], [1, 1, fx * fy]];
  for (const [dx, dy, wgt0] of corners) {
    const xi = x0 + dx, yi = y0 + dy;
    const ok = xi >= 0 && xi < w && yi >= 0 && yi < h;
    const wgt = ok ? wgt0 : 0.0;
    const base = (clip(yi, 0, h - 1) * w + clip(xi, 0, w - 1)) * stride + c0;
    for (let c = 0; c < ch; c++) out[c] = out[c] + img[base + c] * wgt;
  }
  return out;
}

export const insideImage = (x, y, w, h, border = 3.0) => x >= border && x <= w - 1 - border && y >= border && y <= h - 1 - border;

/** score_quad: the named terms and their product. */
export function scoreQuad(quad, sig, source, completed = null) {
  const { w, h, fields } = sig;
  const diag = Math.hypot(w, h);
  const ts = linspace(0.1, 0.9, 40);
  const offs = [-3, -2, -1, 0, 1, 2, 3];
  const ring = Math.max(4.0, 0.006 * diag);
  const g = [0, 0], rv = [0, 0, 0, 0];
  const supports = [], outsideFrac = [], overhang = [], bgOut = [], fgInSide = [], contrast = [];
  const extT = linspace(-0.16, -0.05, 6).concat(linspace(1.05, 1.16, 6));
  for (let i = 0; i < 4; i++) {
    const p = quad[i], q = quad[(i + 1) % 4];
    const len = Math.hypot(q[0] - p[0], q[1] - p[1]) + 1e-9;
    const d = [(q[0] - p[0]) / len, (q[1] - p[1]) / len];
    const n = [d[1], -d[0]];
    // 1. edge support
    let supSum = 0, validCount = 0;
    const valid = [];
    for (const t of ts) {
      const bx = p[0] + t * len * d[0], by = p[1] + t * len * d[1];
      let best = 0.0;
      for (const o of offs) {
        sample(fields, w, h, 6, 0, 2, bx + o * n[0], by + o * n[1], g);
        const across = Math.abs(g[0] * n[0] + g[1] * n[1]), along = Math.abs(g[0] * d[0] + g[1] * d[1]);
        const v = across > along ? across : 0.0;
        if (v > best) best = v;
      }
      const ok = insideImage(bx, by, w, h);
      valid.push(ok);
      validCount += ok ? 1 : 0;
      supSum += clip(best / EDGE_UNIT, 0, 1) * (ok ? 1 : 0);
    }
    supports.push(supSum / ts.length);
    outsideFrac.push(1.0 - validCount / ts.length);
    // 2. overhang
    const ev = [];
    for (const t of extT) {
      const bx = p[0] + t * len * d[0], by = p[1] + t * len * d[1];
      let best = 0.0;
      for (const o of offs) {
        sample(fields, w, h, 6, 0, 2, bx + o * n[0], by + o * n[1], g);
        const across = Math.abs(g[0] * n[0] + g[1] * n[1]), along = Math.abs(g[0] * d[0] + g[1] * d[1]);
        const v = across > 2.0 * along ? across : 0.0;
        if (v > best) best = v;
      }
      if (insideImage(bx, by, w, h)) ev.push(clip(best / EDGE_UNIT, 0, 1));
    }
    overhang.push(ev.length ? mean(ev) : 0.0);
    // 3. ring evidence
    const ringOffs = [1.5 * ring, -1.5 * ring, ring, -ring];
    const bgVals = [], fgVals = [], conVals = [];
    ts.forEach((t, k) => {
      const bx = p[0] + t * len * d[0], by = p[1] + t * len * d[1];
      const vals = ringOffs.map((o) => sample(fields, w, h, 6, 2, 4, bx + o * n[0], by + o * n[1], [0, 0, 0, 0]).slice());
      const ok = valid[k] && insideImage(bx + ringOffs[0] * n[0], by + ringOffs[0] * n[1], w, h);
      const de = Math.hypot(vals[2][1] - vals[3][1], vals[2][2] - vals[3][2], vals[2][3] - vals[3][3]);
      if (ok) { bgVals.push(vals[0][0]); conVals.push(clip(de / 15.0, 0, 1)); }
      if (valid[k]) fgVals.push(vals[1][0]);
    });
    bgOut.push(bgVals.length ? 1 - mean(bgVals) : 0.5);
    fgInSide.push(fgVals.length ? mean(fgVals) : 0.0);
    contrast.push(conVals.length ? mean(conVals) : 0.0);
  }
  void rv;
  // 4. shape terms
  let supUsed, over, edge;
  if (completed !== null) {
    supUsed = supports.filter((_, i) => i !== completed);
    over = mean(overhang.filter((_, i) => i !== completed));
    edge = 0.8 * Math.exp(mean(supUsed.map((s) => Math.log(Math.max(s, 0.02)))));
  } else {
    supUsed = supports;
    over = mean(overhang);
    edge = Math.exp(mean(supports.map((s) => Math.log(Math.max(s, 0.02)))));
  }
  const [, ratio] = estimateFocalAndRatio(quad, [w, h]);
  const dev = ratioDeviation(ratio);
  const ratioTerm = Math.exp(-0.5 * (dev / 0.06) ** 2);
  const areaFrac = quadArea(quad) / (w * h);
  const minAngle = Math.min(...cornerAngles(quad));
  const angleTerm = clip((minAngle - 35.0) / 25.0, 0.0, 1.0);
  const xs = quad.map((q) => q[0]), ys = quad.map((q) => q[1]);
  const outDist = Math.max(0.0, Math.max(-Math.min(...xs), -Math.min(...ys), Math.max(...xs) - w, Math.max(...ys) - h));
  const frameTerm = Math.exp(-outDist / (0.03 * diag));
  const bg = mean(bgOut), fgIn = mean(fgInSide), con = mean(contrast);
  const score = (1.0 - 0.6 * over) * edge ** 1.2 * (0.25 + 0.75 * ratioTerm) * (0.45 + 0.55 * bg) * (0.7 + 0.3 * con)
    * (0.8 + 0.2 * fgIn) * areaFrac ** 0.25 * angleTerm * frameTerm;
  return {
    quad, source, score,
    side_support: supports.map((s) => pyRound(s, 3)),
    terms: { edge, min_side: Math.min(...supUsed), ratio, ratio_dev: dev, ratio_term: ratioTerm, bg_out: bg, fg_in: fgIn,
      contrast: con, area: areaFrac, min_angle: minAngle, frame: frameTerm, outside: mean(outsideFrac), overhang: over },
  };
}

export function validQuad(quad, [h, w], minArea = 0.03) {
  if (quad === null || !quad.flat().every(Number.isFinite) || !isConvex(quad)) return false;
  if (quadArea(quad) < minArea * w * h) return false;
  const pad = 0.15 * Math.max(w, h);
  const xs = quad.map((q) => q[0]), ys = quad.map((q) => q[1]);
  return Math.min(...xs) > -pad && Math.min(...ys) > -pad && Math.max(...xs) < w + pad && Math.max(...ys) < h + pad;
}

export function contourQuads(cv, sig) {
  const out = [];
  for (const item of sig.contours) {
    const hull = cv.matFromArray(item.hull.length, 1, cv.CV_32FC2, item.hull.flat());
    const peri = cv.arcLength(hull, true);
    for (const eps of [0.01, 0.02, 0.03, 0.05, 0.08]) {
      const approx = new cv.Mat();
      cv.approxPolyDP(hull, approx, eps * peri, true);
      const pts = Array.from({ length: approx.rows }, (_, i) => [approx.data32F[2 * i], approx.data32F[2 * i + 1]]);
      approx.delete();
      if (pts.length === 4) { out.push([orderCorners(pts), `contour:${item.source}`]); break; }
      if (pts.length < 4) break;
    }
    const cont = cv.matFromArray(item.contour.length, 1, cv.CV_32FC2, item.contour.flat());
    const box = boxPoints(cv, cv.minAreaRect(cont));
    out.push([orderCorners(box), `minrect:${item.source}`]);
    hull.delete(); cont.delete();
  }
  return out;
}

/** cv2.boxPoints (float32 corners, as OpenCV computes them). */
export function boxPoints(cv, rect) {
  if (typeof cv.boxPoints === 'function') {
    const m = new cv.Mat();
    cv.boxPoints(rect, m);
    const pts = Array.from({ length: 4 }, (_, i) => [m.data32F[2 * i], m.data32F[2 * i + 1]]);
    m.delete();
    return pts;
  }
  return cv.RotatedRect.points(rect).map((p) => [Math.fround(p.x), Math.fround(p.y)]);
}

export function lineQuads(lines, [h, w], maxLines = 32, limit = 600) {
  const minDim = Math.min(h, w);
  const use = lines.filter((m) => m.coverage > 0.04 * minDim).slice(0, maxLines);
  const pairs = [];
  for (let a = 0; a < use.length; a++) for (let b = a + 1; b < use.length; b++) {
    const la = use[a], lb = use[b];
    if (angleDiff(la.angle, lb.angle) > 20) continue;
    const mid = [(la.p0[0] + la.p1[0]) / 2, (la.p0[1] + la.p1[1]) / 2];
    if (Math.abs(lb.line[0] * mid[0] + lb.line[1] * mid[1] + lb.line[2]) < 0.12 * minDim) continue;
    pairs.push([a, b, Math.abs(la.angle - lb.angle) < 90 ? (la.angle + lb.angle) / 2 : la.angle]);
  }
  /** @type {[number, number[][]][]} */
  const scored = [];
  for (let i = 0; i < pairs.length; i++) for (let j = i + 1; j < pairs.length; j++) {
    const [a1, b1, ang1] = pairs[i], [a2, b2, ang2] = pairs[j];
    if (new Set([a1, b1, a2, b2]).size < 4 || angleDiff(ang1, ang2) < 50) continue;
    const quad = quadFromLines(use[a1].line, use[a2].line, use[b1].line, use[b2].line);
    if (!validQuad(quad, [h, w])) continue;
    const cover = [a1, b1, a2, b2].reduce((s, k) => s + Math.min(use[k].coverage, 1e9), 0) / sideLengths(quad).reduce((s, x) => s + x, 0);
    scored.push([Math.min(cover, 1.0) * Math.sqrt(quadArea(quad)), quad]);
  }
  scored.sort((x, y) => y[0] - x[0]);
  return scored.slice(0, limit).map(([, q]) => [orderCorners(q), 'lines']);
}

export function snapToLines(quad, lines, diag, maxAngle = 6.0, maxDist = 0.02) {
  const newLines = [];
  let changed = false;
  for (const [p, q] of sides(quad)) {
    const sideLine = lineThrough(p, q);
    const sideAngle = pmod((Math.atan2(-sideLine[0], sideLine[1]) * 180) / Math.PI, 180);
    let best = sideLine, bestCov = 0.0;
    for (const m of lines) {
      if (angleDiff(m.angle, sideAngle) > maxAngle) continue;
      const dp = Math.abs(m.line[0] * p[0] + m.line[1] * p[1] + m.line[2]);
      const dq = Math.abs(m.line[0] * q[0] + m.line[1] * q[1] + m.line[2]);
      if (Math.max(dp, dq) < maxDist * diag && m.coverage > bestCov) { best = m.line; bestCov = m.coverage; }
    }
    changed ||= bestCov > 0;
    newLines.push(best);
  }
  if (!changed) return null;
  const snapped = quadFromLines(...newLines);
  return snapped === null ? null : orderCorners(snapped);
}

/** complete_side: re-place one side so the perspective-corrected ratio is exactly 63:88. */
export function completeSide(quad, side, imageSize) {
  const q = quad.map((p) => [p[0], p[1]]);
  const opp = (side + 2) % 4;
  const a0 = q[opp], a1 = q[(opp + 1) % 4];
  const adjA = lineThrough(q[(opp + 1) % 4], q[(opp + 2) % 4]);
  const adjB = lineThrough(q[(opp + 3) % 4], q[opp]);
  const [wImg, hImg] = imageSize;
  const f = defaultFocal(imageSize);
  const vAdj = cross3(adjA, adjB);
  // np.linalg.solve(K, v) for K = [[f,0,cx],[0,f,cy],[0,0,1]]
  const cx = wImg / 2, cy = hImg / 2;
  const dAdj = [(vAdj[0] - cx * vAdj[2]) / f, (vAdj[1] - cy * vAdj[2]) / f, vAdj[2]];
  const lo = lineThrough(a0, a1);
  const plane = [f * lo[0], f * lo[1], cx * lo[0] + cy * lo[1] + lo[2]]; // K^T l
  const c = cross3(dAdj, plane);
  const vanish = [f * c[0] + cx * c[2], f * c[1] + cy * c[2], c[2]]; // K c
  const curMid = [(q[side][0] + q[(side + 1) % 4][0]) / 2, (q[side][1] + q[(side + 1) % 4][1]) / 2];
  const oppMid = [(a0[0] + a1[0]) / 2, (a0[1] + a1[1]) / 2];
  const span = [curMid[0] - oppMid[0], curMid[1] - oppMid[1]];
  const longSide = side === 1 || side === 3;
  const quadAt = (t) => {
    const p = [oppMid[0] + t * span[0], oppMid[1] + t * span[1]];
    const newLine = cross3([p[0], p[1], 1.0], vanish);
    const pa = intersect(newLine, adjA), pb = intersect(newLine, adjB);
    if (pa === null || pb === null) return null;
    const out = q.map((x) => x.slice());
    out[side] = pa;
    out[(side + 1) % 4] = pb;
    return isConvex(out) ? out : null;
  };
  const ratioAt = (t) => {
    const qq = quadAt(t);
    return qq === null ? null : estimateFocalAndRatio(qq, imageSize)[1];
  };
  let lo_ = 0.4, hi = 2.5;
  const rLo = ratioAt(lo_), rHi = ratioAt(hi);
  if (rLo === null || rHi === null) return null;
  const sign = longSide ? 1.0 : -1.0;
  if (!(sign * (rLo - CARD_RATIO) <= 0 && 0 <= sign * (rHi - CARD_RATIO))) return null;
  for (let k = 0; k < 30; k++) {
    const mid = (lo_ + hi) / 2;
    const r = ratioAt(mid);
    if (r === null) return null;
    if (sign * (r - CARD_RATIO) < 0) lo_ = mid; else hi = mid;
  }
  return quadAt((lo_ + hi) / 2);
}

export function dedupe(quads, tol) {
  const kept = [];
  for (const [quad, src] of quads) {
    if (kept.every(([k]) => maxAbsDiff(quad, k) > tol)) kept.push([quad, src]);
  }
  return kept;
}

const maxAbsDiff = (a, b) => Math.max(...a.flatMap((p, i) => [Math.abs(p[0] - b[i][0]), Math.abs(p[1] - b[i][1])]));

export function contains(cv, outer, inner, tol) {
  const poly = cv.matFromArray(4, 1, cv.CV_32FC2, outer.flat().map(Math.fround));
  const ok = inner.every(([x, y]) => cv.pointPolygonTest(poly, new cv.Point(x, y), true) >= -tol);
  poly.delete();
  return ok;
}

export function sideAngles(quad) {
  return quad.map((p, i) => pmod((Math.atan2(quad[(i + 1) % 4][1] - p[1], quad[(i + 1) % 4][0] - p[0]) * 180) / Math.PI, 180.0));
}

export function overlap(cv, inner, outer) {
  const a = cv.matFromArray(4, 1, cv.CV_32FC2, inner.flat().map(Math.fround));
  const b = cv.matFromArray(4, 1, cv.CV_32FC2, outer.flat().map(Math.fround));
  const p = new cv.Mat();
  const area = cv.intersectConvexConvex(a, b, p, true);
  a.delete(); b.delete(); p.delete();
  return area / Math.max(quadArea(inner), 1e-9);
}

export function landscape(quad) {
  const d = [quad[2][0] - quad[1][0], quad[2][1] - quad[1][1]];
  return Math.abs(d[0]) > Math.abs(d[1]);
}

export function preferSingleCard(cv, cands, diag) {
  if (!cands.length || !landscape(cands[0].quad)) return cands;
  const best = cands[0];
  const pool = cands.slice(1, 300).filter((c) => !landscape(c.quad) && !c.source.includes('complete:')
    && c.terms.area / best.terms.area >= 0.35 && c.terms.area / best.terms.area <= 0.65
    && Math.abs(c.terms.ratio_dev) < 0.03 && c.terms.min_side >= 0.85
    && c.score >= 0.4 * best.score && overlap(cv, c.quad, best.quad) >= 0.85);
  if (!pool.length) return cands;
  const single = pool.reduce((a, b) => (b.score > a.score ? b : a));
  single.terms.split_from = best.score;
  return [single, ...cands.filter((c) => c !== single)];
}

export function promoteOuter(cv, cands, diag, relScore = 0.75) {
  if (!cands.length) return cands;
  const best = cands[0], b = best.terms, bAngles = sideAngles(best.quad);
  const pool = [];
  for (const c of cands.slice(1, 120)) {
    const t = c.terms;
    if (c.score < relScore * best.score || t.area < 1.015 * b.area) continue;
    if (c.source.includes('complete:') && !best.source.includes('complete:')) continue;
    const parallel = sideAngles(c.quad).every((x, i) => angleDiff(x, bAngles[i]) <= 2.0);
    const ratioOk = Math.abs(t.ratio_dev) <= Math.max(0.015, Math.abs(b.ratio_dev) + 0.005);
    const fgOk = t.fg_in >= b.fg_in - 0.15 || (t.bg_out >= b.bg_out + 0.05 && t.min_side >= 0.9);
    if (parallel && ratioOk && t.min_side >= 0.7 && fgOk && t.bg_out >= b.bg_out - 0.05 && contains(cv, c.quad, best.quad, 0.01 * diag)) pool.push(c);
  }
  if (!pool.length) return cands;
  const outer = pool.reduce((a, c) => (c.terms.area > a.terms.area ? c : a));
  outer.terms.promoted_over = best.score;
  return [outer, ...cands.filter((c) => c !== outer)];
}

/** generate_candidates: all generators, scored and sorted best first. */
export function generateCandidates(cv, sig, skip = new Set()) {
  const { w, h } = sig;
  const diag = Math.hypot(w, h);
  let raw = contourQuads(cv, sig);
  for (const [q] of raw.slice()) {
    const s = snapToLines(q, sig.lines, diag);
    if (s !== null) raw.push([s, 'snapped']);
  }
  raw = raw.concat(lineQuads(sig.lines, [h, w]));
  raw = raw.filter(([q]) => validQuad(q, [h, w], 0.02));
  raw = dedupe(raw, 0.006 * diag);
  let cands = raw.map(([q, s]) => scoreQuad(q, sig, s));
  cands.sort((a, b) => b.score - a.score);
  const completed = [];
  for (const c of skip.has('completion') ? [] : cands.slice(0, 20)) {
    for (let side = 0; side < 4; side++) {
      const q = completeSide(c.quad, side, [w, h]);
      if (q !== null && validQuad(q, [h, w], 0.02)) {
        completed.push(scoreQuad(q, sig, `${c.source}+complete:${['top', 'right', 'bottom', 'left'][side]}`, side));
      }
    }
  }
  cands = cands.concat(completed);
  cands.sort((a, b) => b.score - a.score);
  if (!skip.has('promote_outer')) cands = promoteOuter(cv, cands, diag);
  if (!skip.has('single_card')) cands = preferSingleCard(cv, cands, diag);
  return cands;
}
