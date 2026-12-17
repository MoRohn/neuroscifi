// The living body (docs/presence/MORPHOGENESIS.md §Body): sixteen soft cells that never stop existing. Nothing here
// plays anything: each cell has a place, a speed and a size, forces act on it, and the outline is wherever the matter
// happens to be. The forces come from the individual's own habits (its seats, lobes and rhythms: `instinct`), from the
// moment (the nerve's dimensions), from what it wants to express (expression.mjs) and from reflexes (motion.mjs: the
// pointer, typing, scrolling, the voice level, the gestures). All four act at once on the same matter.
// Time runs in fixed steps of 1/60 s whatever the screen does, and what is drawn lies between the last two steps, so
// the same inputs give the same body at 30, 60 or 144 frames a second. No DOM, no clock, no Math.random.
import { clamp, lerp, ease, smooth, finite, hash, rng, noise, drift, curl, gradAt, fieldAt, areaOf, Contour, loopsPath, ISO } from './morphology.mjs';
import { envelope, over, share, pull, expressionErrors, signature } from './expression.mjs';

export const CELLS = 16;
export const STEP = 1 / 60;
const GAZE = 5.4;                  // how far the eyes go to a pointer, in units
const GLANCE = 6;                  // how far they go when the work changes
const PRESS = 0.08;                // the most a run of keystrokes presses the body down, as a share of its height
const FACE = 8.5;                    // radius of the matter kept about the eyes
export const AREA = 2620;          // units squared: the drawn figure's own (canonical.mjs presentBody)
export const LIMIT = Object.freeze({ speed: 95, steps: 5, expressions: 3, floor: 81 });
const TAU = Math.PI * 2;
// the budget of a motion engine without one (a check that passes none): today's figure (motion.mjs MOTION.full)
const FREE = Object.freeze({ pace: 1, reach: 1, speed: Infinity, travel: Infinity, grow: Infinity, fade: Infinity, blink: 0.17, open: Infinity, matter: Infinity });
const SNAP = 'nsf.presence.body/1';
const CURRENT = new Set(['swirl', 'repel']);   // operators that act on where the matter is; the others on its seat
const FORM = new Set(['lobes', 'split', 'ring', 'chain', 'branch']);   // these say where matter goes; the rest bend what is there

export class Organism {
  constructor({ seed = 'neuro' } = {}) {
    const s = hash(seed);
    this.seed = s;
    this.r = rng(s);
    const own = rng(s ^ 0x9e3779b9);
    // the individual's habits: small constant leanings, the same on every device for the same name
    this.habit = { pace: 0.9 + 0.2 * own(), lobe: 0.9 + 0.2 * own(), tilt: (own() - 0.5) * 0.24, spark: (own() - 0.5) * 0.3 };
    this.t = 0; this.rest = 0; this.count = 0;
    this.p = new Float64Array(CELLS * 2); this.q = new Float64Array(CELLS * 2); this.v = new Float64Array(CELLS * 2);
    this.size = new Float64Array(CELLS); this.grow = new Float64Array(CELLS).fill(1);
    this.phase = new Float64Array(CELLS); this.warm = new Float64Array(CELLS);
    this.seat = []; this.mass = 1; this.thin = 1; this.spin = 0; this.flow = 0; this.stray = 0; this.axis = own() * TAU; this.kick = { x: 0, v: 0 }; this.started = -9; this.turn = { x: 0, y: 0, to: 0, side: 1, left: 0 }; this.loud = 0;
    for (let i = 0; i < CELLS; i++) {
      // the nucleus (cell 0) carries the eyes, up and to the right as the individual has always been drawn
      const outer = i > 5, a = i === 0 ? -0.5 : outer ? ((i - 6) / 10) * TAU + 0.12 : ((i - 1) / 5) * TAU + 0.5;
      this.seat.push({ a, d: i === 0 ? 0.42 : outer ? 1 : 0.42, w: 0.75 + 0.5 * own() });
      this.size[i] = i === 0 ? 13.2 : outer ? 7.6 + 1.5 * own() : 9.6;
      this.phase[i] = own() * 1.5;
      this.p[2 * i] = this.q[2 * i] = 50 + Math.cos(a) * 8; this.p[2 * i + 1] = this.q[2 * i + 1] = 50 + Math.sin(a) * 8;
    }
    this.centre = { x: 50, y: 50, vx: 0, vy: 0 };
    this.face = { x: this.p[0], y: this.p[1], vx: 0, vy: 0, px: this.p[0], py: this.p[1] };
    this.eye = { closed: 0, shut: false, keen: 0, blink: 0, next: 3, lx: 0, ly: 0, gx: 0, gy: 0, glance: 2 };
    this.spark = { a: -0.9, len: 0, at: [34, 34, 34] };
    this.expr = [];           // { e, t, end, source, id }: what is being expressed now, the newest last
    this.past = [];           // operator weights of the last expressions (signature), for composing the next
    this.inner = 0; this.speed = 0; this.lively = false; this.shown = {};
    this.cells = new Float64Array(CELLS * 3 + 3); this.contour = new Contour();
    this.figure = null;       // the figure the whole body takes (pose.mjs), or null
    this.stage = null;        // what it does something with (stage.mjs), in the same steps of time, or null
    this.limbs = null;        // matter drawn out toward what it holds (stage.mjs): lines of [x, y, r], or null
    this.room = null;         // { x, y, k }: where its own middle goes and how small it keeps itself beside what it holds
    this.beside = null;       // the things that stand beside it, [x, y, radius] each: it gives them room
    this.regard = null;       // { x, y, s }: what it looks at, in the figure's units
    this.form = null;         // how the matter is shared among what is being talked about (form.mjs), or null
    this.avoid = null;        // a sign's place: [x, y, how much room it needs]
    this.home = own() * 40; this.orbit = 3;
    for (let i = 0; i < 240; i++) this.tick(CALM, null);   // it is already itself when first seen
    this.q.set(this.p); this.face.px = this.face.x; this.face.py = this.face.y;
  }

  // ---- what it expresses ------------------------------------------------------------------------------------------
  // Take on a checked expression. The ones before it are let go at their own pace, not stopped. False when refused.
  express(e, { source = 'wording', id = null } = {}) {
    if (expressionErrors(e).length) return false;
    this.release();
    this.expr.push({ e, t: 0, end: null, source, id });
    if (this.expr.length > LIMIT.expressions) this.expr.shift();
    this.past.push(signature(e));
    if (this.past.length > 6) this.past.shift();
    return true;
  }
  release() { for (const x of this.expr) if (x.end === null) x.end = 0; }
  get expressing() { const x = this.expr.at(-1); return x && x.end === null ? x : null; }

  // ---- time -------------------------------------------------------------------------------------------------------
  // dt: real seconds since the last frame. `reflex`: the motion engine (its env and rig), or null.
  advance(dt, nerve, reflex = null) {
    this.rest = Math.min(this.rest + clamp(finite(dt), 0, 0.25), STEP * (LIMIT.steps + 0.999));
    while (this.rest >= STEP) { this.rest -= STEP; nerve.step(STEP, reflex?.level ?? null); this.tick(nerve, reflex); }
    if (!this.sound()) throw new Error('the body left the numbers it can be drawn with');
  }
  sound() { for (const a of [this.p, this.v]) for (let i = 0; i < a.length; i++) if (!Number.isFinite(a[i])) return false; return Number.isFinite(this.mass + this.face.x + this.face.y + this.centre.x + this.centre.y + this.spark.len); }

  tick(nerve, reflex) {
    const dt = STEP, n = nerve.now, env = reflex?.env ?? null, bud = reflex?.budget ?? FREE, calm = clamp((env?.calm ?? 1) * clamp(finite(reflex?.vigor, 1), 0.2, 1.4), 0.15, 1.4) * (1 - 0.9 * clamp(nerve.hush, 0, 1)), level = nerve.level;
    this.t += dt; this.count++;
    if (this.stage?.busy || (this.stage && this.stage.d.verb !== 'rest')) { try { this.stage.tick(dt, this); } catch { this.stage = this.limbs = this.room = this.regard = this.beside = null; } }
    const t = this.t, S = this.seed, pace = this.habit.pace, { p, v, q, seat } = this;
    q.set(p); this.face.px = this.face.x; this.face.py = this.face.y;
    const vit = n.vitality, rest = smooth((0.42 - vit) / 0.34);    // 1: it lies on the ground; 0: it holds itself up

    // what is being expressed, and what it asks of the matter
    let visc = 0, tens = 0, elas = 0, move = 0, cplx = 0;
    const live = [];
    for (const x of this.expr) {
      x.t += dt; if (x.end !== null) x.end += dt;
      const en = envelope(x.e, x.t, x.end) * (1 - 0.85 * rest);
      if (en > 0) { visc += en * (x.e.material.viscosity - 0.5); tens += en * (x.e.material.tension - 0.5); elas += en * (x.e.material.elasticity - 0.5); move += en * (x.e.movement - 0.4); cplx += en * x.e.complexity; }
      const reach = lerp(1, 0.72, x.e.abstraction);
      for (const o of x.e.operators) { const w = share(o, en) * reach; if (w) live.push([o, w, x.t]); }
    }
    this.expr = this.expr.filter((x) => !over(x.e, x.t, x.end));
    // composition: forms first, the strongest last, then the fields that bend whatever form there is; each acts on what
    // the ones before it left, so a mix is a new thing and not the average of its parts
    live.sort((a, b) => (FORM.has(b[0].op) ? 1 : 0) - (FORM.has(a[0].op) ? 1 : 0) || a[1] - b[1]);

    // the material: how fast matter follows, how much it overshoots, how strongly it is stirred
    const stiff = lerp(4.5, 13, clamp(0.35 + 0.35 * n.focus + 0.25 * n.energy + 0.5 * tens, 0, 1));
    const damp = 2 * Math.sqrt(stiff) * clamp(0.86 + 0.7 * visc - 0.5 * elas - 0.18 * n.energy, 0.5, 1.35);
    const stir = calm * (1.6 + 5 * n.energy + 3.5 * n.flexibility + 4 * Math.max(0, move)) * (1 - 0.75 * rest);
    this.flow += dt * pace * calm * (0.05 + 0.17 * n.energy + 0.08 * n.breadth);
    this.spin += dt * pace * calm * (0.105 * drift(t * 0.021, 3, S) + 0.2 * n.inward * (1 - 0.6 * n.receptive));
    this.axis += dt * 0.11 * calm;
    // the drop of background work wanders over the side away from the three strokes; it never goes round in laps
    this.stray += dt * (0.16 + 0.5 * n.uncertainty);   // summed, never t times a rate: that would jump further the longer the page is open
    this.orbit = 3 + clamp(3.2 * noise(this.t * 0.07, this.home, 0.5, 23), -1.35, 1.35);

    // where the whole body is: it drifts, leans to the pointer, is carried by scrolling and lies low when it rests
    const c = this.centre, rig = reflex?.rig;
    const cx = 50 + 1.8 * drift(t * 0.05, 1, S) * calm + (env ? env.gx * 2.2 : 0) - (this.avoid && this.avoid[1] < 50 ? 5 : 0), cy = 50 + 1.6 * drift(t * 0.043, 2, S) * calm + (env ? env.gy * 1.4 + env.sway * 0.8 : 0) + 17 * rest - 2.6 * n.receptive * (1 - rest) + (this.avoid && this.avoid[1] < 50 ? 3 : 0);
    const B = this.room, bx = B ? B.x : 0, by = B ? B.y : 0, kept = B ? B.k : 1;       // it makes room for what it holds
    c.vx += (26 * (cx + bx - c.x) - 8.4 * c.vx) * dt; c.vy += (26 * (cy + by - c.y) - 8.4 * c.vy) * dt;
    const go = Math.hypot(c.vx, c.vy), most = bud.travel / bud.pace; if (go > most) { c.vx *= most / go; c.vy *= most / go; }      // Reduce Motion: the whole body goes slowly
    c.x += c.vx * dt; c.y += c.vy * dt;

    // rhythm: every cell has its own slow pulse; coherence draws them into one breath, doubt lets them fall apart
    let sx = 0, sy = 0;
    for (let i = 0; i < CELLS; i++) { sx += Math.cos(this.phase[i]); sy += Math.sin(this.phase[i]); }
    const order = Math.hypot(sx, sy) / CELLS, mean = Math.atan2(sy, sx), couple = 2.6 * n.coherence * n.coherence;
    const rate = pace * calm * (0.82 + 1.5 * n.energy + 0.4 * n.activation) * (1 - 0.45 * rest);
    const beat = (0.55 + 1.5 * n.activation + 1.3 * n.energy) * Math.min(calm, 1) * (1 + 0.5 * rest);

    // the resting outline: the four soft lobes the individual is known by, always a little elsewhere
    const L4 = (0.21 + 0.05 * drift(t * 0.037, 4, S)) * this.habit.lobe * (1 - 0.45 * n.focus) * (1 + 0.5 * n.breadth) * (1 - 0.8 * rest), L3 = 0.05 + 0.07 * drift(t * 0.045, 5, S) + 0.05 * n.growth + 0.05 * n.output, L2 = 0.07 + 0.07 * drift(t * 0.031, 6, S);
    const a4 = 0.5 + 0.5 * drift(t * 0.028, 7, S) + this.habit.tilt, a3 = 2.2 * drift(t * 0.023, 8, S), a2 = -1.1 + 1.4 * drift(t * 0.019, 9, S);
    const reach = 21.5 * (1 - 0.1 * n.focus + 0.16 * n.breadth + 0.05 * n.growth + 0.07 * n.output) * (1 - 0.2 * nerve.resolve) * kept, out = [0, 0, 1], u = [0, 0];
    const ax = Math.cos(this.axis), ay = Math.sin(this.axis);
    // the arrangement of what is being talked about: it says where each cell's seat is; everything else goes on as it
    // does (the pulse, the feelers, the flow, the material), and without one nothing below differs by a number
    const F = this.form; let H = 0;
    if (F) { F.px ??= new Float64Array(CELLS); F.py ??= new Float64Array(CELLS); for (let i = 0; i < CELLS; i++) { F.px[i] = p[2 * i] - c.x; F.py[i] = p[2 * i + 1] - c.y; } try { F.tick(dt); } catch { this.form = null; } if (this.form && F.live) H = F.hold * (1 - rest) * (1 - 0.7 * clamp(nerve.hush, 0, 1)); }
    const G = this.figure; let Q = 0;
    if (G) { G.px ??= new Float64Array(CELLS); G.py ??= new Float64Array(CELLS); for (let i = 0; i < CELLS; i++) { G.px[i] = p[2 * i] - c.x; G.py[i] = p[2 * i + 1] - c.y; } try { G.tick(dt, G.px, G.py); } catch { this.figure = null; } if (this.figure && G.live) Q = G.hold * (1 - rest) * (1 - 0.7 * clamp(nerve.hush, 0, 1)); H *= 1 - Q; }
    let top = 0;
    for (let i = 0; i < CELLS; i++) {
      const k = 2 * i, sAng = seat[i].a + (i === 0 ? 0.35 * drift(t * 0.03, 10, S) : this.spin), free = i > 5 ? 1 : 0.4;
      this.phase[i] = (this.phase[i] + dt * (rate * seat[i].w + couple * order * Math.sin(mean - this.phase[i]))) % TAU;
      // matter gathers at the lobes and leaves the waists
      const ang = sAng - (i === 0 ? 0 : 0.17 * (1 - rest) * Math.sin(4 * sAng - a4));
      let rad = seat[i].d * reach * (1 + L4 * Math.cos(4 * ang - a4) + L2 * Math.cos(2 * ang + a2) + L3 * Math.sin(3 * ang + a3));
      const still = rad;
      rad += beat * Math.sin(this.phase[i]) * free;
      // feelers: in doubt, or searching, single cells go out, feel about and come back; a warm one may leave for a while
      const feel = noise(this.stray, i * 3.7, 2.5, S);
      rad += free * calm * (Math.max(0, feel - 0.12) * (4 + 15 * n.uncertainty + 12 * n.breadth + 6 * n.flexibility) * (1 - rest));
      rad += 7 * Math.max(0, 0.62 - n.coherence) * noise(t * 0.5, i * 5.1, 6.5, S) * free * calm;   // held loosely: each part goes its own way
      let hx = Math.cos(ang) * rad, hy = Math.sin(ang) * rad;
      if (n.conflict > 0.02) {   // claims that disagree pull the matter to two sides, which keep their hold on each other
        const side = Math.sign(Math.cos(seat[i].a - 0.4) || 1), d = side * 15 * smooth(n.conflict * 1.5) * (0.82 + 0.18 * Math.sin(1.1 * t)); hx = hx * (1 - 0.3 * n.conflict) + ax * d; hy = hy * (1 - 0.3 * n.conflict) + ay * d;
      }
      hx *= 1 + (0.3 + 0.012 * hy) * rest; hy = hy * (1 - 0.36 * rest) - 2.4 * n.growth * (hy < 0 ? 1 : 0);
      let tx = hx, ty = hy, gr = 1;
      if (H > 0) { const wide = reach / 21.5, life = lerp(0.7, 0.3, F.thin[i]) * (rad - still); tx = lerp(hx, F.x[i] * wide + Math.cos(ang) * life, H); ty = lerp(hy, F.y[i] * wide + Math.sin(ang) * life, H); gr = lerp(1, F.g[i], H); }
      if (Q > 0) { const life = lerp(0.6, 0.3, G.thin[i]) * (rad - still); tx = lerp(tx, G.x[i] * kept + Math.cos(ang) * life, Q); ty = lerp(ty, G.y[i] * kept + Math.sin(ang) * life, Q); gr = lerp(gr, G.g[i], Q); }
      for (const [o, w0, at] of live) {
        const now = CURRENT.has(o.op), K = Math.max(H, Q), w = K > 0 ? w0 * (1 - (FORM.has(o.op) ? 0.95 : 0.65) * K) : w0;   // the arrangement says what; the forces then only say how
        pull(o, { i, n: CELLS, seat: sAng, depth: i === 0 ? 0.5 : seat[i].d, qx: now ? p[k] - c.x : tx, qy: now ? p[k + 1] - c.y : ty }, at, out);
        const m = Math.min(0.92, w); tx += (out[0] - tx) * m; ty += (out[1] - ty) * m; gr *= 1 + (out[2] - 1) * Math.max(0, m);
      }
      if (i === CELLS - 1 && nerve.apart > 0.01) {   // background work: this drop leaves, wanders and comes back when it ends
        const a = smooth(nerve.apart); const far = 46 + 3 * noise(this.t * 0.11, 4.2, this.home, 29); tx = lerp(tx, Math.cos(this.orbit) * far, a); ty = lerp(ty, Math.sin(this.orbit) * far, a); gr = lerp(gr, 0.5, a);
      }
      const far = Math.hypot(tx, ty); if (far > 44) { tx *= 44 / far; ty *= 44 / far; }   // the figure's own room
      const swell = (bud.matter * dt) / bud.pace; this.grow[i] += clamp(((i === 0 && H === 0 && Q === 0 ? Math.max(1, gr) : gr) - this.grow[i]) * ease(dt, 2), -swell, swell);
      // warmth: matter low in the body takes up heat and rises, matter high up gives it off and sinks
      const rel = (p[k + 1] - c.y) / 24;
      this.warm[i] += dt * ((0.25 + 0.9 * n.activation) * rel - 0.3 * this.warm[i]);
      curl(p[k] - c.x, p[k + 1] - c.y, this.flow, 24, S, u);
      const wall = H > 0 || Q > 0 ? Math.max(H > 0 ? F.thin[i] * H : 0, Q > 0 ? G.thin[i] * Q : 0) : 0, held = 1 - 0.7 * wall, firm = stiff * (1 + 0.8 * wall);   // a wall is firmer and less stirred, or it would fray
      const ux = u[0] * stir * held, uy = u[1] * stir * held - clamp(this.warm[i], -1, 1) * (3.2 + 9 * n.energy) * calm * free * held;
      let fx = firm * (c.x + tx - p[k]) + damp * (ux - v[k]), fy = firm * (c.y + ty - p[k + 1]) + damp * (uy - v[k + 1]);
      const R = this.size[i] * this.grow[i] * this.mass;
      for (let j = 0; j < CELLS; j++) if (j !== i) {   // matter keeps a little room: it can be pressed, not stacked
        const dx = p[k] - p[2 * j], dy = p[k + 1] - p[2 * j + 1], d = Math.hypot(dx, dy) || 0.01, room = 0.5 * (R + this.size[j] * this.mass);
        if (d < room) { const f = (26 * (room - d)) / d; fx += dx * f * 0.5; fy += dy * f * 0.5; }
      }
      const pad = 4.5 + 1.12 * R * (1 + 0.25 * level) + 6 * level, edge = 140;
      if (p[k] < pad) fx += edge * (pad - p[k]); else if (p[k] > 100 - pad) fx -= edge * (p[k] - 100 + pad);
      if (p[k + 1] < pad) fy += edge * (pad - p[k + 1]);
      const ground = lerp(100, LIMIT.floor, rest) - 0.92 * R;
      if (p[k + 1] > ground) fy -= lerp(edge, 320, rest) * (p[k + 1] - ground);
      if (this.avoid) { const dx = p[k] - this.avoid[0], dy = p[k + 1] - this.avoid[1], d = Math.hypot(dx, dy) || 1, room = this.avoid[2] + R; if (d < room) { fx += (dx / d) * 45 * (room - d); fy += (dy / d) * 45 * (room - d); } }
      if (this.beside) for (const [x, y, r] of this.beside) { const dx = p[k] - x, dy = p[k + 1] - y, d = Math.hypot(dx, dy) || 1, near = r + 0.7 * R; if (d < near) { fx += (dx / d) * 30 * (near - d); fy += (dy / d) * 30 * (near - d); } }
      v[k] += clamp(fx, -900, 900) * dt; v[k + 1] += clamp(fy, -900, 900) * dt;
      const sp = Math.hypot(v[k], v[k + 1]), cap = Math.min(LIMIT.speed, bud.speed / bud.pace); if (sp > cap) { v[k] *= cap / sp; v[k + 1] *= cap / sp; }
      p[k] = clamp(p[k] + v[k] * dt, pad - 1.5, 101.5 - pad); p[k + 1] = clamp(p[k + 1] + v[k + 1] * dt, pad - 1.5, 101.5 - pad);
      if (sp > top) top = sp;
    }
    this.speed += (top - this.speed) * ease(dt, 4);
    let g2 = 0; for (let i = 0; i < CELLS; i++) g2 += this.grow[i] * this.grow[i];
    this.thin = clamp(0.35 + 0.65 * g2 / CELLS, Math.min(lerp(0.95, 0.74, H), lerp(0.95, 0.4, Q)), 1.1);   // an open or branching form keeps its slender parts
    // the amount of matter stays the same: a body drawn out grows thin, one that gathers grows full
    if (this.count % 6 === 0) {
      this.load(this.p, 1);
      const area = areaOf(this.cells, CELLS, 5) || 1, goal = AREA * this.thin * (1 + 0.1 * n.growth + 0.18 * level - 0.08 * n.focus) * kept * kept;
      const most = (6 * STEP * bud.grow) / bud.pace;      // Reduce Motion: its size changes slowly
      this.mass = clamp(this.mass * (1 + clamp(0.45 * (Math.sqrt(goal / area) - 1), -most, most)), 0.7 * kept, 1.35);
    }
    this.inner += (clamp(0.95 * n.complexity * (0.3 + 0.7 * n.inward) + 0.9 * Math.max(0, cplx - 0.45) - 0.4 * rest, 0, 1) - this.inner) * ease(dt, 1.2);
    // a voice that falls is let go at once: the body settles by as much as the voice fell
    const heard = clamp(finite(reflex?.level), 0, 1);
    if (this.loud - heard > 0.2) { this.kick.v -= 2.2 * bud.reach * (this.loud - heard); this.loud = heard; } else this.loud = heard > this.loud ? heard : this.loud + (heard - this.loud) * ease(dt, 1.5);
    this.kick.v += (-170 * this.kick.x - 13 * this.kick.v) * dt; this.kick.x += this.kick.v * dt;
    const g = this.turn, there = (g.left -= dt) > 0 ? 1 : 0;       // a glance: there in a tenth of a second, held, then let go
    const glance = GLANCE * bud.reach, step = (want, now) => now + clamp((want - now) * ease(dt, there ? 30 : 2.5), (-bud.speed * dt) / bud.pace, (bud.speed * dt) / bud.pace);
    g.x = step(there * g.side * glance, g.x); g.y = step(there * g.to * glance * 0.6, g.y);
    this.look(dt, n, env, rest, calm, bud);
    this.flare(dt, n, nerve, rest, calm, bud);
    this.lively = this.speed > (this.lively ? 4.5 : 8) || level > 0.02 || !!reflex?.excited || (rig && reflex.rigOn);
  }

  // Attention: the eyes go to the pointer while someone points, else they wander a little; they close when the work
  // is inward or the body rests (with a margin both ways, so they never flutter), and blink now and then.
  // The work changed: one soft start through the whole body and a glance aside, at once (the matter itself follows at
  // its own pace). The glance is what a living thing does first when something new comes up: it looks.
  // `lift` -1..1: up when there is more to do than before, down when there is less.
  start(lift, reach = 1) { if (this.t - this.started > 0.8) { this.started = this.t; this.kick.v += 1.1 * reach * clamp(lift, -1, 1); this.turn.side = -this.turn.side; this.turn.to = lift > 0 ? -1 : 1; this.turn.left = 1.6; } }

  look(dt, n, env, rest, calm, B = FREE) {
    const e = this.eye, f = this.face, led = env && env.hold > 0;
    if ((e.glance -= dt) <= 0) { e.glance = 2.2 + 5.5 * this.r(); const a = this.r() * TAU, m = this.r() < 0.35 ? 0 : 0.35 + 0.5 * this.r(); e.gx = Math.cos(a) * m; e.gy = Math.sin(a) * m * 0.7; }
    const lx = led ? 0 : e.gx * calm * (1 - rest), ly = led ? 0 : e.gy * calm * (1 - rest);   // the pointer itself: draw()
    e.lx += (lx - e.lx) * ease(dt, 8); e.ly += (ly - e.ly) * ease(dt, 8);
    const inward = Math.max(1.05 * n.inward - 0.75 * n.receptive - 0.45 * n.output, 1.2 * rest - 0.4 * n.receptive);
    e.shut = e.shut ? inward > 0.36 : inward > 0.56;
    e.closed += clamp(((e.shut ? 1 : 0) - e.closed) * ease(dt, 5), (-B.open * dt) / B.pace, (B.open * dt) / B.pace);
    e.keen += (smooth((n.energy * n.focus - 0.4) / 0.2) - e.keen) * ease(dt, 3);
    if ((e.next -= dt) <= 0) { e.next = this.r() < 0.16 ? 0.32 : 2.8 + 6.5 * this.r(); if (!e.shut && calm > 0.2 * B.reach) e.blink = B.blink; }
    e.blink = Math.max(0, e.blink - dt);
    const tx = this.p[0] + e.lx * 3, ty = this.p[1] + e.ly * 2.4 + 1.5 * rest;
    f.vx += (190 * (tx - f.x) - 25 * f.vx) * dt; f.vy += (190 * (ty - f.y) - 25 * f.vy) * dt;
    const sp = Math.hypot(f.vx, f.vy), cap = B.speed / B.pace; if (sp > cap) { f.vx *= cap / sp; f.vy *= cap / sp; }
    f.x += f.vx * dt; f.y += f.vy * dt;
  }

  // The three strokes of colour ride just off the surface: longer when there is more going on, gone when it rests.
  flare(dt, n, nerve, rest, calm, B = FREE) {
    const go = (B.speed * dt) / B.pace;      // Reduce Motion: the strokes go no faster than the budget's speed
    const s = this.spark;
    // they keep to the side where it holds nothing: upward, away from the things
    let free = -0.88; if (this.beside?.length) { const m = this.beside.reduce((q, [x]) => q + x - this.centre.x - (this.room?.x ?? 0), 0) / this.beside.length; free = m > 6 ? -2.26 : m < -6 ? -0.88 : -0.12; }
    s.a += clamp(((free + this.habit.spark + 0.55 * drift(this.t * 0.04, 12, this.seed) + 0.5 * n.breadth * drift(this.t * 0.13, 13, this.seed)) - s.a) * ease(dt, 1.5), -go / 50, go / 50);
    const want = this.avoid && this.avoid[1] < 50 ? 0 : clamp(0.62 + 0.3 * n.activation + 0.5 * nerve.resolve + 0.12 * Math.sin(this.phase[3]) * calm, 0, 1.3) * (1 - rest) * (nerve.dim ? 0 : 1);
    const most = (Math.min(B.fade / 1.6, B.speed / 8) * dt) / B.pace; s.len += clamp((want - s.len) * ease(dt, want > s.len ? 4 : this.avoid ? 9 : 2), -most, most);
    if (this.count % 2) return;
    this.load(this.p, 1);
    for (let i = 0; i < 3; i++) {
      const a = s.a + (i - 1) * 0.33, dx = Math.cos(a), dy = Math.sin(a), c = this.centre;
      let d = 62; while (d > 8 && fieldAt(this.cells, CELLS, c.x + dx * d, c.y + dy * d) < ISO) d -= 1.5;
      s.at[i] += clamp((clamp(d, 18, 46) - s.at[i]) * ease(2 * dt, 5), -2 * go, 2 * go);
    }
  }

  load(p, blend) {   // the cells as the field wants them, between the last two steps
    for (let i = 0; i < CELLS; i++) { const k = 2 * i; this.cells[3 * i] = lerp(this.q[k], p[k], blend); this.cells[3 * i + 1] = lerp(this.q[k + 1], p[k + 1], blend); this.cells[3 * i + 2] = this.size[i] * this.grow[i] * this.mass; }
  }

  // ---- what is seen --------------------------------------------------------------------------------------------------
  // The drawing for this instant: paths in the figure's 100 x 100 units. `reflex`: the gestures' transform and voice.
  draw(nerve, reflex = null, { step = 2.3, inner = true } = {}) {
    const blend = clamp(this.rest / STEP, 0, 1), C = this.cells, n = nerve.now, env = reflex?.env, r = reflex?.rig, B = reflex?.budget ?? FREE;
    this.load(this.p, blend);
    // reflexes move the whole figure at once: the gesture rig, a keystroke's squash, the voice, a stage's ripple
    const q = (r ? r.squash.v : 0) - this.kick.x + (env ? PRESS * Math.tanh((env.squash * 0.45) / PRESS) : 0), ox = this.centre.x, oy = this.centre.y + 26, sxx = 1 + q, syy = 1 / (1 + q), th = r ? (r.lean.v * Math.PI) / 180 : 0, cs = Math.cos(th), sn = Math.sin(th);
    // a reflex does not go through the matter's slow springs: the gaze and a small lean are added as it is drawn
    const gx = env ? env.gx * (1 - 0.6 * this.eye.closed) : 0, gy = env ? env.gy * (1 - 0.6 * this.eye.closed) : 0;
    const mx = (r ? r.shiftX.v : 0) + 1.4 * gx, my = (r ? r.shiftY.v : 0) + 0.8 * gy, swell = 1 + 0.11 * B.reach * nerve.level;
    const place = (x, y) => { const X = (x - ox) * sxx * swell, Y = (y - oy) * syy * swell; return [ox + X * cs - Y * sn + mx, oy + X * sn + Y * cs + my]; };
    for (let i = 0; i < CELLS; i++) {
      const [x, y] = place(C[3 * i], C[3 * i + 1]); C[3 * i] = x; C[3 * i + 1] = y;
      if (i) C[3 * i + 2] *= 1 + nerve.level * 0.2 * B.reach * Math.sin(this.t * 9 + i * 2.4) + (env ? 0.16 * env.rippleA * Math.exp(-(Math.atan2(Math.sin(this.seat[i].a - env.rippleT * 4.5), Math.cos(this.seat[i].a - env.rippleT * 4.5)) ** 2) / 0.5) : 0);
    }
    const f = this.face, e = this.eye, open = (r ? clamp(r.eyeOpen.v * (1 + r.eyeWide.v), 0, 1.25) : 1) * (e.blink > 0 ? Math.abs(e.blink / (B.blink / 2) - 1) : 1);
    let [fx, fy] = place(lerp(f.px, f.x, blend), lerp(f.py, f.y, blend));
    fx += GAZE * gx + this.turn.x; fy += 0.7 * GAZE * gy + this.turn.y;
    if (this.regard && !(env && env.hold > 0)) { const dx = this.regard.x - fx, dy = this.regard.y - fy, m = Math.hypot(dx, dy) || 1, k = (this.regard.s * GAZE * B.reach * Math.min(1, m / 14)) / m; fx += dx * k; fy += 0.8 * dy * k; }   // it looks at what it is busy with; a pointer comes first
    if (r) { fx += r.eyeX.v; fy += r.eyeY.v; }
    const shut = smooth(e.closed * 2 - 1), tall = 3.5 * (1 - smooth(e.closed * 2)) * open, gap = lerp(3.6, 6.4, shut), wide = 3.6 * shut, keen = e.keen * (1 - shut);
    [fx, fy] = this.inside(fx, fy, gap + wide + 1.6 * keen, Math.max(tall, 1.4));
    [fx, fy] = this.within('eyes', [fx, fy], B);
    const eyeAt = (side) => {
      const x = fx + side * (gap + 1.2 * keen), pts = [];
      for (let i = 0; i <= 8; i++) { const s = i / 4 - 1; pts.push([x + wide * s + side * keen * 2.9 * (Math.abs(s) - 0.5), fy + tall * s + (2.9 * shut + 0) * (1 - s * s) - 1.2 * shut]); }
      return 'M' + pts.map((p) => `${p[0].toFixed(2)} ${p[1].toFixed(2)}`).join('L');
    };
    // a little matter always stays about the face: an opening beside the eyes would read as a third one
    C[3 * CELLS] = fx; C[3 * CELLS + 1] = fy; C[3 * CELLS + 2] = FACE;
    const limbs = this.limbs?.length ? this.limbs.map((l) => { const o = Float64Array.from(l); for (let i = 0; i < o.length; i += 3) [o[i], o[i + 1]] = place(o[i], o[i + 1]); return o; }) : null;
    // a figure drawn out thin stays one piece: its neighbouring cells are joined where they are now, wherever that is
    const G = this.figure, tied = G?.live && G.chains ? smooth((G.hold - 0.25) / 0.5) * (1 - 0.8 * smooth((0.42 - n.vitality) / 0.34)) : 0, sinews = limbs ?? [];
    if (tied > 0.05) for (const c of G.chains) if (c.length > 1) { const o = new Float64Array(3 * c.length); c.forEach((i, j) => { o[3 * j] = C[3 * i]; o[3 * j + 1] = C[3 * i + 1]; o[3 * j + 2] = Math.max(B.speed < Infinity ? 0 : 1, 0.68 * tied * C[3 * i + 2]); }); sinews.push(o); }      // Reduce Motion: a sinew grows in from nothing, it does not appear at once
    let loops = this.contour.loops(C, CELLS + 1, { step, limbs: sinews.length ? sinews : null });
    // where lines of matter meet, a chink can stay open: only a real opening is one, and never close under the eyes or beside them
    if (sinews.length) { const turn = Math.sign(loops.reduce((a, l) => (Math.abs(l.area) > Math.abs(a) ? l.area : a), 0)); loops = loops.filter((l) => { if (Math.sign(l.area) === turn) return true; if (Math.abs(l.area) < 45) return false; const x = l.pts.map((p) => p[0]), y = l.pts.map((p) => p[1]), mx = (Math.min(...x) + Math.max(...x)) / 2, top = Math.min(...y); return !(Math.abs(mx - fx) < 9 && top > fy); }); }
    let core = [];
    if (inner && this.inner > 0.14) {   // denser matter inside, drawn as a fine line that keeps clear of the eyes
      // and of everything below them: a curve under two marks would be a mouth (no cartoon faces)
      const mask = (x, y) => { const dx = (x - fx) / 23, dy = y < fy ? (y - fy) / 18 : 0; return smooth((Math.hypot(dx, dy) - 0.68) / 0.32); };
      core = this.contour.loops(C, CELLS, { step: step * 1.15, level: ISO * lerp(3.3, 2.7, this.inner), mask, least: 20 });
    }
    const s = this.spark, strokes = [], [bx, by] = place(this.centre.x, this.centre.y);
    if (s.len > 0.06) {
      const ends = [];
      for (let i = 0; i < 3; i++) { const a = s.a + (i - 1) * 0.33 + th, d = s.at[i] + 7.5, l = 8 * s.len * [0.92, 1.08, 0.86][i]; ends.push(bx + Math.cos(a) * d, by + Math.sin(a) * d, bx + Math.cos(a) * (d + l), by + Math.sin(a) * (d + l)); }
      const e = this.within('sparks', ends, B);
      for (let i = 0; i < 12; i += 4) strokes.push(`M${e[i].toFixed(2)} ${e[i + 1].toFixed(2)}L${e[i + 2].toFixed(2)} ${e[i + 3].toFixed(2)}`);
    } else this.shown.sparks = null;
    return { body: loopsPath(loops), loops, eyeL: eyeAt(-1), eyeR: eyeAt(1), shut: shut > 0, face: [fx, fy], inner: loopsPath(core), innerShow: smooth((this.inner - 0.14) / 0.5) * 0.45, core, sparks: strokes, sparkShow: clamp(s.len * 1.6, 0, 1) };
  }

  // Reduce Motion's last word on what is drawn (motion.mjs MOTION): the points of a part (the eyes, the strokes) move no
  // further from where they were last drawn than the budget's speed allows in the time between, whatever moved them.
  within(part, pts, B) {
    const now = this.t + this.rest, was = this.shown[part], most = was ? (B.speed * Math.max(0, now - was.t)) / B.pace : Infinity;
    let out = pts;
    if (most < Infinity && was.pts.length === pts.length) {
      out = pts.slice();
      for (let i = 0; i < pts.length; i += 2) { const dx = pts[i] - was.pts[i], dy = pts[i + 1] - was.pts[i + 1], m = Math.hypot(dx, dy); if (m > most) { out[i] = was.pts[i] + (dx * most) / m; out[i + 1] = was.pts[i + 1] + (dy * most) / m; } }
    }
    this.shown[part] = { t: now, pts: out };
    return out;
  }

  // The eyes stay in the matter: where the surface comes too near any end of them, they move inward along the field.
  inside(x, y, w, h) {
    const g = [0, 0, 0], need = 5.4;
    for (let k = 0; k < 10; k++) {
      let worst = Infinity, gx = 0, gy = 0;
      for (const [dx, dy] of [[-w, 0], [w, 0], [0, 0], [-w, -h], [w, -h], [-w, h], [w, h]]) {
        gradAt(this.cells, CELLS, x + dx, y + dy, g);
        const m = Math.hypot(g[1], g[2]), d = m > 1e-6 ? (g[0] - ISO) / Math.max(m, 0.03) : g[0] > ISO ? 99 : -9;
        if (d < worst) { worst = d; gx = m > 1e-6 ? g[1] / m : (this.cells[0] - x) / 10; gy = m > 1e-6 ? g[2] / m : (this.cells[1] - y) / 10; }
      }
      if (worst >= need) break;
      const s = clamp(need - worst, 0.05, 2.5); x += gx * s; y += gy * s;
    }
    return [x, y];
  }

  // ---- going on elsewhere --------------------------------------------------------------------------------------------
  // The body as it is now, as plain numbers (about 1 KB), so the next page takes up the same body, mid-movement.
  keep(nerve) {
    const cut = (a) => Array.from(a, (v) => Math.round(v * 1000) / 1000);
    return { schema: SNAP, seed: this.seed, t: this.t, rng: this.r.state(), p: cut(this.p), v: cut(this.v), phase: cut(this.phase), warm: cut(this.warm), grow: cut(this.grow), mass: this.mass, spin: this.spin, orbit: this.orbit, flow: this.flow, stray: this.stray, axis: this.axis,
      centre: cut([this.centre.x, this.centre.y]), spark: this.spark.a, closed: this.eye.closed, now: nerve ? cut(Object.values(nerve.now)) : null, past: this.past,
      expr: this.expr.map(({ e, t, end, source, id }) => ({ e, t, end, source, id })) };
  }
  resume(s, nerve) {
    const list = (a, n, m) => Array.isArray(a) && a.length === n && a.every((v) => Number.isFinite(v) && Math.abs(v) <= m);
    if (!s || s.schema !== SNAP || s.seed !== this.seed || !list(s.p, CELLS * 2, 140) || !list(s.v, CELLS * 2, LIMIT.speed) || !list(s.phase, CELLS, 10) || !list(s.warm, CELLS, 9) || !list(s.grow, CELLS, 3)
      || ![s.t, s.rng, s.mass, s.spin, s.orbit, s.flow, s.stray, s.axis, s.spark, s.closed].every(Number.isFinite) || !list(s.centre, 2, 140)) return false;
    this.p.set(s.p); this.q.set(s.p); this.v.set(s.v); this.phase.set(s.phase); this.warm.set(s.warm); this.grow.set(s.grow);
    this.t = s.t; this.r = rng(s.rng); this.mass = clamp(s.mass, 0.7, 1.35); this.spin = s.spin; this.orbit = s.orbit; this.flow = s.flow; this.stray = s.stray; this.axis = s.axis;
    Object.assign(this.centre, { x: s.centre[0], y: s.centre[1], vx: 0, vy: 0 });
    Object.assign(this.face, { x: s.p[0], y: s.p[1], px: s.p[0], py: s.p[1], vx: 0, vy: 0 });
    this.spark.a = clamp(s.spark, -4, 4); this.eye.closed = clamp(s.closed, 0, 1); this.eye.shut = s.closed > 0.5;
    const keys = nerve ? Object.keys(nerve.now) : [];
    if (nerve && list(s.now, keys.length, 1)) keys.forEach((k, i) => { nerve.now[k] = s.now[i]; });
    this.expr = (Array.isArray(s.expr) ? s.expr : []).filter((x) => x && Number.isFinite(x.t) && x.t >= 0 && (x.end === null || (Number.isFinite(x.end) && x.end >= 0)) && !expressionErrors(x.e).length).slice(-LIMIT.expressions);
    this.past = this.expr.map((x) => signature(x.e));
    return true;
  }
}

// What the body feels before any reading came: nothing in particular.
const CALM = Object.freeze({ apart: 0, now: Object.freeze({ activation: 0, focus: 0, breadth: 0, uncertainty: 0, conflict: 0, complexity: 0, energy: 0, inward: 0, receptive: 0, output: 0, growth: 0, coherence: 0.62, flexibility: 0.3, vitality: 0.6 }), resolve: 0, hush: 0, level: 0, dim: false });
