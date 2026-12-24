// The thread (LIVING S1; owner decision LIVING-ANSWERS 3 and 4): the ask box's foot as one quiet line about the page's
// focus task. Its view model is ask-state.mjs's (fromTask, fromSubmit: the `thread` and `say` fields). Checked here:
// every state has a thread, and the table of homes: each fact of a label S1 removed (the console report's status badge
// and five stage pills, Pocket's stage line, its second "Cancel research" and its "Who drives this research" box) has
// a named home in the thread. The focus-task rules are the adapters' (tests/js/ask_console_check.mjs and
// tests/js/ask_pocket_check.mjs, "the focus task"); the drawing is ask.mjs's (tests/js/ask_check.mjs, "the thread").
// Shipped module, no browser.
import assert from 'node:assert/strict';

const A = await import(new URL('../../src/neuroscifi/presence/web/ask-state.mjs', import.meta.url));
let checks = 0;
const ok = (v, m) => { checks += 1; assert.ok(v, m); };
const eq = (a, b, m) => { checks += 1; assert.deepEqual(a, b, m); };
const P = { app: 'pocket' };
const task = (o = {}) => ({ id: 't1', objective: 'Is numpy 2.5.5 recommended?', status: 'queued', mode: 'technical', origin: 'console',
  origin_label: 'You, from the console', usage: {}, cancel_requested: 0, stages_done: [], proposed: false, worker_alive: null, ...o });
const ptask = (o = {}) => ({ id: 'p1', objective: 'Is numpy 2.5.5 recommended?', status: 'queued', stage: null, stages_done: [],
  cancel_requested: false, error: null, spent: { searches: 0, pages: 0 }, ...o });
const texts = (th, title) => (th.sections.find((s) => s.title === title)?.items ?? []).map((i) => i.text);
const all = (th) => th.sections.flatMap((s) => s.items.map((i) => i.text));
const T = A.TEXT.thread;

// ---- every task state has a thread, frozen, with its id; a draft, the outbox and a refusal have none ---------------
const STATUSES = ['queued', 'discovering', 'reading', 'evaluating', 'synthesizing', 'completed', 'partial', 'failed', 'cancelled'];
for (const status of STATUSES) {
  for (const [vm, who] of [[A.fromTask(task({ status })), 'console'], [A.fromTask(ptask({ status }), P), 'Pocket']]) {
    ok(vm.thread && Object.isFrozen(vm), `${who} ${status}: a thread`);
    eq(vm.thread.id, who === 'console' ? 't1' : 'p1', `${who} ${status}: about its task`);
    ok(typeof vm.thread.named === 'string' && vm.thread.named, `${who} ${status}: a sentence when the entity shows another task`);
    ok(typeof vm.thread.quiet === 'string', `${who} ${status}: and one when it shows this one`);
    eq(vm.thread.sections[0].title, T.stages, `${who} ${status}: the stages first in the details`);
  }
}
// NERVOUS E4 and 10.2: an action task's running status `acting` is running wherever the research stages are (state,
// cancel, a stopped worker pauses it), with its own word and no step; its thread has no research stages
for (const [vm, stopped, who] of [[A.fromTask(task({ status: 'acting', mode: 'act' })), A.fromTask(task({ status: 'acting', mode: 'act', worker_alive: false })), 'console'],
  [A.fromTask(ptask({ status: 'acting', mode: 'act' }), P), A.fromTask(ptask({ status: 'acting', mode: 'act', worker_alive: false }), P), 'Pocket']]) {
  eq([vm.state, vm.word, vm.step ?? null], ['running', 'Working', null], `${who} acting: running, its own word, no step`);
  ok(vm.secondary && /cancel/i.test(JSON.stringify(vm.secondary)), `${who} acting: it can be cancelled like a running stage`);
  eq(stopped.state, 'paused', `${who} acting: a stopped worker pauses it, as a stage`);
  ok(vm.thread && Object.isFrozen(vm), `${who} acting: a thread`);
  ok(vm.thread.sections.every((s) => s.title !== T.stages), `${who} acting: no research stages in its thread`);
}
eq(A.fromTask(task({ status: 'acting', mode: 'act' })).line, 'Acting', 'console acting: its label in the line');
for (const vm of [A.fromDraft('q', A.LIMITS.console), A.fromOutbox([], true), A.fromSubmit({ kind: 'refused', kinds: ['email'] }), A.fromSubmit({ kind: 'sending' })]) {
  eq(vm.thread, null, `${vm.from} ${vm.state}: no thread`);
}
ok(A.fromSubmit({ kind: 'task', task: task() }).thread, 'a question accepted: its thread at once');
ok(A.fromSubmit({ kind: 'task', task: { id: 'p2' } }, P).thread, 'Pocket: from the id alone');

// ---- the table of homes ----------------------------------------------------------------------------------------
// each stage name, in the details with its state in words (and the end: Completed, or how it ended)
{
  const th = A.fromTask(task({ status: 'evaluating', stages_done: ['discovering', 'reading'] })).thread;
  eq(texts(th, T.stages).slice(0, 5), ['Discovering (done)', 'Reading (done)', 'Evaluating (in progress)', 'Synthesizing (not reached)', 'Completed (not reached)'],
    'each stage name: Stages, as the pills said them');
  eq(A.fromTask(task({ status: 'partial', stages_done: ['discovering', 'reading', 'evaluating', 'synthesizing'] })).thread.sections[0].items[4].text, 'Partial (finished)',
    'the end: how it ended, as the last pill said');
  eq([th.step, th.stepText], [3, '3 of 4'], 'the step beside the line');
}
// "nothing is estimated": the report's sentence, in the details under the stages
for (const vm of [A.fromTask(task({ status: 'reading' })), A.fromTask(ptask({ status: 'reading' }), P)]) {
  ok(texts(vm.thread, T.stages).includes(T.honest), `${vm.thread.id}: "nothing is estimated" under the stages`);
}
// each count: the marks (one per page, "+n" past MARKS_MAX) with their name, and the counts in words in the details
{
  const th = A.fromTask(task({ status: 'reading', usage: { queries: 3, pages: 11, seconds: 12 } })).thread;
  eq([th.pages, th.marks, th.more, th.moreText, th.marksLabel], [11, A.MARKS_MAX, 11 - A.MARKS_MAX, `+${11 - A.MARKS_MAX}`, '11 pages so far'], 'marks: capped, then +n');
  eq(texts(th, T.counts), ['3 searches, 11 pages so far'], 'the counts in words');
  const pt = A.fromTask(ptask({ status: 'reading', spent: { searches: 2, pages: 1 } }), P).thread;
  eq([pt.marks, pt.marksLabel, texts(pt, T.counts)], [1, T.mark, ['2 searches, 1 pages so far']], 'Pocket\'s spent: the same homes');
  eq(A.fromTask(task({ status: 'reading' })).thread.marks, 0, 'nothing read: no mark, nothing invented');
  // ended: no marks on the line (they would repeat the counts, G9); the counts stay in the details
  const end = A.fromTask(task({ status: 'completed', usage: { queries: 3, pages: 11 } })).thread;
  eq([end.marks, end.more, end.moreText, end.pages, texts(end, T.counts)], [0, 0, '', 11, ['3 searches, 11 pages so far']], 'ended: the counts in Details only');
}
// the budget, who asked, the kind and why: details only
{
  const th = A.fromTask(task({ status: 'reading', mode: 'quick_lookup', usage: { queries: 3, pages: 11, seconds: 12.4 },
    budget: { max_queries: 8, max_pages: 30, max_seconds: 600 }, choice: { because_words: 'A short factual question.' } })).thread;
  eq(texts(th, T.budget), ['3 of 8 searches', '11 of 30 pages', '12 of 600 seconds'], 'the budget');
  eq(texts(th, T.asked), ['You, from the console'], 'who asked');
  eq(texts(th, T.kind), ['Quick lookup', 'A short factual question.'], 'the kind and why it was chosen');
}
// "Proposed (awaiting your approval)": the status, and its sentence on the line
{
  const vm = A.fromTask(task({ proposed: true, stage: 'proposed', origin: 'curiosity' }));
  eq([vm.state, vm.thread.status], ['awaiting_approval', 'proposed'], 'a proposal is the thread\'s status');
  ok(vm.thread.named.startsWith(vm.line) && vm.thread.quiet === vm.line, 'its words on the line, whoever the entity shows');
}
// "cancelling": the sentence on the line, Cancel gone (asked once)
for (const vm of [A.fromTask(task({ status: 'reading', cancel_requested: 1 })), A.fromTask(ptask({ status: 'reading', cancel_requested: true }), P)]) {
  ok(vm.thread.note && vm.thread.quiet === vm.thread.note, `${vm.thread.id}: cancelling, on the line`);
  ok(vm.secondary === null || vm.secondary.action !== 'cancel', `${vm.thread.id}: no second Cancel`);
}
// no worker, and the worker stopped
{
  const none = A.fromTask(task(), { workerMissing: true });
  ok(none.thread.note && none.thread.quiet === none.thread.note && none.tone === 'warn', 'no worker: on the line, in the warning tone');
  const down = A.fromTask(task({ status: 'reading', worker_alive: false }));
  ok(down.thread.note && down.thread.quiet === down.thread.note && down.tone === 'warn', 'the worker stopped: on the line');
  const pn = A.fromTask(ptask(), { app: 'pocket', workerMissing: true });
  ok(pn.thread.note && pn.tone === 'warn', 'Pocket, no worker: on the line');
}
// the follow-up interpretation and "already running": the details' "Your question", and the line when sent
{
  const FOLLOW = { question: 'Is numpy 2.5.5 secure?', subject: 'numpy 2.5.5', anaphor: 'that version', previous: 'Is numpy 2.5.5 recommended?' };
  const vm = A.fromSubmit({ kind: 'task', task: task({ objective: FOLLOW.question, resolved_followup: FOLLOW }) });
  ok(texts(vm.thread, T.question).some((x) => x.includes('“that version”') && x.includes('numpy 2.5.5')), 'the follow-up interpretation: Your question');
  ok(vm.thread.note === vm.line && vm.thread.quiet === vm.line, 'and the sentence of the Send on the line');
  const again = A.fromSubmit({ kind: 'task', task: task({ status: 'reading', deduplicated: true }) });
  ok(again.thread.note === again.line && texts(again.thread, T.question).length === 1, '"already running": the line, and Your question');
}
// Resume against Run again: the line's second action, by how it ended
eq(['failed', 'partial', 'cancelled'].map((status) => A.fromTask(task({ status, error: status === 'failed' ? 'ConnectionError: x' : null })).secondary.action),
  ['resume', 'run-again', 'run-again'], 'Resume a failure; Run again a partial or cancelled run');
// "Accept hand-off": an offer of the task to this device, on the line with its action (Pocket)
{
  const th = A.fromTask(ptask({ status: 'reading' }), { app: 'pocket', handoff: { owner: 'tablet' } }).thread;
  eq([th.offered, th.actions.map((a) => [a.action, a.label])], ['“tablet” offers this research to this device.', [['accept', 'Accept hand-off']]], 'the offer and Accept hand-off');
  ok(th.quiet.includes(th.offered) && th.named.includes(th.offered), 'said on the line whoever the entity shows');
  eq(A.fromTask(ptask({ status: 'reading' }), { app: 'pocket', handoff: {} }).thread.offered, '“Another device” offers this research to this device.', 'an unnamed owner');
  eq(A.fromTask(ptask({ status: 'reading' }), P).thread.actions, [], 'no offer: no Accept');
  eq(A.fromTask(task({ status: 'reading' }), { handoff: { owner: 'tablet' } }).thread.offered, '', 'the console has no hand-off');
}

// ---- a report or card the line does not speak for (G7) -------------------------------------------------------------
// States with a report (console) or card (Pocket) open and no thread about it on the line: "report open, another task
// is the focus" (a question sent or another task opened since; a report the page drew after a reload, which a poll
// never makes the focus: M1) and "a message on the line" (the outcome of the person's Send that is not a task, a
// question waiting on the device: B2). "Focus task dismissed" no longer exists: there is no Dismiss (fix round, M4).
// The facts of the removed badge, pills and stage line, home by home: the status word (and "· cancelling") is the
// report's own badge, Pocket's card its stage line of before S1; the counts and the budget are the report's "Budget and
// usage"; the kind, who asked and the times are its line under the question; each stage's state is the thread's Stages
// one action away (Open in the list makes it the focus task: ask-console / ask-pocket open(), chosen).
{
  const { readFileSync } = await import('node:fs');
  // comments are taken out before any pattern is matched: a call commented out does not count (fix round 2, T1)
  const bare = (text) => text.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"\\])\/\/.*$/gm, '$1');
  const src = (f) => bare(readFileSync(new URL(`../../src/neuroscifi/${f}`, import.meta.url), 'utf8'));
  const CONSOLE = src('console/web/console.js'), ADAPTER = src('console/web/ask-console.mjs');
  const RUI = src('pocket/web/research-ui.mjs');
  // the status word and its tone live in history.mjs since LIVING S3b (ADR-120), shared by the report and the history
  const HISTORY = src('console/web/history.mjs').replace(/^export /gm, '');
  ok(!bare('a(); // b();\n/* c(); */ d("http://x");').includes('b()') && !bare('/* c(); */').includes('c()')
    && bare('d("http://x");').includes('http://x'), 'the comment stripper: comments out, strings kept');
  // The report's own status word, by running console.js's renderReport (its text, as console_outcome_check runs
  // console.js's functions) with the line speaking for it or not: shown, first among the badges, exactly when the line
  // does not speak for that report (fix round 2, T1: P12 "the status word suppressed" escaped the patterns)
  const fn = (name, from = CONSOLE) => {
    const at = from.search(new RegExp(`^(?:async )?function ${name}\\(`, 'm'));
    ok(at >= 0, `${from === CONSOLE ? 'console.js' : from === RUI ? 'research-ui.mjs' : 'history.mjs'} defines ${name}`);
    return from.slice(at, from.indexOf('\n}\n', at) + 2);
  };
  const h = (tag, attrs, ...kids) => ({ tag, attrs: attrs ?? {}, kids: kids.flat() });
  const stubs = { h, askBox: null, TASK_LABELS: { reading: 'Reading', completed: 'Completed', failed: 'Failed', queued: 'Queued' },
    isActive: (t) => !['completed', 'failed', 'partial', 'cancelled'].includes(t.status), liveBadge: () => null,
    modeLabel: () => 'Quick lookup', originLabel: () => 'Asked here', workerMissing: () => false,
    queuedHint: () => null, errorBlock: () => null, reportActions: () => null, empty: (x) => x, reportBody: () => [],
    usageBlock: () => null, evidenceBlock: () => null, calculationBlock: () => null };
  const renderReport = new Function(...Object.keys(stubs).filter((k) => k !== 'askBox'), 'box',
    `let askBox = box;\n${fn('badge')}\n${fn('taskLabel', HISTORY)}\n${fn('taskTone', HISTORY)}\n${fn('renderReport')}\nreturn renderReport;`);
  const report = (t, speaking) => renderReport(...Object.entries(stubs).filter(([k]) => k !== 'askBox').map(([, v]) => v),
    { saying: (id) => speaking && id === t.id })(t);
  const badges = (nodes) => nodes.find((n) => n && n.attrs.class === 'badges').kids.filter((k) => k && k.tag === 'span').map((k) => k.attrs.text);
  for (const status of ['queued', 'reading', 'completed', 'failed']) {
    const t = { id: 'A', objective: 'Where does the okapi live?', status, mode: 'quick', created_at: 1 };
    eq(badges(report(t, false))[0], stubs.TASK_LABELS[status], `T1: ${status}, the line does not speak for the report: its status word, first`);
    eq(badges(report(t, true)), [], `T1: ${status}, the line speaks for it: no status word in the report`);
  }
  eq(badges(report({ id: 'A', objective: 'q', status: 'reading', cancel_requested: 1, mode: 'quick', created_at: 1 }, false))[0],
    'Reading · cancelling', 'T1: "· cancelling" with it');
  eq(badges(report({ id: 'A', objective: 'q', status: 'reading', mode: 'quick', created_at: 1 }, false)).length, 1, 'one status word');
  // homes the report keeps whatever the line says (the kind, who asked and the times; the counts and the budget)
  // the line read as text: the dates sit in their own no-wrap elements (LIVING S2b-2)
  const text = (n) => typeof n === 'string' ? n : n ? (n.attrs?.text ?? '') + (n.kids ?? []).map(text).join('') : '';
  const kept = text(report({ id: 'A', objective: 'q', status: 'completed', mode: 'quick', created_at: 1, result: {} }, true).find((n) => n && n.attrs.class === 'badges'));
  ok(kept.includes('Quick lookup · Asked here · created 1970-01-01 00:00:01 UTC'),
    'console: the kind, who asked, the times stay in the report');
  ok(/usageBlock\(t\)/.test(fn('renderReport')), 'console: the counts and the budget stay in the report (usageBlock)');
  eq((CONSOLE.match(/workerMissing\(t\), Boolean\(askBox\?\.saying\(t\.id\)\)\]\)/g) ?? []).length
    + (CONSOLE.match(/workerMissing\(task\),\s*Boolean\(askBox\?\.saying\(task\.id\)\)\]\)/g) ?? []).length, 2,
    'console: both report signatures see when the line stops or starts speaking for it, so the report redraws');
  ok(/shownSaid!==pocketAsk\.saying\(d\.id\)/.test(RUI), 'Pocket: the card redraws when the line starts or stops speaking for it');
  ok(/if \(chosen\) \{\s*about = task\.id;/.test(ADAPTER) && /askBox\?\.open\(task, chosen\)/.test(CONSOLE) && /await loadTask\(id, true\);/.test(CONSOLE),
    'console: each stage\'s state, one action away: a report the person opens is the focus task, its thread holds Stages');
  ok(/pocketAsk\.open\(t,workerRunning===false\)/.test(RUI), 'Pocket: the same, by openTask');
  // Pocket's poll reads the focus task's session first (an offered hand-off surfaces on the line); #researchLive leaves
  // the focus task to the thread (no double announcement). Both are also caught by the browser tests (hand-off, thread)
  const reads = [];
  let now = 350;
  const pocket = {
    tasks: ['a', 'b', 'c', 'd'].map(id => ptask({id})), active: stubs.isActive,
    pocketAsk: {focused: () => 'd'}, generation: 1, foreground: {id: 'd', lastGroup: 0},
    performance: {now: () => now}, shown: null, current: null, schedule() {}, update() {},
    loadSession: id => reads.push('session ' + id),
    call: async (method, {id}) => { reads.push(method + ' ' + id); return ptask({id}); },
    fail: error => { throw error; }
  };
  const poll = new Function(...Object.keys(pocket), fn('poll', RUI) + '\nreturn poll;')(...Object.values(pocket));
  await poll(true);
  eq(reads.splice(0), ['research_get d'], 'fast polls only refresh the focused task between group reads');
  const group = ['session d', 'research_get d', 'research_get a', 'research_get b'];
  now = 3000;
  await poll(true);
  eq(reads.splice(0), group, 'even during fast polling the focus session comes first every three seconds');
  now += 350;
  await poll(true);
  eq(reads.splice(0), ['research_get d'], 'the group read restarts the session interval');
  await poll();
  eq(reads.splice(0), group, 'ordinary polls always check the focus session first and read at most three tasks');
  const spoken = new Function(fn('spoken', RUI) + '\nreturn spoken;')();
  const quote = {type: 'quote', text: 'A dated statement.', citations: [1]};
  eq(spoken({answer: [quote]}), {
    parts: ['A dated statement. Source 1.'], message: 'Reading the quoted answer aloud with an on-device voice.'
  }, 'the quote disclosure describes exactly what is spoken');
  const templateReport = {answer: [{...quote, type: 'template', state: 'supported'}]};
  eq(spoken(templateReport).message, 'Reading the cited answer aloud with an on-device voice.', 'a template is not a quotation');
  eq(spoken({...templateReport, freshness: {class: 'release', satisfied: false}}), {
    parts: ["I couldn't verify a current answer. The sources I found may be out of date."],
    message: 'Reading a freshness warning aloud with an on-device voice.'
  }, 'stale release answers speak only the warning');
  ok(/\(TERMINAL\.includes\(t\.status\) \|\| t\.id === web\.taskId\) && t\.id !== askBox\?\.focused\(\)\) \{/.test(CONSOLE),
    '#researchLive: endings and the open report\'s changes, as before S1, but never the focus task (the thread or the entity says it)');
}

// ---- the line's two sentences and what is said --------------------------------------------------------------------
{
  const vm = A.fromTask(task({ status: 'reading', stages_done: ['discovering'] }));
  eq([vm.thread.quiet, vm.thread.named], ['', 'Reading · “Is numpy 2.5.5 recommended?”'],
    'a running stage: nothing to add where the entity shows it; the word and the question where it does not');
  eq(vm.say, 'Reading · step 2 of 4', 'said once per change: the stage and its step');
  // Pocket's line says the stage word whoever the entity shows (answer 4: "one stage line on Pocket"; fix round, M2)
  const pv = A.fromTask(ptask({ status: 'reading', stage: 'reading' }), P);
  eq([pv.thread.quiet, pv.thread.named], [A.TEXT.pocket.task.reading, `${A.TEXT.pocket.task.reading} · “Is numpy 2.5.5 recommended?”`],
    'Pocket: the stage word on the line in both sentences');
  eq(vm.line, 'Reading', 'the model\'s line stays today\'s');
  const done = A.fromTask(task({ status: 'completed' }));
  eq([done.thread.quiet, done.say, done.thread.actions.map((a) => a.action)], ['Completed', done.line, []], 'an ending: said as its line, no Dismiss (M4)');
}

console.log(`thread check ok (${checks} checks): every state, the table of homes, the line's two sentences`);
