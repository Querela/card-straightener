// @ts-check
/* Picker model: state shape, pure actions, derived lines/corners, undo history, store.
 * No DOM; also loaded by node tests. State objects are never mutated: every action
 * returns a new state, so undo snapshots and memoised derivations stay valid.
 */
(function (CS) {
  'use strict';

  const G = /** @type {typeof import('./geometry.js')} */ (CS.geometry || (typeof require !== 'undefined' ? require('./geometry.js') : null));

  /** @typedef {{x: number, y: number}} Point */
  /**
   * @typedef {{id: number, x: number, y: number, sample?: boolean, detected?: boolean}} EdgePoint
   * sample: a measured edge point shown as a guide, not used for the line;
   * detected: taken over from the detection by Adopt (kept when moved, not saved)
   */
  /** @typedef {'top' | 'right' | 'bottom' | 'left'} Edge */
  /** @typedef {'TL' | 'TR' | 'BR' | 'BL'} Corner */
  /** @typedef {Record<Edge, EdgePoint[]>} EdgePoints */
  /** @typedef {Record<Corner, Point | null>} Pinned */
  /** @typedef {{kind: 'point', edge: Edge, id: number} | {kind: 'corner', name: Corner}} Selection */
  /**
   * @typedef {{
   *   name: string, sha256: string, width: number, height: number,
   *   source: 'file' | 'bridge', path: string | null, orientation: 'browser' | 'pipeline'
   * }} ImageInfo
   */
  /**
   * @typedef {{
   *   image: ImageInfo | null,
   *   points: EdgePoints,
   *   pinned: Pinned,
   *   nextId: number,
   *   activeEdge: Edge,
   *   selected: Selection | null,
   *   lineMode: 'fitted' | 'segments',
   *   mask: 'off' | 'outside' | 'inside',
   *   preview: boolean,
   *   hint: any,
   *   showHint: boolean,
   *   showPicks: boolean, // points, help lines, corners and masks drawn (off: look at the photo / layers alone)
   *   layers: Record<string, {on: boolean, opacity: number}>,
   *   bridge: {status: 'connected' | 'reconnecting' | 'offline' | 'unavailable', lastCheck: number, failures: number},
   *   dirty: boolean,
   * }} State
   */

  const EDGES = /** @type {Edge[]} */ (['top', 'right', 'bottom', 'left']);
  const CORNERS = /** @type {Corner[]} */ (['TL', 'TR', 'BR', 'BL']);
  /** The two edges whose lines meet at each corner. */
  const CORNER_EDGES = /** @type {Record<Corner, [Edge, Edge]>} */ ({
    TL: ['top', 'left'], TR: ['top', 'right'], BR: ['bottom', 'right'], BL: ['bottom', 'left'],
  });
  const MIN_POINTS = 2;

  // ==========================================================================
  // Section: state — initial state and small helpers
  // ==========================================================================

  /** @returns {EdgePoints} */
  function emptyPoints() {
    return { top: [], right: [], bottom: [], left: [] };
  }

  /** @returns {Pinned} */
  function emptyPinned() {
    return { TL: null, TR: null, BR: null, BL: null };
  }

  /** @returns {State} */
  function initialState() {
    return {
      image: null,
      points: emptyPoints(),
      pinned: emptyPinned(),
      nextId: 1,
      activeEdge: 'top',
      selected: null,
      lineMode: 'fitted',
      mask: 'outside',
      preview: false,
      hint: null,
      showHint: true,
      showPicks: true,
      layers: {},
      bridge: { status: 'offline', lastCheck: 0, failures: 0 },
      dirty: false,
    };
  }

  /** Next edge (in picker order, after `from`) that still needs points, or `from` if all are done.
   * @param {EdgePoints} points @param {Edge} from @returns {Edge} */
  function nextOpenEdge(points, from) {
    const i = EDGES.indexOf(from);
    for (let k = 1; k <= 4; k++) {
      const e = EDGES[(i + k) % 4];
      if (mainCount(points[e]) < MIN_POINTS) return e;
    }
    return from;
  }

  /** Points that define the edge line (not the sample guides). @param {EdgePoint[]} pts */
  const mainPoints = (pts) => pts.filter((p) => !p.sample);
  /** @param {EdgePoint[]} pts */
  const mainCount = (pts) => pts.reduce((n, p) => n + (p.sample ? 0 : 1), 0);
  /** @param {EdgePoints} points */
  const sampleCount = (points) => EDGES.reduce((n, e) => n + points[e].length - mainCount(points[e]), 0);

  /** @param {EdgePoints} points @param {number} id @returns {Edge | null} */
  function edgeOf(points, id) {
    for (const e of EDGES) if (points[e].some((p) => p.id === id)) return e;
    return null;
  }

  /**
   * Plain, serialisable picks (for storage, export and the bridge). Sample guides go to a
   * separate `samples` key (only when there are any), so `points` keeps its meaning.
   * @param {State} s @returns {{points: Record<string, number[][]>, pinned: Record<string, number[]>, samples?: Record<string, number[][]>}}
   */
  function picks(s) {
    /** @type {Record<string, number[][]>} */
    const points = {}, samples = {};
    /** @param {EdgePoint} p */
    const xy = (p) => [round2(p.x), round2(p.y)];
    for (const e of EDGES) {
      points[e] = mainPoints(s.points[e]).map(xy);
      samples[e] = s.points[e].filter((p) => p.sample).map(xy);
    }
    /** @type {Record<string, number[]>} */
    const pinned = {};
    for (const c of CORNERS) { const p = s.pinned[c]; if (p) pinned[c] = xy(p); }
    return EDGES.some((e) => samples[e].length) ? { points, pinned, samples } : { points, pinned };
  }

  /** @param {number} v */
  function round2(v) {
    return Math.round(v * 100) / 100;
  }

  /** Inverse of `picks`. @param {any} data @param {number} nextId */
  function fromPicks(data, nextId) {
    const points = emptyPoints();
    let id = nextId;
    for (const e of EDGES) {
      for (const xy of (data && data.points && data.points[e]) || []) points[e].push({ id: id++, x: +xy[0], y: +xy[1] });
      for (const xy of (data && data.samples && data.samples[e]) || []) points[e].push({ id: id++, x: +xy[0], y: +xy[1], sample: true });
    }
    const pinned = emptyPinned();
    for (const c of CORNERS) {
      const xy = data && data.pinned && data.pinned[c];
      if (xy) pinned[c] = { x: +xy[0], y: +xy[1] };
    }
    return { points, pinned, nextId: id };
  }

  /** @param {any} xy */
  const isXY = (xy) => Array.isArray(xy) && xy.length >= 2 && Number.isFinite(+xy[0]) && Number.isFinite(+xy[1]);

  /**
   * The records of a corner file: one JSON object (Save: JSON), a JSON array, or JSON Lines
   * such as data/annotations.jsonl (lines starting with # are comments).
   * @param {string} text @returns {any[]}
   */
  function parseCornerFile(text) {
    const t = text.trim();
    try {
      const v = JSON.parse(t);
      return Array.isArray(v) ? v : [v];
    } catch (_) { /* not a single document: try JSON Lines */ }
    const lines = t.split(/\r?\n/);
    /** @type {any[]} */
    const out = [];
    lines.forEach((line, i) => {
      const l = line.trim();
      if (!l || l.startsWith('#')) return;
      try { out.push(JSON.parse(l)); } catch (_) { throw new Error(`not valid JSON (line ${i + 1})`); }
    });
    return out;
  }

  /**
   * The picks a record holds: its points and pins, or else 2 points per side of its quad
   * (reference annotations only have the quad). null when it has neither.
   * @param {any} rec @returns {{points: Record<string, number[][]>, pinned: Record<string, number[]>, samples?: Record<string, number[][]>, fromQuad: boolean} | null}
   */
  function recordPicks(rec) {
    if (!rec || typeof rec !== 'object') return null;
    /** @type {Record<string, number[][]>} */
    const points = {}, samples = {};
    /** @type {Record<string, number[]>} */
    const pinned = {};
    let n = 0;
    /** @param {any} group @param {string} e */
    const list = (group, e) => (group && Array.isArray(group[e]) ? group[e] : []).filter(isXY).map((/** @type {any[]} */ xy) => [+xy[0], +xy[1]]);
    for (const e of EDGES) {
      points[e] = list(rec.points, e);
      samples[e] = list(rec.samples, e);
      n += points[e].length + samples[e].length;
    }
    for (const c of CORNERS) {
      const xy = rec.pinned && rec.pinned[c];
      if (isXY(xy)) { pinned[c] = [+xy[0], +xy[1]]; n++; }
    }
    if (n) return EDGES.some((e) => samples[e].length) ? { points, pinned, samples, fromQuad: false } : { points, pinned, fromQuad: false };
    if (Array.isArray(rec.quad) && rec.quad.length === 4 && rec.quad.every(isXY)) {
      const sides = G.sidePoints(rec.quad.map((/** @type {any[]} */ xy) => ({ x: +xy[0], y: +xy[1] })));
      EDGES.forEach((e, i) => { points[e] = sides[i].map((p) => [p.x, p.y]); });
      return { points, pinned, fromQuad: true };
    }
    return null;
  }

  /** "examples/image03.avif" -> "image03.avif" @param {any} v */
  const baseName = (v) => (typeof v === 'string' ? v.split(/[\\/]/).pop() || '' : '');

  /**
   * The record of a corner file that belongs to an image: same content hash, else same file
   * name, else the only record with picks. `match` says which ('sha256' | 'name' | 'none').
   * @param {any[]} records @param {{name: string, sha256: string}} image
   * @returns {{record: any, picks: NonNullable<ReturnType<typeof recordPicks>>, match: string} | null}
   */
  function findRecord(records, image) {
    const usable = records.map((record) => ({ record, picks: recordPicks(record) })).filter((r) => r.picks);
    const bySha = usable.find((r) => r.record.sha256 && r.record.sha256 === image.sha256);
    if (bySha) return { ...bySha, picks: /** @type {any} */ (bySha.picks), match: 'sha256' };
    const name = baseName(image.name);
    const byName = usable.find((r) => name && (baseName(r.record.name) === name || baseName(r.record.path) === name));
    if (byName) return { ...byName, picks: /** @type {any} */ (byName.picks), match: 'name' };
    if (usable.length === 1) return { ...usable[0], picks: /** @type {any} */ (usable[0].picks), match: 'none' };
    return null;
  }

  // ==========================================================================
  // Section: actions — pure state transitions
  // ==========================================================================

  /** Actions that change the picks; they are recorded in the undo history. */
  const UNDOABLE = new Set(['addPoint', 'movePoint', 'deletePoint', 'setPointEdge', 'pinCorner', 'unpinCorner',
    'clearPoints', 'adoptQuad', 'restorePicks', 'promoteSample', 'removeSamples', 'setSamples', 'removeAdopted']);

  /** @param {State} s @param {Edge} edge @param {(pts: EdgePoint[]) => EdgePoint[]} fn @returns {State} */
  function withEdge(s, edge, fn) {
    return { ...s, points: { ...s.points, [edge]: fn(s.points[edge]) }, dirty: true };
  }

  /**
   * @param {State} s
   * @param {any} a action {type, ...}
   * @returns {State}
   */
  function reduce(s, a) {
    switch (a.type) {
      case 'loadImage': // serial: tells a newly loaded image from the same one with server info added
        return { ...initialState(), lineMode: s.lineMode, mask: s.mask, preview: s.preview, showHint: s.showHint, bridge: s.bridge,
          nextId: s.nextId, image: { ...a.image, serial: ((s.image && s.image.serial) || 0) + 1 } };
      case 'setImagePath': // a picture opened from disk was uploaded to the bridge
        return s.image ? { ...s, image: { ...s.image, path: a.path, uploaded: a.uploaded } } : s;
      case 'addPoint': {
        const edge = /** @type {Edge} */ (a.edge || s.activeEdge);
        const p = { id: s.nextId, x: a.x, y: a.y };
        const next = withEdge(s, edge, (pts) => [...pts, p]);
        const advance = a.edge === undefined && mainCount(next.points[edge]) >= MIN_POINTS && mainCount(s.points[edge]) < MIN_POINTS;
        return { ...next, nextId: s.nextId + 1, selected: { kind: 'point', edge, id: p.id },
          activeEdge: advance ? nextOpenEdge(next.points, edge) : s.activeEdge };
      }
      case 'movePoint':
        return withEdge(s, a.edge, (pts) => pts.map((p) => (p.id === a.id ? { ...p, x: a.x, y: a.y } : p)));
      case 'deletePoint': {
        const next = withEdge(s, a.edge, (pts) => pts.filter((p) => p.id !== a.id));
        const sel = s.selected && s.selected.kind === 'point' && s.selected.id === a.id ? null : s.selected;
        return { ...next, selected: sel };
      }
      case 'setPointEdge': {
        if (a.edge === a.to) return s;
        const p = s.points[/** @type {Edge} */ (a.edge)].find((q) => q.id === a.id);
        if (!p) return s;
        const removed = withEdge(s, a.edge, (pts) => pts.filter((q) => q.id !== a.id));
        return { ...withEdge(removed, a.to, (pts) => [...pts, p]), selected: { kind: 'point', edge: a.to, id: a.id } };
      }
      case 'pinCorner':
        return { ...s, pinned: { ...s.pinned, [a.name]: { x: a.x, y: a.y } }, selected: { kind: 'corner', name: a.name }, dirty: true };
      case 'unpinCorner':
        return { ...s, pinned: { ...s.pinned, [a.name]: null }, dirty: true };
      case 'promoteSample': // a guide becomes a point of the edge line
        return withEdge(s, a.edge, (pts) => pts.map((p) => (p.id === a.id ? { id: p.id, x: p.x, y: p.y } : p)));
      case 'removeSamples': {
        const points = emptyPoints();
        for (const e of EDGES) points[e] = mainPoints(s.points[e]);
        const sel = s.selected && s.selected.kind === 'point' && !points[s.selected.edge].some((p) => p.id === /** @type {any} */ (s.selected).id) ? null : s.selected;
        return { ...s, points, selected: sel, dirty: true };
      }
      case 'clearPoints':
        return { ...s, points: emptyPoints(), pinned: emptyPinned(), selected: null, activeEdge: 'top', dirty: true };
      case 'adoptQuad': { // 2 points per side of a quad (TL TR BR BL) replace the points; sample guides stay
        const sides = G.sidePoints(a.quad, a.ts);
        const points = emptyPoints();
        let id = s.nextId;
        const detected = a.detected !== false; // marks points taken over from the detection (Adopt: corners)
        EDGES.forEach((e, i) => {
          points[e] = [...sides[i].map((p) => (detected ? { id: id++, x: p.x, y: p.y, detected } : { id: id++, x: p.x, y: p.y })),
            ...s.points[e].filter((p) => p.sample)];
        });
        return { ...s, points, pinned: emptyPinned(), nextId: id, selected: null, activeEdge: 'top', dirty: true };
      }
      case 'setSamples': { // replace the sample guides ({edge: [{x, y}]}); the points stay
        const points = emptyPoints();
        let id = s.nextId;
        for (const e of EDGES) {
          points[e] = [...mainPoints(s.points[e]), ...((a.samples && a.samples[e]) || []).map((/** @type {Point} */ p) => ({ id: id++, x: p.x, y: p.y, sample: true }))];
        }
        return { ...s, points, nextId: id, dirty: true };
      }
      case 'removeAdopted': { // drop the points taken over from the detection (moved or not); own points and guides stay
        const points = emptyPoints();
        for (const e of EDGES) points[e] = s.points[e].filter((p) => !p.detected);
        const sel = s.selected && s.selected.kind === 'point' && !points[s.selected.edge].some((p) => p.id === /** @type {any} */ (s.selected).id) ? null : s.selected;
        const active = mainCount(points.top) < MIN_POINTS ? 'top' : nextOpenEdge(points, 'top');
        return { ...s, points, selected: sel, activeEdge: active, dirty: true };
      }
      case 'restorePicks': {
        const r = fromPicks(a.picks, s.nextId);
        if (a.merge) { // add to the current picks; a corner that is already pinned stays as it is
          for (const e of EDGES) r.points[e] = [...s.points[e], ...r.points[e]];
          for (const c of CORNERS) r.pinned[c] = s.pinned[c] || r.pinned[c];
        }
        const active = mainCount(r.points.top) < MIN_POINTS ? 'top' : nextOpenEdge(r.points, 'top');
        return { ...s, ...r, selected: null, activeEdge: active, dirty: a.dirty !== false };
      }
      case 'setActiveEdge':
        return { ...s, activeEdge: a.edge };
      case 'select':
        return { ...s, selected: a.selection };
      case 'setLineMode':
        return { ...s, lineMode: a.mode };
      case 'toggleLineMode':
        return { ...s, lineMode: s.lineMode === 'fitted' ? 'segments' : 'fitted' };
      case 'setAid': // context aid: darken outside or inside the quad, and/or the live preview
        return { ...s, mask: a.mask ?? s.mask, preview: a.preview ?? s.preview };
      case 'setHint':
        return { ...s, hint: a.hint };
      case 'setShowHint':
        return { ...s, showHint: a.show };
      case 'setShowPicks': // hiding also drops the selection: nothing invisible can be edited
        return { ...s, showPicks: a.show, selected: a.show ? s.selected : null };
      case 'setLayer': {
        const cur = s.layers[a.name] || { on: false, opacity: 0.6 };
        return { ...s, layers: { ...s.layers, [a.name]: { ...cur, ...a.patch } } };
      }
      case 'setBridge':
        return { ...s, bridge: { ...s.bridge, ...a.bridge } };
      case 'markSaved':
        return { ...s, dirty: false };
      default:
        throw new Error(`unknown action ${a.type}`);
    }
  }

  // ==========================================================================
  // Section: derived — fitted lines, neighbour segments, corners (memoised)
  // ==========================================================================

  /**
   * @typedef {{
   *   lines: Record<Edge, {line: [number, number, number], residuals: number[]} | null>,
   *   segments: Record<Edge, [number, number, number][]>,
   *   intersections: Record<Corner, Point | null>,
   *   corners: Record<Corner, Point | null>,
   *   pinDistance: Record<Corner, number | null>,
   *   quad: Point[] | null,
   *   convex: boolean,
   *   diagonal: number,
   * }} Derived
   */

  /** @type {{points: EdgePoints | null, pinned: Pinned | null, value: Derived | null}} */
  const memo = { points: null, pinned: null, value: null };

  /** Centre of the card: mean of the edges' point centroids (each edge counts once). @param {EdgePoints} points */
  function cardCentre(points) {
    let x = 0, y = 0, n = 0;
    for (const e of EDGES) {
      const pts = mainPoints(points[e]);
      if (!pts.length) continue;
      x += pts.reduce((a, p) => a + p.x, 0) / pts.length;
      y += pts.reduce((a, p) => a + p.y, 0) / pts.length;
      n++;
    }
    return n >= 2 ? { x: x / n, y: y / n } : null;
  }

  /** @param {State} s @returns {Derived} */
  function derive(s) {
    if (memo.value && memo.points === s.points && memo.pinned === s.pinned) return memo.value;
    /** @type {any} */
    const lines = {}, segments = {}, intersections = {}, corners = {}, pinDistance = {};
    const centre = cardCentre(s.points);
    for (const e of EDGES) {
      const pts = s.points[e]; // residuals for all, including the sample guides
      const main = mainPoints(pts);
      const fit = G.fitLine(main);
      // residual sign: + = the point lies outside its edge line (away from the card), - = inside
      const out = fit && centre && G.signedDistance(fit.line, centre) > 0 ? -1 : 1;
      lines[e] = fit ? { line: fit.line, residuals: pts.map((p) => out * G.signedDistance(fit.line, p)) } : null;
      segments[e] = G.neighbourLines(main);
    }
    for (const c of CORNERS) {
      const [e1, e2] = CORNER_EDGES[c];
      const x = lines[e1] && lines[e2] ? G.intersect(lines[e1].line, lines[e2].line) : null;
      intersections[c] = x;
      corners[c] = s.pinned[c] || x;
    }
    const complete = CORNERS.every((c) => corners[c]);
    const quad = complete ? CORNERS.map((c) => corners[c]) : null;
    const diagonal = quad ? G.quadDiagonal(quad) : 0;
    for (const c of CORNERS) {
      pinDistance[c] = s.pinned[c] && intersections[c] ? G.dist(s.pinned[c], intersections[c]) : null;
    }
    const value = { lines, segments, intersections, corners, pinDistance, quad, convex: quad ? G.isConvex(quad) : false, diagonal };
    memo.points = s.points; memo.pinned = s.pinned; memo.value = value;
    return value;
  }

  // ==========================================================================
  // Section: history — undo/redo over snapshots of the picks
  // ==========================================================================

  /** @typedef {{points: EdgePoints, pinned: Pinned, activeEdge: Edge}} Snapshot */

  /** Each entry is the picks before a change plus a label of that change ("move point (top)"). */
  function createHistory(limit = 200) {
    /** @type {{snap: Snapshot, label: string}[]} */
    let past = [];
    /** @type {{snap: Snapshot, label: string}[]} */
    let future = [];
    /** @param {State} s @returns {Snapshot} */
    const snap = (s) => ({ points: s.points, pinned: s.pinned, activeEdge: s.activeEdge });
    return {
      /** @param {State} s @param {string} [label] */
      push(s, label = 'change') { past.push({ snap: snap(s), label }); if (past.length > limit) past.shift(); future = []; },
      /** Rename the last entry (a drag that ended on the trash was a delete). @param {string} label */
      relabel(label) { if (past.length) past[past.length - 1].label = label; },
      /** @param {State} s @returns {State | null} */
      undo(s) {
        const prev = past.pop();
        if (!prev) return null;
        future.push({ snap: snap(s), label: prev.label });
        return { ...s, ...prev.snap, selected: null, dirty: true };
      },
      /** @param {State} s @returns {State | null} */
      redo(s) {
        const next = future.pop();
        if (!next) return null;
        past.push({ snap: snap(s), label: next.label });
        return { ...s, ...next.snap, selected: null, dirty: true };
      },
      clear() { past = []; future = []; },
      get canUndo() { return past.length > 0; },
      get canRedo() { return future.length > 0; },
      /** What undo would revert, or null. */
      get undoLabel() { return past.length ? past[past.length - 1].label : null; },
      /** What redo would repeat, or null. */
      get redoLabel() { return future.length ? future[future.length - 1].label : null; },
      /** Labels of all undoable steps, the next one to undo first. */
      get pastLabels() { return past.map((e) => e.label).reverse(); },
      /** Labels of all redoable steps, the next one to redo first. */
      get futureLabels() { return future.map((e) => e.label).reverse(); },
    };
  }

  /** Human-readable label of an undoable action (for the undo/redo tooltips). @param {any} a */
  function describe(a) {
    switch (a.type) {
      case 'addPoint': return `add point${a.edge ? ` (${a.edge})` : ''}`;
      case 'movePoint': return `move point (${a.edge})`;
      case 'deletePoint': return `delete point (${a.edge})`;
      case 'setPointEdge': return `move point to the ${a.to} edge`;
      case 'pinCorner': return `pin corner ${a.name}`;
      case 'unpinCorner': return `unpin corner ${a.name}`;
      case 'clearPoints': return 'clear all points';
      case 'adoptQuad': return a.detected === false ? 'restore the reference corners' : 'adopt the detected corners';
      case 'setSamples': return 'adopt the edge samples';
      case 'removeAdopted': return 'remove the adopted points';
      case 'promoteSample': return `use sample as point (${a.edge})`;
      case 'removeSamples': return 'remove the edge samples';
      case 'restorePicks': return a.merge ? 'add imported points' : a.imported ? 'import points' : 'restore points';
      default: return a.type;
    }
  }

  // ==========================================================================
  // Section: store — single state, dispatch, subscribers
  // ==========================================================================

  /**
   * Actions with `transient: true` (drag moves) are applied without a history entry;
   * `checkpoint` records the current picks once before such a gesture changes them.
   * @param {State} [init]
   */
  function createStore(init) {
    let state = init || initialState();
    const history = createHistory();
    /** @type {Set<(s: State, prev: State, action: any) => void>} */
    const listeners = new Set();

    /** @param {any} action */
    function dispatch(action) {
      const prev = state;
      if (action.type === 'undo' || action.type === 'redo') { // {steps}: how many (default 1, Infinity = all)
        let next = state;
        for (let i = 0; i < (action.steps ?? 1); i++) {
          const n = action.type === 'undo' ? history.undo(next) : history.redo(next);
          if (!n) break;
          next = n;
        }
        if (next === state) return;
        state = next;
      } else if (action.type === 'checkpoint') { // before a gesture: {label}
        history.push(state, action.label);
        return;
      } else if (action.type === 'relabel') { // the gesture turned out to be something else
        history.relabel(action.label);
        return;
      } else {
        const next = reduce(state, action);
        if (next === state) return;
        if (action.type === 'loadImage') history.clear();
        else if (UNDOABLE.has(action.type) && !action.transient) {
          const label = action.type === 'addPoint' && !action.edge ? `add point (${state.activeEdge})` : describe(action);
          history.push(state, label);
        }
        state = next;
      }
      for (const fn of listeners) fn(state, prev, action);
    }

    return {
      getState: () => state,
      dispatch,
      /** @param {(s: State, prev: State, action: any) => void} fn */
      subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
      history,
    };
  }

  const api = {
    EDGES, CORNERS, CORNER_EDGES, MIN_POINTS, UNDOABLE,
    initialState, emptyPoints, emptyPinned, nextOpenEdge, edgeOf, mainCount, sampleCount, picks, fromPicks, parseCornerFile, recordPicks, findRecord,
    reduce, derive, cardCentre, describe, createHistory, createStore,
  };
  CS.picker = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(/** @type {any} */ (globalThis).CS ??= {});
