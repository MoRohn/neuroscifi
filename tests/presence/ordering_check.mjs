// Presence readings out of order (V1 P-c; the brief's section 6: "demonstrate recovery from dropped, duplicated and
// out-of-order events"). The server numbers each reading (aggregator.py `seq`, rising, the same for the same reading);
// the channel (channel.mjs) applies a reading only when its number is above the last one applied: a lower one is
// stale and an equal one a duplicate, both dropped before the page sees them. Recorded states of a real run
// (fixtures/sequences.json, run_fails) are served by a planted fetch through the real channels and played through the
// page's pipeline (presence.mjs commit without the DOM: interpret -> readingOf -> eventsBetween -> direct). Pocket's
// pace after a send is checked on a fake clock. Run by tests/presence/test_ordering_js.py.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { interpret } from '../../src/neuroscifi/presence/web/interpreter.mjs';
import { readingOf, eventsBetween } from '../../src/neuroscifi/presence/web/events.mjs';
import { direct, initialDirection } from '../../src/neuroscifi/presence/web/director.mjs';

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; };
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks++; };

const listeners = new Map();
globalThis.document = { hidden: false, addEventListener: (t, fn) => listeners.set(t, fn), removeEventListener: (t) => listeners.delete(t) };
const asks = new Set();
globalThis.addEventListener = (type, fn) => { if (type === 'nsf:ask') asks.add(fn); };
globalThis.removeEventListener = (type, fn) => { if (type === 'nsf:ask') asks.delete(fn); };
const tell = (kind) => { for (const fn of [...asks]) fn({ detail: { kind } }); };

let served = [];
let drained = null;
// each planted body once; when none is left the request waits until the channel stops (its abort)
globalThis.fetch = async (url, init = {}) => {
  if (!served.length) {
    if (drained) { const d = drained; drained = null; setTimeout(d, 0); }
    return new Promise((_, reject) => init.signal?.addEventListener('abort', () => reject(new Error('aborted')), { once: true }));
  }
  const body = served.shift();
  return { ok: true, status: 200, json: async () => body };
};
const { ConsoleChannel, PocketChannel, FAST_AFTER_SEND_MS } = await import('../../src/neuroscifi/presence/web/channel.mjs');

const RUN = JSON.parse(readFileSync(new URL('./fixtures/sequences.json', import.meta.url), 'utf8')).run_fails;
// searching (stage 1), reading (stage 2), failed; each with a version (the fixtures keep none) and numbered as the
// server numbers them (rising)
const S = RUN.slice(0, 3).map((x, i) => ({ ...structuredClone(x.state), version: `run${i}`, seq: 1000 + i * 10 }));
const bare = (s) => { const { seq, ...rest } = s; return rest; };   // a reading from a server before seq

// The page: what presence.mjs commit() does with each state the channel hands on (no DOM, no motion engine).
function page() {
  const p = { states: [], events: [], gestures: [], reading: null, memory: [], direction: initialDirection(), n: 0 };
  p.onState = (state) => {
    p.states.push(state);
    const now = RUN[0].now + p.n * 1000;
    const intent = interpret(state, { connection: 'ok' }, now);
    const reading = readingOf({ seq: ++p.n, epoch: 1, connection: 'ok', intent, server: state, now });
    const { events, memory } = eventsBetween(p.reading, reading, p.memory);
    p.reading = reading; p.memory = memory;
    const { state: d, behaviour } = direct(p.direction, { reading, events, now });
    p.direction = d;
    p.events.push(...events.map((e) => `${e.type}${e.task ? `:${e.task}` : ''}`));
    if (behaviour.gesture) p.gestures.push(behaviour.gesture.event);
  };
  return p;
}

async function play(Kind, bodies) {
  const p = page();
  served = bodies.map((b) => structuredClone(b));
  const done = new Promise((resolve) => { drained = resolve; });
  const ch = new Kind({ token: () => 'T', onState: p.onState, onStatus: () => {} });
  ch.pace = () => 0;
  ch.start();
  await done;
  await new Promise((r) => setTimeout(r, 5));
  const kept = ch.version;                 // stop() forgets the version
  ch.stop();
  return { p, ch, kept };
}

const activity = (s) => s.primary.activity;
for (const Kind of [ConsoleChannel, PocketChannel]) {
  const name = Kind.name;
  // in order, every reading once: the control (the guard changes nothing here)
  const inOrder = await play(Kind, [S[0], S[1], S[2]]);
  eq(inOrder.p.states.map(activity), ['searching', 'reading', 'waiting'], `${name}: in order, each reading is applied`);
  ok(inOrder.p.events.includes('stage.advanced:task-1') && inOrder.p.events.includes('task.failed:task-1'), `${name}: in order the stage and the failure are events`);
  const unguarded = await play(Kind, [bare(S[0]), bare(S[1]), bare(S[2])]);
  eq(unguarded.p.events, inOrder.p.events, `${name}: the same events as from readings without numbers (an older server)`);

  // duplicated: each reading twice; the second copy is dropped, nothing fires twice
  const dup = await play(Kind, [S[0], S[0], S[1], S[1], S[2], S[2]]);
  eq(dup.p.states.map((s) => s.seq), [1000, 1010, 1020], `${name}: an equal number is a duplicate, dropped`);
  eq(dup.p.events, inOrder.p.events, `${name}: duplicates add no event`);
  eq(dup.ch.dropped, 3, `${name}: three dropped`);

  // dropped: the middle reading never arrives; the newest is drawn and its failure fires
  const gap = await play(Kind, [S[0], S[2]]);
  eq(gap.p.states.map(activity), ['searching', 'waiting'], `${name}: a dropped reading leaves the newest drawn`);
  ok(gap.p.events.includes('task.failed:task-1'), `${name}: the failure still fires`);

  // out of order: the failure arrives before the reading stage; the late reading is stale and is never applied
  const late = await play(Kind, [S[0], S[2], S[1]]);
  eq(late.p.states.map((s) => s.seq), [1000, 1020], `${name}: a lower number than the last applied is stale, dropped`);
  eq(activity(late.p.states.at(-1)), 'waiting', `${name}: the final state is the newest (the failure)`);
  eq(late.kept, S[2].version, `${name}: the version kept is the newest's`);
  eq(late.p.events, gap.p.events, `${name}: no event from the stale reading (the same events as when it never came)`);
  ok(late.p.events.includes('task.failed:task-1'), `${name}: the failure fired`);
  // the same arrival without numbers: the stale reading would be drawn last (what the numbers prevent)
  const noGuard = await play(Kind, [bare(S[0]), bare(S[2]), bare(S[1])]);
  eq(activity(noGuard.p.states.at(-1)), 'reading', `${name}: without numbers the stale reading would win (the check can fail)`);
  ok(noGuard.p.events.some((e) => e.startsWith('activity.changed')), `${name}: and would fire an event of its own`);
  eq(late.p.gestures, gap.p.gestures, `${name}: no gesture from the stale reading (the same as when it never came)`);
  ok(late.p.gestures.length > 0, `${name}: (a gesture did play for the failure)`);

}

// ---- Pocket's pace after a send (fake clock): fast for FAST_AFTER_SEND_MS after the ask box says sent or accepted
{
  eq(FAST_AFTER_SEND_MS, 30000, 'the window after a send is 30 s');
  let clock = 0;
  const idle = { ...structuredClone(RUN[0].state), primary: { ...RUN[0].state.primary, activity: 'idle' }, version: 'idle', seq: 1 };
  const p = new PocketChannel({ token: () => 'P', onState: () => {}, onStatus: () => {}, now: () => clock });
  p.take(idle);
  eq(p.pace(idle), 10000, 'idle: every 10 s');
  p.start();
  tell('typing');                                  // control: typing is not a send
  eq(p.pace(idle), 10000, 'typing changes nothing');
  clock = 1000;
  tell('sent');
  eq(p.pace(idle), 2000, 'after a send: every 2 s, though the state is idle');
  clock = 1000 + FAST_AFTER_SEND_MS - 1;
  eq(p.pace(idle), 2000, 'still fast at the end of the window');
  clock = 1000 + FAST_AFTER_SEND_MS;
  eq(p.pace(idle), 10000, 'idle pace again after the window');
  tell('accepted');
  eq(p.pace(idle), 2000, 'an accepted task opens the window again');
  p.stop();
  clock = 0;
  const q = new PocketChannel({ token: () => 'P', onState: () => {}, onStatus: () => {}, now: () => clock });
  q.take(idle);
  tell('sent');
  eq(q.pace(idle), 10000, 'a channel not started does not listen');
}

// A task that finishes between two idle polls (the server shows a finish for 8 s, aggregator.py FINISHED_WINDOW): the
// polls are simulated on the fake clock with the channel's own pace; a send wakes the wait (the next poll is then).
function polls(kind) {
  let clock = 0;
  const p = new PocketChannel({ token: () => 'P', onState: () => {}, onStatus: () => {}, now: () => clock });
  p.start();
  const sentAt = 500, finishedAt = 1000;
  const server = (t) => {
    const s = structuredClone(RUN[0].state);
    s.primary = t >= finishedAt && t < finishedAt + 8000 ? { ...s.primary, activity: 'responding', concept: 'achievement' }
      : { ...s.primary, activity: 'idle' };
    s.seq = 10 + t;
    s.version = `v${t >= finishedAt && t < finishedAt + 8000 ? 'done' : 'idle'}${t}`;
    return s;
  };
  const seen = [];
  let sent = false;
  while (clock <= 20000) {
    const body = server(clock);
    p.take(body);
    seen.push([clock, body.primary.concept]);
    let next = clock + p.pace(body);
    if (!sent && sentAt > clock && sentAt < next) { clock = sentAt; tell(kind); sent = true; next = sentAt; }
    clock = next;
  }
  p.stop();
  return seen;
}
const withSend = polls('sent');
ok(withSend.some(([, c]) => c === 'achievement'), 'after a send, the finish between idle polls is seen');
const withoutSend = polls('typing');
ok(!withoutSend.some(([, c]) => c === 'achievement'), 'control: at the idle pace alone the same finish is missed');

// a send wakes a channel that waits out the idle pace (real timers): the next request is at once
{
  let n = 0;
  globalThis.fetch = async () => { n++; return { ok: true, status: 200, json: async () => ({ version: `w${n}`, seq: n, primary: { activity: 'idle' } }) }; };
  const p = new PocketChannel({ token: () => 'P', onState: () => {}, onStatus: () => {} });
  p.start();
  await new Promise((r) => setTimeout(r, 20));
  eq(n, 1, 'one request, then the idle wait');
  tell('sent');
  await new Promise((r) => setTimeout(r, 20));
  eq(n, 2, 'a send ends the wait: one more request at once');
  p.stop();
}

console.log(`presence ordering checks passed (${checks} checks)`);
