// When the update toast comes, and its text (src/web/lib/update.js).
import test from 'node:test';
import assert from 'node:assert/strict';

import { updateText, whatWaits } from '../../src/web/lib/update.js';

const here = { version: '0.4.2', commit: 'a'.repeat(40) };

test('the toast names the new version', () => {
  assert.equal(updateText({ version: '0.5.0', commit: 'b'.repeat(40) }, here), 'A new version is available: v0.5.0.');
  assert.equal(updateText({ version: '0.5.0' }, null), 'A new version is available: v0.5.0.');
});

test('with the same version number the commit tells them apart', () => {
  assert.equal(updateText({ version: '0.4.2', commit: 'b'.repeat(40) }, here), 'A new version is available: v0.4.2 (bbbbbbb).');
});

test('no version without the information, or when it describes the running build', () => {
  for (const next of [null, {}, { version: null }, here, { version: '0.4.2' }]) assert.equal(updateText(next, here), 'A new version is available.');
});

test('only a newer build is offered; the same one again is taken silently, an older one ignored', () => {
  const [old, now, next, last] = ['2026-01-01T00', '2026-01-02T00', '2026-01-03T00', '2026-01-04T00'].map((date) => ({ version: '1', date }));
  assert.deepEqual(whatWaits(now, [now, next]), { action: 'offer', next });
  assert.deepEqual(whatWaits(now, [last, now, next]), { action: 'offer', next: last });
  assert.equal(whatWaits(now, [now]).action, 'take');
  assert.equal(whatWaits(now, [now, now]).action, 'take');
  assert.equal(whatWaits(now, [old, now]).action, 'ignore');
  for (const [here, installed] of [[null, [now]], [now, []], [{ version: '1' }, [now]]]) assert.deepEqual(whatWaits(here, installed), { action: 'offer', next: null });
});
