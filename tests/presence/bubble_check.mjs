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
  s = B.answer(s, { taskId: idOf('severe'), facts: facts('severe') });
  const r = M.compose(facts('severe'));
  eq(B.view(s).turn.reply.text, 'The Varnel River is 412 km long. It flows west.', 'a voice turn keeps the spoken words when the answer comes');
  const severe = r.cautions.filter((c) => c.neverFolded).flatMap(F.cautionWords);
  ok(severe.length >= 2, 'the fixture has serious cautions');
  eq(B.view(s).turn.severe, severe, 'every serious caution, in its words, never cut');
  ok(B.view(s).foldable && B.view(s).sources, 'an answer has a fold');
  s = B.heard(s, { utterance: 'u2', text: 'and its source', final: false });
  eq([B.view(s).turn.you.text, B.view(s).turn.reply, B.view(s).earlier.length], ['and its source', null, 1], 'a new utterance: a new turn');
  eq(B.view(s).earlier[0], { seq: 1, question: 'How long is the Varnel River?', reply: 'The Varnel River is 412 km long. It flows west.', taskId: idOf('severe') },
    'the turn before is an earlier turn, with its question, reply and task');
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
  const r = M.compose(facts('severe'));
  eq(kept.childNodes.map((li) => li.textContent), r.cautions.filter((c) => c.neverFolded).flatMap(F.cautionWords), 'the serious cautions in words, outside the fold');
  eq([shown(toggle), toggle.getAttribute('aria-expanded'), toggle.getAttribute('aria-controls'), toggle.getAttribute('aria-label'), shown(details)],
    [true, 'false', details.getAttribute('id'), 'Show sources and details', false], 'one icon button, folded, controlling the fold');
  ok(!nodes(details).includes(kept) && !details.contains(kept), 'never-folded words are not in the fold');
  toggle.dispatch('click');
  eq([toggle.getAttribute('aria-expanded'), toggle.getAttribute('aria-label'), shown(details)], ['true', 'Hide sources and details', true], 'unfolded in place');
  const trust = cls(details, 'answertrust');
  eq(trust.map((n) => n.textContent), [r.trust.words], 'the trust line in the fold');
  const full = cls(details, 'answerdisclosure').find((b) => b.getAttribute('data-disclosure') === 'full');
  full.dispatch('click');
  eq(reports, [[idOf('severe'), 'full']], 'Full report asks the page to open it');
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
const src = fs.readFileSync(new URL('../../src/neuroscifi/presence/web/bubble.mjs', import.meta.url), 'utf8');
for (const [re, what] of [[/innerHTML|outerHTML|insertAdjacentHTML/, 'markup'], [/\bdocument\.|\bwindow\.|globalThis/, 'the page'], [/localStorage|sessionStorage|indexedDB|fetch\(/, 'storage or the network'], [/Date\.now|Math\.random/, 'a clock or chance']]) {
  ok(!re.test(src.replace(/\/\/[^\n]*/g, '')), `bubble.mjs uses no ${what}`);
}
ok(/^\/\/ The public interface/m.test(src) && /ask\.heard\(\{ utterance, text, final, settled \}\)/.test(src) && /WITHDRAWAL/.test(src) && /`settled`/.test(src) && /ask\.spoken\(\{ turn, n, text \}\)/.test(src)
  && /ask\.answer\(\{ taskId, facts \}\)/.test(src) && /openReport\(taskId/.test(src), 'its head documents the public interface');
console.log(`bubble checks passed (${checks} checks)`);
