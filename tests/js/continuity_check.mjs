// Continuity on the page (V1 P-b, P-d; spec 5.4, 5.5): what the one line offers on load or return, the state card it
// shows when chosen, the what-changed answer through the revision form, the calculation and preview forms, and a
// citation opened at its passage. Pure mappings (ask-state.mjs fromContinuity, answer-model.mjs whatChanged /
// calculation / preview) and their drawings (answer-frame.mjs) with a minimal element builder. The fixtures are the
// resolver's own JSON shapes (webcortex/resume.py card, whatchanged.py build); the expected words are written here from
// the spec ("one continuation", "uncertain items named as uncertain", "settled: false shown as not settled", "the
// sentence is the server's"), not read from the modules. Run: node tests/js/continuity_check.mjs
import assert from 'node:assert/strict';
import * as A from '../../src/neuroscifi/presence/web/ask-state.mjs';
import { whatChanged, calculation, preview, passageLink } from '../../src/neuroscifi/presence/web/answer-model.mjs';
import { drawWhatChanged, drawCalculation, drawPreview } from '../../src/neuroscifi/presence/web/answer-frame.mjs';

let checks = 0;
const ok = (c, what) => { assert.ok(c, what); checks += 1; };
const eq = (a, b, what) => { assert.deepEqual(a, b, what); checks += 1; };

class El {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.on = {}; }
}
function h(tag, attrs = {}, ...kids) {
  const el = new El(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'text') el.kids.push(String(v));
    else if (k.startsWith('on')) el.on[k.slice(2)] = v;
    else el.attrs[k] = v === true ? '' : String(v);
  }
  for (const kid of kids.flat(Infinity)) if (kid !== null && kid !== undefined && kid !== false) el.kids.push(kid);
  return el;
}
const text = (el) => (typeof el === 'string' ? el : el.kids.map(text).join(''));
const all = (el, pred, out = []) => { if (el instanceof El) { if (pred(el)) out.push(el); el.kids.forEach((k) => all(k, pred, out)); } return out; };

const ID = '11111111-2222-4333-8444-555555555555';
const goal = (status, extra = {}) => ({ task_id: ID, objective: 'What is the latest Kestrel release?', mode: 'quick_lookup', status,
  project: null, asked_at: 1, finished_at: null, ...extra });
const card = (status, extra = {}) => ({ goal: goal(status, extra.goal), accepted_constraints: [], open_questions: [], evidence_versions: [],
  decisions: [], pending_approvals: [], completed_effects: [], next_step: { step: 'wait', detail: 'queued for the worker', recoverable: true },
  uncertain: [], as_of: 2, ...extra.card });
const resume = (c) => ({ kind: 'resume', project: null, task_id: ID, card: c });

// ---- P-b: the one continuation on load, from the resolver's card ------------------------------------------------------
{
  const vm = A.fromContinuity(resume(card('partial')), { offer: true });
  eq(vm.line, 'Pick up where you stopped: “What is the latest Kestrel release?” (stopped part way).', 'the offer names the card\'s goal');
  eq([vm.primary?.action, vm.primary?.label, vm.primary?.task, vm.secondary], ['pick-up', 'Pick up', ID, null], 'ONE continuation');
  eq(vm.thread, null, 'the offer is one line; the card comes when it is chosen');
  ok(Object.isFrozen(vm) && Object.isFrozen(vm.primary), 'frozen');
  eq(A.fromContinuity(resume(card('partial')), { offer: true }), vm, 'the same input gives the same output');
  const nothing = A.fromContinuity({ kind: 'resume', project: null, task_id: null, card: null, said: 'There is no earlier work of yours to pick up.' }, { offer: true });
  eq([nothing.line, nothing.primary], ['', null], 'no earlier work: nothing is offered on load');
  const typed = A.fromContinuity({ kind: 'resume', project: null, task_id: null, card: null, said: 'There is no earlier work of yours to pick up.' });
  eq(typed.line, 'There is no earlier work of yours to pick up.', 'asked: the server\'s sentence');
  // the control: a card with no goal is not drawn as one (never a continuation invented from nothing)
  eq(A.fromContinuity(resume({ ...card('queued'), goal: null }), { offer: true }).state, 'unknown', 'a card without its goal offers nothing');
}

// ---- P-b: the state card, every field from the card, the uncertain ones named --------------------------------------
{
  const c = card('completed', { goal: { project: 'atlas' }, card: {
    accepted_constraints: [{ id: 4, statement: 'Use only the stable channel.', project: 'atlas', provenance: 'owner', version: 1 }],
    open_questions: [{ id: 7, scope: 'web:knowledge:4', question: 'Accept the 3.2 release date?', resolution: null, resolved_at: null },
      { id: 9, scope: 'web:research:' + ID, question: 'Approve the follow-up research?', resolution: null, resolved_at: null }],
    pending_approvals: [], completed_effects: null, next_step: { step: 'answer', question_id: 7, recoverable: true },
    uncertain: ['completed_effects', 'evidence_versions'] } });
  c.pending_approvals = [c.open_questions[1]];
  const vm = A.fromContinuity(resume(c));
  eq(vm.line, 'Where you stopped: “What is the latest Kestrel release?” (finished). Next: your answer to “Accept the 3.2 release date?”.', 'the card\'s line');
  const sections = Object.fromEntries(vm.thread.sections.map((s) => [s.title, s.items.map((i) => [i.state, i.text])]));
  eq(Object.keys(sections), ['Goal', 'Accepted constraints', 'Open questions', 'Waiting for your approval', 'What was done', 'Next step',
    'Not established from the records'], 'the card\'s fields, in the spec\'s order');
  eq(sections.Goal, [['note', 'What is the latest Kestrel release?'], ['note', 'finished'], ['note', 'In project atlas.']], 'goal');
  eq(sections['Accepted constraints'], [['note', 'Use only the stable channel.']], 'constraints');
  eq(sections['Open questions'], [['note', 'Accept the 3.2 release date?']], 'open questions, the approval apart');
  eq(sections['Waiting for your approval'], [['note', 'Approve the follow-up research?']], 'pending approvals');
  eq(sections['What was done'], [['uncertain', 'Not established from the records.']], 'an uncertain field is said so, never filled');
  eq(sections['Not established from the records'], [['uncertain', 'what was done'], ['uncertain', 'sources read']], 'the uncertain items, named');
  eq(vm.thread.id, ID, 'the card is about its task');
  // the control: a field the card does not name as uncertain stays as the records hold it
  const plain = A.fromContinuity(resume(card('queued')));
  eq(plain.thread.sections.map((s) => s.title).includes('Not established from the records'), false, 'nothing uncertain: no such section');
  eq(plain.thread.sections.find((s) => s.title === 'What was done').items, [{ state: 'note', text: 'None.' }], 'an empty list is None.');
}

// ---- v1 F3: what it has permission to do next, the card's permissions in the server's own sentence ------------------
{
  const said = 'Allowed in ledger up to lasting changes, with no end date. From here an action can be asked for within your permissions.';
  const c = card('completed', { card: { permissions: { may_act: true, grants: [{ grant_id: 'ng_1', environment: 'files', place: '/home/x/ledger',
    risk_max: 'persistent', expires_at: null }], said } } });
  const sections = Object.fromEntries(A.fromContinuity(resume(c)).thread.sections.map((s) => [s.title, s.items.map((i) => [i.state, i.text])]));
  eq(sections['What it may do next'], [['note', said]], 'the permissions, said as the server says them');
  const phone = card('completed', { card: { permissions: { may_act: false, grants: null, withheld: true, said: 'This phone cannot act.' } } });
  eq(A.fromContinuity(resume(phone)).thread.sections.find((s) => s.title === 'What it may do next').items,
    [{ state: 'note', text: 'This phone cannot act.' }], 'a phone not marked as the owner\'s: only that it cannot act');
  const unknownPlaces = card('completed', { card: { uncertain: ['permissions'], permissions: { may_act: true, grants: null,
    said: 'Where it may act next cannot be read from the records. From here an action can be asked for within your permissions.' } } });
  const named = Object.fromEntries(A.fromContinuity(resume(unknownPlaces)).thread.sections.map((s) => [s.title, s.items.map((i) => [i.state, i.text])]));
  eq(named['What it may do next'][0][0], 'uncertain', 'places not in the records: said as not established');
  eq(named['Not established from the records'], [['uncertain', 'what it may do next']], 'and named with the others');
  // the control: a card from a server before this field draws no such section
  eq(A.fromContinuity(resume(card('completed'))).thread.sections.some((s) => s.title === 'What it may do next'), false, 'no field, no section');
}

// ---- P-d: the interrupt line: what was kept, continue / discard (an action cut off midway: through its question) ------
{
  const research = card('partial', { card: { evidence_versions: [{ source_id: 1 }, { source_id: 2 }, { source_id: 3 }],
    next_step: { step: 'continue', detail: 'continue the research from its checkpoint (requeue)', recoverable: true } } });
  const vm = A.fromContinuity(resume(research));
  eq(vm.line, '“What is the latest Kestrel release?” stopped before it finished. Kept: 3 sources read. Nothing restarts by itself.', 'what was kept');
  eq(vm.thread.actions.map((a) => [a.action, a.label, a.task, a.question]), [['continue', 'Continue', ID, undefined]],
    'a partial research (a report finished with gaps): continue, never discard (lane f2: forgotten as research)');
  for (const status of ['cancelled', 'failed']) {
    eq(A.fromContinuity(resume(card(status, { card: { evidence_versions: research.evidence_versions, next_step: research.next_step } }))).thread.actions.map((a) => [a.action, a.label, a.task, a.question]),
      [['continue', 'Continue', ID, undefined], ['discard', 'Discard', ID, undefined]],
      `a ${status} research: continue / discard (POST /api/web/tasks/<id>/discard, the owner's forget of it)`);
  }
  eq(A.discardConfirm('What is the latest Kestrel release?'), { title: 'Discard this research?',
    text: '“What is the latest Kestrel release?” and what it kept are forgotten: its sources read and its findings. Nothing restarts. This cannot be undone.',
    ok: 'Discard' }, 'the owner confirms what is forgotten');
  eq(A.fromContinuity({ kind: 'discarded', objective: 'What is the latest Kestrel release?' }).line,
    '“What is the latest Kestrel release?” was discarded: what it had kept is forgotten.', 'said once discarded');
  eq(A.fromContinuity({ kind: 'discarded' }).line, A.fromContinuity(null).line, 'not the shape: the unknown line');
  const cut = card('failed', { goal: { mode: 'act' }, card: {
    open_questions: [{ id: 12, scope: `web:action:${ID}`, question: 'A step was cut off midway. Continue?', resolution: null, resolved_at: null }],
    completed_effects: [{ episode_id: 'e1', outcome: 'unverified', verification: 'none', steps: 3, finished_at: 5 }],
    next_step: { step: 'answer', question_id: 12, recoverable: true } } });
  cut.pending_approvals = [cut.open_questions[0]];
  const act = A.fromContinuity(resume(cut));
  eq(act.line, '“What is the latest Kestrel release?” stopped before it finished. Kept: 1 step recorded. Nothing restarts by itself.', 'an action\'s kept steps');
  eq(act.thread.actions.map((a) => [a.action, a.label, a.question]), [['continue', 'Continue: read the place back first', 12], ['discard', 'Discard', 12]], 'continue / discard');
  eq(A.fromContinuity(resume(cut), { app: 'pocket' }).thread.actions, [], 'Pocket never answers an action\'s question');
  // P-e: a card of a task Pocket follows read only offers no action, the same words otherwise; the control: its own
  eq(A.fromContinuity({ ...resume(research), followed: true }, { app: 'pocket' }).thread.actions, [], 'a followed task: no Continue');
  eq(A.fromContinuity({ ...resume(research), followed: true }, { app: 'pocket' }).line, vm.line, 'the same line');
  eq(A.fromContinuity(resume(research), { app: 'pocket' }).thread.actions.map((a) => a.action), ['continue'], 'its own: Continue, never Discard (a forget is the owner\'s)');
  eq(A.fromContinuity(resume(card('completed'))).thread.actions, [], 'a finished task: nothing to continue or discard');
  eq(act.thread.sections.find((s) => s.title === 'What was done').items, [{ state: 'note', text: 'done, not checked; not checked.' }], 'effects in words');
}

// ---- which task, which project, a project set -----------------------------------------------------------------------
{
  const vm = A.fromContinuity({ kind: 'which_task', intent: 'resume', project: null, question: 'More than one piece of work is open: «a» (queued); «b» (partial). Which one do you mean? Ask again and name it.',
    candidates: [{ id: ID, objective: 'a', status: 'queued', updated_at: 1 }, { id: '22222222-2222-4333-8444-555555555555', objective: 'b', status: 'partial', updated_at: 2 }] });
  eq(vm.line, 'More than one piece of work is open: «a» (queued); «b» (partial). Which one do you mean? Ask again and name it.', 'one question, the server\'s');
  eq(vm.thread.actions.map((a) => [a.action, a.label, a.task]), [['choose', 'a', ID], ['choose', 'b', '22222222-2222-4333-8444-555555555555']], 'its candidates');
  eq(A.fromContinuity({ kind: 'which_project', projects: ['atlas', 'atlantis'], knowledge_ids: [1, 2], question: 'Which project is this for?' }).line,
    'Which project is this for?', 'which project: the server\'s question');
  eq(A.fromSubmit({ kind: 'continuity', answer: { kind: 'project', project: 'atlas', said: 'Project atlas is active here until you name another or say «no project».' } }).line,
    'Project atlas is active here until you name another or say «no project».', 'through fromSubmit');
  eq([A.projectLine('atlas'), A.projectLine(null), A.projectLine('')], ['Project: atlas', 'No project', 'No project'], 'the project beside the line');
  for (const a of ['pick-up', 'choose', 'discard', 'continue']) ok(A.ACTIONS.includes(a), `${a} is an ask box action`);
}

// ---- what changed through the revision form ------------------------------------------------------------------------
const F = (value, settled, records = []) => ({ value, settled, records });
const SENTENCE = 'Of 3 new sources (2 distinct), 1 change what is held and 1 confirms it. Before: «Kestrel 3.1 is current». Now: «Kestrel 3.2 is current» (not accepted yet). Source: https://news.example/kestrel.';
const WC = { task_id: ID, prior_conclusion: F({ knowledge_id: 4, statement: 'Kestrel 3.1 is current', version: 1, status: 'superseded' }, true, [4]),
  decisive_fact: F({ knowledge_id: 5, statement: 'Kestrel 3.2 is current', version: 2 }, false, [5]),
  source: F({ url: 'https://news.example/kestrel', passage: 'Kestrel 3.2 was released on 2 March, replacing 3.1.' }, true, [5, 'c9']),
  current_recommendation: F({ knowledge_id: 5, statement: 'Kestrel 3.2 is current' }, false, [5]),
  unsettled: F([{ recheck: 8 }, { question: 14, scope: 'web:knowledge:5' }], false, [8, 14]),
  uncertain: [], updates: { sources: 3, distinct: 2, by_class: { changes: 1, confirms: 1 } }, affected: [], as_of: 3, sentence: SENTENCE };
{
  const m = whatChanged(WC);
  eq([m.form, m.rule, m.lead], ['revision', 'what-changed', SENTENCE], 'the revision form, the server\'s sentence as its lead');
  eq(m.fields.map((f) => [f.state, f.label, f.text]), [
    ['before', 'Before', 'Kestrel 3.1 is current'],
    ['fact', 'What changed it', 'Kestrel 3.2 is current (not settled)'],
    ['source', 'Source', 'https://news.example/kestrel'],
    ['now', 'Now', 'Kestrel 3.2 is current (not settled)'],
    ['unsettled', 'Not settled yet', 'A re-check of item 8 is open.'],
    ['unsettled', 'Not settled yet', 'Question 14 waits for your answer.']], 'each field as the records hold it; settled false said so');
  const src = m.fields.find((f) => f.name === 'source');
  eq(src.href, 'https://news.example/kestrel#:~:text=Kestrel%203.2%20was%20released%20on%202%20March%2C%20replacing%203.1.', 'opened at its passage');
  eq(src.passage, 'Kestrel 3.2 was released on 2 March, replacing 3.1.', 'the stored passage shown');
  const unknownFields = { ...WC, prior_conclusion: F(null, false), current_recommendation: F(null, false), uncertain: ['prior_conclusion', 'current_recommendation'] };
  eq(whatChanged(unknownFields).fields.filter((f) => ['before', 'now'].includes(f.state)).map((f) => f.text),
    ['Not established from the records.', 'Not established from the records.'], 'a field the records cannot establish is not filled');
  eq(whatChanged({ ...WC, sentence: '' }), null, 'no sentence of the server: not drawn as a form');
  eq(whatChanged({ ...WC, source: { value: { url: 'javascript:alert(1)', passage: 'x' }, settled: true, records: [] } }).fields.find((f) => f.name === 'source').href, undefined, 'never a link that is not a web page');
  const node = drawWhatChanged(WC, { h });
  eq([node.attrs['data-form'], node.attrs['data-rule']], ['revision', 'what-changed'], 'drawn as the revision form');
  eq(all(node, (e) => e.tag === 'del').map(text), ['Kestrel 3.1 is current'], 'before, struck');
  eq(all(node, (e) => e.tag === 'ins').map(text), ['Kestrel 3.2 is current (not settled)'], 'now');
  eq(all(node, (e) => e.tag === 'a').map((a) => a.attrs.href), [src.href], 'the source link at its passage');
  eq(all(node, (e) => e.tag === 'q').map(text), ['Kestrel 3.2 was released on 2 March, replacing 3.1.'], 'the passage quoted');
  eq(passageLink('https://x.example/a#old', 'one-two, three & four'), 'https://x.example/a#:~:text=one%2Dtwo%2C%20three%20%26%20four', 'fragment characters escaped');
}

// ---- the calculation form: editable assumptions, the server recalculates ---------------------------------------------
{
  const CALC = { task_id: ID, assumptions: [{ name: 'Tank volume', value: '1200', unit: 'L', records: [3] }, { name: 'Daily use', value: '85', unit: 'L/day', records: [] }],
    result: { value: '14.1', unit: 'days' }, conclusion: 'The tank lasts two weeks.', threshold: { name: 'Daily use', value: '86', unit: 'L/day' }, flips: false, uncertain: ['Daily use'] };
  const m = calculation(CALC);
  eq([m.lead, m.result, m.threshold, m.flips, m.uncertain], ['The tank lasts two weeks.', '14.1 days', 'The conclusion flips at Daily use 86 L/day.',
    'With these assumptions the conclusion holds.', 'Not established: Daily use.'], 'the calculation in words');
  const asked = [];
  const node = drawCalculation(CALC, { h, recalc: (a) => asked.push(a) });
  const inputs = all(node, (e) => e.tag === 'input');
  eq(inputs.map((i) => [i.attrs.value, i.attrs['data-name']]), [['1200', 'Tank volume'], ['85', 'Daily use']], 'each assumption editable');
  const form = all(node, (e) => e.tag === 'form')[0];
  inputs.forEach((i, n) => { i.value = n ? '90' : '1200'; });
  form.on.submit({ preventDefault() {} });
  eq(asked, [[{ name: 'Tank volume', value: '1200', unit: 'L' }, { name: 'Daily use', value: '90', unit: 'L/day' }]], 'an edit re-asks the server with the values');
  eq(text(all(node, (e) => e.attrs.class === 'answerresult')[0]), 'Result: 14.1 days', 'the result shown is the server\'s, unchanged by the edit');
  eq(calculation({ ...CALC, flips: 'no' }), null, 'not the shape: no form');
  // read only (Pocket: no request asks again there): the values cannot be edited and there is nothing to press
  const still = drawCalculation(CALC, { h });
  eq(all(still, (e) => e.tag === 'input').map((i) => i.attrs.readonly), ['', ''], 'read only without a request');
  eq(all(still, (e) => e.tag === 'button').length, 0, 'no button to ask again');
  eq(all(node, (e) => e.tag === 'input').map((i) => i.attrs.readonly), [undefined, undefined], 'editable where it can be asked again');
  // a date is a kind, not a unit: "2027-01-16", never "2027-01-16 date" (webcortex/whatif.py show())
  const dated = calculation({ ...CALC, assumptions: [{ name: 'ships', value: '2027-01-04', unit: 'date', records: [3] }],
    result: { value: '2027-01-16', unit: 'date' }, threshold: { name: 'transit', value: '10', unit: 'days' } });
  eq([dated.assumptions[0].unit, dated.result, dated.threshold], ['', '2027-01-16', 'The conclusion flips at transit 10 days.'], 'a date shows no unit');
}

// ---- the preview form: a stale preview says so -----------------------------------------------------------------------
{
  const P = { artifact_id: 'artifact-' + 'a'.repeat(32), path: '/home/o/notes/summary.md', inputs: { '/home/o/notes/data.csv': 'f'.repeat(64) },
    destination: 'e'.repeat(64), base: 'artifact-' + 'b'.repeat(32), stale_inputs: [], conflicts: [], kept: [{ line: 3 }], result: 'd'.repeat(64),
    action: 'merge', diff: '--- summary.md (now)\n+++ summary.md (after)\n-old line\n+new line', writable: true, changed: [] };
  const fresh = preview(P);
  eq([fresh.lead, fresh.kept, fresh.stale, fresh.command], ['/home/o/notes/summary.md would get the new version with your own edits kept (below: what would change).',
    'Your edits kept: 1.', '', `nsf artifact write ${P.artifact_id} /home/o/notes/summary.md --input /home/o/notes/data.csv`], 'a fresh preview and its write command');
  const stale = preview({ ...P, changed: ['/home/o/notes/data.csv'] });
  eq([stale.stale, stale.command, stale.writable], ['This preview is out of date: /home/o/notes/data.csv changed since it was made, so writing it would be refused. Preview it again.', '', false], 'a stale preview says so and offers no write');
  const node = drawPreview({ ...P, changed: ['/home/o/notes/data.csv'] }, { h });
  eq(node.attrs['data-stale'], 'true', 'drawn stale');
  const overlap = drawPreview({ ...P, action: 'overlap', writable: false, conflicts: [{ lines: [3, 3], base: 'a', owner: 'mine', generated: 'theirs' }] }, { h });
  eq(all(overlap, (e) => e.tag === 'pre').map(text).slice(0, 2), ['mine', 'theirs'], 'an overlap shows both versions');
}

console.log(`continuity_check: ${checks} checks passed`);
