import assert from 'node:assert/strict';
import test from 'node:test';
import { createTcgdex, DAY, pageURL, pictureLanguage, pictureURL } from '../../src/web/lib/tcgdex.js';

const CARD = { serie: 'me', set: 'me01', number: '113', pictures: ['en', 'de'] };

/** A client with a clock, a storage in memory and answers from `answer(url)`. */
function client(answer, allowed = () => true) {
  const env = { time: 1e12, urls: [], most: 0, running: 0, kept: new Map() };
  const store = { get: async (k) => env.kept.get(k) || null, put: async (k, v) => { env.kept.set(k, v); }, clear: async () => { env.kept.clear(); } };
  const api = createTcgdex({ allowed, store, now: () => env.time, fetch: async (url) => {
    env.urls.push(url);
    env.most = Math.max(env.most, ++env.running);
    await new Promise((r) => { setTimeout(r, 2); });
    env.running--;
    const { status = 200, body = {}, headers = {} } = await answer(url);
    return new Response(status === 204 ? null : JSON.stringify(body), { status, headers });
  } });
  return { env, api };
}

test('pictures: the card\'s language, else English, else any; small for lists', () => {
  assert.equal(pictureURL(CARD, 'de', 'low'), 'https://assets.tcgdex.net/de/me/me01/113/low.webp');
  assert.equal(pictureURL(CARD, 'fr', 'high'), 'https://assets.tcgdex.net/en/me/me01/113/high.webp');
  assert.equal(pictureLanguage({ ...CARD, pictures: ['ja'] }, 'zh-cn'), 'ja');
  assert.equal(pictureURL({ ...CARD, pictures: [] }, 'en', 'low'), null);
  assert.equal(pictureLanguage({ ...CARD, pictures: ['es', 'en'] }, 'es-mx'), 'es');
});

test('the page of a card', () => {
  assert.equal(pageURL(CARD, { serie: 'Mega Evolution', set: 'Mega Evolution', card: "Acerola's Mischief" }),
    "https://tcgdex.net/database/me-mega-evolution/me01-mega-evolution/113-acerola's-mischief");
});

test('data: asked once a day, also when several places want it at once', async () => {
  const { env, api } = client(() => ({ body: { name: 'Lolas Schabernack' } }));
  const both = await Promise.all([api.card(CARD, 'de'), api.card(CARD, 'de')]);
  assert.deepEqual(both.map((d) => d.name), ['Lolas Schabernack', 'Lolas Schabernack']);
  env.time += DAY - 1;
  await api.card(CARD, 'de');
  assert.equal(env.urls.length, 1);
  env.time += 2;
  await api.card(CARD, 'de');
  assert.deepEqual(env.urls, Array(2).fill('https://api.tcgdex.net/v2/de/cards/me01-113'));
});

test('data: a card that is not there is remembered, and asked in English', async () => {
  const { env, api } = client((url) => (url.includes('/ja/') ? { status: 404 } : { body: { name: 'x' } }));
  assert.equal((await api.card(CARD, 'ja')).name, 'x');
  await api.card(CARD, 'ja');
  assert.equal(env.urls.length, 2);
});

test('data: without an answer the older one is used, and there is a pause that gets longer', async () => {
  let status = 200;
  const { env, api } = client(() => ({ status, body: { name: 'old' } }));
  await api.card(CARD, 'en');
  env.time += 2 * DAY;
  status = 503;
  assert.equal((await api.card(CARD, 'en')).name, 'old');
  assert.equal((await api.card(CARD, 'en')).name, 'old');
  assert.equal(env.urls.length, 2, 'not asked again during the pause');
  env.time += 5001;
  await api.card(CARD, 'en');
  assert.equal(env.urls.length, 3);
  env.time += 5001;
  await api.card(CARD, 'en');
  assert.equal(env.urls.length, 3, 'the second pause is longer');
  await assert.rejects(api.card({ ...CARD, number: '1' }, 'en'), /busy/);
});

test('data: the pause that the server asks for is kept', async () => {
  const { env, api } = client(() => ({ status: 429, headers: { 'retry-after': '60' } }));
  await assert.rejects(api.card(CARD, 'en'), /429/);
  env.time += 59000;
  await assert.rejects(api.card(CARD, 'en'), /busy/);
  assert.equal(env.urls.length, 1);
});

test('data: at most two requests at once', async () => {
  const { env, api } = client(() => ({ body: {} }));
  await Promise.all([...Array(7).keys()].map((i) => api.card({ ...CARD, number: String(i) }, 'en')));
  assert.equal(env.urls.length, 7);
  assert.equal(env.most, 2);
  assert.equal(env.running, 0);
});

test('nothing is asked without permission', async () => {
  const { env, api } = client(() => ({ body: {} }), () => false);
  assert.equal(await api.card(CARD, 'en'), null);
  assert.deepEqual(env.urls, []);
});
