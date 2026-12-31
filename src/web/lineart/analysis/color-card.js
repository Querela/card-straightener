// @ts-check
/* The picked colours as a picture: one row each with the sampled area, the colour, its numbers and the closest pen. */

const ROW = 132, HEAD = 96, WIDE = 1180, GAP = 24; // px

/**
 * @param {string} title @param {ReturnType<typeof import('./picks.js').colorsForFile>} list
 * @param {(ctx: CanvasRenderingContext2D, side: number, i: number) => void} paint the place of a colour, as a square at 0, 0
 * @returns {HTMLCanvasElement} on white paper
 */
export function colorCard(title, list, paint) {
  const pens = list.some((c) => c.closest), wide = pens ? WIDE : WIDE - 400;
  const canvas = Object.assign(document.createElement('canvas'), { width: wide, height: HEAD + list.length * ROW + GAP }), ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  /** @param {string} text @param {number} x @param {number} y @param {string} font @param {string} [color] @param {number} [most] px */
  const write = (text, x, y, font, color = '#111', most) => { ctx.font = `${font} system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`; ctx.fillStyle = color; ctx.fillText(text, x, y, most); };
  const box = (/** @type {number} */ x, /** @type {number} */ y, /** @type {number} */ w, /** @type {number} */ h, /** @type {string} */ color) => { ctx.fillStyle = color; ctx.fillRect(x, y, w, h); ctx.strokeStyle = '#999'; ctx.lineWidth = 1; ctx.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1); };
  write(title, GAP, 46, '600 28px', '#111', wide - 2 * GAP);
  write(`${list.length} picked colour${list.length > 1 ? 's' : ''}`, GAP, 76, '18px', '#555');
  if (pens) write('closest pen', 800, 76, '18px', '#555');

  const side = ROW - 20;
  list.forEach((c, i) => {
    const y = HEAD + i * ROW;
    write(String(c.number), GAP, y + side / 2 + 9, '600 26px');
    ctx.save();
    ctx.translate(76, y);
    ctx.beginPath();
    ctx.rect(0, 0, side, side);
    ctx.clip();
    paint(ctx, side, i);
    ctx.restore();
    box(76 + side + 12, y, 190, side, c.hex);
    const x = 76 + side + 12 + 190 + GAP;
    write(`${c.hex}  ${c.name}`, x, y + 30, '600 24px', '#111', 350);
    write(`RGB ${c.rgb.join(', ')}`, x, y + 60, '18px', '#444');
    write(`HSL ${c.hsl[0]}°, ${c.hsl[1]} %, ${c.hsl[2]} %   L ${c.lightness}`, x, y + 85, '18px', '#444');
    if (c.mixed) write(`mixed: ${c.mixed.map((m) => m.hex).join(' and ')}`, x, y + 109, '18px', '#a04000', 350);
    if (!c.closest) return;
    box(800, y, 90, side, c.closest.hex);
    write([c.closest.code, c.closest.name].filter(Boolean).join(' '), 906, y + 30, '600 22px', '#111', 250);
    write(`${c.closest.match} % match`, 906, y + 60, '18px', '#444');
    write(c.closest.from, 906, y + 85, '16px', '#777', 250);
  });
  return canvas;
}
