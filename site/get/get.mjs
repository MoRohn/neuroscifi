// The guided setup page (get/): one journey in six stages, Discover -> Personalize -> Prepare -> Install ->
// Initialize -> Awaken, each at its own address (#discover ... #awaken), so back, forward and links work. The page
// builds one command from two choices and never talks to the machine (the GitHub Pages boundary: the terminal is the
// truthful progress surface). Choices and the furthest stage reached are kept in this browser only (localStorage).
// The figure is the product's own planner, motion engine, renderer and gestures (../app/, copied unchanged by
// scripts/site/build_site.py); here it follows the person's steps through this page, and nothing else.
import { plan } from '../app/planner.mjs';
import { MotionEngine } from '../app/motion.mjs';
import { Renderer, Player, createSvg } from '../app/renderer.mjs';
import { Performer, eyeLimiter } from '../app/behavior.mjs';
import { initTheme, setThemePref, themePref, THEME_PREFS } from '../app/theme.mjs';

document.documentElement.classList.add('js');   // get-boot.js has already done so before first paint
initTheme();

export const STAGES = Object.freeze(['discover', 'personalize', 'prepare', 'install', 'initialize', 'awaken']);
const NAMES = Object.freeze(['Discover', 'Personalize', 'Prepare', 'Install', 'Initialize', 'Awaken']);
export const CANONICAL_BASE = 'https://morohn.github.io/neuroscifi/';
const KEY = 'nsf.get';
const PARTS = Object.freeze(['voice', 'autonomy', 'files']);

// What each machine can take (docs/guide/REQUIREMENTS.md; the installer's recommendation rules in the onboarding spec):
// the standard install is recommended only on the DGX Spark, the one machine it is run and measured on. On another
// Linux computer with an NVIDIA GPU it can still be tried (install.sh --standard). A Mac with Apple silicon takes the
// core install, beta ("Beta only on Mac Studio"): the installer recommends it there, so its command has no flag.
export const MACHINES = Object.freeze({
  'dgx-spark': { label: 'an NVIDIA DGX Spark', short: 'NVIDIA DGX Spark', supported: true, standard: true, recommend: 'standard' },
  'linux-nvidia': { label: 'a Linux computer with an NVIDIA GPU', short: 'Linux with an NVIDIA GPU', supported: true, standard: true, recommend: 'core' },
  linux: { label: 'a Linux computer', short: 'Linux', supported: true, standard: false, recommend: 'core' },
  mac: { label: 'a Mac Studio', short: 'Mac Studio', supported: true, standard: false, recommend: 'core', beta: true },
  windows: { label: 'Windows', short: 'Windows', supported: false },
});

// ---- the command (the interface contract: install.sh's flags) ------------------------------------------------------
const sq = (s) => `'${s.replace(/'/g, `'\\''`)}'`;
// A folder the shell gets exactly as typed: plain characters stay bare (so ~/ expands), anything else is quoted.
export function shellDir(dir) {
  if (/^[A-Za-z0-9_./~+-]+$/.test(dir) && !/^-/.test(dir)) return dir;
  if (dir.startsWith('~/')) return `~/${sq(dir.slice(2))}`;
  return sq(dir);
}
// '' when the folder is usable; otherwise why not, in plain words
export function dirProblem(dir) {
  if (!dir) return '';
  if (/[\u0000-\u001f\u007f]/.test(dir)) return 'A folder name cannot hold a line break or a control character.';
  if (!dir.startsWith('/') && !dir.startsWith('~/')) return 'Use a full path, starting with / or ~/.';
  const bare = dir.replace(/\/+$/, '');
  if (bare === '' || bare === '~') return 'Name a folder of its own, not / or your home folder itself.';
  if (dir.indexOf('~', 1) >= 0) return 'A ~ stands for your home folder only at the start: write the rest out.';
  return '';
}

// The flags for the choices made. `s.install` is what the person picked themselves (null: the installer's own
// recommendation, so no flag): --core only for a Core card they picked, --standard only for a Standard card picked on
// a computer where it is not the recommendation. A guess never adds a flag.
export function flags(s) {
  const out = [];
  const m = MACHINES[s.machine];
  if (s.install === 'core') out.push('--core');
  else if (s.install === 'standard' && m?.supported && m.standard && m.recommend !== 'standard') out.push('--standard');
  for (const part of PARTS) {
    if (!s.without.includes(part)) continue;
    if (part === 'voice' && (s.install ?? m?.recommend) === 'core') continue;   // core has no voice service to leave out
    out.push('--without', part);
  }
  const dir = (s.dir || '').trim();
  if (dir && !dirProblem(dir)) out.push('--dir', shellDir(dir));
  if (s.yes) out.push('--yes');
  return out;
}

// The site's own address, so a fork or a local preview hands out its own install.sh; the canonical one from a file.
// It goes into a command unquoted, so it is used only when every character is plain (else the canonical address).
export function siteBase(loc = location) {
  if (loc.protocol !== 'http:' && loc.protocol !== 'https:') return CANONICAL_BASE;
  const page = `${loc.origin}${loc.pathname}`;
  const base = page.replace(/get\/(index\.html)?$/, '');
  return base !== page && base.endsWith('/') && /^[A-Za-z0-9._~:/-]+$/.test(base) ? base : CANONICAL_BASE;
}
const scriptUrl = () => `${siteBase()}install.sh`;

export function commands(s) {
  const f = flags(s).join(' ');
  const url = scriptUrl();
  return {
    install: `curl -fsSL ${url} | sh${f ? ` -s -- ${f}` : ''}`,
    check: `curl -fsSL ${url} | sh -s -- --check`,
    download: `curl -fsSLo install.sh ${url}`,
    run: `sh install.sh${f ? ` ${f}` : ''}`,
  };
}

// ---- state: the choices and the furthest stage, in this browser only -------------------------------------------------
// v2: `install` is the person's own pick (null: the recommendation); `picked`: they chose something themselves.
// A v1 record kept the recommendation in `install` too, so its install is not taken as a pick.
const fresh = () => ({ v: 2, machine: null, install: null, without: [], dir: '', yes: false, reached: 0, at: 0, guessed: null, picked: false, t: 0 });
function load() {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || 'null');
    if (!raw || (raw.v !== 1 && raw.v !== 2)) return null;
    const s = { ...fresh(), ...raw };
    if (raw.v === 1) s.install = null;
    s.v = 2;
    if (!Object.hasOwn(MACHINES, s.machine)) s.machine = null;
    if (s.install !== 'standard' && s.install !== 'core') s.install = null;
    const m = s.machine && MACHINES[s.machine];
    if (m && (!m.supported || (s.install === 'standard' && !m.standard))) s.install = null;   // not offered there
    s.picked = s.picked === true;
    s.without = Array.isArray(s.without) ? s.without.filter((p) => PARTS.includes(p)) : [];
    s.dir = typeof s.dir === 'string' ? s.dir.slice(0, 400) : '';
    s.yes = s.yes === true;
    s.reached = Number.isInteger(s.reached) ? Math.max(0, Math.min(5, s.reached)) : 0;
    s.at = Number.isInteger(s.at) ? Math.max(0, Math.min(s.reached, s.at)) : 0;
    return s;
  } catch { return null; }
}
const saved = load();
let returning = !!saved && saved.reached > 0;
let state = saved ?? fresh();
function save() {
  state.t = Date.now();
  try { localStorage.setItem(KEY, JSON.stringify(state)); } catch { /* private mode: the page still works */ }
}

// ---- a guess at the machine from what this browser says (a guess: people often read on another computer) -----------
function glRenderer() {
  try {
    const canvas = document.createElement('canvas');
    const gl = canvas.getContext('webgl', { failIfMajorPerformanceCaveat: false });
    if (!gl) return '';
    const info = gl.getExtension('WEBGL_debug_renderer_info');
    const name = String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER) || '');
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return name;
  } catch { return ''; }
}
export async function guessMachine(nav = navigator) {
  const uad = nav.userAgentData;
  let platform = uad?.platform || '', arch = '';
  try {
    if (uad?.getHighEntropyValues) {
      const h = await uad.getHighEntropyValues(['architecture', 'platform']);
      platform = h.platform || platform;
      arch = h.architecture || '';
    }
  } catch { /* the browser declined: the platform string is enough */ }
  const p = `${platform} ${nav.platform || ''}`.toLowerCase(), ua = String(nav.userAgent || '').toLowerCase();
  if (/android|iphone|ipad|ios/.test(`${p} ${ua}`) || (/mac/.test(p) && nav.maxTouchPoints > 1)) return 'phone';
  if (/mac/.test(p)) return 'mac';   // the Mac Studio card (beta); the installer tells an Intel Mac it cannot install
  if (/win/.test(p)) return 'windows';
  if (/cros/.test(`${p} ${ua}`)) return null;
  if (/linux|x11/.test(`${p} ${ua}`)) {
    const gl = glRenderer();
    if (/nvidia/i.test(gl)) {
      const armish = arch === 'arm' || /aarch64|arm/.test(p);
      return /gb10/i.test(gl) || armish ? 'dgx-spark' : 'linux-nvidia';
    }
    return 'linux';
  }
  return null;
}
const GUESS_WORDS = {
  'dgx-spark': 'This looks like an NVIDIA DGX Spark.',
  'linux-nvidia': 'This looks like a Linux computer with an NVIDIA GPU.',
  linux: 'This looks like a Linux computer.',
  mac: 'This looks like a Mac.',
  windows: 'This looks like a Windows computer.',
};

// ---- the figure: the product's own pipeline (planner -> engine -> renderer -> player), with its gestures -------------
const reduceQuery = matchMedia('(prefers-reduced-motion: reduce)');
const INTENT = { condition: [], others: [], secondary: [], priority: 'foreground', interaction: [] };
// Each stage asks the planner for a real composition; dormant first, then more present, fully present at Awaken.
const LOOKS = Object.freeze({
  discover: { concept: 'resting', dim: true, vigor: 0.5, activity: 0, word: 'Not yet at home' },
  personalize: { concept: 'asking', dim: false, vigor: 0.7, activity: 0.1, word: 'Waiting for your choices' },
  prepare: { concept: 'researching', dim: false, vigor: 0.8, activity: 0.3, word: 'Looking things over' },
  install: { concept: 'construction', dim: false, vigor: 0.9, activity: 0.45, word: 'Building' },
  initialize: { concept: 'execution', dim: false, vigor: 0.95, activity: 0.5, word: 'Setting up' },
  awaken: { concept: 'present', dim: false, vigor: 1, activity: 0.25, word: 'Present' },
});
const host = document.getElementById('g-entity');
const wordEl = document.getElementById('g-word');
const svg = createSvg();
const renderer = new Renderer(svg, { halo: true });
const engine = new MotionEngine();
engine.reduced = reduceQuery.matches;
const player = new Player(engine, renderer);
const performer = new Performer(engine, { set: (fn, ms) => setTimeout(fn, ms), clear: (t) => clearTimeout(t) },
  () => { if (player.raf) player.mode = 'physics'; else player.start(); });
host.replaceChildren(svg);
let concept = null;
const figure = {
  host, engine, player, performer,
  get concept() { return concept; },
  show(stage, { gesture = null } = {}) {
    const look = LOOKS[stage];
    engine.dim = look.dim;
    engine.vigor = look.vigor;
    engine.activity = look.activity;
    if (look.concept !== concept) {
      const first = concept === null;
      concept = look.concept;
      const scene = plan({ ...INTENT, concept }, { size: 'expanded' });
      engine.setScene(scene, { t: performance.now() / 1000, instant: first });
      engine.eyeLimit = eyeLimiter(scene);
      if (!first) engine.pulse();          // the life layer's one ripple for a real change of stage
    }
    wordEl.textContent = look.word;
    host.setAttribute('aria-label', `Your Neuro agent's figure, an illustration of this step: ${look.word.toLowerCase()}`);
    if (engine.reduced) player.renderOnce(); else player.start();
    if (gesture) performer.play(gesture);  // ignored by the engine under reduced motion and while dim
  },
};
new IntersectionObserver((es) => { for (const e of es) player.setVisible(!document.hidden, e.isIntersecting); }, { rootMargin: '80px' }).observe(host);
document.addEventListener('visibilitychange', () => player.setVisible(!document.hidden, player.onscreen));
reduceQuery.addEventListener?.('change', () => {
  engine.reduced = reduceQuery.matches;
  if (engine.reduced) { performer.stop(); player.stop(); player.renderOnce(); } else player.start();
});
// the pointer is a real input: the eyes, then the body, turn toward it. The figure's box is measured once and again
// only after something moved it (a scroll, a resize, a change of stage), not on every move of the pointer.
let box = null;
const remeasure = () => { box = null; };
for (const type of ['scroll', 'resize']) addEventListener(type, remeasure, { passive: true });
addEventListener('transitionend', remeasure, { passive: true });
new ResizeObserver(remeasure).observe(host);
addEventListener('pointermove', (e) => {
  if (player.onscreen === false) return;
  box ??= host.getBoundingClientRect();
  const r = box;
  if (r.bottom < 0 || r.top > innerHeight || !r.width) return;
  const x = (e.clientX - (r.left + r.width / 2)) / (innerWidth / 2), y = (e.clientY - (r.top + r.height / 2)) / (innerHeight / 2);
  engine.look(Math.max(-1, Math.min(1, x)), Math.max(-1, Math.min(1, y)));
}, { passive: true });

// ---- the page -------------------------------------------------------------------------------------------------------
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const sections = STAGES.map((id) => document.getElementById(id));
const railItems = $$('.rail li');
const overBtn = document.getElementById('start-over');
let current = -1;

const supported = () => !!state.machine && MACHINES[state.machine].supported;
const installOf = () => (state.install ?? (state.machine && MACHINES[state.machine].supported ? MACHINES[state.machine].recommend : 'standard'));

function render() {
  const m = state.machine ? MACHINES[state.machine] : null;
  const install = installOf();
  const body = document.body;
  body.dataset.machine = state.machine ?? 'none';
  body.dataset.install = install;
  body.dataset.support = !m ? 'unknown' : m.supported ? 'yes' : 'no';
  // Personalize: the two choices
  for (const r of $$('input[name="machine"]')) r.checked = r.value === state.machine;
  for (const r of $$('input[name="install"]')) {
    r.checked = r.value === install;
    r.disabled = r.value === 'standard' && !!m && m.supported && !m.standard;
  }
  $('#why-standard').hidden = !(m && m.supported && !m.standard);
  $('#try-standard').hidden = !(m && m.supported && m.standard && m.recommend !== 'standard');
  $('#rec-standard').hidden = !(m?.recommend === 'standard');
  $('#rec-core').hidden = !(m?.recommend === 'core');
  $('#install-set').hidden = !!m && !m.supported;
  const notyet = $('#notyet');
  notyet.hidden = !(m && !m.supported);
  if (m && !m.supported) {
  }
  for (const c of $$('input[name="without"]')) c.checked = state.without.includes(c.value);
  const voice = $('input[name="without"][value="voice"]');
  voice.disabled = install === 'core';
  $('#w-voice-row').classList.toggle('off', install === 'core');
  const dirInput = $('#dir');
  if (document.activeElement !== dirInput) dirInput.value = state.dir;
  const problem = dirProblem(state.dir.trim());
  dirInput.setAttribute('aria-invalid', String(!!problem));
  const err = $('#dir-err');                 // a live region: said when the problem changes, not on every key
  if (err.textContent !== problem) err.textContent = problem;
  $('#yes').checked = state.yes;
  const next = $('#personalize-next');
  const ready = supported();
  next.hidden = !!m && !m.supported;
  if (ready) next.setAttribute('href', '#prepare'); else next.removeAttribute('href');
  next.setAttribute('aria-disabled', String(!ready));
  $('#personalize-hint').hidden = !!m;
  // the commands and the words that follow the choices
  const cmd = commands(state);               // the person's own pick, not the recommendation shown
  for (const [bind, text] of [['command', cmd.install], ['check', cmd.check], ['download', cmd.download], ['run', cmd.run]]) {
    for (const el of $$(`[data-bind="${bind}"]`)) setCommand(el, text);
  }
  for (const el of $$('[data-bind="machine-label"]')) el.textContent = m ? m.label : 'this computer';
  for (const el of $$('[data-bind="install-word"]')) el.textContent = install;
  const parts = [m ? `For ${m.label}${m.beta ? ' (beta)' : ''}` : 'For your machine', installWords(m)];
  const left = state.without.filter((p) => !(p === 'voice' && install === 'core'))
    .map((p) => ({ voice: 'voice', autonomy: 'research on its own', files: 'files' }[p]));
  if (left.length) parts.push(`without ${left.join(', ')}`);
  if (state.dir.trim() && !problem) parts.push(`in ${state.dir.trim()}`);
  if (state.yes) parts.push('no questions');
  for (const el of $$('[data-bind="summary"]')) el.textContent = parts.join(' · ');
  for (const el of $$('.yes-note')) el.hidden = !state.yes;
  $('#next-steps').classList.toggle('no-ask', state.yes);
  rail();
}

// The install in the summary: the person's own pick, or the installer's recommendation (it decides on the machine)
function installWords(m) {
  if (state.install === 'core') return 'Core install, as you chose';
  if (state.install === 'standard' && m?.recommend !== 'standard') return 'Standard install, as you chose: not run or measured on this kind of machine';
  if (installOf() === 'core') return 'Core install, as recommended here: the installer says why';
  return 'Standard install, if your machine can run it: the installer says which it chose and why';
}

// A command, drawn so that a line breaks only between its words, or after a slash of an address or a folder: never
// inside a flag
// such as --core. The text (what Copy takes) is exactly the command.
function setCommand(el, text) {
  if (el.dataset.text === text) return;
  el.dataset.text = text;
  const parts = [];
  // "| sh -s --" stays on one line: a break inside it would read as two commands
  const PIPE = new Set(['|', 'sh', '-s', '--']);
  const words = [];
  for (const w of text.split(' ')) {
    const last = words[words.length - 1];
    if (last?.startsWith('|') && PIPE.has(w) && !last.endsWith(' --')) words[words.length - 1] = `${last} ${w}`;
    else words.push(w);
  }
  words.forEach((word, i) => {
    if (i) parts.push(' ');
    const tok = document.createElement('span');
    tok.className = 'tok';
    if (word.includes('/')) {   // an address or a folder: it may break after a slash (no lookbehind: Safari < 16.4)
      word.split('/').forEach((piece, k, all) => {
        if (k) tok.append(document.createElement('wbr'));
        const text = k < all.length - 1 ? `${piece}/` : piece;
        if (text) tok.append(text);
      });
    } else tok.textContent = word;
    parts.push(tok);
  });
  el.replaceChildren(...parts);
}

function rail() {
  railItems.forEach((li, i) => {
    const a = li.querySelector('a');
    const open = (i <= state.reached || i === current) && (i <= 1 || supported());
    li.dataset.state = i === current ? 'current' : i < state.reached && open ? 'done' : open ? 'reached' : 'ahead';
    if (open) { a.setAttribute('href', `#${STAGES[i]}`); a.removeAttribute('aria-disabled'); } else { a.removeAttribute('href'); a.setAttribute('aria-disabled', 'true'); }
    if (i === current) a.setAttribute('aria-current', 'step'); else a.removeAttribute('aria-current');
    const what = i === current ? 'current stage' : li.dataset.state === 'done' ? 'done' : li.dataset.state === 'reached' ? 'reached' : 'not reached yet';
    a.setAttribute('aria-label', `${NAMES[i]}, ${what}`);
  });
  overBtn.hidden = !returning && state.reached === 0 && !state.picked;   // nothing of the person's own to clear yet
}

// Show one stage. `user`: the person moved here (focus goes to its heading, the figure gestures). The furthest stage
// reached grows one step at a time: an address that jumps ahead (a deep link to #awaken) marks nothing before it done.
function go(index, { user = false } = {}) {
  if (index < 0) index = 0;
  const forward = index > current;
  const was = current;
  current = index;
  if (index <= state.reached + 1) state.reached = Math.max(state.reached, index);
  remeasure();
  state.at = index;
  save();
  sections.forEach((s, i) => s.classList.toggle('enter', i === index && was !== -1 && !reduceQuery.matches));
  document.documentElement.dataset.at = STAGES[index];   // get.css shows this stage only
  document.body.dataset.stage = STAGES[index];
  document.body.dataset.level = String(index);
  document.title = `${NAMES[index]} · Get NeuroSF`;
  const gesture = !user ? null : index === 5 && forward ? 'wake' : forward ? 'perk' : null;
  figure.show(STAGES[index], { gesture });
  render();
  if (user) {
    scrollTo({ top: 0, behavior: 'instant' });
    document.getElementById(`${STAGES[index]}-h`).focus({ preventScroll: true });
  }
}

function fromHash() {
  const name = location.hash.slice(1);
  const i = STAGES.indexOf(name);
  return i;
}
addEventListener('hashchange', () => {
  const i = location.hash === '' ? 0 : fromHash();   // back to the page's own address: the first stage
  if (i >= 0 && i !== current) go(i, { user: true });
});

// ---- choices ----------------------------------------------------------------------------------------------------------
document.getElementById('machine-set').addEventListener('change', (e) => {
  if (e.target.name !== 'machine') return;
  state.machine = e.target.value;
  state.install = null;                                        // the recommendation for the machine chosen
  state.picked = true;
  save();
  render();
  performer.play('nod');                                       // the person's choice was taken on
});
document.getElementById('install-set').addEventListener('change', (e) => {
  const t = e.target;
  if (t.name === 'install') state.install = t.value;
  else if (t.name === 'without') state.without = PARTS.filter((p) => (p === t.value ? t.checked : state.without.includes(p)));
  else if (t.name === 'yes') state.yes = t.checked;
  else return;
  state.picked = true;
  save();
  render();
  if (t.name === 'install') performer.play('nod');
});
document.getElementById('dir').addEventListener('input', (e) => {
  state.dir = e.target.value.slice(0, 400);
  state.picked = true;
  save();
  render();
});
// a disabled Continue (no computer chosen yet) says why instead of doing nothing
document.getElementById('personalize-next').addEventListener('click', (e) => {
  if (!supported()) { e.preventDefault(); document.getElementById('personalize-hint').hidden = false; $('input[name="machine"]').focus(); }
});

// "?" beside a choice: a disclosure button (aria-expanded), never a hover-only tooltip
for (const b of $$('button.q')) {
  b.addEventListener('click', () => {
    const panel = document.getElementById(b.getAttribute('aria-controls'));
    const open = b.getAttribute('aria-expanded') !== 'true';
    b.setAttribute('aria-expanded', String(open));
    panel.hidden = !open;
  });
}

// ---- copy -------------------------------------------------------------------------------------------------------------
for (const b of $$('button.copy')) {
  b.addEventListener('click', async () => {
    const text = document.getElementById(b.dataset.copy).textContent.trim();
    const status = b.closest('.cmd').nextElementSibling;
    let ok = false;
    try { await navigator.clipboard.writeText(text); ok = true; } catch { /* no clipboard permission: select it instead */ }
    if (!ok) {
      const range = document.createRange();
      range.selectNodeContents(document.getElementById(b.dataset.copy));
      getSelection().removeAllRanges();
      getSelection().addRange(range);
    }
    status.textContent = ok ? 'Copied. Paste it into a terminal on your machine.' : 'Selected: press Ctrl+C (or ⌘C) to copy.';
    b.textContent = ok ? 'Copied' : 'Copy';
    clearTimeout(b.timer);
    b.timer = setTimeout(() => { status.textContent = ''; b.textContent = 'Copy'; }, 3200);
  });
}

// ---- welcome back, and starting over ------------------------------------------------------------------------------------
function startOver() {
  try { localStorage.removeItem(KEY); } catch { /* nothing kept */ }
  const guessed = state.guessed;
  state = fresh();
  state.guessed = guessed;
  returning = false;
  if (guessed && Object.hasOwn(MACHINES, guessed)) state.machine = guessed;
  document.getElementById('welcome').hidden = true;
  current = -1;
  if (location.hash !== '#discover') location.hash = '#discover'; else go(0, { user: true });
}
overBtn.addEventListener('click', startOver);
document.getElementById('welcome-over').addEventListener('click', startOver);

function welcome() {
  const box = document.getElementById('welcome');
  const at = Math.max(1, state.at || state.reached);
  const m = state.machine ? MACHINES[state.machine] : null;
  const with_ = m ? ` with ${m.label}${m.supported ? `, ${installOf()} install` : ''}` : '';
  document.getElementById('welcome-t').textContent = `You were at ${NAMES[at]}${with_}. Your choices are kept in this browser.`;
  const goLink = document.getElementById('welcome-go');
  goLink.setAttribute('href', `#${STAGES[at]}`);
  box.hidden = false;
}

// ---- theme choice (the product's own preference: follow system, light or dark) -------------------------------------------
const pref = document.getElementById('theme-pref');
pref.value = themePref();
pref.addEventListener('change', () => { if (THEME_PREFS.includes(pref.value)) setThemePref(pref.value); });

// ---- start ----------------------------------------------------------------------------------------------------------------
function start() {
  const i = fromHash();
  if (i < 0 && returning) welcome();
  go(Math.max(0, i));            // another address (#questions, #main) is left as it is: the browser goes there
  // the guess arrives a moment later (the browser's answer is asynchronous); it preselects only when nothing is chosen
  guessMachine().catch(() => null).then((guess) => {
    state.guessed = guess;
    const g = document.getElementById('guess');
    if (guess) {
      g.textContent = guess === 'phone'
        ? 'You seem to be on a phone or tablet. Choose the computer your Neuro agent will live on.'
        : `${GUESS_WORDS[guess]} A guess from this browser: if your Neuro agent will live on another computer, choose that one.`;
      g.hidden = false;
    }
    if (!state.machine && guess && Object.hasOwn(MACHINES, guess)) {
      state.machine = guess;      // preselected only: the install stays the installer's recommendation, no flag
      save();
    }
    render();
    document.documentElement.dataset.ready = 'true';   // read by the browser tests
  });
}
start();

// read by the browser tests (tests/e2e/test_get_e2e.py)
window.__get = {
  get state() { return structuredClone(state); }, get stage() { return STAGES[current]; }, figure,
  commands: () => commands(state), siteBase,
};
