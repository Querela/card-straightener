// @ts-check
/* Measuring on a canvas: the grid, the points with their lines and numbers, and the crosshair; and for the apps
 * with a flat card on ../ui/stage.js all of the measuring tools (`createMeasuring`). The picker connects the
 * same parts to its own store and canvas.
 * Image coordinates follow the pipeline (OpenCV): pixel i has its centre at coordinate i.
 */
import { CARD_W_MM } from '../lib/bleed.js';
import { clipSegment, gridSteps, pathLength, polygonArea } from '../lib/geometry.js';
import {
  areaText, constrained, GRID_MODES, isLive, lengthText, measureHints, measurementJSON, measurementText, offsetMark, scaledBy, withMode, withoutLast, withoutPoints, withPoint,
} from '../lib/measure.js';
import { anyPopupOpen, createLoupe, createMeasurePanel } from './components.js';
import { menuIcon } from './icons.js';

/** @typedef {{x: number, y: number}} Point */
/** @typedef {{scale: number, tx: number, ty: number}} View  screen = image * scale + t (CSS px) */

/** @param {View} v @param {Point} p @returns {Point} */
const toScreen = (v, p) => ({ x: p.x * v.scale + v.tx, y: p.y * v.scale + v.ty });
/** @param {View} v @param {Point} s @returns {Point} */
const toImage = (v, s) => ({ x: (s.x - v.tx) / v.scale, y: (s.y - v.ty) / v.scale });

/** Text with the dark outline used for all canvas labels. @param {CanvasRenderingContext2D} ctx */
function outlinedText(ctx, /** @type {string} */ text, /** @type {number} */ x, /** @type {number} */ y, /** @type {string} */ color) {
  ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(0,0,0,0.8)'; ctx.strokeText(text, x, y);
  ctx.fillStyle = color; ctx.fillText(text, x, y);
}

/**
 * The text of a line, beside the part of it that is seen: zoomed in, its middle can be far outside.
 * @param {CanvasRenderingContext2D} ctx with the font and textAlign @param {string} text
 * @param {Point} a @param {Point} b the ends on the screen @param {{w: number, h: number}} box
 * @param {string} color @param {{t?: number, dx?: number, dy?: number}} [place] t: where along the seen part, 0 to 1; dx, dy: from there
 */
function lineText(ctx, text, a, b, box, color, { t = 0.5, dx = 0, dy = 0 } = {}) {
  const seen = clipSegment(a, b, { x0: 0, y0: 0, x1: box.w, y1: box.h });
  if (!seen) return;
  const [p, q] = seen, width = ctx.measureText(text).width, left = ctx.textAlign === 'center' ? width / 2 : 0;
  // the text itself also stays inside, 4 px from the border
  const x = Math.max(left + 4, Math.min(box.w - (width - left) - 4, p.x + t * (q.x - p.x) + dx));
  const y = Math.max(10, Math.min(box.h - 10, p.y + t * (q.y - p.y) + dy));
  outlinedText(ctx, text, x, y, color);
}

/**
 * The view with its offset on whole device pixels. Pointer positions are fractional (125 % gives
 * steps of 0.8 CSS px, and Chrome reports sub-pixel positions), so a pan leaves the offset anywhere;
 * then each grid line rounds to the device grid at its own moment and the lines wobble against
 * each other. With the offset snapped, a pan moves the photo and every line by the same whole
 * number of device pixels. Drawing only: hit tests keep the exact view (at most half a device
 * pixel apart).
 * @param {View} v @param {number} dpr devicePixelRatio @returns {View}
 */
function snapView(v, dpr) {
  return { scale: v.scale, tx: Math.round(v.tx * dpr) / dpr, ty: Math.round(v.ty * dpr) / dpr };
}

/**
 * A crisp grid line: width in whole device pixels (about 1 CSS px) and its position snapped to the
 * device-pixel grid, not the CSS one (with a fractional display scale, 125 % or 150 %, CSS pixels
 * do not fall on device pixels). Together with snapView, a pan moves all lines alike.
 * @param {number} pos position in CSS px @param {number} dpr devicePixelRatio
 * @returns {{at: number, width: number}} position and line width in CSS px
 */
function crispLine(pos, dpr) {
  const w = Math.max(1, Math.round(dpr)); // device px
  const off = w % 2 ? 0.5 : 0; // odd widths sit on pixel centres, even ones on pixel edges
  return { at: (Math.round(pos * dpr - off) + off) / dpr, width: w / dpr };
}

/**
 * Measuring grid along the photo axes, over the image only. Lines run through pixel centres
 * (integer coordinates, the picker's and the pipeline's convention); major lines are numbered
 * along the top and left edges of the canvas.
 * @param {CanvasRenderingContext2D} ctx @param {View} v @param {{w: number, h: number, dpr: number}} box
 * @param {[number, number, number, number]} area x0, y0, x1, y1 where it is drawn, in image px @param {string} mode see GRID_MODES
 */
function drawGrid(ctx, v, box, area, mode) {
  const st = gridSteps(v.scale, mode === 'auto' || mode === 'fine' ? mode : Number(mode));
  if (!st.visible) return;
  const a = toImage(v, { x: 0, y: 0 }), b = toImage(v, { x: box.w, y: box.h });
  const x0 = Math.max(area[0], a.x), x1 = Math.min(area[2], b.x), y0 = Math.max(area[1], a.y), y1 = Math.min(area[3], b.y);
  if (x0 >= x1 || y0 >= y1) return;
  const sx0 = toScreen(v, { x: x0, y: y0 }), sx1 = toScreen(v, { x: x1, y: y1 });
  ctx.save();
  ctx.lineWidth = crispLine(0, box.dpr).width;
  for (const major of [false, true]) {
    ctx.beginPath();
    for (let x = Math.ceil(x0 / st.minor) * st.minor; x <= x1; x += st.minor) {
      if ((Math.abs(x % st.major) < 1e-6) !== major) continue;
      const sx = crispLine(x * v.scale + v.tx, box.dpr).at;
      ctx.moveTo(sx, sx0.y); ctx.lineTo(sx, sx1.y);
    }
    for (let y = Math.ceil(y0 / st.minor) * st.minor; y <= y1; y += st.minor) {
      if ((Math.abs(y % st.major) < 1e-6) !== major) continue;
      const sy = crispLine(y * v.scale + v.ty, box.dpr).at;
      ctx.moveTo(sx0.x, sy); ctx.lineTo(sx1.x, sy);
    }
    ctx.strokeStyle = major ? 'rgba(255,255,255,0.5)' : 'rgba(255,255,255,0.22)';
    ctx.stroke();
  }
  // numbers of the major lines along the top and the left edge of the visible image
  ctx.font = '10px system-ui, sans-serif';
  ctx.textBaseline = 'top';
  ctx.textAlign = 'center';
  for (let x = Math.ceil(x0 / st.major) * st.major; x <= x1; x += st.major) {
    outlinedText(ctx, String(x), x * v.scale + v.tx, Math.max(sx0.y, 0) + 3, '#ffe066');
  }
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  for (let y = Math.ceil(y0 / st.major) * st.major; y <= y1; y += st.major) {
    outlinedText(ctx, String(y), Math.max(sx0.x, 0) + 3, y * v.scale + v.ty, '#ffe066');
  }
  ctx.restore();
}

/**
 * Measure overlay, by mode. Point: a crosshair with its offset to the outline. Distance: A and B
 * with the line between them, its length and each point's offset; while only A is set, a live
 * line to the pointer. Polygon: the closed shape (light fill), points numbered 1…n, perimeter and
 * area at the centroid; while measuring, live lines from the last point to the pointer and back to
 * the first.
 * @param {CanvasRenderingContext2D} ctx @param {View} v @param {{w: number, h: number}} box @param {import('../lib/measure.js').Measurement} m
 * @param {import('../lib/measure.js').Reference} ref @param {Point | null} pointer
 */
function drawMeasure(ctx, v, box, m, ref, pointer) {
  if (!m.points.length) return;
  const pts = m.points;
  const live = isLive(m) ? pointer : null;
  const yellow = '#ffe066';
  ctx.save();
  ctx.font = '11px system-ui, sans-serif';
  ctx.textBaseline = 'middle';
  /** @param {Point[]} path screen points @param {boolean} dashed @param {boolean} closed */
  const stroke = (path, dashed, closed = false) => {
    ctx.beginPath();
    path.forEach((q, i) => (i ? ctx.lineTo(q.x, q.y) : ctx.moveTo(q.x, q.y)));
    if (closed) ctx.closePath();
    ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(0,0,0,0.6)'; ctx.stroke();
    ctx.lineWidth = 1.5; ctx.strokeStyle = yellow; ctx.setLineDash(dashed ? [5, 4] : []); ctx.stroke(); ctx.setLineDash([]);
  };
  /** @param {Point} q screen point */
  const cross = (q) => {
    ctx.beginPath();
    ctx.moveTo(q.x - 7, q.y); ctx.lineTo(q.x + 7, q.y); ctx.moveTo(q.x, q.y - 7); ctx.lineTo(q.x, q.y + 7);
    ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(0,0,0,0.7)'; ctx.stroke();
    ctx.lineWidth = 1.5; ctx.strokeStyle = yellow; ctx.stroke();
  };
  const S = pts.map((p) => toScreen(v, p));

  if (m.mode === 'polygon') {
    if (pts.length > 2) {
      ctx.beginPath();
      S.forEach((q, i) => (i ? ctx.lineTo(q.x, q.y) : ctx.moveTo(q.x, q.y)));
      ctx.closePath();
      ctx.fillStyle = 'rgba(255,224,102,0.12)';
      ctx.fill();
    }
    if (pts.length > 1) stroke(S, false, pts.length > 2 && !live);
    if (live) {
      const L = toScreen(v, live);
      stroke([S[S.length - 1], L], true);
      if (pts.length > 1) stroke([L, S[0]], true);
    }
    ctx.textAlign = 'left';
    S.forEach((q, i) => { cross(q); outlinedText(ctx, String(i + 1), q.x + 9, q.y + 10, yellow); });
    if (pts.length > 2) {
      const c = S.reduce((acc, q) => ({ x: acc.x + q.x / S.length, y: acc.y + q.y / S.length }), { x: 0, y: 0 });
      ctx.textAlign = 'center';
      outlinedText(ctx, areaText(polygonArea(pts), ref), c.x, c.y - 7, yellow);
      outlinedText(ctx, `perimeter ${lengthText(pathLength(pts, true), ref)}`, c.x, c.y + 7, yellow);
    }
    ctx.restore();
    return;
  }

  const a = pts[0], b = m.mode === 'distance' ? pts[1] || null : null;
  const end = b || live;
  if (end) {
    const A = S[0], B = toScreen(v, end);
    stroke([A, B], !b);
    const dx = end.x - a.x, dy = end.y - a.y;
    ctx.textAlign = 'center';
    lineText(ctx, lengthText(Math.hypot(dx, dy), ref), A, B, box, yellow, { dy: -12 });
  }
  ctx.textAlign = 'left';
  const named = /** @type {[Point | null, string][]} */ (m.mode === 'point' ? [[a, '']] : [[a, 'A'], [b, 'B']]);
  for (const [p, name] of named) {
    if (!p) continue;
    const q = toScreen(v, p);
    cross(q);
    const label = m.mode === 'point' ? `(${p.x.toFixed(1)}, ${p.y.toFixed(1)})${offsetMark(ref, p)}` : `${name}${offsetMark(ref, p)}`;
    outlinedText(ctx, label, q.x + 9, q.y + 10, yellow);
  }
  ctx.restore();
}

/**
 * Measure mode: dashed lines through the pointer, horizontal and vertical, across the whole view,
 * to line up the next point with landmarks of the photo (or the edges beyond it).
 * @param {CanvasRenderingContext2D} ctx @param {View} v @param {{w: number, h: number}} box @param {Point} p image point
 */
function drawCrossGuides(ctx, v, box, p) {
  const q = toScreen(v, p);
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(0, q.y); ctx.lineTo(box.w, q.y);
  ctx.moveTo(q.x, 0); ctx.lineTo(q.x, box.h);
  ctx.lineWidth = 2.5; ctx.strokeStyle = 'rgba(0,0,0,0.45)'; ctx.stroke();
  ctx.lineWidth = 1; ctx.strokeStyle = 'rgba(255,224,102,0.9)'; ctx.setLineDash([6, 4]); ctx.stroke();
  ctx.restore();
}

// ==========================================================================
// Section: measuring — the tools for a flat card: panel, ruler button, clicks, keys, magnifier
// ==========================================================================

/** The keys, for the key hints of a page; `onKey` handles them. @type {import('../lib/keyhints.js').ButtonKey[]} */
const MEASURE_KEYS = [
  { button: '[data-action="measure-panel-toggle"][aria-pressed="false"]', key: 'G M' }, // while the panel with both buttons is hidden
  { button: '[data-combo="grid"]', key: 'G' },
  { button: '.measure-panel [data-combo="measure"]', key: 'M' },
  { button: '[data-action="hover-loupe"]', key: 'Z' },
  { button: '[data-action="cross-guides"]', key: 'X' },
  { button: '[data-combo="copy"]', key: 'C' },
];

/** @typedef {import('./stage.js').View} StageView */
/** @typedef {{view: View, area: [number, number, number, number]}} Sheet the card on the stage: where its px are, and which of them are seen, for the grid */
/** @typedef {{name: string, width: number, offset: (p: Point) => import('../lib/measure.js').Offset}} Subject what is measured: a card, `width` px wide */

/** Where the px of a card are, from the place of its top left corner on the stage. @param {number} x @param {number} y @param {number} scale @returns {View} */
const cardView = (x, y, scale) => ({ scale, tx: x + scale / 2, ty: y + scale / 2 });

/**
 * @param {HTMLElement} root the empty .measure-panel, a child of the .viewer @param {HTMLButtonElement} button the ruler in the toolbar
 * @param {object} opts
 * @param {() => boolean} opts.ready there is a picture to measure on
 * @param {() => Subject | null} opts.subject null: not at the moment
 * @param {(view: StageView) => Sheet[]} opts.sheets the card on the stage with this view; several if it is shown more than once
 * @param {(ctx: CanvasRenderingContext2D, view: StageView) => void} [opts.marks] what the magnifier shows besides the picture
 * @param {{readout: string, off: string}} opts.texts see `createMeasurePanel`
 * @param {() => void} opts.draw the stage again @param {() => void} opts.onChange something was switched or a point set, e.g. for the status bar
 * @param {(text: string, kind: 'ok' | 'error' | 'info') => void} opts.toast
 */
function createMeasuring(root, button, opts) {
  const viewer = /** @type {HTMLElement} */ (root.parentElement);
  /** @type {import('../lib/measure.js').Measurement} */ let measure = { on: false, mode: 'distance', points: [] };
  let grid = /** @type {string} */ ('off'), show = false, loupeOn = false, cross = false;
  let width = 0; // of the card that the points belong to, px
  /** @type {Point | null} the mouse on the stage */ let hover = null;
  /** @type {Point | null} the last place on the card, for Copy */ let last = null;
  let held = false, shift = false, touch = false;
  /** @type {Sheet[]} as last drawn */ let sheets = [];
  /** @type {import('./stage.js').Picture | null} */ let picture = null;

  // ---------------------------------------------------------------- what is where

  /** The card in the terms of ../lib/measure.js. @returns {import('../lib/measure.js').Reference} */
  function reference() {
    const s = opts.subject();
    return s ? { name: s.name, offset: s.offset, mmPerPx: CARD_W_MM / s.width } : {};
  }

  /** A place on the stage in px of the card: on the sheet there, else on the nearest. @param {Point} p @returns {Point | null} */
  function toCard(p) {
    let best = null, least = Infinity;
    for (const { view, area } of sheets) {
      const q = toImage(view, p), beside = Math.max(area[0] - q.x, q.x - area[2], 0) * view.scale;
      if (beside < least) { least = beside; best = q; }
    }
    return best;
  }

  /** The place on the card that a click would take now. */
  function pointer() {
    const p = hover && toCard(hover);
    return p && shift ? constrained(measure, p) : p;
  }

  // ---------------------------------------------------------------- drawing

  function update() {
    const ready = opts.ready();
    button.disabled = !ready;
    button.classList.toggle('toolbar__button--active', show);
    button.setAttribute('aria-pressed', String(show));
    button.title = show ? 'Hide the measuring panel (ends measuring)' : 'Show the measuring panel: pointer position, grid, measure, copy (G, M)';
    panel.update(ready && show ? { measure, grid, loupe: loupeOn, cross, reference: reference(), pointer: pointer(), scale: sheets[0]?.view.scale || 1 } : null);
  }

  /** Grid, then what the app draws, then the measurement. @param {CanvasRenderingContext2D} ctx @param {{w: number, h: number, dpr: number}} box @param {Sheet[]} on @param {() => void} marks @param {boolean} [guides] the crosshair, too */
  function paint(ctx, box, on, marks, guides) {
    const views = on.map((s) => ({ ...s, view: snapView(s.view, box.dpr) })), p = pointer(), ref = reference();
    if (grid !== 'off') for (const { view, area } of views) drawGrid(ctx, view, box, area, grid);
    marks();
    for (const { view } of views) {
      if (guides && measure.on && cross && p && !held) drawCrossGuides(ctx, view, box, p);
      drawMeasure(ctx, view, box, measure, ref, p);
    }
  }

  const loupe = createLoupe(viewer, (ctx, size, dpr, /** @type {StageView} */ stage, /** @type {Point} */ at) => {
    if (!picture || !sheets.length) return;
    const now = sheets[0].view.scale, k = Math.min(32, Math.max(2, now * 4)) / now; // as in the picker
    const view = { scale: stage.scale * k, left: size / 2 - (at.x - stage.left) * k, top: size / 2 - (at.y - stage.top) * k };
    ctx.imageSmoothingEnabled = now * k < 3;
    picture.paint(ctx, view);
    paint(ctx, { w: size, h: size, dpr }, opts.sheets(view), () => opts.marks?.(ctx, view));
  });

  /** The points belong to places of the card: with another resolution they get other px. */
  function follow() {
    const s = opts.subject();
    if (!s || s.width === width) return;
    if (width) measure = scaledBy(measure, s.width / width);
    width = s.width;
    last = null;
  }

  // ---------------------------------------------------------------- actions

  /** @param {typeof measure} next */
  function set(next) { measure = next; changed(); }
  function changed() { update(); opts.draw(); opts.onChange(); }

  /** @param {boolean} [on] */
  function toggle(on = !show) {
    show = on;
    if (!show) measure = { ...measure, on: false, points: [] }; // clicks do again what they do in the app
    changed();
  }

  /** @param {boolean} pointerFirst the pointer wins over the measurement (key C) @param {string} [format] text or json */
  async function copy(pointerFirst, format) {
    const at = pointerFirst ? pointer() : last;
    const text = format === 'json' ? measurementJSON(measure, at, pointerFirst) : measurementText(measure, reference(), at, pointerFirst);
    if (!text) { opts.toast('Nothing to copy: point at the picture or measure first.', 'info'); return; }
    try {
      await navigator.clipboard.writeText(text);
      opts.toast(`Copied: ${text}`, 'ok');
    } catch {
      opts.toast(`Copy failed (clipboard not allowed). Text: ${text}`, 'error');
    }
  }

  /** @type {Record<string, (value?: string) => void>} */
  const ACTIONS = {
    grid: (v) => { grid = v || GRID_MODES[(GRID_MODES.findIndex((g) => g === grid) + 1) % GRID_MODES.length]; changed(); },
    measure: (v) => set(withMode(measure, { mode: v })),
    'measure-toggle': () => set(withMode(measure)),
    'measure-remove-last': () => set(withoutLast(measure)),
    'measure-clear': () => set(withoutPoints(measure)),
    'hover-loupe': () => { loupeOn = !loupeOn; changed(); },
    'cross-guides': () => { cross = !cross; changed(); },
    'measure-copy': (v) => { void copy(false, v); },
  };
  const panel = createMeasurePanel(root, (action, _el, value) => ACTIONS[action]?.(value), opts.texts);
  button.addEventListener('click', () => toggle());

  /** @param {boolean} on Shift, also while the mouse stands still */
  function setShift(on) {
    if (on === shift) return;
    shift = on;
    if (isLive(measure)) { update(); opts.draw(); }
  }
  addEventListener('keydown', (e) => { if (e.key === 'Shift') setShift(true); });
  addEventListener('keyup', (e) => { if (e.key === 'Shift') setShift(false); });
  addEventListener('blur', () => setShift(false));

  return {
    /**
     * The picture for `createPanZoom`: the app's own, with the measuring over it. While measuring is on, the app gets no
     * clicks, drags and cursor; a drag moves the picture.
     * @param {import('./stage.js').Picture} own @returns {import('./stage.js').Picture}
     */
    wrap(own) {
      picture = own;
      const measures = () => measure.on && opts.ready();
      return {
        ...own,
        over(ctx, view) {
          follow();
          sheets = opts.sheets(view);
          const dpr = window.devicePixelRatio || 1, box = { w: viewer.clientWidth, h: viewer.clientHeight, dpr };
          paint(ctx, box, sheets, () => own.over?.(ctx, view), true);
          const magnify = loupeOn && !!hover && !held && sheets.length > 0;
          if (magnify && hover) { loupe.place(hover, 'mouse', box); loupe.draw(view, hover); }
          loupe.show(magnify);
          update();
        },
        onHover(p, now) {
          own.onHover?.(p, now);
          const stopped = held && !now.held;
          hover = p;
          held = now.held;
          if (touch) { touch = false; opts.onChange(); }
          setShift(now.shift);
          last = pointer() || last;
          update();
          if (loupeOn || isLive(measure) || (measure.on && cross) || stopped) opts.draw();
        },
        onLeave() {
          own.onLeave?.();
          if (!hover) return;
          hover = null;
          update();
          opts.draw();
        },
        onClick(p, keys) {
          if (!measures()) { own.onClick?.(p, keys); return; }
          touch = !hover;
          const at = toCard(p);
          if (!at) return;
          last = keys.shift ? constrained(measure, at) : at;
          set(withPoint(measure, last));
        },
        onRightClick(p) { if (measures()) set(withoutLast(measure)); else own.onRightClick?.(p); },
        grab: (p, type) => (measures() ? null : own.grab?.(p, type) || null),
        cursor: (p) => (measures() ? 'crosshair' : own.cursor?.(p) || ''),
      };
    },
    /** The page's keydown, before its own keys. @param {KeyboardEvent} e @returns {boolean} the key was for measuring */
    onKey(e) {
      if (!opts.ready() || e.altKey || e.ctrlKey || e.metaKey) return false;
      const k = e.key.toLowerCase(), { on } = measure;
      if (k === 'escape') { // first the points, then the measuring
        if (!on || anyPopupOpen()) return false;
        set(measure.points.length ? withoutPoints(measure) : withMode(measure, { on: false }));
      } else if (k === 'backspace' || k === 'delete') {
        if (!on) return false;
        ACTIONS['measure-remove-last']();
      } else if (k.startsWith('arrow')) {
        if (!on) return false; // while measuring nothing else is moved
      } else if (['g', 'm', 'z', 'x', 'c'].includes(k)) {
        if (e.repeat) return true;
        if (k === 'g' || k === 'm') show = true;
        if (k === 'c') void copy(true); else ACTIONS[{ g: 'grid', m: 'measure-toggle', z: 'hover-loupe', x: 'cross-guides' }[k] || '']();
      } else return false;
      e.preventDefault();
      return true;
    },
    /** Another card: its own points, the same tools. */
    reset() { measure = withoutPoints(measure); width = 0; last = null; update(); },
    /** Clicks do again what they do in the app; the points stay. */
    stop() { if (measure.on) set(withMode(measure, { on: false })); },
    update,
    /** For the status bar while measuring, else null. */
    get hints() { return measure.on && opts.ready() ? measureHints(measure, { touch, cross, pan: 'drag moves' }) : null; },
    get on() { return measure.on && opts.ready(); },
    /** For the end-to-end tests. */
    get state() { return { ...measure, grid, show, loupe: loupeOn, cross, sheets }; },
  };
}

/** The part of the help that is the same in every app with a flat card. @param {string} what which px and what the distance is to, HTML */
function measureHelp(what) {
  const entry = (/** @type {string} */ value, /** @type {string} */ label) => `<span class="help__entry">${menuIcon('measure', value)}<i>${label}</i></span>`;
  return `<h3 class="help__heading">Measuring</h3><ul class="help__list help__list--plain">
    <li>The ruler in the toolbar shows the measuring panel (drag it by ⠿). It tells where the pointer is, in px${what} Lengths are also in mm, as a card is ${CARD_W_MM} mm wide.</li>
    <li><b class="help__button">Measure ▾</b> (<kbd>M</kbd>): a click then only measures. ${entry('point', 'Point')} gives a coordinate, ${entry('distance', 'Distance')} the distance of two points, ${entry('polygon', 'Polygon')} perimeter and area. With <kbd>Shift</kbd> the next point is horizontal or vertical to the last one. A right click or <kbd>Backspace</kbd> removes the last point; <kbd>Esc</kbd> clears all, then ends measuring.</li>
    <li><kbd>G</kbd> grid · <kbd>Z</kbd> loupe at the mouse · <kbd>X</kbd> crosshair while measuring · <kbd>C</kbd> copies the position under the pointer. <b class="help__button">Copy ▾</b> copies the measurement as text, or its points as JSON.</li></ul>`;
}

export { cardView, createMeasuring, MEASURE_KEYS, measureHelp, crispLine, drawCrossGuides, drawGrid, drawMeasure, lineText, outlinedText, snapView, toImage, toScreen };
