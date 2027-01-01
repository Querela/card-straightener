// @ts-check
/* The model of the card info page: the record of a card (`CardInfo.record` in src/card_straightener/info.py) as
 * the entries that the page shows, and which of them are hidden. No DOM. Places are shares of the card.
 */

/** @typedef {[number, number, number, number]} Box x0, y0, x1, y1 as shares of the card */
/**
 * @typedef {object} Entry
 * @property {string} id also of the same thing on the next card, so that it stays hidden
 * @property {string} key of this entry alone: the id, but `stamp:2` for the second stamp
 * @property {'card' | 'structure' | 'icons' | 'texts'} group
 * @property {string} label
 * @property {string | null} value null: unknown; '' for texts, which are located but not read
 * @property {number | null} similarity 0 to 1, null: not measured
 * @property {Box | null} box
 * @property {string} [color] of the border
 * @property {boolean} [edited] corrected by hand (edits.js), with
 * @property {boolean} [removed] box is null, as nothing is printed there
 * @property {Box | null} [original] the recognised box, null: added by hand
 * @property {boolean} [around] it is what lies around the box (the border), not in it
 */

export const GROUPS = /** @type {const} */ ([
  { value: 'card', label: 'Card', title: 'The art window and the border', color: '--info-card' },
  { value: 'structure', label: 'Structure', title: 'Parts of the frame: the title bar of Trainer and Energy cards, the kind beside the name, the rule box', color: '--info-structure' },
  { value: 'icons', label: 'Icons', title: 'Energy type, stage, rarity, stamps', color: '--info-icons' },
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
export const ICONS = /** @type {Record<string, string>} */ ({
  bar: 'Title bar', kind: 'Kind', rule: 'Rule mark', type: 'Energy type', stage: 'Stage', trainer: 'Trainer', leader: 'Gym leader', team: 'Team', badge: 'Badge', edition: 'Edition', delta: 'Species mark', rarity: 'Rarity',
});
/** Of the icons and texts: what is a part of the frame. */
const STRUCTURE = new Set(['bar', 'kind', 'rule']);
/** @param {string} name of an icon or a text @param {'icons' | 'texts'} other @returns {'structure' | 'icons' | 'texts'} */
export const groupOf = (name, other) => (STRUCTURE.has(name) ? 'structure' : other);
/** The texts from top to bottom. */
export const PLACES = /** @type {Record<string, string>} */ ({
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
  /** @type {(Omit<Entry, 'key'> & {key?: string})[]} */ const out = [
    { id: 'era', group: 'card', label: 'Era', value: record.era && (ERAS[record.era] || record.era), similarity: null, box: null },
    { id: 'category', group: 'card', label: 'Category', value: record.category && (CATEGORIES[record.category] || record.category), similarity: null, box: null },
    { id: 'layout', group: 'card', label: layout?.window ? 'Art window' : 'Layout', value: layout && (layout.window ? percent(layout.window) : capital(layout.kind)),
      similarity: layout && layout.similarity, box: layout?.window || null },
    { id: 'border', group: 'card', label: 'Border', value: border && border.kind && capital(border.kind), similarity: border && border.similarity, color: border?.color || undefined, around: true,
      box: border ? borderBox(border.width, ratio) : null },
  ];
  for (const [kind, label] of Object.entries(ICONS)) {
    const icon = icons[kind];
    if (icon) out.push({ id: kind, group: groupOf(kind, 'icons'), label, value: icon.name, similarity: icon.similarity, box: icon.box });
    // Every Pokémon has these two; where the place is known but the icon is not, the place is among the texts.
    else if ((pokemon && (kind === 'type' || kind === 'stage')) || (kind === 'rarity' && fields.rarity)) out.push({ id: kind, group: 'icons', label, value: null, similarity: null, box: fields[kind] || null });
  }
  for (const [i, s] of stamps.entries()) out.push({ id: 'stamp', key: s.key || (i ? `stamp:${i + 1}` : 'stamp'), group: 'icons', label: 'Stamp', value: s.name, similarity: s.similarity, box: s.box });
  const at = (/** @type {string} */ n) => { const i = Object.keys(PLACES).indexOf(n); return i < 0 ? 99 : i; };
  for (const name of Object.keys(fields).sort((a, b) => at(a) - at(b))) {
    if (name in ICONS && name !== 'rule') continue; // listed above
    out.push({ id: `text:${name}`, group: groupOf(name, 'texts'), label: PLACES[name] || capital(name), value: '', similarity: null, box: fields[name] });
  }
  return out.map((e) => ({ ...e, key: e.key || e.id }));
}

/** The inside of a border. @param {number} width share of the card's width @param {number} ratio @returns {Box} */
export const borderBox = (width, ratio) => [width, width * ratio, 1 - width, 1 - width * ratio];

/** The size of a window. @param {Box} b */
const percent = (b) => `${Math.round(100 * (b[2] - b[0]))} × ${Math.round(100 * (b[3] - b[1]))} % of the card`;

/** What is looked for but is not on this card, for one line of text. @param {any} record @param {string} group @returns {string[]} */
export function notFound(record, group) {
  if (group === 'structure') {
    const kinds = ['Trainer', 'Energy'].includes(record.category) ? ['bar', 'rule'] : ['rule']; // only those have a bar
    return kinds.filter((k) => !record.icons[k] && !record.fields[k]).map((k) => ICONS[k].toLowerCase());
  }
  if (group !== 'icons') return [];
  const names = ['team', 'badge', 'trainer', 'leader', 'edition', 'delta', 'rarity'].filter((k) => !record.icons[k] && !(k === 'rarity' && record.fields.rarity)).map((k) => ICONS[k].toLowerCase());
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
