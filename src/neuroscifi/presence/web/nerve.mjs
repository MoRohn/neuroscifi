// The nerve (docs/presence/MORPHOGENESIS.md §Nerve): everything the page really knows about what the individual is
// doing, at once, as one continuous state. Every running activity counts, not only the leading one; what the server
// measured (evidence), the measured audio level and the events add to it. Nothing here picks a shape: the dimensions
// go to the body (organism.mjs), where they change how the matter behaves.
// Each influence names where it came from: `measured` (a number the server or this page counted) or `inferred` (read
// off the kind of work that is running). No dimension is a claim about a feeling or about a model's thoughts.
import { clamp, ease, finite } from './morphology.mjs';

// A single, time-bounded modulation of the existing springs. Never touch task
// completion, listening, audio level, or any measured state.
const GESTURES = Object.freeze({
  acknowledge: { receptive: .65, coherence: .55 }, clarify: { focus: .9, receptive: .9 },
  celebrate: { growth: .93, breadth: .9, energy: .7, flexibility: .55 },
  uncertain: { inward: .8, uncertainty: .65 }, repair: { coherence: .9, focus: .8 },
  disagree: { focus: .7, coherence: .9 }, suggest: { breadth: .7, receptive: .45 },
  answer: { coherence: .5, focus: .4 },
});

export const DIMS = Object.freeze(['activation', 'focus', 'breadth', 'uncertainty', 'conflict', 'complexity', 'energy',
  'inward', 'receptive', 'output', 'growth', 'coherence', 'flexibility', 'vitality']);
export const ACCENTS = Object.freeze(['purple', 'blue', 'mint', 'yellow', 'pink']);

// What a kind of work adds, 0..1 per dimension (inferred). These are tendencies that add up with everything else that
// runs, never a picture: two kinds at once give a state neither gives alone.
const KIND = Object.freeze({
  listening: { receptive: 0.95, focus: 0.5, activation: 0.3 }, interpreting: { focus: 0.6, inward: 0.45, activation: 0.4, receptive: 0.3 },
  reasoning: { inward: 0.85, focus: 0.7, complexity: 0.8, activation: 0.6 }, planning: { breadth: 0.55, complexity: 0.55, inward: 0.4, activation: 0.45 },
  searching: { breadth: 0.9, energy: 0.6, activation: 0.6, uncertainty: 0.35 }, reading: { focus: 0.55, receptive: 0.45, inward: 0.3, activation: 0.4 },
  analyzing: { complexity: 0.75, focus: 0.6, activation: 0.55 }, verifying: { focus: 0.85, complexity: 0.4, uncertainty: 0.25, activation: 0.5 },
  comparing: { conflict: 0.45, focus: 0.5, complexity: 0.5, activation: 0.5 }, learning: { growth: 0.8, inward: 0.35, activation: 0.4 },
  consolidating: { inward: 0.6, growth: 0.45, focus: 0.45, activation: 0.35 }, predicting: { breadth: 0.5, uncertainty: 0.45, inward: 0.4, activation: 0.4 },
  simulating: { breadth: 0.45, complexity: 0.6, uncertainty: 0.4, activation: 0.45 }, executing: { energy: 0.85, focus: 0.6, output: 0.45, activation: 0.75 },
  generating: { output: 0.75, energy: 0.45, complexity: 0.35, activation: 0.6 }, responding: { output: 0.9, energy: 0.4, activation: 0.5 },
  waiting: { receptive: 0.5, activation: 0.1 }, recovering: { uncertainty: 0.4, energy: 0.25, activation: 0.3 }, idle: {}, resting: {},
});
const WEIGHT = Object.freeze({ user_critical: 1, communication: 1, foreground: 0.92, tool: 0.7, background: 0.42, idle: 0 });
const TONE = Object.freeze({ listening: 'mint', interpreting: 'blue', reasoning: 'blue', planning: 'purple', searching: 'yellow', reading: 'purple',
  analyzing: 'mint', verifying: 'blue', comparing: 'pink', learning: 'mint', consolidating: 'purple', predicting: 'yellow', simulating: 'purple',
  executing: 'mint', generating: 'yellow', responding: 'yellow', waiting: 'pink', recovering: 'blue', idle: 'purple', resting: 'purple' });

// What a real event adds for a while (events.mjs names its evidence): { add, for: seconds to fall to a third }.
const EVENT = Object.freeze({
  'question.arrived': { add: { receptive: 0.5, uncertainty: 0.25 }, for: 4 }, 'send.started': { add: { receptive: 0.6, activation: 0.3 }, for: 1.6 },
  'task.accepted': { add: { activation: 0.35, focus: 0.3 }, for: 2.5 }, 'stage.advanced': { add: { energy: 0.35, activation: 0.2 }, for: 1.8 },
  'task.finished': { add: { growth: 0.55, output: 0.4, resolve: 0.9 }, for: 5 }, 'task.failed': { add: { uncertainty: 0.4, hush: 0.8 }, for: 4 },
  'speech.interrupted': { add: { receptive: 0.8, hush: 0.6 }, for: 1.2 }, 'speech.started': { add: { output: 0.3 }, for: 1 },
  'typing.started': { add: { receptive: 0.4 }, for: 1.5 }, 'rest.left': { add: { activation: 0.3, energy: 0.25 }, for: 2 },
  'connection.restored': { add: { activation: 0.25 }, for: 2 }, 'activity.changed': { add: { energy: 0.12 }, for: 1.2 },
});
// Seconds to close about two thirds of a gap, rising and falling: attention comes fast and leaves slowly.
const TAU = Object.freeze({ activation: [0.5, 2.6], focus: [0.6, 2.4], breadth: [1, 3], uncertainty: [0.9, 3.5], conflict: [1.2, 4], complexity: [1.2, 4],
  energy: [0.35, 1.8], inward: [1, 3], receptive: [0.18, 1.4], output: [0.4, 1.6], growth: [0.8, 6], coherence: [1.4, 1.4], flexibility: [1.2, 2.4], vitality: [0.8, 7] });

const add = (sum, why, dim, v, from, kind) => {   // saturating: several influences never pass 1
  if (!(v > 0)) return;
  sum[dim] = 1 - (1 - (sum[dim] ?? 0)) * (1 - clamp(v, 0, 1));
  (why[dim] ??= []).push([from, kind]);
};

export class Nerve {
  constructor() {
    this.now = Object.fromEntries(DIMS.map((d) => [d, 0]));
    Object.assign(this.now, { coherence: 0.6, flexibility: 0.4, vitality: 0.5 });
    this.goal = { ...this.now };
    this.accent = Object.fromEntries(ACCENTS.map((a) => [a, a === 'purple' ? 1 : 0]));
    this.accentGoal = { ...this.accent };
    this.marks = [];      // events still fading: { add, left, for }
    this.why = {};
    this.level = 0;
    this.apart = 0;       // work going on beside the lead: one drop of the body keeps its own course
    this.apartGoal = 0;
    this.dim = false;
  }

  // One reading: intent (interpreter.mjs: `activity`, `others`, `condition`, `intensity`), the raw list of running
  // activities and the server's evidence. `without`: influences left out, for the ablation runs.
  feel(intent, { activities = null, evidence = null, typing = false, without = [] } = {}) {
    const sum = {}, why = {}, tones = {}, off = new Set(without);
    const known = !!intent && !intent.unknown && intent.concept !== 'disconnected';
    this.dim = !known;
    if (known) {
      const lead = { activity: intent.activity, priority: intent.priority, confidence: 1 };
      const list = off.has('others') ? [lead] : [lead, ...(activities ?? intent.others ?? []).filter((a) => a && a.activity !== lead.activity)].slice(0, 8);
      if (!off.has('activities')) for (const a of list) {
        const w = (WEIGHT[a.priority] ?? 0) * clamp(finite(a.confidence, 1), 0.3, 1);
        for (const [dim, v] of Object.entries(KIND[a.activity] ?? {})) add(sum, why, dim, v * w, a.activity, 'inferred');
        tones[TONE[a.activity] ?? 'purple'] = (tones[TONE[a.activity] ?? 'purple'] ?? 0) + w;
      }
      if (!off.has('intensity')) { const i = clamp(finite(intent.intensity), 0, 1); add(sum, why, 'activation', 0.6 * i, 'work rate', 'measured'); add(sum, why, 'energy', 0.75 * i, 'work rate', 'measured'); }
      if (evidence && !off.has('evidence')) {
        add(sum, why, 'breadth', 0.9 * clamp(finite(evidence.breadth), 0, 1), 'sources read', 'measured');
        add(sum, why, 'conflict', clamp(finite(evidence.conflict), 0, 1), 'claims that disagree', 'measured');
        if (Number.isFinite(evidence.support)) add(sum, why, 'uncertainty', 0.8 * (1 - clamp(evidence.support, 0, 1)), 'support for the claims', 'measured');
      }
      const cond = intent.condition ?? [];
      if (cond.includes('awaiting_permission')) { add(sum, why, 'receptive', 0.35, 'an open question', 'measured'); tones.pink = (tones.pink ?? 0) + 0.5; }
      if (cond.includes('recovering') || cond.includes('network_degraded')) add(sum, why, 'uncertainty', 0.3, 'a service that fails', 'measured');
      if (typing && !off.has('typing')) add(sum, why, 'receptive', 0.7, 'you are typing', 'measured');
    }
    this.apartGoal = known && !off.has('others') && !off.has('activities') && (intent.subtle || (intent.priority !== 'background' && (intent.others ?? []).some((a) => a?.priority === 'background'))) ? 1 : 0;
    const g = this.goal, v = (k) => sum[k] ?? 0;
    for (const d of DIMS) g[d] = v(d);
    g.coherence = clamp(0.62 + 0.34 * v('focus') - 0.5 * v('uncertainty') - 0.4 * v('conflict'), 0.05, 1);
    g.flexibility = clamp(0.3 + 0.5 * v('breadth') + 0.3 * v('energy') + 0.25 * v('uncertainty') - 0.3 * v('focus'), 0.1, 1);
    g.vitality = !known ? 0.12 : intent.activity === 'resting' ? 0.06 + 0.5 * v('receptive') : clamp(0.55 + 0.45 * v('activation') + 0.2 * v('receptive'), 0, 1);
    const all = Object.values(tones).reduce((a, b) => a + b, 0);
    for (const a of ACCENTS) this.accentGoal[a] = all ? (tones[a] ?? 0) / all : a === 'purple' ? 1 : 0;
    this.why = why;
  }

  // Real events, each adding for a while and fading; at most 8 are kept, the oldest goes first.
  events(list, { without = [] } = {}) {
    if (without.includes('events')) return;
    for (const e of list ?? []) {
      const m = Object.hasOwn(EVENT, e?.type) ? EVENT[e.type] : null;
      if (!m) continue;
      this.marks.push({ type: e.type, add: m.add, left: 1, for: m.for });
      if (this.marks.length > 8) this.marks.shift();
    }
  }

  gesture({ intent, motion, pace }) {
    if (!Object.hasOwn(GESTURES, intent) || !Number.isFinite(motion) || !Number.isFinite(pace)) return;
    this.beat = { intent, motion: clamp(motion, 0, 1), elapsed: 0, duration: (intent === 'celebrate' ? 1.15 : .88) / clamp(pace, .75, 1.25) };
  }

  // Advance by dt seconds. Extra keys: resolve (a task ended: the matter gathers), hush (all motion held back).
  step(dt, level = null) {
    const extra = {};
    const beat = this.beat;
    if (beat) {
      beat.elapsed += dt;
      const phase = beat.elapsed / beat.duration;
      if (phase >= 1 || this.dim) this.beat = null;
      else {
        const weight = beat.motion * Math.sin(Math.PI * phase);
        for (const [key, amount] of Object.entries(GESTURES[beat.intent])) extra[key] = amount * weight;
      }
    }
    for (const m of this.marks) { m.left *= Math.exp((-1.1 * dt) / m.for); for (const [k, v] of Object.entries(m.add)) extra[k] = 1 - (1 - (extra[k] ?? 0)) * (1 - v * m.left); }
    this.marks = this.marks.filter((m) => m.left > 0.02);
    for (const d of DIMS) {
      const want = clamp(1 - (1 - this.goal[d]) * (1 - (this.dim ? 0 : extra[d] ?? 0)), 0, 1), [up, down] = TAU[d];
      this.now[d] += (want - this.now[d]) * ease(dt, 1 / (want > this.now[d] ? up : down));
    }
    this.resolve = this.dim ? 0 : extra.resolve ?? 0; this.hush = extra.hush ?? 0;
    for (const a of ACCENTS) this.accent[a] += (this.accentGoal[a] - this.accent[a]) * ease(dt, 0.8);
    this.apart += (this.apartGoal - this.apart) * ease(dt, 0.9);
    const l = Number.isFinite(level) ? clamp(level, 0, 1) : 0;
    this.level += (l - this.level) * ease(dt, l > this.level ? 22 : 16);
    return this.now;
  }
}
