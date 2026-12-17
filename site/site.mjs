// The product site's choreography. Every figure of the entity is drawn by the product's own planner, motion engine,
// living body and renderer (app/*.mjs, copied unchanged from src/neuroscifi/presence/web by scripts/site/build_site.py). The
// states shown here are illustrative and set by this page; in NeuroSciFi they come only from what the agent is doing.
import { plan } from './app/planner.mjs';
import { MotionEngine } from './app/motion.mjs';
import { Renderer, Player, createSvg } from './app/renderer.mjs';
import { Living } from './app/living.mjs';
import { DRAWN } from './drawings.mjs';
import { initTheme, setThemePref, themePref, THEME_PREFS } from './app/theme.mjs';
import { startHero } from './hero-gl.mjs';

document.documentElement.classList.add('js');
initTheme();

const reduceQuery = matchMedia('(prefers-reduced-motion: reduce)');
const INTENT = { condition: [], others: [], secondary: [], priority: 'foreground', interaction: [] };
const figures = [];
// What your Neuro agent would be doing when it is in one of the states shown here: this is what moves the living body.
const DOING = { present: 'idle', resting: 'resting', listening: 'listening', thinking: 'reasoning', reading: 'reading', ideation: 'reasoning', researching: 'searching',
  exploration: 'searching', discovery: 'analyzing', execution: 'executing', experiment: 'verifying', construction: 'consolidating',
  growth: 'learning', asking: 'waiting', achievement: 'responding' };

// In the product the local model draws an idea as a thing the entity can make; here those it drew for this page's sentences.
const drawn = async ({ idea }) => (idea && Object.hasOwn(DRAWN, idea.toLowerCase()) ? { status: 'ok', line: DRAWN[idea.toLowerCase()] } : null);

// One figure of the entity in `host`: the same pipeline as the console's (planner -> engine -> living
// body -> renderer -> player). The figure always moves, as in the product (owner decision 2026-12-15): reduced motion
// stills the page's other animations, not the figure.
function figure(host, { size = 'expanded', halo = false } = {}) {
  const svg = createSvg();
  const renderer = new Renderer(svg, { halo });
  const engine = new MotionEngine();
  const player = new Player(engine, renderer), living = new Living(engine, { meaning: drawn, calm: () => reduceQuery.matches });
  if (living.talk) living.talk.every = 0.2;
  player.living = living;
  host.replaceChildren(svg);
  let concept = null, turns = 0;
  const f = {
    host, engine, player, svg, living,
    get concept() { return concept; },
    set(next, { instant = false, label = null } = {}) {
      if (next === concept) return;
      const first = concept === null;
      concept = next;
      const scene = plan({ ...INTENT, concept: next }, { size }), activity = DOING[next] ?? 'idle', work = !['idle', 'resting', 'waiting', 'listening'].includes(activity);
      engine.setScene(scene, { t: performance.now() / 1000, instant: first || instant });
      // work gets words to express (the line under the figure), as a question does in the product
      if (work && label) { turns += 1; living.hear({ type: 'forget' }); living.hear({ type: 'said', turn: `s${turns}`, text: label, final: true }); }
      living.feel({ ...INTENT, concept: next, activity, intensity: work ? 0.5 : 0, taskId: work ? next : null, label: label ?? next }, { scene });
      living.events([]);
      if (!first) engine.pulse();   // the life layer's one ripple for a change of stage
      player.start();
    },
    // One line of a conversation, as the product's bubble hands it to the body: what is said arranges it.
    say(who, text, turn) {
      const activity = who === 'you' ? 'listening' : 'responding';
      living.feel({ ...INTENT, concept: activity, activity, priority: 'communication', intensity: 0.4, taskId: null, label: null });
      living.hear(who === 'you' ? { type: 'said', turn, text, final: true } : { type: 'reply', turn, text, from: 0, voice: false, task: null });
      player.start();
    },
    forget() { living.hear({ type: 'forget' }); },
  };
  // the frame loop runs only while the figure is on screen and the page is visible (the renderer's own rule)
  new IntersectionObserver((es) => { for (const e of es) player.setVisible(!document.hidden, e.isIntersecting); }, { rootMargin: '80px' }).observe(host);
  figures.push(f);
  f.set(host.dataset.concept || 'present');
  return f;
}
// A figure is built (planned and drawn) only once its place comes near the screen: the page's first moments do no work
// for figures nobody sees yet (measured: docs/site/VALIDATION.md). Each host has its size from CSS, so nothing shifts.
function whenNear(host, build) {
  const io = new IntersectionObserver((es) => {
    if (es.some((e) => e.isIntersecting)) { io.disconnect(); build(); }
  }, { rootMargin: '600px 0px' });
  io.observe(host);
}
document.addEventListener('visibilitychange', () => { for (const f of figures) f.player.setVisible(!document.hidden, f.player.onscreen); });

// ---- the hero picture, alive ----
const heroSection = document.getElementById('hero');
const heroGl = heroSection ? startHero(heroSection) : null;   // { state } while the shader runs, else null

// ---- See Neuro at work: a signal along one strand of the picture, then the recorded work (site/walk.mjs) ----
// The walkthrough's module, the product modules it needs and its recordings load only on request: the button, or the
// sections coming into view. The signal is an illustration added through the shader's own bursts (hero-gl.mjs keeps
// at most four alive): never with reduced motion, nor on the still picture (gl-still, gl-off), where the section's
// caption says what it would show.
let walk = null;
const walkthrough = () => (walk ??= import('./walk.mjs'));
const dist2 = (p, q) => (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2;
// From the bright point nearest the brain's right half, step to the nearest bright point a little further right,
// for as long as the picture has one: a path along an existing luminous strand toward the composition's edge.
function strand(points) {
  let p = points.reduce((best, q) => (dist2(q, [.62, .42]) < dist2(best, [.62, .42]) ? q : best));
  const out = [p];
  for (let k = 0; k < 28; k++) {
    const ahead = points.filter((q) => q[0] > p[0] + .008 && q[0] < p[0] + .05 && Math.abs(q[1] - p[1]) < .04);
    if (!ahead.length) break;
    p = ahead.reduce((best, q) => (dist2(q, p) < dist2(best, p) ? q : best));
    out.push(p);
  }
  return out;
}
function signal(state) {
  const path = strand(state.points);
  return new Promise((done) => {
    let i = 0;
    const tick = () => {
      if (i >= path.length || !state.ready) { setTimeout(done, 400); return; }
      const now = (performance.now() - state.t0) / 1000;
      state.bursts.push({ x: path[i][0], y: path[i][1], born: now, s: .25 });   // fainter than the picture's own bursts: four overlap
      while (state.bursts.length > 4) state.bursts.shift();
      state.nextBurst = Math.max(state.nextBurst, now + 1.2);     // the picture's own bursts wait while it runs
      i += 1;
      setTimeout(tick, 110);
    };
    tick();
  });
}
const workSection = document.getElementById('work');
const workButton = document.getElementById('hero-work');
workButton?.addEventListener('click', async (e) => {
  walkthrough();
  if (!heroGl?.state.ready || !heroGl.state.points || reduceQuery.matches) {
    (await walkthrough()).startWork({ autoplay: !reduceQuery.matches });   // the link itself scrolls to #work
    return;
  }
  e.preventDefault();
  window.__site.signal = 'running';
  await signal(heroGl.state);
  window.__site.signal = 'done';
  history.pushState(null, '', '#work');
  workSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
  (await walkthrough()).startWork({ autoplay: true });
});
// scrolling into the walkthrough (or Discover the rest) loads it; each part tells itself once in view, only when
// motion is allowed (walk.mjs)
const nearWalk = new IntersectionObserver((es) => {
  if (!es.some((e) => e.isIntersecting)) return;
  nearWalk.disconnect();
  walkthrough().then((m) => { m.startWork(); m.startChange(); m.startRest(); });
}, { rootMargin: '0px 0px -25% 0px' });
for (const id of ['work', 'change', 'rest']) { const s = document.getElementById(id); if (s) nearWalk.observe(s); }

// ---- 1. meet: a short tour of real compositions, with a pause and a choice ----
const MOMENTS = [
  ['present', 'Present', 'Ready when you have a question.'],
  ['listening', 'Listening', 'Neuro listens through the microphone on your computer.'],
  ['thinking', 'Thinking', 'It weighs what it knows before it answers.'],
  ['researching', 'Searching', 'Neuro checks your search for private details before sending it.'],
  ['reading', 'Reading sources', 'It reads the pages it found and checks them against each other.'],
  ['discovery', 'Found something', 'Different sources agree on an answer.'],
  ['ideation', 'Ideas', 'Neuro considers a few ways to help.'],
  ['execution', 'Acting', 'Neuro checks each step against your permissions.'],
  ['experiment', 'Checking', 'Neuro checks whether the change worked.'],
  ['asking', 'Asking you', 'When something is yours to decide, it waits for you.'],
  ['resting', 'Resting', 'Ready to pick up again when you are.'],
  ['achievement', 'Finished', 'Done, and checked.'],
];
const heroHost = document.getElementById('hero-entity');
// the buttons are there from the start, so the section keeps its height when the figure is built (the walkthrough's
// sections above it are scrolled past on the way down, and nothing may move under the reader); a choice acts once
// the figure is built, which happens well before the buttons come into view
let choose = null;
const buttons = heroHost ? MOMENTS.map(([, label], i) => {
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = label;
  b.setAttribute('aria-pressed', String(i === 0));
  b.addEventListener('click', () => choose?.(i));
  return b;
}) : [];
document.getElementById('hero-states')?.replaceChildren(...buttons);
if (heroHost) whenNear(heroHost, () => {
  const hero = figure(heroHost, { size: 'expanded', halo: true });
  const word = document.getElementById('hero-state-word');
  const line = document.getElementById('hero-state-line');
  const pauseBtn = document.getElementById('hero-pause');
  let index = 0, timer = 0, paused = reduceQuery.matches, inView = true;
  choose = (i) => { pause(true); show(i); };
  function show(i) {
    index = (i + MOMENTS.length) % MOMENTS.length;
    const [concept, label, sentence] = MOMENTS[index];
    hero.set(concept, { label: sentence });
    word.textContent = label;
    line.textContent = sentence;
    heroHost.setAttribute('aria-label', `The Presence entity, your Neuro agent's figure, shown ${label.toLowerCase()} (an illustration)`);
    buttons.forEach((b, k) => b.setAttribute('aria-pressed', String(k === index)));
  }
  function schedule() {
    clearTimeout(timer);
    if (paused || !inView || document.hidden) return;
    timer = setTimeout(() => { show(index + 1); schedule(); }, 4600);
  }
  function pause(on) {
    paused = on;
    pauseBtn.setAttribute('aria-pressed', String(on));
    pauseBtn.textContent = on ? 'Play' : 'Pause';
    schedule();
  }
  pauseBtn.addEventListener('click', () => pause(!paused));
  if (paused) pause(true);
  new IntersectionObserver((es) => { inView = es[0].isIntersecting; schedule(); }, { threshold: 0.25 }).observe(heroHost);
  document.addEventListener('visibilitychange', schedule);
  // the pointer is a real input: its eyes, then its body, turn toward it (the life layer's attention)
  addEventListener('pointermove', (e) => {
    const r = heroHost.getBoundingClientRect();
    if (r.bottom < 0 || r.top > innerHeight) return;
    const x = ((e.clientX - (r.left + r.width / 2)) / (innerWidth / 2));
    const y = ((e.clientY - (r.top + r.height / 2)) / (innerHeight / 2));
    hero.engine.look(Math.max(-1, Math.min(1, x)), Math.max(-1, Math.min(1, y)));
  }, { passive: true });
  show(0);
  schedule();
});

// ---- 1b. its shape follows what is talked about: the lines on the page, told one after the other ----
const talkHost = document.getElementById('talk-entity');
if (talkHost) whenNear(talkHost, () => {
  const body = figure(talkHost, { size: 'expanded', halo: true });
  const lines = [...document.querySelectorAll('#talk-lines li')], shape = document.getElementById('talk-shape'), pauseBtn = document.getElementById('talk-pause');
  const words = lines.map((li) => [li.dataset.who, li.lastChild.textContent.trim()]);
  let index = -1, timer = 0, paused = reduceQuery.matches, inView = false;
  function tell(i) {
    if (i === 0) body.forget();
    index = i;
    lines.forEach((li, k) => { if (k === i) li.setAttribute('aria-current', 'step'); else li.removeAttribute('aria-current'); });
    body.say(...words[i], i);
  }
  function schedule(wait = 6000) {
    clearTimeout(timer);
    if (paused || !inView || document.hidden) return;
    timer = setTimeout(() => { tell((index + 1) % lines.length); schedule(); }, wait);
  }
  function pause(on) { paused = on; pauseBtn.setAttribute('aria-pressed', String(on)); pauseBtn.textContent = on ? 'Play' : 'Pause'; schedule(on ? 0 : 400); }
  pauseBtn.addEventListener('click', () => pause(!paused));
  if (paused) pause(true);
  // the product's own words for what is shown (the panel's lines Shows and Shape)
  setInterval(() => { const l = body.living, now = inView && l.on ? (l.stage?.busy && l.stage.d.verb !== 'rest' ? l.showing() : l.account().shape) : null; if (now && index >= 0 && shape.textContent !== now) shape.textContent = now; }, 500);
  new IntersectionObserver((es) => { inView = es[0].isIntersecting; schedule(index < 0 ? 400 : 6000); }, { threshold: 0.4 }).observe(talkHost);
  document.addEventListener('visibilitychange', () => schedule());
  if (paused) tell(0);      // the first line has its shape without motion's choice
});

// ---- 3 and 4: steps that change a figure as they come into view ----
const actionHost = document.getElementById('action-entity');
if (actionHost) {
  let stage = null, wanted = null;
  whenNear(actionHost, () => { stage = figure(actionHost, { size: 'expanded' }); if (wanted) stage.set(wanted); });
  const word = document.getElementById('action-word');
  const steps = [...document.querySelectorAll('#action-steps .step')];
  const io = new IntersectionObserver((es) => {
    for (const e of es) {
      if (!e.isIntersecting) continue;
      for (const s of steps) s.classList.toggle('on', s === e.target);
      wanted = e.target.dataset.concept;
      stage?.set(wanted);
      word.textContent = e.target.dataset.word;
    }
  }, { rootMargin: '-45% 0px -45% 0px' });
  steps.forEach((s) => io.observe(s));
  steps[0]?.classList.add('on');
}
for (const host of document.querySelectorAll('.entity-small')) whenNear(host, () => figure(host, { size: 'normal' }));

// ---- 2: the ring lights once it is seen; the travelling mark names each stage as it passes ----
const cycle = document.getElementById('cycle');
if (cycle) {
  const stages = [...cycle.querySelectorAll('.cycle-stages li')];
  let k = 0, t = 0;
  const tick = () => { stages.forEach((s, i) => s.classList.toggle('lit', i === k)); k = (k + 1) % stages.length; };
  new IntersectionObserver((es) => {
    const on = es[0].isIntersecting;
    cycle.classList.toggle('in', on);
    clearInterval(t);
    if (on && !reduceQuery.matches) { tick(); t = setInterval(tick, 14000 / 6); }
  }, { threshold: 0.3 }).observe(cycle);
}

// ---- reveal on scroll (content is visible without script; reduced motion shows it at once) ----
const reveal = new IntersectionObserver((es) => {
  for (const e of es) if (e.isIntersecting) { e.target.classList.add('in'); reveal.unobserve(e.target); }
}, { rootMargin: '0px 0px -8% 0px' });
for (const el of document.querySelectorAll('.beyond > *, .action > *, .evolves > *, .rest .seq, .experience > *, .begin .wrap > *')) {
  el.classList.add('reveal');
  reveal.observe(el);
}

// ---- 5: the screens, as tabs (WAI-ARIA tabs: arrows, Home, End) ----
const tablist = document.querySelector('.tabs[role="tablist"]');
if (tablist) {
  const tabs = [...tablist.querySelectorAll('[role="tab"]')];
  const select = (tab, focus = true) => {
    for (const t of tabs) {
      const on = t === tab;
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
    }
    // on a narrow screen the strip scrolls: bring the chosen tab fully into it, never moving the page
    const l = tab.offsetLeft - tablist.offsetLeft, r = l + tab.offsetWidth;
    if (l < tablist.scrollLeft || r > tablist.scrollLeft + tablist.clientWidth) tablist.scrollLeft = Math.max(0, l - 24);
    if (focus) tab.focus();
  };
  tabs.forEach((t) => t.addEventListener('click', () => select(t, false)));
  tablist.addEventListener('keydown', (e) => {
    const i = tabs.indexOf(document.activeElement);
    if (i < 0) return;
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    select(tabs[(next + tabs.length) % tabs.length]);
  });
}

// ---- screenshots follow the page's theme, not only the system's (the <picture> media query cannot see it) ----
function themedShots() {
  const dark = document.documentElement.getAttribute('data-theme') === 'dark';
  const report = document.getElementById('work-report');
  if (report) report.href = `img/console-research-${dark ? 'dark' : 'light'}.webp`;
  for (const img of document.querySelectorAll('img[data-themed]')) {
    const src = img.getAttribute('src').replace(/-(light|dark)\.webp$/, `-${dark ? 'dark' : 'light'}.webp`);
    const fullSize = img.closest('a.frame');
    if (fullSize) fullSize.setAttribute('href', src);
    const source = img.parentElement.querySelector('source');
    if (source) source.remove();
    if (img.getAttribute('src') !== src) img.setAttribute('src', src);
  }
}
themedShots();
new MutationObserver(themedShots).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

// ---- theme choice (the product's own preference: follow system, light or dark) ----
const pref = document.getElementById('theme-pref');
if (pref) {
  pref.value = themePref();
  pref.addEventListener('change', () => { if (THEME_PREFS.includes(pref.value)) setThemePref(pref.value); });
}

// read by the site's browser tests
window.__site = { figures, moments: MOMENTS.map((m) => m[0]), heroGl, signal: null, walk: () => walk };
