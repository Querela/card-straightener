// @ts-check
/* Rectification of the picked quad into a flat 63:88 card, and downloads.
 * Coordinates follow the pipeline (OpenCV): pixel i has its centre at coordinate i.
 */
(function (CS) {
  'use strict';

  const G = CS.geometry;
  const CARD_RATIO = 63 / 88;
  const CORNER_RADIUS_RATIO = 0.047; // same as src/card_straightener/__init__.py

  /** @typedef {{x: number, y: number}} Point */
  /** @typedef {{data: Uint8ClampedArray, width: number, height: number}} Pixels */

  // ==========================================================================
  // Section: source pixels — RGBA of the loaded image (cached per bitmap)
  // ==========================================================================

  /** @type {WeakMap<object, Pixels>} */
  const sourceCache = new WeakMap();

  /** @param {ImageBitmap | HTMLImageElement | HTMLCanvasElement} img @returns {Pixels} */
  function sourcePixels(img) {
    const hit = sourceCache.get(img);
    if (hit) return hit;
    const w = 'naturalWidth' in img ? img.naturalWidth : img.width;
    const h = 'naturalHeight' in img ? img.naturalHeight : img.height;
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const ctx = /** @type {CanvasRenderingContext2D} */ (c.getContext('2d', { willReadFrequently: true }));
    ctx.drawImage(img, 0, 0);
    const px = ctx.getImageData(0, 0, w, h);
    sourceCache.set(img, px);
    return px;
  }

  // ==========================================================================
  // Section: rectify — inverse mapping with bilinear sampling
  // ==========================================================================

  /** @param {number} width */
  function cardSize(width) {
    return { w: Math.round(width), h: Math.round(width / CARD_RATIO) };
  }

  /**
   * Alpha (0..1) of the rounded card shape at an output pixel centre (anti-aliased).
   * @param {number} x @param {number} y @param {number} m margin @param {number} w @param {number} h @param {number} r radius
   */
  function roundedCoverage(x, y, m, w, h, r) {
    // card area in pixel-centre coordinates: [m - 0.5, m + w - 0.5]
    const x0 = m - 0.5, y0 = m - 0.5, x1 = m + w - 0.5, y1 = m + h - 0.5;
    const cx = Math.min(Math.max(x, x0 + r), x1 - r);
    const cy = Math.min(Math.max(y, y0 + r), y1 - r);
    let d; // signed distance to the outline, negative inside
    if (x >= x0 + r && x <= x1 - r) d = Math.max(y0 - y, y - y1);
    else if (y >= y0 + r && y <= y1 - r) d = Math.max(x0 - x, x - x1);
    else d = Math.hypot(x - cx, y - cy) - r;
    return Math.min(1, Math.max(0, 0.5 - d));
  }

  /**
   * Warp the quad (TL TR BR BL, image coordinates) onto a card of `width` px.
   * Pixels outside the photo are transparent; with `transparent`, so are the margin
   * and the rounded corners.
   * @param {Pixels} src
   * @param {Point[]} quad
   * @param {{width?: number, margin?: number, transparent?: boolean, radiusRatio?: number}} [opts]
   * @returns {ImageData | null}
   */
  function rectify(src, quad, opts = {}) {
    const { w, h } = cardSize(opts.width || 750);
    const m = Math.max(0, Math.round(opts.margin || 0));
    const rect = [{ x: m, y: m }, { x: m + w, y: m }, { x: m + w, y: m + h }, { x: m, y: m + h }];
    const H = G.homography(rect, quad); // output -> source
    if (!H) return null;
    const W = w + 2 * m, Hh = h + 2 * m;
    const out = new ImageData(W, Hh);
    const o = out.data, s = src.data, sw = src.width, sh = src.height;
    const r = (opts.radiusRatio ?? CORNER_RADIUS_RATIO) * w;
    const [h0, h1, h2, h3, h4, h5, h6, h7, h8] = H;
    for (let y = 0; y < Hh; y++) {
      for (let x = 0; x < W; x++) {
        const k = (y * W + x) * 4;
        const den = h6 * x + h7 * y + h8;
        const sx = (h0 * x + h1 * y + h2) / den, sy = (h3 * x + h4 * y + h5) / den;
        if (!(sx >= -0.5 && sy >= -0.5 && sx <= sw - 0.5 && sy <= sh - 0.5)) continue; // outside: transparent
        const xc = Math.min(Math.max(sx, 0), sw - 1), yc = Math.min(Math.max(sy, 0), sh - 1);
        const x0 = Math.floor(xc), y0 = Math.floor(yc);
        const x1 = Math.min(x0 + 1, sw - 1), y1 = Math.min(y0 + 1, sh - 1);
        const fx = xc - x0, fy = yc - y0;
        const i00 = (y0 * sw + x0) * 4, i10 = (y0 * sw + x1) * 4, i01 = (y1 * sw + x0) * 4, i11 = (y1 * sw + x1) * 4;
        for (let c = 0; c < 4; c++) {
          const top = s[i00 + c] + (s[i10 + c] - s[i00 + c]) * fx;
          const bot = s[i01 + c] + (s[i11 + c] - s[i01 + c]) * fx;
          o[k + c] = top + (bot - top) * fy;
        }
        if (opts.transparent) o[k + 3] = o[k + 3] * roundedCoverage(x, y, m, w, h, r);
      }
    }
    return out;
  }

  /** Draw ImageData into a canvas, resizing the canvas to it. @param {HTMLCanvasElement} canvas @param {ImageData} img */
  function putImage(canvas, img) {
    if (canvas.width !== img.width) canvas.width = img.width;
    if (canvas.height !== img.height) canvas.height = img.height;
    /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d')).putImageData(img, 0, 0);
  }

  // ==========================================================================
  // Section: export — PNG and corner JSON downloads
  // ==========================================================================

  /** @param {Blob} blob @param {string} filename */
  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  /** @param {ImageData} img @param {string} filename @returns {Promise<void>} */
  function downloadPNG(img, filename) {
    const c = document.createElement('canvas');
    putImage(c, img);
    return new Promise((resolve, reject) => c.toBlob((b) => {
      if (!b) { reject(new Error('PNG encoding failed')); return; }
      downloadBlob(b, filename); resolve();
    }, 'image/png'));
  }

  /** @param {any} data @param {string} filename */
  function downloadJSON(data, filename) {
    downloadBlob(new Blob([JSON.stringify(data, null, 2) + '\n'], { type: 'application/json' }), filename);
  }

  /**
   * The corner record: quad in the TL TR BR BL convention of data/annotations.jsonl,
   * plus the picks that produced it.
   * @param {any} state @param {any} derived
   */
  function cornerRecord(state, derived) {
    const img = state.image;
    const r2 = (/** @type {number} */ v) => Math.round(v * 100) / 100;
    return {
      name: img.name,
      path: img.path,
      sha256: img.sha256,
      size: [img.width, img.height],
      orientation: img.orientation, // 'pipeline': EXIF applied by load_image; 'browser': by the browser
      quad: derived.quad ? derived.quad.map((/** @type {Point} */ p) => [r2(p.x), r2(p.y)]) : null,
      convex: derived.convex,
      ...CS.picker.picks(state),
      created: new Date().toISOString(),
    };
  }

  /** "image03.avif" -> "image03" @param {string} name */
  function stem(name) {
    const i = name.lastIndexOf('.');
    return i > 0 ? name.slice(0, i) : name;
  }

  CS.warp = { CARD_RATIO, CORNER_RADIUS_RATIO, sourcePixels, cardSize, roundedCoverage, rectify, putImage,
    downloadBlob, downloadPNG, downloadJSON, cornerRecord, stem };
})(/** @type {any} */ (globalThis).CS ??= {});
