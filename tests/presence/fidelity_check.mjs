// State fidelity: recorded sequences of real Presence states (tests/presence/fixtures/sequences.json, made by the real
// aggregator: sequence_fixtures.py) played through the whole client pipeline that presence.mjs commit() runs:
// interpret -> planKey/plan -> the motion engine, and readingOf -> eventsBetween -> direct -> the performer on the rig.
// The browser's own signals are added here as the page gets them: the channel's status and epoch (a reconnect, a
// hidden tab), the ask box's nsf:ask records, the clock. For each step: what is drawn (concept and word), which
// gesture played and from which event, and, for each gesture, that the same sequence without its cause plays nothing.
// Run by tests/presence/test_behavior_js.py.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { interpret } from '../../src/neuroscifi/presence/web/interpreter.mjs';
import { plan, planKey } from '../../src/neuroscifi/presence/web/planner.mjs';
import { MotionEngine, RIG, RIG_TRAVEL, RIG_EYE_TRAVEL } from '../../src/neuroscifi/presence/web/motion.mjs';
import { readingOf, eventsBetween } from '../../src/neuroscifi/presence/web/events.mjs';
import { direct, initialDirection } from '../../src/neuroscifi/presence/web/director.mjs';
import { Performer, eyeLimiter, eyeRoom } from '../../src/neuroscifi/presence/web/behavior.mjs';
import { Announcer, urgency } from '../../src/neuroscifi/presence/web/a11y.mjs';

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; if (process.env.NSF_VERBOSE) console.log(msg); };
const SEQ = JSON.parse(readFileSync(new URL('./fixtures/sequences.json', import.meta.url), 'utf8'));
const CH = Object.keys(RIG);
const inside = (f) => CH.every((k) => f[k] >= RIG[k].lo - 1e-9 && f[k] <= RIG[k].hi + 1e-9)
  && Math.hypot(f.shiftX, f.shiftY) <= RIG_TRAVEL + 1e-9 && Math.hypot(f.eyeX, f.eyeY) <= RIG_EYE_TRAVEL + 1e-9;

// One page: presence.mjs's commit without the DOM. Timers and frames run on the page's own clock.
class Page {
  constructor({ reduced = false } = {}) {
    this.engine = new MotionEngine();
    this.engine.reduced = reduced;
    this.now = 0; this.timers = new Map(); this.id = 0;
    this.performer = new Performer(this.engine, { set: (fn, ms) => { this.timers.set(++this.id, { fn, at: this.now + ms }); return this.id; },
      clear: (k) => this.timers.delete(k) });
    this.connection = 'ok'; this.epoch = 1;
    this.ask = { typingSince: 0, stoppedAt: 0, stopWhy: null, log: [], seq: 0 };
    this.reading = null; this.memory = []; this.direction = initialDirection(); this.sig = null; this.seq = 0;
    this.frames = []; this.server = null;
  }

  advance(to) {   // frames at 60 Hz up to `to` (at most the last 3 s of a long gap: nothing moves longer than that)
    if (!this.now) { this.now = to; return; }
    let t = Math.max(this.now, to - 3000);
    for (const [k, x] of this.timers) if (x.at < t) { this.timers.delete(k); x.fn(); }
    this.now = t;
    while (this.now + 1000 / 60 <= to) {
      this.now += 1000 / 60;
      for (const [k, x] of [...this.timers].sort((a, b) => a[1].at - b[1].at)) if (x.at <= this.now) { this.timers.delete(k); x.fn(); }
      if (this.engine.scene) this.engine.step(1 / 60, this.now / 1000);
      this.frames.push(Object.fromEntries(Object.entries(this.engine.rigState()).map(([k, c]) => [k, c.value])));
    }
    this.now = to;
  }

  tell(kind, taskId = null, now = this.now) {   // the ask box's nsf:ask (transitions only), as presence.mjs askEvent keeps it
    const a = this.ask;
    const typing = a.typingSince > a.stoppedAt;
    if (kind === 'typing' && !typing) a.typingSince = now;
    if ((kind === 'stopped' || kind === 'sent') && typing) { a.stoppedAt = now; a.stopWhy = kind === 'sent' ? 'the person sent the question' : 'the ask box said the typing stopped'; }
    if (['sent', 'accepted', 'refused', 'unsent'].includes(kind)) a.log.push({ seq: ++a.seq, kind, taskId });
  }

  commit(server, now) {
    this.advance(now);
    if (server !== undefined) this.server = server;
    const intent = interpret(this.server, { connection: this.connection }, now);
    const sig = planKey(intent);
    if (sig !== this.sig) {
      this.sig = sig;
      this.scene = plan(intent);
      this.engine.setScene(this.scene, { t: now / 1000, instant: !this.engine.scene || this.engine.reduced });
      this.engine.eyeLimit = eyeLimiter(this.scene);
    }
    this.engine.dim = intent.concept === 'disconnected' || !!intent.unknown;
    const reading = readingOf({ seq: ++this.seq, epoch: this.epoch, connection: this.connection, intent, server: this.server,
      ask: this.ask, now });
    const { events, memory } = eventsBetween(this.reading, reading, this.memory);
    this.reading = reading; this.memory = memory;
    const { state, behaviour } = direct(this.direction, { reading, events, reduced: this.engine.reduced, dim: this.engine.dim, now });
    this.direction = state;
    if (this.engine.reduced) this.performer.stop();
    else {
      this.performer.setPosture(behaviour.posture === 'lean-in' ? 'lean-in' : 'upright', { x: 0, y: 1 });
      if (behaviour.gesture) this.performer.play(behaviour.gesture.name);
    }
    return { concept: this.scene.concept, short: intent.short, events: events.map((e) => e.type), behaviour,
      gesture: behaviour.gesture?.name ?? null, cause: behaviour.gesture?.event ?? null, evidence: behaviour.gesture?.evidence ?? null,
      ring: this.scene.slots.m0?.anims?.some((a) => a.k === 'spin') ?? false };
  }
}

// A script: steps of { at: fixture index or null (the same server state), dt: ms after the fixture's time, do: (page) }
// expect: { concept, short, gesture, cause }. run() plays it and checks every step; it returns the step results.
function run(name, steps, { reduced = false } = {}) {
  const seq = SEQ[name];
  const page = new Page({ reduced });
  const out = [];
  let last = seq[0].now;
  for (const s of steps) {
    const now = (s.at === null || s.at === undefined ? last : seq[s.at].now) + (s.dt ?? 0);
    last = now;
    page.advance(now);
    s.do?.(page, now);
    out.push({ ...page.commit(s.at === null || s.at === undefined ? undefined : seq[s.at].state, now), label: s.label ?? seq[s.at]?.note });
  }
  ok(page.frames.every(inside), `${name}: every frame within the rig's limits (${page.frames.length} frames)`);
  return out;
}
function expect(name, steps, results) {
  results.forEach((r, i) => {
    const e = steps[i].expect ?? {};
    const tag = `${name} #${i} (${r.label})`;
    if ('concept' in e) ok(r.concept === e.concept, `${tag}: draws ${e.concept} (got ${r.concept})`);
    if ('short' in e) ok(r.short === e.short, `${tag}: says "${e.short}" (got "${r.short}")`);
    if ('ring' in e) ok(r.ring === e.ring, `${tag}: the broken ring ${e.ring ? 'turns' : 'stands still'}`);
    ok(r.gesture === (e.gesture ?? null), `${tag}: gesture ${e.gesture ?? 'none'} (got ${r.gesture} from ${r.cause})`);
    if (e.gesture) ok(r.cause === e.cause && typeof r.evidence?.what === 'string' && r.evidence.what.length > 10, `${tag}: caused by ${e.cause}: ${r.evidence?.what}`);
    if (e.posture) ok(r.behaviour.posture === e.posture, `${tag}: posture ${e.posture}`);
  });
  // without its cause, nothing: each step that played a gesture, replaced by the step before it (the same reading
  // again, no new act of the person), plays nothing
  steps.forEach((s, i) => {
    if (!s.expect?.gesture || i === 0) return;
    const control = steps.map((x, j) => (j === i ? { ...steps[i - 1], dt: (steps[i - 1].dt ?? 0) + 1, do: undefined, expect: {} } : x));
    const r = run(name, control.slice(0, i + 1));
    ok(r[i].gesture === null, `${name} #${i} without its cause (${s.expect.cause}): nothing plays`);
  });
}
const play = (name, steps, opts) => { const r = run(name, steps, opts); expect(name, steps, r); return r; };

// 1. a question typed, sent and accepted, its four stages, a streamed answer, finished with its question
const RUN = [
  { at: 0, label: 'queued, before the person types (baseline)', dt: -3000, expect: { concept: 'waiting', gesture: null } },
  { at: 0, dt: -2500, label: 'the person types', do: (p, now) => p.tell('typing', null, now), expect: { posture: 'lean-in', gesture: null } },
  { at: 0, dt: -1000, label: 'sent, task-1 accepted', do: (p, now) => { p.tell('sent', null, now); p.tell('accepted', 'task-1', now); },
    expect: { gesture: 'nod', cause: 'task.accepted', posture: 'upright' } },
  { at: 0, expect: { concept: 'waiting', short: 'Waiting', gesture: null } },
  { at: 1, expect: { concept: 'researching', short: 'Searching for sources', gesture: 'perk', cause: 'stage.advanced' } },
  { at: 2, expect: { concept: 'reading', gesture: 'perk', cause: 'stage.advanced' } },
  { at: 3, expect: { concept: 'evaluating evidence', gesture: 'perk', cause: 'stage.advanced' } },
  { at: 4, expect: { concept: 'responding', short: 'Writing a response', gesture: 'perk', cause: 'stage.advanced' } },
  ...[5, 6, 7, 8, 9, 10].map((at) => ({ at, expect: { concept: 'responding', gesture: null } })),
  { at: 11, label: 'finished with its question: the question leads', expect: { concept: 'asking', short: 'Waiting for your answer', gesture: 'tilt', cause: 'question.arrived' } },
  { at: 12, expect: { concept: 'asking', gesture: null } },
  { at: 13, expect: { concept: 'asking', short: 'Waiting for your answer', gesture: null } },
  { at: 14, expect: { concept: 'asking', gesture: null } },
];
const runOut = play('run_to_finish', RUN);
ok(runOut[2].events.includes('typing.stopped') && runOut[2].events.includes('send.started'), 'sent: typing stopped and the send started, one gesture (nod)');
ok(!runOut.flatMap((r) => r.events).includes('task.finished'), 'a finish that never leads (its question does) is not marked: drawn among the activities, no settle');
// question accepted before the run's first reading changes anything: the step before typing is the baseline
{
  // typing ends when the ask box says so (its own clock, ask_check.mjs); the page keeps no clock of its own for it
  const steps = [{ at: 0, dt: -9000 }, { at: 0, dt: -8000, do: (p, now) => p.tell('typing', null, now), expect: { posture: 'lean-in' } },
    { at: 0, dt: -2000, label: 'six seconds on, nothing said', expect: { posture: 'lean-in' } },
    { at: 0, dt: -1500, label: 'the ask box said stopped', do: (p, now) => p.tell('stopped', null, now), expect: { posture: 'upright' } }];
  const r = play('run_to_finish', steps);
  ok(r[3].events.includes('typing.stopped') && r[3].behaviour.gaze !== 'ask', 'typing.stopped when the ask box says so; gaze back');
}

// 2. three readings a second with no real change: a streamed model call
play('stream_only', SEQ.stream_only.map((_, at) => ({ at, expect: { concept: 'responding', short: 'Writing a response', gesture: null } })));

// 3. a tab hidden and shown: the run finished while the page could not see; the reading after it is a baseline
{
  const steps = [{ at: 4, expect: { concept: 'responding' } },
    { at: 11, label: 'shown again after the finish (a new epoch)', do: (p) => { p.epoch++; }, expect: { concept: 'asking', short: 'Waiting for your answer', gesture: null } },
    { at: 12, expect: { gesture: null } }, { at: 13, expect: { concept: 'asking', gesture: null } }];
  play('run_to_finish', steps);
}

// 4. a reconnect: lost, a retry in flight (the ring turns), lost again, a retry that succeeds
{
  const steps = [{ at: 1, expect: { concept: 'researching' } },
    { at: 1, dt: 500, label: 'lost', do: (p) => { p.connection = 'disconnected'; }, expect: { concept: 'disconnected', short: 'Not connected', ring: false, gesture: null } },
    { at: 1, dt: 1500, label: 'a retry in flight', do: (p) => { p.connection = 'retrying'; }, expect: { concept: 'disconnected', short: 'Reconnecting…', ring: true, gesture: null } },
    { at: 1, dt: 2500, label: 'it failed: between attempts', do: (p) => { p.connection = 'disconnected'; }, expect: { short: 'Not connected', ring: false, gesture: null } },
    { at: 1, dt: 4500, label: 'the next retry', do: (p) => { p.connection = 'retrying'; }, expect: { ring: true, gesture: null } },
    { at: 3, label: 'restored, the run two stages on', do: (p) => { p.connection = 'ok'; }, expect: { concept: 'evaluating evidence', gesture: 'wake', cause: 'connection.restored' } },
    { at: 4, expect: { gesture: 'perk', cause: 'stage.advanced' } }];
  play('run_to_finish', steps);
  // restored with the run finished meanwhile: what came is drawn, not announced (no tilt); restored wakes
  play('run_to_finish', [{ at: 4 }, { at: 4, dt: 500, do: (p) => { p.connection = 'disconnected'; } },
    { at: 11, do: (p) => { p.connection = 'ok'; }, expect: { concept: 'asking', gesture: 'wake', cause: 'connection.restored' } },
    { at: 12, expect: { gesture: null } }]);
}

// 5. a refused question and one that could not be sent: the drawing stays; a shake
{
  const steps = [{ at: 0 }, { at: 0, dt: 300, do: (p, now) => p.tell('typing', null, now) },
    { at: 0, dt: 900, label: 'refused: private details', do: (p, now) => { p.tell('sent', null, now); p.tell('refused', null, now); },
      expect: { concept: 'present', gesture: 'shake', cause: 'send.refused' } },
    { at: 0, dt: 4000, label: 'could not be sent', do: (p, now) => { p.tell('sent', null, now); p.tell('unsent', null, now); }, expect: { gesture: 'shake', cause: 'send.failed' } }];
  play('question_arrives', steps);
}

// 6. a failed task, and a failure inside another run's finished window (the tablet observation of the V0 baseline)
play('run_fails', [{ at: 0, expect: { concept: 'researching' } }, { at: 1, expect: { concept: 'reading', gesture: 'perk', cause: 'stage.advanced' } },
  { at: 2, expect: { concept: 'error', short: 'A task failed', gesture: 'still', cause: 'task.failed' } }, { at: 3, expect: { concept: 'error', gesture: null } }]);
play('finish_then_fail', [{ at: 0, expect: { concept: 'researching' } },
  { at: 1, expect: { concept: 'achievement', short: 'Finished', gesture: 'settle', cause: 'task.finished' } },
  { at: 2, label: 'a second run searches inside the window: the finish still leads (aggregator priority)', expect: { concept: 'achievement', gesture: null } },
  { at: 3, expect: { concept: 'error', short: 'A task failed', gesture: 'still', cause: 'task.failed' } },
  { at: 4, expect: { concept: 'error', gesture: null } }]);

// 7. a question for the person, answered; rest
play('question_arrives', [{ at: 0, expect: { concept: 'present' } },
  { at: 1, expect: { concept: 'asking', short: 'Waiting for your answer', gesture: 'tilt', cause: 'question.arrived' } },
  { at: 2, expect: { gesture: null } }, { at: 3, expect: { concept: 'present', gesture: null } }]);
play('rest', [{ at: 0, expect: { concept: 'present' } }, { at: 1, expect: { concept: 'resting', gesture: 'doze', cause: 'rest.entered' } },
  { at: 2, expect: { concept: 'resting', gesture: null } }]);

// 8. reduced motion: the same sequences draw the same, and no gesture plays
for (const [name, steps] of [['run_to_finish', RUN]]) {
  const a = run(name, steps), b = run(name, steps, { reduced: true });
  ok(a.every((r, i) => r.concept === b[i].concept && r.short === b[i].short), `${name}: reduced motion draws and says the same`);
  ok(b.every((r) => r.gesture === null), `${name}: reduced motion plays no gesture`);
  ok(a.filter((r) => r.gesture).length >= 6, `${name}: (with motion: ${a.filter((r) => r.gesture).length} gestures)`);
  ok(a.every((r, i) => r.short === b[i].short && r.concept === b[i].concept), `${name}: a gesture never changes the word or the drawing`);
}

// 8b. attention to the work is the drawing's own: in the reading scene the eyes are drawn looking at the pages. The
// person types: the eyes go to the ask box; typing stops: back to the drawn look (every channel at rest); at every
// frame within the eye rule (the drawn look plus the offset, limited by eyeLimiter as presence.mjs sets it)
{
  const page = new Page();
  const seq = SEQ.run_to_finish;
  page.commit(seq[1].state, seq[1].now);
  const r = page.commit(seq[2].state, seq[2].now);
  ok(r.concept === 'reading' && r.behaviour.attention === 'work' && r.behaviour.gaze === 'free', 'reading: attention to the work, nothing moved for it');
  const seen = [];
  const limit = page.engine.eyeLimit;
  page.engine.eyeLimit = (dx, dy) => { const o = limit(dx, dy); seen.push(o); return o; };
  page.tell('typing', null, seq[2].now + 100);
  const t = page.commit(undefined, seq[2].now + 150);
  page.advance(seq[2].now + 900);
  ok(t.behaviour.posture === 'lean-in' && seen.some(([, y]) => y > 0.5), `typing: the eyes toward the ask box (${seen.at(-1)?.map((v) => v.toFixed(2))} units)`);
  page.tell('stopped', null, seq[2].now + 1000);
  const u = page.commit(undefined, seq[2].now + 1050);
  page.advance(seq[2].now + 3000);
  const rig = page.engine.rigState();
  ok(u.behaviour.posture === 'upright' && ['eyeX', 'eyeY', 'lean'].every((k) => Math.abs(rig[k].value) < 0.02), 'typing stopped: back to the drawn look');
  ok(seen.length > 0 && seen.every(([x, y]) => eyeRoom(page.scene, x, y) >= 1.08), `at every frame within the eye rule (${seen.length} frames)`);
  ok(page.frames.every(inside), 'within the rig');
}

// 9. the console's live text after a quick change (the V0 observation "Planning" while held at Reading): the live
// region follows the state within the announcer's minimum gap, by design; the word and the drawing change at once
{
  const realNow = Date.now, realSet = globalThis.setTimeout;
  let now = 0;
  const timers = [];
  Date.now = () => now;
  globalThis.setTimeout = (fn, ms) => { timers.push({ fn, at: now + ms }); return timers.length; };
  try {
    const polite = { textContent: '' }, assertive = { textContent: '' };
    const an = new Announcer(polite, assertive);
    const tick = (to) => { now = to; for (const t of timers.splice(0)) if (t.at <= now) t.fn(); else timers.push(t); };
    now = 100_000;
    an.say('Searching for sources.'); tick(100_000);
    tick(120_000); an.say('Planning (step 1 of 4).'); tick(120_000);
    tick(120_400); an.say('Reading sources (step 2 of 4).');
    tick(121_200);
    ok(polite.textContent === 'Planning (step 1 of 4).', 'within 1.5 s of "Planning" the live region still says it (the V0 sample)');
    tick(121_500);
    ok(polite.textContent === 'Reading sources (step 2 of 4).', 'and says "Reading" at the end of the gap: a lag by design, not a stale reading');
  } finally { Date.now = realNow; globalThis.setTimeout = realSet; }
}

// 10. DAY1-A03: with questions waiting, only a new question interrupts a screen reader; the research steps beside it
// ("Also: …") are said politely, and a new question waiting for the gap keeps its interruption
{
  const realNow = Date.now, realSet = globalThis.setTimeout;
  let now = 0;
  const timers = [];
  Date.now = () => now;
  globalThis.setTimeout = (fn, ms) => { timers.push({ fn, at: now + ms }); return timers.length; };
  try {
    const polite = { textContent: '' }, assertive = { textContent: '' }, an = new Announcer(polite, assertive);
    const tick = (to) => { now = to; for (const t of timers.splice(0)) if (t.at <= now) t.fn(); else timers.push(t); };
    const asking = (detail, also) => ({ priority: 'user_critical', concept: 'asking', label: null, detail, text: `Waiting for your answer. ${detail}. Also: ${also}.` });
    let last = null, interrupted = 0, was = '';
    const say = (intent, at) => { const u = urgency(intent, last); last = u.key; an.say(intent.text, { assertive: u.assertive }); tick(at); if (assertive.textContent !== was) { interrupted += assertive.textContent ? 1 : 0; was = assertive.textContent; } };
    now = 200_000;
    say(asking('2 open questions', 'searching for sources'), 200_000);
    for (const [i, step] of ['reading sources', 'responding', 'checking'].entries()) say(asking('2 open questions', step), 202_000 + 2000 * i);
    ok(interrupted === 1, `one research task with questions waiting: the assertive region changes once (${interrupted})`);
    ok(polite.textContent.includes('Also: checking'), 'the steps are said politely');
    say(asking('3 open questions', 'checking'), 210_000);
    ok(interrupted === 2 && assertive.textContent.includes('3 open questions'), 'a new question interrupts');
    const q = asking('4 open questions', 'checking');
    last = urgency(asking('3 open questions', 'checking')).key;
    an.say(q.text, { assertive: urgency(q, last).assertive }); last = urgency(q, last).key;
    const after = asking('4 open questions', 'reading sources');
    an.say(after.text, { assertive: urgency(after, last).assertive });
    tick(212_000);
    ok(assertive.textContent === after.text, 'a new question still waiting for the gap keeps its interruption when the words change again');
    ok(!urgency({ priority: 'foreground', condition: ['error'] }).assertive, 'anything that is not a question is said politely');
  } finally { Date.now = realNow; globalThis.setTimeout = realSet; }
}

console.log(`presence fidelity checks passed: ${checks}`);
