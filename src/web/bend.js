// @ts-check
/* Curved edges: the bend of each card side, fitted from bend guides, and the de-bending output map.
 * A port of src/card_straightener/outline.py (fit_profile, fit_bend, arc_radius, OutlineModel.to_photo /
 * polygon) and warp.py (bend_offset, output_maps), checked against tests/fixtures/bend-fixtures.json.
 * No DOM; also loaded by node tests. See docs/outline.md.
 *
 * Card space: output pixels of the card without margin, x in [0, w], y in [0, h]. The quad's
 * homography maps the photo onto it. A bend is {size: [w, h], profiles: number[][]}, the JSON form
 * of warp.Bend: per side (clockwise: top TL→TR, right TR→BR, bottom BR→BL, left BL→TL) polynomial
 * coefficients, highest power first, of the side's outward displacement in card px over t ∈ [0, 1].
 */
(function (CS) {
  'use strict';

  const G = /** @type {typeof import('./geometry.js')} */ (CS.geometry || (typeof require !== 'undefined' ? require('./geometry.js') : null));

  /** @typedef {{x: number, y: number}} Point */
  /** @typedef {{size: [number, number], profiles: number[][]}} Bend */

  const SIDES = /** @type {const} */ (['top', 'right', 'bottom', 'left']);
  const CORNERS = /** @type {const} */ (['TL', 'TR', 'BR', 'BL']);
  const INV_SQRT2 = 1 / Math.sqrt(2);
  const CARD_RATIO = 63 / 88;
  const CORNER_RADIUS_RATIO = 0.047; // same as src/card_straightener/__init__.py and warp.js

  // ==========================================================================
  // Section: profiles — polynomials over t and their fit
  // ==========================================================================

  /** Polynomial value, coefficients highest power first (as np.polyval). @param {number[]} c @param {number} t */
  function polyval(c, t) {
    let v = 0;
    for (const k of c) v = v * t + k;
    return v;
  }

  /** Least-squares polynomial of degree d (np.polyfit), lower degrees if the points cannot fix it. @param {number[]} t @param {number[]} p @param {number} d @returns {number[]} */
  function polyfit(t, p, d) {
    for (let deg = d; deg >= 0; deg--) {
      // normal equations VᵀV c = Vᵀp of the Vandermonde matrix with columns t^deg … t^0
      const n = deg + 1;
      const A = Array.from({ length: n }, () => new Array(n).fill(0));
      const b = new Array(n).fill(0);
      for (let i = 0; i < t.length; i++) {
        const row = Array.from({ length: n }, (_, j) => Math.pow(t[i], deg - j));
        for (let r = 0; r < n; r++) {
          b[r] += row[r] * p[i];
          for (let c = 0; c < n; c++) A[r][c] += row[r] * row[c];
        }
      }
      const x = G.solve(A, b);
      if (x) return x;
    }
    return [0];
  }

  /**
   * A bend profile through k samples (port of outline.fit_profile). Few points get a restricted
   * shape, so that each count still fixes the profile: 1 point = a symmetric bulge c·t(1−t) (zero at
   * both corners); 2 points = a bulge plus a lean, a·t(1−t) + b·t²(1−t); 3–4 points = a free polynomial
   * of degree k−1 (a curled corner); more (guides placed by hand) = a least-squares cubic.
   * @param {number[]} t @param {number[]} p @returns {number[]}
   */
  function fitProfile(t, p) {
    if (t.length === 1) {
      const c = p[0] / Math.max(t[0] * (1 - t[0]), 1e-9);
      return [-c, c, 0];
    }
    if (t.length === 2) {
      // least squares in the two basis functions (2×2 normal equations)
      const f = t.map((v) => [v * (1 - v), v * v * (1 - v)]);
      const A = [[0, 0], [0, 0]], b = [0, 0];
      f.forEach((row, i) => { for (let r = 0; r < 2; r++) { b[r] += row[r] * p[i]; for (let c = 0; c < 2; c++) A[r][c] += row[r] * row[c]; } });
      const x = G.solve(A, b);
      if (!x) return fitProfile([(t[0] + t[1]) / 2], [(p[0] + p[1]) / 2]); // both at the same t
      const [a, bb] = x;
      return [-bb, bb - a, a, 0]; // a t − a t² + b t² − b t³, highest power first
    }
    return polyfit(t, p, Math.min(t.length - 1, 3));
  }

  // ==========================================================================
  // Section: bend — Coons blend, active sides, rescaling
  // ==========================================================================

  /** No bend at all. @param {[number, number]} size @returns {Bend} */
  const flat = (size) => ({ size: [size[0], size[1]], profiles: [[0], [0], [0], [0]] });

  /** Largest displacement of side i in card px, sampled at 41 points (as Bend.max_abs). @param {Bend} bend @param {number} i */
  function maxAbs(bend, i) {
    let m = 0;
    for (let k = 0; k <= 40; k++) m = Math.max(m, Math.abs(polyval(bend.profiles[i], k / 40)));
    return m;
  }

  /** The displacement of side i with the largest magnitude, signed (+ = outward), sampled as maxAbs. @param {Bend} bend @param {number} i */
  function peak(bend, i) {
    let m = 0;
    for (let k = 0; k <= 40; k++) { const v = polyval(bend.profiles[i], k / 40); if (Math.abs(v) > Math.abs(m)) m = v; }
    return m;
  }

  /** Any coefficient non-zero (as Bend.active). @param {Bend | null | undefined} bend */
  const isActive = (bend) => !!bend && bend.profiles.some((c) => c.some((v) => Math.abs(v) > 1e-6));

  /**
   * Bend displacement (dx, dy) in card px at u = x / w, v = y / h (each clipped to [0, 1]); port of
   * warp.bend_offset. A Coons patch: top and bottom profiles blended over v, left and right over u, each
   * moving its side along its own outward normal (−y top, +x right, +y bottom, −x left).
   * @param {Bend} bend @param {number} u @param {number} v @returns {Point}
   */
  function bendOffset(bend, u, v) {
    u = Math.min(1, Math.max(0, u));
    v = Math.min(1, Math.max(0, v));
    const P = bend.profiles;
    // profiles run clockwise, so bottom and left are evaluated at 1 − u / 1 − v
    const top = polyval(P[0], u), right = polyval(P[1], v), bottom = polyval(P[2], 1 - u), left = polyval(P[3], 1 - v);
    return { x: (1 - u) * -left + u * right, y: (1 - v) * -top + v * bottom };
  }

  /**
   * The same bend on a card of another size (as warp.Bend.from_json): a profile moves its side along
   * the normal, so top/bottom scale with the height, left/right with the width.
   * @param {Bend} bend @param {[number, number]} size @returns {Bend}
   */
  function scaleBend(bend, size) {
    const [w0, h0] = bend.size, [w, h] = size;
    const f = [h / h0, w / w0, h / h0, w / w0];
    return { size: [w, h], profiles: bend.profiles.map((c, i) => c.map((v) => v * f[i])) };
  }

  // ==========================================================================
  // Section: card space — homography between the quad and the card rectangle
  // ==========================================================================

  /** Card rectangle with a margin. @param {[number, number]} size @param {number} m */
  const cardRect = (size, m = 0) => [{ x: m, y: m }, { x: m + size[0], y: m }, { x: m + size[0], y: m + size[1] }, { x: m, y: m + size[1] }];

  /** Photo → card homography (no margin), or null for a degenerate quad. @param {Point[]} quad @param {[number, number]} size */
  const toCardH = (quad, size) => G.homography(quad, cardRect(size));

  /**
   * Card size at the card's own resolution in the photo (as warp.js nativeWidth): the mean width of
   * top and bottom, or the mean height of left and right scaled by 63:88, whichever is larger. Bends
   * are fitted at this size, so their values are about photo px. @param {Point[]} quad @returns {[number, number]}
   */
  function nativeSize(quad) {
    const across = (G.dist(quad[0], quad[1]) + G.dist(quad[3], quad[2])) / 2;
    const down = (G.dist(quad[0], quad[3]) + G.dist(quad[1], quad[2])) / 2;
    const w = Math.max(1, Math.round(Math.max(across, down * CARD_RATIO)));
    return [w, Math.round(w / CARD_RATIO)];
  }

  /** Photo px per card px along side i (to express card sizes in photo px). @param {Point[]} quad @param {[number, number]} size @param {number} i */
  const sideScale = (quad, size, i) => G.dist(quad[i], quad[(i + 1) % 4]) / size[i % 2];

  /** Card point i of a side at t (clockwise, as the profiles). @param {number} i @param {number} t @param {[number, number]} size @returns {Point} */
  function sidePoint(i, t, size) {
    const [w, h] = size;
    return [{ x: t * w, y: 0 }, { x: w, y: t * h }, { x: (1 - t) * w, y: h }, { x: 0, y: (1 - t) * h }][i];
  }

  /** Card point near side i → t along the side and the outward displacement. @param {number} i @param {Point} c @param {[number, number]} size */
  function sideCoords(i, c, size) {
    const [w, h] = size;
    return [{ t: c.x / w, off: -c.y }, { t: c.y / h, off: c.x - w }, { t: 1 - c.x / w, off: c.y - h }, { t: 1 - c.y / h, off: -c.x }][i];
  }

  /**
   * Output pixel → photo point for a card of `size` plus `margin` (port of warp.output_maps): the bend
   * first moves the point within the card, then the inverse homography maps it into the photo.
   * Returns null for a degenerate quad.
   * @param {Point[]} quad TL TR BR BL @param {[number, number]} size @param {number} margin @param {Bend | null} [bend] in `size`
   * @returns {((x: number, y: number) => Point) | null}
   */
  function sourceMapper(quad, size, margin, bend) {
    const H = G.homography(cardRect(size, margin), quad);
    if (!H) return null;
    const [h0, h1, h2, h3, h4, h5, h6, h7, h8] = H;
    const [w, h] = size;
    const b = isActive(bend) ? /** @type {Bend} */ (bend) : null;
    return (x, y) => {
      if (b) {
        const d = bendOffset(b, (x - margin) / w, (y - margin) / h);
        x += d.x; y += d.y;
      }
      const den = h6 * x + h7 * y + h8;
      return { x: (h0 * x + h1 * y + h2) / den, y: (h3 * x + h4 * y + h5) / den };
    };
  }

  /** Card points → photo points, bent (as OutlineModel.to_photo). @param {Point[]} quad @param {[number, number]} size @param {Bend | null} bend @param {Point[]} pts */
  function toPhoto(quad, size, bend, pts) {
    const map = sourceMapper(quad, size, 0, bend);
    return map ? pts.map((p) => map(p.x, p.y)) : [];
  }

  // ==========================================================================
  // Section: fit — bend guides → profiles, arc guides → corner radius
  // ==========================================================================

  /**
   * The bend that bend guides (photo points per side) describe relative to the quad; port of
   * outline.fit_bend. Guides are mapped into card space and each side's profile is fitted to them. A
   * bent neighbour also shifts a guide *along* the side (the Coons blend moves x by the left/right
   * profiles, y by top/bottom), which skews its t: two more rounds remove that shift and fit again.
   * Sides without guides stay straight. Null for a degenerate quad.
   * @param {Point[]} quad @param {[number, number]} size @param {Partial<Record<string, Point[]>>} guides
   * @returns {Bend | null}
   */
  function fitBend(quad, size, guides) {
    const H = toCardH(quad, size);
    if (!H) return null;
    const [w, h] = size;
    /** @type {(Point[] | null)[]} */
    const cards = SIDES.map((s) => { const g = guides[s]; return g && g.length ? g.map((p) => G.applyH(H, p)) : null; });
    let bend = flat(size);
    for (let round = 0; round < 3; round++) {
      const prev = bend;
      bend = {
        size: [w, h],
        profiles: cards.map((pts, i) => {
          if (!pts) return [0];
          const t = [], off = [];
          for (let c of pts) {
            if (round > 0) { // remove the shift along the side from the current estimate
              const d = bendOffset(prev, c.x / w, c.y / h);
              c = i % 2 === 0 ? { x: c.x - d.x, y: c.y } : { x: c.x, y: c.y - d.y };
            }
            const sc = sideCoords(i, c, size);
            t.push(sc.t); off.push(sc.off);
          }
          return fitProfile(t, off);
        }),
      };
    }
    return bend;
  }

  /**
   * Corner radius in card px from arc guides (a point on each rounded corner, photo coordinates);
   * port of outline.arc_radius. The arc touches both sides, so the 45° point lies d = r(1 − 1/√2) from
   * the corner along x and y. Mean over the given corners; null without any.
   * @param {Point[]} quad @param {[number, number]} size @param {Bend} bend @param {Partial<Record<string, Point | null>>} arcs
   */
  function arcRadius(quad, size, bend, arcs) {
    const H = toCardH(quad, size);
    if (!H) return null;
    const [w, h] = size;
    const radii = [];
    CORNERS.forEach((name, k) => {
      const a = arcs[name];
      if (!a) return;
      const bent = G.applyH(H, a);
      // undo the bend: find q with q + offset(q) = bent (fixed-point iteration, the offset varies slowly)
      let q = bent;
      for (let i = 0; i < 6; i++) {
        const d = bendOffset(bend, q.x / w, q.y / h);
        q = { x: bent.x - d.x, y: bent.y - d.y };
      }
      const c = [[0, 0], [w, 0], [w, h], [0, h]][k];
      radii.push((Math.abs(q.x - c[0]) + Math.abs(q.y - c[1])) / 2 / (1 - INV_SQRT2));
    });
    return radii.length ? radii.reduce((a, b) => a + b, 0) / radii.length : null;
  }

  // ==========================================================================
  // Section: outline — the bent, rounded card outline in the photo (for display)
  // ==========================================================================

  /**
   * The outline as photo polylines (as OutlineModel.polygon): `arcs[k]` is corner k's arc (TL TR BR BL),
   * `sides[i]` the side that follows it (top right bottom left), from the end of one arc to the start
   * of the next.
   * @param {Point[]} quad @param {[number, number]} size @param {Bend | null} bend @param {number} radius card px
   * @param {number} [nSide] @param {number} [nArc]
   * @returns {{sides: Point[][], arcs: Point[][]}}
   */
  function outline(quad, size, bend, radius, nSide = 48, nArc = 12) {
    const [w, h] = size, r = Math.max(0, Math.min(radius, w / 2, h / 2));
    const centres = [[r, r], [w - r, r], [w - r, h - r], [r, h - r]];
    const starts = [Math.PI, 1.5 * Math.PI, 0, 0.5 * Math.PI]; // each arc runs a quarter turn clockwise
    /** @param {number} k @param {number} a */
    const on = (k, a) => ({ x: centres[k][0] + r * Math.cos(a), y: centres[k][1] + r * Math.sin(a) });
    const arcs = [], sides = [];
    for (let k = 0; k < 4; k++) {
      const arc = [];
      for (let j = 0; j < nArc; j++) arc.push(on(k, starts[k] + (Math.PI / 2) * j / (nArc - 1)));
      arcs.push(toPhoto(quad, size, bend, arc));
      const a = on(k, starts[k] + Math.PI / 2), b = on((k + 1) % 4, starts[(k + 1) % 4]);
      const side = [];
      for (let j = 0; j < nSide; j++) { const t = j / (nSide - 1); side.push({ x: a.x + t * (b.x - a.x), y: a.y + t * (b.y - a.y) }); }
      sides.push(toPhoto(quad, size, bend, side));
    }
    return { sides, arcs };
  }

  /**
   * The construction of one rounded corner, for display (the picker's quarter pie): the arc's centre,
   * the two tangent points where the arc meets the straight (or bent) sides, two points `ext` card px
   * outside the card on the lines through them, and the arc itself, all in photo coordinates. The
   * tangent on the top or bottom side comes first (`tH`), then the one on the left or right side (`tV`).
   * @param {Point[]} quad @param {[number, number]} size @param {Bend | null} bend
   * @param {number} k corner index (TL TR BR BL) @param {number} r radius in card px @param {number} ext
   * @param {number} [nArc]
   * @returns {{centre: Point, tH: Point, tV: Point, outH: Point, outV: Point, arc: Point[]} | null}
   */
  function cornerConstruction(quad, size, bend, k, r, ext, nArc = 24) {
    const [w, h] = size;
    const c = [[0, 0], [w, 0], [w, h], [0, h]][k], dx = [1, -1, -1, 1][k], dy = [1, 1, -1, -1][k];
    const centre = { x: c[0] + r * dx, y: c[1] + r * dy };
    const tH = { x: centre.x, y: c[1] }, tV = { x: c[0], y: centre.y };
    const arc = [];
    for (let i = 0; i <= nArc; i++) { // a quarter turn from tH (straight out from the centre) to tV
      const a = (Math.PI / 2) * (i / nArc);
      arc.push({ x: centre.x - dx * r * Math.sin(a), y: centre.y - dy * r * Math.cos(a) });
    }
    const pts = toPhoto(quad, size, bend, [centre, tH, tV, { x: tH.x, y: c[1] - ext * dy }, { x: c[0] - ext * dx, y: tV.y }, ...arc]);
    if (!pts.length) return null;
    const [pc, ph, pv, oh, ov, ...pa] = pts;
    return { centre: pc, tH: ph, tV: pv, outH: oh, outV: ov, arc: pa };
  }

  const api = { SIDES, CORNERS, CARD_RATIO, CORNER_RADIUS_RATIO, nativeSize, sideScale, polyval, fitProfile, flat, maxAbs, peak, isActive, bendOffset, scaleBend, cardRect, sidePoint, sideCoords,
    sourceMapper, toPhoto, fitBend, arcRadius, outline, cornerConstruction };
  CS.bend = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(/** @type {any} */ (globalThis).CS ??= {});
