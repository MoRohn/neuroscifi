// A blinded matching test for people or models (docs/presence/SEMANTIC_FORM.md §Evidence):
//   node scripts/ui/semantic_blind.mjs --fixtures FILE --before WEB_DIR --out DIR [--items 24] [--seed 7]
// Each question shows one silent strip of the entity (after the neutral question, then while and after the reply) and
// four replies about the same two ideas, of about the same length and said with the same activity: only how the ideas
// stand to each other differs. Half of the strips come from the entity as it was. Writes DIR/q01.svg … and
// DIR/questions.json (what an evaluator gets) and DIR/key.json (what it must not see).
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const arg = (n, d) => { const i = process.argv.indexOf(n); return i < 0 ? d : process.argv[i + 1]; };
const F = JSON.parse(fs.readFileSync(arg('--fixtures'))), OUT = arg('--out'), N = +arg('--items', 24), NOW = path.resolve('src/neuroscifi/presence/web');
let s = +arg('--seed', 7) * 7919; const rnd = () => ((s = (s * 48271) % 2147483647) / 2147483647), shuffle = (a) => { for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
const load = async (dir) => { const at = (f) => import(new URL(f, pathToFileURL(dir + '/'))); return { ...(await at('living.mjs')), ...(await at('motion.mjs')) }; };
const ARMS = { before: await load(arg('--before')), after: await load(NOW) };
async function strip(M, item, seed) {
  const engine = new M.MotionEngine(), meaning = async (b) => { if (b.ideas) return item.relate; const r = b.texts.map((t) => F.clauses[t]?.meaning); return r.every((x) => x?.status === 'ok') ? { status: 'ok', source: 'meaning', readings: r.map((x) => x.readings[0]) } : null; };
  const g = item.reading.readings[0], L = new M.Living(engine, { name: `neuro${seed}`, ask: async (t, m, deep) => (deep ? item.composed ?? null : { status: 'ok', reading: { source: 'meaning', axes: g.axes, latent: g.latent } }), meaning }), out = []; L.deliberate = true; let sim = 0; if (L.talk) L.talk.clock = () => sim * 1000;
  const feel = (a) => L.feel({ activity: a, concept: a, priority: 'communication', intensity: 0.4, condition: [], others: [], taskId: item.id, label: item.text }), run = async (t) => { for (let i = 0; i < t * 60; i++) { L.frame(1 / 60); sim += 1 / 60; if (i % 6 === 0) await new Promise((r) => setImmediate(r)); } };
  const keep = () => out.push({ d: engine.skin.loops.map(({ pts }) => `M${pts.map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join('L')}Z`).join(''), face: [...engine.skin.face] });
  feel('interpreting'); L.hear?.({ type: 'said', turn: 1, text: F.question.replace('{a}', item.a).replace('{b}', item.b), final: true }); await run(5); keep();
  feel('responding'); L.hear?.({ type: 'reply', turn: 1, text: item.text, from: 0, voice: false, task: null }); for (const t of [4, 4, 4, 4]) { await run(t); keep(); }
  return out;
}
const pairs = [...new Set(F.items.map((i) => i.pair))], kinds = [...new Set(F.items.map((i) => i.kind))], plan = [];
for (let i = 0; i < N; i++) { const pair = pairs[i % pairs.length], own = F.items.filter((x) => x.pair === pair), kind = kinds[(i * 3 + Math.floor(i / pairs.length)) % kinds.length], right = own.filter((x) => x.kind === kind)[i % 2]; plan.push({ right, wrong: shuffle(kinds.filter((k) => k !== kind)).slice(0, 3).map((k) => own.filter((x) => x.kind === k)[Math.floor(rnd() * 2)]) }); }
const rows = shuffle(plan.flatMap((p) => Object.keys(ARMS).map((arm) => ({ ...p, arm })))), questions = [], key = {}; fs.mkdirSync(OUT, { recursive: true });
for (const [n, r] of rows.entries()) {
  const id = `q${String(n + 1).padStart(2, '0')}`, f = await strip(ARMS[r.arm], r.right, n % 5), options = shuffle([r.right, ...r.wrong]);
  fs.writeFileSync(path.join(OUT, `${id}.svg`), `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 100" width="1040" height="200"><rect width="520" height="100" fill="#fff"/>${f.map((p, i) => `<g transform="translate(${i * 105} 0)" fill="none" stroke="#111" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"><path d="${p.d}"/><path d="M${p.face[0] - 3} ${p.face[1] - 3}v6M${p.face[0] + 3} ${p.face[1] - 3}v6"/></g>`).join('')}</svg>`);
  questions.push({ id, options: options.map((o) => o.text) }); key[id] = { arm: r.arm, kind: r.right.kind, answer: options.indexOf(r.right) + 1, item: r.right.id };
}
fs.writeFileSync(path.join(OUT, 'questions.json'), JSON.stringify(questions, null, 1)); fs.writeFileSync(path.join(OUT, 'key.json'), JSON.stringify(key, null, 1)); console.log(`${rows.length} questions`);
