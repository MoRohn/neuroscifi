// The same conversations through the entity as it was, as it is, and as it is without meaning
// (docs/presence/SEMANTIC_FORM.md §Evidence):
//   node scripts/ui/semantic_demo.mjs --before WEB_DIR --replies FILE --out DIR [--python PYTHON]
// FILE holds the models' replies: with --python, missing ones are asked of scripts/presence/meaning_pipe.py and added;
// without, the run replays. Same clock, same activity, same seeds in every arm. Writes DIR/demo.html (silent pictures
// beside the words), DIR/demo.json (measurements) and DIR/blind.json (pictures for matching, without their words).
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import { spawn } from 'node:child_process';
import { pathToFileURL } from 'node:url';
const arg = (n, d) => { const i = process.argv.indexOf(n); return i < 0 ? d : process.argv[i + 1]; };
const OUT = arg('--out'), FILE = arg('--replies'), NOW = path.resolve('src/neuroscifi/presence/web'), STEP = 1 / 60, G = 48;
const replies = fs.existsSync(FILE) ? JSON.parse(fs.readFileSync(FILE)) : {}; let pipe = null, lines = null;
async function ask(body) {
  const key = JSON.stringify(body); if (key in replies) return replies[key];
  if (!arg('--python')) throw new Error(`no recorded reply for ${key}`);
  if (!pipe) { pipe = spawn(arg('--python'), ['scripts/presence/meaning_pipe.py'], { stdio: ['pipe', 'pipe', 'inherit'], env: { ...process.env, PYTHONPATH: 'src' } }); lines = readline.createInterface({ input: pipe.stdout })[Symbol.asyncIterator](); }
  pipe.stdin.write(`${key}\n`); return (replies[key] = JSON.parse((await lines.next()).value));
}
const SAY = (text) => ({ who: 'you', text }), NEURO = (text) => ({ who: 'neuro', text });
// id -> turns. `cut`: the next turn comes this many seconds after the reply began.
export const TALKS = {
  'paraphrase a': [SAY('What do you make of my work and my family?'), NEURO('Your work and your family are pulling against each other. Each one takes what the other needs.')],
  'paraphrase b': [SAY('What do you make of my work and my family?'), NEURO('There is a fight going on between your work and your family. What one gains, the other loses.')],
  'same words, other meaning': [SAY('What do you make of my work and my family?'), NEURO('Your work and your family are pulling together. Each one gives what the other needs.')],
  'same reply after a fight': [SAY('Freedom and security pull against each other.'), NEURO('In the end the one cannot exist without the other.')],
  'same reply after a nest': [SAY('The nucleus sits inside the cell.'), NEURO('In the end the one cannot exist without the other.')],
  'several ideas': [SAY('How do soil, roots, leaves and sunlight fit together?'), NEURO('The roots sit inside the soil. The leaves need the sunlight. The roots and the leaves work together.')],
  'a correction': [SAY('Memory depends on sleep.'), NEURO('Yes, memory needs sleep.'), SAY('No, it is the other way round: sleep depends on memory.')],
  'an agreement': [SAY('Memory depends on sleep.'), NEURO('Yes, memory needs sleep.'), SAY('Yes, exactly: memory depends on sleep.')],
  'an abstract subject': [SAY('What is a qualia inversion?'), NEURO('The inner experience and the outward behaviour come apart. The behaviour stays the same while the experience is reversed.')],
  'a gradual turn': [SAY('The river feeds the valley.'), NEURO('The valley needs the river.'), SAY('And the valley shelters the village.'), NEURO('So the village lies inside the valley.')],
  'an abrupt turn': [SAY('The river feeds the valley.'), NEURO('The valley needs the river.'), SAY('Something else: the court overrules the minister.'), NEURO('Yes, the court stands above the minister.')],
  'a synthesis': [SAY('Theory and experiment seem to be opposites.'), NEURO('They pull against each other at first. Theory proposes and experiment refuses.'), SAY('And yet neither gets far alone.'), NEURO('So in the end theory and experiment belong together: each one needs the other.')],
  'an interruption': [SAY('Tell me about the bee and the flower.'), { ...NEURO('The bee needs the flower. The flower needs the bee. The wind also carries pollen to the flower. The rain feeds the soil. The soil holds the seed. The seed becomes a flower.'), cut: 3 }, SAY('Wait. The bee fights the wasp, does it not?')],
};
const mean = (a) => a.reduce((s, v) => s + v, 0) / (a.length || 1), r3 = (v) => +v.toFixed(3);
// the filled outline around its own middle, so two shapes are compared and not two places
function fill(skin) {
  const edges = skin.loops.flatMap(({ pts }) => pts.map((p, i) => [p, pts[(i + 1) % pts.length]])); let a2 = 0, cx = 0, cy = 0;
  for (const [a, b] of edges) { const k = a[0] * b[1] - b[0] * a[1]; a2 += k; cx += (a[0] + b[0]) * k; cy += (a[1] + b[1]) * k; } cx /= 3 * a2; cy /= 3 * a2;
  const g = new Uint8Array(G * G); for (let y = 0; y < G; y++) { const py = cy - 50 + (y + 0.5) * 100 / G, xs = []; for (const [a, b] of edges) if ((a[1] > py) !== (b[1] > py)) xs.push(a[0] + (py - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) - cx + 50); xs.sort((p, q) => p - q); for (let k = 0; k + 1 < xs.length; k += 2) for (let x = Math.max(0, Math.ceil(xs[k] * G / 100 - 0.5)); x < Math.min(G, xs[k + 1] * G / 100 - 0.5); x++) g[y * G + x] = 1; }
  return g;
}
const apart = (a, b) => { let i = 0, u = 0; for (let k = 0; k < a.length; k++) { i += a[k] & b[k]; u += a[k] | b[k]; } return 1 - i / u; };
const d = (skin) => skin.loops.map(({ pts }) => `M${pts.map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join('L')}Z`).join('');
const area = (skin) => Math.abs(skin.loops.reduce((s, l) => s + l.area, 0));
async function play(M, talk, seed, opts) {
  const engine = new M.MotionEngine(), whole = async () => null, L = new M.Living(engine, { name: `neuro${seed}`, ask: whole, meaning: ask, ...opts }), frames = [], areas = []; let now = 0, last = null, jump = 0, asked = 0;
  const feel = (activity, o = {}) => L.feel({ activity, concept: activity, priority: 'communication', intensity: 0.4, condition: [], others: [], taskId: null, label: null, ...o });
  const run = async (s) => { for (let i = 0; i < Math.round(s * 60); i++) { L.frame(STEP); now += STEP; if (i % 6 === 0) { await new Promise((r) => setImmediate(r)); while (pipe && asked !== Object.keys(replies).length) { asked = Object.keys(replies).length; await new Promise((r) => setTimeout(r, 350)); } const g = fill(engine.skin); if (last) jump = Math.max(jump, apart(g, last)); last = g; areas.push(area(engine.skin)); } } };
  const mark = (who, text) => frames.push({ who, text, d: d(engine.skin), face: [...engine.skin.face], fill: fill(engine.skin), says: L.talk?.form.says?.() ?? null, ideas: L.talk?.ctx.present.map((i) => i.key) ?? [] });
  feel('resting', { priority: 'idle' }); await run(3); mark('', 'at rest');
  for (const [i, t] of talk.entries()) {
    feel(t.who === 'you' ? 'interpreting' : 'responding'); L.hear?.(t.who === 'you' ? { type: 'said', turn: i, text: t.text, final: true } : { type: 'reply', turn: i, text: t.text, from: 0, voice: false, task: null });
    await run(t.cut ?? (t.who === 'you' ? 6 : 14)); mark(t.who, t.text);
  }
  if (!L.on || L.failures) throw new Error(`stopped: ${L.fault}`);
  return { frames, jump, area: [Math.min(...areas), Math.max(...areas)] };
}
const load = async (dir) => { const at = (f) => import(new URL(f, pathToFileURL(dir + '/'))); return { ...(await at('living.mjs')), ...(await at('motion.mjs')) }; };
const ARMS = { before: [arg('--before'), {}], after: [NOW, {}], off: [NOW, { without: ['meaning'] }] }, SEEDS = [0, 1, 2, 3, 4, 5], runs = {};
for (const [name, [dir, opts]] of Object.entries(ARMS)) { const M = await load(dir); runs[name] = {}; for (const [id, talk] of Object.entries(TALKS)) { runs[name][id] = []; for (const s of SEEDS) runs[name][id].push(await play(M, talk, s, opts)); } }
pipe?.stdin.end(); fs.mkdirSync(OUT, { recursive: true }); fs.writeFileSync(FILE, JSON.stringify(replies));
const end = (r) => r.frames.at(-1).fill, at = (r, i) => r.frames.at(i).fill, pair = (R, a, b, f = end) => r3(mean(SEEDS.map((s) => apart(f(R[a][s]), f(R[b][s])))));
const table = {}; for (const [name, R] of Object.entries(runs)) table[name] = {
  'paraphrase: distance between the two wordings': pair(R, 'paraphrase a', 'paraphrase b'), 'similar words, other meaning: distance': pair(R, 'paraphrase a', 'same words, other meaning'),
  'same reply, other talk before: distance': pair(R, 'same reply after a fight', 'same reply after a nest'),
  'change made by a correction': r3(mean(SEEDS.map((s) => apart(at(R['a correction'][s], -2), at(R['a correction'][s], -1))))), 'change made by an agreement': r3(mean(SEEDS.map((s) => apart(at(R['an agreement'][s], -2), at(R['an agreement'][s], -1))))),
  'change at a gradual turn': r3(mean(SEEDS.map((s) => apart(at(R['a gradual turn'][s], 2), at(R['a gradual turn'][s], -1))))), 'change at an abrupt turn': r3(mean(SEEDS.map((s) => apart(at(R['an abrupt turn'][s], 2), at(R['an abrupt turn'][s], -1))))),
  'same talk, other selves: distance': r3(mean(Object.values(R).map((l) => mean(l.slice(1).map((r) => apart(end(l[0]), end(r))))))),
  'largest change in a tenth of a second': r3(Math.max(...Object.values(R).flat().map((r) => r.jump))), 'area, least and most': [Math.min(...Object.values(R).flat().map((r) => r.area[0])), Math.max(...Object.values(R).flat().map((r) => r.area[1]))].map(Math.round) };
const ends = Object.fromEntries(Object.entries(runs.after).map(([id, l]) => [id, l.map((r) => ({ relations: r.frames.at(-1).says?.relations, ideas: r.frames.at(-1).ideas }))[0]]));
fs.writeFileSync(path.join(OUT, 'demo.json'), JSON.stringify({ seeds: SEEDS.length, arms: table, ends }, null, 1));
fs.writeFileSync(path.join(OUT, 'blind.json'), JSON.stringify(Object.fromEntries(Object.entries(runs).map(([a, R]) => [a, Object.fromEntries(Object.entries(R).map(([id, l]) => [id, l.map((r) => r.frames.map((f) => ({ d: f.d, face: f.face })))]))]))));
const esc = (t) => t.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`), fig = (f) => `<svg viewBox="0 0 100 100" width="132" height="132"><path d="${f.d}" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linejoin="round"/><path d="M${f.face[0] - 3} ${f.face[1] - 3}v6M${f.face[0] + 3} ${f.face[1] - 3}v6" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>`;
fs.writeFileSync(path.join(OUT, 'demo.html'), `<!doctype html><html lang="en"><meta charset="utf-8"><title>The same conversations, before and after</title><style>:root{color-scheme:light dark}body{font:15px/1.45 system-ui;margin:2rem auto;max-width:72rem;padding:0 1rem}table{border-collapse:collapse;margin:0 0 2.5rem}td,th{vertical-align:top;text-align:left;padding:.4rem .6rem;border-top:1px solid #8884;max-width:13rem;font-weight:400}th:first-child{width:5rem}</style><h1>The same conversations, before and after</h1><p>Every row gets the same words, activity, clock and seed. The picture shows the entity when each turn has been told.</p>${Object.keys(TALKS).map((id) => `<h2>${esc(id)}</h2><table><tr><th></th>${runs.after[id][0].frames.map((f) => `<th>${f.who ? `<b>${f.who === 'you' ? 'You' : 'Neuro'}:</b> ` : ''}${esc(f.text)}</th>`).join('')}</tr>${[['before', 'Before'], ['after', 'After'], ['off', 'After, meaning off']].map(([a, n]) => `<tr><th>${n}</th>${runs[a][id][0].frames.map((f) => `<td>${fig(f)}</td>`).join('')}</tr>`).join('')}</table>`).join('')}</html>`);
console.log(JSON.stringify({ arms: table, ends }, null, 1));
