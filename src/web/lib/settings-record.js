// @ts-check
/* The settings of print bleed and line art as they are saved (docs/library.md): as a JSON file, and with a result in the
 * library. Which settings there are, and which values are valid, is said by the settings.js of the app. No DOM.
 */
import { differences } from './maker.js';

/** @typedef {import('./maker.js').Maker} Maker */
/** @typedef {{app: 'bleed' | 'lineart', maker: Maker, name: string, sha256: string, size: [number, number], created: string, settings: Record<string, any>, view?: Record<string, any>}} SettingsRecord
 *   view: what the page showed (line art: ../lineart/analysis/studies.js); it does not change the result */

/**
 * All settings with their values, also those that are defaults, since a default may change.
 * @param {'bleed' | 'lineart'} app @param {{name: string, sha256: string, size: [number, number]}} image the picture that they are for
 * @param {Record<string, any>} settings @param {Maker} maker @param {Record<string, any>} [view] @returns {SettingsRecord}
 */
const settingsRecord = (app, image, settings, maker, view) => ({ app, maker, ...image, created: new Date().toISOString(), settings, ...(view ? { view } : {}) });

/**
 * What the page says after it has taken settings over.
 * @param {{from: string, changed: boolean, left?: string}} o from: "from x.json", "of this picture"; changed: they are not
 *   the ones that were set before; left: what was left out, as it belongs to another picture
 */
const takenText = ({ from, changed, left }) => `${changed ? `Settings ${from} loaded. Undo brings back yours.` : `The settings ${from} are the same as yours.`}${left ? ` Left out, as they belong to another picture: ${left}.` : ''}`;

/** Why the result may differ from the one that the settings were saved with; '' if there is no reason. @param {Pick<SettingsRecord, 'app' | 'maker'>} record @param {Maker} now @param {string} noun "drawing" @param {boolean} [samePicture] see `differences` */
function warningText(record, now, noun, samePicture = true) {
  const why = differences(record.app, record.maker, now, samePicture);
  return why.length ? `The ${noun} may differ from the one that these settings were saved with: ${why.join('; ')}.` : '';
}

export { settingsRecord, takenText, warningText };
