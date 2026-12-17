// Day 1 package 6 (UAT-09, DAY1-L02): a quick look-up whose model sentence is hedged and cites its one source is shown
// on the page with the weakness said beside it, instead of "I could not answer this well". Run by
// tests/presence/test_day1_p6_hedged_answer.py.
import assert from 'node:assert/strict';

const M = await import('../../src/neuroscifi/presence/web/answer-model.mjs');
const B = await import('../../src/neuroscifi/presence/web/bubble.mjs');
const { factsFromConsole, compose, validateResponse } = M;

const source = (n) => ({ n, title: `Page ${n}`, url: `http://site${n}.example/p`, domain: `site${n}.example`, published_at: null,
  retrieved_at: 1795176360, retrieval_mode: 'live', kind: 'page', cited: n === 1,
  flags: { boilerplate_removed: 0, hidden_removed: 0, injection: [], js_suspected: false, quarantined_sentences: 0, truncated: false } });
const WEAK = { below_threshold: true, decision: 'answer', sufficiency: { enough: false, why: ['only one independent source states it'] } };
function report(state, extra = {}) {
  return { question: 'How tall is Mount Orlen in metres?', mode: 'quick_lookup', as_of: 1795176360, live: true,
    answer: [{ text: '3 sources read; 1 statement cluster had usable evidence.', type: 'template', citations: [1], confidence: null, status: 'summary' },
      { text: 'Mount Orlen is 1,412 metres high.', type: 'quote', citations: [1], corroborating: [], confidence: 0.6, status: 'single_source',
        copies: 1, independent_sources: 1, verification: { state, category: 'stable', basis: 'b', reason: 'r' } }],
    findings: [], contradictions: [], uncertainties: [], limitations: [],
    freshness: { class: 'stable', window_seconds: null, satisfied: true, newest_source_at: null },
    sources: [source(1), source(2), source(3)], verdict: null, comparison: null, methodology: null, usage: {}, budget: null, sense: null,
    set_aside: {}, monitoring: WEAK,
    reasoning: { generated_by: 'model:m', status: 'model', label: 'x', reason: null, rejected: [], gaps: [], critique: null, usage: {},
      answer: [{ text: 'Mount Orlen is 1,412 metres high, according to one source.', citations: [1], claims: ['C1'], states: { C1: state },
        hedged: state !== 'supported', attributed: true }] },
    generated_by: 'model:m', ...extra };
}
const task = (r) => ({ id: '0f8fad5b-d9cb-469f-a165-70867728950e', objective: r.question, mode: 'quick_lookup', status: 'completed', result: r });
let checks = 0;
for (const state of ['insufficient', 'not_evaluated', 'supported']) {
  const resp = compose(factsFromConsole(task(report(state))));
  assert.notEqual(resp.form, 'document', `${state}: the hedged sentence is shown (got ${resp.form}/${resp.rule})`);
  assert.equal(resp.lead, 'Mount Orlen is 1,412 metres high, according to one source.', `${state}: the lead is the sentence`);
  const weak = resp.cautions.find((c) => c.id === 'weak-evidence');
  assert.ok(weak && weak.neverFolded, `${state}: the plain caution is shown, never folded`);
  assert.ok(resp.trust.words.startsWith('The answer check found the evidence not enough;') && !/each sentence checked|no disagreement/.test(resp.trust.words),
    `${state}: the trust line says the weakness and no assurance (${resp.trust.words})`);
  assert.ok(validateResponse(resp).ok, `${state}: valid ${JSON.stringify(validateResponse(resp).problems)}`);
  checks += 5;
}
{ // a disputed claim is still the document form; an abstained model answer too
  const disputed = compose(factsFromConsole(task(report('disputed'))));
  assert.equal(disputed.form, 'document', 'a disputed claim: document');
  const r = report('insufficient');
  r.reasoning.answer[0].hedged = false;
  assert.equal(compose(factsFromConsole(task(r))).form, 'document', 'an unhedged sentence on an insufficient claim: document');
  const none = report('insufficient');
  none.reasoning = { ...none.reasoning, status: 'rejected', answer: [], abstained: true };
  assert.equal(compose(factsFromConsole(task(none))).form, 'document', 'no model sentence: document');
  checks += 3;
}
{ // the bubble shows the sentence, not "I could not answer this well"
  const resp = compose(factsFromConsole(task(report('insufficient'))));
  const reply = B.replyOf({ spoken: [], talk: null, response: resp });
  assert.equal(reply.text, 'Mount Orlen is 1,412 metres high, according to one source.');
  checks += 1;
}
console.log(`day1 p6 hedged answer checks passed (${checks})`);
