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
import { fromOutbox, fromSubmit, fromTask } from './presence/ask-state.mjs';
import { mountTalk } from './voice/voice-talk.mjs';

export const TERMINAL = Object.freeze(['completed', 'partial', 'failed', 'cancelled']);
// how long the sentence said at Send shows before the line of the questions that wait comes back (W1): the message
// bar's time for a confirmation (mobile.js statusText)
export const REST_MS = 6000;
// the ids Pocket's research form had (index.html at ASK-A): every test, the shell, the outbox and the scripts that used
// them keep working; #researchmode is gone with the selector, #researchsubmithint with Submit's hint (ASK-A D5) and
// #dictate with its button (its work is the microphone icon's, ASK-ANSWERS)
export const IDS = Object.freeze({ form: 'researchform', field: 'objective', send: 'researchsubmit', count: 'objectivecount',
  status: 'researchmsg', say: 'researchsay', voice: 'askvoice' });

// The body of research_submit, before the outbox gives it its key: the question alone (research-ui.mjs body() without
// #researchmode)
export function requestBody(text) {
  return { objective: typeof text === 'string' ? text.trim() : '' };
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
  return { kind: 'error', status, code: typeof error.code === 'string' ? error.code : null };
}

// A sentence of the page (research-ui.mjs say(): "Evidence review loaded.", "Saved in your encrypted vault for 24
// hours.", ...) on the ask box's one state line, as today's #researchmsg said it: the empty model of ask-state.mjs with
// that line, from 'page' (no actions; the person's next input replaces it). An empty sentence clears the line.
export function pageModel(text) {
  return Object.freeze({ ...fromOutbox([], true), from: 'page', line: typeof text === 'string' ? text : '' });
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
  let about = null;       // the task the line is about (its "Open", "Cancel research", "Continue research")
  let followed = '';      // the line last shown for it: the 3-second poll draws only a change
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
  const talk = mountTalk(holder, { app: 'pocket', onOpenVoice: () => ctx.openVoice?.(), onDictate: () => ctx.dictate?.() });

  function track(id, workerMissing = false) {
    about = following = id;
    // the outcome's "Queued on your Spark. ..." says more than the poll's first "Queued · ...": that one is not drawn
    followed = fromTask({ id, status: 'queued' }, { app: 'pocket', workerMissing }).line;
  }

  function rest() {
    win.clearTimeout(restTimer);
    restTimer = 0;
    if (resting) { outboxShown = true; ask.render(resting); }
  }

  async function send({ text }) {
    // from the moment a new question is sent the line is about it: the earlier task is no longer followed (B1)
    following = about = null;
    outboxShown = false;
    win.clearTimeout(restTimer);
    talk.setDisabled(true);
    try {
      const outcome = await ctx.submit(requestBody(text));
      if (outcome && outcome.kind === 'task' && typeof outcome.task?.id === 'string') track(outcome.task.id, outcome.workerMissing === true);
      // kept on the device: the outcome's sentence first, then the line of what waits (W1)
      if (outcome && outcome.kind === 'offline' && outcome.kept === true) restTimer = win.setTimeout(rest, REST_MS);
      return outcome;
    } finally {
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
    onAction: (action, vm) => { ctx.act?.(action, vm && vm.from === 'outbox' ? null : about); },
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

  return {
    ask,
    talk,
    following: () => following,
    track,
    // a poll's task row (research_get): drawn while it is the followed one and its line changes; no longer followed
    // once finished
    follow(task, workerMissing = false) {
      if (!task || typeof task !== 'object' || task.id !== following) return;
      const vm = fromTask(task, { app: 'pocket', workerMissing: workerMissing === true });
      if (vm.line !== followed) { followed = vm.line; outboxShown = false; ask.render(vm); }
      if (TERMINAL.includes(task.status)) following = null;
    },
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
      if (!text && resting) rest(); else ask.render(pageModel(text));
    },
    // whether a question waits on this device for this Spark (its line is the resting one; W1)
    waiting: () => resting !== null,
    // the refresh after a Send found no research worker running: the outcome's line says so, as research-ui.mjs said it
    // after its refresh, while the line is still about that task and the poll has not moved on from Queued
    workerMissing(id) {
      if (id !== following || followed !== fromTask({ id, status: 'queued' }, { app: 'pocket' }).line) return;
      track(id, true);
      ask.render(fromSubmit({ kind: 'task', task: { id } }, { app: 'pocket', workerMissing: true }));
    },
    // voice mode while the paired Spark offers voice (destinations.mjs `needs: 'voice'`)
    setVoice(on) { voice = on === true; speech(); },
    // dictation where this phone dictates on the device (research-ui.mjs speechGate)
    setDictate(on) { canDictate = on === true; speech(); },
    // research-ui.mjs listens (true), is starting ('starting') or has stopped (false): the icon's live or starting state
    dictating(on) { listening = on === true; starting = on === 'starting'; speech(); },
    // a change of page: the dock's place, and the room in the next frame (the entity has moved); a start of dictation
    // in flight is cancelled (C2: leaving the page cancels it)
    layout() {
      if (starting) ctx.cancelDictation?.();
      placeDock();
      if (typeof win.requestAnimationFrame === 'function') win.requestAnimationFrame(() => ask.fit()); else ask.fit();
    },
  };
}
