// @ts-check
/* What the apps save as JSON, and to which picture it belongs: records of the corner picker (points, pins, a quad)
 * and of card info (corrected boxes), from one JSON document or JSON Lines. No DOM.
 */
import { sidePoints } from './geometry.js';

/** @typedef {{x: number, y: number}} Point */
/** @typedef {'top' | 'right' | 'bottom' | 'left'} Edge */
/** @typedef {'TL' | 'TR' | 'BR' | 'BL'} Corner */
/**
 * Picks as they are saved. bend, arc: the guides of the picker, by edge and by corner
 * @typedef {{bend?: Record<string, number[][]>, arc?: Record<string, number[]>}} Guides
 * @typedef {{points: Record<string, number[][]>, pinned: Record<string, number[]>, guides?: Guides}} Picks
 */

const EDGES = /** @type {Edge[]} */ (['top', 'right', 'bottom', 'left']);
const CORNERS = /** @type {Corner[]} */ (['TL', 'TR', 'BR', 'BL']);

// ==========================================================================
// Section: reading — a file, and the picks of a record
// ==========================================================================

/** Bend guides of saved picks: `guides.bend`, and the older `samples` key. @param {any} data @param {string} e @returns {any[]} */
const savedBend = (data, e) => [...((data && data.guides && data.guides.bend && data.guides.bend[e]) || []),
  ...((data && data.samples && data.samples[e]) || [])];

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
// Section: belonging — the app and the picture of a record
// ==========================================================================

/** @typedef {'picker' | 'bleed' | 'lineart' | 'info'} App */
/**
 * The app that a record is for: settings name theirs (settings-record.js), card info has the boxes of a card or the answer which card it is, the picker points, pins or a quad. null: none.
 * @param {any} rec @returns {App | null}
 */
function appOf(rec) {
  if (!rec || typeof rec !== 'object') return null;
  if ((rec.app === 'bleed' || rec.app === 'lineart') && rec.settings && typeof rec.settings === 'object') return rec.app;
  if (rec.layout || rec.edited || rec.boxes || rec.card?.answer) return 'info';
  return recordPicks(rec) ? 'picker' : null;
}

/** @typedef {{app: App, record: any, match: 'sha256' | 'name' | 'none', file?: string}} Attached file: the name of the JSON file */

const LARGEST = 50e6; // bytes: a larger file is no JSON of the apps

/**
 * Read JSON files. @param {File[]} files
 * @returns {Promise<{records: any[], names: Map<any, string>, unusable: string[]}>} names: the file of each record;
 *   unusable: files that cannot be read or hold no annotation
 */
async function readRecords(files) {
  /** @type {any[]} */ const records = [];
  /** @type {Map<any, string>} */ const names = new Map();
  /** @type {string[]} */ const unusable = [];
  for (const file of files) {
    /** @type {any[]} */ let found = [];
    try { if (file.size <= LARGEST) found = parseCornerFile(await file.text()).filter(appOf); } catch { /* no JSON */ }
    if (!found.length) unusable.push(file.name);
    for (const record of found) { records.push(record); names.set(record, file.name); }
  }
  return { records, names, unusable };
}

/**
 * Why a record may not belong to a picture; empty if its hash fits.
 * @param {any} record @param {Attached['match'] | string} match @param {{name: string, width: number, height: number}} image @returns {string[]}
 */
function doubts(record, match, image) {
  /** @type {string[]} */ const out = [];
  const name = [record.name, record.path, record.file].find((n) => typeof n === 'string' && n) || '';
  if (match !== 'sha256') {
    if (record.sha256) out.push(`It was made for a different picture${name ? ` (${name})` : ''}: the content of ${image.name} does not match its hash.`);
    else if (match === 'name') out.push('It holds no image hash, so it was matched by file name only.');
    else out.push(`It holds no image hash${name ? ` and names ${name}` : ''}, so it cannot be checked that it belongs to ${image.name}.`);
  }
  if (Array.isArray(record.size) && (record.size[0] !== image.width || record.size[1] !== image.height)) {
    out.push(`Its image was ${record.size[0]} × ${record.size[1]} px, this one is ${image.width} × ${image.height} px: the ${appOf(record) === 'info' ? 'boxes' : 'points'} may land in the wrong place.`);
  }
  return out;
}

/**
 * Which records belong to which pictures: same content hash, else the same file name if only one picture has it. A
 * record that fits neither goes to the picture only if there is just this one picture and this one record.
 * Several records may belong to one picture (several cards in a photo).
 * @param {any[]} records @param {{name: string, sha256: string}[]} pictures @param {Map<any, string>} [files] the file of each record
 * @returns {{attached: Map<string, Attached[]>, left: any[]}} attached: by the hash of the picture; left: usable records without a picture
 */
function attachRecords(records, pictures, files) {
  /** @type {Map<string, Attached[]>} */ const attached = new Map();
  const usable = records.map((record) => ({ record, app: appOf(record) })).filter((r) => r.app);
  /** @type {any[]} */ const left = [];
  for (const { record, app } of usable) {
    /** @type {Attached['match']} */ let match = 'sha256';
    let picture = pictures.find((p) => record.sha256 && p.sha256 === record.sha256);
    if (!picture) {
      const names = [record.name, record.path, record.file].map(baseName).filter(Boolean);
      const same = pictures.filter((p) => names.includes(baseName(p.name)));
      if (same.length === 1) { [picture] = same; match = 'name'; }
      else if (pictures.length === 1 && usable.length === 1) { [picture] = pictures; match = 'none'; }
    }
    if (!picture) { left.push(record); continue; }
    const file = files?.get(record);
    attached.set(picture.sha256, [...(attached.get(picture.sha256) || []), { app: /** @type {Attached['app']} */ (app), record, match, ...(file ? { file } : {}) }]);
  }
  return { attached, left };
}

/**
 * JSON for the library: a hash or a name that fits decides, among the new pictures and those that are there; what is left
 * is only tried with the new ones, so that JSON alone never goes to a picture that it does not fit.
 * @param {any[]} records @param {{name: string, sha256: string}[]} fresh @param {{name: string, sha256: string}[]} there @param {Map<any, string>} [files]
 */
function attachToLibrary(records, fresh, there, files) {
  const isNew = new Set(fresh.map((p) => p.sha256)), all = [...fresh, ...there.filter((p) => !isNew.has(p.sha256))];
  const sure = attachRecords(records, all.length === 1 ? [...all, { name: '', sha256: '' }] : all, files); // never the only one
  const rest = attachRecords(sure.left, fresh, files);
  for (const [id, list] of rest.attached) sure.attached.set(id, [...(sure.attached.get(id) || []), ...list]);
  return { attached: sure.attached, left: rest.left };
}

// ==========================================================================
// Section: cards — several cards in one photo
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

export {
  EDGES, CORNERS, savedBend, parseCornerFile, recordPicks, findRecord, appOf, readRecords, doubts, attachRecords, attachToLibrary, cardOf, quadIoU, overlappingCard,
};
