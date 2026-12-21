// The ask box (docs/ui/PRESENCE_ARCHITECTURE.md §7.1, §7.3; docs/ui/RESPONSIVE_SPEC.md §3.5, §3.6; ADR-098), as the
// owner asked on 2026-12-04: "make sure the ask box is much more simplied in all versions, include a microphone icon
// for switching to/from voice mode. And make it all less clunky and the 'kind of research' selector should be removed
// and the model/system should automate and select automatically."
//
// At rest it is ONE rounded field (the pill): the text field, the page's microphone (the voice slot) and Send, in that
// order, at fixed places: nothing in the row moves when text comes or goes (fix round 1, R1); while the field is empty
// Send is dimmed and aria-disabled, and a tap on it does what Enter does. Nothing else is visible at rest: no visible
// label (the field's accessible name is the app's label), no count, no hint, no line and no space kept for one. Only
// when it is needed: the attach icon at the left of the field (only while the page says upload is on), More (only when
// the page gives it content; no page gives it any today), and, ABOVE the pill (R2: the pill never moves), joined to it as one
// opaque surface: the count from NEAR (80 %) of a limit, ONE state line with today's sentence for a real state and the
// actions it offers, and, after the console's privacy refusal, the box "Send these details to search providers
// anyway". There is no kind of research: the page sends every question as the automatic choice. Shared by the console
// and Pocket; each page gives it an adapter; it calls nothing on the network itself.
//
//   const ask = mountAsk(root, { app, limits, onSubmit, check, confirm, onMore, onAttach, onAction, covers, top, slots, ids });
//   onSubmit({ text, disclose, ...extra }) -> Promise<outcome>   required (a missing one throws here); the only path to the
//            server. It may never settle: the ask box invents no timeout (it keeps "Working…" and `busy`), the page
//            owns timeouts. ask-state.mjs fromSubmit lists the outcomes.
//   check(text) -> outcome | null   optional (package ASK-B): the page's own check before anything is sent (Pocket's
//            privacy check); an outcome is shown at once, without "Sending your question…", and onSubmit is not called
//   confirm(action, { kinds, title, text, ok }) -> Promise<boolean>   the console's confirmation before a disclosure
//            (today's confirmAction dialog, with these words); required on the console (a missing one throws here)
//   onMore(open)  onAttach()  onAction(action, viewModel)   the page's own existing calls
//   covers() -> elements   optional (fix round 1 of ASK-B, B1): bars of the page's own that may lie over it (Pocket's
//            message bar); with the dock and the header, a focused control is kept clear of them after a re-layout
//   top()   where the box may rise to, in px of the viewport: { field, state } or one number for both, or null (no cap).
//           field: the field's growth while typing stops there (the bottom of the entity's word, R3); state: the state
//           above the pill may take the room up to there (8 px under the header, lying over the entity if it must:
//           fix round 2, M3), and scrolls inside itself, from its first line, only past it
//   slots:  { attach: true only while upload is on, voice: the microphone's node (voice-talk.mjs), more: a node for
//            More (no node: no More) }
//   ids:    ids for the parts (the console passes askForm, askObjective, askBtn, askCount, askStatus, askDisclose,
//           askDiscloseRow); the same id twice in one mount, or an id already in the document, throws
//   ask.render(vm)  ask.setAvailability({ send, reason, online })  ask.value  ask.busy  ask.focus()
//   ask.clear()  ask.setDraft(text)  ask.send(text, extra)  ask.fit()  ask.rest(vm)  ask.dispose()  ask.slots.{voice, more}
//   ask.heard(e)  ask.spoken(e)  ask.answer(e)  ask.bind(e)  ask.forget(id)  ask.forgetAll()  ask.resetBubble()  ask.reading(id): the conversation bubble (bubble.mjs's head)
//   ask.send(text, extra): the page's own question (the console's "Research this on the web now"), sent as a Send of
//           that text with `extra` given to onSubmit; the field keeps the person's draft
//
// Rules it keeps: Enter sends, Shift+Enter adds a line, an input method's Enter (composition) never sends; Enter or a
// tap on Send with an empty field sends nothing (the console says "Write a question or objective first.", Pocket
// "Type a question first."); while a submit is in flight Send and
// the disclosure box are disabled and another Enter does nothing; onSubmit is called once per Send, never again by
// itself; the field is emptied only when the outcome is accepted, and only if it still holds what was sent. After the
// console's privacy refusal the box shows while the refusal is open: while the field holds exactly the refused text
// (then the field is marked invalid), or, for the page's own question (ask.send's: the line and the confirmation name
// it), until the next input. A refusal of a text the person changed while it was in flight shows no box and does not
// mark the field: its line says nothing was sent and why (fix round 2, M1: "anyway" never sends what was removed).
// Any input removes the box and every action the outcome offered (as console.js clearPrivacy on input); ticking it
// asks the page's confirm, then sends the refused text once with disclose: true.
// Pocket has no override. While a Send is in flight or that refusal is open, render() of a task or outbox model (a
// poll) changes nothing: the line is about the newest question (B1); input, a new Send, clear() and setDraft() close
// the refusal. The visible line and its actions change at once; only the screen reader's announcement (a separate polite
// live region, outside the line so it is never hidden with it) waits, at most one per ANNOUNCE_GAP_MS (RESPONSIVE_SPEC
// §7.5), the latest text winning; the same words again are said again after a new Send or an edit, never for a
// repeated render alone. A model that is not one shows "Cannot tell what is happening with this question.". Focus:
// whether focus was inside the ask box is read when Send is pressed, before Send is disabled or hidden; after the
// outcome the field gets focus if it was, unless the page has meanwhile moved focus elsewhere. Text from data goes in
// with textContent only (`code` spans for the console's backticks, as its rich()). It holds no privacy sentence (owner
// decision O27): that is on the settings pages. Its real height (the dock it stands on included) is written to `--ask-h`
// on the page's root element, so the page keeps what it covers clear (scroll-padding, WCAG 2.4.11).
// The phone's on-screen keyboard (RESPONSIVE_SPEC §3.6, steps 1-3 and the composer's part of 4; package ASK-B): only
// window.visualViewport shrinks when it opens, so the ask box writes --vvh and --vv-top on the page's root from its
// resize and scroll events (one frame), and data-keyboard="open" there while innerHeight - its height > 150 and the field
// has focus (ask.css then stands the dock on the keyboard); fit() measures the room to the visible part's bottom, and
// while the keyboard is open the state above the pill keeps at least three lines of room (a phone held sideways).
// An outcome may carry workerMissing: true (Pocket: its Spark said no research worker runs), given to fromSubmit.
// What happened, for the page's entity (docs/presence/MOTION_ENGINE.md §Behaviour engine): a window event "nsf:ask"
// (as the voice panel's "nsf:voice"), detail exactly { kind } or { kind, taskId }, told on transitions only: typing
// (a run of typing began: once, at its first change that leaves text in the field), stopped (the run ended: no change
// for TYPING_MS by the ask box's own clock, the field emptied, or left), sent (a question goes to onSubmit; it ends
// the run), accepted (a task id came back: taskId), refused (private details: the console's privacy screen, Pocket's
// own check or its Spark), unsent (it could not be sent: offline, an error, web access off, a thrown submit). Never per
// keystroke and never an element: nothing from which the text, its length or the rhythm of typing can be read. An
// answer from the stored record, a clarifying question, a question Pocket keeps for later, an empty or too long text
// tell nothing. The event changes nothing in the ask box's behaviour or words.
// The conversation bubble (bubble.mjs, whose head documents ask.heard / ask.spoken / ask.answer and options.openReport):
// the state above the pill is one bubble under the entity: the person's words, the reply, the serious cautions in
// words, and ONE icon button (the thread's former Details) that unfolds in place the task's details, the answer's
// trust line, mild cautions and disclosures (answer-frame.mjs drawDisclosures) and this session's earlier turns. Every
// new turn starts folded; a redraw within a turn keeps the fold as it is; nothing of it is saved. While the bubble holds
// a turn the form carries data-turn (line.mjs hides the line under the entity then) and the bubble rises no higher than
// top().field, scrolling inside itself past it; a question to the person (awaiting_approval) and a Send's own
// message (a refusal, an error) may rise to top().state. Never folded: the serious cautions, the reply (a document-form answer's reason: "not answered",
// "evidence weak"), the state line (errors, questions), the actions with Cancel last, the console's override.
import { ACTIONS, LIMITS, TEXT, disclosure, fromDraft, fromSubmit, fromTask } from './ask-state.mjs';
import * as B from './bubble.mjs';
import { drawDisclosures } from './answer-frame.mjs';
import { share, shareDraft } from './shared.mjs';

export const ANNOUNCE_GAP_MS = 1500;
export const TYPING_MS = 2500;   // no change in the field for this long ends a run of typing (nsf:ask stopped)
// the thread is one row (fit(): data-compact) whenever, drawn in two rows, it would make the box cover more than this
// share of the visible height: a phone held sideways, the keyboard open, large text on any screen (fix round 2, R1)
export const COMPACT_SHARE = 0.4;
// After the person pressed Cancel, the task's "Cancelled" is held this long for the line that says what was kept (the
// console's continuity card, which says the outcome too): a person hears and reads the two together, whichever comes
// first; without that line "Cancelled" is said once the time is up
export const CANCEL_HOLD_MS = 2500;
const SVG = 'http://www.w3.org/2000/svg';
const GLYPH = {
  send: 'M12 19V5M5 12l7-7 7 7',
  more: 'M12 5v14M5 12h14',
  attach: 'M20 11l-8 8a5 5 0 0 1-7-7l9-9a3.5 3.5 0 0 1 5 5l-9 9a2 2 0 0 1-3-3l8-8',
  fold: 'M6 9l6 6 6-6',
};
const PARTS = ['form', 'field', 'send', 'count', 'status', 'say', 'more', 'moreButton', 'attach', 'voice', 'disclose',
  'discloseRow', 'details', 'detailsButton', 'turn'];
let made = 0;

// What a submit's outcome tells the page (nsf:ask): [kind, taskId] or [] for nothing
function outcomeKind(outcome, vm) {
  const kind = outcome && typeof outcome === 'object' ? outcome.kind : null;
  if (kind === 'task' && vm.accepted) {
    const id = outcome.task && typeof outcome.task === 'object' ? outcome.task.id : null;
    return typeof id === 'string' && id ? ['accepted', id] : [];
  }
  if (kind === 'refused' || (kind === 'error' && outcome.code === 'private_data')) return ['refused'];
  if (kind === 'error' || kind === 'thrown' || kind === 'web-off' || (kind === 'offline' && !vm.accepted)) return ['unsent'];
  return [];
}

export function mountAsk(root, options = {}) {
  const app = options.app === 'pocket' ? 'pocket' : 'console';
  if (typeof options.onSubmit !== 'function') throw new TypeError('mountAsk: onSubmit must be a function');
  // the console's privacy refusal tells the owner to tick the disclosure box, which asks the page's confirmation first
  if (app === 'console' && typeof options.confirm !== 'function') throw new TypeError('mountAsk: the console needs confirm');
  const doc = root.ownerDocument;
  const ids = options.ids ?? {};
  const given = PARTS.map((p) => ids[p]).filter((v) => typeof v === 'string' && v);
  if (new Set(given).size !== given.length) throw new TypeError('mountAsk: the same id is given to two parts');
  // an id already in the page (another ask box, or the form this one replaces, still there)
  if (typeof doc.getElementById === 'function' && given.some((id) => doc.getElementById(id))) {
    throw new TypeError('mountAsk: an id is already in the page');
  }
  const win = doc.defaultView ?? globalThis;
  const vv = win.visualViewport && typeof win.visualViewport === 'object' ? win.visualViewport : null;
  const words = TEXT[app];
  const limits = options.limits ?? LIMITS[app];
  const slots = options.slots ?? {};
  const call = (name, ...args) => (typeof options[name] === 'function' ? options[name](...args) : undefined);
  const n = (made += 1);
  const idOf = (part) => (typeof ids[part] === 'string' && ids[part] ? ids[part] : 'ask-' + n + '-' + part);
  const listeners = [];
  const on = (el, type, fn) => { el.addEventListener(type, fn); listeners.push([el, type, fn]); };
  // nsf:ask (above): told only where the page has window events; a listener's error stays the listener's
  const tell = (kind, taskId) => {
    if (!kind || typeof win.dispatchEvent !== 'function' || typeof win.CustomEvent !== 'function') return;
    try { win.dispatchEvent(new win.CustomEvent('nsf:ask', { detail: taskId ? { kind, taskId } : { kind } })); } catch { /* not ours */ }
  };
  let told = false;   // a run of typing was told and has not ended (a stop is told only after it)
  let quiet = 0;      // the run's clock: TYPING_MS after the last change
  const endRun = (kind) => {
    if (quiet && typeof win.clearTimeout === 'function') win.clearTimeout(quiet);
    quiet = 0;
    const was = told;
    told = false;
    if (was && kind) tell(kind);
  };
  const typed = () => {
    if (!told) { told = true; tell('typing'); }
    if (typeof win.setTimeout !== 'function') return;
    if (quiet) win.clearTimeout(quiet);
    quiet = win.setTimeout(() => { quiet = 0; endRun('stopped'); }, TYPING_MS);
  };

  const el = (tag, cls, attrs = {}) => {
    const node = doc.createElement(tag);
    if (cls) node.setAttribute('class', cls);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    return node;
  };
  const glyph = (name) => {
    const svg = doc.createElementNS(SVG, 'svg');
    for (const [k, v] of [['viewBox', '0 0 24 24'], ['aria-hidden', 'true'], ['focusable', 'false'], ['class', 'ask-glyph']]) svg.setAttribute(k, v);
    const path = doc.createElementNS(SVG, 'path');
    path.setAttribute('d', GLYPH[name]);
    svg.append(path);
    return svg;
  };
  const button = (name, said, cls, attrs = {}) => {
    const b = el('button', 'ask-btn ' + cls, { type: 'button', ...attrs });
    const text = el('span', 'ask-vh');
    text.textContent = said;
    b.append(glyph(name), text);
    return b;
  };
  // the console's say(): `code` spans for backticks (console.js rich()); Pocket's text as it is. quote: the person's
  // own question inside the text, kept as plain text (its backticks are theirs; fix round 3, N7 d)
  const rich = (text) => text.split(/`([^`]+)`/).map((part, i) => {
    if (!(i % 2)) return part;
    const c = el('code');
    c.textContent = part;
    return c;
  });
  const write = (node, text, quote = '') => {
    if (app !== 'console') { node.textContent = text; return; }
    const at = quote ? text.indexOf(quote) : -1;
    const parts = at < 0 ? rich(text) : [...rich(text.slice(0, at)), quote, ...rich(text.slice(at + quote.length))];
    node.replaceChildren(...parts.filter((x) => x !== ''));
  };
  const quoteOf = (text) => (text === shownVm.line ? shownVm.quote || '' : '');

  // ---- the parts ----------------------------------------------------------------------------------------------------
  // the box (it carries the page's id) and in it the <form> of the pill alone: the foot, its Details and the page's part
  // of them (Pocket's hand-off has a form of its own) are outside that form, so no submit from them runs Send (LIVING S1
  // fix round, B1)
  const form = el('div', 'ask-composer', { id: idOf('form') });
  const sendForm = el('form', 'ask-pill-form', { novalidate: '' });
  // More: only when the page gives it content (no page does: Pocket's Dictate folds into the microphone, ASK-ANSWERS)
  const moreNode = slots.more && typeof slots.more === 'object' ? slots.more : null;
  let panel = null, more = null;
  if (moreNode) {
    panel = el('div', 'ask-more', { id: idOf('more'), hidden: '' });
    const moreSlot = el('div', 'ask-more-slot');
    moreSlot.append(moreNode);
    panel.append(moreSlot);
    more = button('more', TEXT.both.more, 'ask-more-btn', { id: idOf('moreButton'), 'aria-expanded': 'false', 'aria-controls': idOf('more') });
  }
  const bar = el('div', 'ask-bar');
  const left = el('div', 'ask-slot ask-slot-left');
  let attach = null;
  if (slots.attach === true) {
    attach = button('attach', TEXT.both.attach, 'ask-attach', { id: idOf('attach') });
    left.append(attach);
  }
  if (more) left.append(more);
  const label = el('label', 'ask-field-wrap');
  const labelText = el('span', 'ask-vh');
  labelText.textContent = words.label.field;
  const fieldAttrs = { id: idOf('field'), rows: '1', placeholder: TEXT.both.placeholder, autocomplete: 'off',
    enterkeyhint: 'send', 'aria-describedby': idOf('count') };
  if (app === 'pocket') fieldAttrs.maxlength = String(limits.chars);        // Pocket's field today (index.html:11)
  const field = el('textarea', 'ask-field', fieldAttrs);
  label.append(labelText, field);
  const right = el('div', 'ask-slot ask-slot-right');
  // the microphone: always in the ask box when the page gives it (not swapped out while the person types)
  let voice = null;
  if (slots.voice && typeof slots.voice === 'object') {
    voice = el('div', 'ask-voice', { id: idOf('voice') });
    voice.append(slots.voice);
    right.append(voice);
  }
  const send = button('send', words.label.send, 'ask-send', { type: 'submit', id: idOf('send'), 'aria-describedby': idOf('status') });
  right.append(send);
  if (left.childNodes.length) bar.append(left);
  bar.append(label, right);
  // above the pill, only when there is something to say: the count, the one state line, its actions, the override
  // foot: the surface joined to the pill (its lower edge behind the pill's rounded corners, holding no content); in it
  // the part that scrolls, which ends at the pill's real top edge (fix round 2, M2)
  const foot = el('div', 'ask-foot', { hidden: '' });
  const inner = el('div', 'ask-foot-in');
  foot.append(inner);
  const count = el('p', 'ask-count', app === 'console' ? { id: idOf('count'), 'aria-live': 'polite' } : { id: idOf('count') });
  const status = el('p', 'ask-status', { id: idOf('status') });
  const actions = el('div', 'ask-actions');
  // The thread (LIVING S1; owner decision LIVING-ANSWERS 3 and 4): while the line is about the page's focus task, the
  // foot is one quiet line: the sentence (only what the entity does not already say), the step ("2 of 4"), one mark
  // per page so far, Details, and the task's actions, the last of them Cancel (one Shift+Tab from the field). Details
  // open in place, above the line inside the part that scrolls (on a phone the foot stands on the keyboard as a
  // sheet), never in the entity's band: the stages, the counts, who asked, the kind and why, the budget, and the page's
  // own part (Pocket: who drives this research). In reading and Tab order: the sentence, the step, Details, the details
  // it opens, then the actions, so Cancel stays last, one Shift+Tab from the field (fix round 2, minor 1).
  // An offered hand-off (data-offer) shows its whole sentence and its Accept on the line in every mode (R2).
  const details = el('div', 'ask-details', { id: idOf('details'), hidden: '' });
  const progress = el('p', 'ask-progress', { hidden: '' });
  const toggle = el('button', 'ask-toggle', { type: 'button', id: idOf('detailsButton'), 'aria-expanded': 'false',
    'aria-controls': idOf('details'), hidden: '' });
  // the bubble's one icon button (small to the eye, a 44 px target), named for what it does: "Show sources and
  // details" / "Hide …" (bubble.mjs label)
  toggle.append(glyph('fold'));
  toggle.setAttribute('aria-label', B.label(false, false));
  // a short screen (fit(): data-compact): the sentence is one clipped row and its whole text is first in Details; the
  // actions the row has no room for (data-tight) are in Details too, Cancel (the last) staying on the row
  const saidCopy = el('p', 'ask-details-said');
  const spare = el('div', 'ask-details-actions');
  let pageDetails = null;    // the page's own part of the details (ask.setDetails)
  // the active project beside the line (V1 K3, spec 5.3: plain text, never a second field; ask.setContext)
  const context = el('p', 'ask-context', { id: idOf('context'), hidden: '' });
  // the bubble's turn: the person's words, the reply, the serious cautions; its fold's parts live in the details
  const turnBox = el('div', 'ask-turn', { id: idOf('turn'), hidden: '' });
  const you = el('p', 'ask-you', { hidden: '', role: 'group', 'aria-label': B.WORDS.user });
  const reply = el('p', 'ask-reply', { hidden: '', role: 'group', 'aria-label': B.WORDS.agent });
  const kept = el('ul', 'ask-kept', { hidden: '' });
  // the reply and, at the right end of its first line, the fold button (drawTurn moves it there while a reply shows)
  const replyRow = el('div', 'ask-reply-row');
  replyRow.append(reply);
  const decision = el('div', 'ask-decision', { hidden: '' });
  const setDecision = node => {
    decision.replaceChildren(...(node ? [node] : []));
    decision.hidden = !node;
  };
  turnBox.append(you, replyRow, kept, decision);
  const foldAnswer = el('div', 'ask-fold-answer');
  // the fold's last item: the full report (the page opens it; no Open button stands beside the answer)
  const foldFull = el('p', 'ask-fold-full', { hidden: '' });
  const foldEarlier = el('section', 'ask-fold-earlier', { hidden: '' });
  inner.append(context, turnBox, status, progress, toggle, details, actions, count);   // the count on its own line under the sentence (fix round 2, W3)
  let box = null, row = null;
  if (app === 'console') {
    row = el('div', 'ask-disclose-row', { id: idOf('discloseRow'), hidden: '' });
    const check = el('label', 'ask-check');
    box = el('input', 'ask-disclose', { type: 'checkbox', id: idOf('disclose') });
    check.append(box, ' ' + words.label.disclose);
    row.append(check);
    inner.append(row);
  }
  const say = el('p', 'ask-vh ask-say', { id: idOf('say'), role: 'status', 'aria-live': 'polite', 'aria-atomic': 'true' });
  if (panel) form.append(panel);
  sendForm.append(bar);
  form.append(foot, sendForm, say);   // the state above the pill, in reading and Tab order too
  root.append(form);

  // ---- state: what is on screen, never a record of the request ------------------------------------------------------
  let busy = false, composing = false, disposed = false;
  let available = true, reason = null, online = true;
  let shownVm = fromDraft('', limits, { app });  // the last view model applied
  let refused = null;   // the console's privacy refusal: { text, kinds, own, extra } of the refused send (own: the field's)
  let timer = 0, pendingSay = null, saidAt = -Infinity, lastSaid = '';
  // Pocket's questions waiting on the device (fix round 2, W1): the line's resting model (ask.rest()), shown where the
  // person's typing would otherwise leave the line empty; null while none waits
  let resting = null;
  let contextText = '', contextActive = false;   // ask.setContext (V1 K3)
  let bubble = B.start(), turnSeq = 0;
  let before = null;                   // the bubble as it was before the send in flight: shown again if that comes back unsent
  // the task whose report the page shows (ask.reading()): the turn of that task is not repeated beside it; with another
  // task's report open the turn is folded and small
  let readingId = null;
  const turnTask = () => { const t = B.view(bubble).turn; return t ? t.taskId : null; };
  // quiet once its answer is there (the report shows it); while the task runs the turn keeps its row and details
  const readingOwn = () => { const t = B.view(bubble).turn; return Boolean(readingId) && Boolean(t) && t.taskId === readingId && Boolean(t.response); };
  const readingOther = () => Boolean(readingId) && turnTask() !== readingId && form.getAttribute('data-turn') !== null;
  // marked at once (fit() keeps the marks when it measures): small while another task's report is open
  let small = false;
  function markSmall() {
    const now = readingOther();
    if (now) { form.setAttribute('data-compact', ''); form.setAttribute('data-short', ''); }
    else if (small) { form.removeAttribute('data-compact'); form.removeAttribute('data-short'); }
    small = now;
  }           // the conversation bubble (bubble.mjs); the turn drawn last

  const draftNow = () => fromDraft(field.value, limits, { app });

  // why Send cannot be pressed, said on the state line only while the field holds text: the console's reason from the
  // page (setAvailability), Pocket's as research-ui.mjs buttons() says it; with an empty field nothing (Send is dimmed
  // and a tap says what Enter says: "Type a question first." on Pocket)
  function hint(draft, hasText) {
    if (!hasText) return '';
    const said = available ? '' : (typeof reason === 'string' && Object.hasOwn(words.why, reason) ? words.why[reason] : '');
    if (app === 'console' || !available) return said;
    if (busy) return '';                          // the line says "Sending your question…"
    if (!draft.count || draft.count.over) return words.line.shorten;
    return online || resting ? '' : words.line.offlineHere;   // the waiting line already says it waits (W1)
  }

  function sync() {
    // the turn's own report open: no fold beside it, unless a question to the person (an approval) needs its details, or
    // the page has a part of its own there (Pocket: who drives this research, its hand-off): then only that part
    const own = readingOwn() && !(shownVm.from === 'task' && shownVm.state === 'awaiting_approval');
    const pagePart = Boolean(pageDetails && pageDetails.parentNode === details && pageDetails.childNodes.length);
    if (own && pagePart) details.setAttribute('data-page-only', ''); else details.removeAttribute('data-page-only');
    if (own) turnBox.hidden = !pagePart && !B.view(bubble).late.length;   // the icon is in the turn's box
    if (own && !pagePart) {
      if (toggle.getAttribute('aria-expanded') === 'true') { toggle.setAttribute('aria-expanded', 'false'); details.hidden = true; }
      toggle.hidden = true;
    }
    const draft = draftNow();
    // what the request allows (a draft model's controls are about its own text: the live draft decides those)
    const c = shownVm.from === 'draft' ? draft.controls : shownVm.controls;
    const hasText = field.value.trim() !== '';
    // always in the row (R1); empty: dimmed and aria-disabled, but a tap still says what Enter says
    send.disabled = busy || (hasText && (!available || !c.send.enabled || !draft.controls.send.enabled));
    if (hasText) send.removeAttribute('aria-disabled');
    else send.setAttribute('aria-disabled', 'true');
    if (more) more.disabled = busy || !c.more.enabled;
    if (attach) attach.disabled = busy || !c.attach.enabled;
    if (row) {
      row.hidden = !refusalOpen();
      box.disabled = busy;
    }
    // the count from NEAR of a limit, as today's words
    write(count, draft.count && draft.count.near ? draft.count.text : '');
    count.setAttribute('data-over', draft.count && draft.count.over ? 'true' : 'false');
    const why = hint(draft, hasText);
    // one state line: while the draft is over a limit the count is that line (an earlier outcome's line waits)
    const over = Boolean(draft.count && draft.count.over);
    const said = why || (shownVm.from === 'draft' || (over && app === 'console') ? '' : lineShown());
    write(status, said, quoteOf(said));
    saidCopy.textContent = status.textContent;
    const held = !why && (finishedHere() || (own && shownVm.state === 'completed' && shownVm.thread?.id === readingId));
    if (held) { status.setAttribute('data-held', ''); saidCopy.setAttribute('data-held', ''); }
    else { status.removeAttribute('data-held'); saidCopy.removeAttribute('data-held'); }
    status.hidden = held;
    status.setAttribute('data-tone', why ? (draft.count && draft.count.over ? 'danger' : 'warn') : shownVm.tone);
    const footWasHidden = foot.hidden;
    // the project shows with the line; an active one keeps the foot open on its own (no project: said only with a line
    // of the continuity, its offer or its card, and gone once the line says something else, a report opened included)
    const lined = Boolean(count.textContent || (status.textContent && !held) || actions.childNodes.length || (row && !row.hidden) || !toggle.hidden || !turnBox.hidden);
    context.hidden = !contextText || !(contextActive || (lined && shownVm.from === 'continuity'));
    context.textContent = contextText;
    // History can open a completed report with no matching bubble turn.
    // Only suppress a redundant "Completed / Open" row. A draft notice,
    // caution, hand-off, other turn or action still owns its space.
    const duplicate = readingId && readingId === shownVm.thread?.id && shownVm.state === 'completed'
      && !why && !count.textContent && context.hidden && !pagePart && turnBox.hidden
      && (!row || row.hidden) && [...actions.childNodes].every(a => a.getAttribute('data-action') === 'open');
    foot.hidden = Boolean(duplicate) || !(lined || !context.hidden);
    // the count's live region was out of the page while nothing was above the field: its first words go through the
    // announcing line (the console's count only; Pocket's count is not live)
    if (footWasHidden && !foot.hidden && count.textContent && app === 'console') announce(count.textContent);
    // the room changes only when the state appears or goes (or the box's size, the window, the page: see fit());
    // a keystroke that changes neither reads no layout (fix round 2, M5)
    if (footWasHidden !== foot.hidden) fit();
  }

  // The room (R3, fix round 2 M2/M3, fix round 3 N4). The field grows by its own rule (6 lines / 40svh, ask.css) and
  // the room under top().field, the same with or without a state: a state never takes room from the field. The state
  // above the pill ends at the pill's real top edge (the layout does that) and may rise to top().state: past it, it
  // keeps a max-block-size and scrolls inside. Both are given back without top(). Run only when the room can change:
  // the box's size (the field's height, the state appearing, going or growing), the window, and the page's own call
  // when its entity moves or its word changes size (ask.fit()); never per keystroke.
  function fit() {
    if (disposed || typeof win.getComputedStyle !== 'function' || !field.style || !foot.style) return;
    const tall = vv && Number.isFinite(vv.height) && vv.height > 0 ? vv.height : win.innerHeight;
    // the box's share of the visible height with the thread in two rows, measured with that layout (one synchronous
    // layout, only here, never per keystroke): past COMPACT_SHARE the thread is one row
    let compact = false;
    if (typeof tall === 'number' && tall > 0 && !foot.hidden && (!toggle.hidden || !turnBox.hidden) && typeof form.getBoundingClientRect === 'function') {
      form.removeAttribute('data-compact');
      form.removeAttribute('data-tight');
      compact = form.getBoundingClientRect().height > COMPACT_SHARE * tall;
    }
    // another task's report open: the turn is one small row and its serious cautions, the report stays free
    if (compact || small) form.setAttribute('data-compact', '');
    else form.removeAttribute('data-compact');
    // a really short screen: still past the share in one row, the person's words give way too (data-short)
    form.removeAttribute('data-short');
    if (small || (compact && !you.hidden && form.getBoundingClientRect().height > COMPACT_SHARE * tall)) form.setAttribute('data-short', '');
    fitRow();
    // the details' focused control is never under the sticky actions, however many rows they take (minor 2)
    if (inner.style && typeof inner.style.setProperty === 'function' && typeof actions.getBoundingClientRect === 'function') {
      const h = actions.childNodes.length ? actions.getBoundingClientRect().height : 0;
      if (h > 0) inner.style.setProperty('scroll-padding-block-end', (h + 12) + 'px');
      else inner.style.removeProperty('scroll-padding-block-end');
    }
    const lim = typeof options.top === 'function' ? options.top() : null;
    const limitOf = (k) => { const v = typeof lim === 'number' ? lim : lim && typeof lim === 'object' ? lim[k] : null;
      return typeof v === 'number' && Number.isFinite(v) ? v : null; };
    // Budget from viewport and header only. Using the shrinking figure as the
    // limit for the growing conversation would create a resize feedback loop.
    const home = doc.documentElement?.getAttribute?.('data-view') === 'presence';
    const reserve = home && !keyboardOpen() && tall >= 440 ? Math.min(196, .23 * tall) : 0;
    const fieldTop = home ? limitOf('state') + reserve + (foot.hidden ? 0 : 92) : limitOf('field');
    // the bubble never covers the entity's figure: no higher than the field's edge while it shows a turn and a task's or
    // a draft's line; a question to the person (an approval) and a Send's own message (a refusal with its box, an
    // error) keep the room up to top().state (M3)
    const held = form.getAttribute('data-turn') !== null && ['task', 'draft'].includes(shownVm.from)
      && shownVm.state !== 'awaiting_approval' && !refusalOpen();
    const stateTop = home ? limitOf('state') + reserve : held && fieldTop !== null && limitOf('state') !== null ? Math.max(limitOf('state'), fieldTop) : limitOf('state');
    const px = (v) => parseFloat(v) || 0;
    const under = -px(win.getComputedStyle(foot).marginBottom);   // the part of the state behind the pill's corners
    if (stateTop === null) foot.style.removeProperty('max-block-size');
    else {
      let room = Math.max(0, bar.getBoundingClientRect().top + under - stateTop);
      // a short screen (a phone held sideways, the keyboard open, a page zoomed to 200 % or 400 %) leaves little above
      // the pill: the state keeps three lines, or the actions' rows and one line when they are taller, and covers the
      // entity's figure that far rather than hide the answer (minor 3; DAY1-A01)
      const cs = win.getComputedStyle(status);
      const line = px(cs.lineHeight) || 1.5 * px(cs.fontSize) || 21;
      const acts = actions.childNodes.length && typeof actions.getBoundingClientRect === 'function' ? actions.getBoundingClientRect().height : 0;
      // Over the figure, never over the header (M3): past the keyboard (minor 3) alone, as before DAY1-A01
      const floor = Math.max(3 * line, acts + line) + 16 + under, head = limitOf('state');
      room = Math.max(room, keyboardOpen() || head === null ? floor : Math.min(floor, Math.max(0, bar.getBoundingClientRect().top + under - head)));
      foot.style.setProperty('max-block-size', room + 'px');
    }
    if (fieldTop === null) { field.style.removeProperty('--ask-room'); edge(); return; }
    // the bottom of the part of the page a person sees: above the on-screen keyboard while it is open (§3.6)
    const seen = vv && Number.isFinite(vv.height) && vv.height > 0 ? vv.offsetTop + vv.height : doc.documentElement.clientHeight;
    const bottom = seen - px(win.getComputedStyle(form).paddingBottom);
    const room = Math.max(0, bottom - fieldTop);
    const pill = px(win.getComputedStyle(bar).minHeight);
    const least = px(win.getComputedStyle(field).minHeight);
    const frame = pill - least;                                     // the pill's padding and border around the field
    field.style.setProperty('--ask-room', Math.max(least, room - frame) + 'px');
    edge();
  }
  // a short screen's row (data-compact): when the actions no longer share one line, all but the last (Cancel while a
  // task runs) move into Details (data-tight), so Cancel stays whole above the keyboard (G4)
  // a soft edge at the bubble's lower end while more of it lies below (data-more on the foot)
  function edge() {
    const more = typeof inner.scrollHeight === 'number' && inner.scrollHeight - inner.scrollTop - inner.clientHeight > 1;
    if (more) foot.setAttribute('data-more', ''); else foot.removeAttribute('data-more');
  }
  function fitRow() {
    form.removeAttribute('data-tight');
    if (form.getAttribute('data-compact') === null || foot.hidden || toggle.hidden) return;
    const kids = [...actions.childNodes].filter((k) => typeof k.getBoundingClientRect === 'function');
    if (kids.length < 2) return;
    const top = kids[0].getBoundingClientRect().top;
    if (kids.some((k) => Math.abs(k.getBoundingClientRect().top - top) > 1)) form.setAttribute('data-tight', '');
  }
  let fitting = 0;
  const later = typeof win.requestAnimationFrame === 'function' ? (fn) => win.requestAnimationFrame(fn) : null;
  // from the ResizeObserver: in the next frame, so the sizes fit() writes never loop inside one observation
  function fitSoon() {
    if (!later) { fit(); return; }
    if (fitting) return;
    fitting = later(() => {
      fitting = 0;
      if (disposed) return;
      // The home stage depends on this height. Publish it outside ResizeObserver
      // delivery so a resize of the observed main element starts a fresh frame.
      if (doc.documentElement?.dataset?.view === 'presence') {
        rootStyle.setProperty('--ask-h', form.getBoundingClientRect().height + 'px');
      }
      fit();
    });
  }

  function flush() {
    timer = 0;
    const next = pendingSay;
    pendingSay = null;
    if (disposed || next === null || next.text === lastSaid) return;
    write(say, next.text, next.quote);            // the same words as the line (the console's `code` spans)
    lastSaid = next.text;
    saidAt = Date.now();
  }
  // the screen reader's announcement: at most one per ANNOUNCE_GAP_MS, the latest text winning. The person's own
  // question inside it (quote) is taken with the words when they are given, not when they are said: the line may show
  // another model by then (package ASK-B)
  function announce(text) {
    if (!text) return;
    const next = { text, quote: quoteOf(text) };
    if (timer) { pendingSay = next; return; }
    if (text === lastSaid) return;
    pendingSay = next;
    const wait = saidAt + ANNOUNCE_GAP_MS - Date.now();
    if (wait <= 0) flush();
    else timer = win.setTimeout(flush, wait);
  }

  // Apply a view model: the line, its tone and its actions at once; the announcement through announce().
  // A task poll or the outbox replaces neither a Send in flight ("Working…": the line is about the newest question) nor
  // an open refusal: its line, aria-invalid and the box stay until the owner types, sends again, or the page calls
  // clear() or setDraft().
  function refusalOpen() { return refused !== null && (!refused.own || field.value === refused.text); }
  // The outcome of a Cancel the person pressed here and the line about what was kept, in one order (a poll may skip
  // "Cancel requested" and bring "Cancelled" before the page's kept line): the task's cancelled model is held while
  // the kept line may still come (CANCEL_HOLD_MS); the kept line ends the hold and the held model is dropped (that line
  // says the outcome); a cancelled model of a task whose kept line is shown changes nothing; without the kept line the
  // held model is drawn and said once the time is up.
  let cancelling = null, heldVm = null, holdTimer = 0, keptFor = null;
  const cancelledOf = (vm, id) => vm.from === 'task' && vm.state === 'cancelled' && vm.thread && id && vm.thread.id === id;
  function endHold() { if (holdTimer && typeof win.clearTimeout === 'function') win.clearTimeout(holdTimer); holdTimer = 0; heldVm = null; }
  function render(vm) {
    if (disposed) return;
    const whole = vm && typeof vm === 'object' && typeof vm.line === 'string' && typeof vm.state === 'string'
      && vm.controls && ['send', 'talk', 'more', 'attach'].every((k) => vm.controls[k] && typeof vm.controls[k] === 'object');
    if (whole && (vm.from === 'task' || vm.from === 'outbox') && (busy || refusalOpen())) return;
    if (whole && cancelledOf(vm, keptFor)) return;
    if (whole && cancelling && cancelledOf(vm, cancelling) && typeof win.setTimeout === 'function') {
      heldVm = vm;
      if (!holdTimer) holdTimer = win.setTimeout(() => { const v = heldVm; holdTimer = 0; heldVm = null; cancelling = null; if (v) render(v); }, CANCEL_HOLD_MS);
      return;
    }
    if (whole && vm.from === 'continuity') { keptFor = (vm.thread && vm.thread.id) || cancelling; endHold(); cancelling = null; }
    // a model that is not one says nothing about a send: the neutral "cannot tell"
    shownVm = whole ? vm : fromTask(null, { app });
    if (shownVm.from !== 'draft') {
      if (shownVm.invalid === true) field.setAttribute('aria-invalid', 'true');
      else field.removeAttribute('aria-invalid');
      // Pocket ties a refusal to the field (research-ui.mjs fail(), private_data)
      if (app === 'pocket') field.setAttribute('aria-describedby', shownVm.invalid === true ? idOf('count') + ' ' + idOf('status') : idOf('count'));
    }
    // a new kind of state is read from its first line; a refresh of the same kind (the 2-second poll) leaves a person
    // reading its later lines where they are (fix round 3, N7 f)
    if (details.hidden && form.getAttribute('data-state') !== shownVm.state) inner.scrollTop = 0;
    form.setAttribute('data-state', shownVm.state);
    // a redraw (the poll's) keeps the focus on the same action, or gives it back to the field when that action is gone
    const had = doc.activeElement;
    const kept = had && had !== field && foot.contains(had) && typeof had.getAttribute === 'function' ? had.getAttribute('data-action') : null;
    const thread = shownVm.thread && typeof shownVm.thread === 'object' ? shownVm.thread : null;
    const footWas = !foot.hidden && typeof foot.getBoundingClientRect === 'function' ? foot.getBoundingClientRect().height : 0;
    drawActions([...(thread && Array.isArray(thread.actions) ? thread.actions : []), shownVm.primary, shownVm.secondary]);
    drawTurn();
    drawThread(thread);
    keepRoom(thread, footWas);
    sync();
    fitRow();
    if (kept) {
      const again = [...actions.childNodes].find((b) => b.getAttribute?.('data-action') === kept);
      const now = doc.activeElement;
      if (again) again.focus();
      // the action is gone (Accept, Cancel): Details, which stays, rather than the field, which raises a phone's
      // keyboard and cuts the announcement short (minor 9); the field only when there is no Details
      else if (!now || now === doc.body || now === had) (toggle.hidden ? field : toggle).focus();
    }
    // a normal finish whose answer the bubble said: its "Completed" is not said after it, which would cut the answer
    // short in a screen reader (DAY1-A04); said before the answer, the answer replaces it
    if (shownVm.from !== 'draft' && !entitySays(shownVm) && !finishedHere()) announce(typeof shownVm.say === 'string' ? shownVm.say : shownVm.line);
  }
  // When the thread's task ends, the foot keeps the height it had while the task ran, until the line is about something
  // else: the box stands on the bottom of the screen (its top moves when it shrinks), so the answer's arrival moves
  // nothing (LIVING S1 fix round, G2). A new thread, a message or the field's text let it take its own height again.
  let roomOf = null, room = 0;
  function keepRoom(th, was) {
    const id = th && typeof th.id === 'string' ? th.id : null;
    if (id && ['submitted', 'queued', 'running', 'awaiting_approval'].includes(shownVm.state)) { roomOf = id; room = 0; }
    else if (id && id === roomOf && !room && was > 0) room = was;
    else if (!id || id !== roomOf) { roomOf = null; room = 0; }
    // the conversation bubble takes its own height: its turn's words change with the answer anyway, and a kept height
    // would leave an empty band above the pill and push the bubble over the entity's word
    if (form.getAttribute('data-turn') !== null) room = 0;
    if (foot.style) foot.style.minHeight = room ? String(room) + 'px' : '';
  }
  // A running stage of the task the entity leads with (data-lead) is announced by the entity's own live region, with its
  // step: the thread's status region does not say it again; it says what the entity does not (a sentence of its own:
  // cancelling, no worker, an offer, an ending, a Send's outcome) (LIVING S1 fix round, M3)
  function entitySays(vm) {
    const th = vm && vm.thread;
    if (!th || vm.state !== 'running' || th.note || th.offered) return false;
    const lead = form.getAttribute('data-lead');
    return Boolean(lead && th.id && lead === th.id);
  }

  // The line's actions, and the page's focus task's Cancel (options.keep()) whatever the line shows while that task can
  // be cancelled, last: a message (an empty Send, a check that sent nothing, an error, a question waiting on the device)
  // never takes it away (LIVING S1 fix round, B2). The actions but the last are in Details too (a short screen, G4).
  let offeredNow = [];
  function drawActions(offered) {
    offeredNow = offered;
    const drawn = offered.filter((a) => a && ACTIONS.includes(a.action) && !(a.action === 'open' && turnOfLine()));
    let kept = null;
    try { kept = typeof options.keep === 'function' ? options.keep() : null; } catch { kept = null; }
    if (kept && kept.action === 'cancel' && !drawn.some((a) => a.action === 'cancel')) drawn.push(kept);
    const button = (a) => {
      const b = a.href ? el('a', 'ask-action', { href: a.href }) : el('button', 'ask-action', { type: 'button' });
      b.setAttribute('data-action', a.action);
      for (const k of ['task', 'question', 'turn']) if (typeof a[k] === 'string' || Number.isInteger(a[k])) b.setAttribute('data-' + k, String(a[k]));
      b.textContent = a.label;
      if (typeof a.name === 'string' && a.name.startsWith(a.label)) b.setAttribute('aria-label', a.name);   // its label first
      return b;
    };
    actions.replaceChildren(...drawn.map(button));
    // Details' copies of the actions a tight row hides: never Accept, which stays on the row (R2)
    spare.replaceChildren(...drawn.slice(0, -1).filter((a) => a.action !== 'accept').map(button));
  }

  // the lead task the entity shows (line.mjs writes it on the form as data-lead): the thread names the stage word and
  // the question only when the entity shows another task, or none; else it says only what the entity does not
  function lineShown() {
    const th = shownVm.thread;
    if (!th || typeof th !== 'object') {
      // a conversation reply the bubble shows: the line says only that nothing was looked up
      const now = B.view(bubble).turn;
      return now && now.talk && now.talk === shownVm.quote ? TEXT.talk.label : shownVm.line;
    }
    const lead = form.getAttribute('data-lead');
    // In the reading pane, name the background task beside its own controls.
    if (readingId && th.id && readingId !== th.id && shownVm.state !== 'completed') return th.named;
    if (lead && th.id && lead === th.id) return th.quiet;
    // the bubble shows the person's words of this task: the line says its state without quoting them again
    const t = B.view(bubble).turn;
    if (t && t.you && th.id && t.taskId === th.id) return [th.note || th.word, th.offered].filter(Boolean).join(' ');
    return th.named;
  }
  // a normal finish whose answer the bubble shows: the answer says it (and the entity's word); the state's line is
  // kept for the screen reader and the page, drawn only inside the fold
  function finishedHere(vm = shownVm) {
    const t = B.view(bubble).turn, th = vm.thread;
    return Boolean(t && t.reply && th && th.id && t.taskId === th.id && vm.state === 'completed' && vm.tone === 'normal');
  }
  // the bubble holds a turn about the line's task: no Open beside it (the fold's last item is "Full report")
  function turnOfLine() {
    const t = B.view(bubble).turn, th = shownVm.thread;
    return Boolean(t && th && th.id && t.taskId === th.id && shownVm.state !== 'awaiting_approval');
  }
  // The thread's own parts: data-focus on the form, the step and the marks, Details and its content (the page's own part
  // last, the same node each time, so a focus inside it survives a redraw). No thread: none of them, and the details
  // close.
  function drawThread(th) {
    if (!th) {
      form.removeAttribute('data-focus');
      form.removeAttribute('data-offer');
      progress.replaceChildren();
      progress.hidden = true;
      // the bubble's own fold (an answer, earlier turns) keeps the button without a task
      if (B.view(bubble).foldable) { toggle.hidden = false; details.replaceChildren(foldAnswer, foldEarlier, foldFull); nameToggle(); return; }
      // the focus inside the details (the hand-off field) goes to the field, not to the page (minor 10)
      const inside = details.contains(doc.activeElement);
      if (toggle.getAttribute('aria-expanded') === 'true') openDetails(false, false);
      if (inside) field.focus();
      toggle.hidden = true;
      details.replaceChildren();
      return;
    }
    if (typeof th.id === 'string' && th.id) form.setAttribute('data-focus', th.id); else form.removeAttribute('data-focus');
    if (th.offered) form.setAttribute('data-offer', ''); else form.removeAttribute('data-offer');
    const parts = [];
    if (th.stepText) {
      const step = el('span', 'ask-step');
      step.textContent = th.stepText;
      parts.push(step);
    }
    // while a stage runs the marks keep their room from the start (ask.css), so the first page moves nothing
    if (th.marks > 0 || th.stepText) {
      const marks = th.marks > 0 ? el('span', 'ask-marks', { role: 'img', 'aria-label': th.marksLabel })
        : el('span', 'ask-marks', { 'aria-hidden': 'true' });
      for (let i = 0; i < th.marks; i += 1) marks.append(el('span', 'ask-mark'));
      if (th.moreText) {
        const more = el('span', 'ask-marks-more', { 'aria-hidden': 'true' });
        more.textContent = th.moreText;
        marks.append(more);
      }
      parts.push(marks);
    }
    progress.replaceChildren(...parts);
    progress.hidden = !parts.length;
    toggle.hidden = false;
    const sections = (Array.isArray(th.sections) ? th.sections : []).map((s) => {
      const box = el('section', 'ask-details-part');
      const title = el('h3', 'ask-details-title');
      title.textContent = s.title;
      const list = el('ul', 'ask-details-list');
      for (const item of s.items) {
        const li = el('li', 'ask-details-item', { 'data-mark': item.state });
        li.textContent = item.text;
        list.append(li);
      }
      box.append(title, list);
      return box;
    });
    // the page's own part stays where it is when it is already last: moving it would take the focus from inside it
    if (pageDetails && pageDetails.parentNode === details && details.lastChild === pageDetails) {
      while (details.firstChild !== pageDetails) details.firstChild.remove();
      pageDetails.before(saidCopy, spare, foldAnswer, ...sections, foldEarlier, foldFull);
    } else {
      details.replaceChildren(saidCopy, spare, foldAnswer, ...sections, foldEarlier, foldFull, ...(pageDetails ? [pageDetails] : []));
    }
    nameToggle();
  }
  function nameToggle() {
    const view = B.view(bubble);
    const n = view.turn?.response?.trust?.sources;
    const total = B.WORDS.total(readingOwn() ? 0 : n);
    if (total) toggle.setAttribute('data-total', total);
    else toggle.removeAttribute('data-total');
    const label = B.label(toggle.getAttribute('aria-expanded') === 'true', Boolean(total));
    toggle.setAttribute('aria-label', B.WORDS.counted(label, total));
  }
  // The bubble's turn and its fold's parts. A new turn starts folded (the focus inside the fold goes to the button).
  function drawTurn() {
    const v = B.view(bubble);
    const t = v.turn;
    if (t && t.seq !== turnSeq) {
      turnSeq = t.seq;
      if (toggle.getAttribute('aria-expanded') === 'true') {
        const inside = details.contains(doc.activeElement);
        toggle.setAttribute('aria-expanded', 'false');
        details.hidden = true;
        if (inside) toggle.focus();
      }
    }
    // the turn's own report open on the page: its words, reply and cautions are there; another task's cautions stay
    const own = readingOwn();
    turnBox.hidden = (!t || own) && !v.late.length;
    if (t) form.setAttribute('data-turn', String(t.seq)); else form.removeAttribute('data-turn');
    // a conversation reply has no report behind it: it is never cut to a line (ask.css)
    if (t && t.talk) form.setAttribute('data-talk', ''); else form.removeAttribute('data-talk');
    markSmall();
    you.textContent = t && t.you ? t.you.text : '';
    you.hidden = !(t && t.you) || own;
    if (t && t.you && t.you.provisional) you.setAttribute('data-provisional', ''); else you.removeAttribute('data-provisional');
    reply.textContent = t && t.reply ? t.reply.text : '';
    reply.hidden = !(t && t.reply) || own;
    reply.setAttribute('data-tone', t && t.reply ? t.reply.tone : 'normal');
    // the serious cautions in words: the turn's, then those of late answers to earlier questions (never folded)
    kept.replaceChildren(...[...(t && !own ? t.severe : []), ...lateLines(v)].map((text) => { const li = el('li', 'ask-kept-item'); li.textContent = text; return li; }));
    kept.hidden = !kept.childNodes.length;
    const open = t && t.taskId && typeof options.openReport === 'function' ? (part) => call('openReport', t.taskId, part) : null;
    drawDisclosures(t ? t.response : null, foldAnswer, { h, open, omit: ['full'] });
    if (open) {
      const b = h('button', { type: 'button', class: 'answerdisclosure', 'data-disclosure': 'full', text: B.WORDS.full, onclick: () => { openDetails(false, false); open('full'); } });
      foldFull.replaceChildren(b);
    } else foldFull.replaceChildren();
    foldFull.hidden = !open;
    // the fold button at the right end of the reply's first line while a reply shows, else on the line's row
    // moving the button would take the focus from it: it is given back
    const focused = doc.activeElement === toggle;
    if (t && t.reply) { if (toggle.parentNode !== replyRow) replyRow.append(toggle); }
    else if (toggle.parentNode !== inner) inner.replaceChildren(context, turnBox, status, progress, toggle, details, actions, count, ...(row ? [row] : []));
    if (focused && doc.activeElement !== toggle) toggle.focus();
    const items = v.earlier.map((e) => {
      const li = el('li', 'ask-earlier-item', e.talk ? { 'data-talk': '' } : {});
      const q = el('p', 'ask-earlier-q');
      q.textContent = e.question;
      const a = el('p', 'ask-earlier-a');
      a.textContent = e.reply;
      li.append(...[e.question ? q : null, e.reply ? a : null].filter(Boolean));
      if (e.taskId && typeof options.openReport === 'function') {
        const b = el('button', 'ask-earlier-open', { type: 'button', 'aria-label': B.WORDS.openNamed(e.question) });
        b.textContent = B.WORDS.open;
        b.addEventListener('click', () => { openDetails(false, false); call('openReport', e.taskId, 'full'); });
        li.append(b);
      }
      return li;
    });
    if (items.length) {
      const title = el('h3', 'ask-details-title');
      title.textContent = B.WORDS.earlier;
      const list = el('ul', 'ask-earlier');
      list.append(...items);
      foldEarlier.replaceChildren(title, list);
    } else foldEarlier.replaceChildren();
    foldEarlier.hidden = !items.length;
  }
  // the page's element builder for answer-frame.mjs (its h(tag, attrs, ...kids)), in this document
  function h(tag, attrs = {}, ...kids) {
    const node = doc.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === 'text') node.textContent = v;
      else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? '' : String(v));
    }
    for (const kid of kids.flat(Infinity)) if (kid !== null && kid !== undefined && kid !== false) node.append(kid);
    return node;
  }
  // a change of the bubble: its turn, the fold and the line drawn again
  const lateLines = (v) => v.late.flatMap((e) => e.severe.map((w) => B.WORDS.late(e.question, w)));
  // what the bubble has announced: the turn's reply (its seq and words) and each serious caution (its task and words)
  let saidTurn = '', saidLate = new Set();
  function bubbleChanged(next) {
    if (disposed || next === bubble) return;
    bubble = next;
    share(bubble);
    drawTurn();
    drawThread(shownVm.thread);
    sync();
    // announced once: a typed reply followed by its serious cautions; in a voice turn (the reply is spoken) its serious
    // cautions alone; then the serious cautions of a late answer to an earlier question. The person's words never.
    const v = B.view(bubble), t = v.turn;
    const parts = [];
    const fresh = (taskId, w) => { const k = JSON.stringify([taskId, w]); if (saidLate.has(k)) return false; saidLate.add(k); return true; };
    if (t && t.response) {
      const severe = t.severe.filter((w) => fresh(t.taskId, w));
      const reply = t.reply && !t.reply.voice && saidTurn !== JSON.stringify([t.seq, t.reply.text]) ? t.reply.text : '';
      if (reply) saidTurn = JSON.stringify([t.seq, reply]);
      parts.push(...[reply, ...severe].filter(Boolean));
    }
    for (const e of v.late) for (const w of e.severe) if (fresh(e.taskId, w)) parts.push(B.WORDS.late(e.question, w));
    if (parts.length) announce(parts.join(' '));
  }
  // an exchange forgotten leaves the bubble, what an unsent message would bring back, and the screen reader's region at
  // once (its words stay there until the next announcement)
  function drop(f) {
    say.textContent = '';
    pendingSay = null;
    if (before) before = f(before);
    bubbleChanged(f(bubble));
  }
  // the bubble emptied (unpairing): drawn again, its announcement and the Cancel hold ended
  function resetBubble() {
    if (disposed) return;
    setDecision(null);
    bubble = B.start();
    share(bubble);
    if (before) before = B.start();
    readingId = null;
    html?.removeAttribute?.('data-reading');
    turnSeq = 0; saidTurn = ''; saidLate = new Set();
    if (timer && typeof win.clearTimeout === 'function') win.clearTimeout(timer);
    timer = 0; pendingSay = null;
    endHold(); cancelling = null; keptFor = null;
    if (toggle.getAttribute('aria-expanded') === 'true') { toggle.setAttribute('aria-expanded', 'false'); details.hidden = true; }
    drawTurn();
    drawThread(shownVm.thread);
    sync();
  }
  function openDetails(open, focus = true) {
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    details.hidden = !open;
    nameToggle();
    if (!open && focus && details.contains(doc.activeElement)) toggle.focus();
    sync();
    fit();
  }

  function clearPrivacy() {
    refused = null;
    if (box) box.checked = false;
    field.removeAttribute('aria-invalid');
  }

  function openMore(open) {
    more.setAttribute('aria-expanded', open ? 'true' : 'false');
    panel.hidden = !open;
    call('onMore', open);
  }

  // given: { text, extra } for a text the field does not hold (ask.send, or the refused text sent anyway)
  async function submit(disclose, given = null) {
    if (busy || disposed) return;
    const focusWasIn = form.contains(doc.activeElement);   // read before Send is disabled
    const text = given ? given.text : field.value;
    const trimmed = text.trim();
    if (given && !trimmed) return;
    if (!trimmed) {                                         // Enter or a tap with an empty field: nothing to send
      // each app says its sentence: the console's "Write a question or objective first.", Pocket's "Type a question
      // first." (fix round 1 of ASK-B, C8 and B4: the console's wins)
      render(fromSubmit({ kind: 'empty' }, { app }));
      field.focus();
      return;
    }
    const draft = fromDraft(text, limits, { app });
    if (draft.count && draft.count.over) { field.focus(); return; }    // the count says why
    if (!available || !draft.controls.send.enabled || (shownVm.from !== 'draft' && !shownVm.controls.send.enabled)) return;
    // a check of the page's own that sends nothing (Pocket's privacy check, research-ui.mjs): its outcome is said as it
    // is, without "Sending your question…" first, which would not be true (package ASK-B)
    let early = null;
    try { early = typeof options.check === 'function' ? options.check(trimmed) : null; } catch { early = null; }
    if (early && typeof early === 'object') {
      clearPrivacy();
      lastSaid = '';
      if (early.kind === 'refused') tell('refused');
      render(fromSubmit(early, { app }));
      field.focus();
      return;
    }
    busy = true;
    endRun(null);
    tell('sent');
    setDecision(null);
    before = bubble;
    bubble = B.sent(bubble, trimmed);              // drawn with the "sending" model below
    share(bubble);
    clearPrivacy();                               // a new send closes the refusal; its outcome may open a new one
    keptFor = null; cancelling = null; endHold();     // a new question: the last Cancel's hold is over
    lastSaid = '';                                // each attempt is announced, even with the same words as the last
    render(fromSubmit({ kind: 'sending' }, { app }));
    let outcome;
    try {
      outcome = await options.onSubmit({ ...(given ? given.extra : null), text: trimmed, disclose: disclose === true });
    } catch {
      outcome = { kind: 'thrown' };
    }
    busy = false;
    if (disposed) return;
    // a privacy refusal names the page's own question (ask.send), or, when the person changed the field while it was
    // in flight, offers no "send anyway" at all: the box would send what they removed (fix round 2, M1). Pocket's Spark
    // refusing private details is the same rule: a field changed since is not marked (fix round 1 of ASK-B, C5)
    if (outcome && typeof outcome === 'object' && (app === 'console' ? outcome.kind === 'refused'
      : outcome.kind === 'error' && outcome.code === 'private_data')) {
      if (given && app === 'console') outcome = { ...outcome, question: trimmed };
      else if (!given && field.value !== text) outcome = { ...outcome, edited: true };
    }
    const vm = fromSubmit(outcome, { app, workerMissing: Boolean(outcome && typeof outcome === 'object' && outcome.workerMissing === true) });
    const outKind = outcomeKind(outcome, vm);
    tell(...outKind);
    // the turn takes its task id, or is taken back when nothing was sent
    bubble = outKind[0] === 'accepted' ? B.accepted(bubble, outKind[1]) : vm.accepted ? bubble : B.withdraw(bubble, before);
    before = null;
    if (outcome && outcome.kind === 'talk' && vm.accepted) bubble = B.talked(bubble, { said: vm.quote, turn: outcome.turn, delivery: outcome.delivery, heavy: outcome.situation === 'heavy' });
    share(bubble);
    if (vm.accepted && field.value === text) field.value = '';
    if (vm.override && row) {
      // own: the field's text (it is marked invalid); else the page's own question, which the field does not hold
      refused = { text, kinds: vm.kinds, own: !given, extra: given ? given.extra : null };
      box.checked = false;
    } else if (vm.accepted) {
      clearPrivacy();
    } else if (box) {
      box.checked = false;
    }
    render(vm);
    if (focusWasIn) {
      const now = doc.activeElement;
      if (!now || now === doc.body || form.contains(now)) field.focus();
    }
  }

  // ---- events -------------------------------------------------------------------------------------------------------
  on(sendForm, 'submit', (ev) => { ev.preventDefault(); submit(false); });
  on(field, 'blur', () => endRun('stopped'));
  on(field, 'compositionstart', () => { composing = true; });
  on(field, 'compositionend', () => { composing = false; });
  on(field, 'keydown', (ev) => {
    if (ev.key !== 'Enter' || ev.shiftKey) return;
    if (composing || ev.isComposing || ev.keyCode === 229) return;   // an input method's Enter picks a word
    ev.preventDefault();
    submit(false);
  });
  on(field, 'input', () => {
    if (field.value.trim() === '') endRun('stopped'); else typed();
    shareDraft(field.value);     // for the entity in this page only (shared.mjs); nothing is sent for a draft
    // as console.js clearPrivacy on input: the override and every action of the last outcome go; a task's own actions
    // stay while the thread follows it (LIVING S1: Cancel stays next to the field while the person types)
    clearPrivacy();
    if (!shownVm.thread) { drawActions([]); fitRow(); }        // the focus task's Cancel stays (B2)
    // "write a question first" is no longer true; a page's sentence gives way to the questions that wait, if any (W1)
    if (shownVm.state === 'empty') {
      if (resting && !busy) { shownVm = resting; form.setAttribute('data-state', resting.state); } else shownVm = draftNow();
    }
    lastSaid = '';                                // the next outcome is about this text: say it even if words repeat
    if (app === 'pocket') field.setAttribute('aria-describedby', idOf('count'));
    sync();
  });
  if (box) {
    on(box, 'change', async () => {
      if (!box.checked) return;
      const usable = () => !disposed && !busy && refusalOpen();
      if (!usable()) { box.checked = false; sync(); return; }
      let yes = false;
      try {
        yes = (await options.confirm('send-anyway', { kinds: refused.kinds,
          ...disclosure(refused.kinds, refused.own ? null : refused.text) })) === true;
      } catch {
        yes = false;
      }
      if (disposed) return;
      if (!yes || !usable()) {
        box.checked = false;
        if (!yes) box.focus();
        sync();
        return;
      }
      submit(true, refused.own ? null : { text: refused.text, extra: refused.extra });
    });
  }
  const onActionClick = (ev) => {
    const action = ev.target && typeof ev.target.getAttribute === 'function' ? ev.target.getAttribute('data-action') : null;
    if (!action || !ACTIONS.includes(action)) return;
    if (ev.target.tagName === 'A') ev.preventDefault();      // "Turn on web access" waits for the page that holds the switch
    if (action === 'cancel') {
      const id = ev.target.getAttribute('data-task') || (shownVm.thread && shownVm.thread.id) || null;
      if (id) { cancelling = id; keptFor = null; }
    }
    // the task (and question) an action is about when it is not the line's own (V1 P-b: a candidate, a card's task)
    const of = (k) => ev.target.getAttribute('data-' + k) || null;
    call('onAction', action, shownVm, { task: of('task'), question: of('question'), turn: of('turn') });
  };
  on(actions, 'click', onActionClick);
  on(spare, 'click', onActionClick);                          // the same actions, in Details on a short screen
  if (more) on(more, 'click', () => openMore(more.getAttribute('aria-expanded') !== 'true'));
  // Details: a real disclosure; the focus stays on the button; Escape inside the foot closes them and gives the focus
  // back to the button
  on(toggle, 'click', () => openDetails(toggle.getAttribute('aria-expanded') !== 'true'));
  on(inner, 'scroll', edge);
  on(foot, 'keydown', (ev) => {
    if (ev.key !== 'Escape' || toggle.getAttribute('aria-expanded') !== 'true') return;
    ev.preventDefault();
    openDetails(false, false);
    toggle.focus();
  });
  // the entity's lead task changes (line.mjs writes data-lead): the thread says the stage itself, or leaves it to the
  // entity
  let leads = null;
  if (typeof win.MutationObserver === 'function') {
    leads = new win.MutationObserver(() => { if (!disposed && shownVm.thread) sync(); });
    leads.observe(form, { attributes: true, attributeFilter: ['data-lead'] });
  }
  if (attach) on(attach, 'click', () => call('onAttach'));
  // the real height for the page (scroll-padding: nothing focusable stays under the ask box, WCAG 2.4.11)
  const rootStyle = doc.documentElement && doc.documentElement.style;
  let sized = null;
  if (typeof win.ResizeObserver === 'function' && rootStyle) {
    sized = new win.ResizeObserver(() => {
      if (disposed) return;
      if (!later || doc.documentElement?.dataset?.view !== 'presence')
        rootStyle.setProperty('--ask-h', form.getBoundingClientRect().height + 'px');
      fitSoon();
    });
    sized.observe(form, { box: 'border-box' });   // the dock's edge and padding change with the page (fix round 2, M4)
  }
  if (typeof win.addEventListener === 'function') on(win, 'resize', fit);
  // the on-screen keyboard (§3.6): the visible part's height and top, and whether the keyboard is open, in one frame
  const html = doc.documentElement;
  // an on-screen keyboard only: the visible part shorter than the layout at scale 1 (not a pinch-zoom), on a device
  // with a touch screen (a desktop's zoom is not a keyboard; fix round 1 of ASK-B, C14)
  function keyboardOpen() {
    return Boolean(vv && win.navigator && win.navigator.maxTouchPoints > 0 && doc.activeElement === field && Number.isFinite(win.innerHeight)
      && Math.abs((Number.isFinite(vv.scale) ? vv.scale : 1) - 1) < 0.01 && win.innerHeight - vv.height > 150);
  }
  let viewing = 0;
  function viewport() {
    viewing = 0;
    if (disposed || !vv || !rootStyle) return;
    rootStyle.setProperty('--vvh', vv.height + 'px');
    rootStyle.setProperty('--vv-top', vv.offsetTop + 'px');
    if (html && typeof html.setAttribute === 'function') {
      if (keyboardOpen()) html.setAttribute('data-keyboard', 'open');
      else html.removeAttribute('data-keyboard');
    }
    fit();
  }
  const viewSoon = () => { if (!later) viewport(); else if (!viewing) viewing = later(viewport); };
  if (vv && typeof vv.addEventListener === 'function') {
    on(vv, 'resize', viewSoon);
    on(vv, 'scroll', viewSoon);
    on(field, 'focus', viewSoon);
    on(field, 'blur', viewSoon);
    viewSoon();
  }
  // a control in the state that takes the focus is shown whole (the part scrolls inside itself; fix round 2, M2/M3)
  on(foot, 'focusin', (ev) => {
    if (ev.target && typeof ev.target.scrollIntoView === 'function') ev.target.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });
  // WCAG 2.4.11, after a re-layout (fix round 1 of ASK-B, C3 and B1; both apps): one frame after the dock's height or
  // the page's layout changes, the focused control outside the box, if any part of it is under the dock, the page's
  // header or a bar the page names (options.covers(): Pocket's message bar), is brought whole into view; the page's
  // scroll padding holds the dock, the header and that bar. A region taller than half the screen is left as it is.
  // It never moves the page under a person who put it there (fix round 2, M3): it acts only for a control that shows the
  // keyboard's focus (:focus-visible), only while the page stands where it stood when that control took the focus (a
  // scroll this rule made does not count) or has moved without the person's hand (no wheel, touch, scroll key or pointer
  // since: the browser's scroll anchoring as a row is inserted above, E2), and only where the control is really covered: at a point of the control's
  // box inside the dock's, the header's or the bar's, what lies on top (elementFromPoint) is neither the control, nor a
  // part of it, nor something that holds it (the entity's open panel over the dock, a dialog, a sheet).
  let keeping = 0, held = null;
  const scroller = () => doc.scrollingElement || html;
  const spot = () => [scroller()?.scrollTop, scroller()?.scrollLeft];
  const hold = (e, fresh = false) => { held = { e, at: spot(), fresh, person: false }; };
  const SCROLL_KEY = /^(Arrow(Up|Down|Left|Right)|Page(Up|Down)|Home|End| )$/;   // the keys that scroll a page
  const personMoves = (ev) => { if (held && (ev.type !== 'keydown' || SCROLL_KEY.test(ev.key ?? ''))) held.person = true; };
  if (typeof doc.addEventListener === 'function') {
    for (const type of ['wheel', 'touchstart', 'touchmove', 'pointerdown', 'keydown']) on(doc, type, personMoves);
    on(doc, 'focusin', (ev) => {
      hold(ev.target, true);
      // a browser brings a control reached by Tab into view after its focus event: where the page then stands is kept;
      // until then (fresh) a re-layout in the same frame (the box growing as the page focuses its view) may act
      if (later) later(() => { if (held && held.e === ev.target) hold(ev.target); });
    });
  }
  const keyboardFocus = (e) => { try { return typeof e.matches === 'function' && e.matches(':focus-visible'); } catch { return false; } };
  // whether, at that point, the control or what holds it lies on top (without elementFromPoint, the boxes decide)
  const onTop = (e, x, y) => {
    if (typeof doc.elementFromPoint !== 'function') return false;
    const t = doc.elementFromPoint(x, y);
    return !t || t === e || e.contains(t) || t.contains(e);
  };
  function keepFocusClear() {
    keeping = 0;
    if (disposed) return;
    const e = doc.activeElement;
    if (!e || e === doc.body || e === html || form.contains(e) || typeof e.getBoundingClientRect !== 'function') return;
    if (held && held.e === e && held.fresh) hold(e);
    const at = spot();
    if (!keyboardFocus(e) || !held || held.e !== e) return;
    if (held.at[0] !== at[0] || held.at[1] !== at[1]) { if (held.person) return; hold(e); }
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || r.height > win.innerHeight / 2) return;
    let extra = [];
    try { extra = typeof options.covers === 'function' ? [...options.covers()] : []; } catch { extra = []; }
    const head = typeof doc.querySelector === 'function' ? doc.querySelector('header') : null;   // the shell's, the page's one
    const under = [form, head, ...extra].some((c) => {
      if (!c || typeof c.getBoundingClientRect !== 'function' || c.contains(e) || e.contains(c)) return false;
      const b = c.getBoundingClientRect();
      const top = Math.max(r.top, b.top), bottom = Math.min(r.bottom, b.bottom), left = Math.max(r.left, b.left), right = Math.min(r.right, b.right);
      return b.width > 1 && b.height > 1 && bottom - top > 0.5 && right > left && !onTop(e, (left + right) / 2, (top + bottom) / 2);
    });
    if (under && typeof e.scrollIntoView === 'function') { e.scrollIntoView({ block: 'nearest' }); hold(e); }
  }
  const keepSoon = () => { if (!later) keepFocusClear(); else if (!keeping) keeping = later(keepFocusClear); };
  let laid = null;
  if (typeof win.ResizeObserver === 'function') {
    laid = new win.ResizeObserver(keepSoon);
    laid.observe(form, { box: 'border-box' });
    // the page's content, not the body: the body's end follows --ask-h, which the observer above writes inside its
    // observation (observing it raised "ResizeObserver loop completed with undelivered notifications" on Pocket, C4)
    const content = (typeof doc.querySelector === 'function' && doc.querySelector('main')) || doc.body;
    if (content) laid.observe(content);
    try { for (const c of typeof options.covers === 'function' ? options.covers() : []) if (c) laid.observe(c, { box: 'border-box' }); } catch { /* none */ }
  }
  sync();
  fit();

  return {
    root: form,
    field,
    sendForm,     // the pill's own form (B1)
    slots: { voice, more: moreNode },
    get value() { return field.value; },
    get busy() { return busy; },
    focus() { field.focus(); },
    clear() { field.value = ''; clearPrivacy(); sync(); },
    send(text, extra = {}) { return submit(false, { text: typeof text === 'string' ? text : '', extra }); },
    fit,
    setDraft(text) { field.value = typeof text === 'string' ? text : ''; clearPrivacy(); sync(); },
    // Pocket's questions waiting on the device (fix round 2, W1): their model (fromOutbox) is the line's resting state,
    // shown where the person's typing would leave the line empty, and no offline hint is said over it; null: none waits
    rest(vm) { resting = vm && typeof vm === 'object' && vm.from === 'outbox' && typeof vm.line === 'string' ? vm : null; sync(); },
    // the page's own part of the thread's details (Pocket: who drives this research), or null; shown under the
    // thread's own while a thread is drawn (LIVING S1)
    setDecision,
    get hasDecision() { return !decision.hidden; },
    setDetails(node) {
      pageDetails = node && typeof node === 'object' ? node : null;
      if (shownVm.thread) drawThread(shownVm.thread); else details.replaceChildren();
      sync();
    },
    // whether the details are open, and open or close them (the page's "Who drives this research" link)
    get detailsOpen() { return toggle.getAttribute('aria-expanded') === 'true'; },
    openDetails(open) { if (shownVm.thread) openDetails(open === true); },
    // send: false while the page says Send cannot work (Pocket not paired or research off, the console's server
    // stopped), with reason a key of TEXT[app].why or none; online: false while the device is offline (Pocket's hint)
    setAvailability(state = {}) {
      available = state.send !== false;
      reason = typeof state.reason === 'string' ? state.reason : null;
      online = state.online !== false;
      sync();
    },
    render,
    // the conversation bubble (bubble.mjs): the person's words, a spoken sentence, a finished answer
    heard(event) { bubbleChanged(B.heard(bubble, event)); },
    // Day 1 package 6 (item 5): the checked part of a conversation reply still being written, in its turn while Send waits
    saying(text) { if (busy && typeof text === 'string' && text.trim()) bubbleChanged(B.talked(bubble, { said: text, turn: null })); },
    spoken(event) { bubbleChanged(B.spoken(bubble, event)); },
    answer(event) { bubbleChanged(B.answer(bubble, event)); },
    bind(event) { bubbleChanged(B.bind(bubble, event)); },
    forget(talk) { drop((b) => B.forgot(b, talk)); },
    forgetAll() {
      drop(B.forgotAll);
      if ([shownVm.primary, shownVm.secondary].some((a) => a && a.action === 'forget-talk')) render(fromSubmit({ kind: 'forgotten', all: true }, { app }));
    },
    // the report the page shows now (its task id), or null: see the head of bubble.mjs
    reading(taskId) {
      const id = typeof taskId === 'string' && taskId ? taskId : null;
      if (disposed || id === readingId) return;
      readingId = id;
      if (id) html?.setAttribute?.('data-reading', id);
      else html?.removeAttribute?.('data-reading');
      if (toggle.getAttribute('aria-expanded') === 'true') { toggle.setAttribute('aria-expanded', 'false'); details.hidden = true; nameToggle(); }
      drawTurn();
      drawThread(shownVm.thread);
      sync();
      fit();
    },
    resetBubble,
    // the active project beside the line (V1 K3): `text` its words (ask-state projectLine), `active` whether a project
    // is active (then it shows even while the line is empty)
    setContext(text, active = false) {
      const next = typeof text === 'string' ? text : '';
      if (next === contextText && (active === true) === contextActive) return;   // unchanged: nothing is redrawn
      contextText = next; contextActive = active === true; sync();
    },
    // what the line shows now (the adapters draw a task's poll only over its own thread or an empty line: M1)
    shown: () => shownVm,
    // a task's change said without drawing it (a message stays on the line: M1), as render() says it (M3)
    tell(vm) { if (!disposed && vm && typeof vm === 'object' && !entitySays(vm) && !finishedHere(vm)) announce(typeof vm.say === 'string' ? vm.say : vm.line); },
    // the actions drawn again (the focus task's Cancel came or went while a message stays: B2)
    redraw() { if (!disposed) { drawActions(offeredNow); sync(); fitRow(); } },
    dispose() {
      if (disposed) return;
      disposed = true;
      if (timer) win.clearTimeout(timer);
      endHold();
      endRun('stopped');   // a run of typing ends with the ask box
      timer = 0;
      if (fitting && typeof win.cancelAnimationFrame === 'function') win.cancelAnimationFrame(fitting);
      if (viewing && typeof win.cancelAnimationFrame === 'function') win.cancelAnimationFrame(viewing);
      if (keeping && typeof win.cancelAnimationFrame === 'function') win.cancelAnimationFrame(keeping);
      fitting = viewing = keeping = 0;
      pendingSay = null;
      if (sized) sized.disconnect();
      if (laid) laid.disconnect();
      if (leads) leads.disconnect();
      if (rootStyle) rootStyle.removeProperty('--ask-h');
      if (vv && rootStyle) { rootStyle.removeProperty('--vvh'); rootStyle.removeProperty('--vv-top'); }
      if (vv && html && typeof html.removeAttribute === 'function') html.removeAttribute('data-keyboard');
      for (const [node, type, fn] of listeners) node.removeEventListener(type, fn);
      listeners.length = 0;
      form.remove();
    },
  };
}
