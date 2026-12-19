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

  const CARD_WIDTH_MM = 63;
  const MM_PER_INCH = 25.4;

  /** Card width in px for a print resolution. @param {number} dpi */
  const dpiWidth = (dpi) => Math.round(dpi * CARD_WIDTH_MM / MM_PER_INCH);
  /** Print resolution of a card width in px. @param {number} width */
  const widthDpi = (width) => width * MM_PER_INCH / CARD_WIDTH_MM;

  /**
   * The card's own resolution in the photo, as a card width in px: the mean length of the top
   * and bottom side, or of the left and right side scaled by 63:88, whichever is larger.
   * Rectifying to this width neither throws away nor invents detail (on average).
   * @param {Point[]} quad TL TR BR BL
   */
  function nativeWidth(quad) {
    const d = (/** @type {Point} */ a, /** @type {Point} */ b) => Math.hypot(a.x - b.x, a.y - b.y);
    const across = (d(quad[0], quad[1]) + d(quad[3], quad[2])) / 2;
    const down = (d(quad[0], quad[3]) + d(quad[1], quad[2])) / 2;
    return Math.round(Math.max(across, down * CARD_RATIO));
  }

  /** @param {number} width */
  function cardSize(width) {
    return { w: Math.round(width), h: Math.round(width / CARD_RATIO) };
  }

  /**
   * Margin in px around the card: positive adds the photo's surroundings, negative crops into
   * the card (at most to a 2 px strip).
   * @param {number} margin @param {number} w card width @param {number} h card height
   */
  function clampMargin(margin, w, h) {
    return Math.max(-(Math.floor(Math.min(w, h) / 2) - 1), Math.round(margin));
  }

  /** Output size for a card width and margin. @param {number} width @param {number} margin */
  function outputSize(width, margin) {
    const { w, h } = cardSize(width);
    const m = clampMargin(margin, w, h);
    return { width: w + 2 * m, height: h + 2 * m, margin: m };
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
   * Warp the quad (TL TR BR BL, image coordinates) onto a card of `width` px (height from 63:88),
   * plus `margin` px on every side (negative: crop into the card).
   * Pixels outside the photo are transparent; with `transparent`, so are the margin
   * and the rounded corners. With `bend` (any card size, see web/bend.js) the bent sides are
   * straightened: each output pixel is first moved by the bend, then mapped into the photo
   * (as warp.output_maps in the pipeline).
   * @param {Pixels} src
   * @param {Point[]} quad
   * @param {{width?: number, margin?: number, transparent?: boolean, radiusRatio?: number, bend?: any}} [opts]
   * @returns {ImageData | null}
   */
  function rectify(src, quad, opts = {}) {
    const B = CS.bend;
    const { w, h } = cardSize(opts.width || 750);
    const m = clampMargin(opts.margin || 0, w, h);
    const bend = opts.bend && B.isActive(opts.bend) ? B.scaleBend(opts.bend, [w, h]) : null;
    const map = B.sourceMapper(quad, [w, h], m, bend); // output -> source
    if (!map) return null;
    const W = w + 2 * m, Hh = h + 2 * m;
    const out = new ImageData(W, Hh);
    const o = out.data, s = src.data, sw = src.width, sh = src.height;
    const r = (opts.radiusRatio ?? CORNER_RADIUS_RATIO) * w;
    for (let y = 0; y < Hh; y++) {
      for (let x = 0; x < W; x++) {
        const k = (y * W + x) * 4;
        const q = map(x, y);
        const sx = q.x, sy = q.y;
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

  /** @param {ImageData} img @param {string} filename @param {number} [dpi] recorded in the file @returns {Promise<void>} */
  function downloadPNG(img, filename, dpi) {
    const c = document.createElement('canvas');
    putImage(c, img);
    return new Promise((resolve, reject) => c.toBlob((b) => {
      if (!b) { reject(new Error('PNG encoding failed')); return; }
      (dpi ? withDpi(b, dpi) : Promise.resolve(b)).then((out) => { downloadBlob(out, filename); resolve(); }, reject);
    }, 'image/png'));
  }

  /** @type {Uint32Array | null} */
  let crcTable = null;
  /** CRC-32 as used by PNG chunks. @param {Uint8Array} bytes */
  function crc32(bytes) {
    if (!crcTable) {
      crcTable = new Uint32Array(256);
      for (let n = 0; n < 256; n++) {
        let c = n;
        for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
        crcTable[n] = c >>> 0;
      }
    }
    let c = 0xffffffff;
    for (const b of bytes) c = crcTable[(c ^ b) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  }

  /**
   * Record the print resolution in a PNG (a pHYs chunk right after IHDR), so the card prints
   * at its real size. @param {Blob} png @param {number} dpi @returns {Promise<Blob>}
   */
  async function withDpi(png, dpi) {
    const src = new Uint8Array(await png.arrayBuffer());
    const ihdrEnd = 8 + 4 + 4 + 13 + 4; // signature, IHDR length, type, data, CRC
    const chunk = new Uint8Array(4 + 4 + 9 + 4);
    const view = new DataView(chunk.buffer);
    const ppm = Math.round(dpi / 0.0254); // pixels per metre
    view.setUint32(0, 9);
    chunk.set([0x70, 0x48, 0x59, 0x73], 4); // "pHYs"
    view.setUint32(8, ppm);
    view.setUint32(12, ppm);
    chunk[16] = 1; // unit: metre
    view.setUint32(17, crc32(chunk.subarray(4, 17)));
    return new Blob([src.subarray(0, ihdrEnd), chunk, src.subarray(ihdrEnd)], { type: 'image/png' });
  }

  /** @param {any} data @param {string} filename */
  function downloadJSON(data, filename) {
    downloadBlob(new Blob([JSON.stringify(data, null, 2) + '\n'], { type: 'application/json' }), filename);
  }

  /**
   * The curved edges of the picks, for the corner record and the bridge save: `bend` in the form of
   * warp.Bend.to_json ({size, profiles}; Bend.from_json rescales it to any card size) when an edge is
   * bent, and `radius_ratio` (corner radius over the card width) when there are arc guides.
   * @param {any} state @returns {{bend?: {size: number[], profiles: number[][]}, radius_ratio?: number}}
   */
  function bendRecord(state) {
    const b = CS.picker.deriveBend(state);
    if (!b) return {};
    const sig = (/** @type {number} */ v) => Number(v.toPrecision(6));
    return {
      ...(b.active ? { bend: { size: [...b.size], profiles: b.bend.profiles.map((c) => c.map(sig)) } } : {}),
      ...(b.radiusRatio !== null ? { radius_ratio: Number(b.radiusRatio.toFixed(5)) } : {}),
    };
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
      ...bendRecord(state),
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

  CS.warp = { CARD_RATIO, CORNER_RADIUS_RATIO, sourcePixels, dpiWidth, widthDpi, nativeWidth, withDpi, cardSize, clampMargin, outputSize, roundedCoverage, rectify, putImage,
    downloadBlob, downloadPNG, downloadJSON, bendRecord, cornerRecord, stem };
})(/** @type {any} */ (globalThis).CS ??= {});
