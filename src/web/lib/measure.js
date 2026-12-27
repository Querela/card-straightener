// @ts-check
/* Measuring on a picture: the kinds (point, distance, polygon), their points, and what they say as text. No DOM.
 * Coordinates are px of the picture with the pixel centres at whole numbers. What a distance refers to and how
 * large a px is come from the app, as a `Reference`; the panel and the drawing are in ../ui/.
 */
import { nearestSide, pathLength, polygonArea } from './geometry.js';

/** @typedef {{x: number, y: number}} Point */
/** @typedef {'point' | 'distance' | 'polygon'} MeasureMode */
/** @typedef {{on: boolean, mode: MeasureMode, points: Point[]}} Measurement on: clicks measure */
/** @typedef {{d: number, side: string, ref: string, label?: string}} Offset d: px, + = outward; ref: from what, in copied text; label: the same for the readout, if it is not always the same thing */
/**
 * @typedef {object} Reference
 * @property {string} [name] of the picture, in front of copied text
 * @property {(p: Point) => Offset | null} [offset] distance to the outline
 * @property {number} [mmPerPx] known for flat cards: lengths are given in mm, too
 */

/** Measure kinds: one point (its coordinate), two points (their distance), a closed polygon of N points. */
export const MEASURE_MODES = /** @type {MeasureMode[]} */ (['point', 'distance', 'polygon']);
export const GRID_MODES = /** @type {const} */ (['off', 'auto', 'fine', '1', '5', '10', '50', '100']);

// ==========================================================================
// Section: menus of the panel
// ==========================================================================

/** Measuring grid settings (G steps through them; Auto follows the zoom). */
export const GRIDS = [
  { value: 'off', label: 'Off', title: 'No grid' },
  { value: 'auto', label: 'Auto', title: 'Spacing follows the zoom (at least 8 screen px)' },
  { value: 'fine', label: 'Auto (fine)', title: 'Spacing follows the zoom, twice as dense' },
  { value: '1', label: '1 px', title: 'Every pixel (shown when zoomed in far enough)' },
  { value: '5', label: '5 px', title: 'Every 5 pixels' },
  { value: '10', label: '10 px', title: 'Every 10 pixels' },
  { value: '50', label: '50 px', title: 'Every 50 pixels' },
  { value: '100', label: '100 px', title: 'Every 100 pixels' },
];

/** Measure kinds (the measure combo's list). */
export const MEASURES = [
  { value: 'point', label: 'Point', title: 'one point: its coordinate and its distance to the outline' },
  { value: 'distance', label: 'Distance', title: 'two points: their distance (a third click starts over)' },
  { value: 'polygon', label: 'Polygon', title: 'any number of points, closed: perimeter and area' },
];

/** Copy formats (the copy combo's list). */
export const COPY_FORMATS = [
  { value: 'text', label: 'Text', title: 'readable: points with their offsets, distance or perimeter and area' },
  { value: 'json', label: 'JSON', title: 'only the points, as [[x, y], …]' },
];

// ==========================================================================
// Section: changing a measurement — each returns a new one, or the same if nothing changed
// ==========================================================================

/** A new kind clears the points and turns measuring on; leaving keeps them visible. Without anything: on or off.
 * @param {Measurement} m @param {{on?: boolean, mode?: string}} [to] @returns {Measurement} */
export function withMode(m, to = {}) {
  const mode = MEASURE_MODES.find((x) => x === to.mode) || m.mode;
  return { on: to.on ?? (to.mode ? true : !m.on), mode, points: mode === m.mode ? m.points : [] };
}

/** Point: replaces; distance: A, B, then over; polygon: appends. @param {Measurement} m @param {Point} p @returns {Measurement} */
export function withPoint(m, { x, y }) {
  const p = { x, y };
  return { ...m, points: m.mode === 'point' || (m.mode === 'distance' && m.points.length >= 2) ? [p] : [...m.points, p] };
}

/** @param {Measurement} m @returns {Measurement} */
export const withoutLast = (m) => (m.points.length ? { ...m, points: m.points.slice(0, -1) } : m);
/** @param {Measurement} m @returns {Measurement} */
export const withoutPoints = (m) => (m.points.length ? { ...m, points: [] } : m);

/** The same places after the picture was scaled by `f`. @param {Measurement} m @param {number} f @returns {Measurement} */
export function scaledBy(m, f) {
  const to = (/** @type {number} */ v) => (v + 0.5) * f - 0.5; // pixel centres are at whole numbers
  return f === 1 || !m.points.length ? m : { ...m, points: m.points.map((p) => ({ x: to(p.x), y: to(p.y) })) };
}

/** A live line from the last point to the pointer is drawn: distance with only A, or a polygon. @param {Measurement} m */
export const isLive = (m) => m.on && ((m.mode === 'distance' && m.points.length === 1) || (m.mode === 'polygon' && m.points.length > 0));

/**
 * With Shift held: the next point lies on the horizontal or the vertical through the last one, whichever is
 * nearer to p. Unchanged when no live line is drawn (no point yet, or the next click starts over).
 * @param {Measurement} m @param {Point} p @returns {Point}
 */
export function constrained(m, p) {
  if (!isLive(m)) return p;
  const last = m.points[m.points.length - 1];
  return Math.abs(p.x - last.x) >= Math.abs(p.y - last.y) ? { x: p.x, y: last.y } : { x: last.x, y: p.y };
}

// ==========================================================================
// Section: distance to an outline
// ==========================================================================

/**
 * Signed distance of p to a box with rounded corners (+ = outward) and the nearest side.
 * @param {Point} p @param {[number, number, number, number]} box x0, y0, x1, y1 of its outer edges: a whole picture is −0.5 to its width − 0.5
 * @param {string} name what the box is @param {number} [radius] of the corners @returns {Offset}
 */
export function boxOffset(p, [x0, y0, x1, y1], name, radius = 0) {
  const x = Math.abs(p.x - (x0 + x1) / 2) - (x1 - x0) / 2 + radius, y = Math.abs(p.y - (y0 + y1) / 2) - (y1 - y0) / 2 + radius;
  const d = Math.hypot(Math.max(x, 0), Math.max(y, 0)) + Math.min(Math.max(x, y), 0) - radius;
  return { d, side: nearestSide(p, [{ x: x0, y: y0 }, { x: x1, y: y0 }, { x: x1, y: y1 }, { x: x0, y: y1 }]), ref: name, label: name };
}

// ==========================================================================
// Section: texts
// ==========================================================================

/** @param {number} v */
const signed = (v) => `${v < 0 ? '−' : '+'}${Math.abs(v).toFixed(1)}`;

/** A length, e.g. "118.0 px = 9.9 mm". @param {number} px @param {Reference} ref */
export const lengthText = (px, { mmPerPx }) => `${px.toFixed(1)} px${mmPerPx ? ` = ${(px * mmPerPx).toFixed(1)} mm` : ''}`;
/** @param {number} px2 @param {Reference} ref */
export const areaText = (px2, { mmPerPx }) => `${px2.toFixed(0)} px²${mmPerPx ? ` = ${(px2 * mmPerPx * mmPerPx).toFixed(1)} mm²` : ''}`;
/** @param {number} d px @param {Reference} ref */
const offsetText = (d, { mmPerPx }) => `${signed(d)} px${mmPerPx ? ` = ${signed(d * mmPerPx)} mm` : ''}`;

/** " side ±d", for the picture. @param {Reference} ref @param {Point} p */
export function offsetMark(ref, p) {
  const o = ref.offset?.(p);
  return o ? ` ${o.side} ${ref.mmPerPx ? offsetText(o.d, ref) : signed(o.d)}` : '';
}

/** "(x, y) side ±d px [ref]" for one point. @param {Reference} ref @param {Point} p */
function describePoint(ref, p) {
  const o = ref.offset?.(p);
  return `(${p.x.toFixed(1)}, ${p.y.toFixed(1)})` + (o ? ` ${o.side} ${offsetText(o.d, ref)} [${o.ref}]` : '');
}

/**
 * Text for feedback: the measurement when there is one, else the given pointer position.
 * Point: its coordinate; distance: A, B, distance, dx, dy, angle; polygon: P1…Pn, perimeter, area.
 * With `pointerFirst` (key C) the pointer position wins over the measurement.
 * @param {Measurement} m @param {Reference} ref @param {Point | null} [pointer] @param {boolean} [pointerFirst] @returns {string}
 */
export function measurementText({ mode, points }, ref, pointer, pointerFirst = false) {
  const name = ref.name ? `${ref.name}  ` : '';
  if (pointerFirst && pointer) return `${name}${describePoint(ref, pointer)}`;
  if (mode === 'polygon' && points.length) {
    const parts = points.map((p, i) => `P${i + 1} ${describePoint(ref, p)}`);
    const closed = points.length > 2;
    const tail = `perimeter ${lengthText(pathLength(points, closed), ref)}` + (closed ? ` · area ${areaText(polygonArea(points), ref)}` : '');
    return `${name}polygon ${points.length} point${points.length === 1 ? '' : 's'} · ${parts.join(' · ')} · ${tail}`;
  }
  if (mode === 'distance' && points.length === 2) {
    const [a, b] = points;
    const dx = b.x - a.x, dy = b.y - a.y;
    const angle = (Math.atan2(dy, dx) * 180) / Math.PI;
    return `${name}A ${describePoint(ref, a)} · B ${describePoint(ref, b)} · distance ${lengthText(Math.hypot(dx, dy), ref)}`
      + ` (dx ${dx.toFixed(1)}, dy ${dy.toFixed(1)}, ${angle.toFixed(1)}°)`;
  }
  const a = points[0] || null;
  const p = a || pointer;
  return p ? `${name}${a && mode === 'distance' ? 'A ' : ''}${describePoint(ref, p)}` : '';
}

/**
 * The points as JSON, `[[x, y], …]` rounded to 0.1 px; without points the pointer alone.
 * Empty string when there is nothing to copy.
 * @param {Measurement} m @param {Point | null} [pointer] @param {boolean} [pointerFirst] @returns {string}
 */
export function measurementJSON({ points }, pointer, pointerFirst = false) {
  const r = (/** @type {number} */ v) => Math.round(v * 10) / 10;
  const pts = pointerFirst && pointer ? [pointer] : points.length ? points : pointer ? [pointer] : [];
  return pts.length ? JSON.stringify(pts.map((p) => [r(p.x), r(p.y)])) : '';
}

/** What the panel says: the pointer position while there is one, else the measurement or what to do.
 * @param {Measurement} m @param {Reference} ref @param {Point | null} pointer */
export function readoutText({ on, mode, points }, ref, pointer) {
  /** @param {Point} p */
  const at = (p) => {
    const o = ref.offset?.(p);
    return `x ${p.x.toFixed(1)} · y ${p.y.toFixed(1)}` + (o ? ` · ${o.label ? `${o.label} ` : ''}${o.side} ${offsetText(o.d, ref)}` : '');
  };
  if (pointer) return at(pointer);
  const n = points.length;
  if (mode === 'polygon' && n) {
    return `${n} point${n === 1 ? '' : 's'} · perimeter ${lengthText(pathLength(points, n > 2), ref)}` + (n > 2 ? ` · area ${areaText(polygonArea(points), ref)}` : '');
  }
  if (mode === 'distance' && n === 2) {
    const [a, b] = points;
    const dx = b.x - a.x, dy = b.y - a.y;
    return `A→B ${lengthText(Math.hypot(dx, dy), ref)} (dx ${dx.toFixed(1)}, dy ${dy.toFixed(1)})`;
  }
  if (n) return `${mode === 'distance' ? 'A ' : ''}${at(points[0])}`;
  if (!on) return 'Move over the picture';
  return mode === 'point' ? 'Click a point' : mode === 'distance' ? 'Click the first point' : 'Click to add points';
}

/**
 * Hints for the status bar while measuring: what a click, the keys and the mouse do right now.
 * Touch swaps right click, wheel and keys for the panel buttons and finger gestures.
 * @param {Measurement} m
 * @param {{touch?: boolean, cross?: boolean, pan?: string}} [ctx] cross: the crosshair is on; pan: what moves the picture with a mouse
 * @returns {{text?: string, kbd?: string}[][]} segments, each a run of text and keys
 */
export function measureHints(m, { touch = false, cross = false, pan = 'right drag pans' } = {}) {
  /** @param {...(string | [string])} parts plain text, or [key] */
  const seg = (...parts) => parts.map((x) => (Array.isArray(x) ? { kbd: x[0] } : { text: x }));
  const n = m.points.length;
  /** @type {{text?: string, kbd?: string}[][]} */
  const out = [];
  if (m.mode === 'point') out.push(seg(touch ? 'Tap to place the point' : 'Click to place the point'));
  else if (m.mode === 'distance') out.push(seg(n === 0 ? 'Click the first point' : n === 1 ? 'Click the second point' : 'A third click starts over'));
  else out.push(seg(n < 3 ? 'Click to add points (closed from 3 on)' : 'Click to add more points'));
  if (!touch && isLive(m)) out.push(seg(['Shift'], ' keeps it horizontal or vertical'));
  if (n) {
    const what = m.mode === 'point' ? 'removes it' : 'removes the last point';
    out.push(touch ? seg(`Remove last ${what}`) : seg('Right click or ', ['Backspace'], ` ${what}`));
    out.push(touch ? seg('Clear removes all') : seg(['Esc'], ' clears all'));
    out.push(m.mode === 'polygon' ? seg('Copy (▾ JSON) copies the points') : seg('Copy copies the measurement'));
  } else if (!touch) {
    out.push(seg(['C'], ' copies the position under the pointer'));
    out.push(seg(['Esc'], ' or ', ['M'], ' ends measuring'));
  }
  if (!touch) out.push(seg(['X'], cross ? ' hides the crosshair' : ' shows a crosshair at the pointer'));
  out.push(touch ? seg('drag pans · pinch zooms') : seg(`${pan} · wheel zooms`));
  return out;
}
