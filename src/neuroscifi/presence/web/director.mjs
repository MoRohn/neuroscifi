// The director (docs/presence/MOTION_ENGINE.md §Behaviour engine; DESIGN_ENGINE §3.5): a small statechart of our own,
// four parallel regions (connection, work, attention, vitality), and two tables: per work state the posture, gaze and
// idle profile; per event the one gesture it may play. Pure: the same state and inputs give the same output; no clock
// of its own (the caller passes `now`), no randomness, no DOM.
//
// What it may never do (the rule above all): play a gesture without an event, or anything that looks like an activity
// the system is not in. Gestures are the expression layer; the composition and the words are the fact layer. Guards
// silence the expression layer while the connection is not live or the state is unknown, under reduced motion,
// while dim, and (gestures only) for REFRACTORY_MS after a gesture. When several events arrive together one gesture
// plays, in PRIORITY order (amendment A6); the others play nothing and are not kept for later (a gesture played late
// would come from timing).
import { GESTURES } from './behavior.mjs';

export const REFRACTORY_MS = 600;   // at least this long between the end of one gesture and the start of the next
const ACTIVITY = ['idle', 'listening', 'interpreting', 'reasoning', 'planning', 'searching', 'reading', 'analyzing',
  'verifying', 'comparing', 'learning', 'consolidating', 'predicting', 'simulating', 'executing', 'generating',
  'responding', 'waiting', 'recovering', 'resting'];

// Per work state. posture: upright in every state (a held posture would be a shape that reduced motion cannot show,
// so the drawing carries the state); gaze: free = the pointer may lead the eyes (attention to the work is the drawing's
// own: in every activity scene the eyes are drawn looking at the object, canonical.mjs); idle: the profile the idle
// variation will use (package L2c; today the life layer's breath and flow follow the real intensity only).
const row = (gaze, idle) => Object.freeze({ posture: 'upright', gaze, idle });
export const WORK = Object.freeze({
  idle: row('free', 'calm'), listening: row('free', 'attentive'), interpreting: row('free', 'attentive'),
  reasoning: row('free', 'busy'), planning: row('free', 'busy'), searching: row('free', 'busy'),
  reading: row('free', 'busy'), analyzing: row('free', 'busy'), verifying: row('free', 'busy'),
  comparing: row('free', 'busy'), learning: row('free', 'busy'), consolidating: row('free', 'busy'),
  predicting: row('free', 'busy'), simulating: row('free', 'busy'), executing: row('free', 'busy'),
  generating: row('free', 'busy'), responding: row('free', 'busy'), waiting: row('free', 'calm'),
  recovering: row('free', 'calm'), resting: row('free', 'still'),
  unknown: Object.freeze({ posture: 'upright', gaze: 'none', idle: 'none' }),
});

// Per event: the gesture it plays, or null (it changes a region only). tilt only for a question that waits for the
// person (A4: a lean, never an eye sign).
export const GESTURE_FOR = Object.freeze({
  'connection.lost': null, 'connection.retrying': null, 'connection.restored': 'wake',
  'activity.changed': null, 'rest.entered': 'doze', 'rest.left': 'wake', 'stage.advanced': 'perk',
  'task.finished': 'settle', 'task.failed': 'still', 'question.arrived': 'tilt', 'question.cleared': null,
  'typing.started': null, 'typing.stopped': null, 'send.started': null, 'task.accepted': 'nod',
  'send.refused': 'shake', 'send.failed': 'shake', 'speech.started': null, 'speech.interrupted': 'yield',
});
// What the details panel says of the last gesture: what the figure did and why, in plain words (no internal names, no
// task ids). The fact itself is always said by the word and the live text; this only names the motion.
export const PLAIN = Object.freeze({
  'connection.restored': 'the eyes open, a stretch: the connection came back',
  'rest.entered': 'a slow sink: it is resting', 'rest.left': 'the eyes open, a stretch: it is no longer resting',
  'stage.advanced': 'a small lift: a task reached its next stage',
  'task.finished': 'wider and lower, then back: a task finished', 'task.failed': 'it held still: a task failed',
  'question.arrived': 'a lean: a question waits for you', 'task.accepted': 'a nod: your question was taken on',
  'send.refused': 'a step left and right: your question was not sent (private details)',
  'send.failed': 'a step left and right: your question could not be sent',
  'speech.interrupted': 'a blink, then held still: you spoke over the answer',
});
// A6's order, then the rest in a fixed order: the first event of a commit in this list plays its gesture.
export const PRIORITY = Object.freeze(['task.failed', 'task.finished', 'question.arrived', 'connection.restored',
  'task.accepted', 'stage.advanced', 'speech.interrupted', 'send.refused', 'send.failed', 'rest.left', 'rest.entered']);

const CONNECTION = Object.freeze({ connecting: 'unknown', ok: 'live', retrying: 'retrying', disconnected: 'lost', locked: 'locked' });

export function initialDirection() {
  return Object.freeze({ connection: 'unknown', work: 'unknown', attention: 'none', vitality: 'awake', until: -Infinity });
}

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

// One step: the regions after this reading and its events, and the behaviour to show.
// Returns { state, behaviour: { connection, work, attention, vitality, posture, gaze, idle, gesture, silenced } },
// gesture: null or { name, event, key, evidence, ms }; silenced: why the expression layer is off, or why a gesture
// due was not played ('refractory'), or null.
export function direct(state, { reading = null, events = [], reduced = false, dim = false, now = 0 } = {}) {
  const was = isObj(state) && Number.isFinite(state.until) ? state : initialDirection();
  const r = isObj(reading) ? reading : null;
  const t = Number.isFinite(now) ? now : 0;
  const connection = Object.hasOwn(CONNECTION, r?.connection) ? CONNECTION[r.connection] : 'unknown';
  const work = r?.lead && ACTIVITY.includes(r.lead.activity) ? r.lead.activity : 'unknown';
  const typing = r?.typing?.active === true;
  // attention to the work: a busy work state, whose drawing looks at its object (nothing is moved for it)
  const attention = typing ? 'typing' : work === 'listening' ? 'listening' : WORK[work].idle === 'busy' ? 'work' : 'none';
  const silenced = connection !== 'live' ? 'connection' : work === 'unknown' ? 'unknown' : reduced ? 'reduced' : dim ? 'dim' : null;
  // a doze only where the page draws rest (the server may rest while the page still draws idle after a click)
  const list = Array.isArray(events) ? events.filter((e) => isObj(e) && Object.hasOwn(GESTURE_FOR, e.type)
    && (e.type !== 'rest.entered' || work === 'resting')) : [];
  const due = PRIORITY.map((type) => list.find((e) => e.type === type && GESTURE_FOR[type])).find(Boolean) ?? null;
  let gesture = null, until = was.until, why = silenced;
  if (due && !silenced) {
    if (t < was.until) why = 'refractory';
    else {
      const name = GESTURE_FOR[due.type];
      const ms = GESTURES[name].ms;
      gesture = { name, event: due.type, key: due.key, evidence: due.evidence, ms };
      until = t + ms + REFRACTORY_MS;
    }
  }
  const vitality = work === 'resting' ? 'resting' : t < until ? 'settling' : 'awake';
  const next = Object.freeze({ connection, work, attention, vitality, until });
  const w = WORK[work];
  const behaviour = Object.freeze({ connection, work, attention, vitality,
    posture: silenced ? 'upright' : typing ? 'lean-in' : w.posture,
    gaze: silenced ? 'none' : typing ? 'ask' : w.gaze,
    idle: silenced ? 'none' : w.idle,
    gesture, silenced: gesture ? null : why });
  return { state: next, behaviour };
}
