// The agent's words in JavaScript (src/neuroscifi/presence/web/agent.mjs) against the shared contract
// tests/data/agent_words.json: FORMS deep-equal, every case, every error; agentText() renders the default while no
// name can be chosen (package W). Run by tests/presence/test_agent_words_js.py.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const V = JSON.parse(readFileSync(new URL('../data/agent_words.json', import.meta.url), 'utf8'));
const { FORMS, words, current, agentText } = await import('../../src/neuroscifi/presence/web/agent.mjs');
let checks = 0;
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks++; };

eq(JSON.parse(JSON.stringify(FORMS)), V.forms, 'FORMS equals the contract');
eq(Object.isFrozen(FORMS) && Object.isFrozen(FORMS.en) && Object.isFrozen(FORMS.en['{agent}']), true, 'FORMS is frozen');
for (const c of V.cases) {
  eq(words(c.template, c.name, { lang: c.lang, isolate: c.isolate }), c.out, `case ${JSON.stringify(c)}`);
}
for (const c of V.errors) {
  assert.throws(() => words(c.template, c.name, { lang: c.lang }), RangeError, `error ${JSON.stringify(c)}`);
  checks++;
}
eq(words('Talk to {agent}.'), 'Talk to your Neuro agent.', 'the name defaults to none');
eq(current(), null, 'W: no name can be chosen yet');
eq(agentText('{Agent} finished.'), 'Your Neuro agent finished.', 'agentText renders the default');
eq(agentText("{Agent's} records", { isolate: true }), "Your Neuro agent's records", 'the default is never isolated');
console.log(`agent words checks passed (${checks})`);
