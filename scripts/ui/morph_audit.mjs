// Long runs and interventions on the living body, without a browser (docs/presence/MORPHOGENESIS_REVIEW.md):
//   node scripts/ui/morph_audit.mjs [--web DIR] [--pairs FILE]     prints one JSON object
// FILE: [{ a, b, ra, rb }], two wordings of one question and their readings by the embedding model.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const arg = (n, d) => { const i = process.argv.indexOf(n); return i < 0 ? d : process.argv[i + 1]; };
const W = pathToFileURL(path.resolve(arg('--web', 'src/neuroscifi/presence/web')) + '/');
const load = (f) => import(new URL(f, W));
const { Living } = await load('living.mjs'), { Organism, STEP } = await load('organism.mjs'), { Nerve } = await load('nerve.mjs'), X = await load('expression.mjs');
const { MotionEngine } = await load('motion.mjs'), { plan } = await load('planner.mjs'), { rng } = await load('morphology.mjs');
const out = {}, r3 = (v) => +v.toFixed(3), mean = (a) => a.reduce((s, v) => s + v, 0) / a.length;
const intent = (activity, o = {}) => ({ activity, concept: activity, priority: 'foreground', intensity: 0.5, condition: [], others: [], taskId: 't1', label: 'How are the parts connected?', ...o });
const G = 32;
const raster = (b) => { const g = new Uint8Array(G * G); for (let y = 0; y < G; y++) for (let x = 0; x < G; x++) { const px = (x + 0.5) * 100 / G, py = (y + 0.5) * 100 / G; let s = 0;
  for (let i = 0; 3 * i < b.cells.length; i++) { const R = b.cells[3 * i + 2] * 2.55, q = 1 - ((px - b.cells[3 * i]) ** 2 + (py - b.cells[3 * i + 1]) ** 2) / (R * R); if (q > 0) s += q * q * q; } g[y * G + x] = s > 0.35 ? 1 : 0; } return g; };
const apart = (a, b) => { let i = 0, m = 0, n = 0; for (let k = 0; k < a.length; k++) { i += a[k] & b[k]; m += a[k]; n += b[k]; } return 1 - i / Math.max(m, n, 1); };
const WORK = ['searching', 'reading', 'comparing', 'reasoning', 'executing', 'learning', 'responding', 'planning', 'verifying'];

{ // A5: one simulated hour of mixed, contradictory and malformed events
  const r = rng(11), e = new MotionEngine(), box = new Map(), store = { getItem: (k) => box.get(k) ?? null, setItem: (k, v) => box.set(k, v), removeItem: (k) => box.delete(k) };
  let replies = 0; const ask = (t, m, deep) => { const k = r(); replies++; if (k < 0.2) return Promise.reject(new Error('down')); if (k < 0.35) return Promise.resolve({ status: 'ok', reading: { source: 'meaning', axes: { cycle: 'x' } }, expression: { schema: 'no' } });
    const reading = { ...X.readWording(`${t}${m}`), source: 'meaning' }; return Promise.resolve(deep ? { status: 'ok', expression: X.compose(reading, { seed: replies }) } : { status: 'ok', reading }); };
  const l = new Living(e, { ask, store }); l.deliberate = true; const speed = [], area = [], sizes = { expr: 0, past: 0, readings: 0, told: 0, tries: 0 }; let top = 0, jump = 0, before = null, skins = 0, frames = 0;
  for (let s = 0; s < 3600; s++) {
    if (r() < 0.25) { const k = r(), bad = [NaN, -5, 1e9, 'x', null, undefined][Math.floor(r() * 6)];
      const i = intent(WORK[Math.floor(r() * WORK.length)], { taskId: `t${Math.floor(r() * 400)}`, intensity: k < 0.1 ? bad : r(), condition: r() < 0.15 ? ['awaiting_permission'] : r() < 0.1 ? ['error', 'network_degraded'] : [], others: r() < 0.4 ? [{ activity: WORK[Math.floor(r() * 9)], priority: r() < 0.5 ? 'background' : 'foreground', confidence: r() < 0.1 ? bad : r() }] : [], label: r() < 0.15 ? null : `question ${s}` });
      l.feel(r() < 0.1 ? null : r() < 0.2 ? intent('idle', { taskId: null }) : i, { evidence: k < 0.1 ? { breadth: bad, conflict: bad, support: bad } : { breadth: r(), conflict: r(), support: r() }, typing: r() < 0.2, scene: plan(i) });
      l.events([{ type: ['task.accepted', 'task.finished', 'task.failed', 'stage.advanced', 'nonsense'][Math.floor(r() * 5)], task: l.lead }]); }
    if (s % 600 === 599) l.keep();
    const fps = [60, 30, 144, 7][Math.floor(r() * 4)];
    for (let f = 0; f < fps; f++) { l.frame(1 / fps); frames++; if (e.skin) skins++; }
    await 0; await 0; await 0;
    speed.push(l.body.speed); top = Math.max(top, l.body.speed); area.push(Math.abs(e.skin?.loops?.reduce((t, q) => t + q.area, 0) ?? 0));
    for (const [k, v] of [['expr', l.body.expr.length], ['past', l.body.past.length], ['readings', l.readings.size], ['told', l.told.size], ['tries', l.tries.size]]) sizes[k] = Math.max(sizes[k], v);
  }
  const rest = new Organism(), n = new Nerve(), e2 = new MotionEngine(); n.feel(intent('idle', { taskId: null })); for (let i = 0; i < 900; i++) rest.advance(STEP, n, e2); const a0 = Math.abs(rest.draw(n, e2, { step: 2.3, inner: true }).loops.reduce((t, q) => t + q.area, 0)), q = [...area].sort((a, b) => a - b);
  out.hour = { on: l.on, failures: l.failures, fault: l.fault ?? null, frames, drawn: r3(skins / frames), top: r3(top), sizes, kept_bytes: box.get('nsf.presence.body')?.length, area_over_rest: [r3(q[0] / a0), r3(q[q.length >> 1] / a0), r3(q[q.length - 1] / a0)], liveliness_last_over_first: r3(mean(speed.slice(-600)) / mean(speed.slice(0, 600))) };
}
{ // A7: thirty minutes at rest
  const b = new Organism(), n = new Nerve(), e = new MotionEngine(), shots = [], line = []; n.feel(intent('idle', { taskId: null }));
  for (let i = 0; i < 1800 * 60; i++) { b.advance(STEP, n, e); if (i % 60 === 0) { b.draw(n, e, { step: 3, inner: false }); shots.push(raster(b)); line.push(Array.from(b.p)); } }
  let same = 0, pairs = 0; for (let i = 0; i < shots.length; i += 3) for (let j = 0; j < i - 5; j += 3) { pairs++; if (apart(shots[i], shots[j]) < 0.02) same++; }
  const m = line[0].map((_, k) => mean(line.map((v) => v[k]))), c = line.map((v) => v.map((x, k) => x - m[k])), corr = (lag) => { let s = 0, t = 0; for (let i = 0; i + lag < c.length; i++) for (let k = 0; k < m.length; k++) { s += c[i][k] * c[i + lag][k]; t += c[i][k] ** 2; } return s / t; };
  let peak = -1, at = 0; for (let lag = 120; lag < 900; lag++) { const v = corr(lag); if (v > peak) { peak = v; at = lag; } }   // a period would stand out here
  out.rest = { pairs, nearly_the_same: r3(same / pairs), corr_5s: r3(corr(5)), corr_30s: r3(corr(30)), corr_120s: r3(corr(120)), recurrence: r3(peak), recurrence_at_s: at };
}
const play = ({ i, opts = {}, warm = 3, seed = 'neuro', express = null, seconds = 12, level = null }) => { const b = new Organism({ seed }), n = new Nerve(), e = new MotionEngine(); n.feel(intent('idle', { taskId: null })); for (let k = 0; k < warm * 60; k++) b.advance(STEP, n, e);
  n.feel(i, opts); if (level !== null) e.level = level; if (express) b.express(express); const t = []; for (let k = 0; k < seconds * 60; k++) { if (level !== null) n.level = level; b.advance(STEP, n, e); if (k % 30 === 0) { b.draw(n, e, { step: 3, inner: false }); t.push({ p: Float64Array.from(b.cells), g: raster(b), speed: b.speed }); } } return t; };
const far = (a, b) => mean(a.map((v, k) => { let s = 0; for (let i = 0; i < 16; i++) s += Math.hypot(v.p[3 * i] - b[k].p[3 * i], v.p[3 * i + 1] - b[k].p[3 * i + 1]); return s / 16; }));
const rank = (v) => { const o = v.map((x, i) => [x, i]).sort((a, b) => a[0] - b[0]), out2 = []; o.forEach(([, i], k) => { out2[i] = k; }); return out2; };
const rho = (a, b) => { const x = rank(a), y = rank(b), mx = mean(x), my = mean(y); return x.reduce((s, v, i) => s + (v - mx) * (y[i] - my), 0) / Math.sqrt(x.reduce((s, v) => s + (v - mx) ** 2, 0) * y.reduce((s, v) => s + (v - my) ** 2, 0)); };
{ // A8: one signal at a time, in steps
  const dose = { 'work rate': (v) => ({ i: intent('reasoning', { intensity: v }) }), 'sources read': (v) => ({ i: intent('reasoning'), opts: { evidence: { breadth: v, conflict: 0, support: 0.5 } } }), disagreement: (v) => ({ i: intent('reasoning'), opts: { evidence: { breadth: 0.5, conflict: v, support: 0.5 } } }),
    support: (v) => ({ i: intent('reasoning'), opts: { evidence: { breadth: 0.5, conflict: 0, support: v } } }), 'second activity': (v) => ({ i: intent('reasoning', { others: [{ activity: 'searching', priority: 'foreground', confidence: v }] }) }), 'voice level': (v) => ({ i: intent('speaking'), level: v }) };
  out.dose = {}; const steps = [0, 0.2, 0.4, 0.6, 0.8, 1]; for (const [k, f] of Object.entries(dose)) { const base = play(f(0)), d = steps.map((v) => far(base, play(f(v)))); out.dose[k] = { distance: d.map(r3), rank_correlation: r3(rho(steps, d)) }; }
  const a = play({ i: intent('reasoning') }); out.dose['unrelated (step, subsystem, detail)'] = r3(far(a, play({ i: intent('reasoning', { step: { index: 3, of: 5 }, subsystem: 'x', detail: 'y' }) })));
}
{ // A10: can the kind of work be told from the body? Nearest mean picture, leave one out, over nine kinds and eight starts
  const test = (without) => { const all = []; WORK.forEach((w, k) => { for (let s = 0; s < 8; s++) all.push([k, play({ i: intent(w), opts: { without }, warm: 2 + s * 5.3, seconds: 14 }).slice(8)]); });
    const M = all.map(([, a]) => all.map(([, b]) => mean(a.map((v, i) => apart(v.g, b[i].g))) + Math.abs(mean(a.map((v) => v.speed)) - mean(b.map((v) => v.speed))) * 0.05)); let hit = 0;
    all.forEach(([k], a) => { const m = WORK.map((_, c) => mean(all.flatMap(([kk], b) => (kk === c && b !== a ? [M[a][b]] : [])))); if (m.indexOf(Math.min(...m)) === k) hit++; }); return r3(hit / all.length); };
  out.told_apart = { connected: test([]), disconnected: test(['activities', 'others', 'intensity', 'evidence', 'expression']), chance: r3(1 / WORK.length) };
}
if (arg('--pairs')) { // A9: two wordings of one question against unrelated questions, at the level of the force fields
  const P = JSON.parse(fs.readFileSync(arg('--pairs'))), vec = (q, n, from) => { const v = Object.fromEntries(Object.keys(X.OPERATORS).map((o) => [o, 0])); for (let s = 0; s < n; s++) for (const o of X.compose(q, { seed: from + s * 7919 }).operators) v[o.op] += o.weight / n; return Object.values(v); };
  const d = (a, b) => Math.hypot(...a.map((x, i) => x - b[i])), score = (n, from = 0) => { const A = P.map((p, i) => vec(p.ra, n, 1 + i + from)), B = P.map((p, i) => vec(p.rb, n, 5e5 + i + from)); let w = 0, t = 0; A.forEach((a, i) => B.forEach((b, j) => { if (i !== j) { t++; if (d(a, B[i]) < d(a, b)) w++; } })); return r3(w / t); };
  const words = (k) => P.map((p) => X.readWording(p[k])), ax = (a, b) => Math.hypot(...X.AXES.map((k) => a.axes[k] - b.axes[k])), raw = (A, B) => { let w = 0, t = 0; A.forEach((a, i) => B.forEach((b, j) => { if (i !== j) { t++; if (ax(a, B[i]) < ax(a, b)) w++; } })); return r3(w / t); };
  out.paraphrase = { pairs: P.length, averaged_over_20_askings: score(20), one_asking: r3(mean(Array.from({ length: 50 }, (_, k) => score(1, k * 7717)))), reading_itself: raw(P.map((p) => p.ra), P.map((p) => p.rb)), wording_only: raw(words('a'), words('b')), chance: 0.5 };
}
console.log(JSON.stringify(out, null, 1));
