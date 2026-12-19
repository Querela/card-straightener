// @ts-check
/* Pure 2D geometry for the corner picker. No DOM; also loaded by node tests.
 *
 * Conventions: points are {x, y} in image pixels; lines are homogeneous [a, b, c]
 * with a*x + b*y + c = 0 and a² + b² = 1 (so a·p + c is the signed distance).
 * A quad is [TL, TR, BR, BL].
 *
 * Homogeneous coordinates: a point is (x, y, 1) and lies on a line when their dot product
 * is 0. So the line through two points is the cross product of the points, and the
 * intersection of two lines is the cross product of the lines, divided by its third entry.
 */
(function (CS) {
  'use strict';

  /** @typedef {{x: number, y: number}} Point */
  /** @typedef {[number, number, number]} Line */
  /** @typedef {number[]} Mat3  row-major 3×3 */

  const EPS = 1e-9;

  // ==========================================================================
  // Section: lines — fitting, intersection, distances
  // ==========================================================================

  /** @param {Line} l @returns {Line} */
  function normalizeLine(l) {
    const n = Math.hypot(l[0], l[1]);
    return n < EPS ? l : [l[0] / n, l[1] / n, l[2] / n];
  }

  /** Line through two points. @param {Point} p @param {Point} q @returns {Line | null} */
  function lineThrough(p, q) {
    if (Math.hypot(q.x - p.x, q.y - p.y) < EPS) return null;
    // (p.x, p.y, 1) × (q.x, q.y, 1), written out
    return normalizeLine([p.y - q.y, q.x - p.x, p.x * q.y - q.x * p.y]);
  }

  /**
   * Total-least-squares line through ≥2 points (exact for 2): centroid plus the
   * principal direction of the scatter matrix.
   * @param {Point[]} pts
   * @returns {{line: Line, centroid: Point, dir: Point} | null}
   */
  function fitLine(pts) {
    if (pts.length < 2) return null;
    let cx = 0, cy = 0;
    for (const p of pts) { cx += p.x; cy += p.y; }
    cx /= pts.length; cy /= pts.length;
    let sxx = 0, syy = 0, sxy = 0;
    for (const p of pts) {
      const dx = p.x - cx, dy = p.y - cy;
      sxx += dx * dx; syy += dy * dy; sxy += dx * dy;
    }
    if (sxx + syy < EPS) return null; // all points coincide
    // Closed-form principal axis of the 2×2 scatter matrix [[sxx, sxy], [sxy, syy]]; it
    // minimises the sum of squared perpendicular distances (not just vertical ones).
    const angle = 0.5 * Math.atan2(2 * sxy, sxx - syy); // direction of largest spread
    const dir = { x: Math.cos(angle), y: Math.sin(angle) };
    // normal = dir turned by 90°, c chosen so the line passes through the centroid
    const line = normalizeLine([-dir.y, dir.x, dir.y * cx - dir.x * cy]);
    return { line, centroid: { x: cx, y: cy }, dir };
  }

  /** @param {Line} l @param {Point} p */
  function signedDistance(l, p) {
    return l[0] * p.x + l[1] * p.y + l[2];
  }

  /** Intersection of two lines, null if (nearly) parallel. @param {Line} l1 @param {Line} l2 @returns {Point | null} */
  function intersect(l1, l2) {
    // l1 × l2 = (x, y, w); w = 0 means the lines meet at infinity
    const x = l1[1] * l2[2] - l1[2] * l2[1];
    const y = l1[2] * l2[0] - l1[0] * l2[2];
    const w = l1[0] * l2[1] - l1[1] * l2[0];
    if (Math.abs(w) < 1e-6) return null;
    return { x: x / w, y: y / w };
  }

  /**
   * Clip an infinite line to a rectangle (for drawing extended help lines).
   * @param {Line} l @param {{x0: number, y0: number, x1: number, y1: number}} r
   * @returns {[Point, Point] | null}
   */
  function clipLine(l, r) {
    /** @type {Point[]} */
    const pts = [];
    const [a, b, c] = l;
    // Solve a·x + b·y + c = 0 on the left/right edges for y, on the top/bottom edges for x.
    if (Math.abs(b) > EPS) {
      for (const x of [r.x0, r.x1]) {
        const y = -(a * x + c) / b;
        if (y >= r.y0 - 1e-6 && y <= r.y1 + 1e-6) pts.push({ x, y });
      }
    }
    if (Math.abs(a) > EPS) {
      for (const y of [r.y0, r.y1]) {
        const x = -(b * y + c) / a;
        if (x >= r.x0 - 1e-6 && x <= r.x1 + 1e-6) pts.push({ x, y });
      }
    }
    if (pts.length < 2) return null;
    // the two points farthest apart (corners can produce duplicates)
    let best = /** @type {[Point, Point]} */ ([pts[0], pts[1]]), bestD = -1;
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        const d = dist(pts[i], pts[j]);
        if (d > bestD) { bestD = d; best = [pts[i], pts[j]]; }
      }
    }
    return best;
  }

  /** @param {Point} p @param {Point} q */
  function dist(p, q) {
    return Math.hypot(p.x - q.x, p.y - q.y);
  }

  /**
   * Points sorted along their main direction (for neighbour segments on one edge).
   * Returns a new array; the input is not changed.
   * @template {Point} T @param {T[]} pts @returns {T[]}
   */
  function sortAlong(pts) {
    const fit = fitLine(pts);
    if (!fit) return pts.slice();
    const { centroid: c, dir: d } = fit;
    // sort by the projection onto the fitted direction
    return pts.slice().sort((p, q) => ((p.x - c.x) * d.x + (p.y - c.y) * d.y) - ((q.x - c.x) * d.x + (q.y - c.y) * d.y));
  }

  /** Lines through each pair of neighbouring points (after sorting along the edge). @param {Point[]} pts @returns {Line[]} */
  function neighbourLines(pts) {
    const sorted = sortAlong(pts);
    /** @type {Line[]} */
    const out = [];
    for (let i = 0; i + 1 < sorted.length; i++) {
      const l = lineThrough(sorted[i], sorted[i + 1]);
      if (l) out.push(l);
    }
    return out;
  }

  // ==========================================================================
  // Section: quads — ordering, convexity, size
  // ==========================================================================

  /**
   * Order 4 points as TL, TR, BR, BL (image coordinates, y down): sorted by angle around
   * the centroid, starting with the point that has the smallest x + y. With `portrait`
   * (default, as `geometry.order_corners` in Python), TL–TR is a short side: a card lying
   * sideways gets its image-left side as the top.
   * @param {Point[]} pts @param {boolean} [portrait] @returns {Point[]}
   */
  function orderCorners(pts, portrait = true) {
    const c = { x: 0, y: 0 };
    for (const p of pts) { c.x += p.x / pts.length; c.y += p.y / pts.length; }
    const byAngle = pts.slice().sort((p, q) => Math.atan2(p.y - c.y, p.x - c.x) - Math.atan2(q.y - c.y, q.x - c.x));
    let start = 0;
    for (let i = 1; i < byAngle.length; i++) {
      if (byAngle[i].x + byAngle[i].y < byAngle[start].x + byAngle[start].y) start = i;
    }
    const out = byAngle.slice(start).concat(byAngle.slice(0, start));
    if (portrait && out.length === 4) {
      const horiz = dist(out[0], out[1]) + dist(out[2], out[3]);
      const vert = dist(out[1], out[2]) + dist(out[3], out[0]);
      if (horiz > vert) return [out[3], out[0], out[1], out[2]]; // np.roll(pts, 1): the left side becomes the top
    }
    return out;
  }

  /** Strictly convex and consistently oriented. @param {Point[]} quad */
  function isConvex(quad) {
    let sign = 0;
    for (let i = 0; i < quad.length; i++) {
      const a = quad[i], b = quad[(i + 1) % quad.length], c = quad[(i + 2) % quad.length];
      // z of the cross product of consecutive edges: the turn direction at corner b
      const cross = (b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x);
      if (Math.abs(cross) < EPS) return false;
      const s = Math.sign(cross);
      if (sign === 0) sign = s;
      else if (s !== sign) return false;
    }
    return true;
  }

  /** Mean length of the two diagonals (scale for relative distances). @param {Point[]} quad */
  function quadDiagonal(quad) {
    return 0.5 * (dist(quad[0], quad[2]) + dist(quad[1], quad[3]));
  }

  /** Points at fractions `ts` along each side of a quad (for adopting a detected quad as edge points).
   * Sides in picker order: top (TL→TR), right (TR→BR), bottom (BR→BL), left (BL→TL).
   * @param {Point[]} quad @param {number[]} [ts] @returns {Point[][]} */
  function sidePoints(quad, ts = [0.25, 0.75]) {
    return [0, 1, 2, 3].map((i) => {
      const a = quad[i], b = quad[(i + 1) % 4];
      return ts.map((t) => ({ x: a.x + t * (b.x - a.x), y: a.y + t * (b.y - a.y) }));
    });
  }

  // ==========================================================================
  // Section: homography — DLT solve, apply, invert
  // ==========================================================================

  /**
   * Solve A x = b in place (Gaussian elimination with partial pivoting).
   * @param {number[][]} A @param {number[]} b @returns {number[] | null}
   */
  function solve(A, b) {
    const n = b.length;
    // Forward elimination to an upper triangular matrix; the row with the largest entry in
    // the column becomes the pivot (numerically stable). Then back substitution.
    for (let col = 0; col < n; col++) {
      let piv = col;
      for (let r = col + 1; r < n; r++) if (Math.abs(A[r][col]) > Math.abs(A[piv][col])) piv = r;
      if (Math.abs(A[piv][col]) < 1e-12) return null;
      [A[col], A[piv]] = [A[piv], A[col]];
      [b[col], b[piv]] = [b[piv], b[col]];
      for (let r = col + 1; r < n; r++) {
        const f = A[r][col] / A[col][col];
        if (f === 0) continue;
        for (let k = col; k < n; k++) A[r][k] -= f * A[col][k];
        b[r] -= f * b[col];
      }
    }
    const x = new Array(n).fill(0);
    for (let r = n - 1; r >= 0; r--) {
      let s = b[r];
      for (let k = r + 1; k < n; k++) s -= A[r][k] * x[k];
      x[r] = s / A[r][r];
    }
    return x;
  }

  /**
   * Homography mapping 4 source points onto 4 destination points (h33 = 1).
   * Same result as cv2.getPerspectiveTransform.
   * @param {Point[]} src @param {Point[]} dst @returns {Mat3 | null}
   */
  function homography(src, dst) {
    /** @type {number[][]} */
    const A = [];
    /** @type {number[]} */
    const b = [];
    // u = (h0 x + h1 y + h2) / (h6 x + h7 y + 1), multiplied out, is linear in the eight
    // unknowns h0..h7: two equations per point pair (likewise for v), 8×8 in total.
    for (let i = 0; i < 4; i++) {
      const { x, y } = src[i], { x: u, y: v } = dst[i];
      A.push([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.push(u);
      A.push([0, 0, 0, x, y, 1, -v * x, -v * y]); b.push(v);
    }
    const h = solve(A, b);
    return h ? [...h, 1] : null;
  }

  /** @param {Mat3} H @param {Point} p @returns {Point} */
  function applyH(H, p) {
    // H · (x, y, 1), then the perspective division by the third component
    const w = H[6] * p.x + H[7] * p.y + H[8];
    return { x: (H[0] * p.x + H[1] * p.y + H[2]) / w, y: (H[3] * p.x + H[4] * p.y + H[5]) / w };
  }

  /** @param {Mat3} m @returns {Mat3 | null} */
  function invert3(m) {
    // Inverse = adjugate / determinant; A, B, C are cofactors of the first row (reused for det).
    const [a, b, c, d, e, f, g, h, i] = m;
    const A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g;
    const det = a * A + b * B + c * C;
    if (Math.abs(det) < 1e-15) return null;
    const inv = [A, -(b * i - c * h), b * f - c * e, B, a * i - c * g, -(a * f - c * d), C, -(a * h - b * g), a * e - b * d];
    return inv.map((v) => v / det);
  }

  // ==========================================================================
  // Section: measuring — grid steps, signed offset to an outline
  // ==========================================================================

  /** Nice steps 1, 2, 5, 10, 20, 50, … at or above `v`. @param {number} v */
  function niceStep(v) {
    const k = Math.pow(10, Math.floor(Math.log10(Math.max(v, EPS))));
    for (const m of [1, 2, 5, 10]) if (m * k >= v - EPS) return m * k;
    return 10 * k;
  }

  /**
   * Grid spacing in image px for a view scale (CSS px per image px).
   * `mode` 'auto' takes the smallest nice step (1, 2, 5, 10, …) at least `minPx` CSS px apart on
   * screen (8; 'fine': 4); a number is a fixed step, whose lines are skipped (`visible` false)
   * when closer than 4 CSS px. Major lines (the ones with numbers) are the next step of the form
   * 1·10^k or 5·10^k that is at least 5 × minor. Lines run through pixel centres (integer coordinates).
   * @param {number} scale @param {'auto' | 'fine' | number} mode
   * @returns {{minor: number, major: number, visible: boolean}}
   */
  function gridSteps(scale, mode) {
    const minor = typeof mode === 'number' ? mode : Math.max(1, niceStep((mode === 'fine' ? 4 : 8) / scale));
    let major = niceStep(5 * minor);
    if (String(major).startsWith('2')) major = niceStep(major * 1.01); // 2·10^k -> 5·10^k
    return { minor, major, visible: minor * scale >= 4 - EPS };
  }

  /** Nearest point of segment ab to p, and the parameter t in [0, 1]. @param {Point} p @param {Point} a @param {Point} b */
  function closestOnSegment(p, a, b) {
    const dx = b.x - a.x, dy = b.y - a.y;
    const L = dx * dx + dy * dy;
    const t = L < EPS ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / L));
    return { x: a.x + t * dx, y: a.y + t * dy, t };
  }

  /** Is p inside the closed polygon (even-odd rule)? @param {Point} p @param {Point[]} poly */
  function insidePolygon(p, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const a = poly[i], b = poly[j];
      if ((a.y > p.y) !== (b.y > p.y) && p.x < a.x + ((p.y - a.y) * (b.x - a.x)) / (b.y - a.y)) inside = !inside;
    }
    return inside;
  }

  /** Signed distance from p to a closed polygon: negative inside, positive outside (+ = outward),
   * and the index i of the nearest segment (poly[i] -> poly[i + 1]).
   * @param {Point} p @param {Point[]} poly @returns {{d: number, i: number}} */
  function polygonOffset(p, poly) {
    let best = Infinity, bi = 0;
    for (let i = 0; i < poly.length; i++) {
      const c = closestOnSegment(p, poly[i], poly[(i + 1) % poly.length]);
      const d = Math.hypot(p.x - c.x, p.y - c.y);
      if (d < best) { best = d; bi = i; }
    }
    return { d: insidePolygon(p, poly) ? -best : best, i: bi };
  }

  /** The side of a quad (TL, TR, BR, BL) nearest to p, in picker order names.
   * @param {Point} p @param {Point[]} quad @returns {'top' | 'right' | 'bottom' | 'left'} */
  function nearestSide(p, quad) {
    const names = /** @type {const} */ (['top', 'right', 'bottom', 'left']);
    let best = Infinity, bi = 0;
    for (let i = 0; i < 4; i++) {
      const c = closestOnSegment(p, quad[i], quad[(i + 1) % 4]);
      const d = Math.hypot(p.x - c.x, p.y - c.y);
      if (d < best) { best = d; bi = i; }
    }
    return names[bi];
  }

  /** Area of a polygon (shoelace formula, absolute value; 0 below 3 points). @param {Point[]} poly */
  function polygonArea(poly) {
    if (poly.length < 3) return 0;
    let a = 0;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) a += (poly[j].x + poly[i].x) * (poly[j].y - poly[i].y);
    return Math.abs(a) / 2;
  }

  /** Length of a path through the points; `closed` adds the segment back to the first point.
   * @param {Point[]} pts @param {boolean} [closed] */
  function pathLength(pts, closed = false) {
    let L = 0;
    for (let i = 1; i < pts.length; i++) L += Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y);
    if (closed && pts.length > 2) L += Math.hypot(pts[0].x - pts[pts.length - 1].x, pts[0].y - pts[pts.length - 1].y);
    return L;
  }

  const api = {
    EPS, normalizeLine, lineThrough, fitLine, signedDistance, intersect, clipLine, dist, sortAlong, neighbourLines,
    orderCorners, isConvex, quadDiagonal, sidePoints, solve, homography, applyH, invert3,
    niceStep, gridSteps, closestOnSegment, insidePolygon, polygonOffset, nearestSide, polygonArea, pathLength,
  };
  CS.geometry = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(/** @type {any} */ (globalThis).CS ??= {});
