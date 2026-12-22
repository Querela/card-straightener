// @ts-check
/* Print bleed: the card plus generated content beyond the cut line. No DOM; also loaded by node tests.
 *
 * Port of src/card_straightener/bleed.py; keep them in step. tests/web/bleed.test.js checks this
 * file against tests/fixtures/bleed-fixtures.json (written by the Python tests): exact for replicate,
 * mirror, color and smear; inpaint (a port of OpenCV's Telea method) only close.
 *
 * Images are {data: RGBA Uint8ClampedArray, width, height}. Masks are Uint8Array (1 = known).
 * Rounding is floor(x + 0.5) and medians take the lower middle element, as in Python.
 */
(function (CS) {
  'use strict';

  /** @typedef {{data: Uint8ClampedArray | Uint8Array, width: number, height: number}} Pixels */
  /** @typedef {[number, number, number, number]} Pad top right bottom left */
  /**
   * @typedef {object} BleedOptions
   * @property {string} [bleed] 1-4 lengths or a preset (default 1/8in)
   * @property {string} [method] auto | replicate | mirror | color | smear | inpaint
   * @property {string} [color_mode] uniform | sides | along
   * @property {number} [inset] px of the card edge to regenerate
   * @property {number | null} [band] px sampled for colours (default 2 % of the width)
   * @property {string} [corners] auto | alpha | round | none
   * @property {number | null} [dpi] for mm/in/pt (default: the card is 63 mm wide)
   * @property {number} [smear_radius]
   * @property {number} [inpaint_radius]
   */

  const CARD_W_MM = 63;
  const MM_PER_INCH = 25.4;
  const PT_PER_INCH = 72;
  const CORNER_RADIUS_RATIO = 0.047; // same as src/card_straightener/__init__.py
  const METHODS = ['auto', 'replicate', 'mirror', 'color', 'smear', 'inpaint'];
  const COLOR_MODES = ['uniform', 'sides', 'along'];
  const CORNER_MODES = ['auto', 'alpha', 'round', 'none'];
  /** @type {Record<string, string>} */
  const PRESETS = { mpc: '1/8in', '3mm': '3mm' };
  const DEFAULT_BLEED = '1/8in';
  const ALPHA_KNOWN = 250;
  const UNIFORM_TOLERANCE = 24;
  const UNIFORM_SHARE = 0.9;
  /** @type {Required<BleedOptions>} */
  const DEFAULTS = {
    bleed: DEFAULT_BLEED, method: 'auto', color_mode: 'along', inset: 0, band: null, corners: 'auto', dpi: null,
    smear_radius: 2, inpaint_radius: 5,
  };

  const rnd = (/** @type {number} */ x) => Math.min(255, Math.max(0, Math.floor(x + 0.5)));

  // ==========================================================================
  // Section: lengths and units
  // ==========================================================================

  /** Print resolution at which the card is its real 63 mm wide. @param {number} cardWidthPx */
  const cardDpi = (cardWidthPx) => cardWidthPx * MM_PER_INCH / CARD_W_MM;

  const LENGTH = /^([0-9]*\.?[0-9]+)(?:\/([0-9]*\.?[0-9]+))?(px|mm|in|pt|%)?$/;

  /**
   * One length ('3mm', '1/8in', '9pt', '36px', '5%', '12') in px; '%' is of the card width.
   * @param {string} token @param {number} dpi @param {number} cardWidthPx
   */
  function parseLength(token, dpi, cardWidthPx) {
    const m = LENGTH.exec(token.trim().toLowerCase());
    if (!m) throw new Error(`bad length "${token}": use a number with px, mm, in, pt or % (e.g. 3mm, 1/8in)`);
    const value = parseFloat(m[1]) / (m[2] ? parseFloat(m[2]) : 1);
    const unit = m[3] || 'px';
    if (unit === 'px') return value;
    if (unit === '%') return value / 100 * cardWidthPx;
    const inches = unit === 'mm' ? value / MM_PER_INCH : unit === 'in' ? value : value / PT_PER_INCH;
    return inches * dpi;
  }

  /**
   * 1-4 lengths in CSS order, or a preset, as whole px [top, right, bottom, left].
   * @param {string} spec @param {number} dpi @param {number} cardWidthPx @returns {Pad}
   */
  function parseLengths(spec, dpi, cardWidthPx) {
    const s = PRESETS[spec.trim().toLowerCase()] ?? spec;
    const parts = s.trim().split(/[\s,]+/).filter(Boolean);
    if (parts.length < 1 || parts.length > 4) throw new Error(`bad bleed "${spec}": give 1 to 4 lengths (top right bottom left)`);
    const v = parts.map((p) => parseLength(p, dpi, cardWidthPx));
    const all = [
      () => [v[0], v[0], v[0], v[0]], () => [v[0], v[1], v[0], v[1]],
      () => [v[0], v[1], v[2], v[1]], () => v,
    ][v.length - 1]();
    return /** @type {Pad} */ (all.map((x) => Math.floor(x + 0.5)));
  }

  /** The px of a length per side for display, e.g. "38 px" or "38 / 30 px". @param {Pad} pad */
  function formatPad(pad) {
    const [t, r, b, l] = pad;
    if (t === r && r === b && b === l) return `${t} px`;
    if (t === b && r === l) return `${t} / ${r} px`;
    return `${t} / ${r} / ${b} / ${l} px`;
  }

  // ==========================================================================
  // Section: known mask
  // ==========================================================================

  /**
   * Pixels whose whole square lies inside the rounded card outline.
   * @param {number} w @param {number} h @param {number} [radiusRatio] @returns {Uint8Array}
   */
  function roundedKnown(w, h, radiusRatio = CORNER_RADIUS_RATIO) {
    const r = radiusRatio * w;
    const out = new Uint8Array(w * h);
    const dx = new Float64Array(w), dy = new Float64Array(h);
    for (let x = 0; x < w; x++) dx[x] = Math.max(Math.max(r - x, x + 1 - (w - r)), 0);
    for (let y = 0; y < h; y++) dy[y] = Math.max(Math.max(r - y, y + 1 - (h - r)), 0);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) out[y * w + x] = dy[y] ** 2 + dx[x] ** 2 <= r * r ? 1 : 0;
    }
    return out;
  }

  /** Square erosion by n px; outside the image counts as unknown. @param {Uint8Array} mask @param {number} w @param {number} h @param {number} n */
  function erode(mask, w, h, n) {
    if (n <= 0) return mask;
    const tmp = new Uint8Array(w * h), out = new Uint8Array(w * h);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        let v = 1;
        for (let k = x - n; k <= x + n && v; k++) v = k >= 0 && k < w ? mask[y * w + k] : 0;
        tmp[y * w + x] = v;
      }
    }
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        let v = 1;
        for (let k = y - n; k <= y + n && v; k++) v = k >= 0 && k < h ? tmp[k * w + x] : 0;
        out[y * w + x] = v;
      }
    }
    return out;
  }

  /** @param {Pixels} img */
  function hasTransparency(img) {
    for (let i = 3; i < img.data.length; i += 4) if (img.data[i] < ALPHA_KNOWN) return true;
    return false;
  }

  /**
   * Card pixels whose content is kept. `corners`: alpha (opaque pixels), round (standard rounded
   * shape), none (all), auto (alpha if the image has transparency, else round).
   * @param {Pixels} img @param {string} [corners] @param {number} [inset] @returns {Uint8Array}
   */
  function knownMask(img, corners = 'auto', inset = 0) {
    const { width: w, height: h } = img;
    if (!CORNER_MODES.includes(corners)) throw new Error(`corners must be one of ${CORNER_MODES.join(', ')}`);
    if (corners === 'auto') corners = hasTransparency(img) ? 'alpha' : 'round';
    let mask;
    if (corners === 'alpha') {
      mask = new Uint8Array(w * h);
      for (let i = 0; i < w * h; i++) mask[i] = img.data[4 * i + 3] >= ALPHA_KNOWN ? 1 : 0;
    } else if (corners === 'round') mask = roundedKnown(w, h);
    else mask = new Uint8Array(w * h).fill(1);
    return erode(mask, w, h, inset);
  }

  // ==========================================================================
  // Section: fills — RGB planes as Float64-free Uint8Array (3 per pixel)
  // ==========================================================================

  /** RGB of RGBA. @param {Pixels} img */
  function toRGB(img) {
    const n = img.width * img.height, out = new Uint8Array(3 * n);
    for (let i = 0; i < n; i++) {
      out[3 * i] = img.data[4 * i]; out[3 * i + 1] = img.data[4 * i + 1]; out[3 * i + 2] = img.data[4 * i + 2];
    }
    return out;
  }

  /**
   * Fill unknown pixels layer by layer with the mean of the known pixels in their (2r+1)² neighbourhood.
   * @param {Uint8Array} rgb modified in place @param {Uint8Array} known modified in place
   * @param {number} w @param {number} h @param {number} radius
   */
  function peelFill(rgb, known, w, h, radius) {
    /** @type {number[]} */
    let todo = [];
    for (let i = 0; i < w * h; i++) if (!known[i]) todo.push(i);
    const front = [], vals = [];
    while (todo.length) {
      front.length = 0; vals.length = 0;
      /** @type {number[]} */
      const rest = [];
      for (const i of todo) {
        const y = (i / w) | 0, x = i - y * w;
        let n = 0, s0 = 0, s1 = 0, s2 = 0;
        const y0 = Math.max(0, y - radius), y1 = Math.min(h - 1, y + radius);
        const x0 = Math.max(0, x - radius), x1 = Math.min(w - 1, x + radius);
        for (let yy = y0; yy <= y1; yy++) {
          for (let xx = x0; xx <= x1; xx++) {
            const j = yy * w + xx;
            if (known[j]) { n++; s0 += rgb[3 * j]; s1 += rgb[3 * j + 1]; s2 += rgb[3 * j + 2]; }
          }
        }
        if (n) { front.push(i); vals.push(rnd(s0 / n), rnd(s1 / n), rnd(s2 / n)); } else rest.push(i);
      }
      if (!front.length) break;
      for (let k = 0; k < front.length; k++) {
        const i = front[k];
        rgb[3 * i] = vals[3 * k]; rgb[3 * i + 1] = vals[3 * k + 1]; rgb[3 * i + 2] = vals[3 * k + 2];
        known[i] = 1;
      }
      todo = rest;
    }
  }

  /** OpenCV BORDER_REFLECT for any distance. @param {number} i @param {number} n */
  function reflectIndex(i, n) {
    const p = 2 * n;
    i = ((i % p) + p) % p;
    return i < n ? i : p - 1 - i;
  }

  /** @param {Uint8Array} rgb @param {number} w @param {number} h @param {Pad} pad @param {boolean} reflect */
  function padRGB(rgb, w, h, pad, reflect) {
    const [t, r, b, l] = pad;
    const W = w + l + r, H = h + t + b, out = new Uint8Array(3 * W * H);
    const map = (/** @type {number} */ i, /** @type {number} */ n) => (reflect ? reflectIndex(i, n) : Math.min(n - 1, Math.max(0, i)));
    for (let Y = 0; Y < H; Y++) {
      const sy = map(Y - t, h);
      for (let X = 0; X < W; X++) {
        const s = 3 * (sy * w + map(X - l, w)), d = 3 * (Y * W + X);
        out[d] = rgb[s]; out[d + 1] = rgb[s + 1]; out[d + 2] = rgb[s + 2];
      }
    }
    return out;
  }

  /** Per-channel lower median of a list of pixel indices. @param {Uint8Array} rgb @param {number[]} idx */
  function lowerMedian(rgb, idx) {
    const m = (idx.length - 1) >> 1;
    return [0, 1, 2].map((c) => {
      const hist = new Uint32Array(256);
      for (const i of idx) hist[rgb[3 * i + c]]++;
      let acc = 0;
      for (let v = 0; v < 256; v++) { acc += hist[v]; if (acc > m) return v; }
      return 255;
    });
  }

  /**
   * Known pixels within `band` px of each side's first known row/column: [top, right, bottom, left].
   * @param {Uint8Array} known @param {number} w @param {number} h @param {number} band @returns {Uint8Array[]}
   */
  function bandMasks(known, w, h, band) {
    let y0 = h, y1 = -1, x0 = w, x1 = -1;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        if (known[y * w + x]) { y0 = Math.min(y0, y); y1 = Math.max(y1, y); x0 = Math.min(x0, x); x1 = Math.max(x1, x); }
      }
    }
    if (y1 < 0) throw new Error('no card pixels left (inset too large?)');
    const tests = [
      (/** @type {number} */ x, /** @type {number} */ y) => y < y0 + band, (x, y) => x > x1 - band,
      (x, y) => y > y1 - band, (x, y) => x < x0 + band,
    ];
    return tests.map((f) => {
      const m = new Uint8Array(w * h);
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) m[y * w + x] = known[y * w + x] && f(x, y) ? 1 : 0;
      return m;
    });
  }

  /** @param {Uint8Array} m */
  const indicesOf = (m) => { const out = []; for (let i = 0; i < m.length; i++) if (m[i]) out.push(i); return out; };

  /**
   * Per side, the band's median colour at each position along the edge, gaps from the nearest
   * position, smoothed by a moving average over 2*band+1 positions. Float64Array (n*3) per side.
   * @param {Uint8Array} rgb @param {Uint8Array} known @param {number} w @param {number} h @param {number} band
   */
  function alongProfiles(rgb, known, w, h, band) {
    return bandMasks(known, w, h, band).map((m, side) => {
      const horiz = side === 0 || side === 2;
      const n = horiz ? w : h;
      const prof = new Float64Array(3 * n);
      /** @type {number[]} */
      const have = [];
      for (let i = 0; i < n; i++) {
        /** @type {number[]} */
        const idx = [];
        if (horiz) { for (let y = 0; y < h; y++) if (m[y * w + i]) idx.push(y * w + i); } else { for (let x = 0; x < w; x++) if (m[i * w + x]) idx.push(i * w + x); }
        if (idx.length) { const c = lowerMedian(rgb, idx); prof.set(c, 3 * i); have.push(i); }
      }
      if (!have.length) throw new Error('no card pixels in the border band');
      const picked = new Float64Array(3 * n);
      let j = 0; // first have[j] >= pos
      for (let pos = 0; pos < n; pos++) {
        while (j < have.length && have[j] < pos) j++;
        const right = Math.min(j, have.length - 1), left = Math.max(0, Math.min(right - 1, have.length - 1));
        const p = Math.abs(have[left] - pos) <= Math.abs(have[right] - pos) ? have[left] : have[right];
        picked[3 * pos] = prof[3 * p]; picked[3 * pos + 1] = prof[3 * p + 1]; picked[3 * pos + 2] = prof[3 * p + 2];
      }
      const rad = band, len = n + 2 * rad;
      const csum = new Float64Array(3 * (len + 1));
      for (let k = 0; k < len; k++) {
        const src = Math.min(n - 1, Math.max(0, k - rad));
        for (let c = 0; c < 3; c++) csum[3 * (k + 1) + c] = csum[3 * k + c] + picked[3 * src + c];
      }
      const out = new Float64Array(3 * n);
      for (let i = 0; i < n; i++) {
        for (let c = 0; c < 3; c++) out[3 * i + c] = (csum[3 * (i + 2 * rad + 1) + c] - csum[3 * i + c]) / (2 * rad + 1);
      }
      return out;
    });
  }

  /** Plain border on every side (see bleed.py is_uniform). @param {Uint8Array} rgb @param {Uint8Array} known @param {number} w @param {number} h @param {number} band */
  function isUniform(rgb, known, w, h, band) {
    const prof = alongProfiles(rgb, known, w, h, band);
    const masks = bandMasks(known, w, h, band);
    for (let side = 0; side < 4; side++) {
      let n = 0, close = 0;
      for (let i = 0; i < w * h; i++) {
        if (!masks[side][i]) continue;
        const y = (i / w) | 0, x = i - y * w, p = side === 0 || side === 2 ? x : y;
        let d = 0;
        for (let c = 0; c < 3; c++) d = Math.max(d, Math.abs(rgb[3 * i + c] - rnd(prof[side][3 * p + c])));
        n++; if (d <= UNIFORM_TOLERANCE) close++;
      }
      if (close / n < UNIFORM_SHARE) return false;
    }
    return true;
  }

  /** @param {Uint8Array} rgb @param {Uint8Array} known @param {number} w @param {number} h @param {Pad} pad @param {number} band @param {string} mode */
  function colorFill(rgb, known, w, h, pad, band, mode) {
    const [t, r, b, l] = pad;
    const W = w + l + r, H = h + t + b, out = new Uint8Array(3 * W * H);
    /** @type {(side: number, cx: number, cy: number) => ArrayLike<number>} */
    let colorAt;
    if (mode === 'uniform') {
      const all = new Uint8Array(w * h);
      for (const m of bandMasks(known, w, h, band)) for (let i = 0; i < all.length; i++) all[i] |= m[i];
      const c = lowerMedian(rgb, indicesOf(all));
      colorAt = () => c;
    } else if (mode === 'sides') {
      const cols = bandMasks(known, w, h, band).map((m) => lowerMedian(rgb, indicesOf(m)));
      colorAt = (side) => cols[side];
    } else if (mode === 'along') {
      const prof = alongProfiles(rgb, known, w, h, band);
      colorAt = (side, cx, cy) => {
        const p = side === 0 || side === 2 ? cx : cy;
        return [prof[side][3 * p], prof[side][3 * p + 1], prof[side][3 * p + 2]];
      };
    } else throw new Error(`color mode must be one of ${COLOR_MODES.join(', ')}`);
    for (let Y = 0; Y < H; Y++) {
      const y = Y - t, cy = Math.min(h - 1, Math.max(0, y));
      for (let X = 0; X < W; X++) {
        const x = X - l, cx = Math.min(w - 1, Math.max(0, x));
        const d = [y, w - 1 - x, h - 1 - y, x];
        let side = 0;
        for (let s = 1; s < 4; s++) if (d[s] < d[side]) side = s;
        const c = colorAt(side, cx, cy), o = 3 * (Y * W + X);
        out[o] = rnd(c[0]); out[o + 1] = rnd(c[1]); out[o + 2] = rnd(c[2]);
      }
    }
    return out;
  }

  // ==========================================================================
  // Section: inpaint — Telea's fast marching method (after OpenCV's inpaint.cpp)
  // ==========================================================================

  class Heap {
    constructor() { /** @type {number[]} */ this.k = []; /** @type {number[]} */ this.v = []; /** @type {number[]} */ this.o = []; this.n = 0; }
    /** @param {number} key @param {number} val */
    push(key, val) {
      const k = this.k, v = this.v, o = this.o;
      let i = k.length; k.push(key); v.push(val); o.push(this.n++);
      while (i > 0) {
        const p = (i - 1) >> 1;
        if (k[p] < k[i] || (k[p] === k[i] && o[p] < o[i])) break;
        [k[p], k[i]] = [k[i], k[p]]; [v[p], v[i]] = [v[i], v[p]]; [o[p], o[i]] = [o[i], o[p]];
        i = p;
      }
    }
    /** @returns {[number, number] | null} */
    pop() {
      const k = this.k, v = this.v, o = this.o;
      if (!k.length) return null;
      const top = /** @type {[number, number]} */ ([k[0], v[0]]);
      const lk = /** @type {number} */ (k.pop()), lv = /** @type {number} */ (v.pop()), lo = /** @type {number} */ (o.pop());
      if (k.length) {
        k[0] = lk; v[0] = lv; o[0] = lo;
        let i = 0;
        for (;;) {
          const a = 2 * i + 1, b = a + 1;
          let m = i;
          if (a < k.length && (k[a] < k[m] || (k[a] === k[m] && o[a] < o[m]))) m = a;
          if (b < k.length && (k[b] < k[m] || (k[b] === k[m] && o[b] < o[m]))) m = b;
          if (m === i) break;
          [k[m], k[i]] = [k[i], k[m]]; [v[m], v[i]] = [v[i], v[m]]; [o[m], o[i]] = [o[i], o[m]];
          i = m;
        }
      }
      return top;
    }
  }

  const KNOWN = 0, BAND = 1, INSIDE = 2;

  /**
   * Fast marching over the pixels flagged INSIDE, starting from the BAND pixels in the heap.
   * Calls `onSolve(i, t)` for each pixel as it gets its arrival time; stops beyond `limit`.
   * @param {Uint8Array} f @param {Float32Array} T @param {number} w @param {number} h @param {Heap} heap
   * @param {number} limit @param {((i: number) => void) | null} onSolve
   */
  function march(f, T, w, h, heap, limit, onSolve) {
    const flag = (/** @type {number} */ x, /** @type {number} */ y) => (x < 0 || y < 0 || x >= w || y >= h ? INSIDE : f[y * w + x]);
    const time = (/** @type {number} */ x, /** @type {number} */ y) => (x < 0 || y < 0 || x >= w || y >= h ? 1e6 : T[y * w + x]);
    /** @param {number} x1 @param {number} y1 @param {number} x2 @param {number} y2 */
    const solve = (x1, y1, x2, y2) => {
      const a11 = time(x1, y1), a22 = time(x2, y2), m12 = Math.min(a11, a22);
      if (flag(x1, y1) !== INSIDE) {
        if (flag(x2, y2) !== INSIDE) {
          return Math.abs(a11 - a22) >= 1 ? 1 + m12 : (a11 + a22 + Math.sqrt(2 - (a11 - a22) ** 2)) * 0.5;
        }
        return 1 + a11;
      }
      return flag(x2, y2) !== INSIDE ? 1 + a22 : 1 + m12;
    };
    for (let e = heap.pop(); e; e = heap.pop()) {
      const [, p] = e;
      f[p] = KNOWN;
      const py = (p / w) | 0, px = p - py * w;
      for (const [x, y] of [[px, py - 1], [px - 1, py], [px, py + 1], [px + 1, py]]) {
        if (x < 0 || y < 0 || x >= w || y >= h || f[y * w + x] !== INSIDE) continue;
        const t = Math.fround(Math.min(solve(x, y - 1, x - 1, y), solve(x, y + 1, x - 1, y), solve(x, y - 1, x + 1, y), solve(x, y + 1, x + 1, y)));
        const i = y * w + x;
        T[i] = t;
        if (onSolve) onSolve(i);
        f[i] = BAND;
        if (t <= limit) heap.push(t, i);
      }
    }
  }

  /**
   * Fill the unknown pixels of `rgb` with Telea's method (radius `range`).
   * @param {Uint8Array} rgb in place @param {Uint8Array} known @param {number} w @param {number} h @param {number} range
   */
  function inpaintTelea(rgb, known, w, h, range) {
    const n = w * h;
    const isBand = (/** @type {number} */ i) => {
      if (!known[i]) return false;
      const y = (i / w) | 0, x = i - y * w;
      return (x > 0 && !known[i - 1]) || (x < w - 1 && !known[i + 1]) || (y > 0 && !known[i - w]) || (y < h - 1 && !known[i + w]);
    };
    // 1. distance into the known area (negative), for the level-set weights near the boundary
    const T = new Float32Array(n), f = new Uint8Array(n);
    let heap = new Heap();
    for (let i = 0; i < n; i++) {
      if (!known[i]) { f[i] = KNOWN; T[i] = 0; } else if (isBand(i)) { f[i] = BAND; T[i] = 0; heap.push(0, i); } else { f[i] = INSIDE; T[i] = 1e6; }
    }
    march(f, T, w, h, heap, 2 * range + 1, null);
    for (let i = 0; i < n; i++) T[i] = known[i] ? (T[i] >= 1e6 ? -1e6 : -T[i]) : 1e6;
    // 2. march into the unknown area, colouring each pixel as it is reached
    heap = new Heap();
    for (let i = 0; i < n; i++) {
      if (!known[i]) f[i] = INSIDE;
      else if (isBand(i)) { f[i] = BAND; T[i] = 0; heap.push(0, i); } else f[i] = KNOWN;
    }
    const flag = (/** @type {number} */ x, /** @type {number} */ y) => (x < 0 || y < 0 || x >= w || y >= h ? INSIDE : f[y * w + x]);
    const r2 = range * range;
    const color = (/** @type {number} */ i) => {
      const y = (i / w) | 0, x = i - y * w;
      const t0 = T[i];
      const tx = (/** @type {number} */ xx) => T[y * w + xx], ty = (/** @type {number} */ yy) => T[yy * w + x];
      let gx = 0, gy = 0;
      if (flag(x + 1, y) !== INSIDE) gx = flag(x - 1, y) !== INSIDE ? (tx(x + 1) - tx(x - 1)) * 0.5 : tx(x + 1) - t0;
      else if (flag(x - 1, y) !== INSIDE) gx = t0 - tx(x - 1);
      if (flag(x, y + 1) !== INSIDE) gy = flag(x, y - 1) !== INSIDE ? (ty(y + 1) - ty(y - 1)) * 0.5 : ty(y + 1) - t0;
      else if (flag(x, y - 1) !== INSIDE) gy = t0 - ty(y - 1);
      const Ia = [0, 0, 0], Jx = [0, 0, 0], Jy = [0, 0, 0];
      let s = 1e-20;
      const y0 = Math.max(0, y - range), y1 = Math.min(h - 1, y + range);
      const x0 = Math.max(0, x - range), x1 = Math.min(w - 1, x + range);
      for (let k = y0; k <= y1; k++) {
        for (let l = x0; l <= x1; l++) {
          const j = k * w + l;
          if (f[j] === INSIDE) continue;
          const ry = y - k, rx = x - l, len2 = rx * rx + ry * ry;
          if (len2 > r2 || len2 === 0) continue;
          const dst = 1 / (len2 * Math.sqrt(len2));
          const lev = 1 / (1 + Math.abs(T[j] - t0));
          let dir = rx * gx + ry * gy;
          if (Math.abs(dir) <= 0.01) dir = 1e-6;
          const wgt = Math.abs(dst * lev * dir);
          // neighbours usable for the image gradient (OpenCV's factor 2 on central differences kept)
          const right = l + 1 < w && f[j + 1] !== INSIDE, left = l > 0 && f[j - 1] !== INSIDE;
          const down = k + 1 < h && f[j + w] !== INSIDE, up = k > 0 && f[j - w] !== INSIDE;
          for (let c = 0; c < 3; c++) {
            const q = 3 * j + c, v = rgb[q];
            const ix = right ? (left ? (rgb[q + 3] - rgb[q - 3]) * 2 : rgb[q + 3] - v) : left ? v - rgb[q - 3] : 0;
            const iy = down ? (up ? (rgb[q + 3 * w] - rgb[q - 3 * w]) * 2 : rgb[q + 3 * w] - v) : up ? v - rgb[q - 3 * w] : 0;
            Ia[c] += wgt * v; Jx[c] -= wgt * ix * rx; Jy[c] -= wgt * iy * ry;
          }
          s += wgt;
        }
      }
      for (let c = 0; c < 3; c++) {
        rgb[3 * i + c] = rnd(Ia[c] / s + (Jx[c] + Jy[c]) / (Math.sqrt(Jx[c] * Jx[c] + Jy[c] * Jy[c]) + 1e-20));
      }
    };
    march(f, T, w, h, heap, Infinity, color);
  }

  // ==========================================================================
  // Section: addBleed
  // ==========================================================================

  /** @param {number} w */
  const defaultBand = (w) => Math.max(2, Math.floor(0.02 * w + 0.5));

  /**
   * The card plus generated bleed, opaque RGBA with squared corners.
   * @param {Pixels} img RGBA @param {BleedOptions} [options]
   * @returns {{image: ImageData | Pixels, pad: Pad, dpi: number, method: string, known: Uint8Array}}
   */
  function addBleed(img, options = {}) {
    const o = { ...DEFAULTS, ...options };
    const { width: w, height: h } = img;
    if (!METHODS.includes(o.method)) throw new Error(`method must be one of ${METHODS.join(', ')}`);
    const dpi = o.dpi || cardDpi(w);
    const pad = parseLengths(o.bleed, dpi, w);
    if (Math.min(...pad) < 0 || Math.max(...pad) >= Math.min(w, h)) throw new Error(`bleed ${pad.join(' ')} px must be between 0 and the card size`);
    const [t, r, b, l] = pad;
    const W = w + l + r, H = h + t + b;
    const known = knownMask(img, o.corners, o.inset);
    const band = o.band || defaultBand(w);
    const rgb = toRGB(img);
    let method = o.method;
    if (method === 'auto') method = isUniform(rgb, known, w, h, band) ? 'color' : 'mirror';

    const canvasKnown = new Uint8Array(W * H);
    for (let y = 0; y < h; y++) canvasKnown.set(known.subarray(y * w, (y + 1) * w), (y + t) * W + l);
    let out;
    if (method === 'replicate' || method === 'mirror') {
      const sq = rgb.slice();
      peelFill(sq, known.slice(), w, h, 1);
      out = padRGB(sq, w, h, pad, method === 'mirror');
    } else if (method === 'color') {
      out = colorFill(rgb, known, w, h, pad, band, o.color_mode);
    } else {
      out = new Uint8Array(3 * W * H);
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          const s = y * w + x, d = (y + t) * W + x + l;
          if (known[s]) { out[3 * d] = rgb[3 * s]; out[3 * d + 1] = rgb[3 * s + 1]; out[3 * d + 2] = rgb[3 * s + 2]; }
        }
      }
      if (method === 'smear') peelFill(out, canvasKnown.slice(), W, H, o.smear_radius);
      else inpaintTelea(out, canvasKnown, W, H, o.inpaint_radius);
    }
    const data = new Uint8ClampedArray(4 * W * H);
    for (let Y = 0; Y < H; Y++) {
      for (let X = 0; X < W; X++) {
        const d = Y * W + X;
        let s = 3 * d, src = out;
        if (canvasKnown[d]) { src = rgb; s = 3 * ((Y - t) * w + X - l); }
        data[4 * d] = src[s]; data[4 * d + 1] = src[s + 1]; data[4 * d + 2] = src[s + 2]; data[4 * d + 3] = 255;
      }
    }
    const image = typeof ImageData !== 'undefined' ? new ImageData(data, W, H) : { data, width: W, height: H };
    return { image, pad, dpi, method, known: canvasKnown };
  }

  const api = {
    CARD_W_MM, MM_PER_INCH, METHODS, COLOR_MODES, CORNER_MODES, PRESETS, DEFAULT_BLEED, DEFAULTS,
    cardDpi, parseLength, parseLengths, formatPad, roundedKnown, erode, knownMask, reflectIndex, defaultBand, addBleed,
  };
  CS.bleed = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(/** @type {any} */ (globalThis).CS ??= {});
