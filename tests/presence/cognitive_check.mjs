// The entity's vocabulary against the real states (docs/presence/COGNITIVE_STATE_MAPPING.md): the document's tables
// are read and compared with interpreter.mjs; every fixture is a state the aggregator really derived
// (tests/presence/fixtures/cognitive_states.json, made by cognitive_fixtures.py). Run by test_cognitive_states.py.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { interpret, readState, cognitiveStates, blendOf, COGNITIVE_STATES, BLENDS, ACTIVITY_CONCEPT } from '../../src/neuroscifi/presence/web/interpreter.mjs';
import { plan, planKey, finalize, cue, dismissCue, ACCENT_SLOTS } from '../../src/neuroscifi/presence/web/planner.mjs';
import { CANONICAL_NAMES, SYSTEM_NAMES, OVERLAY, ACCENT, composition } from '../../src/neuroscifi/presence/web/canonical.mjs';
import { validateScene } from '../../src/neuroscifi/presence/web/validator.mjs';
import { MotionEngine } from '../../src/neuroscifi/presence/web/motion.mjs';
import { ACTIVITIES, CONDITIONS, RANK, SIZES } from '../../src/neuroscifi/presence/web/contracts.mjs';

const file = (rel) => fileURLToPath(new URL(rel, import.meta.url));
const FIX = JSON.parse(readFileSync(file('./fixtures/cognitive_states.json'), 'utf8'));
const DOC = readFileSync(file('../../docs/presence/COGNITIVE_STATE_MAPPING.md'), 'utf8');
const MODULES = ['interpreter', 'planner', 'canonical', 'events', 'director', 'behavior'].map((m) => [m, readFileSync(file(`../../src/neuroscifi/presence/web/${m}.mjs`), 'utf8')]);

let checks = 0;
const sites = new Set();   // the distinct checks: one per line of this file that asserts (loops repeat a line)
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; sites.add(new Error().stack.split('\n')[2]); };
const ran = new Set();
const test = (name, fn) => { fn(); ran.add(name); };
const json = (v) => JSON.stringify(v, (k, x) => (x instanceof Float64Array ? [...x] : x));

const fixture = (name) => { assert.ok(FIX[name], `fixture ${name} exists`); return FIX[name]; };
const intentOf = (name) => { const f = fixture(name); return interpret(f.state, f.local, f.now); };
const clone = (v) => JSON.parse(JSON.stringify(v));
// the overlay a plan carries, by comparing its m5 and a3 slots with each overlay's own geometry
const OVERLAY_PTS = Object.fromEntries(Object.entries(OVERLAY).map(([k, make]) => [k, finalize({ id: k, tier: 'A', slots: { body: composition('present').slots.body, ...make() } }).slots]));
const same = (a, b) => a && b && a.pts.length === b.pts.length && a.pts.every((v, i) => Math.abs(v - b.pts[i]) < 1e-9);
const overlayOf = (scene) => Object.keys(OVERLAY).find((k) => Object.keys(OVERLAY[k]()).every((s) => same(scene.slots[s], OVERLAY_PTS[k][s]))) ?? null;

// ---- the document's tables ---------------------------------------------------------------------------------------
function table(header) {
  const lines = DOC.split('\n');
  const at = lines.findIndex((l) => l.startsWith(header));
  assert.ok(at >= 0, `table "${header}" in the document`);
  const cells = (l) => l.split('|').slice(1, -1).map((c) => c.trim());
  const head = cells(lines[at]);
  const rows = [];
  for (let i = at + 2; i < lines.length && lines[i].startsWith('|'); i++) rows.push(Object.fromEntries(cells(lines[i]).map((c, j) => [head[j], c])));
  return rows;
}
const names = (cell) => (cell === 'none' ? [] : [...cell.matchAll(/`([^`]+)`/g)].map((m) => m[1]));
const STATES = table('| # | State | Key | Status |');
const DRAWN = table('| Key | Drawn as | Leads as |');
const BLEND_ROWS = table('| Blend | Lead | Partner |');
const doc = (key) => DRAWN.find((r) => names(r.Key)[0] === key);

test('the states in the document are the code\'s', () => {
  ok(STATES.length === 16 && COGNITIVE_STATES.length === 16, 'the directive lists sixteen states (§6.3)');
  STATES.forEach((r, i) => {
    const c = COGNITIVE_STATES[i];
    ok(Number(r['#']) === i + 1 && r.State === c.title && names(r.Key)[0] === c.key && r.Status === c.status, `row ${i + 1}: ${r.State} is ${c.key}, ${c.status}`);
    const d = doc(c.key);
    ok(d, `${c.key} has a drawing row`);
    ok(JSON.stringify(names(d['Drawn as'])) === JSON.stringify(c.shows), `${c.key}: drawn as ${c.shows}`);
    ok(JSON.stringify(names(d['Leads as'])) === JSON.stringify(c.leads), `${c.key}: leads as ${c.leads}`);
    ok(d['Drawn still'].length > 3, `${c.key}: the still drawing (engine.reduced) is written down`);
  });
  ok(DRAWN.length === 16, 'one drawing row per state');
  ok(JSON.stringify(COGNITIVE_STATES.filter((s) => s.status === 'unsupported').map((s) => s.key)) === '["reflection","self_evaluation"]', 'two unsupported states (ADR-104)');
});

test('every supported state has a real-state fixture', () => {
  for (const c of COGNITIVE_STATES) {
    const fx = names(doc(c.key).Fixtures);
    if (c.status === 'unsupported') { ok(fx.length === 0 && c.shows.length === 0 && c.leads.length === 0, `${c.key}: nothing to draw`); continue; }
    ok(fx.length > 0, `${c.key}: has fixtures`);
    let leads = 0;
    for (const name of fx) {
      const i = intentOf(name);
      ok(i.states.includes(c.key), `${name} means ${c.key} (got ${i.states})`);
      const scene = plan(i);
      ok(validateScene(scene).length === 0, `${name}: valid scene`);
      if (i.state === c.key) {
        leads++;
        ok(c.shows.includes(scene.concept), `${name}: drawn as ${scene.concept}, one of ${c.shows}`);
      } else {
        const want = c.shows.filter((s) => s.startsWith('overlay:')).map((s) => s.slice(8));
        ok(want.includes(overlayOf(scene)), `${name}: ${c.key} shown by its overlay (${want}), got ${overlayOf(scene)}`);
      }
    }
    ok(leads > 0 || c.leads.every((l) => l === 'overlay'), `${c.key}: at least one fixture where it leads`);
  }
});

test('the 23 names stay', () => {
  const all = [...CANONICAL_NAMES, ...SYSTEM_NAMES];
  ok(all.length === 23 && new Set(all).size === 23, 'twenty-three compositions');
  ok(JSON.stringify(CANONICAL_NAMES) === JSON.stringify(['present', 'thinking', 'working', 'responding', 'exploring', 'resting',
    'reading', 'computing', 'researching', 'discovery', 'ideation', 'experiment', 'exploration', 'construction', 'execution',
    'listening', 'growth', 'achievement']), 'six entity states and twelve doodles');
  ok(JSON.stringify(SYSTEM_NAMES) === JSON.stringify(['asking', 'error', 'waiting', 'recovering', 'disconnected']), 'five system compositions');
  ok(JSON.stringify(Object.keys(OVERLAY)) === JSON.stringify(['orbit', 'question', 'alert', 'degraded']), 'four overlays');
  ok(Object.keys(ACCENT).every((k) => all.includes(k)) && Object.keys(ACCENT).every((k) => !composition(`${k}-accent`)), 'accents are marks of existing compositions, not names');
  for (const c of COGNITIVE_STATES) for (const s of c.shows) ok(s.startsWith('overlay:') ? OVERLAY[s.slice(8)] : all.includes(s) || plan({ concept: s }).tier === 'B', `${c.key}: ${s} exists`);
});

// ---- blends ------------------------------------------------------------------------------------------------------
test('every blend in the document is the code\'s', () => {
  ok(BLEND_ROWS.length === BLENDS.length + 1, 'the accent blends and the existing orbit');
  for (const b of BLENDS) {
    const r = BLEND_ROWS.find((x) => names(x.Blend)[0] === b.id);
    ok(r && JSON.stringify(names(r.Lead)) === JSON.stringify(b.leads) && JSON.stringify(names(r.Partner)) === JSON.stringify(b.partner)
      && names(r.Accent)[0] === b.accent && ACCENT[b.accent], `${b.id} row matches`);
  }
});

test('each blend: its real state triggers it, its near miss does not', () => {
  for (const r of BLEND_ROWS) {
    const id = names(r.Blend)[0];
    const [hit] = names(r['Trigger fixture']), misses = names(r['Near-miss fixture']);
    ok(misses.length > 0, `${id}: a near miss`);
    const yes = intentOf(hit), sy = plan(yes);
    for (const miss of misses) {
    const no = intentOf(miss), sn = plan(no);
    if (id === 'background-beside') {
      ok(overlayOf(sy) === 'orbit' && yes.priority !== 'background' && yes.others.some((o) => o.priority === 'background'), `${hit}: orbit beside the lead`);
      ok(overlayOf(sn) !== 'orbit' && sn.blend === null, `${miss}: no orbit`);
      continue;
    }
    ok(yes.blend === id && sy.blend === id, `${hit} triggers ${id}`);
    const partner = blendOf(yes).partner;
    const real = fixture(hit).state.activities.some((c) => c.activity === partner.activity && c.task_id === partner.task_id);
    ok(real && yes.others.includes(partner), `${hit}: the partner is a real running activity of the state`);
    ok(validateScene(sy).length === 0, `${hit}: valid`);
    ok(no.blend === null && sn.blend === null, `${miss} does not trigger ${id} (got ${sn.blend})`);
    ok(no.activity === yes.activity || BLENDS.find((b) => b.id === id).leads.includes(no.activity), `${miss} is a near miss: the same kind of lead`);
    }
  }
  // the nearest miss of research+consolidation: the same two tasks, the partner still writing its report
  const w = intentOf('nearmiss_research_writing'), c = intentOf('blend_research_consolidation');
  ok(w.activity === c.activity && w.others.length === 1 && w.others[0].activity === 'generating' && w.others[0].task_id === blendOf(c).partner.task_id
    && plan(w).blend === null, 'the partner writing its report: no cube');
  // the near miss of research+consolidation is background work: it gets the orbit, never the cube
  ok(overlayOf(plan(intentOf('nearmiss_research_finding'))) === 'orbit', 'a monitor finding beside research orbits');
  // a background partner drawn as an accent is not drawn twice as an orbit
  const st = clone(fixture('blend_research_reasoning').state);
  st.activities[1].priority = 'background';
  const bg = interpret(st, { connection: 'ok' }, fixture('blend_research_reasoning').now);
  ok(plan(bg).blend === 'research+reasoning' && overlayOf(plan(bg)) !== 'orbit', 'the accent stands for the partner; no second mark');
});

test('never a blend from timing or a previous state', () => {
  const f = fixture('blend_research_reasoning');
  for (const now of [0, f.now, f.now + 3.6e6, NaN]) ok(interpret(f.state, f.local, now).blend === 'research+reasoning', `same state, clock ${now}: same blend`);
  const gone = clone(f.state);
  gone.activities = gone.activities.filter((c) => c.activity !== 'reasoning');
  ok(interpret(gone, f.local, f.now).blend === null && plan(interpret(gone, f.local, f.now)).blend === null, 'the partner gone: no blend');
  // the reasoning task finished: the previous state's partner is no reason to keep the accent
  const after = clone(f.state);
  after.activities[1] = { ...after.activities[1], activity: 'responding', concept: 'achievement', priority: 'communication', rank: 4, since: 1e12 };
  ok(interpret(after, f.local, f.now).blend === null, 'a finished partner never blends');
  // the planner reads the intent, not a blend id handed to it
  const fake = { ...intentOf('searching'), blend: 'research+reasoning' };
  ok(plan(fake).blend === null, 'a blend id on the intent without a partner draws nothing');
  // the lead must be research drawn as itself
  const rev = clone(f.state);
  rev.activities.reverse();
  rev.activities[0].since = (rev.activities[1].since ?? 0) + 10;
  ok(interpret(rev, f.local, f.now).activity === 'reasoning' && interpret(rev, f.local, f.now).blend === null, 'reasoning leading: no research blend');
  const subtle = clone(f.state);
  subtle.activities[0].priority = 'background';
  ok(interpret(subtle, f.local, f.now).blend === null, 'background research drawn subtly leads no blend');
  // only the listed leads: any other activity with the same partner running beside it leads no blend
  for (const activity of ACTIVITIES.filter((a) => !BLENDS.some((b) => b.leads.includes(a)))) {
    const st = clone(f.state);
    st.activities[0] = { ...st.activities[0], activity, concept: null, since: 9e9 };
    st.primary = st.activities[0];
    ok(interpret(st, f.local, f.now).blend === null, `${activity} beside reasoning: no blend`);
  }
  // a concept the server set on the lead (its own word for what runs) is drawn as such, never blended
  const set = clone(f.state);
  set.activities[0].concept = 'discovery';
  ok(interpret(set, f.local, f.now).concept === 'discovery' && interpret(set, f.local, f.now).blend === null, 'a server concept leads no blend');
  ok(blendOf(null) === null && blendOf({}) === null && blendOf({ activity: 'searching', concept: 'researching', others: 'x' }) === null, 'blendOf with no real others');
});

test('blend accents fit and validate at every size', () => {
  const shapes = Object.values(ACCENT).map((make) => JSON.stringify(make().shape));
  ok(new Set(shapes).size === shapes.length, 'each accent is its own mark');
  for (const b of BLENDS) for (const lead of b.leads) for (const partner of b.partner) for (const pr of ['foreground', 'background']) {
    const st = { schema: 'nsf.presence.state/1', condition: ['busy'], interaction: [], intensity: 0.5, sources: {}, signals: {},
      activities: [{ activity: lead, priority: 'foreground', since: 20 }, { activity: partner, priority: pr, since: 10 }] };
    st.primary = st.activities[0];
    const i = interpret(st, { connection: 'ok' }, 0);
    for (const size of Object.keys(SIZES)) {
      const s = plan(i, { size });
      ok(s.blend === b.id && validateScene(s).length === 0, `${lead}+${partner} (${pr}) at ${size}: ${validateScene(s)}`);
      const slot = ACCENT_SLOTS.find((k) => s.slots[k] && !plan({ concept: ACTIVITY_CONCEPT[lead] }, { size }).slots[k]);
      ok(slot && (size === 'indicator' || s.slots[slot].visible), `${lead}+${partner} at ${size}: the accent is drawn (${slot})`);
      // a condition due as well: the whole overlay in m5 and a3, and the accent still drawn outside them
      const q = plan(interpret({ ...st, condition: ['awaiting_permission'] }, { connection: 'ok' }, 0), { size });
      const plain = plan({ concept: ACTIVITY_CONCEPT[lead], condition: ['awaiting_permission'] }, { size });
      const own = Object.keys(q.slots).filter((k) => !plain.slots[k] || !same(q.slots[k], plain.slots[k]));
      ok(q.blend === b.id && overlayOf(q) === 'question' && own.length === 1 && !['m5', 'a3'].includes(own[0]), `${lead}+${partner} with a question at ${size}: the accent (${own}) and the whole question mark`);
    }
  }
});

// ---- the cue -----------------------------------------------------------------------------------------------------
const cueOf = (name, dismissed, shown) => cue(fixture(name).state, dismissed, shown, 'ok');
const RAISING = new Set(['question_fresh', 'question_newer', 'question_stale', 'question_and_finished', 'task_finished',
  'task_finished_partial', 'background_finished', 'tasks_finished_two']);
test('cue raises', () => {
  const q = cueOf('question_fresh');
  ok(q?.kind === 'question' && q.key === `question:${fixture('question_fresh').state.primary.since}` && q.words === 'A question waits for your answer', 'a fresh question');
  ok(cueOf('question_newer').words === '2 questions wait for your answer', 'the channel\'s count of open questions');
  ok(cueOf('question_stale')?.key === 'question:open', 'older questions still wait');
  const t = cueOf('task_finished');
  ok(t?.kind === 'task' && t.key === 'task:task-1' && t.words === `Your research on “${fixture('task_finished').state.primary.label}” is ready`, 'a finished task');
  ok(/as a partial report$/.test(cueOf('task_finished_partial').words), 'a partial report says so');
  ok(cueOf('background_finished')?.kind === 'task', 'background research that finished');
  ok(/^Background research on “/.test(cueOf('background_finished').words) && fixture('background_finished').state.primary.origin === 'autonomous', 'research nobody asked for is called background research');
  ok(/^Your research on “/.test(cueOf('task_finished').words) && fixture('task_finished').state.primary.origin === 'owner', 'research the owner asked for is theirs');
  const anon = clone(fixture('task_finished').state);
  delete anon.activities[0].origin;
  ok(/^Research on “/.test(cue(anon, [], null, 'ok').words), 'no origin: neither claimed');
  ok(cueOf('question_and_finished').kind === 'question', 'a question comes first: one cue at a time');
  ok(cueOf('tasks_finished_two').key === 'task:task-2', 'the newest finished task');
  const asks = (list) => ({ schema: 'nsf.presence.state/1', condition: ['awaiting_permission'], interaction: [], signals: { open_questions: 2 },
    activities: list.map((since) => ({ activity: 'waiting', priority: 'user_critical', concept: 'asking', since })) });
  ok(cue(asks([100, 200]), [], null, 'ok').key === 'question:200' && cue(asks([200, 100]), [], null, 'ok').key === 'question:200', 'keyed by the newest question');
});

test('cue does not raise', () => {
  for (const [name, f] of Object.entries(FIX)) if (!RAISING.has(name)) ok(cue(f.state, [], null, 'ok') === null, `${name}: no cue`);
  for (const bad of [null, undefined, 0, 'x', [], {}, { schema: 'nsf.presence.state/9', condition: ['awaiting_permission'] }]) ok(cue(bad, [], null, 'ok') === null, `no cue from ${JSON.stringify(bad)}`);
  // a state held while the channel is not connected raises nothing, however real it was
  for (const name of RAISING) {
    for (const status of ['disconnected', 'locked', 'connecting', undefined, null, 'OK']) ok(cue(fixture(name).state, [], null, status) === null, `${name} while ${status}: no cue`);
  }
  // a finished task needs its id: without one there is nothing to show or dismiss
  const st = clone(fixture('task_finished').state);
  st.activities[0].task_id = null;
  ok(cue(st, [], null, 'ok') === null, 'no cue without a task id');
  // speech or any other 'responding' with a task id is not a finished task
  const speaking = clone(fixture('speaking_voice').state);
  speaking.activities[0].task_id = 'task-9';
  ok(cue(speaking, [], null, 'ok') === null, 'no cue from speaking');
  ok(cue.length === 4 && !/now|clock|Date|time/.test(cue.toString().split('{')[0]), 'the cue takes no clock');
});

test('cue stays dismissed', () => {
  const fresh = cueOf('question_fresh');
  let d = dismissCue(new Set(), fresh);
  ok(cueOf('question_fresh', d, fresh.key) === null, 'a dismissed question cue stays dismissed');
  ok(cueOf('question_stale', d, fresh.key) === null, 'also when the questions grow older');
  ok(dismissCue(d, null).size === d.size && !d.has(undefined), 'dismissing nothing changes nothing');
  const t = dismissCue([], cueOf('task_finished'));
  ok(cueOf('task_finished', t) === null && cueOf('task_finished', [...t]) === null, 'a dismissed task cue stays dismissed (set or list)');
  d = dismissCue(new Set(), cueOf('question_stale'));
  ok(cueOf('question_stale', d, 'question:open') === null, 'older questions dismissed');
  // a newer question was shown and never dismissed: when it grows older, an earlier dismissal does not hide it
  const newer = cueOf('question_newer', dismissCue(new Set(), fresh), fresh.key);
  ok(newer?.kind === 'question', 'the newer question shown');
  ok(cueOf('question_stale', dismissCue(new Set(), fresh), newer.key)?.key === 'question:open', 'the newer question, older now and never dismissed, still raises the cue');
  ok(cueOf('question_stale', dismissCue(dismissCue(new Set(), fresh), newer), newer.key) === null, 'until it is dismissed');
  ok(cueOf('question_stale', dismissCue(dismissCue(new Set(), fresh), { key: 'task:task-1' }), 'task:task-1')?.key === 'question:open', 'a task cue shown and dismissed is no question dismissed');
  ok(cueOf('question_stale', dismissCue(new Set(), fresh))?.key === 'question:open', 'nothing shown: it raises');
  const before = new Set(['task:x']);
  const after = dismissCue(before, cueOf('task_finished'));
  ok(before.size === 1 && after.size === 2, 'dismissCue returns a new set; the old one is unchanged');
});

test('cue re-raises only for a new event', () => {
  const d = dismissCue(new Set(), cueOf('question_fresh'));
  const n = cueOf('question_newer', d, cueOf('question_fresh').key);
  ok(n?.kind === 'question' && n.key !== cueOf('question_fresh').key, 'a newer question raises it again');
  ok(cueOf('question_newer', dismissCue(d, n), n.key) === null, 'and stays dismissed after that');
  const s = dismissCue(new Set(), cueOf('question_stale'));
  ok(cueOf('question_fresh', s, 'question:open')?.kind === 'question', 'a fresh question after older ones were dismissed');
  const t = dismissCue(new Set(), cueOf('task_finished'));
  ok(cueOf('tasks_finished_two', t)?.key === 'task:task-2', 'another finished task raises its own cue');
  const both = dismissCue(t, cueOf('tasks_finished_two', t));
  ok(cueOf('tasks_finished_two', both) === null, 'both dismissed: nothing');
  // dismissing the question lets the finished task's cue through: a different, real event
  ok(cueOf('question_and_finished', dismissCue(new Set(), cueOf('question_and_finished'))).kind === 'task', 'the finished task after the question');
});

// ---- purity, malformed input, priority, reduced motion -----------------------------------------------------------
test('pure and deterministic', () => {
  const realNow = Date.now, realRandom = Math.random;
  Date.now = () => { throw new Error('Date.now called'); };
  Math.random = () => { throw new Error('Math.random called'); };
  try {
    for (const [name, f] of Object.entries(FIX)) {
      const a = interpret(clone(f.state), clone(f.local), f.now), b = interpret(clone(f.state), clone(f.local), f.now);
      ok(JSON.stringify(a) === JSON.stringify(b), `${name}: same input, same intent`);
      for (const size of ['normal', 'compact']) {   // compact too: Pocket's header figure, which its indicator draws
        const pa = plan(a, { size }), pb = plan(b, { size });
        ok(JSON.stringify(pa, (k, v) => (v instanceof Float64Array ? [...v] : v)) === JSON.stringify(pb, (k, v) => (v instanceof Float64Array ? [...v] : v)), `${name}: same intent, same plan at ${size}`);
      }
      const st = clone(f.state);
      interpret(st, f.local, f.now);
      ok(JSON.stringify(st) === JSON.stringify(f.state), `${name}: the state is not changed`);
    }
  } finally { Date.now = realNow; Math.random = realRandom; }
  for (const [m, src] of MODULES) {
    const code = src.replace(/\/\/.*$/gm, '');
    ok(!/Date\.now|\bDate\(|Math\.random|performance\.now|\bdocument\.|\bwindow\.|globalThis|localStorage|setTimeout|addEventListener/.test(code), `${m}.mjs: no clock, randomness, DOM or timer`);
  }
});

test('never activity while unknown', () => {
  const BAD = [null, undefined, 42, 'state', [], {}, { schema: 'nsf.presence.state/2', primary: { activity: 'reading', priority: 'foreground' } },
    { schema: 'nsf.presence.state/1' }, { schema: 'nsf.presence.state/1', primary: 'x', activities: 'x', condition: 'error', interaction: { a: 1 } },
    { schema: 'nsf.presence.state/1', primary: { activity: 'dreaming', priority: 'foreground' }, activities: [null, 1, 'x', { activity: 'dreaming' }] },
    { schema: 'nsf.presence.state/1', primary: { activity: 'reading', priority: 'constructor' }, activities: [{ activity: 'reading', priority: '__proto__' }] }];
  for (const bad of BAD) {
    for (const local of [{ connection: 'ok' }, null, undefined, 'x', { connection: 'ok', voice: 'loud' }]) {
      let i;
      assert.doesNotThrow(() => { i = interpret(bad, local, 1000); }, `interpret(${JSON.stringify(bad)})`);
      ok(i.unknown && i.concept === 'present' && i.states.length === 0 && i.state === null && i.blend === null && /^Present\./.test(i.text), `${JSON.stringify(bad)}: the honest unknown rendering`);
      const s = plan(i);
      ok(s.concept === 'present' && validateScene(s).length === 0 && overlayOf(s) === null, 'drawn as the plain present figure');
    }
  }
  for (const concept of ['constructor', '__proto__', 'toString', 42, '', null]) {
    assert.doesNotThrow(() => ok(validateScene(plan({ concept })).length === 0, `plan of concept ${concept}`), `plan({ concept: ${concept} })`);
    ok(composition(concept) === null || ['present'].includes(concept), `${concept} is no composition`);
  }
  for (const p of [null, undefined, 7, 'x']) assert.doesNotThrow(() => ok(plan(p).concept === 'present', 'plan of nothing'), `plan(${p})`);
  const lost = intentOf('connection_lost'), out = intentOf('signed_out');
  ok(lost.concept === 'disconnected' && /activity unknown/.test(lost.text) && lost.others.length === 0 && lost.blend === null, 'connection lost claims nothing');
  ok(out.concept === 'disconnected' && /Not signed in/.test(out.text), 'signed out claims nothing');
  // junk beside a real state is dropped, the real state is kept
  const st = clone(fixture('searching').state);
  st.activities.push(null, { activity: 'dreaming', priority: 'foreground', since: 9e12 }, { activity: 'reading', priority: 'nope', since: 9e12 });
  st.condition.push('on_fire');
  st.interaction = 'user_typing';
  const i = interpret(st, { connection: 'ok' }, FIX.searching.now);
  ok(i.activity === 'searching' && !i.condition.includes('on_fire') && i.interaction.length === 0 && i.others.length === 0, 'malformed entries are dropped');
});

test('never a concept the server did not send', () => {
  for (const concept of ['harmonising tidal folklore', '<script>', 'thinking', 'disconnected', 42]) {
    const st = clone(fixture('searching').state);
    st.activities[0].concept = concept;
    st.primary.concept = concept;
    const i = interpret(st, { connection: 'ok' }, 0);
    ok(i.concept === 'researching' && plan(i).tier === 'A', `server concept ${concept} is not drawn`);
  }
  for (const concept of ['asking', 'error', 'achievement', 'discovery']) {
    const st = clone(fixture('searching').state);
    st.activities[0].concept = concept;
    ok(interpret(st, { connection: 'ok' }, 0).concept === concept, `the aggregator's own ${concept} is drawn`);
  }
});

test('never an unsupported state', () => {
  const unsupported = COGNITIVE_STATES.filter((s) => s.status === 'unsupported').map((s) => s.key);
  for (const f of Object.values(FIX)) ok(!interpret(f.state, f.local, f.now).states.some((k) => unsupported.includes(k)), 'no fixture claims one');
  for (const activity of ACTIVITIES) for (const priority of Object.keys(RANK)) for (const concept of [null, 'asking', 'error', 'achievement', 'discovery']) {
    for (const subsystem of ['web_cortex', 'artifacts', 'voice', 'reasoning']) {
      const c = { activity, priority, concept, subsystem, since: 1 };
      const st = { schema: 'nsf.presence.state/1', primary: c, activities: [c, { activity: 'reasoning', priority: 'background', since: 0 }], condition: CONDITIONS.slice(), interaction: [] };
      const i = interpret(st, { connection: 'ok' }, 0);
      ok(!i.states.some((k) => unsupported.includes(k)) && i.states.every((k) => COGNITIVE_STATES.some((s) => s.key === k)), `${activity}/${priority}/${concept}/${subsystem}`);
    }
  }
  // a hand-built intent naming a property of every object is no state
  for (const activity of ['constructor', 'toString', '__proto__', 'hasOwnProperty']) {
    const st = cognitiveStates({ activity, concept: 'x', condition: [], others: [{ activity }] });
    ok(Array.isArray(st) && st.every((k) => typeof k === 'string' && COGNITIVE_STATES.some((c) => c.key === k)), `${activity}: no state`);
  }
});

test('never thinking without a running task', () => {
  for (const f of Object.values(FIX)) {
    const i = interpret(f.state, f.local, f.now);
    if (plan(i).concept !== 'thinking') continue;
    ok(['reasoning', 'interpreting'].includes(i.activity) && f.state.activities.some((c) => c.activity === i.activity), 'thinking only while the model writes or a request is read');
  }
  ok(plan(intentOf('reasoning_model')).concept === 'thinking' && plan(intentOf('interpreting_voice')).concept === 'thinking', 'and it is drawn then');
});

test('never listening without a live capture', () => {
  const f = fixture('listening_local');
  for (const voice of [{ ...f.local.voice, mic_capturing: false }, { ...f.local.voice, mic_capturing: false, at: 0 }, { ...f.local.voice, mode: 'text_only' }]) {
    ok(interpret(f.state, { connection: 'ok', voice }, f.now).concept !== 'listening', 'no capture, no listening');
  }
  ok(intentOf('listening_local').concept === 'listening' && intentOf('listening_local').level === 0.4, 'a live capture with its measured level');
  ok(intentOf('listening_server').concept === 'listening', 'the hub reports a capture');
  // a level only ever comes from this page's own voice report: an audio field forged on a server candidate moves nothing
  const forged = clone(fixture('searching').state);
  forged.activities[0].audio = 'mic';
  forged.primary.audio = 'mic';
  const fi = interpret(forged, { connection: 'ok', voice: { ...f.local.voice, mic_capturing: false } }, f.now);
  ok(fi.activity === 'searching' && fi.audio === null && fi.level === null, 'a forged audio field drives no level');
  const st = clone(fixture('listening_server').state);
  ok(interpret(st, { connection: 'ok', voice: { ...f.local.voice, mic_capturing: false } }, f.now).concept !== 'listening', 'this page\'s report replaces the hub\'s');
});

test('never speech while muted', () => {
  const f = fixture('speaking_voice');
  const v = { mic_capturing: false, speaking: true, output_muted: true, mode: 'voice_text', level: 0.5, at: f.now };
  ok(interpret(f.state, { connection: 'ok', voice: v }, f.now).activity !== 'responding', 'muted');
  ok(interpret(f.state, { connection: 'ok', voice: { ...v, output_muted: false, mode: 'text_only' } }, f.now).activity !== 'responding', 'text only');
  ok(interpret(f.state, { connection: 'ok', voice: { ...v, output_muted: false } }, f.now).activity === 'responding', 'speaking, heard');
});

test('never typing or interaction without the clock', () => {
  const f = fixture('idle_resting');
  const typing = (at, now) => interpret(f.state, { connection: 'ok', typingAt: at, interactedAt: at }, now);
  ok(typing(f.now - 1000, f.now).interaction.includes('user_typing') && typing(f.now - 1000, f.now).activity === 'idle', 'typing a second ago');
  ok(!typing(f.now - 10000, f.now).interaction.includes('user_typing'), 'typing ten seconds ago is over');
  ok(typing(f.now - 120000, f.now).activity === 'resting', 'an interaction two minutes ago no longer counts');
  ok(!typing(f.now - 1000, NaN).interaction.includes('user_typing') && typing(f.now - 1000, undefined).activity === 'resting', 'no clock, no time-bound claim');
});

test('never a percentage', () => {
  for (const [name, f] of Object.entries(FIX)) {
    const i = interpret(f.state, f.local, f.now);
    ok(!/%|percent/.test(i.text), `${name}: no percentage`);
    if (i.step) ok(new RegExp(`step ${i.step.index} of ${i.step.of}`).test(i.text), `${name}: the stage instead`);
  }
});

test('the lead is total and does not depend on input order', () => {
  const singles = Object.entries(FIX).filter(([, f]) => f.local.connection === 'ok' && f.state.activities.length === 1).map(([n, f]) => [n, f.state.activities[0]]);
  ok(singles.length >= 20, 'enough single-activity states');
  const order = (a, b) => (RANK[b.priority] - RANK[a.priority]) || ((b.since ?? 0) - (a.since ?? 0)) || (ACTIVITIES.indexOf(a.activity) - ACTIVITIES.indexOf(b.activity));
  for (const [na, a] of singles) for (const [nb, b] of singles) {
    if (na === nb) continue;
    const st = (list) => ({ schema: 'nsf.presence.state/1', primary: list[0], activities: list, condition: ['healthy'], interaction: [], sources: {}, signals: {} });
    const x = interpret(st([a, b]), { connection: 'ok' }, 0), y = interpret(st([b, a]), { connection: 'ok' }, 0);
    ok(x.activity === y.activity && x.concept === y.concept && JSON.stringify(x.states) === JSON.stringify(y.states), `${na} with ${nb}: one lead in either order`);
    const want = order(a, b) <= 0 ? a : b;
    ok(x.activity === want.activity, `${na} with ${nb}: ${want.activity} leads (rank, then newest, then the contract's order)`);
  }
  // the rank comes from the priority class, never from a number the state carries
  const forged = interpret({ schema: 'nsf.presence.state/1', activities: [{ activity: 'reading', priority: 'background', rank: 99, since: 9 },
    { activity: 'searching', priority: 'foreground', rank: 0, since: 1 }], condition: [], interaction: [] }, { connection: 'ok' }, 0);
  ok(forged.activity === 'searching' && forged.others[0].rank === RANK.background, 'a forged rank promotes nothing');
  // an exact tie: same rank, same time
  const t = (activity) => ({ activity, priority: 'foreground', since: 5 });
  const tie = (list) => interpret({ schema: 'nsf.presence.state/1', primary: list[0], activities: list, condition: [], interaction: [] }, { connection: 'ok' }, 0).activity;
  ok(tie([t('reading'), t('searching')]) === 'searching' && tie([t('searching'), t('reading')]) === 'searching', 'an exact tie follows the contract\'s order');
  // the connection overrides everything
  ok(interpret(fixture('question_fresh').state, { connection: 'disconnected' }, 0).state === 'disconnection', 'a lost connection leads');
});

test('overlay order', () => {
  const st = clone(fixture('blend_background_beside').state);
  const lead = (cond) => overlayOf(plan(interpret({ ...st, condition: cond }, { connection: 'ok' }, 0)));
  ok(lead(['awaiting_permission', 'error', 'network_degraded']) === 'question', 'a question first');
  ok(lead(['error', 'resource_constrained']) === 'alert', 'then a failed task');
  ok(lead(['network_degraded']) === 'degraded', 'then degraded operation');
  ok(lead([]) === 'orbit', 'then background work');
  const i = interpret({ ...st, condition: ['awaiting_permission', 'network_degraded'] }, { connection: 'ok' }, 0);
  ok(JSON.stringify(i.states) === JSON.stringify(['research', 'owner', 'degraded']), `keys in order: ${i.states}`);
});

test('reduced motion changes motion only', () => {
  const look = (s) => [s.tone, s.width, !!s.fill, !!s.dash];
  for (const [name, f] of Object.entries(FIX)) {
    const scene = plan(interpret(f.state, f.local, f.now));
    const shown = Object.entries(scene.slots).filter(([, s]) => s.visible !== false);
    for (const reduced of [true, false]) {
      const e = new MotionEngine();
      e.reduced = reduced;
      e.setScene(scene, { t: 0, instant: true });
      e.step(1 / 60, 3.7);
      const drawn = [...e.slots].filter(([, s]) => s.pos && s.opacity > 0.02);
      ok(JSON.stringify(drawn.map(([k]) => k).sort()) === JSON.stringify(shown.map(([k]) => k).sort()), `${name}: the same slots ${reduced ? 'reduced' : 'in full motion'}`);
      for (const [k, s] of drawn) ok(JSON.stringify(look(s)) === JSON.stringify(look(scene.slots[k])), `${name}.${k}: the same look`);
      if (reduced) for (const [k, s] of drawn) ok(s.pos.every((v, j) => Math.abs(v - e.slots.get(k).base[j]) < 1e-9), `${name}.${k}: drawn still where it was planned`);
    }
  }
});

// ---- re-planning: the controller re-plans exactly when planKey changes (presence.mjs commit) ----------------------
test('equal plan keys give equal plans', () => {
  const pool = [];
  const add = (label, intent) => pool.push([label, intent]);
  for (const [name, f] of Object.entries(FIX)) add(name, interpret(f.state, f.local, f.now));
  // every blend fixture with its partner moved through the activities and priorities a task really passes through
  for (const name of ['blend_research_reasoning', 'blend_research_consolidation', 'nearmiss_research_writing', 'blend_background_beside']) {
    const f = fixture(name);
    for (const activity of ['reasoning', 'consolidating', 'generating', 'learning', 'searching', 'executing']) {
      for (const priority of ['foreground', 'background', 'tool', 'communication']) {
        const st = clone(f.state);
        Object.assign(st.activities[st.activities.length - 1], { activity, priority, concept: null });
        add(`${name}/${activity}/${priority}`, interpret(st, f.local, f.now));
      }
    }
  }
  // the lead's own priority, the conditions, a server concept
  for (const name of ['task_finished', 'background_finished', 'blend_background_beside', 'predicting', 'searching']) {
    const f = fixture(name);
    for (const priority of ['foreground', 'background', 'communication']) for (const condition of [[], ['error'], ['awaiting_permission'], ['network_degraded']]) {
      const st = clone(f.state);
      st.activities[0].priority = priority;
      st.condition = condition;
      if (st.activities.length === 1) st.activities.push({ activity: 'learning', priority: 'background', since: 1 });
      add(`${name}/${priority}/${condition}`, interpret(st, f.local, f.now));
    }
  }
  const byKey = new Map();
  for (const [label, intent] of pool) for (const size of Object.keys(SIZES)) {
    const key = planKey(intent, size, null), drawn = json(plan(intent, { size }));
    const seen = byKey.get(key);
    if (seen) ok(seen[1] === drawn, `${label} at ${size}: equal keys, equal plans (as ${seen[0]})`);
    else byKey.set(key, [label, drawn]);
  }
  ok(byKey.size >= 100, `many distinct plans compared (${byKey.size})`);
  // the changes live pages miss without it (review H1)
  const f = fixture('blend_research_reasoning');
  const at = (change) => { const st = clone(f.state); change(st.activities[1], st); return interpret(st, f.local, f.now); };
  const k0 = planKey(interpret(f.state, f.local, f.now), 'normal', null);
  ok(planKey(at((c) => { c.activity = 'consolidating'; }), 'normal', null) !== k0, 'the partner changes kind at the same priority: a new key');
  ok(planKey(at((c) => { c.activity = 'generating'; }), 'normal', null) !== k0, 'the blend ends: a new key');
  ok(planKey(at((c) => { c.priority = 'background'; }), 'normal', null) !== k0, 'the partner\'s priority changes: a new key');
  ok(planKey(at((c, st) => { st.activities[0].priority = 'background'; }), 'normal', null) !== k0, 'the lead\'s priority changes: a new key');
  ok(planKey(interpret(f.state, f.local, f.now + 5000), 'normal', null) === k0 && planKey(clone(interpret(f.state, f.local, f.now)), 'normal', null) === k0, 'nothing changes: the same key');
  ok(planKey(interpret(f.state, f.local, f.now), 'compact', null) !== k0 && planKey(interpret(f.state, f.local, f.now), 'normal', { v: 1 }) !== k0, 'size and spec count');
  // the review's older gap: a finished task in the foreground or in the background, beside background work
  const fin = (priority) => ({ concept: 'achievement', activity: 'responding', priority, condition: [], others: [{ activity: 'learning', priority: 'background' }] });
  ok(planKey(fin('foreground')) !== planKey(fin('background')) && overlayOf(plan(fin('foreground'))) === 'orbit' && overlayOf(plan(fin('background'))) === null, 'the lead\'s priority decides the dot, and the key');
  // which of the others is the partner counts: the partner is the accent, the rest may orbit
  const pair = (a, b) => ({ concept: 'researching', activity: 'searching', priority: 'foreground', condition: [], others: [a, b] });
  const x = pair({ activity: 'reasoning', priority: 'background' }, { activity: 'generating', priority: 'foreground' });
  const y = pair({ activity: 'generating', priority: 'background' }, { activity: 'reasoning', priority: 'foreground' });
  ok(planKey(x) !== planKey(y) && overlayOf(plan(x)) === null && overlayOf(plan(y)) === 'orbit', 'the partner taken from the others: a different key, a different plan');
  // subtle is read on its own: a hand-built intent says it without a background priority
  const sub = (subtle) => ({ concept: 'ideation', activity: 'predicting', priority: 'foreground', subtle, condition: [], others: [] });
  ok(planKey(sub(true)) !== planKey(sub(false)) && overlayOf(plan(sub(true))) === 'orbit' && overlayOf(plan(sub(false))) === null, 'subtle counts');
  for (const p of [null, undefined, 7, 'x', {}]) assert.doesNotThrow(() => ok(typeof planKey(p) === 'string', 'a key for anything'), `planKey(${p})`);
});

// ---- the overlay slots: m5 and a3 are always the overlay's when one is due --------------------------------------
test('the overlay slots are the overlay\'s', () => {
  const due = (concept, cond) => (concept !== 'asking' && cond.includes('awaiting_permission') ? 'question'
    : concept !== 'error' && cond.includes('error') ? 'alert' : cond.includes('network_degraded') || cond.includes('resource_constrained') ? 'degraded' : null);
  for (const [name, f] of Object.entries(FIX)) {
    if (f.local.connection !== 'ok') continue;
    for (const cond of [['awaiting_permission'], ['error'], ['network_degraded'], ['resource_constrained'], ['error', 'network_degraded']]) {
      const i = interpret({ ...f.state, condition: cond }, f.local, f.now);
      if (i.unknown) continue;
      const want = due(i.concept, cond);
      if (!want) continue;
      for (const size of ['normal', 'compact', 'expanded']) ok(overlayOf(plan(i, { size })) === want, `${name} (${i.concept}) with ${cond} at ${size}: the whole ${want} mark`);
    }
  }
  // the asking figure is the question itself: no second question mark on it
  ok(intentOf('question_fresh').concept === 'asking' && overlayOf(plan(intentOf('question_fresh'))) !== 'question', 'asking: no question overlay');
  // a recorded prediction or an imagined record (ideation, experiment use a3) while a question waits: the whole mark
  for (const name of ['predicting', 'simulating']) {
    const f = fixture(name);
    const i = interpret({ ...f.state, condition: ['awaiting_permission'] }, f.local, f.now);
    const s = plan(i);
    ok(['ideation', 'experiment'].includes(s.concept) && overlayOf(s) === 'question', `${name}: the question's hook and its dot`);
    ok(overlayOf(plan(interpret({ ...f.state, condition: ['error'] }, f.local, f.now))) === 'alert', `${name}: both halves of the "!"`);
    ok(overlayOf(plan(interpret({ ...f.state, condition: ['network_degraded'] }, f.local, f.now))) === 'degraded', `${name}: both halves of the broken ring`);
    ok(intentOf(name).subtle && overlayOf(plan(intentOf(name))) === 'orbit', `${name}: background work shows its dot`);
  }
  // every plan validates, the fallback path too (it re-applies the overlays)
  const concepts = [...CANONICAL_NAMES, ...SYSTEM_NAMES, 'comparing', 'evaluating evidence', 'harmonising tidal folklore', 'qqq', ''];
  for (const concept of concepts) for (const condition of [[], ['awaiting_permission'], ['error'], ['network_degraded']]) for (const subtle of [false, true]) {
    for (const size of Object.keys(SIZES)) {
      const s = plan({ concept, condition, subtle, priority: 'foreground', others: [{ activity: 'reasoning', priority: 'background' }] }, { size });
      ok(validateScene(s).length === 0, `${concept}/${condition}/${subtle} at ${size}: valid (${s.tier})`);
    }
  }
});

// ---- the document's promises are tests that ran ------------------------------------------------------------------
const promised = [...DOC.replace(/\s+/g, ' ').matchAll(/\(test: `([^`]+)`\)/g)].map((m) => m[1]);
ok(promised.length >= 12, 'the document ties its promises to tests');
for (const name of promised) ok(ran.has(name), `the document's test "${name}" exists and ran`);

console.log(`presence cognitive checks passed: ${checks} (${sites.size} distinct checks in ${ran.size} named tests)`);
