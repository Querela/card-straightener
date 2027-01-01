// @ts-check
/* The projects of the library as HTML: a heading for each group, small projects side by side, the others as rows with
 * the original and what was made from it from left to right (blocks: library, project, picture, versions).
 */
import { APPS, esc } from '../ui/components.js';
import { pointsChanged, versionOf, versionsOf, when } from '../lib/library.js';
import { allTags } from '../lib/tags.js';
import { pictureTags, projectTags, unknownTag } from './tags.js';
import { annotated, count, facts, icons, label, madeOf } from './texts.js';

/** @typedef {import('../lib/library.js').Project} Project */
/** @typedef {import('../lib/library.js').Node} Node */
/** @typedef {import('../lib/library.js').Annotations} Annotations */

const GROUPS = /** @type {const} */ ([
  { value: 'new', label: 'New', title: 'Not opened yet' },
  { value: 'progress', label: 'In progress', title: 'Opened or marked, nothing made yet' },
  { value: 'finished', label: 'Finished', title: 'Something was made from them' },
]);

const MOST_BEHIND = 4; // pictures drawn behind the front one of a stack: each is closer to the one before, a fifth could not be seen

/** @param {typeof APPS[number]['id']} id */
const app = (id) => /** @type {typeof APPS[number]} */ (APPS.find((a) => a.id === id));

/**
 * @param {Project[]} projects as they are to be shown, in order
 * @param {{thumb: (id: string) => string, annotations: (id: string) => Annotations, open?: Set<string>, folded?: (id: string) => boolean, now?: Date,
 *   tags?: (names: string[]) => import('../lib/tags.js').Listed[], filtered?: Set<string>}} from
 *   thumb: the address of a preview; open: the stacks of versions that are unfolded, by their first version; folded: whether a
 *   project shows only its original, with what was made from it in words; tags: what is known of them; filtered: the keys of those
 *   that are in the search
 */
function rowsHTML(projects, { thumb, annotations, open = new Set(), folded: isFolded = () => false, now, tags = (names) => names.map(unknownTag), filtered = new Set() }) {
  /** @param {Node} node @param {Project} project */
  function picture({ item }, project) {
    const versions = versionsOf(project.items, item), newest = item === versions[0];
    // Behind the newest one lie the earlier ones, except those that something was made from: that must be seen.
    const used = new Set(project.items.map((i) => i.parent)), first = versions[versions.length - 1].id;
    const behind = newest ? versions.slice(1).filter((v) => !used.has(v.id)).length : 0, folded = behind > 0 && !open.has(first);
    const one = single(item, project, versions, folded ? Math.min(behind, MOST_BEHIND) : 0);
    return behind ? `<div class="versions">${one}<button type="button" class="versions__toggle" data-action="versions" data-value="${first}" aria-expanded="${!folded}">${folded ? `+ ${count(behind, 'earlier version')}` : 'fold versions'}</button></div>` : one;
  }

  /**
   * What is shown of the results of a picture: the versions of one stand together, the newest first, at the place of the first one.
   * @param {Node[]} children @param {Project} project
   */
  function visible(children, project) {
    /** @type {Map<string, Node[]>} */ const groups = new Map();
    for (const c of children) {
      const versions = versionsOf(project.items, c.item), first = versions[versions.length - 1].id;
      groups.set(first, [c, ...(groups.get(first) || [])]); // they come from the oldest to the newest
    }
    return [...groups].flatMap(([first, nodes]) => nodes.filter((node, i) => !i || node.children.length || open.has(first)));
  }

  /** @param {import('../lib/library.js').Item} item @param {Project} project @param {import('../lib/library.js').Item[]} versions @param {number} behind pictures drawn behind it */
  const single = (item, project, versions, behind, own = item.ownTags || []) => `<button type="button" class="picture" data-action="choose" data-value="${item.id}" title="${esc(item.name)}"><span class="picture__frame${behind ? ` picture__frame--stack-${behind}` : ''}">`
    + `<img class="picture__image" src="${thumb(item.id)}" width="${item.width}" height="${item.height}" alt="">`
    + icons(annotations(item.id), item.attached)
    + `</span>${esc(label(item, project))}${versions.length > 1 ? `<span class="picture__version${item === versions[0] ? ' picture__version--newest' : ''}">version ${versionOf(versions, item)}${item === versions[0] ? ' · newest' : ''}</span>` : ''}`
    + `${pointsChanged(item, versions) ? '<span class="picture__outdated" title="The points of the photo were changed after this card was made. Open it in the corner picker to make it again.">points changed since</span>' : ''}${pictureTags(tags(own))}</button>`;

  /** @param {Node} node @param {Project} project @returns {string} */
  function tree(node, project) {
    const own = picture(node, project), children = visible(node.children, project);
    if (!children.length) return own;
    const arrow = '<span class="project__arrow" aria-hidden="true">→</span>';
    const leaves = children.every((c) => !c.children.length) && children.every((c) => c.item.made?.app !== 'picker'); // one arrow, then side by side
    return `<div class="project__node">${own}${leaves ? `${arrow}<div class="project__branches project__branches--leaves">${children.map((c) => picture(c, project)).join('')}</div>`
      : `<div class="project__branches">${children.map((c) => `<div class="project__branch">${arrow}${tree(c, project)}</div>`).join('')}</div>`}</div>`;
  }

  /** @param {Project} project */
  function row(project) {
    const { id, head, star, items } = project, results = items.length - 1, folded = results > 0 && isFolded(id), small = !results || folded;
    const none = folded ? [] : [`${head.width} × ${head.height} px`, project.changed > head.added ? `changed ${when(project.changed, now)}` : `added ${when(head.added, now)}`,
      ...annotated(annotations(head.id), head.attached).map((a) => a.text), (head.note || '').split('\n')[0]].filter(Boolean);
    const changed = `<span>changed ${when(project.changed, now)}</span>`, note = (head.note || '').split('\n')[0];
    const outdated = items.some((i) => pointsChanged(i, versionsOf(items, i)));
    const made = !folded ? '' : changed + madeOf(project).map((m) => `<span class="project__made"><img src="${app(m.app).icon}" alt="" title="${app(m.app).name}">${m.text}</span>`).join('')
      + (outdated ? '<span class="picture__outdated">points changed since</span>' : '') + (note ? `<span>${esc(note)}</span>` : '');
    const fold = results ? `<button type="button" class="project__fold" data-action="fold" data-value="${id}" aria-expanded="${!folded}" title="${folded ? 'Show the steps' : 'Show only the original'}" aria-label="Steps">${folded ? '▸' : '▾'}</button>` : '';
    const chips = projectTags(project, tags(folded ? allTags(project) : project.tags), filtered, small); // folded: also those of the pictures that are not to be seen
    return `<article class="project${small ? ' project--small' : ''}" data-project="${id}">
      <header class="project__head"><button type="button" class="project__star${star ? ' project__star--on' : ''}" data-action="star" data-value="${id}" aria-pressed="${star}" title="${star ? 'Remove the star' : 'Mark with a star'}" aria-label="Star">${star ? '★' : '☆'}</button>
        <span class="project__name" title="${esc(head.name)}">${esc(head.name)}</span>${small ? '' : `${chips}<span class="project__facts">${esc(facts(project, now))}</span>`}
        ${fold}<button type="button" class="project__menu" data-action="menu" data-value="${id}" aria-haspopup="menu" title="Group, backup, remove" aria-label="Group, backup, remove">⋮</button></header>
      <div class="project__tree">${folded ? single(head, project, versionsOf(items, head), Math.min(results, MOST_BEHIND), []) : visible(project.tree, project).map((n) => tree(n, project)).join('<span class="project__divider"></span>')}${small ? `<span class="project__none">${made}${none.map((t) => `<span>${esc(t)}</span>`).join('')}${chips}</span>` : ''}</div>
    </article>`;
  }

  return GROUPS.map((g) => {
    const own = projects.filter((p) => p.group === g.value);
    return own.length ? `<h2 class="library__group library__group--${g.value}">${g.label} · ${own.length} <small>${g.title.toLowerCase()}</small></h2>
      <div class="library__projects">${own.map(row).join('')}</div>` : '';
  }).join('');
}

export { GROUPS, rowsHTML };
