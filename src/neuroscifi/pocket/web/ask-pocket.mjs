// Pocket's adapter for the shared ask box (docs/ui/PRESENCE_ARCHITECTURE.md §7.3; package ASK-B). One ask box, mounted
// once by research-ui.mjs in Pocket's #researchask holder (display: contents), shown on Presence and on Research (`ask:
// true` in destinations.mjs): the same element on both pages, so a draft is carried between them in memory only. The
// owner's words of 2026-12-04 removed the "kind of research" selector: a question is sent as {objective} alone and the
// Spark chooses (pocket/server.py research_submit assesses a missing mode, as before for "Let your Spark choose"). The
// microphone in the ask box is voice-talk.mjs's control, the one speech control (owner decision ASK-ANSWERS: Dictate
// folds into the microphone icon, the box laid out as the console's, with no More): where the paired Spark offers voice
// it switches to and from voice mode; where it does not but the phone dictates on the device, it dictates into the
// field; where neither, it is not shown.
//
// The mappings below are stateless: from what research-ui.mjs's call() threw to ask-state.mjs's outcomes, and from a
// sentence of the page to the ask box's one state line. Nothing is guessed: no state the Spark did not report.
// mountPocketAsk wires them, given research-ui.mjs's own calls (ctx); it also places the dock on a Workspace page and
// says where the box may rise to (ask.mjs top()), from Pocket's own layout.
import { mountAsk } from './presence/ask.mjs';
import { fromContinuity, fromOutbox, fromSubmit, fromTask, projectLine } from './presence/ask-state.mjs';
import { drawWhatChanged } from './presence/answer-frame.mjs';
import { factsFromPocket } from './presence/answer-model.mjs';
import { mountTalk } from './voice/voice-talk.mjs';

export const TERMINAL = Object.freeze(['completed', 'partial', 'failed', 'cancelled']);
// how long the sentence said at Send shows before the line of the questions that wait comes back (W1): the message
// bar's time for a confirmation (mobile.js statusText)
export const REST_MS = 6000;
// Whether a finished task's report goes to the conversation bubble (bubble.mjs ask.answer): a completed task, or a
// partial one not stopped by a Cancel, with its report. A failed or cancelled task has no answer: the line says it.
export function answerable(task) {
  if (!task || typeof task !== 'object' || typeof task.id !== 'string' || !task.report || typeof task.report !== 'object') return false;
  return task.status === 'completed' || (task.status === 'partial' && task.cancel_requested !== true);
}
// The question this phone asked that still runs, when the page opens or is reloaded (research_list rows, newest
// first): the line and the bubble follow it again. A task another surface drives (followed: true) is not this phone's.
export function runningAsked(rows) {
  const mine = (Array.isArray(rows) ? rows : []).filter((r) => r && typeof r === 'object' && typeof r.id === 'string'
    && r.followed !== true && typeof r.status === 'string' && !TERMINAL.includes(r.status));
  return mine.sort((a, b) => String(b.created ?? b.created_at ?? '').localeCompare(String(a.created ?? a.created_at ?? '')))[0] ?? null;
}
// the ids Pocket's research form had (index.html at ASK-A): every test, the shell, the outbox and the scripts that used
// them keep working; #researchmode is gone with the selector, #researchsubmithint with Submit's hint (ASK-A D5) and
// #dictate with its button (its work is the microphone icon's, ASK-ANSWERS)
export const IDS = Object.freeze({ form: 'researchform', field: 'objective', send: 'researchsubmit', count: 'objectivecount',
  status: 'researchmsg', say: 'researchsay', voice: 'askvoice' });

// The body of research_submit, before the outbox gives it its key: the question alone (research-ui.mjs body() without
// #researchmode)
export function requestBody(text, route = null) {
  const body = { objective: typeof text === 'string' ? text.trim() : '' };
  if (route === 'research') body.route = route;     // "Look it up" (RELATIONAL): research, not conversation
  return body;
}

// A failure the outbox keeps the question for (research-ui.mjs, the submit handler at ASK-A): out of reach (status 0,
// except a missing pairing or pinned key, which are this device's own state), or a reply Pocket cannot confirm
export function keeps(error) {
  const status = error && typeof error === 'object' ? error.status : undefined;
  const code = error && typeof error === 'object' ? error.code : undefined;
  return (status === 0 && code !== 'not_paired' && code !== 'no_pin') || code === 'unverified';
}

// Any other failure: the Spark's status and error code, which ask-state.mjs words as research-ui.mjs fail() does; a
// throw that is not call()'s says nothing it does not know
export function outcomeOfError(error) {
  const status = error && typeof error === 'object' ? error.status : undefined;
  if (!Number.isInteger(status) || status < 0 || status > 599) return { kind: 'thrown' };
  const said = typeof error.said === 'string' && error.said.trim() ? { said: error.said } : {};    // no_answer's own words
  return { kind: 'error', status, code: typeof error.code === 'string' ? error.code : null, ...said };
}

// A sentence of the page (research-ui.mjs say(): "Evidence review loaded.", "Saved in your encrypted vault for 24
// hours.", ...) on the ask box's one state line, as today's #researchmsg said it: the empty model of ask-state.mjs with
// that line, from 'page' (no actions; the person's next input replaces it). An empty sentence clears the line. While
// the line is the thread of the page's focus task (LIVING S1), the sentence is said on the thread instead: the task's
// step, marks, details and actions stay (Cancel stays next to the field), the sentence in place of the thread's own.
export function pageModel(text, task = null) {
  const line = typeof text === 'string' ? text : '';
  const th = task && typeof task === 'object' && task.thread && typeof task.thread === 'object' ? task.thread : null;
  if (!th || !line) return Object.freeze({ ...fromOutbox([], true), from: 'page', line });
  return Object.freeze({ ...task, from: 'page', line, say: line,
    thread: Object.freeze({ ...th, note: line, quiet: line, named: line }) });
}

// ctx (research-ui.mjs): submit(body) -> Promise<outcome> (the existing submit handler, outbox included), check(body) ->
// outcome | null (its own checks before anything is sent), act(action, about) (open, cancel, continue for the task the
// line is about; send-now, edit, remove for the outbox), openVoice(), dictate() (start dictating into the field, or stop
// it, or cancel its start), cancelDictation() (cancel a start in flight)
export function mountPocketAsk(root, ctx) {
  const doc = root.ownerDocument;
  const win = doc.defaultView ?? globalThis;
  const $ = (id) => doc.getElementById(id);
  let following = null;   // the task the ask box started (or continued), until it finishes
  // the task the line is about (its "Open", "Cancel research", "Continue research"): the page's focus task (LIVING S1,
  // V2-3), the one this page last sent or opened, in page memory only; it stays when it ends, until a new question is
  // sent or another task is opened
  let about = null;
  let followed = '';      // the line last shown for it: the 3-second poll draws only a change
  let tracked = false;    // a task the person just sent or continued, not drawn by a poll yet
  let held = null;        // while a Send is in flight: the focus task before it, whose Cancel stays (B2)
  let shownTask = null;   // its last model drawn (the thread a page sentence is said on)
  let lastRow = null, lastMissing = false;   // its last row, drawn again when an offered hand-off comes or goes
  let offer = null;       // an offered hand-off of the focus task to this device: { id, owner } (research_session)
  let waited = '';        // what the outbox showed last
  let outboxShown = false;   // the line is the outbox's (no sentence of the page, no task's stage since)
  // While a question waits on this device its line is the box's resting line (fix round 2, W1): the sentence said at
  // Send shows first and gives way to it after REST_MS; a sentence of the page that clears the line, the general "Spark
  // unreachable" (research-ui.mjs fail()) and the person's typing (ask.rest()) give way to it too; it goes only once no
  // question waits (sent or removed).
  let resting = null, restTimer = 0;
  // what the microphone icon does (speech() below); starting: research-ui.mjs checks the device before it listens (C2)
  let voice = false, canDictate = false, listening = false, starting = false;
  const holder = doc.createElement('span');
  // the person's words as they are heard and the reply as it is spoken go to the conversation bubble (bubble.mjs)
  const talk = mountTalk(holder, { app: 'pocket', onOpenVoice: () => ctx.openVoice?.(), onDictate: () => ctx.dictate?.(),
    onHeard: (detail) => ask.heard(detail), onSpoken: (detail) => { ask.spoken(detail); spokenAbout(detail); } });
  // A spoken reply about a research task (voice-client.mjs "spoken" task): its report, once finished, goes to the
  // bubble as a typed question's does; read at the first sentence of each reply about it (ctx.get: research_get)
  function spokenAbout(detail) {
    const id = detail && typeof detail.task === 'string' && detail.task ? detail.task : null;
    if (!id || detail.n !== 0 || answered.has(id) || typeof ctx.get !== 'function') return;
    asked.add(id);
    Promise.resolve().then(() => ctx.get(id)).then(answer, () => {});
  }
  // the tasks this phone sent or continued (or took up again after a reload), and those whose answer the bubble
  // already has: a finished one's report goes to the bubble once, in page memory only
  const asked = new Set(), answered = new Set(), reads = new Map(), READS_MAX = 3;
  function answer(task) {
    if (!answerable(task) || !asked.has(task.id) || answered.has(task.id)) return;
    answered.add(task.id);
    ask.answer({ taskId: task.id, facts: factsFromPocket(task) });
  }

  function track(id, workerMissing = false) {
    about = following = id;
    asked.add(id);
    tracked = true;          // the person sent or continued it: its first row is drawn whatever the line shows
    // what ask.mjs draws for the outcome (fromSubmit): the thread a page sentence is said on until the first row
    shownTask = fromSubmit({ kind: 'task', task: { id } }, { app: 'pocket', workerMissing });
    lastRow = null;
    // the outcome's "Queued on your Spark. ..." says more than the poll's first "Queued · ...": that one is not drawn
    followed = fromTask({ id, status: 'queued' }, { app: 'pocket', workerMissing }).line;
  }

  function rest() {
    win.clearTimeout(restTimer);
    restTimer = 0;
    if (resting) { outboxShown = true; ask.render(resting); }
  }
  // The page's focus task's Cancel while it can be cancelled, named with its question: ask.mjs draws it beside whatever
  // the line shows (a question waiting on the device, an empty Send, a check that sent nothing, an error), last
  // (LIVING S1 fix round, B2: Cancel is always there)
  function keep() {
    if (!about && held && held.about && held.lastRow) {
      const vm = modelOf(held.lastRow, lastMissing);
      const c = [vm.primary, vm.secondary].find((a) => a && a.action === 'cancel');
      const q = vm.thread ? vm.thread.question : '';
      return c ? Object.freeze({ ...c, name: q ? `${c.label} · “${q}”` : c.label }) : null;
    }
    if (!about) return null;
    const task = lastRow && lastRow.id === about ? modelOf(lastRow, lastMissing)
      : shownTask && shownTask.thread && shownTask.thread.id === about ? shownTask : null;
    const cancel = task ? [task.primary, task.secondary].find((a) => a && a.action === 'cancel') : null;
    if (!cancel) return null;
    const question = task.thread ? task.thread.question : '';
    return Object.freeze({ ...cancel, name: question ? `${cancel.label} · “${question}”` : cancel.label });
  }

  // the look-up question put in the ask box (SEC-02): the next Send of that question sends it as research (SEC-01)
  let lookDraft = null;
  function draftLookUp(question, leftOut) {
    ask.setDraft(question);
    lookDraft = question;
    return fromSubmit({ kind: 'look_up', left_out: leftOut }, { app: 'pocket' });
  }
  async function send({ text, route = null }) {
    if (lookDraft !== null && route == null && text === lookDraft) route = 'research';    // only the drafted question
    lookDraft = null;
    // from the moment a new question is sent the line is about it: the earlier task is no longer followed (B1); if the
    // question does not become a task (kept on the device, refused, failed) the earlier one is the focus task again,
    // still not followed, so its Cancel stays beside the message (keep(); LIVING S1 fix round, B2)
    const before = { about, lastRow: lastRow ?? (about ? { id: about, status: 'queued' } : null) };
    held = before;
    context(undefined);   // "No project" was said beside a continuation only
    following = about = shownTask = lastRow = null;
    tracked = false;
    outboxShown = false;
    win.clearTimeout(restTimer);
    talk.setDisabled(true);
    let became = false;
    try {
      const outcome = await ctx.submit(requestBody(text, route));
      if (outcome && outcome.kind === 'task' && typeof outcome.task?.id === 'string') { became = true; track(outcome.task.id, outcome.workerMissing === true); }
      // kept on the device: the outcome's sentence first, then the line of what waits (W1)
      if (outcome && outcome.kind === 'offline' && outcome.kept === true) restTimer = win.setTimeout(rest, REST_MS);
      if (outcome && outcome.kind === 'look_up' && typeof outcome.question === 'string' && outcome.question) draftLookUp(outcome.question, []);
      return outcome;
    } finally {
      if (!became && about === null) ({ about, lastRow } = before);
      held = null;
      talk.setDisabled(false);
    }
  }

  const ask = mountAsk(root, {
    app: 'pocket',
    ids: IDS,
    slots: { voice: talk.node },   // no More: Pocket's Dictate is the microphone icon's (ASK-ANSWERS)
    onSubmit: send,
    // Pocket's own checks (too long, private details): said without "Sending…", nothing sent
    check: typeof ctx.check === 'function' ? (text) => ctx.check(requestBody(text)) : undefined,
    onAction: (action, vm, on) => {
      // a conversation reply's (RELATIONAL): the same words (or the offered question) as research; the exchange forgotten
      // SEC-02: the offered question is put in the ask box to check and change, with what was left out; Send sends it
      if (action === 'look-up') {
        if (on && on.question) ask.render(draftLookUp(on.question, vm?.primary?.action === 'look-up' ? vm.primary.leftOut ?? [] : []));
        return;
      }
      if (action === 'forget-talk') { if (on && on.turn) ctx.forgetTalk?.(on.turn).then((done) => { if (done) { ask.forget(on.turn); ask.render(fromSubmit({ kind: 'forgotten' }, { app: 'pocket' })); } }); return; }
      // a continuation, a candidate, a stopped task's Continue: about the task the action names (V1 P-b, P-d)
      if (on && on.task && vm && vm.from === 'continuity') { ctx.act?.(action, on.task); return; }
      ctx.act?.(action, vm && vm.from === 'outbox' && action !== 'cancel' ? null : about ?? (action === 'cancel' ? held?.about ?? null : null));
    },
    keep,
    // the bubble's "Full report", a disclosure's link and an earlier turn's Open: the card of that report on Research
    openReport: (taskId) => { ctx.openReport?.(taskId); },
    // the message bar ("Paired.") lies over the page above the dock: a focused control is kept clear of it too (B1)
    covers: () => [$('messagebar')],
    top,
  });
  // The one speech control: voice mode where the paired Spark offers voice (it wins where the phone dictates too; the
  // Voice page then has its own typed and spoken paths), else dictation into the field where the phone dictates on the
  // device, else no icon. A dictation that is listening stays shown, and stoppable, until it ends.
  function speech() {
    ask.slots.voice.hidden = !(voice || canDictate || listening || starting);
    talk.setDictation({ on: (!voice && canDictate) || listening || starting, live: listening, starting });
  }
  speech();   // no icon until the paired Spark offers voice (setVoice) or the phone can dictate (setDictate)

  // Where the box may rise to (ask.mjs top()), as the console's askTop: the field's growth stops 8 px under the entity
  // (its figure and word) where it stands over the box (the hero on Presence, the band of a phone held upright), else
  // under the header; the state may take the room up to 8 px under the header. With the on-screen keyboard open the
  // field may grow up to under the header: the pill stands on the keyboard, over the entity, while the person types.
  // The same body as console.js askTop(), but for the keyboard's line (tests/js/ask_pocket_check.mjs, C9).
  function top() {
    const head = doc.querySelector('body > header')?.getBoundingClientRect().bottom ?? 0;
    if (doc.documentElement.getAttribute('data-keyboard') === 'open') return { field: head + 8, state: head + 8 };
    const host = doc.documentElement.dataset.view === 'presence' ? $('stageHero') : $('stageAdjacent');
    const form = $(IDS.form)?.getBoundingClientRect();   // also at mount, before mountAsk returns
    const parts = [...(host?.querySelectorAll('.pc-toggle, .pc-word') ?? [])].map((e) => e.getBoundingClientRect())
      .filter((r) => r.height > 0 && (!form || (r.left < form.right && r.right > form.left)));
    return { field: Math.max(head, ...parts.map((r) => r.bottom)) + 8, state: head + 8 };
  }

  // The dock on a Workspace page (Research), as the console's placeDock: fixed at the bottom of the screen, the pill
  // the width of the work column (#main), the dock past it to the screen's edges, or to the entity's column where it
  // stands beside the work (ask.css reads the insets and the padding). The same body as console.js placeDock() (C9).
  function placeDock() {
    const main = $('main')?.getBoundingClientRect();
    if (!main || !main.width) return;
    const root = doc.documentElement;
    const wide = root.clientWidth;
    const rtl = win.getComputedStyle(root).direction === 'rtl';
    const host = $('stageAdjacent')?.getBoundingClientRect();
    const beside = host && host.width > 0 && (rtl ? host.left >= main.right - 0.5 : host.right <= main.left + 0.5);
    const start = Math.max(0, rtl ? wide - main.right : main.left), end = Math.max(0, rtl ? main.left : wide - main.right);
    const from = beside ? Math.max(0, Math.min(start, rtl ? wide - host.left : host.right)) : 0;
    root.style.setProperty('--ask-dock-start', `${from}px`);
    root.style.setProperty('--ask-dock-end', '0px');
    root.style.setProperty('--ask-dock-pad-start', `${start - from}px`);
    root.style.setProperty('--ask-dock-pad-end', `${end}px`);
  }
  // the dock's place on a Workspace page follows the work column (its size, and the window for its place), wired as the
  // console wires it, with its first call at mount (fix round 2, L3; tests/js/ask_pocket_check.mjs compares the two)
  if (typeof win.ResizeObserver === 'function') new win.ResizeObserver(placeDock).observe($('main'));
  win.addEventListener('resize', placeDock);
  placeDock();
  if (typeof win.ResizeObserver === 'function') {
    // the page's end stays clear above the dock whenever the dock grows (the console's fix round 3, N2): a page
    // scrolled to its end follows the taller dock (ask.mjs has written --ask-h by then: its observer was made first)
    let dockH = ask.root.getBoundingClientRect().height;
    new win.ResizeObserver(() => {
      const now = ask.root.getBoundingClientRect().height, grew = now - dockH;
      const page = doc.scrollingElement;
      if (dockH > 0 && grew > 0 && doc.documentElement.dataset.mode === 'workspace'
        && page.scrollTop + win.innerHeight >= page.scrollHeight - grew - 1) page.scrollTop = page.scrollHeight;
      dockH = now;
    }).observe(ask.root, { box: 'border-box' });
  }

  // the focus task's model, with an offered hand-off when there is one
  const modelOf = (task, workerMissing) => fromTask(task, { app: 'pocket', workerMissing,
    ...(offer && offer.id === task.id ? { handoff: { owner: offer.owner } } : {}) });
  function draw(vm) { shownTask = vm; outboxShown = false; ask.render(vm); }
  // the pairing revoked or erased (research-ui.mjs): no focus task of the old pairing; the line gives way to the
  // questions that wait, or clears. Not a control: an ended task's line stays until a new question or another task
  // (no Dismiss: LIVING S1 fix round, M4)
  function clear() {
    about = following = shownTask = lastRow = offer = null;
    followed = '';
    // the old pairing's questions, replies and their buttons leave the bubble with it (unpaired, or revoked)
    asked.clear(); answered.clear(); reads.clear();
    ask.resetBubble();
    ctx.cleared?.();
    if (resting) rest(); else ask.render(pageModel(''));
  }
  // a poll's task row (research_get), of the focus task only (no other task becomes the focus by a poll: M1). Its line
  // is drawn when it changes, over the task's own thread (a sentence of the page said on it included, as before) or an
  // empty line; over a message (the outcome of the person's Send that is not this task, a question waiting on the
  // device) only its change is said and its Cancel follows the row (B2); the card says its status meanwhile
  // (saying()). No longer followed once finished (its thread stays until a new question or another task)
  function follow(task, workerMissing = false) {
    if (!task || typeof task !== 'object' || typeof task.id !== 'string') return;
    // another task this phone asked (one registered on load while the continuation shows): its answer only, as a late one
    if (task.id !== about) { answer(task); return; }
    // finished: not followed again (a later row of it that is not an ending is an older one)
    if (lastRow && lastRow.id === about && TERMINAL.includes(lastRow.status) && !TERMINAL.includes(task.status)) return;
    const had = Boolean(keep());
    lastRow = task; lastMissing = workerMissing === true;
    const vm = modelOf(task, lastMissing);
    const shown = ask.shown();
    const mine = Boolean(shown.thread && shown.thread.id === about);
    if (mine) tracked = false;
    if (mine || tracked || (!shown.thread && !shown.line)) {
      if (vm.line !== followed || !mine) { followed = vm.line; draw(vm); }
      tracked = false;
    } else {
      if (vm.line !== followed) { followed = vm.line; ask.tell(vm); }
      if (had !== Boolean(keep())) ask.redraw();
    }
    if (TERMINAL.includes(task.status) && following === task.id) following = null;
    answer(task);
  }

  // ---- continuity (V1 P-b, P-d) -----------------------------------------------------------------------------------
  // the active project beside the line (plain text: spec 5.3): "Project: name" while one is active, on every line;
  // "No project" beside a continuation and a card only (`said`), so that no other state of the line gains a row
  let project = null;
  function context(next, said = false) {
    if (next !== undefined) project = typeof next === 'string' && next !== '' ? next : null;
    ask.setContext(project || said ? projectLine(project) : '', project !== null);
  }
  const projectOf = (a) => (Object.hasOwn(a, 'active_project') ? a.active_project : Object.hasOwn(a, 'project') ? a.project : undefined);
  // an answer of the resolver (research_resume, or research_submit's for a typed "pick up"): its card, or with
  // `offer` the one continuation on load, drawn only over an empty line
  function continuity(answer, offerOnly = false) {
    if (!answer || typeof answer !== 'object') return;
    if (offerOnly) {
      const now = ask.shown();
      const vm = fromContinuity(answer, { app: 'pocket', offer: true });
      const offered = !(about || now.thread || now.line || resting || !vm.line);
      context(projectOf(answer), offered);
      if (offered) ask.render(vm);   // else nothing to offer, or the line says something else
      return offered;
    }
    context(projectOf(answer), true);
    about = following = null;
    ask.setDetails(answer.kind === 'what_changed' ? drawWhatChanged(answer.what_changed) : null);
    ask.render(fromContinuity(answer, { app: 'pocket' }));
    if (answer.card) win.setTimeout(() => ask.openDetails(true));
  }

  return {
    ask,
    talk,
    context,
    continuity,
    // whether the line is free for the one continuation: no focus task, nothing said, no question waiting (V1 P-b)
    idle() { const now = ask.shown(); return !(about || now.thread || now.line || resting); },
    following: () => following,
    // the questions this phone asked whose finished answer the bubble has not got (research_list rows): one registered
    // on load, or one beyond the three a poll reads, may end before any poll reads it. Each is read a few times at most
    unanswered(rows) {
      return (Array.isArray(rows) ? rows : []).filter((r) => r && ['completed', 'partial'].includes(r.status)
        && r.cancel_requested !== true && asked.has(r.id) && !answered.has(r.id) && (reads.get(r.id) ?? 0) < READS_MAX)
        .map((r) => { reads.set(r.id, (reads.get(r.id) ?? 0) + 1); return r.id; });
    },
    // the page's focus task (LIVING S1): the one this page last sent or opened, or null
    focused: () => about,
    // whether the line says this task's state now (its thread, not a message nor a sentence of the page): the card
    // leaves its status word to the line only then (LIVING S1 fix round, G7 on Pocket)
    saying(id) { const s = ask.shown(); return Boolean(id && s.thread && s.thread.id === id && s.from !== 'page'); },
    track,
    follow,
    // a page opened or reloaded while a question this phone asked still runs (research_list rows): registered, so that
    // its answer reaches the bubble once it finishes (a poll's row: follow); its line is not drawn
    register(rows) {
      const running = runningAsked(rows);
      if (running && !answered.has(running.id)) asked.add(running.id);
      return running ? running.id : null;
    },
    // ... and when there is no continuation to say, the line follows it again: it is the focus task; only while the
    // line is free
    adopt(rows) {
      const running = runningAsked(rows);
      const now = ask.shown();
      if (!running || about || now.thread || now.line || resting || ask.busy) return null;
      track(running.id);
      draw(modelOf(running));
      return running.id;
    },
    // dictation on the device: its words while they are heard, provisional, in the bubble (never announced); the
    // field takes the final words for the person to review and send
    hearing(utterance, text) { if (typeof text === 'string' && text.trim()) ask.heard({ utterance, text, final: false }); },
    // the person opened a task (research-ui.mjs openTask): it becomes the page's focus task, followed while it runs;
    // the task already in focus is followed as a poll's row
    open(task, workerMissing = false) {
      if (!task || typeof task !== 'object' || typeof task.id !== 'string') return;
      // the person opened it: the focus task, followed while it runs, its thread drawn (over any message); the focus
      // task whose thread is already on the line (opened after its own Send) is followed as a poll's row, so the Send's
      // fuller sentence stays until the stage changes
      const shown = ask.shown();
      if (task.id === about && shown.thread && shown.thread.id === about) {
        following = TERMINAL.includes(task.status) ? null : task.id;
        follow(task, workerMissing);
        return;
      }
      about = task.id;
      following = TERMINAL.includes(task.status) ? null : task.id;
      offer = offer && offer.id === task.id ? offer : null;
      lastRow = task; lastMissing = workerMissing === true;
      const vm = modelOf(task, lastMissing);
      followed = vm.line;
      draw(vm);
    },
    // research_session for the focus task: an offer of it to this device ({ owner }) or none (null); the thread
    // shows the offer and "Accept hand-off" (owner decision LIVING-ANSWERS 4)
    handoff(id, view) {
      const next = id === about && view && typeof view === 'object' ? { id, owner: typeof view.owner === 'string' ? view.owner : null } : null;
      if (JSON.stringify(next) === JSON.stringify(offer)) return;
      offer = next;
      const shown = ask.shown();
      if (lastRow && lastRow.id === about && shown.thread && shown.thread.id === about && shown.from !== 'page') draw(modelOf(lastRow, lastMissing));
    },
    clear,
    // the questions waiting for this Spark (outbox.mjs rows): drawn when what they say changes; once none waits, a line
    // that is still the outbox's ("Sending…", "Waiting to send · …") is cleared, and any other line is left as it is
    // (research-ui.mjs says "Sent a waiting question to your Spark." before it draws the emptied outbox)
    outbox(entries, online, options = {}) {
      const rows = (Array.isArray(entries) ? entries : []).filter((r) => r?.outbox && ['waiting', 'refused'].includes(r.outbox.state));
      resting = rows.length ? fromOutbox(rows, online, options) : null;
      ask.rest(resting);
      if (!resting) { win.clearTimeout(restTimer); restTimer = 0; }
      const now = JSON.stringify([rows.map((r) => [r.id, r.outbox.state, r.outbox.note]), options.draining === true,
        options.heldBy ?? null, online !== false]);
      if (now === waited) return;
      waited = now;
      if (resting) { outboxShown = true; ask.render(resting); } else if (outboxShown) {
        outboxShown = false;
        ask.render(pageModel(''));
      }
    },
    // a sentence of the page; an empty one clears the line, or gives it back to the questions that wait (W1)
    say(text) {
      win.clearTimeout(restTimer);
      restTimer = 0;
      outboxShown = false;
      // the focus task as its latest row says (its Cancel gone once it ended), else its last model
      const task = about && lastRow && lastRow.id === about ? modelOf(lastRow, lastMissing)
        : about && shownTask && shownTask.thread && shownTask.thread.id === about ? shownTask : null;
      if (!text && resting) rest();
      else if (task && !text) ask.render(task);
      else ask.render(pageModel(text, task));
    },
    // whether a question waits on this device for this Spark (its line is the resting one; W1)
    waiting: () => resting !== null,
    // the refresh after a Send found no research worker running: the outcome's line says so, as research-ui.mjs said it
    // after its refresh, while the line is still about that task and the poll has not moved on from Queued
    workerMissing(id) {
      if (id !== following || followed !== fromTask({ id, status: 'queued' }, { app: 'pocket' }).line) return;
      track(id, true);
      draw(fromSubmit({ kind: 'task', task: { id } }, { app: 'pocket', workerMissing: true }));
    },
    // voice mode while the paired Spark offers voice (destinations.mjs `needs: 'voice'`)
    setVoice(on) { voice = on === true; speech(); },
    // dictation where this phone dictates on the device (research-ui.mjs speechGate)
    setDictate(on) { canDictate = on === true; speech(); },
    // research-ui.mjs listens (true), is starting ('starting') or has stopped (false): the icon's live or starting state
    dictating(on) { listening = on === true; starting = on === 'starting'; speech(); },
    // a change of page: the dock's place, and the room in the next frame (the entity has moved); a start of dictation
    // in flight is cancelled (C2: leaving the page cancels it)
    // the report the person reads: Pocket's card on Research, else none (ask.reading: the bubble gives it room)
    reading() { ask.reading(doc.documentElement?.dataset?.view === 'research' ? ctx.reading?.() ?? null : null); },
    layout() {
      this.reading();
      if (starting) ctx.cancelDictation?.();
      placeDock();
      if (typeof win.requestAnimationFrame === 'function') win.requestAnimationFrame(() => ask.fit()); else ask.fit();
    },
  };
}
