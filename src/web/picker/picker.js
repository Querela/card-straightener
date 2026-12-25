// @ts-check
/* Picker model: state shape, pure actions, derived lines/corners, undo history, store.
 * No DOM; also loaded by node tests. State objects are never mutated: every action
 * returns a new state, so undo snapshots and memoised derivations stay valid.
 */
import {
  dist, fitLine, intersect, isConvex, nearestSide, neighbourLines, pathLength, polygonArea, polygonOffset,
  quadDiagonal, sidePoints, signedDistance,
} from '../lib/geometry.js';
import {
  arcRadius, CORNER_RADIUS_RATIO, cornerConstruction, fitBend, flat, isActive, maxAbs, nativeSize, outline, peak,
  sideScale,
} from '../lib/bend.js';

/** @typedef {{x: number, y: number}} Point */
/**
 * @typedef {{id: number, x: number, y: number, sample?: boolean, detected?: boolean}} EdgePoint
 * sample: a bend guide from the detected outline (Adopt: outline), shown but not used for the line;
 * detected: taken over from the detection by Adopt (kept when moved, not saved)
 */
/** @typedef {'top' | 'right' | 'bottom' | 'left'} Edge */
/** @typedef {'TL' | 'TR' | 'BR' | 'BL'} Corner */
/** @typedef {Record<Edge, EdgePoint[]>} EdgePoints */
/** @typedef {Record<Corner, Point | null>} Pinned */
/** @typedef {Record<Corner, Point | null>} Arcs  arc guides: a point on each rounded corner (display, saved, never a point) */
/** @typedef {{kind: 'point', edge: Edge, id: number} | {kind: 'corner', name: Corner} | {kind: 'arc', name: Corner}} Selection */
/**
 * @typedef {{
 *   name: string, sha256: string, width: number, height: number,
 *   source: 'file' | 'bridge', path: string | null, orientation: 'browser' | 'pipeline',
 *   serial?: number, uploaded?: 'kept' | 'temporary'
 * }} ImageInfo
 */
/**
 * @typedef {{
 *   image: ImageInfo | null,
 *   points: EdgePoints,
 *   pinned: Pinned,
 *   arcs: Arcs,
 *   outline: Point[] | null, // the detected outline (debug tile 1b) shown with the guides; not saved
 *   nextId: number,
 *   activeEdge: Edge,
 *   activeCorner: Corner, // where a click adds a corner pin or an arc guide (the edges panel in a corner kind)
 *   selected: Selection | null,
 *   lineMode: 'fitted' | 'segments',
 *   mask: 'off' | 'outside' | 'inside',
 *   preview: boolean,
 *   hint: any,
 *   showHint: boolean,
 *   cards: {show: boolean, main: boolean, look: boolean}, // several cards in the photo (plan 20): draw the other cards' outlines; draw the shown card's hint (off: only the others, its side lines can cover theirs); look for them at all (off: single card mode); kept for the next image
 *   showPicks: boolean, // points, help lines, corners and masks drawn (off: look at the photo / layers alone)
 *   lineScale: number, // width factor of the drawn lines (edge lines, curves, outlines), the Layers tab's Lines; kept for the next image
 *   place: PlaceKind, // what a click on the photo adds (the edges panel's Add); kept for the next image
 *   show: Record<ShowGroup, boolean>, // which groups are drawn while showPicks is on; kept when showPicks toggles and for the next image
 *   layers: Record<string, {on: boolean, opacity: number}>, // 'photo': the photo itself (the base layer); the rest from the bridge
 *   grid: GridMode, // measuring grid over the photo; kept for the next image
 *   showMeasure: boolean, // the measure panel (readout, grid, measure, copy) is shown; kept for the next image
 *   hoverLoupe: boolean, // the loupe follows the mouse (not only while dragging); kept for the next image
 *   crossGuides: boolean, // measure mode: dashed lines through the pointer, horizontal and vertical, across the view; kept for the next image
 *   measure: {on: boolean, mode: MeasureMode, points: Point[]}, // measure mode, its kind and points (view only, not saved; the kind is kept for the next image)
 *   bridge: {status: 'connected' | 'reconnecting' | 'offline' | 'static', lastCheck: number, failures: number},
 *   detect: {source: 'bridge' | 'browser' | null, browser: 'unknown' | 'none' | 'idle' | 'loading' | 'ready' | 'failed', progress: number, running: boolean, stale: boolean}, // stale: the settings changed since the browser's last result // where the detection runs (picker/detection.js); kept for the next image
 *   dirty: boolean,
 *   editing: number | null, // the saved card being edited (plan 22: Annotate replaces it), null: a new card; reset on a new image
 *   savedCards: any[], // the saved annotations of the photo (backend), by card id; reset on a new image
 *   adoptedFrom: {corners: number | null, outline: number | null}, // the detected card (rank) Adopt took the corners / the outline from: the Adopt ticks show only while that card is shown
 * }} State
 */

/** @typedef {'off' | 'auto' | 'fine' | '1' | '5' | '10' | '50' | '100'} GridMode */
/** @typedef {'point' | 'distance' | 'polygon'} MeasureMode */
/** @typedef {'points' | 'lines' | 'guides' | 'curves' | 'outline' | 'saved'} ShowGroup */
/** @typedef {'point' | 'guide' | 'corner' | 'arc'} PlaceKind */

const EDGES = /** @type {Edge[]} */ (['top', 'right', 'bottom', 'left']);
/** Grid settings in the order G steps through them. */
const GRID_MODES = /** @type {GridMode[]} */ (['off', 'auto', 'fine', '1', '5', '10', '50', '100']);
/** Measure modes: one point (its coordinate), two points (their distance), a closed polygon of N points. */
const MEASURE_MODES = /** @type {MeasureMode[]} */ (['point', 'distance', 'polygon']);
const CORNERS = /** @type {Corner[]} */ (['TL', 'TR', 'BR', 'BL']);
/** The two edges whose lines meet at each corner. */
const CORNER_EDGES = /** @type {Record<Corner, [Edge, Edge]>} */ ({
  TL: ['top', 'left'], TR: ['top', 'right'], BR: ['bottom', 'right'], BL: ['bottom', 'left'],
});
const MIN_POINTS = 2;
/** Range of the line width factor (the Layers tab's Lines slider). */
const LINE_SCALE = { min: 0.5, max: 4, step: 0.25 };
/** Drawing groups shown or hidden on their own (the eye's checklist); the eye itself hides them all. */
/** What a click on the photo adds (the edges panel's Add): to the active edge, or at the active corner. */
const PLACE_KINDS = /** @type {{value: PlaceKind, label: string, title: string}[]} */ ([
  { value: 'point', label: 'Edge point', title: 'A point of the edge\'s straight line: the lines give the corners' },
  { value: 'guide', label: 'Bend guide', title: 'A bend guide: bends the edge between the corners; the line and the corners stay' },
  { value: 'corner', label: 'Corner', title: 'Pins a corner where you click: it replaces the crossing of the edge lines' },
  { value: 'arc', label: 'Arc guide', title: 'A point on the rounded corner: sets the corner radius; never moves a corner' },
]);
/** The drawing group that shows each kind (setPlace shows it; the checklist switches between pairs). */
const PLACE_GROUP = /** @type {Record<PlaceKind, ShowGroup>} */ ({ point: 'points', corner: 'points', guide: 'guides', arc: 'guides' });
/** The kind of the other group in the same family: edge kinds (point, guide) and corner kinds (corner, arc). */
const PLACE_PAIR = /** @type {Record<PlaceKind, PlaceKind>} */ ({ point: 'guide', guide: 'point', corner: 'arc', arc: 'corner' });
const SHOW_GROUPS = /** @type {{value: ShowGroup, label: string, title: string}[]} */ ([
  { value: 'points', label: 'Edge points', title: 'The points of the edge lines and the corners' },
  { value: 'lines', label: 'Edge lines', title: 'The straight edge lines and the outline between the corners' },
  { value: 'guides', label: 'Bend guides', title: 'The bend guides (hollow dots) and the arc guides (squares)' },
  { value: 'curves', label: 'Bend curves', title: 'The fitted bent edges and the corner arcs: the outline the output uses' },
  { value: 'outline', label: 'Detected outline', title: 'The outline measured by the pipeline (Adopt ▾ Outline), dashed: a fixed reference, it does not follow your edits' },
  { value: 'saved', label: 'Saved cards', title: 'The other saved cards of this photo (thin outlines): what is already annotated' },
]);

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
    arcs: emptyPinned(),
    outline: null,
    nextId: 1,
    activeEdge: 'top',
    activeCorner: 'TL',
    selected: null,
    lineMode: 'fitted',
    mask: 'outside',
    preview: false,
    hint: null,
    showHint: true,
    cards: { show: false, main: true, look: true },
    showPicks: true,
    lineScale: 1,
    place: 'point',
    show: { points: true, lines: true, guides: true, curves: true, outline: true, saved: true },
    layers: { photo: { on: true, opacity: 1 } },
    grid: 'off',
    showMeasure: false,
    hoverLoupe: false,
    crossGuides: false,
    measure: { on: false, mode: 'distance', points: [] },
    bridge: { status: 'offline', lastCheck: 0, failures: 0 },
    detect: { source: null, browser: 'unknown', progress: 0, running: false, stale: false },
    dirty: false,
    editing: null,
    savedCards: [],
    adoptedFrom: { corners: null, outline: null },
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

/** Whether a click adds at the active corner (a pin or an arc guide), not to the active edge. @param {State} s */
const placesCorner = (s) => s.place === 'corner' || s.place === 'arc';

/** Whether a corner already has what the kind adds (its pin or its arc guide). @param {State} s @param {PlaceKind} kind @param {Corner} c */
const cornerFilled = (s, kind, c) => !!(kind === 'arc' ? s.arcs[c] : s.pinned[c]);

/**
 * The next corner (TL TR BR BL, after `from`; `from` itself last) without the kind's pin or arc
 * guide, or `from` when all have one. @param {State} s @param {PlaceKind} kind @param {Corner} from @returns {Corner}
 */
function nextOpenCorner(s, kind, from) {
  const i = CORNERS.indexOf(from);
  for (let k = 1; k <= 4; k++) {
    const c = CORNERS[(i + k) % 4];
    if (!cornerFilled(s, kind, c)) return c;
  }
  return from;
}

/** Points that define the edge line (not the sample guides). @param {EdgePoint[]} pts */
const mainPoints = (pts) => pts.filter((p) => !p.sample);
/** @param {EdgePoint[]} pts */
const mainCount = (pts) => pts.reduce((n, p) => n + (p.sample ? 0 : 1), 0);
/** @param {EdgePoints} points */
const sampleCount = (points) => EDGES.reduce((n, e) => n + points[e].length - mainCount(points[e]), 0);
/** Number of outline guides: bend guides plus arc guides. @param {State} s */
const guideCount = (s) => sampleCount(s.points) + CORNERS.filter((c) => s.arcs && s.arcs[c]).length;

/** @param {EdgePoints} points @param {number} id @returns {Edge | null} */
function edgeOf(points, id) {
  for (const e of EDGES) if (points[e].some((p) => p.id === id)) return e;
  return null;
}

/**
 * @typedef {{bend?: Record<string, number[][]>, arc?: Record<string, number[]>}} Guides
 * @typedef {{points: Record<string, number[][]>, pinned: Record<string, number[]>, guides?: Guides}} Picks
 */

/**
 * Plain, serialisable picks (for storage, export and the bridge). Outline guides go to a
 * separate `guides` key (only when there are any): `bend` per edge, `arc` per corner. They
 * are hints: `points` and `pinned` alone define the quad.
 * @param {State} s @returns {Picks}
 */
function picks(s) {
  /** @type {Record<string, number[][]>} */
  const points = {};
  /** @type {Record<string, number[][]>} */
  const bend = {};
  /** @param {Point} p */
  const xy = (p) => [round2(p.x), round2(p.y)];
  for (const e of EDGES) {
    points[e] = mainPoints(s.points[e]).map(xy);
    const g = s.points[e].filter((p) => p.sample).map(xy);
    if (g.length) bend[e] = g;
  }
  /** @type {Record<string, number[]>} */
  const pinned = {};
  /** @type {Record<string, number[]>} */
  const arc = {};
  for (const c of CORNERS) {
    const p = s.pinned[c]; if (p) pinned[c] = xy(p);
    const q = s.arcs && s.arcs[c]; if (q) arc[c] = xy(q);
  }
  /** @type {Guides} */
  const guides = {};
  if (Object.keys(bend).length) guides.bend = bend;
  if (Object.keys(arc).length) guides.arc = arc;
  return Object.keys(guides).length ? { points, pinned, guides } : { points, pinned };
}

/** Bend guides of saved picks: `guides.bend`, and the older `samples` key. @param {any} data @param {string} e @returns {any[]} */
const savedBend = (data, e) => [...((data && data.guides && data.guides.bend && data.guides.bend[e]) || []),
  ...((data && data.samples && data.samples[e]) || [])];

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
    for (const xy of savedBend(data, e)) points[e].push({ id: id++, x: +xy[0], y: +xy[1], sample: true });
  }
  const pinned = emptyPinned(), arcs = emptyPinned();
  for (const c of CORNERS) {
    const xy = data && data.pinned && data.pinned[c];
    if (xy) pinned[c] = { x: +xy[0], y: +xy[1] };
    const a = data && data.guides && data.guides.arc && data.guides.arc[c];
    if (a) arcs[c] = { x: +a[0], y: +a[1] };
  }
  return { points, pinned, arcs, nextId: id };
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
 * @param {any} rec @returns {(Picks & {fromQuad: boolean}) | null}
 */
function recordPicks(rec) {
  if (!rec || typeof rec !== 'object') return null;
  /** @type {Record<string, number[][]>} */
  const points = {};
  /** @type {Record<string, number[][]>} */
  const bend = {};
  /** @type {Record<string, number[]>} */
  const pinned = {};
  /** @type {Record<string, number[]>} */
  const arc = {};
  let n = 0;
  /** @param {any} group @param {string} e */
  const list = (group, e) => (group && Array.isArray(group[e]) ? group[e] : []).filter(isXY).map((/** @type {any[]} */ xy) => [+xy[0], +xy[1]]);
  for (const e of EDGES) {
    points[e] = list(rec.points, e);
    const g = savedBend(rec, e).filter(isXY).map((/** @type {any[]} */ xy) => [+xy[0], +xy[1]]);
    if (g.length) bend[e] = g;
    n += points[e].length + g.length;
  }
  for (const c of CORNERS) {
    const xy = rec.pinned && rec.pinned[c];
    if (isXY(xy)) { pinned[c] = [+xy[0], +xy[1]]; n++; }
    const a = rec.guides && rec.guides.arc && rec.guides.arc[c];
    if (isXY(a)) { arc[c] = [+a[0], +a[1]]; n++; }
  }
  /** @type {Guides} */
  const guides = {};
  if (Object.keys(bend).length) guides.bend = bend;
  if (Object.keys(arc).length) guides.arc = arc;
  if (n) return Object.keys(guides).length ? { points, pinned, guides, fromQuad: false } : { points, pinned, fromQuad: false };
  if (Array.isArray(rec.quad) && rec.quad.length === 4 && rec.quad.every(isXY)) {
    const sides = sidePoints(rec.quad.map((/** @type {any[]} */ xy) => ({ x: +xy[0], y: +xy[1] })));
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
  'clearPoints', 'imageEdges', 'adoptQuad', 'restorePicks', 'promoteSample', 'demotePoint', 'removeGuides', 'setGuides', 'removeAdopted', 'addCorner', 'setArc', 'removeArc']);

/** @param {State} s @param {Edge} edge @param {(pts: EdgePoint[]) => EdgePoint[]} fn @returns {State} */
function withEdge(s, edge, fn) {
  return { ...s, points: { ...s.points, [edge]: fn(s.points[edge]) }, dirty: true };
}

/**
 * Whether a click on the photo adds a bend guide instead of a point of the edge line: chosen in the edges
 * panel, or by unticking the edge points in the eye's checklist (setShow). @param {State} s
 */
function addsGuide(s) {
  return s.place === 'guide';
}

/** Whether a selected point is a bend guide. @param {State} s @param {{edge: Edge, id: number}} sel */
function isSample(s, sel) {
  return !!(s.points[sel.edge] || []).find((p) => p.id === sel.id)?.sample;
}

/**
 * @param {State} s
 * @param {any} a action {type, ...}
 * @returns {State}
 */
function reduce(s, a) {
  switch (a.type) {
    case 'loadImage': // serial: tells a newly loaded image from the same one with server info added
      return { ...initialState(), lineMode: s.lineMode, mask: s.mask, preview: s.preview, showHint: s.showHint, cards: s.cards, show: s.show, place: s.place, lineScale: s.lineScale, bridge: s.bridge, detect: s.detect,
        grid: s.grid, showMeasure: s.showMeasure, hoverLoupe: s.hoverLoupe, crossGuides: s.crossGuides, measure: { ...s.measure, points: [] },
        nextId: s.nextId, image: { ...a.image, serial: ((s.image && s.image.serial) || 0) + 1 } };
    case 'setImagePath': // a picture opened from disk was uploaded to the bridge
      return s.image ? { ...s, image: { ...s.image, path: a.path, uploaded: a.uploaded } } : s;
    case 'addPoint': { // {x, y, edge?, sample?}: without `sample`, the kind chosen in the edges panel (addsGuide)
      const edge = /** @type {Edge} */ (a.edge || s.activeEdge);
      const sample = a.sample ?? addsGuide(s);
      const p = sample ? { id: s.nextId, x: a.x, y: a.y, sample: true } : { id: s.nextId, x: a.x, y: a.y };
      const next = withEdge(s, edge, (pts) => [...pts, p]);
      const advance = a.edge === undefined && mainCount(next.points[edge]) >= MIN_POINTS && mainCount(s.points[edge]) < MIN_POINTS;
      const group = sample ? 'guides' : 'points'; // a new point is seen
      return { ...next, nextId: s.nextId + 1, selected: { kind: 'point', edge, id: p.id },
        activeEdge: advance ? nextOpenEdge(next.points, edge) : s.activeEdge,
        show: s.show[group] ? s.show : { ...s.show, [group]: true } };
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
    case 'addCorner': { // {x, y}: at the active corner, by the kind (corner: pin, arc: arc guide); none if it has one
      if (!placesCorner(s)) return s;
      const c = s.activeCorner, arc = s.place === 'arc';
      if (cornerFilled(s, s.place, c)) return s;
      const next = arc ? { ...s, arcs: { ...s.arcs, [c]: { x: a.x, y: a.y } } } : { ...s, pinned: { ...s.pinned, [c]: { x: a.x, y: a.y } } };
      const group = PLACE_GROUP[s.place];
      return { ...next, selected: { kind: arc ? 'arc' : 'corner', name: c }, activeCorner: nextOpenCorner(next, s.place, c),
        show: s.show[group] ? s.show : { ...s.show, [group]: true }, dirty: true };
    }
    case 'setArc': // {name, x, y}: place or move a corner's arc guide
      return { ...s, arcs: { ...s.arcs, [a.name]: { x: a.x, y: a.y } }, selected: { kind: 'arc', name: a.name }, dirty: true };
    case 'removeArc': {
      if (!s.arcs[/** @type {Corner} */ (a.name)]) return s;
      const sel = s.selected && s.selected.kind === 'arc' && s.selected.name === a.name ? null : s.selected;
      return { ...s, arcs: { ...s.arcs, [a.name]: null }, selected: sel, dirty: true };
    }
    case 'setActiveCorner':
      return { ...s, activeCorner: a.name };
    case 'promoteSample': // a guide becomes a point of the edge line
      return withEdge(s, a.edge, (pts) => pts.map((p) => (p.id === a.id ? { id: p.id, x: p.x, y: p.y } : p)));
    case 'demotePoint': // a point of the edge line becomes a bend guide (the reverse of promoteSample)
      return withEdge(s, a.edge, (pts) => pts.map((p) => (p.id === a.id ? { id: p.id, x: p.x, y: p.y, sample: true } : p)));
    case 'removeGuides': { // all outline guides: bend, arc and the outline line
      const points = emptyPoints();
      for (const e of EDGES) points[e] = mainPoints(s.points[e]);
      const sel = s.selected && ((s.selected.kind === 'point' && !points[s.selected.edge].some((p) => p.id === /** @type {any} */ (s.selected).id))
        || s.selected.kind === 'arc') ? null : s.selected;
      return { ...s, points, arcs: emptyPinned(), outline: null, selected: sel, adoptedFrom: { ...s.adoptedFrom, outline: null }, dirty: true };
    }
    case 'clearPoints':
      return { ...s, points: emptyPoints(), pinned: emptyPinned(), arcs: emptyPinned(), outline: null, selected: null, activeEdge: 'top', activeCorner: 'TL',
        adoptedFrom: { corners: null, outline: null }, dirty: true };
    case 'imageEdges': { // 2 points per side on the image border (a scan that fills the image); pins and guides go
      if (!s.image) return s;
      const x1 = s.image.width - 0.5, y1 = s.image.height - 0.5; // pixel centres at whole numbers: the border is half a pixel out
      const sides = sidePoints([{ x: -0.5, y: -0.5 }, { x: x1, y: -0.5 }, { x: x1, y: y1 }, { x: -0.5, y: y1 }]);
      const points = emptyPoints();
      let id = s.nextId;
      EDGES.forEach((e, i) => { points[e] = sides[i].map((p) => ({ id: id++, x: p.x, y: p.y })); });
      return { ...s, points, pinned: emptyPinned(), arcs: emptyPinned(), outline: null, nextId: id, selected: null, activeEdge: 'top',
        activeCorner: 'TL', adoptedFrom: { corners: null, outline: null }, dirty: true };
    }
    case 'adoptQuad': { // 2 points per side of a quad (TL TR BR BL) replace the points; guides stay
      const sides = sidePoints(a.quad, a.ts);
      const points = emptyPoints();
      let id = s.nextId;
      const detected = a.detected !== false; // marks points taken over from the detection (Adopt: corners)
      EDGES.forEach((e, i) => {
        points[e] = [...sides[i].map((p) => (detected ? { id: id++, x: p.x, y: p.y, detected } : { id: id++, x: p.x, y: p.y })),
          ...s.points[e].filter((p) => p.sample)];
      });
      return { ...s, points, pinned: emptyPinned(), nextId: id, selected: null, activeEdge: 'top',
        adoptedFrom: { ...s.adoptedFrom, corners: detected ? (a.card ?? null) : null }, dirty: true };
    }
    case 'setGuides': { // replace the outline guides: bend {edge: [{x, y}]}, arc {corner: {x, y}}, outline [{x, y}]; the points stay
      const points = emptyPoints(), arcs = emptyPinned();
      let id = s.nextId;
      for (const e of EDGES) {
        points[e] = [...mainPoints(s.points[e]), ...((a.bend && a.bend[e]) || []).map((/** @type {Point} */ p) => ({ id: id++, x: p.x, y: p.y, sample: true }))];
      }
      for (const c of CORNERS) if (a.arc && a.arc[c]) arcs[c] = { x: a.arc[c].x, y: a.arc[c].y };
      return { ...s, points, arcs, outline: a.outline || null, nextId: id, adoptedFrom: { ...s.adoptedFrom, outline: a.card ?? null }, dirty: true };
    }
    case 'removeAdopted': { // drop the points taken over from the detection (moved or not); own points and guides stay
      const points = emptyPoints();
      for (const e of EDGES) points[e] = s.points[e].filter((p) => !p.detected);
      const sel = s.selected && s.selected.kind === 'point' && !points[s.selected.edge].some((p) => p.id === /** @type {any} */ (s.selected).id) ? null : s.selected;
      const active = mainCount(points.top) < MIN_POINTS ? 'top' : nextOpenEdge(points, 'top');
      return { ...s, points, selected: sel, activeEdge: active, adoptedFrom: { ...s.adoptedFrom, corners: null }, dirty: true };
    }
    case 'restorePicks': {
      const r = fromPicks(a.picks, s.nextId);
      if (a.merge) { // add to the current picks; a corner that is already pinned stays as it is
        for (const e of EDGES) r.points[e] = [...s.points[e], ...r.points[e]];
        for (const c of CORNERS) { r.pinned[c] = s.pinned[c] || r.pinned[c]; r.arcs[c] = s.arcs[c] || r.arcs[c]; }
      }
      const active = mainCount(r.points.top) < MIN_POINTS ? 'top' : nextOpenEdge(r.points, 'top');
      return { ...s, ...r, selected: null, activeEdge: active, adoptedFrom: a.merge ? s.adoptedFrom : { corners: null, outline: null }, dirty: a.dirty !== false };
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
    case 'setCards': { // {show?, main?, look?}
      const cards = { ...s.cards };
      for (const k of /** @type {const} */ (['show', 'main', 'look'])) if (a[k] !== undefined) cards[k] = !!a[k];
      return { ...s, cards };
    }
    case 'setShowPicks': // hiding also drops the selection: nothing invisible can be edited
      return { ...s, showPicks: a.show, selected: a.show ? s.selected : null };
    case 'setShow': { // {group, on}: one drawing group; on while all is hidden shows all again; off drops a selection in it
      if (!(a.group in s.show)) return s;
      const show = { ...s.show, [a.group]: !!a.on };
      // the kind to add follows the group shown alone, in the same family (edge point ↔ bend guide,
      // corner ↔ arc guide): edge points off (guides shown) or guides on (edge points hidden) → the
      // guides' kind; edge points on, or guides off → the points' kind
      const inPoints = PLACE_GROUP[s.place] === 'points';
      const toPoints = inPoints ? s.place : PLACE_PAIR[s.place], toGuides = inPoints ? PLACE_PAIR[s.place] : s.place;
      const place = a.group === 'points' ? (!a.on && show.guides ? toGuides : a.on ? toPoints : s.place)
        : a.group === 'guides' ? (a.on ? (show.points ? s.place : toGuides) : toPoints) : s.place;
      if (a.on) return { ...s, show, place, showPicks: true };
      const sel = s.selected;
      const inGroup = sel && (a.group === 'points' ? sel.kind === 'corner' || (sel.kind === 'point' && !isSample(s, sel))
        : a.group === 'guides' ? sel.kind === 'arc' || (sel.kind === 'point' && isSample(s, sel)) : false);
      return { ...s, show, place, selected: inGroup ? null : sel };
    }
    case 'setPlace': { // {kind?}: what a click adds (none: the next kind); the kind's group is shown
      const kind = a.kind ?? PLACE_KINDS[(PLACE_KINDS.findIndex((k) => k.value === s.place) + 1) % PLACE_KINDS.length].value;
      if (!PLACE_KINDS.some((k) => k.value === kind)) return s;
      const group = PLACE_GROUP[/** @type {PlaceKind} */ (kind)];
      const corner = kind === 'corner' || kind === 'arc';
      const activeCorner = corner && cornerFilled(s, kind, s.activeCorner) ? nextOpenCorner(s, kind, s.activeCorner) : s.activeCorner;
      return { ...s, place: kind, activeCorner, show: s.show[group] ? s.show : { ...s.show, [group]: true } };
    }
    case 'setLineScale': { // {value}: clamped to LINE_SCALE
      const v = Math.min(LINE_SCALE.max, Math.max(LINE_SCALE.min, +a.value || 1));
      return v === s.lineScale ? s : { ...s, lineScale: v };
    }
    case 'setLayer': {
      const cur = s.layers[a.name] || { on: false, opacity: 0.6 };
      return { ...s, layers: { ...s.layers, [a.name]: { ...cur, ...a.patch } } };
    }
    case 'setShowMeasure': // hiding the panel also ends measure mode: clicks add points again
      return a.show ? { ...s, showMeasure: true } : { ...s, showMeasure: false, measure: { ...s.measure, on: false, points: [] } };
    case 'setHoverLoupe':
      return { ...s, hoverLoupe: a.on ?? !s.hoverLoupe };
    case 'setCrossGuides':
      return { ...s, crossGuides: a.on ?? !s.crossGuides };
    case 'setGrid':
      return { ...s, grid: a.grid };
    case 'cycleGrid':
      return { ...s, grid: GRID_MODES[(GRID_MODES.indexOf(s.grid) + 1) % GRID_MODES.length] };
    case 'setMeasureMode': { // {on?, mode?}: a new mode clears the points and turns measuring on; leaving keeps them visible
      const m = s.measure;
      const mode = a.mode && MEASURE_MODES.includes(a.mode) ? a.mode : m.mode;
      const on = a.on ?? (a.mode ? true : !m.on);
      return { ...s, measure: { on, mode, points: mode === m.mode ? m.points : [] }, selected: null };
    }
    case 'measurePoint': { // point: replaces; distance: A, B, then over; polygon: appends
      const p = { x: a.x, y: a.y };
      const m = s.measure;
      const points = m.mode === 'point' ? [p] : m.mode === 'distance' && m.points.length >= 2 ? [p] : [...m.points, p];
      return { ...s, measure: { ...m, points } };
    }
    case 'removeMeasurePoint':
      return s.measure.points.length ? { ...s, measure: { ...s.measure, points: s.measure.points.slice(0, -1) } } : s;
    case 'clearMeasure':
      return s.measure.points.length ? { ...s, measure: { ...s.measure, points: [] } } : s;
    case 'setBridge':
      return { ...s, bridge: { ...s.bridge, ...a.bridge } };
    case 'setDetect':
      return { ...s, detect: { ...s.detect, ...a.detect } };
    case 'markSaved':
      return { ...s, dirty: false };
    case 'setSavedCards': // {cards}: the photo's saved annotations (plan 22); a card removed meanwhile is no longer edited
      return { ...s, savedCards: a.cards || [], editing: s.editing !== null && !(a.cards || []).some((/** @type {any} */ r) => cardOf(r) === s.editing) ? null : s.editing };
    case 'setEditing': // {card}: the saved card Annotate replaces, null for a new card
      return { ...s, editing: a.card ?? null };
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
  /** @type {any} */ const lines = {};
  /** @type {any} */ const segments = {};
  /** @type {any} */ const intersections = {};
  /** @type {any} */ const corners = {};
  /** @type {any} */ const pinDistance = {};
  const centre = cardCentre(s.points);
  for (const e of EDGES) {
    const pts = s.points[e]; // residuals for all, including the sample guides
    const main = mainPoints(pts);
    const fit = fitLine(main);
    // residual sign: + = the point lies outside its edge line (away from the card), - = inside
    const out = fit && centre && signedDistance(fit.line, centre) > 0 ? -1 : 1;
    lines[e] = fit ? { line: fit.line, residuals: pts.map((p) => out * signedDistance(fit.line, p)) } : null;
    segments[e] = neighbourLines(main);
  }
  for (const c of CORNERS) {
    const [e1, e2] = CORNER_EDGES[c];
    const x = lines[e1] && lines[e2] ? intersect(lines[e1].line, lines[e2].line) : null;
    intersections[c] = x;
    corners[c] = s.pinned[c] || x;
  }
  const complete = CORNERS.every((c) => corners[c]);
  const quad = complete ? CORNERS.map((c) => corners[c]) : null;
  const diagonal = quad ? quadDiagonal(quad) : 0;
  for (const c of CORNERS) {
    pinDistance[c] = s.pinned[c] && intersections[c] ? dist(s.pinned[c], intersections[c]) : null;
  }
  const value = { lines, segments, intersections, corners, pinDistance, quad, convex: quad ? isConvex(quad) : false, diagonal };
  memo.points = s.points; memo.pinned = s.pinned; memo.value = value;
  return value;
}

/**
 * @typedef {{
 *   size: [number, number],
 *   bend: {size: [number, number], profiles: number[][]},
 *   active: boolean,
 *   guides: number[],
 *   maxAbs: number[],
 *   peak: number[],
 *   rejected: boolean[],
 *   radius: number | null,
 *   radiusRatio: number | null,
 *   outline: {sides: Point[][], arcs: Point[][]},
 * }} DerivedBend
 * size: the card size the bend is fitted at (the card's own resolution in the photo, see bend.nativeSize);
 * guides: bend guides per side (top right bottom left); maxAbs: the largest displacement per side in
 * photo px, peak: the same with its sign (+ = outward); rejected: sides whose guides were ignored because their fit moved the edge too far;
 * radius: the corner radius from the arc guides in card px (null without), radiusRatio: it over the width;
 * outline: the bent, rounded outline in the photo (the standard radius without arc guides).
 */

/** A side's fit may move it by at most this share of its length; more means a stray guide. */
const MAX_BEND = 0.15;

/** @type {{points: EdgePoints | null, pinned: Pinned | null, arcs: Arcs | null, value: DerivedBend | null}} */
const bendMemo = { points: null, pinned: null, arcs: null, value: null };

/**
 * The curved edges: each side's bend fitted from its bend guides relative to the quad (straight
 * edge lines give the corners), and the corner radius from the arc guides. Null without a convex quad.
 * @param {State} s @returns {DerivedBend | null}
 */
function deriveBend(s) {
  if (bendMemo.points === s.points && bendMemo.pinned === s.pinned && bendMemo.arcs === s.arcs) return bendMemo.value;
  const d = derive(s);
  /** @type {DerivedBend | null} */
  let value = null;
  if (d.quad && d.convex) {
    const quad = d.quad;
    const size = nativeSize(quad);
    /** @type {Record<string, Point[]>} */
    const guides = {};
    for (const e of EDGES) guides[e] = s.points[e].filter((p) => p.sample);
    const rejected = [false, false, false, false];
    let bend = fitBend(quad, size, guides) || flat(size);
    // a stray guide can fold the output: drop the sides whose fit runs off, and fit the rest again
    EDGES.forEach((e, i) => { if (maxAbs(bend, i) > MAX_BEND * size[i % 2]) { rejected[i] = true; guides[e] = []; } });
    if (rejected.some(Boolean)) bend = fitBend(quad, size, guides) || flat(size);
    const radius = arcRadius(quad, size, bend, s.arcs || {});
    value = {
      size, bend, active: isActive(bend), rejected,
      guides: EDGES.map((e) => s.points[e].filter((p) => p.sample).length),
      maxAbs: EDGES.map((_, i) => maxAbs(bend, i) * sideScale(quad, size, i)),
      peak: EDGES.map((_, i) => peak(bend, i) * sideScale(quad, size, i)),
      radius, radiusRatio: radius === null ? null : radius / size[0],
      outline: outline(quad, size, bend, radius ?? CORNER_RADIUS_RATIO * size[0]),
    };
  }
  bendMemo.points = s.points; bendMemo.pinned = s.pinned; bendMemo.arcs = s.arcs; bendMemo.value = value;
  return value;
}

/**
 * The quarter pie of a corner that has an arc guide, shown while that corner or its arc guide is
 * selected: the corner arc of the outline (the one the bend curves end on and the output uses, with
 * the mean radius over all arc guides) and its construction in the photo (cornerConstruction of bend.js);
 * `own` is the radius from this corner's arc guide alone, `count` the number of arc guides. Null otherwise.
 * @param {State} s
 * @returns {{corner: Corner, radius: number, own: number | null, count: number, size: [number, number], parts: NonNullable<ReturnType<typeof cornerConstruction>>} | null}
 */
function cornerPie(s) {
  const sel = s.selected;
  if (!sel || (sel.kind !== 'corner' && sel.kind !== 'arc')) return null;
  const c = /** @type {Corner} */ (sel.name), a = s.arcs && s.arcs[c];
  if (!a) return null;
  const b = deriveBend(s), quad = derive(s).quad;
  if (!b || !quad) return null;
  const radius = b.radius; // as outline() of bend.js draws it: clamped to half the card
  if (radius === null || !(radius > 0)) return null;
  const r = Math.min(radius, b.size[0] / 2, b.size[1] / 2);
  const own = arcRadius(quad, b.size, b.bend, { [c]: a });
  const count = CORNERS.filter((k) => s.arcs[k]).length;
  const parts = cornerConstruction(quad, b.size, b.bend, CORNERS.indexOf(c), r, 0.6 * r);
  return parts && { corner: c, radius: r, own, count, size: b.size, parts };
}

// ==========================================================================
// Section: history — undo/redo over snapshots of the picks
// ==========================================================================

/** @typedef {{points: EdgePoints, pinned: Pinned, arcs: Arcs, outline: Point[] | null, activeEdge: Edge, activeCorner: Corner}} Snapshot */

/**
 * What a change did, for its icon in the undo and redo lists (icons.js): the act, and for changes of a
 * single thing what it was and its edge.
 * @typedef {{act: 'add' | 'move' | 'delete' | 'promote' | 'demote', what: 'point' | 'guide' | 'corner' | 'arc', edge?: Edge}
 *   | {act: 'adopt' | 'guides' | 'unadopt' | 'unguide' | 'clear' | 'border' | 'import' | 'other'}} Step
 */

/** Each entry is the picks before a change plus a label of that change ("move point (top)") and what it did. */
function createHistory(limit = 200) {
  /** @type {{snap: Snapshot, label: string, step: Step}[]} */
  let past = [];
  /** @type {{snap: Snapshot, label: string, step: Step}[]} */
  let future = [];
  /** @param {State} s @returns {Snapshot} */
  const snap = (s) => ({ points: s.points, pinned: s.pinned, arcs: s.arcs, outline: s.outline, activeEdge: s.activeEdge, activeCorner: s.activeCorner });
  return {
    /** @param {State} s @param {string} label @param {Step} step */
    push(s, label, step) { past.push({ snap: snap(s), label, step }); if (past.length > limit) past.shift(); future = []; },
    /** Rename the last entry (a drag that ended on the trash was a delete). @param {string} label @param {Step} step */
    relabel(label, step) { if (past.length) Object.assign(past[past.length - 1], { label, step }); },
    /** @param {State} s @returns {State | null} */
    undo(s) {
      const prev = past.pop();
      if (!prev) return null;
      future.push({ ...prev, snap: snap(s) });
      return { ...s, ...prev.snap, selected: null, dirty: true };
    },
    /** @param {State} s @returns {State | null} */
    redo(s) {
      const next = future.pop();
      if (!next) return null;
      past.push({ ...next, snap: snap(s) });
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
    /** The undoable steps with what each did, the next one to undo first. */
    get pastSteps() { return past.map(({ label, step }) => ({ label, step })).reverse(); },
    /** The redoable steps with what each did, the next one to redo first. */
    get futureSteps() { return future.map(({ label, step }) => ({ label, step })).reverse(); },
  };
}

/** Human-readable label of an undoable action (for the undo/redo tooltips). @param {any} a */
function describe(a) {
  switch (a.type) {
    case 'addPoint': return `add ${a.sample ? 'bend guide' : 'point'}${a.edge ? ` (${a.edge})` : ''}`;
    case 'movePoint': return `move point (${a.edge})`;
    case 'deletePoint': return `delete point (${a.edge})`;
    case 'setPointEdge': return `move point to the ${a.to} edge`;
    case 'pinCorner': return `pin corner ${a.name}`;
    case 'unpinCorner': return `unpin corner ${a.name}`;
    case 'addCorner': return 'add at the corner';
    case 'setArc': return `move arc guide ${a.name}`;
    case 'removeArc': return `delete arc guide ${a.name}`;
    case 'clearPoints': return 'clear all points';
    case 'imageEdges': return 'put the edges on the image border';
    case 'adoptQuad': return a.detected === false ? 'restore the reference corners' : 'adopt the detected corners';
    case 'setGuides': return 'adopt the outline guides';
    case 'removeAdopted': return 'remove the adopted points';
    case 'promoteSample': return `use guide as point (${a.edge})`;
    case 'demotePoint': return `use as bend guide (${a.edge})`;
    case 'removeGuides': return 'remove the outline guides';
    case 'restorePicks': return a.merge ? 'add imported points' : a.imported ? 'import points' : 'restore points';
    default: return a.type;
  }
}

/** What an undoable action does, for its icon. @param {any} a @param {State} s the state before it @returns {Step} */
function stepOf(a, s) {
  const kind = () => (s.points[/** @type {Edge} */ (a.edge)].find((p) => p.id === a.id)?.sample ? 'guide' : 'point');
  switch (a.type) {
    case 'addPoint': return { act: 'add', what: a.sample ?? addsGuide(s) ? 'guide' : 'point', edge: a.edge || s.activeEdge };
    case 'movePoint': return { act: 'move', what: kind(), edge: a.edge };
    case 'deletePoint': return { act: 'delete', what: kind(), edge: a.edge };
    case 'setPointEdge': return { act: 'move', what: kind(), edge: a.to };
    case 'pinCorner': return { act: s.pinned[/** @type {Corner} */ (a.name)] ? 'move' : 'add', what: 'corner' };
    case 'unpinCorner': return { act: 'delete', what: 'corner' };
    case 'addCorner': return { act: 'add', what: s.place === 'arc' ? 'arc' : 'corner' };
    case 'setArc': return { act: 'move', what: 'arc' };
    case 'removeArc': return { act: 'delete', what: 'arc' };
    case 'promoteSample': return { act: 'promote', what: 'guide', edge: a.edge };
    case 'demotePoint': return { act: 'demote', what: 'point', edge: a.edge };
    case 'clearPoints': return { act: 'clear' };
    case 'imageEdges': return { act: 'border' };
    case 'adoptQuad': return { act: 'adopt' };
    case 'setGuides': return { act: 'guides' };
    case 'removeAdopted': return { act: 'unadopt' };
    case 'removeGuides': return { act: 'unguide' };
    case 'restorePicks': return { act: 'import' };
    default: return { act: 'other' };
  }
}

// ==========================================================================
// Section: measuring — offset to the outline, text for feedback
// ==========================================================================

/**
 * Signed distance of p to the card outline (+ = outward) and the nearest side. The reference is
 * the detected outline adopted with the guides (rounded corners, bend), else the picked quad,
 * else the detection hint's quad. Null without any of them.
 * @param {State} s @param {Point} p
 * @returns {{d: number, side: Edge, ref: 'outline' | 'quad' | 'hint'} | null}
 */
function offsetToOutline(s, p) {
  const d = derive(s);
  const hintQuad = s.hint && s.hint.quad ? s.hint.quad.map((/** @type {number[]} */ q) => ({ x: q[0], y: q[1] })) : null;
  const quad = d.quad || hintQuad;
  if (s.outline && s.outline.length > 2 && quad) {
    return { d: polygonOffset(p, s.outline).d, side: nearestSide(p, quad), ref: 'outline' };
  }
  for (const [q, ref] of /** @type {[Point[] | null, 'quad' | 'hint'][]} */ ([[d.quad, 'quad'], [hintQuad, 'hint']])) {
    if (q) return { d: polygonOffset(p, q).d, side: nearestSide(p, q), ref };
  }
  return null;
}

/** @param {number} v */
const signed = (v) => `${v < 0 ? '−' : '+'}${Math.abs(v).toFixed(1)}`;

/** "(x, y) side ±d px [ref]" for one point. @param {State} s @param {Point} p */
function describePoint(s, p) {
  const o = offsetToOutline(s, p);
  return `(${p.x.toFixed(1)}, ${p.y.toFixed(1)})` + (o ? ` ${o.side} ${signed(o.d)} px [${o.ref}]` : '');
}

/** A live line from the last measure point to the pointer is drawn: distance with only A, or a polygon.
 * @param {State} s */
function measureLive(s) {
  const m = s.measure;
  return m.on && ((m.mode === 'distance' && m.points.length === 1) || (m.mode === 'polygon' && m.points.length > 0));
}

/**
 * With Shift held: the next measure point lies on the horizontal or the vertical through the last
 * one, whichever is nearer to p. Unchanged when no live line is drawn (no point yet, or a distance
 * already has both points and the next click starts over).
 * @param {State} s @param {Point} p @returns {Point}
 */
function constrainMeasure(s, p) {
  if (!measureLive(s)) return p;
  const last = s.measure.points[s.measure.points.length - 1];
  return Math.abs(p.x - last.x) >= Math.abs(p.y - last.y) ? { x: p.x, y: last.y } : { x: last.x, y: p.y };
}

/**
 * Text for feedback: the measurement when there is one, else the given pointer position.
 * Point: its coordinate; distance: A, B, distance, dx, dy, angle; polygon: P1…Pn, perimeter, area.
 * Coordinates are photo pixels (pixel centres at integers).
 * With `pointerFirst` (key C) the pointer position wins over the measurement.
 * @param {State} s @param {Point | null} [pointer] @param {boolean} [pointerFirst] @returns {string}
 */
function measureText(s, pointer, pointerFirst = false) {
  const name = s.image ? `${s.image.name}  ` : '';
  if (pointerFirst && pointer) return `${name}${describePoint(s, pointer)}`;
  const { mode, points } = s.measure;
  if (mode === 'polygon' && points.length) {
    const parts = points.map((p, i) => `P${i + 1} ${describePoint(s, p)}`);
    const closed = points.length > 2;
    const tail = `perimeter ${pathLength(points, closed).toFixed(1)} px` + (closed ? ` · area ${polygonArea(points).toFixed(0)} px²` : '');
    return `${name}polygon ${points.length} point${points.length === 1 ? '' : 's'} · ${parts.join(' · ')} · ${tail}`;
  }
  if (mode === 'distance' && points.length === 2) {
    const [a, b] = points;
    const dx = b.x - a.x, dy = b.y - a.y;
    const angle = (Math.atan2(dy, dx) * 180) / Math.PI;
    return `${name}A ${describePoint(s, a)} · B ${describePoint(s, b)} · distance ${Math.hypot(dx, dy).toFixed(1)} px`
      + ` (dx ${dx.toFixed(1)}, dy ${dy.toFixed(1)}, ${angle.toFixed(1)}°)`;
  }
  const a = points[0] || null;
  const p = a || pointer;
  return p ? `${name}${a && mode === 'distance' ? 'A ' : ''}${describePoint(s, p)}` : '';
}

/**
 * The measure points as JSON, `[[x, y], …]` rounded to 0.1 px; without points the pointer alone.
 * Empty string when there is nothing to copy.
 * @param {State} s @param {Point | null} [pointer] @param {boolean} [pointerFirst] @returns {string}
 */
function measureJSON(s, pointer, pointerFirst = false) {
  const r = (/** @type {number} */ v) => Math.round(v * 10) / 10;
  const pts = pointerFirst && pointer ? [pointer] : s.measure.points.length ? s.measure.points : pointer ? [pointer] : [];
  return pts.length ? JSON.stringify(pts.map((p) => [r(p.x), r(p.y)])) : '';
}

/**
 * Hints for the status bar: what a click, the keys and the mouse do right now. First match wins:
 * no image, a drag, measure mode (by kind), hidden points, a point or corner under the mouse, editing.
 * Touch swaps right click, wheel and keys for the panel buttons and finger gestures.
 * @param {State} s
 * @param {{hover?: 'point' | 'corner' | 'arc' | null, dragging?: boolean, drag?: 'point' | 'corner' | 'arc' | null, trash?: boolean, touch?: boolean}} [ctx]
 * @returns {{text?: string, kbd?: string}[][]} segments (joined with " · "), each a run of text and keys
 */
function statusHint(s, ctx = {}) {
  const touch = !!ctx.touch;
  /** @param {...(string | [string])} parts plain text, or [key] */
  const seg = (...parts) => parts.map((x) => (Array.isArray(x) ? { kbd: x[0] } : { text: x }));
  if (!s.image) return [seg('Open an image (Open…, drop or paste) to start')];
  if (ctx.dragging) {
    const release = ctx.drag === 'arc' ? 'Release to place the arc guide here' : ctx.drag === 'point' ? 'Release to place the point here' : 'Release to pin the corner here';
    return [seg(ctx.trash ? 'Drop on the trash at the bottom to delete' : release),
      touch ? seg('Undo takes the drag back') : seg(['Ctrl'], '+', ['Z'], ' takes the drag back')];
  }
  const m = s.measure;
  if (m.on) {
    const n = m.points.length;
    /** @type {{text?: string, kbd?: string}[][]} */
    const out = [];
    if (m.mode === 'point') out.push(seg(touch ? 'Tap to place the point' : 'Click to place the point'));
    else if (m.mode === 'distance') out.push(seg(n === 0 ? 'Click the first point' : n === 1 ? 'Click the second point' : 'A third click starts over'));
    else out.push(seg(n < 3 ? 'Click to add points (closed from 3 on)' : 'Click to add more points'));
    if (!touch && measureLive(s)) out.push(seg(['Shift'], ' keeps it horizontal or vertical'));
    if (n) {
      const what = m.mode === 'point' ? 'removes it' : 'removes the last point';
      out.push(touch ? seg(`Remove last ${what}`) : seg('Right click or ', ['Backspace'], ` ${what}`));
      out.push(touch ? seg('Clear removes all') : seg(['Esc'], ' clears all'));
      out.push(m.mode === 'polygon' ? seg('Copy (▾ JSON) copies the points') : seg('Copy copies the measurement'));
    } else if (!touch) {
      out.push(seg(['C'], ' copies the position under the pointer'));
      out.push(seg(['Esc'], ' or ', ['M'], ' ends measuring'));
    }
    if (!touch) out.push(seg(['X'], s.crossGuides ? ' hides the guide lines' : ' shows guide lines through the pointer'));
    out.push(touch ? seg('drag pans · pinch zooms') : seg('right drag pans · wheel zooms'));
    return out;
  }
  if (!s.showPicks) return [seg('Points are hidden: ', ['H'], ' shows them'), touch ? seg('drag pans · pinch zooms') : seg('right drag pans · wheel zooms')];
  if (ctx.hover === 'point') return [seg('Drag to move the point'), seg('click for its menu'), seg('drop it on the trash to delete it')];
  if (ctx.hover === 'corner') return [seg('Drag to pin the corner'), seg('click for its menu')];
  if (ctx.hover === 'arc') return [seg('Drag to move the arc guide'), seg('click for its menu'), seg('drop it on the trash to delete it')];
  const edge = s.activeEdge[0].toUpperCase() + s.activeEdge.slice(1);
  const off = s.show ? SHOW_GROUPS.filter((g) => !s.show[g.value]) : [];
  const hidden = off.length ? [seg(`Hidden: ${off.map((g) => g.label.toLowerCase()).join(', ')} (▾ next to the eye)`)] : [];
  if (placesCorner(s)) {
    const c = s.activeCorner, arc = s.place === 'arc', click = touch ? 'Tap' : 'Click';
    const first = cornerFilled(s, s.place, c)
      ? seg(`${c} ${arc ? 'has its arc guide' : 'is pinned'} already: drag it, or choose another corner`)
      : seg(arc ? `${click} adds the arc guide of the ${c} corner (a point on its rounded edge)` : `${click} pins the ${c} corner`);
    return touch
      ? [first, ...hidden, seg('drag pans · pinch zooms')]
      : [first, ...hidden, seg(['1'], '–', ['4'], ' choose the corner'), seg('right drag pans · wheel zooms'), seg(['M'], ' measures'), seg(['?'], ' help')];
  }
  const what = addsGuide(s) ? 'bend guide' : 'point';
  return touch
    ? [seg(`Tap adds a ${what} to the ${edge} edge`), ...hidden, seg('drag pans · pinch zooms')]
    : [seg(`Click adds a ${what} to the ${edge} edge`), ...hidden, seg(['1'], '–', ['4'], ' choose the edge'), seg('right drag pans · wheel zooms'),
      seg(['M'], ' measures'), seg(['?'], ' help')];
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
    } else if (action.type === 'checkpoint') { // before a gesture: {label, of: the action it repeats}
      history.push(state, action.label, stepOf(action.of, state));
      return;
    } else if (action.type === 'relabel') { // the gesture turned out to be something else: {label, of}
      history.relabel(action.label, stepOf(action.of, state));
      return;
    } else {
      const next = reduce(state, action);
      if (next === state) return;
      if (action.type === 'loadImage') history.clear();
      else if (UNDOABLE.has(action.type) && !action.transient) {
        const label = action.type === 'addPoint' && !action.edge
          ? `add ${action.sample ?? addsGuide(state) ? 'bend guide' : 'point'} (${state.activeEdge})`
          : action.type === 'addCorner' ? (state.place === 'arc' ? `add arc guide ${state.activeCorner}` : `pin corner ${state.activeCorner}`)
            : describe(action);
        history.push(state, label, stepOf(action, state));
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

// ==========================================================================
// Section: records — the corner file and the bridge save
// ==========================================================================

/**
 * The curved edges of the picks, for the corner record and the bridge save: `bend` in the form of
 * warp.Bend.to_json ({size, profiles}; Bend.from_json rescales it to any card size) when an edge is
 * bent, and `radius_ratio` (corner radius over the card width) when there are arc guides.
 * @param {any} state @returns {{bend?: {size: number[], profiles: number[][]}, radius_ratio?: number}}
 */
function bendRecord(state) {
  const b = deriveBend(state);
  if (!b) return {};
  const sig = (/** @type {number} */ v) => Number(v.toPrecision(6));
  return {
    ...(b.active ? { bend: { size: [...b.size], profiles: b.bend.profiles.map((c) => c.map(sig)) } } : {}),
    ...(b.radiusRatio !== null ? { radius_ratio: Number(b.radiusRatio.toFixed(5)) } : {}),
  };
}

/**
 * The corner record: quad in the TL TR BR BL convention of data/annotations.jsonl,
 * plus the picks that produced it.
 * @param {any} state @param {any} derived
 */
function cornerRecord(state, derived) {
  const img = state.image;
  const r2 = (/** @type {number} */ v) => Math.round(v * 100) / 100;
  return {
    ...bendRecord(state),
    name: img.name,
    path: img.path,
    sha256: img.sha256,
    size: [img.width, img.height],
    orientation: img.orientation, // 'pipeline': EXIF applied by load_image; 'browser': by the browser
    quad: derived.quad ? derived.quad.map((/** @type {Point} */ p) => [r2(p.x), r2(p.y)]) : null,
    convex: derived.convex,
    ...picks(state),
    created: new Date().toISOString(),
  };
}

/**
 * Which adopt entries are on: points taken over from the detection, outline guides. With several
 * cards an entry is ticked only while the card it was taken from is the one shown (the Cards row):
 * after choosing another card the entry is off, and choosing it adopts that card.
 * @param {any} s
 */
function adoptedState(s) {
  const from = s.adoptedFrom || {};
  /** @param {number | null | undefined} card */
  const shown = (card) => card == null || !s.hint || (s.hint.card || 1) === card;
  return {
    corners: EDGES.some((e) => s.points[e].some((/** @type {any} */ p) => p.detected)) && shown(from.corners),
    outline: (guideCount(s) > 0 || !!s.outline) && shown(from.outline),
  };
}

// ==========================================================================
// Section: saved cards — several annotated cards per photo (plan 22)
// ==========================================================================

/** The card id of a saved record: 1 when it has none (records before plan 22). @param {any} rec */
function cardOf(rec) {
  const c = rec && rec.card;
  return typeof c === 'number' && c >= 1 ? c : 1;
}

/** Signed area of a polygon. @param {Point[]} p */
function signedArea(p) {
  let a = 0;
  for (let i = 0; i < p.length; i++) { const q = p[i], r = p[(i + 1) % p.length]; a += q.x * r.y - r.x * q.y; }
  return a / 2;
}

/**
 * Intersection over union of two convex quads (Sutherland–Hodgman, any corner order), as
 * `picks.iou` on the Python side.
 * @param {Point[]} a @param {Point[]} b
 */
function quadIoU(a, b) {
  const sign = signedArea(b) > 0 ? 1 : -1;
  let out = a.slice();
  for (let i = 0; i < b.length && out.length; i++) {
    const p0 = b[i], p1 = b[(i + 1) % b.length];
    const side = (/** @type {Point} */ q) => sign * ((p1.x - p0.x) * (q.y - p0.y) - (p1.y - p0.y) * (q.x - p0.x));
    const pts = out;
    out = [];
    for (let j = 0; j < pts.length; j++) {
      const p = pts[j], q = pts[(j + 1) % pts.length];
      const sp = side(p), sq = side(q);
      if (sp >= 0) out.push(p);
      if ((sp >= 0) !== (sq >= 0)) { const t = sp / (sp - sq); out.push({ x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t }); }
    }
  }
  const inter = out.length >= 3 ? Math.abs(signedArea(out)) : 0;
  const union = Math.abs(signedArea(a)) + Math.abs(signedArea(b)) - inter;
  return union > 0 ? inter / union : 0;
}

/**
 * The saved card a new outline overlaps most, if by more than `min` (IoU): Annotate then asks
 * whether to replace it. null if none does.
 * @param {Point[]} quad @param {any[]} cards saved records ({quad: [[x, y] x 4], card}) @param {number} [min]
 */
function overlappingCard(quad, cards, min = 0.5) {
  let best = null, bestIoU = min;
  for (const rec of cards || []) {
    if (!rec || !Array.isArray(rec.quad) || rec.quad.length !== 4) continue;
    const iou = quadIoU(quad, rec.quad.map((/** @type {number[]} */ p) => ({ x: p[0], y: p[1] })));
    if (iou > bestIoU) { best = rec; bestIoU = iou; }
  }
  return best;
}

/**
 * Detected cards and saved cards of one photo matched one to one (plan 24): greedily by the
 * highest IoU of their quads (as picks.pair_cards), pairs below `min` left out. The two numberings
 * are unrelated: the pipeline's ranks and the saved ids (order of saving).
 * @param {any[]} detected the hint's cards ({rank, quad: [[x, y] x 4]}, photo px)
 * @param {any[]} saved saved records ({quad, card})
 * @param {number} [min]
 * @returns {{rankToCard: Map<number, {card: number, iou: number}>, cardToRank: Map<number, {rank: number, iou: number}>}}
 */
function matchCards(detected, saved, min = 0.5) {
  const pts = (/** @type {any} */ q) => q.map((/** @type {number[]} */ p) => ({ x: p[0], y: p[1] }));
  const ok = (/** @type {any} */ r) => r && Array.isArray(r.quad) && r.quad.length === 4;
  /** @type {{rank: number, card: number, iou: number}[]} */
  const pairs = [];
  for (const d of (detected || []).filter(ok)) {
    for (const r of (saved || []).filter(ok)) {
      const iou = quadIoU(pts(d.quad), pts(r.quad));
      if (iou >= min) pairs.push({ rank: d.rank, card: cardOf(r), iou });
    }
  }
  pairs.sort((a, b) => b.iou - a.iou);
  const rankToCard = new Map(), cardToRank = new Map();
  for (const p of pairs) {
    if (rankToCard.has(p.rank) || cardToRank.has(p.card)) continue;
    rankToCard.set(p.rank, { card: p.card, iou: p.iou });
    cardToRank.set(p.card, { rank: p.rank, iou: p.iou });
  }
  return { rankToCard, cardToRank };
}

export {
  EDGES, CORNERS, CORNER_EDGES, MIN_POINTS, SHOW_GROUPS, LINE_SCALE, PLACE_KINDS, PLACE_GROUP, PLACE_PAIR, addsGuide, placesCorner, cornerFilled, nextOpenCorner, UNDOABLE, GRID_MODES, MEASURE_MODES, offsetToOutline, measureText, measureJSON, measureLive, constrainMeasure, statusHint,
  initialState, emptyPoints, emptyPinned, nextOpenEdge, edgeOf, mainCount, sampleCount, guideCount, picks, fromPicks, parseCornerFile, recordPicks, findRecord,
  reduce, derive, deriveBend, bendRecord, cornerRecord, cornerPie, MAX_BEND, cardCentre, describe, createHistory, createStore,
  cardOf, quadIoU, overlappingCard, matchCards, adoptedState,
};
