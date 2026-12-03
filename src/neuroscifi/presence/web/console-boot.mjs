// The owner console's boot: the one Presence entity, the shared shell (header, menu, attention chip, router) and the
// line under the entity on Presence. The shell is mounted here, before anything can start a microphone or a camera
// (the voice panel loads only when its page opens), so it hears every `nsf:capture` event. The session token stays in
// console.js: this module reads it through window.nsfConsoleToken and hands the shell console.js's own hooks.
import { Presence, expose } from './presence.mjs';
import { ConsoleChannel } from './channel.mjs';
import { mountShell } from './shell.mjs';
import { consoleApp } from '/console.js';

const $ = (id) => document.getElementById(id);
const token = () => window.nsfConsoleToken?.() ?? null;
// A #token= link is taken before the entity starts its channel, so a console opened from its link never shows "Not
// connected" for the moment before the shell's own intercept would take it. The page stays locked until console.js has
// loaded the header with that token (its start() unlocks the shell), as before.
consoleApp.intercept(location.hash);
const channel = new ConsoleChannel({ token });
const presence = new Presence($('presence'), { channel, modelDoodles: true });
expose(presence);

// a token taken later (a #token= link while the console is open, through the shell's intercept) restarts the channel;
// a dropped one stops it, and the entity goes back to the header, where the locked page shows it (MODE_HOST.locked)
addEventListener('nsf:session', () => {
  if (token()) { channel.stop(); channel.start(); return; }
  // the long-poll in flight still holds the old token: stop it and say "locked" now, through the channel's own status
  // (the entity redraws its word at once: the same word the channel would give when that request came back)
  channel.stop();
  channel.setStatus('locked');
  presence.mount($('presence'));
  $('emblem').removeAttribute('aria-current');
});

// Where the entity stands (PRESENCE_ARCHITECTURE §4.2): the hero host on a Presence-mode page (#stageHero on Presence,
// the voice page's own host on Voice), #stageAdjacent beside a Workspace page, the header's #presence otherwise. It is
// the same element every time, re-parented without animation (package 4A's stage animates the move).
function hostFor(place) {
  if (place === 'hero') return document.querySelector('main > section.view:not([hidden]) [data-stage="hero"]') ?? $('stageHero');
  return document.querySelector(`[data-stage="${place}"]`) ?? $('presence');
}
const stage = {
  transition(place, apply) {
    apply();
    const hadFocus = presence.root.contains(document.activeElement);
    presence.mount(hostFor(place));
    if (hadFocus && !presence.root.contains(document.activeElement)) presence.toggle.focus({ preventScroll: true });
  },
};

// The emblem is the current page's link while Presence is open (PRESENCE_ARCHITECTURE §6.1)
const onRoute = (route) => {
  if (route.dest.id === 'presence') $('emblem').setAttribute('aria-current', 'page');
  else $('emblem').removeAttribute('aria-current');
  consoleApp.onRoute(route);
};

const shell = mountShell({
  app: 'console',
  stage,
  intercept: consoleApp.intercept,
  onRoute,
  onHelp: () => shell.go('appearance'),   // "?": the page that lists the shortcuts and holds their switch
  locked: consoleApp.locked(),
  stops: { voice: { label: 'Turn the microphone off', run: () => window.__nsfVoice?.client?.micOff() } },
  reducedMotion: () => matchMedia('(prefers-reduced-motion: reduce)').matches,
});
consoleApp.attach(shell);

// Chip row 4 (§6.3): lit exactly while the Presence channel says a question waits; the number is its count. When the
// channel's count of questions or of research tasks changes, the header is read again, so the menu's counts follow
// the long-poll the page already runs (no poll of its own). A reply that lands after a lock is not shown.
const render = channel.onState;
let counted = null;
channel.onState = (state) => {
  render(state);
  if (!token()) return;
  shell.signals.questions({ waiting: (state.condition ?? []).includes('awaiting_permission'),
    count: state.signals?.open_questions ?? null });
  const s = state.signals ?? {};
  const now = `${s.open_questions}|${s.running}|${s.queued}`;
  if (counted !== null && now !== counted) consoleApp.refresh();
  counted = now;
};

// The line under the entity on Presence (owner decision O3): shown only when it adds to the word. Its words are the
// interpreter's description of the current activity (presence/web/interpreter.mjs): the server's own detail for a
// task, or one of the interpreter's own sentences ("Connecting…", "Listening (microphone on)", the state could not be
// read). The line is hidden at rest ("Ready; nothing is running", "Nothing is running; conserving resources") and
// when it only says the word again (addsNothing below). Its row keeps one line's height (RESPONSIVE_SPEC §2.3 gives
// the line one line); a sentence that wraps runs on below it, so nothing above the line ever moves.
// The anticipative cue of O3 (b) ("Your research on … is ready", with Dismiss) is package 4A's.
//
// addsNothing(word, detail): the two are compared as sets of words, without case or punctuation and without "a",
// "the", "research" and "task" (the word already stands for the research and its task). Equal sets add nothing:
// "Reading sources" / "Reading sources", "Finished" / "Research finished". Anything more is shown: "Finished" /
// "Research finished with a partial report", "Waiting for your answer" / "Waiting for your answer: 1 open question",
// "A task failed" / "A research task failed: …".
const FILLER = new Set(['a', 'the', 'research', 'task']);
const wordsOf = (s) => [...new Set(String(s ?? '').toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((w) => w && !FILLER.has(w)))].sort().join(' ');
export const addsNothing = (word, detail) => !detail || wordsOf(detail) === wordsOf(word);
const line = $('presenceLine');
const showLine = () => {
  const intent = presence.intent;
  const resting = intent && !intent.unknown && ['idle', 'resting'].includes(intent.activity);
  const detail = intent?.detail && !resting && !addsNothing(intent.short, intent.detail) ? intent.detail : '';
  if (line.textContent !== detail) line.textContent = detail;
  line.hidden = !detail;
};
// The line never reaches the composer (RESPONSIVE_SPEC §2.3): it shows as many lines as fit between its top and the
// composer's, at least one (one on a phone held sideways), cut with an ellipsis (console.css, --line-fits). Measured
// whenever the line changes size (a new sentence) and when the window does.
const composer = $('homeAsk');
const fitLine = () => {
  if (line.hidden || !composer) return;
  const top = line.getBoundingClientRect().top, bottom = composer.getBoundingClientRect().top;
  const height = parseFloat(getComputedStyle(line).lineHeight);
  if (!height || !bottom) return;                 // not laid out (another page is open)
  const fits = String(Math.max(1, Math.floor((bottom - top - 1) / height)));
  if (line.style.getPropertyValue('--line-fits') !== fits) line.style.setProperty('--line-fits', fits);
};
new ResizeObserver(fitLine).observe(line);
addEventListener('resize', fitLine);
new MutationObserver(showLine).observe(presence.word, { childList: true, characterData: true, subtree: true });
new MutationObserver(showLine).observe(presence.root, { attributes: true, attributeFilter: ['data-concept', 'data-activity'] });
showLine();

// The entity's panel opens under the figure (RESPONSIVE_SPEC §5.1). Under the large figure it can end below the fold:
// the page brings it into view when it opens (the composer and the header are kept clear by scroll-padding), at
// once under reduced motion.
new MutationObserver(() => {
  if (presence.panel.hidden) return;
  const smooth = !matchMedia('(prefers-reduced-motion: reduce)').matches;
  requestAnimationFrame(() => presence.panel.scrollIntoView({ block: 'nearest', behavior: smooth ? 'smooth' : 'auto' }));
}).observe(presence.panel, { attributes: true, attributeFilter: ['hidden'] });
