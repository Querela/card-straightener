// Where the picture of a known card comes from (src/web/lib/card-pictures.js)
import assert from 'node:assert/strict';
import test from 'node:test';
import { cardPicture, malieURL, pictureOfAny } from '../../src/web/lib/card-pictures.js';

const CARD = { id: 'sv10-12', serie: 'sv', set: 'sv10', number: '012', names: { en: 'A Card' }, pictures: [] };
const BOTH = { tcgdex: true, malie: true };

test('malie.io: only for gaps, and only if both are allowed', () => {
  assert.equal(cardPicture(CARD, 'de', BOTH)?.from, 'malie.io');
  assert.equal(cardPicture(CARD, 'de', { tcgdex: true, malie: false }), null);
  assert.equal(cardPicture(CARD, 'de', { tcgdex: false, malie: true }), null);
  assert.equal(cardPicture({ ...CARD, pictures: ['fr'] }, 'de', BOTH)?.from, 'TCGdex');
});

test('malie.io: the address follows from set and number', () => {
  const file = (set, number = '7', serie = set.startsWith('sv') ? 'sv' : 'me') => malieURL({ ...CARD, serie, set, number })?.split('/en/')[1] ?? null;
  assert.equal(malieURL(CARD), 'https://cdn.malie.io/file/malie-io/tcgl/cards/jpg/en/sv10/sv10_en_012_std.jpg');
  assert.deepEqual([file('sv03.5'), file('me02.5', '180'), file('30th'), file('svp'), file('mee'), file('sv10.5b')],
    ['sv3-5/sv3-5_en_007_std.jpg', 'me2-5/me2-5_en_180_std.jpg', 'me5-5/me5-5_en_007_std.jpg', 'svbsp/svbsp_en_007_std.jpg', 'mee/mee_en_007_std.jpg', 'zsv10-5/zsv10-5_en_007_std.jpg']);
  assert.deepEqual([file('30th', 'B'), file('30th-c'), malieURL({ ...CARD, serie: 'swsh', set: 'swsh1' }), malieURL({ ...CARD, serie: 'SV', set: 'SV10', names: { ja: 'x' } })], [null, null, null, null]);
});

test('a card without a picture is shown by another printing', () => {
  const chinese = { ...CARD, id: 'CSV7C-1', serie: 'SV', set: 'CSV7C', names: { 'zh-cn': 'x' } }, german = { ...CARD, id: 'sv10-13', pictures: ['de'] };
  assert.equal(pictureOfAny(chinese, [chinese, german], 'zh-cn', BOTH)?.card.id, 'sv10-13');
  assert.equal(pictureOfAny(chinese, [chinese], 'zh-cn', BOTH), null);
});
