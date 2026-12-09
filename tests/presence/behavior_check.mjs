// The behaviour engine under node (docs/presence/MOTION_ENGINE.md §Behaviour engine): events from two readings
// (events.mjs), the director's regions, tables, priority and guards (director.mjs), and the gestures as data played on
// the real motion engine (behavior.mjs). Run by tests/presence/test_behavior_js.py.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { interpret } from '../../src/neuroscifi/presence/web/interpreter.mjs';
import { plan } from '../../src/neuroscifi/presence/web/planner.mjs';
import { MotionEngine, RIG, RIG_TRAVEL, RIG_EYE_TRAVEL } from '../../src/neuroscifi/presence/web/motion.mjs';
import { readingOf, eventsBetween, EVENT_TYPES, EVIDENCE, MEMORY } from '../../src/neuroscifi/presence/web/events.mjs';
import { direct, initialDirection, WORK, GESTURE_FOR, PRIORITY, REFRACTORY_MS, PLAIN } from '../../src/neuroscifi/presence/web/director.mjs';
import { GESTURES, GESTURE_MAX_MS, LEAN_IN, Performer, targetsOf, leanIn, withinRig, eyeRoom, eyeReach,
  eyeLimiter } from '../../src/neuroscifi/presence/web/behavior.mjs';
import { ACTIVITIES, SIZES } from '../../src/neuroscifi/presence/web/contracts.mjs';
import { CANONICAL_NAMES, SYSTEM_NAMES } from '../../src/neuroscifi/presence/web/canonical.mjs';

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; if (process.env.NSF_VERBOSE) console.log(msg); };
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks++; if (process.env.NSF_VERBOSE) console.log(msg); };

// ---- server states (the aggregator's shape, as cognitive_states.json) --------------------------------------------
const cand = (activity, o = {}) => ({ activity, priority: 'foreground', since: 100, task_id: null, concept: null, step: null,
  confidence: 1, detail: null, label: null, origin: 'owner', subsystem: 'web_cortex', category: 'technical', ...o });
const S = (c = cand('idle', { priority: 'idle' }), { open = 0, extra = [] } = {}) => ({ schema: 'nsf.presence.state/1',
  condition: [], interaction: [], intensity: 0.5, sources: {}, signals: { open_questions: open, fresh_questions: open },
  primary: c, activities: [c, ...extra] });
const IDLE = S();
const SEARCH = (task = 't1', index = 1) => S(cand('searching', { task_id: task, step: { index, of: 4 } }));
const READ = (task = 't1') => S(cand('reading', { task_id: task, step: { index: 2, of: 4 } }));
const DONE = (task = 't1', open = 0) => S(cand('responding', { task_id: task, concept: 'achievement', priority: 'communication' }), { open });
const FAIL = (task = 't1') => S(cand('waiting', { task_id: task, concept: 'error', priority: 'user_critical' }));
const ASKING = (open = 1) => S(cand('waiting', { concept: 'asking', priority: 'communication', since: 90 }), { open });
const REST = S(cand('resting', { priority: 'idle' }));
const STREAM = (tokens) => ({ ...S(cand('generating', { subsystem: 'reasoning' })), signals: { open_questions: 0, tokens_30s: tokens } });

const NOW = 1_900_000_000_000;
let seq = 0;
// one reading of the page: the server's state through the interpreter, the channel, the ask box, the voice, a clock
const R = (server, { connection = 'ok', epoch = 1, ask = null, voice = null, now = NOW } = {}) => readingOf({ seq: ++seq, epoch,
  connection, intent: interpret(server, { connection }, now), server, ask, voice, now });
const types = (r) => r.events.map((e) => e.type);
const between = (a, b, mem = []) => eventsBetween(a, b, mem);
// a run of readings: [reading...] -> the events of each step, memory carried
const walk = (readings) => {
  let prev = null, mem = [];
  return readings.map((r) => { const out = eventsBetween(prev, r, mem); prev = r; mem = out.memory; return out.events; });
};

// ---- 1. events --------------------------------------------------------------------------------------------------
eq([...EVENT_TYPES].sort(), Object.keys(EVIDENCE).sort(), 'every event type names its evidence source');
ok(Object.keys(GESTURE_FOR).sort().join() === [...EVENT_TYPES].sort().join(), 'the director has a row for every event type');
{
  // baselines: the first reading, and the first of a new epoch, give no event, whatever they show
  for (const s of [IDLE, SEARCH(), DONE(), FAIL(), ASKING(), REST]) {
    ok(between(null, R(s)).events.length === 0, `the first reading is a baseline (${s.primary.activity}/${s.primary.concept})`);
  }
  const a = R(SEARCH()), b = R(DONE(), { epoch: 2 });
  ok(between(a, b).events.length === 0, 'a new epoch (restart, a hidden page shown again) is a baseline, even when the task finished meanwhile');
  const m = between(a, b).memory;
  ok(between(b, R(DONE(), { epoch: 2 }), m).events.length === 0, 'and what it showed standing never fires later (no settle for an old finish)');
  const f = R(FAIL('t9'));
  const mf = between(null, f).memory;
  ok(between(f, R(FAIL('t9')), mf).events.length === 0, 'a failure already shown at start never fires');
  const st = R(SEARCH('t3', 2));
  ok(!types(between(st, R(SEARCH('t3', 2)), between(null, st).memory)).includes('stage.advanced'), 'a stage shown at start is not an advance');
}
{
  // every type, each with its evidence
  const fire = (a, b, mem) => between(a, b, mem).events;
  const one = (list, type) => list.find((e) => e.type === type);
  const has = (list, type, source) => {
    const e = one(list, type);
    ok(e && e.evidence.source === source && typeof e.evidence.what === 'string' && e.evidence.what.length > 10 && e.key.startsWith(`${type}|`),
      `${type}: fires, with ${source} evidence (${e?.evidence.what})`);
    return e;
  };
  const live = R(IDLE);
  has(fire(live, R(IDLE, { connection: 'disconnected' })), 'connection.lost', 'channel');
  has(fire(R(IDLE, { connection: 'disconnected' }), R(IDLE, { connection: 'retrying' })), 'connection.retrying', 'channel');
  has(fire(R(IDLE, { connection: 'retrying' }), R(IDLE)), 'connection.restored', 'channel');
  has(fire(R(IDLE, { connection: 'disconnected' }), R(IDLE)), 'connection.restored', 'channel');
  ok(fire(R(IDLE, { connection: 'locked' }), R(IDLE)).every((e) => e.type !== 'connection.restored'), 'signed in after locked: not a restore');
  const ch = has(fire(R(IDLE), R(SEARCH())), 'activity.changed', 'server');
  ok(ch.evidence.from === 'idle' && ch.evidence.to === 'searching', 'activity.changed names both activities');
  has(fire(R(IDLE), R(REST)), 'rest.entered', 'server');
  has(fire(R(REST), R(IDLE)), 'rest.left', 'server');
  // the page shows idle for 60 s after the person's click while the server rests: drawn, but no rest event either way
  const local = (interactedAt, now) => readingOf({ seq: ++seq, epoch: 1, connection: 'ok', server: REST, now,
    intent: interpret(REST, { connection: 'ok', interactedAt }, now) });
  const clicked = local(NOW, NOW + 1000), expired = local(NOW, NOW + 61_000);
  ok(clicked.lead.activity === 'idle' && expired.lead.activity === 'resting', 'a click shows idle for 60 s (interpreter)');
  ok(!types(between(R(REST), clicked)).some((t) => t.startsWith('rest.')) && !types(between(clicked, expired)).some((t) => t.startsWith('rest.')),
    'the click and the end of its 60 s are not rest events (the second would come from the clock alone)');
  const adv = has(fire(R(SEARCH('t1', 1)), R(READ('t1'))), 'stage.advanced', 'server');
  ok(adv.task === 't1' && adv.evidence.from === 1 && adv.evidence.to === 2, 'stage.advanced: the task and both stages');
  ok(!types(between(R(SEARCH('t1', 1)), R(READ('t2')))).includes('stage.advanced'), 'another task at a later stage: not an advance');
  ok(!types(between(R(READ('t1')), R(SEARCH('t1', 1)))).includes('stage.advanced'), 'a stage going back: not an advance');
  const queued = R(S(cand('waiting', { task_id: 't4' }))), recovering = R(S(cand('recovering', { task_id: 't4' })));
  ok(queued.lead.step === null && recovering.lead.step === null && recovering.lead.activity === 'recovering', 'queued and recovering readings carry no stage');
  ok(types(between(queued, R(SEARCH('t4', 1)))).includes('stage.advanced'), 'from queued to its first stage: an advance');
  ok(!types(between(recovering, R(SEARCH('t4', 3)))).includes('stage.advanced'), 'from recovering (no stage) to stage 3: nothing known advanced');
  has(fire(R(READ('t1')), R(DONE('t1'))), 'task.finished', 'server');
  has(fire(R(READ('t1')), R(FAIL('t1'))), 'task.failed', 'server');
  ok(!types(between(R(READ('t1')), R(S(cand('responding', { concept: 'achievement', priority: 'communication' }))))).includes('task.finished'),
    'a finished candidate without a task id: no task.finished');
  const q = has(fire(R(IDLE), R(ASKING(1))), 'question.arrived', 'server');
  ok(q.evidence.open === 1, 'question.arrived: the count of open questions');
  has(fire(R(DONE('t1', 0)), R(DONE('t1', 1))), 'question.arrived', 'server');
  has(fire(R(ASKING(1)), R(IDLE)), 'question.cleared', 'server');
  ok(!types(between(R(ASKING(2)), R(ASKING(1)))).includes('question.arrived'), 'one of two questions answered: nothing arrived');
  // the ask box
  const t0 = NOW;
  const typing = { typingSince: t0, stoppedAt: 0, log: [] };
  const quiet = R(IDLE, { now: t0 - 10 });
  has(fire(quiet, R(IDLE, { ask: typing, now: t0 + 100 })), 'typing.started', 'ask');
  const stopped = { ...typing, stoppedAt: t0 + 3000, stopWhy: 'the ask box said the typing stopped' };
  const tStop = has(fire(R(IDLE, { ask: typing, now: t0 + 100 }), R(IDLE, { ask: stopped, now: t0 + 3000 })), 'typing.stopped', 'ask');
  ok(/ask box said/.test(tStop.evidence.what), 'typing.stopped when the ask box says the run ended');
  ok(fire(R(IDLE, { ask: typing, now: t0 + 100 }), R(IDLE, { ask: typing, now: t0 + 60_000 })).length === 0, 'a minute on with nothing said: nothing (no clock on the page)');
  const sent = { ...typing, stoppedAt: t0 + 500, stopWhy: 'the person sent the question', log: [{ seq: 1, kind: 'sent' }] };
  const both = fire(R(IDLE, { ask: typing, now: t0 + 400 }), R(IDLE, { ask: sent, now: t0 + 600 }));
  ok(one(both, 'typing.stopped')?.evidence.what === 'the person sent the question', 'typing.stopped when the question is sent');
  has(both, 'send.started', 'ask');
  const acc = has(fire(R(IDLE, { ask: sent, now: t0 + 600 }), R(IDLE, { ask: { ...sent, log: [...sent.log, { seq: 2, kind: 'accepted', taskId: 'n1' }] }, now: t0 + 900 })), 'task.accepted', 'ask');
  ok(acc.task === 'n1' && /n1/.test(acc.evidence.what), 'task.accepted names the task id the ask box received');
  has(fire(R(IDLE, { ask: sent }), R(IDLE, { ask: { ...sent, log: [...sent.log, { seq: 2, kind: 'refused' }] } })), 'send.refused', 'ask');
  has(fire(R(IDLE, { ask: sent }), R(IDLE, { ask: { ...sent, log: [...sent.log, { seq: 2, kind: 'unsent' }] } })), 'send.failed', 'ask');
  ok(fire(R(IDLE, { ask: sent }), R(IDLE, { ask: { ...sent, log: [...sent.log, { seq: 2, kind: 'accepted', taskId: null }] } })).length === 0, 'accepted without a task id: nothing');
  ok(fire(R(IDLE, { ask: sent }), R(IDLE, { ask: { ...sent, log: [...sent.log, { seq: 2, kind: 'kept' }] } })).length === 0, 'a kind the ask box does not send: nothing');
  // the voice
  has(fire(R(IDLE, { voice: { speaking: false } }), R(IDLE, { voice: { speaking: true } })), 'speech.started', 'voice');
  const talk = walk([R(IDLE, { voice: { speaking: false } }), ...Array.from({ length: 6 }, (_, i) => R(IDLE, { voice: { speaking: true }, now: NOW + i * 300 }))]);
  ok(talk.flat().filter((e) => e.type === 'speech.started').length === 1, 'speech.started once, however many commits the speech lasts');
  ok(fire(R(IDLE, { voice: { speaking: false } }), R(IDLE, { voice: { speaking: true, output_muted: true } })).length === 0, 'muted speech: nothing');
  has(fire(R(IDLE, { voice: { interruptedAt: 0 } }), R(IDLE, { voice: { interruptedAt: NOW + 5 } })), 'speech.interrupted', 'voice');
}
{
  // once per (type, task, value): the same finish read again, or after another reading, plays once
  const ev = walk([R(READ('t1')), R(DONE('t1')), R(DONE('t1')), R(IDLE), R(DONE('t1'))]);
  ok(ev.flat().filter((e) => e.type === 'task.finished').length === 1, 'task.finished once per task, whatever comes between');
  const ev2 = walk([R(READ('t1')), R(DONE('t1')), R(READ('t2')), R(DONE('t2'))]);
  ok(ev2.flat().filter((e) => e.type === 'task.finished').length === 2, 'another task finishing fires again');
  const st = walk([R(SEARCH('t1', 1)), R(READ('t1')), R(SEARCH('t1', 1)), R(READ('t1'))]);
  ok(st.flat().filter((e) => e.type === 'stage.advanced').length === 1, 'a stage advance once per (task, stage)');
  // the memory is bounded and the oldest keys go first
  let mem = [];
  for (let i = 0; i < MEMORY + 10; i++) mem = between(R(READ(`k${i}`)), R(DONE(`k${i}`)), mem).memory;
  ok(mem.length === MEMORY && mem.at(-1) === 'task.finished|k73|' && !mem.includes('task.finished|k0|'), `memory keeps the last ${MEMORY} keys`);
  // only keys that can come again are kept: one holding the commit's number cannot
  const kept = walk([R(IDLE), R(IDLE, { connection: 'disconnected' }), R(IDLE, { connection: 'retrying' }), R(IDLE), R(SEARCH('t5', 1)), R(ASKING(1))]);
  let mm = [], pr = null;
  for (const r of [R(IDLE), R(IDLE, { connection: 'disconnected' }), R(IDLE), R(SEARCH('t5', 1)), R(ASKING(1)), R(IDLE, { ask: { log: [{ seq: 1, kind: 'sent' }] } })]) {
    mm = eventsBetween(pr, r, mm).memory; pr = r;
  }
  ok(kept.flat().length >= 5 && mm.every((k) => /^(stage\.advanced|task\.|typing\.started|speech\.interrupted)\|/.test(k)), `only recurring keys are remembered (${mm.join(', ') || 'none'})`);
}
{
  // nothing from time alone, and "the reading changed" is never an event
  const stream = [];
  for (let i = 0; i < 10; i++) stream.push(R(STREAM(9 * (i + 1)), { now: NOW + i * 333 }));
  ok(walk(stream).every((e) => e.length === 0), 'three readings a second with only the token count changing: no event');
  const same = [];
  for (let i = 0; i < 20; i++) same.push(R(SEARCH('t1', 1), { now: NOW + i * 60_000 }));
  ok(walk(same).every((e) => e.length === 0), 'twenty minutes of the same reading: no event');
  const asked = { typingSince: NOW - 9000, stoppedAt: 0, log: [] };
  ok(walk([R(IDLE, { ask: asked, now: NOW }), R(IDLE, { ask: asked, now: NOW + 60_000 })]).flat().length === 0, 'an old keystroke ages: nothing');
  // a connection outage: a task that finished, a stage passed or a question that came meanwhile is drawn, not announced
  const out = walk([R(READ('t1')), R(READ('t1'), { connection: 'disconnected' }), R(READ('t1'), { connection: 'retrying' }),
    R(DONE('t1', 1)), R(DONE('t1', 1))]);
  eq(out.map((e) => e.map((x) => x.type)), [[], ['connection.lost'], ['connection.retrying'], ['connection.restored'], []],
    'after an outage: restored only; the finish and the question that came meanwhile are not announced late');
  const unk = walk([R(SEARCH('t1', 1)), R(null), R(SEARCH('t1', 3)), R(SEARCH('t1', 3))]);
  ok(unk.flat().length === 0, 'a reading not known (no server state) breaks nothing and announces nothing');
}
{
  // every event type defined is one something sends: each fires among mixed readings (no event without a sender)
  ok(!EVENT_TYPES.some((t) => /^(answer|attention)\./.test(t)), 'no answer or attention events: nothing sends them yet');
  let x = 7;
  const rnd = (n) => { x = (x * 1103515245 + 12345) % 2147483648; return (x >>> 12) % n; };   // a fixed sequence, for coverage only
  const pool = (t) => [IDLE, SEARCH(t, 1), READ(t), DONE(t, 1), FAIL(t), ASKING(1), ASKING(2), REST, STREAM(3), null];
  const conns = ['ok', 'ok', 'ok', 'disconnected', 'retrying', 'locked', 'connecting'];
  const seen = new Set();
  let prev = null, mem = [];
  for (let i = 0; i < 4000; i++) {
    const log = Array.from({ length: rnd(3) }, (_, j) => ({ seq: i * 3 + j, kind: ['sent', 'accepted', 'refused', 'unsent'][rnd(4)], taskId: `x${rnd(5)}` }));
    const r = R(pool(`a${Math.floor(i / 25)}`)[rnd(10)], { connection: conns[rnd(conns.length)], epoch: 1 + (rnd(50) === 0 ? i : 0), now: NOW + i * 400,
      ask: { typingSince: NOW + i * 400 - rnd(3000), stoppedAt: rnd(2) ? NOW + i * 400 : 0, log },
      voice: { speaking: rnd(2) === 1, interruptedAt: rnd(9) === 0 ? i : 0 } });
    const out = eventsBetween(prev, r, mem);
    for (const e of out.events) { seen.add(e.type); ok(e.evidence.source === EVIDENCE[e.type], `${e.type} evidence source`); }
    prev = r; mem = out.memory;
  }
  ok(EVENT_TYPES.every((t) => seen.has(t)), `4000 mixed readings: every type fires among them (missing: ${EVENT_TYPES.filter((t) => !seen.has(t))})`);
}

// ---- 2. the director --------------------------------------------------------------------------------------------
const STATUSES = ['connecting', 'ok', 'retrying', 'disconnected', 'locked'];
const evt = (type, key = `${type}||x`) => ({ type, key, task: null, evidence: { source: EVIDENCE[type], what: `test ${type}` } });
const reading = (activity, { connection = 'ok', typing = false } = {}) => ({ connection, lead: activity === 'unknown' ? null : { activity },
  typing: { active: typing } });
{
  // total and deterministic: every combination of the four regions' inputs and the guards gives a valid output
  const POSTURES = ['upright', 'lean-in'], GAZES = ['free', 'ask', 'none'], IDLES = ['calm', 'attentive', 'busy', 'still', 'none'];
  let n = 0;
  for (const connection of STATUSES) for (const activity of [...ACTIVITIES, 'unknown']) for (const typing of [false, true])
    for (const reduced of [false, true]) for (const dim of [false, true]) for (const ev of [[], [evt('task.accepted')]]) {
      const input = { reading: reading(activity, { connection, typing }), events: ev, reduced, dim, now: 5000 };
      const a = direct(initialDirection(), input), b = direct(initialDirection(), input);
      const v = a.behaviour;
      assert.deepEqual(a, b);
      assert.ok(POSTURES.includes(v.posture) && GAZES.includes(v.gaze) && IDLES.includes(v.idle), JSON.stringify(v));
      assert.ok(['unknown', 'live', 'retrying', 'lost', 'locked'].includes(v.connection) && ['typing', 'listening', 'work', 'none'].includes(v.attention));
      assert.ok(v.gesture === null || (v.gesture.name === 'nod' && v.silenced === null));
      assert.ok(v.gesture !== null || ev.length === 0 || typeof v.silenced === 'string');
      n++;
    }
  ok(n === 5 * 21 * 2 * 2 * 2 * 2, `total and deterministic over ${n} combinations`);
  ok(direct(undefined, {}).behaviour.connection === 'unknown' && direct(null, { reading: 7, events: 'x' }).behaviour.gesture === null, 'nonsense in, a quiet valid output');
}
{
  // every row of the work table
  ok(ACTIVITIES.every((a) => Object.hasOwn(WORK, a)) && Object.keys(WORK).length === ACTIVITIES.length + 1, 'a row for each of the 20 activities and unknown');
  for (const [activity, row] of Object.entries(WORK)) {
    const v = direct(initialDirection(), { reading: reading(activity), now: 0 }).behaviour;
    if (activity === 'unknown') ok(v.silenced === 'unknown' && v.gaze === 'none', 'unknown: silenced, no gaze');
    else {
      eq([v.work, v.posture, v.gaze, v.idle], [activity, row.posture, row.gaze, row.idle], `work ${activity}: ${row.posture}, gaze ${row.gaze}, idle ${row.idle}`);
      const attention = activity === 'listening' ? 'listening' : row.idle === 'busy' ? 'work' : 'none';
      ok(v.attention === attention, `work ${activity}: attention ${attention} (the drawing's own look at its object; nothing moved for it)`);
    }
    const t = direct(initialDirection(), { reading: reading(activity, { typing: true }), now: 0 }).behaviour;
    if (activity !== 'unknown') ok(t.posture === 'lean-in' && t.gaze === 'ask' && t.attention === 'typing', `work ${activity} while typing: lean-in, gaze to the ask box`);
  }
  ok(Object.values(WORK).every((r) => r.posture === 'upright'), 'no held posture belongs to a work state (the drawing carries it)');
  ok(Object.values(WORK).every((r) => r.gaze === 'free' || r.gaze === 'none'), 'no gaze is moved toward the work: the drawing looks at its object');
}
{
  // every row of the gesture table: one event alone
  for (const [type, name] of Object.entries(GESTURE_FOR)) {
    const v = direct(initialDirection(), { reading: reading('resting'), events: [evt(type)], now: 1000 }).behaviour;
    eq(v.gesture?.name ?? null, name, `${type}: ${name ?? 'no gesture'}`);
    if (name) ok(v.gesture.event === type && v.gesture.evidence.what === `test ${type}` && v.gesture.ms === GESTURES[name].ms, `${type}: the gesture carries its event's evidence`);
  }
  ok(Object.values(GESTURE_FOR).every((g) => g === null || Object.hasOwn(GESTURES, g)), 'every named gesture exists');
  eq(PRIORITY.slice(0, 6), ['task.failed', 'task.finished', 'question.arrived', 'connection.restored', 'task.accepted', 'stage.advanced'], 'A6 order first');
  ok(Object.entries(GESTURE_FOR).filter(([, g]) => g).every(([t]) => PRIORITY.includes(t)), 'every event with a gesture has a place in the order');
  // priority: of any two events together, the one earlier in the order plays, and only one
  for (let i = 0; i < PRIORITY.length; i++) for (let j = i + 1; j < PRIORITY.length; j++) {
    const v = direct(initialDirection(), { reading: reading('resting'), events: [evt(PRIORITY[j]), evt('activity.changed'), evt(PRIORITY[i])], now: 1000 }).behaviour;
    assert.equal(v.gesture.event, PRIORITY[i]);
    checks++;
  }
  const all = direct(initialDirection(), { reading: reading('idle'), events: EVENT_TYPES.map((t) => evt(t)), now: 1000 }).behaviour;
  ok(all.gesture.event === 'task.failed' && all.gesture.name === 'still', 'every event at once: one gesture, task.failed\'s still beat');
  ok(direct(initialDirection(), { reading: reading('idle'), events: [evt('rest.entered')], now: 1000 }).behaviour.gesture === null,
    'the server rests while the page draws idle (after a click): no doze, the drawing shows no rest');
  // the details panel's words for a gesture: plain, what the figure did and why; no internal name, no task id
  ok(Object.entries(GESTURE_FOR).filter(([, g]) => g).every(([t]) => typeof PLAIN[t] === 'string' && PLAIN[t].length > 10
    && !/[._|]|candidate|nsf:|task [a-z0-9]*\d|\b(rest|task|question|send|speech|connection)\.[a-z]/.test(PLAIN[t])), 'the motion row: plain words for every gesture\'s event');
  ok(!/\b(hop|jump|happy|sad|proud|dejected|start(le)?|surprise|calm)\b/.test(Object.values(PLAIN).join(' ')), 'and no feeling in them');
  ok(direct(initialDirection(), { reading: reading('idle'), events: [evt('activity.changed'), evt('typing.started'), evt('send.started')], now: 1000 }).behaviour.gesture === null,
    'events without a gesture: nothing plays');
}
{
  // guards
  const go = (o) => direct(initialDirection(), { reading: reading('idle'), events: [evt('task.finished')], now: 1000, ...o }).behaviour;
  for (const connection of ['connecting', 'retrying', 'disconnected', 'locked']) {
    const v = go({ reading: reading('idle', { connection }) });
    ok(v.gesture === null && v.silenced === 'connection' && v.posture === 'upright' && v.gaze === 'none', `connection ${connection}: silenced`);
  }
  ok(go({ reading: reading('unknown') }).silenced === 'unknown', 'state unknown: silenced');
  ok(go({ reduced: true }).gesture === null && go({ reduced: true }).silenced === 'reduced', 'reduced motion: silenced');
  ok(go({ dim: true }).gesture === null && go({ dim: true }).silenced === 'dim', 'dim: silenced');
  ok(go({ reduced: true, reading: reading('idle', { typing: true }) }).posture === 'upright', 'reduced motion: no lean-in');
  // refractory: a gesture's length plus 600 ms
  const a = direct(initialDirection(), { reading: reading('idle'), events: [evt('task.accepted')], now: 1000 });
  ok(a.behaviour.gesture.name === 'nod' && a.state.until === 1000 + GESTURES.nod.ms + REFRACTORY_MS, 'a nod, then a refractory time');
  ok(a.behaviour.vitality === 'settling', 'settling while the gesture and its pause last');
  const early = direct(a.state, { reading: reading('idle'), events: [evt('task.finished')], now: 1000 + GESTURES.nod.ms + REFRACTORY_MS - 1 });
  ok(early.behaviour.gesture === null && early.behaviour.silenced === 'refractory' && early.state.until === a.state.until, 'a second gesture inside it: dropped');
  const later = direct(early.state, { reading: reading('idle'), events: [], now: a.state.until + 5 });
  ok(later.behaviour.gesture === null && later.behaviour.vitality === 'awake', 'and not kept for later (no gesture from timing)');
  const next = direct(a.state, { reading: reading('idle'), events: [evt('task.finished')], now: a.state.until });
  ok(next.behaviour.gesture?.name === 'settle', 'at the end of the pause the next event plays');
  ok(direct(initialDirection(), { reading: reading('resting'), now: 0 }).behaviour.vitality === 'resting', 'vitality: resting while the work is resting');
}

// ---- 3. gestures --------------------------------------------------------------------------------------------------
const CH = Object.keys(RIG);
const inside = (t) => CH.every((k) => t[k] >= RIG[k].lo - 1e-9 && t[k] <= RIG[k].hi + 1e-9)
  && Math.hypot(t.shiftX, t.shiftY) <= RIG_TRAVEL + 1e-9 && Math.hypot(t.eyeX, t.eyeY) <= RIG_EYE_TRAVEL + 1e-9;
const REST0 = Object.fromEntries(CH.map((k) => [k, RIG[k].rest]));
const DIRS = Array.from({ length: 16 }, (_, i) => ({ x: Math.cos((i * Math.PI) / 8), y: Math.sin((i * Math.PI) / 8) }));
eq(Object.keys(GESTURES).sort(), ['doze', 'nod', 'perk', 'settle', 'shake', 'still', 'tilt', 'wake', 'yield'], 'the gesture set (no turn: nothing sends its events)');
// the end of a task claims no outcome: settle is a breath out (wider and lower by squash: no lift, no move, no eye
// drop); still moves nothing and holds the idle motion too, its whole length
ok(GESTURES.settle.beats.every((b) => Object.keys(b.to).join() === 'squash' && b.to.squash > 0), 'settle: squash only, wider and lower (no lift, no translation, no eye drop)');
ok(GESTURES.still.beats.every((b) => Object.keys(b.to).length === 0) && JSON.stringify(GESTURES.still.hush) === '[0,700]', 'still: every pose channel at rest, and the idle motion held, for its whole 700 ms');
ok(GESTURES.perk.beats.every((b) => Object.keys(b.to).join() === 'shiftY') && Math.min(...GESTURES.perk.beats.map((b) => b.to.shiftY)) <= -2.5, 'perk: a plain lift (shiftY only), no widened eyes');
ok(GESTURES.shake.beats[0].to.shiftX < -2 && GESTURES.shake.beats[1].to.shiftX > 2 && GESTURES.shake.beats[2].to.shiftX < 0, 'shake: left, right, left');
{
  // shake travels about 8 px each way on a 240 px figure (3.5 units or more), as long as before (larger, not faster)
  const s = stage();
  s.p.play('shake');
  let lo = 0, hi = 0;
  for (let t = 0; t < 700; t += 1000 / 60) { s.run(1000 / 60); const v = s.e.rig.shiftX.v; if (t < 220) lo = Math.min(lo, v); else if (t < 460) hi = Math.max(hi, v); }
  ok(lo <= -3.5 && hi >= 3.5 && GESTURES.shake.ms === 600, `shake: ${(-lo * 240 / 112).toFixed(1)} px left, ${(hi * 240 / 112).toFixed(1)} px right at 240 px, in 600 ms`);
}
{
  // wake: the first frame drawn after it starts has the eyes shut
  const s = stage();
  s.run(100);
  s.p.play('wake');
  s.run(1000 / 60);
  ok(s.e.rig.eyeOpen.v < 0.05, `wake: the first frame has the eyes shut (${s.e.rig.eyeOpen.v.toFixed(3)})`);
}
ok(GESTURES.yield.beats[0].to.eyeOpen === -1 && GESTURES.yield.beats.slice(1).every((b) => Object.keys(b.to).length === 0) && GESTURES.yield.hush[1] === 400,
  'yield: one blink, then held still for 400 ms (no widened eyes, no recoil)');
ok(GESTURES.wake.beats[0].to.eyeOpen === -1 && GESTURES.wake.beats[1].to.squash < 0 && GESTURES.wake.beats[2].to.squash < 0 && GESTURES.wake.beats[2].to.squash > GESTURES.wake.beats[1].to.squash,
  'wake: the eyes open from shut, a stretch, eased back in two steps');
// each gesture's main movement: a channel (or one direction of it) no other gesture uses (doze, on the resting
// drawing only, is the one exception the lead kept)
const MAIN = { nod: 'shiftY+', perk: 'shiftY-', settle: 'squash+', shake: 'shiftX±', tilt: 'lean+', wake: 'squash-', yield: 'eyeOpen-' };
ok(new Set(Object.values(MAIN)).size === Object.keys(MAIN).length, 'every main movement on its own channel or direction');
for (const [name, m] of Object.entries(MAIN)) {
  const [k, sign] = [m.slice(0, -1), m.at(-1)];
  ok(GESTURES[name].beats.some((b) => (sign === '-' ? b.to[k] < 0 : b.to[k] > 0)), `${name}: its main movement is ${m}`);
}
for (const [name, G] of Object.entries(GESTURES)) {
  ok(G.beats.length === 3, `${name}: three beats (anticipation, action, follow-through)`);
  ok(G.ms === G.beats.reduce((s, b) => s + b.ms, 0) && G.ms <= GESTURE_MAX_MS, `${name}: ${G.ms} ms, at most ${GESTURE_MAX_MS}`);
  ok(G.beats.every((b) => Object.keys(b.to).every((k) => CH.includes(k))), `${name}: rig channels only`);
  ok(G.beats.every((b) => !('eyeOpen' in b.to) || (['wake', 'yield'].includes(name) && b.to.eyeOpen === -1)),
    `${name}: the eyes close only in a blink or a wake, both together and fully (never narrowed, no wink, A4)`);
  ok(G.beats.every((b) => !('eyeWide' in b.to)), `${name}: no widened eyes`);
  for (const d of [null, ...DIRS]) for (const b of G.beats) {
    const raw = { ...REST0 };
    for (const [k, v] of Object.entries(targetsOf(b))) raw[k] += v;
    assert.ok(inside(raw), `${name} beat within limits alone`);
    for (const ph of [0, 1]) {
      const sum = { ...raw };
      for (const [k, v] of Object.entries(leanIn(d ?? { x: 1, y: 0 }, ph))) sum[k] += v;
      assert.ok(inside(withinRig(sum)));
    }
  }
  checks++;
}
ok(Object.keys(GESTURES.tilt.beats[1].to).join() === 'lean', 'tilt is a lean only (A4)');
ok(Object.values(GESTURES).every((G) => !/happy|sad|surpris|curio|proud|feel|emotion|joy/i.test(G.what)), 'gestures are named by function, no feeling');
eq(withinRig({ ...REST0, shiftX: 9, shiftY: 9, lean: 20, squash: -1, eyeX: 3, eyeY: 3, eyeOpen: 2, eyeWide: 1 }).lean, 8, 'withinRig clamps');
ok(inside(withinRig({ ...REST0, shiftX: 9, shiftY: 9, lean: 20, squash: -1, eyeX: 3, eyeY: 3, eyeOpen: 2, eyeWide: 1 })), 'withinRig keeps both travel vectors');

// a fake clock for the performer: timers fire as the frames pass
function stage(concept = 'present', { reduced = false } = {}) {
  const e = new MotionEngine();
  e.reduced = reduced;
  e.setScene(plan({ condition: [], others: [], secondary: [], priority: 'foreground', interaction: [], concept }, { size: 'normal' }), { t: 0, instant: true });
  e.step(1 / 60, 0);
  let now = 0, id = 0;
  const timers = new Map();
  let wakes = 0;
  const p = new Performer(e, { set: (fn, ms) => { timers.set(++id, { fn, at: now + ms }); return id; }, clear: (k) => timers.delete(k) }, () => wakes++);
  const frames = [];
  const run = (ms, h = 1000 / 60) => {
    for (let f = 0; f < Math.round(ms / h); f++) {
      now += h;
      for (const [k, t] of [...timers].sort((a, b) => a[1].at - b[1].at)) if (t.at <= now) { timers.delete(k); t.fn(); }
      e.step(h / 1000, now / 1000);
      frames.push(Object.fromEntries(Object.entries(e.rigState()).map(([k, c]) => [k, c.value])));
    }
  };
  return { e, p, run, frames, timers, wakes: () => wakes, now: () => now };
}
for (const name of Object.keys(GESTURES)) {
  const s = stage();
  s.p.play(name);
  s.run(GESTURES[name].ms + 20);
  ok(s.p.gesture === null && s.timers.size === 0, `${name}: done after ${GESTURES[name].ms} ms, no timer left`);
  ok(s.frames.every(inside), `${name}: every frame within the rig's limits (${s.frames.length} frames)`);
  if (name !== 'still') ok(s.frames.some((f) => CH.some((k) => Math.abs(f[k] - RIG[k].rest) > 0.05)), `${name}: it moves`);
  else ok(s.frames.every((f) => CH.every((k) => f[k] === RIG[k].rest)), 'still: nothing moves');
  s.run(1500);
  ok(CH.every((k) => Math.abs(s.e.rigState()[k].value - RIG[k].rest) < 1e-3), `${name}: back to rest after`);
  ok(s.wakes() >= 4, `${name}: the frame loop is woken at each beat and at the end`);
}
{
  // each gesture moves some point of the figure at least 1.4 units (3 px on a 240 px figure), on a drawing it plays on,
  // measured against the same scene on a second engine in step that plays nothing; still moves nothing of its own
  const base = { condition: [], others: [], secondary: [], priority: 'foreground', interaction: [] };
  const peaks = {};
  for (const name of [...Object.keys(GESTURES), 'lean-in']) {
    const scene = plan({ ...base, concept: { doze: 'resting', yield: 'listening', settle: 'achievement', perk: 'reading' }[name] ?? 'present' }, { size: 'normal' });
    const mk = () => { const e = new MotionEngine(); e.setScene(scene, { t: 0, instant: true }); e.eyeLimit = eyeLimiter(scene); return e; };
    const A = mk(), B = mk();
    let now = 0, id = 0, peak = 0;
    const timers = new Map();
    const p = new Performer(A, { set: (fn, ms) => { timers.set(++id, { fn, at: now + ms }); return id; }, clear: (k) => timers.delete(k) });
    const tick = () => { now += 1000 / 60; for (const [k, t] of [...timers].sort((a, b) => a[1].at - b[1].at)) if (t.at <= now) { timers.delete(k); t.fn(); } A.step(1 / 60, now / 1000); B.step(1 / 60, now / 1000); };
    for (let f = 0; f < 30; f++) tick();
    if (name === 'lean-in') p.setPosture('lean-in', { x: 0, y: 1 }); else p.play(name);
    for (let f = 0; f < 90; f++) {
      tick();
      for (const n of ['body', 'eyeL', 'eyeR']) {
        const a = A.slots.get(n)?.disp, c = B.slots.get(n)?.disp;
        if (a && c) for (let i = 0; i < a.length; i += 2) peak = Math.max(peak, Math.hypot(a[i] - c[i], a[i + 1] - c[i + 1]));
      }
    }
    peaks[name] = peak;
    if (name !== 'still') ok(peak >= 1.4, `${name}: its movement reaches ${(peak * 240 / 112).toFixed(1)} px on a 240 px figure (at least 3)`);
  }
  console.log(`gesture peaks, px at 240: ${Object.entries(peaks).map(([n, v]) => `${n} ${(v * 240 / 112).toFixed(1)}`).join(', ')}`);
  // still holds the idle motion: the outline's flow and the breath stop where they are for its length
  const s = stage('present');
  s.e.activity = 1;
  s.run(800);
  s.p.play('still');
  s.run(50);
  const at = Array.from(s.e.slots.get('body').disp);
  s.run(500);
  const d = Math.max(...Array.from(s.e.slots.get('body').disp, (v, i) => Math.abs(v - at[i])));
  ok(d < 1e-6, `still: nothing moves while it holds, the idle motion included (${d})`);
  s.run(1200);
  ok(Math.max(...Array.from(s.e.slots.get('body').disp, (v, i) => Math.abs(v - at[i]))) > 1e-3, 'and the idle motion goes on after it');
}
{
  // what the performer asks is inside the rig's limits whatever posture and gesture add up to (withinRig)
  for (const name of Object.keys(GESTURES)) for (const d of DIRS) {
    const s = stage();
    s.p.setPosture('lean-in', d);
    s.run(LEAN_IN.eyesFirstMs + 20);
    s.p.play(name);
    for (let i = 0; i < GESTURES[name].beats.length; i++) { assert.ok(inside(s.p.targets()), `${name} on lean-in: beat ${i}`); s.run(GESTURES[name].beats[i].ms); }
  }
  checks++;
}
{
  // when the person stops typing, the eyes go back to the drawn look (in an activity scene: at its object); a still
  // beat holds every channel at rest
  const s = stage('reading');
  s.p.setPosture('lean-in', { x: -1, y: 0 });
  s.run(600);
  ok(s.e.rigState().eyeX.value < -1, 'typing: the eyes toward the ask box');
  s.p.setPosture('upright');
  s.run(1500);
  ok(CH.every((k) => Math.abs(s.e.rigState()[k].value - RIG[k].rest) < 1e-3), 'typing stopped: back to the drawn look, every channel at rest');
  s.p.play('still');
  ok(CH.every((k) => s.p.targets()[k] === RIG[k].rest), 'still: every channel at rest');
}
{
  // the limit on the eyes' travel (the drawn look plus the rig's eye channels and the pointer's gaze, summed by the
  // engine and limited by eyeLimiter) keeps 1.1 units of clear space to the outline at rest, ink to ink, in every
  // direction: checked against a literal 1.08, the rule less the walk's smallest step (0.02 units: between two points
  // it tries, the walk can lose at most that); the drawn frames, with what moves the outline, are eyes_check.mjs. The
  // eyes really move where the room allows; the reach changes smoothly as the pointer turns (at most 0.25 units for a
  // turn of 1°) and has no steps (at most 0.01 units for a turn of 0.02°)
  const FLOOR = 1.08, STEP = 0.25;
  const base = { condition: [], others: [], secondary: [], priority: 'foreground', interaction: [] };
  const NAMES = [...CANONICAL_NAMES, ...SYSTEM_NAMES];
  const rows = [], noEyes = new Set();
  let frames = 0, sizes = 0;
  const reachOf = (scene) => { const e = new MotionEngine(); e.setScene(scene, { t: 0, instant: true }); for (let i = 0; i < 60; i++) e.step(1 / 60, i / 60); return e.env.rb * 0.08; };
  for (const name of NAMES) for (const size of Object.keys(SIZES)) {
    const scene = plan({ ...base, concept: name }, { size });
    if (eyeRoom(scene) === null) { noEyes.add(name); continue; }   // a composition that draws no eyes (responding's line)
    if (scene.slots.eyeL.visible === false) continue;           // the indicator keeps the object alone
    sizes++;
    const lim = eyeLimiter(scene);
    for (let a = 0; a < 360; a += size === 'normal' ? 0.25 : 5) {
      const r = (a * Math.PI) / 180, [x, y] = lim(3 * Math.cos(r), 3 * Math.sin(r));
      assert.ok(eyeRoom(scene, x, y) >= FLOOR && Math.hypot(x, y) <= RIG_EYE_TRAVEL + 1e-9, `${name} ${size}: ${a}° at full offset (${eyeRoom(scene, x, y)})`);
    }
    checks++;
    if (size === 'normal') {
      const R = reachOf(scene), ask = (a) => [R * Math.cos(a), 0.7 * R * Math.sin(a)];   // the pointer at full reach
      let step = 0;
      for (let t = 0; t < 3600; t++) {
        const p0 = lim(...ask((t / 10) * Math.PI / 180)), p1 = lim(...ask(((t + 10) / 10) * Math.PI / 180));
        step = Math.max(step, Math.hypot(p1[0] - p0[0], p1[1] - p0[1]));
      }
      ok(step <= STEP, `${name}: a 1° turn of the pointer moves the eyes at most ${STEP} units (${step.toFixed(3)})`);
      let jump = 0;
      for (let t = 0; t < 18000; t++) {
        const p0 = lim(...ask((t / 50) * Math.PI / 180)), p1 = lim(...ask(((t + 1) / 50) * Math.PI / 180));
        jump = Math.max(jump, Math.hypot(p1[0] - p0[0], p1[1] - p0[1]));
      }
      ok(jump <= 0.01, `${name}: no steps: a 0.02° turn moves the eyes at most 0.01 units (${jump.toFixed(4)})`);
      const cells = [0, 45, 90, 135, 180, 225, 270, 315].map((deg) => {
        const [x, y] = lim(...ask((deg * Math.PI) / 180));
        return [Math.hypot(x, y), eyeRoom(scene, x, y)];
      });
      rows.push({ name, room0: eyeRoom(scene), R, cells, step });
    }
    const e = new MotionEngine();
    e.setScene(scene, { t: 0, instant: true });
    const seen = [];
    e.eyeLimit = (dx, dy) => { const o = lim(dx, dy); seen.push(o); return o; };
    let now = 0, id = 0;
    const timers = new Map();
    const p = new Performer(e, { set: (fn, ms) => { timers.set(++id, { fn, at: now + ms }); return id; }, clear: (k) => timers.delete(k) });
    const run = (ms) => { for (let f = 0; f < ms / (1000 / 60); f++) {
      now += 1000 / 60;
      for (const [k, t] of [...timers].sort((a, b) => a[1].at - b[1].at)) if (t.at <= now) { timers.delete(k); t.fn(); }
      e.step(1 / 60, now / 1000);
    } };
    for (const d of [{ x: 1, y: 0 }, { x: -1, y: 0 }, { x: 0, y: 1 }, { x: 0.7, y: -0.7 }]) {
      e.look(d.x, d.y);
      p.setPosture('lean-in', d);
      run(300);
      p.play(size === 'normal' ? 'shake' : 'wake');
      run(900);
      p.setPosture('upright');
      run(200);
    }
    assert.ok(seen.length > 0 || !e.alive, `${name} ${size}: the engine limited the eyes`);
    for (const [x, y] of seen) assert.ok(eyeRoom(scene, x, y) >= FLOOR, `${name} ${size}: a limited move comes nearer the outline at rest than ${FLOOR} (${x}, ${y})`);
    frames += seen.length;
  }
  ok(NAMES.length >= 23 && rows.length + noEyes.size === NAMES.length && noEyes.size <= 1,
    `the ${NAMES.length} compositions (${rows.length} with eyes, ${[...noEyes].join(', ')} without; ${sizes} scene-sizes, ${frames} eye moves)`);
  // the eyes really move where the room allows: the idle family's eyes are drawn up and right of centre, so left and
  // down they keep the travel they have on living; the activity scenes keep theirs to the right and up-right
  const at = (concept, x, y) => { const s = plan({ ...base, concept }, { size: 'normal' }); return Math.hypot(...eyeLimiter(s)(x, y)); };
  for (const c of ['present', 'asking', 'waiting', 'recovering']) ok(at(c, -3, 0) >= 1.9 && at(c, 0, 3) >= 1.9, `${c}: the eyes travel at least 1.9 units left and down`);
  ok(at('reading', 1.68, 0) >= 1.5 && at('reading', 1.45 * Math.SQRT1_2, -1.45 * Math.SQRT1_2) >= 1.35, 'reading: the pointer gaze right and up-right as on living, within 0.2 units');
  const D = ['right', 'down-right', 'down', 'down-left', 'left', 'up-left', 'up', 'up-right'];
  console.log(`eye travel at the pointer's full reach -> room left (units), and the largest move for a 1° turn:\n${rows.filter((r) => ['present', 'asking', 'waiting', 'recovering', 'error', 'reading', 'working'].includes(r.name))
    .map((r) => `  ${r.name} (drawn ${r.room0.toFixed(2)}, reach ${r.R.toFixed(2)}): ${r.cells.map(([t, m], i) => `${D[i]} ${t.toFixed(2)}->${m.toFixed(2)}`).join(', ')}; step ${r.step.toFixed(3)}`).join('\n')}`);
}
{
  // presence.mjs gives the limit to the engine on every new scene (the browser test reads it on the page)
  const src = readFileSync(new URL('../../src/neuroscifi/presence/web/presence.mjs', import.meta.url), 'utf8');
  ok(/this\.engine\.setScene\(scene[^\n]*\n(?:[^\n]*\n){0,3}\s*this\.engine\.eyeLimit = eyeLimiter\(scene\);/.test(src), 'presence.mjs: every new scene gives its eye limit to the engine');
}
{
  // interrupting changes targets only: no value jumps, speeds carry
  const s = stage();
  s.p.play('settle');
  s.run(200);
  const before = s.frames.at(-1), vel = s.e.rig.shiftY.vel;
  s.p.play('nod');
  ok(s.e.rig.shiftY.vel === vel && s.e.rig.shiftY.v === before.shiftY, 'an interrupting gesture keeps the rig\'s positions and speeds');
  s.run(16.7);
  const dmax = CH.reduce((m, k) => Math.max(m, Math.abs(s.frames.at(-1)[k] - before[k]) / RIG[k].vmax), 0);
  ok(dmax <= 1 / 60 + 1e-9, 'and the next frame moves no faster than each channel\'s speed limit');
  s.run(GESTURES.nod.ms + 30);
  ok(s.p.gesture === null && s.p.played === 2, 'the newer gesture runs its own beats to the end');
}
{
  // lean-in: eyes first, then the lean; back when typing stops
  const s = stage();
  s.p.setPosture('lean-in', { x: -0.8, y: 0.6 });
  s.run(LEAN_IN.eyesFirstMs - 20);
  const r = s.e.rigState();
  ok(r.eyeX.target < -1.5 && r.eyeY.target > 1 && r.lean.target === 0, 'lean-in: the eyes go to the ask box first');
  s.run(600);
  ok(Math.abs(s.e.rigState().lean.value - -0.8 * LEAN_IN.lean) < 0.05 && s.e.rigState().eyeX.value < -1.5, 'then the figure leans toward it, and holds');
  ok(Math.hypot(s.e.rigState().shiftX.value, s.e.rigState().shiftY.value) >= 3 && s.e.rigState().shiftX.value < 0 && s.e.rigState().shiftY.value > 0,
    'and the body moves toward it (3 units or more: 3 px on a 112 px figure), not the eyes only');
  s.p.setPosture('lean-in', { x: -0.8, y: 0.6 });
  ok(s.timers.size === 0, 'the same posture again changes nothing');
  s.p.play('nod');
  s.run(GESTURES.nod.ms + 30);
  ok(Math.abs(s.e.rigState().lean.target - -0.8 * LEAN_IN.lean) < 1e-9, 'a gesture on top of the lean ends on the lean');
  s.p.setPosture('upright');
  s.run(1500);
  ok(CH.every((k) => Math.abs(s.e.rigState()[k].value - RIG[k].rest) < 1e-3), 'typing stops: back to rest');
}
{
  // reduced motion: nothing moves
  const s = stage('present', { reduced: true });
  s.p.setPosture('lean-in', { x: 1, y: 0 });
  for (const name of Object.keys(GESTURES)) { s.p.play(name); s.run(GESTURES[name].ms + 20); }
  ok(s.frames.every((f) => CH.every((k) => f[k] === RIG[k].rest)), 'reduced motion: every gesture and the lean leave the rig at rest');
}

// ---- 4. the documents say what the code does ------------------------------------------------------------------------
{
  // presence.mjs commit(): the facts (the word, the name, the live region) are written before the behaviour step, so a
  // gesture can never delay or change them; the step is the last thing before the panel
  const src = readFileSync(new URL('../../src/neuroscifi/presence/web/presence.mjs', import.meta.url), 'utf8');
  const body = src.slice(src.indexOf('  commit() {'), src.indexOf('  async maybeAskModel('));
  const at = (s) => { const i = body.indexOf(s); assert.ok(i > 0, s); return i; };
  ok(at('this.word.textContent = intent.short;') < at('this.behave(intent);') && at('this.name.textContent') < at('this.behave(intent);')
    && at('this.announcer.say(intent.text') < at('this.behave(intent);') && body.split('this.behave(').length === 2,
  'commit(): the word, the name and the live region are written before behave()');
}
{
  const map = readFileSync(new URL('../../docs/presence/COGNITIVE_STATE_MAPPING.md', import.meta.url), 'utf8');
  const rows = Object.fromEntries([...map.matchAll(/^\| `([a-z]+\.[a-z]+)` \|[^|]*\|[^|]*\| ([^|]+?) \|$/gm)].map((m) => [m[1], m[2]]));
  eq(Object.keys(rows).sort(), [...EVENT_TYPES].sort(), 'COGNITIVE_STATE_MAPPING §Events has a row for every event type');
  for (const [type, g] of Object.entries(GESTURE_FOR)) ok(g ? rows[type] === g : /^none/.test(rows[type]), `the row of ${type} names its gesture (${g ?? 'none'})`);
  for (const [type, src] of Object.entries(EVIDENCE)) ok(new RegExp(`^\\| \`${type.replace('.', '\\.')}\` \\| ${src}:`, 'm').test(map), `the row of ${type} names its evidence source (${src})`);
  const me = readFileSync(new URL('../../docs/presence/MOTION_ENGINE.md', import.meta.url), 'utf8');
  for (const [name, G] of Object.entries(GESTURES)) ok(new RegExp(`^\\| ${name} \\|[^|]+\\| ${G.ms} \\|$`, 'm').test(me), `MOTION_ENGINE lists ${name} at ${G.ms} ms`);
  eq([...me.matchAll(/^(\d)\. ([a-z ]+)$/gm)].slice(0, 6).map((m) => m[2]), PRIORITY.slice(0, 6).map((t) => ({ 'task.failed': 'task failed',
    'task.finished': 'task finished', 'question.arrived': 'question arrived', 'connection.restored': 'connection restored',
    'task.accepted': 'task accepted', 'stage.advanced': 'stage advanced' })[t]), 'MOTION_ENGINE lists the A6 order as the director has it');
}

console.log(`presence behaviour checks passed: ${checks}`);
