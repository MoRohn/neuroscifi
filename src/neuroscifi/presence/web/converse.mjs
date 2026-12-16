// The entity's side of a conversation (docs/presence/SEMANTIC_FORM.md §Time): it takes what both sides say clause by
// clause, at the pace it is said, read or spoken, into the shared context (context.mjs) and lets the form (form.mjs)
// follow. Words still being said or written count for little and are taken back when they change; a reply that is cut
// off goes no further than it was heard; what was forgotten is gone at once. The server is asked what the clauses are
// about (once per text, in small batches) and, when a reply is there, how its ideas stand to each other; nothing waits
// for either for longer than PACE.late, and without them the words alone decide.
import { clamp, smooth } from './morphology.mjs';
import { read, settledPart } from './discourse.mjs';
import { Context } from './context.mjs';
import { Form } from './form.mjs';
import { AXES } from './expression.mjs';

export const PACE = Object.freeze({ late: 1, you: 0.8, spoken: 2.7, shown: 4.4, least: 0.9, most: 4.2, whole: 40, quiet: 1.4, aim: 0.25 });   // s; words a second for a spoken and a shown reply
export const LIMIT = Object.freeze({ clauses: 24, queue: 48, batch: 12, bytes: 900, chars: 240, text: 600, ideas: 8 });
const bytes = (v) => new TextEncoder().encode(JSON.stringify(v)).length;
const words = (t) => t.split(/\s+/).length;

export class Converse {
  // ask({ texts } | { text, ideas }) -> promise of the server's reply, or null; may(): whether anybody sees the figure
  constructor({ name = 'neuro', ask = null, may = () => true, clock = Date.now } = {}) {
    Object.assign(this, { name, ask, may, clock });
    this.ctx = new Context(); this.form = new Form(name); this.clear();
  }
  // Everything said is forgotten here; the form lets go at its own pace.
  clear() {
    this.ctx.clear(); this.form.clear(); this.queue = []; this.before = null; this.loose = null; this.reply = null; this.said = '';
    this.found = null; this.sent = null; this.lag = 0; this.t = 0; this.next = 0; this.aimed = 0; this.ticket = (this.ticket ?? 0) + 1; this.active = -99; this.taken = 0; this.shape = null;
  }
  get recent() { return this.t - this.active < 7; }      // something was said a moment ago

  hear(e) {
    switch (e?.type) {
      case 'draft': this.tentative('draft', settledPart(e.text), 0.4); break;
      case 'said': if (e.final) this.told(e); else this.tentative(e.turn, settledPart(e.text), 0.5); break;
      case 'reply': this.answered(e); break;
      case 'unsaid': this.back(); this.queue = this.queue.filter((q) => q.turn !== e.turn); if (this.sent?.turn === e.turn) { this.ctx.restore(this.sent.saved); this.ctx.tick(this.sent.lag); this.sent = null; } break;
      case 'forget': this.clear(); break;
      default:
    }
  }
  // Words that may still change: the context as it was before them, plus what is settled of them, lightly.
  tentative(id, text, sure) {
    if (this.loose?.id === id && this.loose.text === text) return;
    if (!text && !this.before) return;
    if (!this.before) { this.before = this.ctx.save(); this.lag = 0; } else this.base();
    this.loose = { id, text, sure };
    if (!text.trim()) { this.before = this.loose = null; return; }
    for (const c of read(text).slice(-6)) this.ctx.take(c, { who: 'you', sure });
    this.active = this.t;
  }
  // The context as it is without the words still being written: as old by now as it would be had nobody written.
  base() { this.ctx.restore(this.before); if (this.lag > 0) { this.ctx.tick(this.lag); this.before = this.ctx.save(); } this.lag = 0; }
  // What is settled while somebody is still writing goes under their words, not over them: taken back, the words leave it.
  commit(fn) {
    const l = this.loose; if (!this.before) { fn(); return; }
    this.base(); fn(); this.before = this.ctx.save(); this.loose = null; const at = this.active; this.tentative(l.id, l.text, l.sure); this.active = at;
  }
  back() { if (this.before) this.base(); this.before = this.loose = null; }
  // The person's words, sent or final: an unfinished reply stops being told here, as it stopped being heard.
  told({ turn, text }) {
    this.back();
    this.ticket++; this.found = null; this.sent = { turn, saved: this.ctx.save(), lag: 0 };      // what the model still says of the turn before is too late
    this.queue = []; this.next = this.t; this.reply = null; this.said = text;
    this.enqueue(read(text), 'you', turn, (c) => clamp(words(c.text) / 9, 0.45, PACE.you));
  }
  answered({ turn, text, from, voice }) {
    this.sent = null;
    const list = read(text.slice(from));
    const rate = voice ? PACE.spoken : PACE.shown;
    this.enqueue(list, 'neuro', turn, (c) => clamp(words(c.text) / rate, PACE.least, PACE.most));
    this.reply = { turn, text, at: this.t + PACE.quiet };
  }
  enqueue(list, who, turn, lasts) {
    // a long text: its opening, its end and the clauses that put ideas to each other say what it is about
    const keep = list.length <= LIMIT.clauses ? list : list.filter((c, i) => i < 4 || i >= list.length - 4 || c.relations.some((r) => r.s >= 0.5) || c.move === 'conclude').slice(-LIMIT.clauses);
    const whole = keep.reduce((s, c) => s + lasts(c), 0), k = whole > PACE.whole ? PACE.whole / whole : 1;
    this.next = Math.max(this.next, this.t);
    const items = keep.map((c, i) => { const q = { c, who, turn, at: this.next, reading: undefined, end: i === keep.length - 1 }; this.next += Math.max(0.35, lasts(c) * k); return q; });
    this.queue.push(...items); if (this.queue.length > LIMIT.queue) this.queue.splice(0, this.queue.length - LIMIT.queue);
    this.measure(items);
  }
  measure(items) {
    if (!this.ask || !this.may()) { for (const q of items) q.reading = null; return; }
    for (let i = 0; i < items.length;) {
      const batch = []; while (i < items.length && batch.length < LIMIT.batch && (!batch.length || bytes({ texts: [...batch, items[i]].map((q) => q.c.text.slice(0, LIMIT.chars)) }) < LIMIT.bytes)) batch.push(items[i++]);
      let texts = batch.map((q) => q.c.text.slice(0, LIMIT.chars)); if (bytes({ texts }) >= LIMIT.bytes) texts = texts.map((t) => t.slice(0, 70));
      Promise.resolve(this.ask({ texts })).then((r) => { const ok = r?.status === 'ok' && Array.isArray(r.readings) && r.readings.length === batch.length; batch.forEach((q, n) => { q.reading = ok ? sound(r.readings[n], r.source) : null; }); }).catch(() => { for (const q of batch) q.reading = null; });
    }
  }
  // How the exchange's ideas stand to each other, from the local model: taken when the reply has been told.
  async relate() {
    const r = this.reply, ticket = this.ticket; this.reply = null;
    if (!r || !this.ask || !this.may()) return;
    const text = `${this.said.slice(-200)}\n${r.text.length > 390 ? `${r.text.slice(0, 190)} … ${r.text.slice(-190)}` : r.text}`.trim().slice(0, LIMIT.text), low = text.toLowerCase();
    const count = new Map();
    for (const c of read(text)) for (const i of c.ideas) if (!i.back) { const w = i.label.split(' ').at(-1).toLowerCase(); if (/^[\p{L}\p{N}][\p{L}\p{N}’'-]{1,39}$/u.test(w) && low.includes(w)) count.set(w, (count.get(w) ?? 0) + 1 + (c.relations.length ? 0.5 : 0)); }
    const ideas = [...count].sort((a, b) => b[1] - a[1]).slice(0, LIMIT.ideas).map(([w]) => w);
    if (ideas.length < 2) return;
    while (bytes({ text, ideas }) > 1000 && ideas.length > 2) ideas.pop();
    const reply = await Promise.resolve(this.ask({ text, ideas })).catch(() => null);
    if (reply?.status === 'ok' && this.ticket === ticket) this.found = { links: reply.links, turn: r.turn };
  }

  // dt: seconds since the last frame. `nerve`: what the server measured about the work (disagreement between sources).
  tick(dt, nerve = null, { mute = false } = {}) {
    this.t += dt;
    // a page nobody saw drew nothing, and its talk is older by that time all the same
    const now = this.clock(), away = (now - (this.wall ?? now)) / 1000, gone = away > 2 ? away : 0; this.wall = now;
    if (this.before) this.lag += dt + gone; if (this.sent) this.sent.lag += dt + gone;
    // what was still to be told has been said meanwhile
    if (gone) { const due = this.queue.splice(0); if (due.length) this.commit(() => { for (const q of due) this.ctx.take(q.c, { who: q.who, reading: q.reading ?? null }); }); this.next = this.t; this.ctx.tick(gone); }
    while (this.queue.length && this.queue[0].at <= this.t && (this.queue[0].reading !== undefined || this.t > this.queue[0].at + PACE.late)) {
      const q = this.queue.shift(); this.commit(() => { this.ctx.take(q.c, { who: q.who, reading: q.reading ?? null });
        if (q.end && q.who === 'neuro' && !this.queue.length) this.ctx.settle(0.45); });      // it has been said
      this.active = this.t; this.taken++;
    }
    if (this.reply && this.t > this.reply.at) this.relate();
    if (this.found && !this.queue.length) { const { links } = this.found; this.commit(() => this.ctx.learn(links)); this.found = null; this.active = this.t; }
    this.ctx.tick(dt);
    this.form.mute = mute;
    this.form.turning = this.ctx.axes ? smooth((this.ctx.axes.cycle - 0.62) / 0.25) : 0;
    if ((this.aimed += dt) >= PACE.aim) { this.aimed = 0; const did = this.form.aim(this.ctx, { tension: nerve?.conflict ?? 0 }); if (did !== 'keep' && did !== 'wait') this.shape = did; }
  }
}

// A reading as the context takes it, or null when anything in it is not what it should be.
function sound(r, source) {
  const list = (a, n, m) => Array.isArray(a) && (n === null ? a.length > 7 && a.length <= 64 : a.length === n) && a.every((v) => Number.isFinite(v) && Math.abs(v) <= m);
  if (!r || typeof r !== 'object' || !['meaning', 'words'].includes(source) || !r.axes || !AXES.every((a) => Number.isFinite(r.axes[a]) && r.axes[a] >= 0 && r.axes[a] <= 1) || !list(r.latent, 8, 1) || !list(r.sketch, null, 99)) return null;
  return { source, axes: r.axes, latent: r.latent, sketch: r.sketch };
}
