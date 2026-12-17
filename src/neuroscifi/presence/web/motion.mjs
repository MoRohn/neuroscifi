// Physics & motion engine (docs/presence/MOTION_ENGINE.md). Every slot is a point set whose points follow their
// targets on damped springs (semi-implicit Euler, sub-stepped), with velocity and acceleration limits. A new scene
// only changes targets: positions and velocities carry over, so an interruption never snaps. Shapes that appear
// grow out of a point and shapes that leave shrink into one (an intermediate abstraction, not a crossfade).
// Continuous motion (orbits, scanning, audio level) is applied to the targets, never to positions.
// On top of the physics sits the life layer (LIFE below): a continuous field added at display time, so the entity is
// never frozen while it is on screen, yet the springs keep their settling and no-snapping guarantees. Beside it sits
// the pose rig (RIG below), also at display time. A slot whose definition did not change keeps its animation phase,
// its decay age and its alignment across a re-plan, and every slot has the spring and start delay of its role (ROLES).
import { SLOTS, BUDGET, HOLDABLE, STROKE, pointsFor } from './contracts.mjs';
import { align, collapsed, centroid, bbox } from './geometry.mjs';

const TAU = Math.PI * 2;
const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);

// The life layer (docs/presence/MOTION_ENGINE.md §Life layer). Every input is real: the intensity of the actual
// activity, the measured audio level, the owner's pointer, scrolling and typing, the window's focus and real stage
// transitions. Nothing here invents activity: at idle the contour moves by about 1 % of the body radius and the
// breath is slower than 6 s. Fractions are of the body radius unless stated.
export const LIFE = Object.freeze({
  contourIdle: 0.011, contourActive: 0.03, contourLevel: 0.055,   // radial deformation of the body outline
  breathIdle: 0.012, breathActive: 0.022,                         // vertical scale about the ground contact
  periodIdle: 6.4, periodActive: 2.9,                             // breathing period, seconds
  gazeEye: 0.08, gazeLean: 0.035,                                 // pointer attention: eyes, then the whole body
  float: 0.55,                                                    // drift of the props, viewBox units (x vigour)
  swayUp: 5, swayDown: 1.2,                                       // scroll inertia: soft limits, viewBox units
  ripple: 0.05, rippleS: 0.55,                                    // a real stage change: one wave round the outline
  levelSwell: 0.045,                                              // the measured audio level swells the figure
  dim: 0.3,                                                       // vigour while disconnected or not yet known
  ambientFps: 30,                                                 // frame cap while only the life layer moves
  responsiveFps: 60,                                              // frame cap while it answers an input event
});
// Reduce Motion (ADR-154): the one budget every moving part of the figure passes through.
// pace: how fast the figure's own time runs against the clock; the engine's step and the living body (nerve, organism,
// pose, stage, its things and limbs) all advance by it, so a part added later is slowed without knowing of the setting.
// reach: how far the reflexes and the life layer go (the pointer, scrolling, typing, the voice, a stage's ripple, the
// gestures, the drift and stir of the matter). The caps hold whatever else asks for more, per second of the clock:
// speed and travel in units, turn in radians, grow as a share of a size, fade in opacity, blink the length of a blink in
// seconds, open how fast the eyes open or close (their height per second), matter how fast a part of the body swells or
// thins (a share of its size per second). Full motion is today's figure, unchanged. There is no still budget: the figure always moves.
export const MOTION = Object.freeze({
  full: Object.freeze({ mode: 'full', pace: 1, reach: 1, speed: Infinity, travel: Infinity, turn: Infinity, grow: Infinity, fade: Infinity, blink: 0.17, open: Infinity, matter: Infinity }),
  reduce: Object.freeze({ mode: 'reduce', pace: 0.5, reach: 0.45, speed: 6, travel: 2.5, turn: 0.4, grow: 0.08, fade: 1.2, blink: 0.7, open: 1.5, matter: 0.25 }),
});
// a cap of the budget per second of the figure's own time (what the integrators step in)
export const own = (B, cap) => cap / B.pace;
const ENV0 = () => ({ act: 0, lvl: 0, amp: 0, bAmp: 0, breath: 0, ph: [0, 1.7, 3.1], gx: 0, gy: 0, tx: 0, ty: 0, hold: 0, hush: 0,
  swayT: 0, sway: 0, swayV: 0, squash: 0, squashV: 0, rippleT: 0, rippleA: 0, calm: 1, calmT: 1, glow: 0.5,
  ax: 50, ay: 88, bcx: 50, bcy: 55, rb: 30, want: null });
const finite = (v, fallback = 0) => (Number.isFinite(v) ? v : fallback);

// Overlapping action (docs/presence/MOTION_ENGINE.md §Overlapping action): on a change each slot starts after the
// delay of its role, on its own spring, so a change reads as one creature moving: the eyes first, then the body, then
// what it holds, then what stands, the sparks last and softest. The whole stagger is under 200 ms. The delay holds
// back the new target only: until then the spring keeps following the old one, so nothing stops or jumps.
export const ROLES = Object.freeze({
  eyes: Object.freeze({ delay: 0, stiffness: 150, damping: 0.8 }),
  body: Object.freeze({ delay: 0.025, stiffness: 140, damping: 0.8 }),
  held: Object.freeze({ delay: 0.05, stiffness: 135, damping: 0.78 }),
  standing: Object.freeze({ delay: 0.08, stiffness: 125, damping: 0.8 }),
  spark: Object.freeze({ delay: 0.13, stiffness: 95, damping: 0.86 }),
});
const MAX_DELAY = Math.max(...Object.values(ROLES).map((r) => r.delay));
// A mark's role is the one its scene names (planner: roles); a scene that names none (built by hand) falls back to
// the slot's name: a0-a3 sparks, the rest standing.
export function roleOf(name, held = [], roles = null) {
  if (name === 'eyeL' || name === 'eyeR') return 'eyes';
  if (name === 'body') return 'body';
  if (HOLDABLE.includes(name) && held.includes(name)) return 'held';
  const named = roles && Object.hasOwn(roles, name) ? roles[name] : null;
  if (named === 'standing' || named === 'spark') return named;
  return name[0] === 'a' ? 'spark' : 'standing';
}
// What defines a planned slot: its points, outline, look and animations with their parameters. Equal keys: the
// slot did not change, and a re-plan leaves it alone.
export function slotKey(slot) {
  return `${slot.closed}|${slot.tone}|${slot.width}|${slot.fill}|${slot.dash}|${JSON.stringify(slot.anims ?? [])}|${Array.prototype.join.call(slot.pts)}`;
}

// The pose rig (docs/presence/MOTION_ENGINE.md §Pose rig): display-time channels, each on its own spring, set by
// pose() and eased back to rest when released. Hard limits: the figure's scale within ±8 % (squash keeps the area:
// x·(1+q), y/(1+q)), lean within ±8° about the ground contact, travel within 8 units. Eye channels: eyeX/eyeY move
// the eye pair within 3 units, eyeOpen scales its height (1 as drawn, 0 shut), eyeWide adds up to ±25 % of height.
// vmax: the fastest a channel may change, per second.
export const RIG = Object.freeze({
  shiftX: Object.freeze({ rest: 0, lo: -8, hi: 8, stiffness: 160, damping: 0.75, vmax: 60 }),
  shiftY: Object.freeze({ rest: 0, lo: -8, hi: 8, stiffness: 160, damping: 0.75, vmax: 60 }),
  lean: Object.freeze({ rest: 0, lo: -8, hi: 8, stiffness: 160, damping: 0.7, vmax: 40 }),          // degrees
  squash: Object.freeze({ rest: 0, lo: -0.074, hi: 0.074, stiffness: 220, damping: 0.6, vmax: 0.6 }),
  eyeX: Object.freeze({ rest: 0, lo: -3, hi: 3, stiffness: 260, damping: 0.85, vmax: 40 }),
  eyeY: Object.freeze({ rest: 0, lo: -3, hi: 3, stiffness: 260, damping: 0.85, vmax: 40 }),
  eyeOpen: Object.freeze({ rest: 1, lo: 0, hi: 1, stiffness: 900, damping: 1, vmax: 14 }),
  eyeWide: Object.freeze({ rest: 0, lo: -0.25, hi: 0.25, stiffness: 260, damping: 0.8, vmax: 3 }),
});
export const RIG_TRAVEL = 8;      // |(shiftX, shiftY)| at most, viewBox units
export const RIG_EYE_TRAVEL = 3;  // |(eyeX, eyeY)| at most
const RIG_ENTRIES = Object.entries(RIG);
const RIG0 = () => Object.fromEntries(RIG_ENTRIES.map(([k, c]) => [k, { v: c.rest, vel: 0, target: c.rest, hold: 0 }]));
// keep the vector (a[f], b[f]) of two channels within a radius (the travel limits), scaling both parts alike
const within = (a, b, f, r) => { const m = Math.hypot(a[f], b[f]); if (m > r) { a[f] = (a[f] * r) / m; b[f] = (b[f] * r) / m; } };

export class MotionEngine {
  constructor() {
    this.slots = new Map();   // each slot's spring comes from its role (ROLES)
    this.energy = 1;
    this.level = null;
    this.reduced = false;      // the gallery's catalogue of still drawings only (gallery.mjs): never a choice of the person
    this.budget = MOTION.full; // Reduce Motion or not (setMotion)
    this.lag = 0; this.tOut = null;   // how far the figure's own time is behind the clock (a slower pace)
    this.sceneAt = 0;
    this.maxSpeed = 0;
    this.scene = null;
    this.life = true;          // the life layer (off under reduced motion, see alive)
    this.activity = 0;         // target: intensity of the real activity, 0..1 (smoothed in _life)
    this.vigor = 1;            // the owner's motion intensity x background subtlety x battery saver
    this.excited = false;      // the life layer is responding to an event (pointer, scroll, typing, voice, stage)
    this.skin = null;          // the living body's drawing for this frame (living.mjs), or null: the slots are drawn
    this.dim = false;          // disconnected or not yet known: a faint breath and a low light, no attention
    this.stepNo = 0;
    this.env = ENV0();
    this.rig = RIG0();
    this.rigOn = false;        // some rig channel is away from rest (display work only then)
    this.eyeRigOn = false;
    this.eyeLimit = null;      // (dx, dy) -> [dx, dy]: the eyes' whole travel kept inside the eye rule (behavior.mjs)
    SLOTS.forEach((name, i) => {
      const n = pointsFor(name) * 2, role = roleOf(name), R = ROLES[role];
      this.slots.set(name, { name, index: i, pos: null, vel: new Float64Array(n), base: null, target: new Float64Array(n),
        disp: new Float64Array(n), alt: null, lifeAt: -1, closed: false, opacity: 0, opTarget: 0, anims: [], animState: [],
        tone: 'ink', width: 'bold', fill: false, dash: false, cx: 50, cy: 50,
        key: null, bornAt: 0, pending: null, goAt: Infinity, role, k: R.stiffness, c: 2 * R.damping * Math.sqrt(R.stiffness),
        holdT: 0, holdW: 0 });
    });
  }

  // 'reduce' or 'full' (ADR-154): changes at once, nothing restarts; the figure's own time goes on from where it is.
  setMotion(mode) { this.budget = MOTION[mode] ?? MOTION.full; }
  get calmed() { return this.budget.pace < 1; }

  // True while the life layer runs: the frame loop keeps going (at LIFE.ambientFps when nothing else moves).
  get alive() { return this.life && !this.reduced && !!this.scene; }

  // ---- environment inputs (Presence feeds these from real events; none re-plans the scene) ----------------------
  // Ignored while the life layer is off (reduced motion), so nothing can pile up and land later; rest() drops what
  // arrived while the loop was paused (hidden page, off screen).
  look(x, y, hold = 6) {   // pointer direction, -1..1; back to rest after `hold` seconds without a new look
    if (!this.alive || this.dim) return;
    const k = this.budget.reach;
    this.env.tx = k * clamp(finite(x), -1, 1); this.env.ty = k * clamp(finite(y), -1, 1); this.env.hold = finite(hold, 0);
  }
  release() { this.env.tx = 0; this.env.ty = 0; this.env.hold = 0; }
  kick(v) { if (this.alive) this.env.swayT = clamp(this.env.swayT + 0.02 * this.budget.reach * finite(v), -5, 5); }   // scroll impulse
  tap(f = 1) { if (this.alive) this.env.squashV = clamp(this.env.squashV + 5 * this.budget.reach * finite(f), -12, 12); }   // a keystroke
  pulse() { if (this.alive) { this.env.rippleT = 0; this.env.rippleA = 1e-6; } }      // a real stage transition
  focus(on) { this.env.calmT = on ? 1 : 0.55; }                                    // window focus
  rest() {
    const e = this.env;
    e.swayT = e.sway = e.swayV = 0; e.squash = e.squashV = 0; e.rippleA = 0; e.rippleT = 0;
    this.release(); e.gx = e.gy = 0;
    this.rig = RIG0(); this.rigOn = this.eyeRigOn = false;
  }

  // The pose rig: set the targets of some channels (others keep theirs), clamped to the hard limits; after `hold`
  // seconds each named channel eases back to rest. Ignored while the life layer is off (reduced motion) or dim, like
  // every other input. Returns whether any channel was set (non-finite targets are skipped). hold: seconds, Infinity
  // (the default) until relax() or a new pose; anything not a number of seconds releases at once.
  pose(targets = {}, opts) {
    if (!this.alive || this.dim || !targets || typeof targets !== 'object') return false;
    const { hold = Infinity } = opts ?? {};
    const h = hold === Infinity ? Infinity : Number.isFinite(hold) ? Math.max(0, hold) : 0;
    let took = false;
    for (const [name, c] of RIG_ENTRIES) {
      const want = targets[name];
      if (!Number.isFinite(want)) continue;
      const ch = this.rig[name];
      ch.target = clamp(c.rest + (want - c.rest) * this.budget.reach, c.lo, c.hi); ch.hold = h; took = true;
    }
    const r = this.rig;
    within(r.shiftX, r.shiftY, 'target', RIG_TRAVEL);
    within(r.eyeX, r.eyeY, 'target', RIG_EYE_TRAVEL);
    return took;
  }
  relax() { for (const [name, c] of RIG_ENTRIES) { this.rig[name].target = c.rest; this.rig[name].hold = 0; } }
  // Where a gesture starts from (behavior.mjs: wake starts with the eyes shut): some channels set at once, at rest
  // speed, clamped; their targets are left to pose(). Ignored when pose() would be. Returns whether any was set.
  place(values = {}) {
    if (!this.alive || this.dim || !values || typeof values !== 'object') return false;
    let took = false;
    for (const [name, c] of RIG_ENTRIES) {
      if (!Number.isFinite(values[name])) continue;
      this.rig[name].v = clamp(c.rest + (values[name] - c.rest) * this.budget.reach, c.lo, c.hi); this.rig[name].vel = 0; took = true;
    }
    return took;
  }
  // Hold the whole figure still for `seconds` (behavior.mjs still and yield): the outline's flow, the breath and the
  // pointer's gaze stop where they are; the rig's springs go on (its targets are the gesture's). 0 ends it.
  hush(seconds) { this.env.hush = Math.max(0, finite(seconds, 0)); }
  // Read-only view of the rig: each channel's value and target.
  rigState() { return Object.fromEntries(Object.entries(this.rig).map(([k, ch]) => [k, { value: ch.v, target: ch.target }])); }

  // What to draw for a slot: the physics position plus the life field computed in the latest step.
  view(s) { return this.alive && s.lifeAt === this.stepNo ? s.disp : s.pos; }

  // Glow of the light halo, 0..1: the activity, the voice, a stage change; a slow breath at rest.
  glow() { return this.alive ? clamp(this.env.glow + 0.05 * Math.sin(this.env.breath), 0, 1) : 0.55; }

  // Assign a planned scene. instant: jump (reduced motion, first paint). A slot whose definition (slotKey) did not
  // change is left alone: its animation phase, decay age and alignment carry on. A changed slot takes its new
  // definition after its role's delay (none when instant or reduced); a newer scene inside the delay replaces what
  // is waiting without moving the start later.
  setScene(scene, { t = 0, instant = false } = {}) {
    t -= this.lag;   // the figure's own time
    this.scene = scene;
    this.sceneAt = t;
    const held = Array.isArray(scene.held) ? scene.held : [];
    const now = instant || this.reduced;
    const body = scene.slots.body;
    if (body?.pts) {   // the life layer breathes about the ground contact and deforms about the body's centre
      const [x0, y0, x1, y1] = bbox(body.pts);
      const want = [(x0 + x1) / 2, y1, (x0 + x1) / 2, (y0 + y1) / 2, Math.max(4, Math.max(x1 - x0, y1 - y0) / 2)];
      if (want.every(Number.isFinite)) {
        this.env.want = want;
        if (instant || !this.stepNo) [this.env.ax, this.env.ay, this.env.bcx, this.env.bcy, this.env.rb] = want;
      }
    }
    for (const [name, s] of this.slots) {
      const next = scene.slots[name];
      const show = !!next && next.visible !== false;
      const key = show ? slotKey(next) : null;
      const role = roleOf(name, held, scene.roles), R = ROLES[role];
      if (key === s.key) { s.pending = null; s.goAt = Infinity; this._role(s, role); }   // unchanged: nothing restarts
      else if (now || R.delay <= 0) { s.pending = null; s.goAt = Infinity; this._role(s, role); this._commit(s, show ? next : null, key, t); }
      else if (!s.pending || s.pending.key !== key) {
        s.pending = { next: show ? next : null, key, role };                 // the role switches with its definition
        s.goAt = Math.min(s.goAt, t + R.delay);                               // a newer scene never starts later
      } else s.pending.role = role;
      if (now) s.holdW = s.holdT;
      s.lifeAt = -1;
      if (instant && s.base) {
        s.pos = Float64Array.from(s.base);
        s.vel.fill(0);
        s.opacity = s.opTarget;
        s.fill = !!s.fillWanted;
        if (s.opTarget === 0) s.pos = null;
      }
    }
  }

  // A slot's role: its spring, and whether it moves with the body.
  _role(s, role) {
    const R = ROLES[s.role = role];
    s.k = R.stiffness; s.c = 2 * R.damping * Math.sqrt(R.stiffness);
    s.holdT = role === 'held' ? 1 : 0;
  }

  // A slot takes a new definition (next) or leaves (next null) at time t: only its targets change.
  _commit(s, next, key, t) {
    s.key = key;
    s.bornAt = t;   // the slot's own decay clock
    if (next) {
      if (!s.pos) {   // appear: grow out of a point; with Reduce Motion it fades in where it stands, at its size
        s.pos = this.calmed && next.pts.length === pointsFor(s.name) * 2 ? Float64Array.from(next.pts) : collapsed(pointsFor(s.name), next.cx, next.cy);
        s.vel.fill(0);
      }
      s.base = align(s.pos, next.pts, next.closed);
      s.closed = next.closed;
      s.opTarget = 1;
      s.tone = next.tone; s.width = next.width; s.dash = next.dash;
      s.fillWanted = next.fill;
      if (s.opacity < 0.05) s.fill = next.fill;
      s.anims = next.anims ?? [];
      s.animState = s.anims.map(() => ({ phase: 0 }));
      s.cx = next.cx; s.cy = next.cy;
      const [x0, y0, x1, y1] = bbox(next.pts); s.size = Math.max(1, (x1 - x0) / 2, (y1 - y0) / 2);   // its reach from its middle
    } else if (s.pos) {
      const [cx, cy] = centroid(s.pos);
      s.base = this.calmed ? Float64Array.from(s.pos) : collapsed(pointsFor(s.name), cx, cy);   // leave: shrink into a point (Reduce Motion: fade where it is)
      s.opTarget = 0;
      s.anims = []; s.animState = [];
      s.fillWanted = false;
    }
  }

  animatedSlots() {
    let n = 0;
    for (const s of this.slots.values()) if (s.opTarget > 0 && s.anims.length) n++;
    return n;
  }

  // True while some visible slot has motion with a real amplitude (decayed motion and level-driven motion without a
  // measured level do not count), so a settled, still scene stops the frame loop.
  // Each slot's decay counts from when it took its definition (bornAt), so a re-plan that leaves it alone does not
  // start its decay again. A definition still waiting for its start counts as motion.
  hasContinuousMotion(t = this.sceneAt) {
    if (this.reduced) return false;
    for (const s of this.slots.values()) {
      if (s.pending) return true;
      const age = t - s.bornAt;
      if (s.opTarget > 0 && s.anims.some((a) => !(a.drive === 'level' && this.level === null)
          && !(a.decay && Math.exp(-age / a.decay) < 0.01))) return true;
    }
    return false;
  }

  // Animated target for one slot at time t (in seconds). The eyes also take the body's own bob, sway and swing (a
  // composition's motion of the whole creature, as working's bob), so the body never moves across them.
  _target(s, t, dt) {
    const out = s.target, base = s.base;
    out.set(base);
    if (this.reduced) return out;
    const body = s.name === 'eyeL' || s.name === 'eyeR' ? this.slots.get('body') : null;
    if (body?.pos && body.opTarget > 0) for (const a of body.anims) if (CARRIED.has(a.k)) this._anim(out, body, a, null, t, dt);
    s.anims.forEach((a, i) => this._anim(out, s, a, s.animState[i], t, dt));
    return out;
  }

  // One animation on the points `out` of slot s (its clock, origin and state).
  _anim(out, s, a, st, t, dt) {
    const B = this.budget, E = this.energy * B.reach, turn = own(B, B.turn);
    const age = t - s.bornAt;
    const decay = a.decay ? Math.exp(-age / a.decay) : 1;
    const ph = a.phase ?? 0;
    const wave = (period) => Math.sin(TAU * (t / period + ph));
    const ox = a.ox ?? s.cx, oy = a.oy ?? s.cy;
    switch (a.k) {
      case 'swing': rotate(out, ox, oy, ((a.amp * Math.PI) / 180) * E * decay * wave(a.period)); break;
      case 'spin': st.phase += Math.min(Math.min(a.speed, BUDGET.maxRotationSpeed) * E, turn) * decay * dt; rotate(out, ox, oy, st.phase); break;
      case 'orbit': {
        st.phase += Math.min(a.speed * Math.max(0.4, E), turn) * decay * dt;
        const [cx, cy] = [s.cx, s.cy];
        const ang = (a.a0 ?? -Math.PI / 2) + st.phase;
        translate(out, ox + Math.cos(ang) * a.r - cx, oy + Math.sin(ang) * a.r - cy);
        break;
      }
      case 'shift': { const w = wave(a.period) * E * decay; translate(out, (a.dx ?? 0) * w, (a.dy ?? 0) * w); break; }
      case 'bob': translate(out, 0, a.amp * E * decay * wave(a.period)); break;
      case 'twinkle': { const f = 1 + a.amp * E * decay * wave(a.period); scale(out, s.cx, s.cy, f, f); break; }
      case 'level': if (this.level !== null) scale(out, s.cx, s.cy, 1, a.min + (a.max - a.min) * this.level); break;
      case 'dots': {
        const signal = this.level !== null ? this.level : Math.min(1, E);
        translate(out, 0, -a.amp * signal * Math.abs(Math.sin(TAU * (t / 0.75 + ph))));
        break;
      }
      case 'converge': { const w = E * decay * (0.5 + 0.5 * Math.cos(TAU * (t / a.period + ph))); translate(out, a.dx * w, a.dy * w); break; }
      default: break;
    }
  }

  // Advance by dt seconds; returns true while anything still moves (the caller keeps its frame loop only then).
  // The returned flag covers the physics only (springs, opacity, scene animations); the life layer keeps the loop
  // going on its own (alive), so "settled" still means what it says.
  step(dt, t) {
    let moving = false;
    // the figure's own time: with a slower pace it falls behind the clock by as much as it was slowed
    const B = this.budget;
    if (B.pace !== 1 && this.tOut !== null && t > this.tOut) this.lag += Math.min(t - this.tOut, 1) * (1 - B.pace);
    this.tOut = t; t -= this.lag; dt *= B.pace;
    const vcap = Math.min(BUDGET.maxVelocity, own(B, B.speed)), amax = BUDGET.maxAcceleration, fade = own(B, B.fade) * dt;
    const subs = Math.max(1, Math.ceil(dt / (1 / 120)));
    const h = dt / subs;
    const alive = this.alive;
    this.stepNo++;
    if (alive) this._life(dt);
    for (const s of this.slots.values()) {
      // a waiting definition starts at its time (at once under reduced motion, or when the clocks disagree)
      if (s.pending && (this.reduced || t >= s.goAt || s.goAt - t > MAX_DELAY + 0.25)) {
        this._role(s, s.pending.role);
        this._commit(s, s.pending.next, s.pending.key, t);
        s.pending = null; s.goAt = Infinity;
      }
      if (s.pending) moving = true;
      s.holdW = alive ? s.holdW + (s.holdT - s.holdW) * Math.min(1, dt * 8) : s.holdT;   // held or not, eased
      if (!s.pos) continue;
      const target = this._target(s, t, dt);
      if (this.reduced) {
        s.pos.set(target); s.vel.fill(0); s.opacity = s.opTarget; s.fill = !!s.fillWanted;
        if (s.opTarget === 0) s.pos = null;
        continue;
      }
      // Reduce Motion: a slot changes its form no faster than the budget lets it turn (a small sign then turns no faster
      // than a large one)
      const p = s.pos, v = s.vel, k = s.k, c = s.c, vmax = B.turn === Infinity ? vcap : Math.min(vcap, own(B, B.turn) * (s.size ?? 1));
      let maxD = 0, maxV = 0;
      for (let j = 0; j < subs; j++) {
        for (let i = 0; i < p.length; i++) {
          let a = k * (target[i] - p[i]) - c * v[i];
          if (a > amax) a = amax; else if (a < -amax) a = -amax;
          let vi = v[i] + a * h;
          if (vi > vmax) vi = vmax; else if (vi < -vmax) vi = -vmax;
          v[i] = vi;
          p[i] += vi * h;
        }
      }
      for (let i = 0; i < p.length; i++) {
        const d = Math.abs(target[i] - p[i]), av = Math.abs(v[i]);
        if (d > maxD) maxD = d;
        if (av > maxV) maxV = av;
      }
      if (maxV > this.maxSpeed) this.maxSpeed = maxV;
      const dop = s.opTarget - s.opacity;
      s.opacity += clamp(dop * Math.min(1, dt * (s.opTarget > s.opacity ? 7 : 5)), -fade, fade);
      if (Math.abs(s.opTarget - s.opacity) < 0.01) s.opacity = s.opTarget;
      if (s.fill !== s.fillWanted && maxD < 2.5) s.fill = !!s.fillWanted;
      if (s.opTarget === 0 && s.opacity === 0 && maxD < 0.3) { s.pos = null; s.vel.fill(0); continue; }
      if (maxD > 0.02 || maxV > 0.05 || s.opacity !== s.opTarget || s.fill !== !!s.fillWanted) moving = true;
      if (alive) this._display(s);
    }
    if (alive) this._eyesOff();
    return moving || this.hasContinuousMotion(t);
  }

  // Advance the life layer's own state once per step: smoothed inputs, phases, and two small damped springs (scroll
  // inertia and the squash of a keystroke). Everything is integrated, so no input can make the figure jump.
  _life(dt) {
    const L = LIFE, e = this.env, d = Math.min(finite(dt, 0), 0.05);
    const ease = (rate) => Math.min(1, d * rate);
    if (e.want) {
      const w = e.want, k = ease(4);
      e.ax += (w[0] - e.ax) * k; e.ay += (w[1] - e.ay) * k; e.bcx += (w[2] - e.bcx) * k; e.bcy += (w[3] - e.bcy) * k;
      e.rb += (w[4] - e.rb) * k;
    }
    const hushed = e.hush > 0;   // held still (hush): the flow, the breath, their strength and the gaze keep where they are
    if (hushed) e.hush = Math.max(0, e.hush - d);
    else {
      e.calm += (e.calmT * (this.dim ? L.dim : 1) * this.budget.reach - e.calm) * ease(2);
      e.act += (clamp(finite(this.activity), 0, 1) - e.act) * ease(1.2);
      const lv = clamp(finite(this.level ?? 0), 0, 1);
      e.lvl += (lv - e.lvl) * ease(lv > e.lvl ? 18 : 6);
      const vig = clamp(finite(this.vigor, 1), 0, 1.6) * e.calm;
      e.amp += ((L.contourIdle + (L.contourActive - L.contourIdle) * e.act + L.contourLevel * e.lvl) * vig - e.amp) * ease(1.5);
      e.bAmp += ((L.breathIdle + (L.breathActive - L.breathIdle) * e.act) * vig - e.bAmp) * ease(1.5);
      const speed = (1 + 1.4 * e.act + 2.2 * e.lvl) * (0.6 + 0.4 * e.calm);
      const periods = [9.1, 6.3, 4.3];
      for (let k = 0; k < 3; k++) e.ph[k] = (e.ph[k] + (d * TAU * speed) / periods[k]) % TAU;
      e.breath = (e.breath + (d * TAU) / (L.periodIdle + (L.periodActive - L.periodIdle) * e.act)) % TAU;
    }
    if (e.hold > 0 && (e.hold -= d) <= 0) this.release();
    if (this.dim) this.release();
    if (!hushed) { const most = (this.budget.speed / 6 / this.budget.pace) * d; e.gx += clamp((e.tx - e.gx) * ease(7), -most, most); e.gy += clamp((e.ty - e.gy) * ease(7), -most, most); }   // the eyes go about 6 units for a whole look
    // scroll: the impulse sets where the figure is pushed (decaying), and an underdamped spring follows it; so the
    // push builds over a few frames instead of landing in one, and overshoots a little (the "jelly")
    e.swayT *= Math.exp(-3 * d);
    e.swayV += (55 * (e.swayT - e.sway) - 2 * 0.32 * Math.sqrt(55) * e.swayV) * d; e.sway += e.swayV * d;
    e.squashV += (-90 * e.squash - 2 * 0.3 * Math.sqrt(90) * e.squashV) * d; e.squash = clamp(e.squash + e.squashV * d, -1, 1);
    if (e.rippleA > 0) {   // a short attack (no step), then the decay
      e.rippleT += d;
      e.rippleA = Math.max(1e-6, (1 - Math.exp(-e.rippleT / 0.12)) * Math.exp(-e.rippleT / L.rippleS) * this.budget.reach);
      if (e.rippleT > 0.5 && e.rippleA < 0.01 * this.budget.reach) e.rippleA = 0;
    }
    e.glow += ((this.dim ? 0.3 : 0.5 + 0.28 * e.act + 0.32 * e.lvl + 0.25 * e.rippleA) - e.glow) * ease(3);
    if (![e.amp, e.bAmp, e.breath, e.gx, e.gy, e.sway, e.swayV, e.squash, e.glow, e.ax, e.ay, e.rb, ...e.ph].every(Number.isFinite)) {
      const want = e.want;
      this.env = ENV0();   // a bad input must never take the figure away: start the life layer over
      if (want?.every(Number.isFinite)) { this.env.want = want; [this.env.ax, this.env.ay, this.env.bcx, this.env.bcy, this.env.rb] = want; }
      this.excited = false;
      return;
    }
    const rigMoving = this._rigStep(d);
    this.excited = Math.abs(e.tx - e.gx) + Math.abs(e.ty - e.gy) > 0.004 || Math.abs(e.swayV) > 0.2 || Math.abs(e.sway - e.swayT) > 0.02
      || Math.abs(e.swayT) > 0.02 || Math.abs(e.squashV) > 0.05 || Math.abs(e.squash) > 0.005 || e.rippleA > 0 || e.lvl > 0.01 || rigMoving;
  }

  // The pose rig's springs, sub-stepped like the physics, each channel's speed limited and its value kept inside its
  // hard limits. A held channel goes back to rest when its hold runs out; while dim every channel goes back to rest.
  // Returns whether any channel still moves.
  _rigStep(d) {
    if (this.dim) this.relax();
    const r = this.rig, subs = Math.max(1, Math.ceil(d * 120)), h = d / subs, B = this.budget;
    // the budget's caps on the rig, in each channel's own units (degrees for the lean)
    const cap = { shiftX: B.travel, shiftY: B.travel, eyeX: B.speed, eyeY: B.speed, lean: (B.turn * 180) / Math.PI, squash: B.grow, eyeOpen: B.open, eyeWide: B.open };
    let moving = false;
    for (const [name, c] of RIG_ENTRIES) {
      const ch = r[name];
      if (ch.target !== c.rest && ch.hold !== Infinity && (ch.hold -= d) <= 0) ch.target = c.rest;
      if (ch.v === ch.target && ch.vel === 0) continue;
      const k = c.stiffness, damp = 2 * c.damping * Math.sqrt(k);
      for (let j = 0; j < subs; j++) {
        const vm = Math.min(c.vmax, own(B, cap[name]));
        ch.vel = clamp(ch.vel + (k * (ch.target - ch.v) - damp * ch.vel) * h, -vm, vm);
        const v = ch.v + ch.vel * h;
        ch.v = clamp(v, c.lo, c.hi);
        if (ch.v !== v) ch.vel = 0;
      }
      const span = c.hi - c.lo;
      if (Math.abs(ch.target - ch.v) < 1e-5 * span && Math.abs(ch.vel) < 1e-4 * span) { ch.v = ch.target; ch.vel = 0; }
      else moving = true;
    }
    within(r.shiftX, r.shiftY, 'v', RIG_TRAVEL);
    within(r.eyeX, r.eyeY, 'v', RIG_EYE_TRAVEL);
    this.rigOn = r.shiftX.v !== 0 || r.shiftY.v !== 0 || r.lean.v !== 0 || r.squash.v !== 0;
    this.eyeRigOn = r.eyeX.v !== 0 || r.eyeY.v !== 0 || r.eyeOpen.v !== 1 || r.eyeWide.v !== 0;
    return moving;
  }

  // The drawn scroll offset: soft limits (no hard stop, so nothing sticks at a bound).
  _sway() {
    const v = this.env.sway, L = v < 0 ? LIFE.swayUp : LIFE.swayDown;
    return L * Math.tanh(v / L);
  }

  // The life field for one slot: physics position -> display. The body's outline flows (three slow harmonics, and
  // one travelling wave after a real stage change); body and eyes breathe about the ground contact, lean towards the
  // pointer and carry the scroll inertia; the eyes follow the pointer; props drift a little; the ground stays put.
  _display(s) {
    const out = s.disp, e = this.env;
    out.set(s.pos);
    s.lifeAt = this.stepNo;
    if (s.name === 'ground') return;
    const body = s.name === 'body', eye = s.name === 'eyeL' || s.name === 'eyeR';
    if (body && s.closed && (e.amp > 0 || e.rippleA > 0)) {
      const cx = e.bcx, cy = e.bcy, head = e.rippleT * (TAU / 1.4) - Math.PI / 2;
      for (let i = 0; i < out.length; i += 2) {
        const x = out[i] - cx, y = out[i + 1] - cy, th = Math.atan2(y, x);
        let dl = e.amp * (0.55 * Math.sin(2 * th + e.ph[0]) + 0.3 * Math.sin(3 * th + e.ph[1]) + 0.15 * Math.sin(5 * th + e.ph[2]));
        if (e.rippleA > 0) { const w = Math.atan2(Math.sin(th - head), Math.cos(th - head)); dl += LIFE.ripple * e.rippleA * Math.exp(-(w * w) / 0.32); }
        out[i] = cx + x * (1 + dl); out[i + 1] = cy + y * (1 + dl);
      }
    }
    const lean = e.gx * e.rb * LIFE.gazeLean, swell = LIFE.levelSwell * e.lvl * clamp(this.vigor, 0, 1.6) * this.budget.reach;
    if (body || eye) {
      this._carry(out, swell, lean);
      if (eye) {   // the eyes' whole travel: the pointer's gaze and the rig's eye channels, summed, then limited
        let tx = e.gx * e.rb * LIFE.gazeEye, ty = 0.7 * e.gy * e.rb * LIFE.gazeEye;
        if (this.eyeRigOn) { this._eyeRig(out); tx += this.rig.eyeX.v; ty += this.rig.eyeY.v; }
        if (this.eyeLimit && (tx || ty)) [tx, ty] = this.eyeLimit(tx, ty);
        this.eyeShownX = tx; this.eyeShownY = ty;   // what was drawn (read by the page's checks)
        translate(out, tx, ty);
      }
      if (this.rigOn) this._rig(out);
    } else {
      const f = LIFE.float * (0.6 + 0.8 * e.act) * clamp(this.vigor, 0, 1.6) * e.calm * Math.sin(0.8 * e.breath + 1.3 * s.index);
      if (swell > 0) scale(out, s.cx, s.cy, 1 + 0.5 * swell, 1 + 0.5 * swell);
      translate(out, 0.4 * lean, f + 0.55 * this._sway());
      if (s.holdW > 0) {   // a held object moves with the body (eased in and out when it starts or stops being held)
        const alt = s.alt ??= new Float64Array(out.length);
        alt.set(s.pos);
        this._carry(alt, swell, lean);
        if (this.rigOn) this._rig(alt);
        const w = s.holdW;
        for (let i = 0; i < out.length; i++) out[i] += (alt[i] - out[i]) * w;
      }
    }
  }

  // The body's display transform, shared by the eyes and what the body holds: the voice swell about the body's
  // centre, the breath and the keystroke squash about the ground contact, the pointer lean and the scroll inertia.
  _carry(out, swell, lean) {
    const e = this.env, b = e.bAmp * Math.sin(e.breath), q = e.squash * 0.035;
    if (swell > 0) scale(out, e.bcx, e.bcy, 1 + swell, 1 + swell);
    scale(out, e.ax, e.ay, 1 - 0.55 * b + 0.8 * q, 1 + b - q);
    translate(out, lean, this._sway());
  }

  // The rig on the figure (body, eyes, held objects): squash keeping the area and lean about the ground contact,
  // then the shift. Applied after the life layer, so the two add up (MOTION_ENGINE.md §Pose rig gives the bound).
  _rig(out) {
    const r = this.rig, e = this.env, q = r.squash.v;
    if (q) scale(out, e.ax, e.ay, 1 + q, 1 / (1 + q));
    rotate(out, e.ax, e.ay, (r.lean.v * Math.PI) / 180);
    if (r.shiftX.v || r.shiftY.v) translate(out, r.shiftX.v, r.shiftY.v);
  }

  // The eye rule on the frame as drawn (behavior.mjs eyeLimiter: its floor): the limit keeps the eyes' travel off the
  // outline at rest, and here whatever else moves the outline against them (its flow under activity and the voice
  // level, the breath, a squash, a lean) is caught: where the outline as drawn comes nearer than the floor, both eyes
  // move away from its nearest part by the shortfall (a few tries, each from the part then nearest). eyePushX/Y say
  // how far. Only when both eyes are drawn inside the body.
  _eyesOff() {
    const floor = this.eyeLimit?.floor, B = this.slots.get('body'), L = this.slots.get('eyeL'), R = this.slots.get('eyeR');
    this.eyePushX = 0; this.eyePushY = 0;
    if (!(floor > 0) || !B.pos || !B.closed || B.opTarget === 0 || B.lifeAt !== this.stepNo) return;
    if ([L, R].some((s) => !s.pos || s.opTarget === 0 || s.lifeAt !== this.stepNo || !inside(B.disp, ...centroid(s.disp)))) return;
    const half = (s) => (STROKE[s.width] ?? STROKE.bold) / 2;
    for (let k = 0; k < 4; k++) {
      let worst = Infinity, n = null;
      for (const s of [L, R]) {
        const m = nearest(s.disp, B.disp, floor + half(s) + half(B));
        if (!m) continue;
        if (m[0] - half(s) - half(B) < worst) { worst = m[0] - half(s) - half(B); n = m; }
      }
      const need = floor - worst;
      if (!n || need <= 0) return;
      let ux = n[1] - n[3], uy = n[2] - n[4], d = Math.hypot(ux, uy);
      if (!(d > 1e-6)) { ux = this.env.bcx - n[3]; uy = this.env.bcy - n[4]; d = Math.hypot(ux, uy) || 1; }
      const mx = (ux / d) * (need + 0.01), my = (uy / d) * (need + 0.01);
      translate(L.disp, mx, my); translate(R.disp, mx, my);
      this.eyePushX += mx; this.eyePushY += my;
    }
  }

  // The rig on one eye: its height (open, shut, wide) about its own centre (the eye channels' move is added to the
  // pointer's gaze by _display, so the two are limited together: eyeLimit).
  _eyeRig(out) {
    const r = this.rig, f = r.eyeOpen.v * (1 + r.eyeWide.v);
    if (f !== 1) {
      let x = 0, y = 0;
      for (let i = 0; i < out.length; i += 2) { x += out[i]; y += out[i + 1]; }
      const n = out.length / 2;
      scale(out, x / n, y / n, 1, f);
    }
  }
}

function rotate(p, ox, oy, a) {
  if (!a) return;
  const c = Math.cos(a), s = Math.sin(a);
  for (let i = 0; i < p.length; i += 2) {
    const x = p[i] - ox, y = p[i + 1] - oy;
    p[i] = ox + x * c - y * s; p[i + 1] = oy + x * s + y * c;
  }
}
function translate(p, dx, dy) { for (let i = 0; i < p.length; i += 2) { p[i] += dx; p[i + 1] += dy; } }
// The body's own motion that carries the eyes too (motion of the whole creature).
const CARRIED = new Set(['bob', 'shift', 'swing']);
// The least distance between an open polyline a and a closed one b (centre lines), and where: [d, ax, ay, bx, by];
// null when nothing of b comes within `within` of a's box (only b's parts that do are measured).
function nearest(a, b, within) {
  const best = [Infinity, 0, 0, 0, 0], na = a.length / 2, nb = b.length / 2;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i < na; i++) {
    x0 = Math.min(x0, a[2 * i]); x1 = Math.max(x1, a[2 * i]); y0 = Math.min(y0, a[2 * i + 1]); y1 = Math.max(y1, a[2 * i + 1]);
  }
  x0 -= within; y0 -= within; x1 += within; y1 += within;
  const out = (x, y) => x < x0 || x > x1 || y < y0 || y > y1;
  const seg = (px, py, x0, y0, x1, y1, pFirst) => {
    const vx = x1 - x0, vy = y1 - y0, L = vx * vx + vy * vy, t = L ? Math.max(0, Math.min(1, ((px - x0) * vx + (py - y0) * vy) / L)) : 0;
    const qx = x0 + t * vx, qy = y0 + t * vy, d = Math.hypot(px - qx, py - qy);
    if (d < best[0]) { best[0] = d; if (pFirst) { best[1] = px; best[2] = py; best[3] = qx; best[4] = qy; } else { best[1] = qx; best[2] = qy; best[3] = px; best[4] = py; } }
  };
  let any = false;
  for (let j = 0; j < nb; j++) {
    const k = (j + 1) % nb, bx = b[2 * j], by = b[2 * j + 1], cx = b[2 * k], cy = b[2 * k + 1];
    if (Math.max(bx, cx) < x0 || Math.min(bx, cx) > x1 || Math.max(by, cy) < y0 || Math.min(by, cy) > y1) continue;
    any = true;
    for (let i = 0; i < na; i++) seg(a[2 * i], a[2 * i + 1], bx, by, cx, cy, true);
    if (!out(bx, by)) for (let i = 0; i + 1 < na; i++) seg(bx, by, a[2 * i], a[2 * i + 1], a[2 * i + 2], a[2 * i + 3], false);
  }
  return any ? best : null;
}
// Whether (x, y) lies inside the closed polyline p (even-odd).
function inside(p, x, y) {
  let c = false;
  for (let i = 0, n = p.length / 2, j = n - 1; i < n; j = i++) {
    const xi = p[2 * i], yi = p[2 * i + 1], xj = p[2 * j], yj = p[2 * j + 1];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}
function scale(p, ox, oy, sx, sy) { for (let i = 0; i < p.length; i += 2) { p[i] = ox + (p[i] - ox) * sx; p[i + 1] = oy + (p[i + 1] - oy) * sy; } }
