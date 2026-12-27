// @ts-check
/* Where the labels of the boxes go: beside the card with a line to the box, or on a narrow screen at the box itself.
 * Only numbers, no canvas. All in px of the stage.
 */

/** @typedef {{x: number, y: number, w: number, h: number}} Rect */

/**
 * Labels one below the other, each as near as possible to its own height without lying on another one.
 * @param {number[]} wanted middle of each label, ascending @param {number} height of a label with its gap @param {number} low @param {number} high limits
 * @returns {number[]} the middles
 */
export function spread(wanted, height, low, high) {
  // Neighbours that would overlap are joined to a block, which lies at the mean of what its labels want.
  /** @type {{sum: number, n: number}[]} */ const blocks = [];
  const first = (/** @type {{sum: number, n: number}} */ b) => Math.max(low, Math.min(high - (b.n - 1) * height, b.sum / b.n));
  for (const y of wanted) {
    blocks.push({ sum: y, n: 1 });
    while (blocks.length > 1) {
      const b = blocks[blocks.length - 1], a = blocks[blocks.length - 2];
      if (first(a) + a.n * height <= first(b)) break;
      blocks.splice(-2, 2, { sum: a.sum + b.sum - b.n * a.n * height, n: a.n + b.n });
    }
  }
  return blocks.flatMap((b) => Array.from({ length: b.n }, (_, i) => first(b) + i * height));
}

/**
 * Labels left and right of the card.
 * @param {{box: Rect, w: number}[]} items the box of each entry, and the width of its label @param {Rect} card
 * @param {{w: number, h: number}} stage @param {number} height of a label
 * @returns {{x: number, y: number, w: number, h: number, line: [number, number, number, number]}[]} in the order of `items`
 */
export function beside(items, card, stage, height) {
  const GAP = 4, AWAY = 22, EDGE = 6, CENTRE = 0.05;
  const out = /** @type {ReturnType<typeof beside>} */ (new Array(items.length));
  const middle = card.x + card.w / 2;
  // What lies in the middle goes to the side with fewer labels.
  const sides = { left: /** @type {number[]} */ ([]), right: /** @type {number[]} */ ([]) };
  const across = [];
  for (const [i, { box }] of items.entries()) {
    const off = box.x + box.w / 2 - middle;
    if (Math.abs(off) < card.w * CENTRE) across.push(i);
    else if (off < 0) sides.left.push(i);
    else sides.right.push(i);
  }
  for (const i of across) (sides.left.length <= sides.right.length ? sides.left : sides.right).push(i);
  const at = (/** @type {number} */ i) => items[i].box.y + items[i].box.h / 2;
  for (const [side, list] of Object.entries(sides)) {
    list.sort((a, b) => at(a) - at(b));
    const ys = spread(list.map(at), height + GAP, EDGE + height / 2, stage.h - EDGE - height / 2);
    list.forEach((i, k) => {
      const { box, w } = items[i], left = side === 'left';
      // Zoomed in, the card's sides are out of sight: then the label lies at the edge of the stage, on the card.
      const x = left ? Math.max(EDGE, card.x - AWAY - w) : Math.min(stage.w - EDGE - w, card.x + card.w + AWAY);
      out[i] = { x, y: ys[k] - height / 2, w, h: height, line: [left ? x + w : x, ys[k], left ? box.x : box.x + box.w, at(i)] };
    });
  }
  return out;
}

/** @param {Rect} a @param {Rect} b the area that they share */
const shared = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

/**
 * Small labels at the boxes: below, above or inside, where they cover the least of other labels, and then of the small boxes.
 * @param {{box: Rect, w: number}[]} items @param {{w: number, h: number}} stage @param {number} height @returns {Rect[]}
 */
export function atBoxes(items, stage, height) {
  /** @type {Rect[]} */ const out = [];
  for (const { box, w } of items) {
    const right = box.x + box.w - w;
    const places = [[box.x, box.y + box.h], [box.x, box.y - height], [right, box.y + box.h], [right, box.y - height], [box.x, box.y], [right, box.y + box.h - height], [box.x + (box.w - w) / 2, box.y + (box.h - height) / 2]]
      .map(([x, y]) => ({ x: Math.max(2, Math.min(stage.w - w - 2, x)), y: Math.max(2, Math.min(stage.h - height - 2, y)), w, h: height }));
    // A large box, such as the art window, may be covered: it is seen anyway.
    const others = items.filter((o) => o.box.h < 3 * height).map((o) => o.box);
    const cost = places.map((p) => out.reduce((sum, o) => sum + 4 * shared(p, o), 0) + others.reduce((sum, o) => sum + shared(p, o), 0));
    out.push(places[cost.indexOf(Math.min(...cost))]);
  }
  return out;
}
