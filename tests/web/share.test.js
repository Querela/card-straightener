// The picker's side of the share target (src/web/picker/share.js): taking the shared files out of the
// cache that public/share-target-sw.js fills, and what the start-up does with them.
import test from 'node:test';
import assert from 'node:assert/strict';

import { openShared, takeSharedFiles } from '../../src/web/picker/share.js';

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

const isImageFile = (/** @type {File} */ f) => f.type.startsWith('image/');

/** Location and history stubs for a page opened at `search`. */
function page(search, hash = '') {
  const location = { search, pathname: '/app/', hash };
  const urls = [];
  const history = { replaceState: (_s, _t, url) => urls.push(url) };
  return { location, history, urls };
}

test('takeSharedFiles: files in shared order, names and types kept, the inbox emptied', async () => {
  const c = fakeCaches();
  await share(c, [
    { name: 'IMG 1.jpg', type: 'image/jpeg', body: 'one' },
    { name: 'b.png', type: 'image/png', body: 'two' },
    { name: '', type: '', body: 'three' },
  ], [2, 0, 1]);
  const files = await takeSharedFiles(/** @type {any} */ (c));
  assert.deepEqual(files.map((f) => f.name), ['IMG 1.jpg', 'b.png', 'shared image']);
  assert.deepEqual(files.map((f) => f.type), ['image/jpeg', 'image/png', '']);
  assert.equal(await files[1].text(), 'two');
  assert.equal(c.stores.get('cs-share-target').size, 0);
  assert.deepEqual(await takeSharedFiles(/** @type {any} */ (c)), []);
});

test('takeSharedFiles: no Cache Storage (not a secure context) gives nothing', async () => {
  assert.deepEqual(await takeSharedFiles(/** @type {any} */ (null)), []);
});

test('openShared: not opened by a share does nothing and keeps the URL', async () => {
  const p = page('?x=1');
  const opened = [];
  const r = await openShared({ ...p, cachesApi: /** @type {any} */ (fakeCaches()), openFile: (f) => { opened.push(f); }, isImageFile, toast: () => assert.fail('no toast') });
  assert.equal(r, 'none');
  assert.deepEqual(p.urls, []);
  assert.equal(opened.length, 0);
});

test('openShared: opens the first image, says how many were shared, cleans the URL', async () => {
  const c = fakeCaches();
  await share(c, [
    { name: 'notes.txt', type: 'text/plain', body: 'x' },
    { name: 'a.jpg', type: 'image/jpeg', body: 'a' },
    { name: 'b.jpg', type: 'image/jpeg', body: 'b' },
  ]);
  const p = page('?share-target&keep=1', '#h');
  const opened = [];
  const toasts = [];
  const r = await openShared({ ...p, cachesApi: /** @type {any} */ (c), openFile: (f) => { opened.push(f.name); }, isImageFile, toast: (m, k) => toasts.push([m, k]) });
  assert.equal(r, 'opened');
  assert.deepEqual(p.urls, ['/app/?keep=1#h']);
  assert.deepEqual(opened, ['a.jpg']);
  assert.equal(toasts.length, 1);
  assert.match(toasts[0][0], /2 pictures were shared; opened the first \(a\.jpg\)/);
});

test('openShared: a single image opens without a toast', async () => {
  const c = fakeCaches();
  await share(c, [{ name: 'a.jpg', type: 'image/jpeg', body: 'a' }]);
  const p = page('?share-target');
  const opened = [];
  const r = await openShared({ ...p, cachesApi: /** @type {any} */ (c), openFile: (f) => { opened.push(f.name); }, isImageFile, toast: () => assert.fail('no toast') });
  assert.equal(r, 'opened');
  assert.deepEqual(p.urls, ['/app/']);
  assert.deepEqual(opened, ['a.jpg']);
});

test('openShared: an empty inbox (the address opened again) does nothing', async () => {
  const p = page('?share-target');
  const r = await openShared({ ...p, cachesApi: /** @type {any} */ (fakeCaches()), openFile: () => assert.fail('nothing to open'), isImageFile, toast: () => assert.fail('no toast') });
  assert.equal(r, 'empty');
  assert.deepEqual(p.urls, ['/app/']);
});

test('openShared: no image in the share, and a failed receive, are reported', async () => {
  const c = fakeCaches();
  await share(c, [{ name: 'notes.txt', type: 'text/plain', body: 'x' }]);
  const toasts = [];
  const toast = (m, k) => toasts.push(k);
  assert.equal(await openShared({ ...page('?share-target'), cachesApi: /** @type {any} */ (c), openFile: () => assert.fail(), isImageFile, toast }), 'no-image');
  assert.equal(await openShared({ ...page('?share-target=error'), cachesApi: /** @type {any} */ (c), openFile: () => assert.fail(), isImageFile, toast }), 'error');
  const broken = { open: async () => { throw new Error('refused'); } };
  assert.equal(await openShared({ ...page('?share-target'), cachesApi: /** @type {any} */ (broken), openFile: () => assert.fail(), isImageFile, toast }), 'error');
  assert.deepEqual(toasts, ['error', 'error', 'error']);
});
