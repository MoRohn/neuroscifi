// The living body (MORPHOGENESIS.md): geometry, nerve, grammar and body, without a browser. Run by
// tests/presence/test_morph_js.py. `node morph_check.mjs --json` also prints the ablation table.
import assert from 'node:assert/strict';
const W = new URL('../../src/neuroscifi/presence/web/', import.meta.url);
const M = await import(new URL('morphology.mjs', W)), X = await import(new URL('expression.mjs', W)), O = await import(new URL('organism.mjs', W));
const { Nerve, DIMS } = await import(new URL('nerve.mjs', W)), { Living, signsOf, KEEP_KEY, KEEP_MS } = await import(new URL('living.mjs', W));
const { MotionEngine } = await import(new URL('motion.mjs', W)), { plan } = await import(new URL('planner.mjs', W)), { ACTIVITIES } = await import(new URL('contracts.mjs', W));
const STEP = O.STEP, results = {};
const test = (name, fn) => { try { fn(); } catch (e) { e.message = `${name}: ${e.message}`; throw e; } };
const testing = async (name, fn) => { try { await fn(); } catch (e) { e.message = `${name}: ${e.message}`; throw e; } };
const intent = (activity, o = {}) => ({ activity, concept: activity, priority: 'foreground', intensity: 0.5, condition: [], others: [], taskId: 't1', label: 'How are the parts connected?', ...o });
const near = (a, b, tol, what) => assert.ok(Math.abs(a - b) <= tol, `${what}: ${a} is not ${b} +- ${tol}`);

// ---- geometry -------------------------------------------------------------------------------------------------------
test('one cell is a disc of its radius', () => {
  const l = new M.Contour().loops(Float64Array.from([50, 50, 13]), 1, { step: 2 });
  assert.equal(l.length, 1); near(Math.abs(l[0].area), Math.PI * 169, 12, 'area');
});
test('two cells merge when near, part when far, and a ring has a hole', () => {
  const C = new M.Contour(), two = (d) => C.loops(Float64Array.from([50 - d / 2, 50, 10, 50 + d / 2, 50, 10]), 2, { step: 2 }).length;
  assert.equal(two(18), 1); assert.equal(two(40), 2);
  const ring = []; for (let i = 0; i < 12; i++) ring.push(50 + 26 * Math.cos(i * Math.PI / 6), 50 + 26 * Math.sin(i * Math.PI / 6), 7);
  const l = C.loops(Float64Array.from(ring), 12, { step: 2 });
  assert.equal(l.length, 2); assert.ok(l[0].area * l[1].area < 0, 'the hole runs the other way');
});
test('the flow has no sources', () => {
  const a = [0, 0], b = [0, 0], h = 0.05; let worst = 0;
  for (let i = 0; i < 200; i++) { const x = i * 1.7 % 90, y = i * 3.1 % 90; M.curl(x + h, y, 1, 24, 5, a); M.curl(x - h, y, 1, 24, 5, b); let d = (a[0] - b[0]) / (2 * h); M.curl(x, y + h, 1, 24, 5, a); M.curl(x, y - h, 1, 24, 5, b); d += (a[1] - b[1]) / (2 * h); worst = Math.max(worst, Math.abs(d)); }
  assert.ok(worst < 0.02, `divergence ${worst}`);
});

// ---- the grammar ----------------------------------------------------------------------------------------------------
const reading = X.readWording('How are the parts of the immune system connected?');
test('compose always makes a valid expression', () => {
  for (let i = 0; i < 400; i++) assert.deepEqual(X.expressionErrors(X.compose(X.readWording(`question ${i} about ${i * 7}`), { seed: i, moment: i % 2 ? 'found' : 'asked', dims: { conflict: (i % 5) / 5, energy: (i % 3) / 3 } })), []);
  assert.deepEqual(X.expressionErrors(X.compose(X.readWording(''), { seed: 1 })), []);
});
test('anything outside the grammar is refused', () => {
  const good = () => X.compose(reading, { seed: 1 });
  for (const bad of [null, 1, [], 'x', {}, { ...good(), extra: 1 }, { ...good(), intention: '<b>' }, { ...good(), intention: 'x'.repeat(91) }, { ...good(), abstraction: NaN }, { ...good(), schema: 'x' },
    { ...good(), operators: [] }, { ...good(), operators: Array(5).fill(good().operators[0]) }, { ...good(), operators: [{ ...good().operators[0], op: 'draw' }] },
    { ...good(), operators: [{ ...good().operators[0], weight: 9 }] }, { ...good(), operators: [{ ...good().operators[0], count: 2.5 }] }, { ...good(), tempo: { attack: 0, hold: 5, release: 5 } },
    { ...good(), material: { viscosity: Infinity, tension: 0, elasticity: 0 } }]) assert.ok(X.expressionErrors(bad).length, JSON.stringify(bad)?.slice(0, 80));
  const b = new O.Organism(); assert.equal(b.express({ ...good(), operators: [] }), false); assert.equal(b.expr.length, 0);
});
test('the same question again is expressed in another way, and the recent ones are avoided', () => {
  const seen = []; for (let i = 0; i < 6; i++) seen.push(X.signature(X.compose(reading, { seed: 100 + i, recent: [...seen] })));
  assert.ok(new Set(seen.map((s) => Object.keys(s).sort().join())).size >= 4, 'at least four different combinations of six');
});
test('a small change of words moves the reading a little, another question far', () => {
  const d = (a, b) => Math.hypot(...a.latent.map((v, i) => v - b.latent[i])), one = X.readWording('Is coffee good or bad for the heart?');
  assert.ok(d(one, X.readWording('Is coffee good or bad for your heart?')) < 0.6 * d(one, X.readWording('What is the boiling point of water on a mountain?')));
});
test('it gathers before it moves and ends by itself', () => {
  const e = X.compose(reading, { seed: 2 }); assert.ok(X.envelope(e, e.tempo.attack * 0.1) < 0, 'anticipation');
  assert.ok(X.envelope(e, e.tempo.attack + 1) > 0.95); assert.ok(X.over(e, e.tempo.attack + e.tempo.hold + e.tempo.release));
});

// ---- the body -------------------------------------------------------------------------------------------------------
const run = ({ seconds = 10, of = intent('idle', { priority: 'idle', intensity: 0 }), opts = {}, express = null, dt = 1 / 60, seed = 'neuro', level = null, each = null, body = null, nerve = null } = {}) => {
  const b = body ?? new O.Organism({ seed }), n = nerve ?? new Nerve(); n.feel(of, opts); if (express) assert.ok(b.express(express));
  const out = [], frames = Math.round(seconds / dt); for (let i = 0; i < frames; i++) { b.advance(dt, n, level === null ? null : { level }); if (each) each(b, n, i); out.push(Float64Array.from(b.p)); } return { b, n, out };
};
const apart = (p, q) => { let s = 0; for (let i = 0; i < p.length; i += 2) s += Math.hypot(p[i] - q[i], p[i + 1] - q[i + 1]); return s / (p.length / 2); };
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
const track = (r, s) => mean(r.out.map((p, i) => apart(p, s.out[i])));
test('the same inputs give the same body, and the same body at 30, 60 and 120 frames a second', () => {
  const e = X.compose(reading, { seed: 4 }), go = (dt) => run({ seconds: 12, of: intent('reasoning'), express: e, dt });
  assert.deepEqual(go(1 / 60).b.p, go(1 / 60).b.p);
  const ref = go(1 / 60).b.p; for (const dt of [1 / 30, 1 / 120]) assert.ok(apart(ref, go(dt).b.p) < 1.2, `${dt}: ${apart(ref, go(dt).b.p)}`);
});
test('another name is another individual of the same kind', () => assert.ok(track(run({ seed: 'neuro' }), run({ seed: 'iris' })) > 1.5));
test('never outside the picture, never too fast, eyes whole and inside, no mouth, whatever comes', () => {
  const r = M.rng(77), inside = (loops, x, y) => { let w = 0; for (const { pts } of loops) for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) if ((pts[i][1] > y) !== (pts[j][1] > y) && x < ((pts[j][0] - pts[i][0]) * (y - pts[i][1])) / (pts[j][1] - pts[i][1]) + pts[i][0]) w++; return w % 2 === 1; };
  const b = new O.Organism(), n = new Nerve(); let top = 0, checked = 0, out = 0, small = Infinity, large = 0;
  for (let k = 0; k < 160; k++) {
    n.feel(intent(ACTIVITIES[Math.floor(r() * ACTIVITIES.length)], { intensity: r(), others: r() < 0.4 ? [{ activity: 'searching', priority: 'background' }] : [] }), { evidence: r() < 0.5 ? { breadth: r(), conflict: r(), support: r() } : null });
    b.avoid = r() < 0.2 ? [83, 20, 15] : null;
    if (r() < 0.6) { const e = X.compose(X.readWording(`q${k}`), { seed: k }); if (r() < 0.5) e.operators = e.operators.map((o) => ({ ...o, weight: 1, scale: r(), count: 1 + Math.floor(r() * 6), x: r() * 2 - 1, y: r() * 2 - 1, rate: r() * 2 - 1 })); b.express(e); }
    for (let i = 0; i < 90; i++) {
      b.advance(STEP * (0.5 + 2 * r()), n, { level: r() });
      for (let c = 0; c < O.CELLS; c++) top = Math.max(top, Math.hypot(b.v[2 * c], b.v[2 * c + 1]));
      if (i % 30) continue;
      const d = b.draw(n, null); checked++;
      const eyes = [d.eyeL, d.eyeR].map((s) => s.slice(1).split('L').map((p) => p.split(' ').map(Number)));
      near(Math.max(...eyes[0].map((p) => p[1])) - Math.min(...eyes[0].map((p) => p[1])), Math.max(...eyes[1].map((p) => p[1])) - Math.min(...eyes[1].map((p) => p[1])), 0.02, 'equal eyes');
      if (!eyes.flat().every(([x, y]) => inside(d.loops, x, y))) out++;
      for (const l of d.loops) for (const [x, y] of l.pts) assert.ok(x > -3.8 && x < 103.8 && y > -3.8 && y < 103.8, `outside: ${x} ${y}`);
      for (const l of d.core) for (const [x, y] of l.pts) assert.ok(!(y > d.face[1] && Math.abs(x - d.face[0]) < 12), 'a line under the eyes');
      const a = -d.loops.reduce((s, l) => s + l.area, 0); small = Math.min(small, a); large = Math.max(large, a);
    }
  }
  results.fuzz = { checked, eyesOut: out, top: +top.toFixed(1), area: [Math.round(small), Math.round(large)] };
  assert.ok(top <= O.LIMIT.speed + 1e-9); assert.ok(out / checked < 0.01, `eyes outside in ${out} of ${checked}`); assert.ok(small > 900 && large < 5200, `area ${small}..${large}`);
});
test('stillness: calmer at rest than at work, and never the same twice', () => {
  const speed = (r) => mean(r.out.slice(120).map((p, i, a) => (i ? apart(p, a[i - 1]) * 60 : 0)));
  const idle = run({ seconds: 90 }), work = run({ seconds: 30, of: intent('executing', { intensity: 0.9 }) }), rest = run({ seconds: 30, of: intent('resting', { priority: 'idle', intensity: 0 }) });
  results.speed = { idle: +speed(idle).toFixed(2), working: +speed(work).toFixed(2), resting: +speed({ out: rest.out.slice(600) }).toFixed(2) };
  assert.ok(speed({ out: rest.out.slice(600) }) < speed(idle) && speed(idle) < 0.5 * speed(work), JSON.stringify(results.speed));
  let back = Infinity; for (let i = 600; i < idle.out.length; i += 30) for (let j = i + 600; j < idle.out.length; j += 30) back = Math.min(back, apart(idle.out[i], idle.out[j]));
  assert.ok(back > 0.15, `a moment came back: ${back}`);
});
test('it lies low when it rests', () => { const a = run({ seconds: 25, of: intent('resting', { priority: 'idle', intensity: 0 }) }), d = a.b.draw(a.n, null), ys = d.loops[0].pts.map((p) => p[1]), xs = d.loops[0].pts.map((p) => p[0]); assert.ok(Math.max(...xs) - Math.min(...xs) > 1.4 * (Math.max(...ys) - Math.min(...ys))); });
test('the eyes follow a pointer within a tenth of a second, and stay inside', () => {
  const b = new O.Organism(), n = new Nerve(), e = new MotionEngine(); n.feel(intent('reading')); for (let i = 0; i < 240; i++) b.advance(STEP, n, e);
  const eye = () => { const d = b.draw(n, e).eyeL.match(/-?[\d.]+/g).map(Number); return d.filter((_, i) => i % 2 === 0).reduce((s, v) => s + v, 0) / (d.length / 2); };
  const x0 = eye(); let t = 0; while (t < 30 && Math.abs(eye() - x0) < 1) { t++; e.env.hold = 1; e.env.gx += (1 - e.env.gx) * (1 - Math.exp(-7 / 60)); b.advance(STEP, n, e); }
  results.pointerMs = Math.round(t * 1000 / 60); assert.ok(t <= 6, `${t} steps`);
});
test('a reflex shows within two steps', () => {
  const r = run({ seconds: 3 }), d0 = r.b.draw(r.n, null).body, e = new MotionEngine(); e.env.squash = 1;
  assert.notEqual(r.b.draw(r.n, e).body, d0); r.b.advance(1 / 60, r.n, { level: 0.8 }); assert.ok(r.n.level > 0.2);
});
test('kept and taken up again in the same place; a damaged record is refused', () => {
  const a = run({ seconds: 8, of: intent('reasoning'), express: X.compose(reading, { seed: 3 }) }), s = JSON.parse(JSON.stringify(a.b.keep(a.n))), b = new O.Organism(), n = new Nerve();
  assert.ok(b.resume(s, n)); assert.ok(apart(a.b.p, b.p) < 0.01); assert.equal(b.expr.length, 1);
  for (const bad of [null, {}, { ...s, seed: 1 }, { ...s, p: s.p.slice(1) }, { ...s, v: s.v.map(() => 1e9) }, { ...s, mass: null }]) assert.equal(new O.Organism().resume(bad, new Nerve()), false);
});

// ---- ablations: a signal taken away changes the body, an unrelated fact does not ---------------------------------------
const scene = { seconds: 20, of: intent('reasoning', { others: [{ activity: 'searching', priority: 'background', confidence: 1 }], intensity: 0.7 }), opts: { evidence: { breadth: 0.7, conflict: 0.5, support: 0.4 } } };
const full = run({ ...scene, express: X.compose(reading, { seed: 9 }) });
const without = (w) => run({ ...scene, opts: { ...scene.opts, without: [w] }, express: X.compose(reading, { seed: 9 }) });
results.ablation = { activities: track(full, without('activities')), others: track(full, without('others')), intensity: track(full, without('intensity')), evidence: track(full, without('evidence')), expression: track(full, run(scene)),
  'another question': track(full, run({ ...scene, express: X.compose(X.readWording('Is coffee bad?'), { seed: 9 }) })),
  'unrelated fact': track(full, run({ ...scene, of: { ...scene.of, detail: 'other words', subsystem: 'x', step: { index: 2, of: 5 }, sources: { inference: 'configured' } }, express: X.compose(reading, { seed: 9 }) })) };
// the floor: what a change too small to mean anything does (a hundredth of the work rate, and of one relation's share)
const hair = { ...reading, axes: { ...reading.axes, flow: Math.min(1, reading.axes.flow + 0.01) } };
results.floor = Math.max(track(full, run({ ...scene, of: { ...scene.of, intensity: 0.69 }, express: X.compose(reading, { seed: 9 }) })), track(full, run({ ...scene, express: X.compose(hair, { seed: 9 }) })));
test('each ablation stands well above the floor', () => { for (const k of ['activities', 'others', 'intensity', 'evidence', 'expression', 'another question']) assert.ok(results.ablation[k] > 3 * results.floor, `${k} ${results.ablation[k]} floor ${results.floor}`); });
test('the question decides: one relation, many questions, many mixtures; and a repeat is close but not the same', () => {
  const set = (e) => e.operators.map((o) => o.op).sort().join('+'), r = M.rng(5), N = 300; results.choice = {};
  for (const a of X.AXES) {       // questions that share their strongest relation and differ in everything else
    const seen = new Map(); for (let i = 0; i < N; i++) { const q = { source: 'meaning', latent: Array.from({ length: 8 }, () => 2 * r() - 1), axes: Object.fromEntries(X.AXES.map((k) => [k, k === a ? 1 : 0.7 * r()])) }; const k = set(X.compose(q, { seed: i })); seen.set(k, (seen.get(k) ?? 0) + 1); }
    const bits = -[...seen.values()].reduce((s2, c) => s2 + (c / N) * Math.log2(c / N), 0), most = Math.max(...seen.values()) / N;
    results.choice[a] = { bits: +bits.toFixed(2), sets: seen.size, most: +most.toFixed(2) }; assert.ok(bits > 3 && most < 0.4, `${a}: ${bits} bits, the commonest set ${most}`);
  }
  let same = 0, varied = 0; for (let i = 0; i < 100; i++) { const a = X.compose(reading, { seed: i }), b = X.compose(reading, { seed: i + 500, recent: [X.signature(a)] }); if (set(a) === set(b)) same++; if (JSON.stringify(a.operators) !== JSON.stringify(b.operators)) varied++; }
  results.repeat = { same_forces: same / 100 }; assert.equal(varied, 100);
});
test('ablations', () => { const a = results.ablation; for (const k of ['activities', 'others', 'intensity', 'evidence', 'expression', 'another question']) assert.ok(a[k] > 0.4, `${k} ${a[k]}`); assert.equal(a['unrelated fact'], 0); });
test('each dimension alone moves the body (complexity: the line inside it)', () => {
  results.dims = {};
  const at = (d) => { const b = new O.Organism(), n = new Nerve(), out = []; n.goal = { ...n.goal, ...(d ? { [d]: ['coherence', 'vitality'].includes(d) ? 0.05 : 1 } : {}) }; for (let i = 0; i < 600; i++) { b.advance(STEP, n, null); out.push(Float64Array.from(b.p)); } return { out, b, n }; };
  const base = at(null); for (const d of DIMS) { const x = at(d); results.dims[d] = +(track(base, x) + (d === 'complexity' ? 2 * Math.abs(x.b.inner - base.b.inner) : 0)).toFixed(2); assert.ok(results.dims[d] > 0.3, `${d} ${results.dims[d]}`); }
});
test('several at once give a state none gives alone', () => {
  const g = (list) => { const n = new Nerve(); n.feel(intent(list[0], { others: list.slice(1).map((a) => ({ activity: a, priority: 'foreground', confidence: 1 })) })); return n.goal; };
  const a = g(['reasoning']), b = g(['searching']), c = g(['reasoning', 'searching']); assert.ok(c.breadth > a.breadth && c.inward > b.inward); for (const d of DIMS) assert.ok(c[d] >= 0 && c[d] <= 1);
});
test('not connected: nothing is claimed', () => { const n = new Nerve(); n.feel(intent('reasoning', { unknown: true })); for (const d of DIMS) assert.ok(['coherence', 'flexibility', 'vitality'].includes(d) || n.goal[d] === 0); assert.ok(n.goal.vitality < 0.2); });

// ---- on a page ------------------------------------------------------------------------------------------------------
const page = (o = {}) => { const e = new MotionEngine(), l = new Living(e, o); return { e, l }; };
const fact = (l, i) => l.feel(i, { scene: plan(i) });
await testing('the wording first when there is no server, the meaning when it answers, the model after it', async () => {
  const a = page(); fact(a.l, intent('searching')); a.l.events([{ type: 'task.accepted', task: 't1' }]); await 0; await 0; a.l.frame(0.016); assert.equal(a.l.body.expressing.source, 'wording');
  const calls = [], e = X.compose(reading, { seed: 8 }), b = page({ ask: async (...x) => { calls.push(x); return x[2] ? { status: 'ok', expression: e } : { status: 'ok', reading: { ...reading, source: 'meaning' } }; } }); b.l.deliberate = true;
  fact(b.l, intent('searching')); b.l.events([]); await new Promise((r) => setTimeout(r, 20)); assert.deepEqual(b.l.body.expr.map((x) => x.source), ['meaning', 'model']);
  b.l.events([]); b.l.events([]); await new Promise((r) => setTimeout(r, 5)); assert.equal(calls.length, 2, 'once per task and moment');
  const c = page({ ask: async () => ({ status: 'ok', reading: { source: 'meaning', axes: {}, latent: [] } }) }); fact(c.l, intent('searching')); c.l.events([]); await new Promise((r) => setTimeout(r, 20)); assert.equal(c.l.body.expressing.source, 'wording', 'a malformed reading is not used');
});
await testing('background work keeps to a drop', async () => { const a = page(); fact(a.l, intent('searching', { priority: 'background', subtle: true })); a.l.events([]); await 0; await 0; assert.equal(a.l.body.expr.length, 0); assert.equal(a.l.nerve.apartGoal, 1); });
test('a fault restarts it once, then the drawn scenes take over', () => {
  const { e, l } = page(); fact(l, intent('idle')); l.frame(0.016); assert.ok(e.skin); l.body.p[0] = NaN; l.frame(0.016); assert.equal(e.skin, null); assert.ok(l.on); l.frame(0.016); assert.ok(e.skin);
  l.body.v[3] = Infinity; l.frame(0.016); assert.equal(l.on, false); l.frame(0.016); assert.equal(e.skin, null);
});
test('kept between pages for ten minutes, without the words', () => {
  const box = new Map(), store = { getItem: (k) => box.get(k) ?? null, setItem: (k, v) => box.set(k, v) }; let now = 1e6;
  const a = page({ store, now: () => now }); a.l.body.express(X.compose(reading, { seed: 1 })); for (let i = 0; i < 100; i++) a.l.frame(0.016); a.l.keep(); const raw = box.get(KEEP_KEY); assert.ok(raw.length < 6000, raw.length); assert.ok(raw.includes('carried over'));
  now += 5000; const b = page({ store, now: () => now }); assert.ok(apart(a.l.body.p, b.l.body.p) < 0.01); now += KEEP_MS; assert.ok(apart(a.l.body.p, page({ store, now: () => now }).l.body.p) > 0.2);
  box.set(KEEP_KEY, '{broken'); page({ store });
});
const meant = { status: 'ok', reading: { ...reading, source: 'meaning' } }, wait = (ms) => new Promise((r) => setTimeout(r, ms));
await testing('a reply for an earlier question is never shown on a later one', async () => {
  const held = {}, a = page({ ask: (t, m, deep) => new Promise((r) => { held[`${t}${deep}`] = r; }) }); a.l.deliberate = true;
  fact(a.l, intent('searching', { taskId: 'A' })); a.l.events([]); fact(a.l, intent('searching', { taskId: 'B' })); a.l.events([]);
  held.Bfalse(meant); await wait(5); held.Afalse(meant); await wait(5);
  assert.deepEqual(a.l.body.expr.map((x) => x.id), ['asked|B']);
  fact(a.l, intent('searching', { taskId: 'C' })); held.Btrue({ status: 'ok', expression: X.compose(reading, { seed: 4 }) }); await wait(5); assert.ok(!a.l.body.expr.some((x) => x.source === 'model'));
});
await testing('an expression is let go when its task stops leading', async () => {
  const a = page(); fact(a.l, intent('searching', { taskId: 'A' })); a.l.events([]); await wait(5); for (let i = 0; i < 200; i++) a.l.frame(0.016); assert.ok(a.l.body.expressing?.e);
  fact(a.l, intent('searching', { taskId: 'B', priority: 'background', subtle: true })); for (let i = 0; i < 1300; i++) a.l.frame(0.016); assert.equal(a.l.body.expr.length, 0);
});
await testing('a page nobody sees moving asks nothing, and asks once it is seen', async () => {
  let seen = false; const calls = [], a = page({ may: () => seen, ask: async (...x) => { calls.push(x); return meant; } }); a.l.deliberate = true;
  fact(a.l, intent('searching')); a.l.events([]); await wait(5); assert.equal(calls.length, 0); seen = true; a.l.events([]); await wait(5); assert.equal(calls.length, 2);
});
await testing('a meaning that comes late serves what follows', async () => {
  const a = page({ ask: () => new Promise((r) => setTimeout(r, 1000, meant)) }); fact(a.l, intent('searching')); a.l.events([]); await wait(950); assert.equal(a.l.body.expressing.source, 'wording'); await wait(120); a.l.again(); assert.equal(a.l.body.expressing.source, 'meaning');
});
test('a fault keeps the signs, the room for them and the tone', () => {
  const { l } = page(); fact(l, intent('reasoning', { condition: ['awaiting_permission'] })); l.frame(0.016); l.body.p[0] = NaN; l.frame(0.016); assert.ok(l.on); assert.deepEqual(l.signs, ['m5', 'a3']); assert.ok(l.body.avoid);
});
test('forgotten: nothing stays, nothing is written again', () => {
  const box = new Map(), a = page({ store: { getItem: (k) => box.get(k) ?? null, setItem: (k, v) => box.set(k, v), removeItem: (k) => box.delete(k) } }); a.l.frame(0.016); a.l.keep(); assert.equal(box.size, 1); a.l.forget(); a.l.keep(); assert.equal(box.size, 0);
});
test('every condition keeps its sign, in drawings and templates alike', () => {
  for (const a of [...ACTIVITIES, 'verifying']) for (const c of ['awaiting_permission', 'error', 'network_degraded']) {
    const scene = plan(intent(a, { condition: [c] })), s = signsOf(scene); if (['asking', 'error', 'waiting', 'recovering', 'disconnected'].includes(scene.concept)) continue;
    assert.ok(s.slots.includes('m5') && s.slots.includes('a3') && s.avoid, `${a} ${c} ${JSON.stringify(s)}`);
  }
});
const { Player: Loop, mixOf, labOf } = await import(new URL('../../src/neuroscifi/presence/web/renderer.mjs', import.meta.url));
test('sixty pictures a second at rest, thirty on a device that cannot keep up', () => {
  const rate = (slow, skin) => { let next = null, n = 0; const was = globalThis.requestAnimationFrame, off = globalThis.cancelAnimationFrame; globalThis.requestAnimationFrame = (f) => { next = f; return 1; }; globalThis.cancelAnimationFrame = () => {};
    const e = { step: () => false, alive: true, excited: false, skin: skin ? { signs: [] } : null }, p = new Loop(e, { draw: () => { n++; } }); p.living = { on: skin, slow, frame: () => false }; p.start(); for (let i = 1; i <= 120; i++) { const f = next; next = null; f?.(i * 1000 / 60); }
    p.stop(); globalThis.requestAnimationFrame = was; globalThis.cancelAnimationFrame = off; return n / 2; };
  results.fps = [rate(false, true), rate(true, true), rate(false, false)]; assert.ok(results.fps[0] >= 58 && results.fps[1] <= 32 && results.fps[2] <= 32, `${results.fps}`);
});
test('the strokes mix the five colours to one plain colour, and say so when the theme has none', () => {
  const p = { purple: labOf('#B45CFF'), blue: labOf('#4A9CFF'), mint: labOf('#3DDDB2'), yellow: labOf('#FFC928'), pink: labOf('#F45CA7') };
  for (const [k, hex] of [['purple', '#b45cff'], ['mint', '#3dddb2'], ['yellow', '#ffc928']]) assert.equal(mixOf({ [k]: 1 }, p), hex);
  assert.match(mixOf({ blue: 0.5, pink: 0.5 }, p), /^#[0-9a-f]{6}$/); assert.notEqual(mixOf({ blue: 0.5, pink: 0.5 }, p), mixOf({ blue: 1 }, p));
  assert.equal(labOf('CanvasText'), null); assert.equal(mixOf({ blue: 1 }, { blue: null }), null);
});
test('a keystroke, a falling voice and new work can be seen at once, and a run of typing stays small', () => {
  const tall = (b, n, e) => { const ys = b.draw(n, e, {}).loops.flatMap((l) => l.pts.map((q) => q[1])); return Math.max(...ys) - Math.min(...ys); };
  const made = () => { const b = new O.Organism(), n = new Nerve(), e = new MotionEngine(); e.setScene(plan({ concept: 'present', condition: [], others: [], secondary: [], priority: 'foreground', interaction: [] }, { size: 'expanded' }), { t: 0, instant: true }); n.feel(intent('idle', { taskId: null })); let t = 0; const go = (k) => { for (let i = 0; i < k; i++) { t += STEP; e.step(STEP, t); b.advance(STEP, n, e); } }; go(300); return { b, n, e, go }; };
  const k = made(), h = tall(k.b, k.n, k.e); k.e.tap(0.5); k.go(8); results.key = +(h - tall(k.b, k.n, k.e)).toFixed(2); assert.ok(results.key > 1.5, `key ${results.key}`);
  let most = 0; for (let i = 0; i < 40; i++) { k.e.tap(0.5); k.go(6); most = Math.max(most, Math.abs(h - tall(k.b, k.n, k.e))); } results.typing = +most.toFixed(2); assert.ok(most < 9, `typing ${most}`);
  const v = made(); v.e.level = 0.9; v.go(60); const loud = tall(v.b, v.n, v.e); v.e.level = 0.1; v.go(6); results.quieter = +(loud - tall(v.b, v.n, v.e)).toFixed(2); assert.ok(results.quieter > 2, `quieter ${results.quieter}`);
  const w = made(), x = w.b.draw(w.n, w.e, {}).face[0]; w.b.start(1); w.go(8); results.glance = +Math.abs(w.b.draw(w.n, w.e, {}).face[0] - x).toFixed(2); assert.ok(results.glance > 3, `glance ${results.glance}`);
});
test('a machine short of memory or a weak network does not silence the body; a question to the person and an error do', async () => {
  for (const [condition, speaks] of [[[], true], [['resource_constrained'], true], [['network_degraded'], true], [['awaiting_permission'], false], [['error'], false]]) {
    const e = new MotionEngine(), l = new Living(e, { name: 'neuro' }), i = intent('reading', { condition, label: 'How long is the river?' }), scene = plan(i, { size: 'expanded' });
    e.setScene(scene, { t: 0, instant: true }); l.feel(i, { scene }); l.events([]); await new Promise((r) => setTimeout(r, 5));
    let ever = false; for (let k = 0; k < 120; k++) { e.step(STEP, k * STEP); l.frame(STEP); ever ||= !!l.body.expressing; }
    assert.equal(ever, speaks, `${condition}`);
  }
});
test('a page left open for hours moves as calmly as a new one while doubt changes', () => {
  const of = intent('comparing'), jitter = (hours) => { const b = new O.Organism(), n = new Nerve(), e = new MotionEngine(); n.feel(of); for (let i = 0; i < 600; i++) b.advance(STEP, n, e); b.t += hours * 3600; for (let i = 0; i < 300; i++) b.advance(STEP, n, e);
    let sum = 0, v = Float64Array.from(b.v); for (let c = 0; c < 6; c++) { n.feel(of, { evidence: { breadth: 0.5, conflict: 0, support: c % 2 } }); for (let i = 0; i < 180; i++) { b.advance(STEP, n, e); for (let j = 0; j < 32; j++) sum += Math.abs(b.v[j] - v[j]) * 60 / 32; v = Float64Array.from(b.v); } } return sum / 1080; };
  const young = jitter(0); results.jitter = { 0: +young.toFixed(2) }; for (const h of [1, 72]) { const v = jitter(h); results.jitter[h] = +v.toFixed(2); assert.ok(v < 1.4 * young, `mean acceleration after ${h} h ${v}, new ${young}`); }
});
test('the drop of background work wanders, makes no laps and keeps clear of the strokes', () => {
  const b = new O.Organism(), n = new Nerve(), e = new MotionEngine(); n.feel(intent('searching', { priority: 'background', subtle: true })); const at = []; for (let i = 0; i < 7200; i++) { b.advance(STEP, n, e); if (i > 900 && i % 30 === 0) at.push(b.orbit); }
  assert.ok(Math.max(...at) < 4.6 && Math.min(...at) > 0.2); assert.ok(Math.max(...at) - Math.min(...at) > 0.6, `it wanders ${Math.max(...at) - Math.min(...at)}`);
});
test('new work starts through the body within a tenth of a second, and not more than once in a moment', () => {
  // against a twin that gets no new work, as the body is never still by itself
  const edges = (l) => { const p = l.engine.skin.loops.reduce((m, q) => (q.area < m.area ? q : m)).pts, x = p.map((v) => v[0]), y = p.map((v) => v[1]); return [Math.min(...x), Math.max(...x), Math.min(...y), Math.max(...y)]; };
  const [l, twin] = [page().l, page().l]; for (const q of [l, twin]) { fact(q, intent('searching')); for (let i = 0; i < 300; i++) q.frame(1 / 60); } const apart = () => { const h = edges(twin); return Math.max(...edges(l).map((v, i) => Math.abs(v - h[i]))); }, kicks = []; for (let i = 0; i < 30; i++) { l.frame(1 / 60); twin.frame(1 / 60); assert.ok(apart() < 1e-9, 'the twins differ by themselves'); }
  fact(l, intent('executing', { intensity: 0.9 })); let t = 0; while (t < 30 && apart() < 0.5) { t++; l.frame(1 / 60); twin.frame(1 / 60); }
  results.workMs = Math.round(t * 1000 / 60); assert.ok(t <= 6, `${t} frames`); for (let i = 0; i < 40; i++) { fact(l, intent(i % 2 ? 'searching' : 'executing')); l.frame(1 / 60); kicks.push(Math.abs(l.body.kick.x)); } assert.ok(Math.max(...kicks) < 0.16, `${Math.max(...kicks)}`);
});
await testing('a fault long after a failed try does not silence it', async () => {
  let up = false, now = 5e6; const a = page({ now: () => now, ask: async () => (up ? meant : null) }), of = intent('searching', { label: null }); fact(a.l, of); for (let i = 0; i < 1200; i++) a.l.frame(0.016); a.l.events([]); await wait(5); assert.equal(a.l.body.expr.length, 0);
  a.l.body.p[0] = NaN; a.l.frame(0.016); assert.ok(a.l.on); up = true; now += 2100; a.l.events([]); await wait(5); assert.equal(a.l.body.expr.length, 1);
});
test('signs keep their slots, and a drop replaces the orbiting dot', () => {
  assert.deepEqual(signsOf(plan(intent('waiting', { concept: 'asking' }))).slots, ['a0', 'a1']); assert.deepEqual(signsOf(plan(intent('reasoning', { condition: ['awaiting_permission'] }))).slots, ['m5', 'a3']);
  assert.deepEqual(signsOf(plan(intent('reasoning', { others: [{ activity: 'searching', priority: 'background' }] }))).slots, []);
  for (const a of ACTIVITIES) assert.deepEqual(signsOf(plan(intent(a, { concept: ['waiting', 'recovering'].includes(a) ? a : undefined }))).slots.filter((s) => ['body', 'eyeL', 'eyeR', 'm4', 'm2', 'm3', 'a2'].includes(s)), []);
});
{
  const { l } = page(); fact(l, intent('reasoning')); l.body.express(X.compose(reading, { seed: 1 })); const ms = []; for (let i = 0; i < 1500; i++) { const t = performance.now(); l.frame(1 / 60); if (i > 300) ms.push(performance.now() - t); } ms.sort((a, b) => a - b);
  results.frameMs = { p50: +ms[ms.length >> 1].toFixed(3), p95: +ms[Math.floor(ms.length * 0.95)].toFixed(3) };
}
results.floor = +results.floor.toFixed(2);
for (const k in results.ablation) results.ablation[k] = +results.ablation[k].toFixed(2);
console.log(process.argv.includes('--json') ? JSON.stringify(results, null, 1) : 'morph_check: ok');
