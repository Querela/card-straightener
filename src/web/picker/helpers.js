// @ts-check
/* Helpers for placing edge points, e.g. on a side that another card hides: where a side is expected, the angles
 * at its corners, how far it is from parallel. Pure calculations; the state is in picker.js, the drawing in viewer.js.
 * Everything is taken in the photo as it is: exact for a card that is only turned, approximate for a tilted one.
 */
import { dist, intersect, signedDistance } from '../lib/geometry.js';

/** @typedef {import('../lib/geometry.js').Point} Point */
/** @typedef {import('../lib/geometry.js').Line} Line */
/** @typedef {import('./picker.js').Edge} Edge */
/** @typedef {Record<Edge, {line: Line | null, points: Point[]}>} Sides  each side's fitted line (null below 2 points) and its edge points */

const OPPOSITE = /** @type {Record<Edge, Edge>} */ ({ top: 'bottom', right: 'left', bottom: 'top', left: 'right' });
/** The sides at both ends, in the direction in which a side runs (TL→TR, TR→BR, BR→BL, BL→TL). */
const NEIGHBOURS = /** @type {Record<Edge, [Edge, Edge]>} */ ({ top: ['left', 'right'], right: ['top', 'bottom'], bottom: ['right', 'left'], left: ['bottom', 'top'] });
/** Width : height of a real card, 63 × 88 mm. */
const CARD_RATIO = 63 / 88;
const DEG = 180 / Math.PI;

/** The line through p that is parallel to l. @param {Line} l @param {Point} p @returns {Line} */
const parallelAt = (l, p) => [l[0], l[1], -(l[0] * p.x + l[1] * p.y)];
/** @param {Point[]} pts @returns {Point} */
const mean = (pts) => ({ x: pts.reduce((t, p) => t + p.x, 0) / pts.length, y: pts.reduce((t, p) => t + p.y, 0) / pts.length });
/** Angle between two lines, 0 to 90 degrees. @param {Line} a @param {Line} b */
const angleBetween = (a, b) => Math.acos(Math.min(1, Math.abs(a[0] * b[0] + a[1] * b[1]))) * DEG;

/**
 * Where a side should be, from the other three and the size of a real card: parallel to the opposite side.
 *
 * Flow: the length of the opposite side → the distance → which way → the line and its corners.
 * @param {Sides} sides @param {Edge} edge
 * @returns {{line: Line, ends: [Point, Point], diverge: number} | null} ends: its corners, in the direction of the
 *   side; diverge: angle between the neighbours in degrees, 0 for a card that is not tilted; null: a side is missing
 */
function expectedSide(sides, edge) {
  const [e1, e2] = NEIGHBOURS[edge], opp = sides[OPPOSITE[edge]].line, n1 = sides[e1].line, n2 = sides[e2].line;
  if (!opp || !n1 || !n2) return null;

  // 1. the opposite side ends at the neighbours
  const a = intersect(opp, n1), b = intersect(opp, n2);
  if (!a || !b) return null;

  // 2. left and right are a card width apart, top and bottom a card height
  const away = dist(a, b) * (edge === 'left' || edge === 'right' ? CARD_RATIO : 1 / CARD_RATIO);

  // 3. to where the points of the neighbours are, so it also works for a card that lies sideways or upside down
  const way = signedDistance(opp, mean([mean(sides[e1].points), mean(sides[e2].points)])) < 0 ? -1 : 1;
  const line = /** @type {Line} */ ([opp[0], opp[1], opp[2] - way * away]);

  // 4. its corners
  const p = intersect(line, n1), q = intersect(line, n2);
  return p && q ? { line, ends: [p, q], diverge: angleBetween(n1, n2) } : null;
}

/**
 * The angles at the corners of a side, where the neighbour has a line.
 * @param {Sides} sides @param {Edge} edge
 * @returns {{at: Point, own: Point, other: Point, angle: number}[]} own, other: a point on each side of the angle; angle: degrees
 */
function sideAngles(sides, edge) {
  const { line, points } = sides[edge];
  /** @type {ReturnType<typeof sideAngles>} */
  const out = [];
  if (!line) return out;
  for (const n of NEIGHBOURS[edge]) {
    const l = sides[n].line, at = l && intersect(line, l);
    if (!at) continue;
    const own = mean(points), other = mean(sides[n].points);
    const u = { x: own.x - at.x, y: own.y - at.y }, v = { x: other.x - at.x, y: other.y - at.y };
    const size = Math.hypot(u.x, u.y) * Math.hypot(v.x, v.y);
    if (size > 0) out.push({ at, own, other, angle: Math.acos(Math.max(-1, Math.min(1, (u.x * v.x + u.y * v.y) / size))) * DEG });
  }
  return out;
}

/**
 * The parallels to the opposite side through the points of a side, and how far the side turns away from them.
 * @param {Sides} sides @param {Edge} edge
 * @returns {{to: Edge, lines: Line[], turn: number | null, gap: number, wider: Edge | null} | null} turn: degrees (null with
 *   one point); gap: by how many px the card is wider at one end than at the other; wider: at which neighbour
 */
function sideParallels(sides, edge) {
  const { line, points } = sides[edge], opp = sides[OPPOSITE[edge]].line;
  if (!opp || !points.length) return null;
  const lines = points.map((p) => parallelAt(opp, p));
  if (!line) return { to: OPPOSITE[edge], lines, turn: null, gap: 0, wider: null };
  // over the whole side if both corners are known, else between its outer points
  const [e1, e2] = NEIGHBOURS[edge], n1 = sides[e1].line, n2 = sides[e2].line;
  const d1 = Math.abs(signedDistance(opp, (n1 && n2 && intersect(line, n1)) || points[0]));
  const d2 = Math.abs(signedDistance(opp, (n1 && n2 && intersect(line, n2)) || points[points.length - 1]));
  return { to: OPPOSITE[edge], lines, turn: angleBetween(line, opp), gap: Math.abs(d1 - d2), wider: n1 && n2 ? (d1 > d2 ? e1 : e2) : null };
}

/**
 * The one line that a point of a side snaps to. Only one at a time, so that a point never jumps between two that
 * are close together: the first point of a side goes to the expected side, further ones to the parallel to the
 * opposite side through those that are there.
 * @param {Sides} sides without the point itself @param {Edge} edge @param {{expected: boolean, parallels: boolean}} on
 * @returns {{line: Line, name: string} | null}
 */
function snapLine(sides, edge, on) {
  const { points } = sides[edge], opp = sides[OPPOSITE[edge]].line;
  if (points.length) return on.parallels && opp ? { line: parallelAt(opp, mean(points)), name: `parallel to ${OPPOSITE[edge]}` } : null;
  const side = on.expected && expectedSide(sides, edge);
  return side ? { line: side.line, name: 'expected side' } : null;
}

/** The nearest place on a line, if it is within reach. @param {Line} line @param {Point} p @param {number} reach @returns {Point | null} */
function pulled(line, p, reach) {
  const d = signedDistance(line, p);
  return Math.abs(d) <= reach ? { x: p.x - d * line[0], y: p.y - d * line[1] } : null;
}

export { CARD_RATIO, expectedSide, sideAngles, sideParallels, snapLine, pulled };
