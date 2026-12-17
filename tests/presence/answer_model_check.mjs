// The answer model under node (LIVING package S2a; src/neuroscifi/presence/web/answer-model.mjs): every rule of the
// chooser with a report that just matches and one that just misses; the misleading cases of CRITIC_SURFACES.md
// (a supported verdict with a contradicting group, the count sentence in answer[0], dates that are not event dates, a
// rejected or degraded model answer on Pocket); the caution table's order and folding (V3-3); totality and determinism
// over generated JSON; hostile strings stay strings; the validator; the evidence edges (V3-4).
// Run by tests/presence/test_answer_model.py (which also holds the allow-list completeness test of V3-3).
import assert from 'node:assert/strict';
import fs from 'node:fs';

const M = await import('../../src/neuroscifi/presence/web/answer-model.mjs');
const { factsFromConsole, factsFromPocket, chooseForm, cautions, unknownCautions, compose, validateResponse, evidenceEdges,
  CAUTIONS, conflictWords, FORMS, UNKNOWN } = M;

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; };
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks++; };
const clone = (x) => JSON.parse(JSON.stringify(x));
const ids = (list) => list.map((c) => c.id);

// ---- fixtures: a console task and the Pocket task the Pocket server would send for it ------------------------------

const ID = '0f8fad5b-d9cb-469f-a165-70867728950e';
function source(n, extra = {}) {
  return { n, title: `Page ${n}`, url: `http://site${n}.example/p`, domain: `site${n}.example`, published_at: 1782864000 + n,
    retrieved_at: 1795176360, retrieval_mode: 'live', kind: 'page', cited: true,
    flags: { boilerplate_removed: 0, hidden_removed: 0, injection: [], js_suspected: false, quarantined_sentences: 0, truncated: false },
    ...extra };
}
function sentence(text, citations, state = 'supported', extra = {}) {
  return { text, citations, claims: ['C1'], states: { C1: state }, hedged: false, ...extra };
}
function report(extra = {}) {
  return {
    question: 'How long is the Varnel River?', mode: 'quick_lookup', as_of: 1795176360, live: true,
    answer: [{ text: '3 sources read; 2 statement clusters had usable evidence.', type: 'template', citations: [1, 2],
      confidence: null, status: 'summary' },
    { text: 'The Varnel River is 412 km long.', type: 'quote', citations: [1, 2], corroborating: [2], confidence: 0.9,
      status: 'corroborated', copies: 2, independent_sources: 2,
      verification: { state: 'supported', category: 'stable', basis: 'corroboration', reason: 'two groups' } }],
    findings: [], contradictions: [], uncertainties: [], limitations: [],
    freshness: { class: 'stable', window_seconds: null, satisfied: true, newest_source_at: 1782864002 },
    sources: [source(1), source(2), source(3, { cited: false })], verdict: null, comparison: null, methodology: null,
    usage: {}, budget: null, sense: null, set_aside: {},
    reasoning: { generated_by: 'model:qwen3', status: 'model', label: 'x', reason: null,
      answer: [sentence('The Varnel River is 412 km long.', [1, 2])], rejected: [], gaps: [], critique: null, usage: {} },
    generated_by: 'model:qwen3',
    ...extra,
  };
}
// reasoning.py window_note: the question names a period and nothing the answer rests on is dated inside it
const WINDOW = { text: 'NeuroSF note: no sentence of this answer rests on a statement dated within the period the question asks about (the last 31 days).',
  by: 'rules', window_seconds: 2678400, claims: 1, undated: 0 };
const task = (r, extra = {}) => ({ id: ID, objective: r?.question ?? 'q', mode: r?.mode ?? 'quick_lookup', status: 'completed', result: r, ...extra });

// pocket/server.py phone_report and task_detail as they are since LIVING S2b-1, restated for the fields this module
// reads (tested against the real server in tests/presence/test_answer_model.py)
const STATES = ['supported', 'disputed', 'insufficient', 'conflicting', 'temporally_unresolved', 'not_evaluated'];
const stateOf = (v) => (STATES.includes(v?.state) ? v.state : null);
const count = (l) => (Array.isArray(l) ? l.length : null);
function pocketOf(t) {
  const old = oldPocketOf(t).report;
  const r = t.result;
  const x = r.reasoning;
  const model = typeof x?.generated_by === 'string' && x.generated_by.startsWith('model:');
  const STATUSES = ['model', 'rejected', 'degraded', 'not_configured', 'disabled', 'no_evidence', 'unavailable', 'unauthorised', 'error'];
  return { id: t.id, objective: t.objective, status: t.status, stage: null, mode: t.mode, report: { ...old,
    reasoning: x ? { ...old.reasoning,
      answer: model ? x.answer.map((s, i) => ({ ...old.reasoning.answer[i], hedged: s.hedged === true, insufficiency: s.insufficiency === true })) : [],
      status: STATUSES.includes(x.status) ? x.status : null, abstained: x.abstained === true,
      gaps: (x.gaps ?? []).map((g) => g.text).filter(Boolean), rejected_count: count(x.rejected),
      period: x.period ? { text: x.period.text, window_seconds: x.period.window_seconds, undated: x.period.undated } : null } : null,
    answer: r.answer.map((a, i) => ({ ...old.answer[i], copies: a.copies ?? null, independent_sources: a.independent_sources ?? null, state: stateOf(a.verification) })),
    verdict: r.verdict ? { ...old.verdict, state: stateOf(r.verdict),
      independent_groups: r.verdict.independent_groups ? { ...r.verdict.independent_groups } : null,
      contradicting: (r.verdict.contradicting ?? []).filter((y) => typeof y === 'string') } : null,
    contradictions: r.contradictions.map((c) => ({ reason: c.reason, assessment: c.assessment, verdict: c.verdict === true,
      a: { text: c.a.text, citation: c.a.citation, id: c.a.id ?? null }, b: { text: c.b.text, citation: c.b.citation, id: c.b.id ?? null } })),
    freshness: { ...old.freshness, window_seconds: r.freshness?.window_seconds ?? null },
    sources: r.sources.map((s, i) => ({ ...old.sources[i], cited: typeof s.cited === 'boolean' ? s.cited : null,
      flags: { injection: count(s.flags?.injection), truncated: Boolean(s.flags?.truncated || s.flags?.truncated_extraction),
        js_suspected: Boolean(s.flags?.js_suspected), hidden_removed: s.flags?.hidden_removed ?? 0 },
      future_published_at: s.future_published_at ?? null, date_source: s.date_source === 'search_engine' ? 'search_engine' : null,
      source_type: s.source_type === 'tertiary' ? 'tertiary' : null })),
    findings: (r.findings ?? []).map((f) => ({ statement: f.statement, citations: f.citations, status: f.status, state: stateOf(f.verification) })),
    totals: Object.fromEntries(['answer', 'contradictions', 'uncertainties', 'limitations', 'sources', 'findings'].map((k) => [k, count(r[k])])),
    comparison: r.comparison && r.comparison.items?.length === 2 ? { items: r.comparison.items, rows: r.comparison.rows, rows_total: r.comparison.rows.length } : null,
    methodology_rows: count(r.methodology),
    sense: r.sense ? { label: r.sense.label ?? r.sense.sense, note: r.sense.note ?? null } : null,
    set_aside_count: Object.keys(r.set_aside ?? {}).length + (r.sense?.set_aside ?? []).length,
    monitoring: r.monitoring ? { below_threshold: r.monitoring.below_threshold === true, decision: r.monitoring.decision ?? null,
      sufficiency: { enough: typeof r.monitoring.sufficiency?.enough === 'boolean' ? r.monitoring.sufficiency.enough : null, why: r.monitoring.sufficiency?.why ?? [] } } : null,
    table: r.dependencies != null || r.change != null,
    answered_from_memory: r.memory?.answered_from_memory === true,
  } };
}
// the shape a phone saved before S2b-1 (its vault keeps the report as it arrived)
function oldPocketOf(t) {
  const r = t.result;
  const x = r.reasoning;
  const model = typeof x?.generated_by === 'string' && x.generated_by.startsWith('model:');
  return { id: t.id, objective: t.objective, status: t.status, stage: null, mode: t.mode, report: {
    live: Boolean(r.live),
    reasoning: x ? { generated_by: model ? x.generated_by : 'template',
      answer: model ? x.answer.map((s) => ({ text: s.text, citations: s.citations, states: [...new Set(Object.values(s.states ?? {}))].sort(), flagged: Boolean(s.flag) })) : [],
      note: x.note?.text ?? null, unanswered: x.unanswered?.text ?? null } : null,
    answer: r.answer.map((a) => ({ text: a.text, type: a.type === 'quote' ? 'quote' : 'template', citations: a.citations, status: a.status, confidence: a.confidence })),
    verdict: r.verdict ? { label: r.verdict.label, confidence: r.verdict.confidence, statement: r.verdict.statement, citations: r.verdict.citations } : null,
    contradictions: r.contradictions.map((c) => ({ reason: c.reason, assessment: c.assessment, a: c.a, b: c.b })),
    uncertainties: r.uncertainties, limitations: r.limitations,
    freshness: { class: r.freshness?.class ?? '', satisfied: Boolean(r.freshness?.satisfied), newest_source_at: r.freshness?.newest_source_at ?? null },
    sources: r.sources.map((s) => ({ n: s.n, title: s.title, url: s.url, domain: s.domain, published_at: s.published_at, retrieved_at: s.retrieved_at, retrieval_mode: s.retrieval_mode === 'cache' ? 'cache' : 'live' })),
  } };
}
const consoleForm = (r, extra) => chooseForm(factsFromConsole(task(r, extra)));
const pocketForm = (r) => chooseForm(factsFromPocket(oldPocketOf(task(r))));
const verdict = (extra = {}) => ({ statement: 'the Varnel River is 412 km long', shape: 'value', category: 'stable', label: 'supported',
  state: 'supported', basis: 'corroboration', confidence: 0.9, citations: [1, 2], supporting: ['a', 'b'], contradicting: [],
  reasons: [], independent_groups: { supporting: 2, contradicting: 0 }, ...extra });
const contradiction = { a: { id: 'a', text: 'It is 412 km long.', type: 'quote', citation: 1, domain: 'site1.example' },
  b: { id: 'b', text: 'It is 520 km long.', type: 'quote', citation: 3, domain: 'site3.example' },
  reason: 'value_mismatch', description: 'The sources give different lengths.', values: ['412', '520'], assessment: 'unresolved' };

// ---- the chooser: every rule, just matched and just missed -----------------------------------------------------------

eq(consoleForm(null), { form: 'document', rule: 'no-report' }, 'no report: document');
eq(consoleForm(report()), { form: 'brief', rule: 'brief' }, 'one accepted model sentence: brief');

// model-answer-not-used: absent, template, rejected, degraded, an empty answer; just missed: status model with one sentence
for (const [what, x] of [['absent', undefined], ['template', { generated_by: 'template', status: 'not_configured', answer: [] }],
  ['rejected', { generated_by: 'template', status: 'rejected', answer: [], unanswered: { text: 'Not established.', by: 'rules' } }],
  ['degraded', { generated_by: 'template', status: 'degraded', answer: [] }],
  ['model but no sentence', { generated_by: 'model:qwen3', status: 'model', answer: [] }],
  ['model name with a status that is not model', { generated_by: 'model:qwen3', status: 'error', answer: [sentence('x', [1])] }]]) {
  const r = report();
  if (x === undefined) delete r.reasoning; else r.reasoning = x;
  eq(consoleForm(r), { form: 'document', rule: 'model-answer-not-used' }, `model answer ${what}: document`);
}
eq(consoleForm(report({ reasoning: 'not an object' })), { form: 'document', rule: 'model-answer-not-used-unknown' }, 'a malformed model answer: document');

// scientific-methodology: matched with one methodology row; missed with none, and with the rows on another kind
eq(consoleForm(report({ mode: 'scientific', methodology: [{ source: 1, design: 'trial', sample: '40', kind: 'study', preprint: false, year: 2024 }] })),
  { form: 'document', rule: 'scientific-methodology' }, 'scientific kind with methodology: document');
eq(consoleForm(report({ mode: 'scientific', methodology: [] })).form, 'brief', 'scientific kind without methodology: not this rule');
eq(consoleForm(report({ mode: 'deep_research', methodology: [{ source: 1 }] })).form, 'brief', 'methodology on another kind: not this rule');

// verdict: a verdict and sources read; missed with no source read (the console's guard)
eq(consoleForm(report({ mode: 'fact_verification', verdict: verdict() })), { form: 'verdict', rule: 'verdict' }, 'a verdict over sources read: verdict');
eq(consoleForm(report({ mode: 'fact_verification', verdict: verdict(), sources: [] })).form, 'brief', 'a verdict with no source read is not drawn as a verdict');
const noGroups = verdict();
delete noGroups.independent_groups;
eq(consoleForm(report({ verdict: noGroups })), { form: 'document', rule: 'verdict-unknown' }, 'a verdict without its group counts: document (its contradiction could not be said)');

// compare: one row matches, no row misses
const comparison = { items: ['Zig', 'Rust'], rows: [{ aspect: 'memory safety', A: { text: 'Zig checks at run time.', citations: [1] }, B: { text: 'Rust checks at compile time.', citations: [2] } }] };
eq(consoleForm(report({ mode: 'comparative', comparison })), { form: 'compare', rule: 'compare' }, 'comparison rows: compare');
eq(consoleForm(report({ mode: 'comparative', comparison: { items: ['Zig', 'Rust'], rows: [] } })).form, 'brief', 'a comparison without rows: not compare');

// memory: answered from memory matches; a memory record that says false misses
eq(consoleForm(report({ live: false, memory: { answered_from_memory: true, knowledge_ids: [3] } })), { form: 'memory', rule: 'memory' }, 'answered from memory: memory');
eq(consoleForm(report({ memory: { answered_from_memory: false, knowledge_ids: [3] } })).form, 'brief', 'not answered from memory: not memory');

// brief and findings: two sentences are brief, three are findings
const sentences = (n) => Array.from({ length: n }, (_, i) => sentence(`Statement number ${i + 1}.`, [1 + (i % 2)]));
eq(consoleForm(report({ reasoning: { ...report().reasoning, answer: sentences(2) } })), { form: 'brief', rule: 'brief' }, 'two sentences: brief');
eq(consoleForm(report({ reasoning: { ...report().reasoning, answer: sentences(3) } })), { form: 'findings', rule: 'findings' }, 'three sentences: findings');

// the order: first match wins
eq(consoleForm(report({ mode: 'fact_verification', verdict: verdict(), comparison, memory: { answered_from_memory: true } })).form, 'verdict', 'verdict before compare and memory');
eq(consoleForm(report({ comparison, memory: { answered_from_memory: true } })).form, 'compare', 'compare before memory');
eq(consoleForm(report({ verdict: verdict(), reasoning: { generated_by: 'template', status: 'not_configured', answer: [] } })).form, 'document',
  'with no language model every report is a document (V3-6), a verdict too');

// ---- V3-2: Pocket and its unknown fields -------------------------------------------------------------------------------

eq(pocketForm(report()), { form: 'document', rule: 'model-answer-not-used-unknown' }, 'Pocket: the model answer status is not sent, so document');
const pf = factsFromPocket(oldPocketOf(task(report())));
for (const k of ['comparison', 'methodology', 'memory', 'sense', 'setAside', 'followup', 'review']) eq(pf[k], UNKNOWN, `Pocket: ${k} is unknown`);
eq(pf.model.status, UNKNOWN, 'Pocket: the model status is unknown');
eq(pf.verdict, null, 'Pocket: no verdict is known as none');
eq(pocketForm(report({ verdict: verdict() })).form, 'document', 'Pocket: a verdict is shown inside document');
const pocketUnknown = unknownCautions(pf);
for (const id of ['conflicting', 'temporally-unresolved', 'model-answer', 'model-unavailable', 'injection', 'future-date', 'followup',
  'hedges', 'set-aside', 'word-sense', 'gaps', 'rejected-sentences', 'read-not-cited', 'truncated']) ok(pocketUnknown.includes(id), `Pocket cannot evaluate ${id}`);
eq(unknownCautions(factsFromConsole(task(report()))), [], 'the console can evaluate every caution');

// ---- the misleading cases (CRITIC_SURFACES findings 3, 4) -----------------------------------------------------------

{ // a supported verdict with a contradicting group: the verdict sentence says so, and the caution is never folded
  const r = report({ mode: 'fact_verification', verdict: verdict({ independent_groups: { supporting: 2, contradicting: 1 }, contradicting: ['c'] }),
    contradictions: [contradiction] });
  const resp = compose(factsFromConsole(task(r)));
  eq(resp.form, 'verdict', 'supported with a contradicting group: verdict form');
  eq(resp.lead, 'Supported. 1 group of sources contradicts the checked claim. The sources contradict each other on 1 other point. Claim checked: the Varnel River is 412 km long.', 'the contradiction is said right after the verdict (lead decision (d))');
  const c = resp.cautions.find((x) => x.id === 'contradictions');
  ok(c && c.neverFolded && c.count === 1, 'the contradiction is a caution that is never folded');
  // the same with no group count but a listed contradiction (contradictions[] only)
  const r2 = report({ mode: 'fact_verification', verdict: verdict({ independent_groups: { supporting: 2, contradicting: 0 } }), contradictions: [contradiction] });
  eq(compose(factsFromConsole(task(r2))).lead, 'Supported. The sources contradict each other on 1 point. Claim checked: the Varnel River is 412 km long.', 'a listed contradiction about another point is said as such');
  eq(compose(factsFromPocket(oldPocketOf(task(r)))).form, 'document', 'Pocket: the same report is a document');
  ok(ids(cautions(factsFromPocket(oldPocketOf(task(r))))).includes('contradictions'), 'Pocket: the contradiction is still a caution');
}
{ // the count sentence in answer[0] is never the answer
  const r = report();
  const resp = compose(factsFromConsole(task(r)));
  ok(!resp.lead.includes('sources read'), 'brief does not lead with the count sentence');
  ok(!JSON.stringify(resp.blocks).includes('statement clusters'), 'the count sentence is in no block');
  const quoted = report({ reasoning: { generated_by: 'template', status: 'not_configured', answer: [] } });
  quoted.answer.push(...[2, 3, 4].map((i) => ({ ...quoted.answer[1], text: `Quote ${i}.` })));
  eq(compose(factsFromConsole(task(quoted))).form, 'document', 'quoted items alone (answer[]) never make brief or findings');
}
{ // dates that are not event dates: no timeline is built from findings[].event_at
  const r = report({ question: 'Is drug X safe?', findings: ['A 2019 trial found no harm.', 'Guidance was revised in 2021.', 'A 2023 review agreed.']
    .map((s, i) => ({ statement: s, text: s, type: 'quote', citations: [1], event_at: 1546300800 + i * 63072000, published_at: 1700000000, claims: [], status: 'corroborated', kind: 'finding' })),
  reasoning: { ...report().reasoning, answer: sentences(3) } });
  const resp = compose(factsFromConsole(task(r)));
  ok(!FORMS.includes('timeline'), 'there is no timeline form in nsf.response/1');
  eq(resp.form, 'findings', 'three dated findings are findings, ordered as the report gives them');
}
{ // a rejected or a degraded model answer on Pocket
  for (const status of ['rejected', 'degraded']) {
    const r = report({ reasoning: { generated_by: 'template', status, label: 'x', reason: 'r', answer: [], rejected: [{ text: 'bad', reasons: ['cites nothing'] }],
      gaps: [], critique: null, usage: null, unanswered: { text: 'The evidence read does not establish the length.', by: 'rules' } } });
    const p = compose(factsFromPocket(oldPocketOf(task(r))));
    eq(p.form, 'document', `Pocket: a ${status} model answer is a document`);
    if (status === 'rejected') ok(ids(p.cautions).includes('unanswered'), 'Pocket: the unanswered note is a caution');
    const c = compose(factsFromConsole(task(r)));
    eq(c.form, 'document', `console: a ${status} model answer is a document`);
    ok(ids(c.cautions).includes(status === 'rejected' ? 'model-answer' : 'model-unavailable'), `console: the ${status} model answer is said`);
  }
}
{ // a hedged single sentence while the quoted items include a contested one: brief, with contested never folded
  const r = report({ reasoning: { ...report().reasoning, answer: [sentence('The river is about 412 km long, according to one source.', [1], 'single_source', { hedged: true })] } });
  r.answer.push({ ...r.answer[1], text: 'It is 520 km long.', status: 'contested', citations: [3] });
  const resp = compose(factsFromConsole(task(r)));
  eq(resp.form, 'brief', 'a hedged single sentence is brief');
  const got = ids(resp.cautions);
  ok(got.includes('contested') && got.includes('single-source') && got.includes('hedges'), `contested, single source and hedges are said: ${got}`);
  ok(resp.cautions.find((c) => c.id === 'contested').neverFolded, 'contested is never folded');
}

// ---- the caution table (V3-3) -----------------------------------------------------------------------------------------

// V3-3's severe rows in its order; claim-disputed (B1) is placed by the builder next to contested
eq(ids(CAUTIONS).slice(0, 12), ['contested', 'claim-disputed', 'contradictions', 'conflicting', 'verdict-disputed', 'verdict-insufficient', 'flagged',
  'unanswered', 'partial', 'not-fresh', 'not-live', 'single-source'], 'the severe rows come first, in the order of V3-3');
ok(CAUTIONS.slice(0, 12).every((c) => c.fold === 'never'), 'the severe rows are never folded');
for (const id of ['undated', 'truncated', 'provisional', 'word-sense', 'hedges', 'set-aside']) eq(CAUTIONS.find((c) => c.id === id).fold, 'may', `${id} may fold`);
const firstMild = CAUTIONS.findIndex((c) => c.fold === 'may');
ok(CAUTIONS.slice(firstMild).every((c) => c.fold === 'may'), 'every row that may fold comes after every row that may not');
eq(new Set(ids(CAUTIONS)).size, CAUTIONS.length, 'caution ids are unique');
ok(CAUTIONS.every((c, i) => c.severity === i + 1 && typeof c.words === 'string' && c.words.endsWith('.') && c.fields.length), 'every row has its rank, words and fields');
// the conflict rows joined (ADR-151): every combination's sentence, written out here and not read from the module
{
  const E = 'credible sources conflict, and neither side clearly outweighs the other.';
  const A = 'Sources contradict the claim that was checked';
  const S = 'Sources contradict a statement in this answer';
  const P = 'Sources disagree about part of this answer';
  const D = 'and some contradict each other';
  // c contested, s claim-disputed, o contradictions, n conflicting, v verdict-disputed
  const NAMES = { c: 'contested', s: 'claim-disputed', o: 'contradictions', n: 'conflicting', v: 'verdict-disputed' };
  const Q = 'Sources disagree about part of this answer and contradict a statement in it';
  const V = `${A} and disagree about part of this answer`;
  const W = `${A} and a statement in this answer`;
  const X = `${A}, disagree about part of this answer and contradict a statement in it`;
  const SAID = {
    c: `${P}.`, s: `${S}.`, o: 'Some sources contradict others.', n: `C${E.slice(1)}`, v: 'The sources contradict the claim that was checked.',
    cs: `${Q}.`, co: `${P}.`, so: `${S}, ${D}.`, cso: `${Q}.`, on: `C${E.slice(1)}`,
    cn: `${P}; ${E}`, sn: `${S}; ${E}`, csn: `${Q}; ${E}`, con: `${P}; ${E}`, son: `${S}; ${E}`, cson: `${Q}; ${E}`,
    cv: `${V}.`, cov: `${V}.`, sv: `${W}.`, sov: `${W}, ${D}.`, csv: `${X}.`, csov: `${X}.`, ov: `${A}, ${D}.`,
    nv: `${A}; ${E}`, onv: `${A}; ${E}`, cnv: `${V}; ${E}`, conv: `${V}; ${E}`, snv: `${W}; ${E}`, sonv: `${W}; ${E}`,
    csnv: `${X}; ${E}`, csonv: `${X}; ${E}`,
  };
  eq(Object.keys(SAID).length, 31, 'every combination of the five conflict rows is written out');
  for (const [key, words] of Object.entries(SAID)) {
    const rows = [...key].map((k) => NAMES[k]);
    eq(conflictWords(rows), words, `conflict rows ${rows}`);
    eq(conflictWords(rows.slice().reverse()), words, `conflict rows ${rows}, given in another order`);
    if (rows.length === 1) eq(words, CAUTIONS.find((c) => c.id === rows[0]).words, `${rows[0]} alone keeps its row's words`);
  }
  // no sentence reads as if the sources agreed with each other where a row says they are divided
  for (const [key, words] of Object.entries(SAID)) {
    if (/[con]/.test(key)) ok(/disagree|contradict others|contradict each other|sources conflict/i.test(words), `${key}: the sources are said to be divided`);
    if (key.includes('n')) ok(/neither side clearly outweighs the other/.test(words), `${key}: neither side outweighs`);
    if (key.includes('v')) ok(/the claim that was checked/.test(words), `${key}: the checked claim`);
    if (key.includes('s')) ok(/a statement in (this answer|it)/.test(words), `${key}: the statement`);
    if (key.includes('c')) ok(/disagree about part of this answer/.test(words), `${key}: the part they disagree about`);
    if (key.length > 1) ok(!/^The sources/.test(words), `${key}: never as if all of them`);
  }
  eq([conflictWords([]), conflictWords(['single-source', 'insufficient'])], [null, null], 'no conflict row: no sentence');
  eq(conflictWords(['insufficient', 'contested']), `${P}.`, 'another row never enters the sentence');
}
{
  // each row applies from its own field: one report per row
  const cases = {
    contested: (r) => { r.answer[1].status = 'contested'; },
    contradictions: (r) => { r.contradictions = [contradiction]; },
    conflicting: (r) => { r.answer[1].verification.state = 'conflicting'; },
    'verdict-disputed': (r) => { r.verdict = verdict({ label: 'disputed', state: 'disputed' }); },
    'verdict-insufficient': (r) => { r.verdict = verdict({ label: 'insufficient', state: 'insufficient' }); },
    flagged: (r) => { r.reasoning.answer[0].flag = { problem: 'overstated', note: 'n' }; },
    unanswered: (r) => { r.reasoning.unanswered = { text: 'Not established.', by: 'rules' }; },
    partial: (r) => { r.limitations = ['cancelled by request: partial report']; },
    'not-fresh': (r) => { r.freshness.satisfied = false; },
    'not-live': (r) => { r.sources[0].retrieval_mode = 'cache'; },
    'single-source': (r) => { r.sources[1].cited = false; },
    insufficient: (r) => { r.answer[1].status = 'insufficient'; },
    'claim-disputed': (r) => { r.answer[1].verification.state = 'disputed'; },
    'weak-evidence': (r) => { r.monitoring = { below_threshold: true, decision: 'answer', sufficiency: { enough: true } }; },
    'outside-period': (r) => { r.reasoning.period = { ...WINDOW }; },
    'retrieval-failures': (r) => { r.limitations = ['openwebsearch/brave: ERR_BAD_REQUEST: Request failed with status code 429']; },
    'temporally-unresolved': (r) => { r.answer[1].verification.state = 'temporally_unresolved'; },
    'not-evaluated': (r) => { r.verdict = verdict({ state: 'not_evaluated', label: 'insufficient' }); },
    'model-answer': (r) => { r.reasoning = { generated_by: 'template', status: 'rejected', answer: [], rejected: [], gaps: [] }; },
    'model-unavailable': (r) => { r.reasoning = { generated_by: 'template', status: 'unavailable', answer: [], rejected: [], gaps: [] }; },
    'rules-note': (r) => { r.verdict = verdict({ label: 'insufficient', state: 'insufficient' }); r.reasoning.note = { text: 'A note.', by: 'rules' }; },
    'caution-lines': (r, t) => { t.caution = { answer: [null, { text: 'These pages may share one origin.' }], verdict: null }; },
    injection: (r) => { r.sources[0].flags.injection = [{ pattern: 'ignore_previous', count: 1 }]; },
    'future-date': (r) => { r.sources[0].future_published_at = 1999999999; },
    followup: (r, t) => { t.resolved_followup = { question: 'How long is the Varnel River?', subject: 'Varnel', anaphor: 'it', previous: 'x' }; },
    budget: (r) => { r.limitations = ['budget_exhausted: budget exhausted: max_requests']; },
    'other-uncertainties': (r) => { r.uncertainties = ['The two groups may share one origin.']; },
    undated: (r) => { r.sources[0].published_at = null; },
    truncated: (r) => { r.sources[0].flags.truncated = true; },
    provisional: (r) => { r.answer[1].status = 'provisional'; },
    'word-sense': (r) => { r.sense = { name: 'Mercury', sense: 'planet', label: 'the planet', by: 'rules', others: ['element'], sources: {}, set_aside: [], note: 'n' }; },
    hedges: (r) => { r.reasoning.answer[0].hedged = true; },
    'set-aside': (r) => { r.set_aside = { 'http://x.example/': 'another sense' }; },
    limitations: (r) => { r.limitations = ['Extractive synthesis: statements are quoted from sources, not generated.']; },
    gaps: (r) => { r.reasoning.gaps = [{ text: 'An independent measurement.', by: 'model' }]; },
    'rejected-sentences': (r) => { r.reasoning.rejected = [{ text: 'x', reasons: ['y'] }]; },
    'search-date': (r) => { r.sources[0].date_source = 'search_engine'; r.sources[0].search_published_at = 1; },
    tertiary: (r) => { r.sources[0].source_type = 'tertiary'; },
    'needs-javascript': (r) => { r.sources[0].flags.js_suspected = true; },
    'hidden-removed': (r) => { r.sources[0].flags.hidden_removed = 2; },
    'read-not-cited': () => {},
  };
  const baseline = ids(cautions(factsFromConsole(task(report()))));
  eq(baseline, ['read-not-cited'], 'the plain report has only the read-but-not-cited note');
  eq(Object.keys(cases).sort(), ids(CAUTIONS).sort(), 'every caution row has a case here');
  for (const [id, set] of Object.entries(cases)) {
    const r = report();
    const t = task(r);
    set(r, t);
    const got = cautions(factsFromConsole(t));
    ok(ids(got).includes(id), `${id} applies from its field (got ${ids(got)})`);
    for (let i = 1; i < got.length; i++) ok(got[i - 1].severity < got[i].severity, 'cautions come in severity order');
    const resp = compose(factsFromConsole(t));
    ok(validateResponse(resp).ok, `${id}: a valid response`);
    ok(resp.cautions.some((c) => c.id === id && c.words === CAUTIONS.find((row) => row.id === id).words), `${id}: shown with its fixed words`);
  }
}

// ---- the response ---------------------------------------------------------------------------------------------------

{
  const resp = compose(factsFromConsole(task(report())));
  eq(Object.keys(resp), ['schema', 'form', 'rule', 'question', 'lead', 'blocks', 'trust', 'cautions', 'disclosures'], 'the keys of nsf.response/1');
  eq(resp.lead, 'The Varnel River is 412 km long.', 'brief leads with the model sentence');
  eq(resp.blocks, [{ type: 'sentence', text: 'The Varnel River is 412 km long.', citations: [1, 2], states: ['supported'], flagged: false }], 'brief: one sentence block');
  eq(resp.trust.words, '3 sources read, 2 cited; no disagreement was found; read live; written by the model from the evidence, each sentence checked.', 'the trust line in words');
  eq(resp.disclosures.map((d) => d.id), ['sources', 'evidence', 'limits', 'how', 'full'], 'every response keeps sources, evidence, limits, how it was made and the full report one step away');
  const mem = compose(factsFromConsole(task(report({ live: false, memory: { answered_from_memory: true } }))));
  ok(mem.blocks.some((b) => b.type === 'note' && b.words === 'From what I already know.') && mem.blocks.some((b) => b.type === 'action' && b.id === 'research-web'),
    'memory says where the answer came from and offers research on the web');
  const doc = compose(factsFromConsole(task(report({ reasoning: { generated_by: 'template', status: 'not_configured', answer: [] }, contradictions: [contradiction] }))));
  eq(doc.blocks, [{ type: 'document', sections: ['answer', 'contradictions', 'freshness', 'sources'] }], 'document names the sections of today\'s report it has');
  const cmp = compose(factsFromConsole(task(report({ comparison }))));
  eq(cmp.lead, 'Zig and Rust, compared on 1 aspect.', 'compare leads with the two things');
  eq(cmp.blocks[1], { type: 'row', aspect: 'memory safety', A: { text: 'Zig checks at run time.', citations: [1] }, B: { text: 'Rust checks at compile time.', citations: [2] } }, 'a comparison row');
}

// ---- the validator ----------------------------------------------------------------------------------------------------

{
  const good = compose(factsFromConsole(task(report({ verdict: verdict({ independent_groups: { supporting: 1, contradicting: 1 } }) }))));
  ok(validateResponse(good).ok, 'a composed verdict is valid');
  const bad = [
    ['an extra key', (r) => { r.html = '<b>x</b>'; }],
    ['an unknown form', (r) => { r.form = 'timeline'; }],
    ['an unknown rule', (r) => { r.rule = 'model-said-so'; }],
    ['a block that does not fit the form', (r) => { r.blocks = [{ type: 'document', sections: [] }]; }],
    ['a block with an extra key', (r) => { r.blocks[0].onclick = 'x'; }],
    ['a caution with other words', (r) => { r.cautions[0].words = 'All good.'; }],
    ['a severe caution marked as folded', (r) => { r.cautions[0].neverFolded = false; }],
    ['cautions out of order', (r) => { r.cautions.reverse(); }],
    ['no full report', (r) => { r.disclosures = r.disclosures.filter((d) => d.id !== 'full'); }],
    ['a function value', (r) => { r.trust.words = () => 'x'; }],
    ['a verdict that hides its contradiction', (r) => { r.lead = 'Supported. Claim checked: the Varnel River is 412 km long.'; }],
    ['a verdict whose claim, not its sentence, says "contradict"', (r) => { r.lead = 'Supported. Claim checked: no source contradicts it.'; }],
    ['an empty lead outside document', (r) => { r.lead = ''; }],
    ['a non-integer citation', (r) => { r.blocks[0].citations = [1.5]; }],
  ];
  ok(good.cautions.length >= 2, 'the fixture has several cautions');
  for (const [what, spoil] of bad) {
    const r = clone(good);
    spoil(r);
    ok(!validateResponse(r).ok, `the validator refuses ${what}`);
  }
  for (const x of [null, 1, 'x', [], {}, Object.create(null)]) ok(!validateResponse(x).ok, 'the validator refuses a non-response');
}

// ---- the fix round of 2026-12-08 (REVIEW_S2A B1, M1, M2; READER_S2A and the lead's decisions (a) to (e)) ------------

// B1: every state each place can be written with, one case each, from a hedged sentence as the guard writes it
const finding = (extra = {}) => ({ statement: 'A finding about the river.', type: 'quote', kind: 'statement', key: 'k', citations: [1], corroborating: [],
  related: [], confidence: 0.6, uncertainty: 0.2, status: 'corroborated', verification: { state: 'supported', category: 'stable', basis: 'b', reason: 'r' },
  copies: 1, independent_sources: 2, value: 0.5, published_at: 1782864001, event_at: null, claims: ['c1'], package: null, ...extra });
const hedged = (state) => sentence('According to one source, the river may be about 412 km long.', [1], state, { hedged: true, attributed: true });
const STATE_ROWS = { supported: null, disputed: 'claim-disputed', insufficient: 'insufficient', conflicting: 'conflicting',
  temporally_unresolved: 'temporally-unresolved', not_evaluated: 'not-evaluated' };
const STATUS_ROWS = { corroborated: null, single_source: 'single-source', contested: 'contested', insufficient: 'insufficient', provisional: 'provisional' };
for (const [state, row] of Object.entries(STATE_ROWS)) {
  { // a model sentence's state (console)
    const resp = compose(factsFromConsole(task(report({ reasoning: { ...report().reasoning, answer: [hedged(state)] } }))));
    if (row) ok(ids(resp.cautions).includes(row), `a sentence on a ${state} claim raises ${row} (got ${ids(resp.cautions)})`);
    else eq(ids(resp.cautions), ['read-not-cited', 'hedges'].sort((a, b) => CAUTIONS.findIndex((c) => c.id === a) - CAUTIONS.findIndex((c) => c.id === b)), 'a sentence on a supported claim raises nothing but its hedge');
    // Day 1 package 6 (UAT-09): a hedged, cited sentence on an insufficient or not-evaluated claim is shown with its caution;
    // a disputed one still makes the document (before: all three made the document)
    const doubtful = ['disputed'].includes(state);
    eq(resp.form, doubtful ? 'document' : 'brief', `a lead sentence on a ${state} claim: ${doubtful ? 'document (doubtful-lead)' : 'brief'}`);
    if (doubtful) eq(resp.rule, 'doubtful-lead', `the rule says why (${state})`);
    if (row) ok(resp.cautions.find((c) => c.id === row).neverFolded, `${row} is never folded`);
    if (state === 'disputed') eq(resp.trust.agree, 'disagree', 'a disputed claim: the trust line says the sources disagree');
  }
  { // the same on Pocket: a state its server keeps is read; a state it drops is unknown, never "does not apply"
    const r = report({ reasoning: { ...report().reasoning, answer: [hedged(state)] } });
    const p = factsFromPocket(oldPocketOf(task(r)));
    const kept = ['supported', 'disputed', 'insufficient'].includes(state);
    p.model.sentences[0].states = kept ? [state] : [];       // pocket/server.py CLAIM_STATES drops the others
    if (row) ok(kept ? ids(cautions(p)).includes(row) : unknownCautions(p).includes(row), `Pocket: a ${state} sentence state is ${kept ? 'read' : 'unknown'}`);
  }
  for (const where of ['answer', 'findings']) { // an answer item's or a finding's verification state
    const r = report({ findings: [finding()] });
    if (where === 'answer') r.answer[1].verification.state = state; else r.findings[0].verification.state = state;
    const got = ids(cautions(factsFromConsole(task(r))));
    if (row) ok(got.includes(row), `${where}[].verification.state ${state} raises ${row}`);
    else ok(!got.some((id) => Object.values(STATE_ROWS).includes(id)), `${where}[].verification.state supported raises no state row`);
  }
  { // the verdict's state
    const got = ids(cautions(factsFromConsole(task(report({ verdict: verdict({ state, label: { conflicting: 'contested', temporally_unresolved: 'insufficient', not_evaluated: 'insufficient' }[state] ?? state }) })))));
    const verdictRow = { disputed: 'verdict-disputed', insufficient: 'verdict-insufficient', conflicting: 'conflicting', temporally_unresolved: 'temporally-unresolved', not_evaluated: 'not-evaluated' }[state];
    if (verdictRow) ok(got.includes(verdictRow), `verdict.state ${state} raises ${verdictRow}`);
  }
}
for (const [status, row] of Object.entries(STATUS_ROWS)) {
  for (const where of ['answer', 'findings']) {
    const r = report({ findings: [finding()] });
    if (where === 'answer') r.answer[1].status = status; else r.findings[0].status = status;
    const got = ids(cautions(factsFromConsole(task(r))));
    if (row) ok(got.includes(row), `${where}[].status ${status} raises ${row}`);
    else ok(!got.some((id) => Object.values(STATUS_ROWS).includes(id)), `${where}[].status corroborated raises no status row`);
  }
}
for (const [label, row] of Object.entries({ supported: null, disputed: 'verdict-disputed', contested: 'contested', insufficient: 'verdict-insufficient' })) {
  const got = ids(cautions(factsFromConsole(task(report({ verdict: verdict({ label, state: null }) })))));
  if (row) ok(got.includes(row), `verdict.label ${label} raises ${row}`);
}
{ // the reviewer's reproduction: one hedged sentence on a disputed claim, its item disputed, no contradictions[] entry
  const r = report({ reasoning: { ...report().reasoning, answer: [hedged('disputed')] } });
  r.answer[1].verification.state = 'disputed';
  const resp = compose(factsFromConsole(task(r)));
  eq(resp.form, 'document', 'not brief');
  ok(ids(resp.cautions).includes('claim-disputed') && resp.cautions.find((c) => c.id === 'claim-disputed').neverFolded, 'claim-disputed, never folded');
  ok(resp.trust.words.includes('the sources disagree') && !resp.trust.words.includes('no disagreement'), `the trust line: ${resp.trust.words}`);
}

// (a) weak monitoring makes a document; each of its three signs, and a monitor that is not weak. Day 1 package 6 (UAT-09):
// unless the model's sentences are cited and hedged where their claim is not supported, which are shown with the caution
// (the fixture's sentence is made unhedged on an insufficient claim here, so the rule itself is still exercised)
const unhedged = (r) => ({ ...r, reasoning: { ...r.reasoning, answer: [sentence('The Varnel River is 412 km long.', [1, 2], 'insufficient')] } });
for (const [what, monitoring] of [['below its threshold', { below_threshold: true, decision: 'answer', sufficiency: { enough: true } }],
  ['not enough evidence', { below_threshold: false, decision: 'answer', sufficiency: { enough: false, why: ['one group'] } }],
  ['selective answering', { below_threshold: false, decision: 'not_enough_evidence', sufficiency: { enough: true } }]]) {
  eq(consoleForm(unhedged(report({ monitoring }))), { form: 'document', rule: 'weak-evidence' }, `a monitor that says ${what}: document`);
  eq(consoleForm(unhedged(report({ mode: 'fact_verification', verdict: verdict(), monitoring }))).form, 'document', `${what}: a verdict too`);
  eq(consoleForm(report({ monitoring })).form, 'brief', `${what}, a cited sentence on a supported claim: shown with the caution`);
}
eq(consoleForm(report({ monitoring: { below_threshold: false, decision: 'answer', sufficiency: { enough: true } } })).form, 'brief', 'a monitor that is not weak: brief');
eq(consoleForm(report({ monitoring: 'garbled' })), { form: 'document', rule: 'weak-evidence-unknown' }, 'an unreadable monitor: document');
ok(!CAUTIONS.some((c) => c.id === 'monitor-weak'), 'the old monitor-weak row is gone');
{ // N1: the document a weak monitor causes says why, never folded, and the trust line gives no assurance beside it
  const resp = compose(factsFromConsole(task(unhedged(report({ monitoring: { below_threshold: true, decision: 'answer', sufficiency: { enough: false, why: ['one group of sources'] } } })))));
  eq([resp.form, resp.rule], ['document', 'weak-evidence'], 'N1: document');
  const c = resp.cautions.find((x) => x.id === 'weak-evidence');
  ok(c && c.neverFolded && c.words === 'The answer check found that the evidence read is not enough for a confident answer.', 'N1: the weakness is said in plain words, never folded');
  eq(c.detail, ['one group of sources'], 'N1: the monitor\'s own reason is its detail');
  eq(resp.trust.evidence, 'weak', 'N1: trust.evidence weak');
  ok(resp.trust.words.startsWith('The answer check found the evidence not enough;'), `N1: the trust line says it first (${resp.trust.words})`);
  ok(!/no disagreement|each sentence checked/.test(resp.trust.words), 'N1: no assurance in the trust line');
  ok(validateResponse(resp).ok, 'N1: valid');
  const strong = compose(factsFromConsole(task(report({ monitoring: { below_threshold: false, decision: 'answer', sufficiency: { enough: true } } }))));
  ok(!ids(strong.cautions).includes('weak-evidence') && strong.trust.evidence === 'not-judged-weak' && /each sentence checked/.test(strong.trust.words), 'N1: a monitor that is not weak changes nothing');
  eq(compose(factsFromConsole(task(report()))).trust.evidence, 'not-judged-weak', 'N1: no monitoring record: not judged weak');
  eq(compose(factsFromPocket(oldPocketOf(task(report())))).trust.evidence, UNKNOWN, 'N1: Pocket is not sent the monitor: not known');
  for (const [what, edit] of [['no weak caution', (x) => { x.cautions = x.cautions.filter((k) => k.id !== 'weak-evidence'); x.trust.cautions--; }],
    ['assurance kept', (x) => { x.trust.words = x.trust.words.replace('written by the model from the evidence', 'written by the model from the evidence, each sentence checked'); }],
    ['weakness not said', (x) => { x.trust.words = x.trust.words.replace('The answer check found the evidence not enough; ', ''); }],
    ['evidence not weak', (x) => { x.trust.evidence = 'not-judged-weak'; }]]) {
    const bad = clone(resp);
    edit(bad);
    ok(!validateResponse(bad).ok, `N1: the validator refuses ${what}`);
  }
}

// (b) nothing demoted: the reader's case 15, the real answer in an item no lead sentence restates
{
  const r = report({ question: 'What did the Kestrel language team release this month?',
    reasoning: { ...report().reasoning, answer: [sentence('Kestrel is a programming language first released in 2019.', [1, 2])] } });
  r.answer[1] = { ...r.answer[1], text: 'Kestrel 2.0 was released on 3 November 2026.', citations: [3], status: 'single_source',
    verification: { state: 'insufficient', category: 'event', basis: 'b', reason: 'r' } };
  r.findings = [finding({ statement: 'Kestrel 2.0 was released on 3 November 2026.' }), finding({ statement: 'The release adds pattern matching.', status: 'single_source' })];
  const resp = compose(factsFromConsole(task(r)));
  eq(resp.form, 'brief', 'still brief');
  const items = resp.blocks.filter((b) => b.type === 'item');
  eq(items.map((b) => b.text), ['Kestrel 2.0 was released on 3 November 2026.', 'The release adds pattern matching.'], 'every item and finding is under the lead, each once');
  eq(items[0].cautions, ['single-source', 'insufficient'], 'with its own cautions, in severity order');
  ok(items.every((b) => b.cautions.every((id) => ids(resp.cautions).includes(id))), 'an item\'s cautions are the response\'s');
  // a finding list that is not known: it cannot be decided what is left out, so document
  eq(consoleForm({ ...r, findings: 'garbled' }), { form: 'document', rule: 'too-many-statements-unknown' }, 'findings not known: document');
  // too many to show under a lead: nothing is cut, the document shows them all
  const many = report({ findings: Array.from({ length: 80 }, (_, i) => finding({ statement: `Finding ${i}.` })) });
  eq(consoleForm(many), { form: 'document', rule: 'too-many-statements' }, 'more statements than fit: document');
  // a verdict shows them too
  const v = compose(factsFromConsole(task({ ...r, mode: 'fact_verification', verdict: verdict() })));
  eq(v.form, 'verdict', 'a verdict');
  ok(v.blocks.filter((b) => b.type === 'item').length === 2, 'the verdict shows every item under it');
}

// (c) the count sentence is recognised by what it is, not where it stands (the reader's case 08)
{
  const r = report();
  r.answer = [{ text: 'q', type: 'quote', citations: [1, 2, 3], copies: 3, independent_sources: 1, status: 'single_source', confidence: 0.5 },
    { text: 'r', type: 'quote', citations: [1], copies: '3', independent_sources: -1 }];
  const f = factsFromConsole(task(r));
  eq(f.items.map((a) => a.text), ['q', 'r'], 'a first item that is not the count sentence is kept');
  ok(ids(cautions(f)).includes('single-source'), 'and its single-source status is a caution');
  eq(f.items[1].status, UNKNOWN, 'an item without a status: unknown');
  const p = factsFromPocket({ id: ID, objective: 'q', status: 'completed', mode: 'quick_lookup', report: { ...oldPocketOf(task(report())).report,
    answer: [{ text: 'q', type: 'quote', citations: [1], status: 'single_source' }, { text: 'r', type: 'quote', citations: [1], status: '' }] } });
  ok(ids(cautions(p)).includes('single-source'), 'Pocket: the same');
  eq(p.items[1].status, UNKNOWN, 'Pocket: a status sent as "" is unknown');
  // a report from before answer items were objects: the count sentence is a string, recognised as _lead writes it
  const old = report({ answer: ['10 sources read; 3 statement clusters had usable evidence; the top statement is reported by a single source (1 agreeing independent source group of 1).',
    'The Quillstream maintainers published the first beta of version 4.3.', 'Quillstream 4.2.0 is the latest stable version.'] });
  const of = factsFromConsole(task(old));
  eq(of.items.map((a) => a.text), ['The Quillstream maintainers published the first beta of version 4.3.', 'Quillstream 4.2.0 is the latest stable version.'], 'old string items are kept; the count sentence is not an item');
  ok(of.lead.startsWith('10 sources read'), 'the count sentence is the report\'s lead line');
  eq(of.items[0].status, UNKNOWN, 'an old string item has no known status');
}

// (d) the verdict sentence: no "though"; a contradiction concerns the checked claim only when the data says so
{
  const about = { ...contradiction, verdict: true, description: 'A source contradicts the checked statement.' };
  const lead = (v, cs) => compose(factsFromConsole(task(report({ mode: 'fact_verification', verdict: verdict(v), contradictions: cs })))).lead;
  eq(lead({ label: 'disputed', state: 'disputed', independent_groups: { supporting: 0, contradicting: 2 } }, [about, about]),
    'Disputed. 2 groups of sources contradict the checked claim. Claim checked: the Varnel River is 412 km long.', 'contradicting groups');
  eq(lead({}, [about]), 'Supported. The sources contradict the checked claim on 1 point. Claim checked: the Varnel River is 412 km long.', 'a contradiction the report marks as about the claim');
  eq(lead({}, [contradiction, contradiction]), 'Supported. The sources contradict each other on 2 points. Claim checked: the Varnel River is 412 km long.', 'contradictions about other points');
  eq(lead({}, []), 'Supported. Claim checked: the Varnel River is 412 km long.', 'none');
  ok(!/though/.test(lead({ label: 'disputed', state: 'disputed', independent_groups: { supporting: 0, contradicting: 1 } }, [about])), 'no "though"');
}

// (e) failures of search engines and rate limits are never folded, whether a limitation or an uncertainty says them
{
  const asLimit = cautions(factsFromConsole(task(report({ limitations: ['openwebsearch/brave: ERR_BAD_REQUEST: Request failed with status code 429',
    'ratelimited.example: rate_limited', 'Extractive synthesis: statements are quoted.'] }))));
  const asDoubt = cautions(factsFromConsole(task(report({ uncertainties: ['1 retrieval failure(s) may have hidden evidence (orbix-mirror.example: unsupported_type).'] }))));
  for (const [what, got] of [['a limitation', asLimit], ['an uncertainty', asDoubt]]) {
    const row = got.find((c) => c.id === 'retrieval-failures');
    ok(row && row.neverFolded, `a failure said as ${what} is never folded`);
  }
  eq(asLimit.find((c) => c.id === 'retrieval-failures').count, 2, 'both failure lines');
  eq(asLimit.find((c) => c.id === 'limitations').count, 1, 'the foldable limitations row keeps only the other line');
  ok(!ids(asDoubt).includes('other-uncertainties'), 'the failure uncertainty is not also an "other" uncertainty');
  for (const line of ['the owner denied x.example during the run: sources on it were not read', 'Freshness requirement not met: newest source is from 2024-05-20',
    'No verdict: the question is not a checkable statement', 'Served from cache retrieved 2 days ago; not re-verified live']) {
    ok(!ids(cautions(factsFromConsole(task(report({ limitations: [line] }))))).includes('retrieval-failures'), `not a failure: ${line}`);
  }
}

// M2: the trust line agrees with the cautions, and a stopped task never reads as complete
{
  for (const status of ['partial', 'cancelled', 'failed']) {
    const resp = compose(factsFromConsole(task(report(), { status })));
    ok(ids(resp.cautions).includes('partial') && resp.trust.finished === 'no' && resp.trust.words.startsWith('Research stopped before it finished'),
      `a ${status} task is said to be partial: ${resp.trust.words}`);
  }
  const listed = compose(factsFromConsole(task(report({ contradictions: [contradiction] }))));
  ok(listed.trust.words.includes('the sources disagree'), 'a listed contradiction: the sources disagree');
  const good = compose(factsFromConsole(task(report({ contradictions: [contradiction] }))));
  for (const [what, spoil] of [
    ['"no disagreement" over a contradiction', (r) => { r.trust.agree = 'no-disagreement-found'; r.trust.words = r.trust.words.replace('the sources disagree', 'no disagreement was found'); }],
    ['agree without its words', (r) => { r.trust.words = r.trust.words.replace('the sources disagree', 'all good'); }],
    ['a count of cautions that is not theirs', (r) => { r.trust.cautions += 1; }],
    ['an unknown agree value', (r) => { r.trust.agree = 'mostly'; }],
    ['an unknown finished value', (r) => { r.trust.finished = 'nearly'; }],
    ['a stopped task without the partial caution', (r) => { r.trust.finished = 'no'; r.trust.words = `Research stopped before it finished; ${r.trust.words}`; }],
    ['an item with a caution the response does not hold', (r) => { r.blocks.push({ type: 'item', text: 'x', citations: [], cautions: ['budget'], notKnownHere: [] }); }],
  ]) {
    const r = clone(good);
    spoil(r);
    ok(!validateResponse(r).ok, `the validator refuses ${what}`);
  }
  // the two softenings the review planted (REVIEW_S2A M2), planted again in a copy of the module, each where the review
  // put it (the trust line's agreement; the partial row): both are caught
  const source = fs.readFileSync(new URL('../../src/neuroscifi/presence/web/answer-model.mjs', import.meta.url), 'utf8');
  for (const [what, from, to, input, expect] of [
    ['the trust line ignores contradictions', "const agree = DISAGREEMENT.some((id) => ids.has(id)) ? 'disagree'",
      "const agree = DISAGREEMENT.filter((id) => id !== 'contradictions').some((id) => ids.has(id)) ? 'disagree'", task(report({ contradictions: [contradiction] })),
      (r) => r.trust.words.includes('the sources disagree') && r.cautions.some((c) => c.id === 'contradictions')],
    ['a cancelled task is not partial', 'if (STOPPED_TASKS.includes(f.taskStatus) || stopped === true) return count(1);',
      "if (['partial', 'failed'].includes(f.taskStatus) || stopped === true) return count(1);",
      task(report(), { status: 'cancelled' }), (r) => r.cautions.some((c) => c.id === 'partial') && r.trust.words.startsWith('Research stopped')],
  ]) {
    ok(source.includes(from), `the plant site exists: ${what}`);
    const planted = await import(`data:text/javascript;base64,${Buffer.from(source.replace(from, to)).toString('base64')}`);
    ok(!expect(planted.compose(planted.factsFromConsole(input))), `planted "${what}" is caught by the checks above`);
    ok(expect(compose(factsFromConsole(input))), `unplanted: ${what} holds`);
  }
}

// M1: a row that names a field reads it: changing only that field changes what the row says
{
  const P = {
    'contested|answer[].status': [null, (r) => { r.answer[1].status = 'contested'; }],
    'contested|findings[].status': [(r) => { r.findings = [finding()]; }, (r) => { r.findings[0].status = 'contested'; }],
    'contested|reasoning.answer[].states': [null, (r) => { r.reasoning.answer[0].states = { C1: 'contested' }; }],
    'contested|verdict.label': [(r) => { r.verdict = verdict({ state: null }); }, (r) => { r.verdict.label = 'contested'; }],
    'contested|uncertainties': [null, (r) => { r.uncertainties = ['Contested: x.']; }],
    'claim-disputed|answer[].verification.state': [null, (r) => { r.answer[1].verification.state = 'disputed'; }],
    'claim-disputed|findings[].verification.state': [(r) => { r.findings = [finding()]; }, (r) => { r.findings[0].verification.state = 'disputed'; }],
    'claim-disputed|reasoning.answer[].states': [null, (r) => { r.reasoning.answer[0].states = { C1: 'disputed' }; }],
    'contradictions|contradictions[].description': [(r) => { r.contradictions = [clone(contradiction)]; }, (r) => { r.contradictions[0].description = 'Other words.'; }],
    'contradictions|contradictions[].reason': [(r) => { r.contradictions = [{ ...clone(contradiction), description: null }]; }, (r) => { r.contradictions[0].reason = 'other'; }],
    'contradictions|verdict.independent_groups.contradicting': [(r) => { r.verdict = verdict(); }, (r) => { r.verdict.independent_groups.contradicting = 2; }],
    'conflicting|answer[].verification.state': [null, (r) => { r.answer[1].verification.state = 'conflicting'; }],
    'conflicting|findings[].verification.state': [(r) => { r.findings = [finding()]; }, (r) => { r.findings[0].verification.state = 'conflicting'; }],
    'conflicting|verdict.state': [(r) => { r.verdict = verdict(); }, (r) => { r.verdict.state = 'conflicting'; }],
    'conflicting|reasoning.answer[].states': [null, (r) => { r.reasoning.answer[0].states = { C1: 'conflicting' }; }],
    'verdict-disputed|verdict.label': [(r) => { r.verdict = verdict({ state: null }); }, (r) => { r.verdict.label = 'disputed'; }],
    'verdict-disputed|verdict.state': [(r) => { r.verdict = verdict(); }, (r) => { r.verdict.state = 'disputed'; }],
    'verdict-insufficient|verdict.label': [(r) => { r.verdict = verdict({ state: null }); }, (r) => { r.verdict.label = 'insufficient'; }],
    'verdict-insufficient|verdict.state': [(r) => { r.verdict = verdict(); }, (r) => { r.verdict.state = 'insufficient'; }],
    'flagged|reasoning.answer[].flag': [null, (r) => { r.reasoning.answer[0].flag = { problem: 'overstated' }; }],
    'unanswered|reasoning.unanswered.text': [null, (r) => { r.reasoning.unanswered = { text: 'Not established.', by: 'rules' }; }],
    'partial|limitations': [null, (r) => { r.limitations = ['cancelled by request: partial report']; }],
    'partial|task.status': [null, (r, t) => { t.status = 'cancelled'; }],
    'not-fresh|freshness.satisfied': [null, (r) => { r.freshness.satisfied = false; }],
    'not-live|live': [null, (r) => { r.live = false; }],
    'outside-period|reasoning.period.text': [null, (r) => { r.reasoning.period = { ...WINDOW }; }],
    'outside-period|reasoning.period.undated': [(r) => { r.reasoning.period = { ...WINDOW }; }, (r) => { r.reasoning.period.undated = 2; }],
    'outside-period|reasoning.period.search_dated': [(r) => { r.reasoning.period = { ...WINDOW }; }, (r) => { r.reasoning.period.search_dated = 1; }],
    'weak-evidence|monitoring.below_threshold': [(r) => { r.monitoring = { below_threshold: false, decision: 'answer', sufficiency: { enough: true } }; },
      (r) => { r.monitoring.below_threshold = true; }],
    'weak-evidence|monitoring.decision': [(r) => { r.monitoring = { below_threshold: false, decision: 'answer', sufficiency: { enough: true } }; },
      (r) => { r.monitoring.decision = 'not_enough_evidence'; }],
    'weak-evidence|monitoring.sufficiency.enough': [(r) => { r.monitoring = { below_threshold: false, decision: 'answer', sufficiency: { enough: true } }; },
      (r) => { r.monitoring.sufficiency.enough = false; }],
    'weak-evidence|monitoring.sufficiency.why': [(r) => { r.monitoring = { below_threshold: false, decision: 'answer', sufficiency: { enough: false, why: [] } }; },
      (r) => { r.monitoring.sufficiency.why = ['one group of sources']; }],
    'not-live|sources[].retrieval_mode': [null, (r) => { r.sources[0].retrieval_mode = 'cache'; }],
    'single-source|answer[].status': [null, (r) => { r.answer[1].status = 'single_source'; }],
    'single-source|findings[].status': [(r) => { r.findings = [finding()]; }, (r) => { r.findings[0].status = 'single_source'; }],
    'single-source|reasoning.answer[].states': [null, (r) => { r.reasoning.answer[0].states = { C1: 'single_source' }; }],
    'single-source|uncertainties': [null, (r) => { r.uncertainties = ['Single source: x.']; }],
    'single-source|sources[].cited': [null, (r) => { r.sources[1].cited = false; }],
    'insufficient|answer[].status': [null, (r) => { r.answer[1].status = 'insufficient'; }],
    'insufficient|findings[].status': [(r) => { r.findings = [finding()]; }, (r) => { r.findings[0].status = 'insufficient'; }],
    'insufficient|answer[].verification.state': [null, (r) => { r.answer[1].verification.state = 'insufficient'; }],
    'insufficient|findings[].verification.state': [(r) => { r.findings = [finding()]; }, (r) => { r.findings[0].verification.state = 'insufficient'; }],
    'insufficient|reasoning.answer[].states': [null, (r) => { r.reasoning.answer[0].states = { C1: 'insufficient' }; }],
    'insufficient|reasoning.answer[].insufficiency': [null, (r) => { r.reasoning.answer[0].insufficiency = true; }],
    'temporally-unresolved|answer[].verification.state': [null, (r) => { r.answer[1].verification.state = 'temporally_unresolved'; }],
    'temporally-unresolved|findings[].verification.state': [(r) => { r.findings = [finding()]; }, (r) => { r.findings[0].verification.state = 'temporally_unresolved'; }],
    'temporally-unresolved|verdict.state': [(r) => { r.verdict = verdict(); }, (r) => { r.verdict.state = 'temporally_unresolved'; }],
    'temporally-unresolved|reasoning.answer[].states': [null, (r) => { r.reasoning.answer[0].states = { C1: 'temporally_unresolved' }; }],
    'not-evaluated|verdict.state': [(r) => { r.verdict = verdict(); }, (r) => { r.verdict.state = 'not_evaluated'; }],
    'not-evaluated|answer[].verification.state': [null, (r) => { r.answer[1].verification.state = 'not_evaluated'; }],
    'not-evaluated|findings[].verification.state': [(r) => { r.findings = [finding()]; }, (r) => { r.findings[0].verification.state = 'not_evaluated'; }],
    'not-evaluated|reasoning.answer[].states': [null, (r) => { r.reasoning.answer[0].states = { C1: 'not_evaluated' }; }],
    'model-answer|reasoning.status': [null, (r) => { r.reasoning.status = 'rejected'; }],
    'model-answer|reasoning.abstained': [null, (r) => { r.reasoning.abstained = true; }],
    'model-unavailable|reasoning.status': [null, (r) => { r.reasoning.status = 'degraded'; }],
    'rules-note|reasoning.note.text': [(r) => { r.verdict = verdict({ label: 'insufficient', state: 'insufficient' }); },
      (r) => { r.reasoning.note = { text: 'A note.', by: 'rules' }; }],
    'rules-note|verdict.state': [(r) => { r.verdict = verdict({ label: 'insufficient', state: 'temporally_unresolved' }); r.reasoning.note = { text: 'A note.', by: 'rules' }; },
      (r) => { r.verdict.state = 'insufficient'; }],
    'rules-note|sense.note': [(r) => { r.verdict = verdict({ label: 'insufficient', state: 'insufficient' }); r.reasoning.note = { text: 'S.', by: 'rules' };
      r.sense = { label: 'x', note: 'S.' }; }, (r) => { r.sense.note = 'Another sense note.'; }],
    'caution-lines|task.caution': [null, (r, t) => { t.caution = { answer: [{ text: 'One origin.' }], verdict: null }; }],
    'injection|sources[].flags.injection': [null, (r) => { r.sources[0].flags.injection = [{ pattern: 'p', count: 1 }]; }],
    'injection|uncertainties': [null, (r) => { r.uncertainties = ['Instruction-like content in [1] x.example: p.']; }],
    'future-date|sources[].future_published_at': [null, (r) => { r.sources[0].future_published_at = 1999999999; }],
    'followup|task.resolved_followup': [null, (r, t) => { t.resolved_followup = { question: 'q2' }; }],
    'budget|limitations': [null, (r) => { r.limitations = ['query budget exhausted: some planned queries were not sent']; }],
    'retrieval-failures|limitations': [null, (r) => { r.limitations = ['wikipedia: rate_limited']; }],
    'retrieval-failures|uncertainties': [null, (r) => { r.uncertainties = ['1 retrieval failure(s) may have hidden evidence (x: y).']; }],
    'other-uncertainties|uncertainties': [null, (r) => { r.uncertainties = ['Something else.']; }],
    'undated|sources[].published_at': [null, (r) => { r.sources[0].published_at = null; }],
    'undated|uncertainties': [null, (r) => { r.uncertainties = ['Undated source: [1] x.']; }],
    'truncated|sources[].flags.truncated': [null, (r) => { r.sources[0].flags.truncated = true; }],
    'truncated|sources[].flags.truncated_extraction': [null, (r) => { r.sources[0].flags.truncated_extraction = true; }],
    'truncated|uncertainties': [null, (r) => { r.uncertainties = ['Truncated: [1] x.']; }],
    'provisional|answer[].status': [null, (r) => { r.answer[1].status = 'provisional'; }],
    'provisional|findings[].status': [(r) => { r.findings = [finding()]; }, (r) => { r.findings[0].status = 'provisional'; }],
    'provisional|uncertainties': [null, (r) => { r.uncertainties = ['Provisional: x.']; }],
    'word-sense|sense.label': [(r) => { r.sense = { name: 'M', sense: 'planet', label: 'the planet', note: null, set_aside: [] }; }, (r) => { r.sense.label = 'the element'; }],
    'word-sense|sense.sense': [(r) => { r.sense = { name: 'M', sense: 'planet', label: null, note: null, set_aside: [] }; }, (r) => { r.sense.sense = 'element'; }],
    'word-sense|sense.note': [(r) => { r.sense = { name: 'M', sense: 'planet', label: 'the planet', note: null, set_aside: [] }; }, (r) => { r.sense.note = 'A note.'; }],
    'word-sense|uncertainties': [null, (r) => { r.uncertainties = ['Mercury also names the element.']; }],
    'hedges|reasoning.answer[].hedged': [null, (r) => { r.reasoning.answer[0].hedged = true; }],
    'set-aside|set_aside': [null, (r) => { r.set_aside = { 'http://x.example/': 'another sense' }; }],
    'set-aside|sense.set_aside': [(r) => { r.sense = { name: 'M', sense: 'planet', label: 'the planet', note: null, set_aside: [] }; }, (r) => { r.sense.set_aside = ['http://y.example/']; }],
    'limitations|limitations': [null, (r) => { r.limitations = ['Extractive synthesis: x.']; }],
    'gaps|reasoning.gaps[].text': [null, (r) => { r.reasoning.gaps = [{ text: 'A gap.', by: 'model' }]; }],
    'rejected-sentences|reasoning.rejected': [null, (r) => { r.reasoning.rejected = [{ text: 'x', reasons: ['y'] }]; }],
    'search-date|sources[].date_source': [null, (r) => { r.sources[0].date_source = 'search_engine'; }],
    'tertiary|sources[].source_type': [null, (r) => { r.sources[0].source_type = 'tertiary'; }],
    'needs-javascript|sources[].flags.js_suspected': [null, (r) => { r.sources[0].flags.js_suspected = true; }],
    'hidden-removed|sources[].flags.hidden_removed': [null, (r) => { r.sources[0].flags.hidden_removed = 2; }],
    'read-not-cited|sources[].cited': [null, (r) => { r.sources[2].cited = true; }],
  };
  eq(Object.keys(P).sort(), CAUTIONS.flatMap((row) => row.fields.map((field) => `${row.id}|${field}`)).sort(), 'every field a row names has a probe here');
  for (const [key, [prepare, change]] of Object.entries(P)) {
    const row = CAUTIONS.find((c) => c.id === key.split('|')[0]);
    const r = report();
    const t = task(r);
    if (prepare) prepare(r, t);
    const before = JSON.stringify(row.test(factsFromConsole(clone(t))) ?? null);
    change(r, t);
    const after = JSON.stringify(row.test(factsFromConsole(t)) ?? null);
    ok(before !== after, `${key}: the row reads its field (${before} -> ${after})`);
  }
}

// a dependency or change check is a document: its table is the content
eq(consoleForm(report({ dependencies: { packages: [], totals: {} } })), { form: 'document', rule: 'table-report' }, 'a dependency check: document');
eq(consoleForm(report({ change: { baseline_task: null, since: null, unchanged: null, pages: [] } })).form, 'document', 'a change check: document');

// an ISO date string is a date (a stored report from before dates were numbers; the reader's case 17)
ok(!ids(cautions(factsFromConsole(task(report({ sources: [source(1, { published_at: '2026-11-16T12:00:49Z' }), source(2)] }))))).includes('undated'), 'an ISO date string is dated');

// ---- the second fix round (REVIEW_S2A "Second review", READER_S2A "Second read") ---------------------------------------

const SENSE_NOTE = 'NeuroSF note: this answer is about Rust, the programming language. Rust also names a video game; those sources were read, not cited.';
const senseOnly = (extra = {}) => {   // orchestrator.py _sense_note alone: a well-answered question about an ambiguous name
  const r = report({ sense: { name: 'Rust', sense: 'language', label: 'the programming language', by: 'rules', others: ['game'], sources: {}, set_aside: [], note: SENSE_NOTE }, ...extra });
  r.reasoning.note = { text: SENSE_NOTE, by: 'rules' };
  return r;
};
{ // 1. the report says its answer does not answer the question: document, before every light form, on both adapters
  const rs = (extra) => ({ ...report().reasoning, ...extra });
  for (const [what, edit] of [
    ['reasoning.unanswered', (r) => { r.reasoning = rs({ unanswered: { text: 'The evidence read does not answer the question.', by: 'rules' } }); }],
    ['a verdict note (not_evaluated)', (r) => { r.verdict = verdict({ label: 'insufficient', state: 'not_evaluated' }); r.reasoning = rs({ note: { text: 'NeuroSF note: whether X is recommended is a judgement the evidence does not establish.', by: 'rules' } }); }],
    ['a verdict note (insufficient)', (r) => { r.verdict = verdict({ label: 'insufficient', state: 'insufficient' }); r.reasoning = rs({ note: { text: 'NeuroSF note: the evidence read does not establish whether X.', by: 'rules' } }); }],
    ['a verdict note with the sense note appended', (r) => { r.verdict = verdict({ label: 'insufficient', state: 'insufficient' });
      r.sense = { name: 'Rust', sense: 'language', label: 'the programming language', by: 'rules', others: ['game'], sources: {}, set_aside: [], note: SENSE_NOTE };
      r.reasoning = rs({ note: { text: 'NeuroSF note: the evidence read does not establish whether X. This answer is about Rust, the programming language.', by: 'rules' } }); }],
    ['a Notable statements count sentence', (r) => { r.answer[0].text = 'Notable statements: the request asks no question, so the most informative sentences of the pages read are listed; they are not answers. 3 sources read.'; }],
    ['a No usable claims count sentence', (r) => { r.answer[0].text = 'No usable claims were extracted from 3 sources read.'; }],
    ['the limitation no relevant claim', (r) => { r.limitations = ['No claim relevant to the question could be extracted from the sources read']; }],
    ['the limitation no source read', (r) => { r.limitations = ['No source was read, so no claim could be extracted']; }],
    ['the limitation cancelled before extraction', (r) => { r.limitations = ['Cancelled before claims were extracted: no statement was evaluated']; }],
    ['a model sentence that is one caveat', (r) => { r.reasoning.answer[0].insufficiency = true; }],
  ]) {
    for (const light of [{}, { mode: 'fact_verification', verdict: verdict() }, { mode: 'comparative', comparison }, { memory: { answered_from_memory: true, knowledge_ids: [3] } },
      { reasoning: { ...report().reasoning, answer: sentences(3) } }]) {
      const r = report(clone(light));
      edit(r);
      const resp = compose(factsFromConsole(task(r)));
      eq([resp.form, resp.rule], ['document', 'not-answered'], `console, ${what}${light.mode ? ` (${light.mode})` : ''}: document`);
      ok(validateResponse(resp).ok, `console, ${what}: valid`);
    }
  }
  // Pocket sends unanswered and note as strings: the same rule reads them (shown with the model status a server would send)
  for (const [what, edit] of [['unanswered', (p) => { p.report.reasoning.unanswered = 'The evidence read does not answer the question.'; }],
    ['the limitation no relevant claim', (p) => { p.report.limitations = ['No claim relevant to the question could be extracted from the sources read']; }],
    ['a Notable statements count sentence', (p) => { p.report.answer[0].text = 'Notable statements: the request asks no question, so the most informative sentences of the pages read are listed; they are not answers.'; }]]) {
    const p = oldPocketOf(task(report()));
    edit(p);
    const f = factsFromPocket(p);
    eq(compose(f).form, 'document', `Pocket, ${what}: document`);
    f.model.status = 'model';
    eq(chooseForm(f), { form: 'document', rule: 'not-answered' }, `Pocket, ${what}: the not-answered rule reads it`);
  }
  // TR1: a note is "not answered" only when the verdict note is in it; the sense note alone informs
  for (const [what, r, form] of [['a good answer', senseOnly(), 'brief'],
    ['a supported verdict', senseOnly({ mode: 'fact_verification', verdict: verdict() }), 'verdict'],
    ['an insufficient verdict whose statement got no verdict note', senseOnly({ mode: 'fact_verification', verdict: verdict({ label: 'insufficient', state: 'insufficient' }) }), 'verdict']]) {
    const resp = compose(factsFromConsole(task(r)));
    eq(resp.form, form, `TR1: a sense-only note with ${what}: ${form}`);
    const got = ids(resp.cautions);
    ok(got.includes('word-sense') && !got.includes('rules-note'), `TR1: ${what}: the sense is said once, by word-sense, and no "does not establish" (${got})`);
    ok(validateResponse(resp).ok, `TR1: ${what}: valid`);
  }
  { // a verdict note gives the rules-note row; the sense note alone does not
    const r = senseOnly({ verdict: verdict({ label: 'insufficient', state: 'not_evaluated' }) });
    r.reasoning.note.text = `NeuroSF note: whether X is recommended is a judgement the evidence does not establish. ${SENSE_NOTE.slice(14)}`;
    const resp = compose(factsFromConsole(task(r)));
    ok(resp.rule === 'not-answered' && ids(resp.cautions).includes('rules-note') && ids(resp.cautions).includes('word-sense'), 'TR1: a verdict note with the sense appended: document, both rows');
  }
  { // Pocket since S2b-1 carries the sense: a sense-only note with a good answer is a brief there too
    const f = factsFromPocket(pocketOf(task(senseOnly())));
    eq(chooseForm(f), { form: 'brief', rule: 'brief' }, 'TR1, Pocket: a sense-only note with a good answer: brief');
    ok(!ids(cautions(f)).includes('rules-note') && ids(cautions(f)).includes('word-sense'), 'TR1, Pocket: the sense said once, by word-sense');
  }
  { // a Pocket answer saved before S2b-1: no sense and a verdict label only
    const p = oldPocketOf(task(report()));
    p.report.reasoning.note = SENSE_NOTE;
    const f = factsFromPocket(p);
    ok(!ids(cautions(f)).includes('rules-note'), 'TR1, Pocket: no rules-note for the sense note');
    const pv = oldPocketOf(task(report({ verdict: verdict({ label: 'insufficient', state: 'insufficient' }) })));
    pv.report.reasoning.note = 'NeuroSF note: the evidence read does not establish whether X.';
    const fv = factsFromPocket(pv);
    eq(compose(fv).form, 'document', 'TR1, Pocket: an insufficient verdict with a note: document');
    fv.model.status = 'model';
    eq(chooseForm(fv), { form: 'document', rule: 'not-answered-unknown' }, 'TR1, Pocket: label insufficient also stands for temporally_unresolved: not known, so document');
    ok(unknownCautions(fv).includes('rules-note'), 'TR1, Pocket: the rules-note row is not known here');
  }
  // just missed: none of these fields: a light form (and unknown when the fields cannot be read)
  eq(consoleForm(report()), { form: 'brief', rule: 'brief' }, 'no not-answered field: brief');
  eq(consoleForm(report({ limitations: 'garbled' })).rule.startsWith('not-answered'), true, 'unreadable limitations: not-answered unknown (document)');
  // the reader's case 15 shape: a brief whose report says it does not answer
  const r15 = report({ question: 'What did the Kestrel language team release this month?' });
  r15.reasoning.unanswered = { text: 'The evidence read does not answer the question.', by: 'rules' };
  const c15 = compose(factsFromConsole(task(r15)));
  ok(c15.form === 'document' && ids(c15.cautions).includes('unanswered'), 'case 15 with unanswered: document, the unanswered row shown');
}
{ // 2. the trust line never says live while a cache caution applies (the reader's case 09 on Pocket: live false)
  const r = report({ live: false });
  for (const [where, resp] of [['console', compose(factsFromConsole(task(r)))], ['Pocket', compose(factsFromPocket(oldPocketOf(task(r))))]]) {
    ok(ids(resp.cautions).includes('not-live'), `${where}: live false: the cache caution`);
    ok(resp.trust.retrieval === 'cache' && !resp.trust.words.includes('read live'), `${where}: live false: the trust line says cache (${resp.trust.words})`);
    ok(validateResponse(resp).ok, `${where}: valid`);
    for (const [what, edit] of [['retrieval live', (x) => { x.trust.retrieval = 'live'; }],
      ['the words read live', (x) => { x.trust.words = x.trust.words.replace('partly or wholly from the cache', 'read live'); }]]) {
      const bad = clone(resp);
      edit(bad);
      ok(!validateResponse(bad).ok, `${where}: the validator refuses ${what} beside the cache caution`);
    }
  }
  const live = compose(factsFromConsole(task(report())));
  ok(live.trust.retrieval === 'live' && live.trust.words.includes('read live'), 'a live report still says read live');
}
{ // 4 (i). a contradiction is about the checked claim when the data marks it so, and then never "each other"
  const about = compose(factsFromConsole(task(report({ mode: 'fact_verification', contradictions: [{ ...contradiction, verdict: true }],
    verdict: verdict({ independent_groups: { supporting: 2, contradicting: 0 } }) }))));
  eq(about.lead, 'Supported. The sources contradict the checked claim on 1 point. Claim checked: the Varnel River is 412 km long.', 'marked verdict: true: about the claim');
  const listed = compose(factsFromConsole(task(report({ mode: 'fact_verification', contradictions: [contradiction],
    verdict: verdict({ contradicting: ['b'], independent_groups: { supporting: 2, contradicting: 0 } }) }))));
  eq(listed.lead, 'Supported. The sources contradict the checked claim on 1 point. Claim checked: the Varnel River is 412 km long.', 'a side in verdict.contradicting: about the claim (m2)');
  for (const x of [about, listed]) ok(!x.lead.includes('each other'), 'a contradiction about the claim is never "each other"');
  const other = compose(factsFromConsole(task(report({ mode: 'fact_verification', contradictions: [contradiction],
    verdict: verdict({ contradicting: ['z'], independent_groups: { supporting: 2, contradicting: 0 } }) }))));
  ok(other.lead.includes('each other') && !other.lead.includes('the checked claim on'), 'unmarked: about each other');
}
{ // 4 (ii). a date is a full valid date
  const dated = (d) => !ids(cautions(factsFromConsole(task(report({ sources: [source(1, { published_at: d }), source(2)] }))))).includes('undated');
  for (const d of ['2026-11-16', '2026-11-16T12:00:49Z', '2026-11-16T12:00:49.123+02:00', '2024-02-29', '2000-02-29T00:00']) ok(dated(d), `${d} is a date`);
  for (const d of ['2026-99-99x', '2026-13-01', '2026-02-30', '2023-02-29', '1900-02-29', '2026-11-16T25:00:00Z', '2026-11-16garbage', '2026-11-1']) ok(!dated(d), `${d} is not a date`);
}
{ // 4 (iii). an unknown or unfinished task status never reads as finished
  for (const status of ['weird', 'reading', null]) {
    const resp = compose(factsFromConsole(task(report(), { status })));
    eq(resp.trust.finished, UNKNOWN, `status ${status}: finished not known`);
    ok(resp.trust.words.startsWith('Whether the research finished is not known here;'), `status ${status}: said as not known (${resp.trust.words})`);
    ok(validateResponse(resp).ok, `status ${status}: valid`);
    const bad = clone(resp);
    bad.trust.finished = 'yes';
    ok(!validateResponse(bad).ok, `status ${status}: the validator refuses finished beside "not known"`);
  }
  const done = compose(factsFromConsole(task(report())));
  ok(done.trust.finished === 'yes' && !done.trust.words.includes('not known here'), 'completed: finished');
  const bad = clone(done);
  bad.trust.finished = UNKNOWN;
  ok(!validateResponse(bad).ok, 'the validator refuses an unknown end that is not said');
}
{ // each fix of this round, undone in a copy of the module, is caught by the checks above
  const source = fs.readFileSync(new URL('../../src/neuroscifi/presence/web/answer-model.mjs', import.meta.url), 'utf8');
  const r09 = report({ live: false });
  const r15 = report();
  r15.reasoning.unanswered = { text: 'The evidence read does not answer the question.', by: 'rules' };
  const weak = report({ monitoring: { below_threshold: true, decision: 'answer', sufficiency: { enough: true } } });
  for (const [what, from, to, run, expect] of [
    ['case 09: trust says live beside the cache caution', "pool.some((s) => s.mode === 'cache') || f.live === false ? 'cache'",
      "pool.some((s) => s.mode === 'cache') ? 'cache'", (m) => m.compose(m.factsFromPocket(oldPocketOf(task(r09)))),
      (x) => x.rule !== 'invalid-response' && x.cautions.some((c) => c.id === 'not-live') && x.trust.retrieval === 'cache'],
    ['every note is read as not answered (TR1)', "if (isObj(f.sense) && f.sense.note && note === f.sense.note) return 'sense';", '',
      (m) => m.compose(m.factsFromConsole(task(senseOnly()))), (x) => x.form === 'brief' && !x.cautions.some((c) => c.id === 'rules-note')],
    ['unanswered does not make a document', "if (m.unanswered || note === 'not-established') return true;", 'if (false) return true;',
      (m) => m.compose(m.factsFromConsole(task(r15))), (x) => x.form === 'document'],
    ['the weak evidence is not said', 'weak ? WEAK_WORDS : null,', 'null,', (m) => m.compose(m.factsFromConsole(task(weak))),
      (x) => x.rule === 'brief' && x.cautions.some((c) => c.id === 'weak-evidence')],
    ['an unknown status reads as finished', "f.taskStatus === 'completed' && f.limitations !== U ? 'yes' : U", "f.limitations !== U ? 'yes' : U",
      (m) => m.compose(m.factsFromConsole(task(report(), { status: 'weird' }))), (x) => x.rule === 'brief' && x.trust.finished === UNKNOWN],
  ]) {
    ok(source.includes(from), `the plant site exists: ${what}`);
    const planted = await import(`data:text/javascript;base64,${Buffer.from(source.replace(from, to)).toString('base64')}`);
    ok(!expect(run(planted)), `planted "${what}" is caught`);
    ok(expect(run(M)), `unplanted: ${what} holds`);
  }
}

// ---- totality and determinism over generated JSON (seeded, so the same values every run) --------------------------------

let seed = 20261208;
const rand = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
const pick = (xs) => xs[Math.floor(rand() * xs.length)];
const KEYS = ['answer', 'reasoning', 'verdict', 'sources', 'status', 'state', 'label', 'text', 'citations', 'flags', 'comparison', 'rows',
  'memory', 'answered_from_memory', 'freshness', 'satisfied', 'generated_by', '__proto__', 'constructor', 'toString', 'n', 'states', 'independent_groups'];
function value(depth) {
  const r = rand();
  if (depth > 4 || r < 0.3) return pick([null, true, false, 0, -1, 1, 2.5, 1e308, '', 'model:x', 'template', 'model', 'supported', 'contested',
    '<img src=x onerror=alert(1)>', '‮evil', 'x'.repeat(5000), 'unknown']);
  if (r < 0.6) return Array.from({ length: Math.floor(rand() * 5) }, () => value(depth + 1));
  const o = {};
  for (let i = 0; i < Math.floor(rand() * 6); i++) o[pick(KEYS)] = value(depth + 1);
  return o;
}
function mutate(x, depth = 0) {
  if (Array.isArray(x)) return x.map((v) => (rand() < 0.1 ? value(depth) : mutate(v, depth + 1)));
  if (x && typeof x === 'object') {
    const o = {};
    for (const [k, v] of Object.entries(x)) if (rand() > 0.05) o[k] = rand() < 0.08 ? value(depth) : mutate(v, depth + 1);
    return o;
  }
  return x;
}
const full = report({ mode: 'fact_verification', verdict: verdict({ independent_groups: { supporting: 1, contradicting: 1 } }), contradictions: [contradiction], comparison,
  uncertainties: ['Single source: "x" is reported only by a.example', 'Undated source: [1] a.example gives no date'], limitations: ['wikipedia: rate_limited'] });
const inputs = [undefined, null, 0, 'x', [], {}, ...Array.from({ length: 600 }, () => value(0)),
  ...Array.from({ length: 600 }, () => mutate(task(full))), ...Array.from({ length: 200 }, () => mutate(task(report()))),
  ...Array.from({ length: 200 }, () => mutate(task({ ...full, verdict: null }))),
  ...Array.from({ length: 300 }, () => mutate(oldPocketOf(task(full))))];
const seen = new Set();
for (const input of inputs) {
  for (const adapt of [factsFromConsole, factsFromPocket]) {
    const facts = adapt(input);
    const a = compose(facts);
    const check = validateResponse(a);
    assert.ok(check.ok, `a valid response for ${JSON.stringify(input)?.slice(0, 200)}: ${check.problems}`);
    assert.equal(JSON.stringify(compose(adapt(input === undefined ? undefined : clone(input)))), JSON.stringify(a), 'the same input gives the same response');
    seen.add(a.form);
    evidenceEdges(input?.result ?? input, input);
    chooseForm(input);
    cautions(input);
  }
  checks += 2;
}
ok(['brief', 'verdict', 'compare', 'document'].every((f) => seen.has(f)), `generated inputs reached several forms: ${[...seen]}`);
eq(Object.prototype.hasOwnProperty.call(Object.prototype, 'evil'), false, 'nothing reached Object.prototype');
ok(validateResponse(compose(undefined)).ok && validateResponse(compose({ schema: 'nsf.facts/1' })).ok, 'compose of anything is valid');

// ---- hostile strings stay strings ------------------------------------------------------------------------------------

{
  const evil = '<img src=x onerror="window.__pwned=1">';
  const r = report({ question: evil, reasoning: { ...report().reasoning, answer: [sentence(`${evil} is ‮right‬.`, [1])] } });
  r.sources[0].title = evil;
  const t = task(r, { objective: evil });
  const resp = compose(factsFromConsole(t));
  eq(resp.question, evil, 'the question is kept as the same string');
  eq(resp.lead, `${evil} is  right .`, 'markup stays text; direction controls become spaces');
  const cmpResp = compose(factsFromConsole(task({ ...r, comparison: { items: [evil, '<script>x</script>'],
    rows: [{ aspect: evil, A: { text: evil, citations: [1] }, B: null }] } })));
  eq(cmpResp.lead, `${evil} and <script>x</script>, compared on 1 aspect.`, 'compare names the two things as text');
  eq(cmpResp.blocks[1].A.text, evil, 'a comparison cell keeps the markup as text');
  const walk = (x) => (typeof x === 'string' || typeof x === 'number' || typeof x === 'boolean' || x === null ? true
    : Array.isArray(x) ? x.every(walk) : Object.getPrototypeOf(x) === Object.prototype && Object.values(x).every(walk));
  ok(walk(resp) && walk(cmpResp), 'a response holds only strings, numbers, booleans, lists and plain objects');
  const proto = JSON.parse('{"result": {"__proto__": {"answer": [1, 2]}, "constructor": {"x": 1}, "answer": [], "sources": []}}');
  const f = factsFromConsole(proto);
  ok(validateResponse(compose(f)).ok && f.items.length === 0, 'a "__proto__" key in the JSON is data, never read as a field');
}

// ---- evidence edges (V3-4) -------------------------------------------------------------------------------------------

{
  const r = report({ findings: [{ statement: 'The Varnel River is 412 km long.', claims: ['11', '12', 'missing'] }] });
  r.reasoning.answer = [sentence('First.', [1, 2, 9]), sentence('Second.', [3])];
  const ev = { claims: [{ id: '11', text: 'It is 412 km.', canonical_url: 'http://site1.example/p' }, { id: '12', text: 'It is 412 km long.', source_url: 'http://site2.example/p' },
    { id: '13', text: 'It is 520 km long.', source_url: 'http://elsewhere.example/' }],
  links: [{ src: '11', dst: '12', kind: 'supports' }, { src: '13', dst: '11', kind: 'contradicts' }, { src: '11', dst: '99', kind: 'supports' },
    { src: '11', dst: '12', kind: 'derived_from' }, { src: '12', dst: '11', kind: 'supersedes' }] };
  const { edges, nodes } = evidenceEdges(r, ev);
  const got = edges.map((e) => `${e.from} ${e.kind} ${e.to}`).sort();
  eq(got, ['claim:11 from-source source:1', 'claim:11 supports claim:12', 'claim:12 from-source source:2', 'claim:12 supersedes claim:11',
    'claim:13 contradicts claim:11', 'finding:0 has-claim claim:11', 'finding:0 has-claim claim:12', 'sentence:0 cites source:1', 'sentence:0 cites source:2',
    'sentence:1 cites source:3'].sort(), 'only the links that exist: cites, finding -> claim -> source, claim -> claim');
  ok(!edges.some((e) => e.from.startsWith('sentence:') && e.kind !== 'cites'), 'a sentence only cites: no sentence "contradicts" edge');
  ok(nodes.every((n) => typeof n.label === 'string'), 'node labels are strings');
  const template = report({ reasoning: { generated_by: 'template', status: 'rejected', answer: [sentence('x', [1])] } });
  eq(evidenceEdges(template, {}).edges, [], 'no sentence edges from an answer that is not a model answer');
  eq(evidenceEdges(null, null), { nodes: [], edges: [] }, 'nothing in, nothing out');
}

// ---- purity: the source names no clock, randomness, page or network ----------------------------------------------------

{
  const src = fs.readFileSync(new URL('../../src/neuroscifi/presence/web/answer-model.mjs', import.meta.url), 'utf8')
    .replace(/\/\/.*$/gm, '').replace(/\/\*[\s\S]*?\*\//g, '');
  ok(!/\bDate\b/.test(src), 'the module does not use Date');
  for (const word of ['Math.random', 'performance.', 'document.', 'window.', 'globalThis', 'localStorage', 'setTimeout', 'fetch(',
    'addEventListener', 'innerHTML', 'eval(', 'Function(', 'import(']) ok(!src.includes(word), `the module does not use ${word}`);
  ok(!/^import /m.test(src), 'the module imports nothing');
}

// ---- LIVING S2b-1: Pocket since its report carries the facts, and a phone's answers saved before ------------------------

{ // the same report gives the same form, lead and cautions on both adapters wherever Pocket now has the fields
  const conflicting = report();
  conflicting.reasoning.answer[0].states = { C1: 'conflicting' };
  const injected = report({ sources: [source(1, { flags: { ...source(1).flags, injection: ['x'] } }), source(2), source(3, { cited: false })] });
  const cases = [
    ['a good short answer', report()],
    ['three sentences', report({ reasoning: { ...report().reasoning, answer: sentences(3) } })],
    ['a supported verdict with a contradicting group', report({ mode: 'fact_verification', contradictions: [contradiction],
      verdict: verdict({ independent_groups: { supporting: 2, contradicting: 1 }, contradicting: ['b'] }) })],
    ['a verdict', report({ mode: 'fact_verification', verdict: verdict() })],
    ['a comparison', report({ comparison })],
    ['answered from memory', report({ memory: { answered_from_memory: true, knowledge_ids: ['k1'] } })],
    ['a sense-only note', senseOnly()],
    ['a rejected model answer', report({ reasoning: { ...report().reasoning, status: 'rejected', answer: [] } })],
    ['a degraded model answer', report({ reasoning: { ...report().reasoning, status: 'degraded' } })],
    ['a weak monitor', report({ monitoring: { below_threshold: true, decision: 'answer', sufficiency: { enough: true, why: [] } } })],
    ['a conflicting sentence', conflicting],
    ['an injected source', injected],
    ['a period with nothing dated in it', report({ reasoning: { ...report().reasoning, note: { text: WINDOW.text, by: 'rules' }, period: { ...WINDOW } } })],
    ['a methodology table', report({ methodology: [{ aspect: 'design', text: 'randomised', citations: [1] }] })],
    ['set-aside sources', report({ set_aside: { 3: 'other sense' } })],
    ['no model reasoning at all', report({ reasoning: null, generated_by: null })],
  ];
  for (const [what, r] of cases) {
    const c = compose(factsFromConsole(task(r)));
    const p = compose(factsFromPocket(pocketOf(task(r))));
    eq([p.form, p.rule], [c.form, c.rule], `S2b-1, ${what}: Pocket chooses as the console`);
    eq(p.lead, c.lead, `S2b-1, ${what}: the same lead`);
    eq(ids(p.cautions), ids(c.cautions), `S2b-1, ${what}: the same cautions`);
    eq(unknownCautions(factsFromPocket(pocketOf(task(r)))), ['followup'], `S2b-1, ${what}: only the follow-up stays unknown on Pocket`);
  }
  const period = compose(factsFromPocket(pocketOf(task(cases.find(([w]) => w.startsWith('a period'))[1]))));
  eq([period.form, period.rule], ['document', 'not-answered'], 'S2b-1: nothing dated in the period: document, not answered');
  ok(ids(period.cautions).includes('outside-period'), 'S2b-1: the period row is a caution');
  // a list the phone received only in part: unknown, never "none"
  const cut = pocketOf(task(report({ contradictions: [contradiction] })));
  cut.report.contradictions = [];
  ok(compose(factsFromPocket(cut)).rule.endsWith('-unknown') || unknownCautions(factsFromPocket(cut)).includes('contradictions'),
    'S2b-1: contradictions cut off by the cap are not read as none');
}
{ // REVIEW_S2B1 m5 (A): a period with no note at all is still not answered (noteKind cannot mask the rule's own line)
  for (const [where, adapt, shape] of [['console', factsFromConsole, task], ['Pocket', factsFromPocket, (r) => pocketOf(task(r))]]) {
    const r = report({ reasoning: { ...report().reasoning, period: { ...WINDOW } } });
    const f = adapt(shape(r));
    eq(f.model.note, null, `m5 A, ${where}: the fixture has no note`);
    eq(chooseForm(f), { form: 'document', rule: 'not-answered' }, `m5 A, ${where}: a period without a note: not answered`);
  }
  // (C) a malformed period is UNKNOWN (document), never "no period"
  for (const bad of [{}, { text: 5 }, 'a period', [WINDOW], { text: '' }]) {
    for (const [where, adapt, shape] of [['console', factsFromConsole, task], ['Pocket', factsFromPocket, (r) => pocketOf(task(r))]]) {
      const r = report();
      const t = shape(r);
      (where === 'console' ? t.result : t.report).reasoning.period = bad;
      const f = adapt(t);
      eq(f.model.period, UNKNOWN, `m5 C, ${where}: a malformed period ${JSON.stringify(bad)} is unknown`);
      eq(chooseForm(f), { form: 'document', rule: 'not-answered-unknown' }, `m5 C, ${where}: a malformed period: document`);
      ok(unknownCautions(f).includes('outside-period'), `m5 C, ${where}: the period row is not known`);
    }
  }
}
{ // REVIEW_S2B1 m4: a null total (more than the server counts) with items that arrived is a partial list: unknown
  const p = pocketOf(task(report({ contradictions: [contradiction] })));
  p.report.totals.contradictions = null;
  eq(factsFromPocket(p).contradictions, UNKNOWN, 'm4: a null total with items: unknown');
  const q = pocketOf(task(report()));
  q.report.totals.contradictions = null;
  eq(factsFromPocket(q).contradictions, [], 'm4: a null total with no items (no list in the report): none');
}
{ // REVIEW_S2B1 m8: a source whose read mode is not said is not asserted live
  const p = pocketOf(task(report()));
  p.report.sources[0].retrieval_mode = null;
  const f = factsFromPocket(p);
  ok(unknownCautions(f).includes('not-live'), 'm8: an unsaid read mode: not-live is not known');
  eq(compose(f).trust.retrieval, UNKNOWN, 'm8: the trust line does not say live');
}
{ // a phone's answer saved before S2b-1 (no status, no totals, no findings): still opens, as a document, nothing raises
  for (const r of [report(), report({ mode: 'fact_verification', verdict: verdict() }), senseOnly(), report({ comparison })]) {
    const resp = compose(factsFromPocket(oldPocketOf(task(r))));
    eq(resp.form, 'document', 'old saved shape: a document');
    eq(validateResponse(resp), { ok: true, problems: [] }, 'old saved shape: a valid response');
  }
  const old = factsFromPocket(oldPocketOf(task(report())));
  for (const k of ['findings', 'comparison', 'methodology', 'memory', 'sense', 'setAside', 'monitor', 'table']) eq(old[k], UNKNOWN, `old saved shape: ${k} unknown`);
  eq(old.model.period, UNKNOWN, 'old saved shape: the period unknown');
}

console.log(`answer model checks passed (${checks})`);
