// Research history as a quiet list (src/neuroscifi/console/web/history.mjs; LIVING S3b, ADR-120) under node, no
// browser: every status word (and Proposed, cancelling, no worker yet), every origin, and the table of homes as data:
// each fact a column of the old table showed is on the item, in words. Run by tests/console/test_history_js.py.
import assert from 'node:assert/strict';

const H = await import('../../src/neuroscifi/console/web/history.mjs');

let checks = 0;
const eq = (a, b, what) => { assert.deepEqual(a, b, what); checks += 1; };
const ok = (v, what) => { assert.ok(v, what); checks += 1; };

// the console's formatters, as console.js passes them (fmtTime, modeLabel)
const time = (t) => new Date(t * 1000).toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
const kind = (m) => ({ quick_lookup: 'Quick lookup', deep_research: 'Deep research', continuous: 'Continuous investigation' })[m] ?? m;
const CREATED = 1796824931;   // 2026-12-09 14:02:11 UTC
const task = (over = {}) => ({ id: 't1', objective: 'Which rivers feed Lake Baikal?', status: 'completed', mode: 'deep_research',
  origin: 'console', created_at: CREATED, cancel_requested: false, proposed: false, ...over });
const item = (over, opts = {}) => H.historyItem(task(over), { time, kind, ...opts });

// every status: its word, and the tone of the small mark (warn only for Partial and Failed)
const WORDS = { queued: ['Queued', 'neutral'], discovering: ['Discovering', 'info'], reading: ['Reading', 'info'],
  evaluating: ['Evaluating', 'info'], synthesizing: ['Synthesizing', 'info'], acting: ['Acting', 'info'], completed: ['Completed', 'ok'],
  partial: ['Partial', 'warn'], failed: ['Failed', 'warn'], cancelled: ['Cancelled', 'neutral'] };
eq(Object.keys(WORDS).sort(), Object.keys(H.TASK_LABELS).sort(), 'every status the server has is walked');
for (const [status, [word, tone]] of Object.entries(WORDS)) {
  const it = item({ status });
  eq([it.status, it.tone], [word, tone], `${status}: ${word}, ${tone}`);
  eq(H.isActive(task({ status })), !H.TERMINAL.includes(status), `${status}: active or ended`);
}
eq(item({ status: 'queued', proposed: true }).status, 'Proposed (awaiting your approval)', 'a proposal says so');
eq(item({ status: 'queued', proposed: true }).tone, 'neutral', 'a proposal is quiet');
eq(item({ status: 'reading', cancel_requested: true }).status, 'Reading · cancelling', 'a cancel in flight says so');
eq(item({ status: 'cancelled', cancel_requested: true }).status, 'Cancelled', 'an ended task does not say cancelling');
eq(item({ status: 'queued' }, { noWorker: true }).noWorker, true, '"no worker yet" when the console says so');
eq(item({ status: 'queued' }).noWorker, false, 'and not otherwise');
eq(H.NO_WORKER, 'no worker yet', 'the words of the stalled hint');

// every origin
const ORIGINS = [[{ origin: 'console' }, 'Owner console'], [{ origin: 'pocket' }, 'Pocket device'],
  [{ origin: 'console', family: 'fam-1' }, 'Pocket device'], [{ origin: 'monitor:3' }, 'Monitor #3'],
  [{ origin: 'refresh:12' }, 'Refresh of knowledge #12'], [{ origin: 'refresh-owner:4' }, 'Refresh of knowledge #4'],
  [{ origin: 'cli' }, 'Command line'], [{ origin: 'mcp' }, 'MCP client'], [{ origin: 'curiosity' }, 'Curiosity (autonomous)'],
  [{ origin: 'console', origin_label: 'Owner console (voice)' }, 'Owner console (voice)'], [{ origin: 'elsewhere' }, 'elsewhere']];
for (const [over, words] of ORIGINS) eq(item(over).facts[1], words, `origin ${JSON.stringify(over)}: ${words}`);

// the table of homes as data: each column of the old table, and where it is on the item now
const it = item({ status: 'failed', origin: 'monitor:3', mode: 'quick_lookup', objective: 'What changed in the tide tables?' });
const HOMES = [
  ['Status', 'line 2, first, with its mark', it.status === 'Failed' && it.tone === 'warn'],
  ['Kind of research', 'line 2, last', it.facts[2] === 'Quick lookup'],
  ['Objective', 'line 1', it.question === 'What changed in the tide tables?'],
  ['Created', 'line 2, after the status', it.facts[0] === '2026-12-09 14:02:11 UTC'],
  ['Origin', 'line 2, after the time', it.facts[1] === 'Monitor #3'],
];
for (const [column, home, holds] of HOMES) ok(holds, `${column} -> ${home}`);
eq(it.facts.length, 3, 'line 2 holds the time, the origin and the kind after the status');
eq(it.id, 't1', 'the item keeps the task id (data-task, the buttons\' ids)');

// the list's name and the sentence under a full list
eq(H.HISTORY_NAME, 'Research tasks, newest first', 'the old caption names the list');
eq(H.HISTORY_LIST, { class: 'history', role: 'list', 'aria-label': 'Research tasks, newest first' },
  'the list says it is a list (role="list": Safari with VoiceOver drops the semantics of a list without markers)');
eq(H.historyFoot(0, 0), null, 'no sentence under an empty list');
eq(H.historyFoot(99, 99), null, 'nor under 99');
eq(H.historyFoot(100, 100), 'The newest 100 are shown.', 'a full list says the newest 100 are shown');
eq(H.historyFoot(3, 100), null, 'a filter that leaves 3 of the 100 does not say 100 are shown');
eq(H.HISTORY_LIMIT, 100, 'the server is asked for the newest 100');

console.log(`history check ok (${checks} checks)`);
