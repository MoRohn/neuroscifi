// Does the black outline alone say what the entity is doing or what it is talking about? (docs/presence/EXPRESSIVE_FORM.md §Evidence)
//   node scripts/ui/expressive_measure.mjs --before WEB_DIR [--seeds 2] [--out FILE]
// Three arms on the same clock: the version before, the new figures of the body alone, and all of it (things, limbs,
// deeds). Sixteen situations, each with six different pairs of ideas. Everything seen is filled black: no colour, no
// stroke, no eyes. A decoder that has seen five of the pairs names the situation on the sixth, so the objects themselves
// cannot help it. No model: the drawings are recorded ones. Prints one JSON object.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const arg = (n, d) => { const i = process.argv.indexOf(n); return i < 0 ? d : process.argv[i + 1]; };
const NOW = path.resolve('src/neuroscifi/presence/web'), SEEDS = +arg('--seeds', 2), G = 56, mean = (a) => a.reduce((s, v) => s + v, 0) / (a.length || 1), r3 = (v) => +v.toFixed(3), flush = () => new Promise((r) => setImmediate(r));
const DRAWN = { house: 'wall big box, roof big cone on, door tiny box in', key: 'head small hoop, shaft wide rod beside, tooth tiny rod under', tree: 'crown big ball, trunk tall rod under', kite: 'sail big leaf, tail small wave under', ship: 'hull wide cup, mast tall rod on, sail big cone on', anchor: 'shaft tall rod, ring small hoop on, arm wide cup under',
  candle: 'wax tall box, flame small drop on', storm: 'cloud wide dome, rain small bolt under', clock: 'face big hoop, hand small rod in, base wide box under', tower: 'wall tall box, roof small cone on', apple: 'fruit big ball, stem tiny rod on, leaf small leaf beside', snail: 'shell big coil, body wide leaf under' };
const PAIRS = [['house', 'key'], ['tree', 'kite'], ['ship', 'anchor'], ['candle', 'storm'], ['clock', 'tower'], ['apple', 'snail']];
const SAY = { in: (a, b) => `The ${a} sits inside the ${b}. The ${b} shelters the ${a}.`, needs: (a, b) => `The ${a} needs the ${b}. Without the ${b} the ${a} falls.`, against: (a, b) => `The ${a} fights the ${b}. The ${b} harms the ${a}.`, then: (a, b) => `The ${a} becomes the ${b}. First there is the ${a}, then it turns into the ${b}.`,
  over: (a, b) => `The ${a} rules the ${b}. The ${a} decides for the ${b}.`, like: (a, b) => `The ${a} is like the ${b}. They are the same kind of thing.`, with: (a, b) => `The ${a} and the ${b} belong together. They help each other.`, apart: (a, b) => `The ${a} has nothing to do with the ${b}. They never meet.` };
const WORK = ['planning', 'searching', 'reading', 'verifying', 'analyzing', 'executing', 'consolidating'];
const SITUATIONS = [...Object.keys(SAY).map((k) => ['says', k]), ...WORK.map((k) => ['works', k]), ['done', 'finished']];
const points = (d) => { const out = []; let m; const re = /([MLQaZ])([^MLQaZ]*)/g; let x = 0, y = 0; while ((m = re.exec(d))) { const n = (m[2].match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number); if (m[1] === 'M' || m[1] === 'L') { [x, y] = n; out.push([x, y]); } else if (m[1] === 'Q') { const [a, b, c, e] = n; for (let i = 1; i <= 4; i++) { const t = i / 4, u = 1 - t; out.push([u * u * x + 2 * u * t * a + t * t * c, u * u * y + 2 * u * t * b + t * t * e]); } x = c; y = e; } } return out; };
// everything that is seen as one black picture on a grid, around its own middle
function picture(skin) {
  const g = new Uint8Array(G * G), at = (x, y) => { const i = Math.round((x + 6) / 2), j = Math.round((y + 6) / 2); if (i >= 0 && j >= 0 && i < G && j < G) g[j * G + i] = 1; };
  const fill = (loops) => { const e = loops.flatMap((p) => p.map((q, i) => [q, p[(i + 1) % p.length]])); for (let j = 0; j < G; j++) { const y = j * 2 - 6 + 0.01, xs = []; for (const [a, b] of e) if ((a[1] > y) !== (b[1] > y)) xs.push(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])); xs.sort((a, b) => a - b); for (let k = 0; k + 1 < xs.length; k += 2) for (let x = xs[k]; x <= xs[k + 1]; x += 1) at(x, y); } };
  fill(skin.loops.map((l) => l.pts)); for (const t of skin.things ?? []) { if (t.alpha < 0.5) continue; const p = points(t.d); if (!t.line && !t.hollow) fill([p]); for (let i = 1; i < p.length; i++) for (let k = 0; k <= 4; k++) at(p[i - 1][0] + (p[i][0] - p[i - 1][0]) * k / 4, p[i - 1][1] + (p[i][1] - p[i - 1][1]) * k / 4); }
  return g;
}
const apart = (a, b) => { let best = 1; for (const flip of [false, true]) { let i = 0, u = 0; for (let y = 0; y < G; y++) for (let x = 0; x < G; x++) { const p = a[y * G + x], q = b[y * G + (flip ? G - 1 - x : x)]; i += p & q; u += p | q; } best = Math.min(best, 1 - i / (u || 1)); } return best; };      // it may stand on either side
async function play(M, opts, [what, kind], [a, b], seed) {
  const meaning = async (q) => (q.idea && DRAWN[q.idea.toLowerCase()] ? { status: 'ok', line: DRAWN[q.idea.toLowerCase()] } : null), l = new M.Living(new M.MotionEngine(), { name: `n${seed}`, meaning, ...opts }), feel = (activity, o = {}) => l.feel({ activity, concept: activity, priority: 'communication', intensity: 0.5, condition: [], others: [], ...o });
  const cost = [], run = async (s) => { for (let i = 0; i < s * 60; i++) { const t = performance.now(); l.frame(1 / 60); cost.push(performance.now() - t); if (i % 6 === 0) await flush(); } };
  feel('listening'); l.hear({ type: 'said', turn: 1, text: `What about the ${a} and the ${b}?`, final: true }); await run(2);
  if (what === 'says') { feel('responding'); l.hear({ type: 'reply', turn: 1, text: SAY[kind](a, b), from: 0 }); await run(9); }
  else { feel(what === 'works' ? kind : 'reasoning', { priority: 'foreground', taskId: 't1', label: `What about the ${a} and the ${b}?`, step: kind === 'planning' ? { index: 2, of: 4 } : null }); l.events([]); await run(6); if (what === 'done') { feel('responding', { taskId: 't1' }); l.events([{ type: 'task.finished', task: 't1' }]); } await run(3); }
  cost.sort((x, y) => x - y); return { name: kind, pair: a, seed, g: picture(l.engine.skin), kind: l.scene?.kind ?? null, p50: cost[cost.length >> 1], p95: cost[Math.floor(cost.length * 0.95)] };
}
const ARMS = { before: [arg('--before'), {}], figures: [NOW, { without: ['things'] }], all: [NOW, {}] }, out = { situations: SITUATIONS.length, pairs: PAIRS.length, seeds: SEEDS, chance: r3(1 / SITUATIONS.length), arms: {} };
for (const [name, [dir, opts]] of Object.entries(ARMS)) {
  if (!dir) continue; const at = (f) => import(new URL(f, pathToFileURL(path.resolve(dir) + '/'))), M = { ...(await at('living.mjs')), ...(await at('motion.mjs')) }, runs = [];
  for (const s of SITUATIONS) for (const p of PAIRS) for (let k = 0; k < SEEDS; k++) runs.push(await play(M, opts, s, p, k));
  const D = runs.map((r) => runs.map((q) => (r === q ? 0 : apart(r.g, q.g)))), hits = {}, by = {}; let same = [], other = [];
  runs.forEach((r, i) => { const near = runs.map((q, j) => [D[i][j], q]).filter(([, q]) => q.pair !== r.pair).sort((a, b) => a[0] - b[0]).slice(0, 5), vote = {}; near.forEach(([d, q]) => { vote[q.name] = (vote[q.name] ?? 0) + 1 - d; }); const got = Object.entries(vote).sort((a, b) => b[1] - a[1])[0][0]; (hits[r.pair] ??= []).push(+(got === r.name)); (by[r.name] ??= []).push(+(got === r.name)); runs.forEach((q, j) => { if (j > i && q.pair !== r.pair) (q.name === r.name ? same : other).push(D[i][j]); }); });
  const per = Object.values(hits).map(mean), half = (a) => a.sort((x, y) => x - y)[a.length >> 1];
  out.arms[name] = { named_right: r3(mean(per)), by_pair: per.map(r3), by_situation: Object.fromEntries(Object.entries(by).map(([k, v]) => [k, r3(mean(v))])), silhouettes_apart: { same_situation: r3(half(same)), other_situation: r3(half(other)), nearly_equal: r3(other.filter((v) => v < 0.15).length / other.length) }, ms_a_frame: { p50: r3(half(runs.map((r) => r.p50))), p95: r3(half(runs.map((r) => r.p95))) } };
}
const s = JSON.stringify(out, null, 1); if (arg('--out')) fs.writeFileSync(arg('--out'), `${s}\n`); console.log(s);
