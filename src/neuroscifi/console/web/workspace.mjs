// The Workspace presenter (Project PRESENCE; docs/ui/PRESENCE_ARCHITECTURE.md sections 8.2 and 8.3, ADR-106): a
// registry that picks the presentation for an item by its real kind and draws it with a provenance line first and the
// command line's export commands last. What was kept or made is drawn by the "Made and kept" view's own viewers
// (artifacts.mjs, with their allow-list and the explorable runtime's sandbox); a research report, a knowledge item and
// a graph are drawn by the renderers the page hands in (ctx.draw).
//
// Nothing here fetches: the stored file, the picture's address and the explorable runtime arrive through `ctx`, so
// the page decides the routes. Every node is made by the page's h() (createElement and textContent): no markup from
// data, no style attribute, no inline handler; a listener added here is removed by dispose().
//
// An item is what the server sends: an artifact's detail (GET /api/artifacts/{id}; its kind is the server's `view`,
// counted only with a real artifact id), or {kind: 'report', task} (GET /api/web/tasks/{id}, the report in
// task.result), {kind: 'knowledge', knowledge} (one item of GET /api/web/knowledge) or {kind: 'graph', graph}
// (GET /api/graphs/{id}).
//
// ctx: the page's helpers as the "Made and kept" view receives them (h, rich, table, technical, kv, badge, fmtBytes);
// content(id, 'text'|'bytes') -> the stored file; image(id) -> {url} (the short-lived picture address);
// explorable() -> the explorable runtime module (artifacts.mjs loadExplorable); draw.report(task, {h}),
// draw.knowledge(knowledge, {h}), draw.graph(graph, {h}) -> a node or a list of nodes (a renderer that builds with
// the given h has its listeners taken off by dispose() too; any other's go with its nodes).

import { draw, cannotShow, measured, stopSound, MADE_WORDS, GIVEN_WORDS } from './artifacts.mjs';

export const LAYOUTS = Object.freeze(['reading', 'wide', 'gallery', 'audio', 'interactive', 'compare']);
// The six classes of directive section 9 (architecture 8.3), and `unknown` when the class cannot be read.
export const PROVENANCE_CLASSES = Object.freeze(['verified', 'owner', 'made', 'inferred', 'imagined', 'unsupported', 'unknown']);
const NOT_ESTABLISHED = 'Not established';
const NOT_RECORDED = 'source not recorded';
const CANNOT_SHOW = 'This view cannot show it.';
const NO_NAME = 'No name recorded';
// The kinds an item may name itself; an artifact's kind comes only from the server's view with a real artifact id.
const OWN_KINDS = new Set(['report', 'knowledge', 'graph', 'unknown']);
// The server's views of an artifact, and the presenter for each ("facts": it can only be described).
const ARTIFACT_VIEWS = { held: 'held', svg: 'svg', table: 'table', document: 'document', sound: 'sound',
  explorable: 'explorable', raster: 'raster', facts: 'unknown' };

// Ids as the server makes them: an id reaches a viewer, a fetcher or a command shown for copying only when it is one
// of these.
const ARTIFACT_ID = /^artifact-[0-9a-f]{32}$/;
const TASK_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const REVISION_ID = (id) => Number.isSafeInteger(id) && id > 0;
const PICTURE_ADDRESS = /^\/artifact-image\/[\w-]+$/;
const artifactId = (x) => (typeof x?.id === 'string' && ARTIFACT_ID.test(x.id) ? x.id : null);

// Control and direction-changing characters become spaces, as the artifact store cleans a label
// (artifacts/store.py _CONTROL), so a title or a source reads in the order it is written.
const CONTROL = /[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g;
const clean = (text) => String(text).replace(CONTROL, ' ').trim();
const label = (value) => (typeof value === 'string' && clean(value) ? clean(value) : null);
const list = (value) => (Array.isArray(value) ? value : []);

const registry = new Map();

// One kind: layout (a name of LAYOUTS, or a function of the item), title, provenance, exportHint and actions
// (functions of the item), and render(item, body, v, ctx), which draws the content into body. A kind is registered
// once.
export function register(kind, spec) {
  if (registry.has(kind)) throw new Error(`the kind ${kind} has a presenter already`);
  registry.set(kind, Object.freeze({ kind, ...spec }));
}

export function kinds() {
  return [...registry.keys()];
}

function kindOf(item) {
  if (!item || typeof item !== 'object') return 'unknown';
  if (OWN_KINDS.has(item.kind)) return item.kind;
  if (Object.hasOwn(ARTIFACT_VIEWS, item.view) && artifactId(item)) return ARTIFACT_VIEWS[item.view];
  return 'unknown';
}

const specOf = (item) => registry.get(kindOf(item)) ?? registry.get('unknown');

function describe(spec, item) {
  return { kind: spec.kind, layout: typeof spec.layout === 'function' ? spec.layout(item) : spec.layout,
    title: spec.title(item), provenance: Object.freeze(spec.provenance(item)), actions: Object.freeze(spec.actions(item)),
    exportHint: Object.freeze(spec.exportHint(item).map((x) => Object.freeze(x))) };
}

// The presenter of an item: {kind, layout, title, provenance, actions, exportHint, mount}. An unknown kind gets the
// 'unknown' presenter (it says it cannot show the item, with the command that keeps a copy when there is one), never
// an error. mount(root, item, ctx) draws the item it is given, by that item's own kind, appended to root, and returns
// {node, ready, dispose}: ready settles when the drawing is done; dispose stops what plays, unmounts a model, removes
// the listeners it added and its nodes.
export function presenterFor(item) {
  return Object.freeze({ ...describe(specOf(item), item),
    mount: (root, it = item, ctx = {}) => { const spec = specOf(it); return mountWith(spec, describe(spec, it), root, it, ctx); } });
}

// One item shown in a pane at a time: present() replaces it, leave() (the router leaving the destination) removes it
// and the pane's layout.
let shown = null;
export function present(item, pane, ctx) {
  leave();
  const p = presenterFor(item);
  pane.dataset.layout = p.layout;
  shown = { pane, mounted: p.mount(pane, item, ctx) };
  return shown.mounted.ready;
}

export function leave() {
  shown?.mounted.dispose();
  shown?.pane.removeAttribute('data-layout');
  shown = null;
}

// ---- mounting ------------------------------------------------------------------------------------------------------

function mountWith(spec, d, root, item, ctx) {
  const listeners = [];
  const h = tracking(ctx.h, listeners);
  let alive = true;
  const body = h('div', { class: 'ws-body' });
  const node = h('article', { class: `ws-frame ws-${d.layout}`, 'data-kind': spec.kind, 'data-layout': d.layout },
    provenanceLine(d.provenance, h, ctx),
    h('h2', { class: 'ws-title', tabindex: '-1', dir: 'auto', text: d.title }),
    body,
    exportLine(d.exportHint, h));
  root.append(node);
  // a sound's state is said on this frame (data-audio), never on the page's own attribute
  const slot = { mounted: null, audio: null, sound: null, state: (s) => { node.dataset.audio = s; } };
  const v = { ...ctx, h, slot, ids: false, current: () => alive,
    content: (id, kind) => need(ctx.content)(id, kind),
    image: async (id) => {
      const minted = await need(ctx.image)(id);
      if (!PICTURE_ADDRESS.test(minted?.url ?? '')) throw new Error('the picture was given no address in this console');
      return minted;
    },
    explorable: () => need(ctx.explorable)() };
  const ready = Promise.resolve().then(() => (alive ? spec.render(item, body, v, ctx) : null))
    .catch((error) => { if (alive) body.append(h('p', { class: 'msg error', text: `It could not be shown here: ${error?.message ?? error}.` })); });
  return {
    node, ready,
    dispose() {
      if (!alive) return;
      alive = false;
      stopSound(false, slot);
      try { slot.mounted?.unmount(); } catch { /* the runtime restores its element itself */ }
      slot.mounted = null;
      for (const [el, type, fn] of listeners.splice(0)) el.removeEventListener(type, fn);
      node.remove();
    },
  };
}

function need(fetcher) {
  if (typeof fetcher !== 'function') throw new Error('this view was not given a way to read it');
  return fetcher;
}

// The page's h(), with every on* handler added here and kept, so dispose() can take it off again.
function tracking(make, listeners) {
  return (tag, attrs = {}, ...kids) => {
    const plain = {}, on = [];
    for (const [key, value] of Object.entries(attrs ?? {})) {
      if (key.startsWith('on')) { if (typeof value === 'function') on.push([key.slice(2), value]); } else plain[key] = value;
    }
    const el = make(tag, plain, ...kids);
    for (const [type, fn] of on) { el.addEventListener(type, fn); listeners.push([el, type, fn]); }
    return el;
  };
}

// "<words> · <from where> · <when>", words first; the class is the line's data-provenance, which workspace.css draws
// as a shape of its own, never as a colour alone.
function provenanceLine(p, h, ctx) {
  const parts = [ctx.badge(p.words, p.cls === 'made' || p.cls === 'unknown' ? 'neutral' : 'info')];
  parts[0].classList.add('ws-prov-words');
  if (p.source) parts.push(' · ', h('span', { class: 'ws-prov-source', dir: 'auto', text: p.source }));
  const when = timeOf(p.when);
  if (when) parts.push(' · ', h('time', { class: 'ws-prov-when', datetime: when.iso, text: when.text }));
  return h('p', { class: 'ws-provenance', 'data-provenance': p.cls }, parts);
}

// Each command in a code element of its own, so a copy is one command.
function exportLine(hints, h) {
  if (!hints.length) return h('p', { class: 'ws-export sub', text: 'There is no command to keep a copy of it.' });
  return h('p', { class: 'ws-export sub' }, hints.map((x, i) => [i ? ' ' : '', `${x.words} `, h('code', { class: 'ws-command', text: x.command }), '.']));
}

function timeOf(t) {
  if (typeof t !== 'number' || !Number.isFinite(t) || Math.abs(t) > 8.64e12) return null;
  const iso = new Date(t * 1000).toISOString();
  return { iso, text: iso.replace('T', ' ').slice(0, 19) + ' UTC' };
}

const said = (cls, words, source, when) => ({ cls, words, source: source ?? null, when: when ?? null });
const notEstablished = (source = NOT_RECORDED, when = null) => said('unknown', NOT_ESTABLISHED, source, when);

// ---- the artifacts' kinds ------------------------------------------------------------------------------------------

// Who made it, from origin: 'made' (made here), 'given' (you gave it); any other origin is not established.
function artifactProvenance(x) {
  if (x.origin === 'made') {
    const from = list(x.from).map((s) => label(s?.label) ?? 'something forgotten');
    return said('made', MADE_WORDS, from.length ? clean(`Made from ${from.join(', ')}${x.from_more ? ' and more' : ''}`) : null, x.created_at);
  }
  if (x.origin === 'given') return said('owner', GIVEN_WORDS, null, x.created_at);
  return notEstablished();
}

function artifactExport(x) {
  const id = artifactId(x);
  if (!id) return [];
  if (x.view === 'held') {
    return [{ words: 'To remove it:', command: `nsf artifact forget ${id}` }, { words: 'To end the hold:', command: `nsf artifact release ${id}` }];
  }
  return [{ words: 'To write it to a file:', command: `nsf artifact export ${id} FILE` }];
}

const artifactActions = (x) => (artifactId(x) ? [{ name: 'forget', label: 'Forget' }] : []);

// Today's viewer for the kind, given the checked id and the export command built from it, and what the reader
// measured under it (not for a held file: nothing of it was read).
function artifactKind(kind, layout) {
  register(kind, {
    layout, title: (x) => label(x?.label) ?? artifactId(x) ?? NO_NAME, provenance: artifactProvenance, exportHint: artifactExport,
    actions: artifactActions,
    async render(x, body, v) {
      const id = artifactId(x);
      if (!id) { body.append(v.h('p', { class: 'empty', text: CANNOT_SHOW })); return; }
      const shown = { ...x, id, view: kind, export: `nsf artifact export ${id} FILE` };
      await draw(shown, body, v);
      if (!v.current() || kind === 'held') return;
      const facts = measured(shown, v);
      if (facts) body.append(facts);
    },
  });
}

artifactKind('held', 'reading');
artifactKind('svg', 'gallery');
artifactKind('table', 'wide');
artifactKind('document', 'reading');
artifactKind('sound', 'audio');
artifactKind('explorable', 'interactive');
artifactKind('raster', 'gallery');

// The fallback: an artifact the reader could only measure gets today's sentence and what was measured; anything else
// says it cannot be shown, with the command that keeps a copy when there is one.
register('unknown', {
  layout: 'reading',
  title: (x) => label(x?.label) ?? label(x?.title) ?? NO_NAME,
  provenance: (x) => (artifactId(x) ? artifactProvenance(x) : notEstablished()),
  exportHint: (x) => (artifactId(x) ? [{ words: 'To look at it elsewhere:', command: `nsf artifact export ${artifactId(x)} FILE` }] : []),
  actions: artifactActions,
  render(x, body, v) {
    const id = artifactId(x);
    const shown = id ? { ...x, id, export: `nsf artifact export ${id} FILE` } : null;
    const facts = shown && Array.isArray(x.facts) ? measured(shown, v) : null;
    if (facts) body.append(cannotShow(shown, v), facts);
    else body.append(v.h('p', { class: 'empty', text: CANNOT_SHOW }));
  },
});

// ---- research report, knowledge item, graph: the page's renderers -------------------------------------------------

function drawn(name) {
  return (item, body, v, ctx) => {
    const render = ctx.draw?.[name];
    const record = item[name === 'report' ? 'task' : name];
    if (typeof render !== 'function' || !record || typeof record !== 'object') {
      body.append(v.h('p', { class: 'empty', text: CANNOT_SHOW }));
      return;
    }
    body.append(...[render(record, { h: v.h })].flat(Infinity).filter((n) => n !== null && n !== undefined && n !== false));
  };
}

// The words today's report page uses in each state (console.js reasoningBlock and reportBody).
function reportProvenance(item) {
  const t = item.task;
  if (!t || typeof t !== 'object') return notEstablished();
  const source = TASK_ID.test(t.id ?? '') ? clean(`Research task ${t.id}${label(t.origin_label) ? ` (${label(t.origin_label)})` : ''}`) : NOT_RECORDED;
  const when = t.finished_at ?? t.updated_at ?? t.created_at;
  const r = t.result;
  if (!r || typeof r !== 'object') return notEstablished(source);
  if (!list(r.sources).length) return said('unsupported', 'No sources were read.', source, when);
  const x = r.reasoning;
  if (x && typeof x === 'object') {
    if (x.generated_by !== 'template' && list(x.answer).length) return said('inferred', 'Model-written summary', source, when);
    return said('unsupported', 'Extractive summary (template)', source, when);
  }
  return said('unknown', 'Answer', source, when);
}

register('report', {
  layout: (item) => (list(item?.task?.result?.comparison?.rows).length ? 'compare' : 'reading'),
  title: (item) => label(item?.task?.objective) ?? NO_NAME,
  provenance: reportProvenance,
  exportHint: (item) => (TASK_ID.test(item?.task?.id ?? '') ? [{ words: 'To print it in a terminal:', command: `nsf web show ${item.task.id}` }] : []),
  actions: () => [],
  render: drawn('report'),
});

// A status that ends an item's use is said first; checked evidence is only an accepted item, not stale, not contested.
const ENDED = { rejected: 'Rejected', superseded: 'Replaced by a newer version', archived: 'Archived' };
function knowledgeProvenance(item) {
  const k = item.knowledge;
  if (!k || typeof k !== 'object') return notEstablished();
  const n = list(k.sources).length;
  const sources = n ? `From ${n === 1 ? 'one source' : `${n} sources`}` : 'no sources recorded';
  const known = k.provenance === 'user_asserted' || k.provenance === 'verified_conclusion';
  if (Object.hasOwn(ENDED, k.status)) return said('unsupported', ENDED[k.status], known ? sources : NOT_RECORDED, k.last_verified_at);
  if (!known) return notEstablished();
  if (k.contested) return said('unsupported', 'Contested', sources, k.last_verified_at);
  if (k.stale || k.status === 'stale') return said('unsupported', 'Stale', sources, k.last_verified_at);
  if (k.provenance === 'user_asserted') return said('owner', 'Asserted by you', null, k.first_verified_at);
  if (k.status === 'accepted') return said('verified', 'Last verified', sources, k.last_verified_at);
  if (k.status === 'provisional') return said('inferred', 'Last checked against sources', sources, k.last_verified_at);
  return notEstablished();
}

register('knowledge', {
  layout: 'reading',
  title: (item) => label(item?.knowledge?.statement) ?? NO_NAME,
  provenance: knowledgeProvenance,
  // no command shows one item by its number; the list is printed by topic
  exportHint: () => [{ words: 'To list what is known in a terminal:', command: 'nsf web knowledge' }],
  actions: () => [],
  render: drawn('knowledge'),
});

function graphProvenance(item) {
  const g = item.graph;
  if (!g || typeof g !== 'object') return notEstablished();
  if (g.origin === 'learner') {
    const lineage = list(g.lineage).filter((l) => l && typeof l === 'object')
      .map((l) => `${l.role} #${l.dataset_id}${l.deleted ? ' (deleted)' : ''}`);
    return said('inferred', 'Learned from datasets', lineage.length ? clean(`Lineage: ${lineage.join(', ')}`) : NOT_RECORDED, g.created_at);
  }
  if (g.origin === 'founding') return notEstablished('Founding graph: not learned here', g.created_at);
  return notEstablished();
}

register('graph', {
  layout: 'interactive',
  title: (item) => (REVISION_ID(item?.graph?.id) ? clean(`Revision #${item.graph.id} · context ${item.graph.context ?? '—'}`) : NO_NAME),
  provenance: graphProvenance,
  exportHint: (item) => (REVISION_ID(item?.graph?.id) ? [
    { words: 'To print it in a terminal:', command: `nsf graph show ${item.graph.id}` },
    { words: 'To write its snapshot to a file:', command: `nsf graph export ${item.graph.id} FILE` }] : []),
  actions: () => [],
  render: drawn('graph'),
});
