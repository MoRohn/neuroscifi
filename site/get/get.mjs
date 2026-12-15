// The guided setup page (get/): one download for the computer this browser says it is on (get-boot.js picked it before
// first paint), a switch to choose another, and the steps in plain words. The page never talks to the machine (the
// GitHub Pages boundary): the installer's own window is the truthful progress surface, so nothing here pretends to
// follow it. Nothing is kept between visits.
// The figure is the product's own planner, motion engine, renderer and gestures (../app/, copied unchanged by
// scripts/site/build_site.py); here it is an illustration that answers the person's own clicks, and nothing else.
import { plan } from '../app/planner.mjs';
import { MotionEngine } from '../app/motion.mjs';
import { Renderer, Player, createSvg } from '../app/renderer.mjs';
import { Living } from '../app/living.mjs';
import { Performer, eyeLimiter } from '../app/behavior.mjs';
import { initTheme, setThemePref, themePref, THEME_PREFS } from '../app/theme.mjs';

document.documentElement.classList.add('js');   // get-boot.js has already done so before first paint
initTheme();

export const SYSTEMS = Object.freeze(['linux', 'mac', 'windows']);
const root = document.documentElement;
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => [...document.querySelectorAll(sel)];

// ---- the figure: the product's own pipeline (planner -> engine -> living body -> renderer), with its gestures -------------
const reduceQuery = matchMedia('(prefers-reduced-motion: reduce)');
const host = document.getElementById('g-entity');
const svg = createSvg();
const renderer = new Renderer(svg, { halo: true });
const engine = new MotionEngine();
engine.reduced = reduceQuery.matches;
engine.vigor = 0.85;
engine.activity = 0.2;
const player = new Player(engine, renderer);
const performer = new Performer(engine, { set: (fn, ms) => setTimeout(fn, ms), clear: (t) => clearTimeout(t) },
  () => { if (player.raf) player.mode = 'physics'; else player.start(); });
host.replaceChildren(svg);
const scene = plan({ concept: 'present', condition: [], others: [], secondary: [], priority: 'foreground', interaction: [] },
  { size: 'expanded' });
engine.setScene(scene, { t: performance.now() / 1000, instant: true });
engine.eyeLimit = eyeLimiter(scene);
const living = player.living = new Living(engine);
living.feel({ concept: 'present', activity: 'idle', condition: [], others: [], priority: 'idle', intensity: 0, taskId: null }, { scene });
if (engine.reduced) player.renderOnce(); else player.start();
const figure = { host, engine, player, performer, living, concept: 'present' };

new IntersectionObserver((es) => { for (const e of es) player.setVisible(!document.hidden, e.isIntersecting); }, { rootMargin: '80px' }).observe(host);
document.addEventListener('visibilitychange', () => player.setVisible(!document.hidden, player.onscreen));
reduceQuery.addEventListener?.('change', () => {
  engine.reduced = reduceQuery.matches;
  if (engine.reduced) { performer.stop(); player.stop(); player.renderOnce(); } else player.start();
});
// the pointer is a real input: the eyes, then the body, turn toward it. The figure's box is measured once and again
// only after something moved it (a scroll, a resize), not on every move of the pointer.
let box = null;
const remeasure = () => { box = null; };
for (const type of ['scroll', 'resize']) addEventListener(type, remeasure, { passive: true });
new ResizeObserver(remeasure).observe(host);
addEventListener('pointermove', (e) => {
  if (player.onscreen === false) return;
  box ??= host.getBoundingClientRect();
  const r = box;
  if (r.bottom < 0 || r.top > innerHeight || !r.width) return;
  const x = (e.clientX - (r.left + r.width / 2)) / (innerWidth / 2), y = (e.clientY - (r.top + r.height / 2)) / (innerHeight / 2);
  engine.look(Math.max(-1, Math.min(1, x)), Math.max(-1, Math.min(1, y)));
}, { passive: true });

// ---- the computer: what get-boot.js picked, or what the person chose ------------------------------------------------
const guess = root.dataset.guess;
function choose(os) {
  if (!SYSTEMS.includes(os)) return;
  root.dataset.os = os;
  for (const r of $$('input[name="os"]')) r.checked = r.value === os;
}
choose(SYSTEMS.includes(root.dataset.os) ? root.dataset.os : 'linux');
$('#phone-note').hidden = guess !== 'phone';
$('#os-switch').addEventListener('change', (e) => {
  if (e.target.name !== 'os') return;
  choose(e.target.value);
  performer.play('nod');                       // the person's choice was taken on
});
for (const a of $$('.btn-dl')) a.addEventListener('click', () => performer.play('perk'));

// ---- copy -------------------------------------------------------------------------------------------------------------
for (const b of $$('button.copy')) {
  b.addEventListener('click', async () => {
    const target = document.getElementById(b.dataset.copy);
    const text = target.textContent.trim();
    const status = b.closest('.cmd').nextElementSibling;
    let ok = false;
    try { await navigator.clipboard.writeText(text); ok = true; } catch { /* no clipboard permission: select it instead */ }
    if (!ok) {
      const range = document.createRange();
      range.selectNodeContents(target);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
    }
    status.textContent = ok ? 'Copied. Paste it into a terminal on your machine.' : 'Selected: press Ctrl+C (or ⌘C) to copy.';
    b.textContent = ok ? 'Copied' : 'Copy';
    clearTimeout(b.timer);
    b.timer = setTimeout(() => { status.textContent = ''; b.textContent = 'Copy'; }, 3200);
  });
}

// ---- theme choice (the product's own preference: follow system, light or dark) -------------------------------------------
const pref = document.getElementById('theme-pref');
pref.value = themePref();
pref.addEventListener('change', () => { if (THEME_PREFS.includes(pref.value)) setThemePref(pref.value); });

root.dataset.ready = 'true';   // read by the browser tests

// read by the browser tests (tests/e2e/test_get_e2e.py)
window.__get = { get os() { return root.dataset.os; }, guess, figure, choose };
