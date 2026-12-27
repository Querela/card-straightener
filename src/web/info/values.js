// @ts-check
/* The model of the card info page: the record of a card (`CardInfo.record` in src/card_straightener/info.py) as
 * the entries that the page shows, and which of them are hidden. No DOM. Places are shares of the card.
 */

/** @typedef {[number, number, number, number]} Box x0, y0, x1, y1 as shares of the card */
/**
 * @typedef {object} Entry
 * @property {string} id also of the same thing on the next card, so that it stays hidden
 * @property {'card' | 'icons' | 'texts'} group
 * @property {string} label
 * @property {string | null} value null: unknown; '' for texts, which are located but not read
 * @property {number | null} similarity 0 to 1, null: not measured
 * @property {Box | null} box
 * @property {string} [color] of the border
 * @property {boolean} [around] it is what lies around the box (the border), not in it
 */

export const GROUPS = /** @type {const} */ ([
  { value: 'card', label: 'Card', title: 'The art window and the border', color: '--info-card' },
  { value: 'icons', label: 'Icons', title: 'Energy type, stage, rule mark, stamps', color: '--info-icons' },
  { value: 'texts', label: 'Texts', title: 'Where name, HP, attacks and the small print are', color: '--info-texts' },
]);
export const LABELS = [
  { value: 'auto', label: 'Auto', title: 'While the side panel is closed' },
  { value: 'on', label: 'On', title: 'Always, also beside the open side panel' },
  { value: 'off', label: 'Off', title: 'Only the name of the box under the mouse' },
];
export const LINE_WIDTH = { min: 0.5, max: 4, step: 0.25 }; // factor of the drawn lines, as in the picker's Layers tab
export const CLEAR = 0.7; // similarity from which a value counts as clear

const ERAS = /** @type {Record<string, string>} */ ({
  base: 'Base Set to Gym', neo: 'Neo', ecard: 'e-Card', 'ex-e': 'EX (first sets)', ex: 'EX', dp: 'Diamond & Pearl, Platinum', hgss: 'HeartGold & SoulSilver',
  bw: 'Black & White, XY', sm: 'Sun & Moon', swsh: 'Sword & Shield', sv: 'Scarlet & Violet, Mega Evolution',
});
const CATEGORIES = /** @type {Record<string, string>} */ ({ Pokemon: 'Pokémon', Sideways: 'Printed sideways' });
const ICONS = /** @type {Record<string, string>} */ ({
  type: 'Energy type', stage: 'Stage', rule: 'Rule mark', trainer: 'Trainer', leader: 'Gym leader', team: 'Team', badge: 'Badge', edition: 'Edition', delta: 'Species mark',
});
/** The texts from top to bottom. */
const TEXTS = /** @type {Record<string, string>} */ ({
  name: 'Name', hp: 'HP', evolves: 'Evolves from', 'previous stage': 'Previous stage', species: 'Species', attacks: 'Attacks', text: 'Text', rule: 'Rule', weakness: 'Weakness',
  resistance: 'Resistance', retreat: 'Retreat', lore: 'Pokédex text', illustrator: 'Illustrator', regulation: 'Regulation mark', set: 'Set', number: 'Number', note: 'Note', copyright: 'Copyright',
});

/** @param {string} s */
const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);

/**
 * Everything the page lists, in this order.
 * @param {any} record @param {number} ratio width by height of the picture @returns {Entry[]}
 */
export function entries(record, ratio) {
  const { layout, border, icons, stamps, fields } = record;
  const pokemon = !record.category || record.category === 'Pokemon';
  /** @type {Entry[]} */ const out = [
    { id: 'era', group: 'card', label: 'Era', value: record.era && (ERAS[record.era] || record.era), similarity: null, box: null },
    { id: 'category', group: 'card', label: 'Category', value: record.category && (CATEGORIES[record.category] || record.category), similarity: null, box: null },
    { id: 'layout', group: 'card', label: layout?.window ? 'Art window' : 'Layout', value: layout && (layout.window ? percent(layout.window) : capital(layout.kind)),
      similarity: layout && layout.similarity, box: layout?.window || null },
    { id: 'border', group: 'card', label: 'Border', value: border && capital(border.kind), similarity: border && border.similarity, color: border?.color, around: true,
      box: border ? [border.width, border.width * ratio, 1 - border.width, 1 - border.width * ratio] : null },
  ];
  for (const [kind, label] of Object.entries(ICONS)) {
    const icon = icons[kind];
    if (icon) out.push({ id: kind, group: 'icons', label, value: icon.name, similarity: icon.similarity, box: icon.box });
    // Every Pokémon has these two; where the place is known but the icon is not, the place is among the texts.
    else if (pokemon && (kind === 'type' || kind === 'stage')) out.push({ id: kind, group: 'icons', label, value: null, similarity: null, box: fields[kind] || null });
  }
  for (const s of stamps) out.push({ id: 'stamp', group: 'icons', label: 'Stamp', value: s.name, similarity: s.similarity, box: s.box });
  const at = (/** @type {string} */ n) => { const i = Object.keys(TEXTS).indexOf(n); return i < 0 ? 99 : i; };
  for (const name of Object.keys(fields).sort((a, b) => at(a) - at(b))) {
    if (name in ICONS && name !== 'rule') continue; // listed above
    out.push({ id: `text:${name}`, group: 'texts', label: TEXTS[name] || capital(name), value: '', similarity: null, box: fields[name] });
  }
  return out;
}

/** The size of a window. @param {Box} b */
const percent = (b) => `${Math.round(100 * (b[2] - b[0]))} × ${Math.round(100 * (b[3] - b[1]))} % of the card`;

/** What is looked for but is not on this card, for one line of text. @param {any} record */
export function notFound(record) {
  const names = ['rule', 'team', 'badge', 'trainer', 'leader', 'edition', 'delta'].filter((k) => !record.icons[k]).map((k) => ICONS[k].toLowerCase());
  return [...names, ...(record.stamps.length ? [] : ['stamp'])];
}

/** The text of a label beside the card; the size of the art window can be seen there. @param {Entry} e */
export const labelText = (e) => ({ name: e.label, value: e.id === 'layout' ? '' : e.value ?? 'unknown' });

/** @param {Entry[]} list @param {string} group ids of the entries with a box, each once */
export const withBox = (list, group) => [...new Set(list.filter((e) => e.group === group && e.box).map((e) => e.id))];

/** Whether the boxes of a group show: all, some or none of them. @param {Entry[]} list @param {string} group @param {Set<string>} hidden @returns {'all' | 'some' | 'none'} */
export function shownOf(list, group, hidden) {
  const ids = withBox(list, group), off = ids.filter((id) => hidden.has(id)).length;
  return !off ? 'all' : off === ids.length ? 'none' : 'some';
}

/** The eye of a group: with some of its boxes hidden it shows all of them. @param {Entry[]} list @param {string} group @param {Set<string>} hidden @returns {Set<string>} */
export function toggleGroup(list, group, hidden) {
  const next = new Set(hidden), hide = shownOf(list, group, hidden) === 'all';
  for (const id of withBox(list, group)) if (hide) next.add(id); else next.delete(id);
  return next;
}

/** @param {Set<string>} hidden @param {string} id @returns {Set<string>} */
export function toggleOne(hidden, id) {
  const next = new Set(hidden);
  if (!next.delete(id)) next.add(id);
  return next;
}
