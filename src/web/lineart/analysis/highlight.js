// @ts-check
/* Highlighting one kind of area in the picture Card layout. The areas are read from its SVG, so that they are the same as in the picture. */

const DIM = 'rgb(0 0 0 / 0.72)';
/** @typedef {{x: number, y: number, w: number, h: number, color: string}} Rect */

/** The areas of the SVG, lower ones first, without DOM (tested in Node). @param {string} svg @returns {{size: [number, number], rects: Rect[]}} */
export function areasOf(svg) {
  const [, w, h] = /viewBox="0 0 (\d+) (\d+)"/.exec(svg) || ['', '1', '1'];
  const rects = [...svg.matchAll(/<rect id="[^"]*" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#\w+)"/g)];
  return { size: [Number(w), Number(h)], rects: rects.map(([, x, y, wide, high, color]) => ({ x: Number(x), y: Number(y), w: Number(wide), h: Number(high), color })) };
}

/** What to lay over the picture so that only the areas of one colour stay bright; null if there are none. @param {string} svg @param {string} color @returns {HTMLCanvasElement | null} */
export function coverOf(svg, color) {
  const { size: [width, height], rects } = areasOf(svg);
  if (!rects.some((r) => r.color === color)) return null;
  const canvas = Object.assign(document.createElement('canvas'), { width, height }), ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
  ctx.fillStyle = DIM;
  for (const { x, y, w, h, color: own } of rects) { // an area hides what lies below it
    ctx.clearRect(x, y, w, h);
    if (own !== color) ctx.fillRect(x, y, w, h);
  }
  return canvas;
}
