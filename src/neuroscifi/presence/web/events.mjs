// Events (docs/presence/MOTION_ENGINE.md §Behaviour engine; DESIGN_ENGINE §3.4 with amendment A6): two successive
// readings of what the page really received and what the person really did, compared, give named events, each with
// its evidence. A pure module: no clock of its own (the caller passes `now`), no randomness, no DOM.
//
// Rules: the first reading after a start, a channel restart or a return from a hidden page (a new channel epoch,
// channel.mjs) is a baseline: it yields no event, and what it shows is remembered as seen. An event is keyed by
// (type, task, value) and fires once per key. "The reading changed" is never itself an event: a streamed model call
// changes the server's state about three times a second and none of that is an event. Typing is what the ask box
// says (nsf:ask typing once per run, stopped when the run ends: its own clock, an emptied field, a blur or a send;
// ask.mjs); every event needs a change in a reading or an act. Only keys that can come again are remembered (a task's,
// a typing run's, an interruption's); a key that holds the commit's number cannot.
import { readState } from './interpreter.mjs';

export const MEMORY = 64;        // keys remembered (fire once per key); the oldest are forgotten first
// the event types whose key can come again in a later reading (the others hold the commit's number)
const RECUR = new Set(['stage.advanced', 'task.finished', 'task.failed', 'typing.started', 'task.accepted', 'speech.interrupted']);

// Every event type, in the order a list of events is given.
export const EVENT_TYPES = Object.freeze([
  'connection.lost', 'connection.retrying', 'connection.restored',
  'activity.changed', 'rest.entered', 'rest.left', 'stage.advanced', 'task.finished', 'task.failed',
  'question.arrived', 'question.cleared',
  'typing.started', 'typing.stopped', 'send.started', 'task.accepted', 'send.refused', 'send.failed',
  'speech.started', 'speech.interrupted',
]);
// The evidence each type names (documented in COGNITIVE_STATE_MAPPING.md §Events; checked against the code).
export const EVIDENCE = Object.freeze({
  'connection.lost': 'channel', 'connection.retrying': 'channel', 'connection.restored': 'channel',
  'activity.changed': 'server', 'rest.entered': 'server', 'rest.left': 'server', 'stage.advanced': 'server',
  'task.finished': 'server', 'task.failed': 'server', 'question.arrived': 'server', 'question.cleared': 'server',
  'typing.started': 'ask', 'typing.stopped': 'ask', 'send.started': 'ask', 'task.accepted': 'ask',
  'send.refused': 'ask', 'send.failed': 'ask', 'speech.started': 'voice', 'speech.interrupted': 'voice',
});
// What the ask box tells the page (window event nsf:ask, ask.mjs): kinds kept as records (one event each)
export const ASK_RECORDS = Object.freeze(['sent', 'accepted', 'refused', 'unsent']);

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const num = (v) => (Number.isFinite(v) ? v : 0);
const id = (v) => (typeof v === 'string' && v && v.length <= 200 ? v : null);

// The parts of one moment the events are made from. seq: the commit's number; epoch: the channel's (0 without one);
// intent: interpreter.mjs's; server: the channel's raw state (for the open questions); ask: the page's record of the
// ask box ({typingSince, stoppedAt, stopWhy, log: [{seq, kind, taskId}]}); voice: presence.mjs's report.
export function readingOf({ seq = 0, epoch = 0, connection = 'connecting', intent = null, server = null, ask = null,
  voice = null, now = 0 } = {}) {
  const t = num(now);
  const known = isObj(intent) && !intent.unknown && intent.concept !== 'disconnected' && connection === 'ok';
  const step = known && isObj(intent.step) && Number.isInteger(intent.step.index) ? { index: intent.step.index, of: intent.step.of } : null;
  const lead = known ? { activity: String(intent.activity), concept: String(intent.concept), taskId: id(intent.taskId), step } : null;
  // open questions for the person (the server's signals.open_questions), known only while the reading is
  const read = known ? readState(server) : null;
  const question = { open: read ? Math.max(0, Math.trunc(num(read.signals.open_questions))) : null };
  // rest as the server says it (the page's own rule that recent interaction shows idle is not an event: it would
  // end by the clock alone, 60 s after the person's last click)
  const rest = read && read.primary ? read.primary.activity === 'resting' : null;
  const a = isObj(ask) ? ask : {};
  const since = num(a.typingSince), stoppedAt = num(a.stoppedAt);
  const typing = { active: since > 0 && stoppedAt < since, since, stoppedAt,
    why: stoppedAt >= since && since > 0 ? String(a.stopWhy ?? 'stopped') : null };
  const log = Array.isArray(a.log) ? a.log.filter((r) => isObj(r) && Number.isInteger(r.seq) && ASK_RECORDS.includes(r.kind)) : [];
  const v = isObj(voice) ? voice : {};
  return Object.freeze({ seq, epoch, now: t, connection: String(connection), lead, question, rest, typing,
    asks: log.map((r) => ({ seq: r.seq, kind: r.kind, taskId: id(r.taskId) })),
    lastAsk: log.reduce((m, r) => Math.max(m, r.seq), 0),
    speech: { speaking: v.speaking === true && v.output_muted !== true, interruptedAt: num(v.interruptedAt) } });
}

const key = (type, task, value) => `${type}|${task ?? ''}|${value ?? ''}`;
const make = (type, task, value, what, facts = {}) => ({ type, key: key(type, task, value), task: task ?? null,
  evidence: { source: EVIDENCE[type], what, ...facts } });

// The keys a reading shows standing: on a baseline they are remembered as seen, so a finished task, a failed one or
// a stage that was already there when the page started or came back never fires later. The server's part alone is
// remembered at the first known reading after the page could not see (connection lost, state not known): a task that
// finished meanwhile is shown by the drawing, not announced late.
function seenOnServer(r) {
  const keys = [];
  const l = r.lead;
  if (l?.concept === 'achievement' && l.taskId) keys.push(key('task.finished', l.taskId));
  if (l?.concept === 'error' && l.taskId) keys.push(key('task.failed', l.taskId));
  if (l?.taskId && l.step) keys.push(key('stage.advanced', l.taskId, l.step.index));
  return keys;
}
function standing(r) {
  const keys = seenOnServer(r);
  for (const a of r.asks) if (a.kind === 'accepted' && a.taskId) keys.push(key('task.accepted', a.taskId));
  if (r.speech.interruptedAt) keys.push(key('speech.interrupted', null, r.speech.interruptedAt));
  if (r.typing.active) keys.push(key('typing.started', null, r.typing.since));
  return keys;
}

// Every event between two readings, in EVENT_TYPES order, and the memory of keys after them.
// memory: the keys already fired (an array, oldest first); returned anew, never changed in place.
export function eventsBetween(prev, next, memory = []) {
  const seen = new Set(Array.isArray(memory) ? memory : []);
  const out = [];
  const remember = (keys) => { for (const k of keys) { seen.delete(k); seen.add(k); } };
  const finish = () => {
    const kept = [...seen];
    return { events: out, memory: kept.slice(Math.max(0, kept.length - MEMORY)) };
  };
  if (!isObj(next)) return finish();
  // a baseline: the first reading of the page, or of a new epoch (a restart, a return from a hidden page)
  if (!isObj(prev) || prev.epoch !== next.epoch) { remember(standing(next)); return finish(); }
  const found = [];
  const add = (e) => found.push(e);
  const pc = prev.connection, nc = next.connection;
  if (pc !== nc) {
    if (pc === 'ok' && (nc === 'disconnected' || nc === 'retrying')) add(make('connection.lost', null, next.seq, `the channel's status went from ok to ${nc}`));
    if (nc === 'retrying') add(make('connection.retrying', null, next.seq, 'a request after a failure is in flight (channel status retrying)'));
    if ((pc === 'disconnected' || pc === 'retrying') && nc === 'ok') add(make('connection.restored', null, next.seq, `the channel's status went from ${pc} to ok`));
  }
  const p = prev.lead, n = next.lead;
  if (!p && n) remember(seenOnServer(next));
  if (p && n) {
    if (p.activity !== n.activity) {
      add(make('activity.changed', n.taskId, `${p.activity}>${n.activity}@${next.seq}`, `the lead activity went from ${p.activity} to ${n.activity}`, { from: p.activity, to: n.activity }));
    }
    if (prev.rest !== null && next.rest !== null && prev.rest !== next.rest) {
      if (next.rest) add(make('rest.entered', null, next.seq, 'the server\'s lead activity became resting (nothing ran for ten minutes, or quiet)'));
      else add(make('rest.left', null, next.seq, `the server's lead activity left resting for ${n.activity}`));
    }
    // the same task at a later stage (from queued, stage 0, to its first stage included); after a reading without a
    // stage that was not queued (recovering, say) nothing is known to have advanced
    const was = p.step ? p.step.index : p.activity === 'waiting' ? 0 : null;
    if (was !== null && n.taskId && n.taskId === p.taskId && n.step && n.step.index > was) {
      add(make('stage.advanced', n.taskId, n.step.index, `task ${n.taskId} went from stage ${was} to ${n.step.index} of ${n.step.of}`, { from: was, to: n.step.index }));
    }
  }
  if (n?.concept === 'achievement' && n.taskId) add(make('task.finished', n.taskId, null, `the lead is the server's finished candidate of task ${n.taskId}`));
  if (n?.concept === 'error' && n.taskId) add(make('task.failed', n.taskId, null, `the lead is the server's failed candidate of task ${n.taskId}`));
  // questions: counted between two known readings only, so a question that came while the page could not see is
  // not announced late (when in doubt, nothing); the count rising is a new question even while another fact leads
  const pq = prev.question.open, nq = next.question.open;
  if (pq !== null && nq !== null && nq > pq) add(make('question.arrived', null, next.seq, `open questions for the person went from ${pq} to ${nq}`, { open: nq }));
  if (pq !== null && nq === 0 && pq > 0) add(make('question.cleared', null, next.seq, `open questions went from ${pq} to 0`));
  const pt = prev.typing, nt = next.typing;
  if (nt.active && !(pt.active && pt.since === nt.since)) add(make('typing.started', null, nt.since, 'the person typed in the ask box (nsf:ask typing)'));
  if (pt.active && !nt.active) add(make('typing.stopped', null, pt.since, nt.why ?? 'the ask box said the typing stopped'));
  for (const a of next.asks) {
    if (a.seq <= prev.lastAsk) continue;
    if (a.kind === 'sent') add(make('send.started', null, a.seq, 'the person sent a question (nsf:ask sent)'));
    else if (a.kind === 'accepted' && a.taskId) add(make('task.accepted', a.taskId, null, `the ask box received task id ${a.taskId} (nsf:ask accepted)`));
    else if (a.kind === 'refused') add(make('send.refused', null, a.seq, 'the question was refused: private details (nsf:ask refused)'));
    else if (a.kind === 'unsent') add(make('send.failed', null, a.seq, 'the question could not be sent (nsf:ask unsent)'));
  }
  if (!prev.speech.speaking && next.speech.speaking) add(make('speech.started', null, next.seq, 'this page started speaking an answer (nsf:voice speaking)'));
  if (next.speech.interruptedAt && next.speech.interruptedAt !== prev.speech.interruptedAt) {
    add(make('speech.interrupted', null, next.speech.interruptedAt, 'the person interrupted the speech (nsf:voice interrupted)'));
  }
  found.sort((a, b) => EVENT_TYPES.indexOf(a.type) - EVENT_TYPES.indexOf(b.type));
  // once per key: what is remembered (fired, or seen standing on a baseline) never fires again
  for (const e of found) { if (seen.has(e.key)) continue; out.push(e); if (RECUR.has(e.type)) remember([e.key]); }
  return finish();
}
