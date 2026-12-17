// How much the figure moves, in every state, transition, made thing and whole-body figure, with Full motion and with
// Reduce Motion (ADR-154). The production pipeline without the SVG: the real server
// states (tests/presence/fixtures/sequences.json) through interpret -> plan -> the motion engine and the living body
// (nerve, organism, pose, stage, imagine, objects), the director and the gestures, stepped at 60 frames a second on a
// virtual clock, exactly as presence.mjs commit/behave and renderer.mjs Player.tick do; what the renderer would draw
// (engine.skin, the sign slots, the halo) is measured every frame.
//   node scripts/ui/motion_measure.mjs [--web DIR] [--out FILE] [--only a,b] [--check]
// --web: the presence web folder to measure (default: this tree's), so a copy of an earlier version gives the "before".
// Prints per limit whether Reduce keeps it and the worst scene of each mode; --out writes every number. --check: exits 1
// when Reduce does not keep a limit (tests/presence/test_motion_budget.py).
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const arg = (n, d) => { const i = process.argv.indexOf(n); return i < 0 ? d : process.argv[i + 1]; };
const WEB = path.resolve(arg('--web', 'src/neuroscifi/presence/web')), ONLY = arg('--only', '')?.split(',').filter(Boolean) ?? [];
const at = (f) => import(pathToFileURL(path.join(WEB, f)).href);
const M = { ...(await at('interpreter.mjs')), ...(await at('planner.mjs')), ...(await at('motion.mjs')), ...(await at('events.mjs')), ...(await at('director.mjs')), ...(await at('behavior.mjs')), ...(await at('living.mjs')) };
const SEQ = JSON.parse(fs.readFileSync(new URL('../../tests/presence/fixtures/sequences.json', import.meta.url), 'utf8'));

// The limits Reduce Motion keeps (ADR-154). Units: the figure's own, 100 across its box
// (on a 280 px figure one unit is 2.5 px). Measured over 1/30 s.
export const LIMITS = Object.freeze({
  speed: 14,        // the fastest any drawn part moves (outline to outline), units/s
  travel: 5,        // the middle of the body's matter as drawn, units/s
  range: 12,        // how far that middle goes from where it stands in one scene, units
  turn: 30,         // the fastest anything turns, degrees/s
  grow: 0.15,       // the fastest the body or a thing changes size, share of its size per second (15 %/s)
  fade: 1.6,        // the fastest anything comes or goes, opacity per second (a whole fade takes at least 0.6 s)
  halo: 0.5,        // the light behind it, opacity per second
  alive: 0.15,      // and it always moves: the median speed of its outline over every scene, at least, units/s
  apart: 0.6,       // and the states stay apart: the silhouettes of any two states differ at least 0.6 times as much as with Full motion
});
// The states the person must tell apart: the scene that shows each, and its part where the state is reached (its last frame)
const STATES = ['idle', 'listening', 'hold:working', 'hold:asking', 'hold:done', 'hold:error'];

// ---- the drawing of one frame -------------------------------------------------------------------------------------
const nums = (d) => (String(d ?? '').match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number);
const pairs = (d) => { const n = nums(d), out = []; for (let i = 0; i + 1 < n.length; i += 2) out.push([n[i], n[i + 1]]); return out; };
// a path's line as points (M, L, Q and the small round a of stage.mjs, as expressive_measure.mjs reads it)
const line = (d) => { const out = []; let m, x = 0, y = 0; const re = /([MLQaZ])([^MLQaZ]*)/g; while ((m = re.exec(String(d ?? '')))) { const n = (m[2].match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number); if (m[1] === 'M' || m[1] === 'L') { for (let i = 0; i + 1 < n.length; i += 2) { [x, y] = [n[i], n[i + 1]]; out.push([x, y]); } } else if (m[1] === 'Q') { for (let i = 0; i + 3 < n.length; i += 4) { const [a, b, c, e] = n.slice(i, i + 4); for (let k = 1; k <= 4; k++) { const t = k / 4, u = 1 - t; out.push([u * u * x + 2 * u * t * a + t * t * c, u * u * y + 2 * u * t * b + t * t * e]); } x = n[i + 2]; y = n[i + 3]; } } } return out; };
const thin = (pts, most) => (pts.length <= most ? pts : Array.from({ length: most }, (_, i) => pts[Math.floor((i * pts.length) / most)]));
// One frame as the renderer would draw it: lines (each a list of points, with how strongly it is drawn), and the
// strength of each part that comes and goes (the things by their id, the sign slots by name, the sparks, the inner line)
function drawn(engine, stage) {
  const skin = engine.skin, lines = [], alpha = {}, slots = {}, put = (pts, a, kind) => { if (pts.length > 1) { pts.alpha = a; pts.kind = kind; lines.push(pts); } };
  if (skin) {
    for (const l of skin.loops ?? []) put([...l.pts, l.pts[0]], 1, 'body');
    for (const e of ['eyeL', 'eyeR']) put(pairs(skin[e]), 1, 'eyes');
    skin.sparks.forEach((s) => put(line(s), skin.sparkShow ?? 0, 'sparks'));
    for (const t of skin.things ?? []) put(line(t.d), t.alpha, 'things');
    alpha.sparks = skin.sparkShow ?? 0; alpha.inner = skin.innerShow ?? 0;
    for (const q of stage?.things ?? []) { alpha[`thing ${q.id}`] = q.alpha; q.parts.forEach((p, i) => { alpha[`part ${q.id} ${i}`] = q.alpha * p.seen; }); }
  }
  for (const [name, s] of engine.slots) {
    if (skin && !skin.signs.includes(name)) continue;
    if (!s.pos || s.opacity <= 0.02) continue;
    const v = engine.view(s), pts = []; for (let i = 0; i < v.length; i += 2) pts.push([v[i], v[i + 1]]);
    alpha[`slot ${name}`] = s.opacity; slots[name] = pts; put(s.closed ? [...pts, pts[0]] : pts, s.opacity, 'signs');
  }
  let A = 0, cx = 0, cy = 0;
  for (const l of skin?.loops ?? []) { if (l.area > 0 === (skin.loops[0].area > 0)) { const [x, y, a] = centreOf(l.pts); A += a; cx += x * a; cy += y * a; } }
  const g = engine.glow();
  // what is measured for speed: the points of what is clearly seen, against every line that is seen at all (a part
  // that fades in or out is not a part that moves: its fade is measured as a fade)
  const by = {}; for (const l of lines) (by[l.kind] ??= []).push(l);
  return { parts: Object.fromEntries(Object.entries(by).map(([k, ls]) => [k, { lines: ls.filter((l) => l.alpha > 0.05), probe: ls.filter((l) => l.alpha > 0.3).flatMap((l) => thin(l, 48)) }])), alpha, slots, body: A ? { x: cx / A, y: cy / A, size: Math.sqrt(A) } : null, halo: { o: 0.35 + 0.65 * g, k: (46 + 10 * g) / 56 } };
}
function centreOf(pts) {
  let a = 0, x = 0, y = 0;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) { const c = pts[j][0] * pts[i][1] - pts[i][0] * pts[j][1]; a += c; x += (pts[j][0] + pts[i][0]) * c; y += (pts[j][1] + pts[i][1]) * c; }
  return a ? [x / (3 * a), y / (3 * a), Math.abs(a / 2)] : [0, 0, 0];
}
// How far the drawing moved from one frame to the next, part by part (the body, the eyes, the strokes, the things, the
// signs): the furthest any clearly seen point of one frame is from the lines of the other, both ways. A line sliding along
// itself does not count, nothing is seen to move. For the body's outline the 95th of every 100 points: a fold of matter
// narrower than the line it is drawn with, opening or closing, is not a movement of the body.
function apart(a, b) {
  const dists = (probe, lines) => probe.map(([x, y]) => {
    let best = Infinity;
    for (const l of lines) for (let i = 1; i < l.length; i++) {
      const [x0, y0] = l[i - 1], vx = l[i][0] - x0, vy = l[i][1] - y0, L = vx * vx + vy * vy, t = L ? Math.max(0, Math.min(1, ((x - x0) * vx + (y - y0) * vy) / L)) : 0, d = (x - x0 - t * vx) ** 2 + (y - y0 - t * vy) ** 2;
      if (d < best) best = d;
    }
    return Math.sqrt(best);
  });
  let worst = 0;
  for (const k of Object.keys(b.parts)) {
    const p = a.parts[k], n = b.parts[k]; if (!p?.lines.length || !n.lines.length) continue;
    const d = [...dists(n.probe, p.lines), ...dists(p.probe, n.lines)];
    worst = Math.max(worst, k === 'body' ? q(d, 0.95) : q(d, 1));
  }
  return worst;
}
const turnOf = (p, q) => {      // the turn of the rigid motion that best carries a slot's points onto the next frame's (Procrustes), radians
  if (!p || !q || p.length !== q.length || p.length < 3) return 0;
  const mid = (l) => l.reduce((m, [x, y]) => [m[0] + x / l.length, m[1] + y / l.length], [0, 0]), [ax, ay] = mid(p), [bx, by] = mid(q);
  let c = 0, s = 0; p.forEach(([x, y], i) => { const u = x - ax, v = y - ay, X = q[i][0] - bx, Y = q[i][1] - by; c += u * X + v * Y; s += u * Y - v * X; });
  return Math.abs(Math.atan2(s, c));
};


// Everything seen, as one black picture on a grid (the body filled, every line stamped), and how different two are
const G = 56;
function silhouette(f) {
  const g = new Uint8Array(G * G), at = (x, y) => { const i = Math.round((x + 6) / 2), j = Math.round((y + 6) / 2); if (i >= 0 && j >= 0 && i < G && j < G) g[j * G + i] = 1; };
  const loops = (f.parts.body?.lines ?? []), e = loops.flatMap((p) => p.slice(1).map((q, i) => [p[i], q]));
  for (let j = 0; j < G; j++) { const y = j * 2 - 6 + 0.01, xs = []; for (const [a, b] of e) if ((a[1] > y) !== (b[1] > y)) xs.push(a[0] + ((y - a[1]) * (b[0] - a[0])) / (b[1] - a[1])); xs.sort((a, b) => a - b); for (let k = 0; k + 1 < xs.length; k += 2) for (let x = xs[k]; x <= xs[k + 1]; x += 1) at(x, y); }
  for (const [k, part] of Object.entries(f.parts)) if (k !== 'body') for (const l of part.lines) if (l.alpha > 0.3) for (let i = 1; i < l.length; i++) for (let t = 0; t <= 4; t++) at(l[i - 1][0] + ((l[i][0] - l[i - 1][0]) * t) / 4, l[i - 1][1] + ((l[i][1] - l[i - 1][1]) * t) / 4);
  return g;
}
const unlike = (a, b) => { let i = 0, u = 0; for (let k = 0; k < a.length; k++) { i += a[k] & b[k]; u += a[k] | b[k]; } return 1 - i / (u || 1); };

// ---- one page: presence.mjs commit and behave, renderer.mjs Player.tick ---------------------------------------------
class Page {
  constructor(mode, story) {
    this.now = 1_900_000_000_000; this.timers = new Map(); this.id = 0; this.mode = mode;
    this.engine = new M.MotionEngine();
    if ('motion' in this.engine || typeof this.engine.setMotion === 'function') this.engine.setMotion?.(mode);
    const meaning = async (q) => (q.idea && DRAWN[q.idea.toLowerCase()] ? { status: 'ok', line: DRAWN[q.idea.toLowerCase()] } : null);
    this.living = new M.Living(this.engine, { name: 'neuro', meaning, calm: () => mode === 'reduce', now: () => this.now });
    this.performer = new M.Performer(this.engine, { set: (fn, ms) => { this.timers.set(++this.id, { fn, at: this.now + ms }); return this.id; }, clear: (k) => this.timers.delete(k) });
    this.local = { voice: null, typingAt: 0, interactedAt: 0, connection: 'ok' };
    this.ask = { typingSince: 0, stoppedAt: 0, stopWhy: null, log: [], seq: 0 };
    this.server = null; this.reading = null; this.memory = []; this.direction = M.initialDirection(); this.seq = 0; this.sig = null; this.first = true;
    this.frames = []; this.story = story;
  }
  commit() {
    const intent = M.interpret(this.server, this.local, this.now);
    this.engine.activity = intent.intensity ?? 0;
    this.engine.level = intent.audio && this.local.voice ? this.local.voice.level : null;
    const sig = M.planKey(intent, 'hero');
    if (sig !== this.sig) {
      this.sig = sig; this.scene = M.plan(intent, { size: 'hero' });
      this.engine.setScene(this.scene, { t: this.now / 1000, instant: this.first }); this.first = false;
      this.engine.eyeLimit = M.eyeLimiter(this.scene);
    }
    const step = intent.step ? `${intent.taskId ?? ''}#${intent.step.index}/${intent.step.of}` : null;
    if (step && this.lastStep && step !== this.lastStep && step.split('#')[0] === this.lastStep.split('#')[0]) this.engine.pulse();
    this.lastStep = step;
    this.engine.dim = intent.concept === 'disconnected' || !!intent.unknown;
    const reading = M.readingOf({ seq: ++this.seq, epoch: 1, connection: 'ok', intent, server: this.server, ask: this.ask, voice: this.local.voice, now: this.now });
    const { events, memory } = M.eventsBetween(this.reading, reading, this.memory); this.reading = reading; this.memory = memory;
    const { state, behaviour } = M.direct(this.direction, { reading, events, dim: this.engine.dim, now: this.now }); this.direction = state;
    this.living.feel(intent, { evidence: this.server?.evidence ?? null, typing: reading.typing.active, scene: this.scene, activities: this.server?.activities ?? null });
    this.living.events(events);
    if (behaviour.gesture) this.performer.play(behaviour.gesture.name);
    this.concept = this.scene.concept;
  }
  async run(seconds, scene) {
    for (let i = 0; i < Math.round(seconds * 60); i++) {
      this.now += 1000 / 60;
      for (const [k, x] of [...this.timers].sort((a, b) => a[1].at - b[1].at)) if (x.at <= this.now) { this.timers.delete(k); x.fn(); }
      this.engine.step(1 / 60, this.now / 1000);
      if (this.living.on) this.living.frame(1 / 60); else this.engine.skin = null;
      if (i % 2 === 0) this.frames.push({ scene, concept: this.concept, t: this.now, ...drawn(this.engine, this.living.stage), things: (this.living.stage?.things ?? []).map((q) => ({ id: q.id, x: q.x, y: q.y, k: q.k, a: q.a })) });
      if (i % 6 === 0) await new Promise((r) => setImmediate(r));
    }
  }
}

// ---- what is played ---------------------------------------------------------------------------------------------------
const DRAWN = { house: 'wall big box, roof big cone on, door tiny box in', key: 'head small hoop, shaft wide rod beside, tooth tiny rod under', tree: 'crown big ball, trunk tall rod under', kite: 'sail big leaf, tail small wave under',
  ship: 'hull wide cup, mast tall rod on, sail big cone on', anchor: 'shaft tall rod, ring small hoop on, arm wide cup under', candle: 'wax tall box, flame small drop on', storm: 'cloud wide dome, rain small bolt under' };
const SAY = { in: (a, b) => `The ${a} sits inside the ${b}. The ${b} shelters the ${a}.`, needs: (a, b) => `The ${a} needs the ${b}. Without the ${b} the ${a} falls.`, against: (a, b) => `The ${a} fights the ${b}. The ${b} harms the ${a}.`,
  then: (a, b) => `The ${a} becomes the ${b}. First there is the ${a}, then it turns into the ${b}.`, over: (a, b) => `The ${a} rules the ${b}. The ${a} decides for the ${b}.`, like: (a, b) => `The ${a} is like the ${b}. They are the same kind of thing.`,
  with: (a, b) => `The ${a} and the ${b} belong together. They help each other.`, apart: (a, b) => `The ${a} has nothing to do with the ${b}. They never meet.` };
const states = (name) => SEQ[name].map((s) => s.state);
const act = (activity, id, label, extra = {}) => ({ activity, category: 'technical', concept: null, confidence: 1, detail: null, label, origin: 'owner', priority: 'foreground', progress: null, rank: 3, secondary: [], since: 1899999990, step: null, subsystem: 'web_cortex', task_id: id, ...extra });
const withActs = (base, acts) => ({ ...base, activities: acts, primary: acts[0] ?? null });
const IDLE = states('rest')[0];
const SCENES = {
  // the states the person must tell apart
  idle: async (p) => { p.server = IDLE; p.commit(); await p.run(8, 'idle'); },
  resting: async (p) => { p.server = states('rest')[1]; p.commit(); await p.run(8, 'resting'); },
  listening: async (p) => { p.server = IDLE; p.local.voice = { mode: 'voice', mic_capturing: true, at: p.now, level: 0.35 }; p.commit(); for (let i = 0; i < 16; i++) { p.local.voice.level = 0.2 + 0.5 * Math.abs(Math.sin(i * 1.3)); p.local.voice.at = p.now; await p.run(0.5, 'listening'); } },
  working: async (p) => { for (const s of states('run_to_finish').slice(0, 11)) { p.server = s; p.commit(); await p.run(1.6, `working:${p.concept}`); } },
  asking: async (p) => { for (const s of states('question_arrives')) { p.server = s; p.commit(); await p.run(3, `asking:${p.concept}`); } },
  done: async (p) => { const s = states('finish_then_fail'); p.server = s[0]; p.commit(); await p.run(2, 'working'); p.server = s[1]; p.commit(); await p.run(4, `done:${p.concept}`); },
  error: async (p) => { for (const s of states('run_fails')) { p.server = s; p.commit(); await p.run(2.5, `error:${p.concept}`); } },
  // each state held from rest, long enough to be reached at either pace (the pictures of the states are taken from these)
  'hold:working': async (p) => { p.server = IDLE; p.commit(); await p.run(1, 'hold:working:from'); p.server = states('run_to_finish')[1]; p.commit(); await p.run(8, 'hold:working'); },
  'hold:asking': async (p) => { p.server = IDLE; p.commit(); await p.run(1, 'hold:asking:from'); p.server = states('question_arrives')[1]; p.commit(); await p.run(8, 'hold:asking'); },
  'hold:done': async (p) => { p.server = states('finish_then_fail')[0]; p.commit(); await p.run(4, 'hold:done:from'); p.server = states('finish_then_fail')[1]; p.commit(); await p.run(6, 'hold:done'); },
  'hold:error': async (p) => { p.server = states('run_fails')[1]; p.commit(); await p.run(4, 'hold:error:from'); p.server = states('run_fails')[2]; p.commit(); await p.run(8, 'hold:error'); },
  // every change from one state to another, at once
  changes: async (p) => {
    const order = [IDLE, states('run_to_finish')[1], states('question_arrives')[1], states('run_fails')[2], states('run_to_finish').at(-1), IDLE];
    for (const s of order) { p.server = s; p.commit(); await p.run(2.5, `change:${p.concept}`); }
  },
  // the things it makes and holds, and the whole-body figures, in talk
  ...Object.fromEntries(Object.keys(SAY).map((k) => [`talk:${k}`, async (p) => {
    p.server = IDLE; p.commit(); const [a, b] = k === 'in' || k === 'over' ? ['key', 'house'] : k === 'against' ? ['candle', 'storm'] : ['ship', 'anchor'];
    p.living.hear({ type: 'said', turn: 1, text: `What about the ${a} and the ${b}?`, final: true }); await p.run(2, `talk:${k}`);
    p.living.hear({ type: 'reply', turn: 1, text: SAY[k](a, b), from: 0 }); await p.run(9, `talk:${k}`);
  }])),
  'talk:abstract': async (p) => { p.server = IDLE; p.commit(); p.living.hear({ type: 'said', turn: 1, text: 'What is trust?', final: true }); await p.run(2, 'talk:abstract'); p.living.hear({ type: 'reply', turn: 1, text: 'Trust grows slowly. Trust branches out from one kept promise to many.', from: 0 }); await p.run(9, 'talk:abstract'); },
  // its work, as things it does something with
  ...Object.fromEntries(['planning', 'searching', 'reading', 'verifying', 'analyzing', 'executing', 'consolidating'].map((w) => [`work:${w}`, async (p) => {
    const q = 'What about the tree and the kite?';
    p.server = withActs(IDLE, [act('interpreting', 't1', q)]); p.commit(); p.living.hear({ type: 'said', turn: 1, text: q, final: true }); await p.run(2, `work:${w}`);
    p.server = withActs(IDLE, [act(w, 't1', q, w === 'planning' ? { step: { index: 2, of: 4 } } : {})]); p.commit(); await p.run(8, `work:${w}`);
  }])),
  // what the person does: the pointer, scrolling, typing, the voice, and every gesture
  interact: async (p) => {
    p.server = IDLE; p.commit(); await p.run(1, 'interact');
    for (let i = 0; i < 6; i++) { p.engine.look(Math.cos(i * 2.1), Math.sin(i * 1.7)); await p.run(0.4, 'interact:pointer'); }
    for (let i = 0; i < 8; i++) { p.engine.kick(i % 2 ? 140 : -140); await p.run(0.25, 'interact:scroll'); }
    for (let i = 0; i < 12; i++) { p.engine.tap(0.5); await p.run(0.12, 'interact:typing'); }
    p.engine.pulse(); await p.run(1.5, 'interact:stage');
    for (const g of Object.keys(M.GESTURES)) { p.performer.play(g); await p.run(2.2, `gesture:${g}`); }
  },
};

// ---- the numbers ------------------------------------------------------------------------------------------------------
const q = (list, f) => { if (!list.length) return 0; const s = [...list].sort((a, b) => a - b); return s[Math.min(s.length - 1, Math.floor(f * s.length))]; };
const r2 = (v) => +v.toFixed(2);
function measure(frames) {
  const speed = [], travel = [], grow = [], turn = [], fade = [], halo = [], tsp = [], tgrow = [], tturn = [];
  const homes = new Map();
  for (let i = 1; i < frames.length; i++) {
    const a = frames[i - 1], b = frames[i], dt = (b.t - a.t) / 1000; if (a.scene !== b.scene) continue;
    speed.push(apart(a, b) / dt);
    if (a.body && b.body) { travel.push(Math.hypot(b.body.x - a.body.x, b.body.y - a.body.y) / dt); grow.push(Math.abs(Math.log(b.body.size / a.body.size)) / dt); }
    for (const k of new Set([...Object.keys(a.alpha), ...Object.keys(b.alpha)])) fade.push(Math.abs((b.alpha[k] ?? 0) - (a.alpha[k] ?? 0)) / dt);
    halo.push(Math.abs(b.halo.o - a.halo.o) / dt, Math.abs(Math.log(b.halo.k / a.halo.k)) / dt);
    for (const n of Object.keys(b.slots)) turn.push((turnOf(a.slots[n], b.slots[n]) * 180) / Math.PI / dt);
    for (const t of b.things) { const o = a.things.find((x) => x.id === t.id); if (!o) continue; tsp.push(Math.hypot(t.x - o.x, t.y - o.y) / dt); tgrow.push(Math.abs(Math.log(t.k / o.k)) / dt); tturn.push((Math.abs(t.a - o.a) * 180) / Math.PI / dt); }
    if (b.body) { const h = homes.get(b.scene) ?? []; h.push([b.body.x, b.body.y]); homes.set(b.scene, h); }
  }
  let range = 0;
  for (const pts of homes.values()) { const mx = pts.reduce((s, p) => s + p[0], 0) / pts.length, my = pts.reduce((s, p) => s + p[1], 0) / pts.length; for (const [x, y] of pts) range = Math.max(range, Math.hypot(x - mx, y - my)); }
  const both = (l) => ({ p95: r2(q(l, 0.95)), max: r2(q(l, 1)) });
  return { frames: frames.length, speed: both(speed), alive: r2(q(speed, 0.5)), travel: both(travel), range: r2(range), grow: both(grow.concat(tgrow)), body_grow: both(grow), turn: both(turn.concat(tturn)),
    fade: both(fade), halo: both(halo), things: { speed: both(tsp), grow: both(tgrow), turn: both(tturn) } };
}
// p95 is held to the limit; a single frame above it (the largest) is reported beside it
const KEEPS = { speed: (m) => m.speed.p95, travel: (m) => m.travel.p95, range: (m) => m.range, turn: (m) => m.turn.p95, grow: (m) => m.grow.p95, fade: (m) => m.fade.p95, halo: (m) => m.halo.p95, alive: (m) => m.alive };

const shapes = {};
const out = { web: path.relative(process.cwd(), WEB) || '.', limits: LIMITS, scenes: {}, reduce_keeps: {}, worst: {} };
for (const [name, play] of Object.entries(SCENES)) {
  if (ONLY.length && !ONLY.some((o) => name.startsWith(o))) continue;
  const row = {};
  for (const mode of ['full', 'reduce']) { const p = new Page(mode, name); await play(p); row[mode] = measure(p.frames); row[mode].faults = p.living.on ? (p.living.fault ?? null) : `off: ${p.living.fault}`; if (STATES.includes(name)) (shapes[mode] ??= {})[name] = silhouette(p.frames.at(-1)); }
  out.scenes[name] = row;
}
// how far apart the states are: every pair, the least and the median
const pairsOf = (m) => STATES.flatMap((a, i) => STATES.slice(i + 1).filter(() => shapes[m]?.[a]).map((b) => [`${a}/${b}`, unlike(shapes[m][a], shapes[m][b])]));
if (shapes.full && Object.keys(shapes.full).length === STATES.length) {
  const f = Object.fromEntries(pairsOf('full')), r = Object.fromEntries(pairsOf('reduce')), worst = Object.keys(f).map((k) => [k, r[k] / f[k]]).sort((a, b) => a[1] - b[1])[0];
  out.states_least = { full: r2(Math.min(...Object.values(f))), reduce: r2(Math.min(...Object.values(r))) };
  out.states = { full: Object.fromEntries(Object.entries(f).map(([k, v]) => [k, r2(v)])), reduce: Object.fromEntries(Object.entries(r).map(([k, v]) => [k, r2(v)])), least_share: [worst[0], r2(worst[1])] };
  out.reduce_keeps.apart = { limit: LIMITS.apart, kept: worst[1] >= LIMITS.apart, beyond: worst[1] >= LIMITS.apart ? [] : [`${worst[0]} ${r2(worst[1])}`] };
}
for (const [k, f] of Object.entries(KEEPS)) {
  const vals = Object.entries(out.scenes).map(([n, r]) => [n, f(r.reduce), f(r.full)]);
  const bad = k === 'alive' ? vals.filter(([, v]) => v < LIMITS[k]) : vals.filter(([, v]) => v > LIMITS[k]);
  out.reduce_keeps[k] = { limit: LIMITS[k], kept: bad.length === 0, beyond: bad.map(([n, v]) => `${n} ${v}`) };
  const w = k === 'alive' ? (a, b) => a[1] - b[1] : (a, b) => b[1] - a[1];
  out.worst[k] = { reduce: [...vals].sort(w)[0]?.slice(0, 2), full: [...vals].map(([n, , v]) => [n, v]).sort(w)[0] };
}
const s = JSON.stringify(out, null, 1);
if (arg('--out')) fs.writeFileSync(arg('--out'), `${s}\n`);
console.log(JSON.stringify({ reduce_keeps: out.reduce_keeps, worst: out.worst, states: out.states }, null, 1));
if (process.argv.includes('--check') && Object.values(out.reduce_keeps).some((k) => !k.kept)) process.exitCode = 1;
