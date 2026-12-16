// What you and your Neuro agent are talking about right now (docs/presence/SEMANTIC_FORM.md §Context): a handful of
// ideas, how they stand to each other, the subject's direction, and how all that just changed. It is fed clause by
// clause from both sides and forgets by itself: an idea that nobody takes up again recedes, faster the further the
// talk moves on, and after a few silent minutes nothing is left. It lives in this page's memory only, is never sent,
// stored or logged, and holds at most IDEAS ideas and LINKS links.
// Pure: time comes in through tick(dt); no DOM, no network, no chance.
import { clamp, finite, smooth } from './morphology.mjs';
import { EVEN, RELATIONS, keyOf } from './discourse.mjs';
import { AXES } from './expression.mjs';

export const IDEAS = 12, LINKS = 16;
// Seconds in which an idea or a link falls to a third when nothing is said, and how much of it one further clause
// that does not touch it takes away: the talk itself, not the clock, is what makes an idea old.
export const FADE = Object.freeze({ seconds: 110, clause: 0.13, dormant: 0.16, gone: 0.02 });
const WHO = Object.freeze({ you: 1, neuro: 0.85 });
const OPPOSITE = { in: ['apart'], with: ['apart'], apart: ['with', 'in', 'needs', 'then', 'like', 'over'], like: ['against', 'apart'], against: ['like'], needs: ['apart'], then: ['apart'], over: ['apart'] };
// what each measured relation between things (expression.AXES) says about two ideas of one clause when no word does
const AXIS = { connection: 'with', hierarchy: 'over', cycle: 'then', opposition: 'against', convergence: 'with', dispersion: 'apart', flow: 'then', containment: 'in', sequence: 'then', growth: 'then', depth: 'needs' };

const cos = (a, b) => { if (!a || !b || a.length !== b.length) return null; let s = 0, p = 0, q = 0; for (let i = 0; i < a.length; i++) { s += a[i] * b[i]; p += a[i] * a[i]; q += b[i] * b[i]; } return p && q ? s / Math.sqrt(p * q) : null; };
// How near two sketches are in subject, 0..1: what unrelated and what closely related clauses measure, per source.
const NEAR = { meaning: [0.22, 0.56], words: [0.05, 0.55] };
const kin = (c, source) => { const [lo, hi] = NEAR[source] ?? NEAR.words; return c === null ? null : clamp((c - lo) / (hi - lo), 0, 1); };
const more = (a, b) => 1 - (1 - a) * (1 - clamp(b, 0, 1));

export class Context {
  constructor() { this.clear(); }
  clear() {
    this.ideas = new Map();     // key -> { key, w: how present it is, sure, at: clause count, by: { you, neuro }, said }
    this.links = [];            // { a, b, kind, s, src: 'cue' | 'axis' | 'model', at }
    this.axes = null;           // the twelve relations, over the recent clauses
    this.latent = null;
    this.topic = null; this.source = null;   // the subject's direction and who measured it
    this.focus = null;          // the idea spoken about now
    this.count = 0;
    // what is happening to the understanding, each 0..1 and fading: a subject left for another (shift), something taken
    // back (revise), something new (discover), a known idea taken up again (return), ends coming together (settle)
    this.change = { shift: 0, revise: 0, discover: 0, return: 0, settle: 0 };
    this.open = 0;              // how open the question is: asked, not yet answered
    this.version = 0;           // +1 whenever what it says changed
  }

  // The state before words that may still change, and back to it.
  save() { return { change: { ...this.change }, ideas: [...this.ideas].map(([k, v]) => [k, { ...v, by: { ...v.by } }]), links: this.links.map((l) => ({ ...l })), axes: this.axes && { ...this.axes }, latent: this.latent && [...this.latent], topic: this.topic && [...this.topic], source: this.source, focus: this.focus, count: this.count, open: this.open }; }
  restore(s) {
    this.ideas = new Map(s.ideas.map(([k, v]) => [k, { ...v, by: { ...v.by } }])); this.links = s.links.map((l) => ({ ...l }));
    this.change = { ...s.change };
    Object.assign(this, { axes: s.axes && { ...s.axes }, latent: s.latent && [...s.latent], topic: s.topic && [...s.topic], source: s.source, focus: s.focus, count: s.count, open: s.open });
    this.version++;
  }

  get present() { return [...this.ideas.values()].filter((i) => i.w > FADE.dormant).sort((a, b) => b.w - a.w); }

  // One clause (discourse.mjs read), who said it ('you' | 'neuro'), its reading from the server or null, and how sure
  // the words are (below 1 while they are still being said).
  take(c, { who = 'you', reading = null, sure = 1 } = {}) {
    const weight = (WHO[who] ?? 0.8) * clamp(finite(sure, 1), 0, 1), ch = this.change;
    this.count++; this.version++;
    // ideas by key; a pronoun is the idea in focus
    const named = c.ideas.map((i) => (i.back ? this.focus : i.key)), keys = [...new Set(named.filter(Boolean))];
    const known = keys.filter((k) => this.ideas.has(k)), fresh = keys.filter((k) => !this.ideas.has(k)), back = known.filter((k) => this.ideas.get(k).w < FADE.dormant * 2);
    const had = this.present.length > 0;

    // does the subject stay? Its direction, shared ideas and a pronoun all say so; any one is enough
    const source = reading?.source ?? null, near = this.topic && source === this.source ? kin(cos(reading?.sketch, this.topic), source) : null;
    const held = Math.max(near ?? 0, keys.length ? known.length / keys.length : 0, c.ideas.some((i) => i.back) ? 0.7 : 0);
    let shift = c.move === 'turn' ? 1 : !had || (near === null && !keys.length) ? 0 : clamp(1 - held * 1.6, 0, 1) * (near === null ? 0.5 : 1);
    if (['contrast', 'conclude', 'agree', 'flip', 'correct'].includes(c.move)) shift *= 0.4;
    shift *= sure < 1 ? 0.5 : 1;
    if (shift > 0.05) {   // what was there recedes as far as the subject moved; what is taken along stays
      for (const i of this.ideas.values()) if (!keys.includes(i.key)) i.w *= 1 - 0.85 * shift;
      for (const l of this.links) if (!(keys.includes(l.a) && keys.includes(l.b))) l.s *= 1 - 0.85 * shift;
      ch.shift = more(ch.shift, shift);
    }
    // everything this clause does not touch is a little older
    for (const i of this.ideas.values()) if (!keys.includes(i.key)) i.w *= 1 - FADE.clause * (c.move === 'conclude' ? 0.4 : 1);
    for (const l of this.links) if (!keys.includes(l.a) && !keys.includes(l.b)) l.s *= 1 - FADE.clause * (c.move === 'conclude' ? 0.4 : 1);

    // a correction loosens what the talk last held: those links wait for what replaces them
    if (c.move === 'correct' && had) { const last = Math.max(...this.links.map((l) => l.at), -1); for (const l of this.links) if (this.count - l.at <= 4 || l.at === last) l.s *= 0.45; ch.revise = more(ch.revise, 0.8 * weight); }
    if (c.move === 'flip') { const l = [...this.links].filter((x) => !EVEN.has(x.kind) && x.s > 0.1).sort((x, y) => y.at - x.at)[0]; if (l) { [l.a, l.b] = [l.b, l.a]; l.s = more(l.s, 0.3); l.at = this.count; } ch.revise = more(ch.revise, 0.9 * weight); }

    keys.forEach((k, n) => {
      const i = this.ideas.get(k) ?? { key: k, w: 0, sure: 0, at: this.count, born: this.count, by: { you: 0, neuro: 0 } };
      i.w = more(i.w, weight * (n === 0 ? 0.62 : n === 1 ? 0.52 : 0.34)); i.sure = Math.max(i.sure, sure); i.at = this.count; i.by[who] = more(i.by[who] ?? 0, weight * 0.5);
      this.ideas.set(k, i);
    });
    if (had && fresh.length && !shift) ch.discover = more(ch.discover, 0.3 * weight * fresh.length);
    if (back.length) ch.return = more(ch.return, 0.6 * weight);
    if (keys.length) this.focus = keys.includes(this.focus) && c.move !== 'contrast' ? this.focus : keys[0];

    // how the clause puts its ideas to each other: its own words first, else what it was measured to be about
    const lead = reading?.axes ? this.leading(reading.axes) : null, told = new Set();
    for (const r of c.relations) {
      const a = named[r.a], b = named[r.b];
      if (!a || !b || a === b) continue;
      let { kind, s } = r;
      if (s < 0.5 && lead && lead.s > 0.45 && AXIS[lead.axis]) { kind = AXIS[lead.axis]; s = lead.s; }
      this.join(a, b, kind, s * weight, s < 0.5 ? 'axis' : 'cue'); told.add(`${a} ${b}`).add(`${b} ${a}`);
    }
    if (lead && AXIS[lead.axis]) for (let i = 0; i + 1 < keys.length && i < 2; i++) if (!told.has(`${keys[i]} ${keys[i + 1]}`)) this.join(keys[i], keys[i + 1], AXIS[lead.axis], lead.s * 0.75 * weight, 'axis');
    if (!lead && !c.relations.length && keys.length > 1) this.join(keys[0], keys[1], 'with', 0.22 * weight, 'axis');

    if (c.both && !told.size) { const l = [...this.links].sort((x, y) => y.at - x.at || y.s - x.s)[0]; if (l) { for (const k of [l.a, l.b]) { const i = this.ideas.get(k); if (i) { i.w = more(i.w, 0.4 * weight); i.at = this.count; } } this.join(l.a, l.b, c.both.kind, c.both.s * weight, 'cue'); } }

    // the measured side: the relations and the direction of the subject follow the talk, faster when it turns
    if (reading?.axes) {
      const k = this.axes ? clamp(0.34 + 0.6 * shift, 0, 1) * weight : 1;
      this.axes = Object.fromEntries(AXES.map((a) => [a, this.axes ? this.axes[a] + (reading.axes[a] - this.axes[a]) * k : reading.axes[a]]));
      this.latent = reading.latent.map((v, i) => (this.latent ? this.latent[i] + (v - this.latent[i]) * k : v));
      const t = reading.sketch ?? null;
      if (t) { this.topic = this.topic && this.topic.length === t.length && source === this.source ? this.topic.map((v, i) => v + (t[i] - v) * k) : [...t]; this.source = source; }
    }
    if (c.move === 'ask' && who === 'you') this.open = more(this.open, 0.7 * weight);
    else if (who === 'neuro') this.open *= 0.8;
    if (c.move === 'conclude' || (c.move === 'agree' && who === 'you')) { ch.settle = more(ch.settle, 0.75 * weight); this.open *= 0.6; }
    this.trim();
  }

  // The relation a reading is most about, and how clearly it stands out from the next.
  leading(axes) { const o = AXES.filter((a) => a !== 'precision').sort((a, b) => axes[b] - axes[a]); return { axis: o[0], s: clamp(0.3 + 0.5 * axes[o[0]] * smooth((axes[o[0]] - axes[o[1]]) / 0.2), 0, 0.8) }; }

  // Two ideas put to each other. A link that says the opposite of one that held is a change of mind, and replaces it.
  join(a, b, kind, s, src) {
    if (!RELATIONS.includes(kind) || a === b || !(s > 0.04)) return;
    if (EVEN.has(kind) && a > b) [a, b] = [b, a];
    const same = this.links.filter((l) => (l.a === a && l.b === b) || (l.a === b && l.b === a)); let old = null;
    for (const l of same) {
      if (l.kind === kind && l.a === a) { old = l; continue; }
      const turned = l.kind === kind || OPPOSITE[kind].includes(l.kind);   // the same relation the other way round, or its opposite
      if (turned && l.s > 0.3 && s > 0.3 && this.count - l.at > 0) { this.change.revise = more(this.change.revise, 0.8 * Math.min(l.s, s)); l.s *= 1 - s; } else l.s *= 1 - (turned ? 0.9 : src === 'axis' ? 0.2 : 0.5) * s;
    }
    if (old) { old.s = more(old.s * 0.6, s); old.at = this.count; if (src !== 'axis') old.src = src; return; }
    if (!same.some((l) => l.s > 0.3) && this.ideas.get(a)?.born < this.count && this.ideas.get(b)?.born < this.count) this.change.discover = more(this.change.discover, 0.7 * s);   // known ideas, never put together before
    this.links.push({ a, b, kind, s, src, at: this.count });
  }
  // What the local model says holds between ideas of this talk (presence/expression.py): [{ a, b, kind }], as words.
  // A word that nobody here said is not taken.
  learn(links, s = 0.85) {
    let n = 0;
    for (const l of (Array.isArray(links) ? links : []).slice(0, 3)) {
      const a = this.find(l?.a), b = this.find(l?.b);
      if (!a || !b || a === b || !RELATIONS.includes(l.kind)) continue;
      for (const k of [a, b]) { const i = this.ideas.get(k); i.w = more(i.w, 0.3); }
      for (const x of this.links) if (x.kind !== l.kind && ((x.a === a && x.b === b) || (x.a === b && x.b === a))) x.s *= 0.3;   // the same words, better understood: no change of mind
      const revise = this.change.revise; this.join(a, b, l.kind, s, 'model'); this.change.revise = revise; n++;
    }
    if (n) { this.version++; this.trim(); }
    return n;
  }
  find(w) { if (typeof w !== 'string') return null; const k = keyOf(w); return this.ideas.has(k) ? k : null; }

  // A word of theirs heard while they still write (in this page only): an idea already here is attended to.
  attend(keys) { for (const k of keys) { const i = this.ideas.get(k); if (i) { if (i.w < FADE.dormant * 2) this.change.return = more(this.change.return, 0.4); i.w = more(i.w, 0.12); this.focus = k; this.version++; } } }
  settle(v = 0.7) { this.change.settle = more(this.change.settle, v); this.open *= 0.4; this.version++; }

  trim() {
    for (const [k, i] of this.ideas) if (i.w < FADE.gone) this.ideas.delete(k);
    if (this.ideas.size > IDEAS) for (const i of [...this.ideas.values()].sort((a, b) => a.w - b.w).slice(0, this.ideas.size - IDEAS)) this.ideas.delete(i.key);
    this.links = this.links.filter((l) => l.s > 0.05 && this.ideas.has(l.a) && this.ideas.has(l.b)).sort((a, b) => b.s - a.s).slice(0, LINKS);
    if (!this.ideas.has(this.focus)) this.focus = this.present[0]?.key ?? null;
  }
  tick(dt) {
    const k = Math.exp((-1.1 * dt) / FADE.seconds), { change: c } = this;
    for (const i of this.ideas.values()) i.w *= k;
    for (const l of this.links) l.s *= k;
    for (const [n, tau] of [['shift', 3], ['revise', 4], ['discover', 4], ['return', 5], ['settle', 14]]) c[n] = c[n] < 0.01 ? 0 : c[n] * Math.exp(-dt / tau);
    this.open *= Math.exp(-dt / 60);
    if ((this.age = (this.age ?? 0) + dt) > 2) { this.age = 0; this.trim(); this.empty = this.ideas.size ? 0 : (this.empty ?? 0) + Math.max(2, dt); if (this.empty > 10 && this.axes) { this.axes = this.latent = this.topic = null; this.version++; } }
  }
  // The reading the rest of the expression composes from (expression.mjs compose), or null.
  reading() { return this.axes ? { source: this.source, axes: { ...this.axes }, latent: this.latent.map((v) => clamp(v, -1, 1)) } : null; }
}
