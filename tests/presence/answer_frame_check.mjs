// The answer's frame (src/neuroscifi/presence/web/answer-frame.mjs, LIVING S2b-2, ADR-116), with a minimal element
// builder: every form over one report per form (tests/presence/answer_frame_fixtures.py, the console's task and the
// Pocket server's own shape of it), hostile inputs, broken responses and throwing helpers (today's report: null),
// the cautions' fold rule, and a scan of the module for markup and code APIs.
// Usage: node tests/presence/answer_frame_check.mjs FIXTURES.json [CORPUS.json]
//   FIXTURES.json  {name: {console, pocket, want}} (written by tests/presence/test_answer_frame.py)
//   CORPUS.json    the rows of scripts/ui/answer_corpus.py (optional): every report drawn on both surfaces
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { drawAnswer, drawResponse, STAGE, SHOWN_BELOW, MILD_SHOWN, WORDS } from '../../src/neuroscifi/presence/web/answer-frame.mjs';
import { compose, factsFromConsole, factsFromPocket, FORMS, CAUTIONS, conflictWords } from '../../src/neuroscifi/presence/web/answer-model.mjs';

let checks = 0;
const ok = (cond, what) => { assert.ok(cond, what); checks += 1; };
const eq = (a, b, what) => { assert.deepEqual(a, b, what); checks += 1; };

// ---- a minimal element builder (the pages' h: class, text, on<event>, other attributes as strings) ----------------
class El {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.listeners = {}; }
  get hidden() { return Object.hasOwn(this.attrs, 'hidden'); }
  set hidden(v) { if (v) this.attrs.hidden = ''; else delete this.attrs.hidden; }
  getAttribute(k) { return Object.hasOwn(this.attrs, k) ? this.attrs[k] : null; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  click() { this.listeners.click?.({ currentTarget: this, preventDefault() {} }); }
  get children() { return this.kids.filter((k) => k instanceof El); }
  append(...more) { this.kids.push(...more); }
  removeChild(kid) { this.kids = this.kids.filter((k) => k !== kid); return kid; }
}
function h(tag, attrs = {}, ...kids) {
  const el = new El(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.attrs.class = v;
    else if (k === 'text') el.kids.push(String(v));
    else if (k.startsWith('on')) el.listeners[k.slice(2)] = v;
    else el.attrs[k] = v === true ? '' : String(v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.kids.push(kid instanceof El ? kid : String(kid));
  }
  return el;
}
const cited = [];
const cite = (numbers) => {
  ok(Array.isArray(numbers) && numbers.every((n) => Number.isInteger(n) && n >= 1), 'cite gets source numbers only');
  cited.push(...numbers);
  return numbers.map((n) => h('a', { href: `#src-${n}`, class: 'cite', text: `[${n}]` }));
};
const pageList = (n) => () => h('ol', { class: 'answers', id: 'modelAnswer' }, Array.from({ length: n }, (_, i) => h('li', { text: `sentence ${i}` })));
const all = (el) => [el, ...el.kids.filter((k) => k instanceof El).flatMap(all)];
const lis = (root) => all(root).filter((e) => e.tag === 'li' && e.attrs['data-answer-caution']);
const text = (el) => el.kids.map((k) => (k instanceof El ? text(k) : k)).join('');
const byId = (root, id) => all(root).filter((e) => e.attrs.id === id);
const one = (root, id) => { const found = byId(root, id); eq(found.length, 1, `exactly one #${id}`); return found[0]; };

// ---- what every frame drawn must be ------------------------------------------------------------------------------
const TAGS = new Set(['div', 'h4', 'p', 'strong', 'table', 'caption', 'thead', 'tbody', 'tr', 'th', 'td', 'ol', 'ul', 'li', 'button', 'a']);
const ATTRS = new Set(['class', 'id', 'data-form', 'data-rule', 'data-answer-caution', 'scope', 'type', 'aria-expanded', 'aria-controls', 'hidden', 'href']);
const CONTROL = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f؜‎‏‪-‮⁦-⁩]/;
const ROW_WORDS = new Map(CAUTIONS.map((c) => [c.id, c.words]));
// the rows each page's own sections always say in words, written here and not read from the module (REVIEW_S2B2
// MAJ-2): only these may wait behind "n more"
const FOLDABLE = { console: new Set(['undated', 'limitations', 'tertiary', 'needs-javascript', 'hidden-removed', 'read-not-cited']),
  pocket: new Set(['undated', 'limitations']) };
const SAVED = /^From a saved copy( last checked (on \d{4}-\d{2}-\d{2}|between \d{4}-\d{2}-\d{2} and \d{4}-\d{2}-\d{2}))?, not checked now\.$/;
const plainWords = (x) => String(x).trim().replace(/\s+/g, ' ').replace(/[.]+$/, '').toLowerCase();
// what the frame says for each caution: its row's words, the gaps as themselves (none said: no line), and nothing for
// the cache caution of a memory answer, whose trust line says it. The conflict rows are one line that names them all
// (ADR-151; its words for every combination are pinned in answer_model_check.mjs)
const CONFLICT = ['contested', 'claim-disputed', 'contradictions', 'conflicting', 'verdict-disputed'];
function cautionLines(r) {
  const conflict = r.cautions.map((c) => c.id).filter((id) => CONFLICT.includes(id));
  return r.cautions.flatMap((c) => {
    if (conflict.includes(c.id)) return c.id === conflict[0] ? [[conflict.join(' '), conflictWords(conflict)]] : [];
    if (r.form === 'memory' && c.id === 'not-live') return [];
    if (c.id === 'gaps') return [...c.detail.map(WORDS.gap), ...(c.count > c.detail.length ? [WORDS.moreGaps(c.count - c.detail.length)] : [])].map((w) => [c.id, w]);
    return [[c.id, c.words]];
  });
}
// the sentences the frame's list keeps: all but one that restates the checked claim
const kept = (r) => {
  const claim = r.form === 'verdict' ? r.blocks.find((b) => b.type === 'verdict')?.statement : null;
  return r.blocks.filter((b) => b.type === 'sentence' && !(claim && plainWords(b.text) === plainWords(claim)));
};

function invariants(drawn, r, source, where) {
  ok(drawn && Array.isArray(drawn.nodes) && drawn.nodes.length === 1, `${where}: one frame node`);
  const root = drawn.nodes[0];
  eq([root.attrs.id, root.attrs['data-form'], root.attrs['data-rule']], ['answerFrame', r.form, r.rule], `${where}: the frame says its form and rule`);
  for (const el of all(root)) {
    if (el.attrs.id === 'modelAnswer') continue;   // the page's own list, placed whole
    ok(TAGS.has(el.tag), `${where}: tag ${el.tag}`);
    for (const k of Object.keys(el.attrs)) ok(ATTRS.has(k), `${where}: attribute ${k}`);
    if (el.attrs.href !== undefined) ok(el.tag === 'a' && /^#src-\d+$/.test(el.attrs.href), `${where}: links are the page's citations`);
    for (const k of el.kids) if (typeof k === 'string') ok(!CONTROL.test(k), `${where}: no control or direction character in ${JSON.stringify(k.slice(0, 40))}`);
    for (const ev of Object.keys(el.listeners)) ok(ev === 'click' && el.tag === 'button', `${where}: only buttons listen, to clicks`);
  }
  if (r.form === 'memory') ok(SAVED.test(text(one(root, 'answerTrust'))), `${where}: the memory trust line says a saved copy, not checked now, and no counts`);
  else eq(text(one(root, 'answerTrust')), r.trust.words, `${where}: the trust line is the response's`);
  const lis = all(root).filter((e) => e.tag === 'li' && e.attrs['data-answer-caution']);
  eq(lis.map((e) => [e.attrs['data-answer-caution'], text(e)]).sort(), cautionLines(r).sort(), `${where}: every caution once, in its words`);
  eq(lis.flatMap((li) => [...new Set(li.attrs['data-answer-caution'].split(' '))]).filter((id, i, l) => l.indexOf(id) === i).sort(),
    r.cautions.filter((c) => !(r.form === 'memory' && c.id === 'not-live') && (c.id !== 'gaps' || c.detail.length)).map((c) => c.id).sort(), `${where}: no caution is lost, joined or not`);
  for (const li of lis) if (ROW_WORDS.has(li.attrs['data-answer-caution']) && li.attrs['data-answer-caution'] !== 'gaps') eq(text(li), ROW_WORDS.get(li.attrs['data-answer-caution']), `${where}: a caution in the table's words`);
  // severe ones are never behind "n more"; only mild rows also shown below may be, after the first three mild
  const more = byId(root, 'answerCautionsMore')[0];
  const folded = more ? more.kids.map((k) => k.attrs['data-answer-caution']) : [];
  for (const id of folded) {
    const c = r.cautions.find((x) => x.id === id);
    ok(!c.neverFolded && FOLDABLE[source].has(id), `${where}: ${id} may fold (its page says it below)`);
  }
  eq([...SHOWN_BELOW[source]].sort(), [...FOLDABLE[source]].sort(), `${source}: the rows that may fold are the ones its sections say`);
  if (folded.length) {
    const shownMild = [...new Set(byId(root, 'answerCautions')[0].kids.flatMap((k) => k.attrs['data-answer-caution'].split(' ')))].filter((id) => !r.cautions.find((c) => c.id === id).neverFolded);
    ok(shownMild.length >= MILD_SHOWN, `${where}: three mild cautions show before "n more"`);
    const button = one(root, 'answerMore');
    eq([text(button), button.attrs['aria-expanded'], button.attrs['aria-controls'], more.hidden], [WORDS.more(folded.length), 'false', 'answerCautionsMore', true], `${where}: "n more" closed`);
  } else ok(byId(root, 'answerMore').length === 0, `${where}: no "n more" without folded cautions`);
  const light = r.form !== 'document';
  eq(all(root).filter((e) => e.tag === 'h4').map(text), light ? [WORDS.answer] : [], `${where}: the heading`);
  const keep = light ? kept(r) : [];
  eq(byId(root, 'modelAnswer').length, keep.length ? 1 : 0, `${where}: the page's list is the body, once, unless it only restated the claim`);
  if (keep.length) {
    eq(one(root, 'modelAnswer').kids.length, keep.length, `${where}: the list keeps the sentences that do not restate the claim`);
    eq(all(root).filter((e) => e.attrs.class === 'answersingle').map(text), keep.filter((b) => b.citations.length === 1).map(() => WORDS.oneSource),
      `${where}: each sentence citing one source is marked`);
  }
  eq(byId(root, 'answerNote').length, 0, `${where}: no memory note (the trust line says it)`);
  return root;
}

// ---- 1. every form, on both surfaces ------------------------------------------------------------------------------
const fixtures = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const seen = { console: new Set(), pocket: new Set() };
const listCount = (task, source) => {
  const x = source === 'console' ? task?.result?.reasoning : task?.report?.reasoning;
  const model = source === 'console' ? x && x.generated_by !== 'template' && x.answer?.length
    : x && typeof x.generated_by === 'string' && x.generated_by.startsWith('model:') && x.answer?.length;
  return model ? x.answer.length : 0;
};
const draw = (task, source, extra = {}) => {
  const n = listCount(task, source);
  return drawAnswer(task, source, { h, cite, list: pageList(n), listCount: n, ...extra });
};
const responseOf = (task, source) => compose(source === 'console' ? factsFromConsole(task) : factsFromPocket(task));

for (const [name, fx] of Object.entries(fixtures)) {
  for (const source of ['console', 'pocket']) {
    const task = fx[source];
    const r = responseOf(task, source);
    eq(r.form, fx.want, `${name} on ${source}: the form`);
    const clicked = [];
    const drawn = draw(task, source, { actions: { 'research-web': () => clicked.push(1) } });
    if (source === 'pocket' && r.form === 'compare') {   // the owner's open point O-S3: Pocket shows today's report
      eq(drawn, null, `${name} on Pocket: a comparison is today's report`);
      continue;
    }
    const root = invariants(drawn, r, source, `${name} on ${source}`);
    seen[source].add(r.form);
    if (r.form === 'verdict') {
      const lead = one(root, 'answerLead');
      eq(lead.kids[0].tag, 'strong', 'the verdict word is strong');
      eq(text(lead.kids[0]), r.blocks.find((b) => b.type === 'verdict').word, 'the verdict word is the response\'s');
      ok(r.lead.startsWith(`${text(lead.kids[0])}.`), 'and the lead begins with it');
      eq(text(lead).replace(/ ?\[\d+\]/g, ''), r.lead, 'the verdict sentence is the response lead');
    }
    if (r.form === 'compare') {
      const table = one(root, 'answerCompare');
      const cells = all(table);
      eq(text(cells.find((e) => e.tag === 'caption')), r.lead, 'the caption is the lead');
      eq(cells.filter((e) => e.tag === 'th' && e.attrs.scope === 'col').map(text), [WORDS.aspect, 'Varnel River', 'Orrin River'], 'column heads');
      eq(cells.filter((e) => e.tag === 'th' && e.attrs.scope === 'row').map(text), ['length', 'mouth'], 'one row head per aspect');
      ok(cells.some((e) => e.tag === 'td' && text(e) === WORDS.empty('Orrin River')), 'a missing side says so in words');
      const order = root.kids.filter((k) => k instanceof El).map((k) => k.attrs.id);
      ok(order.indexOf('modelAnswer') >= 0 && order.indexOf('modelAnswer') < order.indexOf('answerCompare'), 'the conclusion is above the table');
    }
    if (r.form === 'verdict') eq(byId(root, 'modelAnswer').length, 0, 'the sentence that restates the claim is not listed again');
    if (r.form === 'findings') eq(all(root).filter((e) => e.attrs.class === 'answersingle').length, 1, 'the sentence on one source is marked');
    if (name === 'brief') ok(all(root).some((e) => text(e) === WORDS.gap("An independent survey of the river's length.")), 'the gap itself is said');
    if (r.form === 'memory') {
      eq(text(one(root, 'answerTrust')), WORDS.saved(`on ${new Date((task.result ?? task.report).sources[0].retrieved_at * 1000).toISOString().slice(0, 10)}`), 'the saved copy and its date');
      ok(!lis(root).some((e) => e.attrs['data-answer-caution'] === 'not-live'), 'the cache caution is not said twice');
      if (source === 'console') {
        one(root, 'answerResearchWeb').click();
        eq(clicked.length, 1, 'the action runs the page\'s own path');
        const bare = draw(task, source);
        eq(byId(bare.nodes[0], 'answerResearchWeb').length, 0, 'an action the page does not offer is not drawn');
      } else eq(byId(root, 'answerResearchWeb').length, 0, 'Pocket never offers research on the web, even when given the action');
    }
    if (name === 'pocketfold') {
      eq(byId(root, 'answerCautionsMore')[0]?.kids.map((k) => k.attrs['data-answer-caution']), ['limitations'], `${name} on ${source}: only Limitations folds`);
    }
    eq(byId(root, 'answerItems').length, ['verdict', 'findings'].includes(r.form) && r.blocks.some((b) => b.type === 'item') ? 1 : 0, `${name} on ${source}: items in verdict and findings only`);
    if (byId(root, 'answerItems').length) {
      eq(one(root, 'answerItems').kids.length, r.blocks.filter((b) => b.type === 'item').length, 'one entry per item block');
    }
  }
}
// the forms read from the report's structure (V1 P-a) have their own fixtures and check (answer_forms_check.mjs)
const STRUCTURE = ['revision', 'dispute', 'outcome'];
eq([...seen.console].sort(), FORMS.filter((f) => !STRUCTURE.includes(f)).sort(), 'every form is drawn on the console');
eq([...seen.pocket].sort(), FORMS.filter((f) => f !== 'compare' && !STRUCTURE.includes(f)).sort(), 'every form but the comparison is drawn on Pocket');

// the fold: on the console three mild rows show and three wait behind "n more"; on Pocket the same rows all show,
// because Pocket's sections do not say three of them
{
  const c = draw(fixtures.mild.console, 'console').nodes[0];
  eq(one(c, 'answerCautions').kids.length, 3, 'three mild cautions show');
  const more = one(c, 'answerCautionsMore');
  const button = one(c, 'answerMore');
  button.click();
  eq([button.attrs['aria-expanded'], more.hidden], ['true', false], '"n more" opens');
  const again = draw(fixtures.mild.console, 'console').nodes[0];
  eq([one(again, 'answerMore').attrs['aria-expanded'], one(again, 'answerCautionsMore').hidden], ['true', false], 'a redraw keeps it open');
  one(again, 'answerMore').click();
  eq([one(again, 'answerMore').attrs['aria-expanded'], one(again, 'answerCautionsMore').hidden], ['false', true], 'and closes');
  const p = draw(fixtures.mild.pocket, 'pocket').nodes[0];
  eq([one(p, 'answerCautions').kids.length, byId(p, 'answerMore').length], [6, 0], 'Pocket shows what its sections do not');
  const s = draw(fixtures.severe.console, 'console').nodes[0];
  eq(byId(s, 'answerCautions')[0].kids.filter((k) => k.attrs.class === 'severe').map((k) => [k.attrs['data-answer-caution'], text(k)]),
    [['contested contradictions conflicting', 'Sources disagree about part of this answer; credible sources conflict, and neither side clearly outweighs the other.']],
    'severe cautions are marked and shown, the three about the conflict in one sentence (ADR-151)');
}
ok(STAGE === 'open', 'stage open: no section is closed by the frame');

// the verdict word comes from the response, whatever the verdict (not a constant)
for (const source of ['console', 'pocket']) {
  const t = JSON.parse(JSON.stringify(fixtures.verdict[source]));
  const v = (t.result ?? t.report).verdict;
  v.label = 'disputed';
  if ('state' in v) v.state = 'disputed';
  const r = responseOf(t, source);
  eq(r.form, 'verdict', `a disputed claim on ${source} is still the claim form`);
  const lead = one(draw(t, source).nodes[0], 'answerLead');
  eq([text(lead.kids[0]), r.lead.startsWith('Disputed.')], ['Disputed', true], `the verdict word on ${source} is the response's`);
}

// a severe row is never folded, wherever it stands among the rows: CAUTIONS puts every severe row first and
// validateResponse refuses any other order, so a severe row after mild ones never reaches the fold (today's report)
{
  const r = responseOf(fixtures.pocketfold.console, 'console');
  const row = CAUTIONS.find((c) => c.id === 'injection');
  const late = { ...JSON.parse(JSON.stringify(r)), cautions: [...JSON.parse(JSON.stringify(r.cautions)),
    { id: row.id, words: row.words, severity: row.severity, neverFolded: true, count: 1, detail: [] }] };
  late.trust.cautions = late.cautions.length;
  const drawn = drawResponse(late, fixtures.pocketfold.console, 'console', { h, cite, list: pageList(1), listCount: 1 });
  eq(drawn, null, 'a severe row after the mild ones: refused, today\'s report');
  ok(CAUTIONS.findIndex((c) => c.fold !== 'never') > CAUTIONS.findLastIndex((c) => c.fold === 'never'), 'every severe row comes before every mild one');
  const sev = draw(fixtures.severe.console, 'console').nodes[0];
  ok(byId(sev, 'answerCautionsMore').length === 0, 'severe rows are shown, never behind "n more"');
}

// ---- 2. bad input: today's report (null), never a broken frame ----------------------------------------------------
const base = fixtures.brief.console;
const clone = (x) => JSON.parse(JSON.stringify(x));
const good = (task) => draw(task, 'console');
eq(drawAnswer(base, 'elsewhere', { h, cite }), null, 'an unknown source');
eq(draw({ ...clone(base), result: null }, 'console'), null, 'no report');
eq(drawAnswer(base, 'console', { h, cite, list: pageList(2), listCount: 2 }), null, 'a list that does not hold the sentences');
eq(drawAnswer(base, 'console', { h, cite }), null, 'a light form with no list');
eq(drawAnswer(base, 'console', { h, cite, list: () => null, listCount: 1 }), null, 'a list that is not drawn');
eq(drawAnswer(base, 'console', { h: () => { throw new Error('h'); }, cite, list: pageList(1), listCount: 1 }), null, 'h throws');
eq(drawAnswer(fixtures.verdict.console, 'console', { h, cite: () => { throw new Error('cite'); }, list: pageList(1), listCount: 1 }), null, 'cite throws');
eq(drawAnswer(base, 'console', { h, cite, list: () => { throw new Error('list'); }, listCount: 1 }), null, 'list throws');
eq(drawAnswer(base, 'console', null), null, 'no options');
const throwing = { get id() { throw new Error('id'); }, get result() { throw new Error('result'); } };
eq(drawAnswer(throwing, 'console', { h, cite }), null, 'a task whose fields throw');
for (const bad of [null, undefined, 7, 'x', [], { result: 'x' }, { result: { reasoning: 'x' } }]) {
  const got = drawAnswer(bad, 'console', { h, cite, list: pageList(0), listCount: 0 });
  ok(got === null || got.form === 'document', `malformed task ${JSON.stringify(bad)}: today's report or the document frame`);
}
{
  const r = responseOf(base, 'console');
  const broken = [
    { ...clone(r), blocks: [...clone(r.blocks), { type: 'chart', points: [1, 2] }] },
    { ...clone(r), form: 'timeline' },
    { ...clone(r), trust: { ...clone(r.trust), words: '3 sources read; the sources disagree.' } },
    { ...clone(r), cautions: [{ id: 'made-up', words: 'x', severity: 1, neverFolded: true, count: 1, detail: [] }], trust: { ...clone(r.trust), cautions: 1 } },
    { ...clone(r), lead: '<img src=x onerror=alert(1)>', extra: true },
    { ...clone(r), rule: 'invalid-response' },
    null, 'x', [],
  ];
  for (const [i, x] of broken.entries()) eq(drawResponse(x, base, 'console', { h, cite, list: pageList(1), listCount: 1 }), null, `broken response ${i}: today's report`);
  ok(drawResponse(r, base, 'console', { h, cite, list: pageList(1), listCount: 1 }) !== null, 'the same response unbroken draws');
}

// hostile report text: markup, links that are not http(s), control and direction characters, __proto__ keys, 10 000
// sentences; the frame draws text only (or today's report), links only the page's own citations
{
  const evil = clone(fixtures.findings.console);
  const MARKUP = '<img src=x onerror="alert(1)"><script>alert(2)</script>';
  evil.objective = `${MARKUP}‮evil\u0007`;
  evil.result.reasoning.answer[0].text = `${MARKUP} The Varnel River is 412 km long.⁦`;
  evil.result.answer[1].text = `${MARKUP}‏`;
  evil.result.sources[0].url = 'javascript:alert(1)';
  evil.result.sources[1].url = 'data:text/html,<script>alert(1)</script>';
  evil.result.limitations = [`${MARKUP}\u0000`];
  const parsed = JSON.parse(JSON.stringify(evil).replace('"reasoning":{', '"reasoning":{"__proto__":{"polluted":true},'));
  for (const t of [evil, parsed]) {
    const r = responseOf(t, 'console');
    const drawn = good(t);
    const root = invariants(drawn, r, 'console', 'hostile report');
    ok(all(root).every((e) => e.tag !== 'script' && e.tag !== 'img'), 'markup stays text');
  }
  ok(({}).polluted === undefined, 'no prototype was polluted');
  const many = clone(base);
  many.result.reasoning.answer = Array.from({ length: 10000 }, (_, i) => ({ text: `Sentence ${i}.`, citations: [1], claims: ['C1'], states: { C1: 'supported' }, hedged: false }));
  const t0 = Date.now();
  eq(draw(many, 'console'), null, '10 000 sentences: the response holds 40, the page 10 000: today\'s report');
  ok(Date.now() - t0 < 5000, '10 000 sentences are refused quickly');
  const notes = clone(fixtures.document.console);
  notes.result.limitations = Array.from({ length: 10000 }, (_, i) => `Limit ${i}.`);
  ok(good(notes) !== null, '10 000 limitations: a document frame, drawn');
}

// ---- 3. the module: no markup and no code from strings -----------------------------------------------------------
{
  const src = fs.readFileSync(new URL('../../src/neuroscifi/presence/web/answer-frame.mjs', import.meta.url), 'utf8');
  for (const [re, what] of [[/innerHTML/, 'innerHTML'], [/outerHTML/, 'outerHTML'], [/insertAdjacentHTML/, 'insertAdjacentHTML'],
    [/\beval\b/, 'eval'], [/\bFunction\b/, 'Function'], [/\bon[a-z]+\s*=/, 'an inline handler'], [/style/i, 'a style'],
    [/document\.write/, 'document.write'], [/\.href\s*=|'href'|"href"/, 'a link of its own']]) {
    ok(!re.test(src), `answer-frame.mjs uses no ${what}`);
  }
  ok(/^import \{[^}]+\} from '\.\/answer-model\.mjs';$/m.test(src) && src.match(/^import /gm).length === 1, 'it imports the answer model only');
}

// ---- 4. the corpus (optional): every report on both surfaces, drawn or today's -----------------------------------
if (process.argv[3]) {
  const rows = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
  const tally = { console: {}, pocket: {} };
  for (const [i, row] of rows.entries()) {
    for (const source of ['console', 'pocket']) {
      const task = row[source];
      const drawn = draw(task, source);
      const r = responseOf(task, source);
      const key = drawn ? r.form : `today (${r.rule})`;
      tally[source][key] = (tally[source][key] ?? 0) + 1;
      if (drawn) invariants(drawn, r, source, `corpus row ${i + 1} on ${source}`);
    }
  }
  console.log(`corpus: ${rows.length} reports; console ${JSON.stringify(tally.console)}; pocket ${JSON.stringify(tally.pocket)}`);
}
console.log(`answer frame checks passed (${checks} checks)`);
