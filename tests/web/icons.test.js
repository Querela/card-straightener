// Tests for the menu icons: every entry of the picker's menus that have icons gets one, and all apps share the file icons
import test from 'node:test';
import assert from 'node:assert/strict';

import { menuIcon } from '../../src/web/ui/icons.js';
import { stepIcon } from '../../src/web/picker/icons.js';
import { createStore, PLACE_KINDS, SHOW_GROUPS } from '../../src/web/picker/picker.js';
import { ADOPTS, AIDS, EXPORTS, LINE_MODES } from '../../src/web/picker/ui.js';
import { COPY_FORMATS, GRIDS, MEASURES } from '../../src/web/lib/measure.js';
import '../../src/web/lineart/icons.js'; // register theirs
import '../../src/web/info/icons.js';

test('menu icons: one for each entry, all different within a menu', () => {
  const menus = { aid: AIDS, 'line-mode': LINE_MODES, show: SHOW_GROUPS, adopt: ADOPTS, place: PLACE_KINDS, measure: MEASURES, export: EXPORTS, copy: COPY_FORMATS };
  for (const [menu, options] of Object.entries(menus)) {
    const icons = options.map((o) => menuIcon(menu, o.value));
    icons.forEach((icon, i) => assert.match(icon, /^<svg class="menu-icon" .*aria-hidden="true".*<\/svg>$/, `${menu}: ${options[i].value}`));
    assert.equal(new Set(icons).size, options.length, menu);
    for (const icon of icons) assert.doesNotMatch(icon, /<text|undefined|NaN/, menu); // text would become part of the entry's text
  }
});

test('menu icons: none for the grid and for unknown entries', () => {
  for (const o of GRIDS) assert.equal(menuIcon('grid', o.value), '');
  assert.equal(menuIcon('aid', 'nope'), '');
  assert.equal(menuIcon('', ''), '');
});

test('undo steps: what each one did, also for drags, and an icon for each', () => {
  const store = createStore();
  const act = (a) => store.dispatch(a);
  const last = () => store.history.pastSteps[0].step;
  act({ type: 'loadImage', image: { name: 'x.png', width: 800, height: 1000 } });

  // single things: the act, the thing and its edge (also when the edge is the active one)
  act({ type: 'setActiveEdge', edge: 'left' });
  act({ type: 'addPoint', x: 100, y: 100 });
  assert.deepEqual(last(), { act: 'add', what: 'point', edge: 'left' });
  act({ type: 'addPoint', edge: 'top', x: 200, y: 100, sample: true });
  assert.deepEqual(last(), { act: 'add', what: 'guide', edge: 'top' });
  const { id } = store.getState().points.top[0];
  act({ type: 'movePoint', edge: 'top', id, x: 210, y: 100 });
  assert.deepEqual(last(), { act: 'move', what: 'guide', edge: 'top' });
  act({ type: 'promoteSample', edge: 'top', id });
  assert.deepEqual(last(), { act: 'promote', what: 'guide', edge: 'top' });
  act({ type: 'pinCorner', name: 'TL', x: 10, y: 10 });
  assert.deepEqual(last(), { act: 'add', what: 'corner' });
  act({ type: 'pinCorner', name: 'TL', x: 12, y: 10 });
  assert.deepEqual(last(), { act: 'move', what: 'corner' });

  // a drag that ends on the trash
  act({ type: 'checkpoint', label: 'move point (top)', of: { type: 'movePoint', edge: 'top', id } });
  assert.deepEqual(last(), { act: 'move', what: 'point', edge: 'top' });
  act({ type: 'relabel', label: 'delete point (top)', of: { type: 'deletePoint', edge: 'top', id } });
  assert.deepEqual(last(), { act: 'delete', what: 'point', edge: 'top' });

  // undone and redone steps keep it, and every step has an icon
  const steps = store.history.pastSteps;
  act({ type: 'undo', steps: Infinity });
  assert.deepEqual(store.history.futureSteps, [...steps].reverse());
  act({ type: 'redo', steps: Infinity });
  assert.deepEqual(store.history.pastSteps, steps);
  for (const whole of ['adopt', 'guides', 'unadopt', 'unguide', 'clear', 'border', 'import']) steps.push({ label: whole, step: { act: whole } });
  for (const { label, step } of steps) assert.match(stepIcon(step), /^<svg class="menu-icon" /, label);
  assert.equal(new Set(steps.map(({ step }) => stepIcon(step))).size, steps.length, 'all different');
});

test('menu icons: PNG and JSON files have the picker\'s icon in every app', () => {
  const png = menuIcon('export', 'png'), json = menuIcon('export', 'json');
  assert.ok(png && json && png !== json);
  assert.equal(menuIcon('save', 'result.png'), png);
  assert.equal(menuIcon('save', 'art'), png);
  assert.equal(menuIcon('save', 'values'), json);
  assert.equal(menuIcon('copy', 'json'), json);
});

test('menu icons: the files of the line art page can be told apart', () => {
  const names = ['result', 'colors', 'numbers'].flatMap((n) => [`${n}.png`, `${n}.svg`]);
  assert.equal(new Set(names.map((n) => menuIcon('save', n))).size, names.length);
});
