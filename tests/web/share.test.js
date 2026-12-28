// The pages' side of the share target (src/web/lib/share.js): the inbox that public/share-target-sw.js fills, the
// address, and the kinds of files. What the pages do with them: tests/e2e/e2e_library.py.
import test from 'node:test';
import assert from 'node:assert/strict';

import { forgetShare, isImageFile, isJSONFile, sharedFiles, sharedHere } from '../../src/web/lib/share.js';

/** A minimal CacheStorage: one cache per name, entries keyed by URL in insertion order. */
function fakeCaches() {
  /** @type {Map<string, Map<string, Response>>} */
  const stores = new Map();
  const api = {
    stores,
    async open(name) {
      if (!stores.has(name)) stores.set(name, new Map());
      const m = stores.get(name);
      return {
        async keys() { return [...m.keys()].map((u) => new Request(u)); },
        async match(k) { const r = m.get(typeof k === 'string' ? k : k.url); return r && r.clone(); },
        async delete(k) { return m.delete(typeof k === 'string' ? k : k.url); },
        async put(k, r) { m.set(typeof k === 'string' ? k : k.url, r); },
      };
    },
  };
  return api;
}

/** Store files as the service worker does. @param {ReturnType<typeof fakeCaches>} c @param {{name: string, type: string, body: string}[]} files @param {number[]} [order] */
async function share(c, files, order = files.map((_, i) => i)) {
  const cache = await c.open('cs-share-target');
  for (const i of order) {
    const f = files[i];
    await cache.put(`https://example.org/app/share-target/inbox/${i}`, new Response(f.body, {
      headers: { 'content-type': f.type || 'application/octet-stream', 'x-file-name': encodeURIComponent(f.name) },
    }));
  }
}

test('sharedFiles: in shared order, names and types kept; the inbox is emptied only when they are taken', async () => {
  const c = fakeCaches(), cachesApi = /** @type {any} */ (c);
  await share(c, [
    { name: 'IMG 1.jpg', type: 'image/jpeg', body: 'one' },
    { name: 'b.png', type: 'image/png', body: 'two' },
    { name: '', type: '', body: 'three' },
  ], [2, 0, 1]);
  assert.equal((await sharedFiles({ cachesApi })).length, 3);
  const files = await sharedFiles({ take: true, cachesApi });
  assert.deepEqual(files.map((f) => f.name), ['IMG 1.jpg', 'b.png', 'shared image']);
  assert.deepEqual(files.map((f) => f.type), ['image/jpeg', 'image/png', '']);
  assert.equal(await files[1].text(), 'two');
  assert.deepEqual(await sharedFiles({ cachesApi }), []);
});

test('sharedFiles: no Cache Storage (not a secure context) gives nothing', async () => {
  assert.deepEqual(await sharedFiles({ cachesApi: /** @type {any} */ (null) }), []);
});

test('sharedHere, forgetShare: the address says it, and keeps everything else', () => {
  assert.deepEqual(['?x=1', '?share-target', '?share-target=error'].map((search) => sharedHere({ search })), [null, 'files', 'error']);
  /** @type {string[]} */ const urls = [];
  const history = /** @type {any} */ ({ replaceState: (/** @type {any} */ _s, /** @type {any} */ _t, /** @type {string} */ url) => urls.push(url) });
  for (const search of ['?share-target&keep=1', '?share-target']) forgetShare(/** @type {any} */ ({ search, pathname: '/app/', hash: '#h' }), history);
  assert.deepEqual(urls, ['/app/?keep=1#h', '/app/#h']);
});

test('kinds of files: by type or name, as the share sheet may not give the right type', () => {
  const kind = (/** @type {string} */ name, type = '') => { const f = new File([], name, { type }); return isImageFile(f) ? 'image' : isJSONFile(f) ? 'json' : 'other'; };
  assert.deepEqual([kind('a', 'image/png'), kind('a.JPG'), kind('a.json'), kind('a.jsonl', 'text/plain'), kind('a', 'application/json'), kind('a.txt', 'text/plain')],
    ['image', 'image', 'json', 'json', 'json', 'other']);
});
