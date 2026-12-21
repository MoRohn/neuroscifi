// The owner console's adapter for the shared ask box (docs/ui/PRESENCE_ARCHITECTURE.md §7.3; package ASK-A). One ask
// box, mounted once in the shell-level #askBar, shown on Presence and on Research (`ask: true` in destinations.mjs):
// the same element on both pages, so a draft is carried between them in memory only. The owner's words of 2026-12-04
// removed the "kind of research" selector: every question is sent as the automatic choice ("auto", what "Choose for
// me" sent; console/server.py treats it as none and the research service chooses). The microphone in the ask box is
// voice-talk.mjs's control, the switch to and from voice mode.
//
// The mappings below are stateless: from what the console's server answered (a task row, an outcome object, an
// ApiError) to ask-state.mjs's outcomes, and from the page's real state to whether the research poll runs. Nothing is
// guessed: no state the server did not report. mountConsoleAsk wires them, given console.js's own helpers (ctx).
import { mountAsk } from './presence/ask.mjs';
import { TEXT, discardConfirm, fromContinuity, fromSubmit, fromTask, lookLeftLine, projectLine } from './presence/ask-state.mjs';
import { drawWhatChanged } from './presence/answer-frame.mjs';
import { factsFromConsole } from './presence/answer-model.mjs';
import { mountTalk } from './voice/voice-talk.mjs';

export const AUTO = 'auto';
export const TERMINAL = Object.freeze(['completed', 'partial', 'failed', 'cancelled']);
// the ids the console's research form had: every test, the shell and the scripts that used them keep working
export const IDS = Object.freeze({ form: 'askForm', field: 'askObjective', send: 'askBtn', count: 'askCount',
  status: 'askStatus', disclose: 'askDisclose', discloseRow: 'askDiscloseRow' });
const AUTHORIZATION = 'owner-approved-disclosure';
const fill = (template, values) => template.replace(/\{(\w+)\}/g, (m, k) => (Object.hasOwn(values, k) ? String(values[k]) : m));

// The body of POST /api/web/tasks: always the automatic choice; the disclosure only after the owner's confirmation;
// `previous`, this page session's last question (kept in memory only), so a follow-up is read about it; `route`
// 'research' for "Research this on the web now".
export function requestBody({ text, disclose = false, previous = null, route = null, saying = null } = {}) {
  const body = { objective: text, mode: AUTO };
  if (disclose === true) body.authorization = AUTHORIZATION;
  if (typeof previous === 'string' && previous) body.previous = previous;
  if (route === 'research') body.route = route;
  if (typeof saying === 'string' && SAYING_ID.test(saying)) body.saying = saying;
  return body;
}

// Day 1 package 6 (item 5): a conversation reply is shown sentence by sentence while it is written: the message carries
// an id, and GET /api/talk/saying?id= gives the part of the reply every check has passed (console/server.py)
const SAYING_ID = /^[A-Za-z0-9_-]{8,64}$/;
export const SAYING_MS = 250, SAYING_POLLS = 240;     // a reply has at most 45 s (dialogue/turn.py), and a fresh draw
export function sayingId(random = Math.random, now = Date.now) {
  return `s${now().toString(36)}${Math.floor(random() * 2 ** 32).toString(36)}`;
}

// What POST /api/web/tasks answered (console/server.py _web_submit): a task row, or an outcome without research.
export function outcomeOf(t) {
  if (t === null || typeof t !== 'object') return { kind: 'thrown' };
  if (t.kind === 'refused') return { kind: 'refused', kinds: Array.isArray(t.kinds) ? t.kinds : [] };
  if (t.kind === 'clarify') return { kind: 'clarify', clarify: t.clarify };
  if (t.kind === 'history') return { kind: 'history', topic: t.topic };
  // RELATIONAL: conversation answered (dialogue/turn.py); nothing was looked up or queued
  if (t.kind === 'talk') return { kind: 'talk', said: t.said, look_up: t.look_up, turn: t.turn, left_out: t.left_out, ...(t.delivery ? { delivery: t.delivery, situation: t.situation } : {}) };
  // "yes" to an offered look-up: its exact question goes in the ask box first (SEC-02)
  if (t.kind === 'look_up') return { kind: 'look_up', question: t.question, left_out: t.left_out };
  if (CONTINUITY.includes(t.kind)) return { kind: 'continuity', answer: t };
  return { kind: 'task', task: t };
}
// the resume resolver's answers (webcortex/resume.py, V1 K3, K4): a card, one question, a project set; nothing queued
export const CONTINUITY = Object.freeze(['resume', 'what_changed', 'which_task', 'which_project', 'project']);

// A request that failed: the console's ApiError (a status and the server's words; status 0 when the server stopped
// answering) is the server's own answer; anything else is the page's own error.
export function outcomeOfError(error) {
  const status = error && typeof error === 'object' ? error.status : undefined;
  if (typeof status === 'number' && Number.isInteger(status) && typeof error.message === 'string') {
    return { kind: 'error', status, message: error.message };
  }
  return { kind: 'thrown' };
}

// Whether the research poll runs, and for what (ADR-098, §7.3): never without a session or while the page is hidden;
// while the server seems stopped only its status is asked ('back'), so the page finds out by itself that it answers
// again (one aborted request must not leave "Server stopped" until the owner moves); on Research while web access is
// on and a task is active (as before); anywhere while a task the ask box started is unfinished (only that task).
export function pollFor({ token, view, hidden, offline, webOn, active, asked } = {}) {
  if (!token || hidden === true) return null;
  if (offline === true) return 'back';
  if (view === 'research' && webOn && active) return 'research';
  return typeof asked === 'string' && asked ? 'asked' : null;
}

// Whether a finished task's report goes to the conversation bubble (bubble.mjs ask.answer): a completed task, or a
// partial one that was not stopped by the owner's Cancel (that one gets the line's own "what was kept" card instead).
// A failed or cancelled task has no answer: the line says what happened, as before.
export function answerable(task) {
  if (!task || typeof task !== 'object' || typeof task.id !== 'string') return false;
  return task.status === 'completed' || (task.status === 'partial' && task.cancel_requested !== true);
}
// The task this console asked that still runs, when the page opens or is reloaded (newest first): the line and the
// bubble follow it again. Only the console's own tasks (origin "console"); a task of another surface stays where it is.
export function runningAsked(rows) {
  const mine = (Array.isArray(rows) ? rows : []).filter((r) => r && typeof r === 'object' && typeof r.id === 'string'
    && r.origin === 'console' && typeof r.status === 'string' && !TERMINAL.includes(r.status));
  return mine.sort((a, b) => String(b.created_at ?? '').localeCompare(String(a.created_at ?? '')))[0] ?? null;
}

// ctx (console.js): api, confirmAction, webStatus() (the web status, read again unless it says web access is on; its
// `actions` says an action may be asked for with web access off),
// webOff(), after(error), accepted(t), previous(), go(dest), openTask(id), showWebOff(), refresh(), taskOptions(t),
// top() (the y the box may not rise above: ask.mjs)
export function mountConsoleAsk(root, ctx) {
  let following = null;   // the task the ask box started, until it finishes
  // the task the line is about (its "Open", "Cancel", "Resume"): the page's focus task (LIVING S1, V2-3), the one this
  // page last sent or opened (the report shown), in page memory only; it stays when it ends, until a new question is
  // sent or another task is opened (no Dismiss: LIVING S1 fix round, M4)
  let about = null;
  let lastRow = null;     // the focus task's latest row (its Cancel while a message shows: B2)
  // the tasks the ask box sent, resumed or took up again after a reload, and those whose answer the bubble already
  // has: a finished one's report goes to the bubble once (ask.answer), in page memory only
  const asked = new Set(), answered = new Set();
  // a task this console asked that was found running on load or return: registered only (its line is not drawn while
  // the continuation shows); the poll reads it, and its finished answer reaches the bubble as a late answer
  let registered = null;
  function answer(task) {
    if (!answerable(task) || !asked.has(task.id) || answered.has(task.id)) return;
    answered.add(task.id);
    ask.answer({ taskId: task.id, facts: factsFromConsole(task) });
  }
  let held = null;        // while a Send is in flight: the focus task before it, whose Cancel stays (B2)
  let locked = false;
  // V1 P-d: the task the owner cancelled, until it has stopped; once it has stopped because of that Cancel (status
  // cancelled, or partial with the cancel recorded), the line says what was kept and offers to continue it
  let cancelled = null;
  function interrupt(task) {
    if (cancelled !== task.id || !TERMINAL.includes(task.status)) return false;
    cancelled = null;
    if (!(task.status === 'cancelled' || (task.status === 'partial' && task.cancel_requested === true))) return false;
    card(task.id).catch(() => ask.render(modelOf(task)));
    return true;
  }
  const holder = root.ownerDocument.createElement('span');
  // the person's words as they are heard and the reply as it is spoken go to the conversation bubble (bubble.mjs)
  const talk = mountTalk(holder, { app: 'console', onOpenVoice: () => ctx.go('voice'),
    onHeard: (detail) => ask.heard(detail), onSpoken: (detail) => { ask.spoken(detail); spokenAbout(detail); } });
  // A spoken reply about a research task (voice-client.mjs "spoken" task): the task is the voice turn's own; its
  // report, once finished, goes to the bubble as a typed question's does (its cautions in words, its sources, the
  // fold). Read at the first sentence of each reply about it: the "researching" reply finds it running, the result's
  // finds it finished. The typed question the line follows stays the line's.
  function spokenAbout(detail) {
    const id = detail && typeof detail.task === 'string' && detail.task ? detail.task : null;
    if (!id || detail.n !== 0 || answered.has(id)) return;
    asked.add(id);
    ctx.api('GET', `/api/web/tasks/${encodeURIComponent(id)}`).then(answer, () => {});
  }
  talk.button.dataset.keep = '';   // a live microphone can always be stopped, also while the server is stopped

  const modelOf = (task) => fromTask(task, { app: 'console', ...ctx.taskOptions(task) });
  // the focus task's Cancel while it can be cancelled, named with its question (ask.mjs draws it whatever the line shows)
  function keep() {
    const id = about ?? held?.about, row = about ? lastRow : held?.lastRow;
    if (!id || !row || row.id !== id) return null;
    const vm = modelOf(row);
    const cancel = [vm.primary, vm.secondary].find((a) => a && a.action === 'cancel');
    if (!cancel) return null;
    const question = vm.thread ? vm.thread.question : '';
    return Object.freeze({ ...cancel, name: question ? `${cancel.label} · “${question}”` : cancel.label });
  }
  // a poll's row of the focus task (and of no other: M1): drawn over the task's own thread or an empty line; while the
  // line shows a message (the person's own Send, its error, a question back, web access off, the stored answer) only
  // its Cancel follows the row
  function follow(task) {
    if (!task || typeof task !== 'object' || typeof task.id !== 'string') return;
    if (task.id !== about) {
      if (task.id === registered) { answer(task); if (TERMINAL.includes(task.status)) registered = null; }
      return;
    }
    const had = Boolean(keep());
    lastRow = task;
    if (TERMINAL.includes(task.status) && following === task.id) following = null;
    answer(task);
    // V1 P-d: the owner interrupted it: once it has stopped, the line says what was kept and offers to continue
    if (interrupt(task)) return;
    const shown = ask.shown();
    // a card the owner asked for stays until they move on (V1 P-b); the poll then follows only its Cancel
    if (shown.from !== 'continuity' && ((shown.thread && shown.thread.id === about) || (!shown.thread && !shown.line))) ask.render(modelOf(task));
    else if (had !== Boolean(keep())) ask.redraw();
  }

  // the look-up question put in the ask box (SEC-02): the next Send of that question sends it as research, never as
  // conversation or an action (SEC-01)
  let lookDraft = null;
  function draftLookUp(question) {
    ask.setDraft(question);           // not sent, so not emptied after: the field keeps it
    lookDraft = question;
  }
  async function send({ text, disclose, route }) {
    // only while the field still holds the drafted question: words typed over it are the person's own message
    if (lookDraft !== null && route == null && text === lookDraft) route = 'research';
    lookDraft = null;
    // from the moment a new question is sent the line is about it: the earlier task is no longer followed (B1); when
    // the question does not become a task (a question back, an error, web access off, the stored answer), the earlier
    // focus task is the focus again, followed as before, so its Cancel stays (LIVING S1 fix round, B2 and M1)
    const before = { about, following, lastRow };
    held = before;
    ask.setDetails(null);    // a card or a calculation shown before is not this question's
    following = null;
    about = null;
    talk.setDisabled(true);
    let became = false;
    try {
      let status;
      try { status = await ctx.webStatus(); } catch (error) { ctx.after(error); return outcomeOfError(error); }
      // web access off: nothing is sent, unless an action may be asked for (status.actions, owner decision D-N7) or
      // conversation can answer (status.talk, RELATIONAL); the server then answers what is not an action or talk with
      // web access's own 409
      if (!status?.config?.enabled && status?.actions !== true && status?.talk !== true) { ctx.webOff(); return { kind: 'web-off' }; }
      let t;
      const saying = route == null ? sayingId() : null;
      let waiting = saying !== null;
      (async () => {         // the reply so far, until the message's own answer comes (or a reply's longest time)
        for (let n = 0; waiting && n < SAYING_POLLS; n += 1) {
          // a timer that does not hold a process open (Node, the checks); a page has no such timers
          await new Promise((done) => { const timer = setTimeout(done, SAYING_MS); timer?.unref?.(); });
          if (!waiting) return;
          let got = null;
          try { got = await ctx.api('GET', `/api/talk/saying?id=${saying}`); } catch { return; }
          if (waiting && got && typeof got.said === 'string' && got.said) ask.saying(got.said);
        }
      })();
      try {
        t = await ctx.api('POST', '/api/web/tasks', requestBody({ text, disclose, previous: ctx.previous(), route, saying }));
      } catch (error) {
        ctx.after(error);
        return outcomeOfError(error);
      } finally {
        waiting = false;
      }
      if (t?.kind === 'deadline') {
        ask.setDecision(deadlineDecision(root.ownerDocument, ctx.api, text, t));
        return { kind: 'continuity', answer: t };
      }
      const outcome = outcomeOf(t);
      if (outcome.kind === 'continuity') { context(projectOf(t), true); shown(t); return outcome; }
      if (outcome.kind === 'talk') { context(undefined); return { ...outcome, asked: text }; }
      if (outcome.kind === 'look_up') { context(undefined); if (outcome.question) draftLookUp(outcome.question); return outcome; }
      context(undefined);
      if (outcome.kind === 'task' && typeof t.id === 'string') {
        became = true;
        about = t.id;
        lastRow = t;
        following = TERMINAL.includes(t.status) ? null : t.id;
        asked.add(t.id);
        // finished at once: its answer after the ask box has given the turn its task id (ask.mjs, after onSubmit)
        if (TERMINAL.includes(t.status)) {
          setTimeout(() => { ctx.api('GET', `/api/web/tasks/${encodeURIComponent(t.id)}`).then(answer, () => {}); });
        }
      }
      if (outcome.kind === 'task' || outcome.kind === 'history') await ctx.accepted(t);
      return outcome;
    } finally {
      if (!became && about === null) ({ about, following, lastRow } = before);
      held = null;
      talk.setDisabled(locked);
    }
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
  // an answer of the resolver drawn: the what-changed revision in the page's part of the details, opened once the
  // line has drawn it (ask.mjs renders the outcome after onSubmit returns). The calculation form is the report's
  // (console.js calculationBlock: a task's kept calculation, asked again through POST /api/web/tasks/<id>/whatif)
  let carded = null;      // the card last shown: its goal names a research the owner may discard
  function shown(answer, render = false) {
    carded = answer?.card ?? null;
    const node = answer?.kind === 'what_changed' ? drawWhatChanged(answer.what_changed) : null;
    ask.setDetails(node);
    if (render) ask.render(fromContinuity(answer, { app: 'console' }));
    if (answer?.card || node) setTimeout(() => ask.openDetails(true));
  }
  // on load and on return: the one continuation from the resolver's card, when the line has nothing else to say, as
  // before. A task this console asked that still runs is registered (its answer reaches the bubble once it finishes);
  // its line is drawn only when there is no continuation to say
  async function offer() {
    const before = ask.shown();
    if (ask.hasDecision || about || before.thread || (before.line && before.from !== 'continuity') || ask.busy) return;   // no request
    const [rows, resumed] = await Promise.allSettled([ctx.api('GET', '/api/web/tasks?limit=20'), ctx.api('GET', '/api/web/resume')]);
    const running = runningAsked(rows.status === 'fulfilled' ? rows.value : null);
    if (running && !answered.has(running.id)) { asked.add(running.id); registered = running.id; }
    const answer = resumed.status === 'fulfilled' ? resumed.value : null;
    const now = ask.shown();
    const free = !(ask.hasDecision || about || now.thread || (now.line && now.from !== 'continuity') || ask.busy);
    if (answer && typeof answer === 'object') {
      const vm = fromContinuity(answer, { app: 'console', offer: true });
      const offered = free && Boolean(vm.line);
      context(projectOf(answer), offered && vm.line !== '');
      if (offered) ask.render(vm);   // else nothing to offer, or the line says something else
      if (offered || !free) { if (registered) ctx.refresh(); return; }   // the poll reads the registered task
    }
    // no continuation to say: the line follows the running task again
    if (running && free && registered === running.id) {
      about = following = running.id;
      registered = null;
      lastRow = running;
      ask.render(modelOf(running));
    }
    if (running) ctx.refresh();
  }
  async function card(task) {
    const answer = await ctx.api('GET', `/api/web/resume?task=${encodeURIComponent(task)}`);
    context(projectOf(answer), true);
    shown(answer, true);
  }

  async function act(action, vm = null, on = {}) {
    const id = about ?? held?.about;   // the kept Cancel of the focus task while a Send is in flight (B2)
    try {
      if (action === 'pick-up' || action === 'choose') { if (on.task) await card(on.task); return; }
      if ((action === 'continue' || action === 'discard') && on.task) {
        // through the owner's existing requests: an action cut off midway answers its question (continue: one
        // continuation that reads the place back first; discard: recorded, nothing starts); research is queued again
        if (on.question) {
          await ctx.api('POST', `/api/pending/${encodeURIComponent(on.question)}/resolve`, { resolution: action, confirm: action === 'continue' });
          await card(on.task).catch(() => ask.render(fromTask(null, { app: 'console' })));
          ctx.refresh();
          return;
        }
        if (action === 'discard') {
          // the owner's forget of the stopped research and what it kept, after their confirmation; nothing starts
          const objective = carded?.goal?.task_id === on.task ? carded.goal.objective : '';
          const words = discardConfirm(objective);
          if (!objective || !(await ctx.confirmAction(words.title, words.text, words.ok, 'research.discard'))) return;
          await ctx.api('POST', `/api/web/tasks/${encodeURIComponent(on.task)}/discard`, {});
          if (about === on.task) about = following = lastRow = null;
          ask.setDetails(null);
          ask.render(fromContinuity({ kind: 'discarded', objective }, { app: 'console' }));
          ctx.refresh();
          return;
        }
        const next = (await ctx.api('POST', `/api/web/tasks/${encodeURIComponent(on.task)}/resume`, {})).id;
        const task = await ctx.api('GET', `/api/web/tasks/${encodeURIComponent(next)}`);
        asked.add(next);
        about = following = next;
        lastRow = task;
        ask.setDetails(null);
        ask.render(modelOf(task));
        if (TERMINAL.includes(task.status)) following = null;
        ctx.refresh();
        return;
      }
      if (action === 'web-on') { await ctx.go('research'); ctx.showWebOff(); return; }
      if (action === 'places') { await ctx.go('places'); return; }     // Day 1 package 5: "Allow a folder first"
      if (action === 'open-report') { if (on.task) { await ctx.go('research'); await ctx.openTask(on.task); } return; }
      // a conversation reply's (RELATIONAL): the same words (or the offered question) as research, through the ask box;
      // or the exchange forgotten (POST /api/talk), after the owner's confirmation
      // SEC-02: the exact question first, with what was left out of it; put in the ask box to change, or sent as it
      // is when the owner chose to skip this step for good (the dialog offers that); never an action (SEC-01)
      if (action === 'look-up') {
        if (!on.question) return;
        const w = TEXT.talk, left = vm?.primary?.action === 'look-up' ? vm.primary.leftOut ?? [] : [];
        const yes = await ctx.confirmAction(w.lookTitle, fill(w.lookText, { question: on.question, left: lookLeftLine(left) }),
          w.lookOk, 'research.look_up');
        if (!yes) return;
        if (yes === 'standing') await ask.send(on.question, { route: 'research' });
        else { draftLookUp(on.question); ask.render(fromSubmit({ kind: 'look_up', left_out: left }, { app: 'console' })); }
        return;
      }
      if (action === 'forget-talk') {
        const w = TEXT.talk;
        if (!on.turn || !(await ctx.confirmAction(w.forgetTitle, w.forgetText, w.forgetOk, 'memory.forget'))) return;
        try { await ctx.api('POST', '/api/talk', { forget: on.turn }); } catch (error) { ctx.after(error); return; }   // not forgotten: it stays, and the page says why
        ask.forget(on.turn);
        ask.render(fromSubmit({ kind: 'forgotten' }, { app: 'console' }));
        return;
      }
      if (!id) return;
      if (action === 'open') { await ctx.go('research'); await ctx.openTask(id); return; }
      let next = id;
      if (action === 'cancel') { await ctx.api('POST', `/api/web/tasks/${encodeURIComponent(id)}/cancel`, {}); cancelled = id; }
      else if (action === 'resume' || action === 'run-again') {
        next = (await ctx.api('POST', `/api/web/tasks/${encodeURIComponent(id)}/resume`, {})).id;
        asked.add(next);
      } else return;
      const task = await ctx.api('GET', `/api/web/tasks/${encodeURIComponent(next)}`);
      about = following = next;
      lastRow = task;
      ask.render(modelOf(task));
      if (TERMINAL.includes(task.status)) following = null;
      interrupt(task);
      ctx.refresh();
    } catch (error) {
      ctx.after(error);
      ask.render(fromSubmit(outcomeOfError(error), { app: 'console' }));
    }
  }

  const ask = mountAsk(root, {
    app: 'console',
    ids: IDS,
    slots: { voice: talk.node },
    onSubmit: send,
    confirm: (action, d) => ctx.confirmAction(d.title, d.text, d.ok, action === 'send-anyway' ? 'disclosure.send' : null),
    onAction: (action, vm, on) => { act(action, vm, on ?? {}); },
    keep,
    top: () => (typeof ctx.top === 'function' ? ctx.top() : null),
    // the bubble's "Full report", a disclosure's link and an earlier turn's Open: the Research page with that report
    openReport: (taskId) => { act('open-report', null, { task: taskId }); },
  });
  for (const part of [ask.field, root.ownerDocument.getElementById(IDS.send), root.ownerDocument.getElementById(IDS.disclose)]) {
    if (part) part.dataset.keep = '';   // the console's offline rule is the ask box's own (setAvailability below)
  }

  return {
    ask,
    talk,
    follow,
    // V1 P-b: the one continuation on load or return (console.js start, and the page shown again)
    offer,
    // the task the poll reads: the one the ask box follows, else a running one registered on load
    following: () => following ?? registered,
    // the page's focus task (LIVING S1), or null
    focused: () => about,
    // whether the line says this task's state now (its thread, not a message): the report leaves its status word to
    // the line only then (G7; a message shown over the focus task: LIVING S1 fix round, M1)
    saying(id) { const s = ask.shown(); return Boolean(id && s.thread && s.thread.id === id); },
    // a task row of the report the page shows (console.js loadTask): opened by the person (chosen: a report opened,
    // resumed or continued), the task becomes the page's focus task, followed by the poll while it runs; a poll's row
    // only follows the focus task it already is and never makes another the focus (LIVING S1 fix round, M1)
    open(task, chosen = false) {
      if (!task || typeof task !== 'object' || typeof task.id !== 'string') return;
      // Inspecting a finished report does not transfer the running task's
      // poll or its Cancel button to the report being read.
      if (chosen && task.status === 'completed' && following && following !== task.id) return;
      if (chosen) {
        about = task.id;
        lastRow = task;
        following = TERMINAL.includes(task.status) ? null : task.id;
        ask.render(modelOf(task));
        return;
      }
      follow(task);
    },
    // a followed task the server no longer has (404): it is not asked for again
    forget(id) { if (following === id) following = null; if (registered === id) registered = null; },
    // "Research this on the web now" (a stored answer's button): a Send of the question that was answered, with route
    // research, through the ask box itself (busy while in flight; a refusal opens its box for that question); the
    // owner's draft in the field stays as it is
    research(objective) { return ask.send(objective, { route: 'research' }); },
    // the server stopped: Send cannot work until it answers again (the banner says why)
    setOffline(on) { ask.setAvailability({ send: !on }); },
    // the session ended: the microphone off, the control held (5C's wiring notes); back on at unlock
    // micOff() is not awaited: its first, synchronous step already cancels a start in flight (voice-client.mjs `_gen`),
    // so no capture goes live after this; the rest (tracks, the lease) ends on its own, and its failure is not this one's
    lock() {
      locked = true;
      talk.setDisabled(true);
      const client = globalThis.window?.__nsfVoice?.client;
      try { Promise.resolve(client?.micOff()).catch(() => {}); } catch { /* a panel that throws at once: still locked */ }
    },
    unlock() { locked = false; talk.setDisabled(false); },
  };
}
// A proposal lives only in this DOM subtree. The server rechecks its original
// version, scope and assertion under the knowledge store's write lock.
function deadlineDecision(doc, api, objective, proposal) {
  function element(tag, text, cls) {
    const node = doc.createElement(tag);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  const root = element('div', '', 'deadline');
  const heading = element('h3');
  heading.tabIndex = -1;
  const change = (...nodes) => {
    const focused = root.contains(doc.activeElement);
    root.replaceChildren(heading, ...nodes);
    if (focused) heading.focus({ preventScroll: true });
    if (root.isConnected) root.closest('.ask-foot-in').scrollTop = 0;
  };
  const button = (label, click, cls) => {
    const b = element('button', label, cls);
    b.type = 'button';
    b.addEventListener('click', () => { if (!b.hasAttribute('aria-disabled')) click(); });
    return b;
  };
  const date = (value, short = false) => new Date(value + 'T12:00:00Z').toLocaleDateString('en-US', {
    weekday: 'long', ...(!short && { month: 'short', day: 'numeric', year: 'numeric' }), timeZone: 'UTC',
  });
  const title = (text) => text[0].toUpperCase() + text.slice(1);
  function pick(question, options, next, extra = null) {
    heading.textContent = question;
    const group = element('div', '', 'deadline-options');
    group.setAttribute('role', 'radiogroup');
    group.setAttribute('aria-label', question);
    let selected;
    const go = button('Review change', () => next(selected), 'primary');
    go.disabled = true;
    for (const [key, words] of options) {
      const label = element('label');
      const radio = element('input');
      radio.type = 'radio';
      radio.name = 'deadline-choice';
      radio.onchange = () => { selected = key; go.disabled = false; };
      label.append(radio, element('span', words));
      group.append(label);
    }
    const nodes = [group, go];
    if (extra) nodes.push(extra);
    if (options.length > 6) {
      const filter = element('input');
      filter.type = 'search';
      filter.placeholder = 'Find a deadline';
      filter.setAttribute('aria-label', filter.placeholder);
      const count = element('p');
      count.setAttribute('role', 'status');
      filter.oninput = () => {
        let shown = 0;
        for (const label of group.children) {
          label.hidden = !label.textContent.toLowerCase().includes(filter.value.toLowerCase());
          if (!label.hidden) shown++;
          if (label.hidden && label.firstChild.checked) { label.firstChild.checked = false; go.disabled = true; }
        }
        count.textContent = shown ? shown + ' deadlines' : 'No matches. Try another name.';
      };
      nodes.unshift(filter, count);
    }
    change(...nodes);
  }
  function choose(items) {
    if (items.length === 1) return when(items[0]);
    pick('Which deadline moved?', items.map(i => [i, title(i.project) + ' · ' + i.source]), when);
  }
  function when(item) {
    if (item.dates.length === 1) return review(item, item.dates[0]);
    if (!item.dates.length) return edit(item);
    pick('Which ' + date(item.dates[0], true) + ' for ' + title(item.project) + '?',
      item.dates.map(d => [d, date(d)]), d => review(item, d), button('Another date', () => edit(item)));
  }
  function edit(item, previous) {
    heading.textContent = 'Which date for ' + title(item.project) + '?';
    const input = element('input');
    input.type = 'date';
    input.required = true;
    input.setAttribute('aria-label', 'Proposed deadline');
    input.value = previous || '';
    const go = button('Review change', () => {
      input.setCustomValidity(input.value === item.current ? 'Choose a different date.' : '');
      if (input.reportValidity()) review(item, input.value);
    });
    input.oninput = () => input.setCustomValidity('');
    change(input, go, ...(previous ? [button('Back', () => review(item, previous))] : []));
  }
  function review(item, value) {
    const project = title(item.project);
    heading.textContent = 'Should I update the ' + item.label.replace(/^the /i, '').toLowerCase() + '?';
    const scope = element('details');
    scope.append(element('summary', project + ' · ' + title(item.label)), element('p', 'Saved knowledge · Record ' + item.id + ' · Version ' + item.version));
    const compare = element('dl');
    for (const [name, d] of [['Current', item.current], ['Proposed', value]]) {
      const pair = element('div');
      pair.append(element('dt', name), element('dd', date(d)));
      compare.append(pair);
    }
    const effect = element('p', 'This changes the date saved for ' + project + '. It applies once.');
    const source = element('details');
    source.append(element('summary', 'View original source'), element('p', 'Owner assertion · ' + item.source));
    const row = element('div', '', 'deadline-actions');
    const error = element('p');
    error.setAttribute('role', 'alert');
    const update = button('Update deadline', () => resolve(true), 'primary');
    const keep = button('Keep ' + date(item.current, true), () => resolve(false));
    row.append(update, keep, button('Change date', () => edit(item, value)));
    let saving = false;
    async function resolve(confirm) {
      if (saving) return;
      saving = true;
      error.textContent = '';
      for (const b of row.children) b.setAttribute('aria-disabled', 'true');
      row.setAttribute('aria-busy', 'true');
      const { id, version, project: name, source: original } = item;
      try {
        const result = await api('POST', '/api/web/deadline', { objective, id, version, project: name, source: original, date: value, confirm });
        const record = element('details');
        record.append(element('summary', 'Original comparison'), compare, source);
        heading.textContent = project + (result.updated ? ' now uses ' : ' still uses ') + date(result.date) + '.';
        change(record);
      } catch (e) {
        if (e.status === 409) {
          heading.textContent = 'This record changed. Review the saved date before deciding.';
          const refresh = button('Refresh deadline', async () => {
            try {
              const next = await api('POST', '/api/web/deadline/preview', { objective });
              if (next?.choices?.length) choose(next.choices);
              else { heading.textContent = 'That deadline is no longer available.'; change(); }
            } catch { error.textContent = 'Could not read the deadline. Try refreshing again.'; }
          });
          change(refresh, error);
        } else {
          saving = false;
          row.removeAttribute('aria-busy');
          for (const b of row.children) b.removeAttribute('aria-disabled');
          error.textContent = 'I could not verify the saved date. Check the connection and try again.';
        }
      }
    }
    change(scope, compare, effect, source, error, row);
    root.prepend(scope);
  }
  root.setAttribute('aria-live', 'polite');
  choose(proposal.choices);
  return root;
}
