// What the entity does with its hands, so to say (docs/presence/EXPRESSIVE_FORM.md §Stage): the few things it has made
// (objects.mjs), where they are, what it does with them, and the matter it reaches out with. A thing leaves the body as
// a drop at the end of a limb, takes its form there, keeps its identity as long as it is talked about, changes form
// where it stands, and goes back as a drop. Everything has a place and a speed: what is held hangs on the limb that
// holds it, what is pushed gives way, and nothing appears or vanishes in mid air.
// A directive (imagine.mjs) says what is shown and what is done with it; this module only carries it out, in the body's
// own steps of time. Pure: no clock, no DOM, no Math.random.
import { clamp, ease, hash, lerp, noise, smooth } from './morphology.mjs';
import { FORMS, MOST, N, SITS, SIZES, build, drop, lens, mark, page, piece, way } from './objects.mjs';

export const STAGE_SCHEMA = 'nsf.presence.stage/1';
export const VERBS = Object.freeze(['rest', 'attend', 'present', 'turn', 'inspect', 'search', 'read', 'assemble', 'open', 'gather', 'plan', 'work', 'confirm', 'relate']);
export const ROLES = Object.freeze(['attend', 'inform', 'explore', 'insight', 'verified', 'unsure', 'trouble']);
export const RELATED = Object.freeze(['in', 'needs', 'against', 'then', 'over', 'like', 'with', 'apart']);
export const MOST_THINGS = 5, MOST_PATHS = 20, LIMBS = 2;
// asked to be calm without a budget (living.mjs calm): Reduce Motion's caps (motion.mjs MOTION.reduce) at the clock's pace
const CALM = Object.freeze({ pace: 1, speed: 6, travel: 2.5, turn: 0.4, grow: 0.08, fade: 1.2 });
const TOOLS = ['lens', 'page', 'way', 'mark'], ID = /^[\p{L}\p{N}’'-]{1,48}$/u, TAU = Math.PI * 2;

// [] when a directive is one this module may carry out; nothing else is ever shown.
export function directiveErrors(d) {
  if (d === null || typeof d !== 'object' || d.schema !== STAGE_SCHEMA) return ['not a directive'];
  const shape = (p, i) => !!p && Object.hasOwn(SIZES, p.size) && FORMS.includes(p.form) && typeof p.twice === 'boolean' && (i ? SITS.includes(p.sits) : p.sits === null);
  const e = [], thing = (v, at) => { if (v === null) return; if (typeof v !== 'object' || !ID.test(v.id ?? '') || !(v.line === null || (Array.isArray(v.line) && v.line.length > 0 && v.line.length <= MOST && v.line.every(shape)))) e.push(`${at}: an id and its shapes`); };
  for (const k of Object.keys(d)) if (!['schema', 'verb', 'subject', 'other', 'relation', 'tool', 'of', 'at', 'pieces', 'emphasis', 'side', 'why'].includes(k)) e.push(`${k}: unknown`);
  if (!VERBS.includes(d.verb)) e.push('verb: unknown'); thing(d.subject ?? null, 'subject'); thing(d.other ?? null, 'other');
  if ((d.relation ?? null) !== null && !(RELATED.includes(d.relation) && d.subject && d.other)) e.push('relation: one of the eight, between two things');
  if (d.subject && d.other && d.subject.id === d.other.id) e.push('other: another thing');
  if ((d.tool ?? null) !== null && !TOOLS.includes(d.tool)) e.push('tool: unknown');
  for (const [k, lo, hi] of [['of', 0, 99], ['at', 0, 99], ['pieces', 0, 3]]) if (d[k] !== undefined && !(Number.isInteger(d[k]) && d[k] >= lo && d[k] <= hi)) e.push(`${k}: ${lo}..${hi}`);
  if ((d.emphasis ?? null) !== null && !(ROLES.includes(d.emphasis?.role) && ['subject', 'other', 'tool', 'link'].includes(d.emphasis?.on))) e.push('emphasis: a role on one thing');
  if (d.side !== 1 && d.side !== -1) e.push('side: 1 or -1');
  return e;
}
export const NOTHING = Object.freeze({ schema: STAGE_SCHEMA, verb: 'rest', subject: null, other: null, relation: null, tool: null, emphasis: null, side: 1 });

class Thing {
  constructor(id, x, y, t) { Object.assign(this, { id, x, y, px: x, py: y, vx: 0, vy: 0, a: 0, pa: 0, va: 0, k: 3, pk: 3, vk: 0, born: t, formed: 0, leaving: false, alpha: 0, w: 0.8, h: 0.8, goal: { x, y, k: 10, a: 0 }, parts: [], key: '', z: 0 }); this.shape(drop(), ''); }
  // Take on another form: shape by shape, each point on its way from where it is.
  shape(b, key) {
    if (key === this.key && this.parts.length) return false;
    this.key = key; this.w = b.w; this.h = b.h;
    b.parts.forEach((p, i) => {
      let q = this.parts[i]; if (!q) { q = this.parts[i] = { at: new Float64Array(2 * N), was: new Float64Array(2 * N), v: new Float64Array(2 * N), seen: 0 }; for (let k = 0; k < N; k++) { q.at[2 * k] = p.pts[2 * k] * 0.08; q.at[2 * k + 1] = p.pts[2 * k + 1] * 0.08; } q.was.set(q.at); }
      Object.assign(q, { to: p.pts, open: p.open, hollow: p.hollow, full: !!p.full, tells: p.tells, gone: false, late: i * 0.16, since: 0 });
    });
    for (let i = b.parts.length; i < this.parts.length; i++) this.parts[i].gone = true;
    return true;
  }
  // How far the thing reaches from its middle toward an angle.
  reach(a) { const c = Math.cos(a - this.a) / Math.max(0.12, this.w / 2), s = Math.sin(a - this.a) / Math.max(0.12, this.h / 2); return this.k / Math.hypot(c, s); }
}

export class Stage {
  constructor(seed = 1) {
    this.seed = hash(`stage ${seed}`); this.t = 0; this.at = 0; this.things = []; this.d = NOTHING; this.calm = false; this.budget = null; this.ids = 0;
    this.limbs = Array.from({ length: LIMBS }, () => ({ e: 0, to: null, x: 50, y: 50, vx: 0, vy: 0, mx: 50, my: 50, mvx: 0, mvy: 0, line: new Float64Array(30) }));
    this.room = { x: 0, y: 0, k: 1 }; this.regard = { x: 50, y: 50, s: 0 }; this.link = { s: 0, want: 0 };
  }
  get busy() { return this.things.length > 0 || this.limbs.some((l) => l.e > 0.01) || Math.abs(this.room.x) + Math.abs(this.room.y) > 0.05 || this.room.k < 0.998; }
  thing(id) { return this.things.find((q) => q.id === id) ?? null; }

  // Carry out another directive. Things of the same id stay the same things. Returns false when it is refused.
  set(d, body) {
    if (directiveErrors(d).length) return false;
    const before = this.d; this.d = d;
    if (before.verb !== d.verb || before.subject?.id !== d.subject?.id || before.other?.id !== d.other?.id || before.tool !== d.tool) this.at = 0;
    const want = new Set([d.subject?.id, d.other?.id, d.tool && `~${d.tool}`, ...Array.from({ length: d.pieces ?? 0 }, (_, i) => `~piece${i}`)].filter(Boolean)), c = body?.centre ?? { x: 50, y: 50 };
    const need = (id, form, key, z) => {
      let q = this.thing(id);
      if (!q) {
        if (this.things.length >= MOST_THINGS + 2) { const i = this.things.findIndex((x) => !want.has(x.id)); if (i >= 0) this.things.splice(i, 1); }       // the oldest that is no longer wanted
        q = new Thing(id, c.x + 17 * d.side, c.y - 8, this.t); q.n = this.ids++; this.things.push(q);
      }
      q.leaving = false; q.z = z; q.next = { form, key };
    };
    if (d.subject) need(d.subject.id, d.subject.line ? build(d.subject.line) : drop(), JSON.stringify(d.subject.line), d.relation === 'in' ? 3 : 2);
    if (d.other) need(d.other.id, d.other.line ? build(d.other.line) : drop(), JSON.stringify(d.other.line), 1);
    if (d.tool) need(`~${d.tool}`, d.tool === 'lens' ? lens() : d.tool === 'page' ? page(3) : d.tool === 'mark' ? mark() : way(d.of || 4, d.at || 0, this.seed), `${d.tool} ${d.of ?? ''} ${d.at ?? ''}`, 4);
    for (let i = 0; i < (d.pieces ?? 0); i++) need(`~piece${i}`, piece(this.seed, i), `piece ${i}`, 1);
    for (const q of this.things) if (!want.has(q.id)) q.leaving = true;
    return true;
  }
  clear(body) { this.set(NOTHING, body); }

  // ---- where everything goes ------------------------------------------------------------------------------------------------
  // The composition of this moment: goals for the things, what is held by which limb, where the body keeps itself and
  // where it looks. Written in what is done with a thing, never in what the thing is.
  compose(body) {
    const { d, at } = this, s = d.side, t = this.t, m = this.calm ? 0.35 : 1, A = d.subject && this.thing(d.subject.id), B = d.other && this.thing(d.other.id), T = d.tool && this.thing(`~${d.tool}`), P = this.things.filter((q) => q.id.startsWith('~piece') && !q.leaving);
    const go = (q, x, y, k, a = 0) => { if (!q) return; const rx = (q.w * k) / 2 + 2, ry = (q.h * k) / 2 + 2; q.goal.x = clamp(x, -2 + rx, 102 - rx); q.goal.y = clamp(y, -2 + ry, 102 - ry); q.goal.k = k; q.goal.a = a; };
    const sway = (f, ph = 0) => m * Math.sin(t * f + ph), hold = [null, null]; let room = { x: 0, y: 0, k: 1 }, look = null;
    if (d.relation && A && B) {
      const r = d.relation; room = { x: 0, y: 19, k: 0.7 }; const turnOf = Math.floor(at / 2.6) % 2 ? B : A; look = turnOf;
      const l = s > 0 ? A : B, u = s > 0 ? B : A;       // left and right, where the order does not matter
      if (r === 'against') { const push = 2.4 * sway(1.3) + 1.4 * sway(0.7, 1); go(l, 21 + push, 30, 34, -0.16 + 0.05 * sway(1.3)); go(u, 79 + push, 30, 34, 0.16 + 0.05 * sway(1.3)); hold[0] = l; hold[1] = u; room.x = 1.2 * push; }
      else if (r === 'with') { go(l, 33 + 0.8 * sway(0.9), 28, 35, 0.1 * sway(0.6)); go(u, 67 - 0.8 * sway(0.9), 28, 35, -0.1 * sway(0.6)); hold[0] = l; hold[1] = u; }
      else if (r === 'like') { const b = 2.2 * sway(1.1); go(l, 24, 29 + b, 32, 0.12 * sway(1.1)); go(u, 76, 29 + b, 32, 0.12 * sway(1.1)); hold[0] = l; hold[1] = u; }
      else if (r === 'apart') { go(l, 14 + 0.8 * sway(0.5), 25, 27); go(u, 86 + 0.8 * sway(0.43, 2), 28, 27); room = { x: 0, y: 10, k: 0.78 }; }
      else if (r === 'then') { go(A, 18, 32, 25); go(B, 76, 30, 40, 0.04 * sway(0.8)); hold[0] = at > 2.4 ? B : A; look = at % 5 < 2 ? A : B; }
      else if (r === 'in') { go(B, 50 + 20 * s, 37, 56, 0.04 * sway(0.6)); go(A, 50 + 20 * s + 0.8 * sway(0.9), 38 + 0.8 * sway(0.7, 1), 22); room = { x: -19 * s, y: 13, k: 0.74 }; hold[0] = B; look = A; }
      else if (r === 'over') { go(A, 50 + 1.2 * sway(0.6), 15 + 1.2 * sway(0.9), 37, 0.04 * sway(0.8)); go(B, 50 + 2 * s, 47, 20); room = { x: 0, y: 27, k: 0.64 }; hold[0] = B; look = at % 5 < 3 ? A : B; }       // one above the other, and it below them both, looking up
      else {      // one resting on another
        const kt = 31, kl = 39, x = 50 + 21 * s, hh = (A.h * kt + B.h * kl) / 2 - 0.5, y = clamp(46 + (hh * kt) / (kt + kl), 30, 80);
        go(B, x, y, kl); go(A, x, y - hh, kt, 0.05 * sway(0.8)); room = { x: -20 * s, y: 10, k: 0.76 }; hold[0] = B; look = turnOf;
      }
    } else switch (d.verb) {
      case 'attend': go(A, 50 + 26 * s, 33 + 1.6 * sway(0.9), 32, 0.1 * sway(0.5)); room = { x: -19 * s, y: 8, k: 0.82 }; look = A; break;
      case 'present': go(A, 50 + 24 * s, 33 + 1.4 * sway(1.1) - 3 * smooth(at / 1.2) * Math.exp(-at / 2), 45, 0.07 * sway(0.7)); room = { x: -17 * s, y: 11, k: 0.78 }; hold[0] = A; look = at % 7 < 4.6 ? A : null; break;
      case 'turn': go(A, 50 + 23 * s, 40 + 1.5 * sway(0.8), 42, 0.42 * sway(0.75)); room = { x: -17 * s, y: 6, k: 0.8 }; hold[0] = A; look = A; break;
      case 'inspect': {
        go(A, 50 + 24 * s, 33, 44); const u = at * 0.55, stop = u - Math.sin(TAU * u) / TAU; if (A) go(T, A.x + 9 * Math.cos(stop * 2.4), A.y + 8 * Math.sin(stop * 1.7 + 0.6), 25, -0.5 * s); else go(T, 50 + 20 * s, 36, 30, -0.5 * s);
        room = { x: -25 * s, y: 15, k: 0.72 }; hold[0] = T; look = T; break;
      }
      case 'search': {
        const n = Math.max(1, P.length), now = Math.floor(at / 2.3) % n, spot = (i) => [50 + s * [26, 8, 33][i % 3], [22, 16, 50][i % 3]];
        P.forEach((q, i) => { const [x, y] = spot(i); go(q, x + 1.5 * sway(0.6 + 0.1 * i, i), y + 1.5 * sway(0.5, 2 * i), i === now ? 16 : 12, 0.2 * sway(0.4, i)); });
        const [x, y] = P.length ? spot(now) : [50 + 24 * s, 32]; go(T, x + 1 * sway(2.1), y + 2, 27, -0.5 * s); room = { x: -16 * s, y: 11, k: 0.78 }; hold[0] = T; look = T; break;
      }
      case 'read': { go(T, 50 + 22 * s, 41 + 0.8 * sway(0.7), 43, -0.07 * s + 0.02 * sway(0.5)); room = { x: -19 * s, y: 8, k: 0.78 }; hold[0] = T; if (T) look = { x: T.x - 11 + 22 * ((at / 2.2) % 1), y: T.y - 10 + 7 * (Math.floor(at / 2.2) % 3) }; break; }
      case 'assemble': go(A, 50 + 22 * s, 36, 46); room = { x: -18 * s, y: 11, k: 0.78 }; hold[0] = A; look = A; break;
      case 'open': go(A, 50 + 23 * s, 36, 43, 0.05 * sway(0.5)); room = { x: -19 * s, y: 11, k: 0.78 }; look = A; break;
      case 'gather': { go(A, 50, 24, 36); P.forEach((q, i) => { const u = (at * 0.32 + i / Math.max(1, P.length)) % 1, a = -0.6 + 2.1 * i, far = 40 * (1 - smooth(u * 1.15)); go(q, 50 + Math.cos(a) * far, 25 + Math.sin(a) * far * 0.45, 11 * (1 - 0.8 * smooth(u * 1.3 - 0.3))); }); room = { x: 0, y: 17, k: 0.8 }; look = A; break; }
      case 'plan': { go(T, 50, 27, 84, 0.015 * sway(0.5)); room = { x: 0, y: 20, k: 0.7 }; look = T; const q = d.at ? T?.parts.find((p) => p.tells && !p.gone) : null;       /* the stage that is under way, when one is reported */ if (q && T.formed > 0.6) { let x = 0, y = 0; for (let k = 0; k < N; k++) { x += q.at[2 * k]; y += q.at[2 * k + 1]; } look = { x: T.x + (x / N) * T.k, y: T.y + (y / N) * T.k, touch: 4.5 }; hold[0] = look; } break; }
      case 'work': { const beat = Math.max(0, Math.sin(at * 2.6)) ** 3 * m; go(A, 50 + (21 + 3.4 * beat) * s, 44, 42, 0.5 * Math.floor(at * 2.6 / TAU + 0.25) * s + 0.14 * beat * s); room = { x: (-16 + 3 * beat) * s, y: 7, k: 0.8 }; hold[0] = A; look = A; break; }
      case 'confirm': go(A, 50 + 21 * s, 36, 43); if (A) go(T, A.goal.x + 14 * s, A.goal.y + 17, 17); else go(T, 50 + 22 * s, 40, 26); room = { x: -18 * s, y: 10, k: 0.8 }; hold[0] = A ?? T; look = A ?? T; break;
      default: break;
    }
    return { hold, room, look };
  }

  // ---- time --------------------------------------------------------------------------------------------------------------------
  tick(dt, body) {
    this.t += dt; this.at += dt; const c = body.centre, { hold, room, look } = this.compose(body);
    const { d } = this, B = this.calm ? this.budget ?? CALM : null;     // Reduce Motion: every thing within the budget's caps
    const fade = B ? (B.fade / B.pace) * dt : Infinity, speed = B ? B.speed / B.pace : Infinity, spin = B ? B.turn / B.pace : Infinity, grow = B ? B.grow / B.pace : Infinity;
    for (const q of this.things) {
      q.px = q.x; q.py = q.y; q.pa = q.a; q.pk = q.k; for (const p of q.parts) p.was.set(p.at);
      const age = this.t - q.born;
      if (q.leaving && B) q.next = null;      // calm: it fades where it is, and does not go back into the body
      else if (q.leaving) { q.next = null; if (q.key !== '') q.shape(drop(), ''); q.goal.x = c.x; q.goal.y = c.y; q.goal.k = Math.hypot(q.x - c.x, q.y - c.y) < 14 || q.formed < 0.2 ? 1.5 : 7; q.goal.a = 0; }
      else if (q.next && (age > 0.75 || this.calm)) { if (q.shape(q.next.form, q.next.key)) q.formed = Math.min(q.formed, 0.25); q.next = null; }
      if (this.calm && age < 0.1) { q.x = q.px = q.goal.x; q.y = q.py = q.goal.y; q.k = q.pk = q.goal.k; q.vk = 0; }       // asked to be calm: a thing fades in where it stands, at its size
      const stiff = q.leaving ? 14 : 24, damp = 1.62 * Math.sqrt(stiff), born = smooth(age / 0.7);
      const gk = q.next && !q.leaving ? 9 : q.goal.k;
      const ax = stiff * (0.35 + 0.65 * born) * (q.goal.x - q.x) - damp * q.vx, ay = stiff * (0.35 + 0.65 * born) * (q.goal.y - q.y) - damp * q.vy;
      q.vx += ax * dt; q.vy += ay * dt;
      q.va += (42 * (q.goal.a - q.a) - 7.5 * q.va - clamp(ax * 0.016, -1.6, 1.6)) * dt;       // it swings a little when it is moved
      q.vk += (46 * (gk - q.k) - 9.5 * q.vk) * dt;
      // calm: a thing's speed is shared out, so that going, turning and changing its form together stay within it
      if (B) { const v = Math.hypot(q.vx, q.vy), go = 0.5 * speed, rim = Math.max(1, (Math.max(q.w, q.h) * q.k) / 2), turn = Math.min(spin, (0.25 * speed) / rim); if (v > go) { q.vx *= go / v; q.vy *= go / v; } q.va = clamp(q.va, -turn, turn); q.vk = clamp(q.vk, -grow * q.k, grow * q.k); }
      q.x += q.vx * dt; q.y += q.vy * dt; q.a += q.va * dt; q.k = Math.max(0.5, q.k + q.vk * dt);
      q.formed += ((q.key === '' ? 0 : 1) - q.formed) * ease(dt, 1.8); q.alpha += clamp(((q.leaving && (B || q.k < 3 || Math.hypot(q.x - c.x - this.room.x, q.y - c.y - this.room.y) < 34) ? 0 : 1) - q.alpha) * ease(dt, 7), -fade, fade);
      // its shapes: built one after another while it is assembled, held apart while it is looked into
      const parts = q.parts, sub = d.subject?.id === q.id && !q.leaving, wide = sub && d.verb === 'open' ? 0.24 * (0.5 - 0.5 * Math.cos(this.at * 0.9)) : 0;
      parts.forEach((p, i) => {
        p.since += dt; const wait = p.late + (sub && d.verb === 'assemble' ? i * 0.85 : 0), here = p.since > wait && !p.gone;
        p.seen += clamp(((here || (!p.gone && p.seen > 0.5) ? 1 : 0) - p.seen) * ease(dt, 6), -fade, fade);
        let mx = 0, my = 0; if (wide) { for (let k = 0; k < N; k++) { mx += p.to[2 * k]; my += p.to[2 * k + 1]; } const m = Math.hypot(mx, my) || 1; mx = (mx / m) * wide * (i ? 1 : 0.3); my = (my / m) * wide * (i ? 1 : 0.3); if (i && Math.hypot(mx, my) < 0.01) mx = wide; }
        const ks = B ? 1 : p.gone ? 0.02 : here || p.seen > 0.5 ? 1 : 0.06, most = (0.25 * speed) / Math.max(1, q.k);       // calm: a shape fades in and out at its size
        if (B && p.seen < 0.05 && !p.gone) for (let k = 0; k < 2 * N; k++) { p.at[k] = p.to[k] + (k % 2 ? my : mx); p.v[k] = 0; }
        for (let k = 0; k < 2 * N; k++) { const goal = p.to[k] * ks + (k % 2 ? my : mx); p.v[k] = clamp(p.v[k] + (78 * (goal - p.at[k]) - 12.5 * p.v[k]) * dt, -most, most); p.at[k] += p.v[k] * dt; }
      });
      while (parts.length && parts.at(-1).gone && parts.at(-1).seen < 0.02) parts.pop();
    }
    this.things = this.things.filter((q) => !(q.leaving && (q.k < 2.2 || this.t - q.born > 900 || (B && q.alpha < 0.02))));
    // two pieces keep out of each other's way
    const P = this.things.filter((q) => q.id.startsWith('~piece'));
    for (let i = 0; i < P.length; i++) for (let j = i + 1; j < P.length; j++) { const dx = P[j].x - P[i].x, dy = P[j].y - P[i].y, m = Math.hypot(dx, dy) || 0.01, need = (P[i].k + P[j].k) * 0.5; if (m < need) { const f = (18 * (need - m) * dt) / m; P[i].vx -= dx * f; P[i].vy -= dy * f; P[j].vx += dx * f; P[j].vy += dy * f; } }
    // Reduce Motion: the body makes a third of the room, no faster than the budget lets the whole body go and grow
    const part = this.calm ? 0.35 : 1, go = B ? ((B.travel ?? B.speed / 4) / B.pace) * dt : Infinity, shrink = grow * dt;
    for (const k of ['x', 'y']) this.room[k] += clamp(((room[k] ?? 0) * part - this.room[k]) * ease(dt, 2.3), -go, go);
    this.room.k += clamp(((part === 1 ? room.k ?? 0 : 1 - (1 - (room.k ?? 1)) * part) - this.room.k) * ease(dt, 2.3), -shrink, shrink);
    // the limbs: the tip goes where it touches the thing, the bow of the limb comes after it
    this.limbs.forEach((l, i) => {
      const q = hold[i] && !this.calm ? hold[i] : null; let gx = c.x, gy = c.y, want = 0;
      if (q) { const a = Math.atan2(c.y - q.y, c.x - q.x), r = q.touch ?? Math.max(2, q.reach(a) - 1.6); gx = q.x + Math.cos(a) * r; gy = q.y + Math.sin(a) * r; want = 1; }
      l.e += (want - l.e) * ease(dt, want ? 3.2 : 2.4);
      const tx = lerp(c.x, gx, l.e), ty = lerp(c.y, gy, l.e); l.vx += (150 * (tx - l.x) - 20 * l.vx) * dt; l.vy += (150 * (ty - l.y) - 20 * l.vy) * dt; l.x += l.vx * dt; l.y += l.vy * dt;
      const dx = l.x - c.x, dy = l.y - c.y, bow = (i ? -0.2 : 0.2) * (dx >= 0 ? 1 : -1), bx = c.x + dx * 0.55 - dy * bow, by = c.y + dy * 0.55 + dx * bow + 3 * l.e;       // it hangs a little: things have weight
      l.mvx += (46 * (bx - l.mx) - 8.5 * l.mvx) * dt; l.mvy += (46 * (by - l.my) - 8.5 * l.mvy) * dt; l.mx += l.mvx * dt; l.my += l.mvy * dt;
      const fat = smooth(l.e * 3); for (let k = 0; k < 10; k++) { const u = k / 9, w = 1 - u; l.line[3 * k] = w * w * c.x + 2 * w * u * l.mx + u * u * l.x; l.line[3 * k + 1] = w * w * c.y + 2 * w * u * l.my + u * u * l.y; l.line[3 * k + 2] = fat * (k === 9 ? 4.1 : lerp(8, 3.2, u ** 0.6)); }
    });
    this.link.want = ['with', 'then'].includes(d.relation) && this.at > 1.4 ? 1 : 0; this.link.s += (this.link.want - this.link.s) * ease(dt, 2);
    const g = this.regard; g.s += ((look ? 1 : 0) - g.s) * ease(dt, 4); if (look) { g.x += clamp((look.x - g.x) * ease(dt, 7), -speed * dt, speed * dt); g.y += clamp((look.y - g.y) * ease(dt, 7), -speed * dt, speed * dt); }
    body.limbs = this.limbs.some((l) => l.e > 0.04) ? this.limbs.filter((l) => l.e > 0.04).map((l) => l.line) : null; body.room = this.room; body.regard = g.s > 0.02 ? g : null;
    body.beside = this.things.filter((q) => !q.leaving && q.k > 8 && this.t - q.born > 1.2).map((q) => [q.x, q.y, (Math.max(q.w, q.h) * q.k) / 2 - 3]);
  }

  // ---- what is seen --------------------------------------------------------------------------------------------------------------
  // [{ d, line, hollow, full, role, alpha }] from the back to the front, `blend` between the last two steps.
  // eyes: [x, y], where they are drawn this moment.
  draw(blend = 1, eyes = null) {
    const out = [], { d } = this, on = d.emphasis?.on, lit = on === 'subject' ? d.subject?.id : on === 'other' ? d.other?.id : on === 'tool' ? `~${d.tool}` : null;
    const A = d.subject && this.thing(d.subject.id), B = d.other && this.thing(d.other.id);
    if (this.link.s > 0.03 && A && B) {       // what joins the two, or leads from one to the other
      const dx = B.x - A.x, dy = B.y - A.y, a = Math.atan2(dy, dx), x0 = A.x + Math.cos(a) * A.reach(a) * 0.96, y0 = A.y + Math.sin(a) * A.reach(a) * 0.96, x1 = B.x - Math.cos(a) * B.reach(a) * 0.96, y1 = B.y - Math.sin(a) * B.reach(a) * 0.96, lift = d.relation === 'then' ? 11 : 5, s = this.link.s, qx = (x0 + x1) / 2, qy = (y0 + y1) / 2 - lift;
      if (Math.hypot(x1 - x0, y1 - y0) > 5 && (x1 - x0) * dx > 0) { const f = (u) => { const w = 1 - u; return [w * w * x0 + 2 * w * u * qx + u * u * x1, w * w * y0 + 2 * w * u * qy + u * u * y1]; }, pts = Array.from({ length: 9 }, (_, i) => f((i / 8) * s)); out.push({ d: `M${pts.map((p) => `${p[0].toFixed(2)} ${p[1].toFixed(2)}`).join('L')}`, line: true, role: on === 'link' ? d.emphasis.role : null, alpha: 1 });
        if (d.relation === 'then') { const u = (this.at * 0.42) % 1, [x, y] = f(u * s); out.push({ d: `M${(x - 1.9).toFixed(2)} ${y.toFixed(2)}a1.9 1.9 0 1 0 3.8 0a1.9 1.9 0 1 0 -3.8 0Z`, full: true, role: on === 'link' ? d.emphasis.role : null, alpha: Math.sin(Math.PI * u) }); } }
    }
    let room = MOST_PATHS - out.length - this.things.reduce((s, q) => s + (q.leaving ? 0 : q.parts.length), 0);       // what is on its way back has the paths that are left over
    for (const q of [...this.things].sort((a, b) => a.z - b.z || a.n - b.n)) {
      if (q.leaving && (room -= q.parts.length) < 0) continue;
      const x = lerp(q.px, q.x, blend), y = lerp(q.py, q.y, blend), k = lerp(q.pk, q.k, blend), a = lerp(q.pa, q.a, blend), c = Math.cos(a), s = Math.sin(a);
      // a small thing on or beside two eyes would be a mouth, a nose or a third eye: there it is still part of the body, and not seen
      const clear = eyes ? smooth((Math.hypot((x - eyes[0]) * 0.9, y - eyes[1]) - 9 - 0.25 * Math.max(q.w, q.h) * k / 2) / 5) : 1;
      // drawn out along its way when it moves, and as much narrower across it
      const v = Math.hypot(q.vx, q.vy), st = 1 + Math.min(0.2, v / 320), ux = v > 1 ? q.vx / v : 1, uy = v > 1 ? q.vy / v : 0;
      const reading = d.tool === 'page' && q.id === '~page' ? 1 + (Math.floor(this.at / 2.2) % 3) : -1;
      q.parts.forEach((p, i) => {
        if (p.seen < 0.04 || out.length >= MOST_PATHS) return;
        const pts = new Float64Array(2 * N);
        for (let j = 0; j < N; j++) {
          let lx = lerp(p.was[2 * j], p.at[2 * j], blend) * k, ly = lerp(p.was[2 * j + 1], p.at[2 * j + 1], blend) * k;
          const soft = 0.35 * noise(lx * 0.09 + q.n * 7, ly * 0.09, this.t * 0.5, this.seed); lx += soft; ly += soft * 0.7;       // its surface is as alive as the body's
          const rx = lx * c - ly * s, ry = lx * s + ly * c, al = rx * ux + ry * uy, ac = -rx * uy + ry * ux; pts[2 * j] = x + al * st * ux - (ac / st) * uy; pts[2 * j + 1] = y + al * st * uy + (ac / st) * ux;
        }
        const tells = reading > 0 ? i === reading : p.tells;
        out.push({ d: pen(pts, !p.open), line: p.open, hollow: p.hollow, full: p.full, role: q.id === lit && tells && !q.leaving && q.formed > 0.3 ? d.emphasis.role : null, quiet: q.id.startsWith('~piece'), alpha: p.seen * q.alpha * clear });
      });
    }
    return out;
  }
  says() { const { d } = this; return { verb: d.verb, relation: d.relation ?? null, tool: d.tool ?? null, things: this.things.filter((q) => !q.leaving).length, limbs: this.limbs.filter((l) => l.e > 0.3).length, emphasis: d.emphasis?.role ?? null }; }
}
// a soft pen through the points: each a control point, the line passing the middles; a closed shape closes as softly
function pen(p, closed) {
  const n = p.length / 2, f = (v) => v.toFixed(2);
  if (!closed) { let d = `M${f(p[0])} ${f(p[1])}`; for (let i = 1; i < n - 1; i++) d += `Q${f(p[2 * i])} ${f(p[2 * i + 1])} ${f((p[2 * i] + p[2 * i + 2]) / 2)} ${f((p[2 * i + 1] + p[2 * i + 3]) / 2)}`; return `${d}L${f(p[2 * n - 2])} ${f(p[2 * n - 1])}`; }
  const m = n - 1, mid = (i) => `${f((p[2 * (i % m)] + p[2 * ((i + 1) % m)]) / 2)} ${f((p[2 * (i % m) + 1] + p[2 * ((i + 1) % m) + 1]) / 2)}`; let d = `M${mid(m - 1)}`; for (let i = 0; i < m; i++) d += `Q${f(p[2 * i])} ${f(p[2 * i + 1])} ${mid(i)}`; return `${d}Z`;
}
