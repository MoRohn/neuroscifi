// The conversation bubble (src/neuroscifi/presence/web/bubble.mjs, its drawing in ask.mjs and answer-frame.mjs
// drawDisclosures; .omc/handoffs/morphogenesis/transcript-plan.md package A with the lead's decisions of 2026-12-15).
// argv[2]: the fixtures (tests/presence/test_bubble.py: one report per form, the console's task and Pocket's shape).
// 1. the pure view model: the person's words, the spoken reply, a typed turn, an answer, earlier turns, malformed input
// 2. drawDisclosures: the fold's part of an answer on both surfaces
// 3. ask.mjs in a small fake page: the bubble drawn, folded for each new turn, the icon button, never-folded words,
//    nothing announced but a typed reply, once
import assert from 'node:assert/strict';
import fs from 'node:fs';

const B = await import('../../src/neuroscifi/presence/web/bubble.mjs');
const M = await import('../../src/neuroscifi/presence/web/answer-model.mjs');
const F = await import('../../src/neuroscifi/presence/web/answer-frame.mjs');
const C = await import('../../src/neuroscifi/presence/web/ask.mjs');

let checks = 0;
const eq = (a, b, m) => { checks += 1; assert.deepEqual(a, b, m); };
const ok = (v, m) => { checks += 1; assert.ok(v, m); };
const rows = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const facts = (name, source = 'console') => (source === 'console' ? M.factsFromConsole(rows[name].console) : M.factsFromPocket(rows[name].pocket));
const idOf = (name) => rows[name].console.id;

// ---- 1. the view model -------------------------------------------------------------------------------------------
{
  let s = B.start();
  ok(Object.isFrozen(s) && B.view(s).turn === null && !B.view(s).foldable, 'at first: no turn, nothing to unfold');
  s = B.heard(s, { utterance: 'u1', text: 'how long is', final: false });
  eq(B.view(s).turn.you, { text: 'how long is', provisional: true }, 'provisional words: muted');
  s = B.heard(s, { utterance: 'u1', text: 'how long is the Varnel', final: false });
  eq(B.view(s).turn.you, { text: 'how long is the Varnel', provisional: true }, 'replaced while provisional, never added to');
  s = B.heard(s, { utterance: 'u1', text: 'How long is the Varnel River?', final: true });
  eq(B.view(s).turn.you, { text: 'How long is the Varnel River?', provisional: false }, 'final: the ink');
  const before = s;
  s = B.heard(s, { utterance: 'u1', text: 'late', final: false });
  ok(s === before, 'a late word of a finished utterance changes nothing');
  s = B.spoken(s, { turn: 'v1', n: 1, text: 'It flows west.' });
  s = B.spoken(s, { turn: 'v1', n: 0, text: 'The Varnel River is 412 km long.' });
  eq(B.view(s).turn.reply, { text: 'The Varnel River is 412 km long. It flows west.', tone: 'normal', voice: true, rule: null },
    'the reply is exactly what is spoken, sentence by sentence, in order');
  const unbound = B.answer(s, { taskId: idOf('severe'), facts: facts('severe') });
  eq([B.view(unbound).turn.reply.text, B.view(unbound).turn.severe, B.view(unbound).turn.response], ['The Varnel River is 412 km long. It flows west.', [], null],
    'an answer never reaches a voice turn that has not learnt its task');
  s = B.bind(s, { utterance: 'u1', taskId: idOf('severe') });
  eq(B.view(s).turn.taskId, idOf('severe'), 'bind: the voice turn learns its task');
  s = B.answer(s, { taskId: idOf('severe'), facts: facts('severe') });
  const r = M.compose(facts('severe'));
  eq(B.view(s).turn.reply.text, 'The Varnel River is 412 km long. It flows west.', 'a voice turn keeps the spoken words when the answer comes');
  const severe = F.cautionLines(r.cautions.filter((c) => c.neverFolded)).map((l) => l.text);
  eq(severe, ['Sources disagree about part of this answer; credible sources conflict, and neither side clearly outweighs the other.'],
    'the fixture\'s three serious cautions are about one conflict: one sentence that keeps each fact (ADR-151)');
  {
    // a serious caution about something else keeps its own line, after the conflict's
    const task = structuredClone(rows.severe.console);
    task.result.freshness.satisfied = false;
    const other = B.answer(B.accepted(B.sent(B.start(), 'How long is it?'), 'task-9'), { taskId: 'task-9', facts: M.factsFromConsole(task) });
    eq(B.view(other).turn.severe, [...severe, 'The sources may be out of date for this question.'], 'only the conflict is joined');
  }
  eq(B.view(s).turn.severe, severe, 'every serious caution, in its words, never cut');
  ok(B.view(s).foldable && B.view(s).sources, 'an answer has a fold');
  s = B.heard(s, { utterance: 'u2', text: 'and its source', final: false });
  eq([B.view(s).turn.you.text, B.view(s).turn.reply, B.view(s).earlier.length], ['and its source', null, 1], 'a new utterance: a new turn');
  eq(B.view(s).earlier[0], { seq: 1, question: 'How long is the Varnel River?', reply: 'The Varnel River is 412 km long. It flows west.', taskId: idOf('severe'),
    severe, late: false }, 'the turn before is an earlier turn, with its question, reply, task and serious cautions');
  // typed
  let t = B.sent(B.start(), '  How long is the Varnel River?  ');
  eq(B.view(t).turn.you, { text: 'How long is the Varnel River?', provisional: false }, 'a typed Send: the sent words in the ink');
  t = B.answer(t, { taskId: 'other', facts: facts('brief') });
  eq(B.view(t).turn.reply, null, 'an older task\'s answer never takes the place of the newest question');
  t = B.accepted(t, idOf('brief'));
  t = B.answer(t, { taskId: idOf('brief'), facts: facts('brief') });
  eq(B.view(t).turn.reply.text, M.compose(facts('brief')).lead, 'a typed turn: the answer\'s lead');
  eq(B.view(t).turn.reply.voice, false, 'not spoken');
  // the document form: one fixed sentence saying the rule's reason
  for (const source of ['console', 'pocket']) {
    const d = M.compose(facts('document', source));
    eq(d.form, 'document', 'the document fixture');
    const v = B.view(B.answer(B.start(), { taskId: 'd', facts: facts('document', source) })).turn.reply;
    const key = Object.hasOwn(B.REASONS, d.rule) ? d.rule : 'unknown';
    eq(v.text, B.REASONS[key], `${source}: the document form says its reason (${d.rule})`);
  }
  for (const [rule, tone] of [['weak-evidence', 'warn'], ['not-answered', 'warn'], ['table-report', 'normal']]) {
    eq(B.replyOf({ spoken: [], response: { form: 'document', rule, lead: '' } }), { text: B.REASONS[rule], tone, voice: false, rule }, `${rule}: its sentence`);
  }
  eq(B.replyOf({ spoken: [], response: { form: 'document', rule: 'verdict-unknown', lead: '' } }).text, B.REASONS.unknown, 'an unknown field: cannot tell');
  ok(Object.values(B.REASONS).every((x) => typeof x === 'string' && /^[A-Z].*\.$/.test(x) && x.length < 90), 'each reason is one short plain sentence');
  // at most EARLIER_MAX earlier turns, newest first, in memory only
  let e = B.start();
  for (let i = 0; i < 13; i += 1) e = B.sent(e, `question ${i}`);
  eq(B.view(e).earlier.map((x) => x.question), Array.from({ length: 10 }, (_, i) => `question ${11 - i}`), 'ten earlier turns at most, newest first');
  // a typed Send that was not sent is taken back
  const w0 = B.sent(B.start(), 'kept');
  eq(B.view(B.withdraw(B.sent(w0, 'not sent'), w0)).turn.you.text, 'kept', 'an unsent question is taken back');
  // malformed input: nothing changes, never a throw
  const z = B.start();
  for (const bad of [null, undefined, 1, 'x', [], {}, { text: 5 }, { utterance: {}, text: '' }]) {
    ok(B.heard(z, bad ?? {}) === z || bad === null || bad === undefined, 'heard: malformed changes nothing');
    ok(B.spoken(z, bad ?? {}) === z, 'spoken: malformed changes nothing');
    ok(B.answer(z, bad ?? {}) === z, 'answer: no facts changes nothing');
  }
  ok(B.spoken(z, { turn: 'v', n: -1, text: 'x' }) === z && B.spoken(z, { turn: 'v', n: 1.5, text: 'x' }) === z, 'spoken: n is an index');
  eq(B.view(B.answer(z, { taskId: 'x', facts: null })).turn.reply.text, B.REASONS.unknown, 'facts that are not facts: cannot tell');
  eq(B.view(B.answer(z, { taskId: 'x', facts: M.factsFromConsole({ ...rows.brief.console, result: null }) })).turn.reply.text,
    B.REASONS['no-report'], 'a task without a report: said so');
  eq(B.view(B.heard(z, { utterance: 'u', text: 'a‮b\u0000c', final: true })).turn.you.text, 'a b c', 'control and direction characters become spaces');
  eq(B.view(B.answer(B.start(), { taskId: 'b', facts: facts('brief') })), B.view(B.answer(B.start(), { taskId: 'b', facts: facts('brief') })), 'deterministic');
  eq([B.label(false, true), B.label(true, true), B.label(false, false), B.label(true, false)],
    ['Show sources and details', 'Hide sources and details', 'Show details', 'Hide details'], 'the button\'s plain names');
}

// ---- 1b. a withdrawal: empty text with final: true (an utterance cancelled, refused or dropped by the voice package) --
{
  const W = (s, utterance, extra = {}) => B.heard(s, { utterance, text: '', final: true, settled: true, ...extra });
  // nothing before: the turn goes, the bubble shows nothing
  let s = B.heard(B.start(), { utterance: 'u1', text: 'how long', final: false, settled: false });
  s = W(s, 'u1');
  eq([B.view(s).turn, B.view(s).earlier, B.view(s).foldable], [null, [], false], 'withdrawn before anything else: the bubble is empty again');
  ok(!JSON.stringify(B.view(s)).includes('how long'), 'the provisional words are nowhere, not in the earlier turns either');
  const late = B.heard(s, { utterance: 'u1', text: 'how long is it', final: false });
  ok(late === s, 'a late provisional event of a withdrawn utterance is ignored');
  ok(B.heard(s, { utterance: 'u1', text: 'how long is it?', final: true }) === s, 'and a late final one too');
  // a turn before: shown again, whole (its answer and fold included), and no copy of it among the earlier turns
  let p = B.sent(B.start(), 'What is the Varnel?');
  p = B.accepted(p, idOf('severe'));
  p = B.answer(p, { taskId: idOf('severe'), facts: facts('severe') });
  const shownBefore = B.view(p);
  let q = B.heard(p, { utterance: 'u2', text: 'and where', final: false });
  eq(B.view(q).earlier.length, 1, 'a new utterance moved the answered turn to the earlier ones');
  q = W(q, 'u2');
  eq(B.view(q), shownBefore, 'withdrawn: the bubble shows again exactly what it showed before');
  // empty text with final: false changes nothing
  const r = B.heard(p, { utterance: 'u3', text: 'where', final: false });
  ok(B.heard(r, { utterance: 'u3', text: '', final: false }) === r, 'empty and provisional: nothing changes');
  ok(B.heard(r, { utterance: 'u3', text: '   ', final: false }) === r, 'blank and provisional: nothing changes');
  // never words that were already final
  const f = B.heard(B.start(), { utterance: 'u4', text: 'How long is it?', final: true });
  const f2 = W(f, 'u4');
  eq(B.view(f2).turn.you, { text: 'How long is it?', provisional: false }, 'final words are never withdrawn');
  // never another utterance's words
  const o = B.heard(B.start(), { utterance: 'u5', text: 'where does it', final: false });
  const o2 = W(o, 'u6');
  eq(B.view(o2), B.view(o), 'withdrawing another utterance leaves these words as they are');
  ok(B.heard(o2, { utterance: 'u6', text: 'late', final: false }) === o2, 'that other utterance\'s late words are ignored too');
  // never the words of a typed Send
  const ty = B.sent(B.start(), 'typed question');
  eq(B.view(W(ty, 'u7')), B.view(ty), 'a typed turn is never touched');
  ok(B.view(W(ty, null)) === B.view(ty) || W(ty, null) === ty, 'a withdrawal without an utterance changes nothing');
  ok(W(ty, null) === ty, 'a withdrawal without an utterance: the same state');
  // a turn holding a spoken reply keeps it: only the provisional words go
  let v = B.heard(B.start(), { utterance: 'u8', text: 'tell me', final: false });
  v = B.spoken(v, { turn: 'v8', n: 0, text: 'Here is what I found.' });
  v = W(v, 'u8');
  eq([B.view(v).turn.you, B.view(v).turn.reply.text], [null, 'Here is what I found.'], 'a turn holding a reply keeps it; the words go');
  // `settled` is accepted and read for nothing
  eq(B.view(B.heard(B.start(), { utterance: 'u9', text: 'x', final: false, settled: true })).turn.you, { text: 'x', provisional: true }, 'settled changes nothing');
}

// ---- 1c. an answer reaches only the turn of its task (pre-merge review, item 1): two tasks interleaved, in every order
// of typed and spoken questions, of their answers, and of a voice turn learning its task (bind) before or after them --
{
  const sev = (name) => F.cautionLines(M.compose(facts(name)).cautions.filter((c) => c.neverFolded)).map((l) => l.text);
  const replyText = (name) => B.replyOf({ spoken: [], response: M.compose(facts(name)) }).text;
  let cases = 0;
  for (const [a, b] of [['severe', 'brief'], ['brief', 'severe']]) {
    // two tasks of their own ids (the fixtures share one)
    const A = { name: a, id: 'task-a', q: 'Question A?', u: 'uA' }, Bq = { name: b, id: 'task-b', q: 'Question B?', u: 'uB' };
    for (const kinds of [['typed', 'typed'], ['typed', 'spoken'], ['spoken', 'typed'], ['spoken', 'spoken']]) {
      for (const firstAnswer of ['A', 'B']) {
        for (const bindLate of [false, true]) {
          if (bindLate && !kinds.includes('spoken')) continue;
          let s = B.start();
          const ask = (x, kind) => {
            if (kind === 'typed') { s = B.sent(s, x.q); s = B.accepted(s, x.id); }
            else { s = B.heard(s, { utterance: x.u, text: x.q, final: true }); if (!bindLate) s = B.bind(s, { utterance: x.u, taskId: x.id }); }
          };
          ask(A, kinds[0]);
          ask(Bq, kinds[1]);
          for (const x of firstAnswer === 'A' ? [A, Bq] : [Bq, A]) {
            s = B.answer(s, { taskId: x.id, facts: facts(x.name) });
            const v = B.view(s);
            ok(!(v.turn.response && v.turn.taskId !== Bq.id), `${kinds}/${firstAnswer}/${bindLate}: the newest question never shows another task's answer`);
            ok(v.turn.you.text === Bq.q, `${kinds}/${firstAnswer}/${bindLate}: the newest question stays in its place`);
          }
          if (bindLate) for (const [x, kind] of [[A, kinds[0]], [Bq, kinds[1]]]) if (kind === 'spoken') s = B.bind(s, { utterance: x.u, taskId: x.id });
          const v = B.view(s);
          const tag = `${a} then ${b}, ${kinds.join(' then ')}, ${firstAnswer} answered first${bindLate ? ', bound late' : ''}`;
          eq([v.turn.you.text, v.turn.taskId, v.turn.reply && v.turn.reply.text, v.turn.severe], [Bq.q, Bq.id, replyText(Bq.name), sev(Bq.name)],
            `${tag}: B's words with B's reply and B's serious cautions only`);
          eq(v.earlier.map((e) => [e.question, e.taskId, e.reply, e.severe, e.late]), [[A.q, A.id, replyText(A.name), sev(A.name), true]],
            `${tag}: A's answer with A's words, its serious cautions kept, nothing else among the earlier turns`);
          // Day 1 package 6 (DAY1-L08): A's answer itself is shown unfolded too, before its serious cautions (before: the cautions only)
          const lateA = [...(replyText(A.name) ? [replyText(A.name)] : []), ...sev(A.name)];
          eq(v.late, lateA.length ? [{ taskId: A.id, question: A.q, severe: lateA }] : [], `${tag}: A's answer and serious cautions shown unfolded`);
          cases += 1;
        }
      }
    }
  }
  eq(cases, 28, 'every order played (2 pairs × (typed-typed × 2 + three kinds with spoken × 2 × bound early or late))');
  // a voice turn that already holds its task's answer: an answer of another task does not replace it
  let s = B.heard(B.start(), { utterance: 'u', text: 'Q?', final: true });
  s = B.bind(s, { utterance: 'u', taskId: 'task-1' });
  s = B.answer(s, { taskId: 'task-1', facts: facts('brief') });
  s = B.answer(s, { taskId: 'task-2', facts: facts('severe') });
  eq([B.view(s).turn.taskId, B.view(s).turn.you, B.view(s).turn.reply.text], ['task-2', null, replyText('severe')], 'another task\'s answer with nothing waiting: a turn of its own');
  eq(B.view(s).earlier.map((e) => [e.question, e.taskId, e.reply]), [['Q?', 'task-1', replyText('brief')]], 'the answered voice turn is kept with its own answer');
  // the person goes on talking before the reply's first sentence starts: the reply, its task, its answer and its
  // serious cautions stay with the words they answer, never under the newer ones
  {
    let w = B.heard(B.start(), { utterance: 'u1', text: 'What is X?', final: true });
    w = B.heard(w, { utterance: 'u2', text: 'and also', final: false });
    w = B.spoken(w, { turn: 'v1', n: 0, text: 'X is a thing.', task: 'A', utterance: 'u1' });
    w = B.spoken(w, { turn: 'v1', n: 1, text: 'It is old.', task: 'A', utterance: 'u1' });
    w = B.answer(w, { taskId: 'A', facts: facts('severe') });
    eq([B.view(w).turn.you, B.view(w).turn.reply, B.view(w).turn.taskId, B.view(w).turn.severe],
      [{ text: 'and also', provisional: true }, null, null, []], 'the newer words get nothing of the older reply');
    const kept = [['What is X?', 'X is a thing. It is old.', 'A', sev('severe')]];
    eq(B.view(w).earlier.map((e) => [e.question, e.reply, e.taskId, e.severe]), kept, 'the older words keep their reply and cautions');
    const gone = B.heard(w, { utterance: 'u2', text: '', final: true });        // it was only noise
    eq([B.view(gone).turn.you.text, B.view(gone).turn.reply.text, B.view(gone).turn.taskId, B.view(gone).turn.severe],
      ['What is X?', 'X is a thing. It is old.', 'A', sev('severe')], 'the newer words withdrawn: the turn is back with what arrived meanwhile');
    w = B.heard(w, { utterance: 'u2', text: 'And also Y?', final: true });
    w = B.spoken(w, { turn: 'v2', n: 0, text: 'Y too.', utterance: 'u2' });
    eq([B.view(w).turn.you.text, B.view(w).turn.reply.text], ['And also Y?', 'Y too.'], 'the newer words get their own reply');
    eq(B.view(w).earlier.map((e) => [e.question, e.reply, e.taskId, e.severe]), kept, 'and the older ones keep theirs');
    // a finished research told later answers no words (utterance: null)
    let r = B.heard(B.start(), { utterance: 'u1', text: 'Research X', final: true });
    r = B.spoken(r, { turn: 'v1', n: 0, text: 'Researching.', task: 'A', utterance: 'u1' });
    r = B.heard(r, { utterance: 'u2', text: 'What time is it?', final: true });
    r = B.spoken(r, { turn: 'v2', n: 0, text: 'X is 42.', task: 'A', utterance: null });
    r = B.answer(r, { taskId: 'A', facts: facts('severe') });
    ok(B.view(r).turn.you === null && B.view(r).turn.reply.text === 'X is 42.', 'a result told later: a turn of its own');
    eq(B.view(r).earlier.map((e) => [e.question, e.reply, e.severe]), [['What time is it?', '', []], ['Research X', 'Researching.', []]],
      'nothing of it under the newer question');
    r = B.spoken(r, { turn: 'v3', n: 0, text: 'It is noon.', task: null, utterance: 'u2' });
    eq([B.view(r).turn.you.text, B.view(r).turn.reply.text, B.view(r).turn.severe], ['What time is it?', 'It is noon.', []], 'the question that waited comes back with its own reply');
    eq(B.view(r).earlier.map((e) => e.question), ['', 'Research X'], 'once, not twice');
    let q = B.heard(B.start(), { utterance: 'u2', text: 'and Y', final: false });
    q = B.spoken(q, { turn: 'v2', n: 0, text: 'Your research on Z finished.', task: 'Z', utterance: null });
    q = B.heard(q, { utterance: 'u2', text: 'and Y please', final: false });
    eq([B.view(q).turn.you.text, B.view(q).turn.reply], ['and Y please', null], 'told while the person talks: their words never get it');
    eq(B.view(q).earlier.map((e) => [e.question, e.reply]), [['', 'Your research on Z finished.']], 'it is kept on its own');
    const card = B.answer(B.start(), { taskId: 'B', facts: facts('brief') });
    eq(B.view(B.spoken(card, { turn: 'v5', n: 0, text: 'A is done.', task: 'A', utterance: null })).turn.taskId, 'A', 'never joined to another task\'s answer');
    const after = B.heard(B.answer(B.start(), { taskId: 'A', facts: facts('severe') }), { utterance: 'u2', text: 'What time is it?', final: false });
    eq([B.view(after).turn.you.text, B.view(after).turn.reply, B.view(after).turn.severe], ['What time is it?', null, []], 'an answer that came first: newer words never join it');
    eq(B.view(after).earlier.map((e) => [e.question, e.severe]), [['', sev('severe')]], 'it is kept with its cautions');
    let p = B.heard(B.start(), { utterance: 'u3', text: 'so', final: false });
    p = B.spoken(p, { turn: 'v3', n: 0, text: 'Done.' });
    eq([B.view(p).turn.you, B.view(p).turn.reply.text], [null, 'Done.'], 'a reply to nobody known: never under words still being said');
  }
  // a spoken turn binds by its voice turn too
  let v = B.spoken(B.start(), { turn: 'v9', n: 0, text: 'Here is what I found.' });
  v = B.bind(v, { turn: 'v9', taskId: 'tv' });
  v = B.answer(v, { taskId: 'tv', facts: facts('severe') });
  eq([B.view(v).turn.reply.text, B.view(v).turn.severe], ['Here is what I found.', sev('severe')], 'bind by the voice turn: its answer reaches the spoken reply');
  ok(B.bind(v, { utterance: 'x', taskId: 'other' }) === v && B.bind(v, { taskId: 'tv' }) === v && B.bind(v, null) === v, 'bind: malformed or unknown changes nothing');
  ok(B.bind(v, { turn: 'v9', taskId: 'again' }) === v, 'bind: a turn learns its task once');
  // an answer that arrives before its typed turn is accepted: taken back by accepted()
  let w = B.sent(B.start(), 'Typed?');
  w = B.answer(w, { taskId: 'tt', facts: facts('brief') });
  eq(B.view(w).turn.reply, null, 'not yet accepted: not under the typed words');
  w = B.accepted(w, 'tt');
  eq([B.view(w).turn.reply.text, B.view(w).earlier.length], [replyText('brief'), 0], 'accepted: the answer is its own');
}
// ---- 1d. provisional words never become an earlier question (moveOn) ----------------------------------------------
{
  let s = B.heard(B.start(), { utterance: 'p1', text: 'how lo', final: false });
  s = B.sent(s, 'Typed instead?');
  eq(B.view(s).earlier, [], 'a provisional utterance left behind by a Send: never an earlier question');
  s = B.heard(B.start(), { utterance: 'p1', text: 'half a', final: false });
  s = B.heard(s, { utterance: 'p2', text: 'Another question?', final: true });
  eq(B.view(s).earlier, [], 'nor by another utterance');
  s = B.heard(B.start(), { utterance: 'p1', text: 'half a', final: false });
  s = B.spoken(s, { turn: 'v1', n: 0, text: 'Said anyway.' });
  s = B.sent(s, 'Next?');
  eq(B.view(s).earlier.map((e) => [e.question, e.reply]), [['', 'Said anyway.']], 'a reply is kept, the provisional words are not');
}
// ---- 2. drawDisclosures: the fold's part of an answer ------------------------------------------------------------
class El { constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.on = {}; } }
const h = (tag, attrs = {}, ...kids) => {
  const el = new El(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'text') el.kids.push(String(v)); else if (k.startsWith('on')) el.on[k.slice(2)] = v; else el.attrs[k] = String(v);
  }
  for (const kid of kids.flat(Infinity)) if (kid !== null && kid !== undefined && kid !== false) el.kids.push(kid);
  return el;
};
const all = (el) => [el, ...el.kids.filter((k) => k instanceof El).flatMap(all)];
const text = (el) => el.kids.map((k) => (k instanceof El ? text(k) : k)).join('');
for (const name of Object.keys(rows)) {
  for (const source of ['console', 'pocket']) {
    const r = M.compose(facts(name, source));
    const opened = [];
    const box = { replaceChildren(...n) { this.kids = n; }, kids: null };
    const nodes = F.drawDisclosures(r, box, { h, open: (id) => opened.push(id) });
    const where = `${name} on ${source}`;
    eq(box.kids, nodes, `${where}: drawn into the given container`);
    const els = nodes.flatMap(all);
    const trust = els.filter((e) => e.attrs.class === 'answertrust');
    if (r.form === 'outcome') eq(trust.length, 0, `${where}: an action has no trust line`);
    else eq(text(trust[0]), r.form === 'memory' ? F.WORDS.saved(null) : r.trust.words, `${where}: the trust line`);
    const mild = els.filter((e) => e.attrs['data-answer-caution']).map((e) => e.attrs['data-answer-caution']);
    ok(mild.every((id) => !r.cautions.find((c) => c.id === id).neverFolded), `${where}: no serious caution in the fold`);
    const buttons = els.filter((e) => e.tag === 'button');
    eq(buttons.map((b) => b.attrs['data-disclosure']), r.disclosures.map((d) => d.id), `${where}: every disclosure, in order`);
    ok(buttons.map((b) => b.attrs['data-disclosure']).includes('full') && buttons.map((b) => b.attrs['data-disclosure']).includes('sources'), `${where}: sources and the full report`);
    buttons.forEach((b) => b.on.click());
    eq(opened, r.disclosures.map((d) => d.id), `${where}: each opens its part through the page`);
    eq(F.drawDisclosures(r, null, { h }).filter((n) => n.attrs.class === 'answerdisclosures').length, 0, `${where}: without open, no disclosure`);
  }
}
eq(F.drawDisclosures({ form: 'brief' }, null, { h }), [], 'a response that fails validation draws nothing');
eq(F.drawDisclosures(null, null, { h }), [], 'nothing draws nothing');

// ---- 3. ask.mjs: the bubble drawn --------------------------------------------------------------------------------
class Node {
  constructor(tag, doc) { this.tagName = tag.toUpperCase(); this.ownerDocument = doc; this.childNodes = []; this.parentNode = null; this.attributes = new Map(); this.listeners = new Map(); this.value = ''; }
  get hidden() { return this.attributes.has('hidden'); }
  set hidden(v) { if (v) this.attributes.set('hidden', ''); else this.attributes.delete('hidden'); }
  get disabled() { return this.attributes.has('disabled'); }
  set disabled(v) { if (v) this.attributes.set('disabled', ''); else this.attributes.delete('disabled'); }
  setAttribute(k, v) { assert.ok(!/^on|^style$/i.test(k), `no ${k} attribute`); this.attributes.set(k, String(v)); }
  getAttribute(k) { return this.attributes.has(k) ? this.attributes.get(k) : null; }
  removeAttribute(k) { this.attributes.delete(k); }
  #adopt(k) { const n = typeof k === 'string' ? { text: k, parentNode: null } : k; if (n.parentNode) n.parentNode.childNodes = n.parentNode.childNodes.filter((c) => c !== n); n.parentNode = this; return n; }
  append(...kids) { for (const k of kids) this.childNodes.push(this.#adopt(k)); }
  before(...kids) { const p = this.parentNode; const at = p.childNodes.indexOf(this); const ns = kids.map((k) => this.#adopt.call(p, k)); p.childNodes.splice(p.childNodes.indexOf(this), 0, ...ns); void at; }
  replaceChildren(...kids) { for (const c of this.childNodes) c.parentNode = null; this.childNodes = []; this.append(...kids); }
  remove() { if (this.parentNode) { this.parentNode.childNodes = this.parentNode.childNodes.filter((c) => c !== this); this.parentNode = null; } }
  contains(n) { for (let x = n; x; x = x.parentNode) if (x === this) return true; return false; }
  addEventListener(type, fn) { if (!this.listeners.has(type)) this.listeners.set(type, []); this.listeners.get(type).push(fn); }
  removeEventListener(type, fn) { this.listeners.set(type, (this.listeners.get(type) ?? []).filter((f) => f !== fn)); }
  dispatch(type, props = {}) { const ev = { type, target: this, currentTarget: this, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...props }; for (let n = this; n; n = n.parentNode) for (const fn of [...(n.listeners?.get(type) ?? [])]) fn(ev); return ev; }
  focus() { this.ownerDocument.activeElement = this; }
  set textContent(t) { this.replaceChildren(String(t)); }
  get textContent() { return this.childNodes.map((c) => (c.text !== undefined ? c.text : c.textContent)).join(''); }
}
let now = 1_000_000;
Date.now = () => now;
const timers = new Map();
let next = 0;
const win = { setTimeout: (fn, ms) => { next += 1; timers.set(next, { fn, at: now + ms }); return next; }, clearTimeout: (id) => timers.delete(id) };
const advance = (ms) => { now += ms; for (const [id, t] of [...timers]) if (t.at <= now) { timers.delete(id); t.fn(); } };
const doc = { activeElement: null, defaultView: win };
doc.createElement = (t) => new Node(t, doc);
doc.createElementNS = (_, t) => new Node(t, doc);
doc.body = new Node('body', doc);
const nodes = (n) => [n, ...(n.childNodes ?? []).filter((c) => c.tagName).flatMap(nodes)];
doc.getElementById = (id) => nodes(doc.body).find((x) => x.getAttribute('id') === id) ?? null;
const shown = (n) => { for (let x = n; x && x.tagName; x = x.parentNode) if (x.hidden) return false; return true; };
const cls = (root, c) => nodes(root).filter((n) => (n.getAttribute('class') ?? '').split(' ').includes(c));
const tick = () => new Promise((r) => setImmediate(r));
{
  const root = new Node('div', doc);
  doc.body.append(root);
  const reports = [];
  let outcome = { kind: 'task', task: { ...rows.brief.console, status: 'queued', result: null } };
  const ask = C.mountAsk(root, { app: 'console', onSubmit: () => Promise.resolve(outcome), confirm: () => Promise.resolve(false),
    openReport: (id, part) => reports.push([id, part]) });
  const [turn] = cls(root, 'ask-turn'), [you] = cls(root, 'ask-you'), [reply] = cls(root, 'ask-reply'), [kept] = cls(root, 'ask-kept');
  const [toggle] = cls(root, 'ask-toggle'), [details] = cls(root, 'ask-details'), [say] = cls(root, 'ask-say');
  const [foot] = cls(root, 'ask-foot');
  eq([shown(foot), shown(turn), ask.root.getAttribute('data-turn')], [false, false, null], 'at rest: no bubble');
  ask.heard({ utterance: 'u1', text: 'how long is the', final: false });
  eq([shown(turn), you.textContent, you.getAttribute('data-provisional'), shown(reply)], [true, 'how long is the', '', false], 'provisional words, marked');
  ok(ask.root.getAttribute('data-turn') !== null, 'the form says the bubble holds a turn (line.mjs hides the line under the entity)');
  ask.heard({ utterance: 'u1', text: 'How long is the Varnel River?', final: true });
  eq([you.textContent, you.getAttribute('data-provisional')], ['How long is the Varnel River?', null], 'final: in the ink');
  ask.spoken({ turn: 'v1', n: 0, text: 'The Varnel River is 412 km long.' });
  eq([shown(reply), reply.textContent], [true, 'The Varnel River is 412 km long.'], 'the spoken sentence');
  advance(5000);
  eq(say.textContent, '', 'neither the person\'s words nor a spoken reply are announced');
  ask.answer({ taskId: idOf('severe'), facts: facts('severe') });
  eq([reply.textContent, kept.childNodes.map((li) => li.textContent)],
    ['The Varnel River is 412 km long.', F.cautionLines(M.compose(facts('severe')).cautions.filter((c) => c.neverFolded)).map((l) => l.text).map((w) => B.WORDS.late('', w))],
    'an answer never reaches a voice turn that has not learnt its task: its serious cautions wait unfolded, about an earlier question');
  ask.bind({ utterance: 'u1', taskId: idOf('severe') });
  const r = M.compose(facts('severe'));
  eq(kept.childNodes.map((li) => li.textContent), F.cautionLines(r.cautions.filter((c) => c.neverFolded)).map((l) => l.text), 'the serious cautions in words, outside the fold');
  eq([shown(toggle), toggle.getAttribute('aria-expanded'), toggle.getAttribute('aria-controls'), toggle.getAttribute('aria-label'), shown(details)],
    [true, 'false', details.getAttribute('id'), 'Show sources and details · 3 sources', false], 'one icon button, folded, controlling the fold');
  ok(!nodes(details).includes(kept) && !details.contains(kept), 'never-folded words are not in the fold');
  toggle.dispatch('click');
  eq([toggle.getAttribute('aria-expanded'), toggle.getAttribute('aria-label'), shown(details)], ['true', 'Hide sources and details · 3 sources', true], 'unfolded in place');
  const trust = cls(details, 'answertrust');
  eq(trust.map((n) => n.textContent), [r.trust.words], 'the trust line in the fold');
  const full = cls(details, 'answerdisclosure').find((b) => b.getAttribute('data-disclosure') === 'full');
  full.dispatch('click');
  eq(reports, [[idOf('severe'), 'full']], 'Full report asks the page to open it');
  eq(toggle.getAttribute('aria-expanded'), 'false', 'and closes the fold');
  toggle.dispatch('click');
  ask.answer({ taskId: idOf('severe'), facts: facts('severe') });
  eq(toggle.getAttribute('aria-expanded'), 'true', 'a redraw within the turn keeps the fold open');
  ask.heard({ utterance: 'u2', text: 'and', final: false });
  eq([toggle.getAttribute('aria-expanded'), shown(details), you.textContent, reply.textContent, kept.childNodes.length],
    ['false', false, 'and', '', 0], 'a new turn: folded, its own words only');
  eq(toggle.getAttribute('aria-label'), 'Show details', 'no answer yet: "Show details" (the earlier turns)');
  const earlier = cls(details, 'ask-earlier-item');
  eq(earlier.map((li) => cls(li, 'ask-earlier-q')[0]?.textContent), ['How long is the Varnel River?'], 'the earlier turn in the fold');
  cls(earlier[0], 'ask-earlier-open')[0].dispatch('click');
  eq(reports.at(-1), [idOf('severe'), 'full'], 'an earlier turn opens its report');
  // a typed Send: the sent words, the task id, the reply announced once
  ask.field.value = 'Why is the Varnel River long?';
  ask.sendForm.dispatch('submit', { preventDefault() {} });
  eq([you.textContent, you.getAttribute('data-provisional')], ['Why is the Varnel River long?', null], 'a typed Send: its words in the ink at once');
  await tick(); await tick();
  advance(5000);
  ask.answer({ taskId: rows.brief.console.id, facts: facts('brief') });
  eq(reply.textContent, M.compose(facts('brief')).lead, 'the lead of the typed turn\'s answer');
  advance(5000);
  eq(say.textContent, M.compose(facts('brief')).lead, 'a typed reply is announced, whole');
  say.textContent = '';
  ask.answer({ taskId: rows.brief.console.id, facts: facts('brief') });
  advance(5000);
  eq(say.textContent, '', 'and only once');
  // a Send that could not be sent takes its turn back
  outcome = { kind: 'error', status: 500, message: 'Broken' };
  ask.field.value = 'not sent';
  ask.sendForm.dispatch('submit', { preventDefault() {} });
  await tick(); await tick();
  eq(you.textContent, 'Why is the Varnel River long?', 'an unsent question leaves the bubble as it was');
  // a withdrawn utterance: drawn back to what was shown before, its words never shown in the ink
  const turnBefore = ask.root.getAttribute('data-turn');
  ask.heard({ utterance: 'w1', text: 'never mind', final: false, settled: false });
  eq([you.textContent, you.getAttribute('data-provisional')], ['never mind', ''], 'provisional words drawn');
  ask.heard({ utterance: 'w1', text: '', final: true, settled: true });
  eq([you.textContent, you.getAttribute('data-provisional'), ask.root.getAttribute('data-turn'), reply.textContent],
    ['Why is the Varnel River long?', null, turnBefore, M.compose(facts('brief')).lead], 'withdrawn: the bubble shows the turn before again');
  ask.heard({ utterance: 'w1', text: 'never mind me', final: false });
  eq(you.textContent, 'Why is the Varnel River long?', 'a late word of it is not drawn');
  ask.dispose();
}
// ---- 3b. minimal (the coordinator's rules of 2026-12-15): everything said once, no Open beside an answer, the icon at
// the end of the reply's first line, "Full report" the fold's last item, a normal finish's line only in the fold --------
{
  const S = await import('../../src/neuroscifi/presence/web/ask-state.mjs');
  const root = new Node('div', doc);
  doc.body.append(root);
  const reports = [];
  const task = rows.brief.console;
  const ask = C.mountAsk(root, { app: 'console', onSubmit: () => Promise.resolve({ kind: 'task', task: { ...task, status: 'queued', result: null } }),
    confirm: () => Promise.resolve(false), openReport: (id, part) => reports.push([id, part]) });
  const [you] = cls(root, 'ask-you'), [reply] = cls(root, 'ask-reply'), [row] = cls(root, 'ask-reply-row'), [toggle] = cls(root, 'ask-toggle');
  const [status] = cls(root, 'ask-status'), [details] = cls(root, 'ask-details');
  const actionsOf = () => cls(root, 'ask-action').filter(shown).map((b) => [b.getAttribute('data-action'), b.textContent]);
  const words = (n) => nodes(n).filter(shown).flatMap((x) => x.childNodes.filter((c) => c.text !== undefined).map((c) => c.text)).join(' ');
  ask.field.value = task.objective;
  ask.sendForm.dispatch('submit', { preventDefault() {} });
  await tick(); await tick();
  // while work runs: one quiet row, with Cancel; no Open; the question not quoted again
  ask.render(S.fromTask({ ...task, status: 'reading', stages_done: ['discovering'], result: null }, { app: 'console' }));
  eq(actionsOf(), [['cancel', 'Cancel']], 'while work runs: Cancel only, no Open');
  ok(!status.textContent.includes(task.objective), 'the line does not quote the question the bubble shows');
  eq(nodes(root).filter((x) => shown(x) && x.childNodes.some((c) => c.text === task.objective)).length, 1, 'the question is said once');
  // a normal finish with its answer: the person's words, the reply with the icon, nothing else
  ask.render(S.fromTask(task, { app: 'console' }));
  ask.answer({ taskId: task.id, facts: facts('brief') });
  eq(actionsOf(), [], 'no Open beside an answer');
  eq([status.textContent, status.getAttribute('data-held'), shown(status)], ['Completed', '', false],
    'its line kept for the page and the screen reader, not drawn on the bubble');
  eq([toggle.parentNode, row.childNodes.at(-1)], [row, toggle], 'the icon at the end of the reply\'s row');
  eq(words(cls(root, 'ask-foot-in')[0]), `${task.objective} ${M.compose(facts('brief')).lead}`, 'folded: the person\'s words and the reply, nothing else');
  toggle.dispatch('click');
  const [said] = cls(details, 'ask-details-said');
  eq([said.textContent, said.getAttribute('data-held')], ['Completed', ''], 'the state is in the fold');
  ok(!words(details).includes(task.objective), 'the fold never repeats the person\'s words');
  const items = details.childNodes.filter((c) => c.tagName && shown(c));
  eq(items.at(-1).getAttribute('class'), 'ask-fold-full', '"Full report" is the fold\'s last item');
  eq(cls(details, 'answerdisclosure').filter((b) => b.getAttribute('data-disclosure') === 'full').length, 1, 'once');
  cls(items.at(-1), 'answerdisclosure')[0].dispatch('click');
  eq(reports, [[task.id, 'full']], 'it opens the report through the page');
  // not a normal finish: said in words, without the quoted question
  ask.render(S.fromTask({ ...task, status: 'partial' }, { app: 'console' }));
  eq([shown(status), status.getAttribute('data-held'), status.textContent.includes(task.objective)], [true, null, false], 'a partial ending stays visible, unquoted');
  // a proposal: one button saying where it leads
  ask.render(S.fromTask({ ...task, status: 'queued', proposed: true, result: null }, { app: 'console' }));
  eq(actionsOf()[0], ['open', 'Open the proposal'], 'a proposal\'s button says where it leads');
  ask.dispose();
  const r = M.compose(facts('brief'));
  eq(F.drawDisclosures(r, null, { h, open: () => {}, omit: ['full'] }).flatMap(all).filter((e) => e.tag === 'button').map((b) => b.attrs['data-disclosure']),
    r.disclosures.map((d) => d.id).filter((id) => id !== 'full'), 'omit leaves out the disclosures the page draws elsewhere');
}
// ---- 3c. pre-merge review: the focus kept when the icon moves (item 6), the reply announced with its serious cautions
// (item 5), a late answer's cautions unfolded (item 8), resetBubble(), the soft edge set by fit() (item 4) ------------
{
  // a real engine takes the focus from a control that is taken out of the page, even to be put back elsewhere
  const blurOut = (n) => { const a = doc.activeElement; if (a && n.contains && n.contains(a)) doc.activeElement = doc.body; };
  const adopt = Node.prototype.append, swap = Node.prototype.replaceChildren;
  Node.prototype.append = function (...kids) { for (const k of kids) if (k && k.tagName && k.parentNode) blurOut(k); return adopt.apply(this, kids); };
  Node.prototype.replaceChildren = function (...kids) { for (const c of this.childNodes) if (c.tagName) blurOut(c); return swap.apply(this, kids); };
  const root = new Node('div', doc);
  doc.body.append(root);
  const task = rows.brief.console;
  let id = 'task-1';
  const ask = C.mountAsk(root, { app: 'console', onSubmit: () => Promise.resolve({ kind: 'task', task: { ...task, id, status: 'queued', result: null } }),
    confirm: () => Promise.resolve(false), openReport: () => {} });
  const [toggle] = cls(root, 'ask-toggle'), [row] = cls(root, 'ask-reply-row'), [say] = cls(root, 'ask-say'), [kept] = cls(root, 'ask-kept');
  const [turnBox] = cls(root, 'ask-turn'), [details] = cls(root, 'ask-details');
  const S = await import('../../src/neuroscifi/presence/web/ask-state.mjs');
  const sev = (name) => F.cautionLines(M.compose(facts(name)).cautions.filter((c) => c.neverFolded)).map((l) => l.text);
  const replyText = (name) => B.replyOf({ spoken: [], response: M.compose(facts(name)) }).text;
  const sendTyped = async (text, tid) => { id = tid; ask.field.value = text; ask.sendForm.dispatch('submit', { preventDefault() {} }); await tick(); await tick(); };
  await sendTyped('First question?', 'task-1');
  ask.render(S.fromTask({ ...task, id: 'task-1', status: 'reading', stages_done: [], result: null }, { app: 'console' }));
  ok(shown(toggle) && toggle.parentNode !== row, 'while it runs the icon is on the bubble\'s own row');
  toggle.focus();
  advance(5000);
  say.textContent = '';
  ask.answer({ taskId: 'task-1', facts: facts('severe') });
  eq([toggle.parentNode, doc.activeElement], [row, toggle], 'item 6: the answer moves the icon to the reply\'s row and the focus stays on it');
  advance(5000);
  eq(say.textContent, [replyText('severe'), ...sev('severe')].join(' '), 'item 5: the reply announced, followed by its serious cautions');
  say.textContent = '';
  ask.answer({ taskId: 'task-1', facts: facts('severe') });
  advance(5000);
  eq(say.textContent, '', 'item 5: once');
  // a voice turn: its reply is spoken, its serious cautions are still announced
  ask.heard({ utterance: 'v-u', text: 'And by voice?', final: true });
  ask.spoken({ turn: 'v-t', n: 0, text: 'Spoken reply.', task: 'task-v' });
  ask.answer({ taskId: 'task-v', facts: facts('severe') });
  advance(5000);
  eq(say.textContent, sev('severe').join(' '), 'item 5: a voice turn: its serious cautions announced, not its spoken reply');
  eq(kept.childNodes.map((li) => li.textContent), sev('severe'), 'spoken({ task }): the voice turn learnt its task, its cautions under its words');
  // item 8: a late answer to an earlier question keeps its serious cautions, unfolded, said once
  say.textContent = '';
  await sendTyped('Earlier question?', 'task-2');
  await sendTyped('Newest question?', 'task-3');
  ask.answer({ taskId: 'task-2', facts: facts('severe') });
  // Day 1 package 6 (DAY1-L08): the late answer itself first (before: its serious cautions only)
  const late = [replyText('severe'), ...sev('severe')].map((w) => B.WORDS.late('Earlier question?', w));
  eq([shown(kept), kept.childNodes.map((li) => li.textContent), details.contains(kept)], [true, late, false], 'item 8: unfolded, each naming its question');
  advance(5000);
  eq(say.textContent, late.join(' '), 'item 8: announced');
  say.textContent = '';
  ask.answer({ taskId: 'task-3', facts: facts('brief') });
  advance(5000);
  eq(say.textContent, replyText('brief'), 'the newest answer: its reply only; the late cautions are not said again');
  eq(kept.childNodes.map((li) => li.textContent), [...sev('brief'), ...late], 'the late cautions stay shown');
  // resetBubble(): empty, drawn again, the pending announcement ended
  toggle.dispatch('click');
  say.textContent = '';
  ask.answer({ taskId: 'task-3', facts: facts('severe') });
  ask.resetBubble();
  advance(10000);
  eq([shown(turnBox), ask.root.getAttribute('data-turn'), toggle.getAttribute('aria-expanded'), shown(details), cls(details, 'ask-earlier-item').length, say.textContent, kept.childNodes.length],
    [false, null, 'false', false, 0, '', 0], 'resetBubble(): nothing left, nothing said after it');
  ask.answer({ taskId: 'task-9', facts: facts('brief') });
  eq(cls(root, 'ask-reply')[0].textContent, replyText('brief'), 'and the bubble works again after it');
  ask.dispose();
  Node.prototype.append = adopt;
  Node.prototype.replaceChildren = swap;
}
{
  // coordinator's decision: an answer waiting for its turn to learn its task shows its serious cautions unfolded ("About
  // an earlier question: …"), announced once; the line goes once the bound turn shows them; never bound, it stays
  const root = new Node('div', doc);
  doc.body.append(root);
  const ask = C.mountAsk(root, { app: 'console', onSubmit: () => null, confirm: async () => false, openReport: () => {} });
  const [kept] = cls(root, 'ask-kept'), [say] = cls(root, 'ask-say');
  const sev = F.cautionLines(M.compose(facts('severe')).cautions.filter((c) => c.neverFolded)).map((l) => l.text);
  const waiting = sev.map((w) => B.WORDS.late('', w));
  ok(waiting.every((x) => x.startsWith('About an earlier question: ')), 'no question known: the neutral words');
  const lines = () => kept.childNodes.map((li) => li.textContent);
  advance(5000);
  say.textContent = '';
  ask.heard({ utterance: 'w1', text: 'First by voice?', final: true });
  ask.answer({ taskId: 'tw1', facts: facts('severe') });
  eq([shown(kept), lines()], [true, waiting], 'not yet bound: the serious cautions unfolded');
  advance(5000);
  eq(say.textContent, waiting.join(' '), 'and announced');
  // a second question asked meanwhile: the waiting cautions stay, never as the new question's
  say.textContent = '';
  ask.heard({ utterance: 'w2', text: 'Second by voice?', final: true });
  eq(lines(), waiting, 'a second question meanwhile: the line stays, not as that question\'s');
  // bound later: shown once, about its own question, and not said again
  ask.bind({ utterance: 'w1', taskId: 'tw1' });
  // Day 1 package 6 (DAY1-L08): its answer is shown with its question too, first, and said once (before: the cautions only,
  // and nothing said)
  const answered = B.replyOf({ spoken: [], response: M.compose(facts('severe')) }).text;
  const about = [answered, ...sev].map((w) => B.WORDS.late('First by voice?', w));
  eq(lines(), about, 'bound later: the line goes, its question shows them, once');
  advance(5000);
  eq(say.textContent, B.WORDS.late('First by voice?', answered), 'only its answer is said: its cautions not twice');
  // bound while it is the current turn: its own words show them, the line goes
  ask.heard({ utterance: 'w3', text: 'Third by voice?', final: true });
  ask.answer({ taskId: 'tw3', facts: facts('severe') });
  ask.bind({ utterance: 'w3', taskId: 'tw3' });
  eq(lines(), [...sev, ...about], 'bound as the current turn: under its words, the waiting line gone');
  advance(5000);
  eq(say.textContent, B.replyOf({ spoken: [], response: M.compose(facts('severe')) }).text, 'its reply is said, its cautions not again');
  // never bound: it stays
  ask.heard({ utterance: 'w4', text: 'Fourth?', final: true });
  ask.answer({ taskId: 'tw4', facts: facts('severe') });
  ask.heard({ utterance: 'w5', text: 'Fifth?', final: true });
  ask.heard({ utterance: 'w6', text: 'Sixth?', final: true });
  ok(waiting.every((x) => lines().includes(x)), 'never bound: the line stays');
  ask.dispose();
}
{
  // ask.reading(): the turn's own report open on the page is not repeated beside it; another task's report open: the
  // turn folded and small; null brings it back, folded; "Full report" closes the fold
  const S = await import('../../src/neuroscifi/presence/web/ask-state.mjs');
  const root = new Node('div', doc);
  doc.body.append(root);
  const reports = [];
  let id = 'r-1';
  const task = rows.severe.console;
  const ask = C.mountAsk(root, { app: 'console', onSubmit: () => Promise.resolve({ kind: 'task', task: { ...task, id, status: 'queued', result: null } }),
    confirm: () => Promise.resolve(false), openReport: (tid, part) => reports.push([tid, part]) });
  const [turnBox] = cls(root, 'ask-turn'), [you] = cls(root, 'ask-you'), [reply] = cls(root, 'ask-reply'), [kept] = cls(root, 'ask-kept');
  const [toggle] = cls(root, 'ask-toggle'), [details] = cls(root, 'ask-details'), [status] = cls(root, 'ask-status');
  const sev = F.cautionLines(M.compose(facts('severe')).cautions.filter((c) => c.neverFolded)).map((l) => l.text);
  const actionsOf = () => cls(root, 'ask-action').filter(shown).map((b) => b.getAttribute('data-action'));
  ask.field.value = 'Severe question?';
  ask.sendForm.dispatch('submit', { preventDefault() {} });
  await tick(); await tick();
  ask.render(S.fromTask({ ...task, id: 'r-1' }, { app: 'console' }));
  ask.answer({ taskId: 'r-1', facts: facts('severe') });
  toggle.dispatch('click');
  eq(toggle.getAttribute('aria-expanded'), 'true', 'the fold opened by a click');
  cls(details, 'answerdisclosure').find((b) => b.getAttribute('data-disclosure') === 'full').dispatch('click');
  eq([reports.at(-1), toggle.getAttribute('aria-expanded'), shown(details)], [['r-1', 'full'], 'false', false], 'item 3: "Full report" opens the report and closes the fold');
  ask.reading('r-1');
  eq([shown(you), shown(reply), shown(kept), toggle.hidden, shown(toggle), shown(details), shown(turnBox)], [false, false, false, true, false, false, false],
    'its own report open: no words, reply, cautions or fold beside it');
  ask.answer({ taskId: 'r-1', facts: facts('severe') });
  eq([shown(reply), shown(toggle)], [false, false], 'a redraw keeps it quiet');
  // a page's own part (Pocket: who drives this research) stays behind the icon, alone
  const mine = new Node('section', doc);
  mine.append(new Node('h4', doc));
  ask.setDetails(mine);
  eq([shown(toggle), toggle.getAttribute('aria-expanded'), details.getAttribute('data-page-only'), shown(reply)], [true, 'false', '', false], 'its own report open: the page\'s own part stays reachable');
  ask.setDetails(null);
  eq([shown(toggle), details.getAttribute('data-page-only')], [false, null], 'without one: nothing to unfold');
  ask.reading(null);
  eq([shown(you), shown(reply), kept.childNodes.map((li) => li.textContent), shown(toggle), toggle.getAttribute('aria-expanded')],
    [true, true, sev, true, 'false'], 'null: the turn back, folded');
  // another task's report: folded and small, the serious cautions stay
  toggle.dispatch('click');
  ask.reading('other-task');
  eq([toggle.getAttribute('aria-expanded'), ask.root.getAttribute('data-compact'), ask.root.getAttribute('data-short'), kept.childNodes.map((li) => li.textContent)],
    ['false', '', '', sev], 'another task\'s report: folded, one small row, its serious cautions');
  ask.reading(null);
  eq([ask.root.getAttribute('data-compact'), ask.root.getAttribute('data-short')], [null, null], 'and back');
  // a running task keeps its row with Cancel while its own report is open; an earlier question's cautions stay
  ask.reading('r-1');
  id = 'r-2';
  ask.field.value = 'Second?';
  ask.sendForm.dispatch('submit', { preventDefault() {} });
  await tick(); await tick();
  ask.render(S.fromTask({ ...task, id: 'r-2', status: 'reading', stages_done: [], result: null }, { app: 'console' }));
  eq([shown(you), you.textContent], [true, 'Second?'], 'a new question brings the turn back');
  ask.reading('r-2');
  eq([actionsOf(), shown(status), shown(you), toggle.hidden], [['cancel'], true, true, false], 'its own report open while it runs: the turn, its row with Cancel and its details stay');
  ask.answer({ taskId: 'r-1', facts: facts('severe') });
  ask.dispose();
}
{
  // item 4: a serious caution cut off by the height limit shows the soft edge (data-more) at once, without scrolling
  const root = new Node('div', doc);
  doc.body.append(root);
  const style = () => { const m = new Map(); return { setProperty: (k, v) => m.set(k, v), removeProperty: (k) => m.delete(k), get: (k) => m.get(k) }; };
  win.getComputedStyle = () => ({ paddingBottom: '0px', minHeight: '52px', marginBottom: '0px', lineHeight: '21px', fontSize: '14px' });
  win.innerHeight = 844;
  doc.documentElement = { clientHeight: 844, style: style() };
  const ask = C.mountAsk(root, { app: 'console', onSubmit: () => null, confirm: async () => false, top: () => ({ field: 600, state: 600 }) });
  const [foot] = cls(root, 'ask-foot'), [inner] = cls(root, 'ask-foot-in'), [bar] = cls(root, 'ask-bar');
  for (const n of [ask.field, foot, bar, ask.root]) n.getBoundingClientRect = () => ({ top: 724, bottom: 776, height: 52 });
  ask.field.style = style();
  foot.style = style();
  Object.assign(inner, { scrollHeight: 400, clientHeight: 124, scrollTop: 0 });
  ask.heard({ utterance: 'e', text: 'Is it long?', final: true });
  ask.bind({ utterance: 'e', taskId: 'te' });
  ask.answer({ taskId: 'te', facts: facts('severe') });
  ask.fit();
  eq(foot.getAttribute('data-more'), '', 'item 4: fit() marks the cut-off end at once');
  inner.scrollTop = 276;
  inner.dispatch('scroll');
  eq(foot.getAttribute('data-more'), null, 'scrolled to its end: the edge goes');
  ask.dispose();
  delete win.getComputedStyle;
  delete doc.documentElement;
}
{
  // a conversation reply (RELATIONAL): the typed turn's reply, with no task; forgotten, it leaves the turn, the earlier
  // turns and what a withdrawn utterance would bring back
  const one = B.talked(B.sent(B.start(), 'good evening'), { said: 'Evening.', turn: 'dt_1' });
  eq([B.view(one).turn.you.text, B.view(one).turn.reply, B.view(one).turn.taskId], ['good evening', { text: 'Evening.', tone: 'normal', voice: false, rule: null }, null], 'talk: the reply');
  const two = B.talked(B.sent(one, 'thanks'), { said: 'Any time.', turn: 'dt_2' });
  eq(B.view(two).earlier.map((e) => [e.question, e.reply]), [['good evening', 'Evening.']], 'talk: an earlier turn');
  eq([B.view(B.forgot(two, 'dt_1')).earlier.length, B.view(B.forgot(two, 'dt_1')).turn.reply.text], [0, 'Any time.'], 'forgotten among the earlier ones');
  eq([B.view(B.forgot(two, 'dt_2')).turn, B.view(B.forgot(two, 'dt_2')).earlier.length], [null, 1], 'the current one forgotten, the earlier kept');
  const heard = B.heard(two, { utterance: 'u9', text: 'hm', final: false });
  const back = B.heard(B.forgot(heard, 'dt_2'), { utterance: 'u9', text: '', final: true });
  ok(!JSON.stringify(back).includes('Any time.'), 'a withdrawn utterance does not bring a forgotten exchange back');
  ok(!JSON.stringify(B.forgot(two, 'dt_1')).includes('Evening.'), 'nor is it kept behind the turn');
  const three = B.sent(two, 'and another');          // a send in flight that comes back unsent: the mount forgets in both
  eq(JSON.stringify(B.withdraw(B.forgot(three, 'dt_2'), B.forgot(two, 'dt_2'))).includes('Any time.'), false, 'an unsent message does not bring it back');
  const voice = B.spoken(B.heard(two, { utterance: 'u10', text: 'long day', final: true }), { turn: 'v1', n: 0, text: 'It sounds it.', utterance: 'u10' });
  const study = B.accepted(B.sent(voice, 'how long is the Varnel'), 'task-9');
  const left = B.forgotAll(study);
  eq([B.view(left).turn.you.text, left.earlier.length, /Evening|Any time|sounds it/.test(JSON.stringify(left))], ['how long is the Varnel', 0, false], 'all forgotten: the spoken ones too, the research question kept');
  eq([B.forgot(two, null) === two, B.talked(B.start(), { said: 'x', turn: 'dt_3' }).turn], [true, null], 'no id, no turn: nothing');
}
const src = fs.readFileSync(new URL('../../src/neuroscifi/presence/web/bubble.mjs', import.meta.url), 'utf8');
for (const [re, what] of [[/innerHTML|outerHTML|insertAdjacentHTML/, 'markup'], [/\bdocument\.|\bwindow\.|globalThis/, 'the page'], [/localStorage|sessionStorage|indexedDB|fetch\(/, 'storage or the network'], [/Date\.now|Math\.random/, 'a clock or chance']]) {
  ok(!re.test(src.replace(/\/\/[^\n]*/g, '')), `bubble.mjs uses no ${what}`);
}
ok(/^\/\/ The public interface/m.test(src) && /ask\.heard\(\{ utterance, text, final, settled \}\)/.test(src) && /WITHDRAWAL/.test(src) && /`settled`/.test(src) && /ask\.spoken\(\{ turn, n, text \}\)/.test(src)
  && /ask\.answer\(\{ taskId, facts \}\)/.test(src) && /ask\.bind\(\{ utterance, turn, taskId \}\)/.test(src) && /ask\.resetBubble\(\)/.test(src) && /ask\.spoken\(\{ turn, n, text, task \}\)/.test(src) && /openReport\(taskId/.test(src), 'its head documents the public interface');
{
  // Day 1 package 6 (item 5): ask.saying(text) shows the checked part of a conversation reply while Send waits; the
  // reply that comes back takes its place; outside a send it does nothing
  const root = new Node('div', doc);
  doc.body.append(root);
  let answer;
  const ask = C.mountAsk(root, { app: 'console', onSubmit: () => new Promise((done) => { answer = done; }), confirm: async () => false, openReport: () => {} });
  const [reply] = cls(root, 'ask-reply');
  ask.saying('Not sent yet.');
  eq(reply.textContent, '', 'no send: nothing shown');
  ask.field.value = 'I had a lovely walk by the canal.';
  ask.sendForm.dispatch('submit', { preventDefault() {} });
  await tick();
  ask.saying('A canal walk sounds calm.');
  eq([reply.textContent, shown(reply)], ['A canal walk sounds calm.', true], 'the first checked sentence while Send waits');
  ask.saying('A canal walk sounds calm. Herons like canals.');
  eq(reply.textContent, 'A canal walk sounds calm. Herons like canals.', 'then the next');
  answer({ kind: 'talk', said: 'A canal walk sounds calm. Herons like canals. Did you see one?', look_up: null, turn: 'dt_9', asked: 'I had a lovely walk by the canal.' });
  await tick(); await tick();
  eq(reply.textContent, 'A canal walk sounds calm. Herons like canals. Did you see one?', 'the whole reply in its place');
  ask.saying('Too late.');
  eq(reply.textContent, 'A canal walk sounds calm. Herons like canals. Did you see one?', 'after the reply: nothing changes');
  ask.dispose();
}
console.log(`bubble checks passed (${checks} checks)`);
