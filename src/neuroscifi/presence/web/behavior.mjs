// Gestures as data (docs/presence/MOTION_ENGINE.md §Behaviour engine; DESIGN_ENGINE §3.3 with amendment A4), played
// through the motion engine's pose rig (motion.mjs RIG, engine.pose). Each gesture has three beats: anticipation,
// action, follow-through; each beat is a duration and the rig's targets for it (offsets from rest: shiftX/shiftY in
// viewBox units, y down; lean in degrees, positive leans the top to the right; squash > 0 wider and lower, < 0
// taller, the area kept; eyeX/eyeY move the eye pair; eyeOpen -1 shuts both eyes). After the last beat the rig's
// springs settle back. Interrupting only changes targets: positions and speeds carry. A gesture lasts at most
// GESTURE_MAX_MS; the director keeps 600 ms between gestures (director.mjs). No uneven eyes anywhere (A4); tilt is a
// lean only; the eyes close only together, in a blink or a wake from shut. Gestures are named by what they do, never
// by a feeling. The idle row of §3.3 (look-around, blink, shift)
// is not here: it is package L2c's, and never comes from an event.
//
// Posture: what is held while a fact lasts (today only lean-in: eyes to the ask box, then the body tips and moves
// toward it, while the person types there); a gesture plays on top of it, and the two add up within the rig's limits.
//
// The eyes' whole travel (the drawing's own look is in the drawn eyes; the pointer's gaze and the rig's eye channels
// add to it) is limited per scene so an eye never comes nearer the outline than EYE_FLOOR (eyeLimiter, given to the
// engine by presence.mjs); on each drawn frame the engine keeps the same floor against the outline as drawn
// (motion.mjs _eyesOff).

import { RIG, RIG_TRAVEL, RIG_EYE_TRAVEL } from './motion.mjs';
import { STROKE } from './contracts.mjs';
import { lineDistance } from './geometry.mjs';

export const GESTURE_MAX_MS = 900;

const beat = (ms, to) => Object.freeze({ ms, to: Object.freeze(to) });
// hush: [from, for] ms: the whole figure is held still (the idle motion too: motion.mjs hush) for that part;
// from: rig values the gesture starts from, set at once (motion.mjs place)
const gesture = (what, beats, { hush = null, from = null } = {}) => Object.freeze({ what, beats: Object.freeze(beats),
  ms: beats.reduce((s, b) => s + b.ms, 0), hush: hush && Object.freeze(hush), from: from && Object.freeze(from) });
// Each gesture's main movement is on a channel, or a direction of one, that no other gesture uses, and moves some part
// of the figure at least 3 px on a 240 px figure (1.4 units): nod shiftY down, perk shiftY up, settle squash (wider
// and lower), shake shiftX both ways, tilt lean, wake eyeOpen from shut, yield one blink then a held stillness, still
// nothing at all; doze (a slow sink) plays only on the resting drawing.
export const GESTURES = Object.freeze({
  nod: gesture('a quick dip and back',
    [beat(140, { shiftY: -1.5 }), beat(200, { shiftY: 3, squash: 0.04 }), beat(260, { shiftY: 0.5, squash: 0.01 })]),
  perk: gesture('a plain lift, eased back',
    [beat(120, { shiftY: 0.3 }), beat(320, { shiftY: -3 }), beat(360, { shiftY: -1.4 })]),
  // the end of a task, whatever its outcome (completed, partial, not answered): a slow breath out, no lift
  settle: gesture('wider and lower (a breath out), eased back',
    [beat(220, { squash: 0.03 }), beat(380, { squash: 0.07 }), beat(300, { squash: 0.035 })]),
  // a failed task: everything stops, the idle motion too (no droop, no eye sign)
  still: gesture('everything stops and holds',
    [beat(200, {}), beat(300, {}), beat(200, {})], { hush: [0, 700] }),
  tilt: gesture('a 5° lean (no eye sign), held a moment, settle',
    [beat(120, { lean: -1 }), beat(380, { lean: 5 }), beat(360, { lean: 2.5 })]),
  shake: gesture('left, right, left, settle',
    [beat(160, { shiftX: -5.8 }), beat(240, { shiftX: 4.6 }), beat(200, { shiftX: -2.4 })]),
  // the person spoke over the answer: the figure gives way (one blink, then held still), no recoil
  yield: gesture('one blink, then held still',
    [beat(130, { eyeOpen: -1 }), beat(70, {}), beat(400, {})], { hush: [200, 400] }),
  wake: gesture('the eyes open from shut with a stretch, eased back',
    [beat(120, { eyeOpen: -1 }), beat(380, { squash: -0.05 }), beat(380, { squash: -0.02 })], { from: { eyeOpen: 0 } }),
  doze: gesture('a slow sink, then settle (the drawing closes the eyes)',
    [beat(160, { squash: -0.01 }), beat(420, { squash: 0.05, shiftY: 1.5 }), beat(300, { squash: 0.02, shiftY: 0.6 })]),
});
export const LEAN_IN = Object.freeze({ what: 'eyes to the ask box, then the body tips (6°) and moves (3.5 units) toward it, held while the person types',
  eyesFirstMs: 120, eye: 2.4, lean: 6, move: 3.5 });
// The eyes in motion (the drawn look plus the pointer's gaze and the rig's eye channels) keep EYE_FLOOR units of clear
// space to the outline, ink to ink, in every direction, measured per direction (no mirroring: a figure whose eyes are
// drawn off-centre may look further one way than the other). It is not the drawings' own rule (2 units at rest,
// CHARACTER.md): it keeps an eye off the outline. The limit here is against the outline at rest; what moves the
// outline against the eyes on a drawn frame (its flow, the breath, a squash) is caught by the engine (motion.mjs
// _eyesOff). As the pointer turns, the reach changes by at most EYE_STEP units per degree, without steps.
export const EYE_FLOOR = 1.1;
export const EYE_STEP = 0.1;
const STEP_MIN = 0.02;                                            // the walk's smallest step
const SIDE = RIG_EYE_TRAVEL * Math.sin(Math.PI / 180) * 1.01;     // a degree aside at the furthest travel
const WINDOW = Math.ceil(RIG_EYE_TRAVEL / EYE_STEP);              // 30 degrees: beyond that the slope bound is never the least

// The clear space between the eyes, moved by (dx, dy), and the outline (ink edge to ink edge); null without them.
export function eyeRoom(scene, dx = 0, dy = 0) {
  const s = scene?.slots, b = s?.body;
  if (!b?.pts || !s.eyeL?.pts || !s.eyeR?.pts) return null;
  return Math.min(...[s.eyeL, s.eyeR].map((e) => lineDistance(e.pts, b.pts, dx, dy)
    - (STROKE[e.width] ?? STROKE.bold) / 2 - (STROKE[b.width] ?? STROKE.bold) / 2));
}

// The same, fast, for one scene: only the parts of the outline near enough to matter (within the eyes' box grown by
// the furthest travel, the rule and both strokes), each a run of the outline's points. Beyond those the room is more
// than anything asked of it here.
function roomOf(scene) {
  const s = scene.slots, b = s.body, half = (w) => (STROKE[w] ?? STROKE.bold) / 2;
  const eyes = [s.eyeL, s.eyeR].map((e) => ({ pts: e.pts, h: half(e.width) + half(b.width) }));
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const e of eyes) for (let i = 0; i < e.pts.length; i += 2) {
    x0 = Math.min(x0, e.pts[i]); x1 = Math.max(x1, e.pts[i]); y0 = Math.min(y0, e.pts[i + 1]); y1 = Math.max(y1, e.pts[i + 1]);
  }
  const grow = RIG_EYE_TRAVEL + EYE_FLOOR + STROKE.bold + 1, n = b.pts.length / 2;
  const near = Array.from({ length: n }, (_, i) => b.pts[2 * i] > x0 - grow && b.pts[2 * i] < x1 + grow
    && b.pts[2 * i + 1] > y0 - grow && b.pts[2 * i + 1] < y1 + grow);
  const keep = near.map((v, i) => v || near[i - 1] || near[i + 1]);   // a segment with one end near is kept whole
  const runs = [];
  let cur = null;
  for (let i = 0; i < n; i++) {
    if (keep[i]) (cur ??= []).push(b.pts[2 * i], b.pts[2 * i + 1]);
    else if (cur) { runs.push(cur); cur = null; }
  }
  if (cur) runs.push(cur);
  return (dx, dy) => {
    let r = Infinity;
    for (const e of eyes) for (const run of runs) r = Math.min(r, lineDistance(e.pts, run, dx, dy) - e.h);
    return r;
  };
}

// How far the eyes may travel from where they are drawn in direction u (a unit vector), the room staying at least
// `low` less STEP_MIN all the way (at most RIG_EYE_TRAVEL). The room changes no faster than the travel, so from a
// point with g units to spare the next g units are safe: steps of the spare (at least STEP_MIN) walk out to the first
// place the room would fall short, whatever the outline's shape.
function reachAlong(room, u, low) {
  let k = 0, last = 0;
  for (;;) {
    const g = room(u.x * k, u.y * k) - low;
    if (g < 0) return last;
    last = k;
    if (k >= RIG_EYE_TRAVEL) return RIG_EYE_TRAVEL;
    k = Math.min(RIG_EYE_TRAVEL, k + Math.max(g, STEP_MIN));
  }
}

// How far the eyes may travel in direction u (a unit vector) keeping EYE_FLOOR to the outline all the way: the walk
// keeps at least EYE_FLOOR at every point it tries and EYE_FLOOR - STEP_MIN between them. The limiter walks each whole
// degree with SIDE more, so its reach holds for every direction within a degree of it: every move it allows keeps
// EYE_FLOOR - STEP_MIN or more against the outline at rest.
export function eyeReach(scene, u) {
  if (eyeRoom(scene) === null) return RIG_EYE_TRAVEL;
  return reachAlong(roomOf(scene), u, EYE_FLOOR);
}

// The engine's limit on the eyes' whole offset for one scene (motion.mjs eyeLimit; its `floor` is the rule the
// engine keeps on each drawn frame). Per whole degree, the reach is smoothed so it changes by at most EYE_STEP per
// degree (the lower envelope: the least of reach(d + k) + EYE_STEP·|k| over k within WINDOW degrees; never more than
// the reach itself); between two whole degrees it is interpolated (each holds within a degree of itself, SIDE), so it
// has no steps. Worked out when first needed, per degree.
export function eyeLimiter(scene) {
  if (eyeRoom(scene) === null) return (dx, dy) => { const m = Math.hypot(dx, dy); return m > RIG_EYE_TRAVEL ? [(dx * RIG_EYE_TRAVEL) / m, (dy * RIG_EYE_TRAVEL) / m] : [dx, dy]; };
  const room = roomOf(scene), raw = new Map(), smooth = new Map();
  const norm = (deg) => ((deg % 360) + 360) % 360;
  const reachAt = (deg) => {
    const k = norm(deg), a = (k * Math.PI) / 180;
    if (!raw.has(k)) raw.set(k, reachAlong(room, { x: Math.cos(a), y: Math.sin(a) }, EYE_FLOOR + SIDE));
    return raw.get(k);
  };
  const smoothAt = (deg) => {
    const k = norm(deg);
    if (!smooth.has(k)) {
      let r = RIG_EYE_TRAVEL;
      for (let j = -WINDOW; j <= WINDOW; j++) r = Math.min(r, reachAt(k + j) + EYE_STEP * Math.abs(j));
      smooth.set(k, r);
    }
    return smooth.get(k);
  };
  return Object.assign((dx, dy) => {
    const m = Math.hypot(dx, dy);
    if (!(m > 0)) return [0, 0];
    const ux = dx / m, uy = dy / m, deg = (Math.atan2(uy, ux) * 180) / Math.PI, d0 = Math.floor(deg), f = deg - d0;
    const r = Math.min(m, smoothAt(d0) * (1 - f) + smoothAt(d0 + 1) * f);
    return [ux * r, uy * r];
  }, { floor: EYE_FLOOR });
}

const CHANNELS = ['shiftX', 'shiftY', 'lean', 'squash', 'eyeX', 'eyeY', 'eyeOpen', 'eyeWide'];
const REST = Object.freeze({ shiftX: 0, shiftY: 0, lean: 0, squash: 0, eyeX: 0, eyeY: 0, eyeOpen: 1, eyeWide: 0 });
const unit = (d) => {
  const x = Number.isFinite(d?.x) ? d.x : 0, y = Number.isFinite(d?.y) ? d.y : 0, m = Math.hypot(x, y);
  return m > 1 ? { x: x / m, y: y / m } : { x, y };
};
// a full set of targets kept inside the rig's hard limits (each channel, and the two travel vectors), so what is
// asked is what is drawn: a posture and a gesture together never ask for more than the rig allows
export function withinRig(t) {
  const out = {};
  for (const k of CHANNELS) out[k] = Math.min(RIG[k].hi, Math.max(RIG[k].lo, t[k]));
  for (const [a, b, r] of [['shiftX', 'shiftY', RIG_TRAVEL], ['eyeX', 'eyeY', RIG_EYE_TRAVEL]]) {
    const m = Math.hypot(out[a], out[b]);
    if (m > r) { out[a] = (out[a] * r) / m; out[b] = (out[b] * r) / m; }
  }
  return out;
}
// a beat's targets
export const targetsOf = (b) => ({ ...b.to });
// lean-in's targets: eyes only for its first moment, then the body tips and moves toward the box too
export function leanIn(d, phase) {
  const u = unit(d);
  const t = { eyeX: u.x * LEAN_IN.eye, eyeY: u.y * LEAN_IN.eye };
  if (phase > 0) Object.assign(t, { lean: u.x * LEAN_IN.lean, shiftX: u.x * LEAN_IN.move, shiftY: u.y * LEAN_IN.move });
  return t;
}

// Plays postures and gestures on an engine. timer: { set(fn, ms) -> id, clear(id) } (the page's clock: presence.mjs
// passes setTimeout; the checks pass a fake one); wake: called after each pose, so the page's frame loop leaves its
// ambient rate at once (presence.mjs). Every change of beat or posture poses the whole rig: rest + the
// posture's targets + the beat's targets; with neither, the rig relaxes. Nothing is stored in the engine while it
// ignores poses (reduced motion, dim): the next change poses again.
export class Performer {
  constructor(engine, timer, wake = () => {}) {
    this.engine = engine;
    this.timer = timer;
    this.wake = wake;
    this.posture = { name: 'upright', d: null, phase: 0 };
    this.gesture = null;          // { name, index, d }
    this.timers = { posture: 0, beats: [] };
    this.played = 0;
  }

  setPosture(name, d = null) {
    const u = unit(d);
    const same = this.posture.name === name && (name !== 'lean-in' || (this.posture.d && this.posture.d.x === u.x && this.posture.d.y === u.y));
    if (same) return;
    this._clear('posture');
    if (name === 'lean-in') {
      this.posture = { name, d: u, phase: 0 };
      this.timers.posture = this.timer.set(() => { this.timers.posture = 0; this.posture.phase = 1; this._apply(); }, LEAN_IN.eyesFirstMs);
    } else this.posture = { name: 'upright', d: null, phase: 0 };
    this._apply();
  }

  play(name) {
    if (!Object.hasOwn(GESTURES, name)) return false;
    this._clearBeats();
    const g = { name, index: 0 };
    this.gesture = g;
    this.played++;
    if (GESTURES[name].from) this.engine.place(GESTURES[name].from);
    // every beat boundary is timed from the start (no drift: the gesture lasts its own length, not more)
    let at = 0;
    this.timers.beats = GESTURES[name].beats.map((b, i, all) => {
      at += b.ms;
      return this.timer.set(() => {
        if (g !== this.gesture) return;
        if (i === all.length - 1) { this.gesture = null; this.timers.beats = []; } else g.index = i + 1;
        this._apply();
      }, at);
    });
    const h = GESTURES[name].hush;
    if (h) {
      const hush = () => { if (g === this.gesture) this.engine.hush(h[1] / 1000); };
      if (h[0] > 0) this.timers.beats.push(this.timer.set(hush, h[0])); else hush();
    }
    this._apply();
    return true;
  }

  stop() {
    this._clear('posture'); this._clearBeats();
    this.posture = { name: 'upright', d: null, phase: 0 };
    this.gesture = null;
    this.engine.relax();
    this.engine.hush(0);
  }

  _clear(which) { if (this.timers[which]) { this.timer.clear(this.timers[which]); this.timers[which] = 0; } }
  _clearBeats() { for (const t of this.timers.beats) this.timer.clear(t); this.timers.beats = []; }

  // the rig's targets now: rest + posture + the beat
  targets() {
    const sum = { ...REST };
    const p = this.posture.name === 'lean-in' ? leanIn(this.posture.d, this.posture.phase) : {};
    const g = this.gesture ? targetsOf(GESTURES[this.gesture.name].beats[this.gesture.index]) : {};
    for (const part of [p, g]) for (const [k, v] of Object.entries(part)) if (CHANNELS.includes(k)) sum[k] += v;
    return withinRig(sum);
  }

  _apply() {
    if (!this.gesture && this.posture.name === 'upright') { this.engine.relax(); this.wake(); return; }
    if (this.engine.pose(this.targets())) this.wake();
  }
}
