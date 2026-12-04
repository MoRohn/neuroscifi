// The Workspace presenter (src/neuroscifi/console/web/workspace.mjs, PRESENCE package 5B) under node, in a small fake
// DOM: every kind of docs/ui/PRESENCE_ARCHITECTURE.md section 8.2 (read from the document, so the two cannot drift)
// selects its presenter and layout; an unknown kind falls back to "cannot show it" with the export command; every
// presenter draws a provenance line first, and an item without provenance says so; hostile titles and bodies stay
// text (no style or on* attribute, no innerHTML, no javascript: address); dispose() removes listeners and nodes; no
// presenter calls fetch (the context records what is read). Then the "Made and kept" page (artifacts.mjs show/open)
// draws each fixture kind exactly as it did before 5B made its viewers shareable: the digests below were taken from
// the module as it was at 689efe7, with these fixtures.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';

const ROOT = new URL('../../', import.meta.url);
let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks += 1; };
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks += 1; };

// ---- a small DOM ---------------------------------------------------------------------------------------------------
const HTMLNS = 'http://www.w3.org/1999/xhtml', SVGNS = 'http://www.w3.org/2000/svg', XLINK = 'http://www.w3.org/1999/xlink';
const audit = { innerHTML: 0, style: 0, added: 0, removed: 0 };

class Node {
  constructor(type) { this.nodeType = type; this.parentNode = null; this.childNodes = []; }
  get parentElement() { return this.parentNode instanceof Element ? this.parentNode : null; }
  remove() {
    if (!this.parentNode) return;
    const kids = this.parentNode.childNodes;
    kids.splice(kids.indexOf(this), 1);
    this.parentNode = null;
  }
}
Object.assign(Node, { ELEMENT_NODE: 1, TEXT_NODE: 3, CDATA_SECTION_NODE: 4, COMMENT_NODE: 8 });

class Text extends Node {
  constructor(value) { super(3); this.nodeValue = String(value); }
  get textContent() { return this.nodeValue; }
}

const adopt = (parent, kid) => {
  const node = kid instanceof Node ? kid : new Text(kid);
  node.remove();
  node.parentNode = parent;
  return node;
};

class Element extends Node {
  constructor(tag, ns = HTMLNS) {
    super(1);
    this.localName = tag;
    this.namespaceURI = ns;
    this.attrs = new Map();
    this.listeners = [];
    const el = this;
    this.dataset = new Proxy({}, {
      get: (_, k) => el.getAttribute(`data-${String(k).replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`) ?? undefined,
      set: (_, k, v) => { el.setAttribute(`data-${String(k).replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`, v); return true; },
    });
    this.classList = {
      add: (...c) => { const s = new Set(el.className.split(/\s+/).filter(Boolean)); c.forEach((x) => s.add(x)); el.className = [...s].join(' '); },
      remove: (...c) => { el.className = el.className.split(/\s+/).filter((x) => x && !c.includes(x)).join(' '); },
      toggle: (c, on) => { if (on ?? !el.classList.contains(c)) el.classList.add(c); else el.classList.remove(c); },
      contains: (c) => el.className.split(/\s+/).includes(c),
    };
  }
  get tagName() { return this.namespaceURI === HTMLNS ? this.localName.toUpperCase() : this.localName; }
  get attributes() {
    return [...this.attrs].map(([name, value]) => ({ name, value, namespaceURI: /^xlink:/.test(name) ? XLINK : null }));
  }
  setAttribute(name, value) { this.attrs.set(String(name), String(value)); }
  getAttribute(name) { return this.attrs.has(name) ? this.attrs.get(name) : null; }
  hasAttribute(name) { return this.attrs.has(name); }
  removeAttribute(name) { this.attrs.delete(name); }
  get id() { return this.getAttribute('id') ?? ''; }
  get className() { return this.getAttribute('class') ?? ''; }
  set className(v) { this.setAttribute('class', v); }
  get disabled() { return this.hasAttribute('disabled'); }
  set disabled(v) { if (v) this.setAttribute('disabled', ''); else this.removeAttribute('disabled'); }
  get hidden() { return this.hasAttribute('hidden'); }
  set hidden(v) { if (v) this.setAttribute('hidden', ''); else this.removeAttribute('hidden'); }
  get value() { return this.getAttribute('value') ?? ''; }
  set value(v) { this.setAttribute('value', v); }
  get textContent() { return this.childNodes.map((c) => c.textContent).join(''); }
  set textContent(v) { this.replaceChildren(...(String(v ?? '') ? [String(v)] : [])); }
  get innerHTML() { audit.innerHTML += 1; throw new Error('innerHTML was read'); }
  set innerHTML(_) { audit.innerHTML += 1; throw new Error('innerHTML was written'); }
  set outerHTML(_) { audit.innerHTML += 1; throw new Error('outerHTML was written'); }
  insertAdjacentHTML() { audit.innerHTML += 1; throw new Error('insertAdjacentHTML'); }
  get style() { audit.style += 1; throw new Error('an inline style'); }
  append(...kids) { for (const k of kids) this.childNodes.push(adopt(this, k)); }
  prepend(...kids) { this.childNodes.unshift(...kids.map((k) => adopt(this, k))); }
  replaceChildren(...kids) {
    for (const c of this.childNodes) c.parentNode = null;
    this.childNodes = [];
    this.append(...kids);
  }
  get children() { return this.childNodes.filter((c) => c instanceof Element); }
  addEventListener(type, fn) { this.listeners.push([type, fn]); audit.added += 1; }
  removeEventListener(type, fn) {
    const i = this.listeners.findIndex(([t, f]) => t === type && f === fn);
    if (i >= 0) { this.listeners.splice(i, 1); audit.removed += 1; }
  }
  dispatch(type) {
    const ev = { type, target: this, currentTarget: this, preventDefault() {} };
    return Promise.all(this.listeners.filter(([t]) => t === type).map(([, fn]) => fn(ev)));
  }
  focus() { document.activeElement = this; }
  scrollIntoView() {}
  closest(sel) { for (let e = this; e; e = e.parentElement) if (matches(e, sel)) return e; return null; }
  querySelectorAll(sel) { return all(this).filter((e) => e !== this && matchesPath(e, sel.trim().split(/\s+/), this)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] ?? null; }
  getElementsByTagName(tag) { return all(this).filter((e) => e !== this && e.localName === tag); }
}

const all = (root) => [root, ...root.childNodes.filter((c) => c instanceof Element).flatMap(all)];
function matches(el, compound) {
  const m = /^([a-zA-Z][\w-]*)?((?:[#.][\w-]+|\[[\w-]+(?:="[^"]*")?\])*)$/.exec(compound);
  assert.ok(m, `a selector this fake DOM reads: ${compound}`);
  if (m[1] && el.localName !== m[1]) return false;
  for (const [, kind, name, value] of m[2].matchAll(/([#.]|\[)([\w-]+)(?:="([^"]*)")?\]?/g)) {
    if (kind === '#' && el.id !== name) return false;
    if (kind === '.' && !el.classList.contains(name)) return false;
    if (kind === '[' && (!el.hasAttribute(name) || (value !== undefined && el.getAttribute(name) !== value))) return false;
  }
  return true;
}
function matchesPath(el, parts, top) {
  if (!matches(el, parts.at(-1))) return false;
  let rest = parts.slice(0, -1);
  for (let e = el.parentElement; e && rest.length && e !== top.parentElement; e = e.parentElement) {
    if (matches(e, rest.at(-1))) rest = rest.slice(0, -1);
  }
  return rest.length === 0;
}

class Document {
  constructor() {
    this.documentElement = new Element('html');
    this.head = new Element('head');
    this.body = new Element('body');
    this.documentElement.append(this.head, this.body);
    this.activeElement = null;
  }
  createElement(tag) { return new Element(String(tag).toLowerCase()); }
  createElementNS(ns, tag) { return new Element(tag, ns); }
  createTextNode(text) { return new Text(text); }
  getElementById(id) { return all(this.documentElement).find((e) => e.id === id) ?? null; }
  querySelector(sel) { return this.documentElement.querySelector(sel); }
  querySelectorAll(sel) { return this.documentElement.querySelectorAll(sel); }
}

// A parser for the small, well-formed pictures and pages of these fixtures: tags, attributes, text, comments.
const decode = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&');
class DOMParser {
  parseFromString(text, type) {
    const top = new Element('#root', null);
    const stack = [top];
    const nsOf = (tag, attrs, parent) => attrs.xmlns ?? (type === 'text/html' ? (tag === 'svg' || parent.namespaceURI === SVGNS ? SVGNS : HTMLNS) : parent.namespaceURI);
    const re = /<!--[\s\S]*?-->|<\?[\s\S]*?\?>|<!DOCTYPE[^>]*>|<\/([\w:-]+)\s*>|<([\w:-]+)((?:\s+[\w:-]+\s*=\s*(?:"[^"]*"|'[^']*'))*)\s*(\/?)>|([^<]+)/gi;
    let m, broken = false, at = 0;
    while ((m = re.exec(text))) {
      if (m.index !== at) broken = true;
      at = re.lastIndex;
      const parent = stack.at(-1);
      if (m[1]) { if (stack.length < 2 || stack.at(-1).localName !== m[1]) broken = true; else stack.pop(); }
      else if (m[2]) {
        const attrs = Object.fromEntries([...m[3].matchAll(/([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g)].map((a) => [a[1], decode(a[2] ?? a[3])]));
        const el = new Element(m[2], nsOf(m[2], attrs, parent));
        for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
        parent.append(el);
        if (!m[4] && !(type === 'text/html' && ['meta', 'link', 'br', 'img', 'hr'].includes(m[2]))) stack.push(el);
      } else if (m[5] && stack.length > 1) parent.append(decode(m[5]));
    }
    if (at !== text.length || (type !== 'text/html' && (stack.length !== 1 || top.children.length !== 1))) broken = true;
    const root = broken && type !== 'text/html' ? new Element('parsererror', HTMLNS) : top.children[0];
    if (broken && type !== 'text/html') top.replaceChildren(root);
    return { documentElement: root, getElementsByTagName: (t) => top.getElementsByTagName(t), querySelectorAll: (s) => top.querySelectorAll(s) };
  }
}
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
function serialize(node) {
  if (!(node instanceof Element)) return esc(node.textContent);
  const attrs = [...node.attrs].map(([k, v]) => ` ${k}="${esc(v)}"`).join('');
  return `<${node.localName}${attrs}>${node.childNodes.map(serialize).join('')}</${node.localName}>`;
}
class XMLSerializer {
  serializeToString(node) {
    const xmlns = node.namespaceURI === SVGNS && !node.hasAttribute('xmlns') ? ` xmlns="${SVGNS}"` : '';
    return serialize(node).replace(/^<(\w+)/, `<$1${xmlns}`);
  }
}

class FakeAudio {
  constructor() { this.destination = {}; this.closed = false; FakeAudio.made.push(this); }
  async decodeAudioData(bytes) { return { duration: bytes.byteLength / 8 }; }
  createBufferSource() { return { connect() {}, start() { this.started = true; }, stop() { this.stopped = true; }, onended: null }; }
  close() { this.closed = true; return Promise.resolve(); }
}
FakeAudio.made = [];

const fetched = [];
const contents = new Map();
Object.assign(globalThis, {
  Node, DOMParser, XMLSerializer, document: new Document(),
  window: { AudioContext: FakeAudio, addEventListener() {} },
  fetch: async (path) => {
    fetched.push(path);
    const body = contents.get(path);
    if (body === undefined) return { ok: false, status: 404 };
    return { ok: true, status: 200, text: async () => body, arrayBuffer: async () => new TextEncoder().encode(body).buffer };
  },
});

// The explorable runtime as the page imports it ('/artifacts/explorable.mjs'): a recorder with the runtime's shape.
globalThis.__models = { mounts: [], unmounts: 0 };
const RUNTIME = 'export function mount(el, spec) { const on = () => {}; el.addEventListener("input", on); '
  + 'el.append(document.createTextNode("model: " + spec.title)); globalThis.__models.mounts.push(spec.title); '
  + 'return { unmount() { el.removeEventListener("input", on); globalThis.__models.unmounts += 1; } }; }';
registerHooks({
  resolve(specifier, context, next) {
    if (specifier === '/artifacts/explorable.mjs') return { url: `data:text/javascript,${encodeURIComponent(RUNTIME)}`, shortCircuit: true };
    return next(specifier, context);
  },
});

// ---- the page's helpers, as console.js passes them to the "Made and kept" view --------------------------------------
class ApiError extends Error { constructor(status, message) { super(message); this.status = status; } }
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') el.className = value;
    else if (key === 'text') el.textContent = value;
    else if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? '' : String(value));
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : String(kid));
  }
  return el;
}
const rich = (text) => String(text ?? '').split(/`([^`]+)`/).map((part, i) => (i % 2 ? h('code', { text: part }) : part)).filter((x) => x !== '');
function table(caption, headers, rows) {
  const label = (col) => col.label ?? col;
  return h('div', { class: 'tablewrap', tabindex: '0', role: 'region', 'aria-label': caption },
    h('table', { role: 'table' }, h('caption', { class: 'vh', text: caption }),
      h('thead', {}, h('tr', {}, headers.map((c) => h('th', { scope: 'col', text: label(c) })))),
      h('tbody', {}, rows.map((r) => h('tr', {}, r.map((cell, i) => h('td', { 'data-label': headers[i] ? label(headers[i]) : null },
        cell instanceof Node ? cell : String(cell ?? '—'))))))));
}
const technical = (...kids) => h('details', { class: 'tech' }, h('summary', { text: 'Technical detail' }), ...kids);
const kv = (pairs) => h('dl', { class: 'kv' }, pairs.filter(Boolean).flatMap(([k, v]) => [h('dt', { text: k }), h('dd', {}, v instanceof Node ? v : String(v ?? '—'))]));
const badge = (text, tone) => h('span', { class: `badge ${tone}`, text });
const fmtBytes = (n) => (n < 1024 ? `${n} B` : `${(n / 1024).toFixed(1)} KiB`);
const helpers = { h, rich, table, technical, kv, badge, fmtBytes };

// ---- fixtures, shaped as the server sends them ---------------------------------------------------------------------
const T0 = 1_800_000_000;
const ID = (c) => `artifact-${c.repeat(32)}`;
const TASK = '0f1e2d3c-4b5a-4968-8776-655443322110';
const SVG_TEXT = `<svg xmlns="${SVGNS}" viewBox="0 0 10 10" onload="alert(1)"><title id="t">Calls</title>`
  + '<rect x="1" y="1" width="8" height="8" fill="url(#t)" style="fill:red"/><script>alert(2)</script>'
  + '<a href="javascript:alert(3)"><text x="1" y="9">mon</text></a></svg>';
const MADE_DOC = `<html><body><figure><svg xmlns="${SVGNS}" viewBox="0 0 4 4"><circle cx="2" cy="2" r="1"/></svg></figure></body></html>`;

function artifact(c, view, extra = {}) {
  const id = ID(c);
  return { id, view, label: `${view}.file`, origin: 'given', made: false, provenance: 'given by the owner', what: `a ${view} thing`,
    format: 'csv', media_type: 'text/csv', size: 52, created_at: T0, state: 'stored', flagged: false, from: [], from_more: false,
    notes: ['it has 5 rows'], note_kinds: ['read'], made_notes: [], check: null, relations: [], made_into: [], claim_label: 'the system’s claim',
    feedback: null, facts: [{ name: 'rows', value: 5, how: 'counted' }], export: `nsf artifact export ${id} FILE`, ...extra };
}
const made = (from) => ({ origin: 'made', made: true, provenance: 'made by the system', from, from_more: false });
const TABLE = { title: null, columns: [{ name: 'day', kind: 'text' }, { name: 'calls', kind: 'integer', unit: 'n' }],
  rows: [['mon', 120], ['tue', null]], n_rows: 5, n_columns: 2 };

function fixtures() {
  return {
    held: artifact('1', 'held', { held: 'held: it could not be checked for what you asked to forget', notes: [], note_kinds: [],
      facts: [{ name: 'size', value: 52, how: 'bytes stored' }], export: `nsf artifact forget ${ID('1')}  (or: nsf artifact release ${ID('1')})` }),
    svg: artifact('2', 'svg', { ...made([{ id: ID('3'), label: 'week.csv' }]), media_type: 'image/svg+xml', format: 'svg',
      why: ['A chart of calls', '  because it is a series'], check: { ok: true, failed: [], warnings: ['one warning'] },
      feedback: { mode: 'record', forms: [{ form: 'chart_bar', label: 'a bar chart' }] } }),
    table: artifact('3', 'table', { table: TABLE }),
    document: artifact('4', 'document', { ...made([]), media_type: 'text/html', format: 'html',
      document: { blocks: [{ kind: 'heading', level: 1, text: 'Calls' }, { kind: 'paragraph', text: 'Mondays are busy.' },
        { kind: 'list_item', text: 'one' }, { kind: 'list_item', text: 'two' }, { kind: 'figure', figure: 0, text: 'Calls by day' },
        { kind: 'table', text: 'Days', table: TABLE }, { kind: 'code', text: 'x = 1' }, { kind: 'note', text: 'a note' }], n_blocks: 9 } }),
    sound: artifact('5', 'sound', { ...made([]), media_type: 'audio/wav', format: 'wav', sound: { seconds: 1, channels: 1, rate_hz: 8000 },
      made_notes: ['Listen for the pitch rising.'] }),
    explorable: artifact('6', 'explorable', { ...made([]), media_type: 'text/html', spec: { title: 'Spring', spec: 'explorable.model' } }),
    raster: artifact('7', 'raster', { media_type: 'image/png', format: 'png', raster: { width: 4, height: 3 } }),
    unknown: artifact('8', 'facts', { format: 'unknown', unread: 'nothing here can read this format',
      facts: [{ name: 'size', value: 52, how: 'bytes stored' }, { name: 'column', value: { column: 'calls', kind: 'number', missing: 0, count: 5, min: 75, max: 130, mean: 100 }, how: 'measured' }] }),
    report: { kind: 'report', task: { id: TASK, objective: 'Why are Mondays busy?', origin_label: 'Owner console', status: 'completed',
      created_at: T0, finished_at: T0 + 60, result: { sources: [{ url: 'https://example.org' }], answer: [{ text: 'Because.' }],
        reasoning: { generated_by: 'model:local', answer: [{ text: 'Mondays follow the weekend.' }] } } } },
    knowledge: { kind: 'knowledge', knowledge: { id: 7, statement: 'Mondays are busy.', status: 'accepted', provenance: 'verified_conclusion',
      contested: false, stale: false, sources: [{ url: 'https://example.org' }, { url: 'https://example.net' }], first_verified_at: T0, last_verified_at: T0 + 5 } },
    graph: { kind: 'graph', graph: { id: 3, context: 'calls', origin: 'learner', status: 'candidate', created_at: T0,
      lineage: [{ dataset_id: 1, role: 'train', deleted: false }, { dataset_id: 2, role: 'validation', deleted: true }] } },
  };
}
contents.set(`/api/artifacts/${ID('2')}/content`, SVG_TEXT);
contents.set(`/api/artifacts/${ID('4')}/content`, MADE_DOC);
contents.set(`/api/artifacts/${ID('5')}/content`, 'RIFFWAVE');

// ---- the registry against the architecture's table -----------------------------------------------------------------
const W = await import('../../src/neuroscifi/console/web/workspace.mjs');
const A = await import('../../src/neuroscifi/console/web/artifacts.mjs');
const doc = readFileSync(new URL('docs/ui/PRESENCE_ARCHITECTURE.md', ROOT), 'utf8');
const section = doc.slice(doc.indexOf('### 8.2 The registry'), doc.indexOf('### 8.3'));
const documented = Object.fromEntries([...section.matchAll(/^\| `(\w+)` \|[^\n]*\| `(\w+)`[^|\n]*\|$/gm)].map((m) => [m[1], m[2]]));
eq(Object.keys(documented).sort(), ['document', 'explorable', 'graph', 'held', 'knowledge', 'raster', 'report', 'sound', 'svg', 'table', 'unknown'],
  'the kinds the architecture lists, knowledge and graph included');
eq(W.kinds().sort(), Object.keys(documented).sort(), 'the registry has exactly the documented kinds');
const constLayouts = (src) => [...src.matchAll(/'(\w+)'/g)].map((m) => m[1]);
eq([...W.LAYOUTS], constLayouts(/LAYOUTS = Object\.freeze\(\[([^\]]+)\]\)/.exec(section)[1]), 'the layouts are the documented ones');
eq([...W.PROVENANCE_CLASSES], constLayouts(/PROVENANCE_CLASSES = Object\.freeze\(\[([^\]]+)\]\)/.exec(section)[1]), 'the classes are the documented ones');
// The API as section 8.2 writes it: the module's exports, the presenter's fields, what mount() returns, ctx.
const api = /```js\n([\s\S]*?)```/.exec(section)[1];
eq(Object.keys(W).sort(), [...api.matchAll(/^export (?:function|const) (\w+)/gm)].map((m) => m[1]).sort(), 'the module exports exactly the documented API');
const fields = (re) => re.exec(section)[1].split(',').map((s) => s.trim()).sort();
eq(Object.keys(W.presenterFor(null)).sort(), fields(/presenterFor\(item\);\s*\/\/ \{([^}]+)\}/), 'presenterFor returns the documented fields');
eq(fields(/register\(kind, \{ ([^}]+) \}\)/), ['actions', 'exportHint', 'layout', 'provenance', 'render', 'title'], 'register takes the documented spec');
eq(Object.keys(W.presenterFor(null).mount({ append() {} }, null, { ...helpers })).sort(), fields(/returns\s+`\{([^}]+)\}`/), 'mount returns the documented fields');
eq(Object.keys(W.presenterFor(null).provenance).sort(), fields(/`provenance` is `\{([^}]+)\}`/), 'provenance has the documented fields');
eq(Object.keys(W.presenterFor({ kind: 'graph', graph: { id: 1 } }).exportHint[0]).sort(), fields(/`exportHint` is a list of `\{([^}]+)\}`/), 'an export hint has the documented fields');
const FIX = fixtures();
eq(Object.keys(FIX).sort(), Object.keys(documented).sort(), 'a fixture per documented kind');
for (const [kind, layout] of Object.entries(documented)) {
  const p = W.presenterFor(FIX[kind]);
  eq([p.kind, p.layout], [kind, layout], `${kind} selects its presenter and layout`);
  ok(W.LAYOUTS.includes(p.layout) && W.PROVENANCE_CLASSES.includes(p.provenance.cls), `${kind}: a known layout and class`);
  ok(Object.isFrozen(p) && Object.isFrozen(p.provenance) && Object.isFrozen(p.exportHint), `${kind}: the description is frozen`);
}
const compare = structuredClone(FIX.report);
compare.task.result.comparison = { items: ['A', 'B'], rows: [{ aspect: 'cost' }] };
eq(W.presenterFor(compare).layout, 'compare', 'a report with a comparison is laid out to compare');

// The server's kind decides, never the file's name; an artifact view counts only with a real artifact id.
eq(W.presenterFor({ ...FIX.table, label: 'picture.svg', media_type: 'image/svg+xml' }).kind, 'table', 'kind, not name');
eq(W.presenterFor({ label: 'picture.svg', media_type: 'image/svg+xml' }).kind, 'unknown', 'no kind: never guessed');
eq(W.presenterFor({ ...FIX.svg, id: '../../api/self' }).kind, 'unknown', 'an artifact view without an artifact id');
eq(W.presenterFor({ ...FIX.svg, kind: 'table' }).kind, 'svg', 'an item cannot name an artifact kind: the server’s view decides');
for (const k of ['held', 'svg', 'table', 'document', 'sound', 'explorable', 'raster']) {
  eq(W.presenterFor({ ...FIX.svg, view: undefined, kind: k }).kind, 'unknown', `an item naming itself ${k} is not drawn as one`);
}
for (const k of ['report', 'knowledge', 'graph']) eq(W.presenterFor({ ...FIX[k], kind: k }).kind, k, `an item may name itself ${k}`);
for (const odd of [null, undefined, 7, 'svg', [], {}, { kind: 'video' }, { kind: '__proto__' }, { kind: 'constructor' }, { view: 'toString', id: ID('9') },
  { view: 'svg', id: ` ${ID('9')}` }, { view: 'svg', id: `${ID('9')}/../../self` }, { view: 'svg', id: `x${ID('9')}` }, { view: 'svg', id: ID('9').toUpperCase() }, { view: 'svg', id: [ID('9')] }]) {
  eq(W.presenterFor(odd).kind, 'unknown', `an unknown kind: ${JSON.stringify(odd)}`);
}
ok((() => { try { W.register('svg', { layout: 'reading' }); return false; } catch { return true; } })(), 'register refuses to replace a kind');
eq(W.presenterFor(FIX.svg).layout, 'gallery', 'and the kind keeps its presenter');
// The reviewer's two inputs: an id that is not the server's never reaches a viewer, a reader or a command.
for (const bad of [{ kind: 'held', id: 'x; rm -rf ~', held: 'held: …' }, { kind: 'svg', id: '../../web/tasks' },
  { view: 'held', id: 'x; rm -rf ~', held: 'held: …' }, { view: 'svg', id: '../../web/tasks', label: 'p.svg' }]) {
  const { calls, ctx } = fakeCtx();
  const m = W.presenterFor(bad).mount(document.createElement('div'), bad, ctx);
  await m.ready;
  eq([m.node.dataset.kind, calls], ['unknown', []], `nothing is read for ${JSON.stringify(bad)}`);
  ok(!/rm -rf|web\/tasks|null/.test(m.node.textContent) && m.node.textContent.includes('There is no command to keep a copy of it.'), `nor shown: ${m.node.textContent}`);
}
// mount() draws the item it is given, by that item's kind: a table whose fresher copy is now held shows the hold notice.
{
  const fresh = { ...structuredClone(FIX.held), id: ID('3'), label: 'table.file' };
  const m = W.presenterFor(FIX.table).mount(document.createElement('div'), fresh, fakeCtx().ctx);
  await m.ready;
  ok(m.node.dataset.kind === 'held' && m.node.textContent.includes('Nothing of it is read or shown until you decide')
    && !m.node.textContent.includes('Cannot read'), 'a fresher copy of another kind is drawn as its own kind');
  eq(m.node.querySelectorAll('.ws-command').map((c) => c.textContent), [`nsf artifact forget ${ID('3')}`, `nsf artifact release ${ID('3')}`], 'with its own commands');
}

// ---- export, named as the command line names it --------------------------------------------------------------------
const commands = (item) => W.presenterFor(item).exportHint.map((x) => x.command);
eq(commands(FIX.table), [`nsf artifact export ${ID('3')} FILE`], 'an artifact is written to a file by its command');
eq(W.presenterFor(FIX.held).exportHint, [{ words: 'To remove it:', command: `nsf artifact forget ${ID('1')}` },
  { words: 'To end the hold:', command: `nsf artifact release ${ID('1')}` }], 'a held file: forget and release, two commands');
for (const kind of Object.keys(FIX)) {
  for (const x of W.presenterFor(FIX[kind]).exportHint) ok(/^nsf [a-z]+ [a-z]+( [\w-]+)*$/.test(x.command), `${kind}: one command, nothing else: ${x.command}`);
}
eq(commands(FIX.unknown), [`nsf artifact export ${ID('8')} FILE`], 'what cannot be shown: its export command');
eq(commands(FIX.report), [`nsf web show ${TASK}`], 'a report is printed by nsf web show');
eq(commands(FIX.graph), ['nsf graph show 3', 'nsf graph export 3 FILE'], 'a graph is printed or written by its commands');
eq(commands(FIX.knowledge), ['nsf web knowledge'], 'knowledge is listed by its command');
eq(commands({ kind: 'video' }), [], 'nothing to export: no command is made up');
eq(commands({ ...FIX.report, task: { ...FIX.report.task, id: 'x; rm -rf ~' } }), [], 'a command is built only from a real id');
eq(commands({ ...FIX.report, task: { ...FIX.report.task, id: `${TASK}; rm -rf ~` } }), [], 'and a real id with more after it is not one');
eq(commands({ ...FIX.report, task: { ...FIX.report.task, id: `x${TASK}` } }), [], 'nor with more before it');
eq(commands({ ...FIX.graph, graph: { ...FIX.graph.graph, id: '3 && echo' } }), [], 'a graph command only from a revision number');
for (const kind of Object.keys(FIX)) {
  for (const x of W.presenterFor(FIX[kind]).exportHint) ok(/^nsf (artifact|web|graph) /.test(x.command) && x.words.endsWith(':'), `${kind}: ${x.command}`);
}

// ---- provenance: from real fields, in today's words; none recorded is said plainly -----------------------------------
const prov = (item) => W.presenterFor(item).provenance;
eq(A.MADE_WORDS, 'Made by NeuroSciFi, not evidence', 'the made label keeps its exact words');
eq(A.GIVEN_WORDS, 'Given by you', 'the given label keeps its words');
eq(prov(FIX.svg), { cls: 'made', words: A.MADE_WORDS, source: 'Made from week.csv', when: T0 }, 'a made file');
eq(prov(FIX.table), { cls: 'owner', words: A.GIVEN_WORDS, source: null, when: T0 }, 'a file you gave');
eq(prov(FIX.report), { cls: 'inferred', words: 'Model-written summary', source: `Research task ${TASK} (Owner console)`, when: T0 + 60 }, 'a model-written report');
const report = (result) => prov({ kind: 'report', task: { ...FIX.report.task, result } });
eq(report({ sources: [{}], reasoning: { generated_by: 'template', answer: [] } }).words, 'Extractive summary (template)', 'a template answer');
eq(report({ sources: [{}] }), { cls: 'unknown', words: 'Answer', source: `Research task ${TASK} (Owner console)`, when: T0 + 60 },
  'no reasoning block: the heading today’s page uses, not a class it cannot show');
eq(report({ sources: [{}], reasoning: { generated_by: 'model:x', answer: 'abc' } }).words, 'Extractive summary (template)', 'an answer that is not a list is not a model’s');
eq(report({ sources: [], reasoning: { generated_by: 'model:x', answer: [{}] } }).cls, 'unsupported', 'no sources read');
eq(report({ sources: 'abc', reasoning: { generated_by: 'model:x', answer: [{}] } }).words, 'No sources were read.', 'sources that are not a list were not read');
eq(report({ sources: { length: 2 }, reasoning: { generated_by: 'model:x', answer: [{}] } }).words, 'No sources were read.', 'nor an object with a length');
eq(report(null), { cls: 'unknown', words: 'Not established', source: `Research task ${TASK} (Owner console)`, when: null }, 'no report yet');
eq(prov(FIX.knowledge), { cls: 'verified', words: 'Last verified', source: 'From 2 sources', when: T0 + 5 }, 'accepted knowledge');
const know = (patch) => prov({ kind: 'knowledge', knowledge: { ...FIX.knowledge.knowledge, ...patch } });
eq(know({ status: 'provisional' }).cls, 'inferred', 'provisional knowledge is not called verified');
eq(know({ contested: true }).words, 'Contested', 'contested knowledge');
eq(know({ stale: true }).words, 'Stale', 'stale knowledge');
eq(know({ provenance: 'user_asserted' }), { cls: 'owner', words: 'Asserted by you', source: null, when: T0 }, 'your assertion');
eq(know({ sources: 'abc' }).source, 'no sources recorded', 'sources that are not a list are not counted');
// Every status × provenance of the schema (instance/schema.py, web_knowledge), with and without contested and stale.
{
  const schema = readFileSync(new URL('src/neuroscifi/instance/schema.py', ROOT), 'utf8');
  const table = schema.slice(schema.indexOf('CREATE TABLE web_knowledge('));
  const values = (re) => [...re.exec(table)[1].matchAll(/'(\w+)'/g)].map((m) => m[1]);
  const statuses = values(/status TEXT NOT NULL CHECK\(status IN \(([^)]+)\)\)/);
  const provenances = values(/CHECK\(provenance IN \(([^)]+)\)\)/);
  eq(statuses.sort(), ['accepted', 'archived', 'provisional', 'rejected', 'stale', 'superseded'], 'the schema’s knowledge statuses');
  eq(provenances.sort(), ['user_asserted', 'verified_conclusion'], 'the schema’s knowledge provenance values');
  const ENDED = { rejected: 'Rejected', superseded: 'Replaced by a newer version', archived: 'Archived' };
  const expected = (status, provenance, contested, stale) => {
    if (ENDED[status]) return ['unsupported', ENDED[status]];
    if (!provenances.includes(provenance)) return ['unknown', 'Not established'];
    if (contested) return ['unsupported', 'Contested'];
    if (stale || status === 'stale') return ['unsupported', 'Stale'];
    if (provenance === 'user_asserted') return ['owner', 'Asserted by you'];
    if (status === 'accepted') return ['verified', 'Last verified'];
    return status === 'provisional' ? ['inferred', 'Last checked against sources'] : ['unknown', 'Not established'];
  };
  for (const status of [...statuses, 'unheard-of', undefined]) {
    for (const provenance of [...provenances, 'fetched', undefined]) {
      for (const contested of [false, true]) {
        for (const stale of [false, true]) {
          const p = know({ status, provenance, contested, stale });
          eq([p.cls, p.words], expected(status, provenance, contested, stale), `knowledge ${status} / ${provenance} / contested ${contested} / stale ${stale}`);
          ok(p.cls !== 'verified' || (status === 'accepted' && provenance === 'verified_conclusion' && !contested && !stale), 'verified means accepted, not stale, not contested');
        }
      }
    }
  }
}
eq(prov(FIX.graph).source, 'Lineage: train #1, validation #2 (deleted)', 'a learned graph names its lineage');
for (const lineage of [[null], [7, 'x'], 'abc', { length: 1 }, null]) {
  let p;
  ok((() => { try { p = prov({ kind: 'graph', graph: { ...FIX.graph.graph, lineage } }); return true; } catch { return false; } })(), `malformed lineage never throws: ${JSON.stringify(lineage)}`);
  eq([p.cls, p.source], ['inferred', 'source not recorded'], 'and is said not recorded');
}
eq(prov({ ...FIX.svg, from: 'week.csv' }).source, null, 'a made file whose sources are not a list names none');
eq(prov({ kind: 'graph', graph: { ...FIX.graph.graph, origin: 'founding' } }).cls, 'unknown', 'a founding graph: maker not recorded');
const none = { cls: 'unknown', words: 'Not established', source: 'source not recorded', when: null };
for (const bare of [{ ...FIX.table, origin: undefined, made: undefined }, { kind: 'report' }, { kind: 'knowledge', knowledge: { statement: 's' } },
  { kind: 'graph', graph: { id: 1 } }, { kind: 'video' }, { ...FIX.table, origin: 'fetched', made: false }]) {
  eq(prov(bare), none, `no provenance recorded is said so: ${JSON.stringify(bare).slice(0, 60)}`);
}
// Section 8.3's rows, read from the document: every class and its words is what some item gets, and back.
{
  const rows = doc.slice(doc.indexOf('### 8.3'), doc.indexOf('### 8.4'));
  const documentedWords = [...rows.matchAll(/^\| `(\w+)` \|[^|\n]*\|([^|\n]*)\|$/gm)]
    .flatMap(([, cls, words]) => [...words.matchAll(/"([^"]+)"/g)].map((m) => `${cls}: ${m[1]}`));
  ok(rows.includes("`origin == 'given'`") && rows.includes('`fetched`'), 'the owner row reads origin == given; fetched is said');
  const samples = [FIX.knowledge, FIX.table, know({ provenance: 'user_asserted' }), FIX.svg, FIX.report, know({ status: 'provisional' }), FIX.graph,
    report({ sources: [] }), report({ sources: [{}], reasoning: { generated_by: 'template', answer: [] } }), know({ contested: true }), know({ stale: true }),
    know({ status: 'rejected' }), know({ status: 'superseded' }), know({ status: 'archived' }), report({ sources: [{}] }), { kind: 'video' },
    { ...FIX.table, origin: 'fetched' }, { kind: 'graph', graph: { ...FIX.graph.graph, origin: 'founding' } }];
  const given = [...new Set(samples.map((s) => (s.cls ? s : prov(s))).map((p) => `${p.cls}: ${p.words}`))];
  eq(given.sort(), [...new Set(documentedWords)].sort(), 'the provenance rows of section 8.3 are what is built');
  for (const p of samples.map((s) => (s.cls ? s : prov(s)))) ok(W.PROVENANCE_CLASSES.includes(p.cls), `a known class: ${p.cls}`);
}

// ---- mounting, with hostile words ----------------------------------------------------------------------------------
const HOSTILE = ['<img src=x onerror=alert(1)>', 'javascript:alert(1)', '\u202egnp.exe', 'x'.repeat(100_000), '"><script>alert(4)</script>'];
function hostile(kind) {
  const x = structuredClone(FIX[kind]);
  const word = HOSTILE.join(' ');
  if (x.task) { x.task.objective = word; x.task.origin_label = HOSTILE[0] + HOSTILE[2]; }
  else if (x.knowledge) x.knowledge.statement = word;
  else if (x.graph) { x.graph.context = word; x.graph.lineage[0].role = HOSTILE[2]; }
  else {
    Object.assign(x, { label: word, what: HOSTILE[0], unread: HOSTILE[4], held: x.held && `held: ${HOSTILE[0]}` });
    x.from = x.from.map((s) => ({ ...s, label: HOSTILE[0] + HOSTILE[2] }));
    x.notes = [HOSTILE[1]];
    x.facts = [...x.facts, { name: 'title', value: HOSTILE[4], how: HOSTILE[1] }];
    if (x.table) x.table.rows = [[HOSTILE[0], 1], [HOSTILE[1], 2]];
    if (x.document) x.document.blocks = x.document.blocks.map((b) => ({ ...b, text: HOSTILE[0] }));
    if (x.sound) x.made_notes = [`listen ${HOSTILE[0]}`];
    if (x.spec) x.spec.title = HOSTILE[0];
  }
  return x;
}

function fakeCtx() {
  const calls = [];
  const draw = {
    report: (t, w) => [w.h('h3', { text: 'Answer' }), w.h('p', { text: t.objective }), w.h('button', { type: 'button', onclick: () => {}, text: 'Cancel' })],
    knowledge: (k, w) => w.h('article', {}, w.h('h2', { text: k.statement }), w.h('button', { type: 'button', onclick: () => {}, text: 'Accept' })),
    graph: (g, w) => w.h('p', { text: `context ${g.context}` }),
  };
  return { calls, ctx: { ...helpers, draw,
    content: async (id, kind) => { calls.push(['content', id, kind]); const s = contents.get(`/api/artifacts/${id}/content`) ?? ''; return kind === 'bytes' ? new TextEncoder().encode(s).buffer : s; },
    image: async (id) => { calls.push(['image', id]); return { url: '/artifact-image/tok-1' }; },
    explorable: async () => { calls.push(['explorable']); return import('/artifacts/explorable.mjs'); } } };
}

const elements = (root) => all(root);
const texts = (root) => {
  const out = [];
  const walk = (n) => { if (n instanceof Text) out.push(n.nodeValue); else n.childNodes.forEach(walk); };
  walk(root);
  return out;
};
const READS = { svg: [['content', ID('2'), 'text']], document: [['content', ID('4'), 'text']], raster: [['image', ID('7')]], explorable: [['explorable']] };

for (const kind of Object.keys(FIX)) {
  for (const item of [FIX[kind], hostile(kind)]) {
    const before = { ...audit };
    fetched.length = 0;
    const root = document.createElement('div');
    document.body.append(root);
    const { calls, ctx } = fakeCtx();
    const p = W.presenterFor(item);
    const m = p.mount(root, item, ctx);
    await m.ready;
    const frame = root.childNodes[0];
    eq(root.childNodes.length, 1, `${kind}: one frame`);
    ok(frame === m.node && frame.localName === 'article' && frame.dataset.kind === kind && frame.dataset.layout === p.layout, `${kind}: the frame says its kind and layout`);
    const line = frame.childNodes[0];
    ok(line.classList.contains('ws-provenance') && line.dataset.provenance === p.provenance.cls, `${kind}: the provenance line comes first`);
    ok(line.textContent.startsWith(p.provenance.words) && p.provenance.words.length > 0, `${kind}: it says ${p.provenance.words}`);
    if (p.provenance.source) ok(line.textContent.includes(p.provenance.source), `${kind}: and where it came from`);
    ok(frame.querySelector('.ws-title').textContent === p.title, `${kind}: the title is text, whole`);
    const exportText = frame.querySelector('.ws-export').textContent;
    for (const x of p.exportHint) ok(exportText.includes(`${x.words} ${x.command}`), `${kind}: the export command is shown`);
    ok(frame.querySelectorAll('.ws-command').every((c) => c.localName === 'code'), `${kind}: commands are code to copy`);
    for (const el of elements(frame)) {
      ok(!el.hasAttribute('style') && ![...el.attrs.keys()].some((a) => /^on/i.test(a)), `${kind}: no style or on* attribute on ${el.localName}`);
      for (const a of ['href', 'src', 'xlink:href']) ok(!/javascript:/i.test(el.getAttribute(a) ?? ''), `${kind}: no javascript: address`);
      ok(!['script', 'iframe', 'object', 'embed', 'foreignObject'].includes(el.localName), `${kind}: no ${el.localName}`);
    }
    const imgs = frame.getElementsByTagName('img');
    ok(imgs.length === (kind === 'raster' ? 1 : 0) && imgs.every((i) => i.getAttribute('src') === '/artifact-image/tok-1'), `${kind}: the only picture is the minted one`);
    if (item !== FIX[kind]) {
      const all_ = texts(frame).join('\n');
      ok(HOSTILE.some((w) => all_.includes(w)), `${kind}: hostile words appear as text`);
      if (p.title !== 'No name recorded') ok(p.title.includes(HOSTILE[3]) && texts(frame).includes(p.title), `${kind}: a very long title stays whole, as text`);
    }
    eq(audit.innerHTML - before.innerHTML, 0, `${kind}: nothing built by innerHTML`);
    eq(audit.style - before.style, 0, `${kind}: no inline style`);
    eq(fetched, [], `${kind}: the presenter never fetches`);
    eq(calls, READS[kind] ?? [], `${kind}: what it read came through ctx`);
    for (const s of [p.title, p.provenance.source ?? '']) ok(!/[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/.test(s), `${kind}: no control or direction character in ${s.slice(0, 40)}`);
    if (kind === 'sound') {
      document.documentElement.dataset.artifactAudio = 'the page’s own';
      const play = frame.querySelector('.art-sound button.primary');
      ok(!play.id && !frame.querySelector('[id]'), 'sound: no page id inside a presenter');
      await play.dispatch('click');
      ok(frame.querySelector('.art-sound .msg').textContent.startsWith('Playing ('), 'sound: it plays');
      eq(calls.at(-1), ['content', ID('5'), 'bytes'], 'sound: the bytes came through ctx');
      eq([frame.dataset.audio, document.documentElement.dataset.artifactAudio], ['playing', 'the page’s own'], 'sound: the frame says it plays, the page’s attribute is left alone');
      await frame.querySelectorAll('.art-sound button').find((b) => b.textContent === 'Stop').dispatch('click');
      eq([frame.querySelector('.art-sound .msg').textContent, frame.dataset.audio], ['Stopped.', 'stopped'], 'sound: Stop says it stopped');
      await play.dispatch('click');
    }
    const added = audit.added - before.added;
    m.dispose();
    eq(root.childNodes.length, 0, `${kind}: dispose removes the frame`);
    ok(elements(frame).every((el) => el.listeners.length === 0), `${kind}: dispose removes every listener`);
    eq(audit.removed - before.removed, added, `${kind}: as many removed as added`);
    if (kind === 'sound') {
      ok(FakeAudio.made.at(-1).closed && frame.dataset.audio === 'stopped', 'sound: dispose stops it');
      eq(document.documentElement.dataset.artifactAudio, 'the page’s own', 'sound: and leaves the page’s attribute alone');
    }
    if (kind === 'explorable') ok(globalThis.__models.unmounts > 0, 'explorable: dispose unmounts the model');
    m.dispose();
    root.remove();
  }
}

// What the frame says in today's words for each kind's body.
{
  const show = async (item) => {
    const root = document.createElement('div');
    const m = W.presenterFor(item).mount(root, item, fakeCtx().ctx);
    await m.ready;
    return { text: m.node.textContent, m };
  };
  let r = await show(FIX.unknown);
  ok(r.text.includes(`Nothing here can read this format. This view cannot show it; what could be measured is listed below. To look at it elsewhere: nsf artifact export ${ID('8')} FILE.`), 'the existing “cannot show it” sentence');
  ok(r.text.includes('Technical detail') && r.text.includes('calls: numbers, none missing'), 'and what was measured is listed below it');
  r = await show({ kind: 'video', id: ID('9') });
  ok(r.text.includes('This view cannot show it.') && r.text.includes(`To look at it elsewhere: nsf artifact export ${ID('9')} FILE.`), 'an unknown kind: cannot show it, with the command');
  ok(!r.text.includes('listed below'), 'and it does not promise a list it does not draw');
  r = await show({ kind: 'video' });
  ok(r.text.includes('This view cannot show it.') && r.text.includes('There is no command to keep a copy of it.'), 'no command: said so');
  r = await show(FIX.held);
  ok(r.text.includes('Nothing of it is read or shown until you decide'), 'held: the hold notice');
  ok(!r.text.includes('nsf artifact export') && !r.text.includes('Technical detail'), 'held: nothing of it is offered for writing out or measured');
  r = await show(FIX.table);
  ok(r.text.includes('Showing 2 of 5 rows.') && r.text.includes('calls (n)'), 'table: today’s table');
  const body = r.m.node.querySelector('.ws-body').textContent;
  ok(body.includes('Technical detail') && body.includes(`To write it to a file: nsf artifact export ${ID('3')} FILE.`), 'table: what was measured, under it');
  const title = r.m.node.querySelector('.ws-title');
  ok(title.getAttribute('dir') === 'auto', 'the title is isolated from the text around it (right-to-left marks)');
  r = await show(FIX.svg);
  ok(r.text.includes('Left out for safety:') && r.m.node.getElementsByTagName('svg').length === 1, 'svg: rebuilt through the allow-list, with what was left out');
  r = await show(FIX.document);
  ok(r.text.includes('Showing 8 of 9 parts.') && r.m.node.getElementsByTagName('circle').length === 1, 'document: blocks and its made figure');
  r = await show(FIX.explorable);
  ok(r.text.includes('model: Spring'), 'explorable: mounted by the runtime');
  r.m.dispose();
  const drawnBy = (m) => m.node.querySelector('.ws-body').textContent;
  r = await show(FIX.report);
  ok(drawnBy(r.m) === 'AnswerWhy are Mondays busy?Cancel' && r.text.includes('To print it in a terminal:'), 'report: the page’s report renderer');
  r = await show(FIX.knowledge);
  eq(drawnBy(r.m), 'Mondays are busy.Accept', 'knowledge: the page’s knowledge renderer');
  r = await show({ ...FIX.graph, kind: 'graph' });
  ok(r.text.includes('Revision #3 · context calls'), 'graph: today’s heading words');
  eq(drawnBy(r.m), 'context calls', 'graph: the page’s graph renderer');
  const bare = W.presenterFor(FIX.knowledge).mount(document.createElement('div'), FIX.knowledge, { ...helpers });
  await bare.ready;
  ok(bare.node.textContent.includes('This view cannot show it.'), 'a kind whose renderer the page did not give: cannot show it');
  const lost = W.presenterFor(FIX.svg).mount(document.createElement('div'), FIX.svg, { ...helpers });
  await lost.ready;
  ok(lost.node.textContent.includes('It could not be shown here: this view was not given a way to read it'), 'no reader given: said so');
  const bad = W.presenterFor(FIX.raster).mount(document.createElement('div'), FIX.raster, { ...helpers, image: async () => ({ url: 'javascript:alert(1)' }) });
  await bad.ready;
  ok(bad.node.getElementsByTagName('img').length === 0 && bad.node.textContent.includes('It could not be shown here'), 'a picture address that is not this console’s is refused');
}

// A presenter disposed while it reads draws nothing afterwards.
{
  let release;
  const held = new Promise((r) => { release = r; });
  const { ctx } = fakeCtx();
  const root = document.createElement('div');
  const m = W.presenterFor(FIX.explorable).mount(root, FIX.explorable, { ...ctx, explorable: async () => { await held; return import('/artifacts/explorable.mjs'); } });
  const mounts = globalThis.__models.mounts.length;
  await Promise.resolve(); await Promise.resolve();
  m.dispose();
  release();
  await m.ready;
  eq(globalThis.__models.mounts.length, mounts, 'a model is not mounted after dispose');
  eq(root.childNodes.length, 0, 'and nothing comes back');
  let free;
  const reading = new Promise((r) => { free = r; });
  const d = W.presenterFor(FIX.document).mount(root, FIX.document, { ...ctx, content: async () => { await reading; return MADE_DOC; } });
  d.dispose();
  free();
  await d.ready;
  eq(d.node.getElementsByTagName('svg').length, 0, 'a made document’s figures are not drawn after dispose');
  let minted;
  const minting = new Promise((r) => { minted = r; });
  const calls = [];
  const pic = W.presenterFor(FIX.raster).mount(root, FIX.raster, { ...ctx, image: async (id) => { calls.push(id); await minting; return { url: '/artifact-image/tok-late' }; } });
  await Promise.resolve(); await Promise.resolve();
  eq(calls, [ID('7')], 'the picture is being minted');
  pic.dispose();
  minted();
  await pic.ready;
  eq(pic.node.getElementsByTagName('img').length, 0, 'no picture is drawn once its frame is taken away');
  const early = W.presenterFor(FIX.raster).mount(root, FIX.raster, { ...ctx, image: async (id) => { calls.push(id); return { url: '/artifact-image/tok-early' }; } });
  early.dispose();
  await early.ready;
  eq([calls.length, early.node.getElementsByTagName('img').length], [1, 0], 'nor is an address minted for a frame taken away before it drew');
}

// present() and leave(): the architecture's page-level calls.
{
  const pane = document.createElement('section');
  const { ctx } = fakeCtx();
  await W.present(FIX.table, pane, ctx);
  eq([pane.dataset.layout, pane.childNodes.length], ['wide', 1], 'present sets the pane’s layout and draws');
  await W.present(FIX.document, pane, ctx);
  eq([pane.dataset.layout, pane.childNodes.length, pane.childNodes[0].dataset.kind], ['reading', 1, 'document'], 'the next replaces it');
  W.leave();
  eq([pane.childNodes.length, pane.hasAttribute('data-layout')], [0, false], 'leave() takes it away, and its layout');
  W.leave();
  eq(pane.childNodes.length, 0, 'leave() twice is harmless');
}

// ---- the "Made and kept" page draws each kind exactly as before ----------------------------------------------------
// Digests of #h-artifact and #artifactPane after opening each fixture (and after Play, then Stop, for the sound) with
// the module of 689efe7; regenerate only for a change of the page that is meant (NSF_PRINT_PAGE=1 prints them).
const PAGE_DIGESTS = {
  held: 'f6f596e1d10f125ac053d0c1',
  svg: 'b80a82891f4c26d5c0d66776',
  table: 'b28a7d03d7a1ddb5cf401d2d',
  document: '85a94112b7ee164275d4519f',
  sound: '6fa06b702f3e436cebfc7d03',
  'sound playing': '597a4e173660e0376e525279',
  'sound stopped': '0199f84dffc6a05cb65be9d5',
  explorable: 'b76b41d01dcfff00becc17c6',
  raster: '1601f8141833a5d6fd0e8124',
  facts: 'df15bdd27f2acab3a1acc4f5',
};
{
  for (const id of ['artifactList', 'artifactCounts', 'artPrev', 'artNext', 'artPager', 'uploadBox', 'uploadOff', 'artifactPane', 'h-artifact',
    'makeForm', 'refreshArtifacts', 'uploadFile', 'uploadPick', 'makeChosen', 'makeBtn', 'makeRequest', 'artifactStatus']) {
    document.body.append(h(id === 'h-artifact' ? 'h2' : 'div', { id }));
  }
  const fix = fixtures();
  const items = Object.values(fix).filter((x) => x.view);
  const api = async (method, path) => {
    if (path === '/api/artifacts?page=0') return { items, counts: { given: 4, made: 4 }, more: false, upload: false, max_bytes: 1 << 20 };
    const detail = items.find((x) => path === `/api/artifacts/${x.id}`);
    if (detail) return structuredClone(detail);
    if (path.endsWith('/image')) return { url: '/artifact-image/tok-page' };
    throw new ApiError(404, 'unknown route');
  };
  const pageCtx = { ...helpers, api, load: async (_, __, fn) => fn(), act: async () => {}, say: () => {}, errorText: (e) => e.message,
    confirmAction: async () => false, ago: () => 'within the last hour', ApiError, empty: (t) => h('p', { class: 'empty', text: t }),
    fill: (slot, ...nodes) => { slot.replaceChildren(...nodes.flat().filter((n) => n !== null && n !== undefined && n !== false)); slot.removeAttribute('aria-busy'); },
    h: (...a) => h(...a), token: () => 'tok', offline: () => false };
  await A.show(pageCtx);
  const settle = () => new Promise((r) => setTimeout(r, 5));
  const got = {};
  // a picture's ids carry the module's running count of imported pictures (art<n>-): the same drawing, any count
  const digest = (s) => createHash('sha256').update(s.replace(/\bart\d+-/g, 'art#-')).digest('hex').slice(0, 24);
  for (const x of items) {
    await document.querySelector(`#artifactList li[data-id="${x.id}"] .art-open`).dispatch('click');
    await settle();
    const page = serialize(document.getElementById('h-artifact')) + serialize(document.getElementById('artifactPane'));
    got[x.view] = page;
    if (x.view === 'sound') {
      await document.getElementById('artPlay').dispatch('click');
      await settle();
      got['sound playing'] = serialize(document.getElementById('artifactPane')) + document.documentElement.dataset.artifactAudio;
      await document.getElementById('artStop').dispatch('click');
      await settle();
      got['sound stopped'] = serialize(document.getElementById('artifactPane')) + document.documentElement.dataset.artifactAudio;
    }
  }
  // Play, then another item opened before the sound has loaded: the sound never starts for the item no longer shown.
  {
    const open_ = (x) => document.querySelector(`#artifactList li[data-id="${x.id}"] .art-open`).dispatch('click');
    await open_(items.find((x) => x.view === 'sound'));
    await settle();
    const real = globalThis.fetch;
    let letGo;
    const gate = new Promise((r) => { letGo = r; });
    globalThis.fetch = async (path) => { await gate; return real(path); };
    const made = FakeAudio.made.length;
    const pressed = document.getElementById('artPlay').dispatch('click');
    await open_(items.find((x) => x.view === 'table'));
    letGo();
    await pressed;
    await settle();
    globalThis.fetch = real;
    eq(FakeAudio.made.length, made, 'the page starts no sound for an item it no longer shows');
    ok(document.documentElement.dataset.artifactAudio !== 'playing' && document.getElementById('artifactPane').textContent.includes('Showing 2 of 5 rows.'),
      'and shows the item opened since');
  }
  A.leave();
  if (process.env.NSF_PRINT_PAGE) {
    for (const [k, v] of Object.entries(got)) console.log(`${JSON.stringify(k)}: '${digest(v)}',  // ${v.length}\n${v}\n`);
  }
  ok(fetched.every((p) => p.startsWith('/api/artifacts/artifact-')), 'the page reads the stored files itself, as before');
  eq(Object.keys(got).sort(), Object.keys(PAGE_DIGESTS).sort(), 'every fixture kind was opened on the page');
  for (const [k, v] of Object.entries(got)) eq(digest(v), PAGE_DIGESTS[k], `the page draws ${k} as before:\n${v}`);
  ok(got.sound.includes('id="artPlay"') && got.sound.includes('id="artSoundStatus"'), 'the page keeps its sound control ids');
}

// ---- workspace.css: a shape per provenance class, named lengths ----------------------------------------------------
{
  const css = readFileSync(new URL('src/neuroscifi/console/web/workspace.css', ROOT), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
  const media = (name) => { const i = css.indexOf(`@media (${name}`); let depth = 0, j = css.indexOf('{', i);
    for (let k = j; k < css.length; k++) { if (css[k] === '{') depth++; else if (css[k] === '}' && --depth === 0) return css.slice(j + 1, k); } return ''; };
  const special = ['prefers-contrast: more', 'forced-colors: active', 'prefers-reduced-motion: reduce'].map(media);
  ok(special.every((m) => m.length > 0), 'the reduced-motion, more-contrast and forced-colours rules are there');
  let top = css;
  for (const m of special) top = top.replace(m, '');
  const rules = [...top.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, sel, body]) => [sel.trim(), body.trim()]);
  const shapeOf = (cls) => rules.filter(([sel]) => sel.includes(`[data-provenance="${cls}"]`))
    .map(([sel, body]) => `${sel.replace(`[data-provenance="${cls}"]`, '')}{${body}}`).sort().join(' ');
  const shapes = W.PROVENANCE_CLASSES.map(shapeOf);
  ok(shapes.every((s) => s.length > 0), 'every provenance class has a shape of its own');
  eq(new Set(shapes).size, W.PROVENANCE_CLASSES.length, `the seven classes have seven different shapes: ${shapes.join(' | ')}`);
  ok(shapes.every((s) => !/color/.test(s)), 'a shape is never a colour');
  for (const m of special.slice(0, 2)) {
    ok(!m.includes('data-provenance'), 'contrast settings change no class’s shape');
    const props = [...m.matchAll(/\.ws-provenance\s*\{([^}]*)\}/g)].flatMap(([, b]) => b.split(';').map((d) => d.split(':')[0].trim()).filter(Boolean));
    ok(props.length > 0 && props.every((d) => /color$/.test(d)), `on the provenance line they change colours only: ${props}`);
  }
  const named = /^\.ws-area, \.ws-frame \{([^}]*)\}/m.exec(css);
  ok(named && [...named[1].matchAll(/(--ws-[\w-]+):/g)].length >= 5, 'the lengths are named once, at the top');
  const rest = css.replace(named[0], '').replace(/@container ws-area \(min-width: 1100px\)/, '');
  eq(rest.match(/(?<![\w-])\d*\.?\d+(px|rem|em|svh|vh|vw|ch)\b/g), null, 'no raw length outside them (a container query cannot read a custom property)');
}

console.log(`workspace check ok (${checks} checks)`);
