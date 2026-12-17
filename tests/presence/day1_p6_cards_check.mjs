// Day 1 package 6 (DAY1-L08): a remark sent while research runs does not hide the research answer. Live, "Look up when
// the Forth Bridge was opened." then at once a remark: the remark's reply showed, and the research answer, arriving
// later for the earlier question, went into the folded part only. Run by tests/presence/test_day1_p6_hedged_answer.py.
import assert from 'node:assert/strict';

const B = await import('../../src/neuroscifi/presence/web/bubble.mjs');
const M = await import('../../src/neuroscifi/presence/web/answer-model.mjs');

const facts = (lead) => M.factsFromConsole({ id: 't1', objective: 'When was the Orlen bridge opened?', mode: 'quick_lookup', status: 'completed',
  result: { question: 'When was the Orlen bridge opened?', mode: 'quick_lookup', as_of: 1795176360, live: true,
    answer: [{ text: '1 source read.', type: 'template', citations: [1], confidence: null, status: 'summary' },
      { text: lead, type: 'quote', citations: [1], corroborating: [], confidence: 0.9, status: 'corroborated', copies: 1, independent_sources: 2,
        verification: { state: 'supported', category: 'stable', basis: 'b', reason: 'r' } }],
    findings: [], contradictions: [], uncertainties: [], limitations: [], freshness: { class: 'stable', window_seconds: null, satisfied: true, newest_source_at: 1 },
    sources: [{ n: 1, title: 'P', url: 'http://a.example/p', domain: 'a.example', published_at: 1, retrieved_at: 1795176360, retrieval_mode: 'live',
      kind: 'page', cited: true, flags: { boilerplate_removed: 0, hidden_removed: 0, injection: [], js_suspected: false, quarantined_sentences: 0, truncated: false } }],
    verdict: null, comparison: null, methodology: null, usage: {}, budget: null, sense: null, set_aside: {},
    reasoning: { generated_by: 'model:m', status: 'model', label: 'x', reason: null, rejected: [], gaps: [], critique: null, usage: {},
      answer: [{ text: lead, citations: [1], claims: ['C1'], states: { C1: 'supported' }, hedged: false }] }, generated_by: 'model:m' } });

let s = B.start();
s = B.sent(s, 'When was the Orlen bridge opened?');
s = B.accepted(s, 't1');
s = B.sent(s, 'By the way, I had a lovely walk by the river this morning.');
s = B.talked(s, { said: 'That sounds lovely.', turn: 'dt_1' });
s = B.answer(s, { taskId: 't1', facts: facts('The Orlen bridge was opened on 4 March 1890.') });
const v = B.view(s);
assert.equal(v.turn.reply.text, 'That sounds lovely.', 'the remark keeps its own reply');
const shown = [...v.turn.severe, ...v.late.flatMap((e) => e.severe.map((w) => B.WORDS.late(e.question, w)))];
assert.ok(shown.some((line) => line.includes('The Orlen bridge was opened on 4 March 1890.') && line.includes('When was the Orlen bridge opened?')),
  `the research answer is shown, unfolded, with its question: ${JSON.stringify(shown)}`);
console.log('day1 p6 cards checks passed (2)');
