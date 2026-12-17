// The composer's shared parts under node, no browser (package 5A; docs/ui/PRESENCE_ARCHITECTURE.md §7; ADR-098;
// docs/ui/RESPONSIVE_SPEC.md §1.4, §3.4-§3.6, §6, §7).
//   - ask-state.mjs's four mappings against fixtures built from the real producers (each names its file:line), and
//     every line COMPARED with today's words: the console's console.js and index.html as they were before ASK-A
//     replaced their research form with this ask box, and Pocket's research-ui.mjs and index.html, all four at commit
//     db49f67, stored in ask_baseline.mjs (no git needed, and HEAD moving changes nothing). Today's helpers
//     (errorText, kindList, askCount, fail, stageText, buttons, ...) are cut out of those files and run on the same
//     fixture, and their sentence must equal the composer's.
//   - every fixed sentence in TEXT is found in today's files, except the short list of new ones named below;
//   - malformed input never throws; ask.mjs in a small fake DOM (at rest, the microphone and Send, sending, the
//     override, focus, the count from 80 %, the one state line, the announcement's rate, ids, its height, dispose);
//     ask.css against the specification; no privacy sentence (O27); no kind of research (owner's words, 2026-12-04).
// Run by tests/presence/test_ask_js.py.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { gunzipSync } from 'node:zlib';
import * as BASE from './ask_baseline.mjs';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const read = (rel) => readFileSync(`${ROOT}${rel}`, 'utf8');
// a file as it was at the baseline commit (main at db49f67, before ASK-A), checked against its stored digest
const before = (rel) => {
  const f = BASE.FILES[rel];
  assert.ok(f, `the baseline holds ${rel}`);
  const text = gunzipSync(Buffer.from(f.gzip.join(''), 'base64')).toString('utf8');
  assert.equal(createHash('sha256').update(text).digest('hex'), f.sha256, `${rel}: the stored baseline is whole`);
  return text;
};
const A = await import('../../src/neuroscifi/presence/web/ask-state.mjs');
const { agentText } = await import('../../src/neuroscifi/presence/web/agent.mjs');
const C = await import('../../src/neuroscifi/presence/web/ask.mjs');
const ARCH = read('docs/ui/PRESENCE_ARCHITECTURE.md');
const SPEC = read('docs/ui/RESPONSIVE_SPEC.md');
const flat = (text) => text.replace(/\s+/g, ' ');
// today's words (the console's research form and submitResearch are gone after ASK-A)
assert.equal(BASE.COMMIT, 'db49f67', 'the stored baseline is main before ASK-A');
// Package W: the computer is "your machine" and the one you talk to is "your Neuro agent" (the owner's decisions
// MACHINE-WORDS-2026-12-05 and AGENT-NAME). The baseline is read with exactly those word changes made, longest first,
// so every other word is still compared with db49f67's; the composer's templates are compared as they read (agentText).
const W_WORDS = [
  ['Web access is off for this individual, so nothing was sent. Turn it on with “Turn on web access” to research.',
    'Web access is off, so nothing was sent. To research, choose “Turn on web access”.'],
  ['a name from this individual’s own evidence', "a name from your Neuro agent\\'s own evidence"],   // in a '…' literal
  ['Answered from what this individual has stored', 'Answered from what your Neuro agent has stored'],
  ['the fingerprint on the Spark console', "the fingerprint on your machine's console"],
  ["from the Spark's by more than", "from the machine's by more than"],
  ['Spark unreachable. Saved findings', 'Your machine is unreachable. Saved findings'],
  ['Question for your Spark', 'Ask anything'],
  ['Research is not available from this Spark.', 'Research is not available from your machine.'],   // review M2
  ['Your Spark', 'Your machine'], ['your Spark', 'your machine'], ['this Spark', 'this machine'],
  ['No Spark key', 'No machine key'], ['Spark returned', 'Machine returned'], ['Spark unreachable', 'Machine unreachable'],
];
const nowW = (text) => W_WORDS.reduce((t, [was, now]) => t.split(was).join(now), text);
const CJ = nowW(before('src/neuroscifi/console/web/console.js'));
const CH = nowW(before('src/neuroscifi/console/web/index.html'));
const PU = nowW(before('src/neuroscifi/pocket/web/research-ui.mjs'));
const PH = nowW(before('src/neuroscifi/pocket/web/index.html'));

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks += 1; };
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks += 1; };

// ---- cutting today's code out of its files ---------------------------------------------------------------------------
function block(src, start) {
  const at = src.indexOf(start);
  assert.ok(at >= 0, `today's code has ${start}`);
  let depth = 0;
  for (let i = src.indexOf('{', at); i < src.length; i += 1) {
    if (src[i] === '{') depth += 1;
    else if (src[i] === '}' && (depth -= 1) === 0) return src.slice(at, i + 1);
  }
  throw new Error(`unbalanced: ${start}`);
}
const line = (src, start) => { const at = src.indexOf(start); assert.ok(at >= 0, start); return src.slice(at, src.indexOf('\n', at)); };
const stmt = (src, start) => { const at = src.indexOf(start); assert.ok(at >= 0, start); return src.slice(at, src.indexOf(';\n', at) + 1); };
const grab = (src, re) => { const m = re.exec(src); assert.ok(m, `today's code matches ${re}`); return m[1]; };

const REPORT_MESSAGES = (() => {
  const rr = block(CJ, 'function renderReport(');
  const from = rr.indexOf('stageList(t),'), to = rr.indexOf('reportActions(t),');
  assert.ok(from > 0 && to > from, 'renderReport lists its messages between stageList and reportActions');
  return rr.slice(from + 'stageList(t),'.length, to);
})();
// The console: errorText and its sentences, kindList, short, modeLabel, taskLabel, errorBlock, queuedHint, askCount.
const consoleWeb = { status: null };
const askField = { value: '' }, askCountEl = { textContent: '', className: '' };
const TODAY_C = new Function('h', 'technical', 'rich', '$', 'say', 'web', [
  block(CJ, 'class ApiError'), line(CJ, 'const WEB_OFF_TEXT = '), line(CJ, 'const isWebOff = '), block(CJ, 'function errorText('),
  line(CJ, 'const OFFLINE_TEXT = '), block(CJ, 'const PRIVATE_KINDS = '), block(CJ, 'function kindList('),
  block(CJ, 'function privacyKinds('), block(CJ, 'const MODE_LABELS = '), block(CJ, 'const TASK_LABELS = '),
  line(CJ, 'const TERMINAL = '), line(CJ, 'const modeLabel = '), line(CJ, 'const short = '), line(CJ, 'const isActive = '),
  block(CJ, 'function taskLabel('), line(CJ, 'const TECHNICAL = '), block(CJ, 'function errorBlock('),
  block(CJ, 'function queuedHint('), line(CJ, 'const MAX_TEXT_BODY = '), block(CJ, 'function askCount('),
  line(CJ, 'const WEB_OFF_WHY = '),
  // renderReport's messages for a task, in its order (between the stage list and the report's buttons)
  `const reportMessages = (t, workerMissing) => [${REPORT_MESSAGES}];`,
  'return { ApiError, errorText, kindList, privacyKinds, modeLabel, short, taskLabel, errorBlock, queuedHint, askCount, isActive, reportMessages, OFFLINE_TEXT, WEB_OFF_TEXT, WEB_OFF_WHY };',
].join('\n'))(
  (tag, attrs, ...kids) => ({ tag, text: attrs?.text ?? kids.flat().filter((k) => typeof k === 'string').join(''), kids }),
  () => null, (t) => [t], (id) => (id === 'askObjective' ? askField : id === 'askCount' ? askCountEl : {}),
  (el, text) => { el.textContent = text; }, consoleWeb);
const SR = block(CJ, 'async function submitResearch(');
const RR = block(CJ, 'function renderReport(');
const cExpr = (expr, names, values) => new Function(...names, `return (${expr});`)(...values);
const C_SENT = {
  working: grab(block(CJ, 'async function act('), /say\(statusEl, '([^']*)', 'busy'\)/),
  empty: grab(SR, /say\(\$\('askStatus'\), '([^']*)', 'error'\)/),
  history: (t) => cExpr(grab(SR, /return (`Answered from what[^`]*`);/), ['t', 'short'], [t, TODAY_C.short]),
  read: (t) => cExpr(grab(SR, /const read = (t\.resolved_followup \? `[^`]*` : '');/), ['t'], [t]),
  queued: (t) => cExpr(grab(SR, /return (`Research queued[^`]*`);/), ['t', 'short', 'modeLabel', 'read'], [t, TODAY_C.short, TODAY_C.modeLabel, C_SENT.read(t)]),
  already: (t) => cExpr(grab(SR, /if \(t\.deduplicated \|\| t\.existing\) return (`[^`]*`);/), ['read'], [C_SENT.read(t)]),
  refused: (refused) => cExpr(grab(SR, /say\(status, (`Nothing was sent\.[\s\S]*?'), 'error'\);/), ['kindList', 'refused'], [TODAY_C.kindList, refused]),
  stopping: grab(RR, /h\('p', \{ class: 'msg busy', text: '([^']*)' \}\)/),
  workerStopped: grab(RR, /id: 'workerStopped', text: '([^']*)'/),
  memory: grab(RR, /badge\('([^']*)', 'neutral'\)/),
  // Day 1 package 7 changed two of db49f67's error words on purpose: no "(HTTP N)" after a message, and a busy
  // instance (503) in plain words, not the API's (OPS-27); and a machine that stopped answering says to start it again
  // with `nsf start` (DAY1-L12), the command that now starts it.
  error: (status, message) => status === 503 ? 'Your machine is busy with another request. Please try again in a moment.'
    : message === TODAY_C.OFFLINE_TEXT ? 'Your machine stopped answering. Run `nsf start` on it again and open the link it prints.'
    : TODAY_C.errorText(new TODAY_C.ApiError(status, message)).replace(/ \(HTTP \d+\)$/, ''),
  thrown: () => TODAY_C.errorText(new Error('boom')),
};
const CONFIRM = /confirmAction\('([^']*)',\s*(`Your question contains[\s\S]*?'),\s*'([^']*)'\)/.exec(block(CJ, 'function wireResearch('));
ok(CONFIRM, 'today\'s confirmation before a disclosure');
// the line the console shows for a task: the report's one message for it (renderReport, errorBlock, queuedHint), else
// taskLabel (with the "Answered from memory" badge)
// Today's report shows all its messages at once; the composer has one line. The choice is the composer's own rule (no
// helper today makes it): the first of renderReport's messages (cut from HEAD, run here), else taskLabel with the
// "Answered from memory" badge; a proposed task's label first, as its report shows only that badge.
function consoleTaskLine(t, { workerMissing = false, workerDown = false } = {}) {
  const T = TODAY_C;
  if (t.proposed && !['completed', 'partial', 'failed', 'cancelled'].includes(t.status)) return T.taskLabel(t);
  consoleWeb.status = workerDown ? { worker: { alive: false } } : null;
  const first = T.reportMessages(t, () => workerMissing).find(Boolean);
  if (first) return first.tag === 'p' ? first.text : first.kids.find((k) => k?.tag === 'p').text;
  return t.status === 'completed' && t.result?.memory?.answered_from_memory ? `${T.taskLabel(t)} · ${C_SENT.memory}` : T.taskLabel(t);
}

// Pocket: fail, stageText, laterNote, refusedNote, buttons (the count and the hint) and the submit handler's sentences.
const pocketEls = {};
const pocketEl = (id) => (pocketEls[id] ??= { value: '', textContent: '', disabled: false, setAttribute() {}, removeAttribute() {}, focus() {} });
const pocketNav = { onLine: true };
const TODAY_P = new Function('$', 'navigator', [
  'let research=true, paired=true, busy=false, dictation=null, tasks=[], current=null, workerRunning=null, said=null;',
  'const close=()=>{}, layout=()=>{}, setSession=()=>{}, queueMicrotask=()=>{};',
  'const say=t=>{said=t;};',
  line(PU, 'const TERMINAL='), block(PU, 'const LABEL='), line(PU, 'const MAX='), line(PU, 'const NO_WORKER='),
  line(PU, 'const active='), line(PU, 'const PRIVATE_WORDS='), block(PU, 'function stageText('), block(PU, 'function fail('),
  block(PU, 'const NODE_TEXT='), block(PU, 'function laterNote('), stmt(PU, 'const refusedNote='), block(PU, 'function body('),
  line(PU, 'const bytes='), block(PU, 'function buttons('),
  'return { stageText, laterNote, refusedNote, buttons, body, bytes, NO_WORKER, PRIVATE_WORDS,',
  '  fail: (e) => { said = null; fail(e); return said; },',
  '  set: (o) => { if ("workerRunning" in o) workerRunning = o.workerRunning; if ("busy" in o) busy = o.busy; if ("paired" in o) paired = o.paired; if ("research" in o) research = o.research; } };',
].join('\n'))(pocketEl, pocketNav);
{ const fail = TODAY_P.fail; TODAY_P.fail = (e) => nowSend(fail(e)); }   // no "submit" (fix round 2, part 1)
const SUBMIT_P = block(PU, '$("researchform").onsubmit=');
const DRAIN = block(PU, 'async function drain(');
const pExpr = (expr, names, values) => new Function(...names, `return (${expr});`)(...values);
const P_SENT = {
  queued: grab(SUBMIT_P, /say\("(Queued on your machine\. [^"]*)"\)/),
  queuedNoWorker: pExpr(grab(SUBMIT_P, /say\(("Queued on your machine, but "[^;]*?)\);/), ['NO_WORKER'], [TODAY_P.NO_WORKER]),
  refusedHere: (found) => {
    const words = pExpr(grab(SUBMIT_P, /const words=(found\.map\(k=>PRIVATE_WORDS\[k\]\))/), ['found', 'PRIVATE_WORDS'], [found, TODAY_P.PRIVATE_WORDS]);
    const list = pExpr(grab(SUBMIT_P, /list=(words\.length>1\?[^;]*);/), ['words'], [words]);
    return nowSend(pExpr(grab(SUBMIT_P, /say\(("Nothing was sent\. The question contains "\+list\+"[^"]*")\)/), ['list'], [list]));
  },
  kept: (err) => pExpr(grab(SUBMIT_P, /say\((err\.code==="unverified"\?[\s\S]*?)\);\n/), ['err'], [err]),
  notKept: (e) => pExpr(grab(SUBMIT_P, /catch\(e\)\{say\((\(e\.message\|\|"Could not keep the question\."\)\+"[^"]*")\);\}/), ['e'], [e]),
  parts: (sent, gone) => {
    const parts = [];
    if (sent) parts.push(pExpr(grab(DRAIN, /if\(sent\)parts\.push\(([\s\S]*?)\);\n/), ['sent'], [sent]));
    if (gone) parts.push(pExpr(grab(DRAIN, /if\(gone\)parts\.push\(([\s\S]*?)\);\n/), ['gone'], [gone]));
    return parts.join(' ');
  },
  draining: grab(block(PU, 'function drawOutbox('), /textContent=draining\?"([^"]*)":"Send now"/),
};
// Pocket's outbox row (drawOutbox): today's words for one entry, with when()/keptUntil() as markers, then without the
// two dates (the mapping reads no clock; §7.2 lists this line)
const OUTBOX_ROW = grab(block(PU, 'function drawOutbox('), /text\.append\(node\("small",([\s\S]*?)\)\);\n/);
const outboxRow = (r) => pExpr(OUTBOX_ROW, ['q', 'r', 'elsewhere', 'when', 'keptUntil', 'outbox'],
  [r.outbox, r, false, () => '@W', () => '@K', { until: () => 0 }]).replace(' · written @W', '').replace(' · kept on this device until @K', '');
// the line names the question that waits, the last one (fix round 1 of ASK-B, C6): "Waiting to send “{question}”", and
// how many others wait with it (fix round 2, L4): "… and {n} more"
const waitingNow = (r, named = r, more = 0) => outboxRow(r).replace(/^Waiting to send/, `Waiting to send “${named.outbox.objective}”${more ? ` and ${more} more` : ''}`);
const pocketError = (status, code, message = `Machine returned ${status}`) => Object.assign(new Error(message), { status, code, body: { error: code } });
// Pocket's count, Submit and hint for a field, a kind of research and the page's state (buttons())
function pocketButtons(text, { mode = '', paired = true, research = true, busy = false, online = true } = {}) {
  pocketEl('objective').value = text;
  pocketEl('researchmode').value = mode;
  for (const id of ['objectivecount', 'researchsubmit', 'researchsubmithint', 'dictate']) Object.assign(pocketEl(id), { textContent: '', disabled: false });
  pocketNav.onLine = online;
  TODAY_P.set({ paired, research, busy });
  TODAY_P.buttons();
  TODAY_P.set({ paired: true, research: true, busy: false });
  pocketNav.onLine = true;
  return { count: pocketEls.objectivecount.textContent, disabled: pocketEls.researchsubmit.disabled, hint: pocketEls.researchsubmithint.textContent };
}
// Fix round 1 of ASK-B (B4, "the console's wins"): today's Pocket sentences that name Submit, a research-enabled
// Spark or bytes, in their new words; every other sentence stays today's
const B4_WORDS = new Map([
  ['Type a question to enable Submit.', 'Type a question first.'],
  ['Shorten the question to enable Submit.', 'Shorten the question to send it.'],
]);
const nowP = (said) => B4_WORDS.get(said) ?? said;
// Fix round 2 of ASK-B (part 1, the lead's decision): "Submit" is gone from what a person reads or hears; the control is
// Send. Today's two refusals of personal details end "send again." now (refusedHere, refusedBySpark)
const SEND_WORDS = [['Remove personal details and submit again.', 'Remove personal details and send again.']];
const nowSend = (said) => (typeof said === 'string' ? SEND_WORDS.reduce((s, [was, now]) => (s.endsWith(was) ? s.slice(0, -was.length) + now : s), said) : said);
// today's count ("N / 300 characters · B / 1024 bytes") in the console's form; the bytes named only when they alone
// are over: then "Too long by {over} bytes." (fix round 2, W2: the line says to shorten it, once)
function pocketCountNow(today) {
  const m = /^(\d+) \/ (\d+) characters · (\d+) \/ (\d+) bytes/.exec(today);
  if (!m) return today;
  const [chars, limit, bytes, byteLimit] = m.slice(1).map(Number);
  return bytes > byteLimit && chars <= limit ? `Too long by ${bytes - byteLimit} bytes.` : `${chars} of ${limit} characters`;
}
function consoleCount(text) {
  askField.value = text;
  askCountEl.textContent = '';
  const fits = TODAY_C.askCount();
  return { fits, text: askCountEl.textContent };
}

// ---- 1. the limits, read from the architecture (AD-5, §7.3) and from the code that enforces them ---------------------
{
  const m = /The limits that stay\*\*: the console['’]s (\d+) characters .*?in a body of (\d+) bytes less the (\d+) .*?Pocket['’]s (\d+) characters and (\d+) bytes/.exec(flat(ARCH));
  ok(m, 'architecture §7.3 states the limits that stay, the console\'s byte limit with them');
  const [, consoleChars, consoleBytes, reserve, pocketChars, pocketBytes] = m.map(Number);
  const num = (src, rx, name) => { const x = rx.exec(src); ok(x, `${name} ${rx}`); return Number(x[1]); };
  eq([A.LIMITS.console.chars, A.LIMITS.console.bytes, A.LIMITS.console.reserve], [consoleChars, consoleBytes, reserve], 'console: §7.3');
  eq(A.LIMITS.console.chars, num(read('src/neuroscifi/webcortex/orchestrator.py'), /^MAX_OBJECTIVE = (\d+)/m, 'orchestrator'), 'console: the server checks the same');
  eq(A.LIMITS.console.bytes, num(read('src/neuroscifi/console/server.py'), /^MAX_TEXT_BODY = (\d+)/m, 'console server'), 'console: the body limit in bytes');
  eq(A.LIMITS.console.reserve, num(CJ, /const left = MAX_TEXT_BODY - (\d+) - bytes/, 'console.js'), 'console: askCount keeps 200 bytes for the rest');
  eq([A.LIMITS.pocket.chars, A.LIMITS.pocket.bytes], [pocketChars, pocketBytes], 'Pocket: §7.3');
  eq(A.LIMITS.pocket.chars, num(read('src/neuroscifi/pocket/server.py'), /^MAX_OBJECTIVE = (\d+)/m, 'pocket server'), 'Pocket: the bridge checks the same');
  eq(A.LIMITS.pocket.bytes, num(read('src/neuroscifi/pocket/server.py'), /^RESEARCH_BODY_LIMIT = (\d+)/m, 'pocket server'), 'Pocket: the bridge body limit');
  eq([A.LIMITS.pocket.chars, A.LIMITS.pocket.bytes], [num(PU, /MAX=(\d+)/, 'research-ui'), num(PU, /MAX_BYTES=(\d+)/, 'research-ui')], 'Pocket: the page counts the same');
  ok(Object.isFrozen(A.LIMITS) && Object.isFrozen(A.LIMITS.console), 'the limits cannot be changed by a caller');
}

// ---- 2. the states, words and API of architecture §7.2-§7.3 ----------------------------------------------------------
{
  const block2 = /export const STATES = Object\.freeze\(\[([^\]]*)\]\)/.exec(ARCH);
  ok(block2, '§7.2 lists the states');
  eq([...A.STATES], [...block2[1].matchAll(/'(\w+)'/g)].map((x) => x[1]), 'the twelve states of §7.2, unknown included');
  const table = ARCH.slice(ARCH.indexOf('| Word shown | State |'), ARCH.indexOf('"Cancelled" is a tenth word'));
  let rows = 0;
  for (const row of table.split('\n').slice(2).filter((r) => r.startsWith('|'))) {
    const [word, state] = row.split('|').slice(1, 3).map((x) => x.trim());
    if (/note/.test(state)) continue;                      // web-off: the line, checked below
    const key = /`(\w+)`/.exec(state)[1];
    eq(A.TEXT.word[key], word === '(nothing)' ? '' : word.replace('step n of 4', 'step {n} of 4'), `the word of ${key} is the architecture's`);
    rows += 1;
  }
  eq(rows, A.STATES.length, 'every state has its row');
  const web = /The line says today's `WEB_OFF_TEXT` \(`console\.js:\d+`\) with a link "([^"]+)" \(`href="([^"]+)"`\)/.exec(flat(ARCH));
  ok(web, '§7.2 states the web-off line and link');
  const off = A.fromSubmit({ kind: 'web-off' });
  eq([off.state, off.line, off.primary.label, off.primary.href, off.primary.action], ['failed', TODAY_C.WEB_OFF_TEXT, web[1], web[2], 'web-on'],
    'web-off: today\'s sentence, with the link to the switch');
  ok(CH.includes(`id="webEnable">${web[1]}</button>`), 'the link says what today\'s switch says');
  // the API names: the mappings and their options, the outcome kinds, mountAsk's options and methods, the ids
  const s72 = ARCH.slice(ARCH.indexOf('### 7.2'), ARCH.indexOf('### 7.3'));
  const s73 = ARCH.slice(ARCH.indexOf('### 7.3'), ARCH.indexOf('## 8.'));
  for (const [, name, args] of s72.matchAll(/export function (\w+)\(([^)]*)\)/g)) {
    ok(typeof A[name] === 'function', `ask-state.mjs exports ${name}`);
    for (const [, option] of (/\{([^}]*)\}/.exec(args)?.[1] ?? '').matchAll(/(\w+)(?: = [^,]*)?(?:,|$)/g)) {
      ok(read('src/neuroscifi/presence/web/ask-state.mjs').includes(`'${option}'`), `${name} reads its option ${option}`);
    }
  }
  const kinds = [...flat(s72).matchAll(/\{ kind: '([\w-]+)'/g)].map((x) => x[1]);
  eq(new Set(kinds), new Set(['sending', 'task', 'history', 'clarify', 'refused', 'web-off', 'error', 'thrown', 'offline', 'empty', 'too-long']),
    '§7.2 lists the outcome kinds the code reads');
  for (const k of kinds) ok(read('src/neuroscifi/presence/web/ask-state.mjs').includes(`kind === '${k}'`), `fromSubmit reads ${k}`);
  ok(/the server's field is `clarify`/.test(flat(s72)) && /`unknown`, the twelfth state/.test(flat(s72)), '§7.2: clarify and the twelfth state');
  const api = /export function mountAsk\(root, \{([^}]*)\}\);/.exec(s73);
  ok(api, '§7.3 gives mountAsk');
  const ASK_SRC0 = read('src/neuroscifi/presence/web/ask.mjs');
  for (const o of api[1].split(',').map((x) => x.trim())) ok(ASK_SRC0.includes(`options.${o}`) || ASK_SRC0.includes(`'${o}'`), `mountAsk reads ${o}`);
  const methods = /-> \{([\s\S]*?dispose\(\)) \}/.exec(s73)[1];
  for (const [, m] of methods.matchAll(/(\w+)\(/g)) ok(ASK_SRC0.includes(`${m}(`), `the composer has ${m}()`);
  const ADAPTER = read('src/neuroscifi/console/web/ask-console.mjs');
  for (const id of ['askForm', 'askObjective', 'askBtn', 'askCount', 'askStatus', 'askDisclose', 'askDiscloseRow']) {
    ok(s73.includes(`\`${id}\``), `§7.3: ASK-A passes ${id}`);
    ok(CH.includes(`id="${id}"`), `${id} is an id of the form before`);
    ok(ADAPTER.includes(`'${id}'`), `ask-console.mjs passes ${id}`);
  }
  ok(CH.includes('id="askMode"') && !ADAPTER.includes('askMode') && !read('src/neuroscifi/console/web/index.html').includes('askMode'), 'askMode is gone with the selector');
  ok(/class="ask-composer"/.test(s73) && /`setAvailability\(\{ send, reason, online \}\)`/.test(s73) && /there is no `setCapture`/.test(flat(s73)), '§7.3: the root class, setAvailability, no setCapture');
  ok(/no `modes` option, no `setModes` and no `mode`/.test(flat(s73)) && !/options\.modes|setModes|setCapture|onTalk/.test(read('src/neuroscifi/presence/web/ask.mjs')), '§7.3 and ask.mjs: no kind of research, no setCapture, no Talk of its own');
  for (const said of [A.TEXT.both.unknown, A.TEXT.both.unknownSubmit, A.TEXT.word.drafted, consoleTaskLine({ status: 'completed', result: { memory: { answered_from_memory: true } } }),
    'Waiting to send “{question}” · {note}']) ok(flat(s72).includes(`"${said}"`), `§7.2 lists "${said}" among the lines with no counterpart today`);
  ok(/says today's sentences/.test(s72) && /\*\*The override\.\*\*/.test(s73) && /\*\*The count\.\*\*/.test(s73), '§7.2-§7.3: the line rule, the override, the count');
}

// ---- 3. fixtures from the real producers, each line compared with today's ------------------------------------------
// The console's task row: webcortex/orchestrator.py _public (orchestrator.py:617-623: the _PUBLIC fields of :149,
// proposed, worker_alive) as GET /api/web/tasks/{id} returns it. The fields are read from the source.
const ORCH = read('src/neuroscifi/webcortex/orchestrator.py');
const PUBLIC = [...ORCH.match(/_PUBLIC = \(([^)]*)\)/s)[1].matchAll(/"(\w+)"/g)].map((x) => x[1]);
ok(['status', 'error', 'cancel_requested', 'result', 'mode', 'objective'].every((k) => PUBLIC.includes(k)), 'the task row carries the fields the mapping reads');
ok(/out\["proposed"\] = task\["stage"\] == "proposed"/.test(ORCH) && /out\["worker_alive"\] = worker_alive\(task\)/.test(ORCH), 'proposed and worker_alive are the row\'s own');
const consoleTask = (o = {}) => ({ ...Object.fromEntries(PUBLIC.map((k) => [k, null])), id: 'a1b2c3', objective: 'Is numpy 2.5.5 recommended?',
  mode: 'technical', status: 'queued', origin: 'console', usage: {}, cancel_requested: 0, created_at: 1764700000,
  updated_at: 1764700000, stages_done: [], proposed: false, origin_label: 'You, from the console', worker_alive: null, ...o });
// the errors a run really ends with, built as their producers build them
ok(/error = f"\{type\(exc\)\.__name__\}: \{str\(exc\)\[:500\]\}"/.test(ORCH), 'a crash ends a run as "Type: message" (orchestrator.py:2628)');
const CRASH = 'ConnectionError: provider closed the connection';
const NOTHING = `${grab(ORCH, /return f"(Nothing could be read: every source tried failed) \(\{_labels\(reading\)\}\)"/)} (timeout)`;   // orchestrator.py:2888 via :2590, :2925
ok(/report, error = None, f"\{stopped\}: \{str\(exc\)\[:200\]\}; no partial report: \{type\(inner\)\.__name__\}"/.test(ORCH), 'a stop with no report (orchestrator.py:2626)');
const STOPPED = `stopped: ${read('src/neuroscifi/webcortex/state.py').match(/^DISABLED_MESSAGE = "([^"]+)"/m)[1]}; no partial report: RuntimeError`;
const AUTONOMY = /return \{"refused": f"daily \{scope\} research budget exhausted on \{day_of\(now\)\}: \{reason\}"\}/.test(read('src/neuroscifi/webcortex/autonomy.py'))
  && /return f"\{key\}: \{_count\(float\(limits\[key\]\) - left\[key\]\)\} used of \{_count\(limits\[key\]\)\}"/.test(read('src/neuroscifi/webcortex/autonomy.py'))
  ? 'daily autonomous research budget exhausted on 2026-12-03: searches: 5 used of 5' : null;
ok(AUTONOMY, 'an autonomous task cancelled for its budget (autonomy.py:485, :401, stored by orchestrator.py:2481)');
ok(/run\.limit\(WEB_OFF if disabled/.test(ORCH) && /status = "partial"/.test(ORCH), 'web access turned off mid-run ends it as partial, with WEB_OFF a limitation, not an error (orchestrator.py:2610-2617)');
// Pocket's task row: pocket/server.py task_detail (:542-555).
const POCKET = read('src/neuroscifi/pocket/server.py');
ok(/def task_summary\(task\):\s+return \{"id": task\["id"\], "objective": task\["objective"\], "status": task\["status"\]/.test(POCKET), 'Pocket\'s row starts with id, objective, status');
ok(/"error": _text\(task\.get\("error"\), 200\) or None/.test(POCKET), 'Pocket\'s row cuts error at 200');
const pocketTask = (o = {}) => ({ id: 'a1b2c3', objective: 'Is numpy 2.5.5 recommended?', status: 'queued', stage: null,
  mode: 'technical', created: 1764700000, updated: 1764700000, stages_done: [], cancel_requested: false, error: null,
  spent: { searches: 0, pages: 0 }, continued_from: null, report: null, ...o });
// Every status a task row can have (webcortex/types.py TASK_STATES) maps to a real state.
const TASK_STATES = [...read('src/neuroscifi/webcortex/types.py').match(/^TASK_STATES = \(([^)]*)\)/ms)[1].matchAll(/"(\w+)"/g)].map((x) => x[1]);
eq(TASK_STATES.length, 10, 'ten task statuses (acting: an action task, NERVOUS 10.1)');
for (const status of TASK_STATES) {
  ok(A.fromTask(consoleTask({ status })).state !== 'unknown', `console row ${status} has a state`);
  ok(A.fromTask(pocketTask({ status }), { app: 'pocket' }).state !== 'unknown', `Pocket row ${status} has a state`);
}
// DAY1-L06: a failed action is not "an error inside the research worker"; a failed research still is
eq(A.fromTask(consoleTask({ status: 'failed', mode: 'act', error: 'act failed' })).line, A.TEXT.console.line.actionError, 'a failed action in its own words');
ok(!/research worker/.test(A.TEXT.console.line.actionError), 'no research worker for an action');
eq(A.fromTask(consoleTask({ status: 'failed', error: 'boom' })).line, A.TEXT.console.line.workerError, 'a failed research as before');
// The console's submit outcomes: console/server.py _web_submit (:501-545), as tests/console/test_console_web.py asserts
// them (:224 refused, :474 history, :492 clarify, :496 resolved_followup); the clarify text is webcortex/intent.py's;
// the privacy refusal as an HTTP error is orchestrator.prepare's message; web-off is state.DISABLED_MESSAGE.
const CLARIFY = 'Which version do you mean? “that version” refers to something said earlier, and there is no earlier question in this conversation to take it from. Ask again and name it (package and version, e.g. “Is numpy 2.5.5 secure?”).';
ok(read('src/neuroscifi/webcortex/intent.py').includes('"clarify": f"Which {what} do you mean? “{anaphor}” refers to something said earlier'), 'the clarify text is intent.py\'s');
const PRIVATE_400 = /raise ValidationError\(f"(objective contains private data \(\{', '\.join\(kinds\)\}\); it was not sent anywhere\. )"/.exec(ORCH);
ok(PRIVATE_400, 'orchestrator.prepare words the privacy refusal');
const privacyMessage = (kinds) => `${PRIVATE_400[1].replace("{', '.join(kinds)}", kinds.join(', '))}Remove it, or pass authorization='owner-approved-disclosure' to disclose it`;
const DISABLED = /^DISABLED_MESSAGE = "([^"]+)"/m.exec(read('src/neuroscifi/webcortex/state.py'))[1];
const FOLLOWUP = { question: 'Is numpy 2.5.5 secure, stable and recommended?', subject: 'numpy 2.5.5', anaphor: 'that version', previous: 'Is numpy 2.5.5 recommended?' };
// Pocket's outbox rows: outbox.mjs entry() and replace(); notes from research-ui.mjs laterNote and refusedNote.
const OUTBOX = read('src/neuroscifi/pocket/web/outbox.mjs');
ok(/const question=\{objective:data\.objective,state:"waiting",note:"",spark:spark\?\.key\|\|null,tries:0\};/.test(OUTBOX), 'outbox.mjs builds the row the fixtures copy');
ok(/outbox\.replace\(rows,item\.id,\{state:"refused",note:refusedNote\(error\)\}\)/.test(PU), 'a refused entry carries its note (research-ui.mjs:274)');
const row = (state, note = '', o = {}) => ({ id: '7a1e3c2b-1f0e-4c3a-9b8d-2e6f5a4c3b21', created: 1764700000000, keep: 'week',
  outbox: { objective: 'Is numpy 2.5.5 recommended?', state, note, spark: 'spark-key', tries: 0, ...o } });
const OUT_OF_REACH = TODAY_P.laterNote({ status: 0 });
const HOURLY_LATER = TODAY_P.laterNote({ status: 429 });
const REFUSED_NOTE = TODAY_P.refusedNote({ status: 400, code: 'private_data' });

// [name, producer, run, want: [state, line, tone, primary, secondary(, accepted)]]; `line` is today's, computed by today's code
const T = (name, source, run, want) => ({ name, source, run, want });
const STAGE_LIST = ['discovering', 'reading', 'evaluating', 'synthesizing'];
const L = (t, o) => consoleTaskLine(t, o);
const TASKS = [
  T('queued', 'orchestrator.submit: a new task is queued', () => A.fromTask(consoleTask()), ['queued', L(consoleTask()), 'normal', 'open', 'cancel']),
  T('queued, no worker yet', 'console.js workerMissing (the page computes it)', () => A.fromTask(consoleTask(), { workerMissing: true }),
    ['queued', L(consoleTask(), { workerMissing: true }), 'warn', 'open', 'cancel']),
  T('queued, no worker alive', 'web status worker.alive false (queuedHint)', () => A.fromTask(consoleTask(), { workerMissing: true, workerDown: true }),
    ['queued', L(consoleTask(), { workerMissing: true, workerDown: true }), 'warn', 'open', 'cancel']),
  T('queued, stopping, no worker', 'orchestrator.cancel on a queued task held by a lease', () => A.fromTask(consoleTask({ cancel_requested: 1 }), { workerMissing: true }),
    ['queued', L(consoleTask({ cancel_requested: 1 }), { workerMissing: true }), 'normal', 'open', null]),
  ...['discovering', 'reading', 'evaluating', 'synthesizing'].map((status, i) => T(status, 'TASK_STATES', () => A.fromTask(consoleTask({ status, stages_done: STAGE_LIST.slice(0, i) })),
    ['running', L(consoleTask({ status })), 'normal', 'open', 'cancel'])),
  T('stopping', 'orchestrator.cancel: running -> cancel_requested', () => A.fromTask(consoleTask({ status: 'reading', cancel_requested: 1 })),
    ['running', L(consoleTask({ status: 'reading', cancel_requested: 1 })), 'normal', 'open', null]),
  T('worker stopped', 'orchestrator.worker_alive False for a dead holder (:623)', () => A.fromTask(consoleTask({ status: 'reading', worker_alive: false })),
    ['paused', L(consoleTask({ status: 'reading', worker_alive: false })), 'warn', 'open', 'cancel']),
  T('worker stopped, then cancelled', 'a dead holder with cancel requested: renderReport says the cancel first', () => A.fromTask(consoleTask({ status: 'reading', worker_alive: false, cancel_requested: 1 })),
    ['paused', L(consoleTask({ status: 'reading', worker_alive: false, cancel_requested: 1 })), 'warn', 'open', null]),
  T('cancelled, completed', 'TERMINAL: nothing in the report, the label', () => A.fromTask(consoleTask({ status: 'completed', cancel_requested: 1 })), ['completed', L(consoleTask({ status: 'completed', cancel_requested: 1 })), 'normal', 'open', null]),
  T('proposed', 'orchestrator.submit(proposed=True): stage "proposed" (:621)', () => A.fromTask(consoleTask({ proposed: true, stage: 'proposed', origin: 'curiosity' })),
    ['awaiting_approval', L(consoleTask({ proposed: true })), 'warn', 'open', null]),
  T('completed', 'TERMINAL_STATES', () => A.fromTask(consoleTask({ status: 'completed', result: { sources: [] } })), ['completed', L(consoleTask({ status: 'completed', result: { sources: [] } })), 'normal', 'open', null]),
  T('completed from memory', 'result.memory.answered_from_memory (renderReport\'s badge)', () => A.fromTask(consoleTask({ status: 'completed', result: { memory: { answered_from_memory: true } } })),
    ['completed', L(consoleTask({ status: 'completed', result: { memory: { answered_from_memory: true } } })), 'normal', 'open', null]),
  T('partial, web turned off', 'orchestrator.py:2610-2617: WEB_OFF is a limitation; error None', () => A.fromTask(consoleTask({ status: 'partial' })),
    ['completed', L(consoleTask({ status: 'partial' })), 'warn', 'open', 'run-again']),
  T('partial, stopped without a report', 'orchestrator.py:2626', () => A.fromTask(consoleTask({ status: 'partial', error: STOPPED })),
    ['completed', L(consoleTask({ status: 'partial', error: STOPPED })), 'warn', 'open', 'run-again']),
  T('failed, a crash', 'orchestrator.py:2628', () => A.fromTask(consoleTask({ status: 'failed', error: CRASH })),
    ['failed', L(consoleTask({ status: 'failed', error: CRASH })), 'danger', 'open', 'resume']),
  T('failed, nothing read', 'orchestrator.py:2888 via :2590, :2925', () => A.fromTask(consoleTask({ status: 'failed', error: NOTHING })),
    ['failed', L(consoleTask({ status: 'failed', error: NOTHING })), 'danger', 'open', 'resume']),
  T('cancelled', 'orchestrator.cancel: queued -> cancelled', () => A.fromTask(consoleTask({ status: 'cancelled', cancel_requested: 1 })), ['cancelled', L(consoleTask({ status: 'cancelled', cancel_requested: 1 })), 'normal', 'open', 'run-again']),
  T('cancelled by its budget', 'autonomy.py:485 stored at orchestrator.py:2481', () => A.fromTask(consoleTask({ status: 'cancelled', error: AUTONOMY, cancel_requested: 1, origin: 'curiosity' })),
    ['cancelled', L(consoleTask({ status: 'cancelled', error: AUTONOMY })), 'normal', 'open', 'run-again']),
  // Pocket's rows: stageText
  T('Pocket queued', 'task_detail', () => A.fromTask(pocketTask(), { app: 'pocket' }), ['queued', TODAY_P.stageText(pocketTask()), 'normal', 'open', 'cancel']),
  T('Pocket queued, no worker', 'research_list worker_running false', () => A.fromTask(pocketTask(), { app: 'pocket', workerMissing: true }),
    ['queued', (TODAY_P.set({ workerRunning: false }), TODAY_P.stageText(pocketTask())), 'warn', 'open', 'cancel']),
  T('Pocket evaluating, spent', 'task_detail spent (0.7.0)', () => A.fromTask(pocketTask({ status: 'evaluating', spent: { searches: 3, pages: 5 } }), { app: 'pocket' }),
    ['running', (TODAY_P.set({ workerRunning: null }), TODAY_P.stageText(pocketTask({ status: 'evaluating', spent: { searches: 3, pages: 5 } }))), 'normal', 'open', 'cancel']),
  T('Pocket reading, nothing spent', 'task_detail', () => A.fromTask(pocketTask({ status: 'reading' }), { app: 'pocket' }),
    ['running', TODAY_P.stageText(pocketTask({ status: 'reading' })), 'normal', 'open', 'cancel']),
  T('Pocket cancelling', 'task_detail cancel_requested bool', () => A.fromTask(pocketTask({ status: 'reading', cancel_requested: true }), { app: 'pocket' }),
    ['running', TODAY_P.stageText(pocketTask({ status: 'reading', cancel_requested: true })), 'normal', 'open', null]),
  T('Pocket failed', 'task_detail', () => A.fromTask(pocketTask({ status: 'failed', error: 'ConnectionError: x' }), { app: 'pocket' }),
    ['failed', TODAY_P.stageText(pocketTask({ status: 'failed' })), 'danger', 'open', 'continue']),
  T('Pocket completed', 'task_detail', () => A.fromTask(pocketTask({ status: 'completed' }), { app: 'pocket' }), ['completed', 'Completed', 'normal', 'open', null]),
  // LIVING S1: an offer of the research to this device (research_session status offered_to_you) surfaces in the thread
  T('Pocket reading, a hand-off offered', 'research_session offered_to_you', () => A.fromTask(pocketTask({ status: 'reading' }), { app: 'pocket', handoff: { owner: 'tablet' } }),
    ['running', TODAY_P.stageText(pocketTask({ status: 'reading' })), 'normal', 'open', 'cancel']),
];
const APP_P = { app: 'pocket' };
const SUBMITS = [
  T('sending', 'act(): "Working…"', () => A.fromSubmit({ kind: 'sending' }), ['submitted', C_SENT.working, 'normal', null, null, false]),
  // RELATIONAL: a conversation reply (dialogue/turn.py), its look-up and its forget; a reply without words says nothing
  T('talk', 'console/server.py _talked', () => A.fromSubmit({ kind: 'talk', said: 'Evening. <b>Long</b> day?', look_up: null, turn: 'dt_1', asked: 'good evening' }),
    ['completed', 'Evening. <b>Long</b> day? · Conversation; nothing was looked up', 'normal', null, 'forget-talk', true]),   // N1: no offer, no button
  T('talk, a self-disclosure with no offer', 'Day 1 re-review N1', () => A.fromSubmit({ kind: 'talk', said: 'I am sorry.', look_up: null, turn: 'dt_6', asked: 'I have HIV and live in Leeds' }),
    ['completed', 'I am sorry. · Conversation; nothing was looked up', 'normal', null, 'forget-talk', true]),
  T('talk, an offered look-up', 'dialogue/grace.py look_up', () => A.fromSubmit({ kind: 'talk', said: 'Probably June.', look_up: 'When is the solstice?', turn: 'dt_2', asked: 'solstice soon?' }, { app: 'pocket' }),
    ['completed', 'Probably June. · Conversation; nothing was looked up', 'normal', 'look-up', 'forget-talk', true]),
  T('talk, read only', 'a device that follows the owner (P-e)', () => A.fromSubmit({ kind: 'talk', said: 'Fine.', turn: 'dt_4', read_only: true, asked: 'hi' }, { app: 'pocket' }),
    ['completed', 'Fine. · Conversation; nothing was looked up', 'normal', null, null, true]),
  // Day 1 package 5: a request to act with no folder allowed leads to Allowed places, never to a look-up (the console's)
  T('talk, allow a folder first', 'dialogue/turn.py _allow_first', () => A.fromSubmit({ kind: 'talk', said: 'Allow a folder first.', look_up: null, turn: 'dt_5', asked: 'rename a.txt', link: { href: '#places', label: 'Allowed places' } }),
    ['completed', 'Allow a folder first. · Conversation; nothing was looked up', 'normal', 'places', 'forget-talk', true]),
  T('talk, a link elsewhere', 'only #places leads anywhere', () => A.fromSubmit({ kind: 'talk', said: 'Fine.', turn: 'dt_6', asked: 'hi', link: { href: 'https://example.org/' } }),
    ['completed', 'Fine. · Conversation; nothing was looked up', 'normal', null, 'forget-talk', true]),
  T('talk, no words', 'a malformed reply', () => A.fromSubmit({ kind: 'talk', said: '  ', turn: 'dt_3' }), ['unknown', A.TEXT.both.unknownSubmit, 'warn', null, null, false]),
  T('talk forgotten', 'POST /api/talk {forget}', () => A.fromSubmit({ kind: 'forgotten' }), ['completed', A.TEXT.talk.forgotten, 'normal', null, null, false]),
  T('queued', 'POST /api/web/tasks -> the task row', () => A.fromSubmit({ kind: 'task', task: consoleTask() }), ['queued', C_SENT.queued(consoleTask()), 'normal', 'open', 'cancel', true]),
  T('queued, a follow-up read', 'console/server.py:541; test_console_web.py:496', () => A.fromSubmit({ kind: 'task', task: consoleTask({ objective: FOLLOWUP.question, resolved_followup: FOLLOWUP }) }),
    ['queued', C_SENT.queued(consoleTask({ objective: FOLLOWUP.question, resolved_followup: FOLLOWUP })), 'normal', 'open', 'cancel', true]),
  T('queued, a long question', 'short(objective, 90)', () => A.fromSubmit({ kind: 'task', task: consoleTask({ objective: 'Why '.repeat(40), mode: 'auto' }) }),
    ['queued', C_SENT.queued(consoleTask({ objective: 'Why '.repeat(40), mode: 'auto' })), 'normal', 'open', 'cancel', true]),
  T('deduplicated', 'orchestrator.submit: deduplicated', () => A.fromSubmit({ kind: 'task', task: consoleTask({ status: 'reading', deduplicated: true }) }),
    ['running', C_SENT.already(consoleTask()), 'normal', 'open', 'cancel', true]),
  T('history', 'console/server.py:521; test_console_web.py:474', () => A.fromSubmit({ kind: 'history', objective: 'What has changed in your understanding of predictive coding?', topic: 'predictive coding', history: { subjects: [] } }),
    ['completed', C_SENT.history({ topic: 'predictive coding' }), 'normal', null, null, true]),
  T('clarify', 'console/server.py:526; test_console_web.py:492', () => A.fromSubmit({ kind: 'clarify', objective: 'Is that version secure, stable and recommended?', clarify: CLARIFY }),
    ['drafted', CLARIFY, 'warn', null, null, false]),
  T('refused', 'console/server.py _web_submit; test_console_web.py:224', () => A.fromSubmit({ kind: 'refused', refused: 'private_data', kinds: ['email'], error: privacyMessage(['email']) }),
    ['awaiting_approval', C_SENT.refused(['email']), 'warn', null, null, false]),
  T('refused, three kinds and one unknown', 'console.js kindList', () => A.fromSubmit({ kind: 'refused', kinds: ['email', 'phone', 'some_new_kind'] }),
    ['awaiting_approval', C_SENT.refused(['email', 'phone', 'some_new_kind']), 'warn', null, null, false]),
  T('refused as HTTP 400', 'orchestrator.prepare\'s ValidationError (privacyKinds)', () => A.fromSubmit({ kind: 'error', status: 400, message: privacyMessage(['api_key', 'jwt', 'iban']) }),
    ['awaiting_approval', C_SENT.refused(['api_key', 'jwt', 'iban']), 'warn', null, null, false]),
  T('web off', 'state.require_enabled: 409', () => A.fromSubmit({ kind: 'error', status: 409, message: DISABLED }), ['failed', C_SENT.error(409, DISABLED), 'warn', 'web-on', null, false]),
  T('writes paused', 'state.require_writable: 507', () => A.fromSubmit({ kind: 'error', status: 507, message: 'web memory writes are paused: free disk space below 1 GiB' }),
    ['paused', C_SENT.error(507, 'web memory writes are paused: free disk space below 1 GiB'), 'warn', null, null, false]),
  T('busy', 'console/server.py: 503 instance busy; retry', () => A.fromSubmit({ kind: 'error', status: 503, message: 'instance busy; retry' }),
    ['failed', C_SENT.error(503, 'instance busy; retry'), 'warn', null, null, false]),   // OPS-27: a wait, not a danger
  T('another 409', 'a Conflict about something else', () => A.fromSubmit({ kind: 'error', status: 409, message: 'the owner already has 3 open web questions' }),
    ['failed', C_SENT.error(409, 'the owner already has 3 open web questions'), 'warn', null, null, false]),
  T('the allowance', '409 allowance is spent', () => A.fromSubmit({ kind: 'error', status: 409, message: 'the daily allowance is spent' }),
    ['failed', C_SENT.error(409, 'the daily allowance is spent'), 'warn', null, null, false]),
  T('too large (client)', 'console.js request(): ApiError(0, "Request is larger than…")', () => A.fromSubmit({ kind: 'error', status: 0, message: 'Request is larger than 8192 bytes; shorten the text fields.' }),
    ['offline', C_SENT.error(0, 'Request is larger than 8192 bytes; shorten the text fields.'), 'warn', null, null, false]),
  T('server stopped', 'console.js request(): fetch failed -> ApiError(0, OFFLINE_TEXT)', () => A.fromSubmit({ kind: 'offline' }),
    ['offline', C_SENT.error(0, TODAY_C.OFFLINE_TEXT), 'warn', null, null, false]),
  T('a thrown adapter', 'errorText of a non-ApiError', () => A.fromSubmit({ kind: 'thrown' }), ['failed', C_SENT.thrown(), 'danger', null, null, false]),
  T('empty', 'submitResearch: no objective', () => A.fromSubmit({ kind: 'empty' }), ['empty', C_SENT.empty, 'warn', null, null, false]),
  T('too long', 'askCount', () => A.fromSubmit({ kind: 'too-long', chars: 2001, limit: 2000 }), ['drafted', consoleCount('x'.repeat(2001)).text, 'danger', null, null, false]),
  // Pocket: research_submit (pocket/server.py:648 201 {id}, :624/:632 200 {id, replayed}); fail() for the rest
  // LIVING S1 (owner decision LIVING-ANSWERS 4): the card's Cancel research is gone, so the sent task's Cancel is the
  // thread's from the moment it is sent, as the console's outcome has had it (secondary 'cancel', was null)
  T('Pocket queued', 'pocket/server.py:648', () => A.fromSubmit({ kind: 'task', task: { id: 'a1b2c3' } }, APP_P), ['queued', P_SENT.queued, 'normal', 'open', 'cancel', true]),
  T('Pocket replayed', 'pocket/server.py:624', () => A.fromSubmit({ kind: 'task', task: { id: 'a1b2c3', replayed: true } }, APP_P), ['queued', P_SENT.queued, 'normal', 'open', 'cancel', true]),
  T('Pocket queued, no worker', 'research-ui.mjs:889', () => A.fromSubmit({ kind: 'task', task: { id: 'a1b2c3' } }, { app: 'pocket', workerMissing: true }),
    ['queued', P_SENT.queuedNoWorker, 'warn', 'open', 'cancel', true]),
  T('Pocket sending', 'buttons(): busy', () => A.fromSubmit({ kind: 'sending' }, APP_P), ['submitted', pocketButtons('q', { busy: true }).hint, 'normal', null, null, false]),
  T('Pocket refused here', 'research-ui.mjs:878-883', () => A.fromSubmit({ kind: 'refused', kinds: ['email', 'file_path'] }, APP_P),
    ['drafted', P_SENT.refusedHere(['email', 'file_path']), 'warn', null, null, false]),
  ...[[400, 'private_data', 'drafted'], [404, undefined, 'failed'], [200, 'unverified', 'failed'], [0, 'no_pin', 'failed'], [403, 'node_revoked', 'failed'],
    [429, 'daily_budget', 'failed'], [429, undefined, 'failed'], [507, undefined, 'paused'], [400, 'too_long', 'failed'], [403, undefined, 'failed'],
    [0, undefined, 'offline'], [502, undefined, 'failed'], [409, 'owned', 'failed'], [0, 'not_paired', 'failed']].map(([status, code, state]) =>
    T(`Pocket ${status} ${code ?? ''}`, 'research-ui.mjs fail() (pocket/server.py:638 private_data, :641 daily_budget)', () => A.fromSubmit({ kind: 'error', status, code, message: `Machine returned ${status}` }, APP_P),
      [state, TODAY_P.fail(pocketError(status, code)) ?? '', status >= 500 && status !== 507 ? 'danger' : 'warn', null, null, false])),
  T('Pocket kept, out of reach', 'research-ui.mjs:894-900', () => A.fromSubmit({ kind: 'offline', kept: true }, APP_P), ['offline', P_SENT.kept({ status: 0 }), 'warn', null, null, true]),
  T('Pocket kept, unconfirmed', 'research-ui.mjs:894-900 (unverified)', () => A.fromSubmit({ kind: 'offline', kept: true, unverified: true }, APP_P),
    ['offline', P_SENT.kept({ status: 200, code: 'unverified' }), 'warn', null, null, true]),
  T('Pocket not kept (outbox full)', 'research-ui.mjs:192, :901', () => A.fromSubmit({ kind: 'offline', kept: false, message: '10 questions are already waiting. Remove one first.' }, APP_P),
    ['failed', P_SENT.notKept({ message: '10 questions are already waiting. Remove one first.' }), 'warn', null, null, false]),
  T('Pocket not kept, no reason', 'research-ui.mjs:901', () => A.fromSubmit({ kind: 'offline' }, APP_P), ['failed', P_SENT.notKept({}), 'warn', null, null, false]),
  T('Pocket web off', 'research-ui.mjs:85', () => A.fromSubmit({ kind: 'web-off' }, APP_P), ['failed', TODAY_P.fail(pocketError(404)), 'warn', null, null, false]),
  T('Pocket empty', 'buttons(): no text', () => A.fromSubmit({ kind: 'empty' }, APP_P), ['empty', nowP(pocketButtons('').hint), 'warn', null, null, false]),
  T('Pocket too long', 'buttons(): too long', () => A.fromSubmit({ kind: 'too-long', bytes: 1100, limit: 1024 }, APP_P), ['drafted', nowP(pocketButtons('𝄞'.repeat(300)).hint), 'danger', null, null, false]),
];
// each line is drawOutbox's row (outboxRow) for the newest waiting entry or the first refused one, drain()'s parts, or
// #outboxsend's "Sending…"
const OUTBOXES = [
  T('offline', 'outbox.mjs entry; laterNote(status 0); heldBy "network" (research-ui.mjs:283)', () => A.fromOutbox([row('waiting', OUT_OF_REACH)], false, { heldBy: 'network' }),
    ['offline', waitingNow(row('waiting', OUT_OF_REACH)), 'warn', 'send-now', null]),
  T('offline, nothing tried yet', 'outbox.mjs entry (note "")', () => A.fromOutbox([row('waiting')], false), ['offline', waitingNow(row('waiting')), 'warn', 'send-now', null]),
  T('waiting, online', 'the backoff before the next try', () => A.fromOutbox([row('waiting'), row('waiting', '', { objective: 'Is Go 1.23 stable?' })], true), ['offline', waitingNow(row('waiting'), row('waiting', '', { objective: 'Is Go 1.23 stable?' }), 1), 'normal', 'send-now', null]),
  T('three waiting', 'L4: the latest named, the two others counted', () => A.fromOutbox([row('waiting'), row('waiting'), row('waiting', '', { objective: 'Is Go 1.23 stable?' })], true),
    ['offline', waitingNow(row('waiting'), row('waiting', '', { objective: 'Is Go 1.23 stable?' }), 2), 'normal', 'send-now', null]),
  T('held by the Spark', 'heldBy "spark"; laterNote 429', () => A.fromOutbox([row('waiting', HOURLY_LATER, { tries: 2 })], true, { heldBy: 'spark' }),
    ['paused', waitingNow(row('waiting', HOURLY_LATER)), 'warn', 'send-now', null]),
  T('sending', 'drain(): draining (#outboxsend)', () => A.fromOutbox([row('waiting')], true, { draining: true }), ['submitted', P_SENT.draining, 'normal', null, null]),
  T('refused for good', 'drain(): state "refused" with refusedNote', () => A.fromOutbox([row('refused', REFUSED_NOTE)], true), ['failed', outboxRow(row('refused', REFUSED_NOTE)), 'warn', 'edit', 'remove']),
  // no helper: today's row would be empty, and drain() always writes a note, so this row does not come from Pocket's code
  T('refused, no note', 'refusedNote of a 400 that is not private data', () => A.fromOutbox([row('refused')], true), ['failed', TODAY_P.refusedNote({ status: 400 }), 'warn', 'edit', 'remove']),
  T('sent once', 'drain(): sent 1', () => A.fromOutbox([], true, { sent: 1 }), ['empty', P_SENT.parts(1, 0), 'normal', null, null]),
  T('sent several, one gone', 'drain(): sent 2, gone 1', () => A.fromOutbox([], true, { sent: 2, gone: 1 }), ['empty', P_SENT.parts(2, 1), 'normal', null, null]),
  T('gone several', 'drain(): gone 3', () => A.fromOutbox([], true, { gone: 3 }), ['empty', P_SENT.parts(0, 3), 'normal', null, null]),
  T('nothing waits', 'no rows', () => A.fromOutbox([], true), ['empty', '', 'normal', null, null]),
];
const DRAFTS = [
  T('empty', 'the field', () => A.fromDraft('', A.LIMITS.console), ['empty', '', 'normal', null, null]),
  T('a question', 'the field', () => A.fromDraft('Is numpy 2.5.5 recommended?', A.LIMITS.console), ['drafted', 'Draft', 'normal', null, null]),
  T('2001 characters', 'askCount', () => A.fromDraft('x'.repeat(2001), A.LIMITS.console), ['drafted', consoleCount('x'.repeat(2001)).text, 'danger', null, null]),
  T('too many bytes', 'askCount (bytes)', () => A.fromDraft('𝄞'.repeat(1995), A.LIMITS.console), ['drafted', consoleCount('𝄞'.repeat(1995)).text, 'danger', null, null]),
  T('Pocket too many bytes', 'buttons()', () => A.fromDraft('𝄞'.repeat(300), A.LIMITS.pocket, APP_P), ['drafted', nowP(pocketButtons('𝄞'.repeat(300)).hint), 'danger', null, null]),
];
// V1 P-b, P-d (tests/js/continuity_check.mjs holds the words): the resolver's answers offer pick-up, choose and discard
const CARD_ID = '11111111-2222-4333-8444-555555555555';
const CUT = { kind: 'resume', task_id: CARD_ID, card: { goal: { task_id: CARD_ID, objective: 'Move the report', mode: 'act', status: 'failed' },
  open_questions: [{ id: 3, scope: `web:action:${CARD_ID}`, question: 'Continue?' }], pending_approvals: [], completed_effects: [],
  evidence_versions: [], next_step: { step: 'answer', question_id: 3, recoverable: true }, uncertain: [] } };
const CONTINUITIES = [
  T('offer', 'GET /api/web/resume', () => A.fromContinuity(CUT, { offer: true }), ['paused', 'Pick up where you stopped: “Move the report” (stopped).', 'normal', 'pick-up', null]),
  T('cut off', 'the card of an action cut off midway', () => A.fromContinuity(CUT), ['paused', '“Move the report” stopped before it finished. Kept: nothing it had found. Nothing restarts by itself.', 'warn', null, null]),
  T('which task', 'which_task', () => A.fromContinuity({ kind: 'which_task', question: 'Which one?', candidates: [{ id: CARD_ID, objective: 'Move the report' }] }),
    ['awaiting_approval', 'Which one?', 'warn', null, null]),
];
const shape = (vm) => [vm.state, vm.line, vm.tone, vm.primary?.action ?? null, vm.secondary?.action ?? null];
const PRODUCED = new Set();
for (const [group, list] of [['fromTask', TASKS], ['fromSubmit', SUBMITS], ['fromOutbox', OUTBOXES], ['fromDraft', DRAFTS], ['fromContinuity', CONTINUITIES]]) {
  for (const f of list) {
    const vm = f.run();
    eq(group === 'fromSubmit' ? [...shape(vm), vm.accepted] : shape(vm), f.want, `${group} ${f.name} (${f.source})`);
    eq(f.run(), vm, `${group} ${f.name}: the same input gives the same output`);
    ok(Object.isFrozen(vm) && Object.isFrozen(vm.controls.send) && Object.isFrozen(vm.kinds) && (!vm.primary || Object.isFrozen(vm.primary)), `${group} ${f.name}: frozen`);
    ok(A.STATES.includes(vm.state) && A.TONES.includes(vm.tone), `${group} ${f.name}: a known state and tone`);
    for (const a of [vm.primary, vm.secondary, ...(vm.thread?.actions ?? [])].filter(Boolean)) {
      PRODUCED.add(a.action);
      ok(A.ACTIONS.includes(a.action) && typeof a.label === 'string' && a.label, `${group} ${f.name}: action ${a.action}`);
    }
  }
}
eq(new Set(A.ACTIONS), PRODUCED, 'ACTIONS lists exactly the actions the mappings offer');
// the action labels are today's: the console's report and task list, Pocket's report and outbox
eq(['open', 'cancel', 'resume', 'run-again'].map((a) => A.TEXT.console.label[a]),
  ['Open', 'Cancel', ...grab(block(CJ, 'function reportActions('), /(t\.status === 'failed' \? '[^']*' : '[^']*')/).match(/'([^']*)' : '([^']*)'/).slice(1)], 'the console\'s action labels');
ok(/text: t\.id === web\.taskId \? 'Shown' : 'Open'/.test(CJ) && /class: 'danger', id: `cancel-\$\{t\.id\}`, text: 'Cancel'/.test(CJ), 'Open and Cancel are the task list\'s');
for (const [a, src] of [['open', 'node("button","Open")'], ['cancel', 'node("button","Cancel research")'], ['continue', 'node("button","Continue research")'],
  ['edit', 'node("button","Edit")'], ['remove', 'node("button","Remove")']]) ok(PU.includes(src) && src.includes(`"${A.TEXT.pocket.label[a]}"`), `Pocket's ${a}: ${src}`);
ok(PH.includes(`id="outboxsend">${A.TEXT.pocket.label['send-now']}</button>`), 'Pocket\'s Send now');
// the step is the real stage's place among the four; nothing else has one
eq(STAGE_LIST.map((status) => A.fromTask(consoleTask({ status })).step), [1, 2, 3, 4], 'steps 1 to 4');
ok([...TASKS, ...SUBMITS, ...OUTBOXES, ...DRAFTS].every((f) => (f.run().state === 'running') === (f.run().step !== null)), 'only running has a step');
// the limits are inclusive: exactly at the limit is a draft that may be sent
eq(A.fromDraft('x'.repeat(2000), A.LIMITS.console).line, 'Draft', '2000 characters fit');
eq(A.fromDraft('x'.repeat(300), A.LIMITS.pocket, APP_P).line, 'Draft', '300 characters fit on Pocket');
eq(A.fromSubmit({ kind: 'too-long', chars: 2000, limit: 2000 }).state, 'unknown', 'not over the limit is not "too long"');
eq(A.fromOutbox([row('waiting', OUT_OF_REACH)], true, { heldBy: 'network' }).word, 'Offline · waiting to send', 'out of reach while the phone is online is offline');
eq(A.fromOutbox([row('refused', REFUSED_NOTE)], true, { draining: true }).state, 'failed', 'draining with nothing waiting says what is there');
eq(A.fromSubmit({ kind: 'error', status: 409, message: 'Web access is off because the saved deny_domains is damaged' }).line, TODAY_C.WEB_OFF_TEXT, 'the damaged-settings 409 is web off');

// ---- 4. the counts: today's askCount and buttons() on the same text --------------------------------------------------
{
  const texts = ['', '   ', 'a', 'Is numpy 2.5.5 recommended?', 'x'.repeat(1999), 'x'.repeat(2000), 'x'.repeat(2001), '数'.repeat(300), '𝄞'.repeat(1990), '𝄞'.repeat(1995),
    '𝄞'.repeat(1989), `${'𝄞'.repeat(1989)}  `,
    '"quoted" \\ back\nslash', ' padded question  '];
  for (const text of texts) {
    const today = consoleCount(text);
    const vm = A.fromDraft(text, A.LIMITS.console);
    eq([vm.count.text, !vm.count.over], [today.text, today.fits], `console count of ${JSON.stringify(text.slice(0, 20))} (${[...text].length})`);
  }
  const ptexts = ['', ' ', 'a', 'x'.repeat(300), '数'.repeat(300), '𝄞'.repeat(250), '𝄞'.repeat(252), '𝄞'.repeat(260), '"q" \\', ' padded  '];
  for (const text of ptexts) {
    // today's body() with no kind of research chosen: what Pocket sends once the selector is gone (ASK-SIMPLE)
    const today = pocketButtons(text, { mode: '' });
    const vm = A.fromDraft(text, A.LIMITS.pocket, APP_P);
    eq(vm.count.text, pocketCountNow(today.count), `Pocket count of ${JSON.stringify(text.slice(0, 12))} (${[...text].length})`);
    eq(!(vm.state === 'drafted' && !vm.count.over), today.disabled, `Pocket: Submit as today for ${[...text].length} characters`);
  }
  // no kind of research is counted: an old caller's mode option changes nothing
  eq(A.fromDraft('𝄞'.repeat(252), A.LIMITS.pocket, { app: 'pocket', mode: 'fact_verification' }), A.fromDraft('𝄞'.repeat(252), A.LIMITS.pocket, APP_P),
    'the mode is not counted');
  // near: from 80 % of either limit, and always when over
  const near = (text, limits, o) => A.fromDraft(text, limits, o).count.near;
  eq([near('x'.repeat(1599), A.LIMITS.console), near('x'.repeat(1600), A.LIMITS.console), near('x'.repeat(2001), A.LIMITS.console)], [false, true, true], 'console: 80 % of 2000 characters');
  ok(near('𝄞'.repeat(1590), A.LIMITS.console) && !near('𝄞'.repeat(1580), A.LIMITS.console), 'console: 80 % of the bytes, before the characters');
  eq([near('x'.repeat(239), A.LIMITS.pocket, APP_P), near('x'.repeat(240), A.LIMITS.pocket, APP_P)], [false, true], 'Pocket: 80 % of 300 characters');
  ok(near('𝄞'.repeat(205), A.LIMITS.pocket, APP_P) && !near('𝄞'.repeat(200), A.LIMITS.pocket, APP_P), 'Pocket: 80 % of 1024 bytes');
  const sending = A.fromSubmit({ kind: 'sending' });
  eq([sending.controls.send.enabled, sending.controls.more.enabled, sending.controls.attach.enabled], [false, false, false], 'in flight: nothing to press twice');
  for (const f of [...TASKS, ...SUBMITS.filter((s) => !s.name.endsWith('sending')), ...OUTBOXES]) ok(f.run().controls.send.enabled, `${f.name}: Send is not blocked by a request state`);
  eq([A.fromDraft('', A.LIMITS.console).controls.send.shown, A.fromDraft('a', A.LIMITS.console).controls.talk.shown], [false, false], 'a draft: Send with text, Talk without');
}

// ---- 5. every fixed sentence is today's, except the new ones named here ----------------------------------------------
// Today's files with their string concatenations joined ('a ' +\n 'b' reads as 'a b'), searched for each sentence: its
// fixed parts in order, its {slots} standing for whatever today's code puts there.
const JOINED = [CJ, CH, PU, PH].map((s) => s.replace(/[`'"]\s*\+\s*[`'"]/g, '').replace(/&amp;/g, '&').replace(/\\'/g, "'"));
function inToday(template) {
  const parts = template.split(/\{\w+\}/).filter((p) => p !== '');
  if (!parts.length) return false;
  return JOINED.some((src) => {
    for (let at = src.indexOf(parts[0]); at >= 0; at = src.indexOf(parts[0], at + 1)) {
      let end = at + parts[0].length, found = true;
      for (const p of parts.slice(1)) {
        const next = src.indexOf(p, end);
        if (next < 0 || next - end > 120) { found = false; break; }
        end = next + p.length;
      }
      if (found) return true;
    }
    return false;
  });
}
// composed today by code, not written as one literal: each is compared above (queuedHint, the submit handler, stageText)
const COMPOSED = ['console.line.noWorker', 'console.line.workerDown', 'pocket.line.queuedNoWorker', 'pocket.line.queuedNoWorkerTask'];
// the only words with no counterpart today, each for a reason (listed in the report): the composer's own controls
// (RESPONSIVE_SPEC §3.5: More, Talk; attach is today's "choose files", capitalised as a button's name), the placeholder
// (owner decision O4), the honest "cannot tell" for malformed input, and the joins; and, by the lead's decision of fix
// round 2 (M1), the refusal of a question the person changed while it was in flight, and the refusal and confirmation
// that name the page's own question
function LEAF_PATHS(o, path) {
  return Object.entries(o).flatMap(([k, v]) => (typeof v === 'string' ? [`${path}.${k}`] : LEAF_PATHS(v, `${path}.${k}`)));
}
const NEW = ['both.placeholder', 'both.more', 'both.talk', 'both.attach', 'both.unknown', 'both.unknownSubmit', 'both.join', 'both.cut',
  'both.listMore', 'both.listTwo', 'console.line.refusedEdited', 'console.line.refusedOther', 'console.line.confirmTextOther',
  // fix round 1 of ASK-B, by the lead's decisions: Pocket's refusal of a question changed since (C5, the console's M1),
  // the question that waits named (C6), and today's words that named Submit or a research-enabled Spark (B4, B4_WORDS)
  'pocket.line.refusedBySparkEdited', 'pocket.line.waitingQuestion', 'pocket.line.typeFirst', 'pocket.line.shorten',
  // fix round 2 of ASK-B: the waiting question named with how many others wait (L4); no "submit" (part 1, SEND_WORDS)
  'pocket.line.waitingMore', 'pocket.line.refusedHere', 'pocket.line.refusedBySpark',
  // LIVING S1, the thread (owner decision LIVING-ANSWERS 3 and 4): its own words, each listed in the package's report
  ...Object.keys(A.TEXT.thread).map((k) => `thread.${k}`),
  // NERVOUS SPEC 10.2: an action task's status and kind, words in the existing label maps (no new element)
  'console.task.acting', 'pocket.task.acting', 'console.mode.act',
  // V1 P-b, P-d (spec 5.4, 5.5): the continuation, the state card and the interrupt line, words with no counterpart
  // before (tests/js/continuity_check.mjs pins them against the resolver's JSON)
  ...LEAF_PATHS(A.TEXT.continuity, 'continuity'),
  // RELATIONAL: a conversation reply's label, its two actions and the forget's words, with no counterpart before
  ...LEAF_PATHS(A.TEXT.talk, 'talk'), 'console.label.look-up', 'console.label.forget-talk', 'pocket.label.look-up',
  'pocket.label.forget-talk',
  // the conversation bubble (transcript plan, package A; the coordinator's rule 3): a proposal's one button says where it
  // leads instead of "Open"
  'console.label.review', 'pocket.label.review',
  // Day 1 package 5: the console's reply to a request to act with no folder allowed leads to its new page by name
  'console.label.places',
  // Day 1 package 7: no "(HTTP N)" after a message; a busy machine and a stopped action in plain words (OPS-27,
  // DAY1-L06), and the offline line names `nsf start` (DAY1-L12)
  'console.line.http', 'console.line.busy', 'console.line.actionError', 'console.line.offline',
  // Day 1 package 6 (DAY1-M05): the field is named with the placeholder's words and Send is called Send, for a screen
  // reader too, on every device
  'console.label.field', 'console.label.send', 'pocket.label.field', 'pocket.label.send'];
for (const [was, now] of B4_WORDS) ok(inToday(was) && !inToday(now), `B4: "${was}" was today's, "${now}" is new`);
for (const [was, now] of SEND_WORDS) ok(inToday(was) && !inToday(now), `part 1: "${was}" was today's, "${now}" is new`);
for (const path of ['pocket.line.refusedHere', 'pocket.line.refusedBySpark']) {
  const text = A.TEXT.pocket.line[path.slice('pocket.line.'.length)];
  ok(SEND_WORDS.some(([was, now]) => text.endsWith(now) && inToday(text.slice(0, -now.length) + was)), `${path}: today's but for "send again."`);
}
const LEAVES = [];
(function walk(o, path) {
  for (const [k, v] of Object.entries(o)) {
    const p = path ? `${path}.${k}` : k;
    if (typeof v === 'string') LEAVES.push([p, v]); else walk(v, p);
  }
})(A.TEXT, '');
for (const [path, text] of LEAVES) {
  if (path.startsWith('word.')) continue;                                      // §7.2's words, checked in section 2
  if (NEW.includes(path)) continue;
  if (COMPOSED.includes(path)) continue;
  ok(inToday(agentText(text)), `${path} is today's: ${JSON.stringify(text)}`);
}
for (const path of [...NEW, ...COMPOSED]) ok(LEAVES.some(([p]) => p === path), `${path} is a sentence of TEXT`);
ok(!LEAVES.some(([p]) => p === 'both.mode') && !LEAVES.some(([, v]) => /kind of research/i.test(v)) && CH.includes('>Kind of research</label>'),
  '"Kind of research" was the console\'s label before ASK-A and is no word of the ask box (owner\'s words, 2026-12-04)');
eq([...read('src/neuroscifi/console/web/index.html').matchAll(/<label for="(\w+)">Kind of research<\/label>/g)].map((x) => x[1]), ['monMode'],
  'the console\'s only kind selector left is the Monitors form\'s (D2: an open point for the owner)');
// DAY1-M05: before, the field was "Question or objective" and Send "Start research" (a kind of research named, and a
// name differing from the placeholder); now the field's name is the placeholder's words and Send is "Send", the same on
// every device
ok(CH.includes('<label for="askObjective">Question or objective</label>') && CH.includes('id="askBtn">Start research</button>'), 'the old names, as they were');
eq([A.TEXT.console.label.field, A.TEXT.pocket.label.field, A.TEXT.console.label.send, A.TEXT.pocket.label.send],
  [A.TEXT.both.placeholder.replace(/…$/, ''), A.TEXT.both.placeholder.replace(/…$/, ''), 'Send', 'Send'], 'the field is "Ask anything" and Send is "Send", on both devices');
ok(CH.includes(`id="askDisclose"> ${A.TEXT.console.label.disclose}</label>`), 'the disclosure box says what today\'s says');
ok(/id="uploadPick">choose files<\/button>/.test(CH) && A.TEXT.both.attach === 'Choose files', 'attach: today\'s upload words');
ok(!inToday('Done. Your research will finish soon.') && !inToday('Working, step 2 of 4 · Almost there'), 'an invented sentence is caught');
for (const k of Object.keys(A.TEXT.console.kind).filter((x) => !['other', 'none'].includes(x))) eq(TODAY_C.kindList([k]), agentText(A.TEXT.console.kind[k]), `kind ${k} as kindList`);
eq(TODAY_P.PRIVATE_WORDS, { ...A.TEXT.pocket.kind }, 'Pocket\'s kinds are PRIVATE_WORDS');
for (const mode of Object.keys(A.TEXT.console.mode).filter((m) => !['none', 'act'].includes(m))) eq(TODAY_C.modeLabel(mode), A.TEXT.console.mode[mode], `mode ${mode} as modeLabel`);
// NERVOUS SPEC 10.2: `act` is a mode word the baseline has not; it is the console's own MODE_LABELS word today
ok(read('src/neuroscifi/console/web/console.js').includes(`act: '${A.TEXT.console.mode.act}'`), 'mode act as console.js MODE_LABELS');
{
  const d = A.disclosure(['email', 'phone']);
  eq([d.title, d.text, d.ok], [CONFIRM[1], cExpr(CONFIRM[2], ['kindList', 'kinds'], [TODAY_C.kindList, ['email', 'phone']]), CONFIRM[3]], 'the confirmation\'s words are today\'s');
}
eq(A.TEXT.console.why['web-off'], TODAY_C.WEB_OFF_WHY, 'the console\'s reason Send is off');
for (const state of [{ paired: false }, { research: false }]) ok(pocketButtons('q', state).hint, `today, Pocket gave a reason: ${JSON.stringify(state)}`);
eq(Object.keys(A.TEXT.pocket.why), [], 'Pocket gives none: its ask box is not shown while it cannot send, so no state showed it (fix round 2, W4)');
eq(pocketButtons('q', { online: false }).hint, A.TEXT.pocket.line.offlineHere, 'Pocket offline: the question will wait');

// ---- 6. no word outside TEXT; no template literal builds a sentence --------------------------------------------------
const STATE_SRC = read('src/neuroscifi/presence/web/ask-state.mjs');
const ASK_SRC = read('src/neuroscifi/presence/web/ask.mjs');
const CSS = read('src/neuroscifi/presence/web/ask.css');
const code = (src) => src.replace(/\/\/[^\n]*/g, '').replace(/\/\*[\s\S]*?\*\//g, '');
const literals = (src) => [...code(src).matchAll(/'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)"/g)].map((m) => m[1] ?? m[2]);
{
  const src = code(STATE_SRC);
  const start = src.indexOf('export const TEXT = Object.freeze({');
  const end = src.indexOf('\n});', start);
  ok(start > 0 && end > start, 'TEXT is one block');
  const outside = literals(src.slice(0, start) + src.slice(end));
  const MACHINE = /^[a-z][a-zA-Z0-9_]*(-[a-z0-9_]+)*$|^$|^#(webEnable|places)$|^[ _,]$/;   // keys, field names, the anchors, separators
  eq(outside.filter((s) => !MACHINE.test(s) && s !== './agent.mjs'), [], 'ask-state.mjs has no word outside TEXT (the agent\'s words are imported, package W)');
  const bare = (text) => text.replace(/'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*"/g, "''").replace('/`([^`]+)`/', '');  // strings, and the console's code-span rule
  ok(!/`/.test(bare(src)), 'no template literal builds a sentence');
  const askCode = code(ASK_SRC).replace(/throw new TypeError\('[^']*'\)/g, '');   // a programming error's message
  eq(literals(askCode).filter((s) => !/^[a-z0-9 _:.\/-]*$|^[a-z]+[A-Z][a-zA-Z]*$|^Enter$|^Escape$|^A$|^M[\d .a-zA-Z-]+$/.test(s)), [], 'ask.mjs has no word of its own');
  ok(!/`/.test(bare(code(ASK_SRC))), 'ask.mjs builds no text from a template literal');
}

// ---- 7. malformed input: the honest fallback, never a throw ----------------------------------------------------------
{
  const hostile = new Proxy({}, { get() { throw new Error('trap'); }, has() { throw new Error('trap'); },
    getOwnPropertyDescriptor() { throw new Error('trap'); }, ownKeys() { throw new Error('trap'); } });
  const getter = { get status() { throw new Error('getter'); } };
  const BAD = [null, undefined, 0, 1, NaN, '', 'queued', ['queued'], {}, { status: 7 }, { status: '__proto__' },
    { status: 'constructor' }, { status: 'toString' }, { status: 'hasOwnProperty' }, JSON.parse('{"__proto__": {"status": "completed"}}'),
    Object.create({ status: 'completed' }), { status: 'x'.repeat(1_000_000) }, hostile, getter, Symbol('s'), 1n, () => 'queued',
    { kind: '__proto__' }, { kind: 'constructor' }, { kind: 'task' }, { kind: 'task', task: null }, { kind: 'task', task: { id: 7 } },
    { kind: 'task', task: { id: 'a', status: 'nonsense' } }, { kind: 'clarify' }, { kind: 'clarify', clarify: 42 }, { kind: 'history' },
    { kind: 'error' }, { kind: 'error', status: '500' }, { kind: 'error', status: 1e9 }, { kind: 'error', status: 4.5 },
    { kind: 'too-long' }, { kind: 'too-long', chars: 'many', limit: 2000 }, { kind: 'too-long', chars: 10, limit: 2000 }];
  for (const bad of BAD) {
    let label;
    try { label = String(JSON.stringify(bad)).slice(0, 40); } catch { label = typeof bad; }
    if (typeof bad === 'symbol') label = 'symbol';
    for (const app of ['console', 'pocket']) {
      for (const [name, run] of [['fromTask', () => A.fromTask(bad, { app })], ['fromSubmit', () => A.fromSubmit(bad, { app })],
        ['fromOutbox', () => A.fromOutbox(bad, bad, bad)], ['fromDraft', () => A.fromDraft(bad, bad, bad)]]) {
        let vm;
        assert.doesNotThrow(() => { vm = run(); }, `${name}(${label})`);
        eq(vm.state, 'unknown', `${app} ${name}(${label}): cannot tell`);
        ok(vm.line.startsWith('Cannot tell'), `${app} ${name}(${label}): says so`);
      }
    }
  }
  eq(A.fromTask(consoleTask({ status: 'completed' }), hostile).state, 'completed', 'hostile options are ignored');
  // today's kindList would look these up on the object's prototype; the composer reads only its own table, and names
  // them as today names any kind it does not know
  eq(A.fromSubmit({ kind: 'refused', kinds: ['__proto__', 'constructor', 'toString', 7, null] }).line,
    C_SENT.refused(['some_kind']).replace(TODAY_C.kindList(['some_kind']), 'private data (  proto  ), private data (constructor) and private data (toString)'),
    'kinds that are no kind are named by today\'s rule for unknown kinds, and nothing that is not a string');
  const huge = A.fromTask(consoleTask({ status: 'cancelled', error: `Disk ${'full '.repeat(200_000)}` }));
  ok(huge.state === 'cancelled' && [...huge.line].length < A.FIELD_MAX + 40 && huge.line.includes('…'), 'a huge reason is cut');
  const long = A.fromDraft('x'.repeat(1_000_000), A.LIMITS.console);
  eq([long.state, long.count.over], ['drafted', true], 'a huge draft is too long, not a crash');
  eq(A.fromOutbox([null, 7, { outbox: null }, { outbox: { state: 'waiting', objective: 5 } }], true).state, 'unknown', 'rows that are not outbox rows');
  eq(A.fromOutbox([row('waiting'), null], 'yes').state, 'offline', 'a valid row among broken ones still counts');
  eq(A.fromDraft('a', { chars: 2000 }).state, 'unknown', 'limits without bytes');
  eq(A.fromDraft('a', { chars: 10, bytes: 100, reserve: 100 }).state, 'unknown', 'a reserve that leaves no room');
  ok(({}).status === undefined && ({}).kind === undefined, 'no prototype was touched');
  // strings from a server: control and direction-changing characters become spaces (workspace.mjs clean())
  const evil = 'busy\u202Eyrter\u2066x\u0007';
  const shown = A.fromSubmit({ kind: 'error', status: 500, message: evil }).line;
  ok(!/[\u202a-\u202e\u2066-\u2069\u0000-\u001f]/.test(shown) && shown.startsWith('busy yrter x'), 'bidi and control characters are made spaces');
  ok(!/[\u202a-\u202e]/.test(A.fromTask(consoleTask({ status: 'cancelled', error: 'stop\u202Eped' })).line), 'in a task\'s reason too');
  ok(!/[\u202a-\u202e]/.test(A.fromSubmit({ kind: 'task', task: consoleTask({ objective: 'a\u202Eb', resolved_followup: { anaphor: 'x\u202E', subject: 'y\u2067' } }) }).line), 'and in a queued question');
  const WS = read('src/neuroscifi/console/web/workspace.mjs');
  eq(/const CONTROL = (\/[^\n]*\/g);/.exec(STATE_SRC)[1], /const CONTROL = (\/[^\n]*\/g);/.exec(WS)[1], 'the same rule as 5B\'s clean()');
}

// ---- 8. ask.mjs in a small fake DOM ---------------------------------------------------------------------------------
class Node {
  constructor(tag, doc) {
    this.tagName = tag.toUpperCase(); this.ownerDocument = doc; this.childNodes = []; this.parentNode = null;
    this.attributes = new Map(); this.listeners = new Map(); this.value = ''; this.checked = false;
  }
  get hidden() { return this.attributes.has('hidden'); }
  set hidden(v) { if (v) this.attributes.set('hidden', ''); else this.attributes.delete('hidden'); }
  get disabled() { return this.attributes.has('disabled'); }
  set disabled(v) { if (v) this.attributes.set('disabled', ''); else this.attributes.delete('disabled'); }
  set innerHTML(_) { throw new Error('innerHTML is not used'); }
  get innerHTML() { throw new Error('innerHTML is not used'); }
  set outerHTML(_) { throw new Error('outerHTML is not used'); }
  insertAdjacentHTML() { throw new Error('insertAdjacentHTML is not used'); }
  setAttribute(k, v) {
    assert.notEqual(String(k).toLowerCase(), 'style', 'no style attribute');
    assert.ok(!/^on/i.test(k), `no event attribute: ${k}`);
    this.attributes.set(k, String(v));
  }
  getAttribute(k) { return this.attributes.has(k) ? this.attributes.get(k) : null; }
  removeAttribute(k) { this.attributes.delete(k); }
  #adopt(k) {
    const n = typeof k === 'string' ? { text: k, parentNode: null } : k;
    if (n.parentNode) n.parentNode.childNodes = n.parentNode.childNodes.filter((c) => c !== n);
    n.parentNode = this;
    return n;
  }
  append(...kids) { for (const k of kids) this.childNodes.push(this.#adopt(k)); }
  replaceChildren(...kids) { for (const c of this.childNodes) c.parentNode = null; this.childNodes = []; this.append(...kids); }
  remove() { if (this.parentNode) { this.parentNode.childNodes = this.parentNode.childNodes.filter((c) => c !== this); this.parentNode = null; } }
  contains(n) { for (let x = n; x; x = x.parentNode) if (x === this) return true; return false; }
  addEventListener(type, fn) { if (!this.listeners.has(type)) this.listeners.set(type, []); this.listeners.get(type).push(fn); }
  removeEventListener(type, fn) { const l = (this.listeners.get(type) ?? []).filter((f) => f !== fn); if (l.length) this.listeners.set(type, l); else this.listeners.delete(type); }
  dispatch(type, props = {}) {
    const ev = { type, target: this, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...props };
    for (let n = this; n; n = n.parentNode) for (const fn of [...(n.listeners?.get(type) ?? [])]) fn(ev);
    return ev;
  }
  focus() { this.ownerDocument.activeElement = this; }
  // a real engine moves focus off a control that is disabled or hidden while it has it
  blurIfGone() { const a = this.ownerDocument.activeElement; if (a && (a.disabled || !shown(a))) this.ownerDocument.activeElement = this.ownerDocument.body; }
  set textContent(t) { this.replaceChildren(String(t)); }
  get textContent() { return this.childNodes.map((c) => (c.text !== undefined ? c.text : c.textContent)).join(''); }
}
let now = 1_000_000;
const realNow = Date.now;
Date.now = () => now;
function page() {
  const win = { timers: new Map(), next: 0 };
  win.setTimeout = (fn, ms) => { win.next += 1; win.timers.set(win.next, { fn, at: now + ms }); return win.next; };
  win.clearTimeout = (id) => { win.timers.delete(id); };
  win.advance = (ms) => {
    now += ms;
    for (const [id, t] of [...win.timers].sort((a, b) => a[1].at - b[1].at)) if (t.at <= now) { win.timers.delete(id); t.fn(); }
  };
  const doc = { activeElement: null, defaultView: win };
  doc.createElement = (t) => new Node(t, doc);
  doc.createElementNS = (ns, t) => { assert.equal(ns, 'http://www.w3.org/2000/svg'); return new Node(t, doc); };
  doc.body = new Node('body', doc);
  doc.getElementById = (id) => all(doc.body).find((x) => x.getAttribute('id') === id) ?? null;
  const root = new Node('div', doc);
  doc.body.append(root);
  return { doc, win, root };
}
const all = (n) => [n, ...(n.childNodes ?? []).filter((c) => c.tagName).flatMap(all)];
const byClass = (root, cls) => all(root).filter((n) => (n.getAttribute('class') ?? '').split(' ').includes(cls));
const one = (root, cls) => { const f = byClass(root, cls); assert.equal(f.length, 1, cls); return f[0]; };
function shown(n) { for (let x = n; x && x.tagName; x = x.parentNode) if (x.hidden) return false; return true; }
const tick = () => new Promise((r) => setImmediate(r));
const key = (field, props) => field.dispatch('keydown', { key: 'Enter', shiftKey: false, isComposing: false, keyCode: 13, ...props });
const type = (field, text) => { field.value = text; field.dispatch('input'); };
function mount(options = {}) {
  const p = page();
  const calls = { submit: [], more: [], attach: 0, action: [], confirm: [] };
  let answer = { kind: 'task', task: consoleTask() };
  let confirmAnswer = true;
  const mic = new Node('button', p.doc);                       // the page's microphone (voice-talk.mjs's node)
  const ask = C.mountAsk(p.root, {
    app: 'console',
    onSubmit: (x) => { calls.submit.push(x); return typeof answer === 'function' ? answer(x) : Promise.resolve(answer); },
    confirm: (action, d) => { calls.confirm.push([action, d]); return typeof confirmAnswer === 'function' ? confirmAnswer() : Promise.resolve(confirmAnswer); },
    onMore: (open) => calls.more.push(open), onAttach: () => { calls.attach += 1; },
    onAction: (action) => calls.action.push(action), slots: { voice: mic }, ...options,
  });
  const parts = { form: ask.root, field: ask.field, send: one(p.root, 'ask-send'), voice: byClass(p.root, 'ask-voice')[0] ?? null,
    status: one(p.root, 'ask-status'), say: one(p.root, 'ask-say'), count: one(p.root, 'ask-count'), foot: one(p.root, 'ask-foot'),
    actions: one(p.root, 'ask-actions'), more: byClass(p.root, 'ask-more-btn')[0] ?? null, panel: byClass(p.root, 'ask-more')[0] ?? null,
    box: byClass(p.root, 'ask-disclose')[0] ?? null, row: byClass(p.root, 'ask-disclose-row')[0] ?? null, mic };
  return { ...p, ask, calls, parts, answer: (a) => { answer = a; }, confirmWith: (c) => { confirmAnswer = c; } };
}
const pressSend = (m) => { m.parts.send.focus(); m.ask.sendForm.dispatch('submit'); };
const allText = (root) => all(root).flatMap((n) => [...n.childNodes.filter((c) => c.text !== undefined).map((c) => c.text),
  ...[...n.attributes.values()]]).join('\n');
// what a person sees under the pill: nothing at all, or the shown parts' words
const under = (m) => (shown(m.parts.foot) ? [m.parts.count, m.parts.status].filter((n) => n.textContent).map((n) => n.textContent) : null);
// LIVING S1: a task's line is drawn as the thread's sentence; with no entity's lead task on the form (this fake page
// has no entity), the thread names the stage word and the question it belongs to (the model's line stays the pin)
const said = (vm) => (vm.thread ? vm.thread.named : vm.line);

{
  // at rest: one field, the microphone, nothing else (ASK-A D1, D5): no visible label, no count, no line, no space
  const { root, parts, ask } = mount();
  const fieldLabel = one(root, 'ask-field-wrap');
  ok(fieldLabel.tagName === 'LABEL' && fieldLabel.contains(parts.field), 'the field is inside its label');
  eq([fieldLabel.childNodes[0].textContent, fieldLabel.childNodes[0].getAttribute('class')], ['Ask anything', 'ask-vh'],
    'the field\'s accessible name is the placeholder\'s words (DAY1-M05), not shown');
  eq(parts.field.tagName, 'TEXTAREA', 'a multi-line field');
  eq(parts.field.getAttribute('placeholder'), 'Ask anything…', 'the placeholder is the owner\'s "Ask anything..." (ASK-ANSWERS), with the interface\'s ellipsis');
  eq(parts.field.getAttribute('aria-describedby'), parts.count.getAttribute('id'), 'the field is described by its count only');
  eq(parts.count.getAttribute('aria-live'), 'polite', 'the console\'s count is live, as askCount is today');
  eq(parts.send.getAttribute('aria-describedby'), parts.status.getAttribute('id'), 'Send is described by the one state line');
  eq(one(parts.send, 'ask-vh').textContent, 'Send', 'Send is called Send, for a screen reader too (DAY1-M05)');
  eq([parts.say.getAttribute('role'), parts.say.getAttribute('aria-live'), parts.say.getAttribute('aria-atomic')], ['status', 'polite', 'true'], 'the announcement is a polite live region');
  ok(parts.say.parentNode === parts.form && !parts.foot.contains(parts.say), 'the live region is outside the line, never hidden with it');
  eq([parts.status.getAttribute('role'), parts.status.getAttribute('aria-live')], [null, null], 'the visible line is not a second live region');
  eq(parts.form.getAttribute('class'), 'ask-composer', 'the root class');
  ok(byClass(root, 'ask-attach').length === 0 && byClass(root, 'ask-attach-more').length === 0, 'upload off: no attach anywhere');
  ok(parts.more === null && parts.panel === null, 'no More without content for it (the console gives none)');
  ok(!all(root).some((n) => n.tagName === 'SELECT') && byClass(root, 'ask-mode').length === 0, 'no kind of research anywhere');
  ok(byClass(root, 'ask-why').length === 0 && byClass(root, 'ask-talk').length === 0, 'no "why" line and no Talk of the composer\'s own');
  for (const n of all(root)) for (const k of n.attributes.keys()) ok(k !== 'style' && !/^on/i.test(k), `${n.tagName}: no ${k}`);
  ok(ask.slots.voice === parts.voice && parts.voice.contains(parts.mic) && ask.slots.more === null, 'the voice slot holds the page\'s microphone');
  eq([under({ parts }), parts.count.textContent, parts.status.textContent], [null, '', ''], 'at rest: nothing under the field');
  ok(parts.foot.contains(parts.row) && parts.row.hidden, 'the disclosure row is under the field, hidden');
  const bare = mount({ slots: {} });
  ok(bare.parts.voice === null && bare.ask.slots.voice === null, 'no voice slot without a microphone from the page');
  const p = mount({ app: 'pocket' });
  eq(one(p.root, 'ask-field-wrap').childNodes[0].textContent, 'Ask anything', 'Pocket\'s label is the console\'s');
  eq([p.parts.field.getAttribute('maxlength'), p.parts.count.getAttribute('aria-live'), p.parts.box], ['300', null, null], 'Pocket: maxlength 300, its counter not live, no override');
  eq(one(p.parts.send, 'ask-vh').textContent, 'Send', 'Pocket\'s Send is named as the console\'s');
  eq(under(p), null, 'Pocket at rest: nothing under the field (no count, no "Type a question to enable Submit.")');
}
{
  // R1 (fix round 1): the microphone and Send are always there, at fixed places; while the field is empty (or only
  // spaces) Send is aria-disabled, not disabled: a tap does what Enter does
  const m = mount();
  const both = () => [shown(m.parts.voice), shown(m.parts.send), m.parts.send.getAttribute('aria-disabled'), m.parts.send.disabled];
  eq(both(), [true, true, 'true', false], 'empty: the microphone and a dimmed Send');
  type(m.parts.field, 'Is numpy 2.5.5 recommended?');
  eq(both(), [true, true, null, false], 'text: Send usable');
  type(m.parts.field, '  \n ');
  eq(both(), [true, true, 'true', false], 'only spaces: dimmed again');
  m.ask.sendForm.dispatch('submit');
  eq([m.calls.submit.length, m.parts.status.textContent], [0, A.TEXT.console.line.empty], 'a tap on the dimmed Send: the empty sentence, nothing sent');
  const kids = m.parts.form.childNodes;
  ok(kids.indexOf(m.parts.foot) >= 0 && kids.indexOf(m.parts.foot) < kids.indexOf(m.ask.sendForm) && m.ask.sendForm.childNodes.includes(one(m.root, 'ask-bar')),
    'R2: the state part stands above the pill, in reading and Tab order too');
  ok(one(m.root, 'ask-slot-right').childNodes[0] === m.parts.voice && one(m.root, 'ask-slot-right').childNodes[1] === m.parts.send, 'the microphone, then Send, on the right');
}
{
  // Enter sends; Shift+Enter adds a line; an input method's Enter never sends; onSubmit gets the text and disclose only
  const { parts, calls } = mount();
  type(parts.field, '  Is numpy 2.5.5 recommended? ');
  const shift = key(parts.field, { shiftKey: true });
  eq([calls.submit.length, shift.defaultPrevented], [0, false], 'Shift+Enter: a new line');
  parts.field.dispatch('compositionstart');
  key(parts.field, {});
  parts.field.dispatch('compositionend');
  key(parts.field, { isComposing: true });
  key(parts.field, { keyCode: 229 });
  eq(calls.submit.length, 0, 'an input method\'s Enter sends nothing');
  const sent = key(parts.field, {});
  eq([calls.submit.length, sent.defaultPrevented], [1, true], 'Enter sends once');
  eq(calls.submit[0], { text: 'Is numpy 2.5.5 recommended?', disclose: false }, 'onSubmit({ text, disclose }): no kind of research (§7.3)');
}
{
  // Enter on an empty field: nothing is sent; each app says its sentence (a real state: Enter was pressed): the
  // console's today's, Pocket's "Type a question first." (fix round 1 of ASK-B, C8 and B4)
  const m = mount();
  type(m.parts.field, '   ');
  const ev = key(m.parts.field, {});
  m.ask.sendForm.dispatch('submit');
  await tick();
  eq([m.calls.submit.length, ev.defaultPrevented, under(m), m.parts.say.textContent], [0, true, [C_SENT.empty], C_SENT.empty], 'console, empty: nothing sent, today\'s words');
  ok(m.doc.activeElement === m.parts.field, 'and the focus is in the field');
  type(m.parts.field, 'q');
  eq(under(m), null, 'gone as soon as there is text');
  const p = mount({ app: 'pocket' });
  key(p.parts.field, {});
  p.ask.sendForm.dispatch('submit');
  await tick();
  eq([p.calls.submit.length, under(p), p.parts.say.textContent], [0, ['Type a question first.'], 'Type a question first.'],
    'Pocket, empty: nothing sent, "Type a question first." said (C8)');
  ok(p.doc.activeElement === p.parts.field, 'and the focus is in the field');
  ok(!allText(p.root).includes(pocketButtons('').hint), '"Type a question to enable Submit." is not shown');
  type(p.parts.field, 'q');
  eq(under(p), null, 'gone as soon as there is text');
}
{
  // one submit at a time; the line and Send change at once; the field cleared only when accepted and unchanged
  const m = mount();
  let resolve;
  m.answer(() => new Promise((r) => { resolve = r; }));
  type(m.parts.field, 'Is numpy 2.5.5 recommended?');
  key(m.parts.field, {});
  ok(m.ask.busy && m.parts.send.disabled, 'in flight: Send is disabled');
  eq(m.parts.status.textContent, 'Working…', 'the line says today\'s "Working…" at once');
  eq(under(m), ['Working…'], 'one line under the field');
  key(m.parts.field, {});
  m.ask.sendForm.dispatch('submit');
  m.ask.render(A.fromTask(consoleTask({ id: 'older', status: 'reading' })));   // a poll's line arrives during the flight
  ok(m.parts.send.disabled, 'still in flight: Send stays disabled');
  eq(m.parts.status.textContent, A.TEXT.console.line.working, 'B1: a poll during the flight does not replace "Working…"');
  m.ask.sendForm.dispatch('submit');
  eq(m.calls.submit.length, 1, 'nothing is sent twice');
  resolve({ kind: 'task', task: consoleTask() });
  await tick();
  eq([m.ask.busy, m.ask.value, shown(m.parts.send), m.parts.send.getAttribute('aria-disabled'), shown(m.parts.voice)], [false, '', true, 'true', true],
    'accepted: the field is emptied, Send stays (dimmed), the microphone stays');
  eq(m.parts.status.textContent, C_SENT.queued(consoleTask()), 'the line is the outcome at once, not after the announcement\'s gap');
  type(m.parts.field, 'next');
  ok(!m.parts.send.disabled, 'Send works again');
}
{
  // accepted while the owner kept typing: the new text stays
  const m = mount();
  let resolve;
  m.answer(() => new Promise((r) => { resolve = r; }));
  type(m.parts.field, 'first question');
  key(m.parts.field, {});
  type(m.parts.field, 'first question, and more');
  resolve({ kind: 'task', task: consoleTask() });
  await tick();
  eq(m.ask.value, 'first question, and more', 'only the text that was sent is cleared');
}
{
  // a submit that never settles: no invented timeout, today's in-flight words, busy for the page to see
  const m = mount();
  m.answer(() => new Promise(() => {}));
  type(m.parts.field, 'q');
  key(m.parts.field, {});
  for (let i = 0; i < 10; i += 1) { m.win.advance(600_000); await tick(); }
  eq([m.ask.busy, m.parts.status.textContent, m.calls.submit.length, m.win.timers.size], [true, 'Working…', 1, 0], 'still sending, nothing timed out by the composer');
}
for (const [name, outcome, line, app = 'console'] of [
  ['failure', { kind: 'error', status: 503, message: 'instance busy; retry' }, C_SENT.error(503, 'instance busy; retry')],
  ['web off', { kind: 'web-off' }, TODAY_C.WEB_OFF_TEXT],
  ['server stopped', { kind: 'offline' }, 'Your machine stopped answering. Run nsf start on it again and open the link it prints.'],
  ['clarify', { kind: 'clarify', clarify: CLARIFY }, CLARIFY],
  ['a thrown adapter', () => Promise.reject(new Error('boom')), C_SENT.thrown()],
  ['a malformed outcome', { kind: 'task', task: { status: 'queued' } }, A.TEXT.both.unknownSubmit],
  ['Pocket out of reach, not kept', { kind: 'offline', kept: false, message: '10 questions are already waiting. Remove one first.' },
    P_SENT.notKept({ message: '10 questions are already waiting. Remove one first.' }), 'pocket'],
  ['Pocket hourly limit', { kind: 'error', status: 429, message: 'Machine returned 429' }, TODAY_P.fail(pocketError(429)), 'pocket'],
]) {
  const m = mount({ app });
  m.answer(outcome);
  type(m.parts.field, 'Ask about the Zephyr compiler');
  pressSend(m);
  await tick();
  eq(m.ask.value, 'Ask about the Zephyr compiler', `${name}: the field keeps the question`);
  eq([m.parts.status.textContent, under(m)], [line, [line]], `${name}: today's line, the one line under the field`);
  for (let i = 0; i < 5; i += 1) { m.win.advance(60_000); await tick(); }
  eq(m.calls.submit.length, 1, `${name}: onSubmit was called once, and nothing sent it again`);
  ok(!m.ask.busy && !m.parts.send.disabled, `${name}: Send works again`);
  ok(m.doc.activeElement === m.parts.field, `${name}: the focus is back in the field`);
}
{
  // the console's `code` spans, as rich() draws them, in the line and in the announcement
  const m = mount();
  m.ask.render(A.fromSubmit({ kind: 'offline' }));
  eq(m.parts.status.childNodes.filter((c) => c.tagName === 'CODE').map((c) => c.textContent), ['nsf start'], 'backticks are a code span');
  eq(m.parts.say.textContent, m.parts.status.textContent, 'the announcement reads the same words');
}
{
  // focus: read before Send is disabled or hidden (WCAG 2.4.3); the page may move it elsewhere; nothing is taken from outside
  const m = mount();
  let resolve;
  m.answer(() => new Promise((r) => { resolve = r; }));
  type(m.parts.field, 'q');
  pressSend(m);
  m.parts.send.blurIfGone();                                   // a real engine drops focus from the disabled Send
  resolve({ kind: 'task', task: consoleTask() });
  await tick();
  ok(m.doc.activeElement === m.parts.field, 'accepted with Send pressed: Send is hidden, the field has focus');
  const n = mount();
  n.answer(() => new Promise((r) => { resolve = r; }));
  type(n.parts.field, 'q');
  pressSend(n);
  const elsewhere = new Node('button', n.doc);
  n.doc.body.append(elsewhere);
  elsewhere.focus();                                           // the page opened the task and focused it
  resolve({ kind: 'task', task: consoleTask() });
  await tick();
  ok(n.doc.activeElement === elsewhere, 'the page\'s own focus is kept');
  const o = mount();
  type(o.parts.field, 'q');
  o.doc.activeElement = o.doc.body;
  o.ask.sendForm.dispatch('submit');                             // sent by the page, focus not in the composer
  await tick();
  ok(o.doc.activeElement === o.doc.body, 'focus that was not in the composer is not taken');
}
{
  // H1, H2: the override (D3). A refusal shows the box under the field, unticked, and focuses the field; any input
  // hides and unticks it (clearPrivacy); ticking it asks the confirmation and then sends the same question disclosed.
  const m = mount();
  m.answer({ kind: 'refused', kinds: ['email'] });
  type(m.parts.field, 'Ask jo@example.org about the Zephyr compiler ');
  pressSend(m);
  await tick();
  eq(m.parts.status.textContent, C_SENT.refused(['email']), 'today\'s refusal sentence');
  eq([shown(m.parts.row), m.parts.box.checked, m.parts.foot.contains(m.parts.row), m.parts.field.getAttribute('aria-invalid')],
    [true, false, true, 'true'], 'the box is shown, unticked, under the field; the field is marked');
  eq(one(m.parts.row, 'ask-check').textContent, ' Send these details to search providers anyway', 'the box\'s words are today\'s');
  ok(m.doc.activeElement === m.parts.field, 'focus in the field, as today');
  eq(byClass(m.root, 'ask-action').length, 0, 'no button in the line: the box is the override');
  m.answer({ kind: 'task', task: consoleTask() });
  m.parts.box.checked = true;
  m.parts.box.dispatch('change');
  await tick();
  eq(m.calls.confirm.length, 1, 'ticking it asks the page\'s confirmation');
  eq(m.calls.confirm[0], ['send-anyway', { kinds: ['email'], ...A.disclosure(['email']) }], 'with today\'s words');
  eq(m.calls.submit.slice(1), [{ text: 'Ask jo@example.org about the Zephyr compiler', disclose: true }], 'one disclosed send of the refused text');
  eq([m.ask.value, shown(m.parts.row), m.parts.box.checked], ['', false, false], 'accepted: cleared, the box gone');
}
{
  // after an edit, no override: the row is gone with the line's actions, a forced tick does nothing
  const m = mount();
  m.answer({ kind: 'refused', kinds: ['email'] });
  type(m.parts.field, 'Ask jo@example.org');
  key(m.parts.field, {});
  await tick();
  type(m.parts.field, 'Ask about the Zephyr compiler');
  eq([shown(m.parts.row), m.parts.field.getAttribute('aria-invalid'), m.parts.actions.childNodes.length], [false, null, 0], 'any input removes the override and the mark');
  m.parts.box.checked = true;
  m.parts.box.dispatch('change');
  await tick();
  eq([m.calls.confirm.length, m.calls.submit.length, m.parts.box.checked], [0, 1, false], 'a tick after an edit asks nothing and sends nothing');
  type(m.parts.field, 'Ask jo@example.org');
  ok(!shown(m.parts.row), 'typing the refused text back does not bring it back: a new Send must be refused again');
  // a page that changes the text without an input event (dictation): the box is gone at the next change it shows
  m.answer({ kind: 'refused', kinds: ['email'] });
  key(m.parts.field, {});
  await tick();
  ok(shown(m.parts.row), 'refused again: the box');
  m.parts.field.value = 'Ask jo@example.org and more';
  m.ask.setAvailability({ send: true });
  ok(!shown(m.parts.row), 'the field no longer holds the refused text: no box');
  m.parts.box.checked = true;
  m.parts.box.dispatch('change');
  await tick();
  eq([m.calls.confirm.length, m.calls.submit.length], [0, 2], 'and a tick asks nothing, sends nothing');
}
{
  // a web-off outcome's link goes when the text changes (every action of an outcome goes on input)
  const m = mount();
  m.answer({ kind: 'web-off' });
  type(m.parts.field, 'q');
  key(m.parts.field, {});
  await tick();
  const link = one(m.root, 'ask-action');
  eq([link.tagName, link.getAttribute('href'), link.textContent], ['A', '#webEnable', 'Turn on web access'], 'the link to the switch');
  const ev = link.dispatch('click');
  eq([m.calls.action, ev.defaultPrevented], [['web-on'], true], 'the page turns it on, after loading the switch');
  type(m.parts.field, 'q2');
  eq(byClass(m.root, 'ask-action').length, 0, 'gone after an edit');
}
{
  // the override is impossible while a submit is in flight, and sends exactly once
  const m = mount();
  m.answer({ kind: 'refused', kinds: ['email'] });
  type(m.parts.field, 'Ask jo@example.org');
  key(m.parts.field, {});
  await tick();
  let resolve;
  m.answer(() => new Promise((r) => { resolve = r; }));
  m.ask.sendForm.dispatch('submit');                             // Send again, undisclosed: in flight
  ok(m.ask.busy && m.parts.box.disabled, 'in flight: the box is disabled');
  m.parts.box.checked = true;
  m.parts.box.dispatch('change');
  await tick();
  eq([m.calls.confirm.length, m.calls.submit.length], [0, 2], 'no confirmation and no disclosed send during a send');
  resolve({ kind: 'refused', kinds: ['email'] });
  await tick();
  ok(shown(m.parts.row) && !m.parts.box.disabled, 'refused again: the box is back');
  let confirmed;
  m.confirmWith(() => new Promise((r) => { confirmed = r; }));
  m.answer(() => new Promise((r) => { resolve = r; }));
  m.parts.box.checked = true;
  m.parts.box.dispatch('change');
  m.parts.box.dispatch('change');
  confirmed(true);
  await tick();
  eq(m.calls.submit.filter((s) => s.disclose).length, 1, 'one disclosed send');
  m.parts.box.dispatch('change');
  key(m.parts.field, {});
  m.ask.sendForm.dispatch('submit');
  await tick();
  eq(m.calls.submit.length, 3, 'nothing else while it is in flight');
  resolve({ kind: 'task', task: consoleTask() });
  await tick();
  eq([m.calls.submit.filter((s) => s.disclose).length, m.ask.value], [1, ''], 'exactly one disclosed send, accepted');
}
{
  // declining, an edit during the confirmation, no confirm hook, Pocket
  const m = mount();
  m.answer({ kind: 'refused', kinds: ['email'] });
  type(m.parts.field, 'Ask jo@example.org');
  key(m.parts.field, {});
  await tick();
  m.confirmWith(false);
  m.parts.box.checked = true;
  m.parts.box.dispatch('change');
  await tick();
  eq([m.calls.submit.length, m.parts.box.checked, m.doc.activeElement === m.parts.box], [1, false, true], 'declined: unticked, focus on the box, nothing sent');
  let confirmed;
  m.confirmWith(() => new Promise((r) => { confirmed = r; }));
  m.parts.box.checked = true;
  m.parts.box.dispatch('change');
  type(m.parts.field, 'Ask about it');
  confirmed(true);
  await tick();
  eq(m.calls.submit.length, 1, 'edited during the confirmation: nothing is sent');
  // N3: the refusal sentence names the box, so the console cannot be mounted without the confirmation that guards it
  assert.throws(() => mount({ confirm: undefined }), /the console needs confirm/, 'the console without confirm');
  checks += 1;
  const n = mount({ app: 'pocket', confirm: undefined });
  ok(n.parts.box === null, 'Pocket needs none: it has no override');
  ok(!/canOverride/.test(STATE_SRC + ASK_SRC) && !/canOverride/.test(ARCH), 'no option that would hide the box the sentence names');
  const forced = A.fromSubmit({ kind: 'refused', kinds: ['email'], canOverride: false });
  eq([forced.override, forced.line], [true, C_SENT.refused(['email'])], 'a console refusal always offers the box it names');
  ok(/b\.get\("authorization"\) is None else \[\]/.test(read('src/neuroscifi/console/server.py')), 'the server refuses only a send without authorization, so a refusal is always one the box can answer');
  const p = mount({ app: 'pocket' });
  p.answer({ kind: 'error', status: 400, code: 'private_data' });
  type(p.parts.field, 'Ask jo@example.org');
  key(p.parts.field, {});
  await tick();
  eq([p.parts.box, p.parts.status.textContent, p.parts.field.getAttribute('aria-describedby')],
    [null, TODAY_P.fail(pocketError(400, 'private_data')), `${p.parts.count.getAttribute('id')} ${p.parts.status.getAttribute('id')}`], 'Pocket: no override; the refusal tied to the field');
  type(p.parts.field, 'Ask about it');
  eq(p.parts.field.getAttribute('aria-describedby'), p.parts.count.getAttribute('id'), 'and untied by an edit');
}
{
  // aria-invalid follows the newest model: a later, unrelated render clears it
  const m = mount();
  m.ask.render(A.fromSubmit({ kind: 'refused', kinds: ['email'] }));
  eq(m.parts.field.getAttribute('aria-invalid'), 'true', 'marked');
  m.ask.render(A.fromTask(consoleTask({ status: 'reading' })));
  eq(m.parts.field.getAttribute('aria-invalid'), null, 'cleared by the next model');
}
{
  // the count, only from 80 % of a limit (D5), in today's words when it shows
  eq(A.NEAR, 0.8, '80 %');
  const m = mount();
  for (const text of ['', 'a', 'x'.repeat(1599)]) {
    type(m.parts.field, text);
    eq([m.parts.count.textContent, under(m)], ['', null], `console, ${[...text].length} characters: no count, nothing under the field`);
  }
  for (const text of ['x'.repeat(1600), '𝄞'.repeat(1590)]) {   // 80 % of the characters; of the bytes (1590 < 1600 characters)
    type(m.parts.field, text);
    eq([m.parts.count.textContent, under(m)], [consoleCount(text).text, [consoleCount(text).text]], `console, ${[...text].length} characters: today's count`);
  }
  type(m.parts.field, 'x'.repeat(2001));
  eq([m.parts.count.textContent, m.parts.count.getAttribute('data-over'), m.parts.send.disabled], [consoleCount('x'.repeat(2001)).text, 'true', true],
    'over: today\'s sentence in the count, Send disabled');
  key(m.parts.field, {});
  eq([m.calls.submit.length, m.doc.activeElement === m.parts.field], [0, true], 'nothing sent; focus in the field (askCount)');
  // the first words of the count, when nothing was under the field, are also said once by the announcing line (its
  // own live region was out of the accessibility tree with the rest of the foot)
  {
    const f = mount();
    const log = [];
    const write = f.parts.say.replaceChildren.bind(f.parts.say);
    f.parts.say.replaceChildren = (...kids) => { log.push(kids.map((k) => (typeof k === 'string' ? k : k.textContent)).join('')); write(...kids); };
    type(f.parts.field, 'x'.repeat(1599));
    type(f.parts.field, 'x'.repeat(1600));
    f.win.advance(1500);
    type(f.parts.field, 'x'.repeat(1601));
    f.win.advance(1500);
    eq(log, [consoleCount('x'.repeat(1600)).text], 'the count\'s first words, once; later counts by its own region');
    const q = mount({ app: 'pocket' });
    q.ask.setDraft('x'.repeat(240));
    q.win.advance(1500);
    eq(q.parts.say.textContent, '', 'Pocket\'s count is not live: nothing said');
  }
  // one state line: an earlier outcome's line waits while the draft is over, and is back when it fits again
  m.ask.render(A.fromTask({ id: 't1', objective: 'q', status: 'completed' }));
  eq(under(m), [consoleCount('x'.repeat(2001)).text], 'over: the count is the one line, not the task\'s as well');
  type(m.parts.field, 'x');
  eq(under(m), [said(A.fromTask({ id: 't1', objective: 'q', status: 'completed' }))], 'fits again: the task\'s line');
  const p = mount({ app: 'pocket' });
  for (const text of ['', 'a', 'x'.repeat(239), '𝄞'.repeat(200)]) {
    p.ask.setDraft(text);
    eq(p.parts.count.textContent, '', `Pocket, ${[...text].length} characters: no count`);
  }
  for (const text of ['x'.repeat(240), '𝄞'.repeat(205), '𝄞'.repeat(252), '𝄞'.repeat(260)]) {
    p.ask.setDraft(text);
    eq([p.parts.count.textContent, p.parts.send.disabled], [pocketCountNow(pocketButtons(text).count), pocketButtons(text).disabled], `Pocket, ${[...text].length} characters: today's count, in the console's words (B4)`);
  }
  // fix round 2 of ASK-B, W2: the bytes alone over, the instruction said once: the count names the bytes, the line says
  // to shorten the question
  p.ask.setDraft('𝄞'.repeat(260));
  const over = pocketCountNow(pocketButtons('𝄞'.repeat(260)).count);
  ok(/^Too long by \d+ bytes\.$/.test(over), 'W2: the bytes alone over, 260 four-byte characters');
  eq([p.parts.count.textContent, p.parts.status.textContent], [over, 'Shorten the question to send it.'],
    'W2: "Too long by N bytes." on the count, "Shorten the question to send it." once, on the line');
}
{
  // M1 (fix round 2): a refusal that arrives after the person edited the field shows NO box and does not mark the
  // field: the box would send the old text, with what they removed. The line says nothing was sent and why, and
  // tells them to tick nothing. Before this fix the box showed and ticking it sent 'Ask jo@example.org'.
  const m = mount();
  let resolve;
  m.answer(() => new Promise((r) => { resolve = r; }));
  type(m.parts.field, 'Ask jo@example.org');
  pressSend(m);
  m.parts.field.value = 'Ask someone';   // edited while the question was in flight
  resolve({ kind: 'refused', kinds: ['email'] });
  await tick(); await tick();
  const edited = A.TEXT.console.line.refusedEdited.replace('{kinds}', A.TEXT.console.kind.email);
  eq([m.parts.field.getAttribute('aria-invalid'), shown(m.parts.row), m.parts.status.textContent], [null, false, edited],
    'refused after an edit: no box, the edited field is not marked, the line says why nothing was sent');
  ok(!/tick/i.test(m.parts.status.textContent) && !m.parts.status.textContent.includes('jo@example.org'), 'and asks to tick nothing');
  // fix round 1 of ASK-B, C5: the same rule on Pocket, whose Spark refuses private details (its code private_data).
  // Before this fix the EDITED field was marked invalid and the line asked to remove details it no longer holds
  for (const edit of [true, false]) {
    const p = mount({ app: 'pocket' });
    let done;
    p.answer(() => new Promise((r) => { done = r; }));
    type(p.parts.field, 'Ask jo@example.org');
    pressSend(p);
    if (edit) p.parts.field.value = 'Ask someone';
    done({ kind: 'error', status: 400, code: 'private_data' });
    await tick(); await tick();
    eq([p.parts.field.getAttribute('aria-invalid'), p.parts.status.textContent],
      edit ? [null, A.TEXT.pocket.line.refusedBySparkEdited] : ['true', A.TEXT.pocket.line.refusedBySpark],
      edit ? 'Pocket, refused after an edit: the edited field is not marked, the line says nothing was sent, why, and that it changed'
        : 'Pocket, refused as sent: the field still holds it and is marked');
  }
  ok(/Nothing was sent/.test(A.TEXT.pocket.line.refusedBySparkEdited) && /personal details/.test(A.TEXT.pocket.line.refusedBySparkEdited)
    && /changed it since/.test(A.TEXT.pocket.line.refusedBySparkEdited), 'its words: nothing sent, why, changed since');
  m.answer({ kind: 'task', task: consoleTask() });
  m.parts.box.checked = true;                    // even a forced tick of the hidden box
  m.parts.box.dispatch('change');
  await tick(); await tick(); await tick();
  eq([m.calls.submit.length, m.calls.confirm.length, m.parts.box.checked, m.ask.value], [1, 0, false, 'Ask someone'],
    'the old text can never be sent after an edit: no confirmation, no second request, the edit kept');
  ok(!m.calls.submit.some((x) => x.disclose === true), 'nothing is ever sent with disclose after an edit');
  m.ask.render(A.fromTask(consoleTask({ status: 'reading' })));
  ok(!shown(m.parts.row), 'a poll does not bring the box back');
  // the page's own question (ask.send: "Research this on the web now"): the box stays, and the line names the
  // question that would be sent, quoted (shortened when long), and the confirmation names it whole (fix round 3, N7 c)
  const q = 'What did jo@example.org write about the okapi and its long relations among the giraffes of the Congo basin?';
  const r = mount();
  r.answer({ kind: 'refused', kinds: ['email'] });
  type(r.parts.field, 'my draft');
  await r.ask.send(q, { route: 'research' });
  await tick();
  const said = q.slice(0, 89) + '…';
  eq([shown(r.parts.row), r.parts.field.getAttribute('aria-invalid'), r.ask.value], [true, null, 'my draft'],
    'the page\'s own question refused: the box shows, the draft is neither marked nor touched');
  eq(r.parts.status.textContent, A.TEXT.console.line.refusedOther.replace('{question}', said).replace('{kinds}', A.TEXT.console.kind.email),
    'its line names the question, quoted and shortened');
  r.answer({ kind: 'task', task: consoleTask() });
  r.parts.box.checked = true;
  r.parts.box.dispatch('change');
  await tick(); await tick(); await tick();
  eq(r.calls.confirm.at(-1)[1].text, A.TEXT.console.line.confirmTextOther.replace('{question}', q).replace('{kinds}', A.TEXT.console.kind.email),
    'the confirmation names it too, whole');
  eq([r.calls.submit.at(-1), r.ask.value], [{ route: 'research', text: q, disclose: true }, 'my draft'],
    'ticked and confirmed: that question is sent anyway, on its route; the draft stays');
  type(r.parts.field, 'x');
  ok(!shown(r.parts.row), 'any input closes it');
  eq(A.disclosure(['email']).text, A.TEXT.console.line.confirmText.replace('{kinds}', A.TEXT.console.kind.email),
    'the ordinary confirmation keeps its pinned words');
  eq(A.fromSubmit({ kind: 'refused', kinds: ['email'] }).line, A.TEXT.console.line.refused.replace('{kinds}', A.TEXT.console.kind.email),
    'and so does the ordinary refusal');
  // ask.send(text, extra): the page's own question; extra goes to onSubmit; the draft stays
  const g = mount();
  type(g.parts.field, 'my draft');
  await g.ask.send('predictive coding', { route: 'research' });
  eq([g.calls.submit.at(-1), g.ask.value], [{ route: 'research', text: 'predictive coding', disclose: false }, 'my draft'], 'ask.send: extra given on, the draft kept');
}
{
  // fix round 3 (.omc/handoffs/presence/FIXROUND3_ASK_A.md), N7 a, c-f
  const email = A.TEXT.console.kind.email;
  const lone = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
  // (c) "Send anyway" never sends what the person cannot see: a 200-character question with the address near its end;
  // the line is cut to 90 characters, the confirmation shows the whole question, the address included
  const long = 'Please find out everything that was published about the okapi and its relatives in the forests of the Congo basin, '
    + 'over the last ten years, and what the author who writes at the address jo@example.org wrote.';
  eq([...long].length >= 200 && long.indexOf('jo@example.org') > 180, true, 'the long question: 200 characters, the address near its end');
  const c = mount();
  c.answer({ kind: 'refused', kinds: ['email'] });
  await c.ask.send(long, { route: 'research' });
  await tick();
  ok(!c.parts.status.textContent.includes('jo@example.org'), 'the line names the question cut to 90 characters');
  c.answer({ kind: 'task', task: consoleTask() });
  c.parts.box.checked = true;
  c.parts.box.dispatch('change');
  await tick(); await tick(); await tick();
  const confirmed = c.calls.confirm.at(-1)[1].text;
  ok(confirmed.includes(`“${long}”`) && confirmed.includes('jo@example.org'), 'the confirmation shows the whole question, the address included');
  eq(c.calls.submit.at(-1).text, long, 'and what is sent is exactly what the confirmation showed');
  eq(A.disclosure(['email'], `ask\u202e${long}\u0007`).text, A.TEXT.console.line.confirmTextOther.replace('{question}', `ask ${long}`).replace('{kinds}', email),
    'control and direction-changing characters become spaces in the confirmation too');
  // (d) backticks in the quoted question are the person's characters: plain text in the line and in the announcement
  const tick3 = 'What does `jo@example.org` say about `okapi`?';
  const d = mount();
  d.answer({ kind: 'refused', kinds: ['email'] });
  await d.ask.send(tick3, { route: 'research' });
  await tick();
  d.win.advance(5000);
  eq([all(d.parts.status).filter((n) => n.tagName === 'CODE').length, all(d.parts.say).filter((n) => n.tagName === 'CODE').length], [0, 0],
    'no code span in the line or the announcement');
  ok(d.parts.status.textContent.includes(`“${tick3}”`) && d.parts.say.textContent.includes(`“${tick3}”`), 'the backticks are shown as typed');
  eq(A.fromSubmit({ kind: 'refused', kinds: ['email'], question: tick3 }).quote, tick3, 'the view model names the quoted part');
  const e = mount();
  e.ask.render(A.fromSubmit({ kind: 'offline' }));
  eq(all(e.parts.status).filter((n) => n.tagName === 'CODE').length, 1, 'the console\'s own backticks stay code spans');
  // (e) an emoji at UTF-16 positions 89-90 is never cut in half (cut by code point, as clean() cuts)
  const emoji = 'a'.repeat(88) + '😀' + ' and more words after it, jo@example.org';
  eq([emoji.charCodeAt(88) >= 0xd800 && emoji.charCodeAt(88) <= 0xdbff, emoji.charCodeAt(89) >= 0xdc00], [true, true], 'the emoji is at UTF-16 positions 89-90');
  const cut = A.fromSubmit({ kind: 'refused', kinds: ['email'], question: emoji }).line;
  ok(!lone.test(cut) && cut.includes('a'.repeat(88) + '😀…'), 'the line keeps the emoji whole, then the ellipsis');
  ok(!lone.test(A.fromTask(consoleTask({ objective: emoji, status: 'queued' })).line), 'and so does any other shortened line');
  // (f) a refresh of the same kind keeps where the person scrolled the state; a new kind starts from its first line
  const f = mount();
  const inner = one(f.root, 'ask-foot-in');
  f.ask.render(A.fromTask(consoleTask({ status: 'reading' })));
  inner.scrollTop = 40;
  f.ask.render(A.fromTask(consoleTask({ status: 'reading' })));
  eq(inner.scrollTop, 40, 'the 2-second refresh of the same state leaves it scrolled where it was');
  f.ask.render(A.fromTask(consoleTask({ status: 'completed' })));
  eq(inner.scrollTop, 0, 'a new kind of state is read from its first line');
  // (a) the page's own question refused: the focus stays where it was (on "Research this on the web now"), as the
  // row console.recover.ask-private-named records
  const a = mount();
  a.answer({ kind: 'refused', kinds: ['email'] });
  const button = new Node('button', a.doc);
  a.doc.body.append(button);
  button.focus();
  await a.ask.send('What did jo@example.org publish?', { route: 'research' });
  await tick();
  ok(a.doc.activeElement === button && shown(a.parts.row), 'the focus stays on the page\'s button; the box shows');
}
{
  // setAvailability: the page disables Send with today's reason, on the one state line while there is text
  const m = mount();
  m.ask.setAvailability({ send: false, reason: 'web-off' });
  eq([m.parts.send.disabled, m.parts.send.getAttribute('aria-disabled'), under(m)], [false, 'true', null], 'console: no text: Send dimmed (a tap says the empty sentence), no reason shown');
  type(m.parts.field, 'q');
  eq([m.parts.send.disabled, m.parts.status.textContent, under(m)], [true, TODAY_C.WEB_OFF_WHY, [TODAY_C.WEB_OFF_WHY]], 'console: web access off, on the line');
  key(m.parts.field, {});
  eq(m.calls.submit.length, 0, 'and nothing is sent');
  m.ask.setAvailability({ send: true });
  eq([m.parts.send.disabled, under(m)], [false, null], 'back on');
  m.ask.render(A.fromTask(consoleTask({ status: 'reading' })));
  m.ask.setAvailability({ send: false, reason: 'web-off' });
  eq(byClass(m.root, 'ask-status').length + byClass(m.root, 'ask-why').length, 1, 'one state line');
  eq(m.parts.status.textContent, TODAY_C.WEB_OFF_WHY, 'the reason Send cannot be pressed comes first');
  m.ask.setAvailability({ send: true });
  eq(m.parts.status.textContent, said(A.fromTask(consoleTask({ status: 'reading' }))), 'then the request\'s state');
  const p = mount({ app: 'pocket' });
  for (const [text, avail, want] of [['', { send: true }, { hint: '', disabled: true }], ['q', { send: true }, pocketButtons('q')],
    ['', { send: false, reason: 'unpaired' }, { hint: '', disabled: true }],
    // W4 (fix round 2): no reason on Pocket, whose box is hidden while it cannot send
    ['q', { send: false, reason: 'unpaired' }, { hint: '', disabled: true }], ['q', { send: true, online: false }, pocketButtons('q', { online: false })],
    ['x'.repeat(300) + '𝄞', { send: true }, pocketButtons('x'.repeat(300) + '𝄞')]]) {
    p.ask.setDraft(text);
    p.ask.setAvailability(avail);
    // not usable: disabled, or (an empty field, R1) dimmed and aria-disabled
    const unusable = p.parts.send.disabled || p.parts.send.getAttribute('aria-disabled') === 'true';
    eq([p.parts.status.textContent, unusable], [nowP(want.hint), want.disabled], `Pocket line for ${JSON.stringify(text.slice(0, 5))} ${JSON.stringify(avail)}`);
  }
}
{
  // attach only on an explicit true, its own icon at the left; More only with content, a disclosure
  const m = mount({ slots: { attach: true } });
  const slot = one(m.root, 'ask-attach');
  ok(one(m.root, 'ask-slot-left').contains(slot) && byClass(m.root, 'ask-attach-more').length === 0, 'at the left of the field, nowhere else');
  slot.dispatch('click');
  eq(m.calls.attach, 1, 'it opens the page\'s upload');
  eq(byClass(mount({ slots: { attach: 'yes' } }).root, 'ask-attach').length, 0, 'only an explicit true');
  eq(byClass(mount().root, 'ask-slot-left').length, 0, 'nothing at the left without attach or More');
  const dictate = new Node('button', m.doc);
  const p = mount({ app: 'pocket', slots: { more: dictate } });
  ok(p.parts.more && p.parts.panel.contains(dictate) && p.ask.slots.more === dictate, 'Pocket\'s Dictate inside More');
  eq([p.parts.more.getAttribute('aria-expanded'), p.parts.more.getAttribute('aria-controls'), p.parts.panel.hidden], ['false', p.parts.panel.getAttribute('id'), true], 'More is a closed disclosure');
  p.parts.more.dispatch('click');
  eq([p.parts.more.getAttribute('aria-expanded'), p.parts.panel.hidden, p.calls.more], ['true', false, [true]], 'More opens');
  p.parts.more.dispatch('click');
  eq([p.parts.panel.hidden, p.calls.more], [true, [true, false]], 'and closes');
  eq(byClass(mount({ slots: { more: 'Dictate' } }).root, 'ask-more-btn').length, 0, 'only a node is content');
}
{
  // ids: the console's ids land on their parts; the same id twice and a missing onSubmit are programming errors
  const ids = { form: 'askForm', field: 'askObjective', send: 'askBtn', count: 'askCount', status: 'askStatus', disclose: 'askDisclose', discloseRow: 'askDiscloseRow' };
  const m = mount({ ids });
  eq([m.parts.form, m.parts.field, m.parts.send, m.parts.count, m.parts.status, m.parts.box, m.parts.row].map((n) => n.getAttribute('id')),
    Object.values(ids), 'the given ids');
  eq([m.parts.field.getAttribute('aria-describedby'), m.parts.send.getAttribute('aria-describedby')], ['askCount', 'askStatus'], 'the field described by askCount, Send by askStatus');
  const { root } = page();
  const confirm = () => Promise.resolve(true);
  assert.throws(() => C.mountAsk(root, { onSubmit: () => null, confirm, ids: { field: 'askObjective', send: 'askObjective' } }), /the same id is given to two parts/, 'duplicate ids');
  assert.throws(() => C.mountAsk(root, { confirm }), /onSubmit must be a function/, 'no onSubmit');
  eq(root.childNodes.length, 0, 'nothing was built');
  // N6: an id already in the document (a second composer, or an old form not yet removed) throws too
  const second = new Node('div', m.doc);
  m.doc.body.append(second);
  assert.throws(() => C.mountAsk(second, { onSubmit: () => null, confirm, ids: { field: 'askObjective' } }), /already in the page/, 'an id already in the page');
  eq(second.childNodes.length, 0, 'nothing was built beside the first');
  m.ask.dispose();
  const again = C.mountAsk(second, { onSubmit: () => null, confirm, ids });
  eq(again.field.getAttribute('id'), 'askObjective', 'once the first is gone, the ids are free');
  checks += 3;
}
{
  // hostile text is shown as text; models that are not one
  const m = mount();
  const evil = '<img src=x onerror=alert(1)><script>alert(2)</script>';
  m.ask.render(A.fromSubmit({ kind: 'error', status: 500, message: evil }));
  ok(m.parts.status.textContent.includes(evil) && !all(m.root).some((n) => ['IMG', 'SCRIPT'].includes(n.tagName)), 'the words appear as written');
  m.ask.render({ line: 7, state: {}, controls: null });
  eq([m.parts.status.textContent, m.parts.form.getAttribute('data-state')], [A.TEXT.both.unknown, 'unknown'], 'N5: a model that is not one: the neutral "cannot tell"');
  m.ask.render(null);
  eq(m.parts.status.textContent, A.TEXT.both.unknown, 'N5: and for nothing at all; never "whether the question was sent"');
  m.ask.render({ line: 'x', state: 'queued', controls: { send: null, talk: {}, more: {}, attach: {} } });
  m.ask.render({ ...A.fromTask(consoleTask()), primary: { action: 'format-disk', label: 'Format' } });
  eq(byClass(m.root, 'ask-action').map((b) => b.getAttribute('data-action')), ['cancel'], 'an action outside ACTIONS is not drawn');
}
{
  // only the announcement waits: at most once per 1.5 s (RESPONSIVE_SPEC §7.5), the latest wins
  const gap = /Live announcements at most one per ([\d.]+) s/.exec(SPEC);
  ok(gap, 'RESPONSIVE_SPEC §7.5 gives the rate');
  eq(C.ANNOUNCE_GAP_MS, Number(gap[1]) * 1000, 'the gap is the specification\'s');
  const m = mount();
  const lines = [consoleTask(), consoleTask({ status: 'discovering' }), consoleTask({ status: 'reading' }), consoleTask({ status: 'completed' })].map((t) => A.fromTask(t));
  m.ask.render(lines[0]);
  // LIVING S1: the line drawn is the thread's sentence; what is said is the model's say (a stage with its step)
  eq([m.parts.status.textContent, m.parts.say.textContent], [said(lines[0]), lines[0].say], 'the first is shown and said at once');
  now += 100;
  m.ask.render(lines[1]);
  eq([m.parts.status.textContent, m.parts.say.textContent], [said(lines[1]), lines[0].say], 'the second is shown at once; its announcement waits');
  now += 100;
  m.ask.render(lines[2]);
  eq(m.win.timers.size, 1, 'one timer, never one per render');
  m.win.advance(1299);
  eq(m.parts.say.textContent, lines[0].say, 'not before 1.5 s');
  m.win.advance(1);
  eq(m.parts.say.textContent, lines[2].say, 'then the latest, the one in between skipped');
  m.ask.render(lines[2]);
  eq(m.win.timers.size, 0, 'the same words again: nothing to wait for');
  m.win.advance(1500);
  m.ask.render(lines[2]);
  eq(m.parts.say.textContent, lines[2].say, 'still the same');
  m.win.advance(1500);
  m.ask.render(lines[3]);
  eq(m.parts.say.textContent, lines[3].say, 'after the gap: at once');
}
{
  // N2: each attempt is announced, even in the same words as the last one; a repeated render alone is said once
  const sayLog = (m) => {
    const log = [];
    const write = m.parts.say.replaceChildren.bind(m.parts.say);
    m.parts.say.replaceChildren = (...kids) => { log.push(kids.map((k) => (typeof k === 'string' ? k : k.textContent)).join('')); write(...kids); };
    return log;
  };
  const m = mount();
  const log = sayLog(m);
  const busy = C_SENT.error(503, 'instance busy; retry');
  m.answer({ kind: 'error', status: 503, message: 'instance busy; retry' });
  type(m.parts.field, 'Ask about the Zephyr compiler');
  key(m.parts.field, {});
  await tick();
  m.win.advance(1500);
  eq(log, ['Working…', busy], 'the first attempt: "Working…", then the refusal');
  key(m.parts.field, {});                                      // Enter again at once: "Working…" waits for the gap
  await tick();                                                // the same 503 comes back inside it
  m.win.advance(1500);
  eq([m.calls.submit.length, log.filter((x) => x === busy).length], [2, 2], 'the second attempt is announced too');
  const n = mount();
  const nlog = sayLog(n);
  const vm = A.fromTask(consoleTask({ status: 'reading' }));
  n.ask.render(vm);
  n.win.advance(5000);
  n.ask.render(vm);
  n.win.advance(5000);
  n.ask.render(A.fromTask(consoleTask({ status: 'reading' })));
  n.win.advance(5000);
  eq(nlog, [vm.say], 'the same model rendered again with nothing between: said once');
  type(n.parts.field, 'q');
  n.ask.render(vm);
  eq(nlog, [vm.say, vm.say], 'after an edit the same words are said again');
}
{
  // N4: a task poll or the outbox does not replace an open refusal; input, a new Send, clear() and setDraft() close it
  const m = mount();
  const refuse = async () => {
    m.answer({ kind: 'refused', kinds: ['email'] });
    type(m.parts.field, 'Ask jo@example.org');
    key(m.parts.field, {});
    await tick();
  };
  const open = () => [m.parts.status.textContent, m.parts.field.getAttribute('aria-invalid'), shown(m.parts.row)];
  const REFUSAL = [C_SENT.refused(['email']), 'true', true];
  const poll = A.fromTask(consoleTask({ status: 'reading' }));
  await refuse();
  m.ask.render(poll);
  m.ask.render(A.fromOutbox([row('waiting')], false));
  eq(open(), REFUSAL, 'a poll keeps the refusal\'s line, aria-invalid and the box');
  m.parts.field.value = 'Ask jo@example.org, and more';         // changed without an input event (dictation)
  m.ask.render(poll);
  eq(m.parts.status.textContent, said(poll), 'the field no longer holds the refused text: the poll shows');
  await refuse();
  type(m.parts.field, 'Ask about it');
  m.ask.render(poll);
  eq(open(), [said(poll), null, false], 'closed by input: the poll shows');
  for (const close of [() => m.ask.clear(), () => m.ask.setDraft('Ask jo@example.org')]) {
    await refuse();
    close();
    m.ask.render(poll);
    eq(open(), [said(poll), null, false], 'closed by clear() and setDraft()');
  }
  await refuse();
  let resolve;
  m.answer(() => new Promise((r) => { resolve = r; }));
  m.ask.sendForm.dispatch('submit');
  m.ask.render(poll);
  eq(open(), [A.TEXT.console.line.working, null, false], 'closed by a new Send; while it is in flight the poll does not replace "Working…" (B1)');
  resolve({ kind: 'task', task: consoleTask() });
  await tick();
}
{
  // dispose removes every listener, the pending announcement and the composer; a late answer touches nothing
  const m = mount({ slots: { attach: true } });
  const count = () => all(m.parts.form).reduce((s, n) => s + [...n.listeners.values()].reduce((a, l) => a + l.length, 0), 0);
  m.ask.render(A.fromTask(consoleTask()));
  now += 10;
  m.ask.render(A.fromTask(consoleTask({ status: 'reading' })));
  ok(count() > 0 && m.win.timers.size === 1, 'listeners and a pending announcement before');
  const parts = all(m.parts.form);
  m.ask.dispose();
  eq(parts.reduce((s, n) => s + n.listeners.size, 0), 0, 'no listener left on any part');
  eq([m.win.timers.size, m.root.childNodes.length], [0, 0], 'no timer, no composer');
  m.ask.dispose();
  const n = mount();
  let resolve;
  n.answer(() => new Promise((r) => { resolve = r; }));
  type(n.parts.field, 'q');
  key(n.parts.field, {});
  n.ask.dispose();
  resolve({ kind: 'task', task: consoleTask() });
  await tick();
  eq(n.ask.value, 'q', 'the field is not touched after dispose');
}
{
  // its real height for the page (--ask-h, WCAG 2.4.11), written while mounted and removed at dispose
  const p = page();
  const props = new Map();
  let observed = null, callback = null, disconnected = false;
  p.doc.documentElement = { style: { setProperty: (k, v) => props.set(k, v), removeProperty: (k) => props.delete(k) } };
  // the first observer is the one that writes --ask-h (the keeper of C3, made after it, watches the box too)
  p.win.ResizeObserver = class { constructor(fn) { this.fn = fn; } observe(n) { if (!observed) { observed = n; callback = this.fn; } } disconnect() { disconnected = true; } };
  const ask = C.mountAsk(p.root, { app: 'pocket', onSubmit: () => null });
  ask.root.getBoundingClientRect = () => ({ height: 52 });
  ok(observed === ask.root, 'the ask box watches its own size');
  callback();
  eq(props.get('--ask-h'), '52px', 'and writes it on the page\'s root');
  ask.dispose();
  ok(disconnected && !props.has('--ask-h'), 'gone with the ask box');
}

{
  // M5 (fix round 2): fit() reads layout only when the room can change. Twenty keystrokes on one line read none (before
  // this fix every sync() ran fit(): four computed styles and two rectangles per keystroke); the state appearing reads
  // it, and the ResizeObserver's call waits for the next frame (no "ResizeObserver loop")
  const p = page();
  let reads = 0, frames = [];
  p.doc.documentElement = { clientHeight: 844, style: { setProperty() {}, removeProperty() {} } };
  p.win.getComputedStyle = () => { reads += 1; return { paddingBottom: '67px', minHeight: '52px', marginBottom: '-20px' }; };
  p.win.requestAnimationFrame = (fn) => { frames.push(fn); return frames.length; };
  let observe = null;
  p.win.ResizeObserver = class { constructor(fn) { observe ??= fn; } observe() {} disconnect() {} };   // the --ask-h one
  const style = () => { const m = new Map(); return { setProperty: (k, v) => m.set(k, v), removeProperty: (k) => m.delete(k), get: (k) => m.get(k) }; };
  const ask = C.mountAsk(p.root, { app: 'console', onSubmit: () => null, confirm: async () => false, top: () => ({ field: 400, state: 64 }) });
  const footNode = one(p.root, 'ask-foot');
  for (const n of [ask.field, footNode, one(p.root, 'ask-bar'), ask.root]) {
    n.getBoundingClientRect = () => { reads += 1; return { top: 724, height: n === footNode ? 120 : 52 }; };
  }
  ask.field.style = style();
  footNode.style = style();
  ask.fit();
  ok(reads > 0 && footNode.style.get('max-block-size') === `${724 + 20 - 64}px`, 'fit() reads the room, and the state may rise to 8 px under the header');
  reads = 0;
  for (let i = 1; i <= 20; i += 1) { ask.field.value = 'q'.repeat(i); ask.field.dispatch('input'); }
  eq(reads, 0, 'twenty keystrokes on one line: no layout read');
  ask.render(A.fromSubmit({ kind: 'empty' }));
  ok(reads > 0, 'the state appearing: the room is read again');
  reads = 0;
  observe();
  eq([reads > 0, frames.length], [true, 1], 'the box\'s size changed: its height at once (one read), the room in the next frame');
  reads = 0;
  observe();
  eq(frames.length, 1, 'one frame asked for, however many observations');
  frames.shift()();
  ok(reads > 0, 'and fitted in that frame');
  ask.dispose();
}

// ---- 9. no privacy sentence anywhere in the composer (owner decision O27) --------------------------------------------
{
  const quoted = /\("(Up to 2000 characters\.[^"]+)", `index\.html:\d+`(?: at [0-9a-f]+)?\)/.exec(flat(ARCH));
  const pocketSentence = /\("([^"(]*researches the public web[^"]+)", `research-ui\.mjs:\d+`\)/.exec(flat(ARCH));   // the agent's or the Spark's words
  ok(quoted && pocketSentence, 'architecture §7.1 quotes the two sentences');
  const shingles = (s) => { const w = s.toLowerCase().match(/[a-z0-9]+/g) ?? []; return w.slice(0, -3).map((_, i) => w.slice(i, i + 4).join(' ')); };
  const banned = new Set([...shingles(quoted[1]), ...shingles(pocketSentence[1])]);
  const leak = (text) => shingles(text).filter((s) => banned.has(s));
  const m = mount({ slots: { attach: true } });
  m.answer({ kind: 'refused', kinds: ['email'] });
  type(m.parts.field, 'Ask jo@example.org');
  key(m.parts.field, {});
  await tick();
  // the confirmation before a disclosure is today's dialog (console.disclose.ask-anyway, which §7.1 keeps with the
  // composer); it is the page's dialog, shown only after the owner ticks the box, and shares four words with askHelp
  const DIALOG = A.TEXT.console.line.confirmText;
  for (const [where, text] of [['ask-state.mjs', STATE_SRC.replace(`confirmText: '${DIALOG}'`, '')], ['ask.mjs', ASK_SRC], ['ask.css', CSS], ['the built tree', allText(m.root)],
    ['the fixed sentences', LEAVES.filter(([p]) => p !== 'console.line.confirmText').map(([, v]) => v).join('\n')]]) eq(leak(text), [], `${where}: no part of the privacy sentence`);
  ok(STATE_SRC.includes(`confirmText: '${DIALOG}'`), 'the dialog\'s words are where the check expects them');
  ok(leak(quoted[1]).length > 5, 'the search would find the sentence');
  eq(all(m.root).filter((n) => n.getAttribute('aria-describedby')).map((n) => [n.getAttribute('class'), n.getAttribute('aria-describedby')]),
    [['ask-field', m.parts.count.getAttribute('id')], ['ask-btn ask-send', m.parts.status.getAttribute('id')]], 'the field names its count, Send the state line; nothing names a privacy sentence');
  ok(!/researchhelp|askHelp/.test(STATE_SRC + ASK_SRC + CSS), 'neither help line is named');
}

// ---- 10. ask.css against the specification ---------------------------------------------------------------------------
{
  const css = CSS.replace(/\/\*[\s\S]*?\*\//g, '');
  const rules = [];
  (function parse(text, context) {
    let i = 0;
    while (i < text.length) {
      const open = text.indexOf('{', i);
      if (open < 0) break;
      const headText = text.slice(i, open).trim();
      let depth = 1, j = open + 1;
      while (depth && j < text.length) { if (text[j] === '{') depth += 1; else if (text[j] === '}') depth -= 1; j += 1; }
      const body = text.slice(open + 1, j - 1);
      if (headText.startsWith('@')) parse(body, [...context, headText]);
      else rules.push({ context, selectors: headText.split(/,(?![^(]*\))/).map((s) => s.trim()), body });
      i = j;
    }
  })(css, []);
  ok(rules.length > 20, 'ask.css parsed');
  const decls = (r) => Object.fromEntries(r.body.split(';').map((d) => d.trim()).filter(Boolean).map((d) => [d.slice(0, d.indexOf(':')).trim(), d.slice(d.indexOf(':') + 1).trim()]));
  for (const r of rules) for (const s of r.selectors) ok(/\.ask-[a-z]/.test(s) && !/\.ask(?![-\w])/.test(s), `scoped: ${s}`);
  const PHYSICAL = /^(width|height|min-width|max-width|min-height|max-height|top|left|right|bottom|(margin|padding|border)-(top|left|right|bottom)(-\w+)?)$/;
  for (const r of rules) for (const p of Object.keys(decls(r))) ok(!PHYSICAL.test(p), `logical properties only: ${p}`);
  ok(!/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(|hwb\(|lab\(|lch\(|oklch\(|color-mix\(/i.test(css), 'no colour literal');
  ok(!/(?<![\w-])(green|lime|olive|teal|aqua|cyan|blue|navy|purple|fuchsia|magenta|red|maroon|orange|yellow|pink|brown|white|black|gray|grey)(?![\w-])/i.test(css), 'no named colour');
  for (const src of [STATE_SRC, ASK_SRC]) ok(!/#[0-9a-f]{6}\b|#[0-9a-f]{3}\b|rgba?\(/i.test(code(src)), 'no colour literal in the modules');
  const rule = (sel, context = []) => {
    const r = rules.find((x) => x.selectors.includes(sel) && JSON.stringify(x.context) === JSON.stringify(context));
    ok(r, `a rule for ${sel} in ${context.join(' ') || 'no at-rule'}`);
    return decls(r);
  };
  eq(rule('.ask-composer [hidden]').display, 'none !important', 'the composer hides its own parts, whatever a page\'s rules say');
  // fix round 2 of ASK-B, W3: the count on its own line (never a narrow column beside the sentence), muted beside one
  eq(rule('.ask-composer .ask-count').flex, '1 1 100%', 'W3: the count takes a line of its own');
  eq(rule('.ask-composer .ask-foot-in:has(> .ask-status:not(:empty)) > .ask-count').color, 'var(--ink-muted)', 'W3: muted while a sentence shows with it');
  for (const sel of ['.ask-composer .ask-status:empty', '.ask-composer .ask-actions:empty']) eq(rule(sel).display, 'none', `${sel}: nothing to say, no space`);
  // the empty count takes no room but stays in the accessibility tree (a live region must be there before its words)
  eq([rule('.ask-composer .ask-count:empty').display, rule('.ask-composer .ask-count:empty').position,
    rule('.ask-composer .ask-count:empty')['clip-path']], [undefined, 'absolute', 'inset(50%)'], '.ask-count:empty: no room, still in the tree');
  const tokens = {};
  for (const name of ['--composer-h', '--composer-radius', '--composer-max', '--composer-gap-b']) {
    const m = new RegExp(`^\\| \`${name}\` \\| ([^|]+) \\| ([^|]+) \\| ([^|]+) \\|`, 'm').exec(SPEC);
    ok(m, `RESPONSIVE_SPEC §6.4 lists ${name}`);
    tokens[name] = m.slice(1, 4).map((v) => v.trim().replace(/`/g, '')).reduce((out, v) => [...out, v === 'same' ? out.at(-1) : v], []);
  }
  const SHELL = read('src/neuroscifi/presence/web/shell.css').replace(/\/\*[\s\S]*?\*\//g, '');
  const blockOf = (h) => { const at = SHELL.indexOf(h); ok(at >= 0, h); return SHELL.slice(at, SHELL.indexOf('\n}', at)); };
  const val = (text, name) => (new RegExp(`${name}:\\s*([^;]+);`).exec(text) ?? [])[1];
  const phone = blockOf(':root.shell-root {'), tablet = blockOf('@media (min-width: 600px) {'), desktop = blockOf('@media (min-width: 1200px) {');
  for (const [name, [p, t, d]] of Object.entries(tokens)) {
    eq(val(phone, name), p, `${name} on a phone`);
    eq(val(tablet, name) ?? val(phone, name), t, `${name} on a tablet`);
    eq(val(desktop, name) ?? val(tablet, name) ?? val(phone, name), d, `${name} on a desktop`);
  }
  for (const [cls, i] of [['phone', 0], ['tablet', 1], ['desktop', 2]]) {
    const m = new RegExp(`^\\| ${cls} \\| [^|]+ \\| ([^|]+) \\| (\\d+)[^|]* \\| (\\d+) \\|`, 'm').exec(SPEC);
    ok(m, `§3.5 has the ${cls} row`);
    eq(`${m[2]}px`, tokens['--composer-h'][i], `§3.5 and §6.4 agree on the ${cls} height`);
    eq(`${m[3]}px`, tokens['--composer-radius'][i], `§3.5 and §6.4 agree on the ${cls} radius`);
    if (i) ok(m[1].includes(tokens['--composer-max'][i]), `§3.5's ${cls} width stops at ${tokens['--composer-max'][i]}`);
  }
  // the dock (fix round 1, R4): the form is a band of the page's background at the bottom, the pill above its gap
  const root = rule('.ask-composer');
  eq([root.container, root.position, root['inset-block-end'], root['inset-inline'], root['padding-block'], root.background],
    ['composer / inline-size', 'fixed', '0', '0', '0 var(--composer-gap-b)', 'var(--bg)'], 'Presence: a dock fixed at the bottom, the screen\'s width, the page\'s background');
  ok(/\(`container: composer \/ inline-size`\)/.test(SPEC), '§1.4 names that container');
  ok(/var\(--gutter\) \+ var\(--safe-l\)/.test(root['padding-inline']) && /var\(--safe-r\)/.test(root['padding-inline']), 'phone: the pill 100% - 2G, plus the side insets');
  const parts = rule(':is(.ask-composer, .ask-pill-form) > :is(.ask-more, .ask-foot, .ask-bar)');
  eq([parts['max-inline-size'], parts['margin-inline'], parts['inline-size']], ['var(--composer-max)', 'auto', '100%'], 'tablet and desktop: the pill and its state up to the token, centred');
  ok(!rules.some((r) => r.selectors.includes('.ask-composer') && /position:\s*(relative|static)/.test(r.body)), 'Presence: fixed on every class (§3.5), never in the flow');
  const work = rule(':root.shell-root[data-mode="workspace"] .ask-composer');
  eq([work.position, work['inset-inline'], work['padding-inline'], work['border-block-start']],
    [undefined, 'var(--ask-dock-start, 0px) var(--ask-dock-end, 0px)', 'var(--ask-dock-pad-start, 0px) var(--ask-dock-pad-end, 0px)', '1px solid var(--line)'],
    'Workspace, every class (a phone held sideways too): fixed (fix round 2, M4: the pill at the same place wherever the page is scrolled), the dock past the work column and the pill the column\'s width as the page gives them (fix round 3, N5), a 1 px edge on top');
  // fix round 3: N1 the empty field is one line, its placeholder cut with an ellipsis; N7 g the state over the
  // entity's host by its own value
  const oneLine = rule('.ask-composer .ask-field:placeholder-shown');
  eq([oneLine['max-block-size'], oneLine['white-space'], oneLine['text-overflow'], oneLine.overflow, oneLine['min-inline-size']],
    ['calc(1lh + 2 * var(--sp-2))', 'nowrap', 'ellipsis', 'hidden', '0'], 'N1: empty, the field is one line and never wraps its placeholder');
  eq(rule(':root.shell-root[data-mode="workspace"] .ask-composer:has(> .ask-foot:not([hidden]))')['z-index'], 'var(--z-header)',
    'N7 g: with a state, over the entity\'s host (--z-header - 1) by a higher value, not by document order');
  // LIVING S1: the box itself is never sticky; only its actions are, inside the state's own scrolling part (at its lower
  // edge, by the pill: Stop on screen above the keyboard), which no page end can push
  ok(!rules.some((r) => r.selectors.some((x) => x.includes('.ask-composer') && x !== '.ask-composer .ask-actions') && /position:\s*sticky/.test(r.body)),
    'M4: never sticky, which the page\'s end pushed up');
  const stick = rule('.ask-composer .ask-actions');
  eq([stick.position, stick['inset-block-end'], stick.background], ['sticky', 'calc(-1 * var(--sp-2))', 'var(--surface)'],
    'the thread\'s actions stay at the lower edge of the state\'s scrolling part, on its surface');
  const gapB = /^\| composer \| bottom gap `([^`]+)`/m.exec(SPEC);
  ok(gapB && gapB[1] === tokens['--composer-gap-b'][0], '§3.4\'s bottom gap is the token');
  const bar = rule('.ask-composer .ask-bar');
  eq([bar['min-block-size'], bar['border-radius']], ['var(--composer-h)', 'var(--composer-radius)'], 'the pill: the height and radius tokens');
  const slots = /Each is a (\d+) px slot \(drawn discs \d+\)/.exec(flat(SPEC));
  eq(`${slots[1]}px`, /--control-h:\s*(\d+px)/.exec(read('src/neuroscifi/presence/web/ui.css'))[1], 'slots are the 44 px control height');
  const btn = rule('.ask-composer .ask-btn');
  eq([btn['inline-size'], btn['block-size'], btn['min-block-size']], ['var(--control-h)', 'var(--control-h)', 'var(--control-h)'], '44 px targets');
  const disc = /voice and send (\d+) \(drawn discs (\d+)\)/.exec(flat(SPEC));
  eq(Number(disc[1]) - 2 * parseInt(btn.padding, 10), Number(disc[2]), 'the send disc is drawn at 36 inside 44');
  const field = /\(padding\) = \*\*(\d+) px\*\*; with a third slot[^*]*\*\*(\d+) px\*\*/.exec(flat(SPEC));
  eq([Number(field[1]), Number(field[2])], [288 - 2 * 44 - 16, 288 - 3 * 44 - 16], '§3.5: 184 px with two slots, 140 with three');
  eq(rule('.ask-composer .ask-field-wrap')['min-inline-size'], `${field[2]}px`, 'the field\'s floor');
  const pad = /2 × (\d+) \(padding\)/.exec(SPEC);
  eq(parseInt(bar['padding-inline'], 10) + parseInt(bar.border, 10), Number(pad[1]), 'the pill\'s padding plus border is 8 px');
  eq(bar['padding-block'], 'calc((var(--composer-h) - var(--control-h) - 2px) / 2)', 'the slots fit the pill\'s height');
  ok(!rules.some((r) => r.context.some((c) => c.startsWith('@container'))) && !/ask-attach-more/.test(css), 'attach never moves behind More');
  const grow = /grows to (\d+) lines, at most (\d+svh)/.exec(SPEC);
  const fieldRule = rule('.ask-composer .ask-field');
  ok(fieldRule['max-block-size'].includes(`${grow[1]}lh`) && fieldRule['max-block-size'].includes(grow[2]), 'grows to 6 lines, at most 40svh');
  eq([fieldRule['font-size'], fieldRule['overflow-y']], ['var(--fs-md)', 'auto'], 'never under 16 px, then scrolls');
  const kb = rule(':root.shell-root[data-device="phone"][data-keyboard="open"] .ask-composer');
  const above = /the composer sits (\d+) px above the keyboard/.exec(flat(SPEC));
  ok(kb['inset-block'].includes('var(--vvh') && kb['inset-block'].includes('var(--vv-top') && kb['padding-block-end'] === `${above[1]}px` && kb.position === 'fixed',
    'keyboard open: the dock ends at the keyboard, the pill 8 px above it');
  // R2: the state stands on the pill, the pill's width, one opaque surface, its lower edge behind the pill's corners
  const foot = rule('.ask-composer .ask-foot');
  eq([foot['margin-block-end'], foot['border-block-end'], foot.background, foot.overflow, foot.padding], ['calc(-1 * var(--composer-radius))', '0', 'var(--surface)', 'hidden', '0 0 var(--composer-radius)'],
    'R2: the state above the pill, joined to it, opaque; its lower edge behind the pill\'s corners holds no content (M2)');
  const scroller = rule('.ask-composer .ask-foot-in');
  eq([scroller['overflow-y'], scroller['min-block-size'], scroller.flex], ['auto', '0', '0 1 auto'], 'M2: what scrolls inside ends at the pill\'s real top edge');
  const empty = rule('.ask-composer .ask-send[aria-disabled="true"]');
  eq([empty['background-color'], empty.color, empty.opacity], ['transparent', 'var(--ink-muted)', '1'], 'S1: an empty field\'s Send is the arrow alone, in the muted ink');
  ok(fieldRule['max-block-size'].includes('var(--ask-room'), 'R3: the field is further capped by the room the page leaves');
  ok(rule('.ask-composer .ask-bar:focus-within').outline.includes('var(--focus)'), 'the ring goes round the whole pill');
  eq(rule(':root[data-motion="reduce"] .ask-composer .ask-btn').transition, 'none', 'reduced motion (data-motion: the device or the person\'s choice, ADR-154)');
  ok(rule('.ask-composer .ask-bar', ['@media (forced-colors: active)']).border.includes('CanvasText'), 'forced colours: the pill has a real border');
  ok(rule('.ask-composer .ask-send', ['@media (forced-colors: active)']).border.includes('ButtonText'), 'and the send and voice buttons too');
  ok(rules.some((r) => r.context.includes('@media (prefers-contrast: more)')), 'more contrast');
  ok(!/transition:[^;]*(color|background|inline-size|block-size|width|height|inset)/.test(css), 'no colour or size is animated');
}

// ---- 8b. LIVING S1, the thread: the foot as one quiet line about the focus task ---------------------------------------
{
  const m = mount();
  const part = (cls) => one(m.root, cls);
  const vm = A.fromTask(consoleTask({ status: 'reading', stages_done: ['discovering'], usage: { queries: 2, pages: 11 } }));
  m.ask.render(vm);
  eq(m.parts.form.getAttribute('data-focus'), 'a1b2c3', 'the form names the focus task');
  eq([m.parts.status.textContent, part('ask-step').textContent, part('ask-marks').getAttribute('aria-label'),
    byClass(m.root, 'ask-mark').length, part('ask-marks-more').textContent], [vm.thread.named, '2 of 4', '11 pages so far', A.MARKS_MAX, '+3'],
  'the line: the word and the question, the step, a mark per page up to MARKS_MAX, then +n');
  // the entity leads with this task (data-lead): the stage word is the entity's; the line says only what it adds
  m.parts.form.setAttribute('data-lead', 'a1b2c3');
  m.ask.render(vm);
  eq(under(m), [], 'nothing to add: no sentence (the step, the marks and the actions stay)');
  ok(shown(m.parts.foot) && shown(part('ask-progress')), 'the foot and its step stay');
  m.parts.form.setAttribute('data-lead', 'other');
  m.ask.render(vm);
  eq(m.parts.status.textContent, vm.thread.named, 'another lead task: the line names the stage and the question');
  // Details: a real disclosure, closed at first, opened and closed by its button and by Escape, the focus kept
  const toggle = part('ask-toggle'), details = part('ask-details');
  eq([toggle.getAttribute('aria-expanded'), toggle.getAttribute('aria-controls'), details.getAttribute('id'), shown(details)],
    ['false', details.getAttribute('id'), details.getAttribute('id'), false], 'Details: closed, controlling its region');
  toggle.focus();
  toggle.dispatch('click');
  eq([toggle.getAttribute('aria-expanded'), shown(details), m.doc.activeElement], ['true', true, toggle], 'opened by its button, the focus stays on it');
  ok(allText(details).includes('Reading (in progress)') && allText(details).includes(A.TEXT.thread.honest) && allText(details).includes('2 searches, 11 pages so far'),
    'the stages, "nothing is estimated" and the counts');
  const esc = toggle.dispatch('keydown', { key: 'Escape' });
  eq([toggle.getAttribute('aria-expanded'), shown(details), m.doc.activeElement, esc.defaultPrevented], ['false', false, toggle, true], 'Escape closes them, the focus on Details');
  toggle.dispatch('click');
  m.ask.render(vm);
  eq(toggle.getAttribute('aria-expanded'), 'true', 'a poll\'s redraw leaves them open');
  // closed by a click on Details while the focus is inside them: the focus goes back to Details, not to the page
  const inside = details.childNodes.find((c) => c.tagName);
  inside.focus();
  toggle.dispatch('click');
  eq([toggle.getAttribute('aria-expanded'), m.doc.activeElement], ['false', toggle], 'closed by a click with the focus inside: the focus on Details');
  toggle.dispatch('click');
  // order (fix round 2, minor 1): the sentence, the step, Details, the details it opens, the actions; Cancel last, next
  // to the field (one Shift+Tab); Details named for what it opens, its visible word first
  const kids = one(m.root, 'ask-foot-in').childNodes.filter((c) => c.tagName).map((c) => c.getAttribute('class'));
  eq(['ask-status', 'ask-progress', 'ask-toggle', 'ask-details', 'ask-actions'].map((k) => kids.indexOf(k)).every((v, i, a) => v >= 0 && (i === 0 || v > a[i - 1])), true,
    'the sentence, the step, Details, the details, then the actions');
  // the conversation bubble (transcript plan, package A): the one fold button is a small icon, no visible word, named
  // in plain words for what a press does, the name following its state
  eq([toggle.getAttribute('aria-label'), toggle.textContent, toggle.childNodes.map((c) => [c.tagName, c.getAttribute('aria-hidden')])],
    ['Hide details', '', [['SVG', 'true']]], 'the fold button: an icon, named "Hide details" while open');
  toggle.dispatch('click');
  eq(toggle.getAttribute('aria-label'), 'Show details', 'and "Show details" while folded');
  toggle.dispatch('click');
  eq(byClass(one(m.root, 'ask-actions'), 'ask-action').map((b) => b.getAttribute('data-action')), ['open', 'cancel'], 'Cancel the last action');
  // G1/G4: Details holds the whole sentence and the actions but the last, shown on a short screen only (ask.css)
  eq(byClass(one(m.root, 'ask-details-actions'), 'ask-action').map((b) => b.getAttribute('data-action')), ['open'],
    'the actions a short row has no room for, in Details; Cancel only on the row');
  eq(one(m.root, 'ask-details-said').textContent, one(m.root, 'ask-status').textContent, 'the whole sentence, in Details');
  // the focus on Cancel survives a redraw; when the action goes, Details has it, not the field (minor 9)
  const cancel = () => byClass(m.root, 'ask-action').find((b) => b.getAttribute('data-action') === 'cancel');
  cancel().focus();
  m.ask.render(A.fromTask(consoleTask({ status: 'reading', stages_done: ['discovering'], usage: { queries: 3, pages: 12 } })));
  eq(m.doc.activeElement, cancel(), 'Cancel keeps the focus across a redraw');
  cancel().focus();
  m.ask.render(A.fromTask(consoleTask({ status: 'reading', cancel_requested: 1 })));
  eq(m.doc.activeElement, toggle, 'Cancel gone (cancelling): Details has the focus (no keyboard raised)');
  // typing keeps the task's actions (Cancel next to the field while the person types)
  type(m.parts.field, 'a new question');
  ok(byClass(m.root, 'ask-action').some((b) => b.getAttribute('data-action') === 'open'), 'the task\'s actions stay while typing');
  // the page's own part of the details (Pocket: who drives this research), the same node through redraws
  const own = m.doc.createElement('section');
  m.ask.setDetails(own);
  m.ask.render(vm);
  eq(details.childNodes.at(-1), own, 'the page\'s part, last in the details');
  // B1: the page's part may hold a form of its own (Pocket's hand-off): the ask box's form (the pill's) holds no form,
  // in no state, and a submit from the details does not run Send (the draft stays, nothing is sent)
  const handoff = m.doc.createElement('form');
  own.append(handoff);
  m.ask.render(vm);
  ok(!all(m.ask.sendForm).slice(1).some((n) => n.tagName === 'FORM') && !all(m.ask.sendForm).includes(details),
    'B1: Details are outside the ask box\'s form, and that form holds no form');
  const sentBefore = m.calls.submit.length;
  handoff.dispatch('submit');
  eq([m.calls.submit.length, m.parts.field.value], [sentBefore, 'a new question'], 'B1: a submit inside Details sends nothing; the draft stays');
  for (const state of [A.fromDraft('', A.LIMITS.console), A.fromSubmit({ kind: 'empty' }), A.fromTask(consoleTask({ status: 'completed' }))]) {
    m.ask.render(state);
    ok(!all(m.ask.sendForm).slice(1).some((n) => n.tagName === 'FORM'), `B1: no form in the ask box's form (${state.from} ${state.state})`);
  }
  m.ask.render(vm);
  // an ended task: its outcome and Open (no Dismiss: fix round, M4); no thread: no step, no Details, the details closed
  // and emptied
  m.ask.render(A.fromTask(consoleTask({ status: 'completed' })));
  eq(byClass(one(m.root, 'ask-actions'), 'ask-action').map((b) => b.getAttribute('data-action')), ['open'], 'ended: Open, no Dismiss');
  m.ask.render(A.fromDraft('', A.LIMITS.console));
  eq([m.parts.form.getAttribute('data-focus'), shown(toggle), shown(part('ask-progress')), toggle.getAttribute('aria-expanded'), details.childNodes.length],
    [null, false, false, 'false', 0], 'no thread: no focus named, no step, no Details');
  // what is said: the stage with its step, once
  const n = mount();
  n.ask.render(vm);
  eq(n.parts.say.textContent, 'Reading · step 2 of 4', 'the status region says the stage and its step');
  // M3 (fix round): where the entity leads with this task (data-lead) its own live region says the stage with its step;
  // the thread's says nothing then, but what the entity does not say: cancelling, an ending; tell() follows the rule
  const q = mount();
  q.parts.form.setAttribute('data-lead', 'a1b2c3');
  q.ask.render(vm);
  eq(q.parts.say.textContent, '', 'M3: the entity leads with it: the stage is not said twice');
  q.ask.tell(vm);
  eq(q.parts.say.textContent, '', 'M3: nor by tell()');
  now += C.ANNOUNCE_GAP_MS;
  q.ask.render(A.fromTask(consoleTask({ status: 'reading', cancel_requested: 1 })));
  ok(q.parts.say.textContent.length > 0, 'M3: what the entity does not say (cancelling) is said');
  now += C.ANNOUNCE_GAP_MS;
  q.parts.form.setAttribute('data-lead', 'another');
  q.ask.render(A.fromTask(consoleTask({ status: 'evaluating', stages_done: ['discovering', 'reading'] })));
  eq(q.parts.say.textContent, 'Evaluating · step 3 of 4', 'M3: the entity leads with another task: the thread says the stage');
}

// ---- 8c. LIVING S1 fix round, G2: the box does not jump as the answer arrives ------------------------------------------
{
  // the foot keeps the height it had while its task ran once that task ends, until the line is about something else
  const g = mount();
  let h = 126;
  g.parts.foot.getBoundingClientRect = () => ({ top: 0, bottom: h, left: 0, right: 390, width: 390, height: h });
  g.parts.foot.style = { minHeight: '' };
  g.ask.render(A.fromTask(consoleTask({ status: 'queued' })));
  eq(g.parts.foot.style.minHeight, '', 'G2: a task not yet ended: its own height');
  g.ask.render(A.fromTask(consoleTask({ status: 'completed', stages_done: ['discovering', 'reading', 'evaluating', 'synthesizing'] })));
  eq(g.parts.foot.style.minHeight, '126px', 'G2: it ends: the foot keeps the height it had while it ran');
  h = 105;
  g.ask.render(A.fromTask(consoleTask({ status: 'completed', stages_done: ['discovering', 'reading', 'evaluating', 'synthesizing'] })));
  eq(g.parts.foot.style.minHeight, '126px', 'G2: and keeps it through the next poll');
  g.ask.render(A.fromTask(consoleTask({ id: 'other', status: 'queued' })));
  eq(g.parts.foot.style.minHeight, '', 'G2: another task: its own height again');
  g.ask.render(A.fromTask(consoleTask({ id: 'other', status: 'completed', stages_done: [] })));
  g.ask.render(A.fromDraft('a new question'));
  eq(g.parts.foot.style.minHeight, '', 'G2: the line about something else: its own height again');
}

// ---- 8d. fix round 2: an offered hand-off in every mode (R2), the focus when the thread goes (minor 10), the counts
// a task reports (minor 5) ---------------------------------------------------------------------------------------------
{
  const o = mount({ app: 'pocket' });
  const offered = A.fromTask(pocketTask({ status: 'reading', spent: { searches: 1, pages: 2 } }), { app: 'pocket', handoff: { owner: 'tablet' } });
  o.ask.render(offered);
  eq(o.parts.form.getAttribute('data-offer'), '', 'R2: an offer marks the box (ask.css keeps its sentence whole and Accept on the row in every mode)');
  ok(!byClass(one(o.root, 'ask-details-actions'), 'ask-action').some((b) => b.getAttribute('data-action') === 'accept'),
    'R2: Accept is never one of the actions a tight row moves into Details');
  ok(o.parts.say.textContent.includes('“tablet” offers this research to this device.'), 'R2 / minor 8: the offer is announced when it appears');
  const said = o.parts.say.textContent;
  now += C.ANNOUNCE_GAP_MS;
  o.ask.render(offered);
  eq(o.parts.say.textContent, said, 'and once: a poll\'s redraw does not say it again');
  o.ask.render(A.fromTask(pocketTask({ status: 'reading' }), { app: 'pocket' }));
  eq(o.parts.form.getAttribute('data-offer'), null, 'the offer gone: the mark too');
  // minor 10: the thread goes while the focus is inside its details: the field has the focus, not the page
  const t = one(o.root, 'ask-toggle');
  t.dispatch('click');
  const inside = el => el;
  const part = one(o.root, 'ask-details').childNodes.find((c) => c.tagName);
  inside(part).focus();
  o.ask.render(A.fromDraft(''));
  o.ask.render(A.fromSubmit({ kind: 'offline', kept: true }, { app: 'pocket' }));
  eq(o.doc.activeElement, o.parts.field, 'minor 10: the details closed under the focus: the field has it');
  // minor 5: only the counts and limits the task reports
  const counts = (vm) => (vm.thread.sections.find((x) => x.title === A.TEXT.thread.counts)?.items ?? []).map((i) => i.text);
  eq(counts(A.fromTask(pocketTask({ status: 'reading', spent: { pages: 4 } }), { app: 'pocket' })), ['4 pages so far'], 'minor 5: pages only: no "0 searches"');
  eq(counts(A.fromTask(consoleTask({ status: 'reading', usage: { queries: 2 } }))), ['2 searches so far'], 'minor 5: searches only');
  const budget = A.fromTask(consoleTask({ status: 'reading', usage: { queries: 2 }, budget: { max_queries: 8, max_pages: 20 } }));
  eq(budget.thread.sections.find((x) => x.title === A.TEXT.thread.budget).items.map((i) => i.text), ['2 of 8 searches'], 'minor 5: no "0 of 20 pages" for a use not reported');
}

// ---- 9. package ASK-B: what Pocket's wiring needs of the ask box ------------------------------------------------------
{
  // (a) the outcome's workerMissing reaches fromSubmit: Pocket says the Spark has no research worker running
  const m = mount({ app: 'pocket' });
  m.answer({ kind: 'task', task: { id: 'a1b2c3' }, workerMissing: true });
  type(m.parts.field, 'Is numpy 2.5.5 recommended?');
  pressSend(m);
  await tick(); await tick();
  eq(m.parts.status.textContent, A.TEXT.pocket.line.queuedNoWorker, 'an outcome with workerMissing: today\'s "no research worker" sentence');
  m.answer({ kind: 'task', task: { id: 'a1b2c4' } });
  type(m.parts.field, 'Is numpy 2.5.6 recommended?');
  pressSend(m);
  await tick(); await tick();
  eq(m.parts.status.textContent, A.TEXT.pocket.line.queued, 'and without it the plain "Queued on your Spark"');
}
{
  // (b) check(text): the page's own check before anything is sent; its outcome is said without "Sending…", once
  const seen = [];
  const m = mount({ app: 'pocket', check: (text) => { seen.push(text); return /@/.test(text) ? { kind: 'refused', kinds: ['email'] } : null; } });
  m.win.advance(5000);
  type(m.parts.field, ' Mail jo@example.org ');
  pressSend(m);
  await tick(); await tick();
  eq(seen, ['Mail jo@example.org'], 'check gets the trimmed question');
  eq(m.calls.submit.length, 0, 'nothing is sent');
  const refusedHere = A.TEXT.pocket.line.refusedHere.replace('{kinds}', 'an e-mail address');
  eq([m.parts.status.textContent, m.parts.say.textContent], [refusedHere, refusedHere], 'the refusal at once, on the line and announced');
  eq(m.parts.field.getAttribute('aria-invalid'), 'true', 'the field is marked');
  eq(m.ask.busy, false, 'not busy');
  ok(m.doc.activeElement === m.parts.field, 'the focus is in the field');
  m.win.advance(5000);
  type(m.parts.field, 'Is numpy 2.5.5 recommended?');
  pressSend(m);
  await tick(); await tick();
  eq(m.calls.submit.length, 1, 'a question it lets through is sent');
  const t = mount({ app: 'pocket', check: () => { throw new Error('boom'); } });
  type(t.parts.field, 'q');
  pressSend(t);
  await tick(); await tick();
  eq(t.calls.submit.length, 1, 'a check that throws stops nothing');
}
{
  // (c) the announcement keeps the quote of the words it was given: a later model on the line (the draft, after
  // input) does not turn the question's backticks into code spans when the announcement is finally said
  const tick3 = 'What does `jo@example.org` say about `okapi`?';
  const m = mount();
  m.ask.render(A.fromSubmit({ kind: 'offline' }));                         // said now: the next waits its turn
  m.ask.render(A.fromSubmit({ kind: 'refused', kinds: ['email'], question: tick3 }));
  m.ask.render(A.fromDraft('something else', A.LIMITS.console, { app: 'console' }));   // a draft: not announced
  m.win.advance(5000);
  ok(m.parts.say.textContent.includes(`“${tick3}”`), 'the refusal is announced');
  eq(all(m.parts.say).filter((n) => n.tagName === 'CODE').length, 0, 'with the question\'s backticks as typed, no code span');
}
// (d) the phone's on-screen keyboard (RESPONSIVE_SPEC §3.6): the visual viewport's height and top, data-keyboard while
// the field has the focus and the keyboard takes more than 150 px, the field's room to the keyboard's top, and the
// state's floor of three lines
// touch: a device with a touch screen (navigator.maxTouchPoints); scale: the visual viewport's pinch-zoom (C14)
function viewMount({ height = 500, top = null, touch = true, scale = 1 } = {}) {
  const p = page();
  p.win.navigator = { ...(p.win.navigator ?? {}), maxTouchPoints: touch ? 5 : 0 };
  const props = new Map(), attrs = new Map();
  const style = () => { const s = new Map(); return { s, setProperty: (k, v) => s.set(k, String(v)), removeProperty: (k) => s.delete(k), getPropertyValue: (k) => s.get(k) ?? '' }; };
  p.doc.documentElement = { style: { setProperty: (k, v) => props.set(k, String(v)), removeProperty: (k) => props.delete(k) },
    setAttribute: (k, v) => attrs.set(k, String(v)), removeAttribute: (k) => attrs.delete(k), getAttribute: (k) => attrs.get(k) ?? null,
    clientHeight: 844 };
  const vvListeners = new Map();
  p.win.visualViewport = { height, offsetTop: 0, width: 390, scale,
    addEventListener: (t, f) => vvListeners.set(t, [...(vvListeners.get(t) ?? []), f]),
    removeEventListener: (t, f) => vvListeners.set(t, (vvListeners.get(t) ?? []).filter((x) => x !== f)) };
  p.win.innerHeight = 844;
  const cs = { marginBottom: '-12px', lineHeight: '20px', fontSize: '14px', paddingBottom: '8px', minHeight: '52px' };
  p.win.getComputedStyle = (n) => (n.getAttribute('class') === 'ask-field' ? { ...cs, minHeight: '44px' } : cs);
  const ask = C.mountAsk(p.root, { app: 'pocket', onSubmit: () => Promise.resolve(null), top: () => top });
  const field = ask.field, foot = one(p.root, 'ask-foot'), bar = one(p.root, 'ask-bar');
  field.style = style(); foot.style = style();
  bar.getBoundingClientRect = () => ({ top: 440, bottom: 492, height: 52 });
  const fire = (t) => { for (const f of vvListeners.get(t) ?? []) f({ type: t }); };
  return { ...p, ask, field, foot, props, attrs, vv: p.win.visualViewport, fire };
}
{
  const v = viewMount({ top: { field: 64, state: 430 } });
  eq([v.props.get('--vvh'), v.props.get('--vv-top')], ['500px', '0px'], 'the visual viewport\'s height and top, at mount');
  eq(v.attrs.get('data-keyboard'), undefined, 'no keyboard while the field has no focus');
  v.field.focus();
  v.field.dispatch('focus');
  eq(v.attrs.get('data-keyboard'), 'open', 'the field focused and 344 px taken: the keyboard is open');
  eq(v.field.style.s.get('--ask-room'), `${500 - 8 - 64 - (52 - 44)}px`, 'the field grows to the keyboard\'s top, not the window\'s');
  eq(v.foot.style.s.get('max-block-size'), `${3 * 20 + 16 + 12}px`, 'the state keeps three lines though 2 px are left above the pill');
  v.vv.height = 700; v.vv.offsetTop = 30;
  v.fire('resize');
  eq([v.props.get('--vvh'), v.props.get('--vv-top'), v.attrs.get('data-keyboard')], ['700px', '30px', undefined],
    '144 px taken is not a keyboard: the box stands at the bottom again');
  // DAY1-A01: the floor of three lines holds over the figure on every short screen; without a keyboard it stops at the
  // header's limit (top().state, M3: the menu is never covered), here 2 px + the pill's corners above the pill
  eq(v.foot.style.s.get('max-block-size'), '22px', 'with no keyboard the header\'s limit holds (M3)');
  eq(v.field.style.s.get('--ask-room'), `${730 - 8 - 64 - 8}px`, 'the field\'s room ends at the bottom of what is seen');
  v.vv.height = 500; v.vv.offsetTop = 0;
  v.fire('scroll');
  eq(v.attrs.get('data-keyboard'), 'open', 'open again');
  v.ask.dispose();
  eq([v.props.has('--vvh'), v.props.has('--vv-top'), v.attrs.has('data-keyboard')], [false, false, false], 'dispose leaves none of it');
  const w = viewMount();
  w.field.focus();
  w.field.dispatch('focus');
  w.field.dispatch('blur');
  w.doc.activeElement = w.doc.body;
  w.fire('resize');
  eq(w.attrs.get('data-keyboard'), undefined, 'the focus gone: no keyboard');
  // fix round 1 of ASK-B, C14: a keyboard is an on-screen keyboard only. A desktop zoomed in (no touch screen) and a
  // pinch-zoom on a phone (scale 2) shorten the visual viewport too: neither is a keyboard
  for (const [opts, said] of [[{ touch: false, scale: 2 }, 'a zoomed desktop'], [{ touch: false }, 'a desktop with no touch screen'],
    [{ touch: true, scale: 2 }, 'a pinch-zoom on a phone']]) {
    const z = viewMount({ height: 422, ...opts });
    z.field.focus();
    z.field.dispatch('focus');
    z.fire('resize');
    eq(z.attrs.get('data-keyboard'), undefined, `${said}: no keyboard`);
    z.ask.dispose();
  }
}

{
  // W3: in the state above the pill, the sentence and its actions first, the count under them
  const m = mount({ app: 'pocket' });
  // LIVING S1 (fix round 2, minor 1): the sentence, the step and marks, Details, the details it opens (never between
  // Cancel and the field), the actions (Cancel last, one Shift+Tab from the field), the count
  eq(one(m.root, 'ask-foot-in').childNodes.filter((c) => c.tagName).map((c) => c.getAttribute('class')),
    // V1 K3 (spec 5.3): the active project, plain text beside the line, before the sentence
    // the conversation bubble's turn (the person's words, the reply, the serious cautions) after the project, before the line
    ['ask-context', 'ask-turn', 'ask-status', 'ask-progress', 'ask-toggle', 'ask-details', 'ask-actions', 'ask-count'],
    'W3: the count comes after the sentence and its actions, in reading order too');
}
// The Cancel the person pressed, its outcome and the line about what was kept, in one order whichever poll comes first
// (a poll may skip "Cancel requested"): the cancelled model is held for the kept line, at most CANCEL_HOLD_MS; the
// kept line ends the hold and is the one thing said; a later cancelled model of that task changes nothing; without
// the kept line "Cancelled" is drawn and said once the time is up.
{
  // every announcement written to the status region from now on (write() replaces its children)
  const said = (m) => { const out = []; const at = m.parts.say; const orig = at.replaceChildren.bind(at);
    at.replaceChildren = (...kids) => { orig(...kids); out.push(at.textContent); };
    return out; };
  const running = A.fromTask(consoleTask({ status: 'reading', stages_done: ['discovering'] }), { app: 'console' });
  const cancelled = A.fromTask(consoleTask({ status: 'cancelled' }), { app: 'console' });
  const kept = A.fromContinuity({ kind: 'resume', task_id: 'a1b2c3', card: { ...CUT.card, goal: { ...CUT.card.goal, task_id: 'a1b2c3', status: 'cancelled' },
    open_questions: [], next_step: null } }, { app: 'console' });
  ok(kept.from === 'continuity' && kept.thread && kept.thread.id === 'a1b2c3' && kept.line && kept.line !== cancelled.line, 'the kept line about the task');
  const press = (m) => { const b = byClass(m.root, 'ask-action').find((x) => x.getAttribute('data-action') === 'cancel'); ok(b, 'Cancel drawn'); b.dispatch('click'); };
  eq(C.CANCEL_HOLD_MS, 2500, 'the hold is short and bounded');
  // 1. the poll skips "Cancel requested": "Cancelled" first, then the kept line
  {
    const m = mount();
    m.ask.render(running);
    m.win.advance(5000);
    const heard = said(m);
    press(m);
    m.ask.render(cancelled);
    eq(m.parts.status.textContent, running.thread.named, 'Cancelled is held: the line is not changed yet');
    m.win.advance(1000);
    m.ask.render(cancelled);                                  // the next poll, the same: still held
    m.ask.render(kept);
    eq(m.parts.status.textContent, kept.line, 'the kept line, which says the outcome');
    m.win.advance(10_000);
    m.ask.render(cancelled);                                  // a late poll changes nothing
    m.win.advance(10_000);
    eq([m.parts.status.textContent, heard], [kept.line, [kept.line]], 'heard and read once, in one order, never the bare "Cancelled"');
    m.ask.dispose();
  }
  // 2. the kept line comes first, the cancelled poll after it
  {
    const m = mount();
    m.ask.render(running);
    m.win.advance(5000);
    const heard = said(m);
    press(m);
    m.ask.render(kept);
    m.ask.render(cancelled);
    m.win.advance(10_000);
    eq([m.parts.status.textContent, heard], [kept.line, [kept.line]], 'the kept line first: the later cancelled poll changes nothing');
    m.ask.dispose();
  }
  // 3. the kept line never comes: "Cancelled" after the bounded hold, drawn and said
  {
    const m = mount();
    m.ask.render(running);
    m.win.advance(5000);
    const heard = said(m);
    press(m);
    m.ask.render(cancelled);
    m.win.advance(C.CANCEL_HOLD_MS - 1);
    eq([m.parts.status.textContent, heard], [running.thread.named, []], 'nothing yet within the hold');
    m.win.advance(1);
    m.win.advance(5000);
    eq([m.parts.status.textContent, heard], [cancelled.thread.named, [cancelled.say]], 'then the outcome, drawn and said once');
    m.ask.dispose();
  }
  // 4. a task cancelled elsewhere (no Cancel pressed here) is drawn at once, as before
  {
    const m = mount();
    m.ask.render(running);
    m.ask.render(cancelled);
    eq(m.parts.status.textContent, cancelled.thread.named, 'not pressed here: no hold');
    m.ask.dispose();
  }
}
// (e) fix round 2 of ASK-B, M2 and M3: keepFocusClear (WCAG 2.4.11 after a re-layout). One frame after the dock or the
// page's content (main) changes size, a control that has the keyboard's focus, outside the box, under the dock, the
// header or a bar the page names (covers()), is brought into view; never one inside the box, one taller than half the
// screen, one that nothing covers, one focused by a pointer, one the person has scrolled since it took the focus, or one
// that lies on top where the boxes meet (the entity's open panel over the dock)
function keeper() {
  const p = page();
  const frames = [];
  p.win.requestAnimationFrame = (fn) => { frames.push(fn); return frames.length; };
  p.win.cancelAnimationFrame = () => {};
  p.win.innerHeight = 844;
  const observers = [];
  p.win.ResizeObserver = class { constructor(fn) { this.fn = fn; this.nodes = []; observers.push(this); } observe(n) { this.nodes.push(n); } disconnect() {} };
  const heard = new Map();
  p.doc.addEventListener = (t, f) => heard.set(t, [...(heard.get(t) ?? []), f]);
  p.doc.removeEventListener = (t, f) => heard.set(t, (heard.get(t) ?? []).filter((x) => x !== f));
  const html = new Node('html', p.doc);
  Object.assign(html, { scrollTop: 0, scrollLeft: 0, style: { setProperty() {}, removeProperty() {} } });
  p.doc.documentElement = html;
  p.doc.scrollingElement = html;
  const header = new Node('header', p.doc), main = new Node('main', p.doc), bar = new Node('div', p.doc), panel = new Node('div', p.doc);
  p.doc.body.append(header, main, bar, panel);
  p.doc.querySelector = (sel) => (sel === 'header' ? header : sel === 'main' ? main : null);
  const rect = (top, bottom) => ({ top, bottom, left: 0, right: 390, width: 390, height: bottom - top });
  const none = { top: 0, bottom: 0, left: 0, right: 0, width: 0, height: 0 };
  const control = new Node('button', p.doc);
  main.append(control);
  const k = { p, frames, observers, header, main, bar, panel, control, html, moved: [], keyboard: true, over: null,
    rects: new Map([[header, rect(0, 56)], [bar, none], [control, rect(700, 744)]]) };
  for (const n of [header, bar, control]) n.getBoundingClientRect = () => k.rects.get(n);
  control.matches = (s) => s === ':focus-visible' && k.keyboard;
  control.scrollIntoView = (o) => { k.moved.push(o); html.scrollTop += 100; };
  k.ask = C.mountAsk(p.root, { app: 'pocket', onSubmit: () => null, covers: () => [bar] });
  k.rects.set(k.ask.root, rect(720, 844));     // the dock
  k.ask.root.getBoundingClientRect = () => k.rects.get(k.ask.root);
  // what lies on top at a point: the page's own element there (k.over), else the topmost of the bar, the dock and the
  // header whose box holds it, else the control
  p.doc.elementFromPoint = (x, y) => k.over ?? [bar, k.ask.root, header].find((n) => { const b = k.rects.get(n);
    return b.height > 0 && y >= b.top && y <= b.bottom; }) ?? control;
  k.focus = (n, scrolled = 0) => { n.focus(); for (const f of heard.get('focusin') ?? []) f({ type: 'focusin', target: n }); html.scrollTop += scrolled; k.frame(); };
  k.frame = () => { for (const f of frames.splice(0)) f(); };
  k.laid = () => observers.find((o) => o.nodes.includes(main));
  k.relayout = () => { k.laid().fn(); };
  k.person = (type = 'wheel', key) => { for (const f of heard.get(type) ?? []) f({ type, key }); };
  return k;
}
{
  const k = keeper();
  ok(k.laid() && k.laid().nodes.includes(k.ask.root) && k.laid().nodes.includes(k.bar), 'M2: the dock, main and the page\'s bars are observed');
  k.focus(k.control);
  k.relayout();
  eq(k.moved.length, 0, 'M2: nothing at once, inside the observation');
  k.frame();
  eq(k.moved, [{ block: 'nearest' }], 'M2: a frame later, the control the dock covers is brought into view');
  k.relayout();
  k.frame();
  eq(k.moved.length, 2, 'M3: the scroll the rule made itself does not count as the person\'s');
}
{
  const k = keeper();
  k.rects.set(k.control, { top: 300, bottom: 344, left: 0, right: 390, width: 390, height: 44 });
  k.focus(k.control);
  k.relayout();
  k.frame();
  eq([k.moved.length, k.html.scrollTop], [0, 0], 'M2: nothing covers it: the page stays still');
  k.rects.set(k.control, { top: 30, bottom: 74, left: 0, right: 390, width: 390, height: 44 });
  k.relayout();
  k.frame();
  eq(k.moved.length, 1, 'M2: the header counts');
  k.rects.set(k.control, { top: 400, bottom: 444, left: 0, right: 390, width: 390, height: 44 });
  k.rects.set(k.bar, { top: 380, bottom: 430, left: 0, right: 390, width: 390, height: 50 });
  k.relayout();
  k.frame();
  eq(k.moved.length, 2, 'M2: a bar the page names (covers()) counts');
  k.rects.set(k.control, { top: 300, bottom: 800, left: 0, right: 390, width: 390, height: 500 });
  k.relayout();
  k.frame();
  eq(k.moved.length, 2, 'M2: a control taller than half the screen is left as it is');
}
{
  // the focus inside the box: its own field, which the person's bar lies over, is never moved
  const k = keeper();
  k.rects.set(k.bar, { top: 700, bottom: 760, left: 0, right: 390, width: 390, height: 60 });
  k.ask.field.getBoundingClientRect = () => ({ top: 730, bottom: 774, left: 0, right: 390, width: 390, height: 44 });
  k.ask.field.matches = () => true;
  k.ask.field.scrollIntoView = (o) => k.moved.push(o);
  k.focus(k.ask.field);
  k.relayout();
  k.frame();
  eq(k.moved.length, 0, 'M2: nothing happens with the focus inside the box');
}
{
  // M3: a control focused by a pointer (no :focus-visible); one the person scrolled under the header since the focus;
  // one that lies on top where it meets the dock (the entity's open panel holds it), or is itself on top
  const k = keeper();
  k.keyboard = false;
  k.focus(k.control);
  k.relayout();
  k.frame();
  eq(k.moved.length, 0, 'M3: a control a pointer focused: the page stays still');
  k.keyboard = true;
  k.relayout();
  k.frame();
  eq(k.moved.length, 1, 'and the same control with the keyboard\'s focus is brought clear');
  const s = keeper();
  s.focus(s.control);
  s.person('wheel');
  s.html.scrollTop += 240;                       // the person scrolls (the wheel), after the focus
  s.relayout();
  s.frame();
  eq([s.moved.length, s.html.scrollTop], [0, 240], 'M3: scrolled by the person since the focus: the page stays where they put it');
  const sk = keeper();
  sk.focus(sk.control);
  sk.person('keydown', 'PageDown');
  sk.html.scrollTop += 240;                      // the person scrolls with a key
  sk.relayout();
  sk.frame();
  eq([sk.moved.length, sk.html.scrollTop], [0, 240], 'M3: scrolled by the person\'s key since the focus: the page stays');
  const an = keeper();
  an.focus(an.control);
  an.person('keydown', 'Tab');                   // Tab is not a scroll key
  an.html.scrollTop += 68;                       // the browser's scroll anchoring as a row is inserted above (E2)
  an.relayout();
  an.frame();
  eq(an.moved.length, 1, 'E2: the page moved without the person\'s hand: the covered control is brought clear');
  const t = keeper();
  t.focus(t.control, 50);                        // Tab: the browser brings the control into view after its focus event
  t.relayout();
  t.frame();
  eq(t.moved.length, 1, 'M3: the browser\'s own scroll to a control reached by Tab is where the page stands, not the person\'s');
  const o = keeper();
  o.panel.append(o.control);                     // the control is a row of the entity's panel, which lies over the dock
  o.over = o.panel;
  o.focus(o.control);
  o.relayout();
  o.frame();
  eq(o.moved.length, 0, 'M3: what holds it lies on top where it meets the dock: not covered, the page stays still');
  o.over = o.control;
  o.relayout();
  o.frame();
  eq(o.moved.length, 0, 'M3: the control itself on top: not covered');
  o.over = null;
  o.relayout();
  o.frame();
  eq(o.moved.length, 1, 'M3: the dock on top: covered, brought clear');
}

// ---- 9. what the ask box tells the page (nsf:ask, the entity's behaviour engine; LIVING L2b) -----------------------
{
  // a page with window events: every told event is recorded; the ask box's own words and behaviour are unchanged
  const told = (m) => {
    const got = [];
    m.win.CustomEvent = class { constructor(type, init) { this.type = type; this.detail = init.detail; } };
    m.win.dispatchEvent = (e) => { got.push(e); return true; };
    return got;
  };
  const kinds = (got) => got.map((e) => (e.detail.taskId ? `${e.detail.kind}:${e.detail.taskId}` : e.detail.kind));
  const m = mount();
  const got = told(m);
  // transitions only: typing once per run, however many keystrokes, at whatever pace
  for (const [i, text] of ['I', 'Is', 'Is n', 'Is nu', 'Is num'].entries()) { m.win.advance(i * 300); type(m.parts.field, text); }
  ok(got.every((e) => e.type === 'nsf:ask'), 'nsf:ask on the window');
  eq(kinds(got), ['typing'], 'a run of typing: typing once, not per keystroke');
  // the detail is exactly { kind } or { kind, taskId }: no element, no text, no length, no time (P9: an added key fails)
  ok(got.every((e) => JSON.stringify(Object.keys(e.detail)) === '["kind"]'), 'the detail of typing: exactly its kind');
  m.win.advance(C.TYPING_MS - 1);
  eq(kinds(got), ['typing'], 'no change for less than TYPING_MS: still the same run');
  m.win.advance(1);
  eq(kinds(got), ['typing', 'stopped'], 'no change for TYPING_MS: stopped, by the ask box\'s own clock');
  type(m.parts.field, 'Is numpy');
  eq(kinds(got).at(-1), 'typing', 'a new change after the stop: a new run');
  type(m.parts.field, '');
  eq(kinds(got).at(-1), 'stopped', 'the field emptied: stopped');
  m.win.advance(C.TYPING_MS * 2);
  eq(kinds(got).filter((k) => k === 'stopped').length, 2, 'and its clock says nothing more');
  type(m.parts.field, 'Is numpy 2.5.5 recommended?');
  m.parts.field.dispatch('blur');
  eq(kinds(got).at(-1), 'stopped', 'the field left: stopped');
  m.parts.field.dispatch('blur');
  m.win.advance(C.TYPING_MS * 2);
  eq(kinds(got).filter((k) => k === 'stopped').length, 3, 'a second blur without typing says nothing, nor the clock');
  type(m.parts.field, 'Is numpy 2.5.5 recommended?');
  got.length = 0;
  key(m.parts.field);
  await tick(); await tick();
  eq(kinds(got), ['sent', 'accepted:a1b2c3'], 'sent, then the task id that came back');
  eq(got.map((e) => Object.keys(e.detail).sort().join()), ['kind', 'kind,taskId'], 'the details: exactly kind, and kind with the task id');
  m.win.advance(C.TYPING_MS * 2);
  eq(kinds(got), ['sent', 'accepted:a1b2c3'], 'a send ends the run: its clock says nothing after it');
  for (const [outcome, want] of [[{ kind: 'refused', kinds: ['email'] }, 'refused'], [{ kind: 'offline' }, 'unsent'],
    [{ kind: 'error', status: 500, message: 'x' }, 'unsent'], [{ kind: 'web-off' }, 'unsent'], [{ kind: 'history', topic: 'numpy' }, null],
    [{ kind: 'clarify', clarify: 'Which numpy?' }, null], [{ kind: 'task', task: { id: '' } }, null]]) {
    const n = mount();
    const g = told(n);
    n.answer(outcome);
    type(n.parts.field, 'Is numpy 2.5.5 recommended?');
    g.length = 0;
    key(n.parts.field);
    await tick(); await tick();
    eq(kinds(g), want ? ['sent', want] : ['sent'], `outcome ${outcome.kind}: ${want ?? 'nothing more'}`);
  }
  const t = mount();
  const tg = told(t);
  t.answer(() => Promise.reject(new Error('boom')));
  type(t.parts.field, 'x');
  tg.length = 0;
  key(t.parts.field);
  await tick(); await tick();
  eq(kinds(tg), ['sent', 'unsent'], 'a submit that throws: unsent');
  // Pocket: its own check refusing private details sends nothing and says refused; its Spark's private_data too;
  // a question kept for later in the outbox says nothing more
  const p = mount({ app: 'pocket', check: (text) => (text.includes('@') ? { kind: 'refused', kinds: ['email'] } : null) });
  const pg = told(p);
  type(p.parts.field, 'mail me at a@b.example');
  pg.length = 0;
  key(p.parts.field);
  await tick();
  eq(kinds(pg), ['refused'], 'Pocket\'s own check: refused, nothing sent');
  for (const [outcome, want] of [[{ kind: 'error', status: 422, code: 'private_data' }, ['sent', 'refused']],
    [{ kind: 'offline', kept: true }, ['sent']], [{ kind: 'task', task: { id: 'p9' } }, ['sent', 'accepted:p9']]]) {
    const q = mount({ app: 'pocket' });
    const qg = told(q);
    q.answer(outcome);
    type(q.parts.field, 'Okapi conservation status');
    qg.length = 0;
    key(q.parts.field);
    await tick(); await tick();
    eq(kinds(qg), want, `Pocket outcome ${outcome.kind}${outcome.code ? ' ' + outcome.code : ''}${outcome.kept ? ' kept' : ''}`);
  }
  // a page without window events (as every other check here): the ask box works as before
  const quiet = mount();
  type(quiet.parts.field, 'x');
  ok(quiet.ask.value === 'x', 'no window events: nothing told, nothing broken');
}

Date.now = realNow;
console.log(`ask checks passed (${checks} checks)`);
