// @ts-check
/* A picture that can be moved and zoomed: drag, wheel, trackpad, pinch, fit and the minimap. It knows only
 * the size of the picture, in units of the page's choice, and asks the page to paint it. Print bleed and
 * line art use it; the picker has its own viewer (picker/viewer.js), which also snaps and places points.
 */
import { createMinimap } from '../lib/minimap.js';
import { createWheelReader } from '../lib/wheel.js';

const PINCH = 24; // px that the distance of two fingers has to change before it zooms; until then they only move the picture
const MARGIN = 24; // px around a fitted picture

/** @typedef {{x: number, y: number}} Point px in the stage */
/** @typedef {{shift: boolean, ctrl: boolean}} Keys held during a drag; ctrl: or Cmd on a Mac */
/** @typedef {{scale: number, left: number, top: number}} View screen = left + scale * unit */
/**
 * @typedef {object} Picture what the page shows
 * @property {() => {key: unknown, w: number, h: number, pixel: number} | null} get null: nothing. key: another one means a new
 *   overview; w, h: its size in units; pixel: units per px of the picture, for the zoom factor
 * @property {(ctx: CanvasRenderingContext2D, view: View) => void} paint the picture, also into the minimap
 * @property {(ctx: CanvasRenderingContext2D, view: View) => void} [over] what lies on it, e.g. handles; not in the minimap
 * @property {() => number} [room] px to keep free on the left and right of a fitted picture, e.g. for labels
 * @property {(p: Point, keys: Keys) => void} [onClick]
 * @property {(p: Point) => void} [onRightClick] without a drag, which moves the picture
 * @property {(p: Point, now: Keys & {held: boolean}) => void} [onHover] the mouse is at this place; held: with a button down
 * @property {(p: Point, pointer: string) => {move: (p: Point, keys: Keys) => void, end: (done: boolean) => void} | null} [grab] something
 *   at this place that is dragged instead of the picture; `move` comes again when a key is pressed or let go on the way; `end(false)`: the drag was broken off
 * @property {(p: Point) => string} [cursor] the CSS cursor over a place
 * @property {() => void} [onLeave] the mouse has left the picture
 * @property {() => boolean} [ignoreClick] a click that only closes a menu
 */

/**
 * @param {HTMLElement} root the .viewer @param {HTMLCanvasElement} canvas in it
 * @param {Picture} picture
 */
export function createPanZoom(root, canvas, picture) {
  /** @type {View} */ const view = { scale: 1, left: 0, top: 0 };
  let fitted = true; // nothing moved by the user: follows the size of the window
  let queued = false;

  // ---------------------------------------------------------------- view

  /** @param {{w: number, h: number}} size */
  const fitScale = ({ w, h }) => Math.max(0.01, Math.min((root.clientWidth - MARGIN - 2 * (picture.room?.() || 0)) / w, (root.clientHeight - MARGIN) / h));

  function fit() {
    const p = picture.get();
    if (p) {
      view.scale = fitScale(p);
      view.left = (root.clientWidth - p.w * view.scale) / 2;
      view.top = (root.clientHeight - p.h * view.scale) / 2;
    }
    fitted = true;
    draw();
  }

  /** Zoom around a point of the stage. @param {number} f @param {number} [x] @param {number} [y] */
  function zoom(f, x = root.clientWidth / 2, y = root.clientHeight / 2) {
    const next = Math.max(0.05, Math.min(20, view.scale * f));
    view.left = x - (x - view.left) * next / view.scale;
    view.top = y - (y - view.top) * next / view.scale;
    view.scale = next;
    fitted = false;
    draw();
  }

  /** @param {number} dx @param {number} dy */
  function pan(dx, dy) {
    view.left += dx;
    view.top += dy;
    fitted = false;
    draw();
  }

  const draw = () => { if (!queued) { queued = true; requestAnimationFrame(paint); } };

  function paint() {
    queued = false;
    const dpr = window.devicePixelRatio || 1, w = root.clientWidth, h = root.clientHeight;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); }
    canvas.style.width = `${w}px`; // else it is as large as its pixels: wrong with a scaled display
    canvas.style.height = `${h}px`;
    const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    if (picture.get()) picture.paint(ctx, view);
    if (picture.over) picture.over(ctx, view);
    minimap.update();
  }

  // ---------------------------------------------------------------- pointer: click, move, pinch, drag of something in the picture

  /** @type {Map<number, Point>} */ const pointers = new Map();
  let pinch = { from: 0, zooms: false }; // from: distance of the two fingers at the start
  let moved = false;
  let button = 0; // of the press
  /** @type {Point | null} */ let start = null;
  /** @type {ReturnType<NonNullable<Picture['grab']>>} */ let grip = null;

  /** @param {MouseEvent} e @returns {Point} */
  const at = (e) => { const r = root.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };

  canvas.addEventListener('pointerdown', (e) => {
    if (!picture.get()) return;
    canvas.setPointerCapture(e.pointerId);
    const p = at(e);
    pointers.set(e.pointerId, p);
    if (pointers.size === 1) {
      start = p;
      button = e.button;
      moved = button === 1 || !!picture.ignoreClick?.(); // the middle button only moves the picture
      grip = e.button === 0 && picture.grab ? picture.grab(p, e.pointerType) : null;
    } else {
      const [a, b] = [...pointers.values()];
      pinch = { from: Math.hypot(a.x - b.x, a.y - b.y), zooms: false };
      moved = true;
      if (grip) grip.end(false);
      grip = null;
    }
  });
  /** @param {MouseEvent | KeyboardEvent} e @returns {Keys} */
  const keysOf = (e) => ({ shift: e.shiftKey, ctrl: e.ctrlKey || e.metaKey });
  canvas.addEventListener('pointermove', (e) => {
    const p = at(e), old = pointers.get(e.pointerId);
    if (e.pointerType === 'mouse') picture.onHover?.(p, { ...keysOf(e), held: !!old });
    if (!old) {
      canvas.style.cursor = picture.cursor ? picture.cursor(p) : '';
      return;
    }
    if (pointers.size === 2) {
      const [a, b] = [...pointers.entries()].map(([id, q]) => (id === e.pointerId ? { was: q, now: p } : { was: q, now: q }));
      const dist = (/** @type {Point} */ u, /** @type {Point} */ v) => Math.max(1, Math.hypot(u.x - v.x, u.y - v.y));
      pan(((a.now.x + b.now.x) - (a.was.x + b.was.x)) / 2, ((a.now.y + b.now.y) - (a.was.y + b.was.y)) / 2);
      if (Math.abs(dist(a.now, b.now) - pinch.from) > PINCH) pinch.zooms = true;
      if (pinch.zooms) zoom(dist(a.now, b.now) / dist(a.was, b.was), (a.now.x + b.now.x) / 2, (a.now.y + b.now.y) / 2);
      pointers.set(e.pointerId, p);
      return;
    }
    if (!moved && start && Math.hypot(p.x - start.x, p.y - start.y) < 4) return;
    moved = true;
    if (grip) { grip.move(p, keysOf(e)); draw(); } else pan(p.x - old.x, p.y - old.y);
    pointers.set(e.pointerId, p);
  });
  /** @param {PointerEvent} e */
  const end = (e) => {
    if (!pointers.delete(e.pointerId) || pointers.size) return;
    const held = grip, cancelled = e.type === 'pointercancel';
    grip = null;
    if (held) { held.end(moved && !cancelled); draw(); }
    if (e.pointerType === 'mouse') picture.onHover?.(at(e), { ...keysOf(e), held: false });
    if (moved || cancelled) return;
    if (button === 2) picture.onRightClick?.(at(e)); else picture.onClick?.(at(e), keysOf(e));
  };
  /** Shift or Ctrl changes what a drag does, also while the mouse stands still. @param {KeyboardEvent} e */
  const onKey = (e) => {
    const [p] = pointers.values();
    if (!grip || !moved || !p || !['Shift', 'Control', 'Meta'].includes(e.key)) return;
    grip.move(p, keysOf(e));
    draw();
  };
  addEventListener('keydown', onKey);
  addEventListener('keyup', onKey);
  canvas.addEventListener('pointerleave', () => { if (!pointers.size) picture.onLeave?.(); });
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', end);
  canvas.addEventListener('contextmenu', (e) => e.preventDefault());
  const readWheel = createWheelReader();
  root.addEventListener('wheel', (e) => {
    if (!picture.get()) return;
    e.preventDefault();
    const w = readWheel(e, root.clientHeight), p = at(e);
    if ('zoom' in w) zoom(w.zoom, p.x, p.y); else pan(w.dx, w.dy);
  }, { passive: false });

  // ---------------------------------------------------------------- minimap

  const minimap = createMinimap(root, {
    get() {
      const p = picture.get();
      if (!p) return null;
      const { scale, left, top } = view;
      return { key: p.key, w: p.w, h: p.h, visible: [-left / scale, -top / scale, (root.clientWidth - left) / scale, (root.clientHeight - top) / scale],
        scale: scale * p.pixel, fitScale: fitScale(p) * p.pixel, fitted };
    },
    paint(ctx, w) {
      const p = picture.get();
      if (p) picture.paint(ctx, { scale: w / p.w, left: 0, top: 0 });
    },
    fit,
    zoomTo(next) {
      const p = picture.get();
      if (p) zoom(next / (view.scale * p.pixel));
    },
    centerOn(x, y) { pan(root.clientWidth / 2 - x * view.scale - view.left, root.clientHeight / 2 - y * view.scale - view.top); },
  });
  new ResizeObserver(() => { if (fitted) fit(); else draw(); }).observe(root);

  return {
    draw,
    fit,
    zoom,
    /** Where the picture is now. @type {Readonly<View>} */
    view,
    /** Something in the picture is dragged now. */
    get dragging() { return !!grip && moved; },
    /** The user has not moved or zoomed since the last fit. */
    get fitted() { return fitted; },
    /** Fit the next picture, for another card. */
    reset() { fitted = true; },
    /** Put the picture somewhere, e.g. so that another one shows the same place. @param {View} next */
    place(next) { Object.assign(view, next); draw(); },
  };
}
