// The shape of a meaning (docs/presence/SEMANTIC_FORM.md §Form). The ideas being talked about (context.mjs) each take a
// share of the body's sixteen cells, and how they stand to each other is how those shares stand in space: joined by a
// neck, held apart, one opened around another, one resting on another, one passing into the next. Nothing here draws
// and no relation has a picture: each is a force between two parts, all of them act at once, and where the parts come
// to rest is the composition. When the understanding changes, the forces change, and the way from one arrangement to
// the next is the change. It only says where matter would go: organism.mjs's springs, flow and rhythm carry it there.
// Pure: no clock, no DOM, no Math.random; the same talk and the same seed give the same form.
import { clamp, ease, hash, lerp, noise, smooth } from './morphology.mjs';

export const CELLS = 16, PARTS = 4;
export const HOLD = 0.92;                 // the most an arrangement takes of the body's own form; the rest stays its own
export const PACE = Object.freeze({ least: 1.1, notice: 0.2, focus: 2.2, move: 0.09 });   // s between two aims; how much must change; s before the eyes change part; s between two cells changing part
const TAU = Math.PI * 2, R = 27;          // radius of the whole body's matter in one piece
const CORE = 13, WALL = 0.84, LEAN = 0.84, HELD = 0.62, RING = 28;   // the nucleus; the size of cells in an opened part's wall, in one of several, and in what is held; how wide it opens
const turn = (a, b) => Math.atan2(Math.sin(b - a), Math.cos(b - a));
// The space a relation leaves between two parts, as a share of the smaller one (below 0: they run into each other) and
// in units; and the direction it wants from a to b, if any (y grows downward).
const FORCE = Object.freeze({
  with: { share: -0.62, gap: 0 }, like: { share: 0.04, gap: 1, to: 'beside' }, against: { share: -0.12, gap: 13 }, apart: { share: 0, gap: 30 },
  needs: { share: -0.2, gap: 0, to: Math.PI / 2 }, over: { share: 0, gap: 7, to: Math.PI / 2 }, then: { share: -0.1, gap: 0, to: 'on' }, in: { share: -2, gap: 0 },
});

export class Form {
  constructor(seed = 1) {
    this.seed = hash(`form ${seed}`);
    this.parts = [];                 // { key, w, want, x, y, r, open: how far opened around another, mouth, turnSeed }
    this.links = [];                 // { a, b, kind, s } between parts, by key; s eased toward `want`
    this.owner = new Int16Array(CELLS).fill(-1);     // which part each cell belongs to (its id), -1: none
    this.slot = new Float64Array(CELLS);             // each cell's angle about its part
    this.x = new Float64Array(CELLS); this.y = new Float64Array(CELLS); this.g = new Float64Array(CELLS).fill(1); this.thin = new Float64Array(CELLS);   // thin: how far a cell is part of a wall
    this.hold = 0; this.want = 0; this.t = 0; this.since = 99; this.led = 0; this.moved = 0; this.ids = 0;
    this.focus = null; this.memory = new Map();      // idea -> { angle, at, times }: where it last was
    this.change = { revise: 0, settle: 0, shift: 0 }; this.tension = 0; this.turning = 0; this.open = 0; this.mute = false;
    this.heading = (noise(this.seed % 97, 3.3, 0.5, 7) * 0.6);          // which way "on" is in this talk: to the right, a little up or down
    this.last = null;                // what the last aim decided: 'keep' | 'adjust' | 'reform' | 'release'
  }
  get live() { return this.hold > 0.004; }

  // ---- what the form is to say ------------------------------------------------------------------------------------------
  // From the context: which ideas get a part, how they stand, how firmly. Small news changes nothing: a form that still
  // says what is meant is kept. Returns what it decided.
  aim(ctx, { tension = 0, now = false } = {}) {
    this.tension = clamp(tension, 0, 1); this.change = ctx.change; this.open = ctx.open;
    const all = ctx.present, strong = ctx.links.filter((l) => l.s > 0.14);
    const tied = new Set(strong.flatMap((l) => [l.a, l.b]));
    const had = new Set(this.parts.map((p) => p.key));
    const chosen = all.map((i) => ({ key: i.key, w: i.w * (tied.has(i.key) ? 1 : 0.45) * (had.has(i.key) ? 1.15 : 1) })).filter((i) => i.w > 0.16).sort((a, b) => b.w - a.w).slice(0, PARTS);
    // a body opened around something has matter for that and for one more beside it
    const holds = strong.find((l) => l.kind === 'in' && l.s > 0.3 && [l.a, l.b].every((k) => chosen.some((i) => i.key === k)));
    if (holds) { const beside = chosen.filter((i) => i.key !== holds.a && i.key !== holds.b && i.w > 0.45).slice(0, 1); chosen.splice(0, chosen.length, ...chosen.filter((i) => i.key === holds.a || i.key === holds.b || beside.includes(i))); }
    const keys = new Set(chosen.map((i) => i.key)), links = strong.filter((l) => keys.has(l.a) && keys.has(l.b));
    const most = links.reduce((m, l) => Math.max(m, l.s), 0), want = chosen.length < 2 ? 0 : HOLD * smooth((most - 0.1) / 0.42);
    // how different that is from what the form already says
    const was = new Map(this.links.map((l) => [`${l.a} ${l.kind} ${l.b}`, l.want])); let news = Math.abs(want - this.want) * 0.6;
    for (const l of links) { const k = `${l.a} ${l.kind} ${l.b}`; news += Math.abs(l.s - (was.get(k) ?? 0)) * (was.has(k) ? 0.5 : 1); was.delete(k); }
    for (const s of was.values()) news += s;
    for (const i of chosen) { const p = this.parts.find((q) => q.key === i.key); news += p ? Math.abs(p.want - i.w) * 0.3 : 0.2; }
    const urgent = ctx.change.revise > 0.3 || ctx.change.shift > 0.45;
    if (!now && news < PACE.notice) return (this.last = 'keep');
    if (!now && this.since < PACE.least && !urgent) return (this.last = 'wait');
    this.since = 0; this.want = want;
    const dropped = this.parts.filter((p) => p.want > 0 && !keys.has(p.key)).length, added = chosen.filter((i) => !this.parts.some((p) => p.key === i.key && p.want > 0)).length;
    for (const p of this.parts) p.want = 0;
    for (const i of chosen) { const p = this.parts.find((q) => q.key === i.key) ?? this.enter(i.key, links); p.want = i.w; }
    for (const l of this.links) l.want = 0;
    for (const l of links) { const o = this.links.find((q) => q.a === l.a && q.b === l.b && q.kind === l.kind); if (o) o.want = l.s; else this.links.push({ a: l.a, b: l.b, kind: l.kind, s: 0, want: l.s }); }
    this.lead = keys.has(ctx.focus) ? ctx.focus : chosen[0]?.key ?? null;
    return (this.last = want < 0.02 ? 'release' : dropped + added > 1 ? 'reform' : 'adjust');
  }
  // A new part comes out of the one it is put to; one that was here before comes back near its old side, but not to the
  // same place: the same idea, taken up again.
  enter(key, links) {
    const tie = links.find((l) => l.a === key || l.b === key), from = tie ? this.parts.find((p) => p.key === (tie.a === key ? tie.b : tie.a)) : null, old = this.memory.get(key);
    const u = noise(hash(`${this.seed} ${key}`) % 9973, (old?.times ?? 0) * 1.7, 0.5, 17), a = old ? old.angle + 0.9 * u : u * Math.PI * 1.6 + this.parts.length * 2.4, m = from ? 5 : 8;
    const p = { id: this.ids++, key, w: 0.02, want: 0, x: (from?.x ?? 0) + Math.cos(a) * m, y: (from?.y ?? 0) + Math.sin(a) * m, r: 8, open: 0, mouth: u < 0 ? Math.PI - 0.25 + 0.5 * u : 0.25 + 0.5 * u, side: u < 0 ? -1 : 1, n: 0 };
    this.memory.set(key, { angle: a, at: this.t, times: (old?.times ?? -1) + 1 });
    if (this.memory.size > 12) this.memory.delete(this.memory.keys().next().value);
    this.parts.push(p);
    return p;
  }
  release() { this.want = 0; for (const p of this.parts) p.want = 0; for (const l of this.links) l.want = 0; }
  clear() { this.release(); this.memory.clear(); this.links = []; this.focus = this.lead = null; }

  // ---- time ---------------------------------------------------------------------------------------------------------------
  tick(dt) {
    this.t += dt; this.since += dt;
    const { revise, settle } = this.change, loose = smooth(revise * 1.3);
    // taking something back first loosens the form: the body falls back toward its own, then takes the new one
    const goal = (this.mute ? 0 : this.want) * (1 - 0.5 * loose) * (1 - 0.1 * this.open);
    this.hold += (goal - this.hold) * ease(dt, goal > this.hold ? 1.1 : 0.8);
    if (!this.parts.length) return;
    for (const p of this.parts) p.w += (p.want - p.w) * ease(dt, p.want > p.w ? 1.2 : 0.7);
    for (const l of this.links) l.s += (l.want - l.s) * ease(dt, l.want > l.s ? 1.3 : 1 + 2 * loose);
    this.links = this.links.filter((l) => l.s > 0.01 || l.want > 0);
    for (const p of this.parts) if (p.want === 0 && p.w < 0.03) { const m = this.memory.get(p.key); if (m) { m.angle = Math.atan2(p.y, p.x); m.at = this.t; } p.gone = true; }
    if (this.parts.some((p) => p.gone)) { const gone = new Set(this.parts.filter((p) => p.gone).map((p) => p.id)); this.parts = this.parts.filter((p) => !p.gone); this.owner.forEach((o, i) => { if (gone.has(o)) this.owner[i] = -1; }); this.links = this.links.filter((l) => this.part(l.a) && this.part(l.b)); }
    for (const [k, m] of this.memory) if (this.t - m.at > 600 && !this.part(k)) this.memory.delete(k);
    if (!this.parts.length) return;
    this.shares(dt); this.arrange(dt, loose, settle); this.place(dt);
  }
  part(key) { return this.parts.find((p) => p.key === key) ?? null; }

  // Who holds how much matter. An idea that contains another needs enough to open around it; that one holds the nucleus.
  shares(dt) {
    const P = this.parts, held = new Map();     // part -> the part opened around it
    for (const p of P) p.around = 0;
    for (const l of [...this.links].sort((a, b) => b.s - a.s)) if (l.kind === 'in') { const a = this.part(l.a), b = this.part(l.b); if (a && b && !held.has(b) && !a.around && !held.has(a)) { held.set(a, b); b.around = smooth((l.s - 0.15) / 0.4) * (P.filter((q) => q.want > 0).length > 3 ? 0.3 : 1) * (b.open > 0.4 ? smooth((b.n - 7) / 4) : 1); } }
    // (with too little matter left for a wall it closes instead of fraying)
    for (const p of P) p.open += (p.around - p.open) * ease(dt, 0.9);
    this.held = held;
    const outer = [...held.values()].sort((a, b) => b.w - a.w)[0] ?? null;   // it holds the other inside itself: the eyes stay in the one that holds
    this.led += dt;
    const lead = outer ?? this.part(this.lead) ?? P[0];
    if (!this.focus || !this.part(this.focus) || (lead.key !== this.focus && this.led > PACE.focus)) { this.focus = lead.key; this.led = 0; }
    const f = this.part(this.focus), even = new Map(P.map((p) => [p, p.w]));
    for (const l of this.links) if (['like', 'against'].includes(l.kind)) { const a = this.part(l.a), b = this.part(l.b), m = (even.get(a) + even.get(b)) / 2; for (const p of [a, b]) even.set(p, lerp(even.get(p), m, l.s)); }   // two that are weighed against each other weigh the same
    for (const l of this.links) if (l.kind === 'needs' || l.kind === 'over') { const big = this.part(l.kind === 'needs' ? l.b : l.a), small = this.part(l.kind === 'needs' ? l.a : l.b); even.set(big, even.get(big) * (1 + 1.3 * l.s)); even.set(small, even.get(small) * (1 - 0.35 * l.s)); }
    for (const l of this.links) if (l.kind === 'then') { even.set(this.part(l.a), even.get(this.part(l.a)) * (1 - 0.4 * l.s)); even.set(this.part(l.b), even.get(this.part(l.b)) * (1 + 0.9 * l.s)); }   // what comes of it is the larger
    for (const p of P) if (p.open > 0.05) even.set(p, even.get(p) + 3.4 * p.open * Math.max(...P.map((q) => q.w)));
    for (const p of held.keys()) even.set(p, even.get(p) * (1 - 0.5 * held.get(p).open));
    // cells by largest remainder; the nucleus counts for three; no part that is meant has fewer than two
    const total = [...even.values()].reduce((a, b) => a + b, 0) || 1, all = CELLS - 1 + 3;
    const wants = P.map((p) => { const v = (even.get(p) / total) * all - (p === f ? 3 : 0); return { p, v: Math.max(p.want > 0 || p.w > 0.1 ? (p === f ? 1 : 2) : 0, v) }; });
    const sum = wants.reduce((a, b) => a + b.v, 0) || 1; let left = CELLS - 1;
    for (const q of wants) { q.v *= (CELLS - 1) / sum; q.n = Math.floor(q.v); left -= q.n; }
    for (const q of [...wants].sort((a, b) => (b.v - b.n) - (a.v - a.n))) if (left > 0) { q.n++; left--; }
    this.owner[0] = f.id;
    const count = new Map(P.map((p) => [p.id, 0])); for (let i = 1; i < CELLS; i++) if (count.has(this.owner[i])) count.set(this.owner[i], count.get(this.owner[i]) + 1);
    // matter passes one cell at a time, the nearest first, so a part grows out of another instead of appearing
    const fresh = this.hold < 0.06; this.moved -= dt;
    for (let turns = 0; turns < CELLS && (fresh || this.moved <= 0 || this.owner.includes(-1)); turns++) {
      const need = wants.map((q) => ({ ...q, d: q.n - count.get(q.p.id) })).sort((a, b) => b.d - a.d)[0];
      if (!need || need.d <= 0) break;
      let best = -1, far = Infinity;
      for (let i = 1; i < CELLS; i++) { const o = this.owner[i], from = wants.find((q) => q.p.id === o); if (o === need.p.id || (from && count.get(o) <= from.n)) continue; const d = Math.hypot((this.px?.[i] ?? 0) - need.p.x, (this.py?.[i] ?? 0) - need.p.y) - (o === -1 ? 100 : 0); if (d < far) { far = d; best = i; } }
      if (best < 0) break;
      if (count.has(this.owner[best])) { count.set(this.owner[best], count.get(this.owner[best]) - 1); P.find((q) => q.id === this.owner[best]).sorted = false; }
      this.owner[best] = need.p.id; count.set(need.p.id, count.get(need.p.id) + 1); this.moved = PACE.move; need.p.sorted = false;
    }
    for (const p of P) { p.n = count.get(p.id) + (p === f ? 1 : 0); }
    for (const p of P) {
      const m = (p.n + (p === f ? 2 : 0)) / all, solid = Math.max(6, R * Math.sqrt(m));
      p.r += (lerp(solid, RING + 6, smooth(p.open)) - p.r) * ease(dt, 2.5);
    }
  }

  // The forces between the parts.
  arrange(dt, loose, settle) {
    const P = this.parts, cycle = clamp(this.turning, 0, 1), upright = this.links.some((l) => ['needs', 'over', 'then'].includes(l.kind) && l.s > 0.2);
    for (const p of P) { p.fx = 0; p.fy = 0; p.px = 0; p.py = 0; }
    for (let i = 0; i < P.length; i++) for (let j = i + 1; j < P.length; j++) {
      const a = P[i], b = P[j], dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 0.01, least = Math.min(a.r, b.r);
      let tx = 0, ty = 0, sum = 0;
      for (const l of this.links) {
        const on = l.a === a.key && l.b === b.key ? 1 : l.a === b.key && l.b === a.key ? -1 : 0; if (!on || l.s < 0.02) continue;
        const f = FORCE[l.kind]; let ux = dx / d, uy = dy / d, m;
        if (l.kind === 'in') m = 0;
        else {
          let gap = f.gap + f.share * least;
          if (l.kind === 'against') gap += 5 * this.tension + 2.6 * Math.sin(this.t * 1.15);    // they push, and neither leaves
          if (l.kind !== 'against' && l.kind !== 'apart') gap = gap * (1 - 0.5 * settle) - 0.16 * least * settle;   // what is settled comes together, unless it is that they do not
          gap += 6 * loose;                                                                      // a hold let go
          m = a.r + b.r + gap;
          if (f.to !== undefined) { const to = f.to === 'on' ? this.heading : f.to === 'beside' ? (dx * on < 0 ? Math.PI : 0) + 0.4 * this.heading : f.to + 0.5 * this.heading, at = Math.atan2(dy * on, dx * on), k = at + turn(at, to) * 0.9; ux = Math.cos(k) * on; uy = Math.sin(k) * on; }
        }
        tx += ux * m * l.s; ty += uy * m * l.s; sum += l.s;
      }
      let k = 2.6 * Math.min(1, sum * 1.4);
      if (sum > 0.02) { tx /= sum; ty /= sum; }
      const own = this.held?.get(a) === b || this.held?.get(b) === a;
      if (sum <= 0.1 && !own) { const m = a.r + b.r + 3 * (1 - settle); if (d < m) { tx = (dx / d) * m; ty = (dy / d) * m; k = 2; } else if (d > m + 14) { tx = (dx / d) * (m + 14); ty = (dy / d) * (m + 14); k = 0.6; } else continue; }
      // two that press against each other flatten toward one another
      const press = this.links.reduce((m, l) => (l.kind === 'against' && ((l.a === a.key && l.b === b.key) || (l.a === b.key && l.b === a.key)) ? Math.max(m, l.s) : m), 0);
      if (press) for (const p of [a, b]) { p.px += (press * dx) / d; p.py += (press * dy) / d; }
      const ex = (tx - dx) * k, ey = (ty - dy) * k, ma = a.n + 1, mb = b.n + 1, s = ma + mb;
      b.fx += (ex * ma) / s; b.fy += (ey * ma) / s; a.fx -= (ex * mb) / s; a.fy -= (ey * mb) / s;
    }
    for (const p of P) { p.flatX = (p.flatX ?? 0) + (p.px - (p.flatX ?? 0)) * ease(dt, 1.5); p.flatY = (p.flatY ?? 0) + (p.py - (p.flatY ?? 0)) * ease(dt, 1.5); }
    let cx = 0, cy = 0, n = 0;
    for (const p of P) { const v = Math.hypot(p.fx, p.fy), c = v > 46 ? 46 / v : 1; p.x += p.fx * c * dt; p.y += p.fy * c * dt; if (cycle > 0.02 && !upright) { const a = 0.34 * cycle * dt * (this.heading < 0 ? -1 : 1), x = p.x; p.x = x * Math.cos(a) - p.y * Math.sin(a); p.y = x * Math.sin(a) + p.y * Math.cos(a); } cx += p.x * (p.n + 0.5); cy += p.y * (p.n + 0.5); n += p.n + 0.5; }
    for (const p of P) { p.x -= (cx / n) * ease(dt, 2.2); p.y -= (cy / n) * ease(dt, 2.2); }
    // the figure's own room: an arrangement too wide for it is drawn closer as a whole
    const wide = Math.max(...P.map((p) => Math.hypot(p.x, p.y) + p.r)), fit = wide > 47 ? 47 / wide : 1;
    this.fit = (this.fit ?? 1) + (fit - (this.fit ?? 1)) * ease(dt, 3);
  }

  // Where that puts each cell: about its part's middle, or along the part's wall where it is opened around another.
  place(dt) {
    for (const p of this.parts) {
      const mine = []; for (let i = 1; i < CELLS; i++) if (this.owner[i] === p.id) mine.push(i);
      if (!p.sorted) { p.sorted = true; mine.sort((a, b) => this.angle(a, p) - this.angle(b, p)); p.order = mine; p.base = mine.length ? this.angle(mine[0], p) : 0; }
      const m = p.order.length, o = smooth(p.open), nucleus = this.owner[0] === p.id, into = this.held.get(p);
      // an opened part: the nucleus in its wall, the other cells in a row from one side of it round to the other. Held
      // loosely, the row does not close; a question leaves it wider open
      // the eyes sit in the wall, outward, but at a side or below: a hole under two marks would be a mouth (no cartoon faces)
      const out = Math.hypot(p.x, p.y) < 4 ? p.mouth : Math.atan2(p.y, p.x), low = Math.sin(out) >= 0.2 ? out : (Math.abs(Math.cos(out)) > 0.3 ? Math.cos(out) : p.side) > 0 ? 0.2 : Math.PI - 0.2;
      p.mouth += turn(p.mouth, low) * ease(dt, 0.1);
      const side = nucleus ? 0.62 : 0, gap = (1 - smooth(p.around)) * 1.5 + 0.6 * this.open, from = p.mouth + side, span = TAU - 2 * side - gap, row = (i) => ((this.angle(i, p) - from) % TAU + TAU) % TAU;
      if (o > 0.02 && p.row !== p.order) { p.order = p.row = [...p.order].sort((x, y) => row(x) - row(y)); p.base = m ? this.angle(p.order[0], p) : 0; }
      p.base += dt * 0.07;
      p.order.forEach((i, s) => {
        const a = p.base + (TAU * s) / Math.max(1, m), mid = !nucleus && m > 4 && s === 0, rho = mid ? 0 : nucleus ? (m < 3 ? 5 : Math.max(CORE * 0.6, p.r * 0.52)) : p.r * (m < 3 ? 0.36 : 0.5) * (into ? 1 - 0.3 * into.open : 1);
        let ox = Math.cos(a) * rho, oy = Math.sin(a) * rho;
        const f = Math.min(1, Math.hypot(p.flatX ?? 0, p.flatY ?? 0)); if (f > 0.02) { const ux = p.flatX / Math.hypot(p.flatX, p.flatY), uy = p.flatY / Math.hypot(p.flatX, p.flatY), al = ox * ux + oy * uy, ac = -ox * uy + oy * ux, n = al * (1 - 0.62 * f), w = ac * (1 + 0.75 * f); ox = n * ux - w * uy; oy = n * uy + w * ux; }
        const b = from + span * ((s + 0.5) / Math.max(1, m)), sx = p.x + ox, sy = p.y + oy, rx = p.x + Math.cos(b) * RING, ry = p.y + Math.sin(b) * RING;
        this.set(i, lerp(sx, rx, o), lerp(sy, ry, o), lerp(into ? lerp(LEAN, HELD, into.open) : LEAN, WALL, o), dt); this.thin[i] += (o - this.thin[i]) * ease(dt, 4);
      });
      if (nucleus) { this.set(0, p.x + Math.cos(p.mouth) * RING * 0.92 * o, p.y + Math.sin(p.mouth) * RING * 0.92 * o, 1 - 0.1 * o, dt); this.thin[0] += (o - this.thin[0]) * ease(dt, 4); }
    }
  }
  angle(i, p) { return Math.atan2((this.py?.[i] ?? Math.sin(i * 2.4) * 9) - p.y, (this.px?.[i] ?? Math.cos(i * 2.4) * 9) - p.x); }
  set(i, x, y, g, dt) { const k = this.hold < 0.02 ? 1 : ease(dt, 6), f = this.fit ?? 1; this.x[i] += (x * f - this.x[i]) * k; this.y[i] += (y * f - this.y[i]) * k; this.g[i] += (g - this.g[i]) * k; }

  // What it is saying, in relations only (the panel and the measurements): no words of the talk.
  says() { return { hold: this.hold, parts: this.parts.filter((p) => p.want > 0).length, relations: this.links.filter((l) => l.want > 0).sort((a, b) => b.s - a.s).map((l) => l.kind), last: this.last }; }
}
