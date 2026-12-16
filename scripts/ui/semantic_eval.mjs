// Does the silent shape say how the ideas stand? (docs/presence/SEMANTIC_FORM.md §Evidence)
//   node scripts/ui/semantic_eval.mjs --fixtures FILE --replies FILE [--before WEB_DIR] [--seeds 2] [--python PYTHON]
//        [--arms before,after,off,nomodel,words]   (told: the meant relation given, so only the shape is tested)
// Every arm gets the same exchange on the same clock: one neutral question about two ideas, then a reply that puts them
// to each other in one of eight ways, with the same activity throughout. Only filled outlines and the eyes' place are
// kept, and the decoder does not get the eyes (`with_eyes` does). The models answer what each version itself asks
// (scripts/presence/meaning_pipe.py; recorded in --replies): every version has the older composition made from the reply,
// its best case, and the newer one relates only the ideas it found. A decoder learns the outlines of all idea pairs but one and names the relation on the one left out, so it can
// use neither the topic nor how much the body moves. The sentences of one relation may share
// phrases across pairs, and the version without meaning shows what the older expressions make of that. Prints one JSON object.
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import { spawn } from 'node:child_process';
import { pathToFileURL } from 'node:url';
const arg = (n, d) => { const i = process.argv.indexOf(n); return i < 0 ? d : process.argv[i + 1]; };
const NOW = path.resolve('src/neuroscifi/presence/web'), F = JSON.parse(fs.readFileSync(arg('--fixtures'))), SEEDS = +arg('--seeds', 2);
const KINDS = ['in', 'needs', 'against', 'then', 'over', 'like', 'with', 'apart'], STEP = 1 / 60, G = 44;
const mean = (a) => a.reduce((s, v) => s + v, 0) / (a.length || 1), r3 = (v) => +v.toFixed(3);
const load = async (dir) => { const at = (f) => import(new URL(f, pathToFileURL(dir + '/'))); return { ...(await at('living.mjs')), ...(await at('motion.mjs')) }; };
const FILE = arg('--replies'), replies = fs.existsSync(FILE) ? JSON.parse(fs.readFileSync(FILE)) : {}; let pipe = null, lines = null, turn = Promise.resolve(), open = 0;
const ask = (body) => { const key = JSON.stringify(body); open++; const r = turn.then(async () => {
  if (!(key in replies)) { if (!arg('--python')) throw new Error(`no recorded reply for ${key}`); if (!pipe) { pipe = spawn(arg('--python'), ['scripts/presence/meaning_pipe.py'], { stdio: ['pipe', 'pipe', 'inherit'], env: { ...process.env, PYTHONPATH: 'src' } }); lines = readline.createInterface({ input: pipe.stdout })[Symbol.asyncIterator](); }
    pipe.stdin.write(`${key}\n`); const l = await lines.next(); if (l.done) throw new Error('the models stopped answering'); replies[key] = JSON.parse(l.value); } return replies[key]; }); turn = r.catch(() => {}); return r.finally(() => { open--; }); };
const ARMS = { before: { dir: arg('--before'), opts: {} }, after: { dir: NOW, opts: {} }, off: { dir: NOW, opts: { without: ['meaning'] } }, words: { dir: NOW, opts: {}, source: 'words', model: false }, nomodel: { dir: NOW, opts: {}, model: false }, told: { dir: NOW, opts: {}, told: true } };   // told: the relation given as meant, so only the shape is tested

// what can be seen of one moment: the filled outline, as numbers that do not depend on its place
function look(skin) {
  const g = new Uint8Array(G * G), edges = skin.loops.flatMap(({ pts }) => pts.map((p, i) => [p, pts[(i + 1) % pts.length]]));
  for (let y = 0; y < G; y++) { const py = (y + 0.5) * 100 / G, xs = []; for (const [a, b] of edges) if ((a[1] > py) !== (b[1] > py)) xs.push(a[0] + (py - a[1]) * (b[0] - a[0]) / (b[1] - a[1])); xs.sort((a, b) => a - b); for (let k = 0; k + 1 < xs.length; k += 2) for (let x = Math.max(0, Math.ceil(xs[k] * G / 100 - 0.5)); x < Math.min(G, xs[k + 1] * G / 100 - 0.5); x++) g[y * G + x] = 1; }
  let n = 0, mx = 0, my = 0; for (let k = 0; k < g.length; k++) if (g[k]) { n++; mx += k % G; my += Math.floor(k / G); } mx /= n; my /= n;
  let xx = 0, yy = 0, xy = 0, sx = 0, sy = 0; const at = []; for (let k = 0; k < g.length; k++) if (g[k]) { const x = k % G - mx, y = Math.floor(k / G) - my; xx += x * x; yy += y * y; xy += x * y; sx += x ** 3; sy += y ** 3; at.push([x, y]); }
  xx /= n; yy /= n; xy /= n; const d = Math.sqrt((xx - yy) ** 2 + 4 * xy * xy), l1 = (xx + yy + d) / 2, l2 = (xx + yy - d) / 2, th = 0.5 * Math.atan2(2 * xy, xx - yy), el = Math.sqrt(l1 / l2) - 1;
  const bins = new Float64Array(12), long = 2.1 * Math.sqrt(l1); for (const [x, y] of at) { const u = (x * Math.cos(th) + y * Math.sin(th)) / long; const b = Math.floor((u + 1) * 6); if (b >= 0 && b < 12) bins[b]++; }
  const mid = Math.min(...bins.slice(4, 8)), top = Math.max(...bins), cut = 4 + [...bins.slice(4, 8)].indexOf(mid), left = bins.slice(0, cut).reduce((a, b) => a + b, 0) / n, R = Math.sqrt(n / Math.PI);
  let len = 0; for (const [a, b] of edges) len += Math.hypot(a[0] - b[0], a[1] - b[1]);
  const outer = skin.loops.filter((l) => l.area < 0).length, holes = skin.loops.filter((l) => l.area > 0), hole = holes.reduce((s, l) => s + l.area, 0);
  const ex = skin.face[0] * G / 100 - mx, ey = skin.face[1] * G / 100 - my;
  return { grid: g, f: [outer - 1, Math.min(1, holes.length), hole / 300, el, el * Math.cos(2 * th), el * Math.sin(2 * th), 1 - mid / top, Math.abs(left - 0.5), Math.cbrt(sx / n) / R, Math.cbrt(sy / n) / R, len / 190, ex / R, ey / R, R / 14] };
}
async function play(M, arm, item, seed) {
  const id = `${item.id}:${seed}`, engine = new M.MotionEngine(), src = arm.source ?? 'meaning', text = F.question.replace('{a}', item.a).replace('{b}', item.b);
  const none = { status: 'unavailable' }, meaning = async (b) => { if (arm.told && b.ideas) return { status: 'ok', links: [{ a: item.a, kind: item.kind, b: item.b }] }; if (b.ideas && arm.model === false) return none; if (b.texts && src === 'words') { const r = b.texts.map((t) => F.clauses[t]?.words); return r.every((x) => x?.status === 'ok') ? { status: 'ok', source: 'words', readings: r.map((x) => x.readings[0]) } : none; } return ask(b); };
  const L = new M.Living(engine, { name: `neuro${seed}`, ask: async (t, m, deep) => { if (deep && arm.model === false) return none; const r = await ask({ question: item.text }); return deep ? r.expression : r.reading; }, meaning, ...arm.opts }); L.deliberate = true; let sim = 0; if (L.talk) L.talk.clock = () => sim * 1000;      // as presence.mjs sets it; the clock of the play, not of the models
  const intent = (activity, o = {}) => ({ activity, concept: activity, priority: 'communication', intensity: 0.4, condition: [], others: [], taskId: id, label: item.text, ...o });
  const steps = []; let last = null, jump = 0, cost = 0, frames = 0; const run = async (s) => { for (let i = 0; i < s * 60; i++) { const t0 = performance.now(); L.frame(STEP); sim += STEP; cost += performance.now() - t0; frames++; if (i % 6 === 0) { do await new Promise((r) => setImmediate(r)); while (open); const v = look(engine.skin); if (last) { let a = 0, u = 0; for (let k = 0; k < v.grid.length; k++) { a += v.grid[k] & last.grid[k]; u += v.grid[k] | last.grid[k]; } jump = Math.max(jump, 1 - a / u); } last = v; steps.push(v); } } };
  L.feel(intent('resting', { priority: 'idle', taskId: null })); await run(2);
  L.feel(intent('interpreting')); L.hear?.({ type: 'said', turn: 1, text, final: true }); L.events([{ type: 'task.accepted', task: id }]); await run(4);
  const asked = steps.at(-1);
  L.feel(intent('responding')); L.hear?.({ type: 'reply', turn: 1, text: item.text, from: 0, voice: false, task: null }); await run(16);
  const seen = steps.slice(-80); if (!L.on || L.failures) throw new Error(`${id}: ${L.fault}`);
  return { item, seed, f: seen[0].f.map((_, k) => mean(seen.map((s) => s.f[k]))), grid: seen.at(-1).grid, asked: asked.grid, jump, cost: cost / frames };
}
const apart = (a, b) => { let i = 0, u = 0; for (let k = 0; k < a.length; k++) { i += a[k] & b[k]; u += a[k] | b[k]; } return 1 - i / u; };
function scale(rows) { const m = rows[0].f.map((_, k) => mean(rows.map((r) => r.f[k]))), s = m.map((v, k) => Math.sqrt(mean(rows.map((r) => (r.f[k] - v) ** 2))) || 1); return (f) => f.map((v, k) => (v - m[k]) / s[k]); }
const far = (a, b) => a.reduce((s, v, k) => s + (v - b[k]) ** 2, 0);
function decode(runs) {
  const pairs = [...new Set(runs.map((r) => r.item.pair))], hits = [], table = {};
  for (const out of pairs) {
    const learn = runs.filter((r) => r.item.pair !== out), z = scale(learn), c = KINDS.map((k) => { const q = learn.filter((r) => r.item.kind === k).map((r) => z(r.f)); return q[0].map((_, j) => mean(q.map((v) => v[j]))); });
    // nine nearest neighbours and the nearest middle, half each: the relations have more than one valid shape
    for (const r of runs.filter((x) => x.item.pair === out)) { const v = z(r.f), near = learn.map((q) => [far(v, z(q.f)), q.item.kind]).sort((a, b) => a[0] - b[0]).slice(0, 9), score = KINDS.map((k, j) => near.filter((n) => n[1] === k).length / 9 - 0.06 * far(v, c[j])); const got = KINDS[score.indexOf(Math.max(...score))]; hits.push([out, got === r.item.kind ? 1 : 0]); (table[r.item.kind] ??= {})[got] = (table[r.item.kind][got] ?? 0) + 1; }
  }
  const by = pairs.map((p) => mean(hits.filter((h) => h[0] === p).map((h) => h[1]))), boot = Array.from({ length: 4000 }, (_, i) => mean(by.map((_, k) => by[Math.floor(rnd(i * 31 + k) * by.length)]))).sort((a, b) => a - b);
  return { by: by.map(r3), right: r3(mean(by)), interval: [r3(boot[100]), r3(boot[3900])], chance: 0.125, table };
}
const rnd = (n) => { const x = Math.sin(n * 12.9898 + 4.1) * 43758.5453; return x - Math.floor(x); };
const out = { fixtures: F.split, texts: F.items.length, seeds: SEEDS, arms: {} };
for (const name of arg('--arms', 'before,after,off,nomodel,words').split(',')) {
  const arm = ARMS[name]; if (!arm?.dir) continue;
  const M = await load(arm.dir), runs = []; for (const item of F.items) for (let s = 0; s < SEEDS; s++) runs.push(await play(M, arm, item, s));
  const z = scale(runs), d = (a, b) => Math.sqrt(far(z(a.f), z(b.f))); let win = 0, all = 0; const again = [], other = [];
  for (const a of runs) for (const b of runs) if (a.item.pair === b.item.pair && a.seed === b.seed) { if (a.item.kind === b.item.kind && a.item.way < b.item.way) for (const c of runs) if (c.item.pair === a.item.pair && c.seed === a.seed && c.item.way === 1 && c.item.kind !== a.item.kind) { all++; if (d(a, b) < d(a, c)) win++; } }
  for (const a of runs) for (const b of runs) if (a !== b && a.item.kind === b.item.kind && a.item.way === b.item.way) { if (a.item.id === b.item.id && a.seed < b.seed) again.push(apart(a.grid, b.grid)); else if (a.item.pair < b.item.pair && a.seed === b.seed) other.push(apart(a.grid, b.grid)); }
  out.arms[name] = { relation_named: decode(runs.map((r) => ({ ...r, f: r.f.filter((_, k) => k !== 11 && k !== 12) }))), with_eyes: decode(runs).right, other_wording_nearer_than_other_relation: { right: r3(win / all), chance: 0.5 }, change_question_to_reply: r3(mean(runs.map((r) => apart(r.asked, r.grid)))),
    same_text_other_self: r3(mean(again)), same_relation_other_ideas: r3(mean(other)), nearly_equal_shapes: r3(other.filter((v) => v < 0.06).length / other.length), largest_change_in_a_tenth: r3(Math.max(...runs.map((r) => r.jump))), ms_a_frame: r3(mean(runs.map((r) => r.cost))) };
}
if (out.arms.before && out.arms.after) {   // the same ten pairs of ideas in both: the difference, pair by pair
  const d = out.arms.after.relation_named.by.map((v, i) => v - out.arms.before.relation_named.by[i]), m = mean(d), e = { 4: 3.182, 10: 2.262 }[d.length] * Math.sqrt(d.reduce((s, v) => s + (v - m) ** 2, 0) / (d.length - 1) / d.length); out.gain = { right: r3(m), interval: [r3(m - e), r3(m + e)], of: 'Student, over pairs of ideas' };
}
pipe?.stdin.end(); fs.writeFileSync(FILE, JSON.stringify(replies)); console.log(JSON.stringify(out, null, 1));
