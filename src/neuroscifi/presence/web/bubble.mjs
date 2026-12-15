// The conversation bubble (.omc/handoffs/morphogenesis/transcript-plan.md, package A, with the lead's decisions of
// 2026-12-15): the state above the ask field becomes ONE bubble under the entity, the same on the console and Pocket,
// typed or spoken. It holds the person's words (muted while provisional, in the ink once final or sent), the reply of
// your Neuro agent (in a voice turn exactly what is spoken, sentence by sentence; in a typed turn the answer's lead),
// the serious cautions in words, and one small icon button that unfolds the rest in place (stages, the trust line, the
// mild cautions, Sources / Evidence / Limits / How this was made / Full report, and the earlier turns of this
// session). Every new turn starts folded; nothing here is saved anywhere (the earlier turns live in this page's memory,
// at most EARLIER_MAX). This module is the pure view model; ask.mjs draws it (ask.css), answer-frame.mjs
// drawDisclosures() draws an answer's folded part.
//
// The public interface, on the object mountAsk returns (ask.mjs), for the voice package and the pages' adapters:
//   ask.heard({ utterance, text, final, settled })   the person's words: a provisional text is replaced by the next
//                                           one of the same utterance; final: true with text makes them the ink. A new
//                                           utterance starts a new turn. Never announced (they are the person's own
//                                           words). Empty text with final: true is a WITHDRAWAL (the voice package
//                                           sends it when an utterance was cancelled, refused or dropped): the
//                                           provisional words of THAT utterance go; when its turn holds nothing else
//                                           the turn goes and the bubble shows again what it showed before (the turn
//                                           before, or nothing); words already final or sent, and another utterance's
//                                           words, are never touched; any later event of a withdrawn utterance is
//                                           ignored. Empty text with final: false changes nothing. `settled` (optional,
//                                           carried by the voice event) is accepted and not read here.
//   ask.spoken({ turn, n, text })           one more sentence (n: its index from 0) of the reply in the voice turn
//                                           `turn`, shown when its audio starts; text equal to the voice. Never
//                                           announced (it would talk over the voice).
//   ask.answer({ taskId, facts })           a finished answer: facts as answer-model.mjs factsFromConsole /
//                                           factsFromPocket return them; composed here with compose(facts). In a typed
//                                           turn the reply is the lead, announced once; a document-form answer has no
//                                           lead and gets one fixed sentence saying the rule's reason (REASONS).
//   mountAsk(root, { openReport(taskId, part) })   the page's own call, used by the fold's disclosures (part: the
//                                           disclosure's id, 'full' for "Full report") and by an earlier turn's Open.
// A typed Send starts a turn itself (the sent text, in the ink); the task id comes with its accepted outcome. A Send
// that comes back unsent takes its turn back.
//
// Pure: frozen state in, frozen state out; no DOM, no clock, no network. Unknown input changes nothing.
import { compose, DISCLOSURES } from './answer-model.mjs';
import { cautionWords } from './answer-frame.mjs';

export const EARLIER_MAX = 10;
export const WORDS = Object.freeze({
  show: 'Show sources and details', hide: 'Hide sources and details',
  showPlain: 'Show details', hidePlain: 'Hide details',
  earlier: 'Earlier in this session', open: 'Open', full: DISCLOSURES.full,
  openNamed: (question) => (question ? `Open “${question}”` : 'Open'),
});
// The document form's reason, one plain fixed sentence per rule (answer-model.mjs RULES); never folded.
export const REASONS = Object.freeze({
  'weak-evidence': 'I could not answer this well: the evidence is weak.',
  'not-answered': 'I could not answer this: the sources read do not answer the question.',
  'doubtful-lead': 'I could not answer this well: what the answer would rest on is in doubt.',
  'model-answer-not-used': 'No short answer was written: what was found is in the full report.',
  'scientific-methodology': 'This answer needs its methods read with it: it is in the full report.',
  'table-report': 'This answer is a table: it is in the full report.',
  'too-many-statements': 'This answer is too long for a few sentences: it is in the full report.',
  'no-report': 'There is no report for this question.',
  unknown: 'I cannot tell how well this was answered: the full report shows what is known.',
});
// the reasons that are a warning about the answer itself ("not answered", "evidence weak")
const WARN = new Set(['weak-evidence', 'not-answered', 'doubtful-lead', 'no-report', 'unknown']);

const str = (v, n = 4000) => (typeof v === 'string' ? v.replace(/[\u0000-\u001f\u007f-\u009f‎‏‪-‮⁦-⁩]/g, ' ').trim().slice(0, n) : '');
const idOf = (v) => (typeof v === 'string' && v ? v.slice(0, 200) : typeof v === 'number' && Number.isFinite(v) ? String(v) : null);
const freeze = (o) => { for (const v of Object.values(o)) if (v && typeof v === 'object' && !Object.isFrozen(v)) freeze(v); return Object.freeze(o); };

export function start() { return freeze({ seq: 0, turn: null, earlier: [], withdrawn: [] }); }

function turnOf(seq, extra) {
  return { seq, utterance: null, voice: null, typed: false, you: null, spoken: [], taskId: null, response: null, prev: null, ...extra };
}
// the utterances withdrawn lately, whose later events are ignored (a bounded list: ids are not reused)
const WITHDRAWN_MAX = 50;
// the reply a turn shows: the spoken sentences in a voice turn, else the answer's lead or its reason
export function replyOf(turn) {
  if (!turn) return null;
  const said = turn.spoken.filter(Boolean);
  if (said.length) return { text: said.join(' '), tone: 'normal', voice: true, rule: turn.response ? turn.response.rule : null };
  const r = turn.response;
  if (!r) return null;
  if (r.form !== 'document' && r.lead) return { text: r.lead, tone: 'normal', voice: false, rule: r.rule };
  const key = Object.hasOwn(REASONS, r.rule) && r.rule !== 'unknown' ? r.rule : 'unknown';
  return { text: REASONS[key], tone: WARN.has(key) ? 'warn' : 'normal', voice: false, rule: r.rule };
}
// a turn that holds something goes to the earlier turns, newest first, at most EARLIER_MAX
function moveOn(state, next) {
  const t = state.turn;
  const reply = replyOf(t);
  const earlier = t && (t.you || reply) ? [{ seq: t.seq, question: t.you ? t.you.text : '', reply: reply ? reply.text : '',
    taskId: t.taskId }, ...state.earlier].slice(0, EARLIER_MAX) : state.earlier;
  // what the bubble showed before this turn, to show again if this turn is withdrawn before it holds anything else
  const prev = { turn: t ? { ...t, prev: null } : null, earlier: state.earlier };
  return freeze({ seq: next.seq, turn: { ...next, prev }, earlier, withdrawn: state.withdrawn });
}

export function heard(state, event) {
  const text = str(event && event.text);
  const utterance = idOf(event && event.utterance);
  if (!text && !(event && event.final === true)) return state;      // empty and provisional: nothing
  const final = event.final === true;
  const withdrawn = state.withdrawn || [];
  if (utterance !== null && withdrawn.includes(utterance)) return state;   // a late event of a withdrawn utterance
  const t = state.turn;
  if (!text) {
    // a withdrawal: only the provisional words of that utterance in the current turn
    if (utterance === null) return state;
    const marked = [...withdrawn, utterance].slice(-WITHDRAWN_MAX);
    if (!t || t.typed || t.utterance !== utterance || !t.you || t.you.final) return freeze({ ...state, withdrawn: marked });
    const holds = t.spoken.some(Boolean) || t.response || t.taskId;
    if (holds) return freeze({ ...state, turn: { ...t, you: null }, withdrawn: marked });
    const back = t.prev || { turn: null, earlier: state.earlier };
    return freeze({ seq: state.seq, turn: back.turn, earlier: back.earlier, withdrawn: marked });
  }
  // the same utterance (or a voice turn not yet given words): its words replaced while provisional; once final, a late
  // word of it changes nothing
  if (t && !t.typed && (t.utterance === utterance || (t.utterance === null && !t.you))) {
    if (t.you && t.you.final) return state;
    return freeze({ ...state, turn: { ...t, utterance, you: { text, final } } });
  }
  const you = { text, final };
  return moveOn(state, turnOf(state.seq + 1, { utterance, you }));
}

export function spoken(state, event) {
  const text = str(event && event.text);
  const n = event && Number.isInteger(event.n) && event.n >= 0 && event.n < 200 ? event.n : null;
  const voice = idOf(event && event.turn);
  if (!text || n === null) return state;
  const t = state.turn;
  const add = (turn) => { const s = turn.spoken.slice(); s[n] = text; return { ...turn, voice, spoken: s }; };
  if (t && (t.voice === voice || (t.voice === null && !t.typed && !t.spoken.length))) return freeze({ ...state, turn: add(t) });
  return moveOn(state, add(turnOf(state.seq + 1, {})));
}

// a typed Send: a new turn with the sent text in the ink
export function sent(state, text) {
  const said = str(text);
  if (!said) return state;
  return moveOn(state, turnOf(state.seq + 1, { typed: true, you: { text: said, final: true } }));
}

// its task id, from the accepted outcome
export function accepted(state, taskId) {
  const id = idOf(taskId);
  if (!id || !state.turn || state.turn.taskId) return state;
  return freeze({ ...state, turn: { ...state.turn, taskId: id } });
}

// A finished answer: to the turn about that task; else to a voice turn without one; else to an earlier turn about it
// (its reply, if it had none); else a new turn of its own, unless a typed question waits for its task id (an older
// task's answer never takes the newest question's place, nor pushes it away).
export function answer(state, event) {
  const id = idOf(event && event.taskId);
  if (!event || typeof event !== 'object' || !Object.hasOwn(event, 'facts')) return state;
  let response;
  try { response = compose(event.facts); } catch { return state; }
  const t = state.turn;
  if (t && ((id && t.taskId === id) || (!t.taskId && !t.typed && !t.response))) {
    return freeze({ ...state, turn: { ...t, taskId: t.taskId || id, response } });
  }
  const at = id ? state.earlier.findIndex((e) => e.taskId === id) : -1;
  if (at >= 0) {
    if (state.earlier[at].reply) return state;
    const reply = replyOf(turnOf(0, { response }));
    const earlier = state.earlier.slice();
    earlier[at] = { ...earlier[at], reply: reply.text };
    return freeze({ ...state, earlier });
  }
  if (t && t.typed && !t.taskId) return state;
  return moveOn(state, turnOf(state.seq + 1, { taskId: id, response }));
}

// take back a typed turn that was not sent (the state before it)
export function withdraw(state, before) {
  return state.turn && state.turn.typed && !state.turn.taskId ? before : state;
}

// What ask.mjs draws. turn: null, or { seq, you: {text, provisional} | null, reply: {text, tone, voice} | null, severe:
// [words], response }; foldable: whether there is anything to unfold besides a task's own details; label(open).
export function view(state) {
  const t = state && state.turn;
  const reply = replyOf(t);
  const r = t ? t.response : null;
  const severe = r ? r.cautions.filter((c) => c.neverFolded).flatMap(cautionWords) : [];
  const turn = t && (t.you || reply || severe.length) ? { seq: t.seq, taskId: t.taskId,
    you: t.you && t.you.text ? { text: t.you.text, provisional: !t.you.final } : null, reply, severe, response: r } : null;
  const earlier = state ? state.earlier : [];
  return freeze({ turn, earlier, foldable: Boolean(r) || earlier.length > 0, sources: Boolean(r) });
}

export function label(open, sources) {
  return sources ? (open ? WORDS.hide : WORDS.show) : (open ? WORDS.hidePlain : WORDS.showPlain);
}
