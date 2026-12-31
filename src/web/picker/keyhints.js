// @ts-check
/* The keys of the picker's buttons, for lib/keyhints.js. */

import { MEASURE_KEYS } from '../ui/measure.js';

/** @type {import('../lib/keyhints.js').ButtonKey[]} Annotate (writes data) and Clear (removes everything) have none on purpose. */
export const BUTTON_KEYS = [
  // toolbar
  { button: '[data-action="open-file"]', key: 'Ctrl+O', press: 'o' },
  { button: '[data-history="undo"]', key: 'Ctrl+Z', joined: { button: '[data-history="redo"]', key: 'Ctrl+Z / Y' } },
  { button: '[data-history="redo"]', key: 'Ctrl+Y' },
  { button: '[data-combo="show"]', key: 'H' },
  { button: '[data-combo="line-mode"]', key: 'L' },
  { button: '[data-combo="aid"]', key: 'A' },
  { button: '[data-action="detect"]', key: 'D', press: 'd' },
  { button: '[data-action="hint-toggle"]', key: 'N', press: 'n' },
  { button: '[data-combo="adopt"]', key: 'T', press: 't' },
  { button: '[data-combo="continue"]', key: 'I', press: 'i' },
  { button: '[data-combo="export"]', key: 'Ctrl+S', press: 's' },
  { button: '[data-action="presets"]', key: 'R', press: 'r' },
  { button: '[data-action="help"]', key: '?' },
  // edges panel
  { button: '[data-combo="place"]', key: 'B' },
  { button: '[data-slot="0"]', key: '1' },
  { button: '[data-slot="1"]', key: '2' },
  { button: '[data-slot="2"]', key: '3' },
  { button: '[data-slot="3"]', key: '4' },
  { button: '[data-action="image-edges"]', key: 'E', press: 'e' },
  { button: '[data-action="helpers-toggle"]', key: 'S', press: 's' },
  ...MEASURE_KEYS,
  // minimap and side panel
  { button: '.minimap [data-action="fit"]', key: 'F' },
  { button: '[data-action="zoom-preset"]', key: '+ −' },
  { button: '.side-panel [data-role="collapse"]', key: 'P' },
];
