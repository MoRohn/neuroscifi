// The living entity on a page (docs/presence/MORPHOGENESIS.md): one nerve and one body, fed by the controller
// (presence.mjs) and advanced by the one frame loop (renderer.mjs Player). It owns nothing the page depends on: any
// failure here gives the figure back to the drawn scenes, and the word, the facts and the announcements never wait
// for it. No network and no DOM: the controller passes in what asks the server, and the store.
import { Nerve } from './nerve.mjs';
import { Organism } from './organism.mjs';
import { compose, readWording, readingErrors, expressionErrors, signature } from './expression.mjs';
import { hash } from './morphology.mjs';
import { Converse } from './converse.mjs';

export const KEEP_KEY = 'nsf.presence.body';
export const KEEP_MS = 10 * 60 * 1000;
export const PACE = Object.freeze({ meaning: 900, between: 9, retry: 2 });   // ms to wait for the meaning; s between two expressions
// Detail levels, from the finest: grid step of the outline and whether the inner line is drawn. The body's movement is
// the same at every level; only how finely it is drawn changes.
export const DETAIL = Object.freeze([{ step: 2.3, inner: true }, { step: 3, inner: true }, { step: 3.9, inner: false }]);
const BUDGET_MS = 5;

// The places a sign may stand (planner.mjs): where, how much room, and the slots it is drawn in.
export function signsOf(scene) {
  // hush: the sign is for the person (a question, an error, a wait), so the body says nothing beside it. A short memory or
  // a weak network is only a mark: the body keeps clear of it and goes on expressing the question.
  const slots = scene?.slots ?? {}, out = { slots: [], avoid: null, hush: false };
  if (['asking', 'error', 'waiting', 'recovering', 'disconnected'].includes(scene?.concept)) {
    out.slots.push(...(scene.concept === 'asking' ? ['a0', 'a1'] : ['m0', 'm1'])); out.avoid = [83, 20, 15]; out.hush = true;
  }
  if (scene?.sign && slots.m5) { out.slots.push('m5', 'a3'); out.avoid ??= [92, 82, 8]; out.hush ||= scene.sign !== 'degraded'; }
  return out;
}

export class Living {
  // engine: the motion engine, whose environment, level and gesture rig are this body's reflexes. name: whose body it
  // is (the same name, the same habits). ask(taskId, moment, deliberate) -> promise of the server's reply, or null.
  constructor(engine, { name = 'neuro', ask = null, store = null, now = () => Date.now(), may = () => true, without = [], meaning = null } = {}) {
    this.talk = without.includes('meaning') ? null : new Converse({ name, ask: meaning, may });   // what is being talked about, as a form of the body
    Object.assign(this, { engine, ask, store, now, may, without, name });
    this.on = true; this.failures = 0; this.detail = 0; this.cost = 0; this.compact = false;
    this.readings = new Map();     // task id -> { reading, seed } (the last 8)
    this.turn = 0; this.since = 99; this.lead = null; this.moment = 'asked'; this.deliberate = false;
    this.told = new Set();         // task and moment already expressed
    this.tries = new Map();        // task and moment -> how often it came to nothing
    this.ticket = 0;               // a reply that comes back under an older ticket is not shown
    this.begin();
    this.recall();
  }
  // Also the new start after a fault: what the page last said is said again, so no sign is lost.
  begin() {
    this.nerve = new Nerve(); this.body = new Organism({ seed: this.name }); this.body.form = this.talk?.form ?? null; this.signs = [];
    if (this.last) this.feel(...this.last);
  }

  // ---- what the page knows ------------------------------------------------------------------------------------------
  feel(intent, { evidence = null, typing = false, scene = null, activities = null } = {}) {
    this.last = [intent, { evidence, typing, scene, activities }];
    this.nerve.feel(intent, { evidence, typing, activities, without: this.without });
    const what = intent && !intent.unknown ? `${intent.concept ?? intent.activity}` : null, load = this.nerve.goal.energy + this.nerve.goal.activation;
    if (what && this.what && what !== this.what && !intent.subtle) { const d = load - this.load; this.body.start((d < 0 ? -1 : 1) * (0.6 + 0.4 * Math.min(1, Math.abs(d)))); }
    this.what = what; this.load = load;
    const s = signsOf(scene);
    this.hush = s.hush; this.signs = s.slots; this.body.avoid = s.avoid; this.tone = intent?.concept === 'disconnected' ? 'secondary' : 'ink';
    const id = intent && !intent.unknown ? intent.taskId ?? null : null;
    if (id !== this.lead) { this.lead = id; this.ticket++; this.body.release(); }   // an expression belongs to its task
    this.label = intent?.label ?? null; this.quiet = !!intent?.subtle || intent?.priority === 'background';
    // work nobody is waiting for keeps to its drop (nerve.apart): the body is not given over to it
    this.busy = !!id && !intent.subtle && intent.priority !== 'background' && !['idle', 'resting', 'waiting'].includes(intent.activity) && !s.hush;
  }
  // What was just said, by either side (shared.mjs): the words stay in this page.
  hear(event) { if (this.on) { try { this.talk?.hear(event); } catch { this.talk?.clear(); } } }
  events(list) {
    this.nerve.events(list, { without: this.without });
    if (this.without.includes('expression')) return;
    for (const e of list) {
      if (e.type === 'task.finished' && e.task && this.lead === e.task && !this.quiet) this.express(e.task, 'found');
      else if (e.type === 'task.failed' || e.type === 'speech.interrupted') this.body.release();
      else if (e.type === 'stage.advanced' && this.since > PACE.between && e.task) this.again();
    }
    if (this.lead && !this.quiet && this.tries.has(`found|${this.lead}`)) this.express(this.lead, 'found');   // had nothing to go by the first time
    else if (this.busy && this.lead && !this.told.has(`found|${this.lead}`)) this.express(this.lead, 'asked');
  }

  // ---- what it wants to say without words ------------------------------------------------------------------------------
  // Once per task and moment. The meaning of the question comes from the server in a fraction of a second; when it
  // does not, the wording alone decides. A composition by the local model, if one comes, follows seconds later and
  // takes over from what is there. Nothing waits for either.
  async express(task, moment) {
    const key = `${moment}|${task}`;
    if (!this.on || !this.may() || this.told.has(key) || this.now() < (this.tries.get(key)?.after ?? 0)) return;
    this.told.add(key); if (this.told.size > 64) this.told.delete(this.told.values().next().value);
    this.moment = moment;
    const ticket = ++this.ticket, mine = () => this.ticket === ticket && this.lead === task && this.on;
    const label = this.label ?? '', seed = hash(`${task}|${moment}|${this.name}`);
    let reading = null;
    const known = this.readings.get(task);
    const learn = (reply) => {
      if (reply?.status !== 'ok' || readingErrors(reply.reading).length) return null;
      this.remember(task, reply.reading, seed); return reply.reading;
    };
    if (known && (known.reading.source !== 'wording' || !this.ask)) reading = known.reading;
    else if (this.ask) {
      let t; const late = new Promise((r) => { t = setTimeout(r, PACE.meaning, null); });
      // a meaning that comes later than that still serves the next expression of this task (again)
      reading = await Promise.race([Promise.resolve(this.ask(task, moment, false)).then(learn).catch(() => null), late]);
      clearTimeout(t);
    }
    reading ??= label ? readWording(label) : null;
    if (!mine()) { this.told.delete(key); return; }
    if (!reading) {      // nothing to go by: tried again after a moment, twice
      const n = (this.tries.get(key)?.n ?? 0) + 1; this.tries.set(key, { n, after: this.now() + PACE.retry * 1000 }); if (this.tries.size > 64) this.tries.delete(this.tries.keys().next().value);
      if (n < 3) this.told.delete(key);
    } else {
      if (!this.readings.has(task)) this.remember(task, reading, seed);
      this.show(compose(reading, { dims: this.nerve.goal, seed, recent: this.body.past, moment }), reading.source, key);
    }
    if (!reading || !this.ask || !this.deliberate || !this.may()) return;
    const reply = await Promise.resolve(this.ask(task, moment, true)).catch(() => null);
    if (reply?.status === 'ok' && !expressionErrors(reply.expression).length && mine()) this.show(reply.expression, 'model', key);
  }
  remember(task, reading, seed) { this.readings.set(task, { reading, seed }); if (this.readings.size > 8) this.readings.delete(this.readings.keys().next().value); }
  // Long work goes on being expressed: the same reading under what is going on now, leaning away from what was shown.
  again() {
    const asked = this.readings.get(this.lead), now = this.talk?.ctx.reading(), known = asked && now ? { ...asked, reading: now } : asked;   // what is talked about now, where that is known
    if (known) this.show(compose(known.reading, { dims: this.nerve.goal, seed: known.seed + 7919 * ++this.turn, recent: this.body.past, moment: 'asked' }), known.reading.source, `again|${this.lead}`);
  }
  show(e, source, id) { if (this.body.express(e, { source, id })) { this.since = 0; this.shown = { intention: e.intention, source, operators: signature(e) }; return true; } return false; }

  // ---- frames ------------------------------------------------------------------------------------------------------------
  // Advance and draw one frame into engine.skin. Returns true while the body moves enough to want 60 frames a second.
  frame(dt) {
    if (!this.on) { this.engine.skin = null; return false; }
    const t0 = performance.now();
    try {
      try { this.talk?.tick(dt, this.nerve.now, { mute: !!this.hush }); } catch { this.talk = null; this.body.form = null; }   // a fault in the meaning costs the meaning, not the body
      this.body.advance(dt, this.nerve, this.engine);
      this.since += dt;
      // a talk has no task: how the body carries what is said now follows from the same measured meaning
      if (!this.lead && !this.hush && this.talk?.recent && this.since > PACE.between && this.talk.ctx.reading()) { const r = this.talk.ctx.reading(); this.show(compose(r, { dims: this.nerve.goal, seed: hash(`${this.name} ${this.talk.taken} ${++this.turn}`), recent: this.body.past, moment: this.talk.ctx.change.settle > 0.3 ? 'found' : 'asked' }), r.source, 'talk'); }
      if (this.busy && this.since > PACE.between && !this.body.expressing?.e) this.again();
      else if (this.busy && this.body.expressing && this.body.expressing.t > this.body.expressing.e.tempo.attack + this.body.expressing.e.tempo.hold) this.again();
      const d = this.compact ? DETAIL[2] : DETAIL[this.detail];
      const skin = this.body.draw(this.nerve, this.engine, d);
      if (!skin.body) throw new Error('the body has no outline');
      skin.tone = this.tone; skin.accent = this.nerve.accent; skin.signs = this.signs;
      this.engine.skin = skin;
    } catch (error) {
      this.fault = String(error?.message ?? error); this.engine.skin = null;
      if (++this.failures >= 2) this.on = false; else this.begin();
      return false;
    }
    const ms = performance.now() - t0;
    this.cost += (Math.min(ms, 50) - this.cost) * 0.04;
    if (this.cost > BUDGET_MS && this.detail < 2) { this.detail++; this.cost = BUDGET_MS / 2; } else if (this.cost < BUDGET_MS / 8 && this.detail > 0) this.detail--;
    return this.body.lively && !this.slow;
  }
  get slow() { return this.detail === 2 && this.cost > BUDGET_MS; }   // such a device keeps to 30 frames a second (Player)

  // ---- from one page to the next --------------------------------------------------------------------------------------------
  // Numbers only, in this tab's own storage: the words of an intention stay on the page they were shown on.
  keep() {
    if (!this.store || !this.on) return;
    const s = this.body.keep(this.nerve);
    s.expr = s.expr.map((x) => ({ ...x, id: null, e: { ...x.e, intention: 'carried over' } }));
    try { this.store.setItem(KEEP_KEY, JSON.stringify({ at: this.now(), body: s })); } catch { /* not kept */ }
  }
  // The pairing or the session is over: nothing of the body stays in the tab, and nothing more is written.
  forget() { try { this.store?.removeItem(KEEP_KEY); } catch { /* storage is off */ } this.store = null; this.talk?.clear(); }
  recall() {
    if (!this.store) return false;
    try {
      const raw = JSON.parse(this.store.getItem(KEEP_KEY) || 'null'), age = this.now() - raw?.at;
      return !!raw && age >= 0 && age < KEEP_MS && this.body.resume(raw.body, this.nerve);
    } catch { return false; }
  }

  // What the panel says about it, in plain words; nothing here is a claim about a feeling.
  account() {
    const WORD = { activation: 'activity', focus: 'attention on one thing', breadth: 'looking widely', uncertainty: 'open questions', conflict: 'disagreement', complexity: 'many parts',
      energy: 'pace', inward: 'work without words', receptive: 'attention to you', output: 'answering', growth: 'something learned or found' };
    const top = Object.entries(this.nerve.goal).filter(([d, v]) => WORD[d] && v > 0.15).sort((a, b) => b[1] - a[1]).slice(0, 3);
    const from = { model: 'composed by the local model', meaning: 'from the meaning of the question', words: 'from the meaning of its words', wording: 'from the wording only' };
    const x = this.body.expressing;
    return { shape: this.shape(), expression: x && this.shown ? `${this.shown.intention} (${from[x.source]})` : 'none right now',
      moves: top.length ? top.map(([d]) => { const w = this.nerve.why[d] ?? []; return `${WORD[d]} (${w.map(([f, k]) => `${f}, ${k}`).slice(0, 1).join('; ') || 'a recent event'})`; }).join('; ') : 'its own rhythm only' };
  }
  // How the ideas being talked about stand to each other, as the body shows it: relations only, never the words.
  shape() {
    const f = this.talk?.form.says(), WORD = { in: 'one inside another', needs: 'one resting on another', against: 'two against each other', then: 'one leading to another', over: 'one above another', like: 'two alike', with: 'two joined', apart: 'two kept apart' };
    return f && f.hold > 0.15 && f.relations.length ? `${f.parts} ideas: ${[...new Set(f.relations)].slice(0, 3).map((k) => WORD[k]).join(', ')}` : 'its own form';
  }
  stats() {
    const b = this.body;
    return { on: this.on, failures: this.failures, fault: this.fault ?? null, detail: this.compact ? 2 : this.detail, cost: this.cost, t: b.t, speed: b.speed, mass: b.mass,
      dims: { ...this.nerve.now }, apart: this.nerve.apart, level: this.nerve.level, worn: !!this.engine.skin, centre: [b.centre.x, b.centre.y], pieces: this.engine.skin?.loops?.filter((l) => l.area < 0).length ?? 0, talk: this.talk ? { ...this.talk.form.says(), ideas: this.talk.ctx.present.length, change: { ...this.talk.ctx.change }, taken: this.talk.taken, queued: this.talk.queue.length, source: this.talk.ctx.source } : null, expressing: b.expressing ? { source: b.expressing.source, t: b.expressing.t, ...this.shown } : null };
  }
}
