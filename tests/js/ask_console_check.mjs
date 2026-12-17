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
// Day 1 package 6 (item 5): the id by which the page reads the reply so far; only a well-formed one is sent
eq(K.requestBody({ text: 'q', saying: 'sabc12345' }), { objective: 'q', mode: 'auto', saying: 'sabc12345' }, 'the reply-so-far id');
eq(K.requestBody({ text: 'q', saying: 'a b' }), { objective: 'q', mode: 'auto' }, 'a malformed id is not sent');
ok(/^[A-Za-z0-9_-]{8,64}$/.test(K.sayingId()) && K.sayingId() !== K.sayingId(), 'a fresh well-formed id for each message');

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
  // timers are kept, never run by themselves: a check that needs the announcement's wait runs them (flush)
  const queued = new Map();
  let next = 0;
  const win = { setTimeout: (fn) => { next += 1; queued.set(next, fn); return next; }, clearTimeout: (id) => queued.delete(id) };
  const flush = () => { for (const [id, fn] of [...queued]) { queued.delete(id); fn(); } };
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
      const a = method === 'POST' && path === '/api/web/tasks' ? answers.post : method === 'GET' ? (typeof answers.get === 'function' ? answers.get(path) : answers.get) : path.endsWith('/resume') ? row({ id: 'n2' }) : {};
      if (a instanceof Error) throw a;
      if (path === '/api/talk' && answers.talk instanceof Error) throw answers.talk;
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
  return { doc, bar, box, ctx, calls, answers, $, send, flush, talk: globalThis.__talk };
}
// Day 1 package 6 (item 5): a message of the automatic choice also carries a fresh reply-so-far id (`saying`), checked
// here and left out of the bodies compared below (before: the body was compared as it was)
const posts = (c) => c.calls.api.filter(([m, p]) => m === 'POST' && p === '/api/web/tasks').map(([, , b]) => {
  const { saying, ...rest } = b;
  ok(saying === undefined ? b.route === 'research' : /^[A-Za-z0-9_-]{8,64}$/.test(saying) && b.route === undefined, 'a reply-so-far id with each message that conversation may answer');
  return rest;
});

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
  // the bubble shows the question (its turn is about this task): the line says the stage's word, not the question again
  eq([c.$('askStatus').textContent, c.box.following()], ['Reading', 'a1b2c3'], 'the poll\'s row: the line follows');
  ok(!all(c.doc.body).some((n) => n.getAttribute('data-action') === 'open'), 'no Open while the bubble holds this task\'s turn');
  c.box.follow(row({ status: 'completed' }));
  // the conversation bubble (transcript plan, package C): the finished answer is the bubble's reply; the line says the
  // task's ending; the poll stops for it; it stays the focus task
  const reply = () => all(c.doc.body).find((x) => x.getAttribute('class') === 'ask-reply');
  // a normal finish whose answer the bubble shows: "Completed" is held (hidden, data-held; said in the fold), not shown
  eq([c.$('askStatus').textContent, c.$('askStatus').hidden, c.$('askStatus').getAttribute('data-held') !== null, c.box.following(), c.box.focused()],
    ['Completed', true, true, null, 'a1b2c3'], 'finished: the line is held while the bubble shows the answer; the poll stops; still the focus');
  ok(reply() && !reply().hidden && reply().textContent.length > 0, 'the bubble shows the reply');
  const said = reply().textContent;
  c.box.follow(row({ status: 'completed' }));
  eq(reply().textContent, said, 'a second row of the same finished task changes nothing (answered once)');
  // DAY1-A04: the screen reader's region ends with the answer; "Completed" never replaces it
  c.flush();
  const say = all(c.doc.body).find((x) => x.getAttribute('class') === 'ask-vh ask-say');
  ok(say.textContent.startsWith(said) && !say.textContent.includes('Completed'), `the last words said are the answer (${say.textContent.slice(0, 60)})`);
}
{
  // a failed task gives the bubble no answer: the line says it failed
  const c = console_();
  await c.send('Is numpy 2.5.5 secure?');
  c.box.follow(row({ status: 'failed', error: 'boom' }));
  const reply = all(c.doc.body).find((x) => x.getAttribute('class') === 'ask-reply');
  ok(!reply || reply.hidden || reply.textContent === '', 'failed: no reply in the bubble');
  ok(c.$('askStatus').textContent.length > 0, 'failed: the line says what happened');
  // a task the person only opened (not asked from the box) never answers in the bubble
  const d = console_();
  d.box.open(row({ id: 'opened', status: 'completed' }), true);
  const r2 = all(d.doc.body).find((x) => x.getAttribute('class') === 'ask-reply');
  ok(!r2 || r2.hidden || r2.textContent === '', 'an opened report is not an answer of the box');
}
{
  // which finished tasks answer in the bubble, and which running task a reloaded page follows again
  eq([K.answerable(row({ status: 'completed' })), K.answerable(row({ status: 'partial' })),
    K.answerable(row({ status: 'partial', cancel_requested: true })), K.answerable(row({ status: 'failed' })),
    K.answerable(row({ status: 'cancelled' })), K.answerable(row({ status: 'reading' })), K.answerable(null)],
  [true, true, false, false, false, false, false], 'answerable: completed, or partial without a Cancel');
  eq(K.runningAsked([row({ id: 'old', status: 'reading', origin: 'console', created_at: '2026-12-15T10:00:00Z' }),
    row({ id: 'new', status: 'queued', origin: 'console', created_at: '2026-12-15T11:00:00Z' }),
    row({ id: 'voice', status: 'reading', origin: 'voice', created_at: '2026-12-15T12:00:00Z' }),
    row({ id: 'done', status: 'completed', origin: 'console', created_at: '2026-12-15T13:00:00Z' })])?.id, 'new',
  'runningAsked: the newest unfinished task of the console');
  eq(K.runningAsked('x'), null, 'runningAsked: nothing from nonsense');
  // a page opened while one runs: the continuation comes first, as before; the running task is only registered (the
  // poll reads it, its line is not drawn), and its answer reaches the bubble as a late answer, the line left as it is
  const rows = [row({ status: 'reading', origin: 'console' })];
  const WHICH = { kind: 'which_task', question: 'Which one do you mean?',
    candidates: [{ id: 'a1b2c3', objective: 'Is numpy 2.5.5 secure?' }, { id: 'other', objective: 'Is pandas 3 out?' }] };
  const c = console_({ get: (path) => (path.startsWith('/api/web/resume') ? WHICH : rows) });
  await c.box.offer();
  const said = c.$('askStatus').textContent;
  ok(said.includes('Which one do you mean?'), 'reloaded: the continuation is said first');
  eq([c.box.focused(), c.box.following(), c.calls.refresh], [null, 'a1b2c3', 1], 'reloaded: the running task is registered, read by the poll');
  c.box.follow(row({ status: 'completed' }));
  const reply = all(c.doc.body).find((x) => x.getAttribute('class') === 'ask-reply');
  ok(reply && !reply.hidden && reply.textContent.length > 0, 'reloaded: its answer reaches the bubble');
  const chosen = () => all(c.doc.body).filter((x) => x.getAttribute('data-action') === 'choose' && x.getAttribute('data-task') === 'other').length;
  eq([c.$('askStatus').textContent, chosen(), c.box.focused(), c.box.following()], [said, 1, null, null],
    'a late answer: the continuation and its candidates stay');
  // no continuation to say: the line follows the running task again
  const n = console_({ get: (path) => (path.startsWith('/api/web/resume') ? { kind: 'resume', card: null, offer: null } : rows) });
  await n.box.offer();
  eq([n.box.focused(), n.box.following(), n.calls.refresh], ['a1b2c3', 'a1b2c3', 1], 'no continuation: the running task is followed again');
}
{
  // voice: the microphone's heard and spoken events reach the bubble; openReport opens the Research page's report
  const c = console_();
  ok(typeof c.talk.o.onHeard === 'function' && typeof c.talk.o.onSpoken === 'function', 'the voice events are wired');
  c.talk.o.onHeard({ utterance: 'u1', text: 'how long is', final: false });
  const you = () => all(c.doc.body).find((x) => String(x.getAttribute('class') ?? '').split(' ').includes('ask-you'));
  ok(you() && you().textContent.includes('how long is'), 'provisional words in the bubble');
  c.talk.o.onHeard({ utterance: 'u1', text: '', final: true });
  ok(!you() || you().hidden || !you().textContent.includes('how long is'), 'an empty final withdraws them');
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
  // the line's actions: Cancel, Resume; no Open while the bubble holds the turn of the question sent (ADR-149)
  const c = console_();
  await c.send('q');
  ok(!all(c.bar).some((n) => n.getAttribute('data-action') === 'open'), 'no Open beside the bubble\'s own question');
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
  const TALKED = { kind: 'talk', said: 'Evening. <b>Long</b> `day`?', label: 'Conversation; nothing was looked up', turn: 'dt_1', look_up: 'good evening' };   // N1: the server's offer
  const c = console_({ status: { config: { enabled: false }, talk: true }, post: TALKED });
  await c.send('good evening');
  eq([posts(c), c.calls.webOff, c.box.following(), c.calls.accepted.length], [[{ objective: 'good evening', mode: 'auto', previous: 'Is numpy 2.5.5 recommended?' }], 0, null, 0],
    'sent with web access off; nothing to follow');
  const bubble = (x, cls) => all(x.bar).find((n) => n.getAttribute('class') === cls);
  eq([bubble(c, 'ask-you').textContent, bubble(c, 'ask-reply').textContent], ['good evening', 'Evening. <b>Long</b> `day`?'], 'the words and the reply in the bubble, as text');
  eq(c.$('askStatus').textContent, 'Conversation; nothing was looked up', 'its label on the line, the reply not said twice');
  ok(!all(c.bar).some((n) => n.tagName === 'B' || n.tagName === 'CODE'), 'no markup and no code span made of the reply');
  const action = (name) => all(c.bar).find((n) => n.getAttribute('data-action') === name);
  eq([action('look-up').textContent, action('forget-talk').textContent, action('forget-talk').getAttribute('data-turn')], ['Look up “good evening”', 'Forget this', 'dt_1'],
    'Look it up (its button says the question it sends: SEC-01) and Forget this, quiet beside it');
  c.answers.post = row();
  c.answers.status = { config: { enabled: true }, talk: true };
  const sent = posts(c).length;
  action('look-up').dispatch('click');
  await tick(); await tick(); await tick();
  // SEC-02: the exact question is shown first and put in the ask box to change; nothing is sent until Send
  eq(c.calls.confirm.at(-1), [A.TEXT.talk.lookTitle, A.TEXT.talk.lookText.replace('{question}', 'good evening').replace('{left}', ''), A.TEXT.talk.lookOk],
    'Look it up shows the question it would send');
  eq([posts(c).length, c.$('askObjective').value], [sent, 'good evening'], 'not sent: the question waits in the ask box');
  await c.send('good evening');
  eq(posts(c).at(-1), { objective: 'good evening', mode: 'auto', previous: 'Is numpy 2.5.5 recommended?', route: 'research' },
    'Send: the drafted question, for research (never conversation, never an action)');
  {
    // Day 1 review, finding 7: words typed over the draft are the person's own message, not the look-up
    const e = console_({ status: { config: { enabled: true }, talk: true }, post: TALKED });
    await e.send('good evening');
    e.answers.post = row();
    all(e.bar).find((n) => n.getAttribute('data-action') === 'look-up').dispatch('click');
    await tick(); await tick(); await tick();
    eq(e.$('askObjective').value, 'good evening', 'drafted');
    await e.send('My name is Ilvane and I live in Quenby');
    eq(posts(e).at(-1), { objective: 'My name is Ilvane and I live in Quenby', mode: 'auto', previous: 'Is numpy 2.5.5 recommended?' },
      'typed over: sent as any message, without route research');
  }
  const d = console_({ status: { config: { enabled: true }, talk: true }, post: { ...TALKED, look_up: 'age of the bridge', left_out: ['Ilvane'] } });
  await d.send('wonder how old that bridge is');
  d.answers.post = row();
  const lookUp = all(d.bar).find((n) => n.getAttribute('data-action') === 'look-up');
  eq([lookUp.getAttribute('data-question'), lookUp.textContent], ['age of the bridge', 'Look up “age of the bridge”'], 'the button carries and says the offered question');
  d.ctx.confirmAction = async (...a) => { d.calls.confirm.push(a); return 'standing'; };    // the owner skips it for good
  lookUp.dispatch('click');
  await tick(); await tick(); await tick();
  ok(d.calls.confirm.at(-1)[1].includes('“age of the bridge”') && d.calls.confirm.at(-1)[1].includes('Ilvane'),
    'the question and the words left out are named');
  eq([posts(d).at(-1).objective, posts(d).at(-1).route], ['age of the bridge', 'research'], 'skipped for good: the offered question is looked up at once');
  const y = console_({ status: { config: { enabled: true }, talk: true }, post: { kind: 'look_up', question: 'age of the bridge', left_out: ['Ilvane'] } });
  await y.send('yes');
  eq(y.$('askObjective').value, 'age of the bridge', '"yes": the offered question is put in the ask box');
  ok(y.$('askStatus').textContent.includes('Ilvane'), 'and the line names what was left out');
  y.answers.post = row();
  await y.send('age of the bridge');
  eq(posts(y).at(-1).route, 'research', 'its Send is research');
  const f = console_({ status: { config: { enabled: true }, talk: true }, post: TALKED });
  await f.send('good evening');
  all(f.bar).find((n) => n.getAttribute('data-action') === 'forget-talk').dispatch('click');
  await tick(); await tick(); await tick();
  eq(f.calls.confirm, [[A.TEXT.talk.forgetTitle, A.TEXT.talk.forgetText, A.TEXT.talk.forgetOk]], 'Forget this asks first');
  eq(f.calls.api.at(-1), ['POST', '/api/talk', { forget: 'dt_1' }], 'then forgets that exchange');
  eq(f.$('askStatus').textContent, A.TEXT.talk.forgotten, 'and says so');
  const g = console_({ status: { config: { enabled: true }, talk: true }, post: TALKED });
  await g.send('good evening');
  g.answers.talk = new Error('busy');
  all(g.bar).find((n) => n.getAttribute('data-action') === 'forget-talk').dispatch('click');
  await tick(); await tick(); await tick();
  eq([g.calls.after.length, bubble(g, 'ask-reply').textContent], [1, 'Evening. <b>Long</b> `day`?'], 'not forgotten: the page says why, the reply stays');
  ok(bubble(f, 'ask-you').hidden && bubble(f, 'ask-reply').hidden && !bubble(f, 'ask-reply').textContent, 'nothing of it stays in the bubble');
}
{
  // Open on a report the person opened (not the bubble's turn): Research with that task; the bubble's "Full report"
  // of a finished answer: Research with its report (openReport)
  const c = console_();
  c.box.open(row({ id: 'x9', status: 'reading' }), true);
  all(c.bar).find((n) => n.getAttribute('data-action') === 'open').dispatch('click');
  await tick(); await tick();
  eq([c.calls.go, c.calls.open], [['research'], ['x9']], 'Open: Research with the task open');
  const d = console_();
  await d.send('q');
  d.box.follow(row({ status: 'completed', result: { question: 'q', answer: [], sources: [] } }));
  const full = all(d.bar).find((n) => n.getAttribute('data-disclosure') === 'full');
  ok(full && full.textContent === 'Full report', 'the fold ends with "Full report"');
  full.dispatch('click');
  await tick(); await tick();
  eq([d.calls.go, d.calls.open], [['research'], ['a1b2c3']], '"Full report": Research with that report');
}
{
  // a voice turn about a research task (voice-client.mjs "spoken" task): its finished report reaches the bubble as a
  // typed question's does, read once; the typed question the line follows stays the line's (ADR-149)
  const REPORT = { question: 'How long is the Varnel River?', answer: [], sources: [] };
  const c = console_({ get: row({ id: 'v1', status: 'completed', objective: 'How long is the Varnel River?', result: REPORT }) });
  await c.send('Is numpy 2.5.5 secure?');
  c.talk.o.onHeard({ utterance: 'u1', text: 'How long is the Varnel River', final: true });
  c.talk.o.onSpoken({ turn: 't1', n: 0, text: 'It is 412 km long.', task: 'v1' });
  await tick(); await tick();
  const gets = c.calls.api.filter(([m, p]) => m === 'GET' && p === '/api/web/tasks/v1');
  eq(gets.length, 1, 'the voice turn\'s task is read at its first sentence');
  c.talk.o.onSpoken({ turn: 't1', n: 1, text: 'More is on screen.', task: 'v1' });
  c.talk.o.onSpoken({ turn: 't2', n: 0, text: 'Again.', task: 'v1' });
  await tick(); await tick();
  eq(c.calls.api.filter(([m, p]) => m === 'GET' && p === '/api/web/tasks/v1').length, 1, 'answered once: not read again');
  eq(c.box.focused(), 'a1b2c3', 'the typed question stays the line\'s focus task');
  const full = all(c.bar).find((n) => n.getAttribute('data-disclosure') === 'full');
  ok(Boolean(full), 'the voice answer has its fold, ending with "Full report"');
  const d = console_();
  d.talk.o.onSpoken({ turn: 't3', n: 0, text: 'Hello.', task: null });
  await tick();
  eq(d.calls.api.filter(([m]) => m === 'GET').length, 0, 'a reply about no task reads nothing');
}
console.log(`ask console check ok (${checks} checks)`);
