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
import { fromSubmit, fromTask } from './presence/ask-state.mjs';
import { mountTalk } from './voice/voice-talk.mjs';

export const AUTO = 'auto';
export const TERMINAL = Object.freeze(['completed', 'partial', 'failed', 'cancelled']);
// the ids the console's research form had: every test, the shell and the scripts that used them keep working
export const IDS = Object.freeze({ form: 'askForm', field: 'askObjective', send: 'askBtn', count: 'askCount',
  status: 'askStatus', disclose: 'askDisclose', discloseRow: 'askDiscloseRow' });
const AUTHORIZATION = 'owner-approved-disclosure';

// The body of POST /api/web/tasks: always the automatic choice; the disclosure only after the owner's confirmation;
// `previous`, this page session's last question (kept in memory only), so a follow-up is read about it; `route`
// 'research' for "Research this on the web now".
export function requestBody({ text, disclose = false, previous = null, route = null } = {}) {
  const body = { objective: text, mode: AUTO };
  if (disclose === true) body.authorization = AUTHORIZATION;
  if (typeof previous === 'string' && previous) body.previous = previous;
  if (route === 'research') body.route = route;
  return body;
}

// What POST /api/web/tasks answered (console/server.py _web_submit): a task row, or an outcome without research.
export function outcomeOf(t) {
  if (t === null || typeof t !== 'object') return { kind: 'thrown' };
  if (t.kind === 'refused') return { kind: 'refused', kinds: Array.isArray(t.kinds) ? t.kinds : [] };
  if (t.kind === 'clarify') return { kind: 'clarify', clarify: t.clarify };
  if (t.kind === 'history') return { kind: 'history', topic: t.topic };
  return { kind: 'task', task: t };
}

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

// ctx (console.js): api, confirmAction, webStatus() (the web status, read again unless it says web access is on),
// webOff(), after(error), accepted(t), previous(), go(dest), openTask(id), showWebOff(), refresh(), taskOptions(t),
// top() (the y the box may not rise above: ask.mjs)
export function mountConsoleAsk(root, ctx) {
  let following = null;   // the task the ask box started, until it finishes
  let about = null;       // the task the line is about (its "Open", "Cancel", "Resume")
  let locked = false;
  const holder = root.ownerDocument.createElement('span');
  const talk = mountTalk(holder, { app: 'console', onOpenVoice: () => ctx.go('voice') });
  talk.button.dataset.keep = '';   // a live microphone can always be stopped, also while the server is stopped

  function follow(task) {
    if (!task || typeof task !== 'object' || task.id !== following) return;
    ask.render(fromTask(task, { app: 'console', ...ctx.taskOptions(task) }));
    if (TERMINAL.includes(task.status)) following = null;
  }

  async function send({ text, disclose, route }) {
    // from the moment a new question is sent the line is about it: the earlier task is no longer followed (B1)
    following = null;
    about = null;
    talk.setDisabled(true);
    try {
      let status;
      try { status = await ctx.webStatus(); } catch (error) { ctx.after(error); return outcomeOfError(error); }
      if (!status?.config?.enabled) { ctx.webOff(); return { kind: 'web-off' }; }
      let t;
      try {
        t = await ctx.api('POST', '/api/web/tasks', requestBody({ text, disclose, previous: ctx.previous(), route }));
      } catch (error) {
        ctx.after(error);
        return outcomeOfError(error);
      }
      const outcome = outcomeOf(t);
      if (outcome.kind === 'task' && typeof t.id === 'string') {
        about = t.id;
        following = TERMINAL.includes(t.status) ? null : t.id;
      }
      if (outcome.kind === 'task' || outcome.kind === 'history') await ctx.accepted(t);
      return outcome;
    } finally {
      talk.setDisabled(locked);
    }
  }

  async function act(action) {
    const id = about;
    try {
      if (action === 'web-on') { await ctx.go('research'); ctx.showWebOff(); return; }
      if (!id) return;
      if (action === 'open') { await ctx.go('research'); await ctx.openTask(id); return; }
      let next = id;
      if (action === 'cancel') await ctx.api('POST', `/api/web/tasks/${encodeURIComponent(id)}/cancel`, {});
      else if (action === 'resume' || action === 'run-again') next = (await ctx.api('POST', `/api/web/tasks/${encodeURIComponent(id)}/resume`, {})).id;
      else return;
      const task = await ctx.api('GET', `/api/web/tasks/${encodeURIComponent(next)}`);
      about = following = next;
      follow(task);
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
    confirm: (action, d) => ctx.confirmAction(d.title, d.text, d.ok),
    onAction: (action) => { act(action); },
    top: () => (typeof ctx.top === 'function' ? ctx.top() : null),
  });
  for (const part of [ask.field, root.ownerDocument.getElementById(IDS.send), root.ownerDocument.getElementById(IDS.disclose)]) {
    if (part) part.dataset.keep = '';   // the console's offline rule is the ask box's own (setAvailability below)
  }

  return {
    ask,
    talk,
    follow,
    following: () => following,
    // a followed task the server no longer has (404): it is not asked for again
    forget(id) { if (following === id) following = null; },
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
