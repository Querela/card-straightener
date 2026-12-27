// @ts-check
/* The picture of the line art page: pictures in layers, one or two beside each other, the frame of the
 * art window with its handles, and the marks. Moving and zooming: ../ui/stage.js. Everything outside talks
 * in shares of the card.
 */
import { CORNER_RADIUS_RATIO } from '../lib/bend.js';
import { boxOffset } from '../lib/measure.js';
import { cardView, createMeasuring } from '../ui/measure.js';
import { createPanZoom } from '../ui/stage.js';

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
const MIN = 0.05; // smallest frame, share of the card
export const MARK_NAMES = /** @type {Record<string, string>} */ ({ subject: 'Subject', background: 'Background', remove: 'Removed' });

/**
 * @param {HTMLElement} root the .viewer @param {HTMLButtonElement} ruler the button of the measuring panel
 * @param {{onPoint: (x: number, y: number) => void, onFrame: (box: Box) => void, onRemoveMark: (i: number) => void, card: () => {name: string, bitmap: ImageBitmap} | null, onMeasure: () => void, toast: (text: string, kind: 'ok' | 'error' | 'info') => void, ignoreClick: () => boolean}} on
 */
export function createStage(root, ruler, on) {
  const canvas = /** @type {HTMLCanvasElement} */ (root.querySelector('canvas'));
  const chips = /** @type {HTMLElement} */ (root.querySelector('[data-role="marks"]'));
  /** @type {Scene | null} */ let scene = null;
  const WIDE = 1000; // units of a pane
  /** @type {Box | null} the frame while it is dragged */ let dragged = null;

  /** @param {Pane} p height of a pane in units */
  const tall = (p) => Math.max(...p.layers.map((l) => WIDE * l.image.height / l.image.width));
  /** @param {number} i */
  const offset = (i) => i * WIDE * (1 + GAP);
  const extent = () => (scene ? { w: offset(scene.panes.length - 1) + WIDE, h: Math.max(...scene.panes.map(tall)) } : { w: WIDE, h: WIDE });

  /** The height of the card area of a pane in units (the legend of colour by numbers is below it). @param {Pane} p */
  const cardTall = (p) => WIDE * (p.ratio || p.layers[0].image.height / p.layers[0].image.width);

  /** Card position to stage position in a pane. @param {number} i @param {number} x @param {number} y */
  function place(i, x, y) {
    const p = /** @type {Scene} */ (scene).panes[i], [x0, y0, x1, y1] = p.box, { scale, left, top } = zoomer.view;
    return { x: left + scale * (offset(i) + WIDE * (x - x0) / (x1 - x0)), y: top + scale * cardTall(p) * (y - y0) / (y1 - y0) };
  }

  /** Stage position to card position; null outside of the panes. @param {number} sx @param {number} sy */
  function locate(sx, sy) {
    if (!scene) return null;
    const { scale, left, top } = zoomer.view;
    const ux = (sx - left) / scale, uy = (sy - top) / scale;
    for (let i = 0; i < scene.panes.length; i++) {
      const p = scene.panes[i], [x0, y0, x1, y1] = p.box, px = (ux - offset(i)) / WIDE, py = uy / cardTall(p);
      if (px >= 0 && px <= 1 && py >= 0 && py <= 1) return { x: x0 + px * (x1 - x0), y: y0 + py * (y1 - y0) };
    }
    return null;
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
    const html = marks.map((m, i) => `<button type="button" class="mark-chip mark-chip--${m.kind}" data-mark="${i}" title="Remove this mark">${MARK_NAMES[m.kind]}<span class="mark-chip__remove"> ×</span></button>`).join('');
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

  // ---------------------------------------------------------------- the frame

  /** The sides of the frame at a position. @param {{x: number, y: number}} p @param {number} near */
  function sides(p, near) {
    if (!scene || !scene.frame) return null;
    const a = place(0, scene.frame[0], scene.frame[1]), b = place(0, scene.frame[2], scene.frame[3]);
    if (p.x < a.x - near || p.x > b.x + near || p.y < a.y - near || p.y > b.y + near) return null;
    const x = Math.abs(p.x - a.x) <= near ? 'left' : Math.abs(p.x - b.x) <= near ? 'right' : '';
    const y = Math.abs(p.y - a.y) <= near ? 'top' : Math.abs(p.y - b.y) <= near ? 'bottom' : '';
    return x || y ? { x, y } : null;
  }

  /** Drag the sides of the frame. @param {{x: number, y: number}} from @param {string} pointer */
  function grab(from, pointer) {
    const grip = sides(from, pointer === 'mouse' ? GRAB.mouse : GRAB.touch);
    if (!grip) return null;
    return {
      /** @param {{x: number, y: number}} p */
      move(p) {
        if (!scene || !scene.frame) return;
        const c = place(0, 0, 0), d = place(0, 1, 1);
        const x = Math.max(0, Math.min(1, (p.x - c.x) / (d.x - c.x))), y = Math.max(0, Math.min(1, (p.y - c.y) / (d.y - c.y)));
        const f = /** @type {Box} */ ([...(dragged || scene.frame)]);
        if (grip.x === 'left') f[0] = Math.min(x, f[2] - MIN);
        if (grip.x === 'right') f[2] = Math.max(x, f[0] + MIN);
        if (grip.y === 'top') f[1] = Math.min(y, f[3] - MIN);
        if (grip.y === 'bottom') f[3] = Math.max(y, f[1] + MIN);
        dragged = f;
      },
      /** @param {boolean} done */
      end(done) {
        const box = dragged;
        dragged = null;
        if (!done || !box || !scene) return;
        scene.frame = box; // until the page has the new drawing
        on.onFrame(/** @type {Box} */ (box.map((v) => Math.round(v * 1e4) / 1e4)));
      },
    };
  }

  /** The px are those of the opened card, however large the drawing is, so that a place is the same in every step. */
  const measuring = createMeasuring(/** @type {HTMLElement} */ (root.querySelector('[data-role="measure"]')), ruler, {
    ready: () => !!scene,
    subject() {
      const card = on.card();
      if (!card) return null;
      const { width: w, height: h } = card.bitmap;
      return { name: card.name, width: w, offset: (p) => boxOffset(p, [-0.5, -0.5, w - 0.5, h - 0.5], 'card', CORNER_RADIUS_RATIO * w) };
    },
    sheets({ scale, left, top }) { // each picture is one
      const card = on.card();
      if (!scene || !card) return [];
      const { width: w, height: h } = card.bitmap;
      return scene.panes.map(({ box: [x0, y0, x1, y1] }, i) => {
        const k = scale * WIDE / ((x1 - x0) * w); // px of the stage per px of the card
        return { view: cardView(left + scale * offset(i) - x0 * w * k, top - y0 * h * k, k), area: [x0 * w - 0.5, y0 * h - 0.5, x1 * w - 0.5, y1 * h - 0.5] };
      });
    },
    texts: { readout: 'Pixel of the opened card under the pointer, also when the drawing is larger, and its distance to the edge of the card, + = outward', off: 'clicks make no marks' },
    draw: () => zoomer.draw(),
    onChange: on.onMeasure,
    toast: on.toast,
  });

  const zoomer = createPanZoom(root, canvas, measuring.wrap({
    // the zoom factor counts the px of the drawing (the largest layer), as in the picker
    get: () => (scene ? { key: scene, ...extent(), pixel: WIDE / Math.max(...scene.panes[0].layers.map((l) => l.image.width)) } : null),
    paint(ctx, v) { if (scene) paintPanes(ctx, scene, v.left, v.top, v.scale); },
    over(ctx) {
      if (scene && scene.frame) paintFrame(ctx, dragged || scene.frame);
      paintMarks();
    },
    onClick(at) {
      const p = locate(at.x, at.y);
      if (p) on.onPoint(p.x, p.y);
    },
    grab,
    cursor(p) {
      const s = sides(p, GRAB.mouse);
      return !s ? '' : s.x && s.y ? ((s.x === 'left') === (s.y === 'top') ? 'nwse-resize' : 'nesw-resize') : s.x ? 'ew-resize' : 'ns-resize';
    },
    ignoreClick: on.ignoreClick,
  }));

  return {
    /** @param {Scene | null} next */
    show(next) {
      const before = scene;
      scene = next && next.panes.length && next.panes.every((p) => p.layers.length) ? next : null;
      if (zoomer.fitted || !scene || !before || before.panes.length !== scene.panes.length) { zoomer.fit(); return; }
      // Moved or zoomed by the user: the same place of the card stays where it is, also if the new
      // picture shows another part of the card.
      const [x0, y0, x1, y1] = before.panes[0].box, [u0, v0, u1] = scene.panes[0].box;
      const { scale, left, top } = zoomer.view;
      const wide = scale * WIDE / (x1 - x0), high = scale * cardTall(before.panes[0]) / (y1 - y0); // of the whole card
      zoomer.place({ left: left + (u0 - x0) * wide, top: top + (v0 - y0) * high, scale: wide * (u1 - u0) / WIDE });
    },
    /** Fit the next picture, for another card. */
    reset() { zoomer.reset(); measuring.reset(); },
    measuring,
    zoom: zoomer.zoom,
    place,
  };
}
