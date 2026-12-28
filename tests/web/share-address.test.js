// The address in the QR code of the home screen (home/share-address.js)
import test from 'node:test';
import assert from 'node:assert/strict';
import { encode, encodeQR } from '../../src/web/lib/qr.js';
import { qrSVG, shareAddress } from '../../src/web/home/share-address.js';

const HOME = 'https://querela.github.io/card-straightener/';

test('share address: the folder of the page, as it is in the browser', () => {
  for (const [href, url] of [
    ['http://192.168.0.77:8765/', 'http://192.168.0.77:8765/'],
    ['https://cards.example.org/index.html?x=1#y', 'https://cards.example.org/'],
    ['https://example.org/tools/cards/', 'https://example.org/tools/cards/'],
    ['https://example.org/tools/cards/index.html', 'https://example.org/tools/cards/'],
    ['https://me:secret@example.org/a/', 'https://example.org/a/'],
    ['http://localhost.example.org/', 'http://localhost.example.org/'],
    ['http://my-pc:8765/', 'http://my-pc:8765/'],
  ]) assert.deepEqual(shareAddress(href, HOME), { url, note: '' }, href);
});

test('share address: the public address where only this computer can open the page', () => {
  for (const href of ['http://localhost:8765/', 'http://127.0.0.1:8765/index.html', 'http://127.1.2.3/', 'http://[::1]:80/', 'http://0.0.0.0:8765/', 'http://app.localhost/', 'file:///home/me/index.html']) {
    const got = shareAddress(href, HOME);
    assert.equal(got.url, HOME, href);
    assert.match(got.note, /public site/);
  }
});

test('share address: without a usable public address the current one, with a note', () => {
  for (const home of [null, undefined, '', 'cards.example.org', 'javascript:alert(1)']) {
    const got = shareAddress('http://127.0.0.1:8765/index.html', home);
    assert.equal(got.url, 'http://127.0.0.1:8765/');
    assert.match(got.note, /only works on this computer/);
  }
});

test('share address: the card covers little of the code, and only with strong error correction', () => {
  for (const [level, n] of /** @type {const} */ ([['H', 9], ['H', 44], ['H', 119], ['Q', 151]])) {
    const qr = encode('x'.repeat(n), level);
    assert.ok(qr);
    const svg = qrSVG(qr), dark = qr.modules.flat().filter(Boolean).length - 3 * 33; // a finder has 33 dark modules
    assert.match(svg, /#home-card/);
    const missing = dark - (svg.match(/h\.01/g) || []).length;
    assert.ok(missing > 0 && missing < 0.08 * qr.size ** 2, `${level}${n}: ${missing}`);
  }
  for (const n of [200, 260]) {
    const qr = encodeQR('x'.repeat(n));
    assert.ok(qr && !qrSVG(qr).includes('#home-card'));
  }
});
