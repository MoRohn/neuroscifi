// The forms chosen from the report's structure (V1 P-a): revision, dispute and outcome, composed by the answer model
// and drawn by the answer's frame with a minimal element builder, on the console's task and on Pocket's, with each
// fallback. Usage: node tests/presence/answer_forms_check.mjs FORMS.json (written by tests/presence/test_answer_forms.py:
// {name: {console, pocket, want: {console, pocket}, expect: {rule, lead?, blocks?}}}; the expected values are written
// there from the fixtures' data, not read from the module).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { drawAnswer } from '../../src/neuroscifi/presence/web/answer-frame.mjs';
import { compose, factsFromConsole, factsFromPocket, validateResponse, chooseForm, FORMS } from '../../src/neuroscifi/presence/web/answer-model.mjs';

let checks = 0;
const ok = (cond, what) => { assert.ok(cond, what); checks += 1; };
const eq = (a, b, what) => { assert.deepEqual(a, b, what); checks += 1; };

class El {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.listeners = {}; }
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
const cite = (numbers) => numbers.map((n) => h('a', { href: `#src-${n}`, class: 'cite', text: `[${n}]` }));
const all = (el) => [el, ...el.kids.filter((k) => k instanceof El).flatMap(all)];
const text = (el) => el.kids.map((k) => (k instanceof El ? text(k) : k)).join('');
const byClass = (root, c) => all(root).filter((e) => (e.attrs.class ?? '').split(' ').includes(c));
const byId = (root, id) => all(root).filter((e) => e.attrs.id === id);
const pageList = (n) => () => h('ol', { class: 'answers', id: 'modelAnswer' }, Array.from({ length: n }, (_, i) => h('li', { text: `sentence ${i}` })));
const TAGS = new Set(['div', 'section', 'h4', 'h5', 'p', 'strong', 'ul', 'li', 'a', 'del', 'ins', 'code', 'span']);
const ATTRS = new Set(['class', 'id', 'data-form', 'data-rule', 'data-answer-caution', 'aria-expanded', 'aria-controls', 'hidden', 'href',
  'type', 'aria-labelledby']);
const CONTROL = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f؜‎‏‪-‮⁦-⁩]/;
// the headings, written here (the spec's forms in plain words)
const HEADING = { revision: 'What changed', dispute: 'Where the sources disagree', outcome: 'What was done' };

ok(['revision', 'dispute', 'outcome'].every((f) => FORMS.includes(f)), 'the three forms are forms of nsf.response/1');

const fixtures = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const seen = new Set();
for (const [name, fx] of Object.entries(fixtures)) {
  for (const source of ['console', 'pocket']) {
    const task = fx[source];
    const facts = source === 'console' ? factsFromConsole(task) : factsFromPocket(task);
    const r = compose(facts);
    const where = `${name} on ${source}`;
    ok(validateResponse(r).ok, `${where}: a valid response ${JSON.stringify(validateResponse(r).problems)}`);
    eq(r.form, fx.want[source], `${where}: the form`);
    const structure = Object.hasOwn(HEADING, fx.want[source]);
    if (structure || source === 'console' || !name.startsWith('outcome')) {
      eq(r.rule, fx.expect.rule, `${where}: the rule`);
    } else eq(r.rule, 'model-answer-not-used', `${where}: Pocket is never sent an action, so its report is a document`);
    if (!structure) {
      const drawn = drawAnswer(task, source, { h, cite, list: pageList(0), listCount: 0 });
      if (drawn) eq(drawn.form, r.form, `${where}: a fallback is drawn as its own form`);
      continue;
    }
    seen.add(`${r.form}/${source}`);
    eq(r.lead, fx.expect.lead, `${where}: the conclusion first`);
    eq(r.blocks, fx.expect.blocks, `${where}: the blocks`);
    // the frame
    const n = (task.result ?? task.report)?.reasoning?.answer?.length ?? 0;
    const drawn = drawAnswer(task, source, { h, cite, list: pageList(n), listCount: n });
    ok(drawn && drawn.nodes.length === 1, `${where}: drawn`);
    eq(drawn.holdsList, false, `${where}: the page's model-answer list stays where it is`);
    const root = drawn.nodes[0];
    eq([root.attrs.id, root.attrs['data-form'], root.attrs['data-rule']], ['answerFrame', r.form, r.rule], `${where}: form and rule`);
    for (const el of all(root)) {
      ok(TAGS.has(el.tag), `${where}: tag ${el.tag}`);
      for (const k of Object.keys(el.attrs)) ok(ATTRS.has(k), `${where}: attribute ${k}`);
      if (el.attrs.href !== undefined) ok(el.tag === 'a' && /^#src-\d+$/.test(el.attrs.href), `${where}: links are the page's citations`);
      for (const k of el.kids) if (typeof k === 'string') ok(!CONTROL.test(k), `${where}: no control character`);
    }
    eq(all(root).filter((e) => e.tag === 'h4').map(text), [HEADING[r.form]], `${where}: the heading`);
    const lead = byId(root, 'answerLead');
    eq(lead.length, 1, `${where}: one lead`);
    eq(text(lead[0]), r.lead, `${where}: the lead is the response's conclusion`);
    const isDetail = (e) => e.tag === 'section' || ['answerchange', 'answerchecked', 'answerundo'].some((c) => (e.attrs.class ?? '').split(' ').includes(c));
    const detail = all(root).findIndex(isDetail);
    ok(detail > all(root).indexOf(lead[0]) || (detail < 0 && r.form === 'outcome'), `${where}: the conclusion comes before the detail`);
    if (r.form === 'revision') {
      const changes = byClass(root, 'answerchange');
      eq(changes.length, 1, `${where}: one changed page`);
      eq(all(changes[0]).filter((e) => e.tag === 'del').map(text), fx.expect.blocks[1].before, `${where}: what was held, struck`);
      eq(all(changes[0]).filter((e) => e.tag === 'ins').map(text), fx.expect.blocks[1].after, `${where}: what it is now`);
      ok(/Before/.test(text(changes[0])) && /Now/.test(text(changes[0])), `${where}: both values are said in words, so they read without the animation`);
      ok(all(changes[0]).some((e) => e.tag === 'a' && e.attrs.href === '#src-1'), `${where}: the page that changed it is cited (its source)`);
      ok(text(changes[0]).includes(fx.expect.blocks[1].url), `${where}: the page's address is said`);
      if (source === 'console') ok((root.attrs.class ?? '').split(' ').includes('arrive'), `${where}: the first drawing arrives (the change in place plays once)`);
    }
    if (r.form === 'dispute') {
      const sides = all(root).filter((e) => e.tag === 'section');
      eq(sides.map((s) => text(s.children[0])), ['Supports the checked claim', 'Contradicts the checked claim'], `${where}: side by side, for then against`);
      ok(text(sides[0]).includes('1 independent group of sources (copies of one story count once)'), `${where}: the group count for`);
      ok(text(sides[1]).includes('The Varnel River is 389 km long. [2][3]'), `${where}: the copied sentence once, with both citations`);
      ok(text(sides[1]).includes('site2.example [2][3], published 2026-11-08; published 2026-11-07'), `${where}: the copies grouped as one site, with their dates`);
      ok(text(sides[0]).includes('site1.example [1], published 2026-11-09'), `${where}: the side for, its source and date`);
      ok(byId(root, 'answerTrust').length === 1, `${where}: the trust line`);
      eq(all(root).filter((e) => (e.attrs['data-answer-caution'] ?? '').split(' ').includes('contradictions')).map((e) => [e.attrs['data-answer-caution'], text(e)]),
        [['contested claim-disputed contradictions verdict-disputed',
          'Sources contradict the claim that was checked, disagree about part of this answer and contradict a statement in it.']], `${where}: the contradiction is a caution in words, the conflict said in one sentence`);
    }
    if (r.form === 'outcome') {
      const b = fx.expect.blocks[0];
      eq(byId(root, 'answerTrust').length, 0, `${where}: no research trust line on an action`);
      eq(byClass(root, 'answerchecked').map(text), [...b.done, ...b.checked, ...b.notChecked], `${where}: what was done, how to undo it, what was checked and what was not, in the report's words`);
      if (name === 'outcome-failed') ok(b.done.some((x) => x.startsWith('What was done: wrote ')) && b.done.some((x) => x.startsWith('How to undo it: ')), `${where}: a failed task still says what it changed and how to undo it`);
      const undo = byClass(root, 'answerundo');
      eq(undo.length, b.undo.length, `${where}: one undo per removal the trash holds`);
      b.undo.forEach((u, i) => {
        eq(all(undo[i]).filter((e) => e.tag === 'code').map(text), [u.command], `${where}: the exact command`);
        ok(text(undo[i]).includes(u.path), `${where}: the path it puts back`);
      });
      eq(all(root).filter((e) => e.tag === 'button').length, 0, `${where}: no control (no console endpoint undoes an action)`);
    }
  }
}
eq([...seen].sort(), ['dispute/console', 'dispute/pocket', 'outcome/console', 'revision/console', 'revision/pocket'], 'every structure form is drawn where its report is sent');

// a structure form is chosen only from the report's fields: the same words in free text choose nothing
{
  const t = fixtures.revision.console;
  const words = structuredClone(t);
  delete words.result.change;
  words.result.answer[0].text = 'Changed since 2026-10-28: the page now says 415 km. Before: 412 km.';
  ok(chooseForm(factsFromConsole(words)).form !== 'revision', 'words that read like a change make no revision');
  const said = structuredClone(fixtures.outcome.console);
  delete said.result.action;
  ok(chooseForm(factsFromConsole(said)).form !== 'outcome', 'an action sentence without its fields makes no outcome');
}
// hostile text stays text
{
  const t = structuredClone(fixtures.revision.console);
  t.result.change.pages[0].added = ['<img src=x onerror=alert(1)>‮gauge'];
  const drawn = drawAnswer(t, 'console', { h, cite, list: pageList(1), listCount: 1 });
  const ins = all(drawn.nodes[0]).filter((e) => e.tag === 'ins');
  eq(ins.map(text), ['<img src=x onerror=alert(1)> gauge'], 'markup is text and a direction character is a space');
  ok(all(drawn.nodes[0]).every((e) => TAGS.has(e.tag)), 'no element from the text');
}
// an undo note that is not exactly the trash's shape gives no command
{
  const t = structuredClone(fixtures.outcome.console);
  t.result.action.undo = [{ undo: 'move_path', from: '.nervous-trash/../../etc/old/draft.txt', to: 'old/draft.txt' },
    { undo: 'move_path', from: '.nervous-trash/1795176000000-a1b2c3/other.txt', to: 'old/draft.txt' }];
  const r = compose(factsFromConsole(t));
  eq(r.form, 'outcome', 'still an outcome');
  eq(r.blocks[0].undo, [], 'no command for a note whose entry or path does not match');
}

console.log(`answer form checks passed (${checks} checks)`);
