// Which card it is, on the card info page: the suggestion, the answer and the loupe (src/web/info/)
import test from 'node:test';
import assert from 'node:assert/strict';
import { answerText, cardJSON, cardName, cardNumber, chosenCard, derived, languageName, languagesOf, sameAnswer, suggested, usableAnswer } from '../../src/web/info/answer.js';
import { lens } from '../../src/web/info/compare.js';
import { appOf } from '../../src/web/lib/records.js';

const CARD = { id: 'me01-113', serie: 'me', set: 'me01', number: '113', total: 132, date: '2025-09-26', asian: false, names: { en: 'A Card', de: 'Eine Karte' }, english: 'A Card', set_names: { en: 'Mega' }, serie_names: { en: 'Mega' },
  category: 'Trainer', kind: null, stage: null, suffix: null, types: [], rarity: null, pictures: ['en'] };
const JAPANESE = { ...CARD, id: 'S8b-171', set: 'S8b', number: '171', total: 184, asian: true, names: { ja: 'アロマ草エネルギー' }, english: 'Aromatic Grass Energy' };
const which = (more = {}) => ({ matches: [{ card: CARD, score: 0.9, likeness: 0.9 }], printings: 1, drawn: [], similar: [], language: 'de', language_share: 1, number: '113/132',
  sure: { art: true, printing: true, language: true }, suggestion: 'official', reasons: [], ...more });
const RECORD = { era: 'sv', layout: null, border: null };

test('which card: names in the language of the card, else in English', () => {
  assert.equal(cardName(CARD, 'de'), 'Eine Karte');
  assert.equal(cardName(CARD, 'ko'), 'A Card');
  assert.equal(cardName(JAPANESE, 'ja'), 'アロマ草エネルギー');
  assert.equal(cardName(JAPANESE, 'zh-Hans'), 'Aromatic Grass Energy');
  assert.equal(cardNumber(CARD), '113/132');
  assert.equal(cardNumber({ ...CARD, number: 'TG08' }), 'TG08');
  assert.deepEqual(languagesOf({ ...CARD, names: { 'zh-cn': 'x', en: 'y' } }), ['Simplified Chinese', 'English']);
  assert.equal(languageName('zh-Hant'), 'Traditional Chinese');
});

test('which card: Korean follows from the Japanese printing, and says so', () => {
  const c = { ...JAPANESE, also: ['ko'] };
  assert.deepEqual(languagesOf(c), ['Japanese', 'Korean']);
  assert.ok(derived(c, 'ko') && !derived(c, 'ja') && !derived(CARD, 'ko') && !derived(c, null));
});

test('which card: what is preselected', () => {
  assert.equal(suggested(null, RECORD), null);
  assert.deepEqual(suggested(which(), RECORD), { kind: 'official', card: CARD });
  assert.deepEqual(suggested(which({ printings: 2, sure: { art: true, printing: false, language: true } }), RECORD), { kind: 'official', card: null }, 'the user has to say which one');
  assert.deepEqual(suggested(which({ suggestion: 'custom' }), RECORD), { kind: 'custom', card: null });
  assert.equal(suggested(which({ suggestion: 'custom' }), { era: null, layout: null, border: null }).kind, 'artwork');
  assert.equal(suggested(which({ suggestion: null }), RECORD), null);
});

test('which card: only a complete answer of a file or the storage is used', () => {
  const answer = { kind: 'official', card: chosenCard(CARD, 'de'), at: '2026-12-29' };
  assert.deepEqual(usableAnswer(JSON.parse(JSON.stringify({ ...answer, more: 1 }))), answer);
  assert.deepEqual(usableAnswer({ kind: 'custom', card: answer.card }), { kind: 'custom', at: '' });
  for (const bad of [null, 5, {}, { kind: 'official' }, { kind: 'official', card: { id: 5 } }, { kind: 'constructor' }]) assert.equal(usableAnswer(bad), null);
  assert.ok(sameAnswer(answer, { ...answer, at: 'later' }) && !sameAnswer(answer, { kind: 'custom', at: '' }) && !sameAnswer(answer, null));
  assert.equal(answerText(answer), 'Eine Karte, me01-113, German');
});

test('which card: the JSON tells what was recognised from what the user says, and card info opens it', () => {
  assert.equal(cardJSON(null, null), null);
  const open = cardJSON(which(), null);
  assert.equal(open.answer, null);
  assert.deepEqual(open.recognised.candidates, [{ id: 'me01-113', name: 'Eine Karte', likeness: 0.9 }]);
  assert.equal(appOf({ card: cardJSON(null, { kind: 'custom', at: '' }) }), 'info');
  assert.equal(appOf({ card: open }), null);
});

test('loupe: the point under the mouse is in the middle, whatever the size of the card', () => {
  for (const shown of [{ w: 400, h: 560 }, { w: 150, h: 210 }]) {
    const { size, position } = lens(0.25, 0.5, shown, 3, 190);
    assert.deepEqual(size, [shown.w * 3, shown.h * 3]);
    assert.equal(0.25 * size[0] + position[0], 95);
    assert.equal(0.5 * size[1] + position[1], 95);
  }
});
