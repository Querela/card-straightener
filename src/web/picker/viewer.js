// @ts-check
/* The image canvas: view transform, scene drawing, gestures, loupe, trash zone, minimap.
 * Image coordinates follow the pipeline (OpenCV): pixel i has its centre at coordinate i,
 * so the bitmap is drawn at (-0.5, -0.5).
 */
import { clipLine } from '../lib/geometry.js';
import { createMinimap } from '../lib/minimap.js';
import { createWheelReader } from '../lib/wheel.js';
import { createLoupe } from '../ui/components.js';
import { drawCrossGuides, drawGrid, drawMeasure, lineText, outlinedText, snapView, toImage, toScreen } from '../ui/measure.js';
import { expectedSide, sideAngles, sideParallels } from './helpers.js';
import {
  canHelp, cardOf, constrainMeasure, CORNER_EDGES, cornerFilled, cornerFor, cornerPie, CORNERS, derive, deriveBend, describe, EDGES, helperSides, mainCount,
  measureLive, measureReference, placesCorner, snapPoint,
} from './picker.js';

/** @typedef {{x: number, y: number}} Point */
/** @typedef {{scale: number, tx: number, ty: number}} View  screen = image * scale + t (CSS px) */
/** @typedef {{kind: 'point', edge: string, id: number, x: number, y: number, sample?: boolean} | {kind: 'corner' | 'arc', name: string, x: number, y: number}} Hit */

const MIN_SCALE = 0.02, MAX_SCALE = 40;
const DRAG_SLOP = { mouse: 4, pen: 6, touch: 8 };
const HIT_RADIUS = { mouse: 10, pen: 14, touch: 22 };
const SNAP_REACH = 10; // screen px

// ==========================================================================
// Section: view math
// ==========================================================================

/** View that fits the image into a box with some padding. @returns {View} */
function fitView(/** @type {number} */ iw, /** @type {number} */ ih, /** @type {number} */ bw, /** @type {number} */ bh, pad = 16) {
  const scale = Math.max(MIN_SCALE, Math.min((bw - 2 * pad) / iw, (bh - 2 * pad) / ih));
  return { scale, tx: (bw - iw * scale) / 2 + 0.5 * scale, ty: (bh - ih * scale) / 2 + 0.5 * scale };
}

/** Zoom by `factor` keeping the screen point `s` fixed. @param {View} v @param {number} factor @param {Point} s @returns {View} */
function zoomAt(v, factor, s) {
  const scale = Math.min(MAX_SCALE, Math.max(MIN_SCALE, v.scale * factor));
  const f = scale / v.scale;
  return { scale, tx: s.x - (s.x - v.tx) * f, ty: s.y - (s.y - v.ty) * f };
}

// ==========================================================================
// Section: scene — everything drawn on the canvas (also used by the loupe)
// ==========================================================================

/** Edge and UI colours from the CSS custom properties (one palette for CSS and canvas). */
function readColors() {
  const cs = getComputedStyle(document.documentElement);
  const v = (/** @type {string} */ name, /** @type {string} */ dflt) => cs.getPropertyValue(name).trim() || dflt;
  return {
    top: v('--edge-top', '#ff5d5d'), right: v('--edge-right', '#4fc3f7'),
    bottom: v('--edge-bottom', '#ffd54f'), left: v('--edge-left', '#81c784'),
    quad: v('--color-quad', '#ffffff'), bad: v('--color-bad', '#ff4d4d'),
    hint: v('--color-hint', '#e0e0ff'), text: v('--color-text', '#f2f2f2'),
    ok: v('--color-ok', '#4caf50'), warn: v('--color-warn', '#ffb300'),
  };
}

/**
 * @param {CanvasRenderingContext2D} ctx
 * @param {View} v
 * @param {{w: number, h: number, dpr: number}} box CSS size of the target
 * @param {any} env {state, derived, image, overlays, colors, loupe?, drag?, photoAlpha? (overrides the photo layer), extra? and snapped? (see drawHelpers)}
 */
function drawScene(ctx, v, box, env) {
  v = snapView(v, box.dpr); // photo, grid and points move together, in whole device pixels
  const { state: s, derived: d, image, colors: C } = env;
  ctx.setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
  ctx.clearRect(0, 0, box.w, box.h);
  if (!image || !s.image) return;
  const W = s.image.width, H = s.image.height;

  // image and layers, in image space
  ctx.save();
  ctx.setTransform(box.dpr * v.scale, 0, 0, box.dpr * v.scale, box.dpr * v.tx, box.dpr * v.ty);
  ctx.imageSmoothingEnabled = v.scale < 2; // show real pixels when zoomed in
  // the photo is a layer too (on, opacity): dimmed, the debug layers stand out against the background
  const photo = (s.layers && s.layers.photo) || { on: true, opacity: 1 };
  const photoAlpha = env.photoAlpha ?? (photo.on ? photo.opacity : 0);
  if (photoAlpha > 0) {
    ctx.globalAlpha = photoAlpha;
    ctx.drawImage(image, -0.5, -0.5, W, H);
  }
  for (const o of env.overlays || []) {
    ctx.globalAlpha = o.opacity;
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(o.img, -0.5, -0.5, W, H);
  }
  ctx.restore();
  if (s.grid && s.grid !== 'off') drawGrid(ctx, v, box, [-0.5, -0.5, W - 0.5, H - 0.5], s.grid);

  // visible part of the image plane, for clipping infinite lines
  const a = toImage(v, { x: -20, y: -20 }), b = toImage(v, { x: box.w + 20, y: box.h + 20 });
  const vis = { x0: a.x, y0: a.y, x1: b.x, y1: b.y };
  // line width factor (the Layers tab's Lines): lines and outlines only; point markers, labels and
  // the measuring tool keep their size. Dashes grow with it, so thick dashed lines stay readable.
  const k = s.lineScale || 1;
  /** @param {number} w */
  const lw = (w) => w * k;
  /** @param {number[]} dash */
  const ld = (dash) => dash.map((x) => x * Math.max(1, k));
  /** @param {[number, number, number]} l @param {string} color @param {number} width @param {number[]} [dash] */
  const drawLine = (l, color, width, dash) => {
    const seg = clipLine(l, vis);
    if (!seg) return;
    const p = toScreen(v, seg[0]), q = toScreen(v, seg[1]);
    ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y);
    ctx.strokeStyle = color; ctx.lineWidth = lw(width); ctx.setLineDash(ld(dash || [])); ctx.stroke();
  };
  /** @param {Point[]} quad */
  const quadPath = (quad) => {
    ctx.beginPath();
    quad.forEach((p, i) => { const q = toScreen(v, p); if (i) ctx.lineTo(q.x, q.y); else ctx.moveTo(q.x, q.y); });
    ctx.closePath();
  };

  // mask: darken outside the current quad (focus on the card) or inside it (focus on the background at the edges)
  if (d.quad && s.mask !== 'off' && s.showPicks) {
    ctx.save();
    ctx.beginPath();
    if (s.mask === 'outside') ctx.rect(0, 0, box.w, box.h);
    d.quad.forEach((/** @type {Point} */ p, /** @type {number} */ i) => { const q = toScreen(v, p); if (i) ctx.lineTo(q.x, q.y); else ctx.moveTo(q.x, q.y); });
    ctx.closePath();
    ctx.fillStyle = s.mask === 'outside' ? 'rgba(0, 0, 0, 0.55)' : 'rgba(0, 0, 0, 0.7)';
    ctx.fill('evenodd');
    ctx.restore();
  }

  // auto-detect hint: refined side lines and the detected quad, dashed; with several cards the Cards
  // row's Show main card can hide it (its side lines reach out over the other cards)
  const mainHidden = !!(s.cards && s.cards.main === false && s.hint && s.hint.cards && s.hint.cards.length > 1);
  if (s.showHint && s.hint && s.hint.quad && !mainHidden) {
    for (const side of s.hint.sides || []) drawLine(side.line, C.hint, 1, [6, 6]);
    ctx.save();
    quadPath(s.hint.quad.map((/** @type {number[]} */ xy) => ({ x: xy[0], y: xy[1] })));
    ctx.strokeStyle = C.hint; ctx.lineWidth = lw(1.5); ctx.setLineDash(ld([3, 5])); ctx.stroke();
    ctx.restore();
  }
  // the other cards of the photo (plan 20, the info panel's Show other cards): longer dashes, a number at the centre
  if (s.showHint && s.hint && s.hint.cards && s.cards && s.cards.show) {
    for (const c of s.hint.cards) {
      if (c.rank === s.hint.card || !c.quad) continue;
      /** @type {{x: number, y: number}[]} */
      const pts = c.quad.map((/** @type {number[]} */ xy) => ({ x: xy[0], y: xy[1] }));
      ctx.save();
      quadPath(pts);
      ctx.strokeStyle = C.hint; ctx.lineWidth = lw(1.5); ctx.setLineDash(ld([12, 6])); ctx.stroke();
      const m = toScreen(v, { x: pts.reduce((t, p) => t + p.x, 0) / 4, y: pts.reduce((t, p) => t + p.y, 0) / 4 });
      ctx.setLineDash([]);
      ctx.font = 'bold 16px system-ui, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      outlinedText(ctx, `Card ${c.rank}`, m.x, m.y, C.hint);
      ctx.restore();
    }
  }
  if (!s.showPicks) return; // hidden: only the photo, the layers and the hint
  const show = s.show || { points: true, lines: true, guides: true, curves: true, outline: true, saved: true }; // the eye's checklist (SHOW_GROUPS of picker.js)

  // the other saved cards of the photo (plan 22): thin dotted outlines with their number, so what is
  // already annotated is seen; the card being edited is drawn by its points and lines
  if (show.saved) {
    for (const rec of s.savedCards || []) {
      if (cardOf(rec) === s.editing || !Array.isArray(rec.quad) || rec.quad.length !== 4) continue;
      /** @type {{x: number, y: number}[]} */
      const pts = rec.quad.map((/** @type {number[]} */ xy) => ({ x: xy[0], y: xy[1] }));
      ctx.save();
      quadPath(pts);
      ctx.strokeStyle = C.text; ctx.lineWidth = lw(1.25); ctx.setLineDash(ld([2, 4])); ctx.globalAlpha = 0.8; ctx.stroke();
      ctx.globalAlpha = 1; ctx.setLineDash([]);
      const m = toScreen(v, { x: pts.reduce((t, p) => t + p.x, 0) / 4, y: pts.reduce((t, p) => t + p.y, 0) / 4 });
      ctx.font = '600 14px system-ui, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      outlinedText(ctx, `Saved card ${cardOf(rec)}`, m.x, m.y + 20, C.text);
      ctx.restore();
    }
  }

  // help lines
  if (show.lines) for (const e of EDGES) {
    if (s.lineMode === 'fitted') {
      const fit = d.lines[e];
      if (fit) drawLine(fit.line, C[e], e === s.activeEdge ? 2 : 1.5);
    } else {
      for (const l of d.segments[e]) drawLine(l, C[e], 1.25);
    }
  }
  ctx.setLineDash([]);

  // quad outline
  if (d.quad && show.lines) {
    quadPath(d.quad);
    ctx.strokeStyle = d.convex ? C.quad : C.bad;
    ctx.lineWidth = lw(d.convex ? 1 : 2);
    ctx.setLineDash(d.convex ? [] : ld([8, 4]));
    ctx.globalAlpha = 0.8;
    ctx.stroke();
    ctx.globalAlpha = 1;
    ctx.setLineDash([]);
  }

  // curved edges (fitted line mode): each bent side's fitted curve in its edge colour, between the
  // corner arcs; the straight lines above still give the corners. Arcs (from the arc guides) neutral.
  const bent = s.lineMode === 'fitted' && show.curves ? deriveBend(s) : null;
  const hasArcs = CORNERS.some((c) => s.arcs && s.arcs[c]);
  if (bent && (bent.active || hasArcs)) {
    /** @param {Point[]} pts */
    const poly = (pts) => {
      ctx.beginPath();
      pts.forEach((p, i) => { const q = toScreen(v, p); if (i) ctx.lineTo(q.x, q.y); else ctx.moveTo(q.x, q.y); });
    };
    EDGES.forEach((/** @type {string} */ e, /** @type {number} */ i) => {
      if (!bent.guides[i] || bent.rejected[i]) return;
      poly(bent.outline.sides[i]);
      ctx.strokeStyle = C[e]; ctx.lineWidth = lw(e === s.activeEdge ? 2 : 1.5); ctx.stroke();
    });
    if (hasArcs) {
      ctx.globalAlpha = 0.8;
      for (const arc of bent.outline.arcs) { poly(arc); ctx.strokeStyle = C.text; ctx.lineWidth = lw(1.25); ctx.stroke(); }
      ctx.globalAlpha = 1;
    }
  }

  ctx.font = '11px system-ui, sans-serif';
  ctx.textBaseline = 'middle';
  /** @param {string} text @param {number} x @param {number} y @param {string} color */
  const label = (text, x, y, color) => {
    ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(0,0,0,0.8)'; ctx.strokeText(text, x, y);
    ctx.fillStyle = color; ctx.fillText(text, x, y);
  };

  // the selected corner's quarter pie (only with an arc guide; also while the arc guide is selected or
  // dragged), on the outline's corner arc (the mean radius): yellow tint, dashed lines from outside
  // through the tangent points (where the bend curves end) to the arc's centre in the colour of the
  // edge they cross, a tick there, the radius
  const pie = show.guides ? cornerPie(s) : null;
  if (pie) {
    const { parts, corner } = pie;
    const sc = (/** @type {Point} */ p) => toScreen(v, p);
    const C0 = sc(parts.centre), TH = sc(parts.tH), TV = sc(parts.tV), OH = sc(parts.outH), OV = sc(parts.outV);
    const A = parts.arc.map(sc);
    const [hEdge, vEdge] = CORNER_EDGES[/** @type {'TL'} */ (corner)];
    ctx.beginPath(); ctx.moveTo(C0.x, C0.y); A.forEach((p) => ctx.lineTo(p.x, p.y)); ctx.closePath();
    ctx.fillStyle = 'rgba(255, 214, 0, 0.3)'; ctx.fill();
    /** @param {Point[]} pts @param {string} color @param {number} width @param {number[]} [dash] */
    const stroke = (pts, color, width, dash) => {
      ctx.beginPath(); pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
      ctx.lineCap = 'butt'; ctx.setLineDash(dash ? ld(dash) : []);
      ctx.strokeStyle = 'rgba(0,0,0,0.55)'; ctx.lineWidth = lw(width) + 2; ctx.stroke();
      ctx.strokeStyle = color; ctx.lineWidth = lw(width); ctx.stroke();
      ctx.setLineDash([]);
    };
    stroke([OH, TH, C0], C[hEdge], 1.5, [6, 4]);
    stroke([OV, TV, C0], C[vEdge], 1.5, [6, 4]);
    stroke(A, '#fff', 2.5);
    // ticks across the edge at the tangent points, along the line to the centre
    for (const [t, edge] of /** @type {[Point, string][]} */ ([[TH, hEdge], [TV, vEdge]])) {
      const len = Math.hypot(C0.x - t.x, C0.y - t.y) || 1, ux = (C0.x - t.x) / len, uy = (C0.y - t.y) / len, half = 7 + lw(1);
      ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(t.x - ux * half, t.y - uy * half); ctx.lineTo(t.x + ux * half, t.y + uy * half);
      ctx.strokeStyle = 'rgba(0,0,0,0.7)'; ctx.lineWidth = lw(2.5) + 2.5; ctx.stroke();
      ctx.strokeStyle = C[edge]; ctx.lineWidth = lw(2.5); ctx.stroke();
      ctx.lineCap = 'butt';
    }
    ctx.beginPath(); ctx.arc(C0.x, C0.y, 2.5, 0, 2 * Math.PI); ctx.fillStyle = '#fff'; ctx.fill();
    if (!env.loupe) {
      const mm = (/** @type {number} */ r) => (r / pie.size[0] * 63).toFixed(1);
      // the outline's radius is the mean over all arc guides: name this guide's own when it differs
      const own = pie.count > 1 && pie.own !== null && Math.abs(pie.own - pie.radius) / pie.size[0] * 63 >= 0.05
        ? ` (mean of ${pie.count} arc guides; this one alone: ${mm(pie.own)} mm)` : '';
      const dy = corner[0] === 'T' ? 12 : -12, right = corner[1] === 'L';
      const text = `r = ${pie.radius.toFixed(0)} card px · ${mm(pie.radius)} mm${own}`;
      const x = right ? C0.x + 8 : C0.x - 8 - ctx.measureText(text).width;
      label(text, x, C0.y + dy, '#fff');
    }
  }

  if (s.helpers.on && canHelp(s)) drawHelpers(ctx, v, box, env, drawLine, label);

  // pinned corners: dashed connector to the intersection of the edge lines, with the distance
  for (const c of CORNERS) {
    const pin = s.pinned[c], x = d.intersections[c];
    if (!show.points || !pin || !x || d.pinDistance[c] < 0.05) continue;
    const p = toScreen(v, pin), q = toScreen(v, x);
    ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y);
    ctx.strokeStyle = C.text; ctx.lineWidth = lw(1); ctx.setLineDash(ld([4, 3])); ctx.stroke(); ctx.setLineDash([]);
    ctx.beginPath(); ctx.arc(q.x, q.y, 3, 0, 2 * Math.PI); ctx.strokeStyle = C.text; ctx.stroke();
    if (!env.loupe) {
      const pct = d.diagonal ? ` · ${(100 * d.pinDistance[c] / d.diagonal).toFixed(2)} %` : '';
      label(`${d.pinDistance[c].toFixed(1)} px${pct}`, (p.x + q.x) / 2 + 6, (p.y + q.y) / 2, C.text);
    }
  }

  // outline guides (Adopt: outline), not part of the line fit: the detected outline as a thin dashed
  // line (a fixed reference, unlike the fitted curves), bend guides as small hollow dots, arc guides as small hollow squares
  const sel = s.selected;
  if (show.outline && s.outline && s.outline.length > 2) {
    ctx.beginPath();
    s.outline.forEach((/** @type {Point} */ p, /** @type {number} */ i) => {
      const q = toScreen(v, p);
      if (i) ctx.lineTo(q.x, q.y); else ctx.moveTo(q.x, q.y);
    });
    ctx.closePath();
    ctx.strokeStyle = C.text; ctx.lineWidth = lw(1); ctx.setLineDash(ld([5, 4])); ctx.globalAlpha = 0.65; ctx.stroke(); ctx.globalAlpha = 1; ctx.setLineDash([]);
  }
  for (const c of CORNERS) {
    const a = s.arcs && s.arcs[c];
    if (!a || !show.guides) continue;
    const q = toScreen(v, a);
    const isSel = sel && sel.kind === 'arc' && sel.name === c, h = isSel ? 5 : 3;
    ctx.fillStyle = isSel ? C.text : 'rgba(0,0,0,0.6)'; ctx.fillRect(q.x - h, q.y - h, 2 * h, 2 * h);
    ctx.lineWidth = isSel ? 2 : 1.25; ctx.strokeStyle = isSel ? 'rgba(0,0,0,0.8)' : C.text; ctx.strokeRect(q.x - h, q.y - h, 2 * h, 2 * h);
  }
  for (const e of EDGES) {
    const fit = d.lines[e];
    s.points[e].forEach((/** @type {any} */ pt, /** @type {number} */ i) => {
      if (!pt.sample || !show.guides) return;
      const q = toScreen(v, pt);
      const isSel = sel && sel.kind === 'point' && sel.id === pt.id;
      ctx.beginPath(); ctx.arc(q.x, q.y, isSel ? 5 : 3, 0, 2 * Math.PI);
      ctx.fillStyle = isSel ? C[e] : 'rgba(0,0,0,0.6)'; ctx.fill();
      ctx.lineWidth = isSel ? 2 : 1.5; ctx.strokeStyle = isSel ? '#fff' : C[e]; ctx.stroke();
      if (isSel && !env.loupe && fit) {
        const r = fit.residuals[i];
        label(`${r >= 0 ? '+' : ''}${r.toFixed(1)}`, q.x + 8, q.y - 9, C[e]);
      }
    });
  }

  // edge points (residual to the fitted line with ≥3 points)
  for (const e of EDGES) {
    const fit = d.lines[e];
    const nMain = mainCount(s.points[e]);
    s.points[e].forEach((/** @type {any} */ pt, /** @type {number} */ i) => {
      if (pt.sample || !show.points) return;
      const q = toScreen(v, pt);
      const isSel = sel && sel.kind === 'point' && sel.id === pt.id;
      ctx.beginPath(); ctx.arc(q.x, q.y, isSel ? 6.5 : 5, 0, 2 * Math.PI);
      ctx.fillStyle = C[e]; ctx.fill();
      ctx.lineWidth = isSel ? 2.5 : 1.5; ctx.strokeStyle = isSel ? '#fff' : 'rgba(0,0,0,0.85)'; ctx.stroke();
      if (!isSel && e === s.activeEdge) { // the active edge's points stand out: a white ring around the dark one
        ctx.beginPath(); ctx.arc(q.x, q.y, 7.25, 0, 2 * Math.PI);
        ctx.lineWidth = 2; ctx.strokeStyle = '#fff'; ctx.stroke();
      }
      if (env.loupe) { // centre dot for exact placement
        ctx.beginPath(); ctx.arc(q.x, q.y, 1, 0, 2 * Math.PI); ctx.fillStyle = '#000'; ctx.fill();
      }
      if (!env.loupe && s.lineMode === 'fitted' && fit && nMain >= 3) {
        const r = fit.residuals[i];
        label(`${r >= 0 ? '+' : ''}${r.toFixed(1)}`, q.x + 8, q.y - 9, C[e]);
      }
    });
  }

  // corners
  for (const c of CORNERS) {
    const p = d.corners[c];
    if (!p || !show.points) continue;
    const q = toScreen(v, p);
    const pinned = !!s.pinned[c];
    const isSel = sel && sel.kind === 'corner' && sel.name === c;
    ctx.lineWidth = isSel ? 2.5 : 1.5;
    ctx.strokeStyle = '#fff';
    if (pinned) { // diamond = pinned by hand
      ctx.beginPath(); ctx.moveTo(q.x, q.y - 8); ctx.lineTo(q.x + 8, q.y); ctx.lineTo(q.x, q.y + 8); ctx.lineTo(q.x - 8, q.y); ctx.closePath();
      ctx.fillStyle = 'rgba(255,255,255,0.25)'; ctx.fill(); ctx.stroke();
    } else { // ring with cross = intersection of the edge lines
      ctx.beginPath(); ctx.arc(q.x, q.y, 7, 0, 2 * Math.PI); ctx.stroke();
    }
    ctx.beginPath(); ctx.moveTo(q.x - 3, q.y); ctx.lineTo(q.x + 3, q.y); ctx.moveTo(q.x, q.y - 3); ctx.lineTo(q.x, q.y + 3); ctx.stroke();
    if (!env.loupe) {
      const out = { TL: [-1, -1], TR: [1, -1], BR: [1, 1], BL: [-1, 1] }[c];
      ctx.textAlign = 'center';
      label(c + (pinned ? ' (pinned)' : ''), q.x + out[0] * 22, q.y + out[1] * 14, C.text);
      ctx.textAlign = 'start';
    }
  }
}

/**
 * The helpers at the active edge (the helpers panel). The magnifier shows their lines without texts.
 *
 * Flow: the expected side → the parallels → the corner angles → what the point under the mouse has snapped to.
 * @param {CanvasRenderingContext2D} ctx @param {View} v @param {{w: number, h: number}} box
 * @param {any} env as in drawScene; extra: the place under the mouse that would be the edge's second point, so that
 *   parallels and angles are seen before the click; snapped: {p, name} what a point has snapped to
 * @param {(l: [number, number, number], color: string, width: number, dash?: number[]) => void} drawLine
 * @param {(text: string, x: number, y: number, color: string) => void} label
 */
function drawHelpers(ctx, v, box, { state: s, colors: C, loupe, extra, snapped }, drawLine, label) {
  const e = /** @type {import('./picker.js').Edge} */ (s.activeEdge), sides = helperSides(s, { extra });
  /** A line with a dark edge below it, to be seen on any photo. @param {string} color @param {number} width @param {number[]} dash */
  const stroke = (color, width, dash) => {
    ctx.setLineDash(dash);
    ctx.strokeStyle = 'rgba(0,0,0,0.55)'; ctx.lineWidth = width + 2; ctx.stroke();
    ctx.strokeStyle = color; ctx.lineWidth = width; ctx.stroke();
    ctx.setLineDash([]);
  };

  // 1. the expected side, from corner to corner
  const side = s.helpers.expected ? expectedSide(sides, e) : null;
  if (side) {
    const [p, q] = side.ends.map((c) => toScreen(v, c));
    ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y);
    stroke(C[e], 2.5, [12, 7]);
    if (!loupe) lineText(ctx, side.diverge > 1 ? 'expected side (tilted card: approximate)' : 'expected side', p, q, box, C[e], { t: 0.7, dx: 12, dy: 12 });
  }

  // 2. parallels to the opposite edge, in its colour
  const par = s.helpers.parallels ? sideParallels(sides, e) : null;
  if (par) {
    for (const l of par.lines) drawLine(l, C[par.to], 1.25, [7, 5]);
    ctx.setLineDash([]);
    if (par.turn !== null && !loupe) {
      const corners = sideAngles(sides, e).map((c) => c.at), pts = sides[e].points; // along the side, or between its points
      const [p, q] = (corners.length === 2 ? corners : [pts[0], pts[pts.length - 1]]).map((c) => toScreen(v, c));
      const text = par.turn < 0.05 ? `parallel to ${par.to}`
        : `${par.turn.toFixed(1)}° to ${par.to}${par.wider ? ` · ${par.gap.toFixed(1)} px wider at the ${par.wider}` : ''}`;
      lineText(ctx, text, p, q, box, par.turn < 0.25 ? C.text : C.warn, { t: 0.4, dx: 14, dy: -12 });
    }
  }

  // 3. the angles at its two corners; in a tilted photo they are not 90°, so that is no error
  if (s.helpers.angles && !loupe) for (const c of sideAngles(sides, e)) {
    const at = toScreen(v, c.at), [a0, a1] = [c.own, c.other].map((p) => Math.atan2(p.y - c.at.y, p.x - c.at.x));
    const turn = Math.atan2(Math.sin(a1 - a0), Math.cos(a1 - a0)), mid = a0 + turn / 2, off = c.angle - 90;
    const color = Math.abs(off) <= 0.3 ? C.ok : C.warn;
    ctx.beginPath(); ctx.arc(at.x, at.y, 32, a0, a1, turn < 0);
    stroke(color, 2, []);
    const x = at.x + 44 * Math.cos(mid), y = at.y + 44 * Math.sin(mid);
    ctx.textAlign = Math.cos(mid) < 0 ? 'right' : 'left';
    label(`${c.angle.toFixed(1)}°`, x, y - 7, color === C.ok ? C.text : color); // the green is too dark for small text on a photo
    label(`${off < -0.05 ? '−' : off >= 0.05 ? '+' : ''}${Math.abs(off).toFixed(1)}°`, x, y + 7, C.text);
    ctx.textAlign = 'start';
  }

  // 4. what a click or the dragged point has snapped to
  if (snapped?.name) {
    const q = toScreen(v, snapped.p);
    ctx.beginPath(); ctx.arc(q.x, q.y, 10, 0, 2 * Math.PI); stroke('#fff', 1.5, []);
    if (!loupe) label(snapped.name, q.x + 16, q.y + 14, '#fff');
  }
}

// ==========================================================================
// Section: viewer — canvas, render loop, gestures
// ==========================================================================

/**
 * @param {HTMLElement} root container (the canvas fills it)
 * @param {any} store
 * @param {{
 *   getImage: () => CanvasImageSource | null,
 *   getOverlays: () => {img: CanvasImageSource, opacity: number}[],
 *   onTapHit: (hit: Hit, screen: Point) => void,
 *   onTapEmpty: () => boolean,
 *   isMenuOpen?: () => boolean,
 *   onHiddenTap?: () => void,
 *   onViewChange?: () => void,
 *   onPointer?: (p: Point | null) => void,
 *   onHintContext?: (ctx: {hover: 'point' | 'corner' | 'arc' | null, dragging: boolean, drag: 'point' | 'corner' | 'arc' | null, trash: boolean, touch: boolean}) => void,
 * }} env
 */
function createViewer(root, store, env) {
  const canvas = document.createElement('canvas');
  canvas.className = 'viewer__canvas';
  root.appendChild(canvas);
  const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
  const loupe = createLoupe(root, paintLoupe);
  const trash = createTrashZone(root);
  let colors = readColors();
  /** @type {View} */
  let view = { scale: 1, tx: 0, ty: 0 };
  let box = { w: 1, h: 1, dpr: 1 };
  let frame = 0;
  let hasFitted = false;
  /** @type {Point | null} image point under the mouse (not in the store: hovering re-renders nothing else) */
  let pointer = null;
  /** @type {Point | null} screen point of the mouse while hovering (the hover loupe follows it, also through zooms) */
  let hoverScreen = null;
  /** Shift is held: the next measure point is kept horizontal or vertical to the last one. */
  let shiftHeld = false;
  /** Ctrl (Cmd on a Mac) is held: edge points do not snap to the helpers. */
  let freeHeld = false;
  /** @type {{p: Point, name: string} | null} what the dragged point has snapped to */
  let dragSnap = null;
  /** The pointer as the next measure point would be placed (Shift constrains it). @param {Point | null} p */
  const measured = (p) => (p && shiftHeld ? constrainMeasure(store.getState(), p) : p);
  /** @param {boolean} on */
  function setShift(on) {
    if (on === shiftHeld) return;
    shiftHeld = on;
    if (measureLive(store.getState())) {
      requestDraw();
      if (pointer && env.onPointer) env.onPointer(measured(pointer));
    }
  }
  /** @param {boolean} on */
  function setFree(on) {
    if (on === freeHeld) return;
    freeHeld = on;
    if (!store.getState().helpers.on) return;
    if (gesture && gesture.mode === 'drag') moveDrag(); // also without moving the mouse
    requestDraw();
  }
  addEventListener('keydown', (e) => { if (e.key === 'Shift') setShift(true); if (e.key === 'Control' || e.key === 'Meta') setFree(true); });
  addEventListener('keyup', (e) => { if (e.key === 'Shift') setShift(false); if (e.key === 'Control' || e.key === 'Meta') setFree(false); });
  addEventListener('blur', () => { setShift(false); setFree(false); });
  /** Where an edge point at p goes with the helpers on. @param {Point} p @param {{edge: any, id: number}} [moved] the dragged point */
  const snap = (p, moved) => (freeHeld ? { p, name: '' } : snapPoint(store.getState(), p, SNAP_REACH / view.scale, moved));
  /** What the helpers show of the mouse while nothing is dragged: the place a click would take. */
  function hovered() {
    const s = store.getState();
    if (gesture) return dragSnap ? { snapped: dragSnap } : {};
    if (!s.helpers.on || !canHelp(s) || !pointer || !hoverScreen || hintCtx.hover) return {};
    const snapped = snap(pointer);
    return { snapped, extra: mainCount(s.points[s.activeEdge]) === 1 ? snapped.p : null };
  }
  /** What the status bar hints depend on besides the state: kept here, not in the store, like the pointer. */
  let hintCtx = { hover: /** @type {'point' | 'corner' | 'arc' | null} */ (null), dragging: false,
    drag: /** @type {'point' | 'corner' | 'arc' | null} */ (null), trash: false, touch: false };
  /** @param {Partial<typeof hintCtx>} patch */
  function setHint(patch) {
    const next = { ...hintCtx, ...patch };
    if (next.hover === hintCtx.hover && next.dragging === hintCtx.dragging && next.drag === hintCtx.drag && next.trash === hintCtx.trash && next.touch === hintCtx.touch) return;
    hintCtx = next;
    if (env.onHintContext) env.onHintContext(hintCtx);
  }

  // ---------------------------------------------------------------- drawing
  function requestDraw() {
    if (!frame) frame = requestAnimationFrame(draw);
  }

  /** The hover loupe is on, the mouse is over the canvas and no gesture is running. */
  function hoverLoupeOn() {
    const s = store.getState();
    return !!(s.hoverLoupe && s.image && hoverScreen && !gesture);
  }

  function sceneEnv(extra = {}) {
    const s = store.getState();
    return { state: s, derived: derive(s), image: env.getImage(), overlays: env.getOverlays(), colors, ...hovered(), ...extra };
  }

  function draw() {
    frame = 0;
    const env_ = sceneEnv();
    drawScene(ctx, view, box, env_);
    if (hoverScreen) { // a zoom or pan moves the image under the mouse: keep the readout in step
      pointer = toImage(view, hoverScreen);
      if (env.onPointer && !gesture) env.onPointer(measured(pointer));
    }
    if (env_.state.measure.on && env_.state.crossGuides && pointer && hoverScreen && !gesture) drawCrossGuides(ctx, view, box, /** @type {Point} */ (measured(pointer)));
    drawMeasure(ctx, view, box, env_.state.measure, measureReference(env_.state), measured(pointer));
    if (gesture && gesture.mode === 'drag') loupe.draw(view, sceneEnv({ loupe: true }), gesture.target);
    else if (hoverLoupeOn() && pointer) {
      loupe.place(/** @type {Point} */ (hoverScreen), 'mouse', box);
      loupe.draw(view, sceneEnv({ loupe: true, measurePointer: measured(pointer) }), pointer);
    }
    loupe.show(!!(gesture && gesture.mode === 'drag') || (hoverLoupeOn() && !!pointer));
    if (env.onViewChange) env.onViewChange();
  }

  function resize() {
    const r = root.getBoundingClientRect();
    box = { w: Math.max(1, r.width), h: Math.max(1, r.height), dpr: window.devicePixelRatio || 1 };
    canvas.width = Math.round(box.w * box.dpr);
    canvas.height = Math.round(box.h * box.dpr);
    canvas.style.width = `${box.w}px`;
    canvas.style.height = `${box.h}px`;
    if (!hasFitted) fit();
    requestDraw();
  }

  function fit() {
    const s = store.getState();
    if (!s.image) return;
    view = fitView(s.image.width, s.image.height, box.w, box.h);
    hasFitted = true;
    requestDraw();
  }

  /** Fit scale for the current image (used by the zoom presets). */
  function fitScale() {
    const s = store.getState();
    return s.image ? fitView(s.image.width, s.image.height, box.w, box.h).scale : 1;
  }

  /** @param {number} scale @param {Point} [center] image point to keep at the viewport centre */
  function zoomTo(scale, center) {
    const c = center || toImage(view, { x: box.w / 2, y: box.h / 2 });
    const sc = Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale));
    view = { scale: sc, tx: box.w / 2 - c.x * sc, ty: box.h / 2 - c.y * sc };
    requestDraw();
  }

  /** @param {Point} p image point to centre */
  function centerOn(p) {
    view = { ...view, tx: box.w / 2 - p.x * view.scale, ty: box.h / 2 - p.y * view.scale };
    requestDraw();
  }

  /** The selection a hit stands for. @param {Hit} h */
  const selectionOf = (h) => (h.kind === 'point' ? { kind: 'point', edge: h.edge, id: h.id } : { kind: h.kind, name: h.name });

  // ---------------------------------------------------------------- hit testing
  /** @param {Point} sp screen point @param {string} pointerType @returns {Hit | null} */
  function hitTest(sp, pointerType) {
    const s = store.getState();
    if (!s.showPicks || s.measure.on) return null; // measure mode: taps measure, nothing is edited
    const d = derive(s);
    const r = HIT_RADIUS[/** @type {'mouse'} */ (pointerType)] || HIT_RADIUS.mouse;
    /** @type {Hit | null} */
    let best = null;
    let bestD = r;
    const show = s.show || { points: true, guides: true }; // hidden groups cannot be grabbed
    for (const guides of [false, true]) { // a point within reach wins over a nearer sample guide
      if (!(guides ? show.guides : show.points)) continue;
      for (const e of EDGES) {
        for (const pt of s.points[e]) {
          if (!!pt.sample !== guides) continue;
          const q = toScreen(view, pt);
          const dd = Math.hypot(q.x - sp.x, q.y - sp.y);
          if (dd <= bestD) { bestD = dd; best = { kind: 'point', edge: e, id: pt.id, x: pt.x, y: pt.y, sample: guides }; }
        }
      }
      if (guides) { // arc guides compete with the bend guides by distance
        for (const c of CORNERS) {
          const a = s.arcs && s.arcs[c];
          if (!a) continue;
          const q = toScreen(view, a);
          const dd = Math.hypot(q.x - sp.x, q.y - sp.y);
          if (dd <= bestD) { bestD = dd; best = { kind: 'arc', name: c, x: a.x, y: a.y }; }
        }
      }
      if (best) return best;
    }
    bestD = r;
    if (s.place === 'arc') return null; // arc guides lie right next to a corner: a click there places one, the marker does not catch it
    for (const c of CORNERS) {
      const p = d.corners[c];
      if (!p || !show.points) continue;
      const q = toScreen(view, p);
      const dd = Math.hypot(q.x - sp.x, q.y - sp.y);
      if (dd <= bestD) { bestD = dd; best = { kind: 'corner', name: c, x: p.x, y: p.y }; }
    }
    return best;
  }

  // ---------------------------------------------------------------- gestures
  /** @type {Map<number, Point>} */
  const pointers = new Map();
  /**
   * @type {null | {
   *   mode: 'pending' | 'drag' | 'pan' | 'pinch' | 'idle', id: number, type: string, button: number,
   *   start: Point, last: Point, hit: Hit | null, offset: Point, target: Point, moved: boolean, dismiss?: boolean,
   *   pinch?: {dist: number, mid: Point, view: View}
   * }}
   */
  let gesture = null;

  /** @param {PointerEvent} e @returns {Point} */
  const local = (e) => {
    const r = canvas.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };

  function startPinch() {
    const [a, b] = [...pointers.values()];
    if (gesture && gesture.mode === 'drag') endDrag(gesture, false);
    gesture = { mode: 'pinch', id: -1, type: 'touch', button: 0, start: a, last: a, hit: null, offset: { x: 0, y: 0 },
      target: a, moved: true,
      pinch: { dist: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)), mid: { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }, view } };
  }

  canvas.addEventListener('pointerdown', (e) => {
    if (!store.getState().image) return;
    canvas.setPointerCapture(e.pointerId);
    const p = local(e);
    pointers.set(e.pointerId, p);
    setHint({ touch: e.pointerType === 'touch' });
    if (pointers.size === 2) { startPinch(); return; }
    if (pointers.size > 2) return;
    // Mouse: the right (or middle) button pans, the left one places, drags and opens points (a
    // click opens a point's menu). Touch and pen: a drag on the background pans.
    const hit = e.button === 0 ? hitTest(p, e.pointerType) : null;
    const at = hit ? { x: hit.x, y: hit.y } : toImage(view, p);
    const ip = toImage(view, p);
    gesture = { mode: e.button === 1 ? 'pan' : 'pending', id: e.pointerId, type: e.pointerType, button: e.button,
      start: p, last: p, hit, offset: { x: at.x - ip.x, y: at.y - ip.y }, target: at, moved: false,
      // A ▾ list was open: this press closes it (the document listener runs after this one), so the
      // tap only dismisses it and places, measures or opens nothing. Drags and pans still work.
      dismiss: !!(env.isMenuOpen && env.isMenuOpen()) };
  });

  canvas.addEventListener('pointermove', (e) => {
    const p = local(e);
    if (e.pointerType === 'mouse') hoverScreen = p;
    if (pointers.has(e.pointerId)) pointers.set(e.pointerId, p);
    if (!gesture) { // hover feedback (mouse)
      const s = store.getState();
      if (e.pointerType === 'mouse' && s.image) {
        const hit = hitTest(p, 'mouse');
        canvas.style.cursor = hit ? 'grab' : 'crosshair';
        setHint({ hover: hit ? hit.kind : null, touch: false });
        hoverScreen = p;
        pointer = toImage(view, p);
        setShift(e.shiftKey);
        if (env.onPointer) env.onPointer(measured(pointer));
        setFree(e.ctrlKey || e.metaKey);
        if (s.hoverLoupe || (s.helpers.on && canHelp(s)) || measureLive(s) || (s.measure.on && s.crossGuides)) requestDraw(); // loupe, live line or guide lines at the pointer
      }
      return;
    }
    if (gesture.mode === 'pinch' && gesture.pinch && pointers.size >= 2) {
      const [a, b] = [...pointers.values()];
      const dist = Math.max(1, Math.hypot(a.x - b.x, a.y - b.y));
      const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      const pv = gesture.pinch.view, f = dist / gesture.pinch.dist;
      const z = zoomAt(pv, f, gesture.pinch.mid);
      view = { ...z, tx: z.tx + mid.x - gesture.pinch.mid.x, ty: z.ty + mid.y - gesture.pinch.mid.y };
      requestDraw();
      return;
    }
    if (e.pointerId !== gesture.id) return;
    if (gesture.mode === 'pending') {
      const slop = DRAG_SLOP[/** @type {'mouse'} */ (gesture.type)] || 4;
      if (Math.hypot(p.x - gesture.start.x, p.y - gesture.start.y) < slop) return;
      const mouseLeft = gesture.type === 'mouse' && gesture.button === 0;
      gesture.mode = gesture.button === 2 ? 'pan' : gesture.hit ? 'drag' : mouseLeft ? 'idle' : 'pan';
      if (gesture.mode === 'drag') beginDrag();
      if (gesture.mode === 'pan' && gesture.type === 'mouse') canvas.style.cursor = 'grabbing';
    }
    if (gesture.mode === 'pan') {
      view = { ...view, tx: view.tx + p.x - gesture.last.x, ty: view.ty + p.y - gesture.last.y };
      gesture.last = p;
      requestDraw();
    } else if (gesture.mode === 'drag' && gesture.hit) {
      gesture.last = p;
      freeHeld = e.ctrlKey || e.metaKey;
      moveDrag();
      trash.hover(e.clientX, e.clientY);
      loupe.place(p, gesture.type, box);
      requestDraw();
    }
  });

  /** Moves what is dragged to where the pointer is, or to what it snaps to there. */
  function moveDrag() {
    if (!gesture || !gesture.hit) return;
    const ip = toImage(view, gesture.last), h = gesture.hit;
    let target = { x: ip.x + gesture.offset.x, y: ip.y + gesture.offset.y };
    if (h.kind === 'point') {
      dragSnap = snap(target, h);
      target = dragSnap.p;
      store.dispatch({ type: 'movePoint', edge: h.edge, id: h.id, x: target.x, y: target.y, transient: true });
    } else store.dispatch({ type: h.kind === 'arc' ? 'setArc' : 'pinCorner', name: h.name, x: target.x, y: target.y, transient: true });
    gesture.target = target;
  }

  function beginDrag() {
    if (!gesture || !gesture.hit) return;
    const h = gesture.hit;
    const pinned = h.kind === 'corner' && !!store.getState().pinned[h.name];
    const label = h.kind === 'point' ? `move point (${h.edge})` : h.kind === 'arc' ? `move arc guide ${h.name}`
      : pinned ? `move pinned corner ${h.name}` : `pin corner ${h.name}`;
    const of = h.kind === 'point' ? { type: 'movePoint', edge: h.edge, id: h.id } : { type: h.kind === 'arc' ? 'setArc' : 'pinCorner', name: h.name };
    store.dispatch({ type: 'checkpoint', label, of }); // one undo step for the whole drag
    store.dispatch({ type: 'select', selection: selectionOf(h) });
    const canTrash = h.kind !== 'corner' || pinned;
    trash.show(canTrash);
    setHint({ dragging: true, drag: h.kind, trash: canTrash });
    loupe.place(gesture.last, gesture.type, box);
    loupe.show(true);
    canvas.style.cursor = 'grabbing';
  }

  /** @param {NonNullable<typeof gesture>} g the finished drag @param {boolean} allowTrash */
  function endDrag(g, allowTrash) {
    dragSnap = null;
    if (!g.hit) return;
    const h = g.hit;
    if (allowTrash && trash.isHover()) {
      const action = h.kind === 'point' ? { type: 'deletePoint', edge: h.edge, id: h.id }
        : h.kind === 'arc' ? { type: 'removeArc', name: h.name } : { type: 'unpinCorner', name: h.name };
      store.dispatch({ type: 'relabel', label: describe(action), of: action }); // the drag's undo step was a delete
      store.dispatch({ ...action, transient: true });
    }
    trash.show(false);
    loupe.show(false);
    canvas.style.cursor = '';
    setHint({ dragging: false, drag: null, trash: false });
  }

  /** @param {PointerEvent} e */
  function onUp(e) {
    pointers.delete(e.pointerId);
    if (!gesture) return;
    if (gesture.mode === 'pinch') {
      if (pointers.size === 0) gesture = null;
      return;
    }
    if (e.pointerId !== gesture.id) return;
    const g = gesture;
    gesture = null;
    if (e.type === 'pointercancel') { if (g.mode === 'drag') endDrag(g, false); requestDraw(); return; }
    if (g.mode === 'drag') { endDrag(g, true); requestDraw(); return; }
    if (g.mode === 'pan' && g.type === 'mouse') canvas.style.cursor = '';
    if (g.mode === 'pending' && g.button === 2) { // a right click (no drag) in measure mode removes the last point
      if (store.getState().measure.on) store.dispatch({ type: 'removeMeasurePoint' });
      return;
    }
    if (g.mode !== 'pending' || g.button !== 0) return; // a left drag on the background does nothing
    if (g.dismiss) return; // the tap closed a ▾ list
    if (g.hit) { env.onTapHit(g.hit, toScreen(view, g.hit)); return; } // centred on the point, not on the click
    if (env.onTapEmpty()) return; // e.g. a menu was closed by this tap
    let ip = toImage(view, g.start);
    const s = store.getState();
    if (s.image && s.measure.on) {
      const mp = e.shiftKey ? constrainMeasure(s, ip) : ip; // Shift: horizontal or vertical to the last point
      store.dispatch({ type: 'measurePoint', x: mp.x, y: mp.y });
      if (env.onPointer) env.onPointer(mp); // phones have no hover: the readout shows the tap
      return;
    }
    if (!s.showPicks) { if (s.image && env.onHiddenTap) env.onHiddenTap(); return; }
    freeHeld = e.ctrlKey || e.metaKey;
    ip = snap(ip).p;
    if (s.image && ip.x >= -0.5 && ip.y >= -0.5 && ip.x <= s.image.width - 0.5 && ip.y <= s.image.height - 0.5) {
      const corner = placesCorner(s) ? cornerFor(s, ip) : null;
      if (corner && cornerFilled(s, s.place, corner)) { // it has one: select that, so the panel and the status bar say so
        store.dispatch({ type: 'select', selection: { kind: s.place === 'arc' ? 'arc' : 'corner', name: corner } });
      } else store.dispatch({ type: corner ? 'addCorner' : 'addPoint', x: ip.x, y: ip.y });
    }
  }
  canvas.addEventListener('pointerleave', (e) => {
    if (e.pointerType !== 'mouse') return;
    pointer = null;
    hoverScreen = null;
    setHint({ hover: null });
    requestDraw(); // hides the hover loupe
    if (env.onPointer) env.onPointer(null);
  });
  canvas.addEventListener('pointerup', onUp);
  canvas.addEventListener('pointercancel', onUp);

  // Wheel: trackpad pinch (ctrl+wheel) zooms, two-finger swipes pan, a mouse wheel zooms.
  const readWheel = createWheelReader();
  canvas.addEventListener('wheel', (e) => {
    if (!store.getState().image) return;
    e.preventDefault();
    const w = readWheel(e, box.h);
    view = 'zoom' in w ? zoomAt(view, w.zoom, local(/** @type {any} */ (e))) : { ...view, tx: view.tx + w.dx, ty: view.ty + w.dy };
    requestDraw();
  }, { passive: false });

  // The right button pans: the browser's own menu never shows over the viewer (canvas, loupe,
  // point menu, panels), whether the browser fires contextmenu on mouse-down or on mouse-up.
  root.addEventListener('contextmenu', (e) => e.preventDefault());

  const ro = new ResizeObserver(resize);
  ro.observe(root);
  const unsubscribe = store.subscribe((/** @type {any} */ s, /** @type {any} */ prev) => {
    if ((s.image && s.image.serial) !== (prev.image && prev.image.serial)) { hasFitted = false; fit(); }
    requestDraw();
  });
  resize();

  return {
    element: canvas,
    requestDraw,
    fit,
    fitScale,
    zoomTo,
    centerOn,
    refreshColors() { colors = readColors(); requestDraw(); },
    getView: () => view,
    getBox: () => box,
    toImage: (/** @type {Point} */ s) => toImage(view, s),
    getPointer: () => pointer,
    getHintContext: () => hintCtx,
    toScreen: (/** @type {Point} */ p) => toScreen(view, p),
    get dragging() { return !!gesture && gesture.mode === 'drag'; },
    destroy() { ro.disconnect(); unsubscribe(); canvas.remove(); },
  };
}

// ==========================================================================
// Section: loupe — what the magnifier shows (the shared one: ../ui/components.js)
// ==========================================================================

/** @param {CanvasRenderingContext2D} ctx @param {number} size @param {number} dpr @param {View} v @param {any} sceneEnv @param {Point} center image point */
function paintLoupe(ctx, size, dpr, v, sceneEnv, center) {
  const scale = Math.min(32, Math.max(2, v.scale * 4));
  const lv = { scale, tx: size / 2 - center.x * scale, ty: size / 2 - center.y * scale };
  drawScene(ctx, lv, { w: size, h: size, dpr }, { ...sceneEnv, photoAlpha: 1 }); // the loupe is for placing points: always the full photo
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  drawMeasure(ctx, lv, { w: size, h: size }, sceneEnv.state.measure, measureReference(sceneEnv.state), sceneEnv.measurePointer || center);
}

// ==========================================================================
// Section: trash-zone — drop a dragged point here to delete it
// ==========================================================================

/** @param {HTMLElement} root */
function createTrashZone(root) {
  const el = document.createElement('div');
  el.className = 'trash-zone';
  el.innerHTML = '<span class="trash-zone__icon" aria-hidden="true">🗑</span><span class="trash-zone__label">drop to delete</span>';
  root.appendChild(el);
  let hovering = false;
  return {
    /** @param {boolean} on */
    show(on) {
      el.classList.toggle('trash-zone--visible', on);
      if (!on) { hovering = false; el.classList.remove('trash-zone--hover'); }
    },
    /** @param {number} clientX @param {number} clientY */
    hover(clientX, clientY) {
      if (!el.classList.contains('trash-zone--visible')) return;
      const r = el.getBoundingClientRect();
      const pad = 12;
      hovering = clientX >= r.left - pad && clientX <= r.right + pad && clientY >= r.top - pad && clientY <= r.bottom + pad;
      el.classList.toggle('trash-zone--hover', hovering);
    },
    isHover: () => hovering,
  };
}

// ==========================================================================
// Section: minimap — overview with the visible area and the zoom factor
// ==========================================================================

/**
 * @param {HTMLElement} root
 * @param {any} store
 * @param {ReturnType<typeof createViewer>} viewer
 * @param {() => CanvasImageSource | null} getImage
 */
function createImageMinimap(root, store, viewer, getImage) {
  return createMinimap(root, {
    get() {
      const { image } = store.getState(), key = getImage();
      if (!image || !key) return null;
      const v = viewer.getView(), box = viewer.getBox(); // half a pixel: pixel i has its centre at i
      const tl = viewer.toImage({ x: 0, y: 0 }), br = viewer.toImage({ x: box.w, y: box.h });
      /** @type {[number, number, number, number]} */ const visible = [tl.x + 0.5, tl.y + 0.5, br.x + 0.5, br.y + 0.5];
      const all = visible[0] <= 0 && visible[1] <= 0 && visible[2] >= image.width && visible[3] >= image.height;
      return { key, w: image.width, h: image.height, visible, scale: v.scale, fitScale: viewer.fitScale(),
        fitted: all && Math.abs(v.scale / viewer.fitScale() - 1) < 1e-3 };
    },
    paint(ctx, w, h) { ctx.drawImage(/** @type {CanvasImageSource} */ (getImage()), 0, 0, w, h); },
    over(ctx, k) {
      const s = store.getState(), d = derive(s);
      if (d.quad && s.showPicks && s.show.lines) {
        ctx.beginPath();
        d.quad.forEach((/** @type {Point} */ p, /** @type {number} */ i) => { if (i) ctx.lineTo((p.x + 0.5) * k, (p.y + 0.5) * k); else ctx.moveTo((p.x + 0.5) * k, (p.y + 0.5) * k); });
        ctx.closePath(); ctx.strokeStyle = 'rgba(255,255,255,0.8)'; ctx.lineWidth = 1; ctx.stroke();
      }
      ctx.fillStyle = '#fff';
      if (s.showPicks && s.show.points) for (const e of EDGES) for (const p of s.points[e]) if (!p.sample) ctx.fillRect((p.x + 0.5) * k - 1, (p.y + 0.5) * k - 1, 2, 2);
    },
    fit: () => viewer.fit(),
    zoomTo: (scale) => viewer.zoomTo(scale),
    centerOn: (x, y) => viewer.centerOn({ x: x - 0.5, y: y - 0.5 }),
  });
}

export { createViewer, createImageMinimap, drawScene, fitView, zoomAt };
