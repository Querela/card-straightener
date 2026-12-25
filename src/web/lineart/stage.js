// @ts-check
/* The picture of the line art page: pictures in layers, one or two beside each other, with zoom, the
 * frame of the art window with its handles, and the marks. Everything outside talks in shares of the card.
 */
import { createMinimap } from '../lib/minimap.js';
import { createWheelReader } from '../lib/wheel.js';

/** @typedef {[number, number, number, number]} Box x0, y0, x1, y1 as shares of the card */
/**
 * @typedef {object} Pane one picture: layers of the same width, bottom to top, on white paper
 * @property {{image: ImageBitmap, opacity: number}[]} layers
 * @property {Box} box the part of the card it shows
 * @property {number} [ratio] height by width of that part, if the picture has more below it (a legend)
 * @typedef {object} Scene
 * @property {Pane[]} panes
 * @property {Box | null} frame the art window to show with handles, null for none
 * @property {{kind: string, x: number, y: number}[]} marks
 */

const GAP = 0.03; // between two panes, share of a pane's width
const GRAB = { mouse: 8, touch: 22 }; // px around a line of the frame
const PINCH = 24; // px that the distance of two fingers has to change before it zooms; until then they only move the picture
const MIN = 0.05; // smallest frame, share of the card
export const MARK_NAMES = /** @type {Record<string, string>} */ ({ subject: 'Subject', background: 'Background', remove: 'Removed' });

/**
 * @param {HTMLElement} root the .viewer
 * @param {{onPoint: (x: number, y: number) => void, onFrame: (box: Box) => void, onRemoveMark: (i: number) => void, ignoreClick: () => boolean}} on
 */
export function createStage(root, on) {
  const canvas = /** @type {HTMLCanvasElement} */ (root.querySelector('canvas'));
  const chips = /** @type {HTMLElement} */ (root.querySelector('[data-role="marks"]'));
  /** @type {Scene | null} */ let scene = null;
  let fitted = true;
  let scale = 1, left = 0, top = 0; // screen = left + scale * x; a pane is 1000 units wide
  const WIDE = 1000;
  /** @type {Box | null} the frame while it is dragged */ let dragged = null;
  let queued = false;

  /** @param {Pane} p height of a pane in units */
  const tall = (p) => Math.max(...p.layers.map((l) => WIDE * l.image.height / l.image.width));
  /** @param {number} i */
  const offset = (i) => i * WIDE * (1 + GAP);
  const extent = () => (scene ? { w: offset(scene.panes.length - 1) + WIDE, h: Math.max(...scene.panes.map(tall)) } : { w: WIDE, h: WIDE });

  function fitScale() {
    const { w, h } = extent(), pad = 24;
    return Math.max(0.01, Math.min((root.clientWidth - pad) / w, (root.clientHeight - pad) / h));
  }
  function fit() {
    const { w, h } = extent();
    scale = fitScale();
    left = (root.clientWidth - w * scale) / 2;
    top = (root.clientHeight - h * scale) / 2;
    fitted = true;
    draw();
  }

  /** Zoom around a point of the stage. @param {number} f @param {number} [x] @param {number} [y] */
  function zoom(f, x = root.clientWidth / 2, y = root.clientHeight / 2) {
    const next = Math.max(0.05, Math.min(20, scale * f));
    left = x - (x - left) * next / scale;
    top = y - (y - top) * next / scale;
    scale = next;
    fitted = false;
    draw();
  }

  const draw = () => { if (!queued) { queued = true; requestAnimationFrame(paint); } };

  /** The height of the card area of a pane in units (the legend of colour by numbers is below it). @param {Pane} p */
  const cardTall = (p) => WIDE * (p.ratio || p.layers[0].image.height / p.layers[0].image.width);

  /** Card position to stage position in a pane. @param {number} i @param {number} x @param {number} y */
  function place(i, x, y) {
    const p = /** @type {Scene} */ (scene).panes[i], [x0, y0, x1, y1] = p.box;
    return { x: left + scale * (offset(i) + WIDE * (x - x0) / (x1 - x0)), y: top + scale * cardTall(p) * (y - y0) / (y1 - y0) };
  }

  /** Stage position to card position; null outside of the panes. @param {number} sx @param {number} sy */
  function locate(sx, sy) {
    if (!scene) return null;
    const ux = (sx - left) / scale, uy = (sy - top) / scale;
    for (let i = 0; i < scene.panes.length; i++) {
      const p = scene.panes[i], [x0, y0, x1, y1] = p.box, px = (ux - offset(i)) / WIDE, py = uy / cardTall(p);
      if (px >= 0 && px <= 1 && py >= 0 && py <= 1) return { x: x0 + px * (x1 - x0), y: y0 + py * (y1 - y0) };
    }
    return null;
  }

  function paint() {
    queued = false;
    const dpr = window.devicePixelRatio || 1, w = root.clientWidth, h = root.clientHeight;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); }
    canvas.style.width = `${w}px`; // else it is as large as its pixels: wrong with a scaled display
    canvas.style.height = `${h}px`;
    const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    if (scene) paintPanes(ctx, scene, left, top, scale);
    if (scene && scene.frame) paintFrame(ctx, dragged || scene.frame);
    paintMarks();
    minimap.update();
  }

  /** @param {CanvasRenderingContext2D} ctx @param {Scene} s @param {number} dx @param {number} dy @param {number} k px per unit */
  function paintPanes(ctx, s, dx, dy, k) {
    ctx.imageSmoothingQuality = 'high';
    s.panes.forEach((p, i) => {
      const x = dx + k * offset(i), wide = k * WIDE;
      ctx.globalAlpha = 1;
      ctx.fillStyle = '#fff';
      ctx.fillRect(x, dy, wide, k * tall(p));
      for (const l of p.layers) {
        ctx.globalAlpha = l.opacity;
        ctx.drawImage(l.image, x, dy, wide, wide * l.image.height / l.image.width);
      }
    });
    ctx.globalAlpha = 1;
  }

  /** @param {CanvasRenderingContext2D} ctx @param {Box} f */
  function paintFrame(ctx, f) {
    const a = place(0, f[0], f[1]), b = place(0, f[2], f[3]);
    const c = place(0, 0, 0), d = place(0, 1, 1);
    ctx.fillStyle = 'rgb(0 0 0 / 0.55)'; // what is not drawn
    ctx.beginPath();
    ctx.rect(c.x, c.y, d.x - c.x, d.y - c.y);
    ctx.rect(a.x, a.y, b.x - a.x, b.y - a.y);
    ctx.fill('evenodd');
    for (const [color, width] of /** @type {[string, number][]} */ ([['#000', 4], ['#7aa2ff', 2]])) {
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y);
    }
    ctx.fillStyle = '#7aa2ff';
    ctx.strokeStyle = '#000';
    ctx.lineWidth = 1;
    for (const x of [a.x, (a.x + b.x) / 2, b.x]) {
      for (const y of [a.y, (a.y + b.y) / 2, b.y]) {
        if (x === (a.x + b.x) / 2 && y === (a.y + b.y) / 2) continue;
        ctx.fillRect(x - 4, y - 4, 8, 8);
        ctx.strokeRect(x - 4, y - 4, 8, 8);
      }
    }
  }

  let chipHTML = '';
  function paintMarks() {
    const marks = scene ? scene.marks : [];
    const html = marks.map((m, i) => `<button type="button" class="mark-chip mark-chip--${m.kind}" data-mark="${i}" title="Remove this mark">${MARK_NAMES[m.kind]} ×</button>`).join('');
    if (html !== chipHTML) { chipHTML = html; chips.innerHTML = html; }
    marks.forEach((m, i) => {
      const el = /** @type {HTMLElement} */ (chips.children[i]);
      const [x0, y0, x1, y1] = /** @type {Scene} */ (scene).panes[0].box;
      el.hidden = m.x < x0 || m.x > x1 || m.y < y0 || m.y > y1;
      const at = place(0, m.x, m.y);
      el.style.transform = `translate(${at.x}px, ${at.y}px) translate(-50%, -50%)`;
    });
  }
  chips.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-mark]'));
    if (el) on.onRemoveMark(Number(el.dataset.mark));
  });

  // ---------------------------------------------------------------- pointer: click, pan, pinch, frame

  /** @type {Map<number, {x: number, y: number}>} */ const pointers = new Map();
  /** @type {{from: number, zooms: boolean}} distance of two fingers at the start */ let pinch = { from: 0, zooms: false };
  let moved = false;
  /** @type {{x: number, y: number} | null} */ let start = null;
  /** @type {{x: string, y: string} | null} the sides of the frame that are dragged */ let grip = null;

  /** @param {PointerEvent | WheelEvent} e */
  const at = (e) => { const r = root.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };

  /** The sides of the frame at a position. @param {{x: number, y: number}} p @param {number} near */
  function sides(p, near) {
    if (!scene || !scene.frame) return null;
    const a = place(0, scene.frame[0], scene.frame[1]), b = place(0, scene.frame[2], scene.frame[3]);
    if (p.x < a.x - near || p.x > b.x + near || p.y < a.y - near || p.y > b.y + near) return null;
    const x = Math.abs(p.x - a.x) <= near ? 'left' : Math.abs(p.x - b.x) <= near ? 'right' : '';
    const y = Math.abs(p.y - a.y) <= near ? 'top' : Math.abs(p.y - b.y) <= near ? 'bottom' : '';
    return x || y ? { x, y } : null;
  }

  canvas.addEventListener('pointerdown', (e) => {
    if (!scene) return;
    canvas.setPointerCapture(e.pointerId);
    const p = at(e);
    pointers.set(e.pointerId, p);
    if (pointers.size === 1) {
      start = p;
      moved = e.button !== 0 || on.ignoreClick(); // the other buttons only pan; a click that closes a menu does nothing else
      grip = e.button === 0 ? sides(p, e.pointerType === 'mouse' ? GRAB.mouse : GRAB.touch) : null;
    } else {
      const [a, b] = [...pointers.values()];
      pinch = { from: Math.hypot(a.x - b.x, a.y - b.y), zooms: false };
      moved = true; grip = null; dragged = null;
    }
  });
  canvas.addEventListener('pointermove', (e) => {
    const p = at(e), old = pointers.get(e.pointerId);
    if (!old) {
      const s = sides(p, GRAB.mouse);
      canvas.style.cursor = !s ? '' : s.x && s.y ? ((s.x === 'left') === (s.y === 'top') ? 'nwse-resize' : 'nesw-resize') : s.x ? 'ew-resize' : 'ns-resize';
      return;
    }
    if (pointers.size === 2) {
      const [a, b] = [...pointers.entries()].map(([id, q]) => (id === e.pointerId ? { was: q, now: p } : { was: q, now: q }));
      const dist = (/** @type {{x: number, y: number}} */ u, /** @type {{x: number, y: number}} */ v) => Math.max(1, Math.hypot(u.x - v.x, u.y - v.y));
      left += ((a.now.x + b.now.x) - (a.was.x + b.was.x)) / 2;
      top += ((a.now.y + b.now.y) - (a.was.y + b.was.y)) / 2;
      fitted = false;
      if (Math.abs(dist(a.now, b.now) - pinch.from) > PINCH) pinch.zooms = true;
      if (pinch.zooms) zoom(dist(a.now, b.now) / dist(a.was, b.was), (a.now.x + b.now.x) / 2, (a.now.y + b.now.y) / 2);
      else draw();
      pointers.set(e.pointerId, p);
      return;
    }
    if (!moved && start && Math.hypot(p.x - start.x, p.y - start.y) < 4) return;
    moved = true;
    if (grip && scene && scene.frame) {
      const c = place(0, 0, 0), d = place(0, 1, 1);
      const x = Math.max(0, Math.min(1, (p.x - c.x) / (d.x - c.x))), y = Math.max(0, Math.min(1, (p.y - c.y) / (d.y - c.y)));
      const f = /** @type {Box} */ ([...(dragged || scene.frame)]);
      if (grip.x === 'left') f[0] = Math.min(x, f[2] - MIN);
      if (grip.x === 'right') f[2] = Math.max(x, f[0] + MIN);
      if (grip.y === 'top') f[1] = Math.min(y, f[3] - MIN);
      if (grip.y === 'bottom') f[3] = Math.max(y, f[1] + MIN);
      dragged = f;
    } else {
      left += p.x - old.x;
      top += p.y - old.y;
      fitted = false;
    }
    pointers.set(e.pointerId, p);
    draw();
  });
  /** @param {PointerEvent} e */
  const end = (e) => {
    if (!pointers.delete(e.pointerId) || pointers.size) return;
    const box = dragged;
    dragged = null;
    grip = null;
    if (e.type === 'pointercancel') { draw(); return; }
    if (box && scene) {
      scene.frame = box; // until the page has the new drawing
      on.onFrame(/** @type {Box} */ (box.map((v) => Math.round(v * 1e4) / 1e4)));
      draw();
    } else if (!moved) {
      const p = locate(at(e).x, at(e).y);
      if (p) on.onPoint(p.x, p.y);
    }
  };
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', end);
  canvas.addEventListener('contextmenu', (e) => e.preventDefault());
  const readWheel = createWheelReader();
  root.addEventListener('wheel', (e) => {
    if (!scene) return;
    e.preventDefault();
    const w = readWheel(e, root.clientHeight), p = at(e);
    if ('zoom' in w) { zoom(w.zoom, p.x, p.y); return; }
    left += w.dx;
    top += w.dy;
    fitted = false;
    draw();
  }, { passive: false });
  /** Units per px of the drawing (the largest layer): the zoom factor counts its pixels, as in the picker. */
  const pixel = () => (scene ? WIDE / Math.max(...scene.panes[0].layers.map((l) => l.image.width)) : 1);
  const minimap = createMinimap(root, {
    get() {
      if (!scene) return null;
      const { w, h } = extent();
      return { key: scene, w, h, visible: [-left / scale, -top / scale, (root.clientWidth - left) / scale, (root.clientHeight - top) / scale],
        scale: scale * pixel(), fitScale: fitScale() * pixel(), fitted };
    },
    paint(ctx, w) { if (scene) paintPanes(ctx, scene, 0, 0, w / extent().w); },
    fit,
    zoomTo: (next) => zoom(next / (scale * pixel())),
    centerOn(x, y) {
      left = root.clientWidth / 2 - x * scale;
      top = root.clientHeight / 2 - y * scale;
      fitted = false;
      draw();
    },
  });
  new ResizeObserver(() => { if (fitted) fit(); else draw(); }).observe(root);

  return {
    /** @param {Scene | null} next */
    show(next) {
      const before = scene;
      scene = next && next.panes.length && next.panes.every((p) => p.layers.length) ? next : null;
      if (fitted || !scene || !before || before.panes.length !== scene.panes.length) { fit(); return; }
      // Moved or zoomed by the user: the same place of the card stays where it is, also if the new
      // picture shows another part of the card.
      const [x0, y0, x1, y1] = before.panes[0].box, [u0, v0, u1] = scene.panes[0].box;
      const wide = scale * WIDE / (x1 - x0), high = scale * cardTall(before.panes[0]) / (y1 - y0); // of the whole card
      left += (u0 - x0) * wide;
      top += (v0 - y0) * high;
      scale = wide * (u1 - u0) / WIDE;
      draw();
    },
    /** Fit the next picture, for another card. */
    reset() { fitted = true; },
    zoom,
    place,
  };
}
