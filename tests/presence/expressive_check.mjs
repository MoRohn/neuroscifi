// What the entity makes, holds and becomes (docs/presence/EXPRESSIVE_FORM.md), without a browser or a model.
// Run by tests/presence/test_expressive_js.py.
import assert from 'node:assert/strict';
const W = new URL('../../src/neuroscifi/presence/web/', import.meta.url), at = (f) => import(new URL(f, W));
const O = await at('objects.mjs'), P = await at('pose.mjs'), S = await at('stage.mjs'), I = await at('imagine.mjs'), { Organism } = await at('organism.mjs'), { Nerve } = await at('nerve.mjs'), { Living } = await at('living.mjs'), { MotionEngine } = await at('motion.mjs');
let n = 0; const test = async (name, fn) => { try { await fn(); n++; } catch (e) { e.message = `${name}: ${e.message}`; throw e; } };
const HOUSE = 'wall big box, roof big cone on, door tiny box in', KEY = 'head small hoop, shaft wide rod beside, tooth tiny rod under', CUP = 'bowl small cup, stem tall rod under, foot wide rod under';
const K = { house: O.parse(HOUSE), key: O.parse(KEY), cup: O.parse(CUP) }, flush = () => new Promise((r) => setImmediate(r));
const world = (o = {}) => ({ seed: 'neuro', ideas: [{ key: 'house', w: 0.8 }, { key: 'key', w: 0.6 }], links: [], focus: 'house', axes: null, latent: null, activity: 'responding', working: false, step: null, conflict: 0, talking: true, who: 'neuro', unformed: false, open: 0, revise: 0, settle: 0, found: false, sketches: new Map(Object.entries(K)), small: false, calmer: false, ...o });
const link = (kind, s = 0.85) => [{ a: 'house', b: 'key', kind, s }];
const scene = (d, s = 6, pose = null, seed = 'neuro') => { const b = new Organism({ seed }), v = new Nerve(), st = new S.Stage(seed); b.stage = st; b.figure = new P.Pose(seed); assert.ok(st.set(d, b), S.directiveErrors(d).join()); if (pose) b.figure.take(pose.m, pose.hold); for (let i = 0; i < s * 60; i++) b.advance(1 / 60, v); return { b, st, v, skin: b.draw(v), things: st.draw() }; };
const D = (o) => ({ ...S.NOTHING, ...o }), thing = (id) => ({ id, line: K[id] });
const numbers = (d) => d.match(/-?\d+(?:\.\d+)?(?:e-?\d+)?/g).map(Number);

await test('a thing is two to five shapes of the grammar, and nothing else', () => {
  for (const good of [HOUSE, KEY, CUP, 'wing twice wide leaf'.replace('twice ', '') + ', body tall rod in']) assert.ok(O.parse(good), good);
  for (const bad of ['', 'wall big box', null, 7, 'wall huge box, roof big cone on', 'wall big box, roof big cone above', 'wall big box; roof big cone on', `${HOUSE}, a tiny box in, b tiny box in, c tiny box in`, 'Wall big box, roof big cone on', '<b> big box, roof big cone on', `${HOUSE}\n`]) assert.equal(O.parse(bad), null, String(bad));
});
await test('nothing it makes has two small marks inside it: no face', () => {
  for (const f of O.FORMS) for (const s of ['tiny', 'small']) for (const r of ['in', 'across']) assert.equal(O.parse(`head big ball, eye twice ${s} ${f} ${r}`), null);
  for (const line of ['eye tiny ball, eye tiny ball beside, mouth small wave under, head big ball around', 'wave big wave, ball twice big ball on', 'spot tiny drop, spot tiny drop beside, face big box around']) assert.equal(O.parse(line), null, line);
  for (const line of ['cart wide box, wheel twice small hoop under', 'bloom big star, heart tiny ball in, stalk tall rod under, leaf twice small leaf beside']) assert.ok(O.parse(line), line);
});
await test('every thing of the grammar can be built: finite, bounded, the same each time', () => {
  for (const f of O.FORMS) for (const g of O.FORMS) for (const r of O.SITS) for (const s of Object.keys(O.SIZES)) {
    const line = `aa big ${f}, bb ${s} ${g} ${r}`, b = O.build(O.parse(line)); assert.ok(b.parts.length <= 2 * O.MOST && b.w > 0 && b.h > 0 && Math.max(b.w, b.h) <= 1.02, line);
    for (const p of b.parts) { assert.equal(p.pts.length, 2 * O.N); for (const v of p.pts) assert.ok(Number.isFinite(v) && Math.abs(v) < 1, line); }
    assert.deepEqual(O.build(O.parse(line)), b);
  }
});
await test('an idea nobody has drawn gets a thing of its own, the same for the same idea', () => { assert.deepEqual(O.token('trust', null), O.token('trust', null)); const all = new Set(['trust', 'river', 'law', 'quark', 'music', 'hunger'].map((k) => JSON.stringify(O.token(k, null)))); assert.ok(all.size >= 5); });

await test('a directive is checked: one relation between two things, known verbs, nothing more', () => {
  assert.deepEqual(S.directiveErrors(S.NOTHING), []);
  for (const bad of [null, {}, D({ verb: 'explode' }), D({ relation: 'in' }), D({ subject: { id: '<x>', line: null } }), D({ subject: thing('house'), other: thing('house') }), D({ tool: 'hammer' }), D({ pieces: 9 }), D({ emphasis: { role: 'pink', on: 'subject' } }), D({ side: 0 }), D({ code: 'x' }), D({ of: 2.5 })]) assert.ok(S.directiveErrors(bad).length, JSON.stringify(bad));
});
await test('whatever is known, what is chosen can be carried out', () => {
  const acts = [null, 'listening', 'interpreting', 'reasoning', 'planning', 'searching', 'reading', 'analyzing', 'verifying', 'comparing', 'learning', 'consolidating', 'predicting', 'simulating', 'executing', 'generating', 'responding', 'waiting', 'unheard-of'];
  for (const activity of acts) for (const working of [true, false]) for (const links of [[], ...S.RELATED.map((r) => link(r))]) for (const o of [{}, { found: true }, { ideas: [], links: [] }, { small: true }, { who: 'you', unformed: true }, { step: { index: 9, of: 30 } }, { sketches: null }]) {
    let last = null; for (let i = 0; i < 3; i++) { const g = I.imagine(world({ activity, working, links, ...o }), last); assert.deepEqual(S.directiveErrors(g.d), [], `${activity} ${JSON.stringify(g.d)}`); if (g.pose) assert.deepEqual(P.poseErrors(g.pose.m), []); last = { ...g, age: 5, past: [g.kind] }; }
  }
});
await test('only a finished task is shown as finished, only real stages as stages', () => {
  for (const activity of ['verifying', 'responding', 'reasoning', 'executing']) for (const working of [true, false]) { const g = I.imagine(world({ activity, working, settle: 1 })); assert.ok(g.d.tool !== 'mark' && g.d.emphasis?.role !== 'verified' && g.d.verb !== 'confirm'); }
  assert.equal(I.imagine(world({ found: true })).d.emphasis.role, 'verified');
  const way = I.imagine(world({ activity: 'planning', working: true, step: { index: 2, of: 4 } })).d; assert.deepEqual([way.of, way.at], [4, 2]);
  assert.ok(!('of' in I.imagine(world({ activity: 'planning', working: true })).d));
});
await test('with nothing to say it shows nothing, and on a small figure never a thing', () => {
  assert.equal(I.imagine(world({ talking: false, ideas: [], calmer: true })).kind, 'still');
  const g = I.imagine(world({ small: true, links: link('against'), found: true, working: true, activity: 'searching' })); assert.ok(!g.d.subject && !g.d.tool && !g.d.pieces);
});
await test('the two things of a relation stand as it says', () => {
  const put = (r) => { const { st } = scene(D({ verb: 'relate', relation: r, subject: thing('house'), other: thing('key') }), 5); return [st.thing('house'), st.thing('key')]; }, far = ([a, b]) => Math.hypot(a.x - b.x, a.y - b.y);
  const [a, b] = put('over'); assert.ok(a.y < b.y - 12); const [c, d] = put('needs'); assert.ok(c.y < d.y - 8); const [e, f] = put('in'); assert.ok(far([e, f]) < 6 && e.k < f.k / 2);
  assert.ok(far(put('apart')) > far(put('against')) && far(put('against')) > far(put('with'))); const [g, h] = put('then'); assert.ok(g.x < h.x);
});
await test('a thing keeps its identity from one scene to the next, and goes back when it is let go', () => {
  const { b, st, v } = scene(D({ verb: 'present', subject: thing('house') }), 3), first = st.thing('house'), x = first.x; st.set(D({ verb: 'relate', relation: 'against', subject: thing('key'), other: thing('house') }), b); assert.equal(st.thing('house'), first); assert.equal(first.x, x, 'it does not jump');
  let far = 0, px = first.x, py = first.y; for (let i = 0; i < 240; i++) { b.advance(1 / 60, v); far = Math.max(far, Math.hypot(first.x - px, first.y - py)); px = first.x; py = first.y; } assert.ok(far < 3.2, `${far} in one step`);
  st.clear(b); for (let i = 0; i < 360; i++) b.advance(1 / 60, v); assert.equal(st.things.length, 0); assert.ok(!st.draw().length && !b.limbs);
});
await test('a full stage makes room with what is no longer wanted, never with what is', () => { const b = new Organism({ seed: 1 }), v = new Nerve(), st = new S.Stage(1); b.stage = st; st.set(D({ verb: 'search', subject: thing('house'), tool: 'lens', pieces: 3 }), b); b.advance(0.5, v); st.set(D({ verb: 'relate', relation: 'with', subject: thing('key'), other: thing('cup'), tool: 'page' }), b); assert.ok(st.thing('key') && st.thing('cup') && st.thing('~page')); assert.ok(st.things.length <= S.MOST_THINGS + 2); });
await test('between any two figures there is a figure', () => { const p = new P.Pose(1), most = [{ long: 0.8, fork: 0.9, many: 6, foot: 1, cap: 1 }, { rays: 1, many: 6 }, { long: 1, bend: 1, slim: 1 }, {}]; for (let k = 0; k < 12; k++) { assert.ok(p.take(most[k % 4])); for (let i = 0; i < 40; i++) p.tick(1 / 60); } for (const a of [p.x, p.y, p.g]) assert.ok(a.every(Number.isFinite)); assert.equal(p.take({ fork: 1, rays: 1, many: 6, cap: 1, foot: 1 }), false); });
await test('the same talk from the same seed is the same to the last number, whatever the frame rate', () => {
  const film = (fps) => { const b = new Organism({ seed: 'x' }), v = new Nerve(), st = new S.Stage('x'); b.stage = st; b.figure = new P.Pose('x'); st.set(D({ verb: 'inspect', subject: thing('cup'), tool: 'lens' }), b); b.figure.take({ long: 1, bend: 0.5 }, 0.9); for (let i = 0; i < 4 * fps; i++) b.advance(1 / fps, v); return [...b.p, ...st.things.flatMap((q) => [q.x, q.y, q.a, q.k])]; };
  const a = film(60), b = film(60), c = film(30); assert.deepEqual(a, b); const off = Math.max(...a.map((q, i) => Math.abs(q - c[i]))); assert.ok(off < 1.5, `${off}`);
});
await test('outlines differ in kind: every figure is told from every other by its filled outline alone', () => {
  const G = 40, fill = (loops) => { const e = loops.flatMap(({ pts }) => pts.map((p, i) => [p, pts[(i + 1) % pts.length]])), g = new Uint8Array(G * G); let mx = 0, my = 0, k = 0; const raw = []; for (let y = 0; y < G; y++) for (let x = 0; x < G; x++) { const px = (x + 0.5) * 2.8 - 6, py = (y + 0.5) * 2.8 - 6; let c = false; for (const [a, b] of e) if ((a[1] > py) !== (b[1] > py) && px < a[0] + (py - a[1]) * (b[0] - a[0]) / (b[1] - a[1])) c = !c; if (c) { raw.push([x, y]); mx += x; my += y; k++; } } mx /= k; my /= k; for (const [x, y] of raw) { const i = Math.round(y - my + G / 2) * G + Math.round(x - mx + G / 2); if (i >= 0 && i < g.length) g[i] = 1; } return g; };
  const apart = (a, b) => { let i = 0, u = 0; for (let k = 0; k < a.length; k++) { i += a[k] & b[k]; u += a[k] | b[k]; } return 1 - i / u; };
  const axes = ['connection', 'hierarchy', 'cycle', 'opposition', 'growth', 'convergence', 'dispersion', 'flow', 'containment', 'sequence', 'precision', 'depth'];
  const shapes = axes.map((a) => { const f = I.figureOf({ axes: Object.fromEntries(axes.map((k) => [k, k === a ? 0.95 : 0.4])), latent: null }, 'neuro'); assert.equal(f.axis, a); return fill(scene(S.NOTHING, 6, { m: f.m, hold: 0.86 }).skin.loops); });
  const near = []; for (let i = 0; i < 12; i++) for (let j = i + 1; j < 12; j++) near.push([apart(shapes[i], shapes[j]), `${axes[i]} / ${axes[j]}`]); near.sort((a, b) => a[0] - b[0]); assert.ok(near[0][0] > 0.22, near.slice(0, 3).join('; ')); assert.ok(near[near.length >> 1][0] > 0.42, `half of the pairs under ${near[near.length >> 1][0]}`);
});
await test('every figure and every deed stays one sound body inside the picture, with its face free', () => {
  for (const verb of S.VERBS) for (const side of [1, -1]) for (const relation of verb === 'relate' ? S.RELATED : [null]) {
    const d = D({ verb, side, relation, subject: verb === 'rest' ? null : thing('house'), other: relation ? thing('key') : null, tool: { inspect: 'lens', search: 'lens', read: 'page', plan: 'way', confirm: 'mark' }[verb] ?? null, pieces: ['search', 'gather'].includes(verb) ? 3 : 0 }), pose = I.imagine(world({ activity: 'reading', working: true })).pose;
    const { b, st, v } = scene(d, 1, pose); for (let i = 0; i < 300; i++) { b.advance(1 / 60, v); if (i % 12) continue; const s = b.draw(v), q = st.draw(1, s.face), all = q.map((t) => numbers(t.d)); assert.ok(q.length <= S.MOST_PATHS);
      for (const a of all) for (const x of a) assert.ok(Number.isFinite(x) && x > -14 && x < 114, `${verb} ${relation} ${x}`);
      q.forEach((t, k) => { if (t.alpha < 0.35 || t.line) return; const xs = all[k].filter((_, i) => i % 2 === 0), ys = all[k].filter((_, i) => i % 2), w = Math.max(...xs) - Math.min(...xs), mx = (Math.max(...xs) + Math.min(...xs)) / 2, my = (Math.max(...ys) + Math.min(...ys)) / 2; assert.ok(w > 24 || Math.hypot(mx - s.face[0], my - s.face[1]) > 8, `${verb} ${relation}: something small on the face`); });
      const turn = Math.sign(s.loops.reduce((m, l) => (Math.abs(l.area) > Math.abs(m) ? l.area : m), 0)); assert.equal(s.loops.filter((l) => Math.sign(l.area) === turn && Math.abs(l.area) > 30).length, 1, `${verb} ${relation}: in pieces`); } }
});
await test('only the one thing that matters has a colour', () => { for (const verb of ['present', 'inspect', 'work']) { const q = scene(D({ verb, subject: thing('house'), tool: verb === 'inspect' ? 'lens' : null, emphasis: { role: 'inform', on: 'subject' } }), 5).things; const lit = q.filter((t) => t.role); assert.ok(lit.length >= 1 && lit.length <= 2 && lit.length < q.length, `${verb} ${lit.length}`); } });
await test('asked to be calm, limbs stay in and a thing comes where it stands', () => { const b = new Organism({ seed: 1 }), v = new Nerve(), st = new S.Stage(1); st.calm = true; b.stage = st; st.set(D({ verb: 'present', subject: thing('house') }), b); b.advance(1 / 60, v); const x = st.thing('house').x; for (let i = 0; i < 240; i++) { b.advance(1 / 60, v); assert.ok(!b.limbs); } assert.ok(Math.abs(st.thing('house').x - x) < 6); });

const REPLY = { house: HOUSE, key: KEY }, meaning = (log, lines = REPLY) => async (b) => { log.push(b); return b.idea ? (lines[b.idea.toLowerCase()] ? { status: 'ok', line: lines[b.idea.toLowerCase()] } : { status: 'invalid' }) : null; };
const run = async (l, s) => { for (let i = 0; i < s * 60; i++) { l.frame(1 / 60); if (i % 10 === 0) await flush(); } };
const feel = (l, activity, o = {}) => l.feel({ activity, concept: activity, priority: 'communication', intensity: 0.4, condition: [], others: [], ...o });
await test('a talk: each idea is drawn once, in the sentence it was said in, and shown', async () => {
  const log = [], l = new Living(new MotionEngine(), { name: 'n', meaning: meaning(log) }); feel(l, 'responding'); l.hear({ type: 'said', turn: 1, text: 'What does the house need?', final: true }); await run(l, 3);
  l.hear({ type: 'reply', turn: 1, text: 'The house needs the key. Without the key the house stays shut.', from: 0 }); await run(l, 12);
  const drew = log.filter((b) => b.idea).map((b) => b.idea.toLowerCase()); assert.deepEqual([...new Set(drew)].sort(), drew.slice().sort()); assert.ok(drew.includes('house') && drew.includes('key') && drew.length <= 3, drew.join()); for (const b of log.filter((q) => q.idea)) assert.ok(b.text.includes(b.idea) && b.text.length <= 320);
  assert.ok(l.sketches.size >= 2 && l.stage.things.length && l.engine.skin.things.length); assert.ok(!/house|key/i.test(JSON.stringify([l.stats(), l.account(), l.showing()])), 'the words stay out of what is reported');
  l.hear({ type: 'forget' }); assert.ok(!l.sketches.size); await run(l, 8); assert.equal(l.stage.things.length, 0);
});
await test('unpaired, nothing of it is left: not the idea, not the drawing, not the scene', async () => {
  for (const how of ['forget', 'event', 'event, body off']) { const l = new Living(new MotionEngine(), { name: 'n', meaning: meaning([]) }); feel(l, 'reasoning', { priority: 'foreground', taskId: 't', label: 'What about the house?' }); l.hear({ type: 'said', turn: 1, text: 'What about the house?', final: true }); await run(l, 4); assert.ok(l.asked?.key === 'house' && l.stage.things.length);
    if (how === 'event, body off') l.on = false; if (how === 'forget') l.forget(); else l.hear({ type: 'forget' }); const left = JSON.stringify([l.asked, l.scene, [...l.sketches], l.stage.d, l.stage.things.map((q) => [q.id, q.key, q.next]), l.talk.wish, l.talk.said, [...l.talk.tried], [...l.talk.ctx.ideas]]); assert.ok(!/house/.test(left), left); if (l.on) { await run(l, 3); assert.ok(!/house/.test(JSON.stringify([l.scene, l.stage.things.map((q) => q.id)]))); } }
});
await test('a drawing that comes late does not make the old idea the new question', async () => {
  let give = null; const l = new Living(new MotionEngine(), { name: 'n', meaning: (b) => (b.idea === 'house' ? new Promise((r) => { give = r; }) : Promise.resolve(null)) }); feel(l, 'reasoning', { priority: 'foreground', taskId: 't' }); l.hear({ type: 'said', turn: 1, text: 'What about the house?', final: true }); await run(l, 3); assert.ok(give); l.hear({ type: 'said', turn: 2, text: 'What about the key?', final: true }); await run(l, 1); give({ status: 'ok', line: HOUSE }); await run(l, 1); assert.notEqual(l.asked?.key, 'house');
});
await test('without a model, or with nonsense from it, it goes on with what was measured', async () => {
  for (const bad of [null, async () => { throw new Error('x'); }, async () => ({ status: 'ok', line: '<svg onload=x>' }), async () => ({ status: 'ok', line: 7 }), async () => 'x']) { const l = new Living(new MotionEngine(), { name: 'n', meaning: bad }); feel(l, 'responding'); l.hear({ type: 'reply', turn: 1, text: 'The house needs the key. The key opens the house.', from: 0 }); await run(l, 8); assert.ok(l.on && !l.failures && l.stage && !l.sketches.size); for (const t of l.engine.skin.things ?? []) assert.ok(/^[MLQaZ0-9. -]+$/.test(t.d), t.d.slice(0, 40)); }
});
await test('a fault in what is shown costs that and not the body', async () => { const l = new Living(new MotionEngine(), { name: 'n', meaning: meaning([]) }); l.hear({ type: 'reply', turn: 1, text: 'The house needs the key.', from: 0 }); await run(l, 7); assert.ok(l.stage.things.length); l.stage.tick = () => { throw new Error('x'); }; await run(l, 4); assert.ok(l.on && !l.failures && !l.stage && l.engine.skin.body && !l.engine.skin.things); });
await test('an action word of a request is not a thing', async () => { const log = [], l = new Living(new MotionEngine(), { name: 'n', meaning: meaning(log) }); feel(l, 'searching', { priority: 'foreground', taskId: 't' }); l.hear({ type: 'said', turn: 1, text: 'Find the house by the river', final: true }); await run(l, 4); assert.deepEqual(log.filter((b) => b.idea).map((b) => b.idea), ['house']); });
await test('without the stage the body is the earlier one, number for number', () => { const film = (o) => { const l = new Living(new MotionEngine(), { name: 'n', ...o }); feel(l, 'idle'); const out = []; for (let i = 0; i < 600; i++) { l.frame(1 / 60); if (i % 50 === 0) out.push(l.engine.skin.body); } return out; }; assert.deepEqual(film({}), film({ without: ['stage'] })); });
await test('an hour of fast talk and work: bounded, sound, nothing piles up', async () => {
  const l = new Living(new MotionEngine(), { name: 'n', meaning: meaning([], Object.fromEntries(['river', 'king', 'bread', 'engine', 'storm', 'letter', 'garden'].map((k, i) => [k, [HOUSE, KEY, CUP][i % 3]]))) }), w = ['river', 'king', 'bread', 'engine', 'storm', 'letter', 'garden'], v = ['rules', 'fights', 'is inside', 'needs', 'becomes', 'is like'], a = ['searching', 'reading', 'planning', 'executing', 'responding', 'idle', 'verifying', 'consolidating']; let most = 0, paths = 0, faces = 0;
  for (let s = 0; s < 1200; s++) { if (s % 3 === 0) l.hear({ type: s % 2 ? 'said' : 'reply', turn: s, text: `The ${w[s * 5 % 7]} ${v[s * 3 % 6]} the ${w[(s * 5 + 3) % 7]}.`, final: true, from: 0 }); if (s % 7 === 0) feel(l, a[(s / 7) % 8], { taskId: s % 2 ? `t${s}` : null, priority: 'foreground', intensity: (s % 10) / 10 }); if (s % 50 === 0) l.events([{ type: 'task.finished', task: `t${s}` }]); for (let f = 0; f < 20; f++) l.frame(1 / 20); await flush(); most = Math.max(most, l.stage.things.length); const k = l.engine.skin, turn = Math.sign(k.loops.reduce((m, q) => (Math.abs(q.area) > Math.abs(m) ? q.area : m), 0)); for (const q of k.loops) if (Math.sign(q.area) !== turn && Math.abs(q.area) > 25) { const x = q.pts.map((p) => p[0]), y = q.pts.map((p) => p[1]), mx = (Math.min(...x) + Math.max(...x)) / 2; if (Math.min(...y) > k.face[1] + 1 && Math.abs(mx - k.face[0]) < 8) faces++; } paths = Math.max(paths, l.engine.skin.things?.length ?? 0); }
  assert.ok(l.on && !l.failures && l.stage, l.fault); assert.ok(faces <= 6, `an opening under the eyes in ${faces} of 1200 moments`); assert.ok(most <= S.MOST_THINGS + 3 && paths <= S.MOST_PATHS && l.sketches.size <= 16, `${most} ${paths} ${l.sketches.size}`);
});
await test('a way has exactly the stages that were reported, and past what can be told apart it claims no number', () => {
  const marks = (of, at) => { const d = I.imagine(world({ activity: 'planning', working: true, step: { index: at, of } })).d, w = scene(d, 3).st.thing('~way').parts.filter((q) => !q.gone); return [w.length - 1, w.filter((q) => q.full).length, w.findIndex((q) => q.tells)]; };
  for (const [of, at] of [[1, 1], [2, 1], [4, 2], [7, 7], [10, 8]]) assert.deepEqual(marks(of, at), [of, at - 1, at], `${at} of ${of}`);
  const x = (of, at) => { const w = O.way(of, at).parts.find((q) => q.tells).pts; let m = 0; for (let k = 0; k < w.length; k += 2) m += w[k]; return m / (w.length / 2) + 0.5; };
  assert.equal(marks(30, 9)[0], 3); for (const [of, at] of [[12, 3], [30, 9], [40, 39]]) assert.ok(Math.abs(x(of, at) - Math.min(0.92, (at - 1) / (of - 1))) < 0.06, `${at} of ${of} at ${x(of, at)}`);
  const none = I.imagine(world({ activity: 'planning', working: true })).d, { st } = scene(none, 3); assert.ok(st.thing('~way').parts.every((q) => !q.full && !q.tells) && st.limbs.every((l) => l.e < 0.05), 'no stage is reported, and one is pointed at');
});
await test('one part of one thing has the colour, and no other', () => {
  for (const on of ['subject', 'other']) { const { things } = scene(D({ verb: 'relate', relation: 'with', subject: thing('house'), other: thing('key'), emphasis: { role: 'inform', on } }), 5); assert.equal(things.filter((q) => q.role).length, 1, on); }
  assert.equal(scene(D({ verb: 'present', subject: thing('house') }), 4).things.filter((q) => q.role).length, 0);
});
await test('a scene stands its time, a small figure takes none, and a drawing that comes after forgetting is dropped', async () => {
  const l = new Living(new MotionEngine(), { name: 'n', meaning: meaning([]) }); feel(l, 'responding'); let kinds = [], was = null, t = 0;
  for (let i = 0; i < 12; i++) { if (i % 3 === 0) l.hear({ type: 'reply', turn: i, text: ['The house needs the key.', 'The key is inside the house.'][(i / 3) % 2], from: 0 }); for (let f = 0; f < 120; f++) { l.frame(1 / 60); t++; const k = l.scene && `${l.scene.kind} ${l.scene.about} ${l.scene.verb}`; if (k !== was) { kinds.push(t / 60); was = k; } } await flush(); }
  const gaps = kinds.slice(1).map((x, i) => x - kinds[i]); assert.ok(kinds.length > 2 && gaps.filter((g) => g < 0.45).length === 0 && gaps.filter((g) => g < 1.5).length <= 2, gaps.map((g) => g.toFixed(1)).join());
  const tiny = I.imagine(world({ axes: { connection: 0.1, hierarchy: 0.1, cycle: 0.9, opposition: 0.1, growth: 0.1, convergence: 0.1, dispersion: 0.1, flow: 0.1, containment: 0.1, sequence: 0.1, precision: 0.1, depth: 0.1 }, small: true, compact: true })); assert.ok(!tiny.pose && !tiny.d.subject, tiny.kind);
  let give = null; const m = new Living(new MotionEngine(), { name: 'n', meaning: (q) => (q.idea ? new Promise((r) => { give = r; }) : Promise.resolve(null)) }); feel(m, 'responding'); m.hear({ type: 'reply', turn: 1, text: 'The house needs the key.', from: 0 }); await run(m, 5); assert.ok(give); m.hear({ type: 'forget' }); give({ status: 'ok', line: HOUSE }); await run(m, 1); assert.equal(m.sketches.size, 0);
});
await test('a correction keeps what it does not touch, even while the old reading is taken back', async () => {
  const l = new Living(new MotionEngine(), { name: 'n', meaning: meaning([], { king: CUP }) }); feel(l, 'responding');
  l.hear({ type: 'said', turn: 1, text: 'What does the house need?', final: true }); await run(l, 2); l.hear({ type: 'reply', turn: 1, text: 'The house needs the key. Without the key the house stays shut.', from: 0 }); await run(l, 18); const id = l.stage.thing('house')?.n; assert.ok(id !== undefined);
  l.hear({ type: 'said', turn: 2, text: 'No, that is wrong: the house needs the king, not the key.', final: true }); await run(l, 2); l.hear({ type: 'reply', turn: 2, text: 'You are right. The house needs the king, and the king rules the house.', from: 0 }); await run(l, 8);
  assert.equal(l.stage.thing('house')?.n, id, 'the house was made again'); assert.ok(!l.stage.thing('key') || l.stage.thing('key').leaving); assert.ok(l.stage.thing('king'));
});
await test('a very long gap between two words costs nothing', async () => {
  const l = new Living(new MotionEngine(), { name: 'n', meaning: meaning([]) }); feel(l, 'responding'); l.hear({ type: 'reply', turn: 1, text: `The house rises${'\t'.repeat(50000)}and the${'\u00a0'.repeat(50000)}key falls. `.repeat(3), from: 0 });
  const t = performance.now(); await run(l, 4); assert.ok(performance.now() - t < 900, `${performance.now() - t} ms`);
});
await test('what was just said of two ideas is shown, drawings or not, and the next such sentence after it', async () => {
  const l = new Living(new MotionEngine(), { name: 'n', meaning: async () => null }); feel(l, 'responding'); const seen = async (r, s) => { for (let t = 0; t < s; t += 0.5) { await run(l, 0.5); if (l.stage.d.relation === r || (l.scene?.kind === 'parts' && l.talk.form.says().relations.includes(r))) return true; } return false; };
  for (const [text, r] of [['The king rules the country.', 'over'], ['The country needs the river.', 'needs'], ['The fish is inside the river.', 'in']]) { l.hear({ type: 'reply', turn: r, text, from: 0 }); assert.ok(await seen(r, 8), `${r}: ${JSON.stringify(l.scene)}`); }
});
await test('what it works with stays in its hand: the same work is never moved to the other side', async () => {
  for (const activity of ['reading', 'searching', 'planning', 'verifying', 'executing']) for (const name of ['a', 'b', 'c']) { const l = new Living(new MotionEngine(), { name }); feel(l, 'reasoning', { priority: 'foreground', taskId: 't' }); await run(l, 1); feel(l, activity, { priority: 'foreground', taskId: 't' }); await run(l, 2); const side = l.stage.d.side, kind = l.scene?.kind; for (let i = 0; i < 24; i++) { await run(l, 0.5); assert.ok(l.scene?.kind === kind && l.stage.d.side === side, `${activity} ${name} after ${2 + i / 2} s`); } }
});
await test('a thing takes its form as soon as the drawing is there, and keeps its place while it does', async () => {
  let give = null; const l = new Living(new MotionEngine(), { name: 'n', meaning: (q) => (q.idea ? new Promise((r) => { give = r; }) : Promise.resolve(null)) }); feel(l, 'reasoning', { priority: 'foreground', taskId: 't' }); l.hear({ type: 'said', turn: 1, text: 'What about the house?', final: true });
  for (let i = 0; i < 40 && !give; i++) await run(l, 0.1); const q = l.stage.thing('house'), at = l.scened, n = q.n; assert.ok(give && q, 'nothing stands yet'); give({ status: 'ok', line: HOUSE }); await run(l, 1.3);
  assert.ok(l.scened > at + 1.2, 'the scene began again'); const now = l.stage.thing('house'); assert.equal(now.n, n); assert.equal(now.parts.filter((p) => !p.gone).length, 3);
});
await test('words that were taken back are not held up any longer', async () => {
  for (const back of [{ type: 'unsaid', turn: 1 }]) { const l = new Living(new MotionEngine(), { name: 'n', meaning: meaning([]) }); feel(l, 'responding'); l.hear({ type: 'said', turn: 1, text: 'The house needs the key.', final: true }); await run(l, 4); assert.ok(l.stage.thing('house')); l.hear(back); await run(l, 0.8); assert.ok(l.stage.things.every((q) => q.leaving), JSON.stringify(l.stage.d)); }
});
await test('a relation that was just stated goes before a figure of the whole sentence, and before what stands', () => {
  const axes = Object.fromEntries(['connection', 'hierarchy', 'cycle', 'opposition', 'growth', 'convergence', 'dispersion', 'flow', 'containment', 'sequence', 'precision', 'depth'].map((k) => [k, k === 'cycle' ? 0.95 : 0.05]));
  for (const kind of S.RELATED) { const w = world({ links: link(kind, 0.62), axes, sketches: null }); assert.equal(I.imagine(w).kind, 'two', kind); assert.equal(I.imagine(w, { kind: 'one', about: 'house', verb: 'present', side: 1, n: 3, age: 6, told: null, past: ['two', 'one'] }).kind, 'two', kind); }
});
await test('a tool stays on its side when a subject comes to it', async () => {
  for (const name of ['a', 'b', 'c', 'd']) { const l = new Living(new MotionEngine(), { name, meaning: meaning([]) }); feel(l, 'verifying', { priority: 'foreground', taskId: 't' }); await run(l, 4); const side = l.stage.d.side; l.hear({ type: 'reply', turn: 1, text: 'The house is old and the house is big.', from: 0 }); for (let i = 0; i < 16; i++) { await run(l, 0.5); if (l.stage.d.tool === 'lens') assert.equal(l.stage.d.side, side, `${name} at ${4 + i / 2} s`); } }
});
await test('on a long way the mark under way stands clear of both ends', () => {
  const box = (q) => { const x = []; for (let k = 0; k < q.pts.length; k += 2) x.push(q.pts[k]); return [Math.min(...x), Math.max(...x)]; };
  for (const [of, at] of [[11, 1], [11, 11], [30, 1], [30, 15], [30, 30], [99, 2]]) { const m = O.way(of, at).parts.slice(1); assert.equal(m.length, 3); const now = box(m[1]); assert.ok(box(m[0])[1] < now[0] && now[1] < box(m[2])[0], `${at} of ${of}`); assert.ok(m.every((q) => !q.full)); }
});
await test('a fault in drawing the things costs the things, not the body', async () => {
  const l = new Living(new MotionEngine(), { name: 'n', meaning: meaning([]) }); feel(l, 'reading', { priority: 'foreground', taskId: 't' }); await run(l, 2); l.stage.draw = () => { throw new Error('x'); }; await run(l, 1); assert.ok(l.on && l.engine.skin?.body && !l.failures && !l.stage);
});
console.log(`expressive_check: ok (${n})`);
