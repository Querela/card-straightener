// The folders of src/web/: apps share code through ui/, lib/ and detect/, never from each other (docs/code-style-guide.md)
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, join, normalize, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { APPS as LISTED, LIBRARY } from '../../src/web/ui/components.js';
import { FEATURES } from '../../src/web/home/features.js';
import { MEASURE_KEYS } from '../../src/web/ui/measure.js';

const WEB = fileURLToPath(new URL('../../src/web', import.meta.url));
const APPS = ['picker', 'bleed', 'lineart', 'info'];
// the gallery shows the icons of all apps
const SHARED = { lib: ['lib'], ui: ['ui', 'lib'], detect: ['detect', 'ui', 'lib'], gallery: ['gallery', 'ui', 'lib', ...APPS] };
const scripts = readdirSync(WEB, { recursive: true, encoding: 'utf8' }).filter((f) => f.endsWith('.js') && !f.startsWith('public'));
const folder = (path) => path.split(/[\\/]/)[0];

/** Imported files, also in types and dynamic imports, relative to src/web/. */
const imports = (file) => [...readFileSync(join(WEB, file), 'utf8').matchAll(/(?:from|import)\s*\(?\s*'(\.[^']+)'/g)]
  .map((m) => relative(WEB, normalize(join(WEB, dirname(file), m[1]))));

test('structure: an app imports only shared folders and itself, shared code no app', () => {
  assert.ok(scripts.length > 20);
  for (const file of scripts) {
    const own = folder(file), allowed = SHARED[own] || [own, 'ui', 'lib', 'detect'];
    for (const target of imports(file)) {
      assert.ok(allowed.includes(folder(target)), `${file} imports ${target}`);
      assert.ok(existsSync(join(WEB, target)), `${file}: ${target} does not exist`);
    }
  }
});

test('structure: every page links base.css, components.css and its own styles, and runs one script', () => {
  const pages = readdirSync(WEB).filter((f) => f.endsWith('.html')).map((f) => [f, readFileSync(join(WEB, f), 'utf8')]);
  assert.ok(pages.length >= 4);
  for (const [file, html] of pages) {
    const app = html.match(/<script type="module" src="(\w+)\/app\.js">/)?.[1];
    assert.ok(app, file);
    assert.equal(html.match(/<script/g)?.length, file === 'index.html' ? 2 : 1, file); // the home screen also forwards old links
    assert.deepEqual([...html.matchAll(/<link rel="stylesheet" href="([^"]+)">/g)].map((m) => m[1]), ['ui/base.css', 'ui/components.css', `${app}/${app}.css`], file);
  }
});

test('structure: the template of a new app links the shared styles, and has the numbers of the style guide and the gallery', () => {
  const html = readFileSync(join(WEB, 'gallery/layout.html'), 'utf8');
  assert.deepEqual([...html.matchAll(/<link rel="stylesheet" href="([^"]+)">/g)].map((m) => m[1]), ['ui/base.css', 'ui/components.css', 'gallery/layout.css']);
  const guide = readFileSync(join(WEB, '../../docs/ui-style-guide.md'), 'utf8');
  const areas = [...guide.matchAll(/^\| (\d) \| ([^|(]+?) (?:\(optional\) )?\|/gm)].map((m) => [m[1], m[2]]);
  const legend = /const AREAS = \[\n(.+?)\n\];/s.exec(readFileSync(join(WEB, 'gallery/sections.js'), 'utf8'))?.[1] || '';
  assert.deepEqual([...legend.matchAll(/^ {2}\['([^']+)'/gm)].map((m, i) => [String(i + 1), m[1]]), areas);
  const numbered = [...html.matchAll(/data-area="(\d)"/g)].map((m) => m[1]);
  assert.deepEqual([...numbered, '4'].sort(), areas.map(([n]) => n)); // 4, the minimap, is added by the script
});

test('structure: the toolbars have the order of the style guide', () => {
  for (const file of [...APPS.map((a) => `${a}.html`), 'gallery/layout.html']) {
    const bar = /<header class="toolbar"[^>]*>(.+?)<\/header>/s.exec(readFileSync(join(WEB, file), 'utf8'))?.[1] || '';
    const all = [...bar.matchAll(/data-(?:action|combo|history)="([^"]+)"|class="[^"]*\b(backend-group) /g)].map((m) => m[1] || m[2]);
    const at = (/** @type {string[]} */ ...names) => all.findIndex((n) => names.includes(n));
    const order = [at('apps'), at('open', 'open-file'), at('undo'), at('redo'), at('view', 'show', 'numbers', 'places'), at('backend-group'), at('continue'), at('save', 'export')];
    assert.ok(!['picker.html', 'lineart.html', 'info.html'].includes(file) || order[5] > 0, file);
    const optional = [5]; // not every app has a choice where the work is done
    const found = order.filter((v, i) => !optional.includes(i) || v >= 0);
    assert.equal(all.indexOf('continue'), at('save', 'export') - 1, `${file}: Continue in stands before Save`);
    assert.ok(found[0] === 0 && found[1] === 1, `${file}: ${all}`);
    assert.deepEqual(found, [...found].sort((a, b) => a - b), `${file}: ${all}`);
    assert.deepEqual(all.slice(at('save', 'export') + 1), ['presets', 'help', 'about'], `${file}: only these after Save`);
  }
});

test('structure: the toolbar of the library, which is no app, has the common parts at the common places', () => {
  const bar = /<header class="toolbar">(.+?)<\/header>/s.exec(readFileSync(join(WEB, 'library.html'), 'utf8'))?.[1] || '';
  assert.deepEqual([...bar.matchAll(/data-(?:action|combo)="([^"]+)"/g)].map((m) => m[1]), ['apps', 'add', 'groups', 'layout', 'order', 'tags', 'backup', 'help', 'about']);
});

test('structure: every app has the ruler button and the measuring panel', () => {
  for (const app of APPS) {
    const html = readFileSync(join(WEB, `${app}.html`), 'utf8');
    assert.equal(html.match(/data-action="measure-panel-toggle"/g)?.length, 1, app);
    assert.match(html, /class="measure-panel[ "]/, app);
  }
});

test('structure: no key is used twice within an app', () => {
  for (const app of APPS) {
    const file = app === 'picker' ? 'picker/keyhints.js' : `${app}/app.js`;
    const list = /const \w*KEYS = \[\n(.+?)\n\];/s.exec(readFileSync(join(WEB, file), 'utf8'))?.[1] || '';
    assert.match(list, /\.\.\.MEASURE_KEYS/, `${file} has the keys of measuring`);
    const own = [...list.matchAll(/\bkey: '([^']+)'/g)].map((m) => m[1]).filter((k) => /^[A-Z]$/.test(k));
    assert.ok(own.length > 1, file);
    const all = [...own, ...MEASURE_KEYS.map((k) => k.key).filter((k) => k.length === 1)];
    assert.equal(new Set(all).size, all.length, `${file}: ${all}`);
  }
});

test('structure: the home screen forwards old links of the picker, and shared pictures to the library', () => {
  const html = readFileSync(join(WEB, 'index.html'), 'utf8');
  const script = new Function('location', /** @type {RegExpMatchArray} */ (html.match(/<script>(.+?)<\/script>/s))[1]);
  const leads = (/** @type {string} */ search, /** @type {string} */ hash) => { let to = ''; script({ search, hash, replace: (/** @type {string} */ x) => { to = x; } }); return to; };
  assert.equal(leads('?image=a', '#b'), 'picker.html?image=a#b');
  assert.equal(leads('', '#transfer=x'), 'picker.html#transfer=x');
  assert.equal(leads('?share-target', ''), 'library.html?share-target');
  assert.equal(leads('', '') + leads('?utm_x=1&images=2', '#y'), '');
});

test('structure: the home screen has a card for every app of the switcher', () => {
  const html = readFileSync(join(WEB, 'index.html'), 'utf8');
  const cards = [...html.matchAll(/<a class="app-card" href="([^"]+)">.*?src="([^"]+)"[^>]*>([^<]+)</gs)].map((m) => m.slice(1));
  assert.deepEqual(cards, [...LISTED, LIBRARY].map((a) => [a.page, a.icon, a.name]));
  assert.match(html, /<div class="app-tile home-library">(?:(?!<div).)*<\/div>\s*<\/main>/s); // the last one: it fills the row
});

test('structure: the home screen tells what every app can do', () => {
  const html = readFileSync(join(WEB, 'index.html'), 'utf8'), apps = [...LISTED, LIBRARY];
  const buttons = [...html.matchAll(/data-features="(\w+)"[^>]*aria-label="What it can do: ([^"]+)"/g)].map((m) => m.slice(1));
  assert.deepEqual(buttons, apps.map((a) => [a.id, a.name]));
  assert.deepEqual(Object.keys(FEATURES), apps.map((a) => a.id));
  for (const [id, { results, goodFor, also }] of Object.entries(FEATURES)) {
    assert.ok(results.length >= 3 && goodFor.length >= 2 && also.length >= 2, id);
    for (const [name, note, drawing] of results) {
      assert.ok(name && note && name.length <= 30 && note.length <= 45, `${id}: ${name}`); // about two lines below the picture
      for (const [, used] of drawing.matchAll(/(?:href="|url\()#([\w-]+)/g)) assert.ok(`${html}${drawing}`.includes(`id="${used}"`), `${id}: ${name} uses #${used}`);
    }
  }
});

test('structure: every custom property that the styles use is defined', () => {
  const base = readFileSync(join(WEB, 'ui/base.css'), 'utf8');
  const known = new Set([...base.matchAll(/^\s*(--[\w-]+):/gm)].map((m) => m[1]));
  for (const file of scripts) for (const [, name] of readFileSync(join(WEB, file), 'utf8').matchAll(/(--[a-z][\w-]*)(?::|')/g)) known.add(name); // set by a script
  for (const file of ['ui/components.css', 'picker/picker.css', 'bleed/bleed.css', 'lineart/lineart.css', 'info/info.css', 'library/library.css', 'home/home.css']) {
    const css = readFileSync(join(WEB, file), 'utf8');
    const own = new Set([...css.matchAll(/(--[\w-]+):/g)].map((m) => m[1]));
    for (const [, name] of css.matchAll(/var\((--[\w-]+)\)/g)) assert.ok(known.has(name) || own.has(name), `${file}: ${name}`);
  }
});

test('structure: the gallery shows every shared component', async () => {
  const names = readFileSync(join(WEB, 'ui/components.js'), 'utf8').match(/export \{([^}]+)\}/)[1].split(',').map((n) => n.trim()).filter(Boolean);
  const sections = readFileSync(join(WEB, 'gallery/sections.js'), 'utf8');
  for (const name of names.filter((n) => /^(create|update|accept)/.test(n))) assert.match(sections, new RegExp(`\\b${name}\\(`), `${name} has no section in gallery/sections.js`);
  const ids = [...sections.matchAll(/^ {4}id: '([^']+)'/gm)].map((m) => m[1]);
  assert.equal(new Set(ids).size, ids.length);
});
