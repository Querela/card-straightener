// @ts-check
/* Words that are likely as tags of cards, each with a colour and a sentence, for the suggestions of the library (plan 55).
 * Written for this app: nothing is copied from a site. Entry: name, colour (a name of TAG_COLORS), sentence, other names.
 */

/** @typedef {{name: string, color: string, text: string, keys: string[]}} Word keys: this name and the others, as `tagKey` makes them */

/** @type {[string, string, string, string[]?][]} */
const LIST = [
  // energy types, in the colours that they have on the cards
  ['Grass', 'green', 'Grass type: green cards, often plants and insects.'],
  ['Fire', 'red', 'Fire type: red and orange cards.'],
  ['Water', 'sky blue', 'Water type: blue cards, also most ice Pokémon.'],
  ['Lightning', 'yellow', 'Lightning type: yellow cards, electric Pokémon.', ['electric']],
  ['Psychic', 'violet', 'Psychic type: purple cards, also many ghosts.'],
  ['Fighting', 'brown', 'Fighting type: brown cards, also rock and ground Pokémon.'],
  ['Darkness', 'blue', 'Darkness type: dark cards.', ['dark']],
  ['Metal', 'teal', 'Metal type: silver-grey cards, steel Pokémon.', ['steel']],
  ['Fairy', 'pink', 'Fairy type: pink cards, printed from XY to Sun & Moon.'],
  ['Dragon', 'orange', 'Dragon type: golden cards.'],
  ['Colorless', 'brown', 'Colorless type: light grey cards that any Energy can power.', ['colourless', 'normal']],
  // kinds of cards
  ['Trainer', 'sky blue', 'Trainer card: an Item, Supporter, Stadium or Tool instead of a Pokémon.'],
  ['Supporter', 'orange', 'Supporter: a Trainer card that usually shows a person.'],
  ['Item', 'blue', 'Item: a Trainer card with an object.'],
  ['Stadium', 'green', 'Stadium: a Trainer card that shows a place.'],
  ['Tool', 'violet', 'Pokémon Tool: a Trainer card that is attached to a Pokémon.', ['pokemon-tool']],
  ['Energy', 'yellow', 'Energy card, basic or special.'],
  ['ex', 'sky blue', 'Pokémon ex: strong Pokémon that give up more prizes.', ['pokemon-ex']],
  ['GX', 'blue', 'Pokémon-GX of the Sun & Moon era.', ['pokemon-gx']],
  ['V', 'red', 'Pokémon V of the Sword & Shield era.', ['pokemon-v']],
  ['VMAX', 'magenta', 'Pokémon VMAX: Dynamax and Gigantamax forms of Sword & Shield.'],
  ['VSTAR', 'yellow', 'Pokémon VSTAR, from the later Sword & Shield sets.'],
  ['TAG TEAM', 'orange', 'TAG TEAM: two or three Pokémon on one GX card.'],
  ['Mega', 'magenta', 'Mega Evolution.', ['mega-evolution']],
  ['Radiant', 'lime', 'Radiant Pokémon: shiny, with a foil pattern over the card.'],
  ['starter', 'green', 'One of the first partner Pokémon of a region, or its evolution.', ['starter-pokemon']],
  ['legendary', 'yellow', 'A Legendary or Mythical Pokémon.', ['mythical']],
  // the look of a card
  ['full art', 'violet', 'The artwork covers the whole card.', ['fullart']],
  ['full art trainer', 'magenta', 'A Trainer card whose artwork covers the whole card.'],
  ['alternate art', 'magenta', 'Another artwork for a card that also exists with a usual one.', ['alt-art', 'alternative-art']],
  ['illustration rare', 'violet', 'Illustration rare: full artwork that shows the Pokémon in a scene.'],
  ['special illustration rare', 'magenta', 'Special illustration rare: elaborate full artwork, mostly of ex and Supporters.', ['sir']],
  ['secret rare', 'yellow', 'Its number is higher than the printed size of the set.'],
  ['rainbow', 'pink', 'Rainbow-coloured foil over the whole card.', ['rainbow-rare']],
  ['gold', 'yellow', 'Gold card: golden frame or artwork.', ['gold-card']],
  ['shiny', 'teal', 'The Pokémon is shown in its rare other colours.'],
  ['holo', 'sky blue', 'The artwork has a holographic foil.', ['holographic', 'foil']],
  ['reverse holo', 'blue', 'The foil is on the card around the artwork.', ['reverse']],
  ['textured', 'brown', 'The surface has fine lines that can be felt.', ['texture']],
  ['borderless', 'teal', 'The artwork reaches the edge of the card, without a border.'],
  ['yellow border', 'yellow', 'With the yellow border of older English cards.'],
  ['silver border', 'sky blue', 'With a silver or grey border.'],
  // the artwork
  ['landscape', 'green', 'The surroundings matter as much as the Pokémon.', ['scenery']],
  ['night', 'blue', 'A scene at night.'],
  ['ocean', 'sky blue', 'The sea, a beach or under water.', ['sea', 'beach', 'underwater']],
  ['forest', 'green', 'Trees and woods.', ['woods']],
  ['city', 'orange', 'Streets, houses or a room.', ['town']],
  ['sky', 'sky blue', 'Clouds, stars or flying.'],
  ['flowers', 'pink', 'Blossoms and plants play a part in it.', ['flower']],
  ['cute', 'pink', 'Simply cute.'],
  ['watercolour', 'teal', 'Painted in watercolours, or looks like it.', ['watercolor']],
  ['sketch', 'brown', 'Drawn with visible lines, as with a pencil.', ['pencil']],
  ['clay', 'orange', 'The Pokémon was made of clay and photographed.'],
  ['3D', 'teal', 'Drawn with the computer in three dimensions.', ['cg', 'cgi']],
  ['people', 'orange', 'A person is on the card together with the Pokémon.', ['person', 'character']],
  ['group', 'lime', 'Several Pokémon on one card.'],
  ['favourite art', 'red', 'Artwork that you like most.', ['favorite-art']],
  // where it is from
  ['promo', 'lime', 'Given out or sold outside of the normal boosters.', ['promotional']],
  ['stamped', 'red', 'With an additional stamp, such as the logo of a set or an event.', ['stamp']],
  ['1st edition', 'brown', 'With the 1st edition stamp of the first print run.', ['first-edition']],
  ['prerelease', 'orange', 'Handed out at an event before the set was released.'],
  ['Pokémon Center', 'red', 'From a Pokémon Center, often with its stamp.', ['pokemon-centre']],
  ['anniversary', 'yellow', 'For an anniversary of the trading card game.'],
  ['vintage', 'brown', 'From the early years of the trading card game.', ['wotc', 'old']],
  ['modern', 'teal', 'From the recent series.'],
  ['Japanese', 'red', 'A Japanese card.', ['japan', 'jp']],
  ['English', 'blue', 'An English card.', ['en']],
  ['German', 'yellow', 'A German card.', ['deutsch', 'de']],
  ['Chinese', 'orange', 'A Chinese card.'],
  ['Korean', 'violet', 'A Korean card.'],
  ['custom', 'magenta', 'Made by a fan, not an official card.', ['custom-card', 'fan-made']],
  ['proxy', 'brown', 'A print that stands in for the real card.'],
  // collecting, and work on the picture
  ['collection', 'teal', 'Part of your own collection.', ['my-collection']],
  ['wanted', 'magenta', 'Not in the collection yet.', ['wishlist', 'want', 'wish']],
  ['duplicate', 'brown', 'You have it more than once.', ['double', 'duplicates']],
  ['to trade', 'teal', 'To swap for another card.', ['trade']],
  ['to sell', 'green', 'For sale.', ['sell', 'for-sale']],
  ['gift', 'pink', 'To give away.', ['present']],
  ['graded', 'blue', 'In the case of a grading service.', ['slab', 'psa']],
  ['mint', 'teal', 'In perfect condition.', ['near-mint']],
  ['damaged', 'red', 'With scratches, whitening, dents or creases.', ['played', 'bent']],
  ['binder', 'violet', 'Kept in a binder.'],
  ['favourite', 'yellow', 'One that you like most.', ['favorite', 'favourites', 'favorites']],
  ['to print', 'blue', 'Still to be printed.', ['print']],
  ['printed', 'green', 'Printed already.'],
  ['print again', 'orange', 'The print did not turn out well yet.', ['reprint']],
  ['to draw', 'violet', 'To be drawn or coloured, with line art as a base.', ['colour-in']],
  ['glare', 'yellow', 'Light is reflected on the card in the photo.', ['reflection']],
  ['blurred', 'sky blue', 'The photo is not sharp.', ['blurry']],
  ['photograph again', 'red', 'The photo is not good enough; take a new one.', ['new-photo', 'rescan']],
  ['example', 'lime', 'To show how something is done, or to test with.', ['test']],
];

/** The same as `tagKey`, which needs this list. @param {string} name */
const keyOf = (name) => name.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/ /g, '-');

/** @type {Word[]} */
const WORDS = LIST.map(([name, color, text, more = []]) => ({ name, color, text, keys: [keyOf(name), ...more] }));
const byKey = new Map(WORDS.flatMap((w) => w.keys.map((k) => /** @type {const} */ ([k, w]))));

/** @param {string} key @returns {Word | undefined} */
const wordOf = (key) => byKey.get(key);

export { wordOf, WORDS };
