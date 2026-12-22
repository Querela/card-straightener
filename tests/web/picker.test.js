// Tests for the pure parts of the web picker: node --test tests/web/ (or npm test)
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const path = require('node:path');

const G = require('../../src/web/geometry.js');
const P = require('../../src/web/picker.js');
const S = require('../../src/web/storage.js');
const fixtures = require('../fixtures/picker-fixtures.json');

const close = (a, b, tol = 1e-6, msg = '') => assert.ok(Math.abs(a - b) <= tol, `${msg} ${a} vs ${b} (tol ${tol})`);
const pt = (x, y) => ({ x, y });

// ---------------------------------------------------------------- geometry

test('fitLine: exact for 2 points, least squares for more', () => {
  const two = G.fitLine([pt(0, 0), pt(10, 10)]);
  close(G.signedDistance(two.line, pt(5, 5)), 0);
  close(Math.hypot(two.line[0], two.line[1]), 1);
  // horizontal line y = 3 with symmetric noise: TLS gives exactly y = 3
  const many = G.fitLine([pt(0, 2), pt(10, 4), pt(20, 2), pt(30, 4)]);
  close(Math.abs(G.signedDistance(many.line, pt(15, 3))), 0, 1e-9);
  // vertical line (would break y = ax + b regression)
  const vert = G.fitLine([pt(7, 0), pt(7, 50), pt(7, 100)]);
  close(Math.abs(vert.line[0]), 1);
  close(G.signedDistance(vert.line, pt(7, 1234)), 0);
  assert.equal(G.fitLine([pt(1, 1)]), null);
  assert.equal(G.fitLine([pt(1, 1), pt(1, 1)]), null);
});

test('intersect and clipLine', () => {
  const h = G.lineThrough(pt(0, 5), pt(10, 5));
  const v = G.lineThrough(pt(3, 0), pt(3, 10));
  const x = G.intersect(h, v);
  close(x.x, 3); close(x.y, 5);
  assert.equal(G.intersect(h, G.lineThrough(pt(0, 8), pt(10, 8))), null); // parallel
  const seg = G.clipLine(G.lineThrough(pt(0, 0), pt(1, 1)), { x0: 0, y0: 0, x1: 100, y1: 50 });
  const xs = seg.map((p) => p.x).sort((a, b) => a - b);
  close(xs[0], 0); close(xs[1], 50);
  assert.equal(G.clipLine(h, { x0: 0, y0: 10, x1: 10, y1: 20 }), null); // outside
});

test('neighbour segments follow the point order along the edge', () => {
  // points given out of order on a bent edge: segments must join neighbours (0-5, 5-10)
  const pts = [pt(10, 0), pt(0, 0), pt(5, 1)];
  const sorted = G.sortAlong(pts);
  const xs = sorted.map((p) => p.x);
  assert.ok(JSON.stringify(xs) === '[0,5,10]' || JSON.stringify(xs) === '[10,5,0]', `order ${xs}`);
  const lines = G.neighbourLines(pts);
  assert.equal(lines.length, 2);
  for (const l of lines) close(G.signedDistance(l, pt(5, 1)), 0); // both segments pass through the middle point
});

test('orderCorners and isConvex', () => {
  const quad = [pt(100, 300), pt(10, 10), pt(210, 300), pt(120, 10)];
  const o = G.orderCorners(quad);
  assert.deepEqual(o, [pt(10, 10), pt(120, 10), pt(210, 300), pt(100, 300)]);
  assert.ok(G.isConvex(o));
  assert.ok(!G.isConvex([pt(0, 0), pt(10, 0), pt(2, 2), pt(0, 10)])); // dent
  assert.ok(!G.isConvex([pt(0, 0), pt(10, 10), pt(10, 0), pt(0, 10)])); // bow tie
  // a card lying sideways: the short image-left side becomes the top (as order_corners in Python)
  const side = [pt(0, 0), pt(300, 0), pt(300, 200), pt(0, 200)];
  assert.deepEqual(G.orderCorners(side), [pt(0, 200), pt(0, 0), pt(300, 0), pt(300, 200)]);
  assert.deepEqual(G.orderCorners(side, false), side);
});

test('homography matches cv2.getPerspectiveTransform', () => {
  for (const c of fixtures.homographies) {
    const src = c.src.map(([x, y]) => pt(x, y)), dst = c.dst.map(([x, y]) => pt(x, y));
    const H = G.homography(src, dst);
    H.forEach((v, i) => close(v, c.H[i], 1e-6 * Math.max(1, Math.abs(c.H[i])), `H[${i}]`));
    c.points.forEach(([x, y], i) => {
      const m = G.applyH(H, pt(x, y));
      close(m.x, c.mapped[i][0], 1e-3); close(m.y, c.mapped[i][1], 1e-3);
    });
    const back = G.applyH(G.invert3(H), G.applyH(H, pt(123, 456)));
    close(back.x, 123, 1e-6); close(back.y, 456, 1e-6);
  }
});

// ---------------------------------------------------------------- model

function storeWithImage() {
  const store = P.createStore();
  store.dispatch({ type: 'loadImage', image: { name: 'x.jpg', sha256: 'abc', width: 1000, height: 1000, source: 'file', path: null, orientation: 'browser' } });
  return store;
}

/** 2 points on each side of the axis-aligned rectangle (100,100)-(700,900). */
function pickRectangle(store) {
  for (const [x, y] of [[200, 100], [600, 100], [700, 200], [700, 800], [600, 900], [200, 900], [100, 800], [100, 200]]) {
    store.dispatch({ type: 'addPoint', x, y });
  }
}

test('adding points advances the active edge after two points', () => {
  const store = storeWithImage();
  assert.equal(store.getState().activeEdge, 'top');
  store.dispatch({ type: 'addPoint', x: 1, y: 1 });
  assert.equal(store.getState().activeEdge, 'top');
  store.dispatch({ type: 'addPoint', x: 2, y: 1 });
  assert.equal(store.getState().activeEdge, 'right');
  // a third point on an edge that is already done does not jump around
  store.dispatch({ type: 'setActiveEdge', edge: 'top' });
  store.dispatch({ type: 'addPoint', x: 3, y: 1 });
  assert.equal(store.getState().activeEdge, 'top');
  assert.equal(store.getState().points.top.length, 3);
});

test('corners are the intersections of the edge lines', () => {
  const store = storeWithImage();
  pickRectangle(store);
  const d = P.derive(store.getState());
  const expect = { TL: [100, 100], TR: [700, 100], BR: [700, 900], BL: [100, 900] };
  for (const c of P.CORNERS) { close(d.corners[c].x, expect[c][0], 1e-9); close(d.corners[c].y, expect[c][1], 1e-9); }
  assert.ok(d.quad && d.convex);
  close(d.diagonal, Math.hypot(600, 800), 1e-9);
});

test('pinning a corner reports its distance to the intersection', () => {
  const store = storeWithImage();
  pickRectangle(store);
  store.dispatch({ type: 'pinCorner', name: 'TL', x: 103, y: 104 });
  const d = P.derive(store.getState());
  close(d.corners.TL.x, 103); close(d.pinDistance.TL, 5);
  assert.equal(d.pinDistance.TR, null);
  store.dispatch({ type: 'unpinCorner', name: 'TL' });
  close(P.derive(store.getState()).corners.TL.x, 100, 1e-9);
});

test('undo/redo; a drag (checkpoint + transient moves) is one undo step', () => {
  const store = storeWithImage();
  pickRectangle(store);
  const id = store.getState().points.top[0].id;
  store.dispatch({ type: 'checkpoint' });
  for (let i = 1; i <= 5; i++) store.dispatch({ type: 'movePoint', edge: 'top', id, x: 200 + i, y: 100, transient: true });
  assert.equal(store.getState().points.top[0].x, 205);
  store.dispatch({ type: 'undo' });
  assert.equal(store.getState().points.top[0].x, 200);
  store.dispatch({ type: 'redo' });
  assert.equal(store.getState().points.top[0].x, 205);
  // undo everything: back to no points; loading an image clears the history
  while (store.history.canUndo) store.dispatch({ type: 'undo' });
  assert.equal(P.EDGES.reduce((n, e) => n + store.getState().points[e].length, 0), 0);
  store.dispatch({ type: 'redo' });
  store.dispatch({ type: 'loadImage', image: store.getState().image });
  assert.ok(!store.history.canUndo);
});

test('undo/redo labels name the action they revert', () => {
  const store = storeWithImage();
  assert.equal(store.history.undoLabel, null);
  store.dispatch({ type: 'addPoint', x: 200, y: 100 }); // goes to the active edge
  assert.equal(store.history.undoLabel, 'add point (top)');
  const id = store.getState().points.top[0].id;
  store.dispatch({ type: 'checkpoint', label: 'move point (top)' });
  store.dispatch({ type: 'movePoint', edge: 'top', id, x: 210, y: 100, transient: true });
  assert.equal(store.history.undoLabel, 'move point (top)');
  store.dispatch({ type: 'relabel', label: 'delete point (top)' }); // drag ended on the trash
  store.dispatch({ type: 'deletePoint', edge: 'top', id, transient: true });
  assert.equal(store.history.undoLabel, 'delete point (top)');
  store.dispatch({ type: 'undo' });
  assert.equal(store.history.redoLabel, 'delete point (top)');
  assert.equal(store.history.undoLabel, 'add point (top)');
});

test('undo/redo several steps at once; label lists for the history menus', () => {
  const store = storeWithImage();
  for (let i = 0; i < 5; i++) store.dispatch({ type: 'addPoint', edge: 'top', x: 100 + 10 * i, y: 100 });
  assert.deepEqual(store.history.pastLabels, Array(5).fill('add point (top)'));
  store.dispatch({ type: 'undo', steps: 3 });
  assert.equal(store.getState().points.top.length, 2);
  assert.equal(store.history.futureLabels.length, 3);
  store.dispatch({ type: 'undo', steps: Infinity }); // back to the start
  assert.equal(store.getState().points.top.length, 0);
  assert.ok(!store.history.canUndo);
  store.dispatch({ type: 'redo', steps: Infinity }); // and all the way forward
  assert.equal(store.getState().points.top.length, 5);
  assert.ok(!store.history.canRedo);
});

test('residuals: + is outside the card, - is inside, on every edge', () => {
  const store = storeWithImage();
  // a 600×800 rectangle; the middle point of each edge is 3 px outside
  const add = (edge, ...xy) => xy.forEach(([x, y]) => store.dispatch({ type: 'addPoint', edge, x, y }));
  add('top', [100, 100], [400, 97], [700, 100]);
  add('right', [700, 100], [703, 500], [700, 900]);
  add('bottom', [100, 900], [400, 903], [700, 900]);
  add('left', [100, 100], [97, 500], [100, 900]);
  const d = P.derive(store.getState());
  for (const e of P.EDGES) {
    const r = d.lines[e].residuals;
    assert.ok(r[1] > 1.9, `${e}: middle point outside -> positive (${r})`);
    assert.ok(r[0] < 0 && r[2] < 0, `${e}: end points inside -> negative (${r})`);
  }
});

test('delete and move points between edges', () => {
  const store = storeWithImage();
  pickRectangle(store);
  const p = store.getState().points.left[0];
  store.dispatch({ type: 'setPointEdge', edge: 'left', id: p.id, to: 'top' });
  assert.equal(store.getState().points.left.length, 1);
  assert.equal(store.getState().points.top.length, 3);
  store.dispatch({ type: 'deletePoint', edge: 'top', id: p.id });
  assert.equal(store.getState().points.top.length, 2);
  assert.equal(P.derive(store.getState()).quad, null); // left has only one point now
});

test('adoptQuad places 2 points per side; picks round-trip', () => {
  const store = storeWithImage();
  const quad = [pt(100, 100), pt(700, 120), pt(690, 900), pt(110, 880)];
  store.dispatch({ type: 'adoptQuad', quad });
  const d = P.derive(store.getState());
  quad.forEach((q, i) => { close(d.quad[i].x, q.x, 1e-6); close(d.quad[i].y, q.y, 1e-6); });
  const picks = P.picks(store.getState());
  const store2 = storeWithImage();
  store2.dispatch({ type: 'restorePicks', picks: JSON.parse(JSON.stringify(picks)) });
  assert.deepEqual(P.picks(store2.getState()), picks);
});

test('derive is memoised by state identity', () => {
  const store = storeWithImage();
  pickRectangle(store);
  const a = P.derive(store.getState());
  store.dispatch({ type: 'setAid', mask: 'inside', preview: true }); // does not touch points
  assert.equal(P.derive(store.getState()), a);
  store.dispatch({ type: 'addPoint', x: 400, y: 100, edge: 'top' });
  assert.notEqual(P.derive(store.getState()), a);
});

// ---------------------------------------------------------------- storage

test('reconnect back-off: fast retries, then every 5 minutes', () => {
  assert.equal(S.nextDelay(0), S.HEARTBEAT);
  assert.deepEqual([1, 2, 3, 4, 5].map(S.nextDelay), [1000, 2000, 5000, 10000, 20000]);
  assert.equal(S.nextDelay(6), 5 * 60 * 1000);
  assert.equal(S.nextDelay(100), 5 * 60 * 1000);
  assert.deepEqual([0, 1, 5, 6].map(S.statusFor), ['connected', 'reconnecting', 'reconnecting', 'offline']);
});

test('SHA-256 fallback matches node crypto', () => {
  for (const n of [0, 1, 55, 56, 63, 64, 65, 1000, 100003]) {
    const bytes = crypto.randomBytes(n);
    assert.equal(S.sha256Fallback(new Uint8Array(bytes)), crypto.createHash('sha256').update(bytes).digest('hex'), `length ${n}`);
  }
});

test('countPoints', () => {
  assert.equal(S.countPoints({ points: { top: [[1, 2], [3, 4]], left: [[0, 0]] } }), 3);
  assert.equal(S.countPoints(null), 0);
  assert.ok(path.basename(__filename).endsWith('.test.js'));
});

// ---------------------------------------------------------------- import

test('parseCornerFile: one JSON object, an array, or JSON Lines with comments', () => {
  assert.deepEqual(P.parseCornerFile('{"a": 1}\n'), [{ a: 1 }]);
  assert.deepEqual(P.parseCornerFile('[{"a": 1}, {"a": 2}]'), [{ a: 1 }, { a: 2 }]);
  assert.deepEqual(P.parseCornerFile('# comment\n{"a": 1}\n\n{"a": 2}\n'), [{ a: 1 }, { a: 2 }]);
  assert.throws(() => P.parseCornerFile('{"a": 1}\nnope'), /line 2/);
});

test('recordPicks and findRecord: points first, else the quad; match by hash, then name', () => {
  const saved = { name: 'card.jpg', sha256: 'abc', points: { top: [[1, 2], [3, 4]], right: [['5', 6]] }, pinned: { TL: [0, 0], TR: null } };
  const r = P.recordPicks(saved);
  assert.deepEqual(r.points.right, [[5, 6]]);
  assert.deepEqual(r.pinned, { TL: [0, 0] });
  assert.equal(r.fromQuad, false);
  const ref = { path: 'examples/card.jpg', quad: [[0, 0], [100, 0], [100, 140], [0, 140]] };
  const q = P.recordPicks(ref);
  assert.equal(q.fromQuad, true);
  assert.deepEqual(q.points.top, [[25, 0], [75, 0]]);
  assert.equal(P.recordPicks({ quad: [[0, 0]] }), null);
  const img = { name: 'card.jpg', sha256: 'abc' };
  assert.equal(P.findRecord([ref, saved], img).match, 'sha256');
  assert.equal(P.findRecord([ref], { name: 'card.jpg', sha256: 'zzz' }).match, 'name');
  assert.equal(P.findRecord([ref], { name: 'other.jpg', sha256: 'zzz' }).match, 'none');
  assert.equal(P.findRecord([ref, { path: 'x.jpg', quad: ref.quad }], { name: 'other.jpg', sha256: 'zzz' }), null);
});

test('restorePicks with merge adds points and keeps existing pins', () => {
  const store = P.createStore();
  store.dispatch({ type: 'addPoint', x: 1, y: 1, edge: 'top' });
  store.dispatch({ type: 'pinCorner', name: 'TL', x: 0, y: 0 });
  store.dispatch({ type: 'restorePicks', merge: true, imported: true, picks: { points: { top: [[9, 9]], left: [[2, 2]] }, pinned: { TL: [5, 5], BR: [7, 7] } } });
  const s = store.getState();
  assert.deepEqual(P.picks(s).points.top, [[1, 1], [9, 9]]);
  assert.deepEqual(P.picks(s).pinned, { TL: [0, 0], BR: [7, 7] });
  assert.equal(new Set(P.EDGES.flatMap((e) => s.points[e].map((p) => p.id))).size, 3); // ids stay unique
  assert.equal(store.history.undoLabel, 'add imported points');
});

// ---------------------------------------------------------------- outline guides (bend, arc, outline line)

test('outline guides: outside the line fit, saved apart as guides, promoted or removed', () => {
  const store = P.createStore();
  const quad = [pt(0, 0), pt(100, 0), pt(100, 140), pt(0, 140)];
  // a bulging top edge in the bend guides must not move the corners
  const bend = { top: [pt(20, -3), pt(50, -4), pt(80, -3)], left: [pt(0, 70)] };
  const arc = { TL: pt(2, 2), BR: pt(98, 138) };
  const outline = [pt(0, 5), pt(5, 0), pt(95, 0), pt(100, 5), pt(100, 135), pt(95, 140), pt(5, 140), pt(0, 135)];
  store.dispatch({ type: 'adoptQuad', quad });
  store.dispatch({ type: 'setGuides', bend, arc, outline });
  let s = store.getState();
  const d = P.derive(s);
  close(d.corners.TL.x, 0, 1e-9); close(d.corners.TL.y, 0, 1e-9);
  assert.equal(P.mainCount(s.points.top), 2);
  assert.equal(P.sampleCount(s.points), 4);
  assert.equal(P.guideCount(s), 6);
  assert.equal(s.outline.length, 8);
  assert.equal(d.lines.top.residuals.length, 5); // residuals for the guides too (+ = outside)
  close(d.lines.top.residuals[3], 4, 1e-9);
  assert.equal(s.activeEdge, 'top');
  assert.equal(store.history.undoLabel, 'adopt the outline guides');
  const saved = P.picks(s);
  assert.deepEqual(saved.points.top, [[25, 0], [75, 0]]);
  assert.deepEqual(saved.guides.bend.top, [[20, -3], [50, -4], [80, -3]]);
  assert.deepEqual(saved.guides.arc, { TL: [2, 2], BR: [98, 138] });
  assert.equal(saved.guides.bend.right, undefined); // only edges with guides
  assert.equal(saved.outline, undefined); // the outline line is display only
  const back = P.fromPicks(saved, 1);
  assert.equal(back.points.top.filter((p) => p.sample).length, 3);
  assert.deepEqual(back.arcs.BR, pt(98, 138));
  assert.deepEqual(P.recordPicks(saved).guides.bend.left, [[0, 70]]);
  assert.deepEqual(P.recordPicks(saved).guides.arc.TL, [2, 2]);

  const id = s.points.top.find((p) => p.sample).id;
  store.dispatch({ type: 'promoteSample', edge: 'top', id });
  s = store.getState();
  assert.equal(P.mainCount(s.points.top), 3);
  assert.equal(store.history.undoLabel, 'use guide as point (top)');
  store.dispatch({ type: 'removeGuides' });
  s = store.getState();
  assert.equal(P.guideCount(s), 0);
  assert.equal(s.outline, null);
  assert.equal(P.picks(s).guides, undefined);
  assert.equal(P.mainCount(s.points.top), 3);
  store.dispatch({ type: 'undo' }); // undo brings back guides, arcs and the line
  s = store.getState();
  assert.equal(P.sampleCount(s.points), 3);
  assert.deepEqual(s.arcs.TL, pt(2, 2));
  assert.equal(s.outline.length, 8);
});

test('older saves: the samples key is read as bend guides', () => {
  const old = { points: { top: [[0, 0], [10, 0]] }, pinned: {}, samples: { top: [[5, -1]], right: [[10, 5]] } };
  const r = P.fromPicks(old, 1);
  assert.equal(r.points.top.filter((p) => p.sample).length, 1);
  assert.deepEqual(P.recordPicks(old).guides.bend, { top: [[5, -1]], right: [[10, 5]] });
  const store = P.createStore();
  store.dispatch({ type: 'restorePicks', picks: old });
  assert.deepEqual(P.picks(store.getState()).guides, { bend: { top: [[5, -1]], right: [[10, 5]] } });
  assert.equal(P.recordPicks({ guides: { arc: { TL: [1, 1] } } }).guides.arc.TL[0], 1); // a guide alone is a record
});

test('Adopt corners and outline are independent: re-adopting keeps guides, removing keeps own points', () => {
  const store = P.createStore();
  const quad = [pt(0, 0), pt(100, 0), pt(100, 140), pt(0, 140)];
  store.dispatch({ type: 'setGuides', bend: { top: [pt(50, 0)] } });
  store.dispatch({ type: 'addPoint', x: 30, y: 1, edge: 'top' }); // an own point
  store.dispatch({ type: 'adoptQuad', quad }); // replaces the points, keeps the guides
  let s = store.getState();
  assert.equal(P.sampleCount(s.points), 1);
  assert.equal(P.mainCount(s.points.top), 2);
  assert.ok(s.points.top.filter((p) => !p.sample).every((p) => p.detected));
  const moved = s.points.top.find((p) => p.detected);
  store.dispatch({ type: 'movePoint', edge: 'top', id: moved.id, x: 20, y: 2 });
  store.dispatch({ type: 'addPoint', x: 60, y: 1, edge: 'top' });
  store.dispatch({ type: 'setGuides', bend: { top: [pt(40, 0), pt(70, 0)] } }); // new guides, points untouched
  s = store.getState();
  assert.equal(P.sampleCount(s.points), 2);
  assert.deepEqual(P.picks(s).points.top, [[20, 2], [75, 0], [60, 1]]);
  store.dispatch({ type: 'removeAdopted' }); // moved or not, adopted points go; own ones and guides stay
  s = store.getState();
  assert.deepEqual(P.picks(s).points.top, [[60, 1]]);
  assert.equal(P.sampleCount(s.points), 2);
  assert.equal(store.history.undoLabel, 'remove the adopted points');
  store.dispatch({ type: 'adoptQuad', quad: quad, detected: false }); // reference corners are not "adopted"
  assert.ok(store.getState().points.top.every((p) => !p.detected));
});

// ---------------------------------------------------------------- measuring (grid, offsets, measure mode)

test('gridSteps: auto follows the zoom, fine is denser, a fixed step too dense is hidden', () => {
  assert.deepEqual(G.gridSteps(1, 'auto'), { minor: 10, major: 50, visible: true });
  assert.deepEqual(G.gridSteps(4, 'auto'), { minor: 2, major: 10, visible: true });
  assert.deepEqual(G.gridSteps(40, 'auto'), { minor: 1, major: 5, visible: true }); // never below one pixel
  assert.deepEqual(G.gridSteps(0.1, 'auto'), { minor: 100, major: 500, visible: true });
  assert.equal(G.gridSteps(1, 'fine').minor, 5);
  for (const sc of [0.05, 0.3, 1, 2.5, 7, 13]) {
    const { minor, major } = G.gridSteps(sc, 'auto');
    assert.ok(minor * sc >= 8 - 1e-9 && (minor === 1 || (minor / 2.5) * sc < 8 + 1e-9), `auto minor ${minor} at ${sc}`);
    assert.ok(major >= 5 * minor && /^[15]0*$/.test(String(major)), `major ${major} for minor ${minor}`);
  }
  assert.deepEqual(G.gridSteps(0.5, 1), { minor: 1, major: 5, visible: false });
  assert.equal(G.gridSteps(1, 5).visible, true);
});

test('polygonOffset and nearestSide: negative inside, positive outside, nearest segment', () => {
  const sq = [pt(0, 0), pt(10, 0), pt(10, 10), pt(0, 10)];
  assert.deepEqual(G.polygonOffset(pt(5, 2), sq), { d: -2, i: 0 });
  assert.deepEqual(G.polygonOffset(pt(5, -3), sq), { d: 3, i: 0 });
  close(G.polygonOffset(pt(13, 14), sq).d, 5); // to the corner
  assert.equal(G.polygonOffset(pt(1, 5), sq).i, 3);
  assert.equal(G.nearestSide(pt(9, 5), sq), 'right');
  assert.equal(G.nearestSide(pt(5, 11), sq), 'bottom');
  assert.equal(G.nearestSide(pt(-1, 5), sq), 'left');
});

test('measure mode: A, B, then over; view only; grid kept and measurement cleared on a new image', () => {
  const store = P.createStore();
  store.dispatch({ type: 'loadImage', image: { name: 'a.jpg', sha256: 'x', width: 100, height: 100, source: 'file', path: null, orientation: 'browser' } });
  store.dispatch({ type: 'setGrid', grid: '5' });
  store.dispatch({ type: 'setMeasureMode' });
  assert.deepEqual(store.getState().measure, { on: true, mode: 'distance', points: [] }); // distance is the default
  store.dispatch({ type: 'measurePoint', x: 1, y: 2 });
  store.dispatch({ type: 'measurePoint', x: 4, y: 6 });
  assert.deepEqual(store.getState().measure.points, [pt(1, 2), pt(4, 6)]);
  store.dispatch({ type: 'measurePoint', x: 7, y: 7 });
  assert.deepEqual(store.getState().measure.points, [pt(7, 7)]);
  assert.equal(store.history.canUndo, false); // nothing of it is undoable
  store.dispatch({ type: 'cycleGrid' });
  assert.equal(store.getState().grid, '10');
  store.dispatch({ type: 'setMeasureMode', mode: 'polygon' });
  store.dispatch({ type: 'loadImage', image: { name: 'b.jpg', sha256: 'y', width: 100, height: 100, source: 'file', path: null, orientation: 'browser' } });
  assert.equal(store.getState().grid, '10');
  assert.deepEqual(store.getState().measure, { on: true, mode: 'polygon', points: [] }); // the kind is kept
  store.dispatch({ type: 'setGrid', grid: '100' });
  store.dispatch({ type: 'cycleGrid' });
  assert.equal(store.getState().grid, 'off');
});

test('measure kinds: point replaces, polygon appends; remove last, clear; a new kind clears the points', () => {
  const store = P.createStore();
  store.dispatch({ type: 'loadImage', image: { name: 'a.jpg', sha256: 'x', width: 100, height: 100, source: 'file', path: null, orientation: 'browser' } });
  store.dispatch({ type: 'setMeasureMode', mode: 'point' }); // choosing a kind turns measuring on
  assert.equal(store.getState().measure.on, true);
  store.dispatch({ type: 'measurePoint', x: 1, y: 1 });
  store.dispatch({ type: 'measurePoint', x: 2, y: 3 });
  assert.deepEqual(store.getState().measure.points, [pt(2, 3)]);
  store.dispatch({ type: 'setMeasureMode', mode: 'point' }); // the same kind keeps the points
  assert.equal(store.getState().measure.points.length, 1);
  store.dispatch({ type: 'setMeasureMode', mode: 'polygon' });
  assert.deepEqual(store.getState().measure.points, []);
  for (const [x, y] of [[0, 0], [10, 0], [10, 10], [0, 10]]) store.dispatch({ type: 'measurePoint', x, y });
  assert.equal(store.getState().measure.points.length, 4);
  assert.equal(P.measureLive(store.getState()), true);
  store.dispatch({ type: 'removeMeasurePoint' });
  assert.deepEqual(store.getState().measure.points, [pt(0, 0), pt(10, 0), pt(10, 10)]);
  const before = store.getState();
  store.dispatch({ type: 'clearMeasure' });
  assert.deepEqual(store.getState().measure.points, []);
  store.dispatch({ type: 'removeMeasurePoint' }); // nothing left: no change
  store.dispatch({ type: 'clearMeasure' });
  assert.notEqual(before, store.getState());
  store.dispatch({ type: 'setMeasureMode' }); // M leaves measuring, the kind stays
  assert.deepEqual(store.getState().measure, { on: false, mode: 'polygon', points: [] });
  assert.equal(store.history.canUndo, false);
});

test('constrainMeasure: Shift keeps the next point horizontal or vertical to the last one', () => {
  const m = (mode, pts, on = true) => ({ ...P.initialState(), measure: { on, mode, points: pts } });
  assert.deepEqual(P.constrainMeasure(m('polygon', [pt(0, 0), pt(10, 10)]), pt(30, 14)), pt(30, 10)); // mostly sideways: horizontal
  assert.deepEqual(P.constrainMeasure(m('polygon', [pt(10, 10)]), pt(13, -20)), pt(10, -20)); // mostly up: vertical
  assert.deepEqual(P.constrainMeasure(m('distance', [pt(5, 5)]), pt(9, 7)), pt(9, 5));
  assert.deepEqual(P.constrainMeasure(m('distance', [pt(5, 5), pt(9, 9)]), pt(9, 7)), pt(9, 7)); // starts over: free
  assert.deepEqual(P.constrainMeasure(m('distance', []), pt(9, 7)), pt(9, 7));
  assert.deepEqual(P.constrainMeasure(m('point', [pt(5, 5)]), pt(9, 7)), pt(9, 7));
  assert.deepEqual(P.constrainMeasure(m('polygon', [pt(5, 5)], false), pt(9, 7)), pt(9, 7)); // not measuring
});

test('polygonArea and pathLength', () => {
  const sq = [pt(0, 0), pt(10, 0), pt(10, 10), pt(0, 10)];
  assert.equal(G.polygonArea(sq), 100);
  assert.equal(G.polygonArea([...sq].reverse()), 100); // either orientation
  assert.equal(G.polygonArea(sq.slice(0, 2)), 0);
  assert.equal(G.pathLength(sq), 30);
  assert.equal(G.pathLength(sq, true), 40);
  assert.equal(G.pathLength(sq.slice(0, 2), true), 10); // two points: no closing segment
});

test('offsetToOutline: adopted outline first, else the picked quad, else the hint; measureText', () => {
  let s = { ...P.initialState(), image: { name: 'c.jpg', sha256: 'z', width: 200, height: 200, source: 'file', path: null, orientation: 'browser' } };
  assert.equal(P.offsetToOutline(s, pt(50, 50)), null);
  s = { ...s, hint: { quad: [[10, 10], [110, 10], [110, 150], [10, 150]] } };
  assert.deepEqual(P.offsetToOutline(s, pt(60, 145)), { d: -5, side: 'bottom', ref: 'hint' });
  s = P.reduce(s, { type: 'adoptQuad', quad: [pt(20, 20), pt(100, 20), pt(100, 140), pt(20, 140)] });
  assert.deepEqual(P.offsetToOutline(s, pt(60, 145)), { d: 5, side: 'bottom', ref: 'quad' });
  const outline = [pt(25, 25), pt(95, 25), pt(95, 135), pt(25, 135)];
  s = { ...s, outline };
  assert.deepEqual(P.offsetToOutline(s, pt(60, 145)), { d: 10, side: 'bottom', ref: 'outline' });
  s = { ...s, measure: { on: true, mode: 'distance', points: [pt(60, 130), pt(60, 145)] } };
  assert.equal(P.measureText(s, null),
    'c.jpg  A (60.0, 130.0) bottom −5.0 px [outline] · B (60.0, 145.0) bottom +10.0 px [outline] · distance 15.0 px (dx 0.0, dy 15.0, 90.0°)');
  assert.equal(P.measureText(s, pt(30, 60), true), 'c.jpg  (30.0, 60.0) left −5.0 px [outline]');
  assert.equal(P.measureText({ ...s, measure: { on: false, mode: 'distance', points: [] } }, pt(1, 60)), 'c.jpg  (1.0, 60.0) left +24.0 px [outline]');
  assert.equal(P.measureText({ ...s, measure: { on: true, mode: 'distance', points: [pt(60, 130)] } }, null), 'c.jpg  A (60.0, 130.0) bottom −5.0 px [outline]');
  assert.equal(P.measureText({ ...s, measure: { on: true, mode: 'point', points: [pt(60, 130)] } }, null), 'c.jpg  (60.0, 130.0) bottom −5.0 px [outline]');
  const poly = { ...s, measure: { on: true, mode: 'polygon', points: [pt(30, 30), pt(90, 30), pt(90, 130)] } };
  assert.equal(P.measureText(poly, null), 'c.jpg  polygon 3 points · P1 (30.0, 30.0) top −5.0 px [outline] · P2 (90.0, 30.0) top −5.0 px [outline]'
    + ' · P3 (90.0, 130.0) bottom −5.0 px [outline] · perimeter 276.6 px · area 3000 px²');
  assert.match(P.measureText({ ...poly, measure: { ...poly.measure, points: poly.measure.points.slice(0, 2) } }, null), /polygon 2 points .* perimeter 60\.0 px$/);
  assert.equal(P.measureJSON(poly, pt(1, 1)), '[[30,30],[90,30],[90,130]]');
  assert.equal(P.measureJSON(poly, pt(1.234, 5.66), true), '[[1.2,5.7]]');
  assert.equal(P.measureJSON({ ...s, measure: { on: false, mode: 'distance', points: [] } }, null), '');
});

test('statusHint: no image, drag, measure kinds, hidden points, hover, editing; touch wording', () => {
  const flat = (segs) => segs.map((seg) => seg.map((x) => x.kbd ? `[${x.kbd}]` : x.text).join('')).join(' · ');
  let s = P.initialState();
  assert.match(flat(P.statusHint(s)), /^Open an image/);
  s = { ...s, image: { name: 'c.jpg', sha256: 'z', width: 200, height: 200, source: 'file', path: null, orientation: 'browser' } };
  assert.match(flat(P.statusHint(s)), /^Click adds a point to the Top edge · \[1\]–\[4\] choose the edge · right drag pans/);
  assert.match(flat(P.statusHint(s, { touch: true })), /^Tap adds a point to the Top edge · drag pans · pinch zooms$/);
  assert.match(flat(P.statusHint(s, { hover: 'point' })), /^Drag to move the point · click for its menu · drop it on the trash/);
  assert.match(flat(P.statusHint(s, { hover: 'corner' })), /^Drag to pin the corner/);
  assert.match(flat(P.statusHint(s, { hover: 'point', dragging: true, trash: true })), /^Drop on the trash/);
  assert.match(flat(P.statusHint(s, { dragging: true })), /^Release to pin the corner/);
  assert.match(flat(P.statusHint({ ...s, showPicks: false })), /^Points are hidden: \[H\] shows them/);
  const m = (mode, n) => ({ ...s, measure: { on: true, mode, points: Array.from({ length: n }, (_, i) => pt(i, i)) } });
  assert.match(flat(P.statusHint(m('distance', 0))), /^Click the first point · \[C\] copies .* · \[Esc\] or \[M\] ends measuring/);
  assert.match(flat(P.statusHint(m('distance', 1))), /^Click the second point · \[Shift\] keeps it horizontal or vertical · Right click or \[Backspace\] removes the last point · \[Esc\] clears all/);
  assert.match(flat(P.statusHint(m('distance', 0))), /\[X\] shows guide lines through the pointer/);
  assert.match(flat(P.statusHint({ ...m('distance', 0), crossGuides: true })), /\[X\] hides the guide lines/);
  assert.doesNotMatch(flat(P.statusHint(m('distance', 0), { touch: true })), /\[X\]/);
  assert.doesNotMatch(flat(P.statusHint(m('distance', 2))), /Shift/); // the next click starts over: nothing to align to
  assert.match(flat(P.statusHint(m('distance', 2))), /^A third click starts over/);
  assert.match(flat(P.statusHint(m('point', 1))), /^Click to place the point · Right click or \[Backspace\] removes it/);
  assert.match(flat(P.statusHint(m('polygon', 4))), /^Click to add more points · .* · Copy \(▾ JSON\) copies the points/);
  const touch = flat(P.statusHint(m('polygon', 2), { touch: true }));
  assert.match(touch, /Remove last removes the last point · Clear removes all/);
  assert.doesNotMatch(touch, /Right click|Esc|wheel/);
});

test('measure panel: hidden by default, kept for the next image; hiding ends measure mode', () => {
  const img = (n) => ({ name: n, sha256: n, width: 10, height: 10, source: 'file', path: null, orientation: 'browser' });
  const store = P.createStore();
  store.dispatch({ type: 'loadImage', image: img('a') });
  assert.equal(store.getState().showMeasure, false);
  store.dispatch({ type: 'setShowMeasure', show: true });
  store.dispatch({ type: 'setMeasureMode' });
  store.dispatch({ type: 'measurePoint', x: 1, y: 1 });
  store.dispatch({ type: 'loadImage', image: img('b') });
  assert.equal(store.getState().showMeasure, true);
  store.dispatch({ type: 'measurePoint', x: 2, y: 2 });
  store.dispatch({ type: 'setShowMeasure', show: false });
  assert.deepEqual(store.getState().measure, { on: false, mode: 'distance', points: [] });
  store.dispatch({ type: 'setHoverLoupe' });
  assert.equal(store.getState().hoverLoupe, true);
  store.dispatch({ type: 'loadImage', image: img('c') });
  assert.equal(store.getState().hoverLoupe, true); // a view setting, kept for the next image
  assert.equal(store.getState().crossGuides, false); // measure guide lines: off by default
  store.dispatch({ type: 'setCrossGuides' });
  store.dispatch({ type: 'loadImage', image: img('d') });
  assert.equal(store.getState().crossGuides, true); // kept for the next image too
  assert.equal(store.history.canUndo, false);
});

test('the photo is a layer: on and opaque by default, dimmable like the others', () => {
  let s = P.initialState();
  assert.deepEqual(s.layers.photo, { on: true, opacity: 1 });
  s = P.reduce(s, { type: 'setLayer', name: 'photo', patch: { opacity: 0.3 } });
  assert.deepEqual(s.layers.photo, { on: true, opacity: 0.3 });
  s = P.reduce(s, { type: 'setLayer', name: 'edges', patch: { on: true } });
  assert.deepEqual(s.layers.edges, { on: true, opacity: 0.6 });
});

// ---------------------------------------------------------------- curved edges (plan 09)

test('deriveBend: bend guides give a bulge, straight lines keep the corners; memo; stray guides rejected', () => {
  const store = P.createStore();
  const quad = [pt(0, 0), pt(630, 0), pt(630, 880), pt(0, 880)];
  store.dispatch({ type: 'adoptQuad', quad });
  assert.equal(P.deriveBend(store.getState()).active, false);
  store.dispatch({ type: 'setGuides', bend: { top: [pt(315, -6)] }, arc: { BR: pt(621, 871) } });
  const s = store.getState();
  const b = P.deriveBend(s);
  assert.equal(P.deriveBend(s), b); // memoised
  assert.deepEqual(b.size, [630, 880]);
  assert.equal(b.active, true);
  assert.deepEqual(b.guides, [1, 0, 0, 0]);
  close(b.maxAbs[0], 6, 1e-6); // the bulge peaks at the guide
  close(b.maxAbs[1], 0, 1e-9);
  close(b.radius, 9 / (1 - Math.SQRT1_2), 0.02); // the 45° point 9 px from the corner (BR: far from the bulge)
  close(b.radiusRatio, b.radius / 630, 1e-12);
  close(b.outline.sides[0][24].y, -6, 0.05); // the top side's middle lies on the bulge
  close(P.derive(s).corners.TL.x, 0, 1e-9); // corners still from the edge lines
  // one stray guide 200 px off the right edge: ignored, flagged
  store.dispatch({ type: 'setGuides', bend: { top: [pt(315, -6)], right: [pt(830, 440)] } });
  const r = P.deriveBend(store.getState());
  assert.deepEqual(r.rejected, [false, true, false, false]);
  close(r.maxAbs[1], 0, 1e-9);
  close(r.maxAbs[0], 6, 1e-6);
  assert.equal(r.radius, null); // no arc guides any more
});

test('demotePoint: a point becomes a bend guide, undoable', () => {
  const store = P.createStore();
  store.dispatch({ type: 'adoptQuad', quad: [pt(0, 0), pt(630, 0), pt(630, 880), pt(0, 880)] });
  const id = store.getState().points.top[0].id;
  store.dispatch({ type: 'addPoint', edge: 'top', x: 300, y: -5 });
  const extra = store.getState().points.top.at(-1).id;
  store.dispatch({ type: 'demotePoint', edge: 'top', id: extra });
  let s = store.getState();
  assert.equal(P.mainCount(s.points.top), 2);
  assert.equal(P.sampleCount(s.points), 1);
  assert.equal(store.history.undoLabel, 'use as bend guide (top)');
  assert.ok(P.deriveBend(s).active);
  assert.deepEqual(P.picks(s).guides.bend.top, [[300, -5]]);
  store.dispatch({ type: 'undo' });
  s = store.getState();
  assert.equal(P.sampleCount(s.points), 0);
  assert.equal(P.mainCount(s.points.top), 3);
  // below 2 points the edge loses its line, as with delete
  store.dispatch({ type: 'demotePoint', edge: 'top', id });
  store.dispatch({ type: 'demotePoint', edge: 'top', id: extra });
  assert.equal(P.derive(store.getState()).lines.top, null);
  assert.equal(P.deriveBend(store.getState()), null);
});

test('show groups: one by one, kept by the eye and for the next image; a new point or an entry shows again', () => {
  const store = storeWithImage();
  const s0 = store.getState();
  assert.deepEqual(s0.show, { points: true, lines: true, guides: true, curves: true, outline: true });
  assert.deepEqual(P.SHOW_GROUPS.map((g) => g.value), ['points', 'lines', 'guides', 'curves', 'outline']);
  store.dispatch({ type: 'setShow', group: 'lines', on: false });
  assert.equal(store.getState().show.lines, false);
  assert.equal(store.getState().show.points, true);
  assert.equal(P.reduce(store.getState(), { type: 'setShow', group: 'nope', on: false }), store.getState());
  // the eye hides and shows everything, the checklist stays
  store.dispatch({ type: 'setShowPicks', show: false });
  store.dispatch({ type: 'setShowPicks', show: true });
  assert.equal(store.getState().show.lines, false);
  // an entry ticked while everything is hidden shows everything again
  store.dispatch({ type: 'setShowPicks', show: false });
  store.dispatch({ type: 'setShow', group: 'curves', on: true });
  assert.equal(store.getState().showPicks, true);
  // kept for the next image, not in the undo history
  store.dispatch({ type: 'loadImage', image: { ...store.getState().image, sha256: 'other' } });
  assert.equal(store.getState().show.lines, false);
  assert.equal(store.history.canUndo, false);
  // with both hidden, a new point is a point of the edge line, and it shows the edge points again
  store.dispatch({ type: 'setShow', group: 'points', on: false });
  store.dispatch({ type: 'setShow', group: 'guides', on: false });
  assert.equal(P.addsGuide(store.getState()), false);
  store.dispatch({ type: 'addPoint', x: 10, y: 10 });
  assert.equal(store.getState().points.top.at(-1).sample, undefined);
  assert.deepEqual([store.getState().show.points, store.getState().show.guides], [true, false]);
  store.dispatch({ type: 'setShow', group: 'outline', on: false });
  assert.equal(store.getState().show.outline, false);
  assert.equal(store.getState().show.curves, true); // its own entry, apart from the fitted curves
  store.dispatch({ type: 'undo' });
  assert.equal(store.getState().show.points, true); // undo restores the points, not the view
});

test('edge points hidden, bend guides shown: a click adds a bend guide', () => {
  const store = storeWithImage();
  pickRectangle(store);
  store.dispatch({ type: 'setActiveEdge', edge: 'top' });
  store.dispatch({ type: 'setShow', group: 'points', on: false });
  assert.equal(P.addsGuide(store.getState()), true);
  const flat = (segs) => segs.map((seg) => seg.map((x) => x.kbd ? `[${x.kbd}]` : x.text).join('')).join(' · ');
  assert.match(flat(P.statusHint(store.getState())), /^Click adds a bend guide to the Top edge/);
  store.dispatch({ type: 'addPoint', x: 400, y: 97 });
  const s = store.getState();
  const p = s.points.top.at(-1);
  assert.equal(p.sample, true);
  assert.equal(P.mainCount(s.points.top), 2);
  assert.deepEqual(s.selected, { kind: 'point', edge: 'top', id: p.id });
  assert.equal(s.show.points, false); // the edge points stay hidden
  assert.equal(s.activeEdge, 'top');
  assert.equal(store.history.undoLabel, 'add bend guide (top)');
  assert.ok(P.deriveBend(s).active, 'the guide bends the top edge');
  store.dispatch({ type: 'undo' });
  assert.equal(P.sampleCount(store.getState().points), 0);
  // an explicit kind wins
  store.dispatch({ type: 'addPoint', x: 400, y: 97, sample: false });
  assert.equal(store.getState().points.top.at(-1).sample, undefined);
  assert.equal(store.getState().show.points, true);
});

test('show groups: hiding a group drops a selection in it, and only there', () => {
  const store = storeWithImage();
  pickRectangle(store);
  store.dispatch({ type: 'addPoint', edge: 'top', x: 400, y: 98 });
  const guide = store.getState().points.top.at(-1);
  store.dispatch({ type: 'demotePoint', edge: 'top', id: guide.id });
  assert.ok(store.getState().points.top.find((p) => p.id === guide.id).sample);
  const main = store.getState().points.top[0];
  const sel = (selection) => store.dispatch({ type: 'select', selection });
  sel({ kind: 'point', edge: 'top', id: guide.id });
  store.dispatch({ type: 'setShow', group: 'points', on: false });
  assert.notEqual(store.getState().selected, null); // a guide is not in the points group
  store.dispatch({ type: 'setShow', group: 'guides', on: false });
  assert.equal(store.getState().selected, null);
  store.dispatch({ type: 'setShow', group: 'points', on: true });
  sel({ kind: 'point', edge: 'top', id: main.id });
  store.dispatch({ type: 'setShow', group: 'lines', on: false });
  assert.notEqual(store.getState().selected, null);
  store.dispatch({ type: 'setShow', group: 'points', on: false });
  assert.equal(store.getState().selected, null);
  store.dispatch({ type: 'setShow', group: 'points', on: true });
  sel({ kind: 'corner', name: 'TL' });
  store.dispatch({ type: 'setShow', group: 'points', on: false });
  assert.equal(store.getState().selected, null);
});

test('statusHint names the hidden groups while the eye is on', () => {
  const flat = (segs) => segs.map((seg) => seg.map((x) => x.kbd ? `[${x.kbd}]` : x.text).join('')).join(' · ');
  const store = storeWithImage();
  assert.doesNotMatch(flat(P.statusHint(store.getState())), /Hidden/);
  store.dispatch({ type: 'setShow', group: 'lines', on: false });
  store.dispatch({ type: 'setShow', group: 'curves', on: false });
  assert.match(flat(P.statusHint(store.getState())), /^Click adds a point to the Top edge · Hidden: edge lines, bend curves \(▾ next to the eye\) · /);
  assert.match(flat(P.statusHint(store.getState(), { touch: true })), /Hidden: edge lines, bend curves/);
});

test('place kind: chosen in the edges panel, follows the eye\'s checklist, kept for the next image', () => {
  const store = storeWithImage();
  const st = () => store.getState();
  assert.equal(st().place, 'point');
  assert.deepEqual(P.PLACE_KINDS.map((k) => k.value), ['point', 'guide', 'corner', 'arc']);
  store.dispatch({ type: 'setPlace', kind: 'guide' });
  assert.equal(st().place, 'guide');
  assert.equal(st().show.points, true); // choosing guides hides nothing
  store.dispatch({ type: 'setPlace' }); // none: the next kind
  assert.equal(st().place, 'corner');
  store.dispatch({ type: 'setPlace', kind: 'point' });
  assert.equal(P.reduce(st(), { type: 'setPlace', kind: 'square' }), st());
  // unticking the edge points (guides shown) switches to bend guides; ticking them switches back
  store.dispatch({ type: 'setShow', group: 'points', on: false });
  assert.equal(st().place, 'guide');
  store.dispatch({ type: 'setShow', group: 'points', on: true });
  assert.equal(st().place, 'point');
  // with the guides hidden, unticking the edge points keeps edge points; unticking the guides goes back to edge points
  store.dispatch({ type: 'setShow', group: 'guides', on: false });
  store.dispatch({ type: 'setShow', group: 'points', on: false });
  assert.equal(st().place, 'point');
  store.dispatch({ type: 'setShow', group: 'guides', on: true }); // both were hidden: the guides come back alone
  assert.equal(st().place, 'guide');
  store.dispatch({ type: 'setShow', group: 'points', on: true });
  assert.equal(st().place, 'point');
  store.dispatch({ type: 'setShow', group: 'guides', on: false });
  store.dispatch({ type: 'setShow', group: 'guides', on: true }); // edge points shown: the kind stays
  assert.equal(st().place, 'point');
  store.dispatch({ type: 'setPlace', kind: 'guide' });
  store.dispatch({ type: 'setShow', group: 'guides', on: false });
  assert.equal(st().place, 'point');
  // choosing a kind shows its group
  store.dispatch({ type: 'setPlace', kind: 'guide' });
  assert.equal(st().show.guides, true);
  store.dispatch({ type: 'setPlace', kind: 'point' });
  assert.equal(st().show.points, true);
  // the other groups are left alone, and the kind is kept for the next image (not in the undo history)
  store.dispatch({ type: 'setShow', group: 'lines', on: false });
  store.dispatch({ type: 'setPlace', kind: 'guide' });
  assert.equal(st().show.lines, false);
  store.dispatch({ type: 'loadImage', image: { ...st().image, sha256: 'next' } });
  assert.equal(st().place, 'guide');
  assert.equal(store.history.canUndo, false);
  // a click adds a guide, also with the edge points shown
  store.dispatch({ type: 'addPoint', x: 5, y: 5 });
  assert.equal(st().points[st().activeEdge].at(-1).sample, true);
});

test('corner kinds: B cycles through 4 kinds; a click pins the active corner, which advances; a filled corner is blocked', () => {
  const store = storeWithImage();
  const st = () => store.getState();
  const kinds = [];
  for (let i = 0; i < 4; i++) { store.dispatch({ type: 'setPlace' }); kinds.push(st().place); }
  assert.deepEqual(kinds, ['guide', 'corner', 'arc', 'point']);
  store.dispatch({ type: 'setPlace', kind: 'corner' });
  assert.equal(st().activeCorner, 'TL');
  assert.equal(P.placesCorner(st()), true);
  const at = { TL: pt(10, 10), TR: pt(90, 12), BR: pt(88, 120), BL: pt(8, 118) };
  for (const c of P.CORNERS) {
    assert.equal(st().activeCorner, c);
    store.dispatch({ type: 'addCorner', ...at[c] });
    assert.deepEqual(st().pinned[c], at[c]);
    assert.deepEqual(st().selected, { kind: 'corner', name: c });
  }
  assert.equal(store.history.undoLabel, 'pin corner BL');
  assert.equal(st().activeCorner, 'BL'); // all pinned: it stays
  // four pins alone make the quad, without edge points
  assert.ok(P.derive(st()).quad);
  // blocked: a 5th click changes nothing and the hint says why
  const before = st();
  store.dispatch({ type: 'addCorner', x: 50, y: 50 });
  assert.equal(st(), before);
  assert.match(P.statusHint(st()).flat().map((x) => x.text || x.kbd).join(''), /BL is pinned already/);
  // undo restores the pin and the active corner
  store.dispatch({ type: 'undo' });
  assert.equal(st().pinned.BL, null);
  assert.equal(st().activeCorner, 'BL');
  store.dispatch({ type: 'unpinCorner', name: 'TR' });
  store.dispatch({ type: 'setActiveCorner', name: 'TL' });
  // choosing the kind again moves off a filled corner
  store.dispatch({ type: 'setPlace', kind: 'point' });
  store.dispatch({ type: 'setPlace', kind: 'corner' });
  assert.equal(st().activeCorner, 'TR');
  // an edge click is not a corner click
  store.dispatch({ type: 'setPlace', kind: 'point' });
  assert.equal(P.reduce(st(), { type: 'addCorner', x: 1, y: 1 }), st());
  // clear resets the active corner
  store.dispatch({ type: 'clearPoints' });
  assert.equal(st().activeCorner, 'TL');
});

test('arc guides by hand: added per corner, moved, removed; their own selection; saved as guides', () => {
  const store = storeWithImage();
  const st = () => store.getState();
  store.dispatch({ type: 'setShow', group: 'guides', on: false });
  store.dispatch({ type: 'setPlace', kind: 'arc' });
  assert.equal(st().show.guides, true); // choosing the kind shows its group
  store.dispatch({ type: 'addCorner', x: 12, y: 13 });
  assert.deepEqual(st().arcs.TL, pt(12, 13));
  assert.deepEqual(st().selected, { kind: 'arc', name: 'TL' });
  assert.equal(st().activeCorner, 'TR');
  assert.equal(store.history.undoLabel, 'add arc guide TL');
  assert.equal(st().pinned.TL, null); // an arc guide never pins the corner
  // blocked on a corner that has one
  store.dispatch({ type: 'setActiveCorner', name: 'TL' });
  const before = st();
  store.dispatch({ type: 'addCorner', x: 30, y: 30 });
  assert.equal(st(), before);
  // moved (a drag: transient moves after a checkpoint), then removed
  store.dispatch({ type: 'checkpoint', label: 'move arc guide TL' });
  store.dispatch({ type: 'setArc', name: 'TL', x: 14, y: 15, transient: true });
  assert.deepEqual(st().arcs.TL, pt(14, 15));
  assert.equal(P.picks(st()).guides.arc.TL[0], 14);
  const back = P.fromPicks(P.picks(st()), 1);
  assert.deepEqual(back.arcs.TL, pt(14, 15));
  store.dispatch({ type: 'removeArc', name: 'TL' });
  assert.equal(st().arcs.TL, null);
  assert.equal(st().selected, null);
  assert.equal(store.history.undoLabel, 'delete arc guide TL');
  store.dispatch({ type: 'undo' });
  assert.deepEqual(st().arcs.TL, pt(14, 15));
  // hiding the guides drops an arc selection; hiding the edge points does not
  store.dispatch({ type: 'select', selection: { kind: 'arc', name: 'TL' } });
  store.dispatch({ type: 'setShow', group: 'points', on: false });
  assert.deepEqual(st().selected, { kind: 'arc', name: 'TL' });
  store.dispatch({ type: 'setShow', group: 'guides', on: false });
  assert.equal(st().selected, null);
  // removeGuides drops arcs and their selection
  store.dispatch({ type: 'setShow', group: 'guides', on: true });
  store.dispatch({ type: 'select', selection: { kind: 'arc', name: 'TL' } });
  store.dispatch({ type: 'removeGuides' });
  assert.equal(st().arcs.TL, null);
  assert.equal(st().selected, null);
});

test('corner kinds follow the checklist in their family: corner <-> arc guide', () => {
  const store = storeWithImage();
  const st = () => store.getState();
  store.dispatch({ type: 'setPlace', kind: 'corner' });
  store.dispatch({ type: 'setShow', group: 'points', on: false }); // guides shown: arc guides
  assert.equal(st().place, 'arc');
  store.dispatch({ type: 'setShow', group: 'points', on: true });
  assert.equal(st().place, 'corner');
  store.dispatch({ type: 'setPlace', kind: 'arc' });
  store.dispatch({ type: 'setShow', group: 'guides', on: false });
  assert.equal(st().place, 'corner');
  store.dispatch({ type: 'setShow', group: 'points', on: false }); // both off
  store.dispatch({ type: 'setShow', group: 'guides', on: true });
  assert.equal(st().place, 'arc');
  assert.match(P.statusHint(st()).flat().map((x) => x.text || x.kbd).join(''), /adds the arc guide of the TL corner/);
});

test('line width: clamped to its range, kept for the next image, not undoable', () => {
  const store = storeWithImage();
  const st = () => store.getState();
  assert.equal(st().lineScale, 1);
  store.dispatch({ type: 'setLineScale', value: 2.5 });
  assert.equal(st().lineScale, 2.5);
  store.dispatch({ type: 'setLineScale', value: 10 });
  assert.equal(st().lineScale, P.LINE_SCALE.max);
  store.dispatch({ type: 'setLineScale', value: 0.1 });
  assert.equal(st().lineScale, P.LINE_SCALE.min);
  assert.equal(store.history.canUndo, false);
  store.dispatch({ type: 'loadImage', image: { ...st().image, sha256: 'next' } });
  assert.equal(st().lineScale, P.LINE_SCALE.min);
});

test('corner pie: only for a corner with an arc guide, while it or its arc guide is selected; arc through the guide', () => {
  const store = storeWithImage();
  const st = () => store.getState();
  pickRectangle(store); // (100,100)-(700,900)
  assert.equal(P.cornerPie(st()), null);
  store.dispatch({ type: 'select', selection: { kind: 'corner', name: 'TL' } });
  assert.equal(P.cornerPie(st()), null); // no arc guide: nothing
  const d = 20 * (1 - Math.SQRT1_2); // the 45° point of a 20 px radius (the card is 1:1 with the photo here, up to its size)
  store.dispatch({ type: 'setArc', name: 'TL', x: 100 + d, y: 100 + d });
  const pie = P.cornerPie(st());
  assert.ok(pie);
  assert.equal(pie.corner, 'TL');
  // the card is 63:88, the rectangle 600 × 800: card px scale differently in x and y, so check the geometry
  const { centre, tH, tV, outH, outV, arc } = pie.parts;
  close(tH.y, 100, 1e-6); close(tV.x, 100, 1e-6); // tangent points on the top and the left edge
  close(tH.x, centre.x, 1e-6); close(tV.y, centre.y, 1e-6); // the lines to the centre are perpendicular to the edges
  assert.ok(centre.x > 110 && centre.x < 130 && centre.y > 110 && centre.y < 130, JSON.stringify(centre));
  assert.ok(outH.y < 100 && outV.x < 100); // the lines start outside the card
  close(arc[0].x, tH.x, 1e-6); close(arc[0].y, tH.y, 1e-6); close(arc.at(-1).x, tV.x, 1e-6); close(arc.at(-1).y, tV.y, 1e-6);
  // the arc passes the arc guide (exactly for a square scale; here within 1 px)
  const mid = arc[arc.length / 2 | 0];
  assert.ok(Math.hypot(mid.x - (100 + d), mid.y - (100 + d)) < 1, JSON.stringify(mid));
  // also with the arc guide selected; not for another corner, nor with the guides hidden
  store.dispatch({ type: 'select', selection: { kind: 'arc', name: 'TL' } });
  assert.ok(P.cornerPie(st()));
  store.dispatch({ type: 'select', selection: { kind: 'corner', name: 'BR' } });
  assert.equal(P.cornerPie(st()), null);
  // with a second, rounder arc guide the pie follows the outline's arc (the mean radius, as the output),
  // so it ends where the bend curves end; the guide's own radius is kept for the label
  const one = P.cornerPie({ ...st(), selected: { kind: 'corner', name: 'TL' } });
  const d2 = 40 * (1 - Math.SQRT1_2);
  store.dispatch({ type: 'setArc', name: 'BR', x: 700 - d2, y: 900 - d2 });
  store.dispatch({ type: 'select', selection: { kind: 'corner', name: 'TL' } });
  const two = P.cornerPie(st());
  close(two.radius, P.deriveBend(st()).radius, 1e-9);
  close(two.own, one.radius, 1e-6);
  assert.equal(two.count, 2);
  const tl = P.deriveBend(st()).outline.arcs[0]; // the outline's TL arc, drawn with the bend curves
  const ends = (pts) => [pts[0], pts.at(-1)].map((p) => [p.x, p.y]).sort((u, w) => u[0] - w[0]);
  ends(two.parts.arc).forEach((p, i) => { close(p[0], ends(tl)[i][0], 1e-6); close(p[1], ends(tl)[i][1], 1e-6); });
});
