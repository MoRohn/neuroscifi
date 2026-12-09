// The motion engine's four LIVING mechanisms under node (docs/presence/MOTION_ENGINE.md): unchanged slots keep their
// life across a re-plan; per-slot springs with a start delay by role (overlapping action); the pose rig and its hard
// limits; objects that move with the body. Also: reduced motion draws the same static geometry as before them, and
// the same inputs give the same frames. Run by tests/presence/test_motion_js.py.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import * as g from '../../src/neuroscifi/presence/web/geometry.mjs';
import { plan, finalize } from '../../src/neuroscifi/presence/web/planner.mjs';
import { composition, eyeMarks, presentBody, CANONICAL_NAMES, SYSTEM_NAMES } from '../../src/neuroscifi/presence/web/canonical.mjs';
import { TEMPLATES } from '../../src/neuroscifi/presence/web/composer.mjs';
import { validateScene } from '../../src/neuroscifi/presence/web/validator.mjs';
import { MotionEngine, ROLES, RIG, RIG_TRAVEL, RIG_EYE_TRAVEL, roleOf, slotKey } from '../../src/neuroscifi/presence/web/motion.mjs';
import { BUDGET, HOLDABLE, SIZES } from '../../src/neuroscifi/presence/web/contracts.mjs';

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; if (process.env.NSF_VERBOSE) console.log(msg); };
const base = { condition: [], others: [], secondary: [], priority: 'foreground', interaction: [] };
const scene = (concept, extra = {}, size = 'normal') => plan({ ...base, ...extra, concept }, { size });
const dt = 1 / 60;
const engine = (s, { reduced = false } = {}) => {
  const e = new MotionEngine();
  e.reduced = reduced;
  e.setScene(s, { t: 0, instant: true });
  e.step(dt, 0);
  return e;
};
const run = (e, from, seconds, h = dt, each = null) => {
  let t = from;
  for (let f = 0; f < Math.round(seconds / h); f++) { each?.(e, t); e.step(h, t += h); }
  return t;
};
const maxAbsDiff = (a, b) => { let m = 0; for (let i = 0; i < a.length; i++) m = Math.max(m, Math.abs(a[i] - b[i])); return m; };
const draw = (e, name) => Float64Array.from(e.view(e.slots.get(name)));

// ---- 1. unchanged slots keep their life ---------------------------------------------------------------------------
{
  // the gears spin; a question arriving (overlay m5, a3) and a size change re-plan the scene, the gears go on
  const e = engine(scene('execution'));
  let t = run(e, 0, 2);
  const gear = e.slots.get('m0'), small = e.slots.get('m2');
  const before = { phase: gear.animState[0].phase, phase2: small.animState[0].phase, base: gear.base, born: gear.bornAt, key: gear.key };
  ok(before.phase > 0.5 && Math.abs(before.phase2) > 0.5, `the gears have turned (${before.phase.toFixed(2)} rad)`);
  e.setScene(scene('execution', { condition: ['awaiting_permission'] }), { t });
  ok(gear.animState[0].phase === before.phase && small.animState[0].phase === before.phase2, 'a re-plan that adds an overlay keeps the spin phase');
  ok(gear.base === before.base && gear.bornAt === before.born && gear.key === before.key && !gear.pending, 'and the alignment, the decay clock and the definition');
  ok(e.slots.get('m5').pending || e.slots.get('m5').key, 'the overlay itself arrives');
  t = run(e, t, 0.5);
  ok(gear.animState[0].phase > before.phase, 'the spin carries on from where it was');
  const p1 = gear.animState[0].phase;
  e.setScene(scene('execution', { condition: ['awaiting_permission'] }, 'compact'), { t });
  ok(gear.animState[0].phase === p1 && gear.base === before.base, 'a size change keeps the phase of the slots it still shows');
  // a changed definition does restart: another composition puts a new shape in the gear's slot
  e.setScene(scene('thinking'), { t });
  t = run(e, t, 0.1);
  ok(gear.key !== before.key && gear.bornAt > before.born, 'a slot whose definition changed takes the new one');
}
{
  // the resting "z" decays over 12 s once: a re-plan 30 s in does not start it again
  const e = engine(scene('resting'));
  const z = e.slots.get('a0');
  let t = run(e, 0, 30);
  const born = z.bornAt, key = z.key;
  e.setScene(scene('resting', { condition: ['network_degraded'] }), { t });
  ok(z.bornAt === born && z.key === key && !z.pending, `the decay age of an untouched slot stays (born at ${born})`);
  let bob = 0;   // what the z's target does after the re-plan: its bob has decayed by 30 s, not by 0 s
  t = run(e, t, 0.5, dt, () => { for (let i = 1; i < z.target.length; i += 2) bob = Math.max(bob, Math.abs(z.target[i] - z.base[i])); });
  ok(bob <= 2.2 * Math.exp(-30 / 12) + 1e-9, `the z goes on decaying where it was (bob ${bob.toFixed(3)} units, not ${(2.2 * Math.exp(-0.5 / 12)).toFixed(2)})`);
  e.setScene(scene('resting', { condition: ['network_degraded'] }, 'compact'), { t });
  ok(z.bornAt === born, 'also across a size change');
  t = run(e, t, 56 - t);
  ok(!e.hasContinuousMotion(t), 'the decay ends 12 s × ln 100 after the slot took its definition, not after the last re-plan');
  // the shared clock would still have counted 26 s: the z would still bob
  const ageFromReplan = t - 30;
  ok(Math.exp(-ageFromReplan / 12) > 0.01, 'a clock shared with the scene would not have decayed yet (the case this guards)');
  // and every slot keeps its own clock: a new slot that arrives decays from its own start
  const e2 = engine(scene('present'));
  let t2 = run(e2, 0, 20);
  e2.setScene(scene('resting'), { t: t2 });
  t2 = run(e2, t2, 1);
  ok(e2.slots.get('a0').bornAt > 19 && e2.hasContinuousMotion(t2), 'a slot that arrives later decays from its own start');
}

// ---- 2. per-slot springs and start delays by role -----------------------------------------------------------------
const ORDER = ['eyes', 'body', 'held', 'standing', 'spark'];
for (let i = 1; i < ORDER.length; i++) ok(ROLES[ORDER[i]].delay > ROLES[ORDER[i - 1]].delay, `${ORDER[i]} starts after ${ORDER[i - 1]}`);
ok(ROLES.eyes.delay === 0 && ROLES.spark.delay < 0.2, `the whole stagger is under 200 ms (${ROLES.spark.delay * 1000} ms)`);
ok(Object.values(ROLES).every((r) => r.delay >= 0.02 || r.delay === 0), 'delays in tens of milliseconds');
ok(Object.values(ROLES).every((r) => r.stiffness >= ROLES.spark.stiffness) && ROLES.spark.damping >= ROLES.body.damping, 'the sparks are the softest');
ok(roleOf('eyeL') === 'eyes' && roleOf('body') === 'body' && roleOf('m0') === 'standing' && roleOf('ground') === 'standing'
  && roleOf('a2') === 'spark' && roleOf('m2', ['m2']) === 'held' && roleOf('a1', ['a1']) === 'held' && roleOf('ground', ['ground']) === 'standing'
  && roleOf('body', ['body']) === 'body', 'roles from the slot name and the composition');

// a scene that holds a mark: the creature with an object it holds (m0) and one that stands (m1), a spark (a0)
const heldComp = (held = ['m0']) => ({ id: 'held-test', tier: 'A', breathe: true, held, slots: {
  body: { shape: presentBody(), tone: 'ink', width: 'bold', fill: false, dash: false, anims: [] },
  ...eyeMarks('open', 58.5, 45.5),
  m0: { shape: eyeMarks('open', 58.5, 45.5).eyeL.shape, tone: 'ink', width: 'bold', fill: false, dash: false, anims: [] },
  m1: { shape: eyeMarks('open', 58.5, 45.5).eyeL.shape, tone: 'ink', width: 'bold', fill: false, dash: false, anims: [] },
  a0: { shape: g.line(80, 10, 86, 4), tone: 'purple', width: 'bold', fill: false, dash: false, anims: [] },
  ground: { shape: g.line(10, 88, 90, 88), tone: 'ink', width: 'bold', fill: false, dash: false, anims: [] } } });
const moved = (c) => ({ ...c, slots: Object.fromEntries(Object.entries(c.slots).map(([k, s]) => [k, { ...s, shape: g.transform(s.shape, { dx: -14, dy: 6 }) }])) });
{
  const e = engine(finalize(heldComp()));
  let t = run(e, 0, 1);
  const t0 = t;
  const commitAt = {};
  const keys = Object.fromEntries([...e.slots].map(([n, s]) => [n, s.key]));
  e.setScene(finalize(moved(heldComp())), { t: t0 });
  for (const [n, s] of e.slots) if (s.key !== keys[n]) commitAt[n] = 0;
  let maxJump = 0, maxDv = 0;
  const from = Object.fromEntries(['eyeL', 'body', 'a0'].map((n) => [n, e.slots.get(n).pos[0]])), rise = {};
  const h = 1 / 240;
  for (let f = 0; f < 0.6 / h; f++) {
    const p0 = new Map([...e.slots].filter(([, s]) => s.pos).map(([n, s]) => [n, [Float64Array.from(s.pos), Float64Array.from(s.vel)]]));
    e.step(h, t += h);
    for (const [n, s] of e.slots) {
      if (commitAt[n] === undefined && s.key !== keys[n]) commitAt[n] = t - t0;
      if (n in from && rise[n] === undefined && commitAt[n] !== undefined && Math.abs(s.pos[0] - from[n]) >= 0.9 * 14) rise[n] = t - t0 - commitAt[n];
      const was = p0.get(n);
      if (was && s.pos) { maxJump = Math.max(maxJump, maxAbsDiff(was[0], s.pos)); maxDv = Math.max(maxDv, maxAbsDiff(was[1], s.vel)); }
    }
  }
  ok(commitAt.eyeL === 0 && commitAt.eyeR === 0, 'the eyes start at once');
  const at = (role) => Math.max(...Object.entries(commitAt).filter(([n]) => e.slots.get(n).role === role).map(([, v]) => v));
  const first = (role) => Math.min(...Object.entries(commitAt).filter(([n]) => e.slots.get(n).role === role).map(([, v]) => v));
  for (let i = 1; i < ORDER.length; i++) ok(first(ORDER[i]) > at(ORDER[i - 1]), `${ORDER[i]} starts after ${ORDER[i - 1]} (${(first(ORDER[i]) * 1000).toFixed(0)} ms)`);
  for (const role of ORDER) ok(Math.abs(at(role) - ROLES[role].delay) <= h + 1e-9, `${role} starts after its own delay`);
  ok(Math.max(...Object.values(commitAt)) < 0.2, 'every slot has started within 200 ms');
  ok(maxJump <= BUDGET.maxVelocity * h + 1e-9, `no snapping: per-step displacement ${maxJump.toFixed(3)} <= ${(BUDGET.maxVelocity * h).toFixed(3)}`);
  ok(maxDv <= BUDGET.maxAcceleration * h + 1e-9, `velocity carries through a delayed start (per-step change ${maxDv.toFixed(1)})`);
  ok(e.maxSpeed <= BUDGET.maxVelocity + 1e-9, 'the velocity limit holds');
  ok(e.slots.get('m0').k === ROLES.held.stiffness && e.slots.get('a0').k === ROLES.spark.stiffness && e.slots.get('body').k === ROLES.body.stiffness, 'each slot has its role\'s spring');
  ok(rise.a0 > rise.body * 1.1 && rise.eyeL < rise.body, `and moves on it: 90 % of the same move in ${(rise.eyeL * 1000).toFixed(0)} ms (eyes), ${(rise.body * 1000).toFixed(0)} ms (body), ${(rise.a0 * 1000).toFixed(0)} ms (spark), counted from each start`);
  let n = 0;
  while (e.step(dt, t += dt) && n < 600) n++;
  ok(n < 120, `and the change settles within 2 s (${(n * dt).toFixed(2)} s)`);
}

// a mark waiting to start whose role changes inside the delay (the same new shape, now held): it starts with the
// newer role, not the one it was waiting with (motion.mjs setScene: the pending role follows the latest scene)
{
  const e = engine(finalize(heldComp([])));
  let t = run(e, 0, 1);
  const shift = (c) => ({ ...c, slots: { ...c.slots, m0: { ...c.slots.m0, shape: g.transform(c.slots.m0.shape, { dx: -10, dy: 4 }) } } });
  e.setScene(finalize(shift(heldComp([]))), { t });
  ok(e.slots.get('m0').pending?.role === 'standing', 'a new shape, not held: it waits as a standing mark');
  e.setScene(finalize(shift(heldComp(['m0']))), { t: t + 0.01 });
  ok(e.slots.get('m0').pending?.role === 'held', 'the same shape held, inside the delay: it waits as a held mark');
  t = run(e, t + 0.01, 0.4);
  ok(!e.slots.get('m0').pending && e.slots.get('m0').role === 'held' && e.slots.get('m0').k === ROLES.held.stiffness,
    'after the start the mark is held, on the held spring');
}

// ---- 3. interruption during a delay -------------------------------------------------------------------------------
{
  const A = finalize(heldComp()), B = finalize(moved(heldComp())), C = finalize(moved(moved(heldComp())));
  const e = engine(A);
  let t = run(e, 0, 0.5);
  e.setScene(B, { t });
  const tB = t;
  t = run(e, t, 0.2);                                       // everything moves towards B
  const spark = e.slots.get('a0');
  e.setScene(A, { t });
  const tA = t;
  const goAt = spark.goAt;
  ok(spark.pending && spark.pending.key === slotKey(A.slots.a0) && Math.abs(goAt - (tA + ROLES.spark.delay)) < 1e-9, 'a change back waits for the spark\'s delay');
  const vel0 = Float64Array.from(spark.vel), pos0 = Float64Array.from(spark.pos), base0 = spark.base;
  e.step(dt, t += dt);
  ok(spark.base === base0 && maxAbsDiff(pos0, spark.pos) > 0.05, 'during its delay the spark keeps moving on its old target: the delay holds the start, not the position');
  ok(maxAbsDiff(vel0, spark.vel) <= BUDGET.maxAcceleration * dt + 1e-9, 'and its velocity carries on');
  e.setScene(C, { t });                                     // a newer scene inside the delay
  ok(spark.goAt === goAt && spark.pending.key === slotKey(C.slots.a0), 'a newer scene inside the delay replaces what waits and never starts later');
  let maxJump = 0, maxDv = 0;
  for (let f = 0; f < 30; f++) {
    const p = Float64Array.from(spark.pos), v = Float64Array.from(spark.vel);
    e.step(dt, t += dt);
    maxJump = Math.max(maxJump, maxAbsDiff(p, spark.pos));
    maxDv = Math.max(maxDv, maxAbsDiff(v, spark.vel));
  }
  ok(maxDv <= BUDGET.maxAcceleration * dt + 1e-9 && maxDv > 0, `its velocity carries through its start (per-frame change ${maxDv.toFixed(1)})`);
  ok(spark.key === slotKey(C.slots.a0) && spark.bornAt <= goAt + dt + 1e-9, 'the spark takes the newest definition at its first start');
  ok(maxJump <= BUDGET.maxVelocity * dt + 1e-9, `no jump through the interruption (${maxJump.toFixed(2)} per frame)`);
  // a spark already moving fast when its next definition starts keeps its speed: the start changes the target only
  {
    const far = (c) => moved(moved(moved(c)));
    const f = engine(A);
    let tf = run(f, 0, 0.5);
    f.setScene(finalize(far(heldComp())), { t: tf });
    tf = run(f, tf, 0.3);
    const s2 = f.slots.get('a0');
    f.setScene(finalize(moved(far(heldComp()))), { t: tf });
    const h = 1 / 240, norm = (v) => Math.hypot(...v);
    let before = norm(s2.vel), after = null, dv = 0;
    for (let k = 0; k < 0.2 / h && after === null; k++) {
      const v = Float64Array.from(s2.vel), waiting = !!s2.pending;
      f.step(h, tf += h);
      dv = Math.max(dv, maxAbsDiff(v, s2.vel));
      if (waiting && !s2.pending) { before = norm(v); after = norm(s2.vel); }
    }
    ok(before > 100 && after > 0.9 * before && dv <= BUDGET.maxAcceleration * h + 1e-9, `a moving spark keeps its speed through its start (${before.toFixed(0)} -> ${after.toFixed(0)})`);
  }
  // a change that comes back to the committed definition inside the delay cancels what waited
  e.setScene(B, { t });
  ok(spark.pending, 'waiting for B');
  e.setScene(C, { t: t + 0.01 });
  ok(!spark.pending && spark.key === slotKey(C.slots.a0), 'back to the definition it has: nothing waits, nothing restarts');
  ok(tB < tA, 'order of the scenes');
  // instant and reduced motion never wait
  const i = engine(A);
  i.setScene(C, { t: 1, instant: true });
  ok([...i.slots.values()].every((s) => !s.pending), 'instant: no delay');
  const r = engine(A, { reduced: true });
  r.setScene(C, { t: 1 });
  ok([...r.slots.values()].every((s) => !s.pending), 'reduced motion: no delay');
}

// ---- 4. the pose rig ----------------------------------------------------------------------------------------------
const bodyPts = (e) => draw(e, 'body');
const pair = (setup, seconds = 2, concept = 'present', vigor = 1) => {   // two engines with the same inputs, one posed
  const mk = () => { const e = engine(scene(concept)); e.vigor = vigor; return e; };
  const a = mk(), b = mk();
  setup(b);
  let t = 0;
  for (let f = 0; f < seconds / dt; f++) { a.step(dt, t + dt); b.step(dt, t += dt); }
  return [a, b];
};
{
  const [, e] = pair((en) => en.pose({ shiftX: 50, shiftY: -50, lean: 40, squash: 1, eyeX: 9, eyeY: 9, eyeOpen: 7, eyeWide: 3 }));
  const r = e.rigState();
  ok(Math.hypot(r.shiftX.target, r.shiftY.target) <= RIG_TRAVEL + 1e-9 && Math.hypot(r.shiftX.value, r.shiftY.value) <= RIG_TRAVEL + 1e-9, `travel within ${RIG_TRAVEL} units`);
  ok(Math.abs(r.lean.value) <= 8 && Math.abs(r.lean.value) > 7.9, `lean within 8° (${r.lean.value.toFixed(2)})`);
  const q = r.squash.value;
  ok(Math.abs(q) <= 0.08 && Math.abs(1 / (1 + q) - 1) <= 0.08 && q > 0.07, `scale within ±8 % (x ${(1 + q).toFixed(3)}, y ${(1 / (1 + q)).toFixed(3)})`);
  ok(Math.hypot(r.eyeX.value, r.eyeY.value) <= RIG_EYE_TRAVEL + 1e-9 && r.eyeOpen.value <= 1 && r.eyeWide.value <= 0.25, 'eye channels within their limits');
  const [, s] = pair((en) => en.pose({ squash: -5, lean: -40 }));
  ok(s.rigState().squash.value >= -0.074 - 1e-12 && 1 / (1 + s.rigState().squash.value) <= 1.08 && s.rigState().lean.value >= -8, 'and on the other side');
  for (const [name, c] of Object.entries(RIG)) ok(c.lo <= c.rest && c.rest <= c.hi && c.vmax > 0, `${name}: rest inside its limits`);
}
{
  // the hard limits hold on EVERY frame, overshoot included: each channel alone and all together are thrown from one
  // extreme to the other (out-of-range, non-finite and huge targets), and the largest value of any frame is checked
  const peak = (moves, seconds = 1.2) => {
    const e = engine(scene('present'));
    const m = { shift: 0, eye: 0, finite: true, targets: true };
    for (const name of Object.keys(RIG)) m[name] = [Infinity, -Infinity];
    let t = 0;
    for (const move of moves) {
      e.pose(move);
      for (let f = 0; f < seconds / dt; f++) {
        e.step(dt, t += dt);
        const r = e.rigState();
        for (const name of Object.keys(RIG)) { m[name][0] = Math.min(m[name][0], r[name].value); m[name][1] = Math.max(m[name][1], r[name].value); }
        m.shift = Math.max(m.shift, Math.hypot(r.shiftX.value, r.shiftY.value));
        m.eye = Math.max(m.eye, Math.hypot(r.eyeX.value, r.eyeY.value));
        m.finite &&= Object.values(r).every((c) => Number.isFinite(c.value) && Number.isFinite(c.target));
        m.targets &&= Object.entries(r).every(([k, c]) => c.target >= RIG[k].lo && c.target <= RIG[k].hi)
          && Math.hypot(r.shiftX.target, r.shiftY.target) <= RIG_TRAVEL + EPS && Math.hypot(r.eyeX.target, r.eyeY.target) <= RIG_EYE_TRAVEL + EPS;
      }
    }
    return m;
  };
  const EPS = 1e-12;
  const inside = (m, name) => m[name][0] >= RIG[name].lo - EPS && m[name][1] <= RIG[name].hi + EPS;
  for (const [name, c] of Object.entries(RIG)) {
    const big = 1e9 * (c.hi - c.lo);
    const m = peak([{ [name]: -big }, { [name]: big }, { [name]: -1e300 }, { [name]: NaN }, { [name]: Infinity }, { [name]: -Infinity }, { [name]: 3 * c.hi }]);
    ok(m.finite && m.targets, `${name} alone: every value and target stays finite, every target inside the limits`);
    ok(inside(m, name), `${name} alone: within ${c.lo}..${c.hi} on every frame (reached ${m[name][0].toFixed(4)}..${m[name][1].toFixed(4)})`);
    ok(m[name][1] - m[name][0] > 0.9 * (c.hi - c.lo), `${name} alone: the test drove it across its range`);
  }
  const all = (sign) => ({ shiftX: 99 * sign, shiftY: 99 * sign, lean: 40 * sign, squash: 5 * sign, eyeX: 9 * sign, eyeY: 9 * sign,
    eyeOpen: sign > 0 ? 9 : -9, eyeWide: 9 * sign });
  const m = peak([all(-1), all(1), all(-1), all(1)]);
  ok(m.finite && m.targets, 'all channels together: every value and target stays finite, every target inside the limits');
  for (const name of Object.keys(RIG)) ok(inside(m, name), `all channels together: ${name} within its limits on every frame`);
  ok(m.shift <= RIG_TRAVEL + EPS && m.shift > RIG_TRAVEL - 0.05, `travel within ${RIG_TRAVEL} units on every frame (reached ${m.shift.toFixed(4)})`);
  ok(m.eye <= RIG_EYE_TRAVEL + EPS && m.eye > RIG_EYE_TRAVEL - 0.05, `eye travel within ${RIG_EYE_TRAVEL} units on every frame (reached ${m.eye.toFixed(4)})`);
  ok(m.lean[1] <= 8 + EPS && m.lean[0] >= -8 - EPS && Math.abs(1 / (1 + m.squash[0]) - 1) <= 0.08 && Math.abs(1 + m.squash[1] - 1) <= 0.08,
    `lean within ±8° and scale within ±8 % on every frame (y scale up to ${(1 / (1 + m.squash[0])).toFixed(4)})`);
}
{
  // the rig's own part of what is drawn: shift + (scale + lean) about the ground contact
  const [a, b] = pair((en) => en.pose({ shiftX: 8, shiftY: 0, lean: 8, squash: 0.074 }), 2, 'present', 0);
  const p = bodyPts(a), q = bodyPts(b), ax = b.env.ax, ay = b.env.ay;
  let worst = 0;
  for (let i = 0; i < p.length; i += 2) {
    const d = Math.hypot(q[i] - p[i], q[i + 1] - p[i + 1]), r = Math.hypot(p[i] - ax, p[i + 1] - ay);
    worst = Math.max(worst, d - (RIG_TRAVEL + 0.22 * r));
  }
  ok(worst <= 1e-9, 'the rig moves a point by at most 8 + 0.22 × its distance from the ground contact');
  // squash keeps the area (within 3 %) and stays within ±8 % in each direction
  for (const sq of [0.074, -0.074]) {
    const [u, w] = pair((en) => en.pose({ squash: sq }), 2, 'present', 0);
    const A0 = Math.abs(g.area(bodyPts(u))), A1 = Math.abs(g.area(bodyPts(w)));
    ok(Math.abs(A1 / A0 - 1) < 0.03, `squash ${sq}: the area kept (${((A1 / A0 - 1) * 100).toFixed(2)} %)`);
    const [x0, y0, x1, y1] = g.bbox(bodyPts(u)), [X0, Y0, X1, Y1] = g.bbox(bodyPts(w));
    ok(Math.abs((X1 - X0) / (x1 - x0) - 1) <= 0.08 + 1e-9 && Math.abs((Y1 - Y0) / (y1 - y0) - 1) <= 0.08 + 1e-9, `squash ${sq}: scale within ±8 %`);
  }
  // lean is a rotation about the ground contact, within 8°
  const [u, w] = pair((en) => en.pose({ lean: 8 }), 2, 'present', 0);
  const p0 = bodyPts(u), p1 = bodyPts(w);
  let maxAng = 0;
  for (let i = 0; i < p0.length; i += 2) {
    const a0 = Math.atan2(p0[i + 1] - w.env.ay, p0[i] - w.env.ax), a1 = Math.atan2(p1[i + 1] - w.env.ay, p1[i] - w.env.ax);
    maxAng = Math.max(maxAng, Math.abs(Math.atan2(Math.sin(a1 - a0), Math.cos(a1 - a0))) * 180 / Math.PI);
  }
  ok(maxAng <= 8 + 1e-6 && maxAng > 7.9, `lean turns the body by ${maxAng.toFixed(2)}° at most`);
  // standing objects and the ground do not take the rig
  const [sa, sb] = pair((en) => en.pose({ lean: 8, shiftX: 8, squash: 0.07 }), 2, 'reading');
  ok(maxAbsDiff(draw(sa, 'ground'), draw(sb, 'ground')) === 0 && maxAbsDiff(draw(sa, 'm0'), draw(sb, 'm0')) === 0 && maxAbsDiff(draw(sa, 'a0'), draw(sb, 'a0')) === 0,
    'standing objects, sparks and the ground do not take the rig');
  ok(maxAbsDiff(draw(sa, 'eyeL'), draw(sb, 'eyeL')) > 1 && maxAbsDiff(draw(sa, 'body'), draw(sb, 'body')) > 1, 'the body and the eyes do');
  // the eye channels move the eyes only
  const [ea, eb] = pair((en) => en.pose({ eyeOpen: 0, eyeX: 2 }));
  ok(maxAbsDiff(draw(ea, 'body'), draw(eb, 'body')) === 0, 'eye channels leave the body alone');
  const [ey0, ey1] = [g.bbox(draw(eb, 'eyeL')), g.bbox(draw(ea, 'eyeL'))];
  ok(ey0[3] - ey0[1] < 0.01 && ey1[3] - ey1[1] > 3, 'eyeOpen 0 shuts the eyes');
}
{
  // release: a held pose eases back to rest when its hold runs out, never snapping
  const e = engine(scene('present'));
  e.pose({ lean: 6, squash: 0.05 }, { hold: 0.4 });
  let t = 0, maxDl = 0, maxDq = 0, prev = e.rigState();
  const trace = [];
  for (let f = 0; f < 150; f++) {
    e.step(dt, t += dt);
    const r = e.rigState();
    maxDl = Math.max(maxDl, Math.abs(r.lean.value - prev.lean.value)); maxDq = Math.max(maxDq, Math.abs(r.squash.value - prev.squash.value));
    trace.push(r); prev = r;
  }
  ok(trace[15].lean.target === 6 && trace[30].lean.target === 0, 'the targets are held for the hold, then released');
  ok(Math.max(...trace.slice(0, 24).map((r) => r.lean.value)) > 5.5, 'the pose is reached while held');
  ok(Math.abs(trace.at(-1).lean.value) < 0.01 && Math.abs(trace.at(-1).squash.value) < 1e-4, 'and eases back to rest');
  ok(maxDl <= RIG.lean.vmax * dt + 1e-9 && maxDq <= RIG.squash.vmax * dt + 1e-9, 'no channel changes faster than its limit');
  e.pose({ lean: 5 });
  run(e, t, 1);
  ok(e.rigState().lean.value > 4.9, 'without a hold the pose stays');
  e.relax();
  run(e, t + 1, 2);
  ok(e.rigState().lean.value === 0 && !e.rigOn, 'relax() brings every channel back to rest, and the rig then costs nothing');
}
{
  // off under reduced motion and while dim
  const r = engine(scene('present'), { reduced: true });
  ok(r.pose({ lean: 5 }) === false && r.rigState().lean.target === 0, 'reduced motion: a pose is ignored, not stored');
  run(r, 0, 0.5);
  ok(r.view(r.slots.get('body')) === r.slots.get('body').pos, 'reduced motion: the physics is drawn');
  const d = engine(scene('present'));
  d.dim = true;
  ok(d.pose({ lean: 5 }) === false, 'dim: a pose is ignored');
  const e = engine(scene('present'));
  e.pose({ lean: 8, shiftY: -6 });
  let t = run(e, 0, 1);
  e.dim = true;
  const l0 = e.rigState().lean.value;
  e.step(dt, t += dt);
  const l1 = e.rigState().lean.value;
  ok(l0 > 7.9 && l1 < l0 && l0 - l1 <= RIG.lean.vmax * dt + 1e-9, 'going dim eases the rig back, without a jump');
  run(e, t, 2);
  ok(e.rigState().lean.value === 0 && e.rigState().shiftY.value === 0, 'and leaves it at rest');
  const p = engine(scene('present'));
  p.pose({ lean: 8 }); run(p, 0, 1); p.rest();
  ok(p.rigState().lean.value === 0 && p.rigState().lean.target === 0, 'rest() (a loop restart) drops a pose nobody saw');
  ok(p.pose(null) === false && p.pose({ lean: NaN, squash: Infinity }) === false && p.rigState().lean.target === 0 && p.rigState().squash.target === 0, 'non-finite targets are ignored');
  ok(p.pose({}) === false && p.pose({ nod: 3 }) === false && p.pose({ lean: 2, nod: 3 }) === true, 'pose() says true only when a channel was set');
  // hold: seconds; Infinity by default; anything that is not a number of seconds releases at once, nothing throws
  let tp = 0;
  const holds = (opts) => { p.relax(); tp = run(p, tp, 1); p.pose({ lean: 4 }, opts); tp = run(p, tp, 0.05); const a = p.rigState().lean.target; tp = run(p, tp, 1); return [a, p.rigState().lean.target]; };
  ok(JSON.stringify(holds(undefined)) === '[4,4]' && JSON.stringify(holds(null)) === '[4,4]' && JSON.stringify(holds({})) === '[4,4]', 'no hold given: held until released');
  ok(JSON.stringify(holds({ hold: 0.5 })) === '[4,0]', 'hold 0.5: back to rest after it');
  for (const bad of ['x', null, NaN, -1, -Infinity, {}]) ok(JSON.stringify(holds({ hold: bad })) === '[0,0]', `hold ${String(bad)}: released at once, never held forever`);
}
{
  // the rig and the life layer add up: a storm of both never moves the drawing faster than the physics budget
  const e = engine(scene('present'));
  let t = 0, maxStep = 0;
  for (let f = 0; f < 240; f++) {
    if (f % 2 === 0) e.pose({ lean: f % 4 ? 8 : -8, squash: f % 4 ? 0.074 : -0.074, shiftX: f % 4 ? 8 : -8, eyeOpen: f % 4 ? 0 : 1 });
    for (let k = 0; k < 3; k++) e.kick(320 * (f % 6 < 3 ? 1 : -1));
    e.tap(1); e.look(f % 8 < 4 ? 1 : -1, 1);
    const before = { body: draw(e, 'body'), eyeL: draw(e, 'eyeL') };
    e.step(dt, t += dt);
    maxStep = Math.max(maxStep, maxAbsDiff(before.body, draw(e, 'body')), maxAbsDiff(before.eyeL, draw(e, 'eyeL')));
  }
  ok(maxStep / dt <= BUDGET.maxVelocity, `rig and life layer together: at most ${(maxStep / dt).toFixed(0)} units/s on screen (budget ${BUDGET.maxVelocity})`);
  ok(e.excited, 'a moving rig counts as answering an input (60 fps cap)');
}

// ---- 4b. the slot key: each field of a definition counts ----------------------------------------------------------
{
  const base0 = scene('execution');   // m0 is a gear with a spin: every field is there to change
  const m0 = base0.slots.m0;
  const variant = (change) => {
    const slot = { ...m0, pts: Float64Array.from(m0.pts), anims: m0.anims.map((a) => ({ ...a })) };
    change(slot);
    return { ...base0, slots: { ...base0.slots, m0: slot } };
  };
  const cases = [
    ['closed', (s) => { s.closed = !s.closed; }, (d) => d.closed === !m0.closed],
    ['tone', (s) => { s.tone = 'secondary'; }, (d) => d.tone === 'secondary'],
    ['width', (s) => { s.width = 'fine'; }, (d) => d.width === 'fine'],
    ['fill', (s) => { s.fill = true; }, (d) => d.fill === true],
    ['dash', (s) => { s.dash = true; }, (d) => d.dash === true],
    ['animation speed', (s) => { s.anims[0].speed = -0.4; }, (d) => d.anims[0].speed === -0.4],
    ['animation origin', (s) => { s.anims[0].ox += 1; }, (d) => d.anims[0].ox === m0.anims[0].ox + 1],
    ['animation kind', (s) => { s.anims[0] = { k: 'bob', amp: 1, period: 2 }; }, (d) => d.anims[0].k === 'bob'],
    ['animation added', (s) => { s.anims.push({ k: 'twinkle', amp: 0.1, period: 2 }); }, (d) => d.anims.length === 2],
    ['animations removed', (s) => { s.anims = []; }, (d) => d.anims.length === 0],
    ['one point', (s) => { s.pts[7] += 0.5; }, (d) => [...d.base].some((v) => Math.abs(v - (m0.pts[7] + 0.5)) < 1e-9)],
  ];
  for (const [field, change, took] of cases) {
    const next = variant(change);
    ok(slotKey(next.slots.m0) !== slotKey(m0), `${field}: a change makes another key`);
    const e = engine(base0);
    let t = run(e, 0, 1);
    e.setScene(next, { t });
    t = run(e, t, 0.3);
    const d = e.slots.get('m0');
    ok(d.key === slotKey(next.slots.m0) && d.bornAt > 1, `${field}: the slot committed the new definition`);
    ok(took(d), `${field}: the drawn slot carries the new value`);
  }
  ok(slotKey(variant(() => {}).slots.m0) === slotKey(m0), 'an identical copy has the same key');
  // a real case where only the tone differs: resting -> disconnected at the compact size (the body's points are the
  // same, its tone says the connection is gone); the drawn body must take the disconnected tone
  const rest = scene('resting', {}, 'compact'), gone = scene('disconnected', {}, 'compact');
  ok(slotKey({ ...rest.slots.body, tone: gone.slots.body.tone }) === slotKey(gone.slots.body) && rest.slots.body.tone !== gone.slots.body.tone,
    'resting and disconnected at compact: the body differs only in tone');
  const e = engine(rest);
  let t = run(e, 0, 2);
  e.setScene(gone, { t });
  t = run(e, t, 0.3);
  ok(e.slots.get('body').tone === gone.slots.body.tone && e.slots.get('eyeL').tone === gone.slots.eyeL.tone,
    `the drawn body and eyes take the disconnected tone (${e.slots.get('body').tone})`);
  e.setScene(rest, { t });
  run(e, t, 0.3);
  ok(e.slots.get('body').tone === rest.slots.body.tone, 'and the resting tone again when the connection is back');
}
{
  // clocks that disagree (a scene stamped far ahead of the frame clock) never leave a definition waiting
  const e = engine(scene('present'));
  e.setScene(scene('reading'), { t: 1000 });
  e.step(dt, 1 + dt);
  ok([...e.slots.values()].every((s) => !s.pending), 'a definition stamped ahead of the frame clock starts on the next frame');
  // a slot's role switches with the definition it belongs to: a slot that becomes held while its new shape waits
  // stays as it was until that shape starts; an unchanged slot becomes held at once
  const f = engine(finalize(heldComp([])));
  let t = run(f, 0, 1);
  f.setScene(finalize(moved(heldComp(['m0']))), { t });
  const m0 = f.slots.get('m0');
  t = run(f, t, 0.03);
  ok(m0.pending && m0.role === 'standing' && m0.holdT === 0 && m0.holdW === 0, 'waiting: still its old role, not yet moving with the body');
  t = run(f, t, 0.05);
  ok(!m0.pending && m0.role === 'held' && m0.holdT === 1 && m0.holdW > 0, 'with its new shape: held');
  const u = engine(finalize(heldComp([])));
  const tu = run(u, 0, 1);
  u.setScene(finalize(heldComp(['m0'])), { t: tu });
  ok(!u.slots.get('m0').pending && u.slots.get('m0').role === 'held', 'an unchanged slot becomes held at once');
}

// ---- 5. objects that move with the body ---------------------------------------------------------------------------
{
  for (const c of [...CANONICAL_NAMES, ...SYSTEM_NAMES]) {
    // what Neuro wears or carries in its scenes (ADR-114); every other composition holds nothing
    const want = { listening: 'm0 m1 m2', ideation: 'm0 m1 m2 a0 a1 a2', exploration: 'm0 m1 m2 m3 m4 a0 a1' }[c];
    ok(composition(c).held.join(' ') === (want ?? ''), `${c}: holds ${want ?? 'nothing'}`);
    for (const size of Object.keys(SIZES)) {
      const s = scene(c, {}, size);
      ok(JSON.stringify(s.held) === JSON.stringify(composition(c).held.filter((k) => s.slots[k])), `${c} at ${size}: its held marks, in the scene`);
    }
  }
  for (const t of TEMPLATES) ok(JSON.stringify(scene(t.name).held) === '[]', `template ${t.name}: holds nothing`);
  const s = finalize(heldComp(['m0', 'a0']));
  ok(JSON.stringify(s.held) === '["m0","a0"]' && validateScene({ ...s, slots: s.slots }).every((x) => !/held/.test(x)), 'the planner carries the held list to the scene');
  for (const bad of [['body'], ['eyeL'], ['ground'], ['m4'], ['zz'], 'm0']) {
    ok(validateScene({ ...s, held: bad }).some((x) => /held/.test(x)), `held ${JSON.stringify(bad)} rejected`);
  }
  ok(HOLDABLE.every((n) => !['body', 'eyeL', 'eyeR', 'ground'].includes(n)), 'only object slots can be held');
  ok(JSON.stringify(finalize(heldComp(['m0', 'm4'])).held) === '["m0"]', 'a held slot the scene does not draw is dropped');
}
{
  // m0 is drawn exactly where eyeL is and held; m1 is the same mark standing. Through breath, keystrokes, scroll
  // inertia and a rig pose, the held mark stays put against the body; the standing one does not.
  const e = engine(finalize(heldComp()));
  e.activity = 1;
  let t = 0, heldOff = 0, standOff = 0;
  for (let f = 0; f < 240; f++) {
    if (f === 30) e.pose({ lean: 7, squash: 0.06, shiftX: 5, shiftY: -3 }, { hold: 1 });
    if (f % 20 === 0) { e.kick(-300); e.tap(1); }
    e.step(dt, t += dt);
    heldOff = Math.max(heldOff, maxAbsDiff(draw(e, 'm0'), draw(e, 'eyeL')));
    standOff = Math.max(standOff, maxAbsDiff(draw(e, 'm1'), draw(e, 'eyeL')));
  }
  ok(heldOff < 1e-9, `a held mark moves exactly with the body (${heldOff.toExponential(1)})`);
  ok(standOff > 1, `a standing mark does not (${standOff.toFixed(2)} units apart)`);
  // the pointer moves the eyes within the body; a held mark keeps its place on the body, a rigid offset only
  e.look(1, 0.5);
  t = run(e, t, 1);
  const m0 = draw(e, 'm0'), eye = draw(e, 'eyeL');
  const dx = m0[0] - eye[0], dy = m0[1] - eye[1];
  let spread = 0;
  for (let i = 0; i < m0.length; i += 2) spread = Math.max(spread, Math.abs(m0[i] - eye[i] - dx), Math.abs(m0[i + 1] - eye[i + 1] - dy));
  ok(spread < 1e-9 && Math.hypot(dx, dy) > 0.5, 'with the gaze, the eyes move on the body and the held mark stays where it is on it');
  // a mark that stops being held eases over to standing: no jump
  e.pose({ lean: 8, shiftX: 8 });
  t = run(e, t, 1);
  let shown = draw(e, 'm0'), maxStep = 0;   // the last frame drawn before the re-plan
  e.setScene(finalize(heldComp([])), { t });
  for (let f = 0; f < 60; f++) {
    e.step(dt, t += dt);
    const p = draw(e, 'm0');
    maxStep = Math.max(maxStep, maxAbsDiff(shown, p));
    shown = p;
  }
  ok(e.slots.get('m0').role === 'standing' && e.slots.get('m0').holdW < 0.01, 'no longer held');
  ok(maxStep / dt < 260, `and it eases out of the body's transform (${(maxStep / dt).toFixed(0)} units/s at most)`);
  ok(!e.slots.get('m0').pending && e.slots.get('m0').key === slotKey(finalize(heldComp([])).slots.m0), 'held or not is not part of the definition: nothing restarts');
}

// ---- 6. reduced motion: the same static geometry as before these mechanisms ---------------------------------------
{
  // digest of every drawn slot (look and points to 1e-4) for every composition and template, at every size, with and
  // without an overlay, under reduced motion; recorded on the tree before L2a (8935a6f), re-recorded on purpose when
  // the nine activity scenes were redrawn with Neuro in them and again in its review rounds (the last: the eyes turned
  // sideways toward the object) (ADR-114, LIVING L1)
  // Re-recorded on 2026-12-09 with the alignment's near-tie rule (geometry.mjs clearlyLess): 1266 of the 3669 slots keep
  // exactly the same points and start at another one of them; the value is the same under Node 22 on ARM and on x86.
  const BEFORE = 'f9f95be8bdb57750108e7235e8ae757fa73065b75fd3598e32f051717b6c61ae';
  const h = createHash('sha256');
  let n = 0;
  for (const c of [...CANONICAL_NAMES, ...SYSTEM_NAMES, ...TEMPLATES.map((x) => x.name)]) for (const size of ['indicator', 'compact', 'normal', 'expanded']) {
    for (const extra of [{}, { condition: ['awaiting_permission'] }, { subtle: true }]) {
      const e = new MotionEngine();
      e.reduced = true;
      e.setScene(plan({ ...base, ...extra, concept: c }, { size }), { t: 0, instant: true });
      e.step(1, 3.7);
      for (const [k, s] of e.slots) {
        if (!s.pos || s.opacity <= 0.02) continue;
        h.update(`${c}|${size}|${k}|${s.tone}|${s.width}|${s.fill}|${s.dash}|${Array.from(s.pos, (v) => v.toFixed(4)).join(',')}\n`);
        n++;
      }
    }
  }
  ok(n === 3669 && h.digest('hex') === BEFORE, `reduced motion draws exactly the static geometry it drew before (${n} slots)`);
  // a reduced engine that is not told "instant" still lands on the targets at once, with no delay
  const a = engine(scene('present'), { reduced: true }), b = engine(scene('present'), { reduced: true });
  a.setScene(scene('reading'), { t: 1 }); a.step(1, 1.01);
  b.setScene(scene('reading'), { t: 1, instant: true }); b.step(1, 1.01);
  ok([...a.slots].every(([n2, s]) => (!s.pos && !b.slots.get(n2).pos) || (s.pos && maxAbsDiff(s.pos, b.slots.get(n2).pos) === 0)), 'reduced: a change lands at once, as instant');
  // one reduced engine walked through re-plans (not instant): every composition at compact and normal, with and
  // without an overlay; digest of every drawn frame, recorded on the tree before L2a (8935a6f), re-recorded on purpose
  // for ADR-114 (LIVING L1)
  const SEQ_BEFORE = '293cf90519e9790ae5462025c9b72323b2dd0f8ad926fa008f23f897a4cb68c8';   // re-recorded with BEFORE, 2026-12-09
  const hs = createHash('sha256');
  const r = new MotionEngine();
  r.reduced = true;
  let tr = 0, frames = 0, first = true;
  for (const c of [...CANONICAL_NAMES, ...SYSTEM_NAMES]) for (const size of ['compact', 'normal']) {
    for (const extra of [{}, { condition: ['awaiting_permission'] }, { subtle: true }]) {
      r.setScene(plan({ ...base, ...extra, concept: c }, { size }), { t: tr, instant: first });
      first = false;
      for (let f = 0; f < 3; f++) {
        r.step(dt, tr += dt);
        for (const [k, s] of r.slots) {
          if (!s.pos) continue;
          hs.update(`${k}|${s.tone}|${s.width}|${s.fill}|${s.dash}|${s.opacity.toFixed(4)}|${Array.from(r.view(s), (v) => v.toFixed(4)).join(',')}\n`);
          frames++;
        }
      }
    }
  }
  ok(frames === 3471 && hs.digest('hex') === SEQ_BEFORE, `reduced motion draws exactly what it drew before across re-plans (${frames} slot frames)`);
}

// ---- 7. determinism: the same inputs give the same frames ---------------------------------------------------------
{
  const script = (e) => {
    let t = 0;
    const frames = [];
    const seq = [['present', {}], ['reading', {}], ['execution', { condition: ['awaiting_permission'] }], ['resting', {}], ['thinking', { subtle: true }]];
    for (let f = 0; f < 300; f++) {
      if (f % 23 === 0) { const [c, x] = seq[(f / 23) % seq.length]; e.setScene(scene(c, x), { t }); }
      if (f % 17 === 0) e.pose({ lean: (f % 34) - 8, squash: 0.03, eyeOpen: f % 2 }, { hold: 0.3 });
      if (f % 11 === 0) { e.kick(150); e.tap(0.5); e.look(0.3, -0.2); }
      if (f === 120) e.setScene(finalize(heldComp()), { t });
      e.step(f % 5 ? dt : dt * 2, t += f % 5 ? dt : dt * 2);
      frames.push([...e.slots].map(([, s]) => (s.pos ? Array.from(e.view(s)).join(',') : '-')).join('|'));
    }
    return frames;
  };
  const x = script(engine(scene('present'))), y = script(engine(scene('present')));
  ok(x.length === 300 && x.every((f, i) => f === y[i]), 'the same inputs give the same frames, bit for bit');
}

console.log(`presence motion checks passed: ${checks}`);
