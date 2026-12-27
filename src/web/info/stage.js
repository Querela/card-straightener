// @ts-check
/* The picture of the card info page: the card with a box for each entry, their labels, and everything but the
 * chosen entry faded out. While editing (plan 35), nothing is faded out, and the chosen box has handles: only this one
 * can be dragged, as a drag anywhere else moves the picture. Moving and zooming: ../ui/stage.js.
 */
import { createLoupe } from '../ui/components.js';
import { CORNER_RADIUS_RATIO } from '../lib/bend.js';
import { boxOffset } from '../lib/measure.js';
import { cardView, createMeasuring } from '../ui/measure.js';
import { createPanZoom } from '../ui/stage.js';
import { dragBox, sameBox } from './edits.js';
import { atBoxes, beside } from './labels.js';
import { GROUPS, labelText } from './values.js';

/** @typedef {import('./values.js').Entry} Entry */
/** @typedef {{name: string, image: ImageBitmap, entries: Entry[], hidden: Set<string>, chosen: number, labels: boolean, width: number, editing: boolean, part: Part}} Scene chosen: index of an entry, -1 for none; width: factor of the lines; part: of the chosen box, that the arrow keys move */
/** @typedef {import('./edits.js').Part} Part */
/** @typedef {import('./values.js').Box} Box */

export const NARROW = 620; // px of the stage; below that the labels are at the boxes instead of beside the card
const NEAR = 6; // px around a small box that still belong to it
const GRAB = { mouse: 8, touch: 22 }; // px around a side of the chosen box
const HANDLE = 8, ROOMY = 36; // px: a handle; the side of a box from which it has one in its middle, too
const FONT = 12; // px
export const WHOLE = /** @type {Part} */ ({ x: 0, y: 0 });

/**
 * @param {HTMLElement} root the .viewer @param {HTMLButtonElement} ruler the button of the measuring panel
 * @param {{onChoose: (i: number) => void, onPart: (part: Part) => void, onBox: (i: number, box: Box, part: Part) => void, onDraw: () => void, onMeasure: () => void, toast: (text: string, kind: 'ok' | 'error' | 'info') => void, ignoreClick: () => boolean}} on
 *   onChoose: an entry was clicked, -1 for none; onPart: a handle of the chosen box, or the box itself; onBox: it was dragged;
 *   onDraw: the picture, its place or a box has changed; onMeasure: something of the measuring has changed
 */
export function createStage(root, ruler, on) {
  const canvas = /** @type {HTMLCanvasElement} */ (root.querySelector('canvas'));
  /** @type {Scene | null} */ let scene = null;
  let hovered = -1;
  /** @type {{i: number, x: number, y: number, w: number, h: number}[]} */ let drawn = []; // labels, for clicks
  /** The box while it is dragged; `done`: until the page shows the result. @type {{i: number, box: Box, part: Part, done: boolean} | null} */ let drag = null;
  let pointerType = 'mouse';
  const style = getComputedStyle(document.documentElement);
  const colors = Object.fromEntries(GROUPS.map((g) => [g.value, style.getPropertyValue(g.color)]));
  const ACCENT = style.getPropertyValue('--color-accent'), DARK = 'rgb(13 14 17 / 0.88)';

  /** What has a box now: the chosen entry alone, else all that are not hidden. */
  function visible() {
    if (!scene) return [];
    const { entries, hidden, chosen, editing } = scene;
    return entries.flatMap((e, i) => (e.box && (chosen >= 0 && !editing ? i === chosen : i === chosen || !hidden.has(e.id)) ? [i] : []));
  }

  /** The card in the stage. @param {import('../ui/stage.js').View} [view] */
  function card({ scale, left, top } = zoomer.view) {
    const { image } = /** @type {Scene} */ (scene);
    return { x: left, y: top, w: image.width * scale, h: image.height * scale };
  }

  /** The box of an entry, also while it is dragged. @param {number} i */
  const boxOf = (i) => (drag && drag.i === i ? drag.box : /** @type {Box} */ (/** @type {Scene} */ (scene).entries[i].box));

  /** The same in the stage. @param {number} i */
  function rect(i) {
    return place(boxOf(i));
  }

  /** @param {Box} box in the stage @param {import('../ui/stage.js').View} [view] */
  function place([x0, y0, x1, y1], view) {
    const { x, y, w, h } = card(view);
    return { x: x + x0 * w, y: y + y0 * h, w: (x1 - x0) * w, h: (y1 - y0) * h };
  }

  /** The entry at a place: of boxes in each other the smallest. @param {{x: number, y: number}} p */
  function find(p) {
    const label = drawn.find((d) => p.x >= d.x && p.x <= d.x + d.w && p.y >= d.y && p.y <= d.y + d.h);
    if (label) return label.i;
    let best = -1, least = Infinity;
    for (const i of visible()) {
      const r = rect(i);
      if (/** @type {Scene} */ (scene).entries[i].around) { // counts for the rim of the card, and less than anything on it
        const c = card(), inner = p.x > r.x + NEAR && p.x < r.x + r.w - NEAR && p.y > r.y + NEAR && p.y < r.y + r.h - NEAR;
        if (best < 0 && !inner && p.x >= c.x && p.x <= c.x + c.w && p.y >= c.y && p.y <= c.y + c.h) best = i;
        continue;
      }
      const inside = p.x >= r.x - NEAR && p.x <= r.x + r.w + NEAR && p.y >= r.y - NEAR && p.y <= r.y + r.h + NEAR;
      if (inside && r.w * r.h < least) { best = i; least = r.w * r.h; }
    }
    return best;
  }

  // ---------------------------------------------------------------- editing: the chosen box

  /** Its side or corner at a place, or the whole box; null outside. @param {{x: number, y: number}} p @param {number} near @returns {Part | null} */
  function partAt(p, near) {
    if (!scene || !scene.editing || scene.chosen < 0 || !scene.entries[scene.chosen].box) return null;
    const r = rect(scene.chosen);
    if (p.x < r.x - near || p.x > r.x + r.w + near || p.y < r.y - near || p.y > r.y + r.h + near) return null;
    /** Inside a small box the sides leave a third for the middle. @param {number} low @param {number} high @returns {-1 | 0 | 1} */
    const side = (low, high) => { const inside = Math.min(near, (high + low) / 3); return low <= inside && low <= high ? -1 : high <= inside ? 1 : 0; };
    const part = { x: side(p.x - r.x, r.x + r.w - p.x), y: side(p.y - r.y, r.y + r.h - p.y) };
    return scene.entries[scene.chosen].around && !part.x && !part.y ? null : part; // the border has nothing inside
  }

  /** Drag the chosen box, always from where it was at the start. @param {{x: number, y: number}} from @param {string} pointer */
  function grab(from, pointer) {
    pointerType = pointer;
    const part = partAt(from, pointer === 'touch' ? GRAB.touch : GRAB.mouse);
    if (!part || !scene) return null;
    const i = scene.chosen, e = scene.entries[i], start = /** @type {Box} */ (e.box), list = scene.entries;
    /** @type {typeof drag} */ let mine = null;
    return {
      /** @param {{x: number, y: number}} p @param {import('../ui/stage.js').Keys} keys */
      move(p, keys) {
        if (!scene || scene.entries !== list) return; // another card
        const c = card();
        mine = drag = { i, part, done: false, box: dragBox(start, part, (p.x - from.x) / c.w, (p.y - from.y) / c.h, scene.image.width / scene.image.height, { lock: keys.shift, mirror: keys.ctrl, border: e.around }) };
        loupe.place(p, pointer, { w: root.clientWidth, h: root.clientHeight });
        loupe.draw(focus(mine, p));
        loupe.show(true);
      },
      /** @param {boolean} done */
      end(done) {
        loupe.show(false);
        if (!mine || drag !== mine) return;
        if (!done) { drag = null; return; }
        mine.done = true;
        on.onBox(i, mine.box, part);
      },
    };
  }

  /** The place that the magnifier shows: the dragged side or corner, of a moved box the corner next to the pointer. @param {NonNullable<typeof drag>} d @param {{x: number, y: number}} p */
  function focus({ box, part }, p) {
    const r = place(box), whole = !part.x && !part.y;
    /** @param {number} at @param {number} low @param {number} high @param {-1 | 0 | 1} side */
    const pick = (at, low, high, side) => (side < 0 || (whole && at < (low + high) / 2) ? low : side > 0 || whole ? high : Math.max(low, Math.min(high, at)));
    return { x: pick(p.x, r.x, r.x + r.w, part.x), y: pick(p.y, r.y, r.y + r.h, part.y) };
  }

  const loupe = createLoupe(root, (ctx, size, _dpr, /** @type {{x: number, y: number}} */ at) => {
    if (!scene || !drag) return;
    const c = card(), r = place(drag.box), k = Math.max(4, 2 / zoomer.view.scale); // px of the picture at least twice as large
    const x = (/** @type {number} */ v) => size / 2 + (v - at.x) * k, y = (/** @type {number} */ v) => size / 2 + (v - at.y) * k;
    ctx.imageSmoothingEnabled = zoomer.view.scale * k < 3;
    ctx.drawImage(scene.image, x(c.x), y(c.y), c.w * k, c.h * k);
    ctx.strokeStyle = ACCENT;
    ctx.lineWidth = 1.5;
    ctx.strokeRect(x(r.x), y(r.y), r.w * k, r.h * k);
  });

  /** The recognised place as a dashed line, if the box is somewhere else. @param {CanvasRenderingContext2D} ctx @param {number} i */
  function paintOriginal(ctx, i) {
    const e = /** @type {Scene} */ (scene).entries[i], original = e.edited ? e.original : e.box;
    if (original && !sameBox(original, drag ? drag.box : e.box)) {
      const o = place(original);
      ctx.setLineDash([5, 4]);
      for (const [color, width] of /** @type {[string, number][]} */ ([['rgb(0 0 0 / 0.7)', 3], ['#fff', 1.2]])) {
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.strokeRect(o.x, o.y, o.w, o.h);
      }
      ctx.setLineDash([]);
    }
  }

  /** The part that the arrow keys move is filled. @param {CanvasRenderingContext2D} ctx @param {number} i */
  function paintHandles(ctx, i) {
    const r = rect(i), part = drag ? drag.part : /** @type {Scene} */ (scene).part;
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = ACCENT;
    for (const x of [-1, 0, 1]) {
      for (const y of [-1, 0, 1]) {
        if ((!x && !y) || (!x && r.w < ROOMY) || (!y && r.h < ROOMY)) continue;
        const at = { x: r.x + r.w * (x + 1) / 2 - HANDLE / 2, y: r.y + r.h * (y + 1) / 2 - HANDLE / 2 };
        ctx.fillStyle = part.x === x && part.y === y ? ACCENT : DARK;
        ctx.fillRect(at.x, at.y, HANDLE, HANDLE);
        ctx.strokeRect(at.x, at.y, HANDLE, HANDLE);
      }
    }
  }

  /** @param {CanvasRenderingContext2D} ctx @param {number} i @param {boolean} marked */
  function paintBox(ctx, i, marked) {
    const { x, y, w, h } = rect(i), width = (marked ? 3 : 2) * /** @type {Scene} */ (scene).width;
    ctx.lineWidth = width + 2;
    ctx.strokeStyle = 'rgb(0 0 0 / 0.55)'; // visible on any picture
    ctx.strokeRect(x, y, w, h);
    ctx.lineWidth = width;
    ctx.strokeStyle = marked ? ACCENT : colors[/** @type {Scene} */ (scene).entries[i].group];
    ctx.strokeRect(x, y, w, h);
  }

  /**
   * The labels of some boxes.
   *
   * Flow:
   *   1. How wide each text is. At the boxes there is little room: the value alone, for texts the name.
   *   2. Where they go. Labels of boxes that are out of sight are left out.
   *   3. Draw the lines first, then the labels over them.
   * @param {CanvasRenderingContext2D} ctx @param {number[]} which @param {boolean} aside beside the card
   */
  function paintLabels(ctx, which, aside) {
    // 1. The texts.
    const s = /** @type {Scene} */ (scene), stage = { w: root.clientWidth, h: root.clientHeight }, height = aside ? 24 : 17, pad = aside ? 8 : 4;
    ctx.font = `${FONT}px ${style.getPropertyValue('--font')}`;
    ctx.textBaseline = 'middle';
    const items = which.map((i) => ({ i, box: rect(i), ...labelText(s.entries[i]) }))
      .filter(({ box }) => box.x + box.w > 0 && box.y + box.h > 0 && box.x < stage.w && box.y < stage.h)
      .map((t) => {
        const name = (aside || !t.value ? t.name : '') + (s.entries[t.i].edited ? ' ✎' : ''), value = t.value, gap = name && value ? 5 : 0;
        const nameWidth = name ? ctx.measureText(name).width : 0;
        return { ...t, name, value, at: nameWidth + gap, w: Math.ceil(nameWidth + gap + ctx.measureText(value).width + 2 * pad) };
      });

    // 2. The places.
    const places = aside ? beside(items, card(), stage, height) : atBoxes(items, stage, height);
    drawn = items.map(({ i }, k) => ({ i, x: places[k].x, y: places[k].y, w: places[k].w, h: height }));

    // 3. Drawing.
    ctx.lineWidth = 1.5 * s.width;
    for (const [k, p] of places.entries()) {
      if (!('line' in p)) continue;
      const [x0, y0, x1, y1] = /** @type {number[]} */ (p.line);
      ctx.strokeStyle = colors[s.entries[items[k].i].group];
      ctx.beginPath();
      ctx.moveTo(x0, y0);
      ctx.lineTo(x1, y1);
      ctx.stroke();
    }
    for (const [k, t] of items.entries()) {
      const p = places[k], marked = t.i === hovered || t.i === s.chosen;
      ctx.fillStyle = DARK;
      ctx.strokeStyle = marked ? ACCENT : colors[s.entries[t.i].group];
      ctx.lineWidth = marked ? 2 : 1;
      ctx.beginPath();
      ctx.roundRect(p.x, p.y, p.w, height, aside ? 5 : 3);
      ctx.fill();
      ctx.stroke();
      const y = p.y + height / 2 + 0.5;
      ctx.fillStyle = aside ? style.getPropertyValue('--color-muted') : '#fff';
      ctx.fillText(t.name, p.x + pad, y);
      ctx.fillStyle = '#fff';
      ctx.fillText(t.value, p.x + pad + t.at, y);
    }
  }

  /** Distances are to the chosen box, else to the edge of the card. */
  const measuring = createMeasuring(/** @type {HTMLElement} */ (root.querySelector('[data-role="measure"]')), ruler, {
    ready: () => !!scene,
    subject() {
      if (!scene) return null;
      const { name, image: { width: w, height: h }, entries, chosen } = scene, box = chosen >= 0 && entries[chosen].box ? boxOf(chosen) : null;
      return { name, width: w, offset: (p) => (box ? boxOffset(p, [box[0] * w - 0.5, box[1] * h - 0.5, box[2] * w - 0.5, box[3] * h - 0.5], entries[chosen].label)
        : boxOffset(p, [-0.5, -0.5, w - 0.5, h - 0.5], 'card', CORNER_RADIUS_RATIO * w)) };
    },
    sheets: (view) => (scene ? [{ view: cardView(view.left, view.top, view.scale), area: [-0.5, -0.5, scene.image.width - 0.5, scene.image.height - 0.5] }] : []),
    marks(ctx, view) { // plain boxes, without labels and handles
      for (const i of visible()) {
        const r = place(boxOf(i), view);
        ctx.strokeStyle = i === scene?.chosen ? ACCENT : colors[/** @type {Scene} */ (scene).entries[i].group];
        ctx.lineWidth = 1.5;
        ctx.strokeRect(r.x, r.y, r.w, r.h);
      }
    },
    texts: { readout: 'Pixel of the picture under the pointer and its distance to the chosen box, else to the edge of the card, + = outward', off: 'clicks choose no box' },
    draw: () => zoomer.draw(),
    onChange() { if (measuring.on) hovered = -1; on.onMeasure(); },
    toast: on.toast,
  });

  const zoomer = createPanZoom(root, canvas, measuring.wrap({
    get: () => (scene ? { key: scene.image, w: scene.image.width, h: scene.image.height, pixel: 1 } : null),
    paint(ctx, { scale, left, top }) {
      const { image } = /** @type {Scene} */ (scene);
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(image, left, top, image.width * scale, image.height * scale);
    },
    over(ctx) {
      drawn = [];
      on.onDraw();
      if (!scene) return;
      const { chosen, labels, entries, editing } = scene;
      if (chosen >= 0 && entries[chosen].box && !editing) { // all but the chosen one fades out
        const r = rect(chosen), c = card();
        ctx.fillStyle = 'rgb(13 14 17 / 0.78)';
        ctx.beginPath();
        if (!entries[chosen].around) ctx.rect(c.x, c.y, c.w, c.h);
        ctx.rect(r.x, r.y, r.w, r.h);
        ctx.fill('evenodd');
      }
      const which = visible();
      if (editing && which.includes(chosen)) paintOriginal(ctx, chosen); // under the box: only what has moved is seen
      for (const i of which) if (i !== hovered) paintBox(ctx, i, i === chosen);
      if (which.includes(hovered)) paintBox(ctx, hovered, true);
      if (editing && which.includes(chosen)) paintHandles(ctx, chosen);
      if (labels) paintLabels(ctx, which, root.clientWidth >= NARROW);
      else paintLabels(ctx, which.filter((i) => i === hovered || (i === chosen && !editing)), false); // while editing it would cover the handles
    },
    room: () => (scene?.labels && root.clientWidth >= NARROW ? 150 : 0),
    onClick(p) {
      const part = partAt(p, pointerType === 'touch' ? GRAB.touch : GRAB.mouse), i = part && (part.x || part.y) ? -1 : find(p);
      if (part && (i < 0 || i === scene?.chosen)) on.onPart(part); else on.onChoose(i);
    },
    grab,
    cursor(p) {
      const part = partAt(p, GRAB.mouse);
      if (part && (part.x || part.y)) {
        if (hovered >= 0) { hovered = -1; zoomer.draw(); }
        return !part.y ? 'ew-resize' : !part.x ? 'ns-resize' : part.x === part.y ? 'nwse-resize' : 'nesw-resize';
      }
      const i = find(p);
      if (i !== hovered) { hovered = i; zoomer.draw(); }
      return part && i === scene?.chosen ? 'move' : i >= 0 ? 'pointer' : 'default';
    },
    onLeave() { if (hovered >= 0) { hovered = -1; zoomer.draw(); } },
    ignoreClick: on.ignoreClick,
  }));

  return {
    /** @param {Scene | null} next */
    show(next) {
      const refit = zoomer.fitted && (!scene || !next || scene.image !== next.image || scene.labels !== next.labels);
      if (!next || !scene || scene.entries !== next.entries) { hovered = -1; drag = null; }
      if (drag?.done) drag = null;
      scene = next;
      if (refit) zoomer.fit(); else zoomer.draw();
    },
    /** Mark an entry, as with the mouse over it. @param {number} i */
    hover(i) { if (i !== hovered) { hovered = i; zoomer.draw(); } },
    fit: zoomer.fit,
    zoom: zoomer.zoom,
    /** For another card. */
    reset() { zoomer.reset(); measuring.reset(); },
    measuring,
    boxOf,
    card,
    rect,
    /** The part of the card that is seen, as a box that may reach over it. @returns {Box} */
    seen() { const c = card(); return [-c.x / c.w, -c.y / c.h, (root.clientWidth - c.x) / c.w, (root.clientHeight - c.y) / c.h]; },
    get dragging() { return zoomer.dragging; },
    get labels() { return drawn; },
    get hovered() { return hovered; },
  };
}
