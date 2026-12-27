// @ts-check
/* The picture of the card info page: the card with a box for each entry, their labels, and everything but the
 * chosen entry faded out. Moving and zooming: ../ui/stage.js.
 */
import { createPanZoom } from '../ui/stage.js';
import { atBoxes, beside } from './labels.js';
import { GROUPS, labelText } from './values.js';

/** @typedef {import('./values.js').Entry} Entry */
/** @typedef {{image: ImageBitmap, entries: Entry[], hidden: Set<string>, chosen: number, labels: boolean, width: number}} Scene chosen: index of an entry, -1 for none; width: factor of the lines */

const NARROW = 620; // px of the stage; below that the labels are at the boxes instead of beside the card
const NEAR = 6; // px around a small box that still belong to it
const FONT = 12; // px

/**
 * @param {HTMLElement} root the .viewer
 * @param {{onChoose: (i: number) => void, ignoreClick: () => boolean}} on onChoose: an entry was clicked, -1 for none
 */
export function createStage(root, on) {
  const canvas = /** @type {HTMLCanvasElement} */ (root.querySelector('canvas'));
  /** @type {Scene | null} */ let scene = null;
  let hovered = -1;
  /** @type {{i: number, x: number, y: number, w: number, h: number}[]} */ let drawn = []; // labels, for clicks
  const style = getComputedStyle(document.documentElement);
  const colors = Object.fromEntries(GROUPS.map((g) => [g.value, style.getPropertyValue(g.color)]));
  const ACCENT = style.getPropertyValue('--color-accent'), DARK = 'rgb(13 14 17 / 0.88)';

  /** What has a box now: the chosen entry alone, else all that are not hidden. */
  function visible() {
    if (!scene) return [];
    const { entries, hidden, chosen } = scene;
    return entries.flatMap((e, i) => (e.box && (chosen >= 0 ? i === chosen : !hidden.has(e.id)) ? [i] : []));
  }

  /** The card in the stage. */
  function card() {
    const { image } = /** @type {Scene} */ (scene), { scale, left, top } = zoomer.view;
    return { x: left, y: top, w: image.width * scale, h: image.height * scale };
  }

  /** The box of an entry in the stage. @param {number} i */
  function rect(i) {
    const { x, y, w, h } = card(), [x0, y0, x1, y1] = /** @type {import('./values.js').Box} */ (/** @type {Scene} */ (scene).entries[i].box);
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
        const name = aside || !t.value ? t.name : '', value = t.value, gap = name && value ? 5 : 0;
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

  const zoomer = createPanZoom(root, canvas, {
    get: () => (scene ? { key: scene.image, w: scene.image.width, h: scene.image.height, pixel: 1 } : null),
    paint(ctx, { scale, left, top }) {
      const { image } = /** @type {Scene} */ (scene);
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(image, left, top, image.width * scale, image.height * scale);
    },
    over(ctx) {
      drawn = [];
      if (!scene) return;
      const { chosen, labels, entries } = scene;
      if (chosen >= 0 && entries[chosen].box) { // all but the chosen one fades out
        const r = rect(chosen), c = card();
        ctx.fillStyle = 'rgb(13 14 17 / 0.78)';
        ctx.beginPath();
        if (!entries[chosen].around) ctx.rect(c.x, c.y, c.w, c.h);
        ctx.rect(r.x, r.y, r.w, r.h);
        ctx.fill('evenodd');
      }
      const which = visible();
      for (const i of which) if (i !== hovered) paintBox(ctx, i, i === chosen);
      if (which.includes(hovered)) paintBox(ctx, hovered, true);
      if (labels) paintLabels(ctx, which, root.clientWidth >= NARROW);
      else paintLabels(ctx, which.filter((i) => i === hovered || i === chosen), false);
    },
    room: () => (scene?.labels && root.clientWidth >= NARROW ? 150 : 0),
    onClick: (p) => on.onChoose(find(p)),
    cursor(p) {
      const i = find(p);
      if (i !== hovered) { hovered = i; zoomer.draw(); }
      return i >= 0 ? 'pointer' : 'default';
    },
    onLeave() { if (hovered >= 0) { hovered = -1; zoomer.draw(); } },
    ignoreClick: on.ignoreClick,
  });

  return {
    /** @param {Scene | null} next */
    show(next) {
      const refit = zoomer.fitted && (!scene || !next || scene.image !== next.image || scene.labels !== next.labels);
      if (!next || !scene || scene.entries !== next.entries) hovered = -1;
      scene = next;
      if (refit) zoomer.fit(); else zoomer.draw();
    },
    /** Mark an entry, as with the mouse over it. @param {number} i */
    hover(i) { if (i !== hovered) { hovered = i; zoomer.draw(); } },
    fit: zoomer.fit,
    zoom: zoomer.zoom,
    reset: zoomer.reset,
    rect,
    get labels() { return drawn; },
    get hovered() { return hovered; },
  };
}
