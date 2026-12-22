// Port of src/card_straightener/geometry.py (the parts the detection slice uses), plan 13.
// Points are [x, y] arrays, quads arrays of 4 points (TL TR BR BL), lines [a, b, c] with unit (a, b).
// Function names follow the Python (camelCase); portmap.json links each to its Python source.

export const CARD_W_MM = 63.0;
export const CARD_H_MM = 88.0;
export const CARD_RATIO = CARD_W_MM / CARD_H_MM;

const NEXT = [1, 2, 3, 0];
const PREV = [3, 0, 1, 2];
const DEG = 180 / Math.PI;

/** Python's float modulo (sign of the divisor). */
export const pmod = (a, b) => ((a % b) + b) % b;

/** order_corners: TL, TR, BR, BL; with portrait the TL-TR side is a short side. */
export function orderCorners(pts, portrait = true) {
  let p = pts.map((q) => [Number(q[0]), Number(q[1])]);
  const cx = (p[0][0] + p[1][0] + p[2][0] + p[3][0]) / 4;
  const cy = (p[0][1] + p[1][1] + p[2][1] + p[3][1]) / 4;
  const ang = p.map((q) => Math.atan2(q[1] - cy, q[0] - cx));
  p = [0, 1, 2, 3].sort((i, j) => ang[i] - ang[j]).map((i) => p[i]);
  let start = 0;
  for (let i = 1; i < 4; i++) if (p[i][0] + p[i][1] < p[start][0] + p[start][1]) start = i;
  p = roll(p, -start);
  if (portrait) {
    const l = sideLengths(p);
    if (l[0] + l[2] > l[1] + l[3]) p = roll(p, 1);
  }
  return p;
}

/** np.roll for a list. */
export function roll(arr, shift) {
  const n = arr.length;
  return arr.map((_, i) => arr[pmod(i - shift, n)]);
}

export function sideLengths(quad) {
  return quad.map((p, i) => Math.hypot(quad[NEXT[i]][0] - p[0], quad[NEXT[i]][1] - p[1]));
}

export function quadArea(quad) {
  let a = 0, b = 0;
  for (let i = 0; i < 4; i++) {
    a += quad[i][0] * quad[NEXT[i]][1];
    b += quad[i][1] * quad[NEXT[i]][0];
  }
  return 0.5 * Math.abs(a - b);
}

export function isConvex(quad) {
  const d1 = quad.map((p, i) => [quad[NEXT[i]][0] - p[0], quad[NEXT[i]][1] - p[1]]);
  const cross = d1.map((d, i) => d[0] * d1[NEXT[i]][1] - d[1] * d1[NEXT[i]][0]);
  return cross.every((c) => c > 0) || cross.every((c) => c < 0);
}

export function cornerAngles(quad) {
  return quad.map((q, i) => {
    const pv = [quad[PREV[i]][0] - q[0], quad[PREV[i]][1] - q[1]];
    const nx = [quad[NEXT[i]][0] - q[0], quad[NEXT[i]][1] - q[1]];
    const cos = (pv[0] * nx[0] + pv[1] * nx[1]) / (Math.hypot(pv[0], pv[1]) * Math.hypot(nx[0], nx[1]) + 1e-9);
    return Math.acos(Math.min(1, Math.max(-1, cos))) * DEG;
  });
}

export function sides(quad) {
  return [0, 1, 2, 3].map((i) => [quad[i], quad[(i + 1) % 4]]);
}

export function cross3(a, b) {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}

export const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

export function lineThrough(p, q) {
  const l = cross3([p[0], p[1], 1.0], [q[0], q[1], 1.0]);
  const n = Math.hypot(l[0], l[1]) + 1e-12;
  return [l[0] / n, l[1] / n, l[2] / n];
}

export function intersect(l1, l2) {
  const z = l1[0] * l2[1] - l1[1] * l2[0];
  if (Math.abs(z) < 1e-9) return null;
  return [(l1[1] * l2[2] - l1[2] * l2[1]) / z, (l1[2] * l2[0] - l1[0] * l2[2]) / z];
}

export function lineAngle(l) {
  return pmod(Math.atan2(-l[0], l[1]) * DEG, 180.0);
}

export function angleDiff(a, b) {
  const d = pmod(Math.abs(a - b), 180.0);
  return Math.min(d, 180.0 - d);
}

export function quadFromLines(top, right, bottom, left) {
  const pts = [intersect(top, left), intersect(top, right), intersect(bottom, right), intersect(bottom, left)];
  return pts.some((p) => p === null) ? null : pts;
}

export function defaultFocal([w, h]) {
  return 0.8 * Math.max(w, h);
}

/** Inverse of K = [[f,0,u0],[0,f,v0],[0,0,1]] applied as A = K^-T K^-1, then n^T A n. */
function kQuad(n, f, u0, v0) {
  // K^-1 n = ((n0 - u0 n2) / f, (n1 - v0 n2) / f, n2)
  const x = (n[0] - u0 * n[2]) / f, y = (n[1] - v0 * n[2]) / f, z = n[2];
  return x * x + y * y + z * z;
}

/** estimate_focal_and_ratio (Zhang & He 2007): [focal or null, width/height]. */
export function estimateFocalAndRatio(quad, imageSize) {
  const [w, h] = imageSize;
  const u0 = w / 2.0, v0 = h / 2.0;
  const [tl, tr, br, bl] = quad;
  const m1 = [tl[0], tl[1], 1.0], m2 = [tr[0], tr[1], 1.0], m3 = [bl[0], bl[1], 1.0], m4 = [br[0], br[1], 1.0];
  const c14 = cross3(m1, m4);
  const k2 = dot3(c14, m3) / dot3(cross3(m2, m4), m3);
  const k3 = dot3(c14, m2) / dot3(cross3(m3, m4), m2);
  const n2 = [k2 * m2[0] - m1[0], k2 * m2[1] - m1[1], k2 * m2[2] - m1[2]];
  const n3 = [k3 * m3[0] - m1[0], k3 * m3[1] - m1[1], k3 * m3[2] - m1[2]];
  let focal = null;
  if (Math.abs(n2[2] * n3[2]) > 1e-12) {
    const f2 = -((n2[0] * n3[0] - (n2[0] * n3[2] + n2[2] * n3[0]) * u0 + n2[2] * n3[2] * u0 ** 2)
      + (n2[1] * n3[1] - (n2[1] * n3[2] + n2[2] * n3[1]) * v0 + n2[2] * n3[2] * v0 ** 2)) / (n2[2] * n3[2]);
    const f0 = defaultFocal(imageSize);
    if (f2 > 0 && 0.5 * f0 < Math.sqrt(f2) && Math.sqrt(f2) < 2.0 * f0) focal = Math.sqrt(f2);
  }
  const f = focal !== null ? focal : defaultFocal(imageSize);
  // Python: kinv = inv(K); a = kinv.T @ kinv; n @ a @ n. Same value, computed directly
  // (np.linalg.inv rounds differently: last-bit differences).
  const ratio2 = kQuad(n2, f, u0, v0) / kQuad(n3, f, u0, v0);
  if (!Number.isFinite(ratio2) || ratio2 <= 0) {
    const l = sideLengths(quad);
    return [focal, (l[0] + l[2]) / (l[1] + l[3])];
  }
  return [focal, Math.sqrt(ratio2)];
}

export function ratioDeviation(ratio, target = CARD_RATIO) {
  return ratio / target - 1.0;
}
