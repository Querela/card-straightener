// @ts-check
/* The pipette on the picture: loupe with the sampled area, the markers of the picked colours, and the darkening of everything but one
 * colour. What is picked, and what is chosen among it, is the matter of colors.js.
 */
import { hexOf, lab } from '../../lib/color-stats.js';
import { createLoupe } from '../../ui/components.js';

/** @typedef {import('./picks.js').Pick} Pick @typedef {import('../stage.js').Place} Place @typedef {import('../../lib/color-stats.js').Triple} Triple */
/** @typedef {{image: CanvasImageSource, width: number, height: number, box: import('../stage.js').Box}} Source the picture that colours come from, and the part of the card that it shows */

const NEAR = 13; // px around a marker
const RADIUS = 11; // of a marker

/** Text that can be read on a colour. @param {Triple} rgb */
export const inkOn = (rgb) => (lab(...rgb)[0] > 55 ? '#000' : '#fff');

/**
 * Enlarged pixels around a place, with the circle of the sampled area. The transform of the context is for `size` px.
 * @param {CanvasRenderingContext2D} ctx @param {number} size @param {Source | null} from @param {{x: number, y: number, d: number}} at place on the card, area in px of the card
 * @param {number} cardWidth px @param {number} fill how much of `size` the circle may take, 0 to 1
 */
export function paintArea(ctx, size, from, { x, y, d }, cardWidth, fill) {
  ctx.fillStyle = '#111';
  ctx.fillRect(0, 0, size, size);
  if (!from) return;
  const [x0, y0, x1, y1] = from.box, k = from.width / (x1 - x0) / cardWidth, wide = Math.max(1, d * k); // px of the source per px of the card
  const zoom = Math.max(0.05, Math.min(size / 14, size * fill / wide)), cx = Math.floor((x - x0) / (x1 - x0) * from.width) + 0.5, cy = Math.floor((y - y0) / (y1 - y0) * from.height) + 0.5;
  ctx.imageSmoothingEnabled = zoom < 1;
  ctx.drawImage(from.image, size / 2 - cx * zoom, size / 2 - cy * zoom, from.width * zoom, from.height * zoom);
  for (const [width, color] of /** @type {[number, string][]} */ ([[3.5, '#000'], [1.5, '#fff']])) {
    ctx.beginPath();
    if (d <= 1) ctx.rect(size / 2 - zoom / 2, size / 2 - zoom / 2, zoom, zoom); else ctx.arc(size / 2, size / 2, wide * zoom / 2, 0, 7);
    ctx.lineWidth = width;
    ctx.strokeStyle = color;
    ctx.stroke();
  }
}

/**
 * @param {HTMLElement} root the .viewer
 * @param {object} on
 * @param {() => boolean} on.picks a click takes a colour now; else it only chooses markers
 * @param {() => ReturnType<typeof import('../stage.js').createStage>} on.stage
 * @param {() => {picks: Pick[], current: number, peek: number, area: number, onMarkers: boolean, hidden: boolean, cardWidth: number}} on.state
 *   peek: a pick pointed at elsewhere, -1 none; onMarkers: a click on a marker chooses it; hidden: no markers, but for the one pointed at elsewhere
 * @param {(at: Place) => {rgb: Triple, mixed: boolean, text: string} | null} on.sample null: nothing there
 * @param {() => Source | null} on.source
 * @param {(i: number) => string} on.about a marker in words
 * @param {(at: Place) => void} on.onPick @param {(i: number) => void} on.onChoose
 * @param {() => {canvas: HTMLCanvasElement, box: import('../stage.js').Box} | null} on.mask what to darken: a picture of a part of the card
 * @returns {import('../stage.js').Tool & {hide: () => void, again: () => void, readonly marker: number}}
 */
export function createPipette(root, on) {
  const label = document.createElement('div');
  label.className = 'pick-label';
  label.hidden = true;
  let over = -1; // the marker under the pointer
  /** @type {[Place, Place | null, string] | null} what the loupe shows */ let last = null;
  /** @type {Place | null} where the text of a marker is */ let told = null;
  let sizing = false; // the area of the marker under the pointer is being changed: the loupe shows it until the pointer leaves the marker

  const loupe = createLoupe(root, (ctx, size, _dpr, /** @type {Place & {d?: number}} */ at, /** @type {Triple | null} */ rgb) => {
    const { area, cardWidth } = on.state();
    paintArea(ctx, size, on.source(), { ...at, d: at.d ?? area }, cardWidth, 0.6);
    if (!rgb) return;
    ctx.beginPath();
    ctx.arc(size / 2, size / 2, size / 2 - 5, 0, 7);
    ctx.lineWidth = 10;
    ctx.strokeStyle = hexOf(rgb);
    ctx.stroke();
  }, { cross: false });
  root.append(label);

  function hide() {
    last = null;
    sizing = false;
    loupe.show(false);
    label.hidden = true;
    if (over >= 0) { over = -1; on.stage().draw(); }
  }

  /** The label below the loupe, or below a marker; inside the picture area. @param {string} text @param {number} x middle @param {number} y top */
  function say(text, x, y) {
    if (label.textContent !== text) label.textContent = text;
    label.hidden = false;
    const half = label.offsetWidth / 2 + 4;
    label.style.transform = `translate(${Math.round(Math.max(half, Math.min(root.clientWidth - half, x)))}px, ${Math.round(Math.min(y, root.clientHeight - label.offsetHeight - 4))}px) translateX(-50%)`;
  }

  /** @param {Place} p @param {Place | null} at @param {string} type of the pointer */
  function magnify(p, at, type) {
    last = [p, at, type];
    const found = at && on.picks() ? on.sample(at) : null;
    loupe.show(!!at && on.picks());
    if (!at || !on.picks()) { label.hidden = true; return; }
    const foot = loupe.place(p, type, { w: root.clientWidth, h: root.clientHeight });
    loupe.draw(at, found && found.rgb);
    say(found ? `${hexOf(found.rgb)} ${found.text}${found.mixed ? ' (mixed)' : ''}` : 'clear, no colour', foot.x, foot.y + 6);
  }

  /** What the marker under the pointer is; while its area changes with the loupe. @param {Place} p */
  function tell(p) {
    told = p;
    loupe.show(sizing);
    if (!sizing) { say(on.about(over), p.x, p.y + 20); return; }
    const pick = on.state().picks[over], foot = loupe.place(p, 'mouse', { w: root.clientWidth, h: root.clientHeight });
    loupe.draw(pick, pick.rgb);
    say(on.about(over), foot.x, foot.y + 6);
  }

  /** Where a pick is on the stage; null if the shown part does not have it. @param {Pick} p */
  function spot(p) {
    const shown = on.stage().shown;
    if (!shown) return null;
    const [x0, y0, x1, y1] = shown.box;
    return p.x < x0 || p.x > x1 || p.y < y0 || p.y > y1 ? null : on.stage().place(0, p.x, p.y);
  }

  /** The marker at a place, the topmost first, -1 none. @param {Place} p */
  function markerAt(p) {
    const { picks, hidden } = on.state();
    if (hidden) return -1;
    for (let i = picks.length - 1; i >= 0; i--) { const q = spot(picks[i]); if (q && Math.hypot(q.x - p.x, q.y - p.y) < NEAR) return i; }
    return -1;
  }

  /** @param {CanvasRenderingContext2D} ctx */
  function drawOver(ctx) {
    const stage = on.stage(), shown = stage.shown, { picks, current, peek, hidden, cardWidth } = on.state(), mask = on.mask();
    if (!shown) return;
    const { box: [x0, , x1], a, b } = shown;

    // everything but the highlighted colour goes dark
    if (mask) {
      const c = stage.place(0, mask.box[0], mask.box[1]), d = stage.place(0, mask.box[2], mask.box[3]);
      ctx.save();
      ctx.beginPath();
      ctx.rect(a.x, a.y, b.x - a.x, b.y - a.y);
      ctx.clip();
      ctx.imageSmoothingEnabled = (d.x - c.x) / mask.canvas.width < 2; // enlarged: whole pixels, as they were counted
      ctx.drawImage(mask.canvas, c.x, c.y, d.x - c.x, d.y - c.y);
      ctx.restore();
    }

    // the sampled area of one pick, then all markers
    const act = picks[over >= 0 ? over : peek >= 0 ? peek : hidden ? -1 : current], place = act && spot(act);
    if (act && place) {
      const r = Math.max(RADIUS + 4, act.d / cardWidth / (x1 - x0) * (b.x - a.x) / 2);
      ctx.setLineDash([5, 4]);
      for (const [width, color] of /** @type {[number, string][]} */ ([[4, 'rgb(0 0 0 / 0.65)'], [2, '#fff']])) { ctx.beginPath(); ctx.arc(place.x, place.y, r, 0, 7); ctx.lineWidth = width; ctx.strokeStyle = color; ctx.stroke(); }
      ctx.setLineDash([]);
    }
    ctx.font = '12px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    picks.forEach((p, i) => {
      const q = hidden && i !== peek ? null : spot(p);
      if (!q) return;
      ctx.beginPath();
      ctx.arc(q.x, q.y, RADIUS, 0, 7);
      ctx.fillStyle = hexOf(p.rgb);
      ctx.fill();
      for (const [width, color] of /** @type {[number, string][]} */ ([[i === current ? 5 : 4, '#000'], [i === current ? 3 : 2, i === current ? '#7aa2ff' : '#fff']])) { ctx.lineWidth = width; ctx.strokeStyle = color; ctx.stroke(); }
      ctx.fillStyle = inkOn(p.rgb);
      ctx.fillText(String(i + 1), q.x, q.y + 0.5);
    });
  }

  return {
    hide,
    /** The loupe or the text of a marker at the same place, after the sampled area has changed. */
    again() { if (last) magnify(...last); else if (over >= 0 && told) { sizing = true; tell(told); } },
    /** The marker under the pointer, -1 none. */
    get marker() { return over; },
    over: drawOver,
    onHover(p, at, held) {
      if (held) { hide(); return; } // the picture moves
      const marker = on.state().onMarkers || !on.picks() ? markerAt(p) : -1;
      if (marker !== over) { over = marker; sizing = false; on.stage().draw(); }
      if (marker < 0) { magnify(p, at, 'mouse'); return; }
      last = null;
      tell(p);
    },
    onLeave: hide,
    onClick(p, at) {
      const marker = on.state().onMarkers || !on.picks() ? markerAt(p) : -1;
      if (marker >= 0) on.onChoose(marker); else if (at && on.picks()) on.onPick(at);
    },
    onTouch() {
      if (!on.picks()) return null;
      /** @type {Place | null} */ let place = null;
      return {
        move(p, at) { place = at; magnify(p, at, 'touch'); },
        end(done) { hide(); if (done && place) on.onPick(place); }, // not done: a second finger, to move and zoom
      };
    },
    cursor: (p, at) => ((on.state().onMarkers || !on.picks()) && markerAt(p) >= 0 ? 'pointer' : at && on.picks() ? 'crosshair' : ''),
  };
}
