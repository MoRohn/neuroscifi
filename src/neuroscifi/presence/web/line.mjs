// The line under the entity on Presence (owner decision O3), one rule for the console (console-boot.mjs) and Pocket
// (pocket-boot.mjs). Its words are the interpreter's description of the current activity (presence/web/interpreter.mjs):
// the server's own detail for a task, or one of the interpreter's own sentences ("Connecting…", "Listening (microphone
// on)", the state could not be read). The line is hidden at rest ("Ready; nothing is running", "Nothing is running;
// conserving resources") and when it only says the word again (addsNothing below). Its row keeps one line's height
// (RESPONSIVE_SPEC §2.3 gives the line one line); a sentence that wraps runs on below it, so nothing above the line
// ever moves. The anticipative cue of O3 (b) ("Your research on … is ready", with Dismiss) is package 4A's. The line
// writes the entity's lead task on the ask box (data-lead), so the box's thread leaves the stage word to the entity
// when it is the same task (LIVING S1); the line itself shows as before S1 (fix round, M2). While the ask box's
// conversation bubble holds a turn (data-turn on the box, ask.mjs) the line is hidden: the bubble says it, under the
// entity, and the stage is the entity's (transcript plan, package A).
//
// addsNothing(word, detail): the two are compared as sets of words, without case or punctuation and without "a",
// "the", "research" and "task" (the word already stands for the research and its task). Equal sets add nothing:
// "Reading sources" / "Reading sources", "Finished" / "Research finished". Anything more is shown: "Finished" /
// "Research finished with a partial report", "Waiting for your answer" / "Waiting for your answer: 1 open question",
// "A task failed" / "A research task failed: …".
const FILLER = new Set(['a', 'the', 'research', 'task']);
const wordsOf = (s) => [...new Set(String(s ?? '').toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((w) => w && !FILLER.has(w)))].sort().join(' ');
export const addsNothing = (word, detail) => !detail || wordsOf(detail) === wordsOf(word);

/**
 * Keep `line` (the page's #presenceLine) saying what the entity `presence` adds to its word, and never reaching
 * `composer` (RESPONSIVE_SPEC §2.3): the line shows as many lines as fit between its top and the composer's, at least
 * one (one on a phone held sideways), cut with an ellipsis (the page's CSS reads --line-fits). Measured whenever the
 * line changes size (a new sentence) and when the window does. Returns fit(), for the page to call when the composer
 * moves.
 */
export function lineUnder(presence, line, composer) {
  const show = () => {
    const intent = presence.intent;
    const resting = intent && !intent.unknown && ['idle', 'resting'].includes(intent.activity);
    // the entity's lead task, written on the ask box as data-lead (LIVING S1): the box's thread leaves the stage word
    // to the entity when the two are the same task; this line carries details the thread does not say, so it stays
    const lead = typeof intent?.taskId === 'string' && intent.taskId ? intent.taskId : null;
    if (composer && composer.getAttribute('data-lead') !== lead) {
      if (lead) composer.setAttribute('data-lead', lead); else composer.removeAttribute('data-lead');
    }
    const held = Boolean(composer && composer.getAttribute('data-turn') !== null);
    const detail = intent?.detail && !resting && !held && !addsNothing(intent.short, intent.detail) ? intent.detail : '';
    if (line.textContent !== detail) line.textContent = detail;
    line.hidden = !detail;
  };
  const fit = () => {
    if (line.hidden || !composer) return;
    const top = line.getBoundingClientRect().top, bottom = composer.getBoundingClientRect().top;
    const height = parseFloat(getComputedStyle(line).lineHeight);
    if (!height || !bottom) return;                 // not laid out (another page is open)
    const fits = String(Math.max(1, Math.floor((bottom - top - 1) / height)));
    if (line.style.getPropertyValue('--line-fits') !== fits) line.style.setProperty('--line-fits', fits);
  };
  new ResizeObserver(fit).observe(line);
  addEventListener('resize', fit);
  new MutationObserver(show).observe(presence.word, { childList: true, characterData: true, subtree: true });
  new MutationObserver(show).observe(presence.root, { attributes: true, attributeFilter: ['data-concept', 'data-activity'] });
  if (composer) new MutationObserver(show).observe(composer, { attributes: true, attributeFilter: ['data-turn'] });
  show();
  return fit;
}

// The same figure moves between hosts. Only the reading width and the usable
// height decide when to dock it in the header, never the animated geometry.
export function readingStage(presence) {
  const html = document.documentElement;
  const scope = document.createElement('p');
  scope.className = 'reading-task';
  function identify() {
    const intent = presence.intent;
    const lead = intent?.taskId;
    const resting = ['idle', 'resting'].includes(intent?.activity);
    const reading = document.documentElement.dataset.reading;
    const other = reading && lead && lead !== reading && intent.label && !resting;
    const host = document.getElementById('stageAdjacent');
    if (other && host?.contains(presence.root)) {
      if (scope.parentNode !== host) host.append(scope);
      scope.textContent = intent.label;
      scope.hidden = false;
    } else scope.remove();
  }
  new MutationObserver(identify).observe(presence.word, { childList: true, characterData: true, subtree: true });
  const narrow = matchMedia('(max-width: 959.98px)');
  const short = matchMedia('(max-height: 439.98px)');
  function place() {
    const view = html.dataset.view;
    if (view !== 'research' && view !== 'presence') return;
    const compact = html.dataset.keyboard === 'open' || (view === 'research' ? html.hasAttribute('data-reading') && narrow.matches : short.matches);
    const host = document.getElementById(compact ? 'presence' : view === 'research' ? 'stageAdjacent' : 'stageHero');
    if (!host || host.contains(presence.root)) { identify(); return; }
    const focused = presence.root.contains(document.activeElement);
    scope.remove();
    presence.mount(host);
    identify();
    if (focused) presence.toggle.focus({ preventScroll: true });
  }
  new MutationObserver(place).observe(html, { attributes: true, attributeFilter: ['data-keyboard', 'data-view', 'data-reading'] });
  for (const query of [narrow, short]) query.addEventListener('change', place);
  place();
}
