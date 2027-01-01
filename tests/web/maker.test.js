// What made a picture (src/web/lib/maker.js), and whether straightening and print bleed still draw the same.
// If the pictures differ on purpose: raise the app's number in OUTPUT, then RENEW_OUTPUT=1 npm test
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { deflateSync, inflateSync } from 'node:zlib';

import { isActive } from '../../src/web/lib/bend.js';
import { addBleed } from '../../src/web/lib/bleed.js';
import { rectifyFilled } from '../../src/web/lib/fill.js';
import { cleanMaker, differences, maker, OUTPUT, setBuild, usedModels } from '../../src/web/lib/maker.js';
import { rectify } from '../../src/web/lib/warp.js';

globalThis.ImageData ??= /** @type {any} */ (class { // (w, h) or (data, w, h)
  constructor(/** @type {any[]} */ ...a) { const [h, w] = a.reverse(); Object.assign(this, { width: w, height: h, data: a[2] || new Uint8ClampedArray(w * h * 4) }); }
});
const FILE = new URL('../fixtures/output-fixtures.json', import.meta.url);
/** All values, as kept results have them: another default is no other picture. */
const KEPT = { bleed: '5px', method: 'auto', color_mode: 'along', inset: 0, band: null, corners: 'round', dpi: null, smear_radius: 2, inpaint_radius: 5 };
const TOLERANCE = 1; // of 255: rounding may differ between processors

/** A card with a yellow border, a frame and a pattern, on brown; only whole numbers. @param {number} w @param {number} h @param {number} edge px around the card @param {number} [shade] how much the border changes per row */
function drawn(w, h, edge, shade = 1) {
  const data = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const d = Math.min(x - edge, y - edge, w - 1 - edge - x, h - 1 - edge - y);
    data.set(d < 0 ? [120, 80, 50, 255] : d < 3 ? [240, 200 - shade * y, 60, 255] : d === 3 ? [30, 30, 30, 255] : [(x * 9) % 256, (y * 7) % 256, (x * y) % 256, 255], (y * w + x) * 4);
  }
  return { data, width: w, height: h };
}
const photo = drawn(60, 78, 8), scan = drawn(44, 61, 0);
const QUAD = [[9, 8], [52, 11], [50, 70], [7, 67]].map(([x, y]) => ({ x, y }));
const CUT = QUAD.map(({ x, y }) => ({ x: x + (x > 30 ? 9 : 8), y })); // the right side is up to 2 px outside the photo
const bend = /** @type {any} */ ({ size: [44, 61], profiles: [[-12, 12, 0], [0], [0], [0]] }); // the top bulges 3 px out
const plain = drawn(44, 61, 0, 0), bleed = (/** @type {any} */ o, card = scan) => () => addBleed(card, { ...KEPT, ...o }).image;
/** @type {Record<string, Record<string, () => any>>} */
const CASES = {
  picker: {
    plain: () => rectify(photo, QUAD, { width: 44 }),
    'margin and corners': () => rectify(photo, QUAD, { width: 44, margin: 3, transparent: true, radiusRatio: 0.08 }),
    bend: () => rectify(photo, QUAD, { width: 44, bend }),
    filled: () => rectifyFilled(photo, CUT, { width: 44, margin: 2, transparent: true }).image,
  },
  bleed: {
    ...Object.fromEntries(['auto', 'replicate', 'mirror', 'smear', 'inpaint'].map((method) => [method, bleed({ method })])),
    ...Object.fromEntries(['along', 'sides', 'uniform'].map((color_mode) => [`color ${color_mode}`, bleed({ method: 'color', color_mode })])),
    'auto, plain border': bleed({ method: 'auto' }, plain),
    'inset and band': bleed({ method: 'replicate', inset: 2, band: 3 }),
  },
};

test('output: the same settings give the same pictures as before, or the number of the app was raised', () => {
  assert.ok(isActive(bend));
  const pictures = Object.fromEntries(Object.entries(CASES).map(([app, cases]) => [app, Object.fromEntries(Object.entries(cases).map(([name, make]) => [name, make()]))]));
  if (process.env.RENEW_OUTPUT) {
    const list = Object.fromEntries(Object.entries(pictures).map(([app, cases]) => [app, { output: OUTPUT[app], pictures: Object.fromEntries(Object.entries(cases).map(([name, { width, height, data }]) => (
      [name, { width, height, data: deflateSync(Buffer.from(data)).toString('base64') }]))) }]));
    writeFileSync(FILE, `${JSON.stringify(list, null, 1)}\n`);
  }
  const before = JSON.parse(readFileSync(FILE, 'utf8'));
  for (const [app, cases] of Object.entries(pictures)) {
    assert.equal(before[app].output, OUTPUT[app], `The reference pictures of ${app} are from another output number: RENEW_OUTPUT=1 npm test`);
    assert.deepEqual(Object.keys(before[app].pictures), Object.keys(cases));
    for (const [name, now] of Object.entries(cases)) {
      const then = before[app].pictures[name], data = inflateSync(Buffer.from(then.data, 'base64'));
      const most = data.reduce((/** @type {number} */ m, v, i) => Math.max(m, Math.abs(v - now.data[i])), 0);
      assert.ok(now.width === then.width && now.height === then.height && most <= TOLERANCE,
        `${app}, ${name}: another picture than before (up to ${most} of 255). If that is on purpose, raise OUTPUT.${app} in src/web/lib/maker.js, then RENEW_OUTPUT=1 npm test`);
    }
  }
});

test('maker: the version and commit of this copy, if they are known', () => {
  assert.deepEqual(maker('bleed'), { output: 1 });
  setBuild({ version: '1.2.3', commit: '0123456789abcdef' });
  assert.deepEqual(maker('lineart', { where: 'browser', models: { edges: 'b81f' } }), { version: '1.2.3', commit: '0123456', output: 1, where: 'browser', models: { edges: 'b81f' } });
  assert.deepEqual(maker('info'), { version: '1.2.3', commit: '0123456' });
  setBuild(null);
});

test('usedModels: the hashes of the files that were used, in the browser of its own', () => {
  const used = { edges: [{ index: 0, sha256: 'a'.repeat(64) }], click: [{ index: 0, sha256: 'b'.repeat(64) }, { index: 1, sha256: null }] };
  assert.deepEqual(usedModels(used), { edges: 'a'.repeat(12), click: `${'b'.repeat(12)}+unknown` });
  assert.deepEqual(usedModels({ edges: used.edges }, [{ name: 'edges', files: [{ index: 0, sha256: 'c'.repeat(64) }] }]), { edges: 'c'.repeat(12) });
});

test('cleanMaker: wrong fields are dropped', () => {
  assert.equal(cleanMaker('x'), null);
  assert.deepEqual(cleanMaker({ version: 7, commit: 'abc', output: -1, where: 'moon', models: { edges: 'b81f', other: 'x', ocr: 5 }, more: 1 }), { commit: 'abc', models: { edges: 'b81f' } });
});

test('differences: only another output or other models, not another version', () => {
  const now = { version: '2.0.0', output: 2, models: { edges: 'a', ocr: 'b' } };
  assert.deepEqual(differences('lineart', { ...now, version: '1.0.0', commit: 'x', where: 'browser' }, now), []);
  assert.deepEqual(differences('lineart', { ...now, version: '1.0.0', output: 1 }, now), ['line art has changed since version 1.0.0']);
  assert.deepEqual(differences('bleed', { output: 1 }, { output: 2 }), ['print bleed has changed since then']);
  assert.deepEqual(differences('lineart', { ...now, version: '3.0.0', output: 3 }, now), ['it was made by a newer version of line art (3.0.0)']);
  assert.deepEqual(differences('lineart', { output: 2, models: { edges: 'z', subject: 's' } }, now), ['the model for edges is another one', 'the model for printed text was not used then', 'the model for the subject is missing here']);
  assert.deepEqual(differences('lineart', { output: 2, models: { edges: 'z', subject: 's' } }, now, false), ['the model for edges is another one']); // another picture may need others
  for (const unknown of [undefined, null, {}, { models: {} }, 'x']) assert.deepEqual(differences('lineart', unknown, { output: 2 }), []);
});
