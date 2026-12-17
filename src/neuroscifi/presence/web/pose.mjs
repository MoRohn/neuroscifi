// The figure the whole body takes (docs/presence/EXPRESSIVE_FORM.md §Figure). Not a list of figures: one line of matter
// with sixteen continuous measures (how long it is drawn out, how far it bends, whether it winds, coils, narrows in the
// middle, stands on a foot, divides at its end, sends out rays). Every set of measures is a figure, and between any two lies a
// way that is a figure at every moment, so an arch can become a ring, a ring a coil and a coil a tree without a cut.
// What asks for a figure (imagine.mjs) only gives measures; this module eases them, says where each of the body's
// sixteen cells would sit, and the same springs, flow and rhythm as ever (organism.mjs) carry the matter there.
// Pure: no clock, no DOM, no Math.random.
import { clamp, ease, hash, lerp, rng, smooth } from './morphology.mjs';

export const CELLS = 16;
// Every measure with its range. At zero (and `head` in the middle) the line has no length: a plain round body.
export const MEASURES = Object.freeze({
  long: [0, 1], bend: [-1, 1], wave: [0, 1], waves: [0.5, 2.5], coil: [0, 1], tilt: [-Math.PI, Math.PI], taper: [-1, 1], waist: [-1, 1],
  bead: [0, 1], fork: [0, 1], rays: [0, 1], many: [2, 6], foot: [0, 1], cap: [0, 1], slim: [0, 1], head: [0, 1],
});
export const REST = Object.freeze({ long: 0, bend: 0, wave: 0, waves: 1.2, coil: 0, tilt: 0, taper: 0, waist: 0, bead: 0, fork: 0, rays: 0, many: 3, foot: 0, cap: 0, slim: 0, head: 0.5 });
const KEYS = Object.keys(MEASURES), TAU = Math.PI * 2, LONG = 92, AREA = 2620, STEPS = 48;
const turn = (a, b) => Math.atan2(Math.sin(b - a), Math.cos(b - a));
// [] when `m` gives only known measures within their range.
export function poseErrors(m) {
  if (m === null || typeof m !== 'object' || Array.isArray(m)) return ['not an object'];
  const n = Math.round(m.many ?? REST.many), lines = 1 + ((m.fork ?? 0) > 0.04 ? n : 0) + ((m.rays ?? 0) > 0.04 ? Math.max(3, n) : 0) + ((m.cap ?? 0) > 0.04 ? 2 : 0) + ((m.foot ?? 0) > 0.04 ? 2 : 0);
  if (lines > CELLS - 1) return ['more lines than the body has matter for'];
  return Object.entries(m).flatMap(([k, v]) => (!Object.hasOwn(MEASURES, k) ? [`${k}: unknown`] : !Number.isFinite(v) || v < MEASURES[k][0] - 1e-9 || v > MEASURES[k][1] + 1e-9 ? [`${k}: ${MEASURES[k].join('..')}`] : []));
}

// The lines of a figure: the spine, then what grows from its ends or its middle, each a list of [x, y, radius].
export function lines(m) {
  const L = LONG * m.long * (1 + 0.55 * m.slim), spine = [], turnAll = m.bend * Math.PI * 1.86;
  let x = 0, y = 0;
  const heading = (t) => m.tilt + turnAll * (t - 0.5) * (1 + 0.9 * m.coil * t) + (m.coil * Math.sign(m.bend || 1) * Math.PI * 1.5 * t * t) + 1.25 * m.wave * Math.cos(TAU * m.waves * t);
  for (let i = 0; i <= STEPS; i++) {
    const t = i / STEPS; spine.push([x, y, 0]);
    const a = heading(t + 0.5 / STEPS), d = (L / STEPS) * (1 - 0.45 * m.coil * t); x += Math.cos(a) * d; y += Math.sin(a) * d;
  }
  const out = [spine], end = spine.at(-1), root = spine[0], ahead = heading(1), behind = heading(0) + Math.PI, n = Math.round(m.many);
  const arm = (from, a, len, curl = 0) => { const pts = []; let ax = from[0], ay = from[1]; for (let i = 0; i <= 12; i++) { pts.push([ax, ay, 0]); const b = a + curl * (i / 12); ax += (Math.cos(b) * len) / 12; ay += (Math.sin(b) * len) / 12; } return pts; };
  if (m.fork > 0.04) for (let i = 0; i < n; i++) { const s = n === 1 ? 0 : i / (n - 1) - 0.5; out.push(arm(end, ahead + s * 2.3, 30 * m.fork * (1 - 0.25 * Math.abs(s)), -s * 0.9)); }
  if (m.rays > 0.04) { const c = spine[STEPS / 2], k = Math.max(3, n); for (let i = 0; i < k; i++) out.push(arm(c, m.tilt + (TAU * i) / k + 0.2, 35 * m.rays, 0.5 * Math.sign(m.bend || 1))); }
  if (m.cap > 0.04) for (const s of [-1, 1]) out.push(arm(end, ahead + (s * Math.PI) / 2, 19 * m.cap, -s * 0.5));
  if (m.foot > 0.04) for (const s of [-1, 1]) out.push(arm(root, behind + (s * Math.PI) / 2, 21 * m.foot));
  // how thick: the same matter however long the lines are, then narrower or fuller along them
  const len = out.reduce((a, l) => a + length(l), 0), thick = (-2 * len + Math.sqrt(4 * len * len + 4 * Math.PI * AREA * 0.86 * (1 - 0.62 * m.slim))) / TAU;
  out.forEach((l, k) => l.forEach((p, i) => {
    const t = i / (l.length - 1);
    p[2] = k === 0 ? thick * (1 + 0.62 * m.taper * (1 - 2 * t)) * (m.waist >= 0 ? 1 + m.waist * (0.42 - 1.02 * Math.sin(Math.PI * t) ** 2) : 1 + m.waist * (0.5 - 1.1 * Math.sin(Math.PI * t))) * (1 + 0.5 * m.bead * Math.cos(TAU * 3 * t)) : thick * lerp(0.95, 0.72, t);
    p[2] = clamp(p[2], 4, 28);
  }));
  return out;
}
const length = (l) => { let s = 0; for (let i = 1; i < l.length; i++) s += Math.hypot(l[i][0] - l[i - 1][0], l[i][1] - l[i - 1][1]); return s; };
const along = (l, t) => { const f = clamp(t, 0, 1) * (l.length - 1), i = Math.min(l.length - 2, Math.floor(f)), k = f - i, a = l[i], b = l[i + 1]; return [lerp(a[0], b[0], k), lerp(a[1], b[1], k), lerp(a[2], b[2], k)]; };

export class Pose {
  constructor(seed = 1) {
    const r = rng(hash(`pose ${seed}`));
    this.now = { ...REST }; this.goal = { ...REST }; this.v = Object.fromEntries(KEYS.map((k) => [k, 0]));
    this.hold = 0; this.want = 0; this.pace = 1.4; this.turns = 0;
    this.x = new Float64Array(CELLS); this.y = new Float64Array(CELLS); this.g = new Float64Array(CELLS).fill(1); this.thin = new Float64Array(CELLS);
    this.seat = Array.from({ length: CELLS }, (_, i) => i - 1);        // which place each cell takes; the nucleus (0) has its own
    this.round = Array.from({ length: CELLS - 1 }, (_, i) => { const a = i * 2.39996 + r() * 0.4, d = 15 * Math.sqrt((i + 0.6) / (CELLS - 1)); return [Math.cos(a) * d, Math.sin(a) * d]; });
    this.shapeKey = '';
  }
  get live() { return this.hold > 0.004; }
  // Take on a figure: `m` some measures (the others go to rest), `hold` 0..1 how much of the body it takes.
  take(m, hold = 0.9, pace = 1.4) {
    if (poseErrors(m).length) return false;
    this.goal = { ...REST, ...m }; this.want = clamp(hold, 0, 0.94); this.pace = clamp(pace, 0.4, 4); return true;
  }
  release() { this.want = 0; }

  tick(dt, px, py) {
    this.hold += (this.want - this.hold) * ease(dt, this.want > this.hold ? 1.5 : 0.9);
    if (!this.live && !this.want) { this.now = { ...this.goal }; return; }
    // measures are sprung, a little under their damping: a figure gathers speed, passes its mark slightly and settles
    const k = (2.1 * this.pace) ** 2, c = 1.55 * 2.1 * this.pace;
    for (const n of KEYS) { const d = n === 'tilt' ? turn(this.now.tilt, this.goal.tilt) : this.goal[n] - this.now[n]; this.v[n] += (k * d - c * this.v[n]) * dt; this.now[n] = n === 'tilt' ? this.now.tilt + this.v.tilt * dt : clamp(this.now[n] + this.v[n] * dt, ...MEASURES[n]); }
    const L = lines(this.now).slice(0, 12), weights = L.map((l, i) => length(l) * (i ? 0.85 : 1) + (i ? 0 : 6)), sum = weights.reduce((a, b) => a + b, 0), all = CELLS - 1;
    // the cells shared out along the lines, at least two to a limb, the rest by length
    const share = weights.map((w) => (w / sum) * all), counts = share.map((s, i) => Math.max(i ? 2 : 3, Math.floor(s))); let left = all - counts.reduce((a, b) => a + b, 0);
    while (left !== 0) { let best = -1, far = -Infinity; counts.forEach((n, i) => { const d = (share[i] - n) * Math.sign(left); if (d > far && (left > 0 || n > 1)) { far = d; best = i; } }); if (best < 0) break; counts[best] += Math.sign(left); left -= Math.sign(left); }
    const spots = []; let cx = 0, cy = 0, w = 0; const ball = 1 - smooth(this.now.long / 0.55), limbs = L.length > 1 ? 0.5 : 1;
    L.forEach((l, i) => { for (let j = 0; j < counts[i]; j++) { const t = i ? (j + 1) / counts[i] : counts[0] === 1 ? 0.5 : j / (counts[0] - 1), p = along(l, t), o = this.round[spots.length]; spots.push([p[0] + o[0] * ball * limbs, p[1] + o[1] * ball * limbs, p[2]]); } });
    for (const p of spots) { const k2 = p[2] * p[2]; cx += p[0] * k2; cy += p[1] * k2; w += k2; }
    cx /= w; cy /= w;
    const x0 = Math.min(...spots.map((p) => p[0] - p[2])), x1 = Math.max(...spots.map((p) => p[0] + p[2])), y0 = Math.min(...spots.map((p) => p[1] - p[2])), y1 = Math.max(...spots.map((p) => p[1] + p[2]));
    cx = lerp(cx, (x0 + x1) / 2, 0.75); cy = lerp(cy, (y0 + y1) / 2, 0.75);
    const fit = Math.min(1, 84 / Math.max(x1 - x0, y1 - y0, 1));
    // who goes where: worked out when the lines change in number, by trading places until no trade is shorter, so that
    // matter takes the near way and never passes through itself
    const key = counts.join();
    if (key !== this.shapeKey || !this.was) { this.shapeKey = key; this.was = true; this.assign(spots, cx, cy, px, py); }
    // the cells of each line in their order, from the cell it grows out of: organism.mjs keeps them joined there
    const at = new Map(); for (let i = 1; i < CELLS; i++) at.set(this.seat[i], i);
    let n0 = 0; this.chains = counts.map((n, i) => { const c = Array.from({ length: n }, (_, j) => at.get(n0 + j)); n0 += n; return c; });
    const s0 = this.chains[0]; this.first = s0[0]; this.last = s0.at(-1); this.middle = s0[s0.length >> 1]; this.chains.forEach((c, i) => { if (i) c.unshift(this.root(i)); });
    const e = along(L[0], this.now.head);
    this.put(0, (e[0] - cx) * fit, (e[1] - cy) * fit, clamp(e[2] / 12.5, 0.5, 1.12), dt);
    for (let i = 1; i < CELLS; i++) { const p = spots[this.seat[i]]; this.put(i, (p[0] - cx) * fit, (p[1] - cy) * fit, clamp((p[2] * (ball > 0.5 ? 0.62 : 0.86)) / 8.6, 0.42, 1.9), dt); }
    const slim = clamp(smooth((length(L[0]) - 40) / 60) * 0.5 + 0.5 * this.now.slim, 0, 1); for (let i = 0; i < CELLS; i++) this.thin[i] += (slim - this.thin[i]) * ease(dt, 4);
  }
  // the spine's cell that line i grows out of (the order of lines())
  root(i) {
    const m = this.now, n = Math.round(m.many); let k = 0;
    if (m.fork > 0.04) { k += n; if (i <= k) return this.last; }
    if (m.rays > 0.04) { k += Math.max(3, n); if (i <= k) return this.middle; }
    if (m.cap > 0.04) { k += 2; if (i <= k) return this.last; }
    return this.first;
  }
  assign(spots, cx, cy, px, py) {
    const d = (i, s) => { const dx = (px?.[i] ?? 0) - spots[s][0] + cx, dy = (py?.[i] ?? 0) - spots[s][1] + cy; return dx * dx + dy * dy; };
    for (let pass = 0; pass < 6; pass++) { let moved = false; for (let i = 1; i < CELLS; i++) for (let j = i + 1; j < CELLS; j++) { const a = this.seat[i], b = this.seat[j]; if (d(i, b) + d(j, a) + 1e-6 < d(i, a) + d(j, b)) { this.seat[i] = b; this.seat[j] = a; moved = true; } } if (!moved) break; }
  }
  put(i, x, y, g, dt) { const k = this.hold < 0.02 ? 1 : ease(dt, 7); this.x[i] += (x - this.x[i]) * k; this.y[i] += (y - this.y[i]) * k; this.g[i] += (g - this.g[i]) * k; }
}
