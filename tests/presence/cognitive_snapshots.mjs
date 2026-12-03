// Text snapshots of the planned scene per state and per blend (docs/presence/snapshots/; COGNITIVE_STATE_MAPPING.md
// §Snapshots): one small JSON plan for each supported or partly supported state (its first fixture) and each blend
// (its trigger fixture). `node cognitive_snapshots.mjs` writes them; `--check` fails when one is stale, missing or
// extra (run by tests/presence/test_cognitive_states.py).
import { readFileSync, writeFileSync, readdirSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { interpret, COGNITIVE_STATES } from '../../src/neuroscifi/presence/web/interpreter.mjs';
import { plan } from '../../src/neuroscifi/presence/web/planner.mjs';

const file = (rel) => fileURLToPath(new URL(rel, import.meta.url));
const OUT = file('../../docs/presence/snapshots/');
const FIX = JSON.parse(readFileSync(file('./fixtures/cognitive_states.json'), 'utf8'));
const DOC = readFileSync(file('../../docs/presence/COGNITIVE_STATE_MAPPING.md'), 'utf8');

const rows = (header) => {
  const lines = DOC.split('\n');
  const at = lines.findIndex((l) => l.startsWith(header));
  const out = [];
  for (let i = at + 2; at >= 0 && i < lines.length && lines[i].startsWith('|'); i++) out.push(lines[i].split('|').slice(1, -1).map((c) => c.trim()));
  return out;
};
const first = (cell) => cell.match(/`([^`]+)`/)?.[1] ?? null;
const r1 = (v) => Math.round(v * 10) / 10;

function snapshot(kind, key, fixture) {
  const f = FIX[fixture];
  const i = interpret(f.state, f.local, f.now);
  const s = plan(i);
  const slots = Object.fromEntries(Object.entries(s.slots).map(([k, v]) => [k, { tone: v.tone, width: v.width, fill: v.fill,
    dash: v.dash, closed: v.closed, visible: v.visible, anims: v.anims.map((a) => a.k), centre: [r1(v.cx), r1(v.cy)] }]));
  return { [kind]: key, fixture, note: 'planned from a real state the aggregator derived (tests/presence/fixtures/cognitive_states.json); not a drawing',
    intent: { activity: i.activity, priority: i.priority, concept: i.concept, state: i.state, states: i.states, blend: i.blend,
      subtle: i.subtle, condition: i.condition, others: i.others.map((o) => `${o.activity} (${o.priority})`), short: i.short, text: i.text },
    plan: { concept: s.concept, tier: s.tier, blend: s.blend, breathe: s.breathe, slots } };
}

const want = new Map();
const drawn = new Map(rows('| Key | Drawn as |').map((c) => [first(c[0]), first(c[4])]));
for (const st of COGNITIVE_STATES) if (st.status !== 'unsupported') want.set(`state-${st.key}.json`, snapshot('state', st.key, drawn.get(st.key)));
for (const c of rows('| Blend | Lead |')) want.set(`blend-${first(c[0]).replace('+', '-')}.json`, snapshot('blend', first(c[0]), first(c[4])));

// one line per slot, so a snapshot stays small and a change reads as one line of a diff
const text = (v) => `${JSON.stringify(v, (k, x) => (k === 'slots' ? Object.fromEntries(Object.entries(x).map(([n, s]) => [n, JSON.stringify(s)])) : x), 1)
  .replace(/"(\{\\".*\})"/g, (m) => JSON.parse(m))}\n`;
if (process.argv.includes('--check')) {
  const have = new Set(readdirSync(OUT).filter((n) => n.endsWith('.json')));
  const problems = [];
  for (const [name, v] of want) {
    if (!have.has(name)) problems.push(`missing ${name}`);
    else if (readFileSync(OUT + name, 'utf8') !== text(v)) problems.push(`stale ${name}`);
  }
  for (const name of have) if (!want.has(name)) problems.push(`extra ${name}`);
  if (problems.length) { console.error(`snapshots differ (run node tests/presence/cognitive_snapshots.mjs): ${problems.join(', ')}`); process.exit(1); }
  console.log(`presence snapshots current: ${want.size}`);
} else {
  mkdirSync(OUT, { recursive: true });
  for (const [name, v] of want) writeFileSync(OUT + name, text(v));
  console.log(`presence snapshots written: ${want.size}`);
}
