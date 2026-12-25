// @ts-check
/* The image canvas: view transform, scene drawing, gestures, loupe, trash zone, minimap.
 * Image coordinates follow the pipeline (OpenCV): pixel i has its centre at coordinate i,
 * so the bitmap is drawn at (-0.5, -0.5).
 */
import { clipLine, gridSteps, pathLength, polygonArea } from '../lib/geometry.js';
import {
  cardOf, constrainMeasure, CORNER_EDGES, cornerPie, CORNERS, derive, deriveBend, describe, EDGES, mainCount,
  measureLive, offsetToOutline, placesCorner,
} from './picker.js';

/** @typedef {{x: number, y: number}} Point */
/** @typedef {{scale: number, tx: number, ty: number}} View  screen = image * scale + t (CSS px) */
/** @typedef {{kind: 'point', edge: string, id: number, x: number, y: number, sample?: boolean} | {kind: 'corner' | 'arc', name: string, x: number, y: number}} Hit */

const MIN_SCALE = 0.02, MAX_SCALE = 40;
const DRAG_SLOP = { mouse: 4, pen: 6, touch: 8 };
const HIT_RADIUS = { mouse: 10, pen: 14, touch: 22 };

// ==========================================================================
// Section: view math
// ==========================================================================

/** @param {View} v @param {Point} p @returns {Point} */
const toScreen = (v, p) => ({ x: p.x * v.scale + v.tx, y: p.y * v.scale + v.ty });
/** @param {View} v @param {Point} s @returns {Point} */
const toImage = (v, s) => ({ x: (s.x - v.tx) / v.scale, y: (s.y - v.ty) / v.scale });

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
  };
}

/**
 * @param {CanvasRenderingContext2D} ctx
 * @param {View} v
 * @param {{w: number, h: number, dpr: number}} box CSS size of the target
 * @param {any} env {state, derived, image, overlays, colors, loupe?, drag?, photoAlpha? (overrides the photo layer)}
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
  if (s.grid && s.grid !== 'off') drawGrid(ctx, v, box, W, H, s.grid);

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

/** Text with the dark outline used for all canvas labels. @param {CanvasRenderingContext2D} ctx */
function outlinedText(ctx, /** @type {string} */ text, /** @type {number} */ x, /** @type {number} */ y, /** @type {string} */ color) {
  ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(0,0,0,0.8)'; ctx.strokeText(text, x, y);
  ctx.fillStyle = color; ctx.fillText(text, x, y);
}

/**
 * The view with its offset on whole device pixels. Pointer positions are fractional (125 % gives
 * steps of 0.8 CSS px, and Chrome reports sub-pixel positions), so a pan leaves the offset anywhere;
 * then each grid line rounds to the device grid at its own moment and the lines wobble against
 * each other. With the offset snapped, a pan moves the photo and every line by the same whole
 * number of device pixels. Drawing only: hit tests keep the exact view (at most half a device
 * pixel apart).
 * @param {View} v @param {number} dpr devicePixelRatio @returns {View}
 */
function snapView(v, dpr) {
  return { scale: v.scale, tx: Math.round(v.tx * dpr) / dpr, ty: Math.round(v.ty * dpr) / dpr };
}

/**
 * A crisp grid line: width in whole device pixels (about 1 CSS px) and its position snapped to the
 * device-pixel grid, not the CSS one (with a fractional display scale, 125 % or 150 %, CSS pixels
 * do not fall on device pixels). Together with snapView, a pan moves all lines alike.
 * @param {number} pos position in CSS px @param {number} dpr devicePixelRatio
 * @returns {{at: number, width: number}} position and line width in CSS px
 */
function crispLine(pos, dpr) {
  const w = Math.max(1, Math.round(dpr)); // device px
  const off = w % 2 ? 0.5 : 0; // odd widths sit on pixel centres, even ones on pixel edges
  return { at: (Math.round(pos * dpr - off) + off) / dpr, width: w / dpr };
}

/**
 * Measuring grid along the photo axes, over the image only. Lines run through pixel centres
 * (integer coordinates, the picker's and the pipeline's convention); major lines are numbered
 * along the top and left edges of the canvas.
 * @param {CanvasRenderingContext2D} ctx @param {View} v @param {{w: number, h: number, dpr: number}} box
 * @param {number} W @param {number} H image size @param {string} mode GridMode
 */
function drawGrid(ctx, v, box, W, H, mode) {
  const st = gridSteps(v.scale, mode === 'auto' || mode === 'fine' ? mode : Number(mode));
  if (!st.visible) return;
  const a = toImage(v, { x: 0, y: 0 }), b = toImage(v, { x: box.w, y: box.h });
  const x0 = Math.max(-0.5, a.x), x1 = Math.min(W - 0.5, b.x), y0 = Math.max(-0.5, a.y), y1 = Math.min(H - 0.5, b.y);
  if (x0 >= x1 || y0 >= y1) return;
  const sx0 = toScreen(v, { x: x0, y: y0 }), sx1 = toScreen(v, { x: x1, y: y1 });
  ctx.save();
  ctx.lineWidth = crispLine(0, box.dpr).width;
  for (const major of [false, true]) {
    ctx.beginPath();
    for (let x = Math.ceil(x0 / st.minor) * st.minor; x <= x1; x += st.minor) {
      if ((Math.abs(x % st.major) < 1e-6) !== major) continue;
      const sx = crispLine(x * v.scale + v.tx, box.dpr).at;
      ctx.moveTo(sx, sx0.y); ctx.lineTo(sx, sx1.y);
    }
    for (let y = Math.ceil(y0 / st.minor) * st.minor; y <= y1; y += st.minor) {
      if ((Math.abs(y % st.major) < 1e-6) !== major) continue;
      const sy = crispLine(y * v.scale + v.ty, box.dpr).at;
      ctx.moveTo(sx0.x, sy); ctx.lineTo(sx1.x, sy);
    }
    ctx.strokeStyle = major ? 'rgba(255,255,255,0.5)' : 'rgba(255,255,255,0.22)';
    ctx.stroke();
  }
  // numbers of the major lines along the top and the left edge of the visible image
  ctx.font = '10px system-ui, sans-serif';
  ctx.textBaseline = 'top';
  ctx.textAlign = 'center';
  for (let x = Math.ceil(x0 / st.major) * st.major; x <= x1; x += st.major) {
    outlinedText(ctx, String(x), x * v.scale + v.tx, Math.max(sx0.y, 0) + 3, '#ffe066');
  }
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  for (let y = Math.ceil(y0 / st.major) * st.major; y <= y1; y += st.major) {
    outlinedText(ctx, String(y), Math.max(sx0.x, 0) + 3, y * v.scale + v.ty, '#ffe066');
  }
  ctx.restore();
}

/**
 * Measure overlay, by mode. Point: a crosshair with its offset to the outline. Distance: A and B
 * with the line between them, its length and each point's offset; while only A is set, a live
 * line to the pointer. Polygon: the closed shape (light fill), points numbered 1…n, perimeter and
 * area at the centroid; while measuring, live lines from the last point to the pointer and back to
 * the first.
 * @param {CanvasRenderingContext2D} ctx @param {View} v @param {any} s State @param {Point | null} pointer
 */
function drawMeasure(ctx, v, s, pointer) {
  const m = s.measure;
  if (!m || !m.points.length) return;
  const pts = /** @type {Point[]} */ (m.points);
  const live = measureLive(s) ? pointer : null;
  const yellow = '#ffe066';
  ctx.save();
  ctx.font = '11px system-ui, sans-serif';
  ctx.textBaseline = 'middle';
  /** @param {Point[]} path screen points @param {boolean} dashed @param {boolean} closed */
  const stroke = (path, dashed, closed = false) => {
    ctx.beginPath();
    path.forEach((q, i) => (i ? ctx.lineTo(q.x, q.y) : ctx.moveTo(q.x, q.y)));
    if (closed) ctx.closePath();
    ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(0,0,0,0.6)'; ctx.stroke();
    ctx.lineWidth = 1.5; ctx.strokeStyle = yellow; ctx.setLineDash(dashed ? [5, 4] : []); ctx.stroke(); ctx.setLineDash([]);
  };
  /** @param {Point} q screen point */
  const cross = (q) => {
    ctx.beginPath();
    ctx.moveTo(q.x - 7, q.y); ctx.lineTo(q.x + 7, q.y); ctx.moveTo(q.x, q.y - 7); ctx.lineTo(q.x, q.y + 7);
    ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(0,0,0,0.7)'; ctx.stroke();
    ctx.lineWidth = 1.5; ctx.strokeStyle = yellow; ctx.stroke();
  };
  /** @param {Point} p image point */
  const offset = (p) => {
    const o = offsetToOutline(s, p);
    return o ? ` ${o.side} ${o.d < 0 ? '−' : '+'}${Math.abs(o.d).toFixed(1)}` : '';
  };
  const S = pts.map((p) => toScreen(v, p));

  if (m.mode === 'polygon') {
    if (pts.length > 2) {
      ctx.beginPath();
      S.forEach((q, i) => (i ? ctx.lineTo(q.x, q.y) : ctx.moveTo(q.x, q.y)));
      ctx.closePath();
      ctx.fillStyle = 'rgba(255,224,102,0.12)';
      ctx.fill();
    }
    if (pts.length > 1) stroke(S, false, pts.length > 2 && !live);
    if (live) {
      const L = toScreen(v, live);
      stroke([S[S.length - 1], L], true);
      if (pts.length > 1) stroke([L, S[0]], true);
    }
    ctx.textAlign = 'left';
    S.forEach((q, i) => { cross(q); outlinedText(ctx, String(i + 1), q.x + 9, q.y + 10, yellow); });
    if (pts.length > 2) {
      const c = S.reduce((acc, q) => ({ x: acc.x + q.x / S.length, y: acc.y + q.y / S.length }), { x: 0, y: 0 });
      ctx.textAlign = 'center';
      outlinedText(ctx, `${polygonArea(pts).toFixed(0)} px²`, c.x, c.y - 7, yellow);
      outlinedText(ctx, `perimeter ${pathLength(pts, true).toFixed(1)} px`, c.x, c.y + 7, yellow);
    }
    ctx.restore();
    return;
  }

  const a = pts[0], b = m.mode === 'distance' ? pts[1] || null : null;
  const end = b || live;
  if (end) {
    const A = S[0], B = toScreen(v, end);
    stroke([A, B], !b);
    const dx = end.x - a.x, dy = end.y - a.y;
    ctx.textAlign = 'center';
    outlinedText(ctx, `${Math.hypot(dx, dy).toFixed(1)} px`, (A.x + B.x) / 2, (A.y + B.y) / 2 - 12, yellow);
  }
  ctx.textAlign = 'left';
  const named = /** @type {[Point | null, string][]} */ (m.mode === 'point' ? [[a, '']] : [[a, 'A'], [b, 'B']]);
  for (const [p, name] of named) {
    if (!p) continue;
    const q = toScreen(v, p);
    cross(q);
    const label = m.mode === 'point' ? `(${p.x.toFixed(1)}, ${p.y.toFixed(1)})${offset(p)}` : `${name}${offset(p)}`;
    outlinedText(ctx, label, q.x + 9, q.y + 10, yellow);
  }
  ctx.restore();
}

/**
 * Measure mode: dashed lines through the pointer, horizontal and vertical, across the whole view,
 * to line up the next point with landmarks of the photo (or the edges beyond it).
 * @param {CanvasRenderingContext2D} ctx @param {View} v @param {{w: number, h: number}} box @param {Point} p image point
 */
function drawCrossGuides(ctx, v, box, p) {
  const q = toScreen(v, p);
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(0, q.y); ctx.lineTo(box.w, q.y);
  ctx.moveTo(q.x, 0); ctx.lineTo(q.x, box.h);
  ctx.lineWidth = 2.5; ctx.strokeStyle = 'rgba(0,0,0,0.45)'; ctx.stroke();
  ctx.lineWidth = 1; ctx.strokeStyle = 'rgba(255,224,102,0.9)'; ctx.setLineDash([6, 4]); ctx.stroke();
  ctx.restore();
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
  const loupe = createLoupe(root);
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
  addEventListener('keydown', (e) => { if (e.key === 'Shift') setShift(true); });
  addEventListener('keyup', (e) => { if (e.key === 'Shift') setShift(false); });
  addEventListener('blur', () => setShift(false));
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
    return { state: s, derived: derive(s), image: env.getImage(), overlays: env.getOverlays(), colors, ...extra };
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
    drawMeasure(ctx, view, env_.state, measured(pointer));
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
        if (s.hoverLoupe || measureLive(s) || (s.measure.on && s.crossGuides)) requestDraw(); // loupe, live line or guide lines at the pointer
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
      const ip = toImage(view, p);
      const target = { x: ip.x + gesture.offset.x, y: ip.y + gesture.offset.y };
      gesture.target = target;
      gesture.last = p;
      const h = gesture.hit;
      if (h.kind === 'point') store.dispatch({ type: 'movePoint', edge: h.edge, id: h.id, x: target.x, y: target.y, transient: true });
      else if (h.kind === 'arc') store.dispatch({ type: 'setArc', name: h.name, x: target.x, y: target.y, transient: true });
      else store.dispatch({ type: 'pinCorner', name: h.name, x: target.x, y: target.y, transient: true });
      trash.hover(e.clientX, e.clientY);
      loupe.place(p, gesture.type, box);
      requestDraw();
    }
  });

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
    const ip = toImage(view, g.start);
    const s = store.getState();
    if (s.image && s.measure.on) {
      const mp = e.shiftKey ? constrainMeasure(s, ip) : ip; // Shift: horizontal or vertical to the last point
      store.dispatch({ type: 'measurePoint', x: mp.x, y: mp.y });
      if (env.onPointer) env.onPointer(mp); // phones have no hover: the readout shows the tap
      return;
    }
    if (!s.showPicks) { if (s.image && env.onHiddenTap) env.onHiddenTap(); return; }
    if (s.image && ip.x >= -0.5 && ip.y >= -0.5 && ip.x <= s.image.width - 0.5 && ip.y <= s.image.height - 0.5) {
      store.dispatch({ type: placesCorner(s) ? 'addCorner' : 'addPoint', x: ip.x, y: ip.y });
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
  let trackpadUntil = 0; // a running trackpad gesture keeps panning
  canvas.addEventListener('wheel', (e) => {
    if (!store.getState().image) return;
    e.preventDefault();
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? box.h : 1;
    const at = local(/** @type {any} */ (e));
    if (e.ctrlKey) {
      view = zoomAt(view, Math.exp(-e.deltaY * unit * 0.01), at);
    } else if (isTrackpadSwipe(e) || e.timeStamp < trackpadUntil) {
      trackpadUntil = e.timeStamp + 250;
      view = { ...view, tx: view.tx - e.deltaX * unit, ty: view.ty - e.deltaY * unit };
    } else {
      view = zoomAt(view, Math.exp(-e.deltaY * unit * 0.0015), at);
    }
    requestDraw();
  }, { passive: false });

  /** Mouse wheels scroll in whole notches (lines in Firefox; >= ~50 px and multiples of 120
   * in wheelDelta elsewhere) and never sideways; anything else is a trackpad swipe.
   * @param {WheelEvent} e */
  function isTrackpadSwipe(e) {
    if (e.deltaMode === 1 || e.deltaMode === 2) return false;
    if (e.deltaX !== 0 || Math.abs(e.deltaY) < 50) return true;
    const wd = /** @type {any} */ (e).wheelDeltaY;
    return typeof wd === 'number' && wd !== 0 && Math.abs(wd) % 120 !== 0;
  }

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
// Section: loupe — magnified view while dragging a point, or following the mouse (hover loupe)
// ==========================================================================

/** @param {HTMLElement} root */
function createLoupe(root) {
  const SIZE = 140;
  const el = document.createElement('canvas');
  el.className = 'loupe';
  root.appendChild(el);
  const ctx = /** @type {CanvasRenderingContext2D} */ (el.getContext('2d'));
  const dpr = () => window.devicePixelRatio || 1;

  return {
    /** @param {boolean} on */
    show(on) { el.classList.toggle('loupe--visible', on); },
    /** Next to the cursor; above the finger on touch, so the finger does not hide it.
     * @param {Point} p @param {string} type @param {{w: number, h: number}} box */
    place(p, type, box) {
      let x = type === 'touch' ? p.x - SIZE / 2 : p.x + 28;
      let y = type === 'touch' ? p.y - SIZE - 70 : p.y - SIZE - 28;
      if (x + SIZE > box.w - 4) x = p.x - SIZE - 28;
      if (y < 4) y = type === 'touch' ? p.y + 70 : p.y + 28;
      el.style.transform = `translate(${Math.max(4, x)}px, ${Math.max(4, y)}px)`;
    },
    /** @param {View} v @param {any} sceneEnv @param {Point} center image point */
    draw(v, sceneEnv, center) {
      const r = dpr();
      if (el.width !== SIZE * r) { el.width = SIZE * r; el.height = SIZE * r; }
      const scale = Math.min(32, Math.max(2, v.scale * 4));
      const lv = { scale, tx: SIZE / 2 - center.x * scale, ty: SIZE / 2 - center.y * scale };
      drawScene(ctx, lv, { w: SIZE, h: SIZE, dpr: r }, { ...sceneEnv, photoAlpha: 1 }); // the loupe is for placing points: always the full photo
      ctx.setTransform(r, 0, 0, r, 0, 0);
      drawMeasure(ctx, lv, sceneEnv.state, sceneEnv.measurePointer || center);
      ctx.strokeStyle = 'rgba(255,255,255,0.9)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(SIZE / 2, 0); ctx.lineTo(SIZE / 2, SIZE / 2 - 8); ctx.moveTo(SIZE / 2, SIZE / 2 + 8); ctx.lineTo(SIZE / 2, SIZE);
      ctx.moveTo(0, SIZE / 2); ctx.lineTo(SIZE / 2 - 8, SIZE / 2); ctx.moveTo(SIZE / 2 + 8, SIZE / 2); ctx.lineTo(SIZE, SIZE / 2);
      ctx.stroke();
    },
  };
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
function createMinimap(root, store, viewer, getImage) {
  const MAX = 160;
  const el = document.createElement('div');
  el.className = 'minimap minimap--hidden'; // shown once there is an image: no fade-out flash on load
  el.innerHTML = `
    <canvas class="minimap__canvas"></canvas>
    <div class="minimap__bar">
      <button type="button" class="minimap__fit" data-action="fit" title="Fit the image (F)" aria-label="Fit the image"><svg class="minimap__icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" fill="none" stroke="currentColor" stroke-width="2"/></svg></button>
      <button type="button" class="minimap__zoom" data-action="zoom-preset" title="Zoom: fit / 100 % / 400 %">100 %</button>
      <button type="button" class="minimap__toggle" data-action="minimap-toggle" title="Collapse the overview">▾</button>
    </div>`;
  root.appendChild(el);
  const canvas = /** @type {HTMLCanvasElement} */ (el.querySelector('canvas'));
  const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
  const zoomBtn = /** @type {HTMLButtonElement} */ (el.querySelector('[data-action="zoom-preset"]'));
  const fitBtn = /** @type {HTMLButtonElement} */ (el.querySelector('[data-action="fit"]'));
  const toggleBtn = /** @type {HTMLButtonElement} */ (el.querySelector('[data-action="minimap-toggle"]'));
  /** @type {HTMLCanvasElement | null} */
  let thumb = null;
  /** @type {any} */
  let thumbFor = null;
  let collapsed = false;
  let size = { w: MAX, h: MAX, s: 1 };

  function ensureThumb() {
    const s = store.getState(), img = getImage();
    if (!s.image || !img) return false;
    if (thumbFor === img && thumb) return true;
    const k = Math.min(MAX / s.image.width, MAX / s.image.height);
    size = { w: Math.max(1, Math.round(s.image.width * k)), h: Math.max(1, Math.round(s.image.height * k)), s: k };
    thumb = document.createElement('canvas');
    thumb.width = size.w; thumb.height = size.h;
    /** @type {CanvasRenderingContext2D} */ (thumb.getContext('2d')).drawImage(img, 0, 0, size.w, size.h);
    thumbFor = img;
    return true;
  }

  function update() {
    const s = store.getState();
    if (!ensureThumb() || !thumb) { el.classList.add('minimap--hidden'); return; }
    const v = viewer.getView(), box = viewer.getBox();
    const W = s.image.width, H = s.image.height;
    const tl = viewer.toImage({ x: 0, y: 0 }), br = viewer.toImage({ x: box.w, y: box.h });
    const all = tl.x <= -0.5 && tl.y <= -0.5 && br.x >= W - 0.5 && br.y >= H - 0.5;
    el.classList.remove('minimap--hidden');
    el.classList.toggle('minimap--fit', all); // overview not needed: only the zoom factor shows
    el.classList.toggle('minimap--collapsed', collapsed);
    toggleBtn.hidden = all;
    zoomBtn.textContent = `${Math.round(v.scale * 100)} %`;
    fitBtn.disabled = all && Math.abs(v.scale / viewer.fitScale() - 1) < 1e-3; // already fitted
    if (collapsed || all) return;
    const r = window.devicePixelRatio || 1;
    if (canvas.width !== size.w * r) { canvas.width = size.w * r; canvas.height = size.h * r; }
    canvas.style.width = `${size.w}px`; canvas.style.height = `${size.h}px`;
    ctx.setTransform(r, 0, 0, r, 0, 0);
    ctx.drawImage(thumb, 0, 0, size.w, size.h);
    const k = size.s;
    const d = derive(s);
    if (d.quad && s.showPicks && s.show.lines) {
      ctx.beginPath();
      d.quad.forEach((/** @type {Point} */ p, /** @type {number} */ i) => { if (i) ctx.lineTo((p.x + 0.5) * k, (p.y + 0.5) * k); else ctx.moveTo((p.x + 0.5) * k, (p.y + 0.5) * k); });
      ctx.closePath(); ctx.strokeStyle = 'rgba(255,255,255,0.8)'; ctx.lineWidth = 1; ctx.stroke();
    }
    ctx.fillStyle = '#fff';
    if (s.showPicks && s.show.points) for (const e of EDGES) for (const p of s.points[e]) if (!p.sample) ctx.fillRect((p.x + 0.5) * k - 1, (p.y + 0.5) * k - 1, 2, 2);
    const x0 = (tl.x + 0.5) * k, y0 = (tl.y + 0.5) * k, x1 = (br.x + 0.5) * k, y1 = (br.y + 0.5) * k;
    ctx.fillStyle = 'rgba(0,0,0,0.45)';
    ctx.beginPath(); ctx.rect(0, 0, size.w, size.h); ctx.rect(x0, y0, x1 - x0, y1 - y0); ctx.fill('evenodd');
    ctx.strokeStyle = '#ffeb3b'; ctx.lineWidth = 1.5; ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
  }

  // click or drag in the overview: centre the view there
  let dragging = false;
  /** @param {PointerEvent} e */
  const centerAt = (e) => {
    const r = canvas.getBoundingClientRect();
    viewer.centerOn({ x: (e.clientX - r.left) / size.s - 0.5, y: (e.clientY - r.top) / size.s - 0.5 });
  };
  canvas.addEventListener('pointerdown', (e) => { dragging = true; canvas.setPointerCapture(e.pointerId); centerAt(e); });
  canvas.addEventListener('pointermove', (e) => { if (dragging) centerAt(e); });
  canvas.addEventListener('pointerup', () => { dragging = false; });
  canvas.addEventListener('pointercancel', () => { dragging = false; });

  fitBtn.addEventListener('click', () => viewer.fit());
  zoomBtn.addEventListener('click', () => {
    const fit = viewer.fitScale(), cur = viewer.getView().scale;
    const presets = [fit, 1, 4].sort((a, b) => a - b);
    const next = presets.find((p) => p > cur * 1.01);
    if (next === undefined || Math.abs(next - fit) < 1e-6) viewer.fit();
    else viewer.zoomTo(next);
  });
  toggleBtn.addEventListener('click', () => {
    collapsed = !collapsed;
    toggleBtn.textContent = collapsed ? '▴' : '▾';
    toggleBtn.title = collapsed ? 'Show the overview' : 'Collapse the overview';
    update();
  });

  return { update, element: el };
}

export { createViewer, createMinimap, crispLine, drawScene, snapView, fitView, zoomAt, toScreen, toImage };
