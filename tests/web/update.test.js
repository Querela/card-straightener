// The text of the update toast (src/web/lib/update.js).
import test from 'node:test';
import assert from 'node:assert/strict';

import { updateText } from '../../src/web/lib/update.js';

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
