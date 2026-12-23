// @ts-check
/* The Edges tab: zoomed tiles of the straightened card at the corners and at ¼, ½ and ¾ of one side,
 * with a grid numbered by the distance from the output outline (+ = outward), like `edge_grid.jpg`
 * from `--debug` (edge_grid_image in src/card_straightener/debug.py). Coordinates are output px at
 * the Output tab's card width, of the same straightened card the Output tab renders (its bend and
 * corner radius), so "top 25% from left: -6 at +20" means the card's edge is 6 px inside the outline
 * there, 20 px right of the tile's centre. The tiles follow the points; a click on a tile shows that
 * spot in the photo.
 */
import { isActive, scaleBend, sourceMapper } from '../lib/bend.js';
import { cardSize, samplePixel } from '../lib/warp.js';
import { derive } from './picker.js';

/** @typedef {{x: number, y: number}} Point */
/** @typedef {{data: Uint8ClampedArray, width: number, height: number}} Pixels */
/**
 * A tile: a square window of the card around a spot on the outline. x, y: the spot in card px;
 * sx, sy: outward direction per axis (0 = along the side); ax0..ax1, ay0..ay1: the window as offsets
 * from the rounded spot; x0, y0: the card pixel of the window's first pixel; n: its size in px.
 * @typedef {{name: string, corner: boolean, x: number, y: number, sx: number, sy: number,
 *   ax0: number, ax1: number, ay0: number, ay1: number, x0: number, y0: number, n: number}} Tile
 */

const SIDES = /** @type {const} */ (['top', 'right', 'bottom', 'left']);
/** The tiles of a side in reading order: its two corners around its ¼, ½ and ¾ points. */
const SIDE_TILES = {
  top: ['TL', 0.25, 0.5, 0.75, 'TR'],
  right: ['TR', 0.25, 0.5, 0.75, 'BR'],
  bottom: ['BL', 0.25, 0.5, 0.75, 'BR'],
  left: ['TL', 0.25, 0.5, 0.75, 'BL'],
};
/** Corner position (in card widths / heights) and outward direction. */
const CORNER_SPOTS = { TL: [0, 0, -1, -1], TR: [1, 0, 1, -1], BR: [1, 1, 1, 1], BL: [0, 1, -1, 1] };
/** Window sizes offered (± px across and along a side); corners reach half of it further into the card. */
const WINDOWS = [20, 30, 40, 60, 80];
const DEFAULT_WINDOW = 40;

// ==========================================================================
// Section: geometry — tiles, labels, grid steps (pure, tested in tests/web/edgegrid.test.js)
// ==========================================================================

/** Round half to even, as Python's round (edge_grid.jpg places its tiles so). @param {number} v */
function roundEven(v) {
  const r = Math.round(v);
  return Math.abs(v - Math.trunc(v)) === 0.5 && r % 2 !== 0 ? r - 1 : r;
}

/**
 * The spot of a tile on the card: a corner name, or a side and a fraction along it (top and bottom
 * from the left, left and right from the top).
 * @param {string} side @param {string | number} item @param {[number, number]} size card w, h
 */
function spot(side, item, size) {
  const [w, h] = size;
  if (typeof item === 'string') {
    const [u, v, sx, sy] = /** @type {Record<string, number[]>} */ (CORNER_SPOTS)[item];
    return { name: item, corner: true, x: u * w, y: v * h, sx, sy };
  }
  const pct = `${Math.round(item * 100)}%`;
  if (side === 'top' || side === 'bottom') {
    return { name: `${side} ${pct} from left`, corner: false, x: item * w, y: side === 'top' ? 0 : h, sx: 0, sy: side === 'top' ? -1 : 1 };
  }
  return { name: `${side} ${pct} from top`, corner: false, x: side === 'left' ? 0 : w, y: item * h, sx: side === 'left' ? -1 : 1, sy: 0 };
}

/**
 * The window of a tile (as edge_grid_image): across a side `half` px out and in; along it ±half;
 * a corner reaches half/2 px further into the card on both axes, to show its arc turn into the sides.
 * @param {{name: string, corner: boolean, x: number, y: number, sx: number, sy: number}} sp
 * @param {number} [half] @returns {Tile}
 */
function tileWindow(sp, half = DEFAULT_WINDOW) {
  const inner = half + (sp.corner ? Math.round(half / 2) : 0), outer = half;
  /** @param {number} sign @returns {[number, number]} offsets (min, max) on one axis */
  const span = (sign) => (sign === 0 ? [-Math.floor((inner + outer) / 2), Math.floor((inner + outer) / 2)]
    : sign < 0 ? [-outer, inner] : [-inner, outer]);
  const [ax0, ax1] = span(sp.sx), [ay0, ay1] = span(sp.sy);
  return { ...sp, ax0, ax1, ay0, ay1, x0: roundEven(sp.x) + ax0, y0: roundEven(sp.y) + ay0, n: ax1 - ax0 };
}

/** The 5 tiles of a side. @param {string} side @param {[number, number]} size @param {number} [half] @returns {Tile[]} */
function sideTiles(side, size, half = DEFAULT_WINDOW) {
  return /** @type {Record<string, (string | number)[]>} */ (SIDE_TILES)[side].map((item) => tileWindow(spot(side, item, size), half));
}

/** A signed offset as the grid labels write it: +10, -6, 0. @param {number} v */
const signed = (v) => (v === 0 ? '0' : `${v > 0 ? '+' : '-'}${Math.abs(v)}`);

/**
 * The readout for pixel (i, j) of a tile, in the words of edge_grid.jpg: a corner gives both sides'
 * distances ("BR: bottom -12, right -2"), a side tile the distance and the position along the side
 * from the tile's centre ("left 25% from top: -6 at +20"). Distances: + = outside the outline.
 * @param {Tile} t @param {number} i @param {number} j
 */
function tileReadout(t, i, j) {
  const kx = t.ax0 + i, ky = t.ay0 + j;
  if (t.corner) return `${t.name}: ${t.sy < 0 ? 'top' : 'bottom'} ${signed(ky * t.sy)}, ${t.sx < 0 ? 'left' : 'right'} ${signed(kx * t.sx)}`;
  return t.sx === 0 ? `${t.name}: ${signed(ky * t.sy)} at ${signed(kx)}` : `${t.name}: ${signed(kx * t.sx)} at ${signed(ky)}`;
}

/**
 * The value written at offset k of an axis: the distance from the outline on an across axis
 * (sign ≠ 0), the offset from the centre along a side. @param {number} k @param {number} sign
 */
const axisValue = (k, sign) => (sign ? k * sign : k);

/**
 * Grid and label steps (card px) for a tile of n px drawn `css` CSS px wide: grid lines at least
 * 5 CSS px apart, labels at least 24 (room for "+30"), labels on grid lines.
 * @param {number} n @param {number} css @returns {{grid: number, label: number}}
 */
function gridSteps(n, css) {
  const per = css / n;
  const grid = [1, 5, 10, 20, 50].find((s) => s * per >= 5) || 100;
  const label = [10, 20, 50, 100].find((s) => s >= grid && s * per >= 24) || 200;
  return { grid, label };
}

/**
 * The output outline (rounded corners) in card px, clockwise from the TL arc, 16 points per arc
 * (as edge_grid_image). @param {[number, number]} size @param {number} radius card px @returns {Point[]}
 */
function cardOutline(size, radius) {
  const [w, h] = size, r = Math.max(0, Math.min(radius, w / 2, h / 2));
  /** @type {Point[]} */
  const pts = [];
  for (const [cx, cy, a0] of [[r, r, 180], [w - r, r, 270], [w - r, h - r, 0], [r, h - r, 90]]) {
    for (let j = 0; j < 16; j++) {
      const a = (a0 + (90 * j) / 15) * Math.PI / 180;
      pts.push({ x: cx + r * Math.cos(a), y: cy + r * Math.sin(a) });
    }
  }
  return pts;
}

/**
 * Card px → photo point for the straightened card of `size` (the bend, fitted at any size, scaled to
 * it), or null for a degenerate quad. @param {Point[]} quad @param {[number, number]} size @param {any} bend
 */
function cardMapper(quad, size, bend) {
  return sourceMapper(quad, size, 0, bend && isActive(bend) ? scaleBend(bend, size) : null);
}

/**
 * The tile's pixels (RGBA, n × n), sampled from the photo like the output; outside the photo
 * transparent. @param {Pixels} src @param {(x: number, y: number) => Point} map @param {Tile} t @returns {Pixels}
 */
function tilePixels(src, map, t) {
  const n = t.n, data = new Uint8ClampedArray(n * n * 4);
  for (let j = 0; j < n; j++) {
    for (let i = 0; i < n; i++) {
      const q = map(t.x0 + i, t.y0 + j);
      samplePixel(src.data, src.width, src.height, q.x, q.y, data, (j * n + i) * 4);
    }
  }
  return { data, width: n, height: n };
}

// ==========================================================================
// Section: edge-grid-panel — the Edges tab (block: edge-grid-panel)
// ==========================================================================

const COLORS = { across: '#ffd54f', along: '#ffffff', outline: '#ff4d4d', zero: '#00e5ff' };
const IDLE = 'Point at a tile for its offsets (C copies). A click keeps them here and shows the spot in the photo.';

/**
 * @param {HTMLElement} root the .edge-grid-panel element
 * @param {any} store
 * @param {{getSource: () => Pixels | null, getSettings: () => {width: number, radiusRatio: number, bend: any},
 *   onLocate: (p: Point) => void, onCopy: (text: string) => void}} env getSettings: the Output tab's card
 *   width, corner radius (share of the width) and bend; onLocate: show a photo point in the viewer;
 *   onCopy: put a readout on the clipboard
 */
function createEdgeGridPanel(root, store, env) {
  const tilesEl = /** @type {HTMLElement} */ (root.querySelector('[data-role="tiles"]'));
  const empty = /** @type {HTMLElement} */ (root.querySelector('[data-role="empty"]'));
  const readout = /** @type {HTMLElement} */ (root.querySelector('[data-role="readout"]'));
  const copyButton = /** @type {HTMLButtonElement} */ (root.querySelector('[data-action="edge-copy"]'));
  const sizeEl = /** @type {HTMLElement} */ (root.querySelector('[data-role="size"]'));
  const windowSelect = /** @type {HTMLSelectElement} */ (root.querySelector('[name="window"]'));
  const figures = /** @type {HTMLElement[]} */ ([...root.querySelectorAll('[data-tile]')]);
  const off = document.createElement('canvas'); // a tile's pixels at 1:1, scaled up from here
  let side = 'top';
  let visible = false;
  /** @type {ReturnType<typeof setTimeout> | null} */
  let timer = null;
  /** @type {Tile[]} */
  let tiles = [];
  /** @type {((x: number, y: number) => Point) | null} */
  let mapper = null;
  let renders = 0;

  function render() {
    timer = null;
    renders++;
    const s = store.getState();
    const d = s.image ? derive(s) : null;
    const src = d && d.quad && d.convex ? env.getSource() : null;
    const ok = !!(d && d.quad && d.convex && src);
    tilesEl.hidden = !ok;
    empty.hidden = ok;
    if (!ok || !d || !d.quad || !src) {
      empty.textContent = !s.image ? 'Open an image to start.' : !d || !d.quad ? 'Place 2 points on every edge to see the edges of the straightened card.' : 'The quad is not convex.';
      sizeEl.textContent = '';
      tiles = []; mapper = null;
      return;
    }
    const o = env.getSettings();
    const { w, h } = cardSize(o.width);
    /** @type {[number, number]} */
    const size = [w, h];
    mapper = cardMapper(d.quad, size, o.bend);
    if (!mapper) return;
    const outline = cardOutline(size, o.radiusRatio * w);
    sizeEl.textContent = `card ${w} × ${h} px`;
    tiles = sideTiles(side, size, Number(windowSelect.value) || DEFAULT_WINDOW);
    tiles.forEach((t, k) => {
      const fig = figures[k];
      /** @type {HTMLElement} */ (fig.querySelector('[data-role="caption"]')).textContent = t.name;
      draw(/** @type {HTMLCanvasElement} */ (fig.querySelector('canvas')), t, tilePixels(src, /** @type {any} */ (mapper), t), outline);
    });
  }

  /** @param {HTMLCanvasElement} canvas @param {Tile} t @param {Pixels} px @param {Point[]} outline */
  function draw(canvas, t, px, outline) {
    const css = canvas.clientWidth || 150, dpr = window.devicePixelRatio || 1;
    const P = Math.round(css * dpr), z = P / t.n;
    canvas.width = P; canvas.height = P;
    const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
    off.width = t.n; off.height = t.n;
    const img = new ImageData(t.n, t.n);
    img.data.set(px.data);
    /** @type {CanvasRenderingContext2D} */ (off.getContext('2d')).putImageData(img, 0, 0);
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, P, P);
    ctx.imageSmoothingEnabled = false; // the pixels stay visible
    ctx.drawImage(off, 0, 0, t.n, t.n, 0, 0, P, P);
    const { grid, label } = gridSteps(t.n, css);
    /** @param {number} k @param {number} a0 screen position of offset k: the middle of its pixel */
    const pos = (k, a0) => (k - a0 + 0.5) * z;
    /** @param {number} v a 1-device-px line on the pixel grid */
    const crisp = (v) => Math.round(v) + 0.5;
    ctx.lineWidth = 1;
    for (const [a0, a1, horizontal] of /** @type {[number, number, boolean][]} */ ([[t.ax0, t.ax1, false], [t.ay0, t.ay1, true]])) {
      for (let k = a0; k <= a1; k++) {
        if (k % grid) continue;
        ctx.strokeStyle = k % label ? 'rgba(255, 255, 255, 0.22)' : 'rgba(255, 255, 255, 0.5)';
        const p = crisp(pos(k, a0));
        ctx.beginPath();
        if (horizontal) { ctx.moveTo(0, p); ctx.lineTo(P, p); } else { ctx.moveTo(p, 0); ctx.lineTo(p, P); }
        ctx.stroke();
      }
    }
    ctx.strokeStyle = COLORS.zero; // offset 0 of the straight sides
    if (t.sx) { const p = crisp(pos(0, t.ax0)); ctx.beginPath(); ctx.moveTo(p, 0); ctx.lineTo(p, P); ctx.stroke(); }
    if (t.sy) { const p = crisp(pos(0, t.ay0)); ctx.beginPath(); ctx.moveTo(0, p); ctx.lineTo(P, p); ctx.stroke(); }
    ctx.strokeStyle = COLORS.outline;
    ctx.lineWidth = 2 * dpr;
    ctx.beginPath();
    outline.forEach((p, k) => { const x = (p.x - t.x0 + 0.5) * z, y = (p.y - t.y0 + 0.5) * z; if (k) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
    ctx.closePath();
    ctx.stroke();
    // labels: across a side the distance from the outline (yellow), along it from the centre (white)
    const fs = 10 * dpr;
    ctx.font = `${fs}px ui-monospace, "DejaVu Sans Mono", monospace`;
    ctx.textBaseline = 'top';
    /** @param {string} text @param {number} x @param {number} y @param {string} color */
    const text = (text, x, y, color) => {
      const tw = ctx.measureText(text).width;
      ctx.fillStyle = 'rgba(16, 17, 20, 0.75)';
      ctx.fillRect(x - 2 * dpr, y - dpr, tw + 4 * dpr, fs + 2 * dpr);
      ctx.fillStyle = color;
      ctx.fillText(text, x, y);
    };
    for (let k = t.ax0; k <= t.ax1; k++) {
      const p = pos(k, t.ax0);
      if (k % label === 0 && p > 8 * dpr && p < P - 12 * dpr) {
        const s = signed(axisValue(k, t.sx));
        text(s, p - ctx.measureText(s).width / 2, 2 * dpr, t.sx ? COLORS.across : COLORS.along);
      }
    }
    for (let k = t.ay0; k <= t.ay1; k++) {
      const p = pos(k, t.ay0);
      if (k % label === 0 && p > 18 * dpr && p < P - 8 * dpr) text(signed(axisValue(k, t.sy)), 3 * dpr, p - fs / 2, t.sy ? COLORS.across : COLORS.along);
    }
  }

  /** The tile and its pixel under a pointer event, or null. @param {PointerEvent | MouseEvent} e */
  function under(e) {
    const canvas = /** @type {HTMLElement} */ (e.target).closest('canvas');
    const fig = canvas && /** @type {HTMLElement | null} */ (canvas.closest('[data-tile]'));
    const t = fig ? tiles[Number(fig.dataset.tile)] : null;
    if (!canvas || !t) return null;
    const r = canvas.getBoundingClientRect();
    const u = (e.clientX - r.left) / r.width * t.n, v = (e.clientY - r.top) / r.height * t.n;
    if (u < 0 || v < 0 || u >= t.n || v >= t.n) return null;
    return { t, u, v };
  }

  // the readout follows the pointer; a click keeps that value (kept), shown again once the pointer
  // leaves the tiles, so it can be selected or copied with the button
  /** @type {string | null} */
  let hovered = null;
  /** @type {string | null} */
  let kept = null;
  function show() {
    readout.textContent = hovered || kept || IDLE;
    readout.classList.toggle('edge-grid-panel__readout--kept', !hovered && !!kept);
    readout.classList.toggle('edge-grid-panel__readout--idle', !hovered && !kept);
    copyButton.disabled = !(hovered || kept);
  }
  tilesEl.addEventListener('pointermove', (e) => {
    const h = under(e);
    hovered = h ? tileReadout(h.t, Math.floor(h.u), Math.floor(h.v)) : null;
    show();
  });
  tilesEl.addEventListener('pointerleave', () => { hovered = null; show(); });
  tilesEl.addEventListener('click', (e) => {
    const h = under(e);
    if (!h) return;
    kept = hovered = tileReadout(h.t, Math.floor(h.u), Math.floor(h.v)); // shown at once, as kept later
    show();
    if (mapper) env.onLocate(mapper(h.t.x0 + h.u - 0.5, h.t.y0 + h.v - 0.5));
  });
  copyButton.addEventListener('click', () => { const t = hovered || kept; if (t) env.onCopy(t); });
  for (const b of /** @type {HTMLElement[]} */ ([...root.querySelectorAll('[data-side]')])) {
    b.addEventListener('click', () => { select(/** @type {string} */ (b.dataset.side)); });
  }
  windowSelect.addEventListener('change', () => render());
  // the tiles are drawn at their CSS size: draw again when the panel's width changes
  let lastWidth = 0;
  new ResizeObserver(() => {
    const wd = tilesEl.clientWidth;
    if (visible && wd && wd !== lastWidth) { lastWidth = wd; schedule(); }
  }).observe(tilesEl);

  /** @param {string} s top, right, bottom or left */
  function select(s) {
    side = s;
    for (const b of /** @type {HTMLElement[]} */ ([...root.querySelectorAll('[data-side]')])) b.setAttribute('aria-pressed', String(b.dataset.side === s));
    hovered = null; kept = null;
    show();
    render();
  }

  /** Draw again shortly after the last change (i.e. once a drag ends), not on every move. */
  function schedule() {
    if (!visible) return;
    if (timer) clearTimeout(timer);
    timer = setTimeout(render, 150);
  }

  show();
  return {
    update: schedule,
    /** @param {boolean} on */
    setVisible(on) { visible = on; if (on) render(); else if (timer) { clearTimeout(timer); timer = null; } },
    select,
    get side() { return side; },
    /** The readout under the pointer (key C copies it), or null when the pointer is not on a tile. */
    get hovered() { return visible ? hovered : null; },
    /** The tiles drawn last, and how often the tab was drawn (for the tests). */
    get tiles() { return tiles; },
    get renders() { return renders; },
  };
}

export {
  SIDES, SIDE_TILES, WINDOWS, DEFAULT_WINDOW, roundEven, spot, tileWindow, sideTiles, signed, tileReadout, axisValue, gridSteps,
  cardOutline, cardMapper, tilePixels, createEdgeGridPanel,
};
