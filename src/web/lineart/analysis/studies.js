// @ts-check
/* The pictures of the mode Analysis, and what a saved record says about the mode, without DOM (tested in Node). */

/** The work modes of the page: the steps of a drawing, or pictures to look at. */
export const MODES = [
  { value: 'lineart', label: 'Line art', title: 'Make a drawing, step by step' },
  { value: 'analysis', label: 'Analysis', title: 'Look at the card. Only the part of the card counts for the drawing, too.' },
];

/** The pictures of Analysis. Unlike the steps they do not build on each other. thumb: its picture (names of lineart/pictures.py), none: the opened card.
 * whole: it shows the full card, whatever part is drawn.
 * composed: part of the composition, which has its own run; it shows the part `study_window` of the card.
 * @type {{id: string, name: string, title: string, thumb?: string, whole?: boolean, composed?: boolean}[]} */
export const STUDIES = [
  { id: 'card', name: 'Card', title: 'The card as it is' },
  { id: 'layout', name: 'Card layout', title: 'Where border, art, texts, icons and stamps are, as flat areas', thumb: 'layout', whole: true },
  { id: 'tones', name: 'Tones', title: 'The picture in a few greys, to see where it is dark and light', thumb: 'study_tones' },
  { id: 'planes', name: 'Planes', title: 'A few flat areas, one behind the other: light is far, dark is near', thumb: 'study_planes', composed: true },
  { id: 'shapes', name: 'Basic shapes', title: 'The ellipse, box or triangle that fits each area best, as a start for a sketch', thumb: 'study_shapes', composed: true },
  { id: 'mainlines', name: 'Main lines', title: 'The longest lines of the picture, which lead the eye', thumb: 'study_lines', composed: true },
];

/** The colours of Card layout by kind, as in `KINDS` of skeleton.py. */
export const LAYOUT_KINDS = [['border', '#8d929b'], ['art', '#2a8049'], ['text', '#3b74d4'], ['small print', '#b3cbf2'], ['structure', '#4fb3bf'], ['icon', '#eda22e'], ['stamp', '#e0609a']];

/** @typedef {{mode: string, study: string}} View what the page shows, beside the settings */

/**
 * The view of a saved record. Records from before 0.25 have none: they are drawings.
 * @param {any} data @returns {View}
 */
export const readView = (data) => ({
  mode: MODES.some((m) => m.value === data?.mode) ? data.mode : MODES[0].value,
  study: STUDIES.some((s) => s.id === data?.study) ? data.study : STUDIES[0].id,
});
