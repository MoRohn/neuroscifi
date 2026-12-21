// What was just said, from the conversation bubble to the living entity, inside this page (docs/presence/SEMANTIC_FORM.md
// §Feed). The ask box (ask.mjs) hands over every state of its bubble and the part of a draft that is complete; this module
// says what is new in it: the person's words, a reply as it is spoken or shown, something taken back, everything
// forgotten. A direct call between two modules of one page: never a window event (those carry no words), never storage,
// never the network. One bubble, at most one listener per entity on the page.
import { replyOf } from './bubble.mjs';

const listeners = new Set();
export function onShared(fn) { listeners.add(fn); return () => listeners.delete(fn); }
const tell = (event) => { for (const fn of listeners) { try { fn(event); } catch { /* the ask box never waits for the entity, and never fails with it */ } } };

// The events between two states of the bubble (pure): [{ type, ... }].
//   said    { turn, text, final }            the person's words, provisional until final
//   reply   { turn, text, from, voice, task, calm } a reply's text; from: how much of it was already told; task: what it is
//           about; calm: it is about danger or grief (the reply said so), and nothing of the exchange is shown
//   unsaid  { turn }                         the words of that turn were taken back
//   forget  {}                               something was forgotten or the bubble emptied: nothing of it stays
export function between(before, after) {
  const a = before?.turn ?? null, b = after?.turn ?? null, out = [];
  const seqs = (s) => [...(s?.turn ? [s.turn.seq] : []), ...(s?.earlier ?? []).map((e) => e.seq)].filter((n) => n !== null);
  const now = new Set(seqs(after)), lost = seqs(before).filter((n) => !now.has(n));
  if (!b && !(after?.earlier?.length)) { if (a || before?.earlier?.length) out.push(a && !a.you?.final && !replyOf(a) && !before.earlier?.length ? { type: 'unsaid', turn: a.seq } : { type: 'forget' }); return out; }
  if (lost.length) {
    const old = lost.includes(a?.seq) ? a : null;
    if (old && (old.typed || !old.you?.final) && !replyOf(old)) out.push({ type: 'unsaid', turn: old.seq });      // withdrawn, or not sent
    else if (old || (after.earlier?.length ?? 0) < (before.earlier?.length ?? 0)) out.push({ type: 'forget' });          // not the oldest making room
  }
  if (!b || (a && a.seq !== null && b.seq < a.seq)) return out;       // back at the exchange before: it has been told
  const same = a && a.seq === b.seq ? a : null;
  if (b.you?.text && (b.you.text !== same?.you?.text || b.you.final !== same?.you?.final)) out.push({ type: 'said', turn: b.seq, text: b.you.text, final: b.you.final });
  // Final metadata may arrive after the exact same text streamed. Never re-feed words.
  if (b.delivery && b.voice !== same?.voice) out.push({ type: 'delivery', turn: b.seq, delivery: b.delivery, voice: true });
  if (b.talk?.delivery && b.talk.id !== same?.talk?.id && !b.talk.heavy) {
    out.push({ type: 'delivery', turn: b.seq, delivery: b.talk.delivery });
  }
  const was = replyOf(same)?.text ?? '', is = replyOf(b);
  // a spoken reply grows sentence by sentence; the fixed sentences of an answer that could not be given are no talk
  if (is && is.text !== was && (is.voice || b.talk || (b.response?.lead && b.response.form !== 'document'))) out.push({ type: 'reply', turn: b.seq, text: is.text, from: is.text.startsWith(was) ? was.length : 0, voice: is.voice, task: b.taskId, ...(b.talk?.heavy ? { calm: true } : {}) });
  return out;
}
let last = null;
export function share(state) { const events = between(last, state); last = state; for (const e of events) tell(e); }
// What the person is writing, up to the last finished clause; read in this page only, and nothing is sent for it.
export function shareDraft(text) { tell({ type: 'draft', text: String(text ?? '') }); }
