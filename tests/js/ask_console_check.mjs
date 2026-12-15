// The console's adapter for the shared ask box (src/neuroscifi/console/web/ask-console.mjs; PRESENCE_ARCHITECTURE.md
// §7.3; package ASK-A) under node, no browser: its stateless mappings (the request body, the server's answers, the
// poll's reason), and mountConsoleAsk in a small fake DOM with the real ask.mjs and ask-state.mjs, a recording
// stand-in for voice-talk.mjs's control and a fake console context. Every request is the automatic choice (the
// owner's words of 2026-12-04: "the 'kind of research' selector should be removed and the model/system should automate
// and select automatically"). Run by tests/console/test_ask_console_js.py.
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { pathToFileURL, fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const WEB = `${ROOT}src/neuroscifi/`;
// The page serves the adapter at /ask-console.mjs, beside /presence/ and /voice/: the same mapping here. The
// microphone is a stand-in that records what the adapter asks of it (voice_talk_check.mjs tests the real one).
const TALK = 'export function mountTalk(parent, o) { const t = globalThis.__talk = { o, held: [], node: parent.ownerDocument.createElement("span"),'
  + ' button: parent.ownerDocument.createElement("button") }; t.node.append(t.button); parent.append(t.node);'
  + ' t.setDisabled = (on) => t.held.push(on); return t; }';
registerHooks({
  resolve(specifier, context, next) {
    if (context.parentURL?.endsWith('/console/web/ask-console.mjs')) {
      if (specifier === './voice/voice-talk.mjs') return { url: `data:text/javascript,${encodeURIComponent(TALK)}`, shortCircuit: true };
      if (specifier.startsWith('./presence/')) return { url: pathToFileURL(`${WEB}presence/web/${specifier.slice(11)}`).href, shortCircuit: true };
    }
    return next(specifier, context);
  },
});
const K = await import('../../src/neuroscifi/console/web/ask-console.mjs');
const A = await import('../../src/neuroscifi/presence/web/ask-state.mjs');

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks += 1; };
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks += 1; };

// ---- 1. the request body: always the automatic choice --------------------------------------------------------------
eq(K.AUTO, 'auto', 'the automatic choice is "auto", what "Choose for me" sent');
eq(K.requestBody({ text: 'Is numpy 2.5.5 recommended?' }), { objective: 'Is numpy 2.5.5 recommended?', mode: 'auto' }, 'a question');
eq(K.requestBody({ text: 'q', disclose: true, previous: 'p', route: 'research' }),
  { objective: 'q', mode: 'auto', authorization: 'owner-approved-disclosure', previous: 'p', route: 'research' }, 'with everything');
eq(K.requestBody({ text: 'q', disclose: 'yes', previous: '', route: 'elsewhere' }), { objective: 'q', mode: 'auto' }, 'only an explicit disclosure, a real previous question, the one route');
ok(!/mode:\s*(?!AUTO)['"`]/.test(K.requestBody.toString()), 'no other kind is written');

// ---- 2. what the server answered ------------------------------------------------------------------------------------
const row = (o = {}) => ({ id: 'a1b2c3', objective: 'Is numpy 2.5.5 recommended?', mode: 'technical', status: 'queued', cancel_requested: 0, ...o });
eq(K.outcomeOf(row()), { kind: 'task', task: row() }, 'a task row');
eq(K.outcomeOf({ kind: 'refused', kinds: ['email'] }), { kind: 'refused', kinds: ['email'] }, 'refused');
eq(K.outcomeOf({ kind: 'refused' }), { kind: 'refused', kinds: [] }, 'refused without kinds');
eq(K.outcomeOf({ kind: 'clarify', clarify: 'Which version?' }), { kind: 'clarify', clarify: 'Which version?' }, 'clarify');
eq(K.outcomeOf({ kind: 'history', topic: 'predictive coding', objective: 'x' }), { kind: 'history', topic: 'predictive coding' }, 'history');
for (const bad of [null, undefined, 7, 'task']) eq(K.outcomeOf(bad), { kind: 'thrown' }, `not an answer: ${String(bad)}`);
class ApiError extends Error { constructor(status, message) { super(message); this.status = status; } }
eq(K.outcomeOfError(new ApiError(503, 'instance busy; retry')), { kind: 'error', status: 503, message: 'instance busy; retry' }, 'the server\'s refusal');
eq(K.outcomeOfError(new ApiError(0, 'Server stopped.')), { kind: 'error', status: 0, message: 'Server stopped.' }, 'the server stopped answering');
for (const bad of [new Error('boom'), null, { status: '500', message: 'x' }, { status: 4.5, message: 'x' }]) eq(K.outcomeOfError(bad), { kind: 'thrown' }, 'the page\'s own error');

// ---- 3. the research poll's reason (ADR-098) ------------------------------------------------------------------------
const base = { token: 't', view: 'presence', hidden: false, offline: false, webOn: true, active: false, asked: null };
eq(K.pollFor(base), null, 'Presence, nothing asked: no poll');
eq(K.pollFor({ ...base, asked: 'a1' }), 'asked', 'Presence while a task the ask box started is unfinished');
eq(K.pollFor({ ...base, view: 'research', active: true }), 'research', 'Research with an active task, as before');
eq(K.pollFor({ ...base, view: 'research', active: true, webOn: false }), null, 'Research with web access off and nothing asked');
eq(K.pollFor({ ...base, view: 'research', asked: 'a1' }), 'asked', 'Research, only the asked task active');
for (const stop of [{ hidden: true }, { token: null }, { hidden: true, offline: true }]) {
  eq(K.pollFor({ ...base, view: 'research', active: true, asked: 'a1', ...stop }), null, `stopped: ${JSON.stringify(stop)}`);
}
// B2 (fix round 1): while the server seems stopped only its status is asked, on any page, so the page finds out by
// itself that it answers again; no task is read meanwhile
for (const at of [{ view: 'research', active: true, asked: 'a1' }, { view: 'presence' }, { view: 'overview', webOn: false }]) {
  eq(K.pollFor({ ...base, ...at, offline: true }), 'back', `offline: the status only (${JSON.stringify(at)})`);
}
eq(K.pollFor({ ...base, hidden: 'yes', asked: 'a1' }), 'asked', 'only an explicit true hides');
eq(K.TERMINAL, ['completed', 'partial', 'failed', 'cancelled'], 'the finished statuses');
eq({ ...K.IDS }, { form: 'askForm', field: 'askObjective', send: 'askBtn', count: 'askCount', status: 'askStatus', disclose: 'askDisclose', discloseRow: 'askDiscloseRow' },
  'the research form\'s ids, askMode gone');

// ---- 4. mountConsoleAsk in a fake DOM -------------------------------------------------------------------------------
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
  focus() { this.ownerDocument.activeElement = this; }
  set textContent(t) { this.replaceChildren(String(t)); }
  get textContent() { return this.childNodes.map((c) => (c.text !== undefined ? c.text : c.textContent)).join(''); }
}
const all = (n) => [n, ...(n.childNodes ?? []).filter((c) => c.tagName).flatMap(all)];
const tick = () => new Promise((r) => setImmediate(r));

function console_(o = {}) {
  const win = { setTimeout: () => 0, clearTimeout() {} };
  const doc = { activeElement: null, defaultView: win };
  doc.createElement = (t) => new Node(t, doc);
  doc.createElementNS = (ns, t) => new Node(t, doc);
  doc.body = new Node('body', doc);
  doc.getElementById = (id) => all(doc.body).find((x) => x.getAttribute('id') === id) ?? null;
  const bar = new Node('div', doc);
  doc.body.append(bar);
  const calls = { api: [], go: [], open: [], webOff: 0, showWebOff: 0, after: [], accepted: [], refresh: 0, confirm: [] };
  const answers = { status: { config: { enabled: true }, worker: { alive: true } }, post: row(), get: row({ status: 'reading' }), ...o };
  const ctx = {
    api: async (method, path, body) => {
      calls.api.push([method, path, body]);
      const a = method === 'POST' && path === '/api/web/tasks' ? answers.post : method === 'GET' ? answers.get : path.endsWith('/resume') ? row({ id: 'n2' }) : {};
      if (a instanceof Error) throw a;
      return a;
    },
    confirmAction: async (title, text, okLabel) => { calls.confirm.push([title, text, okLabel]); return true; },
    webStatus: async () => { if (answers.status instanceof Error) throw answers.status; return answers.status; },
    webOff: () => { calls.webOff += 1; },
    after: (e) => calls.after.push(e),
    accepted: async (t) => { calls.accepted.push(t); },
    previous: () => 'Is numpy 2.5.5 recommended?',
    go: async (id) => { calls.go.push(id); },
    openTask: async (id) => { calls.open.push(id); },
    showWebOff: () => { calls.showWebOff += 1; },
    refresh: () => { calls.refresh += 1; },
    taskOptions: () => ({}),
  };
  const box = K.mountConsoleAsk(bar, ctx);
  const $ = (id) => doc.getElementById(id);
  const send = async (text) => { box.ask.field.value = text; box.ask.field.dispatch('input'); box.ask.sendForm.dispatch('submit'); await tick(); await tick(); };
  return { doc, bar, box, ctx, calls, answers, $, send, talk: globalThis.__talk };
}
const posts = (c) => c.calls.api.filter(([m, p]) => m === 'POST' && p === '/api/web/tasks').map(([, , b]) => b);

{
  // the ids, the microphone in the voice slot, what stays usable while the server is stopped
  const c = console_();
  for (const id of Object.values(K.IDS)) ok(c.$(id), `#${id} is in the page`);
  ok(c.box.ask.slots.voice.contains(c.talk.node) && c.$('askForm').contains(c.talk.button), 'the microphone is in the ask box');
  c.talk.o.onOpenVoice();
  eq(c.calls.go, ['voice'], 'its "open the voice page" is the voice page');
  for (const n of [c.$('askObjective'), c.$('askBtn'), c.$('askDisclose'), c.talk.button]) ok('keep' in n.dataset, `${n.getAttribute('id') ?? 'the microphone'} keeps its own rule while the server is stopped`);
  c.box.setOffline(true);
  c.box.ask.field.value = 'q';
  c.box.ask.field.dispatch('input');
  ok(c.$('askBtn').disabled, 'server stopped: Send cannot work');
  c.box.ask.sendForm.dispatch('submit');
  await tick();
  eq(posts(c), [], 'and nothing is sent');
  c.box.setOffline(false);
  ok(!c.$('askBtn').disabled, 'back: Send works');
}
{
  // a task the server answers already finished (answered from memory): accepted, but nothing to follow
  const c = console_({ post: row({ status: 'completed', result: { memory: { answered_from_memory: true } } }) });
  await c.send('Is numpy 2.5.5 recommended?');
  eq([c.calls.accepted.length, c.box.following()], [1, null], 'finished at once: no poll for it');
}
{
  // a question: the automatic choice, the previous question, accepted, followed until it finishes
  const c = console_();
  await c.send('  Is numpy 2.5.5 secure?  ');
  eq(posts(c), [{ objective: 'Is numpy 2.5.5 secure?', mode: 'auto', previous: 'Is numpy 2.5.5 recommended?' }], 'one request, the automatic choice');
  eq([c.calls.accepted.map((t) => t.id), c.box.following(), c.$('askObjective').value], [['a1b2c3'], 'a1b2c3', ''], 'accepted: followed, the field emptied');
  eq(c.$('askStatus').textContent, A.fromSubmit({ kind: 'task', task: row() }).line, 'today\'s queued sentence');
  eq(c.talk.held, [true, false], 'the microphone is held while the question is sent, then free');
  c.box.follow(row({ id: 'other', status: 'completed' }));
  eq(c.$('askStatus').textContent, A.fromSubmit({ kind: 'task', task: row() }).line, 'another task\'s row does not change the line');
  c.box.follow(row({ status: 'reading' }));
  // LIVING S1: the line is drawn as the thread's sentence (no entity in this page: the stage with its question)
  eq([c.$('askStatus').textContent, c.box.following()], [A.fromTask(row({ status: 'reading' })).thread.named, 'a1b2c3'], 'the poll\'s row: the line follows');
  c.box.follow(row({ status: 'completed' }));
  eq([c.$('askStatus').textContent, c.box.following(), c.box.focused()], [A.fromTask(row({ status: 'completed' })).thread.named, null, 'a1b2c3'],
    'finished: the line says so, and the poll stops for it; it stays the focus task');
}
{
  // LIVING S1, the focus task (V2-3): a report the person opens (chosen) becomes the focus, followed by the poll while
  // it runs; a poll's row only follows the focus task and never makes another the focus (fix round, M1); an ended focus
  // stays until a new question or another task is opened: there is no Dismiss (fix round, M4)
  const c = console_();
  eq(c.box.focused(), null, 'no focus after a load');
  c.box.open(row({ id: 'p1', status: 'reading' }));
  eq([c.box.focused(), c.$('askStatus').textContent], [null, ''], 'M1: the poll of a report nobody opened sets no focus, writes no line');
  c.box.open(row({ id: 'o1', status: 'reading' }), true);
  eq([c.box.focused(), c.box.following(), c.$('askStatus').textContent], ['o1', 'o1', A.fromTask(row({ id: 'o1', status: 'reading' })).thread.named],
    'opened: the focus, followed while it runs');
  c.box.open(row({ id: 'p1', status: 'reading' }));
  eq(c.box.focused(), 'o1', 'M1: another report\'s poll does not take the focus');
  c.box.open(row({ id: 'o1', status: 'completed' }));
  eq([c.box.focused(), c.box.following()], ['o1', null], 'its poll: finished, no longer asked for, still the focus');
  ok(!all(c.bar).some((n) => n.getAttribute('data-action') === 'dismiss'), 'M4: no Dismiss');
  eq(c.$('askStatus').textContent, A.fromTask(row({ id: 'o1', status: 'completed' })).thread.named, 'its ending stays on the line');
  c.box.open(row({ id: 'o2', status: 'queued' }), true);
  eq([c.box.focused(), c.box.following()], ['o2', 'o2'], 'another opened: it is the focus');
  await c.send('q');
  eq(c.box.focused(), 'a1b2c3', 'a new question: the focus');
}
{
  // web access off: nothing is sent; the line says so, with "Turn on web access", which opens Research's switch
  const c = console_({ status: { config: { enabled: false } } });
  await c.send('q');
  eq([posts(c), c.calls.webOff, c.$('askObjective').value], [[], 1, 'q'], 'no request; the draft stays');
  eq(c.$('askStatus').textContent, A.fromSubmit({ kind: 'web-off' }).line, 'today\'s web-off sentence');
  const link = all(c.bar).find((n) => n.getAttribute('data-action') === 'web-on');
  link.dispatch('click');
  await tick();
  eq([c.calls.go, c.calls.showWebOff], [['research'], 1], 'the switch\'s page, then showWebOff');
  // turned off behind the page's back: the server's 409
  const d = console_({ post: new ApiError(409, 'web access is disabled for this individual') });
  await d.send('q');
  eq([d.calls.after.length, d.$('askStatus').textContent], [1, A.fromSubmit({ kind: 'web-off' }).line], 'the 409: the page reacts, the line says web access is off');
  const e = console_({ status: new ApiError(0, 'Server stopped. Restart `nsf console` and open the new URL it prints.') });
  await e.send('q');
  eq([posts(e), e.calls.after.length, e.$('askStatus').textContent], [[], 1, 'Server stopped. Restart nsf console and open the new URL it prints.'], 'the status could not be read: offline');
}
{
  // owner decision D-N7: web access off, but an action may be asked for (a live grant): the question is sent; the
  // server takes an action, and answers anything else with web access's own 409, which says the same as before
  const c = console_({ status: { config: { enabled: false }, actions: true }, post: row({ mode: 'act' }) });
  await c.send('Rename notes.txt to ideas.txt in my workspace');
  eq([posts(c).length, c.calls.webOff, c.calls.accepted.map((t) => t.id), c.box.following()], [1, 0, ['a1b2c3'], 'a1b2c3'],
    'one request; accepted and followed');
  const d = console_({ status: { config: { enabled: false }, actions: true },
    post: new ApiError(409, 'web access is disabled for this individual') });
  await d.send('Where does the okapi live?');
  eq([posts(d).length, d.calls.after.length, d.$('askStatus').textContent], [1, 1, A.fromSubmit({ kind: 'web-off' }).line],
    'not an action: the 409, today\'s web-off sentence');
  const e = console_({ status: { config: { enabled: false }, actions: false } });
  await e.send('q');
  eq([posts(e), e.calls.webOff], [[], 1], 'no action may be asked for: nothing is sent, as before');
}
{
  // refused, then sent anyway after the confirmation: the same automatic choice, with the authorisation
  const c = console_({ post: { kind: 'refused', kinds: ['email'] } });
  await c.send('Ask jo@example.org');
  eq(c.box.following(), null, 'a refusal is no task to follow');
  c.answers.post = row();
  c.$('askDisclose').checked = true;
  c.$('askDisclose').dispatch('change');
  await tick(); await tick(); await tick();
  eq(c.calls.confirm, [[A.disclosure(['email']).title, A.disclosure(['email']).text, A.disclosure(['email']).ok]], 'today\'s confirmation');
  eq(posts(c).at(-1), { objective: 'Ask jo@example.org', mode: 'auto', authorization: 'owner-approved-disclosure', previous: 'Is numpy 2.5.5 recommended?' }, 'sent anyway, once');
  const t = console_({ post: new Error('boom') });
  await t.send('q');
  eq(t.$('askStatus').textContent, A.fromSubmit({ kind: 'thrown' }).line, 'the page\'s own error: today\'s sentence');
  const h = console_({ post: { kind: 'history', topic: 'predictive coding', objective: 'What changed?' } });
  await h.send('What changed?');
  eq([h.calls.accepted.length, h.box.following(), h.$('askObjective').value], [1, null, ''], 'history: accepted (the page opens Research), nothing to follow');
}
{
  // the line's actions: Open, Cancel, Resume
  const c = console_();
  await c.send('q');
  all(c.bar).find((n) => n.getAttribute('data-action') === 'open').dispatch('click');
  await tick(); await tick();
  eq([c.calls.go, c.calls.open], [['research'], ['a1b2c3']], 'Open: Research with the task open');
  all(c.bar).find((n) => n.getAttribute('data-action') === 'cancel').dispatch('click');
  await tick(); await tick(); await tick();
  eq(c.calls.api.filter(([m, p]) => m === 'POST' && p.endsWith('/cancel')).map(([, p]) => p), ['/api/web/tasks/a1b2c3/cancel'], 'Cancel: the task list\'s request');
  ok(c.calls.refresh === 1, 'then the page reads again');
  c.box.follow(row({ status: 'failed', error: 'ConnectionError: x' }));
  all(c.bar).find((n) => n.getAttribute('data-action') === 'resume').dispatch('click');
  await tick(); await tick(); await tick();
  eq([c.calls.api.filter(([, p]) => p.endsWith('/resume')).length, c.box.following()], [1, 'n2'], 'Resume: the new task is followed');
}
{
  // "Research this on the web now": the same request with route research; the owner's draft stays
  const c = console_();
  c.box.ask.setDraft('my draft');
  await c.box.research('predictive coding');
  eq(posts(c), [{ objective: 'predictive coding', mode: 'auto', previous: 'Is numpy 2.5.5 recommended?', route: 'research' }], 'route research');
  eq(c.$('askObjective').value, 'my draft', 'the draft is untouched');
}
{
  // lock: the microphone off through the panel's client, the control held; unlock frees it; a send while locked keeps it held
  const c = console_();
  let off = 0;
  globalThis.window = { __nsfVoice: { client: { micOff: () => { off += 1; } } } };
  c.box.lock();
  eq([off, c.talk.held.at(-1)], [1, true], 'locked: micOff, held');
  await c.send('q');
  eq(c.talk.held.at(-1), true, 'still held after a send while locked');
  c.box.unlock();
  eq(c.talk.held.at(-1), false, 'unlocked: free');
  delete globalThis.window;
  c.box.lock();
  eq(c.talk.held.at(-1), true, 'no voice panel: lock still holds the control');
}
{
  // B1 (fix round 1): from the moment a new question is sent the line is about it. Task A is followed; the follow-up is
  // in flight ("Working…"), then gets a clarifying question back: A's rows change nothing, and A is no longer followed
  const c = console_();
  await c.send('Where does the okapi live?');
  eq(c.box.following(), 'a1b2c3', 'A is followed');
  let answer;
  c.answers.post = new Promise((r) => { answer = r; });
  c.box.ask.field.value = 'Is that version secure?';
  c.box.ask.field.dispatch('input');
  c.box.ask.sendForm.dispatch('submit');
  await tick(); await tick();
  eq([c.$('askStatus').textContent, c.box.following()], ['Working…', null], 'in flight: "Working…", A no longer followed');
  c.box.follow(row({ status: 'reading' }));
  c.box.ask.render(A.fromTask(row({ status: 'reading' }), { app: 'console' }));
  eq(c.$('askStatus').textContent, 'Working…', 'a refresh of A while the new question is in flight changes nothing');
  answer({ kind: 'clarify', clarify: 'Which version do you mean?' });
  await tick(); await tick(); await tick();
  eq(c.$('askStatus').textContent, 'Which version do you mean?', 'the clarifying question');
  for (let n = 0; n < 3; n += 1) c.box.follow(row({ status: 'reading' }));
  // LIVING S1 fix round (B2, M1): the question did not become a task, so A is the focus task again and followed, its
  // rows change the line no more, and its Cancel stays
  eq([c.$('askStatus').textContent, c.box.following()], ['Which version do you mean?', 'a1b2c3'], 'three refreshes of A later: still the question');
  for (const post of [{ kind: 'refused', kinds: ['email'] }, new ApiError(500, 'boom')]) {
    const d = console_();
    await d.send('Where does the okapi live?');
    d.answers.post = post;
    await d.send('again');
    const said = d.$('askStatus').textContent;
    d.box.follow(row({ status: 'reading' }));
    eq([d.$('askStatus').textContent, d.box.following()], [said, 'a1b2c3'], `after ${post.kind ?? post.message}: A's row changes nothing`);
  }
  const w = console_();
  await w.send('Where does the okapi live?');
  w.answers.status = { config: { enabled: false } };
  await w.send('again');
  w.box.follow(row({ status: 'reading' }));
  eq([w.$('askStatus').textContent, w.box.following()], [A.fromSubmit({ kind: 'web-off' }).line, 'a1b2c3'], 'after "web access is off": the same');
  // B6: a followed task that is gone (404) is forgotten; another id is not
  const f = console_();
  await f.send('q');
  f.box.forget('other');
  eq(f.box.following(), 'a1b2c3', 'forget names the task it forgets');
  f.box.forget('a1b2c3');
  eq(f.box.following(), null, 'forgotten');
}
{
  // LIVING S1 fix round, M1 and B2: report A open and running (the person opened it), then a Send whose answer is a
  // message: the clarifying question, an error, web access off, the stored answer. The poll of A's open report
  // (loadTask -> open) replaces none of them and makes nothing else the focus; A's Cancel stays beside each message,
  // named with A's question, and it cancels A
  const POSTS = [[{ kind: 'clarify', clarify: 'Which version do you mean?' }, 'the clarifying question'],
    [new ApiError(429, 'Too many questions at once.'), 'an error'], [null, 'web access off'],
    [{ kind: 'history', topic: 'predictive coding', objective: 'What changed?' }, 'the stored answer']];
  for (const [post, what] of POSTS) {
    const c = console_();
    c.box.open(row({ id: 'A', objective: 'Where does the okapi live?', status: 'reading', stages_done: ['discovering'] }), true);
    if (post === null) c.answers.status = { config: { enabled: false } }; else c.answers.post = post;
    await c.send('a second question');
    const said = c.$('askStatus').textContent;
    ok(said && !said.startsWith('Reading'), `${what}: on the line`);
    for (const status of ['reading', 'evaluating']) c.box.open(row({ id: 'A', objective: 'Where does the okapi live?', status, stages_done: ['discovering'] }));
    eq([c.$('askStatus').textContent, c.box.focused()], [said, 'A'], `M1, ${what}: the poll of the open report replaces nothing`);
    const kept = all(c.bar).filter((n) => n.getAttribute('data-action') === 'cancel' && n.parentNode?.getAttribute?.('class') === 'ask-actions');
    eq(kept.map((n) => n.getAttribute('aria-label')), ['Cancel · “Where does the okapi live?”'], `B2, ${what}: A's Cancel beside the message`);
    if (post === null) ok(all(c.bar).some((n) => n.getAttribute('data-action') === 'web-on'), 'web access off: its action stays too');
    kept[0].dispatch('click');
    await tick(); await tick();
    ok(c.calls.api.some(([m, path]) => m === 'POST' && path === '/api/web/tasks/A/cancel'), `${what}: it cancels A`);
  }
  // B2, the other messages of the ask box: an empty Send, a refusal (private details), a failure, a throw, typing after
  // a message, and a Send in flight: A's Cancel stays, last, and cancels A
  const CASES = [
    ['an empty Send', async (c) => { await c.send(''); }],
    ['a refusal', async (c) => { c.answers.post = { kind: 'refused', kinds: ['email'] }; await c.send('mail jo@example.org'); }],
    ['a failure', async (c) => { c.answers.post = new ApiError(500, 'boom'); await c.send('again'); }],
    ['a throw', async (c) => { c.answers.post = new Error('x'); await c.send('again'); }],
    ['typing after a message', async (c) => { await c.send(''); c.box.ask.field.value = 'a draft'; c.box.ask.field.dispatch('input'); }],
    ['a Send in flight', async (c) => { c.answers.post = new Promise(() => {}); c.box.ask.field.value = 'q2'; c.box.ask.field.dispatch('input'); c.box.ask.sendForm.dispatch('submit'); await tick(); await tick(); }],
  ];
  for (const [what, act] of CASES) {
    const c = console_();
    c.box.open(row({ id: 'A', objective: 'Where does the okapi live?', status: 'reading' }), true);
    await act(c);
    const kept = all(c.bar).filter((n) => n.getAttribute('data-action') === 'cancel' && n.parentNode?.getAttribute?.('class') === 'ask-actions');
    eq(kept.length, 1, `B2, ${what}: one Cancel`);
    ok(kept[0] === all(c.bar).filter((n) => n.parentNode?.getAttribute?.('class') === 'ask-actions').at(-1), `B2, ${what}: last`);
    kept[0].dispatch('click');
    await tick(); await tick();
    ok(c.calls.api.some(([m, path]) => m === 'POST' && path === '/api/web/tasks/A/cancel'), `B2, ${what}: it cancels A`);
  }
  // A ends while a message shows: its Cancel goes, the message stays
  const e = console_();
  e.box.open(row({ id: 'A', status: 'reading' }), true);
  e.answers.post = { kind: 'clarify', clarify: 'Which?' };
  await e.send('again');
  e.box.open(row({ id: 'A', status: 'cancelled' }));
  eq([e.$('askStatus').textContent, all(e.bar).some((n) => n.getAttribute('data-action') === 'cancel')], ['Which?', false], 'A ended: no Cancel, the question stays');
}
{
  // B6: "Research this on the web now" goes through the ask box: busy while in flight (another Send waits), and a
  // refusal opens its box for that question (not the draft), which sends it anyway with route research
  const c = console_();
  c.box.ask.setDraft('my draft');
  let answer;
  c.answers.post = new Promise((r) => { answer = r; });
  const going = c.box.research('What did jo@example.org write?');
  await tick(); await tick();
  ok(c.box.ask.busy && c.$('askBtn').disabled && c.talk.held.at(-1) === true, 'in flight: busy, Send and the microphone held');
  c.box.ask.sendForm.dispatch('submit');
  await tick();
  eq(posts(c).length, 1, 'a Send meanwhile sends nothing');
  answer({ kind: 'refused', kinds: ['email'] });
  await going; await tick();
  eq([c.$('askDiscloseRow').hidden, c.$('askObjective').value, c.$('askObjective').getAttribute('aria-invalid')], [false, 'my draft', null],
    'refused: the box shows; the draft stays and is not marked');
  eq(c.talk.held.at(-1), false, 'the microphone is free again');
  c.answers.post = row();
  c.$('askDisclose').checked = true;
  c.$('askDisclose').dispatch('change');
  await tick(); await tick(); await tick();
  eq(posts(c).at(-1), { objective: 'What did jo@example.org write?', mode: 'auto', authorization: 'owner-approved-disclosure', previous: 'Is numpy 2.5.5 recommended?', route: 'research' },
    'ticked and confirmed: that question, sent anyway, with route research');
  eq(c.$('askObjective').value, 'my draft', 'the draft is still there');
}
{
  // B6: lock() does not wait for micOff(): its failure is not an unhandled rejection; micOff is called at once
  const c = console_();
  let unhandled = 0, called = 0;
  const count = () => { unhandled += 1; };
  process.on('unhandledRejection', count);
  globalThis.window = { __nsfVoice: { client: { micOff: () => { called += 1; return Promise.reject(new Error('gone')); } } } };
  c.box.lock();
  eq(called, 1, 'micOff called in the same turn (its synchronous step cancels a start in flight)');
  await tick(); await tick();
  globalThis.window = { __nsfVoice: { client: { micOff: () => { throw new Error('at once'); } } } };
  c.box.lock();
  await tick(); await tick();
  delete globalThis.window;
  process.off('unhandledRejection', count);
  eq([unhandled, c.talk.held.at(-1)], [0, true], 'no unhandled rejection; the control held');
}
{
  // no request ever carries a kind other than the automatic choice
  const every = [];
  for (const post of [row(), { kind: 'refused', kinds: ['email'] }, { kind: 'clarify', clarify: 'Which?' }]) {
    const c = console_({ post });
    await c.send('q');
    every.push(...posts(c));
  }
  ok(every.length === 3 && every.every((b) => b.mode === 'auto'), 'every body says auto');
}

{
  // fix round 2, T1: the line speaks for a task (the report then leaves its status word to it) exactly while it shows
  // that task's thread: not under a message, not for another task
  const c = console_();
  c.box.open(row({ id: 'A', objective: 'Where does the okapi live?', status: 'reading' }), true);
  eq([c.box.saying('A'), c.box.saying('B')], [true, false], 'T1: its thread on the line: it speaks for A only');
  await c.send('');
  eq(c.box.saying('A'), false, 'T1: a message on the line: it speaks for no task');
  c.box.open(row({ id: 'B', objective: 'Why?', status: 'queued' }), true);
  eq([c.box.saying('A'), c.box.saying('B')], [false, true], 'T1: another task opened: it speaks for that one');
}

{
  // RELATIONAL: a conversation reply is said in the answer place as text, with its label; nothing is followed. "Look it
  // up" asks the same question for research; "Forget this" asks first, then forgets the exchange. With web access off
  // and conversation able to answer (status.talk), the message is sent
  const TALKED = { kind: 'talk', said: 'Evening. <b>Long</b> `day`?', label: 'Conversation; nothing was looked up', turn: 'dt_1', look_up: null };
  const c = console_({ status: { config: { enabled: false }, talk: true }, post: TALKED });
  await c.send('good evening');
  eq([posts(c), c.calls.webOff, c.box.following(), c.calls.accepted.length], [[{ objective: 'good evening', mode: 'auto', previous: 'Is numpy 2.5.5 recommended?' }], 0, null, 0],
    'sent with web access off; nothing to follow');
  eq(c.$('askStatus').textContent, 'Evening. <b>Long</b> `day`? · Conversation; nothing was looked up', 'the reply as text, with its label');
  ok(!all(c.$('askStatus')).some((n) => n.tagName === 'B' || n.tagName === 'CODE'), 'no markup and no code span made of the reply');
  const action = (name) => all(c.bar).find((n) => n.getAttribute('data-action') === name);
  eq([action('look-up').textContent, action('forget-talk').textContent, action('forget-talk').getAttribute('data-turn')], ['Look it up', 'Forget this', 'dt_1'],
    'Look it up and Forget this, quiet beside it');
  c.answers.post = row();
  c.answers.status = { config: { enabled: true }, talk: true };
  action('look-up').dispatch('click');
  await tick(); await tick(); await tick();
  eq(posts(c).at(-1), { objective: 'good evening', mode: 'auto', previous: 'Is numpy 2.5.5 recommended?', route: 'research' }, 'Look it up: the same words, for research');
  const d = console_({ status: { config: { enabled: true }, talk: true }, post: { ...TALKED, look_up: 'age of the bridge' } });
  await d.send('wonder how old that bridge is');
  d.answers.post = row();
  all(d.bar).find((n) => n.getAttribute('data-action') === 'look-up').dispatch('click');
  await tick(); await tick(); await tick();
  eq(posts(d).at(-1).objective, 'age of the bridge', 'an offered question is the one looked up');
  const f = console_({ status: { config: { enabled: true }, talk: true }, post: TALKED });
  await f.send('good evening');
  all(f.bar).find((n) => n.getAttribute('data-action') === 'forget-talk').dispatch('click');
  await tick(); await tick(); await tick();
  eq(f.calls.confirm, [[A.TEXT.talk.forgetTitle, A.TEXT.talk.forgetText, A.TEXT.talk.forgetOk]], 'Forget this asks first');
  eq(f.calls.api.at(-1), ['POST', '/api/talk', { forget: 'dt_1' }], 'then forgets that exchange');
  eq(f.$('askStatus').textContent, A.TEXT.talk.forgotten, 'and says so');
}
console.log(`ask console check ok (${checks} checks)`);
