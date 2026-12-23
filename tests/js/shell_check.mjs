// The shared shell's modules under node, no browser (package 3A; docs/ui/PRESENCE_ARCHITECTURE.md §3, §5, §6;
// docs/ui/RESPONSIVE_SPEC.md §1, §5.3, §8): the destination table against today's pages and the parity JSON, the
// router's rules, the palette's ranking, the shortcuts, isAllowed, the attention chip's model, the focus policy, the
// order of closing a sheet and navigating, the device classes against shell.css, and mountShell in a small fake DOM.
// Run by tests/presence/test_shell_js.py.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const SRC = `${ROOT}src/neuroscifi/`;
const read = (rel) => readFileSync(`${ROOT}${rel}`, 'utf8');
const D = await import('../../src/neuroscifi/presence/web/destinations.mjs');
const S = await import('../../src/neuroscifi/presence/web/shell.mjs');

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks += 1; };
// Fake DOM nodes are compared by identity, never deeply: two different nodes share one cyclic graph (parent, children,
// ownerDocument), and a deep comparison of them grows without bound when a check fails.
const nodeIds = new WeakMap();
const isNode = (x) => !!x && typeof x === 'object' && 'ownerDocument' in x && 'childNodes' in x;
const plain = (x) => {
  if (isNode(x)) {
    if (!nodeIds.has(x)) nodeIds.set(x, nodeIds.next = (nodeIds.next ?? 0) + 1);
    return `<${x.tagName}${x.id ? `#${x.id}` : ''} ${nodeIds.get(x)}>`;
  }
  return Array.isArray(x) ? x.map(plain) : x;
};
const eq = (a, b, msg) => { assert.deepEqual(plain(a), plain(b), msg); checks += 1; };

// ---- the table --------------------------------------------------------------------------------------------------
eq([...D.GROUPS], ['Presence', 'Workspace', 'Mind', 'System'], 'exactly the four groups, in order');
eq([...D.MODES], ['presence', 'workspace', 'control'], 'three modes');
for (const app of D.APPS) {
  const entries = D.forApp(app);
  const ids = entries.map((e) => e.id);
  eq(ids.length, new Set(ids).size, `${app}: destination ids are unique`);
  const hashes = entries.flatMap((e) => [e.hash, ...e.legacy]);
  eq(hashes.length, new Set(hashes).size, `${app}: every address names one destination`);
  for (const e of entries) {
    ok(D.GROUPS.includes(e.group) && D.MODES.includes(e.mode), `${app}.${e.id}: group and mode`);
    ok(/^#[a-z][a-z-]*$/.test(e.hash) && e.legacy.every((h) => /^#[A-Za-z][\w-]*$/.test(h)), `${app}.${e.id}: hash`);
    ok(e.sections.length > 0 && typeof e.heading === 'string' && e.heading, `${app}.${e.id}: sections and heading`);
    ok(typeof e.label === 'string' && e.label && !/neuro\s*s/i.test(`${e.label} ${e.hint} ${e.keywords}`),
      `${app}.${e.id}: plain label, no product name`);
    ok(Number.isInteger(e.order) && Array.isArray(e.keywords) && Object.isFrozen(e), `${app}.${e.id}: shape`);
    ok(e.item === null || (['knowledge', 'graph'].includes(e.item.kind) && e.item.mode === 'workspace'), `${app}.${e.id}: item`);
  }
  eq(D.groupsFor(app, { research: true, voice: true }).map((g) => g.group), [...D.GROUPS], `${app}: groups in order`);
  for (const g of D.GROUPS) ok(entries.some((e) => e.group === g), `${app}: ${g} has a destination`);
  eq(entries.map((e) => e.id), [...entries].sort((a, b) => D.GROUPS.indexOf(a.group) - D.GROUPS.indexOf(b.group) || a.order - b.order).map((e) => e.id), `${app}: menu order`);
  eq(D.byId(app, 'presence')?.hash, '#presence', `${app}: the default is #presence`);
}
ok(D.forApp('pocket').every((e) => e.owner === false), 'no owner-only destination in Pocket');
ok(D.forApp('console').every((e) => e.owner === true), 'every console destination is owner-only');
ok(D.groupsFor('pocket', { research: true, voice: true }).flatMap((g) => g.entries).every((e) => !e.owner && e.app === 'pocket'),
  'Pocket menu lists only Pocket destinations');
eq(D.DESTINATIONS.filter((e) => e.item).map((e) => `${e.app}.${e.id}`), ['console.knowledge', 'console.graphs'], 'item addresses');
// navId (§3.5): the element ids today's scripts address in a navigation link move onto the menu entries
eq(D.DESTINATIONS.filter((e) => e.navId).map((e) => `${e.app}.${e.id}=${e.navId}`), ['pocket.voice=navvoice', 'pocket.research=navresearch'], 'navIds');
ok(D.DESTINATIONS.every((e) => e.navId === null || /^nav[a-z]+$/.test(e.navId)), 'a navId is an id or null');
eq([D.isItemId('12'), D.isItemId('a.b:c-d_e'), D.isItemId('../x'), D.isItemId(''), D.isItemId(12), D.isItemId('a/b')],
  [true, true, false, false, false, false], 'isItemId');

// ---- today's pages: every address that works today still lands on a destination ------------------------------------
// A crude reader of an HTML page: each element id with the ids of the <section>s around it (innermost last).
function pageMap(html) {
  const map = new Map();
  const stack = [];
  for (const m of html.matchAll(/<(\/?)section\b([^>]*)>|\sid="([^"]+)"/g)) {
    if (m[3] !== undefined) { map.set(m[3], [...stack]); continue; }
    if (m[1]) { stack.pop(); continue; }
    const id = /\sid="([^"]+)"/.exec(m[2])?.[1] ?? null;
    if (id) map.set(id, [...stack]);
    stack.push(id);
  }
  return map;
}
function pageOptions(app, html) {
  const map = pageMap(html);
  const known = new Set(D.forApp(app).flatMap((e) => e.sections));
  return { exists: (id) => map.has(id),
    sectionOf: (id) => [...(map.get(id) ?? [])].reverse().find((s) => s && known.has(s)) ?? null, map };
}
const consoleHtml = read('src/neuroscifi/console/web/index.html');
const consoleJs = read('src/neuroscifi/console/web/console.js');
const pocketHtml = read('src/neuroscifi/pocket/web/index.html');
const PAGE = { console: pageOptions('console', consoleHtml), pocket: pageOptions('pocket', pocketHtml) };

const views = [.../'([a-z]+)'/g[Symbol.matchAll](/const VIEWS = \[([^\]]*)\]/.exec(consoleJs)[1])].map((m) => m[1]);
ok(views.length >= 13, 'console views read from console.js');
for (const v of views) {
  const r = D.resolve('console', `#${v}`, PAGE.console);
  ok(r.rule === 3 && r.dest.id === v, `console view #${v} opens the destination with its own id`);
}
// Since package 3B the page has no sidebar: the menu builds one link per destination of the table, so the links a
// person can follow are the page's own, console.js's, and the table's hashes.
ok(!/<nav\b[^>]*\sid="nav"/.test(consoleHtml), 'the console page has no sidebar #nav: the menu is the one navigation');
const consoleLinks = new Set([...consoleHtml.matchAll(/href="(#[^"]*)"/g)].map((m) => m[1]));
for (const m of consoleJs.matchAll(/(?:location\.hash\s*=\s*|href:\s*)'(#[A-Za-z][\w-]*)'/g)) consoleLinks.add(m[1]);
for (const e of D.forApp('console')) consoleLinks.add(e.hash);
ok(consoleLinks.size >= 13, 'console links read from the page, console.js and the menu');
for (const h of consoleLinks) {
  const r = D.resolve('console', h, PAGE.console);
  if (h === '#main') ok(r.rule === 5 && r.dest === null, 'the skip link changes no route');
  else ok([3, 4].includes(r.rule) && r.dest, `console link ${h} lands on a destination`);
}
// a page without a destination fails (the locked screen is shown before the session key, never routed) ...
const consoleSections = [...consoleHtml.matchAll(/<section id="([^"]+)" class="view(?: [^"]*)?"/g)].map((m) => m[1]);
ok(consoleSections.length >= 13, 'console view sections read');
for (const s of consoleSections.filter((s) => s !== 'locked')) {
  ok(D.forApp('console').some((e) => e.sections.includes(s)), `console view section #${s} belongs to a destination`);
}
// ... and so does a destination without a page: each menu entry's sections and heading are in the page
for (const e of D.forApp('console')) {
  for (const s of e.sections) ok(consoleSections.includes(s), `console.${e.id}: its section #${s} is a view of the page`);
  ok(PAGE.console.map.has(e.heading) && e.sections.some((s) => PAGE.console.map.get(e.heading).includes(s)),
    `console.${e.id}: its heading #${e.heading} is inside its section`);
}
// every element inside today's view sections opens its destination by the anchor rule (e.g. #reportCard, #webEnable)
let anchored = 0;
for (const [id, around] of PAGE.console.map) {
  if (!around.some((s) => s && views.includes(s))) continue;
  const r = D.resolve('console', `#${id}`, PAGE.console);
  ok(r.dest && [3, 4].includes(r.rule), `console #${id} lands on a destination`);
  anchored += 1;
}
ok(anchored > 300, 'console anchors inside the views were read');
eq(D.resolve('console', '#autoNodes', PAGE.console).dest.id, 'autonomy', '#autoNodes opens Autonomy at that list');

const pocketLinks = new Set([...pocketHtml.matchAll(/href="(#[^"]*)"/g)].map((m) => m[1]));
const manifest = JSON.parse(read('src/neuroscifi/pocket/web/manifest.webmanifest'));
for (const s of manifest.shortcuts ?? []) pocketLinks.add(new URL(s.url, 'https://pocket.invalid').hash);
for (const m of read('src/neuroscifi/pocket/web/sw.js').matchAll(/["']\/(#[\w-]+)["']/g)) pocketLinks.add(m[1]);
ok(['#workspace', '#mark', '#sensor', '#research', '#spark'].every((h) => pocketLinks.has(h)), 'Pocket links, shortcuts and the worker');
for (const h of pocketLinks) {
  const r = D.resolve('pocket', h, PAGE.pocket);
  if (h === '#main') ok(r.rule === 5 && r.dest === null, 'Pocket skip link changes no route');
  else ok([3, 4].includes(r.rule) && r.dest, `Pocket link ${h} lands on a destination`);
}
const pocketSections = [...pocketHtml.matchAll(/<section id="([^"]+)"/g)].map((m) => m[1]);
ok(pocketSections.length >= 10, 'Pocket sections read');
for (const s of pocketSections) {
  ok(D.forApp('pocket').some((e) => e.sections.includes(s)), `Pocket section #${s} belongs to a destination`);
}
for (const [id, around] of PAGE.pocket.map) {
  if (!around.some((s) => s && pocketSections.includes(s))) continue;
  ok(D.resolve('pocket', `#${id}`, PAGE.pocket).dest, `Pocket #${id} lands on a destination`);
}
eq(D.resolve('pocket', '#sensor').dest.id, 'field', 'the manifest shortcut #sensor opens the Field session');
eq(D.resolve('pocket', '#sensor').anchor, 'sensor', '... at that section');
// every id inside today's navigation lists, and every nav id the page scripts address, is a table entry's navId or count
const navIds = (html, open) => { const at = html.indexOf(open); return [...html.slice(at, html.indexOf('</nav>', at)).matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]); };
const tableIds = (app) => new Set(D.forApp(app).flatMap((e) => [e.navId, e.count]).filter(Boolean));
// the console's two counts are in the page's markup (the menu moves them onto its links when it is built)
const consoleNav = [...consoleHtml.matchAll(/<span id="([^"]+)" class="count"/g)].map((m) => m[1]);
eq(consoleNav.sort(), ['activeCount', 'openCount'], 'the console page holds two counts');
for (const id of consoleNav) ok(tableIds('console').has(id), `console count #${id} is a table entry's count`);
eq([...tableIds('console')].sort(), ['activeCount', 'openCount'], 'every count of the table is in the page');
// Pocket's "Sections" links are gone since package 3C: the menu built by shell.mjs carries #navresearch and #navvoice
const pocketNav = pocketHtml.includes('<nav aria-label="Sections"') ? navIds(pocketHtml, '<nav aria-label="Sections"') : [];
eq(pocketNav, [], 'Pocket has no navigation row since package 3C');
for (const id of ['navresearch', 'navvoice']) ok(tableIds('pocket').has(id), `Pocket menu entry #${id} is a table entry's navId`);
for (const id of pocketNav) ok(tableIds('pocket').has(id), `Pocket nav #${id} is a table entry's navId`);
for (const f of ['pocket/web/research-ui.mjs', 'pocket/web/mobile.js', 'voice/web/pocket-voice.mjs', 'console/web/console.js']) {
  const text = read(`src/neuroscifi/${f}`);
  const app = f.startsWith('console') ? 'console' : 'pocket';
  const inNav = new Set(app === 'console' ? consoleNav : pocketNav);
  for (const m of text.matchAll(/(?:\$|getElementById)\(\s*["']([\w-]+)["']\s*\)/g)) {
    if (m[1] === 'nav' || !(inNav.has(m[1]) || /^nav[a-z]/.test(m[1]))) continue;   // #nav is the old list, which 3B removes
    ok(tableIds(app).has(m[1]), `${f} addresses #${m[1]} of today's navigation: a table entry carries it`);
  }
}
// since package 3C research-ui.mjs no longer shows or hides a link: it feeds capabilities.research to the shell's menu
ok(!/\$\("navresearch"\)/.test(read('src/neuroscifi/pocket/web/research-ui.mjs')), 'research-ui.mjs no longer addresses #navresearch');

// ---- the parity JSON: every routed target resolves for its app, with its group and mode (§5.2) --------------------
function parity() {
  let last = null;
  for (let attempt = 0; attempt < 5; attempt += 1) {   // another lane may be writing it: only `target` matters here
    try { return JSON.parse(read('docs/ui/feature-parity.json')); } catch (e) { last = e; Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 200); }
  }
  throw last;
}
let routed = 0;
for (const row of parity().destinations) {
  const t = row.target;
  ok(t && D.GROUPS.includes(t.group), `${row.id}: target group`);
  if (!['console', 'pocket'].includes(row.app)) { ok(t.route === null, `${row.id}: a page outside the shell has no route`); continue; }
  if (t.route === null || t.route === '*') continue;
  const r = D.resolve(row.app, t.route, PAGE[row.app]);
  ok(r.dest && [3, 4].includes(r.rule), `${row.id}: ${t.route} is a destination or an anchor inside one`);
  ok(r.group === t.group && r.mode === t.mode, `${row.id}: ${t.route} is ${r.group}/${r.mode}, the row says ${t.group}/${t.mode}`);
  routed += 1;
}
ok(routed > 200, 'parity rows with a route were checked');

// ---- resolve: the rules of §3.1 in order ---------------------------------------------------------------------------
const page = { exists: (id) => id === 'main' };
for (const app of D.APPS) {
  for (const h of ['', '#']) eq([D.resolve(app, h).dest.id, D.resolve(app, h).rule, D.resolve(app, h).replace], ['presence', 1, false], `${app} ${h || 'empty'}`);
  const p = D.resolve(app, '#presence');
  eq([p.dest.id, p.mode, p.group, p.rule], ['presence', 'presence', 'Presence', 3], `${app} #presence`);
  const main = D.resolve(app, '#main', page);
  eq([main.dest, main.anchor, main.rule], [null, 'main', 5], `${app} #main: no route change`);
  const lost = D.resolve(app, '#no-such-place', page);
  eq([lost.dest.id, lost.rule, lost.replace], ['presence', 6, true], `${app}: an unknown address opens #presence`);
  for (const h of ['#research/5', '#knowledge/', '#knowledge/%3Cb%3E', '#knowledge/a/b', '#graphs/%E0%A4%A']) {
    eq(D.resolve(app, h).rule, 6, `${app} ${h}: not an item address`);
  }
}
const token = D.resolve('console', '#token=abc');
eq([token.dest, token.consumed, token.rule], [null, true, 2], 'console #token= is the page\'s own');
const pair = D.resolve('pocket', '#pair=abc');
eq([pair.dest, pair.consumed, pair.rule], [null, true, 2], 'Pocket #pair= is the page\'s own');
eq([D.resolve('pocket', '#token=abc').dest.id, D.resolve('pocket', '#token=abc').replace], ['presence', true], 'no #token= in Pocket');
eq([D.resolve('console', '#pair=abc').dest.id, D.resolve('console', '#pair=abc').replace], ['presence', true], 'no #pair= in the console');
for (const h of ['#knowledge', '#overview', '#teach', '#knowledge/12']) {
  eq([D.resolve('pocket', h).dest.id, D.resolve('pocket', h).rule], ['presence', 6], `a console-only ${h} in Pocket`);
}
const k = D.resolve('console', '#knowledge/12');
eq([k.dest.id, k.item, k.mode, k.group, k.rule], ['knowledge', '12', 'workspace', 'Mind', 3], '#knowledge/12: one item in Workspace');
const g = D.resolve('console', '#graphs/abc');
eq([g.dest.id, g.item, g.mode, g.group], ['graphs', 'abc', 'workspace', 'Mind'], '#graphs/abc');
eq([D.resolve('console', '#knowledge').mode, D.resolve('console', '#knowledge').item], ['control', null], 'the list stays Control');
const field = D.resolve('pocket', '#workspace');
eq([field.dest.id, field.mode, field.anchor], ['field', 'workspace', null], 'Pocket #workspace is the Field session');
eq(D.resolve('console', '#reportCard', { sectionOf: (id) => (id === 'reportCard' ? 'research' : null) }).dest.id, 'research', 'anchor rule through the page');
// the server's answer: unknown opens with the section's own text, false redirects, true opens
const unknown = D.resolve('pocket', '#research', { capabilities: {} });
eq([unknown.dest.id, unknown.allowed, unknown.refused], ['research', null, null], 'research while the Spark has not answered');
const refused = D.resolve('pocket', '#research', { capabilities: { research: false } });
eq([refused.dest.id, refused.refused, refused.replace], ['presence', 'research', true], 'research refused opens #presence');
eq(D.resolve('pocket', '#voice', { capabilities: { voice: true } }).allowed, true, 'voice allowed');
eq(D.resolve('pocket', '#voice').allowed, true, 'without capabilities resolve reads the address only');

// ---- isAllowed: true, false, unknown --------------------------------------------------------------------------------
const pv = D.byId('pocket', 'voice');
eq(D.isAllowed(pv, 'pocket', {}), null, 'unknown until the Spark answers');
eq(D.isAllowed(pv, 'pocket', { voice: null }), null, 'null stays unknown');
eq(D.isAllowed(pv, 'pocket', { voice: true }), true, 'allowed');
eq(D.isAllowed(pv, 'pocket', { voice: false }), false, 'refused');
eq(D.isAllowed(pv, 'pocket', { voice: 'yes' }), null, 'only true allows');
eq(D.isAllowed(D.byId('console', 'overview'), 'console', {}), true, 'console destinations need no answer');
eq(D.isAllowed(D.byId('console', 'overview'), 'pocket', {}), false, 'a console destination is never Pocket\'s');
eq(D.isAllowed({ ...D.byId('pocket', 'spark'), owner: true }, 'pocket', {}), false, 'an owner-only entry is never Pocket\'s');
eq(D.isAllowed(null, 'console', {}), false, 'no destination');
const listed = (caps) => D.groupsFor('pocket', caps).flatMap((x) => x.entries.map((e) => e.id));
ok(!listed({}).includes('research') && !listed({}).includes('voice'), 'Pocket lists research and voice only once allowed');
ok(listed({ research: true, voice: true }).includes('research') && listed({ research: true, voice: true }).includes('voice'), '... and then lists them');
ok(!listed({ research: false, voice: true }).includes('research'), 'refused stays unlisted');

// ---- the palette's ranking: exact > label prefix > keyword prefix > contains > letters in order; ties menu order ----
const fake = (id, group, order, label, keywords = [], hint = '') => ({ id, group, order, label, keywords, hint });
const pool = [fake('none', 'Presence', 1, 'Nothing'), fake('fuzzy', 'Presence', 2, 'Ground and path'),
  fake('contains', 'Presence', 3, 'Photograph'), fake('keyword', 'Presence', 4, 'Pictures', ['graphics']),
  fake('prefix2', 'System', 5, 'Graphite'), fake('prefix', 'Mind', 40, 'Graphs'), fake('exact', 'System', 9, 'Graph'),
  fake('hint', 'Workspace', 1, 'Lines', [], 'draw a graph here'), fake('prefix0', 'Mind', 10, 'Graph paper')];
eq(D.rank('graph', pool).map((e) => e.id), ['exact', 'prefix0', 'prefix', 'prefix2', 'keyword', 'contains', 'hint', 'fuzzy'], 'ranking tiers and ties');
eq(D.rank('  GRAPH ', pool)[0].id, 'exact', 'case and spaces are ignored');
eq(D.rank('', pool), [], 'an empty query ranks nothing');
eq(D.rank('g', pool).some((e) => e.id === 'fuzzy'), true, 'a single letter still matches by containment');
eq(D.rank('gp', [fake('x', 'Mind', 1, 'Graph paper')]).length, 1, 'two letters in order match');
eq(S.rank, D.rank, 'shell.mjs exports the same rank (§6.5)');
eq(D.search('status', 'console')[0].id, 'overview', '"status" finds Overview (#overview)');
eq(D.search('health', 'console')[0].id, 'overview', '"health" finds Overview');
eq(D.search('overview', 'console')[0].id, 'overview', '"overview" finds Overview');
// LIVING S3a (ADR-119): the Research page's four management cards have pages of their own. Monitors is second in Mind;
// every old address of the four cards opens its new page by the anchor rule, at the element it names
const monitors = D.byId('console', 'monitors');
eq([monitors.group, monitors.mode, monitors.hash, [...monitors.sections], monitors.heading, monitors.label, monitors.order,
  monitors.ask, monitors.menu], ['Mind', 'control', '#monitors', ['monitors'], 'h-monitors', 'Monitors', 15, false, true],
'the Monitors entry');
eq(D.groupsFor('console').find((x) => x.group === 'Mind').entries.slice(0, 2).map((e) => e.id), ['knowledge', 'monitors'],
  'Monitors is second in Mind, after Knowledge');
ok(!D.byId('console', 'research').keywords.includes('monitor'), 'Research no longer answers "monitor"');
const MOVED = { privacy: ['h-websettings', 'webSummary', 'webSettings', 'webSwitches', 'swEnabled', 'swAutonomous', 'swPocket',
  'swBrowser', 'swPocketRecent', 'webSettingsStatus'],
monitors: ['h-monitors', 'monitorList', 'monitorForm', 'monTopic', 'monHours', 'monMode', 'monitorBtn', 'monitorStatus'],
overview: ['h-providers', 'providerTable', 'h-reasoning', 'llmStatus'] };
for (const [dest, ids] of Object.entries(MOVED)) {
  for (const id of ids) {
    const r = D.resolve('console', `#${id}`, PAGE.console);
    eq([r.dest?.id, r.rule, r.anchor], [dest, 4, id], `the old address #${id} opens ${dest} at #${id}`);
  }
}
eq(D.search('monitor', 'console')[0].id, 'monitors', '"monitor" ranks Monitors first');
eq(D.search('web settings', 'console')[0].id, 'privacy', '"web settings" finds Privacy and web');
eq(D.search('web access', 'console')[0].id, 'privacy', '"web access" finds Privacy and web');
// each of the four cards by its own heading's words
for (const [q, id] of [['web settings', 'privacy'], ['monitors', 'monitors'], ['provider health', 'overview'],
  ['language model', 'overview']]) eq(D.search(q, 'console')[0]?.id, id, `"${q}" finds ${id}`);
eq(D.byId('console', 'privacy').hint, 'What a question sends to search providers', "Privacy and web keeps its hint");
// the four pages keep today's names until the owner decides otherwise (open decision O28); search still finds the
// words a rename would have given them
eq(['Overview', 'Teach & beliefs', 'Memory log', 'Add a device'], ['overview', 'teach', 'memory', 'phones'].map((id) => D.byId('console', id).label), "today's four names");
// Pocket's Memory keeps the words of today's link too (O28 also proposes "Memory on this device"); the machine's page is
// "Your machine" since package W (MACHINE-WORDS-2026-12-05, a label that is only the word); search finds them by
// either; Sense has no entry (PRESENCE-NAV-POCKET), a search for it finds the Field session
eq(['Memory', 'Your machine'], ['localmem', 'spark'].map((id) => D.byId('pocket', id).label), "Pocket's today's names");
for (const [q, id] of [['memory on this device', 'localmem'], ['your spark', 'spark'], ['sense', 'field'], ['notify', 'spark']]) {
  eq(D.search(q, 'pocket')[0]?.id, id, `"${q}" finds pocket.${id} first`);
}
ok(!D.forApp('pocket').some((e) => e.label === 'Sense'), 'no Pocket entry is named Sense');
for (const [q, id] of [['status', 'overview'], ['devices', 'phones'], ['pairing', 'phones'], ['memory', 'memory'], ['teach and', 'teach']]) {
  ok(D.search(q, 'console').some((e) => e.id === id), `"${q}" still finds console.${id}`);
}
ok(['research', 'artifacts', 'memory', 'autonomy'].every((id) => D.search('history', 'console').some((e) => e.id === id)), '"history" finds the work history pages');
eq(D.search('mémoire', 'console').length, 0, 'no accidental matches');
eq(D.search('MÉMORY', 'console')[0].id, 'memory', 'accents are folded');
ok(!D.search('research', 'pocket', {}).some((e) => e.id === 'research'), 'Pocket search never offers what the Spark has not allowed');
eq(D.search('research', 'pocket', { research: true })[0].id, 'research', '... and does once allowed');
eq(D.search('chkpt', 'console').map((e) => e.id), ['checkpoints'], 'letters in order');

// ---- shortcuts ------------------------------------------------------------------------------------------------------
const key = (k, mods = {}) => ({ key: k, ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...mods });
eq(S.shortcut(key('k', { ctrlKey: true })), 'menu', 'Ctrl+K');
eq(S.shortcut(key('K', { metaKey: true, shiftKey: true })), 'menu', 'Cmd+Shift+K');
eq(S.shortcut(key('k', { ctrlKey: true }), { inText: true }), 'menu', 'Ctrl+K even in a text field');
eq(S.shortcut(key('k', { ctrlKey: true, altKey: true })), null, 'Ctrl+Alt+K is not ours');
eq(S.shortcut(key('/')), 'open', '/ only opens');
for (const k of [key('/'), key('?', { shiftKey: true }), key('g')]) eq(S.shortcut(k, { single: false }), null, `${k.key} is off with single keys off`);
eq(S.shortcut(key('p'), { prefix: 'g', single: false }), null, 'g p off too');
eq(S.shortcut(key('k', { ctrlKey: true }), { single: false }), 'menu', 'Ctrl+K always works');
eq([S.PREFIX_MS, S.SINGLE_KEYS_KEY], [1000, 'nsf.single-keys'], 'one second for g p; the stored key is named like nsf.theme');
ok(/THEME_KEY = 'nsf\.theme'/.test(read('src/neuroscifi/presence/web/theme.mjs')), 'theme.mjs names its key nsf.theme');
eq(S.shortcut(key('/'), { inText: true }), null, '/ types in a text field');
eq(S.shortcut(key('/', { ctrlKey: true })), null, 'Ctrl+/ is not ours');
eq(S.shortcut(key('?', { shiftKey: true })), 'help', '?');
eq(S.shortcut(key('g')), 'prefix', 'g waits');
eq(S.shortcut(key('p'), { prefix: 'g' }), 'presence', 'g then p');
eq(S.shortcut(key('p')), null, 'p alone');
eq(S.shortcut(key('P', { shiftKey: true }), { prefix: 'g' }), null, 'g then P');
eq(S.shortcut(key('p'), { prefix: 'g', inText: true }), null, 'never in text');
eq(S.shortcut(key('g'), { inText: true }), null, 'g in text');
eq(S.shortcut({ ...key('k', { ctrlKey: true }), isComposing: true }), null, 'composing');
eq(S.shortcut({ ...key('k', { ctrlKey: true }), repeat: true }), null, 'held keys do not toggle');
eq(S.shortcut(null), null, 'no event');

// ---- device classes: the five rules of RESPONSIVE_SPEC §1.1 ----------------------------------------------------------
function mediaMatcher({ w, h, pointer = 'fine', hover = 'hover' }) {
  const feature = (f) => {
    const [name, value] = f.replace(/[()]/g, '').split(':').map((x) => x.trim());
    const px = parseFloat(value);
    return { 'min-width': w >= px, 'max-width': w <= px, 'min-height': h >= px, 'max-height': h <= px,
      orientation: value === (h >= w ? 'portrait' : 'landscape'), pointer: value === pointer, hover: value === hover }[name];
  };
  return (q) => q.split(' and ').every(feature);
}
for (const [w, h, device, orient, extra] of [[320, 568, 'phone', 'portrait'], [568, 320, 'phone', 'landscape'],
  [390, 844, 'phone', 'portrait'], [844, 390, 'phone', 'landscape'], [430, 932, 'phone', 'portrait'], [932, 430, 'phone', 'landscape'],
  [820, 1180, 'tablet', 'portrait'], [1180, 820, 'tablet', 'landscape'], [768, 1024, 'tablet', 'portrait'],
  [1366, 1024, 'tablet', 'landscape', { pointer: 'coarse', hover: 'none' }], [1366, 1024, 'desktop', 'landscape'],
  [1440, 900, 'desktop', 'landscape'], [1920, 1080, 'desktop', 'landscape'], [2560, 1440, 'desktop', 'landscape'],
  [507, 1180, 'phone', 'portrait'], [585, 820, 'phone', 'portrait'], [780, 820, 'tablet', 'portrait'],
  [1000, 480, 'tablet', 'landscape'], [600, 600, 'tablet', 'portrait'], [599, 900, 'phone', 'portrait']]) {
  const m = mediaMatcher({ w, h, ...extra });
  eq([S.deviceClass(m), S.orientation(m)], [device, orient], `${w}x${h}${extra ? ' touch' : ''}`);
}
for (const device of ['phone', 'tablet', 'desktop']) {
  globalThis.matchMedia = (q) => ({ matches: device !== 'phone' && q.includes('600px'), addEventListener() {} });
  eq(S.menuModel({ app: 'console' }).groups, D.groupsFor('console'), `${device}: the menu lists the same destinations`);
  eq(S.menuModel({ app: 'pocket', capabilities: { research: true } }).groups, D.groupsFor('pocket', { research: true }), `${device}: Pocket too`);
}
delete globalThis.matchMedia;
eq([S.sheetKind('desktop'), S.sheetKind('tablet'), S.sheetKind('phone'), S.sheetKind(null)], ['panel', 'side', 'bottom', 'bottom'], 'sheet per class');

// ---- shell.css: the same device strings, only existing tokens, no emblem tokens, logical properties, motion ---------
const shellCss = read('src/neuroscifi/presence/web/shell.css');
const uiCss = read('src/neuroscifi/presence/web/ui.css');
const themeCss = read('src/neuroscifi/presence/web/theme.css');
const strip = (css) => css.replace(/\/\*[\s\S]*?\*\//g, ' ');
const topMedia = (css) => {
  const out = [];
  let depth = 0;
  for (const m of strip(css).matchAll(/@media\s*([^{]+)\{|\{|\}/g)) {
    if (m[1] !== undefined) { if (depth === 0) out.push(m[1].trim()); depth += 1; } else if (m[0] === '{') depth += 1; else depth -= 1;
  }
  return out;
};
const deviceBlocks = (css, root) => {
  const out = [];
  for (const m of strip(css).matchAll(new RegExp(`@media\\s*([^{]+)\\{\\s*${root}\\s*\\{([^}]*)\\}`, 'g'))) if (/--header-h|--emblem-size/.test(m[2])) out.push(m[1].trim());
  return out;
};
eq(deviceBlocks(shellCss, ':root\\.shell-root'), S.DEVICE_QUERIES.map((q) => q.query), 'shell.css device blocks equal DEVICE_QUERIES, in order');
const squash = (q) => q.replace(/\s+/g, '');
eq(deviceBlocks(themeCss, ':root').map(squash), S.DEVICE_QUERIES.map((q) => squash(q.query)), 'the emblem block uses the same classes');
const allowedMedia = new Set([...S.DEVICE_QUERIES.map((q) => q.query), '(min-width: 1800px)',
  '(min-width: 960px)', '(min-width: 1200px) and (pointer: fine)',
  '(prefers-reduced-motion: reduce)', '(forced-colors: active)', '(hover: hover)']);
for (const q of topMedia(shellCss)) ok(allowedMedia.has(q), `shell.css @media ${q} is a device class or an input rule`);
const defined = (css) => new Set([...strip(css).matchAll(/(--[\w-]+)\s*:/g)].map((m) => m[1]));
const own = defined(shellCss);
// --vvh and --vv-top are set by 6B's script on <html> (RESPONSIVE_SPEC §3.6, §6.4); shell.css reads them with a fallback
const known = new Set([...defined(uiCss), ...defined(themeCss), ...own, '--vvh', '--vv-top', '--ask-h']);
for (const m of strip(shellCss).matchAll(/var\(\s*(--[\w-]+)/g)) ok(known.has(m[1]), `shell.css uses ${m[1]}, which exists`);
ok(![...own].some((t) => /^--em-|^--emblem-/.test(t)), 'shell.css defines no emblem token (theme.css holds them)');
for (const t of ['--header-h', '--entity-target', '--hero-fixed', '--entity-floor', '--entity-hero', '--entity-adjacent',
  '--entity-adjacent-kb', '--adjacent-band-h', '--entity-compact', '--entity-col', '--z-header', '--z-move', '--composer-h',
  '--composer-radius', '--composer-max', '--composer-gap-b', '--workspace-max', '--content-max', '--menu-w',
  '--sheet-side-w', '--sheet-max-h', '--sheet-radius', '--drawer-w', '--focus-w', '--focus-gap', '--dur-fast',
  '--dur-base', '--dur-move', '--dur-sheet', '--dur-sheet-out', '--ease-in', '--ease-move', '--stage-size']) {
  ok(own.has(t), `shell.css defines ${t} (RESPONSIVE_SPEC §2.2, §6.4, §6.6)`);
}
const valuesOf = (name) => [...strip(shellCss).matchAll(new RegExp(`${name}\\s*:\\s*([^;}]+)`, 'g'))].map((m) => m[1].trim());
eq(valuesOf('--header-h'), ['56px', '60px', '64px', '60px', '56px'], '--header-h per class, in cascade order');
eq(valuesOf('--entity-compact'), ['40px', '44px', '48px', '44px', '40px'], '--entity-compact per class');
for (const m of strip(shellCss).matchAll(/--dur-[\w-]+\s*:\s*(\d+)ms/g)) ok(+m[1] >= 160 && +m[1] <= 300, `a duration of ${m[1]} ms is inside 160-300`);
eq(valuesOf('--dur-move'), ['240ms'], 'the move lasts 240 ms');
const declarations = [...strip(shellCss).replace(/@[^{]+\{/g, '').matchAll(/([\w-]+)\s*:\s*([^;{}]+)/g)].map((m) => [m[1], m[2].trim()]);
for (const [prop, value] of declarations) {
  if (prop.startsWith('--')) continue;
  ok(!/^(left|right|top|bottom|width|height|min-width|max-width|min-height|max-height|float)$/.test(prop)
    && !/^(margin|padding|border|inset)-(left|right|top|bottom)/.test(prop), `logical properties only: ${prop}`);
  if (/^(margin|padding|inset)$/.test(prop)) ok(value.split(/\s+(?![^(]*\))/).length === 1, `${prop}: ${value} is one value on every side`);
  ok(!(prop === 'text-align' && /left|right/.test(value)), 'text-align is logical');
}
for (const m of shellCss.matchAll(/#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)/g)) {
  const c = m[0].startsWith('#') ? m[0] : m[0].match(/\d+(\.\d+)?/g).slice(0, 3).map(Number);
  const rgb = Array.isArray(c) ? c : [1, 3, 5].map((i) => parseInt(c.length === 4 ? c[(i + 1) / 2].repeat(2) : c.slice(i, i + 2), 16));
  ok(Math.max(...rgb) - Math.min(...rgb) <= 16, `shell.css colour ${m[0]} is gray`);
}
ok(!own.has('--scrim') && !/rgba?\(/.test(strip(shellCss)), 'no scrim here: the more-contrast scrim belongs to ui.css\'s block (RESPONSIVE_SPEC §6.8)');
ok(/\.shell-chip\[data-look="privacy"\][^{]*\{[^}]*var\(--primary\)[^}]*var\(--on-primary\)/.test(shellCss), 'the privacy chip is inverted graphite');
ok(/:root\[data-motion="reduce"\][^{]*\{[^}]*animation: none/.test(shellCss), 'reduced motion stops the sheets (data-motion: the device or the person\'s choice, ADR-154)');
ok(/forced-colors: active\)\s*\{[^@]*CanvasText/.test(shellCss), 'forced colours give every surface an edge');

// ---- shell.css: scoped, right-to-left, the chip, the hosts ----------------------------------------------------------
// a small reader of the stylesheet's rules: { selector, decls, media: [enclosing @media], nested: inside another at-rule }
function cssRules(css) {
  const out = [];
  const heads = [];
  let buf = '';
  for (const ch of strip(css)) {
    if (ch === '{') { heads.push(buf.trim()); buf = ''; } else if (ch === '}') {
      const head = heads.pop();
      if (head !== undefined && !head.startsWith('@')) {
        const decls = new Map(buf.split(';').map((d) => d.trim()).filter(Boolean).map((d) => [d.slice(0, d.indexOf(':')).trim(), d.slice(d.indexOf(':') + 1).trim()]));
        out.push({ selector: head, decls, media: heads.filter((h) => h.startsWith('@media')).map((h) => h.slice(6).trim()),
          nested: heads.some((h) => h.startsWith('@') && !h.startsWith('@media')) });
      }
      buf = '';
    } else buf += ch;
  }
  return out;
}
const shellRules = cssRules(shellCss);
ok(shellRules.length > 80, 'shell.css rules read');
for (const r of shellRules.filter((x) => !x.nested)) {
  for (const sel of r.selector.split(/,(?![^(]*\))/).map((x) => x.trim())) {
    ok(sel.startsWith(':root.shell-root') || /\.shell-[a-z]/.test(sel), `scoped: "${sel}" acts only under .shell-root or on the shell's own elements`);
  }
}
ok(!/(^|\})\s*(:root|html)\s*\{/.test(strip(shellCss)), 'no bare :root or html rule: linking the file changes nothing');
ok(shellRules.some((r) => r.selector === ':root.shell-root' && r.decls.get('--stage-size') === 'var(--entity-hero)'), '--stage-size is scoped too');
eq(S.SHELL_ROOT, 'shell-root', 'the root class shell.mjs sets');
// right-to-left: the grab handle is centred without a transform; the side sheet slides from the inline end
const grab = shellRules.find((r) => r.selector === '.shell-grab');
ok(grab && !grab.decls.has('translate') && !grab.decls.has('transform') && grab.decls.get('inset-inline') === '0' && grab.decls.get('margin-inline') === 'auto', 'the grab handle is centred in either direction');
for (const k of ['shell-slide-in-rtl', 'shell-slide-out-rtl']) ok(new RegExp(`@keyframes ${k}\\s*\\{[^@]*translateX\\(-100%\\)`).test(shellCss), `${k} comes from the left edge`);
for (const q of ['(min-width: 600px)', '(min-width: 1200px) and (max-width: 1366px) and (pointer: coarse) and (hover: none)']) {
  ok(shellRules.some((r) => r.media.includes(q) && /:dir\(rtl\)/.test(r.selector) && /shell-slide-in-rtl/.test([...r.decls.values()].join(' '))), `${q}: the side sheet's right-to-left rule`);
}
ok(!shellRules.some((r) => r.media.some((m) => m.includes('max-height: 499.98px')) && /slide/.test([...r.decls.values()].join(' '))), 'a phone held sideways never slides from the side');
// the chip: the menu button keeps its push while the chip is hidden; a row with no glyph keeps its words
ok(shellRules.some((r) => r.selector === '.shell-chip:not([hidden]) + .shell-menu-btn'), 'only a shown chip takes the push to the right');
ok(!shellRules.some((r) => r.selector === '.shell-chip + .shell-menu-btn'), '... never a hidden one');
ok(shellRules.some((r) => r.nested && r.selector === '.shell-chip-glyph:not(:empty) ~ .shell-chip-text'), 'below 480 px only a glyph hides the words');
ok(shellRules.some((r) => r.selector === '.shell-ind:empty' && r.decls.get('display') === 'none'), 'an empty indicator slot takes no room');
// the hosts: each the entity's square at its token; the adjacent host only in Workspace, sticky under the header
for (const [host, token] of [['hero', '--entity-hero'], ['adjacent', '--entity-adjacent'], ['compact', '--entity-compact']]) {
  const r = shellRules.find((x) => x.selector === `:root.shell-root [data-stage="${host}"] .pc-toggle .pc-svg`);
  ok(r && r.decls.get('inline-size') === `var(${token})` && r.decls.get('block-size') === `var(${token})`, `the ${host} host draws the entity at ${token}`);
}
ok(shellRules.some((r) => r.selector === ':root.shell-root:not([data-mode="workspace"]) [data-stage="adjacent"]' && r.decls.get('display') === 'none'), 'the adjacent host shows only in Workspace');
const adj = shellRules.find((r) => r.selector === ':root.shell-root[data-mode="workspace"] [data-stage="adjacent"]');
ok(adj && adj.decls.get('position') === 'sticky' && adj.decls.get('flex-direction') === 'var(--adjacent-flow)' && adj.decls.get('block-size') === 'var(--adjacent-h)', 'the band, strip or column by the tokens');
eq(adj.decls.get('z-index'), 'calc(var(--z-header) - 1)', 'under the header, over the work');
ok(shellRules.some((r) => r.selector === ':root.shell-root[data-mode="workspace"] .shell-frame' && r.decls.get('grid-template-columns') === 'var(--frame-cols)'), 'the frame lays the host and main out');
ok(shellRules.some((r) => r.selector === ':root.shell-root[data-mode="control"] main' && r.decls.get('max-inline-size') === 'var(--content-max)'), 'Control: one centred column');
ok(shellRules.some((r) => r.selector === ':root.shell-root [data-stage="hero"]' && r.decls.get('position') === 'relative'), 'the hero host is positioned (§4.3)');
ok(shellRules.some((r) => r.selector === ':root.shell-root .stage-moving' && [...r.decls.keys()].join() === 'z-index'), 'stage-moving sets only z-index');

// ---- shell.css against RESPONSIVE_SPEC's own tables, read from the spec so the two cannot drift ---------------------
const spec = read('docs/ui/RESPONSIVE_SPEC.md');
const specPart = (title) => {
  const at = spec.indexOf(`\n### ${title}`);
  ok(at >= 0, `RESPONSIVE_SPEC has "### ${title}"`);
  const end = spec.indexOf('\n### ', at + 5);
  return spec.slice(at, end < 0 ? undefined : end);
};
const rows = (text) => text.split('\n').filter((l) => l.startsWith('|') && !/^\|[\s:|-]+\|$/.test(l)).slice(1)
  .map((l) => l.slice(1, -1).split('|').map((c) => c.trim()));
// the tokens on <html> for a viewport and the page's attributes: the :root.shell-root rules, by specificity and order
const rootRules = shellRules.filter((r) => /^:root\.shell-root(\[[\w-]+="[^"]*"\])*$/.test(r.selector) && !r.nested);
function tokensAt(view) {
  const m = mediaMatcher(view);
  const attrs = (sel) => [...sel.matchAll(/\[([\w-]+)="([^"]*)"\]/g)];
  const vars = new Map();
  const apply = rootRules.filter((r) => r.media.every(m) && attrs(r.selector).every(([, k, v]) => view.attrs?.[k] === v))
    .map((r, i) => ({ r, i, spec: attrs(r.selector).length })).sort((x, y) => x.spec - y.spec || x.i - y.i);
  for (const { r } of apply) for (const [k, v] of r.decls) if (k.startsWith('--')) vars.set(k, v);
  return vars;
}
// a CSS length expression in px at a viewport: var(), calc, min, max, clamp, px, vw, svh (insets 0 as in the test browser)
function px(expr, view) {
  const vars = tokensAt(view);
  const outside = { '--safe-t': '0px', '--safe-b': '0px', '--safe-l': '0px', '--safe-r': '0px', ...(view.vvh ? { '--vvh': `${view.vvh}px` } : {}) };
  let e = expr;
  for (let n = 0; n < 30 && /var\(/.test(e); n += 1) {
    e = e.replace(/var\(\s*(--[\w-]+)\s*(?:,\s*([^()]+))?\)/g, (_, name, fb) => `(${vars.get(name) ?? outside[name] ?? fb ?? `MISSING${name}`})`);
  }
  e = e.replace(/(\d*\.?\d+)(px|vw|svh)\b/g, (_, v, u) => `(${v}${u === 'px' ? '' : u === 'vw' ? `*${view.w / 100}` : `*${view.h / 100}`})`)
    .replace(/\b(calc|clamp|min|max)\(/g, (_, f) => ({ calc: '(', clamp: 'C(', min: 'Math.min(', max: 'Math.max(' })[f]);
  ok(/^[\d.\s+\-*/(),CMathinmx]*$/.test(e), `a plain expression: ${expr} -> ${e}`);
  return new Function('C', `return ${e};`)((lo, v, hi) => Math.max(lo, Math.min(v, hi)));
}
const VIEWS = {
  phone: [{ w: 390, h: 844, orient: 'upright' }, { w: 320, h: 568, orient: 'upright' }, { w: 844, h: 390, orient: 'sideways' }, { w: 568, h: 320, orient: 'sideways' }],
  tablet: [{ w: 820, h: 1180, orient: 'upright' }, { w: 1180, h: 820, orient: 'sideways' }, { w: 1366, h: 1024, pointer: 'coarse', hover: 'none', orient: 'sideways' }],
  desktop: [{ w: 1440, h: 900 }, { w: 2560, h: 1440 }],
};
for (const [cls, views] of Object.entries(VIEWS)) for (const v of views) eq(S.deviceClass(mediaMatcher(v)), cls, `${v.w}x${v.h} is a ${cls}`);
// a cell of §2.2 or §6.4: 'same', `value`, upright `a`; sideways `b`, a plain 56px or "20, 30", "1280px; 1600px from 1800px wide"
function cellValues(text, prev) {
  if (text === 'same') return prev;
  const ticks = [...text.matchAll(/`([^`]+)`/g)].map((m) => m[1]);
  if (ticks.length >= 2 && /upright/.test(text) && /sideways/.test(text)) return { upright: [ticks[0]], sideways: [ticks[1]] };
  if (ticks.length === 1 && /^upright/.test(text)) return { upright: [ticks[0]] };
  if (ticks.length === 1) return { all: ticks };
  const [first, more] = text.split(';');
  if (!/^(none|[\d.]+(px|ms|svh)?(,\s*[\d.]+(px|ms|svh)?)*)$/.test(first.trim())) return null;   // (none), (sheet), "set by script"
  const wide = more && /(\S+) from (\d+)px wide/.exec(more);
  return { all: first.split(',').map((x) => x.trim()), ...(wide ? { wide: { value: wide[1], from: Number(wide[2]) } } : {}) };
}
// tokens of the tables that shell.css does not define: theme.css's emblem block, ui.css's measure, the script's --vvh
const ELSEWHERE = new Set(['--emblem-size', '--emblem-target', '--measure', '--vvh', '--vv-top', '--ask-h']);
let compared = 0;
for (const part of ['2.2 The tokens', '6.4 Space, shape, layout sizes']) {
  for (const row of rows(specPart(part))) {
    const tokens = [...row[0].matchAll(/`(--[\w-]+)`/g)].map((m) => m[1]);
    if (!tokens.length || tokens.some((t) => ELSEWHERE.has(t)) || row[1] === '§2.2') continue;
    let prev = null;
    ['phone', 'tablet', 'desktop'].forEach((cls, col) => {
      const cell = cellValues(row[col + 1], prev);
      prev = cell;
      if (!cell) return;
      for (const v of VIEWS[cls]) {
        const values = cell.all ?? (v.orient === 'sideways' ? cell.sideways : cell.upright);
        if (!values) continue;
        tokens.forEach((t, i) => {
          const want = cell.wide && v.w >= cell.wide.from ? cell.wide.value : values[i];
          eq(squash(tokensAt(v).get(t) ?? 'undefined'), squash(want), `${t} at ${v.w}x${v.h} (${cls}) is the spec's ${want}`);
          compared += 1;
        });
      }
    });
  }
}
ok(compared > 150, `the spec's token tables were compared (${compared})`);
for (const row of rows(specPart('6.6 Motion tokens'))) {
  const t = /`(--[\w-]+)`/.exec(row[0])?.[1];
  if (!t || !own.has(t)) continue;
  const want = /^[\d.]+ms/.exec(row[1])?.[0] ?? /^`([^`]+)`/.exec(row[1])?.[1];
  eq(tokensAt(VIEWS.phone[0]).get(t), want, `${t} is the spec's ${want}`);
}
// §2.4: the eight viewports, worked out from the tokens, equal the spec's sizes (Presence, Workspace, compact)
let viewports = 0;
for (const row of rows(specPart('2.4 The eight viewports (Presence, Workspace, compact)'))) {
  const size = /^(\d+)×(\d+)$/.exec(row[0]);
  if (!size) continue;
  const view = { w: Number(size[1]), h: Number(size[2]) };
  const bold = (c) => Number(/\*\*(\d+)\*\*/.exec(c)[1]);
  for (const [token, want] of [['--entity-hero', bold(row[5])], ['--entity-adjacent', bold(row[6])], ['--entity-compact', Number(row[7])]]) {
    const got = px(`var(${token})`, view);
    ok(Math.abs(got - want) <= 0.5, `${row[0]}: ${token} = ${got.toFixed(1)}, the spec says ${want}`);
  }
  viewports += 1;
}
eq(viewports, 8, 'the eight viewports');
// §2.5: the smallest phone with the keyboard open: the hero fits the visible height above the 144 px reserve
const keyboard = { attrs: { 'data-device': 'phone', 'data-keyboard': 'open', 'data-orient': 'portrait', 'data-mode': 'workspace' } };
let kbRows = 0;
for (const row of rows(specPart('2.5 The smallest phone (320×568)'))) {
  if (!/^\d+ px/.test(row[0]) || !/^\d+$/.test(row[1]) || !/\*\*\d+\*\*/.test(row[3] ?? '')) continue;
  const got = px('var(--entity-hero)', { w: 320, h: 568, vvh: Number(row[1]), ...keyboard });
  ok(Math.abs(got - Number(/\*\*(\d+)\*\*/.exec(row[3])[1])) <= 0.5, `keyboard ${row[0]}: hero ${got}`);
  kbRows += 1;
}
eq(kbRows, 3, 'the three keyboards of §2.5');
ok(Math.abs(px('var(--entity-hero)', { w: 320, h: 568 }) - 170.4) < 0.01, 'without the keyboard the hero is its target again');
// §2.6: the band's height, its keyboard size, and when it stops sticking
const band = specPart('2.6 The phone in Workspace mode: the band above the work');
for (const row of rows(band)) {
  const size = /^(\d+)×(\d+)$/.exec(row[0]);
  if (!size || !/^[\d.]+$/.test(row[2])) continue;
  const got = px('var(--adjacent-band-h)', { w: Number(size[1]), h: Number(size[2]) });
  ok(Math.abs(got - Number(row[2])) <= 0.5, `${row[0]}: the band is ${got.toFixed(1)} px, the spec says ${row[2]}`);
}
const kbBand = Number(/`--entity-adjacent-kb` \(72 px, band (\d+)\)/.exec(band)[1]);
eq(px('var(--adjacent-band-h)', { w: 320, h: 568, vvh: 308, ...keyboard }), kbBand, `the band with the keyboard open is ${kbBand} px`);
const [, reserve, least] = /`--vvh` − (\d+) is below (\d+) px/.exec(band).map(Number);
const stick = shellRules.find((r) => r.selector.includes('[data-keyboard="open"][data-mode="workspace"] [data-stage="adjacent"]'));
ok(stick && stick.selector.includes('[data-orient="portrait"]'), 'the rule for the upright band');
const top = (vvh) => px(stick.decls.get('inset-block-start'), { w: 320, h: 568, vvh, ...keyboard });
eq(top(reserve + least), 56, `with ${least} px of work left it still sticks under the header`);
ok(top(reserve + least - 1) < -10000, 'with less it scrolls with the work (its offset is far above the screen)');
ok(top(188) < -10000 && top(268) === 56 && top(544) === 56, 'the 380 px keyboard of §2.6 unsticks it; the others do not');
// §3: the gutter G, and the work's width beside the column (desktop, tablet and phone held sideways)
const layouts = specPart('3.2 Workspace mode');
const G = /`G` is the page gutter: (\d+) px on phones, (\d+) px from 600 px, (\d+) px from 1200 px/.exec(spec).slice(1).map(Number);
for (const [view, gutter] of [[{ w: 1440, h: 900 }, G[2]], [{ w: 1180, h: 820 }, G[1]], [{ w: 844, h: 390 }, G[0]]]) {
  const want = Number(new RegExp(`${view.w} − [^=\\n]*= (\\d+)`).exec(layouts)[1]);
  const got = view.w - 2 * gutter - px('var(--entity-col)', view) - px('var(--frame-gap)', view);
  ok(Math.abs(got - want) <= 0.5, `${view.w}x${view.h}: the work is ${got.toFixed(1)} px beside the column, the spec says ${want}`);
  eq(tokensAt(view).get('--adjacent-flow'), 'column', `${view.w}x${view.h}: a column`);
}
eq(px('var(--adjacent-band-h)', { w: 820, h: 1180 }), Number(/presence strip, (\d+) high/.exec(layouts)[1]), 'the upright tablet\'s strip');
ok(Math.abs(px('var(--adjacent-band-h)', { w: 390, h: 844 }) - Number(/presence band, (\d+) high/.exec(layouts)[1])) <= 0.5, 'the upright phone\'s band');
for (const view of [{ w: 390, h: 844 }, { w: 820, h: 1180 }]) {
  eq([tokensAt(view).get('--adjacent-flow'), tokensAt(view).get('--frame-cols')], ['row', 'minmax(0, 1fr)'], `${view.w}x${view.h}: a band or strip above the work`);
}

// ---- the sources: no browser name, no markup strings, no styles, no storage, no polling, no entity -------------------
const sources = Object.fromEntries(['destinations.mjs', 'shell.mjs', 'shell.css'].map((f) => [f, read(`src/neuroscifi/presence/web/${f}`)]));
for (const [f, text] of Object.entries(sources)) {
  ok(!/userAgent|userAgentData|navigator\.platform|navigator\.vendor/.test(text), `${f}: never reads the browser's name`);
  ok(!/NeuroS/i.test(text), `${f}: no product name`);
}
ok(!/^\s*import\b/m.test(sources['destinations.mjs']), 'destinations.mjs imports nothing');
eq([...sources['shell.mjs'].matchAll(/^\s*(?:import|export)\b[^;]*\bfrom\s+'([^']+)'/gm)].map((m) => m[1]),
  ['./destinations.mjs', './agent.mjs', './destinations.mjs'],
  'shell.mjs imports only the table and the agent\'s words (package W: a hint reads as it is shown), nothing that touches the entity');
for (const f of ['destinations.mjs', 'shell.mjs']) {
  const text = sources[f];
  ok(!/innerHTML|outerHTML|insertAdjacentHTML|\.style\b|cssText|setAttribute\(\s*['"]style/.test(text), `${f}: no markup strings or styles`);
  // memory only (ADR-102), but for the one stored preference of §6.2 (single-key shortcuts), under SINGLE_KEYS_KEY
  const rest = text.replace(/store\?\.(?:getItem|setItem)\(SINGLE_KEYS_KEY\b/g, '').replace(/win\.localStorage \?\? null/, '');
  ok(!/localStorage|sessionStorage|indexedDB|document\.cookie|getItem|setItem/.test(rest), `${f}: memory only, but the single-key preference`);
  ok(!/setInterval|requestAnimationFrame|fetch\(|XMLHttpRequest|EventSource/.test(text), `${f}: no polling, no frame loop, no request`);
}

// ---- routeState, focus policy, recents ---------------------------------------------------------------------------
eq(S.routeState(D.resolve('console', '#presence')), { 'data-mode': 'presence', 'data-group': 'presence', 'data-view': 'presence', 'data-item': null }, 'Presence');
eq(S.routeState(D.resolve('console', '#knowledge/12')), { 'data-mode': 'workspace', 'data-group': 'mind', 'data-view': 'knowledge', 'data-item': '12' }, 'an item view');
eq(S.routeState(D.resolve('console', '#overview')), { 'data-mode': 'control', 'data-group': 'system', 'data-view': 'overview', 'data-item': null }, 'Control');
eq(S.routeState(D.resolve('pocket', '#mark')), { 'data-mode': 'workspace', 'data-group': 'workspace', 'data-view': 'field', 'data-item': null }, 'Pocket anchor');
eq(S.routeState(null), { 'data-mode': 'locked', 'data-group': null, 'data-view': null, 'data-item': null }, 'locked');
eq(S.MODE_HOST, { presence: 'hero', workspace: 'adjacent', control: 'compact', locked: 'compact' }, 'hosts per mode');
eq(['touch', 'pen', 'mouse', 'keyboard'].map(S.focusTarget), ['menuTitle', 'menuTitle', 'menuSearch', 'menuSearch'], 'focus on open');
eq([S.openSource({ pointerType: 'touch' }), S.openSource({ pointerType: 'pen' }), S.openSource({ pointerType: 'mouse' }),
  S.openSource({ pointerType: 'touch', keyboard: true }), S.openSource({})], ['touch', 'pen', 'mouse', 'keyboard', 'keyboard'], 'what opened the menu');
const recents = new S.Recents();
for (const id of ['research', 'overview', 'teach', 'graphs', 'memory', 'voice', 'research']) recents.visit(D.byId('console', id));
recents.visit(D.byId('console', 'knowledge'), '12');
eq(recents.entries().map((r) => r.id), ['knowledge', 'research', 'voice', 'memory', 'graphs'], 'five, newest first, no repeats');
eq(recents.entries()[0], { id: 'knowledge', item: '12', hash: '#knowledge/12', label: 'An item in Knowledge' }, 'an unnamed item: plain words, never its id');
recents.name(D.byId('console', 'knowledge'), '12', 'Photosynthesis');
eq(recents.entries()[0].label, 'Knowledge: Photosynthesis', 'named by the app');
recents.visit(D.byId('console', 'overview')); recents.visit(D.byId('console', 'knowledge'), '12');
eq(recents.entries()[0].label, 'Knowledge: Photosynthesis', 'the name stays on a later visit');
recents.visit(D.byId('console', 'knowledge'), '13', 'Light');
eq(recents.entries()[0].label, 'Knowledge: Light', 'or named on the visit');

// ---- the order of closing a sheet and navigating (RESPONSIVE_SPEC §5.3) -------------------------------------------
const run = (events) => {
  let state = S.SHEET_IDLE;
  const log = [];
  for (const e of events) { const next = S.sheetStep(state, e); state = next.state; log.push(next.effects.map((x) => (x.hash ? `${x.do} ${x.hash}` : x.do))); }
  return { log, state };
};
eq(run([{ type: 'open', kind: 'bottom' }, { type: 'choose', hash: '#research' }, { type: 'popstate' }]).log,
  [['push'], ['close', 'back'], ['navigate #research']], 'bottom sheet: close, back, and navigate only after its popstate');
eq(run([{ type: 'open', kind: 'side' }, { type: 'choose', hash: '#research' }]).state.pending, '#research', 'the address waits for the popstate');
eq(run([{ type: 'open', kind: 'panel' }, { type: 'choose', hash: '#teach' }]).log, [[], ['close', 'navigate #teach']], 'the anchored panel pushes nothing');
eq(run([{ type: 'open', kind: 'side' }, { type: 'dismiss' }, { type: 'popstate' }]).log, [['push'], ['close', 'back'], []], 'dismiss removes its entry');
eq(run([{ type: 'open', kind: 'bottom' }, { type: 'popstate' }, { type: 'popstate' }]).log, [['push'], ['close'], []], 'the browser\'s back closes the sheet only');
eq(run([{ type: 'open', kind: 'panel' }, { type: 'popstate' }]).log, [[], ['close']], 'the browser\'s back closes the anchored panel too');
const reopened = run([{ type: 'open', kind: 'bottom' }, { type: 'choose', hash: '#a' }, { type: 'reopen' }, { type: 'popstate' }]);
eq([reopened.log, reopened.state], [[['push'], ['close', 'back'], [], ['close']], { open: false, pushed: false, awaitingPop: false, pending: null }],
  'reopened while closing: open again on its kept entry, the address dropped; a later back closes it');
eq(run([{ type: 'open', kind: 'side' }, { type: 'dismiss' }, { type: 'reopen' }]).state, { open: true, pushed: true, awaitingPop: false, pending: null }, 'a dismiss reverses too');
eq(run([{ type: 'open', kind: 'panel' }, { type: 'dismiss' }, { type: 'reopen' }]).state, { open: true, pushed: false, awaitingPop: false, pending: null }, 'the panel reverses with no entry');
eq(run([{ type: 'open', kind: 'panel' }, { type: 'reopen' }]).log, [[], []], 'reopen while open does nothing');
eq(run([{ type: 'open', kind: 'bottom' }, { type: 'open', kind: 'bottom' }]).log, [['push'], []], 'open twice pushes once');
eq(run([{ type: 'choose', hash: '#voice' }]).log, [['navigate #voice']], 'nothing open: navigate');
eq(run([{ type: 'dismiss' }, { type: 'popstate' }]).log, [[], []], 'nothing to close');
eq(run([{ type: 'open', kind: 'bottom' }, { type: 'choose', hash: '#a' }, { type: 'popstate' }]).state, { ...S.SHEET_IDLE }, 'back to idle');

// ---- the attention chip's model (§6.3) --------------------------------------------------------------------------------
const cap = (source, kind, on) => ({ source, kind, on });
const said = (x) => (x === null ? null : x.text);       // a feeder returns { text, urgency } or null
let a = new S.Attention();
eq(a.app, undefined, 'the model needs no app');
eq(a.chip().hidden, true, 'nothing lit at rest');
eq(a.capture(cap('voice', 'microphone', true)), { text: 'Microphone on', urgency: 2 }, 'a capture lights row 2 and says so, with its urgency');
eq(a.capture(cap('voice', 'microphone', true)), null, 'started twice: still one entry, nothing new to say');
eq(a.rows().length, 1, 'one entry per source and kind');
eq([a.chip().text, a.chip().look, a.chip().glyph], ['Microphone on', 'privacy', 'mic'], 'inverted graphite with its glyph');
eq(said(a.capture(cap('voice', 'microphone', false))), 'Microphone off', 'stopped once');
eq(a.chip().hidden, true, 'off when its source says stop');
eq(a.capture(cap('dictation', 'microphone', false)), null, 'stop without start changes nothing');
eq(a.rows(), [], '... and lights nothing');
a.capture(cap('voice', 'microphone', true));
a.capture(cap('dictation', 'microphone', true));
eq([a.rows().length, a.chip().text, a.chip().more, a.chip().name], [2, 'Microphone on', 1, 'Microphone on, and 1 more'], 'two sources of one kind');
a.capture(cap('voice', 'microphone', false));
eq([a.chip().hidden, a.rows()[0].source], [false, 'dictation'], 'one source stopping leaves the other lit');
a.capture(cap('dictation', 'microphone', false));
eq(a.chip().hidden, true, 'both stopped');
for (const bad of [{ source: 'voice', kind: 'microphone' }, { source: 'voice', kind: 'microphone', on: 'yes' }, null, undefined, 'voice']) {
  eq(a.capture(bad), null, `neither start nor stop: ignored: ${JSON.stringify(bad)}`);
}
eq(a.rows(), [], 'nothing inferred from events that say neither');
// a start from an unknown source or kind is never dropped: a generic row, off by the same source and kind
for (const odd of [cap('radio', 'microphone', true), cap('voice', 'speaker', true), { kind: 'camera', on: true }, { on: true }]) {
  a = new S.Attention();
  eq(said(a.capture(odd)), 'Microphone or camera in use', `a live capture still shows: ${JSON.stringify(odd)}`);
  eq([a.chip().hidden, a.chip().look, a.rows()[0].urgency, a.rows()[0].target], [false, 'privacy', 2, null], '... as row 2, with nowhere to go');
  eq(said(a.capture({ ...odd, on: false })), 'Microphone or camera off', '... and its stop turns it off');
  eq(a.rows(), [], '... gone');
}
a = new S.Attention();
eq(said(a.capture({ source: 'voice-check', kind: 'microphone', state: 'start' })), 'Microphone on', 'state: start is read');
eq(said(a.capture({ source: 'voice-check', kind: 'microphone', state: 'stop' })), 'Microphone off', 'state: stop is read');
eq(said(a.capture(cap('voice', 'camera', true))), 'Camera on', 'a camera');
a.capture(cap('voice', 'camera', false));
a = new S.Attention();
eq(a.capture(cap('sensing', 'sensors', true)), { text: 'Sensing on', urgency: 3 }, 'sensing lights row 3');
eq([a.rows()[0].urgency, a.rows()[0].target, a.rows()[0].dest, a.rows()[0].glyph], [3, '#sensor', 'field', 'sensor'], 'row 3 goes to the sensor section');
eq(said(a.capture(cap('sensing', 'sensors', false))), 'Sensing stopped', 'sensing stopped');
// sensing with the microphone and the camera (mobile.js:167-169): two rows that never switch each other off
a.capture(cap('sensing', 'microphone', true));
a.capture(cap('sensing', 'camera', true));
eq(a.rows().map((r) => [r.text, r.glyph]), [['Sensing with the microphone', 'mic'], ['Sensing with the camera', 'camera']], 'one row per kind');
eq(said(a.capture(cap('sensing', 'camera', false))), 'Camera off', 'the camera stops');
eq(a.rows().map((r) => r.text), ['Sensing with the microphone'], '... the microphone stays lit');
a.capture(cap('sensing', 'microphone', false));
eq(said(a.capture(cap('mark-voice', 'microphone', true))), 'Microphone on', 'Mark an activity by voice');
eq(a.rows()[0].target, '#mark', '... goes to Mark');
a.capture(cap('mark-voice', 'microphone', false));
// each row on and off
a = new S.Attention();
eq(a.server(true), null, 'row 1 is said by the page\'s own alert');
eq([a.rows()[0].text, a.rows()[0].look], ['Server stopped', 'offline'], 'row 1');
a.server(false);
eq(a.questions({ waiting: false, count: 3 }), null, 'row 4 follows the condition, not the count');
eq(a.rows(), [], 'not lit by a count');
eq(a.questionCount(5), null, 'the header\'s count alone lights nothing');
eq(a.questions({ waiting: true }), { text: '5 questions wait for you', urgency: 4 }, 'lit by the channel, with the newest number');
eq(a.rows()[0].text, '5 questions', 'row 4 words');
eq(said(a.questions({ waiting: true, count: 1 })), '1 question waits for you', 'the channel\'s newer number');
eq(said(a.questionCount(2)), '2 questions wait for you', 'the header\'s newer number');
eq(said(a.questions({ waiting: true, count: 0 })), 'Something waits for you', 'an approval without questions');
eq(a.rows()[0].text, 'Waiting for you', '... in plain words');
eq(a.rows()[0].glyph, '?', '... with a glyph while no number is known, so it drops its words like the other rows');
eq(a.questions({ waiting: false }), null, 'off');
eq(said(a.writes(true)), 'Writes paused', 'row 5');
eq([a.rows()[0].look, a.rows()[0].target], ['warn', '#overview'], 'row 5 goes to Overview');
eq(a.writes(false), null, 'row 5 off');
eq(said(a.enrolment(1)), '1 device waits for you', 'row 8');
eq(said(a.enrolment(3)), '3 devices wait for you', 'row 8 count');
eq(a.rows()[0].target, '#autoNodes', 'row 8 goes to the list of devices');
eq(a.enrolment(0), null, 'row 8 off');
a = new S.Attention();
eq(a.link({ ok: false, text: 'Paired · machine unreachable' }), { text: 'Paired · machine unreachable', urgency: 6 }, 'row 6 with the link state\'s own words');
eq(a.link({ ok: true, text: 'Paired with your machine' }), null, 'row 6 off when the app says the link is right, whatever its words');
eq(a.rows(), [], '... "Paired with your machine" never lights the chip');
a.link({ ok: true, text: 'Phone only' });
eq(a.rows(), [], '... nor "Phone only"');
eq(said(a.link({ ok: false })), 'Not linked to your machine', 'a wrong link without words');
eq(a.link(null), null, 'null turns it off');
for (const bad of ['Offline', { text: 'x' }, { ok: 'no' }]) { assert.throws(() => a.link(bad), TypeError); checks += 1; }
eq(said(a.review(1)), '1 observation to review', 'row 7');
eq(a.rows()[0].text, '1 to review', 'row 7 words');
eq(a.review(0), null, 'row 7 off');
// priority order
a = new S.Attention();
a.enrolment(2); a.review(1); a.link({ ok: false, text: 'Offline' }); a.writes(true); a.questions({ waiting: true, count: 2 });
a.capture(cap('sensing', 'sensors', true)); a.capture(cap('voice', 'microphone', true)); a.server(true);
eq(a.rows().map((r) => r.urgency), [1, 2, 3, 4, 5, 6, 7, 8], 'rows in priority order, whatever the order they lit');
eq([a.chip().text, a.chip().more], ['Server stopped', 7], 'the chip shows the most urgent and the rest as a count');
a.server(false);
eq(a.chip().text, 'Microphone on', 'then the next');
assert.throws(() => a.set('x', { text: 'x', urgency: 9 }), TypeError); checks += 1;
assert.throws(() => a.set('x', { text: ' ', urgency: 2 }), TypeError); checks += 1;
eq(said(a.set('custom', { text: 'Look here', urgency: 5, look: 'neon' })), 'Look here', 'the general setter');
eq(a.rows().find((r) => r.key === 'custom').look, 'waiting', 'an unknown look falls back to the quiet one');

// ---- the menu's model ----------------------------------------------------------------------------------------------
let model = S.menuModel({ app: 'console' });
eq([model.needsYou, model.results, model.recent, model.groups.map((x) => x.group)], [[], null, [], [...D.GROUPS]], 'at rest: the four groups');
a = new S.Attention();
a.capture(cap('voice', 'microphone', true));
model = S.menuModel({ app: 'console', attention: a.rows(), query: 'stat' });
eq([model.needsYou.length, model.results[0].id, model.groups], [1, 'overview', []], 'Needs you stays while searching');
const rec = new S.Recents();
rec.visit(D.byId('pocket', 'research')); rec.visit(D.byId('pocket', 'spark'));
eq(S.menuModel({ app: 'pocket', recents: rec.entries(), current: { id: 'spark', item: null } }).recent, [], 'recents: the current page and the unallowed are left out');
eq(S.menuModel({ app: 'pocket', capabilities: { research: true }, recents: rec.entries() }).recent.map((r) => r.id), ['spark', 'research'], 'recents once allowed');

// ---- mountShell in a small fake DOM ----------------------------------------------------------------------------------
class Node {
  constructor(tag, doc) {
    this.tagName = tag.toUpperCase(); this.ownerDocument = doc; this.childNodes = []; this.parentNode = null;
    this.attributes = new Map(); this.listeners = new Map(); this.value = ''; this.open = false; this.anims = [];
    const self = this;
    this.classList = {
      add: (...n) => { const s = self.#classes(); n.forEach((x) => s.add(x)); self.#setClasses(s); },
      remove: (...n) => { const s = self.#classes(); n.forEach((x) => s.delete(x)); self.#setClasses(s); },
      toggle: (n, force) => { const s = self.#classes(); const on = force === undefined ? !s.has(n) : !!force; if (on) s.add(n); else s.delete(n); self.#setClasses(s); return on; },
      contains: (n) => self.#classes().has(n),
    };
  }
  #classes() { return new Set((this.getAttribute('class') ?? '').split(/\s+/).filter(Boolean)); }
  #setClasses(s) { this.attributes.set('class', [...s].join(' ')); }
  get id() { return this.getAttribute('id') ?? ''; }
  get hidden() { return this.attributes.has('hidden'); }
  set hidden(v) { if (v) this.attributes.set('hidden', ''); else this.attributes.delete('hidden'); }
  set innerHTML(_) { throw new Error('innerHTML is not used'); }
  get firstChild() { return this.childNodes[0] ?? null; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === this.ownerDocument.documentElement; }
  #adopt(k) { const n = typeof k === 'string' ? { text: k, parentNode: null } : k; if (n.parentNode) n.parentNode.childNodes = n.parentNode.childNodes.filter((c) => c !== n); n.parentNode = this; return n; }
  append(...kids) { for (const k of kids) this.childNodes.push(this.#adopt(k)); }
  prepend(...kids) { this.childNodes.unshift(...kids.map((k) => this.#adopt(k))); }
  after(n) { const p = this.parentNode; const at = p.childNodes.indexOf(this); p.#adopt(n); p.childNodes.splice(at + 1, 0, n); }
  replaceChildren(...kids) { for (const c of this.childNodes) c.parentNode = null; this.childNodes = []; this.append(...kids); }
  contains(n) { for (let x = n; x; x = x.parentNode) if (x === this) return true; return false; }
  setAttribute(k, v) { assert.notEqual(k.toLowerCase(), 'style', 'no style attribute'); assert.ok(!/^on/i.test(k), 'no event attribute'); this.attributes.set(k, String(v)); }
  getAttribute(k) { return this.attributes.has(k) ? this.attributes.get(k) : null; }
  removeAttribute(k) { this.attributes.delete(k); }
  addEventListener(type, fn) { if (!this.listeners.has(type)) this.listeners.set(type, []); this.listeners.get(type).push(fn); }
  dispatch(type, props = {}) {
    const ev = { type, target: this, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...props };
    for (let n = this; n; n = n.parentNode) for (const fn of n.listeners?.get(type) ?? []) fn(ev);
    for (const fn of this.ownerDocument.listeners.get(type) ?? []) fn(ev);
    return ev;
  }
  click(detail = 0) { return this.dispatch('click', { detail }); }
  focus() { this.ownerDocument.activeElement = this; }
  closest(sel) {
    const href = { 'a[href="#main"]': (h) => h === '#main', 'a[href^="#"]': (h) => h?.startsWith('#') }[sel];
    for (let n = this; n && n.tagName; n = n.parentNode) if (href && n.tagName === 'A' && href(n.getAttribute('href'))) return n;
    return null;
  }
  matches(sel) { return sel === S.TEXT_ENTRY && (['TEXTAREA', 'SELECT'].includes(this.tagName) || (this.tagName === 'INPUT' && ['search', 'text', null].includes(this.getAttribute('type')))); }
  scrollIntoView() { this.scrolled = true; }
  getAnimations() { return this.anims; }
  showModal() { assert.equal(this.tagName, 'DIALOG'); this.open = true; }
  close() { this.open = false; this.dispatch('close'); }
  set textContent(t) { this.replaceChildren(String(t)); }
  get textContent() { return this.childNodes.map((c) => (c.text !== undefined ? c.text : c.textContent)).join(''); }
}
function fakePage({ hash = '', app = 'console', width = 'phone', stored = {}, extra = () => {} } = {}) {
  const doc = { listeners: new Map(), activeElement: null };
  doc.addEventListener = (t, f) => { if (!doc.listeners.has(t)) doc.listeners.set(t, []); doc.listeners.get(t).push(f); };
  doc.createElement = (t) => new Node(t, doc);
  doc.createElementNS = (ns, t) => { assert.equal(ns, 'http://www.w3.org/2000/svg'); return new Node(t, doc); };
  const walk = (n, pred) => { if (pred(n)) return n; for (const c of n.childNodes ?? []) { const f = c.tagName && walk(c, pred); if (f) return f; } return null; };
  doc.getElementById = (id) => walk(doc.documentElement, (n) => n.getAttribute?.('id') === id);
  doc.querySelector = (sel) => walk(doc.documentElement, (n) => n.tagName === sel.toUpperCase());
  const html = new Node('html', doc);
  doc.documentElement = html;
  html.setAttribute('data-app', app);
  doc.body = new Node('body', doc);
  html.append(doc.body);
  const el = (tag, id, parent, attrs = {}) => { const n = new Node(tag, doc); if (id) n.setAttribute('id', id); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); parent.append(n); return n; };
  const skip = el('a', null, doc.body, { href: '#main', class: 'skip' });
  const header = el('header', null, doc.body);
  el('a', 'emblem', header, { href: '#presence' });
  const main = el('main', 'main', doc.body);
  for (const d of D.forApp(app)) for (const s of d.sections) if (!doc.getElementById(s)) { const sec = el('section', s, main); el('h2', d.heading, sec, { tabindex: '-1' }); }
  if (app === 'console') {
    el('span', 'activeCount', main);
    el('ul', 'autoNodes', doc.getElementById('autonomy'));
    el('div', 'reportCard', doc.getElementById('research'));
  }
  extra({ el, doc, main });
  const win = { listeners: new Map(), timers: [], pushed: [], replaced: [], backs: 0, store: new Map(Object.entries(stored)) };
  win.addEventListener = (t, f) => { if (!win.listeners.has(t)) win.listeners.set(t, []); win.listeners.get(t).push(f); };
  win.fire = (type, props = {}) => { const ev = { type, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...props }; for (const f of win.listeners.get(type) ?? []) f(ev); return ev; };
  win.setTimeout = (f, ms) => { win.timers.push([f, ms]); return win.timers.length; };
  win.localStorage = { getItem: (k) => win.store.get(k) ?? null, setItem: (k, v) => win.store.set(k, String(v)) };
  let current = hash;
  win.location = { get hash() { return current; }, set hash(h) { const was = current; current = h; if (h !== was) win.fire('hashchange'); }, get href() { return `http://page.invalid/${current}`; } };
  win.history = { state: null,
    pushState: (s, t, u) => { win.history.state = s; win.pushed.push(u); },
    replaceState: (s, t, u) => { win.history.state = s; if (u !== undefined) { win.replaced.push(u); if (u.startsWith('#')) current = u; } },
    back: () => { win.backs += 1; } };
  // the browser's back or forward onto an entry: popstate with that entry's state, then hashchange if the hash differs
  win.traverse = (h, state = { nsfEntry: true }) => { const was = current; current = h; win.history.state = state; win.fire('popstate', { state }); if (h !== was) win.fire('hashchange'); };
  win.matchMedia = (q) => ({ matches: width !== 'phone' && (q === '(min-width: 600px)' || (width === 'desktop' && q === '(min-width: 1200px)')), addEventListener() {} });
  return { doc, win, html, main, skip, header };
}
const tick = () => new Promise((r) => setImmediate(r));
const texts = (n) => (n.text !== undefined ? [n.text] : (n.childNodes || []).flatMap(texts));
const find = (n, pred) => (pred(n) ? n : (n.childNodes || []).map((c) => (c.tagName ? find(c, pred) : null)).find(Boolean) ?? null);
const findAll = (n, pred) => [...(pred(n) ? [n] : []), ...(n.childNodes || []).flatMap((c) => (c.tagName ? findAll(c, pred) : []))];
const shown = (n) => { for (let x = n; x; x = x.parentNode) if (x.hidden === true) return false; return true; };
const heads = (menu) => findAll(menu, (n) => n.tagName === 'H3' && shown(n)).map((h) => texts(h).join(''));
const dests = (menu, all = false) => findAll(menu, (n) => n.getAttribute?.('data-dest') && (all || shown(n))).map((l) => l.getAttribute('data-dest'));
const realNow = Date.now;
let now = 1_000_000;
Date.now = () => now;

{
  const { doc, win, html, main, skip } = fakePage({ app: 'console' });
  const routes = [];
  const intercepted = [];
  const stopped = [];
  const shell = S.mountShell({ app: 'console', doc, win, onRoute: (r) => routes.push(r),
    intercept: (h) => { intercepted.push(h); return h.startsWith('#token='); },
    stops: { voice: { label: 'Turn the microphone off', run: () => stopped.push('voice') } } });
  eq([html.getAttribute('data-mode'), html.getAttribute('data-group'), html.getAttribute('data-view')], ['presence', 'presence', 'presence'], 'an empty address opens Presence');
  ok(html.classList.contains('shell-root'), 'the shell switches shell.css on');
  eq([html.getAttribute('data-device'), html.getAttribute('data-orient')], ['phone', 'landscape'], 'the device class is mirrored');
  eq([routes.length, routes[0].dest.id, routes[0].focus], [1, 'presence', false], 'onRoute at load moves no focus');
  eq(win.history.state, { nsfEntry: true }, 'the entry is stamped as the shell\'s, so back/forward can be told apart');
  const btn = doc.getElementById('menuBtn');
  eq(['aria-haspopup', 'aria-controls', 'aria-expanded', 'aria-keyshortcuts', 'type'].map((k) => btn.getAttribute(k)),
    ['dialog', 'menu', 'false', 'Control+K Meta+K /', 'button'], 'the menu button\'s role and keys');
  eq(texts(btn).join(''), 'Menu', 'its accessible name is "Menu"');
  const chip = doc.getElementById('attention');
  eq([chip.hidden, chip.getAttribute('aria-haspopup'), chip.getAttribute('aria-controls')], [true, 'dialog', 'attentionList'], 'the chip is hidden at rest');
  eq(doc.getElementById('shellLive').getAttribute('aria-live'), 'polite', 'one polite live region');
  eq(main.getAttribute('tabindex'), '-1', 'main can take the focus (the fallback of every return)');
  const menu = doc.getElementById('menu');
  eq([menu.tagName, menu.getAttribute('aria-labelledby'), doc.getElementById('menuTitle').getAttribute('tabindex')], ['DIALOG', 'menuTitle', '-1'], 'the menu is a labelled dialog');
  eq(doc.getElementById('menuSearch').getAttribute('type'), 'search', 'its search field');
  ok(find(menu, (n) => n.tagName === 'LABEL' && n.getAttribute('for') === 'menuSearch' && texts(n).join('') === 'Go to'), 'the search field is labelled "Go to"');
  // every entry and both counts are in the document from the mount, before the menu ever opens (§3.5; review 2, 8)
  eq(dests(menu, true), D.forApp('console').map((e) => e.id), 'every console entry is built at mount');
  for (const [count, dest] of [['openCount', 'questions'], ['activeCount', 'research']]) {
    const c = doc.getElementById(count);
    ok(c && find(menu, (n) => n.getAttribute?.('data-dest') === dest).contains(c), `#${count} is in its entry at mount (loadHeader finds it)`);
  }
  eq(findAll(doc.documentElement, (n) => n.getAttribute?.('id') === 'activeCount').length, 1, 'the page\'s own count is adopted, not copied');

  doc.activeElement = btn;
  win.fire('keydown', { key: 'k', ctrlKey: true });
  eq([menu.open, doc.activeElement.id, btn.getAttribute('aria-expanded')], [true, 'menuSearch', 'true'], 'Ctrl+K opens it on the search field');
  eq(win.pushed.length, 1, 'a sheet on a phone adds one history entry');
  eq(heads(menu), [...D.GROUPS], 'the four groups (no Recent yet, nothing needs you)');
  eq(dests(menu), D.forApp('console').map((e) => e.id), 'every console destination by data-dest');
  eq(findAll(menu, (n) => n.getAttribute?.('data-dest') && shown(n)).map((l) => l.getAttribute('href')), D.forApp('console').map((e) => e.hash), 'each a link to its address');
  eq(findAll(menu, (n) => n.getAttribute?.('aria-current') === 'page').map((l) => l.getAttribute('data-dest')), ['presence'], 'the current page');
  const search = doc.getElementById('menuSearch');
  doc.getElementById('menuTitle').focus();
  win.fire('keydown', { key: '/' });
  ok(menu.open, '/ never closes the menu (only Ctrl/Cmd+K toggles)');
  search.focus();
  menu.dispatch('keydown', { key: 'Enter' });
  eq([menu.open, win.location.hash, win.backs], [true, '', 0], 'Enter in the empty search field goes nowhere');
  search.value = 'stat';
  search.dispatch('input');
  eq(heads(menu), ['Matches'], 'typing filters');
  eq(dests(menu)[0], 'overview', 'ranked');
  eq(dests(menu, true).length, D.forApp('console').length, '... and every entry stays in the document');
  menu.dispatch('keydown', { key: 'ArrowDown' });
  eq(doc.activeElement.getAttribute('data-dest'), 'overview', '↓ from the search enters the list');
  menu.dispatch('keydown', { key: 'ArrowUp' });
  eq(doc.activeElement.id, 'menuSearch', '↑ from the first entry returns to the search');
  const cancel = menu.dispatch('cancel');
  ok(cancel.defaultPrevented, 'Esc is the shell\'s');
  await tick();
  eq([menu.open, doc.activeElement, btn.getAttribute('aria-expanded'), win.backs], [false, btn, 'false', 1], 'Esc closes, removes its entry and returns the focus');
  win.fire('popstate', { state: { nsfEntry: true } });

  // touch: the heading, then close first and navigate after the popstate
  btn.dispatch('pointerdown', { pointerType: 'touch' });
  btn.click(1);
  eq([menu.open, doc.activeElement.id, heads(menu)], [true, 'menuTitle', [...D.GROUPS]], 'opened by touch: the heading, no keyboard rises; the query is cleared');
  find(menu, (n) => n.getAttribute?.('data-dest') === 'research').click(1);
  await tick();
  eq([menu.open, win.location.hash, win.backs], [false, '', 2], 'chosen: closed and back first, the address untouched');
  win.fire('popstate', { state: { nsfEntry: true } });
  await tick();
  eq([win.location.hash, html.getAttribute('data-view'), html.getAttribute('data-mode'), html.getAttribute('data-group')],
    ['#research', 'research', 'workspace', 'workspace'], 'then it navigates');
  eq([doc.activeElement.id, routes.at(-1).focus, routes.at(-1).from.id], ['h-research', true, 'presence'], 'focus on the destination\'s heading');
  // a place inside the page already open: scrolled to, no new route and no new loads
  const before = routes.length;
  win.location.hash = '#reportCard';
  eq([routes.length, doc.getElementById('reportCard').scrolled, html.getAttribute('data-view')], [before, true, 'research'], 'an in-page anchor runs no loaders again');

  // the capture event lights the chip and "Needs you"; announcements wait their turn and are joined, urgent first
  now += 10_000;
  win.fire('nsf:capture', { detail: { source: 'voice', kind: 'microphone', on: true } });
  eq([chip.hidden, chip.getAttribute('aria-label'), chip.getAttribute('data-look')], [false, 'Microphone on', 'privacy'], 'the chip lights');
  eq(texts(doc.getElementById('shellLive')).join(''), 'Microphone on', 'and says so');
  btn.click(0);
  eq(heads(menu).slice(0, 2), ['Needs you', 'Recent'], '"Needs you" is the first group, then Recent');
  const need = find(menu, (n) => n.getAttribute?.('class') === 'shell-need');
  eq(texts(need), ['Microphone on', 'Turn the microphone off', 'Go to Voice'], 'its words, its own stop and where it is');
  const stop = find(need, (n) => n.tagName === 'BUTTON');
  stop.focus();
  stop.click(0);
  eq(stopped, ['voice'], 'the stop runs the path\'s own action');
  win.fire('nsf:capture', { detail: { source: 'dictation', kind: 'microphone', on: true } });   // the list re-renders
  ok(doc.activeElement !== stop && doc.activeElement.getAttribute('data-key') === 'need:capture:voice:microphone:act' && doc.activeElement.isConnected,
    'a re-render keeps the focus on the same control (by its key)');
  win.fire('nsf:capture', { detail: { source: 'voice', kind: 'microphone', on: false } });
  eq(doc.activeElement, search, '... and when that control is gone, on the search field, never on nothing');
  win.fire('nsf:capture', { detail: { source: 'dictation', kind: 'microphone', on: false } });
  menu.dispatch('cancel');
  await tick();
  win.fire('popstate', { state: { nsfEntry: true } });
  eq(chip.hidden, true, 'off when the sources say stop');
  eq(win.timers.length, 1, 'what arrives within 1.5 s waits for one timer');
  win.timers[0][0]();
  eq(texts(doc.getElementById('shellLive')).join(''), 'Microphone on. Microphone off', '... and is said together, nothing lost');
  now += 10_000;
  shell.signals.questions({ waiting: true, count: 1 });
  win.fire('nsf:capture', { detail: { source: 'sensing', kind: 'sensors', on: true } });
  win.fire('nsf:capture', { detail: { source: 'voice', kind: 'microphone', on: true } });
  win.timers.at(-1)[0]();
  eq(texts(doc.getElementById('shellLive')).join(''), 'Microphone on. Sensing on', 'the most urgent first');
  shell.signals.questions({ waiting: false });
  for (const [source, kind] of [['sensing', 'sensors'], ['voice', 'microphone']]) win.fire('nsf:capture', { detail: { source, kind, on: false } });

  // the attention list: focus back to the chip, or to main when the chip has gone
  win.fire('nsf:capture', { detail: { source: 'radio', kind: 'microphone', on: true } });
  eq(chip.getAttribute('aria-label'), 'Microphone or camera in use', 'an unknown source still lights the chip');
  chip.focus();
  chip.click(0);
  const attDialog = doc.getElementById('attentionList');
  ok(attDialog.open, 'the chip opens its list');
  win.fire('nsf:capture', { detail: { source: 'radio', kind: 'microphone', on: false } });
  await tick();
  eq([attDialog.open, chip.hidden, doc.activeElement], [false, true, main], 'the last row gone: the list closes and the focus goes to main');
  win.fire('popstate', { state: { nsfEntry: true } });

  // the router's other rules
  win.location.hash = '#token=abcdefabcdefabcdef';
  eq([intercepted.at(-1), html.getAttribute('data-view')], ['#token=abcdefabcdefabcdef', 'research'], 'the app consumes #token= first');
  win.location.hash = '#knowledge/12';
  eq([html.getAttribute('data-mode'), html.getAttribute('data-group'), html.getAttribute('data-item')], ['workspace', 'mind', '12'], 'an item address');
  const skipped = skip.click(1);
  eq([skipped.defaultPrevented, doc.activeElement, win.location.hash], [true, main, '#knowledge/12'], 'the skip link focuses main and keeps the address');
  shell.go('overview');
  eq([html.getAttribute('data-view'), html.getAttribute('data-mode'), html.getAttribute('data-item'), doc.activeElement.id],
    ['overview', 'control', null, 'h-overview'], 'go() routes and focuses the heading');
  // code that sets location.hash moves the focus too (console.js:508, :1769); back and forward do not
  doc.activeElement = doc.body;
  win.location.hash = '#teach';
  eq([doc.activeElement.id, routes.at(-1).focus], ['h-teach', true], 'a hash set by code focuses the heading');
  doc.activeElement = doc.body;
  win.traverse('#overview');
  eq([html.getAttribute('data-view'), doc.activeElement, routes.at(-1).focus], ['overview', doc.body, false], 'back/forward moves no focus');
  win.traverse('#teach', null);
  eq([doc.activeElement.id, routes.at(-1).focus], ['h-teach', true], 'a popstate onto an entry the shell never stamped is a new address');
  // go(): items checked, never dropped; an item named by the app
  for (const [id, opts] of [['knowledge', { item: '../x' }], ['overview', { item: '1' }], ['knowledge', { item: '' }], ['nowhere', {}]]) {
    assert.throws(() => shell.go(id, opts), RangeError); checks += 1;
  }
  shell.go('knowledge', { item: '12', label: 'Photosynthesis' });
  eq(html.getAttribute('data-item'), '12', 'an item opened by go()');
  shell.go('overview');
  shell.openMenu('keyboard');
  ok(findAll(menu, (n) => n.getAttribute?.('data-recent') && shown(n)).some((r) => texts(r).join('') === 'Knowledge: Photosynthesis'), 'Recent names the item in plain words');
  ok(!findAll(menu, (n) => n.getAttribute?.('data-recent')).some((r) => /: 12$/.test(texts(r).join(''))), 'never by its raw id');
  shell.closeMenu();
  await tick();
  win.fire('popstate', { state: { nsfEntry: true } });
  // "Needs you" links: the app's target only when the table reads it as a place in the same destination
  shell.signals.enrolment(1);
  shell.setAttention('odd', { text: 'Look', urgency: 7, dest: 'overview', target: 'javascript:alert(1)' });
  shell.setAttention('off', { text: 'Elsewhere', urgency: 7, dest: 'overview', target: '#teach' });
  shell.openMenu('keyboard');
  const go = (key) => find(menu, (n) => n.getAttribute?.('data-key') === `need:${key}:go`).getAttribute('href');
  eq([go('enrolment'), go('odd'), go('off')], ['#autoNodes', '#overview', '#overview'], 'a place inside it is kept; anything else is the table\'s hash');
  shell.closeMenu();
  await tick();
  win.fire('popstate', { state: { nsfEntry: true } });
  for (const k of ['odd', 'off']) shell.setAttention(k, null);
  shell.signals.enrolment(0);
  // the keys: g then p within one second; a click or a pause ends the wait; single keys can be turned off
  doc.activeElement = doc.body;
  win.fire('keydown', { key: 'g' });
  now += 999;
  win.fire('keydown', { key: 'p' });
  eq(html.getAttribute('data-view'), 'presence', 'g then p goes to Presence');
  shell.go('overview');
  win.fire('keydown', { key: 'g' });
  now += 1001;
  win.fire('keydown', { key: 'p' });
  eq(html.getAttribute('data-view'), 'overview', 'after a second the g is forgotten');
  win.fire('keydown', { key: 'g' });
  doc.body.dispatch('pointerdown');
  win.fire('keydown', { key: 'p' });
  eq(html.getAttribute('data-view'), 'overview', 'a click between g and p ends the wait');
  doc.activeElement = search;
  win.fire('keydown', { key: '/' });
  eq(menu.open, false, '/ types in a text field');
  doc.activeElement = doc.body;
  eq(shell.singleKeys.get(), true, 'single keys are on by default');
  shell.singleKeys.set(false);
  eq([win.store.get('nsf.single-keys'), btn.getAttribute('aria-keyshortcuts')], ['off', 'Control+K Meta+K'], 'turned off: stored, and the button no longer claims /');
  for (const k of ['/', '?', 'g', 'p']) win.fire('keydown', { key: k });
  eq([menu.open, html.getAttribute('data-view')], [false, 'overview'], 'no single key acts');
  win.fire('keydown', { key: 'k', metaKey: true });
  ok(menu.open, 'Cmd+K still opens the menu');
  win.fire('keydown', { key: 'k', ctrlKey: true });
  await tick();
  win.fire('popstate', { state: { nsfEntry: true } });
  ok(!menu.open, '... and Ctrl+K closes it');
  win.store.set('nsf.single-keys', 'on');
  win.fire('storage', { key: 'nsf.single-keys' });
  eq([shell.singleKeys.get(), btn.getAttribute('aria-keyshortcuts')], [true, 'Control+K Meta+K /'], 'another tab turned them on again');
  // an interrupted close reverses: no back, no navigation, the menu stays open
  shell.openMenu('keyboard');
  let finish;
  menu.anims = [{ finished: new Promise((r) => { finish = r; }) }];
  const backs = win.backs;
  find(menu, (n) => n.getAttribute?.('data-dest') === 'teach').click(1);
  ok(menu.classList.contains('is-closing') && menu.open, 'closing');
  shell.openMenu('keyboard');
  ok(!menu.classList.contains('is-closing') && menu.open, 'activated again while closing: it reverses');
  finish();
  await tick(); await tick();
  eq([menu.open, win.backs, html.getAttribute('data-view'), btn.getAttribute('aria-expanded')], [true, backs, 'overview', 'true'], '... and the old close never finishes');
  menu.anims = [];
  shell.closeMenu();
  await tick();
  win.fire('popstate', { state: { nsfEntry: true } });

  win.location.hash = '#nowhere';
  eq([html.getAttribute('data-view'), win.replaced.at(-1)], ['presence', '#presence'], 'an unknown address opens Presence and replaces the address');
  shell.lock();
  eq([html.getAttribute('data-mode'), html.getAttribute('data-view'), btn.hidden], ['locked', null, true], 'locked');
  win.location.hash = '#teach';
  eq(html.getAttribute('data-mode'), 'locked', 'no route while locked');
  shell.unlock();
  eq([html.getAttribute('data-view'), btn.hidden], ['teach', false], 'unlocked to the address\'s mode');
  shell.signals.questions({ waiting: true, count: 2 });
  eq(chip.getAttribute('aria-label'), '2 questions', 'the channel lights row 4');
  shell.signals.server(true);
  eq([chip.getAttribute('aria-label'), texts(chip).join('')], ['Server stopped, and 1 more', 'Server stopped+ 1'], 'the most urgent first, "+ n" for the rest');
  eq(shell.current().dest.id, 'teach', 'current()');
}
// a locked console reads a #token= link first (review 1), and an address it declines never stays (review 9)
{
  const { doc, win, html } = fakePage({ app: 'console', hash: '#token=abc' });
  const seen = [];
  let shell = null;
  shell = S.mountShell({ app: 'console', doc, win, locked: true,
    intercept: (h) => { seen.push(h); if (h === '#token=good') { win.history.replaceState(null, '', '#presence'); shell?.unlock(); return true; } return false; } });
  eq([seen, html.getAttribute('data-mode'), win.location.hash, win.replaced.at(-1)], [['#token=abc'], 'locked', '#presence', '#presence'],
    'at load, locked: the token is offered to the page first; declined, it leaves the address and stays locked');
  win.location.hash = '#token=good';
  eq([seen.includes('#token=good'), html.getAttribute('data-mode'), html.getAttribute('data-view')], [true, 'presence', 'presence'], 'a token link on the locked page reaches the page and unlocks it');
  doc.getElementById('menuBtn').click(0);
  ok(win.pushed.every((u) => !u.includes('token=')), 'a sheet never copies a token into history');
}
{
  const { doc, win, html } = fakePage({ app: 'pocket', hash: '#pair=declined' });
  const routes = [];
  S.mountShell({ app: 'pocket', doc, win, intercept: () => false, onRoute: (r) => routes.push(r) });
  eq([html.getAttribute('data-view'), win.location.hash, win.replaced[0], win.pushed.length], ['presence', '#presence', '#presence', 0],
    'a #pair= the page declines: replaced, never a second entry, and Presence opens');
  eq(routes.length, 1, 'one route');
}
{
  const { doc, win, html } = fakePage({ app: 'pocket', hash: '#main', width: 'desktop', stored: { 'nsf.single-keys': 'off' } });
  const routes = [];
  const shell = S.mountShell({ app: 'pocket', doc, win, onRoute: (r) => routes.push(r),
    captures: [{ source: 'sensing', kind: 'camera', on: true }] });
  eq([html.getAttribute('data-view'), win.replaced[0]], ['presence', '#presence'], 'a page loaded with #main opens #presence');
  eq(html.getAttribute('data-device'), 'desktop', 'desktop');
  eq(shell.singleKeys.get(), false, 'the stored preference is read at mount');
  eq(doc.getElementById('attention').getAttribute('aria-label'), 'Sensing with the camera', 'a capture live before mount, declared at mount');
  shell.replay([{ source: 'sensing', kind: 'camera', on: false }]);
  eq(doc.getElementById('attention').hidden, true, '... and replay() turns it off');
  // the ids of §3.5 are on the menu's entries from the mount, hidden until allowed, with the indicator's slot
  const menu = doc.getElementById('menu');
  for (const [navId, dest] of [['navresearch', 'research'], ['navvoice', 'voice']]) {
    const a = doc.getElementById(navId);
    ok(a && menu.contains(a) && a.getAttribute('data-dest') === dest, `#${navId} is the ${dest} entry, at mount`);
    eq([a.hidden, a.parentNode.hidden], [true, true], `#${navId} is hidden until allowed`);
  }
  const slot = shell.slot('research');
  ok(slot && doc.getElementById('navresearch').contains(slot) && slot.getAttribute('data-slot') === 'ind', 'the indicator slot inside #navresearch');
  eq(texts(doc.getElementById('navresearch')).join(''), 'ResearchAnswers from your Neuro agent', 'the slot is empty until the app fills it');
  eq(shell.slot('nowhere'), null, 'no slot for no entry');
  shell.openMenu('mouse');
  eq(dests(menu), ['presence', 'field', 'localmem', 'evening', 'spark', 'appearance'], 'Pocket before the Spark answers: no research, no voice');
  eq(dests(menu, true).length, D.forApp('pocket').length, '... both still in the document');
  eq(win.pushed.length, 0, 'the anchored panel adds no history entry');
  win.traverse('#presence');
  await tick();
  ok(!menu.open, 'the browser\'s back closes the open panel');
  win.location.hash = '#research';
  eq([html.getAttribute('data-view'), routes.at(-1).allowed], ['research', null], 'research opens with its own text while unknown');
  shell.setCapabilities({ research: false, voice: true });
  eq([html.getAttribute('data-view'), routes.at(-1).refused, win.replaced.at(-1)], ['presence', 'research', '#presence'], 'refused: Presence, with the reason');
  eq([doc.getElementById('navvoice').hidden, doc.getElementById('navresearch').hidden], [false, true], 'allowed entries lose hidden at once, the menu closed');
  shell.setCapabilities({ research: true, voice: true });
  eq(doc.getElementById('navresearch').hidden, false, '#navresearch shows once allowed');
  shell.openMenu('keyboard');
  ok(dests(menu).filter((d) => d === 'research').length === 1, 'listed once allowed');
  ok(!dests(menu).some((d) => D.byId('console', d)?.owner && !D.byId('pocket', d)), 'nothing owner-only');
  win.fire('nsf:capture', { detail: { source: 'sensing', kind: 'sensors', on: true } });
  eq(doc.getElementById('attention').getAttribute('aria-label'), 'Sensing on', 'sensing lights the chip on every page');
  shell.signals.link({ ok: true, text: 'Paired with your machine' });
  eq(doc.getElementById('attention').getAttribute('aria-label'), 'Sensing on', 'a right link adds nothing');
  win.location.hash = '#mark';
  eq([html.getAttribute('data-view'), routes.at(-1).anchor], ['field', 'mark'], 'the manifest shortcut #mark');
  ok(doc.getElementById('mark').scrolled, '... scrolled into view');
  shell.closeMenu();
  await tick();
  win.fire('keydown', { key: '/' });
  ok(!menu.open, 'single keys stored off: / opens nothing');
}
{
  const { doc, win } = fakePage({ app: 'pocket', extra: ({ el, main }) => el('a', 'navvoice', main, { href: '#voice' }) });
  assert.throws(() => S.mountShell({ app: 'pocket', doc, win }), /navvoice/); checks += 1;
}
// route storms end in a bounded number of steps: no route change triggers itself
{
  const { doc, win, html } = fakePage({ app: 'console', hash: '#teach' });
  const routes = [];
  let pingPong = false;
  const shell = S.mountShell({ app: 'console', doc, win, onRoute: (r) => {
    routes.push(r.dest.id);
    if (routes.length > 200) pingPong = false;                                    // the check's own bound
    if (pingPong && r.dest.id === 'teach') win.location.hash = '#evidence';      // A -> B
    if (pingPong && r.dest.id === 'evidence') win.location.hash = '#teach';      // B -> A
  } });
  for (let i = 0; i < 1000; i += 1) win.fire('hashchange');
  eq(routes, ['teach'], 'the same address delivered 1,000 times routes once');
  shell.go('teach');
  eq(routes, ['teach', 'teach'], 'an explicit go() to the page you are on runs it again, once');
  pingPong = true;
  win.location.hash = '#evidence';
  ok(routes.length - 2 <= S.ROUTE_HOPS_MAX + 2, `a ping-pong written by onRoute stops after ${routes.length - 2} routes`);
  pingPong = false;
  eq(['teach', 'evidence'].includes(html.getAttribute('data-view')), true, '... on one of its two pages');
  win.location.hash = '#overview';
  eq([routes.at(-1), html.getAttribute('data-view')], ['overview', 'overview'], 'and the router still follows the next address');
  let depth = 0;
  let deepest = 0;
  const { doc: d2, win: w2 } = fakePage({ app: 'console' });
  S.mountShell({ app: 'console', doc: d2, win: w2, onRoute: (r) => {
    depth += 1; deepest = Math.max(deepest, depth);
    if (r.dest.id === 'presence') w2.location.hash = '#memory';                  // a redirect while the route applies
    depth -= 1;
  } });
  eq([deepest, d2.documentElement.getAttribute('data-view')], [1, 'memory'], 'a route asked for inside onRoute runs after it, never inside');
}
// 3B fix round: the page's own menu button gets the shell's one glyph (the page draws none); a count the chip's words
// already hold is marked, so shell.css shows it once from 480 px
{
  const { doc, win } = fakePage({ app: 'console', width: 'desktop', extra: ({ el, doc: d }) => el('button', 'menuBtn', d.querySelector('header'), { type: 'button' }) });
  S.mountShell({ app: 'console', doc, win });
  const btn = doc.getElementById('menuBtn');
  eq(findAll(btn, (n) => n.tagName?.toLowerCase() === 'svg').map((n) => n.getAttribute('class')), ['shell-glyph shell-glyph-menu'], 'the adopted menu button carries the one glyph');
  const shell = S.mountShell({ app: 'console', doc, win });
  eq(findAll(btn, (n) => n.tagName?.toLowerCase() === 'svg').length, 1, '... once, however often the shell mounts');
  const chip = doc.getElementById('attention');
  const glyph = find(chip, (n) => n.getAttribute?.('class') === 'shell-chip-glyph');
  shell.signals.questions({ waiting: true, count: 1 });
  eq([texts(glyph).join(''), glyph.getAttribute('data-count'), texts(doc.getElementById('attentionText')).join(''), chip.getAttribute('aria-label')],
    ['1', '', '1 question', '1 question'], 'a count glyph is marked; the name says the number once');
  shell.signals.questions({ waiting: false });
  shell.signals.writes(true);
  eq([texts(glyph).join(''), glyph.getAttribute('data-count')], ['!', null], 'a glyph that is not the count is not marked');
}
Date.now = realNow;
assert.throws(() => S.mountShell({ app: 'gallery', doc: {}, win: {} }), TypeError); checks += 1;

console.log(`shell checks passed (${checks} checks)`);
