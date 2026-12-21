// The living entity on a page (docs/presence/MORPHOGENESIS.md): one nerve and one body, fed by the controller
// (presence.mjs) and advanced by the one frame loop (renderer.mjs Player). It owns nothing the page depends on: any
// failure here gives the figure back to the drawn scenes, and the word, the facts and the announcements never wait
// for it. No network and no DOM: the controller passes in what asks the server, and the store.
import { Nerve } from './nerve.mjs';
import { Organism } from './organism.mjs';
import { compose, readWording, readingErrors, expressionErrors, signature } from './expression.mjs';
import { hash } from './morphology.mjs';
import { Converse } from './converse.mjs';
import { Pose } from './pose.mjs';
import { Stage, NOTHING } from './stage.mjs';
import { imagine, PACE as SCENE } from './imagine.mjs';
import { parse, token } from './objects.mjs';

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

const STAND = { in: 'one inside another', needs: 'one resting on another', against: 'two against each other', then: 'one leading to another', over: 'one above another', like: 'two alike', with: 'two joined', apart: 'two kept apart' };
export class Living {
  // engine: the motion engine, whose environment, level and gesture rig are this body's reflexes, and whose budget
  // (motion.mjs MOTION: Reduce Motion or not) every part of the body moves within: its time runs at the budget's pace.
  // calm: an older way to ask for a calmer stage (things fade in where they stand, no limb holds them); the engine's
  // budget asks for it too. name: whose body it
  // is (the same name, the same habits). ask(taskId, moment, deliberate) -> promise of the server's reply, or null.
  constructor(engine, { name = 'neuro', ask = null, store = null, now = () => Date.now(), may = () => true, without = [], meaning = null, calm = () => false } = {}) {
    this.talk = without.includes('meaning') ? null : new Converse({ name, ask: meaning, may, learn: without.includes('stage') || without.includes('things') ? null : (list, now) => this.learn(list, now), heavy: () => this.settleQuietly() });   // what is being talked about, as a form of the body
    Object.assign(this, { engine, ask, store, now, may, without, name, calm });
    this.sketches = new Map();     // idea -> its shapes (objects.mjs), as the local model drew it; the last 16, in this page only
    this.scene = null; this.scened = 99; this.looked = 0; this.foundAt = -99; this.age = 0; this.blank = 0;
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
    this.nerve = new Nerve(); this.body = new Organism({ seed: this.name }); this.body.form = this.talk?.form ?? null; this.signs = []; this.scene = null; this.scened = 99;
    this.stage = this.without.includes('stage') ? null : new Stage(this.name); this.body.stage = this.stage; this.body.figure = this.stage ? new Pose(this.name) : null;
    if (this.last) this.feel(...this.last);
  }

  // ---- what the page knows ------------------------------------------------------------------------------------------
  feel(intent, { evidence = null, typing = false, scene = null, activities = null } = {}) {
    this.last = [intent, { evidence, typing, scene, activities }];
    this.nerve.feel(intent, { evidence, typing, activities, without: this.without });
    const what = intent && !intent.unknown ? `${intent.concept ?? intent.activity}` : null, load = this.nerve.goal.energy + this.nerve.goal.activation;
    if (what && this.what && what !== this.what && !intent.subtle) { const d = load - this.load; this.body.start((d < 0 ? -1 : 1) * (0.6 + 0.4 * Math.min(1, Math.abs(d))), this.engine.budget?.reach ?? 1); }
    this.what = what; this.load = load;
    const s = signsOf(scene);
    this.hush = s.hush; this.signs = s.slots; this.body.avoid = s.avoid; this.tone = intent?.concept === 'disconnected' ? 'secondary' : 'ink';
    const id = intent && !intent.unknown ? intent.taskId ?? null : null;
    if (id !== this.lead) { this.lead = id; this.ticket++; this.body.release(); }   // an expression belongs to its task
    const did = this.doing; this.doing = intent && !intent.unknown ? intent.activity ?? null : null; if (this.doing !== did) this.looked = 0;       // other work is taken up at once
    this.step = intent?.step ?? null; this.conflict = Number(evidence?.conflict) || 0;
    this.label = intent?.label ?? null; this.quiet = !!intent?.subtle || intent?.priority === 'background';
    // work nobody is waiting for keeps to its drop (nerve.apart): the body is not given over to it
    this.busy = !!id && !intent.subtle && intent.priority !== 'background' && !['idle', 'resting', 'waiting'].includes(intent.activity) && !s.hush;
  }
  cancelDelivery() {
    this.nerve.beat = null;
    this.voiceDelivery = false;
  }
  deliver(plan, voice = false) {
    if (!plan?.turn || plan.v !== 1 || this.lastDelivery === plan.turn) return;
    this.cancelDelivery();
    this.lastDelivery = plan.turn;
    if (this.background || this.hush || this.without.includes('expression') || this.engine.budget?.mode === 'reduce') return;
    this.voiceDelivery = voice;
    this.nerve.gesture(plan);
    // Let the current words shape the body. Do not add another unsolicited
    // wording-based flourish during the same reply.
    this.since = 0;
  }
  // What was just said, by either side (shared.mjs): the words stay in this page.
  hear(event) {
    if (Number.isInteger(event?.turn) && Number.isInteger(this.lastTurn) && event.turn < this.lastTurn) return;
    if (event?.type === 'delivery') {
      if (event.turn !== this.heavyTurn) this.deliver(event.delivery, !!event.voice);
      return;
    }
    if (['said', 'unsaid', 'forget'].includes(event?.type)) this.cancelDelivery();
    if (event?.type === 'forget') { this.talk?.clear(); this.unshow(); return; }
    if (event?.turn !== undefined && event?.type !== 'draft') { if (event.turn === this.heavyTurn) return; this.lastTurn = event.turn; }
    if (event?.calm) { this.settleQuietly(); return; }
    if (this.on) { try { this.talk?.hear(event); } catch { this.talk?.clear(); } }
  }
  // Words about danger or grief, or the fixed words said to someone in danger (the reply says so, or the server answers
  // "calm"): a calm presence only. Nothing of the exchange is shown, no thing is made of it, no figure taken from it, no
  // colour lit for it, and nothing more of it is heard or sent to be read or drawn.
  settleQuietly() { this.cancelDelivery(); this.heavyTurn = this.lastTurn ?? null; this.talk?.clear(); this.unshow(); }
  // Nothing of what was shown is kept: no idea, no drawing, no scene. The things go back into the body.
  unshow() { this.sketches.clear(); this.asked = null; this.scene = null; this.pastScenes = []; this.scened = 99; this.foundAt = -99; this.wasFound = false; this.stage?.clear(this.body); this.stage?.things.forEach((q) => { q.id = `~gone${q.n}`; q.next = null; }); this.body.figure?.release(); }
  events(list) {
    if (list.some(e => e.type === 'speech.interrupted')) this.cancelDelivery();
    this.nerve.events(list, { without: this.without });
    for (const e of list) if (e.type === 'task.finished' && !this.quiet) this.foundAt = this.age;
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

  // ---- what it shows ----------------------------------------------------------------------------------------------------------
  // Things the local model drew for ideas of this talk: [{ idea, line }]. Checked here again; what does not fit is left out.
  learn(list, now = true) {
    let n = 0;
    for (const s of (Array.isArray(list) ? list : []).slice(0, 2)) {
      const shapes = parse(s?.line), key = typeof s?.idea === 'string' && s.idea.length < 48 ? s.idea : null; if (!shapes || !key) continue;
      if (this.sketches.has(key)) { const had = this.sketches.get(key); this.sketches.delete(key); this.sketches.set(key, had); n++; continue; }      // a thing keeps the form it was first given, for as long as it is talked about
      this.sketches.delete(key); this.sketches.set(key, shapes); n++; if (this.sketches.size > 16) this.sketches.delete(this.sketches.keys().next().value);
    }
    if (n) { this.looked = 0; if (now && this.busy && this.lead && this.talk?.by === 'you') this.asked = { task: this.lead, key: list[0].idea }; }      // what a question is about stays in sight while it is worked on
    return n;
  }
  // What is known this moment, as imagine.mjs takes it. A task's question has no talk: its drawn idea stands for it.
  world() {
    const c = this.talk?.ctx, talking = !!this.talk && (this.talk.recent || this.talk.queue.length > 0 || (c.present.length > 0 && this.talk.t - this.talk.active < SCENE.linger)), r = c?.reading() ?? this.readings.get(this.lead)?.reading ?? null;
    if (c) for (const k of this.sketches.keys()) if (!c.ideas.has(k) && k !== this.asked?.key) this.sketches.delete(k);
    let ideas = (c?.present ?? []).filter((i) => !this.talk.deeds.has(i.key)).map((i) => ({ key: i.key, w: i.w })); const links = (c?.links ?? []).map((l) => ({ a: l.a, b: l.b, kind: l.kind, s: l.s }));
    if (this.asked && this.asked.task === this.lead && !ideas.some((i) => i.key === this.asked.key)) ideas = [...ideas, { key: this.asked.key, w: 0.6 }];
    return { seed: this.name, ideas, links, focus: c?.focus ?? null, axes: r?.axes ?? null, latent: r?.latent ?? null, activity: this.doing, working: this.busy, step: this.step, conflict: this.conflict, talking, who: this.talk?.by ?? null,
      unformed: !!this.talk?.loose || (this.talk?.by === 'you' && this.talk.t - this.talk.active < 1.2), open: c?.open ?? 0, revise: c?.change.revise ?? 0, settle: c?.change.settle ?? 0, found: this.age - this.foundAt < 7, sketches: this.sketches, compact: this.compact, small: this.compact || this.without.includes('things'), calmer: !talking && !this.busy };
  }
  // A thing that stands takes its form as soon as it is known; the scene it is in stays as it is.
  reform(w) {
    const d = this.stage.d, now = (q) => (q ? { id: q.id, line: this.sketches.get(q.id) ?? q.line ?? (w.unformed ? null : token(q.id, w.axes)) } : q ?? null);
    if (!this.scene || !(d.subject || d.other)) return;
    const next = { ...d, subject: now(d.subject), other: now(d.other) }; if (next.subject?.line === d.subject?.line && next.other?.line === d.other?.line) return;
    const at = this.stage.at; if (this.stage.set(next, this.body)) { this.stage.at = at; this.scene.d = next; this.scene.key = JSON.stringify([this.scene.kind, next]); }
  }
  // Every third of a second: is there something better to show? A scene stands at least SCENE.least, unless the work or
  // the understanding has just changed; with a sign for the person beside it, nothing is shown.
  direct(dt) {
    this.age += dt; this.scened += dt; if ((this.looked -= dt) > 0) return; this.looked = Math.max(0, this.looked + 0.3);
    const { stage, body } = this; stage.calm = !!this.engine.calmed || !!this.calm(); stage.budget = this.engine.budget ?? null;
    if (this.hush) { if (this.scene) { stage.clear(body); body.figure?.release(); this.scene = null; this.scened = 0; } if (this.talk) this.talk.hold = null; return; }
    const w = this.world(), news = w.found !== this.wasFound || (w.working ? w.activity : null) !== this.wasDoing, urgent = news || w.revise > 0.5; const kind = this.scene?.kind ?? 'still', least = kind === 'still' ? 0.5 : kind === 'one' && w.links.some((l) => l.s > 0.5) ? SCENE.next : SCENE.least; if (!urgent && this.scened < least) { this.reform(w); return; }       // from stillness it may begin at once, and a second idea joins the first soon
    // an answer is there and its first sentence not yet taken in: what stands waits for it. Words that were taken back have nothing to come.
    this.blank = this.scene?.about && !w.ideas.length && this.talk?.queue.length > 0 ? this.blank + 0.3 : 0; if (this.blank > 0 && this.blank < 2.5 && !news) return;
    const was = this.scene, got = imagine(w, was ? { ...was, age: this.scened } : { n: this.turn, side: this.side, past: this.pastScenes, kind: null });
    const key = JSON.stringify([got.kind, got.d]), changed = key !== was?.key; const seen = () => { this.wasFound = w.found; this.wasDoing = w.working ? w.activity : null; };
    if (changed) {
      if (!stage.set(got.d, body)) return;
      const fresh = got.kind !== was?.kind || got.about !== was?.about || got.verb !== was?.verb; if (fresh) { this.scened = 0; this.pastScenes = [...(this.pastScenes ?? []), got.kind].slice(-4); }
      this.side = got.side; this.scene = { ...got, key, past: this.pastScenes ?? [] };
    }
    seen();
    if (got.pose) body.figure?.take(got.pose.m, got.pose.hold, this.stage.calm ? 0.6 : 1); else body.figure?.release();
    if (this.talk) this.talk.hold = got.kind === 'parts' || got.kind === 'still' ? null : got.kind;      // the body's parts are the ideas, or something else is said: never both
  }

  // ---- frames ------------------------------------------------------------------------------------------------------------
  // Advance and draw one frame into engine.skin. Returns true while the body moves enough to want 60 frames a second.
  frame(dt) {
    if (!this.on) { this.engine.skin = null; return false; }
    const t0 = performance.now();
    try {
      try { this.talk?.tick(dt, this.nerve.now, { mute: !!this.hush || !!this.talk.hold }); } catch { this.talk = null; this.body.form = null; }   // a fault in the meaning costs the meaning, not the body
      if (this.stage) { try { if (!this.body.stage) throw new Error('the stage has failed'); this.direct(dt); } catch { this.drop(); } }   // a fault in what is shown costs that, not the body
      if (this.background || this.hush || this.engine.budget?.mode === 'reduce') this.cancelDelivery();
      const beat = this.nerve.beat;
      const scale = beat ? .62 + .7 * beat.motion : 1;
      this.deliveryScale = (this.deliveryScale ?? 1) + (scale - (this.deliveryScale ?? 1)) * (1 - Math.exp(-dt * 8));
      this.body.advance(dt * (this.engine.budget?.pace ?? 1) * this.deliveryScale, this.nerve, this.engine);   // the figure's own time (Reduce Motion: slower)
      this.since += dt;
      // a talk has no task: how the body carries what is said now follows from the same measured meaning
      if (!this.lead && !this.hush && this.talk?.recent && this.since > PACE.between && this.talk.ctx.reading()) { const r = this.talk.ctx.reading(); this.show(compose(r, { dims: this.nerve.goal, seed: hash(`${this.name} ${this.talk.taken} ${++this.turn}`), recent: this.body.past, moment: this.talk.ctx.change.settle > 0.3 ? 'found' : 'asked' }), r.source, 'talk'); }
      if (this.busy && this.since > PACE.between && !this.body.expressing?.e) this.again();
      else if (this.busy && this.body.expressing && this.body.expressing.t > this.body.expressing.e.tempo.attack + this.body.expressing.e.tempo.hold) this.again();
      const d = this.compact ? DETAIL[2] : DETAIL[this.detail];
      const skin = this.body.draw(this.nerve, this.engine, d);
      if (!skin.body) throw new Error('the body has no outline');
      skin.tone = this.tone; skin.accent = this.nerve.accent; skin.signs = this.signs; skin.things = null; try { if (this.stage?.busy) skin.things = this.stage.draw(this.body.rest * 60, skin.face); } catch { this.drop(); }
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
  drop() { this.stage = null; this.scene = null; Object.assign(this.body, { figure: null, stage: null, limbs: null, room: null, regard: null, beside: null }); if (this.talk) this.talk.hold = null; }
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
  forget() { try { this.store?.removeItem(KEEP_KEY); } catch { /* storage is off */ } this.store = null; this.talk?.clear(); this.unshow(); }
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
  // What it does with what it has made, in plain words; the idea itself is not repeated here.
  showing() {
    const s = this.stage?.says(), DOES = { attend: 'turned toward what was said', present: 'holding up the idea being talked about', turn: 'turning the idea over', inspect: 'looking closely at it', search: 'looking through what it finds', read: 'reading a page', assemble: 'putting it together', open: 'looking into its parts', gather: 'bringing pieces together', plan: 'a way with its stages', work: 'working on it', confirm: 'a finished piece of work', relate: `2 ideas: ${STAND[s?.relation]}` };
    return !s || s.verb === 'rest' ? (this.scene?.kind === 'figure' ? `its whole body, ${this.scene.why.replace('the whole body ', '')}` : 'nothing beside itself') : DOES[s.verb];
  }
  // How the ideas being talked about stand to each other, as the body shows it: relations only, never the words.
  shape() {
    const f = this.talk?.form.says();
    return f && f.hold > 0.15 && f.relations.length ? `${f.parts} ideas: ${[...new Set(f.relations)].slice(0, 3).map((k) => STAND[k]).join(', ')}` : 'its own form';
  }
  stats() {
    const b = this.body;
    return { delivery: this.nerve.beat?.intent ?? null, on: this.on, failures: this.failures, fault: this.fault ?? null, detail: this.compact ? 2 : this.detail, cost: this.cost, t: b.t, speed: b.speed, mass: b.mass,
      dims: { ...this.nerve.now }, apart: this.nerve.apart, level: this.nerve.level, worn: !!this.engine.skin, centre: [b.centre.x, b.centre.y], pieces: this.engine.skin?.loops?.filter((l) => l.area < 0).length ?? 0, talk: this.talk ? { ...this.talk.form.says(), ideas: this.talk.ctx.present.length, change: { ...this.talk.ctx.change }, taken: this.talk.taken, queued: this.talk.queue.length, source: this.talk.ctx.source } : null, stage: this.stage ? { ...this.stage.says(), kind: this.scene?.kind ?? null, why: this.scene?.why ?? null, others: this.scene?.others ?? [], sketches: this.sketches.size, figure: this.body.figure?.hold ?? 0 } : null, expressing: b.expressing ? { source: b.expressing.source, t: b.expressing.t, ...this.shown } : null };
  }
}
