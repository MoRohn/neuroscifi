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
//   ask.spoken({ turn, n, text, task })     `task` (optional): the reply's task id; its voice turn learns it (bind).
//   ask.spoken({ ..., utterance })          `utterance` (optional): the words the reply answers; the sentence goes
//                                           to the turn of THAT utterance, current or earlier, never under newer words.
//                                           null: it answers no words (a finished research told later): a turn of its
//                                           own, or its own task's, never joined to words of the person.
//   ask.bind({ utterance, turn, taskId })   a spoken or dictated turn learns its task: the turn (current or earlier)
//                                           whose utterance (heard) or voice turn (spoken) is given gets taskId, once.
//                                           An answer reaches a turn ONLY through its task id: a typed turn's from its
//                                           accepted outcome, a voice turn's from bind(). An answer whose task no turn
//                                           has yet is kept as an entry of its own among the earlier turns (bind()
//                                           takes it back into its turn); with no turn waiting it is a turn of its own.
//                                           Its serious cautions are never folded meanwhile: "About an earlier
//                                           question: …" until its turn shows them, and they are announced once.
//   ask.forget(talk)                        a conversation exchange the person had forgotten: its words and reply leave
//                                           the bubble, the current turn and the earlier ones (forgot).
//   ask.forgetAll()                         every conversation forgotten (How we talk): the same for all of them, spoken
//                                           ones included (forgotAll), and the line when it was about one.
//   ask.resetBubble()                       the bubble emptied and drawn again, its timers ended (unpairing).
//   ask.reading(taskId | null)              the report the page shows now. The turn's OWN task's report open with
//                                           its answer there: the bubble does not repeat it (no words, reply, cautions or fold: the report
//                                           shows them; a page's own part, as Pocket's "Who drives this research",
//                                           stays behind the icon); a running task's row with Cancel, an approval, a question, an
//                                           error and another task's serious cautions stay. Another task's report
//                                           open: the turn folded and small (one row and its serious cautions). null,
//                                           another report or a new question brings the turn back, folded. "Full
//                                           report" (and an earlier turn's Open) closes the fold.
// A typed Send starts a turn itself (the sent text, in the ink); the task id comes with its accepted outcome. A Send
// that comes back unsent takes its turn back. Provisional words never become an earlier question. A late answer to
// an earlier turn keeps its serious cautions, shown unfolded (view().late) and announced with them.
//
// Pure: frozen state in, frozen state out; no DOM, no clock, no network. Unknown input changes nothing.
import { compose, DISCLOSURES } from './answer-model.mjs';
import { cautionLines } from './answer-frame.mjs';

export const EARLIER_MAX = 10;
export const WORDS = Object.freeze({
  user: 'You', agent: 'Neuro',
  total: n => n > 0 ? n + (n === 1 ? ' source' : ' sources') : '',
  counted: (label, total) => total ? label + ' · ' + total : label,
  show: 'Show sources and details', hide: 'Hide sources and details',
  showPlain: 'Show details', hidePlain: 'Hide details',
  earlier: 'Earlier in this session', open: 'Open', full: DISCLOSURES.full,
  // a serious caution of a late answer to an earlier question, shown unfolded
  late: (question, words) => (question ? `About “${question}”: ${words}` : `About an earlier question: ${words}`),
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
  return { seq, utterance: null, voice: null, typed: false, you: null, spoken: [], taskId: null, response: null, talk: null, prev: null, ...extra };
}
// the utterances withdrawn lately, whose later events are ignored (a bounded list: ids are not reused)
const WITHDRAWN_MAX = 50;
// the reply a turn shows: the spoken sentences in a voice turn, else the answer's lead or its reason
export function replyOf(turn) {
  if (!turn) return null;
  const said = turn.spoken.filter(Boolean);
  if (said.length) return { text: said.join(' '), tone: 'normal', voice: true, rule: turn.response ? turn.response.rule : null };
  if (turn.talk) return { text: turn.talk.text, tone: 'normal', voice: false, rule: null };
  const r = turn.response;
  if (!r) return null;
  if (r.form !== 'document' && r.lead) return { text: r.lead, tone: 'normal', voice: false, rule: r.rule };
  const key = Object.hasOwn(REASONS, r.rule) && r.rule !== 'unknown' ? r.rule : 'unknown';
  return { text: REASONS[key], tone: WARN.has(key) ? 'warn' : 'normal', voice: false, rule: r.rule };
}
const severeOf = (r) => (r ? cautionLines(r.cautions.filter((c) => c.neverFolded)).map((l) => l.text) : []);
// a turn as an earlier entry: only final or sent words are a question (provisional ones never are); nothing to keep: null
function entryOf(t) {
  if (!t) return null;
  const reply = replyOf(t);
  const question = t.you && t.you.final ? t.you.text : '';
  if (!question && !reply) return null;
  return { seq: t.seq, question, reply: reply ? reply.text : '', taskId: t.taskId, utterance: t.utterance, voice: t.voice,
    severe: severeOf(t.response), late: false, response: t.response, spoken: t.spoken, talk: t.talk };
}
// a turn that holds something goes to the earlier turns, newest first, at most EARLIER_MAX
function moveOn(state, next) {
  const t = state.turn;
  const entry = entryOf(t);
  const earlier = entry ? [entry, ...state.earlier].slice(0, EARLIER_MAX) : state.earlier;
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
    return freeze({ seq: Math.max(state.seq, back.turn ? back.turn.seq : 0), turn: back.turn, earlier: back.earlier, withdrawn: marked });
  }
  // the same utterance (or a voice turn not yet given words): its words replaced while provisional; once final, a late
  // word of it changes nothing
  if (t && !t.typed && (t.utterance === utterance || (t.utterance === null && !t.you && !t.own && !t.response && !t.taskId))) {
    if (t.you && t.you.final) return state;
    return freeze({ ...state, turn: { ...t, utterance, you: { text, final } } });
  }
  const you = { text, final };
  return moveOn(state, turnOf(state.seq + 1, { utterance, you }));
}

// An event that reaches a turn other than the current one, while the current one is still only provisional words: told to
// what the bubble shows again if those words are withdrawn (noise, a cancelled utterance) too, so nothing is lost there.
const through = (f) => (state, event) => {
  const next = f(state, event);
  const p = state.turn && state.turn.prev;
  if (!p || !next.turn || next.turn.seq !== state.turn.seq) return next;
  const before = { seq: state.seq, turn: p.turn, earlier: p.earlier, withdrawn: state.withdrawn };
  const back = f(before, event);
  if (back === before) return next;
  return freeze({ ...next, turn: { ...next.turn, prev: { turn: back.turn ? { ...back.turn, prev: null } : null, earlier: back.earlier } } });
};

function spokenTo(state, event) {
  const text = str(event && event.text);
  const n = event && Number.isInteger(event.n) && event.n >= 0 && event.n < 200 ? event.n : null;
  const voice = idOf(event && event.turn);
  if (!text || n === null) return state;
  const t = state.turn;
  const u = idOf(event.utterance);
  const add = (x) => { const s = (x.spoken || []).slice(); s[n] = text; return { ...x, voice, utterance: x.utterance ?? u, spoken: s,
    ...(n === 0 && voice && event.delivery ? { delivery: event.delivery } : {}) }; };
  // no reply of its own yet: a first sentence may still be for it
  const open = (x) => x.voice === null && !x.typed && !(x.spoken || []).some(Boolean);
  const exact = (x) => (voice !== null && x.voice === voice) || (u !== null && x.utterance === u && open(x));
  // the voice package says that the reply answers no words (utterance: null): it never joins a turn that has words, nor
  // another task's answer, and words said later never join it (own)
  const own = u === null && Object.hasOwn(event, 'utterance');
  const about = idOf(event.task);
  const free = (x) => open(x) && x.utterance === null && !x.you && (!x.taskId || x.taskId === about);
  // not said at all: the current turn, unless its words are still being said
  const loose = (x) => free(x) || (u === null && !own
    && ((x.voice === null && voice === null) || (open(x) && (!x.you || x.you.final))));
  const at = t && exact(t) ? -1 : state.earlier.findIndex(exact);
  let next;
  if (at >= 0 && t && !t.you && open(state.earlier[at]) && state.earlier[at].question) {
    // the person's latest words waited while a reply to no words was told: their own reply brings them back
    const e = state.earlier[at];
    next = moveOn({ ...state, earlier: state.earlier.filter((_, i) => i !== at) },
      add(turnOf(state.seq + 1, { utterance: e.utterance, you: { text: e.question, final: true }, taskId: e.taskId, response: e.response })));
  } else if (at >= 0) {
    const earlier = state.earlier.slice();
    const e = add(earlier[at]);
    earlier[at] = { ...e, reply: e.spoken.filter(Boolean).join(' ') };
    next = freeze({ ...state, earlier });
  } else if (t && (exact(t) || loose(t))) next = freeze({ ...state, turn: add(t) });
  else next = moveOn(state, add(turnOf(state.seq + 1, { own })));
  // the reply's task, when the voice package gives it: the voice turn learns it (bind)
  const task = idOf(event && event.task);
  return task && voice !== null ? bindTo(next, { turn: voice, taskId: task }) : next;
}
export const spoken = through(spokenTo);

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
  const { kept, rest } = claim(state.earlier, id);
  return freeze({ ...state, turn: { ...state.turn, taskId: id, response: state.turn.response || kept }, earlier: rest });
}

// A conversation reply (RELATIONAL; dialogue/turn.py) to the typed turn: no task, nothing looked up. said: the words as
// the submit's model has them (its quote); turn: the exchange's id, by which forgot() finds it, or null.
export function talked(state, event) {
  const said = event && typeof event.said === 'string' ? event.said : '';
  const text = str(said, 20000);
  const t = state.turn;
  if (!text || !t || !t.typed || t.taskId) return state;
  return freeze({ ...state, turn: { ...t, talk: { text, said, id: idOf(event.turn),
    ...(event.turn && event.delivery?.turn === event.turn ? { delivery: event.delivery } : {}), ...(event.heavy ? { heavy: true } : {}) } } });   // heavy: about danger or grief (dialogue/turn.py situation)
}
function without(state, is) {
  const keep = (list) => (list.some(is) ? list.filter((e) => !is(e)) : list);
  const t = state.turn, p = t && t.prev;
  const prev = p ? { turn: is(p.turn) ? null : p.turn, earlier: keep(p.earlier) } : null;
  return freeze({ ...state, turn: !t || is(t) ? null : { ...t, prev }, earlier: keep(state.earlier) });
}
// that exchange forgotten: nothing of it stays in the bubble
export function forgot(state, talk) {
  const id = idOf(talk);
  return id === null ? state : without(state, (x) => Boolean(x && x.talk && x.talk.id === id));
}
// every conversation forgotten (How we talk): the typed ones, and the spoken turns that are about no research task
export function forgotAll(state) {
  return without(state, (x) => Boolean(x && (x.talk || (!x.taskId && !x.response && (x.spoken || []).some(Boolean)))));
}

// an earlier entry given its answer late: its reply if it had none, its serious cautions kept (shown unfolded)
const lateEntry = (e, response) => ({ ...e, reply: e.reply || replyOf(turnOf(0, { response })).text, severe: severeOf(response),
  late: true, response });
// an answer's own entry (no turn had its task): no question, no utterance, no voice turn
const ownEntry = (e) => !e.question && e.utterance === null && e.voice === null && e.response;

// A finished answer reaches only the turn with its task id (current or earlier). Else, while a turn waits (no answer
// yet), it is kept as an entry of its own among the earlier turns, never under that turn's words; with no turn waiting
// it is a turn of its own.
function answerTo(state, event) {
  const id = idOf(event && event.taskId);
  if (!event || typeof event !== 'object' || !Object.hasOwn(event, 'facts')) return state;
  let response;
  try { response = compose(event.facts); } catch { return state; }
  const t = state.turn;
  if (t && id && t.taskId === id) return freeze({ ...state, turn: { ...t, response } });
  const at = id ? state.earlier.findIndex((e) => e.taskId === id) : -1;
  if (at >= 0) {
    if (state.earlier[at].response) return state;
    const earlier = state.earlier.slice();
    earlier[at] = lateEntry(earlier[at], response);
    return freeze({ ...state, earlier });
  }
  // a voice turn among the earlier ones that has not learnt its task may still be this answer's
  const waits = state.earlier.some((e) => !e.taskId && !e.response && (e.utterance !== null || e.voice !== null));
  if (!t || (t.response && !waits)) return moveOn(state, turnOf(state.seq + 1, { taskId: id, response }));
  // its own entry until its turn learns its task: its reply in the fold, its serious cautions never folded (shown as a
  // late answer's, about an earlier question); taken back, they are shown with that turn's words only
  const own = lateEntry({ seq: null, question: '', reply: '', taskId: id, utterance: null, voice: null }, response);
  return freeze({ ...state, earlier: [own, ...state.earlier].slice(0, EARLIER_MAX) });
}
export const answer = through(answerTo);

// an answer kept as its own entry, taken back by the turn that learns its task
function claim(earlier, id) {
  const at = earlier.findIndex((e) => e.taskId === id && ownEntry(e));
  return at < 0 ? { kept: null, rest: earlier } : { kept: earlier[at].response, rest: earlier.filter((_, i) => i !== at) };
}

// A spoken or dictated turn learns its task (see the head): the current turn, else the earlier one, whose utterance or
// voice turn is given and that has no task yet; an answer already kept as its own entry comes back to it.
// spoken({ ..., task }) binds its voice turn the same way.
function bindTo(state, event) {
  const id = idOf(event && event.taskId);
  const u = idOf(event && event.utterance), v = idOf(event && event.turn);
  if (!id || (u === null && v === null)) return state;
  const match = (x) => !x.taskId && ((u !== null && x.utterance === u) || (v !== null && x.voice === v));
  const { kept, rest } = claim(state.earlier, id);
  const t = state.turn;
  if (t && match(t)) return freeze({ ...state, turn: { ...t, taskId: id, response: t.response || kept }, earlier: rest });
  const i = rest.findIndex(match);
  if (i < 0) return state;
  const earlier = rest.slice();
  earlier[i] = kept ? lateEntry({ ...earlier[i], taskId: id }, kept) : { ...earlier[i], taskId: id };
  return freeze({ ...state, earlier });
}
export const bind = through(bindTo);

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
  const severe = severeOf(r);
  const turn = t && (t.you || reply || severe.length) ? { seq: t.seq, taskId: t.taskId,
    you: t.you && t.you.text ? { text: t.you.text, provisional: !t.you.final } : null, reply, severe, response: r, talk: t.talk ? t.talk.said : null } : null;
  const earlier = state ? state.earlier.map(({ response: _r, utterance: _u, voice: _v, spoken: _s, talk, ...e }) => (talk ? { ...e, talk: true } : e)) : [];
  // the serious cautions of late answers to earlier questions, never folded; Day 1 package 6 (DAY1-L08): with the answer
  // itself first, so a remark sent while research ran never hides that research's answer in the fold
  const said = (e) => (e.reply && e.question ? [e.reply] : []);
  const late = earlier.filter((e) => e.late && (e.severe.length || said(e).length))
    .map((e) => ({ taskId: e.taskId, question: e.question, severe: [...said(e), ...e.severe] }));
  return freeze({ turn, earlier, late, foldable: Boolean(r) || earlier.length > 0, sources: Boolean(r) });
}

export function label(open, sources) {
  return sources ? (open ? WORDS.hide : WORDS.show) : (open ? WORDS.hidePlain : WORDS.showPlain);
}
