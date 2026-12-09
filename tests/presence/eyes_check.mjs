// The eye rule on drawn frames (docs/presence/MOTION_ENGINE.md §Behaviour engine): no eye's ink ever within 1.1 units
// of the outline as drawn at that moment. Measured on the frames the engine draws (its own display and its eye rule,
// motion.mjs _eyesOff), ink to ink (centre lines less the two half strokes, the outline closed), in every composition
// that draws eyes, at every size, at the motion's extremes (idle; full activity at the owner's highest intensity; and
// with the voice level at 1 as well), with every gesture at its peaks (alone and on lean-in toward three sides), the
// pointer at full reach in 72 directions, and the outline's flow and breath at the phases that bring it nearest the
// eyes. Also: the eyes ride with the body's own bob (working).
import assert from 'node:assert/strict';
import { plan } from '../../src/neuroscifi/presence/web/planner.mjs';
import { MotionEngine, RIG } from '../../src/neuroscifi/presence/web/motion.mjs';
import { STROKE, SIZES, INTENSITY_PREFS } from '../../src/neuroscifi/presence/web/contracts.mjs';
import { lineDistance } from '../../src/neuroscifi/presence/web/geometry.mjs';
import { CANONICAL_NAMES, SYSTEM_NAMES } from '../../src/neuroscifi/presence/web/canonical.mjs';
import { GESTURES, Performer, eyeLimiter, eyeRoom } from '../../src/neuroscifi/presence/web/behavior.mjs';

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; };
const FLOOR = 1.1;   // the rule (a literal here, not the module's constant)
const BASE = { condition: [], others: [], secondary: [], priority: 'foreground', interaction: [] };
const HIGH = Math.max(...Object.values(INTENSITY_PREFS));
const ENERGY = {
  idle: { activity: 0, vigor: 1, energy: 1, level: null },
  active: { activity: 1, vigor: HIGH, energy: HIGH, level: null },
  voice: { activity: 1, vigor: HIGH, energy: HIGH, level: 1 },
};

// ink room between the eyes and the outline on the frame drawn now; the outline's segments farther than 8 units from
// the eyes' box are left out (Infinity: nothing of it that near)
function room(e, scene) {
  const p = Array.from(e.slots.get('body').disp), B = [...p, p[0], p[1]], h = (w) => (STROKE[w] ?? STROKE.bold) / 2;
  const eyes = ['eyeL', 'eyeR'].map((n) => e.slots.get(n).disp);
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const q of eyes) for (let i = 0; i < q.length; i += 2) { x0 = Math.min(x0, q[i]); x1 = Math.max(x1, q[i]); y0 = Math.min(y0, q[i + 1]); y1 = Math.max(y1, q[i + 1]); }
  let r = Infinity;
  for (let j = 0; j + 3 < B.length; j += 2) {
    if (Math.max(B[j], B[j + 2]) < x0 - 8 || Math.min(B[j], B[j + 2]) > x1 + 8 || Math.max(B[j + 1], B[j + 3]) < y0 - 8 || Math.min(B[j + 1], B[j + 3]) > y1 + 8) continue;
    const sg = B.slice(j, j + 4);
    for (const [i, n] of ['eyeL', 'eyeR'].entries()) r = Math.min(r, lineDistance(eyes[i], sg) - h(scene.slots[n].width) - h(scene.slots.body.width));
  }
  return r;
}

// the rig at each gesture's peaks: each gesture played alone and on lean-in toward three sides (and lean-in alone);
// every frame where some channel is at its furthest either way is kept (to 0.01)
function peaks() {
  const scene = plan({ ...BASE, concept: 'present' }, { size: 'normal' }), out = new Map();
  for (const lean of [null, { x: 0, y: 1 }, { x: -0.7, y: 0.7 }, { x: 0.7, y: 0.7 }]) for (const g of [null, ...Object.keys(GESTURES)]) {
    if (!lean && !g) continue;
    const e = new MotionEngine();
    e.setScene(scene, { t: 0, instant: true });
    let now = 0, id = 0;
    const timers = new Map();
    const p = new Performer(e, { set: (fn, ms) => { timers.set(++id, { fn, at: now + ms }); return id; }, clear: (k) => timers.delete(k) });
    const tick = () => { now += 1000 / 60; for (const [k, t] of [...timers].sort((x, y) => x[1].at - y[1].at)) if (t.at <= now) { timers.delete(k); t.fn(); } e.step(1 / 60, now / 1000); };
    if (lean) { p.setPosture('lean-in', lean); for (let f = 0; f < 40; f++) tick(); }
    if (g) p.play(g);
    const ext = {};
    for (let f = 0; f < 60; f++) {
      tick();
      const st = Object.fromEntries(Object.keys(RIG).map((k) => [k, e.rig[k].v]));
      for (const k of Object.keys(RIG)) for (const s of [1, -1]) {
        const v = s * (st[k] - RIG[k].rest);
        if (v > 1e-3 && (!ext[k + s] || v > ext[k + s][0])) ext[k + s] = [v, st];
      }
    }
    for (const [, st] of Object.values(ext)) out.set(Object.values(st).map((v) => v.toFixed(2)).join(), st);
  }
  return [Object.fromEntries(Object.keys(RIG).map((k) => [k, RIG[k].rest])), ...out.values()];
}
const STATES = peaks();
ok(STATES.length > 30, `${STATES.length} rig states at the gestures' peaks`);

function sweep(concept, size, en) {
  const scene = plan({ ...BASE, concept }, { size });
  if (eyeRoom(scene) === null || scene.slots.eyeL.visible === false) return null;
  const e = new MotionEngine();
  Object.assign(e, en);
  e.setScene(scene, { t: 0, instant: true });
  e.eyeLimit = eyeLimiter(scene);
  for (let f = 0; f < 240; f++) e.step(1 / 60, f / 60);   // the life layer at its level (4 s)
  const env = e.env, S = ['body', 'eyeL', 'eyeR'].map((n) => e.slots.get(n));
  // the flow's phases and the breath that bring the outline nearest the resting eyes (an 8 x 8 x 8 x 4 search of the
  // display alone, before the engine's eye rule)
  const cand = [];
  env.gx = 0; env.gy = 0;
  for (let i = 0; i < 8; i++) for (let j = 0; j < 8; j++) for (let k = 0; k < 8; k++) for (let q = 0; q < 4; q++) {
    env.ph = [i * Math.PI / 4, j * Math.PI / 4, k * Math.PI / 4]; env.breath = Math.PI / 2 + q * Math.PI / 2;
    for (const s of S) e._display(s);
    cand.push([room(e, scene), [...env.ph], env.breath]);
  }
  cand.sort((x, y) => x[0] - y[0]);
  let least = Infinity, push = 0;
  for (let a = 0; a < 72; a++) {
    env.gx = Math.cos((Math.PI * a) / 36); env.gy = Math.sin((Math.PI * a) / 36);   // the pointer at full reach
    for (const st of STATES) {
      for (const k of Object.keys(RIG)) e.rig[k].v = st[k];
      for (const [, ph, br] of cand.slice(0, 2)) {
        env.ph = ph; env.breath = br;
        e.step(0, 4);   // the engine draws the frame (no time passes: the state set here is what it draws)
        least = Math.min(least, room(e, scene));
        push = Math.max(push, Math.hypot(e.eyePushX, e.eyePushY));
      }
    }
  }
  return { least, push };
}

const rows = {};
let n = 0, frames = 0;
const eyed = new Set();
for (const name of [...CANONICAL_NAMES, ...SYSTEM_NAMES]) for (const size of Object.keys(SIZES)) for (const [k, en] of Object.entries(ENERGY)) {
  const r = sweep(name, size, en);
  if (!r) continue;
  eyed.add(name);
  ok(r.least >= FLOOR, `${name} ${size} ${k}: an eye's ink ${r.least.toFixed(3)} from the outline as drawn`);
  const row = rows[name] ??= {};
  row[k] = Math.min(row[k] ?? Infinity, r.least);
  row[k + 'Push'] = Math.max(row[k + 'Push'] ?? 0, r.push);
  n++;
  frames += 72 * STATES.length * 2;
}
ok(eyed.size === 22 && !eyed.has('responding'), `the 22 compositions that draw eyes (${n} composition-size-energy sweeps, ${frames} drawn frames)`);
const fmt = (v) => (v === Infinity ? '>8' : v.toFixed(2));
console.log(`least ink room on drawn frames (idle / active / voice), and the most the eyes were moved off the outline:\n${
  ['present', 'asking', 'waiting', 'recovering', 'error', 'reading', 'ideation', 'working', 'exploring', 'resting', 'disconnected']
    .map((c) => `  ${c}: ${fmt(rows[c].idle)} / ${fmt(rows[c].active)} / ${fmt(rows[c].voice)}; moved ${rows[c].idlePush.toFixed(2)} / ${rows[c].activePush.toFixed(2)} / ${rows[c].voicePush.toFixed(2)}`).join('\n')}`);

{
  // the eyes ride with the body's own bob (working): their targets move with the body's, so the bob never moves the
  // outline across them
  const scene = plan({ ...BASE, concept: 'working' }, { size: 'normal' });
  const e = new MotionEngine();
  e.energy = HIGH;
  e.setScene(scene, { t: 0, instant: true });
  let most = 0, apart = 0;
  for (let f = 1; f < 200; f++) {
    e.step(1 / 60, f / 60);
    const dy = (s) => s.target[1] - s.base[1], B = e.slots.get('body');
    most = Math.max(most, Math.abs(dy(B)));
    for (const k of ['eyeL', 'eyeR']) apart = Math.max(apart, Math.abs(dy(e.slots.get(k)) - dy(B)));
  }
  ok(most > 1 && apart < 1e-9, `working: the body bobs ${most.toFixed(2)} units and the eyes with it (${apart})`);
}
{
  // without the rule the frames break it: the same sweep with the engine's eye rule off finds the outline within 1.1
  const scene = plan({ ...BASE, concept: 'present' }, { size: 'normal' });
  const e = new MotionEngine();
  Object.assign(e, ENERGY.active);
  e.setScene(scene, { t: 0, instant: true });
  e.eyeLimit = Object.assign(eyeLimiter(scene), { floor: 0 });
  let least = Infinity;
  for (let f = 0; f < 600; f++) { e.step(1 / 60, f / 60); least = Math.min(least, room(e, scene)); }
  ok(least < FLOOR, `present, full activity, the engine's rule off: ${least.toFixed(2)} (the rule is what keeps 1.1)`);
}
console.log(`presence eye checks passed: ${checks}`);
