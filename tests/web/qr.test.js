// The QR code encoder (lib/qr.js). That its codes can really be read is checked in the browser: tests/e2e/e2e_home.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { capacity, encode, encodeQR, errorCorrection, formatBits } from '../../src/web/lib/qr.js';

test('qr: error correction bytes of the well-known example (HELLO WORLD, 1-M)', () => {
  const data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17];
  assert.deepEqual(errorCorrection(data, 10), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23]);
});

test('qr: format information as in the table of the standard', () => {
  assert.equal(formatBits('L', 0).toString(2).padStart(15, '0'), '111011111000100');
  assert.equal(formatBits('M', 0).toString(2).padStart(15, '0'), '101010000010010');
  assert.equal(formatBits('Q', 7).toString(2).padStart(15, '0'), '010101111101101');
  assert.equal(formatBits('H', 0).toString(2).padStart(15, '0'), '001011010001001');
});

test('qr: capacities of the standard (byte mode)', () => {
  const of = (/** @type {any} */ level) => Array.from({ length: 10 }, (_, i) => capacity(i + 1, level));
  assert.deepEqual(of('L'), [17, 32, 53, 78, 106, 134, 154, 192, 230, 271]);
  assert.deepEqual(of('M'), [14, 26, 42, 62, 84, 106, 122, 152, 180, 213]);
  assert.deepEqual(of('Q'), [11, 20, 32, 46, 60, 74, 86, 108, 130, 151]);
  assert.deepEqual(of('H'), [7, 14, 24, 34, 44, 58, 64, 84, 98, 119]);
});

test('qr: the strongest level that fits, then nothing', () => {
  const kind = (/** @type {number} */ n) => { const q = encodeQR('x'.repeat(n)); return q && `${q.version}${q.level}`; };
  assert.deepEqual([1, 44, 45, 119, 120, 151, 152, 213, 214, 271, 272].map(kind),
    ['1H', '5H', '6H', '10H', '9Q', '10Q', '8M', '10M', '9L', '10L', null]);
  assert.equal(encodeQR('ü'.repeat(60))?.level, 'Q'); // counted in bytes: 120
});

test('qr: size, finders, timing lines and the dark module', () => {
  for (const n of [5, 40, 60, 119]) {
    const q = encodeQR('a'.repeat(n));
    assert.ok(q);
    assert.equal(q.size, q.version * 4 + 17);
    assert.ok(q.modules.length === q.size && q.modules.every((r) => r.length === q.size));
    const row = (/** @type {number} */ y, /** @type {number} */ x) => q.modules[y].slice(x, x + 7).map(Number).join('');
    for (const [y, x] of [[0, 0], [0, q.size - 7], [q.size - 7, 0]]) {
      assert.deepEqual([0, 1, 2, 3, 4, 5, 6].map((i) => row(y + i, x)), ['1111111', '1000001', '1011101', '1011101', '1011101', '1000001', '1111111']);
    }
    for (let i = 8; i < q.size - 8; i++) assert.ok(q.modules[6][i] === (i % 2 === 0) && q.modules[i][6] === (i % 2 === 0));
    assert.equal(q.modules[q.size - 8][8], true);
  }
});

test('qr: both copies of the format information are the same and name the level and mask', () => {
  for (const level of /** @type {const} */ (['L', 'M', 'Q', 'H'])) {
    const q = encode('https://example.org/', level);
    assert.ok(q);
    const m = q.modules, n = q.size;
    const first = [0, 1, 2, 3, 4, 5, 7, 8].map((y) => m[y][8]).concat([7, 5, 4, 3, 2, 1, 0].map((x) => m[8][x]));
    const second = Array.from({ length: 15 }, (_, i) => (i < 8 ? m[8][n - 1 - i] : m[n - 15 + i][8]));
    assert.deepEqual(first, second);
    assert.equal(first.reduce((sum, on, i) => sum + (on ? 2 ** i : 0), 0), formatBits(level, q.mask));
  }
});
