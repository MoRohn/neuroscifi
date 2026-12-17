// The walkthrough's recorded replays (brief section 9, parts 2 and 3) and the screens of Discover the rest, loaded only
// on request: site.mjs imports this module when See Neuro at work is chosen or these sections come near the screen.
// Everything drawn here is the product's own code given recorded structures, or the page as built from the recordings:
// the Presence controller (app/presence.mjs) fed the aggregator's recorded readings through its own seam
// (`presence.server = state; presence.request()`, as the console's channel does); the journeys' stage, built from the
// recordings by scripts/site/build_site.py (journeys_html()), of which this module only shows one moment at a time; and
// the answer forms (app/answer-frame.mjs: the revision form for What changed?, the outcome form for an action), drawn
// into the details. The recordings are app/replays/*.json (tests/site_replays.py and tests/presence/fixtures/sequences.json);
// nothing is computed or invented here beyond putting recorded lists side by side.
//
// Each part tells itself while it is in view (no step buttons): it holds while the pointer moves over its content or
// the keyboard focus is in it, and has one quiet control (Pause, Play, Replay). Reduced motion: nothing advances by
// itself; the complete end state is shown, and the control replays it at the reader's request. The end is announced
// once, never each step.
import { Presence } from './app/presence.mjs';
import { drawWhatChanged, drawAnswer } from './app/answer-frame.mjs';

const reduce = matchMedia('(prefers-reduced-motion: reduce)');
const $ = (id) => document.getElementById(id);

async function recording(src) {
  const r = await fetch(src);
  if (!r.ok) throw new Error(`${src}: ${r.status}`);
  return r.json();
}

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined && v !== false) e.setAttribute(k, v === true ? '' : String(v));
  for (const k of kids.flat(Infinity)) if (k !== null && k !== undefined && k !== false) e.append(k);
  return e;
}

// The recordings' sources are planted test addresses (.example, RFC 2606): said as such, never offered as links.
function testAddresses(node) {
  for (const a of node.querySelectorAll('a[href]')) {
    let host = '';
    try { host = new URL(a.href).hostname; } catch { /* not an address */ }
    if (host.endsWith('.example')) a.replaceWith(el('span', { class: 'replay-test-address' }, a.textContent, ' (a test address)'));
  }
  return node;
}

// ---- telling by itself: in view, not paused, not held ----
// `step()` shows the next moment and returns how long to stay on it (0: that was the last); `restart()` goes back to
// the first moment; `finish()` shows the complete end state. `zones` are the content a moving pointer or the focus
// holds; the control and the tabs never hold.
function teller({ stage, button, zones, step, restart, finish, first, ended }) {
  let timer = 0, inView = false, paused = false, hoverHeld = false, focusHeld = false, done = false, running = false;
  const held = () => hoverHeld || focusHeld;
  function label() {
    const state = done ? 'replay' : paused ? 'play' : 'pause';
    button.dataset.state = state;
    button.querySelector('.stage-pause-w').textContent = { replay: 'Replay', play: 'Play', pause: 'Pause' }[state];
  }
  function stop() { clearTimeout(timer); timer = 0; running = false; }
  function run(wait) {
    stop();
    if (done || paused || !inView || held()) return;
    running = true;
    timer = setTimeout(() => {
      const next = step();
      if (next) run(next);
      else { stop(); done = true; label(); ended?.(); }
    }, wait);
  }
  function resume() { if (!running) run(first()); }
  button.addEventListener('click', () => {
    if (done) { done = false; paused = false; restart(); run(first()); }
    else if (paused) { paused = false; run(first()); }
    else { paused = true; stop(); }
    label();
  });
  for (const zone of zones) {
    // a real move of a mouse (a scroll that carries the content under a still pointer moves nothing)
    zone.addEventListener('pointermove', (e) => {
      if (e.pointerType !== 'mouse' || (!e.movementX && !e.movementY) || hoverHeld) return;
      hoverHeld = true; stop();
    });
    zone.addEventListener('pointerleave', () => { if (hoverHeld) { hoverHeld = false; resume(); } });
    zone.addEventListener('focusin', () => { focusHeld = true; stop(); });
    zone.addEventListener('focusout', (e) => { if (!zone.contains(e.relatedTarget)) { focusHeld = false; resume(); } });
  }
  // in view: once the stage reaches the middle half of the screen; out of view, it waits where it was
  new IntersectionObserver((es) => {
    inView = es.at(-1).isIntersecting;
    if (inView) resume(); else stop();
  }, { rootMargin: '-25% 0px -25% 0px' }).observe(stage);
  reduce.addEventListener?.('change', () => { if (reduce.matches) { stop(); done = true; finish(); label(); } });
  if (reduce.matches) { done = true; finish(); } else restart();
  label();
  button.removeAttribute('data-pending');
  return {
    get playing() { return running; }, get paused() { return paused; }, get done() { return done; },
    get held() { return held(); }, get inView() { return inView; },
    skip() { stop(); done = true; finish(); label(); ended?.(); },
    pause() { if (done || paused) return; paused = true; stop(); label(); },
    play() { if (done || reduce.matches) return; paused = false; label(); resume(); },
    restartFrom() { stop(); if (reduce.matches) return; done = false; label(); resume(); },   // reduced: it stays an end
  };
}

// ---- part 2: one research run's readings, played by the product's Presence ----
let work = null;
export async function startWork({ autoplay = false } = {}) {
  if (work) { if (autoplay) work.play(); return work; }
  const root = $('work-replay');
  const data = await recording(root.dataset.src);
  if (work) return work;
  const readings = data.readings;
  const presence = new Presence($('work-presence'), { channel: null });
  // the readings are a recording, not the visitor's own agent: the figure's own live regions stay silent, and the end
  // is said once by the page (#work-status)
  for (const live of presence.root.querySelectorAll('[aria-live]')) live.setAttribute('aria-live', 'off');
  const steps = [...document.querySelectorAll('#work-steps li')];
  const last = readings.length - 1;
  let at = 0;
  function show(k) {
    at = Math.max(0, Math.min(last, k));
    $('skip-work').textContent = at === last ? 'Review the decision' : 'Skip to the decision';
    presence.server = readings[at].state;
    presence.request();
    const current = steps.filter((li) => Number(li.dataset.reading) <= at).at(-1);
    let before = true;
    for (const li of steps) {
      if (li === current) { li.setAttribute('aria-current', 'step'); li.removeAttribute('data-at'); before = false; }
      else { li.removeAttribute('aria-current'); if (before) li.dataset.at = 'done'; else li.removeAttribute('data-at'); }
    }
  }
  // how long a reading stays: the recorded gap to the next one, four times faster, between 0.38 and 2.2 seconds; a
  // stage stays at least 1.5 seconds before the next one shows, so each can be read
  function stay(k) {
    if (k >= last) return 0;
    const gap = Math.min(2200, Math.max(380, (readings[k + 1].now - readings[k].now) / 4));
    return steps.some((li) => Number(li.dataset.reading) === k + 1) ? Math.max(1500, gap) : gap;
  }
  const result = $('example-result'), prompt = result.textContent, heading = $('choice-h').textContent;
  const keep = $('example-keep'), pass = $('example-pass'), again = $('example-again');
  function choice(message) {
    result.textContent = message || prompt;
    $('work-stage').classList.toggle('answered', Boolean(message));
    $('choice-h').textContent = message ? 'Your choice in this example' : heading;
    keep.hidden = pass.hidden = Boolean(message);
    again.hidden = !message;
  }
  const story = teller({
    stage: $('work-stage'), button: $('work-pause'), zones: [root.querySelector('.replay-figure'), root.querySelector('.rail-wrap')],
    step: () => { show(at + 1); return at >= last ? 0 : stay(at); },
    restart: () => { choice(); $('work-status').textContent = ''; show(0); },
    finish: () => show(last), first: () => (at === 0 ? Math.max(1500, stay(0)) : stay(at)),
    ended: () => { $('work-status').textContent = `The recording has ended: ${readings[last].state.primary.detail}.`; },
  });
  $('skip-work').addEventListener('click', () => { if (!story.done) story.skip(); (again.hidden ? keep : again).focus({ preventScroll: true }); });
  function decide(message) {
    if (!story.done) story.skip();
    choice(message);
    (message ? again : keep).focus({ preventScroll: true });
  }
  keep.onclick = () => decide('Accepted. Neuro can use the park rule in later answers.');
  pass.onclick = () => decide('Nothing was added. You can look up the park rule again anytime.');
  again.onclick = () => decide();
  $('example-actions').hidden = false;
  work = { presence, readings, show, story, play: () => story.play(), get at() { return at; }, get playing() { return story.playing; } };
  if (autoplay) story.play();
  return work;
}

// ---- part 3: change one fact; the rest stays in place ----
const CLASS_WORDS = { changes: 'Changes what is held', confirms: 'Confirms what is held', repeat: 'A copy',
  other_project: 'For another picnic', older_period: 'About an older period', new: 'New', irrelevant: 'Unrelated' };
const STAY = [3600, 4200, 5600];          // before, the change arriving, after (milliseconds)

// The console normally displays a single report. Scope IDs when several share this page.
function consoleReport(phase, nodes) {
  const detail = $('change-view').querySelector(`[data-state="${phase}"] details`);
  const report = el('details', { class: 'console-report' }, el('summary', {}, 'Full console report'), ...nodes);
  for (const node of report.querySelectorAll('[id]')) node.id = `${phase}-${node.id}`;
  detail.append(testAddresses(report));
}

function formsInDetails(a, b) {
  const out = [];
  const arrived = a.states.find((s) => s.id === 'arrives');
  const frame = drawWhatChanged(arrived.what_changed);
  if (frame) out.push(el('div', {}, el('h4', {}, 'The update before acceptance'), testAddresses(frame)));
  out.push(el('div', {}, el('h4', {}, `The ${arrived.updates.length} updates, as they were classed`),
    el('table', { class: 'change-updates' },
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Class'), el('th', { scope: 'col' }, 'What it said'), el('th', { scope: 'col' }, 'Where'))),
      el('tbody', {}, arrived.updates.map((u) => el('tr', {}, el('td', {}, CLASS_WORDS[u.class] ?? u.class), el('td', {}, u.statement),
        el('td', {}, `${new URL(u.url).hostname} (a test address)`)))))));
  // Put the console's own reports alongside the recorded result, without duplicate element IDs.
  const accepted = drawWhatChanged(a.states.find((s) => s.id === 'accepted').what_changed);
  if (accepted) consoleReport('accepted', [accepted]);
  for (const state of b.states) {
    const drawn = drawAnswer(state.task, 'console');
    if (!drawn) continue;
    const phase = state.id === 'withdrawn' ? 'withdrawn-after' : state.id;
    consoleReport(phase, drawn.nodes);
  }
  return out;
}

let change = null;
export async function startChange() {
  if (change) return change;
  const root = $('change-replay');
  const [a, b] = await Promise.all([recording(root.dataset.a), recording(root.dataset.b)]);
  if (change) return change;
  const journeys = [$('journey-correction'), $('journey-permission')];
  const phases = journeys.map((j) => [...j.querySelectorAll('.jphase')]);
  const tabs = [$('jtab-correction'), $('jtab-permission')];
  let j = 0, p = 2;
  function render() {
    $('change-status').textContent = '';
    for (const detail of $('change-view').querySelectorAll('details[open]')) detail.open = false;
    journeys.forEach((node, k) => {
      node.classList.toggle('on', k === j);
      node.inert = k !== j;
      phases[k].forEach((ph, n) => { ph.classList.toggle('on', n === (k === j ? p : 2)); ph.inert = !(k === j && n === p); });
    });
    tabs.forEach((t, k) => {
      t.setAttribute('aria-selected', String(k === j));
      t.tabIndex = k === j ? 0 : -1;
      t.dataset.fill = String(k === j ? p + 1 : k < j && !reduce.matches ? 3 : 0);
    });
  }
  function show(journey, phase) { j = journey; p = phase; render(); }
  const story = teller({
    stage: $('change-stage'), button: $('change-pause'), zones: [$('change-view')],
    step: () => {
      if (p < 2) p += 1;
      else if (j < journeys.length - 1) { j += 1; p = 0; }
      else return 0;
      render();
      return j === journeys.length - 1 && p === 2 ? 0 : STAY[p];
    },
    restart: () => show(0, 0), finish: () => show(0, 2), first: () => STAY[p],
    ended: () => { $('change-status').textContent = `Both journeys shown. ${phases[1][2].querySelector('.phase-what').textContent}`; },
  });
  // the two journeys as tabs (WAI-ARIA tabs: arrows, Home, End); choosing one tells it from its start, or, with
  // reduced motion, shows its end
  function select(k, focus = false) {
    show(k, reduce.matches ? 2 : 0);
    if (focus) tabs[k].focus();
    story.restartFrom();
  }
  tabs.forEach((t, k) => {
    t.addEventListener('click', () => select(k));
    t.addEventListener('keydown', (e) => {
      const to = { ArrowRight: k + 1, ArrowLeft: k - 1, Home: 0, End: tabs.length - 1 }[e.key];
      if (to === undefined) return;
      e.preventDefault();
      select((to + tabs.length) % tabs.length, true);
    });
  });
  // Let touch users read the expanded report without the next phase replacing it.
  $('change-view').addEventListener('toggle', (event) => {
    if (event.target.open) story.pause();
  }, true);
  // the written-out text and the dense lists belong to the details; with reduced motion the text stays in view
  const text = $('change-text'), more = $('change-more');
  if (!reduce.matches) { text.classList.add('in-tech'); more.before(text); }
  more.replaceChildren(...formsInDetails(a, b));
  root.querySelector('.jtabs').removeAttribute('data-pending');
  render();
  change = { story, journeys, tabs, select, show, get at() { return { journey: j, phase: p }; }, get state() { return phases[j][p].dataset.state; } };
  return change;
}

// ---- Discover the rest: an item's screens step by themselves while it is in view ----
const SCREEN_STAY = 5200;
let rest = null;
export function startRest() {
  if (rest) return rest;
  const button = $('rest-pause');
  let paused = false;
  const items = [...document.querySelectorAll('#rest-list .seq')].map((seq) => {
    const media = seq.querySelector('.seq-media');
    const frames = [...media.querySelectorAll('.seq-frame')];
    const dots = [...media.querySelectorAll('.seq-dots i')];
    return { seq, media, frames, dots, at: 0, timer: 0, inView: false, held: false };
  }).filter((it) => it.frames.length > 1);
  function show(it, k) {
    it.at = k % it.frames.length;
    it.frames.forEach((f, n) => { f.classList.toggle('on', n === it.at); f.inert = n !== it.at; });
    it.dots.forEach((d, n) => d.classList.toggle('on', n === it.at));
  }
  function run(it) {
    clearTimeout(it.timer); it.timer = 0;
    if (paused || !it.inView || it.held || reduce.matches) return;
    it.timer = setTimeout(() => { show(it, it.at + 1); run(it); }, SCREEN_STAY);
  }
  const io = new IntersectionObserver((es) => {
    for (const e of es) { const it = items.find((x) => x.media === e.target); it.inView = e.isIntersecting; run(it); }
  }, { rootMargin: '-20% 0px -20% 0px' });
  for (const it of items) {
    it.media.classList.add('live');
    it.media.querySelector('.seq-frames').classList.add('live');
    show(it, 0);
    it.media.addEventListener('pointermove', (e) => {
      if (e.pointerType !== 'mouse' || (!e.movementX && !e.movementY) || it.held) return;
      it.held = true; run(it);
    });
    it.media.addEventListener('pointerleave', () => { if (it.held) { it.held = false; run(it); } });
    io.observe(it.media);
  }
  // with reduced motion every screen stands in view (site.css) and none is hidden from the keyboard or a reader
  function still() { for (const it of items) { clearTimeout(it.timer); for (const f of it.frames) f.inert = false; } }
  reduce.addEventListener?.('change', () => { if (reduce.matches) still(); else for (const it of items) { show(it, it.at); run(it); } });
  if (reduce.matches) still();
  button.addEventListener('click', () => {
    paused = !paused;
    button.dataset.state = paused ? 'play' : 'pause';
    button.querySelector('.stage-pause-w').textContent = paused ? 'Play the screens' : 'Pause the screens';
    for (const it of items) run(it);
  });
  button.removeAttribute('data-pending');
  rest = { items, show, get paused() { return paused; } };
  return rest;
}

// read by the site's browser tests
window.__walk = { get work() { return work; }, get change() { return change; }, get rest() { return rest; } };
