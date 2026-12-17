// Pocket's adapter for the shared ask box (src/neuroscifi/pocket/web/ask-pocket.mjs; PRESENCE_ARCHITECTURE.md §7.3;
// package ASK-B) under node, no browser: its stateless mappings (the request body, which failures the outbox keeps,
// the Spark's refusals, a page's sentence on the one line), and mountPocketAsk in a small fake DOM with the real ask.mjs
// and ask-state.mjs and a recording stand-in for voice-talk.mjs's control. No request carries a kind of research (the
// owner's words of 2026-12-04: "the 'kind of research' selector should be removed and the model/system should automate
// and select automatically"). Run by tests/presence/test_ask_pocket_js.py.
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { pathToFileURL, fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const WEB = `${ROOT}src/neuroscifi/`;
// The page serves the adapter at /ask-pocket.mjs, beside /presence/ and /voice/: the same mapping here. The microphone
// is a stand-in that records what the adapter asks of it (voice_talk_check.mjs tests the real one).
const TALK = 'export function mountTalk(parent, o) { const t = globalThis.__talk = { o, held: [], node: parent.ownerDocument.createElement("span"),'
  + ' button: parent.ownerDocument.createElement("button") }; t.node.append(t.button); parent.append(t.node);'
  + ' t.setDisabled = (on) => t.held.push(on); t.dict = []; t.setDictation = (d) => t.dict.push(d); return t; }';
registerHooks({
  resolve(specifier, context, next) {
    if (context.parentURL?.endsWith('/pocket/web/ask-pocket.mjs')) {
      if (specifier === './voice/voice-talk.mjs') return { url: `data:text/javascript,${encodeURIComponent(TALK)}`, shortCircuit: true };
      if (specifier.startsWith('./presence/')) return { url: pathToFileURL(`${WEB}presence/web/${specifier.slice(11)}`).href, shortCircuit: true };
    }
    return next(specifier, context);
  },
});
const P = await import('../../src/neuroscifi/pocket/web/ask-pocket.mjs');
const A = await import('../../src/neuroscifi/presence/web/ask-state.mjs');
const L = A.TEXT.pocket.line;

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks += 1; };
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks += 1; };

// ---- 1. the request body: the question alone ------------------------------------------------------------------------
eq(P.requestBody('  Is numpy 2.5.5 recommended?\n'), { objective: 'Is numpy 2.5.5 recommended?' }, 'the question, trimmed at its ends');
eq(P.requestBody('a\n\tb'), { objective: 'a\n\tb' }, 'its newlines and tabs as typed');
for (const bad of [null, undefined, 7, {}]) eq(P.requestBody(bad), { objective: '' }, `not a text: ${String(bad)}`);
ok(!/mode/.test(P.requestBody.toString()), 'no kind of research is written');
eq({ ...P.IDS }, { form: 'researchform', field: 'objective', send: 'researchsubmit', count: 'objectivecount', status: 'researchmsg',
  say: 'researchsay', voice: 'askvoice' }, 'the research form\'s ids, researchmode gone, and no More (ASK-ANSWERS)');

// ---- 2. which failures the outbox keeps the question for (research-ui.mjs, the submit handler at ASK-A) -------------
for (const [e, kept] of [[{ status: 0 }, true], [{ status: 0, code: 'unverified' }, true], [{ status: 200, code: 'unverified' }, true],
  [{ status: 0, code: 'not_paired' }, false], [{ status: 0, code: 'no_pin' }, false], [{ status: 429 }, false], [{ status: 404 }, false],
  [{ status: 400, code: 'private_data' }, false], [null, false], [undefined, false], [new Error('boom'), false]]) {
  eq(P.keeps(e), kept, `keeps ${JSON.stringify(e)}`);
}

// ---- 3. any other failure: today's sentence for it (research-ui.mjs fail()) -------------------------------------------
const said = (e) => A.fromSubmit(P.outcomeOfError(e), { app: 'pocket' }).line;
eq(said({ status: 429, code: 'rate_limited' }), L.hourly, '429');
eq(said({ status: 400, code: 'private_data' }), L.refusedBySpark, 'the Spark\'s privacy refusal');
eq(A.fromSubmit(P.outcomeOfError({ status: 400, code: 'private_data' }), { app: 'pocket' }).invalid, true, 'which marks the field');
eq(said({ status: 403 }), L.pairing, '403');
eq(said({ status: 507 }), L.paused, '507');
eq(said({ status: 409, code: 'daily_budget' }), L.dailyBudget, 'the daily budget');
eq(said({ status: 404 }), L.notAvailable, 'research off on the Spark');
eq(said({ status: 0, code: 'no_pin' }), L.noPin, 'no pinned key');
eq(said({ status: 0, code: 'not_paired' }), '', 'the pairing dropped here: mobile.js says why');
eq(said({ status: 503 }), 'Your machine could not do that right now (error 503). Try again in a moment.', 'any other status');
// Day 1 review (2), N3: the model could not answer; its plain words carry the line of where to turn (text F)
const silent = 'My model isn\'t answering right now. If you or someone with you is in danger, call your local emergency number.';
eq(said({ status: 503, code: 'no_answer', said: silent }), silent, 'no answer: the machine\'s own words, the line included');
eq(said({ status: 503, code: 'no_answer' }), 'Your machine could not do that right now (error 503). Try again in a moment.', 'without words, as before');
for (const bad of [new Error('boom'), null, { status: '500' }, { status: 4.5 }, { status: 600 }]) eq(P.outcomeOfError(bad), { kind: 'thrown' }, 'the page\'s own error');

// ---- 4. a page's sentence on the one line ---------------------------------------------------------------------------
const pm = P.pageModel('Evidence review loaded.');
eq([pm.from, pm.state, pm.line, pm.tone, pm.primary, pm.secondary, Object.isFrozen(pm)], ['page', 'empty', 'Evidence review loaded.', 'normal', null, null, true],
  'a page message: no actions, the next input replaces it');
eq(P.pageModel(7).line, '', 'only a text');

// ---- 5. mountPocketAsk in a fake DOM --------------------------------------------------------------------------------
class Node {
  constructor(tag, doc) { this.tagName = tag.toUpperCase(); this.ownerDocument = doc; this.childNodes = []; this.parentNode = null;
    this.attributes = new Map(); this.listeners = new Map(); this.value = ''; this.checked = false; this.dataset = {}; }
  get hidden() { return this.attributes.has('hidden'); }
  set hidden(v) { if (v) this.attributes.set('hidden', ''); else this.attributes.delete('hidden'); }
  get disabled() { return this.attributes.has('disabled'); }
  set disabled(v) { if (v) this.attributes.set('disabled', ''); else this.attributes.delete('disabled'); }
  setAttribute(k, v) { assert.ok(k !== 'style' && !/^on/i.test(k), k); this.attributes.set(k, String(v)); }
  getAttribute(k) { return this.attributes.has(k) ? this.attributes.get(k) : null; }
  removeAttribute(k) { this.attributes.delete(k); }
  append(...kids) {
    for (const k of kids) {
      const n = typeof k === 'string' ? { text: k, parentNode: null } : k;
      if (n.parentNode) n.parentNode.childNodes = n.parentNode.childNodes.filter((c) => c !== n);
      n.parentNode = this;
      this.childNodes.push(n);
    }
  }
  replaceChildren(...kids) { this.childNodes = []; this.append(...kids); }
  remove() { if (this.parentNode) this.parentNode.childNodes = this.parentNode.childNodes.filter((c) => c !== this); this.parentNode = null; }
  contains(n) { for (let x = n; x; x = x.parentNode) if (x === this) return true; return false; }
  addEventListener(t, fn) { if (!this.listeners.has(t)) this.listeners.set(t, []); this.listeners.get(t).push(fn); }
  removeEventListener(t, fn) { this.listeners.set(t, (this.listeners.get(t) ?? []).filter((f) => f !== fn)); }
  dispatch(type, props = {}) {
    const ev = { type, target: this, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...props };
    for (let n = this; n; n = n.parentNode) for (const fn of [...(n.listeners?.get(type) ?? [])]) fn(ev);
    return ev;
  }
  click() { this.dispatch('click'); }
  focus() { this.ownerDocument.activeElement = this; }
  set textContent(t) { this.replaceChildren(String(t)); }
  get textContent() { return this.childNodes.map((c) => (c.text !== undefined ? c.text : c.textContent)).join(''); }
}
const all = (n) => [n, ...(n.childNodes ?? []).filter((c) => c.tagName).flatMap(all)];
const tick = () => new Promise((r) => setImmediate(r));

let getRow = (id) => ({ id, status: 'reading' });
function pocket() {
  // the page's clock: timers are kept until the check runs them (later(ms)); the window's resize listener is kept
  const timers = new Map();
  let next = 0;
  const win = { setTimeout: (fn, ms) => { timers.set(next += 1, { fn, ms }); return next; }, clearTimeout: (id) => { timers.delete(id); },
    addEventListener() {} };
  const later = (ms) => { for (const [id, t] of [...timers]) if (t.ms === ms) { timers.delete(id); t.fn(); } };
  const doc = { activeElement: null, defaultView: win };
  doc.createElement = (t) => new Node(t, doc);
  doc.createElementNS = (ns, t) => new Node(t, doc);
  doc.body = new Node('body', doc);
  doc.getElementById = (id) => all(doc.body).find((x) => x.getAttribute('id') === id) ?? null;
  const holder = new Node('div', doc);
  doc.body.append(holder);
  const calls = { submit: [], act: [], voice: 0, check: [], dictate: 0, cancel: 0 };
  let answer = () => ({ kind: 'task', task: { id: 'task-1' } });
  let forgets = true;
  const box = P.mountPocketAsk(holder, {
    submit: async (body) => { calls.submit.push(body); return answer(body); },
    check: (body) => { calls.check.push(body); return /@/.test(body.objective) ? { kind: 'refused', kinds: ['email'] } : null; },
    act: (action, about) => calls.act.push([action, about]),
    openVoice: () => { calls.voice += 1; },
    dictate: () => { calls.dictate += 1; },
    cancelDictation: () => { calls.cancel += 1; },
    forgetTalk: async (turn) => { calls.forget = [...(calls.forget ?? []), turn]; return forgets; },
    openReport: (id) => { calls.act.push(['open-report', id]); },
    get: async (id) => { calls.get = [...(calls.get ?? []), id]; return getRow(id); },
  });
  const $ = (id) => doc.getElementById(id);
  const line = () => $('researchmsg').textContent;
  const send = async (text) => { box.ask.field.value = text; box.ask.field.dispatch('input'); box.ask.sendForm.dispatch('submit'); await tick(); await tick(); };
  const press = (action) => all($('researchform')).find((n) => n.getAttribute('data-action') === action)?.dispatch('click');
  return { doc, box, calls, $, line, send, press, later, timers, talk: globalThis.__talk, answer: (a) => { answer = a; },
    forgets: (v) => { forgets = v; } };
}
const row = (state, note = '', spark = 'k') => ({ id: `r-${state}-${note}`, created: 1, keep: 'week', outbox: { objective: 'q', state, note, spark, tries: 0 } });

{
  // the ids; the one speech control (owner decision ASK-ANSWERS: Dictate folds into the microphone icon, no More):
  // voice mode where the Spark offers voice, else dictation where the phone dictates, else no icon
  const p = pocket();
  for (const id of Object.values(P.IDS)) ok(p.$(id), `#${id} is in the page`);
  ok(p.box.ask.slots.voice.contains(p.talk.node) && p.$('askvoice') === p.box.ask.slots.voice, 'the microphone is in the ask box');
  eq(p.talk.o.app, 'pocket', 'with Pocket\'s words for a page that is not secure');
  p.talk.o.onOpenVoice();
  eq(p.calls.voice, 1, 'its first use opens the voice page (the page\'s own call)');
  p.talk.o.onDictate();
  eq(p.calls.dictate, 1, 'a tap in dictation mode is the page\'s own dictate()');
  const mode = () => [p.box.ask.slots.voice.hidden, p.talk.dict.at(-1)];
  eq(mode(), [true, { on: false, live: false, starting: false }], 'no icon before the paired Spark offers voice or the phone can dictate');
  ok(!all(p.doc.body).some((n) => /more/i.test(n.getAttribute('id') ?? '') || /ask-more/.test(n.getAttribute('class') ?? '')),
    'no More anywhere, and no Dictate button');
  p.box.setVoice(true);
  eq(mode(), [false, { on: false, live: false, starting: false }], 'the Spark offers voice: the icon switches to voice mode');
  p.box.setVoice('yes');
  eq(mode(), [true, { on: false, live: false, starting: false }], 'only an explicit true counts');
  p.box.setDictate(true);
  eq(mode(), [false, { on: true, live: false, starting: false }], 'no voice, the phone dictates: the same icon dictates into the field');
  p.box.setVoice(true);
  eq(mode(), [false, { on: false, live: false, starting: false }], 'both: voice mode wins');
  p.box.setVoice(false);
  p.box.dictating(true);
  eq(mode(), [false, { on: true, live: true, starting: false }], 'listening: the icon\'s live state');
  p.box.setVoice(true);
  eq(mode(), [false, { on: true, live: true, starting: false }], 'a dictation that listens stays shown and stoppable when voice comes');
  p.box.setDictate(false);
  p.box.setVoice(false);
  eq(mode(), [false, { on: true, live: true, starting: false }], 'even when the gate says no more dictation: until it ends');
  p.box.dictating(false);
  eq(mode(), [true, { on: false, live: false, starting: false }], 'ended, neither: no icon');
  p.box.setDictate(true);
  eq(mode(), [false, { on: true, live: false, starting: false }], 'and back where the phone dictates');
  // fix round 1 of ASK-B, C2: the start in flight is shown (and named, voice-talk.mjs), a change of page cancels it
  p.box.dictating('starting');
  eq(mode(), [false, { on: true, live: false, starting: true }], 'starting: the icon shows the start in flight');
  p.box.setVoice(true);
  eq(mode(), [false, { on: true, live: false, starting: true }], 'and keeps it, cancellable, when voice comes');
  p.box.setVoice(false);
  p.box.layout();
  eq(p.calls.cancel, 1, 'another page while starting: the page cancels the start');
  p.box.dictating(false);
  p.box.layout();
  eq(p.calls.cancel, 1, 'another page at rest cancels nothing');
  p.box.dictating(true);
  p.box.layout();
  eq(p.calls.cancel, 1, 'nor while listening (dictation goes on, stoppable from the attention chip)');
  p.box.dictating(false);
  ok(!('setMore' in p.box) && !('closeMore' in p.box), 'the adapter has no More to show or close');
}

{
  // a Send: the body, the microphone held while it is in flight, the accepted task followed stage by stage
  const p = pocket();
  let release;
  p.answer(() => new Promise((r) => { release = r; }));
  await p.send('  Is numpy 2.5.5 recommended? ');
  eq(p.calls.submit, [{ objective: 'Is numpy 2.5.5 recommended?' }], 'the question alone, no mode');
  eq(p.talk.held, [true], 'the microphone is held while the question is sent');
  eq(p.line(), L.sending, 'today\'s "Sending your question…"');
  release({ kind: 'task', task: { id: 'task-1' } });
  await tick(); await tick();
  eq(p.talk.held, [true, false], 'and released after');
  eq(p.line(), L.queued, 'Queued: today\'s sentence');
  eq(p.box.ask.value, '', 'the field emptied');
  eq(p.box.following(), 'task-1', 'the ask box follows the task it sent');
  p.box.follow({ id: 'task-1', status: 'queued' });
  eq(p.line(), L.queued, 'the poll\'s first "Queued" does not replace the sentence that says more');
  p.box.follow({ id: 'other', status: 'reading' });
  eq(p.line(), L.queued, 'another task changes nothing');
  p.box.follow({ id: 'task-1', status: 'reading', spent: { searches: 3, pages: 2 } });
  // LIVING S1, the thread: today's stageText is now the stage word (said by the entity where it leads with this task),
  // the step and one mark per page beside it, and the counts in the details
  const part = (cls) => all(p.$('researchform')).find((n) => (n.getAttribute('class') ?? '').split(' ').includes(cls));
  eq([p.line(), part('ask-step').textContent, part('ask-marks').getAttribute('aria-label'), all(part('ask-marks')).filter((n) => n.getAttribute('class') === 'ask-mark').length],
    ['Reading', '2 of 4', '2 pages so far', 2], 'a new stage: the word, the step, a mark per page');
  ok(all(part('ask-details')).some((n) => n.textContent === '3 searches, 2 pages so far'), 'the counts in the details');
  p.box.say('Evidence review loaded.');
  p.box.follow({ id: 'task-1', status: 'reading', spent: { searches: 3, pages: 2 } });
  eq(p.line(), 'Evidence review loaded.', 'the same stage again: the page\'s own sentence stays');
  p.press('cancel');
  eq(p.calls.act.at(-1), ['cancel', 'task-1'], 'a page message is said on the thread: its Cancel stays next to the field');
  p.box.follow({ id: 'task-1', status: 'reading', spent: { searches: 4, pages: 2 } });
  p.press('cancel');
  eq(p.calls.act.at(-1), ['cancel', 'task-1'], '"Cancel research" is about the task the ask box sent');
  p.box.follow({ id: 'task-1', status: 'completed', objective: 'q', report: { question: 'q', reasoning: { generated_by: 'template' }, answer: [], sources: [] } });
  eq([p.line(), p.box.following(), p.box.focused()], ['Completed', null, 'task-1'], 'finished: no longer followed, still the focus');
  // the bubble holds this task's turn (ADR-149): no Open on the line; the fold's last item, "Full report", opens it
  ok(!all(p.$('researchform')).some((n) => n.getAttribute('data-action') === 'open'), 'no Open while the bubble holds its turn');
  const full = all(p.$('researchform')).find((n) => n.getAttribute('data-disclosure') === 'full');
  ok(full && full.textContent === 'Full report', 'the fold ends with "Full report"');
  full.dispatch('click');
  eq(p.calls.act.at(-1), ['open-report', 'task-1'], '"Full report" opens it');
  p.box.follow({ id: 'task-1', status: 'reading' });
  eq(p.line(), 'Completed', 'a finished task is not followed again');
  p.box.track('task-2');
  p.box.follow({ id: 'task-2', status: 'failed' });
  p.press('continue');
  eq(p.calls.act.at(-1), ['continue', 'task-2'], 'a continued task is followed (research-ui.mjs continueTask)');
}

{
  // the Spark has no research worker running: the outcome says so (ask.mjs gives fromSubmit the outcome's workerMissing)
  const p = pocket();
  p.answer(() => ({ kind: 'task', task: { id: 'task-9' }, workerMissing: true }));
  await p.send('q');
  eq(p.line(), L.queuedNoWorker, 'today\'s "Queued on your Spark, but your Spark has no research worker running…"');
  p.box.follow({ id: 'task-9', status: 'queued' }, true);
  eq(p.line(), L.queuedNoWorker, 'and the poll\'s first "Queued" does not replace it');
  p.answer(() => ({ kind: 'task', task: { id: 'task-10' }, workerMissing: 'yes' }));
  await p.send('q');
  eq(p.line(), L.queued, 'only an explicit true');
  // learnt after the outcome (research-ui.mjs refreshes the list after "Queued" is said): the line says it then
  p.box.workerMissing('task-9');
  eq(p.line(), L.queued, 'not for a task the line is no longer about');
  p.box.workerMissing('task-10');
  eq(p.line(), L.queuedNoWorker, 'for the task just queued');
  // no Open while the bubble holds the turn of the question just queued (ADR-149): its report opens from the fold
  ok(!all(p.$('researchform')).some((n) => n.getAttribute('data-action') === 'open'), 'without an Open of its own');
  p.box.follow({ id: 'task-10', status: 'queued' }, true);
  eq(p.line(), L.queuedNoWorker, 'and the poll\'s first "Queued" does not replace it');
  await p.send('q');
  p.box.follow({ id: 'task-10', status: 'reading' });
  p.box.workerMissing('task-10');
  eq(p.line(), 'Reading', 'nor once the poll has moved on (LIVING S1: the stage word; its step beside it)');
}

{
  // every other outcome, each today's sentence; the field keeps the question unless it was accepted
  const p = pocket();
  const cases = [
    [{ kind: 'offline', kept: true }, L.outOfReach, ''],
    [{ kind: 'offline', kept: true, unverified: true }, L.unconfirmed, ''],
    [{ kind: 'offline', kept: false, message: '10 questions are already waiting. Remove one first.' },
      '10 questions are already waiting. Remove one first. Nothing was stored; the question is still in the field.', 'q'],
    [{ kind: 'offline', kept: false, message: '' }, 'Could not keep the question. Nothing was stored; the question is still in the field.', 'q'],
    [{ kind: 'refused', kinds: ['email', 'api_key'] }, 'Nothing was sent. The question contains an e-mail address and an API key. Remove personal details and send again.', 'q'],
    [{ kind: 'web-off' }, L.notAvailable, 'q'],
    [P.outcomeOfError({ status: 429 }), L.hourly, 'q'],
    [{ kind: 'too-long', bytes: 1100, limit: 1024 }, L.shorten, 'q'],
  ];
  for (const [outcome, line, left] of cases) {
    p.answer(() => outcome);
    await p.send('q');
    eq([p.line(), p.box.ask.value], [line, left], `${JSON.stringify(outcome)}`);
  }
  p.answer(() => { throw new Error('boom'); });
  await p.send('q');
  eq(p.line(), A.TEXT.both.unknownSubmit, 'a throw: it cannot tell, the question is still in the field');
  eq(p.talk.held.at(-1), false, 'the microphone is released after a throw too');
}

{
  // the outbox: drawn when what waits changes, never as an empty model; its actions are the outbox's, about no task
  const p = pocket();
  p.box.outbox([], true);
  eq(p.line(), '', 'nothing waits: nothing drawn');
  p.box.outbox([row('waiting', 'Your machine is out of reach.')], false, { heldBy: 'network' });
  eq(p.line(), 'Waiting to send “q” · Your machine is out of reach.', 'what waits, named (C6), with the latest try\'s note');
  p.press('send-now');
  eq(p.calls.act.at(-1), ['send-now', null], '"Send now"');
  p.box.say('Microphone active · dictating on this device');
  p.box.outbox([row('waiting', 'Your machine is out of reach.')], false, { heldBy: 'network' });
  eq(p.line(), 'Microphone active · dictating on this device', 'the same rows again: not drawn again');
  p.box.outbox([row('waiting', 'Your machine is out of reach.')], true, { draining: true });
  eq(p.line(), L.draining, 'sending what waits: "Sending…"');
  p.box.say('Sent a waiting question to your machine.');
  p.box.outbox([], true);
  eq(p.line(), 'Sent a waiting question to your machine.', 'all sent: the page\'s own sentence (research-ui.mjs drain) stays');
  p.box.outbox([row('waiting', 'Your machine is out of reach.')], true, { draining: true });
  p.box.outbox([], true);
  eq(p.line(), '', 'all sent while the page said it elsewhere (on Your machine): "Sending…" does not stay');
  p.box.outbox([row('waiting', 'Your machine is out of reach.')], true, { draining: true });
  p.box.follow({ id: 'none' });
  await p.send('q');
  p.box.outbox([], true);
  eq(p.line(), L.queued, 'a Send since: its outcome stays');
  p.box.outbox([row('refused', L.refusedNote)], true);
  eq(p.line(), L.refusedNote, 'a question the Spark refused as written');
  p.press('edit');
  eq(p.calls.act.at(-1), ['edit', null], 'Edit');
  p.box.say('');
  eq(p.line(), L.refusedNote, 'an empty sentence gives the line back to the question that waits (fix round 2, W1)');
  p.box.outbox([], true);
  eq([p.line(), p.box.waiting()], ['', false], 'none waits any more: the line goes');
  // LIVING S1: the question sent above is the page's focus task; an empty sentence gives the line back to its thread
  // (it stays until a new question or another task: no Dismiss, fix round M4); the pairing ended (clear()) and an
  // empty sentence clears the line
  p.box.say('');
  eq(p.line(), L.queued, 'an empty sentence gives the line back to the focus task\'s thread');
  p.box.clear();
  p.box.say('');
  eq([p.line(), p.box.focused()], ['', null], 'the pairing ended: no focus, an empty sentence clears the line');
}

{
  // fix round 2 of ASK-B, W1: while a question waits on this device, its line is the box's resting line. The sentence
  // said at Send shows first and gives way to it after REST_MS; a sentence of the page cleared, the person's typing and
  // the device going offline give way to it; a second question: "… and 1 more"; it goes only once none waits
  const p = pocket();
  const NOTE = 'Your machine is out of reach.';
  const waits = (objective, id) => ({ ...row('waiting', NOTE), id, outbox: { ...row('waiting', NOTE).outbox, objective } });
  const one = [waits('Is numpy 2.5.5 recommended?', 'w1')];
  const ONE = `Waiting to send “Is numpy 2.5.5 recommended?” · ${NOTE}`;
  p.box.outbox(one, false, { heldBy: 'network' });
  eq([p.line(), p.box.waiting()], [ONE, true], 'what waits is on the line');
  p.box.say('Saved finding forgotten on this device.');
  eq(p.line(), 'Saved finding forgotten on this device.', 'a sentence of the page shows');
  p.box.ask.field.value = 'abc'; p.box.ask.field.dispatch('input');
  eq(p.line(), ONE, 'typing: the waiting line again, never an empty line');
  p.box.ask.field.value = 'abcd'; p.box.ask.field.dispatch('input');
  eq(p.line(), ONE, 'and it stays while the person types');
  p.box.ask.setAvailability({ send: true, online: false });
  eq(p.line(), ONE, 'offline: no hint over it (the line already says it waits)');
  p.box.say('');
  eq(p.line(), ONE, 'a sentence cleared: the waiting line');
  // Send while out of reach: the question is kept (research-ui.mjs keepWaiting draws the outbox while the Send is in
  // flight, which the ask box does not draw then); the outcome's sentence first, the waiting line REST_MS later
  const two = [...one, waits('Is Go 1.23 stable?', 'w2')];
  p.answer(() => { p.box.outbox(two, false, { heldBy: 'network' }); return { kind: 'offline', kept: true }; });
  await p.send('Is Go 1.23 stable?');
  eq(p.line(), L.outOfReach, 'Send: the outcome\'s sentence first');
  eq([...p.timers.values()].filter((t) => t.ms === P.REST_MS).length, 1, 'and the waiting line\'s turn is set');
  p.later(P.REST_MS);
  eq(p.line(), `Waiting to send “Is Go 1.23 stable?” and 1 more · ${NOTE}`, 'then the waiting line, the latest named and the other counted (L4)');
  p.box.ask.field.value = 'x'; p.box.ask.field.dispatch('input');
  eq(p.line(), `Waiting to send “Is Go 1.23 stable?” and 1 more · ${NOTE}`, 'typing does not remove it');
  // a sentence said in the meantime is not replaced by the turn of an earlier Send
  p.answer(() => ({ kind: 'offline', kept: true }));
  await p.send('Third question');
  p.box.say('Evidence review loaded.');
  p.later(P.REST_MS);
  eq(p.line(), 'Evidence review loaded.', 'a later sentence of the page is not replaced by the timer');
  p.box.outbox([], true);
  eq([p.line(), p.box.waiting()], ['Evidence review loaded.', false], 'all sent: the waiting line no longer comes back');
  p.box.ask.field.value = 'y'; p.box.ask.field.dispatch('input');
  eq(p.line(), L.offlineHere, 'typing, none waiting and the device offline: the hint again');
}

{
  // Pocket's own checks (research-ui.mjs precheck): given the request body, before anything is sent; the refusal is
  // said at once, the microphone is not held, the question stays
  const p = pocket();
  await p.send(' Mail jo@example.org ');
  eq(p.calls.check, [{ objective: 'Mail jo@example.org' }], 'the check gets the body that would be sent');
  eq([p.calls.submit.length, p.talk.held.length], [0, 0], 'nothing is sent, the microphone not held');
  eq([p.line(), p.box.ask.value], ['Nothing was sent. The question contains an e-mail address. Remove personal details and send again.',
    ' Mail jo@example.org '], 'today\'s sentence; the question stays as typed');
  await p.send('Is numpy 2.5.5 recommended?');
  eq(p.calls.submit, [{ objective: 'Is numpy 2.5.5 recommended?' }], 'a question it lets through is sent');
}

{
  // a Send while a task line is shown starts afresh: the earlier task is no longer followed (B1)
  const p = pocket();
  await p.send('first');
  p.answer(() => ({ kind: 'offline', kept: true }));
  await p.send('second');
  eq(p.box.following(), null, 'the earlier task is not followed');
  p.box.follow({ id: 'task-1', status: 'reading' });
  eq(p.line(), L.outOfReach, 'its stages no longer replace the newest outcome');
}

{
  // fix round 1 of ASK-B, C9: the dock's place (placeDock), its keeper of the page's end and where the box may rise to
  // (top) exist twice, here and in console.js. Their bodies are the same but for the names listed below, and for the
  // one intended difference: Pocket's top() lets the field grow to under the header while the on-screen keyboard is open
  const { readFileSync } = await import('node:fs');
  const src = (rel) => readFileSync(fileURLToPath(new URL(`../../${rel}`, import.meta.url)), 'utf8');
  const CONSOLE = src('src/neuroscifi/console/web/console.js'), POCKET = src('src/neuroscifi/pocket/web/ask-pocket.mjs');
  const braced = (text, head) => {             // from head to the brace that closes the one after it
    const at = text.indexOf(head);
    ok(at >= 0, `found ${head}`);
    let depth = 0;
    for (let i = text.indexOf('{', at + head.length - 1); i < text.length; i += 1) {
      if (text[i] === '{') depth += 1;
      if (text[i] === '}' && --depth === 0) return text.slice(text.indexOf('{', at + head.length - 1), i + 1);
    }
    return '';
  };
  const between = (text, from, to) => { const a = text.indexOf(from), b = text.indexOf(to, a); ok(a >= 0 && b > a, `found ${from}`); return text.slice(a, b + to.length); };
  const flat = (s) => s.replace(/\/\/[^\n]*/g, '').replace(/\s+/g, ' ').trim();
  // Pocket's names -> the console's (its document and window are the page's own; its form is ask.root / IDS.form)
  const NAMES = [['win.getComputedStyle(', 'getComputedStyle('], ['doc.documentElement', 'document.documentElement'],
    ['doc.scrollingElement', 'document.scrollingElement'], ['new win.ResizeObserver', 'new ResizeObserver'], ['win.innerHeight', 'innerHeight'],
    ['ask.root', "$('askForm')"], ["doc.querySelector('body > header')", "document.querySelector('header.shell-header')"],
    ['$(IDS.form)', "$('askForm')"], ['document.documentElement.dataset.view', 'state.view'],
    ['typeof win.ResizeObserver', 'typeof ResizeObserver'], ['win.addEventListener(', 'addEventListener(']];
  const named = (s) => NAMES.reduce((t, [a, b]) => t.split(a).join(b), s);
  const KEYBOARD = "if (document.documentElement.getAttribute('data-keyboard') === 'open') return { field: head + 8, state: head + 8 };";
  eq(flat(named(braced(POCKET, 'function placeDock() {'))), flat(braced(CONSOLE, 'function placeDock() {')), 'placeDock: the console\'s');
  // fix round 2, L3: the wiring too: main observed, the window's resize listened to, and the first call at mount
  eq(flat(named(between(POCKET, "if (typeof win.ResizeObserver === 'function') new win.ResizeObserver(placeDock)", 'placeDock();'))),
    flat(between(CONSOLE, "if (typeof ResizeObserver === 'function') new ResizeObserver(placeDock)", 'placeDock();')), 'placeDock\'s wiring: the console\'s');
  eq(flat(named(between(POCKET, 'let dockH = ', "{ box: 'border-box' });"))), flat(between(CONSOLE, 'let dockH = ', "{ box: 'border-box' });")),
    'the keeper of the page\'s end: the console\'s');
  const top = flat(named(braced(POCKET, 'function top() {')));
  eq(top.split(KEYBOARD).length, 2, 'top(): the keyboard\'s line, once');
  eq(flat(top.replace(KEYBOARD, '')), flat(braced(CONSOLE, 'function askTop() {')), 'top(): the console\'s askTop() but for the keyboard\'s line');
}

{
  // LIVING S1, the focus task (V2-3) on Pocket: a task opened becomes the focus, followed while it runs; an offered
  // hand-off surfaces on the thread with "Accept hand-off" (owner decision LIVING-ANSWERS 4); an ended focus stays
  // until a new question or another task (no Dismiss: fix round, M4)
  const p = pocket();
  eq(p.box.focused(), null, 'no focus at first');
  p.box.open({ id: 'o1', objective: 'What is an okapi?', status: 'reading', spent: { searches: 1, pages: 3 } });
  eq([p.box.focused(), p.box.following(), p.line()], ['o1', 'o1', 'Reading · “What is an okapi?”'], 'opened: the focus, followed while it runs');
  p.box.handoff('other', { owner: 'tablet' });
  ok(!all(p.$('researchform')).some((n) => n.getAttribute('data-action') === 'accept'), 'an offer of another task: nothing');
  p.box.handoff('o1', { owner: 'tablet' });
  ok(p.line().includes('“tablet” offers this research to this device.'), 'an offer of the focus task: said on the thread');
  p.press('accept');
  eq(p.calls.act.at(-1), ['accept', 'o1'], '"Accept hand-off" is about the focus task');
  p.box.handoff('o1', null);
  ok(!all(p.$('researchform')).some((n) => n.getAttribute('data-action') === 'accept'), 'accepted: the offer goes');
  p.press('cancel');
  eq(p.calls.act.at(-1), ['cancel', 'o1'], 'Cancel research');
  p.box.follow({ id: 'o1', objective: 'What is an okapi?', status: 'completed', spent: { searches: 1, pages: 3 } });
  eq([p.box.focused(), p.box.following()], ['o1', null], 'ended: still the focus, no longer followed');
  ok(!all(p.$('researchform')).some((n) => n.getAttribute('data-action') === 'dismiss'), 'M4: no Dismiss');
  eq(p.line(), 'Completed · “What is an okapi?”', 'its ending stays on the line');
  p.box.open({ id: 'o9', objective: 'Why?', status: 'queued' });
  eq([p.box.focused(), p.box.following()], ['o9', 'o9'], 'another task opened: the focus');
}

{
  // LIVING S1 fix round, B2: while the focus task can be cancelled, its Cancel is in the foot whatever the line shows,
  // last, named with its question, and it cancels that task; messages never take it away. Every message of the ask
  // box crossed with a running focus task, and the next poll of that task (which replaces no message: M1)
  const NAME = 'Cancel research · “What is an okapi?”';
  const A1 = { id: 'A', objective: 'What is an okapi?', status: 'reading', spent: { searches: 1, pages: 1 } };
  const rowActs = (p) => all(p.$('researchform')).filter((n) => n.getAttribute('class') === 'ask-action' && n.parentNode?.getAttribute?.('class') === 'ask-actions');
  const CASES = [
    ['an empty Send', async (p) => { await p.send(''); }],
    ['Pocket\'s check that sent nothing (an e-mail address)', async (p) => { await p.send('Mail jo@example.org'); }],
    ['a second question the Spark refuses (500)', async (p) => { p.answer(() => ({ kind: 'error', status: 500, message: 'boom' })); await p.send('again'); }],
    ['a second question that throws', async (p) => { p.answer(() => { throw new Error('x'); }); await p.send('again'); }],
    ['a second question kept on the device', async (p) => { p.answer(() => ({ kind: 'offline', kept: true })); await p.send('again'); p.later(P.REST_MS); }],
    ['a question waiting on the device (offline)', async (p) => { p.box.outbox([row('waiting', 'Your machine is out of reach.')], false, { heldBy: 'network' }); }],
    ['a refused question on the device', async (p) => { p.box.outbox([row('refused', 'Not sent: personal details')], true); }],
    ['a sentence of the page', async (p) => { p.box.say('Evidence review loaded.'); }],
    ['typing after a message', async (p) => { await p.send(''); p.box.ask.field.value = 'a new draft'; p.box.ask.field.dispatch('input'); }],
  ];
  for (const [what, act] of CASES) {
    const p = pocket();
    p.box.open(A1);
    await act(p);
    const said = p.line();
    for (const spent of [{ searches: 2, pages: 2 }, { searches: 3, pages: 4 }]) p.box.follow({ ...A1, spent });
    const acts = rowActs(p);
    eq([acts.at(-1)?.getAttribute('data-action'), acts.at(-1)?.getAttribute('aria-label') ?? acts.at(-1)?.textContent],
      ['cancel', what === 'a sentence of the page' ? 'Cancel research' : NAME], `B2, ${what}: the focus task's Cancel, last`);
    if (what !== 'a sentence of the page') eq(p.line(), said, `M1, ${what}: the poll replaces nothing`);
    eq(acts.filter((n) => n.getAttribute('data-action') === 'cancel').length, 1, `${what}: one Cancel`);
    acts.at(-1).dispatch('click');
    eq(p.calls.act.at(-1), ['cancel', 'A'], `${what}: it cancels the focus task`);
  }
  // while a second question is in flight, the earlier task's Cancel stays and cancels it
  const f = pocket();
  f.box.open(A1);
  let release;
  f.answer(() => new Promise((r) => { release = r; }));
  f.box.ask.field.value = 'second'; f.box.ask.field.dispatch('input'); f.box.ask.sendForm.dispatch('submit');
  await tick();
  rowActs(f).find((n) => n.getAttribute('data-action') === 'cancel').dispatch('click');
  eq(f.calls.act.at(-1), ['cancel', 'A'], 'in flight: the earlier task\'s Cancel cancels it');
  release({ kind: 'task', task: { id: 'B' } });
  await tick(); await tick();
  eq(f.box.focused(), 'B', 'the new question is the focus task once accepted');
  // the focus task ends while a message shows: its Cancel goes, the message stays
  const e = pocket();
  e.box.open(A1);
  await e.send('');
  const said = e.line();
  e.box.follow({ ...A1, status: 'cancelled' });
  eq([e.line(), rowActs(e).some((n) => n.getAttribute('data-action') === 'cancel')], [said, false], 'ended under a message: no Cancel, the message stays');
}

{
  // fix round 2, R5: a poll never adopts a task as the focus, nor changes the thread's task: only what the person does
  // (send, open, continue) does (ADR-115 §1)
  const p = pocket();
  for (const status of ['queued', 'reading', 'completed']) p.box.follow({ id: 'other', objective: 'Not asked here', status });
  eq([p.box.focused(), p.box.following(), p.line(), p.box.ask.shown().thread], [null, null, '', null],
    'R5: no focus: a poll\'s rows of a running or ended task adopt nothing and draw nothing');
  p.box.open({ id: 'A', objective: 'What is an okapi?', status: 'reading' });
  const line = p.line();
  p.box.follow({ id: 'other', objective: 'Not asked here', status: 'evaluating' });
  eq([p.box.focused(), p.box.ask.shown().thread.id, p.line()], ['A', 'A', line], 'R5: a focus: a poll of another task changes neither it nor the line');
}

{
  // fix round 2, T1: the card leaves its stage line to the line exactly while the line shows that task's thread
  const p = pocket();
  p.box.open({ id: 'A', objective: 'What is an okapi?', status: 'reading' });
  eq([p.box.saying('A'), p.box.saying('B')], [true, false], 'T1: its thread: the line speaks for A only');
  p.box.say('Evidence review loaded.');
  eq(p.box.saying('A'), false, 'T1: a sentence of the page on the line: it does not');
  p.box.say('');
  eq(p.box.saying('A'), true, 'T1: the sentence gone: it does again');
  await p.send('');
  eq(p.box.saying('A'), false, 'T1: a message: it does not');
}

{
  // RELATIONAL: a conversation reply on Pocket's line, as text with its label; "Look it up" sends the same words for
  // research; "Forget this" forgets the exchange once the person agreed (research-ui.mjs asks), and says so
  const p = pocket();
  p.answer(() => ({ kind: 'talk', said: 'Evening. <b>Long</b> day?', turn: 'dt_9', look_up: 'good evening', asked: 'good evening' }));
  await p.send('good evening');
  eq(p.calls.submit, [{ objective: 'good evening' }], 'no kind and no route: conversation may answer');
  const said = (x) => all(x.doc.body).find((n) => n.getAttribute('class') === 'ask-reply');
  eq([said(p).textContent, p.line()], ['Evening. <b>Long</b> day?', 'Conversation; nothing was looked up'], 'the reply in the bubble as text, its label on the line');
  ok(!all(p.$('researchmsg')).some((n) => n.tagName === 'B'), 'no markup made of the reply');
  p.answer(() => ({ kind: 'task', task: { id: 'task-2' } }));
  const sent = p.calls.submit.length;
  p.press('look-up');
  await tick(); await tick();
  // SEC-02: the question is put in the ask box to check and change first; nothing is sent until Send
  eq([p.calls.submit.length, p.box.ask.field.value], [sent, 'good evening'], 'Look it up: the question waits in the ask box');
  await p.send('good evening');
  eq(p.calls.submit.at(-1), { objective: 'good evening', route: 'research' }, 'its Send: the drafted question, for research');
  p.answer(() => ({ kind: 'talk', said: 'Fine.', turn: 'dt_11', look_up: 'good evening', asked: 'good evening' }));
  await p.send('good evening');
  p.press('look-up');
  await tick(); await tick();
  eq(p.box.ask.field.value, 'good evening', 'drafted again');
  p.answer(() => ({ kind: 'task', task: { id: 'task-4' } }));
  await p.send('My name is Ilvane and I live in Quenby');      // Day 1 review, finding 7: typed over the draft
  eq(p.calls.submit.at(-1), { objective: 'My name is Ilvane and I live in Quenby' }, 'typed over: sent as any message, no route');
  p.answer(() => ({ kind: 'look_up', question: 'age of the bridge', left_out: ['Ilvane'] }));
  await p.send('yes');
  eq(p.box.ask.field.value, 'age of the bridge', '"yes": the offered question is put in the ask box');
  ok(p.line().includes('Ilvane'), 'and the line names what was left out');
  p.answer(() => ({ kind: 'task', task: { id: 'task-3' } }));
  await p.send('age of the bridge');
  eq(p.calls.submit.at(-1), { objective: 'age of the bridge', route: 'research' }, 'its Send is research');
  p.answer(() => ({ kind: 'talk', said: 'Fine.', turn: 'dt_10', look_up: null, asked: 'hi' }));
  await p.send('hi');
  p.forgets(false);
  p.press('forget-talk');
  await tick(); await tick();
  eq([p.calls.forget, said(p).textContent, p.line()], [['dt_10'], 'Fine.', 'Conversation; nothing was looked up'], 'not agreed: the reply stays');
  p.forgets(true);
  p.press('forget-talk');
  await tick(); await tick();
  eq([p.calls.forget, p.line()], [['dt_10', 'dt_10'], A.TEXT.talk.forgotten], 'agreed: forgotten, and said so');
  ok(said(p).hidden && !said(p).textContent, 'nothing of it stays in the bubble');
  p.answer(() => ({ kind: 'talk', said: 'Fine.', turn: 'dt_11', look_up: 'hi', asked: 'hi', read_only: true }));
  await p.send('hi');
  ok(!all(p.$('researchform')).some((n) => n.getAttribute('data-action') === 'forget-talk'), 'read only: no Forget this');
  ok(all(p.$('researchform')).some((n) => n.getAttribute('data-action') === 'look-up'), 'but Look it up (the server offered one)');
}
{
  // the conversation bubble (ADR-149): a finished task this phone asked answers in the bubble, once; a failed one,
  // a task only opened, and a task of another surface do not; a page opened while its question runs follows it again
  const REPORT = { question: 'q', reasoning: { generated_by: 'template' }, answer: [], sources: [] };
  const reply = (p) => all(p.doc.body).find((x) => x.getAttribute('class') === 'ask-reply');
  const p = pocket();
  await p.send('How long is the Varnel River?');
  p.box.follow({ id: 'task-1', status: 'completed', objective: 'How long is the Varnel River?', report: REPORT });
  ok(reply(p) && !reply(p).hidden && reply(p).textContent.length > 0, 'a finished question: the reply in the bubble');
  const said = reply(p).textContent;
  p.box.follow({ id: 'task-1', status: 'completed', objective: 'How long is the Varnel River?', report: REPORT });
  eq(reply(p).textContent, said, 'answered once');
  eq([P.answerable({ id: 'a', status: 'completed', report: REPORT }), P.answerable({ id: 'a', status: 'completed' }),
    P.answerable({ id: 'a', status: 'partial', report: REPORT }), P.answerable({ id: 'a', status: 'partial', cancel_requested: true, report: REPORT }),
    P.answerable({ id: 'a', status: 'failed', report: REPORT })], [true, false, true, false, false], 'answerable');
  const f = pocket();
  await f.send('What does the Orrin carry?');
  f.box.follow({ id: 'task-1', status: 'failed', objective: 'What does the Orrin carry?' });
  ok(!reply(f) || reply(f).hidden || reply(f).textContent === '', 'failed: no reply');
  ok(f.line().length > 0, 'failed: the line says it');
  const o = pocket();
  o.box.open({ id: 'opened', status: 'completed', objective: 'q', report: REPORT });
  ok(!reply(o) || reply(o).hidden || reply(o).textContent === '', 'an opened report is not an answer of the box');
  eq(P.runningAsked([{ id: 'a', status: 'queued', created: 1 }, { id: 'b', status: 'reading', created: 2 },
    { id: 'c', status: 'reading', created: 3, followed: true }, { id: 'd', status: 'completed', created: 4 }])?.id, 'b',
  'runningAsked: the newest unfinished task of this phone');
  const r = pocket();
  eq(r.box.adopt([{ id: 'run-1', status: 'reading', objective: 'q2', created: 1 }]), 'run-1', 'opened while it runs: followed again');
  eq([r.box.focused(), r.box.following()], ['run-1', 'run-1'], 'it is the focus task, followed');
  r.box.follow({ id: 'run-1', status: 'completed', objective: 'q2', report: REPORT });
  ok(reply(r) && !reply(r).hidden && reply(r).textContent.length > 0, 'and its answer reaches the bubble');
  eq(pocket().box.adopt([]), null, 'nothing runs: nothing taken up');
  // the continuation first (as before the bubble): the running question is only registered; its answer reaches the
  // bubble as a late answer, and the continuation, its offer and the project stay on the line
  const k = pocket();
  eq(k.box.register([{ id: 'run-2', status: 'reading', objective: 'q3', created: 1 }]), 'run-2', 'registered');
  eq(k.box.continuity({ kind: 'which_task', question: 'Which one do you mean?', active_project: 'atlas',
    candidates: [{ id: 'run-2', objective: 'q3' }, { id: 'x', objective: 'q4' }] }, true), true, 'the continuation is offered');
  const before = k.line(), picks = () => all(k.doc.body).filter((x) => x.getAttribute('data-action') === 'choose' && x.getAttribute('data-task') === 'x').length;
  eq([before.includes('Which one do you mean?'), picks(), k.box.focused()], [true, 1, null], 'its line is not drawn');
  // the list says it ended before any poll read it: it is asked for (a few times at most), until its answer is here
  const ended = [{ id: 'run-2', status: 'completed', objective: 'q3' }, { id: 'other', status: 'completed', objective: 'q4' }];
  eq([k.box.unanswered([{ id: 'run-2', status: 'reading' }]), k.box.unanswered(ended)], [[], ['run-2']], 'ended unseen: its report is read');
  k.box.follow({ id: 'run-2', status: 'completed', objective: 'q3', report: REPORT });
  eq(k.box.unanswered(ended), [], 'answered: not read again');
  ok(reply(k) && !reply(k).hidden && reply(k).textContent.length > 0, 'a registered question: its answer reaches the bubble');
  eq([k.line(), picks(), k.box.focused()], [before, 1, null], 'a late answer: the continuation and its candidates stay');
  const u = pocket();
  u.box.follow({ id: 'not-mine', status: 'completed', objective: 'q5', report: REPORT });
  ok(!reply(u) || reply(u).hidden || reply(u).textContent === '', 'a task never asked here: no answer');
  // dictation's words while heard: provisional in the bubble; the voice events are wired
  const d = pocket();
  ok(typeof d.talk.o.onHeard === 'function' && typeof d.talk.o.onSpoken === 'function', 'the voice events are wired');
  d.box.hearing('dictation-1', 'how long');
  ok(all(d.doc.body).some((x) => String(x.getAttribute('class') ?? '').split(' ').includes('ask-you') && x.textContent === 'how long'), 'dictated words in the bubble');
}
{
  // a voice turn about a research task: its report (research_get) reaches the bubble once; unpairing (clear) empties the
  // bubble of the old pairing's questions, replies and buttons (ADR-149)
  const REPORT = { question: 'q', reasoning: { generated_by: 'template' }, answer: [], sources: [] };
  getRow = (id) => ({ id, status: 'completed', objective: 'How long is the Varnel River?', report: REPORT });
  const p = pocket();
  p.talk.o.onSpoken({ turn: 't1', n: 0, text: 'It is 412 km long.', task: 'v1' });
  await tick(); await tick(); await tick();
  eq(p.calls.get, ['v1'], 'the voice turn\'s task is read');
  ok(all(p.$('researchform')).some((n) => n.getAttribute('data-disclosure') === 'full'), 'the voice answer has its fold');
  p.box.clear();
  const reply = all(p.doc.body).find((x) => x.getAttribute('class') === 'ask-reply');
  ok(!reply || reply.hidden || reply.textContent === '', 'unpaired: no reply of the old pairing');
  ok(!all(p.$('researchform')).some((n) => n.getAttribute('data-disclosure') === 'full'), 'unpaired: no button of the old pairing');
  const you = all(p.doc.body).find((x) => String(x.getAttribute('class') ?? '').split(' ').includes('ask-you'));
  ok(!you || you.hidden || you.textContent === '', 'unpaired: no question of the old pairing');
  getRow = (id) => ({ id, status: 'reading' });
}
console.log(`ask pocket check ok (${checks} checks)`);
