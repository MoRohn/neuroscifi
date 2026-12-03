// The composer's shared parts under node, no browser (package 5A; docs/ui/PRESENCE_ARCHITECTURE.md §7; ADR-098;
// docs/ui/RESPONSIVE_SPEC.md §1.4, §3.4-§3.6, §6, §7).
//   - ask-state.mjs's four mappings against fixtures built from the real producers (each names its file:line), and
//     every line COMPARED with today's words: the console's console.js and index.html and Pocket's research-ui.mjs and
//     index.html, all read at HEAD with `git show` (the console's two files are being changed by another lane; Pocket's
//     two are not, and are read the same way for one rule). Today's helpers (errorText, kindList, askCount, fail,
//     stageText, buttons, ...) are cut out of those files and run on the same fixture, and their sentence must equal
//     the composer's.
//   - every fixed sentence in TEXT is found in today's files, except the short list of new ones named below;
//   - malformed input never throws; ask.mjs in a small fake DOM (sending, the override, focus, the count, the hint,
//     the announcement's rate, capture, ids, dispose); ask.css against the specification; no privacy sentence (O27).
// Run by tests/presence/test_ask_js.py.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const read = (rel) => readFileSync(`${ROOT}${rel}`, 'utf8');
const head = (rel) => execFileSync('git', ['show', `HEAD:${rel}`], { cwd: ROOT, encoding: 'utf8', maxBuffer: 1 << 26 });
const A = await import('../../src/neuroscifi/presence/web/ask-state.mjs');
const C = await import('../../src/neuroscifi/presence/web/ask.mjs');
const ARCH = read('docs/ui/PRESENCE_ARCHITECTURE.md');
const SPEC = read('docs/ui/RESPONSIVE_SPEC.md');
const flat = (text) => text.replace(/\s+/g, ' ');
// today's words
const CJ = head('src/neuroscifi/console/web/console.js');
const CH = head('src/neuroscifi/console/web/index.html');
const PU = head('src/neuroscifi/pocket/web/research-ui.mjs');
const PH = head('src/neuroscifi/pocket/web/index.html');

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
  error: (status, message) => TODAY_C.errorText(new TODAY_C.ApiError(status, message)),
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
const SUBMIT_P = block(PU, '$("researchform").onsubmit=');
const DRAIN = block(PU, 'async function drain(');
const pExpr = (expr, names, values) => new Function(...names, `return (${expr});`)(...values);
const P_SENT = {
  queued: grab(SUBMIT_P, /say\("(Queued on your Spark\. [^"]*)"\)/),
  queuedNoWorker: pExpr(grab(SUBMIT_P, /say\(("Queued on your Spark, but "[^;]*?)\);/), ['NO_WORKER'], [TODAY_P.NO_WORKER]),
  refusedHere: (found) => {
    const words = pExpr(grab(SUBMIT_P, /const words=(found\.map\(k=>PRIVATE_WORDS\[k\]\))/), ['found', 'PRIVATE_WORDS'], [found, TODAY_P.PRIVATE_WORDS]);
    const list = pExpr(grab(SUBMIT_P, /list=(words\.length>1\?[^;]*);/), ['words'], [words]);
    return pExpr(grab(SUBMIT_P, /say\(("Nothing was sent\. The question contains "\+list\+"[^"]*")\)/), ['list'], [list]);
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
const pocketError = (status, code, message = `Spark returned ${status}`) => Object.assign(new Error(message), { status, code, body: { error: code } });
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
  for (const id of ['askForm', 'askObjective', 'askBtn', 'askCount', 'askStatus', 'askMode', 'askDisclose', 'askDiscloseRow']) {
    ok(s73.includes(`\`${id}\``), `§7.3: 5D passes ${id}`);
    ok(CH.includes(`id="${id}"`), `${id} is an id of today's form`);
  }
  ok(/class="ask-composer"/.test(s73) && /`setAvailability\(\{ send, reason, online \}\)`/.test(s73) && /`setCapture\(live\)`/.test(s73), '§7.3: the root class, setAvailability, setCapture');
  for (const said of [A.TEXT.both.unknown, A.TEXT.both.unknownSubmit, A.TEXT.word.drafted, consoleTaskLine({ status: 'completed', result: { memory: { answered_from_memory: true } } }),
    'Waiting to send · {note}']) ok(flat(s72).includes(`"${said}"`), `§7.2 lists "${said}" among the lines with no counterpart today`);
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
eq(TASK_STATES.length, 9, 'nine task statuses');
for (const status of TASK_STATES) {
  ok(A.fromTask(consoleTask({ status })).state !== 'unknown', `console row ${status} has a state`);
  ok(A.fromTask(pocketTask({ status }), { app: 'pocket' }).state !== 'unknown', `Pocket row ${status} has a state`);
}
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
];
const APP_P = { app: 'pocket' };
const SUBMITS = [
  T('sending', 'act(): "Working…"', () => A.fromSubmit({ kind: 'sending' }), ['submitted', C_SENT.working, 'normal', null, null, false]),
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
    ['failed', C_SENT.error(503, 'instance busy; retry'), 'danger', null, null, false]),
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
  T('Pocket queued', 'pocket/server.py:648', () => A.fromSubmit({ kind: 'task', task: { id: 'a1b2c3' } }, APP_P), ['queued', P_SENT.queued, 'normal', 'open', null, true]),
  T('Pocket replayed', 'pocket/server.py:624', () => A.fromSubmit({ kind: 'task', task: { id: 'a1b2c3', replayed: true } }, APP_P), ['queued', P_SENT.queued, 'normal', 'open', null, true]),
  T('Pocket queued, no worker', 'research-ui.mjs:889', () => A.fromSubmit({ kind: 'task', task: { id: 'a1b2c3' } }, { app: 'pocket', workerMissing: true }),
    ['queued', P_SENT.queuedNoWorker, 'warn', 'open', null, true]),
  T('Pocket sending', 'buttons(): busy', () => A.fromSubmit({ kind: 'sending' }, APP_P), ['submitted', pocketButtons('q', { busy: true }).hint, 'normal', null, null, false]),
  T('Pocket refused here', 'research-ui.mjs:878-883', () => A.fromSubmit({ kind: 'refused', kinds: ['email', 'file_path'] }, APP_P),
    ['drafted', P_SENT.refusedHere(['email', 'file_path']), 'warn', null, null, false]),
  ...[[400, 'private_data', 'drafted'], [404, undefined, 'failed'], [200, 'unverified', 'failed'], [0, 'no_pin', 'failed'], [403, 'node_revoked', 'failed'],
    [429, 'daily_budget', 'failed'], [429, undefined, 'failed'], [507, undefined, 'paused'], [400, 'too_long', 'failed'], [403, undefined, 'failed'],
    [0, undefined, 'offline'], [502, undefined, 'failed'], [409, 'owned', 'failed'], [0, 'not_paired', 'failed']].map(([status, code, state]) =>
    T(`Pocket ${status} ${code ?? ''}`, 'research-ui.mjs fail() (pocket/server.py:638 private_data, :641 daily_budget)', () => A.fromSubmit({ kind: 'error', status, code, message: `Spark returned ${status}` }, APP_P),
      [state, TODAY_P.fail(pocketError(status, code)) ?? '', status >= 500 && status !== 507 ? 'danger' : 'warn', null, null, false])),
  T('Pocket kept, out of reach', 'research-ui.mjs:894-900', () => A.fromSubmit({ kind: 'offline', kept: true }, APP_P), ['offline', P_SENT.kept({ status: 0 }), 'warn', null, null, true]),
  T('Pocket kept, unconfirmed', 'research-ui.mjs:894-900 (unverified)', () => A.fromSubmit({ kind: 'offline', kept: true, unverified: true }, APP_P),
    ['offline', P_SENT.kept({ status: 200, code: 'unverified' }), 'warn', null, null, true]),
  T('Pocket not kept (outbox full)', 'research-ui.mjs:192, :901', () => A.fromSubmit({ kind: 'offline', kept: false, message: '10 questions are already waiting. Remove one first.' }, APP_P),
    ['failed', P_SENT.notKept({ message: '10 questions are already waiting. Remove one first.' }), 'warn', null, null, false]),
  T('Pocket not kept, no reason', 'research-ui.mjs:901', () => A.fromSubmit({ kind: 'offline' }, APP_P), ['failed', P_SENT.notKept({}), 'warn', null, null, false]),
  T('Pocket web off', 'research-ui.mjs:85', () => A.fromSubmit({ kind: 'web-off' }, APP_P), ['failed', TODAY_P.fail(pocketError(404)), 'warn', null, null, false]),
  T('Pocket empty', 'buttons(): no text', () => A.fromSubmit({ kind: 'empty' }, APP_P), ['empty', pocketButtons('').hint, 'warn', null, null, false]),
  T('Pocket too long', 'buttons(): too long', () => A.fromSubmit({ kind: 'too-long', bytes: 1100, limit: 1024 }, APP_P), ['drafted', pocketButtons('𝄞'.repeat(300)).hint, 'danger', null, null, false]),
];
// each line is drawOutbox's row (outboxRow) for the newest waiting entry or the first refused one, drain()'s parts, or
// #outboxsend's "Sending…"
const OUTBOXES = [
  T('offline', 'outbox.mjs entry; laterNote(status 0); heldBy "network" (research-ui.mjs:283)', () => A.fromOutbox([row('waiting', OUT_OF_REACH)], false, { heldBy: 'network' }),
    ['offline', outboxRow(row('waiting', OUT_OF_REACH)), 'warn', 'send-now', null]),
  T('offline, nothing tried yet', 'outbox.mjs entry (note "")', () => A.fromOutbox([row('waiting')], false), ['offline', outboxRow(row('waiting')), 'warn', 'send-now', null]),
  T('waiting, online', 'the backoff before the next try', () => A.fromOutbox([row('waiting'), row('waiting', '', { objective: 'Is Go 1.23 stable?' })], true), ['offline', outboxRow(row('waiting')), 'normal', 'send-now', null]),
  T('held by the Spark', 'heldBy "spark"; laterNote 429', () => A.fromOutbox([row('waiting', HOURLY_LATER, { tries: 2 })], true, { heldBy: 'spark' }),
    ['paused', outboxRow(row('waiting', HOURLY_LATER)), 'warn', 'send-now', null]),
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
  T('Pocket too many bytes', 'buttons()', () => A.fromDraft('𝄞'.repeat(300), A.LIMITS.pocket, APP_P), ['drafted', pocketButtons('𝄞'.repeat(300)).hint, 'danger', null, null]),
];
const shape = (vm) => [vm.state, vm.line, vm.tone, vm.primary?.action ?? null, vm.secondary?.action ?? null];
const PRODUCED = new Set();
for (const [group, list] of [['fromTask', TASKS], ['fromSubmit', SUBMITS], ['fromOutbox', OUTBOXES], ['fromDraft', DRAFTS]]) {
  for (const f of list) {
    const vm = f.run();
    eq(group === 'fromSubmit' ? [...shape(vm), vm.accepted] : shape(vm), f.want, `${group} ${f.name} (${f.source})`);
    eq(f.run(), vm, `${group} ${f.name}: the same input gives the same output`);
    ok(Object.isFrozen(vm) && Object.isFrozen(vm.controls.send) && Object.isFrozen(vm.kinds) && (!vm.primary || Object.isFrozen(vm.primary)), `${group} ${f.name}: frozen`);
    ok(A.STATES.includes(vm.state) && A.TONES.includes(vm.tone), `${group} ${f.name}: a known state and tone`);
    for (const a of [vm.primary, vm.secondary].filter(Boolean)) {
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
  const ptexts = ['', ' ', 'a', 'x'.repeat(300), '数'.repeat(300), '𝄞'.repeat(250), '𝄞'.repeat(252), '"q" \\', ' padded  '];
  for (const text of ptexts) {
    for (const mode of ['', 'technical', 'fact_verification']) {
      const today = pocketButtons(text, { mode });
      const vm = A.fromDraft(text, A.LIMITS.pocket, { app: 'pocket', mode });
      eq(vm.count.text, today.count, `Pocket count of ${JSON.stringify(text.slice(0, 12))} (${[...text].length}) with mode "${mode}"`);
      eq(!(vm.state === 'drafted' && !vm.count.over), today.disabled, `Pocket: Submit as today for ${[...text].length} characters, mode "${mode}"`);
    }
  }
  // the kind of research is part of the body Pocket counts (body()): 250 four-byte characters fit, with a mode they do not
  ok(!A.fromDraft('𝄞'.repeat(252), A.LIMITS.pocket, APP_P).count.over && A.fromDraft('𝄞'.repeat(252), A.LIMITS.pocket, { app: 'pocket', mode: 'fact_verification' }).count.over,
    'the mode is counted');
  const sending = A.fromSubmit({ kind: 'sending' });
  eq([sending.controls.send.enabled, sending.controls.more.enabled, sending.controls.attach.enabled], [false, false, false], 'in flight: nothing to press twice');
  for (const f of [...TASKS, ...SUBMITS.filter((s) => !s.name.endsWith('sending')), ...OUTBOXES]) ok(f.run().controls.send.enabled, `${f.name}: Send is not blocked by a request state`);
  eq([A.fromDraft('', A.LIMITS.console).controls.send.shown, A.fromDraft('a', A.LIMITS.console).controls.talk.shown], [false, false], 'a draft: Send with text, Talk without');
}

// ---- 5. every fixed sentence is today's, except the new ones named here ----------------------------------------------
// Today's files with their string concatenations joined ('a ' +\n 'b' reads as 'a b'), searched for each sentence: its
// fixed parts in order, its {slots} standing for whatever today's code puts there.
const JOINED = [CJ, CH, PU, PH].map((s) => s.replace(/[`'"]\s*\+\s*[`'"]/g, '').replace(/&amp;/g, '&'));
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
// (owner decision O4), the honest "cannot tell" for malformed input, and the joins
const NEW = ['both.placeholder', 'both.more', 'both.talk', 'both.attach', 'both.unknown', 'both.unknownSubmit', 'both.join', 'both.cut',
  'both.listMore', 'both.listTwo'];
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
  ok(inToday(text), `${path} is today's: ${JSON.stringify(text)}`);
}
for (const path of [...NEW, ...COMPOSED]) ok(LEAVES.some(([p]) => p === path), `${path} is a sentence of TEXT`);
ok(LEAVES.some(([p]) => p === 'both.mode') && CH.includes('>Kind of research</label>') && PH.includes('>Kind of research</label>'), '"Kind of research" in both apps today');
ok(CH.includes(`<label for="askObjective">${A.TEXT.console.label.field}</label>`) && PH.includes(`<label for="objective">${A.TEXT.pocket.label.field}</label>`), 'the field labels are today\'s');
ok(CH.includes(`id="askBtn">${A.TEXT.console.label.send}</button>`) && PH.includes(`id="researchsubmit" class="primary" disabled aria-describedby="researchsubmithint">${A.TEXT.pocket.label.send}</button>`), 'Send says what today\'s button says');
ok(CH.includes(`id="askDisclose"> ${A.TEXT.console.label.disclose}</label>`), 'the disclosure box says what today\'s says');
ok(/id="uploadPick">choose files<\/button>/.test(CH) && A.TEXT.both.attach === 'Choose files', 'attach: today\'s upload words');
ok(!inToday('Done. Your research will finish soon.') && !inToday('Working, step 2 of 4 · Almost there'), 'an invented sentence is caught');
for (const k of Object.keys(A.TEXT.console.kind).filter((x) => !['other', 'none'].includes(x))) eq(TODAY_C.kindList([k]), A.TEXT.console.kind[k], `kind ${k} as kindList`);
eq(TODAY_P.PRIVATE_WORDS, { ...A.TEXT.pocket.kind }, 'Pocket\'s kinds are PRIVATE_WORDS');
for (const mode of Object.keys(A.TEXT.console.mode).filter((m) => m !== 'none')) eq(TODAY_C.modeLabel(mode), A.TEXT.console.mode[mode], `mode ${mode} as modeLabel`);
{
  const d = A.disclosure(['email', 'phone']);
  eq([d.title, d.text, d.ok], [CONFIRM[1], cExpr(CONFIRM[2], ['kindList', 'kinds'], [TODAY_C.kindList, ['email', 'phone']]), CONFIRM[3]], 'the confirmation\'s words are today\'s');
}
eq(A.TEXT.console.why['web-off'], TODAY_C.WEB_OFF_WHY, 'the console\'s reason Send is off');
for (const [state, opts] of [[{ paired: false }, {}], [{ research: false }, {}]]) {
  eq(pocketButtons('q', { ...state, ...opts }).hint, A.TEXT.pocket.why.unpaired, `Pocket's reason Submit is off: ${JSON.stringify(state)}`);
}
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
  const MACHINE = /^[a-z][a-zA-Z0-9_]*(-[a-z0-9_]+)*$|^$|^#webEnable$|^[ _,]$/;   // keys, field names, the anchor, separators
  eq(outside.filter((s) => !MACHINE.test(s)), [], 'ask-state.mjs has no word outside TEXT');
  const bare = (text) => text.replace(/'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*"/g, "''").replace('/`([^`]+)`/', '');  // strings, and the console's code-span rule
  ok(!/`/.test(bare(src)), 'no template literal builds a sentence');
  const askCode = code(ASK_SRC).replace(/throw new TypeError\('[^']*'\)/g, '');   // a programming error's message
  eq(literals(askCode).filter((s) => !/^[a-z0-9 _:.\/-]*$|^[a-z]+[A-Z][a-zA-Z]*$|^Enter$|^A$|^M[\d .a-zA-Z-]+$/.test(s)), [], 'ask.mjs has no word of its own');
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
  const shown = A.fromSubmit({ kind: 'error', status: 503, message: evil }).line;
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
const MODES = [{ value: 'auto', label: 'Choose for me' }, { value: 'technical', label: 'Technical (packages, releases, advisories)' }];
function mount(options = {}) {
  const p = page();
  const calls = { submit: [], talk: 0, more: [], attach: 0, action: [], confirm: [] };
  let answer = { kind: 'task', task: consoleTask() };
  let confirmAnswer = true;
  const ask = C.mountAsk(p.root, {
    app: 'console',
    onSubmit: (x) => { calls.submit.push(x); return typeof answer === 'function' ? answer(x) : Promise.resolve(answer); },
    confirm: (action, d) => { calls.confirm.push([action, d]); return typeof confirmAnswer === 'function' ? confirmAnswer() : Promise.resolve(confirmAnswer); },
    onTalk: () => { calls.talk += 1; }, onMore: (open) => calls.more.push(open), onAttach: () => { calls.attach += 1; },
    onAction: (action) => calls.action.push(action), modes: MODES, ...options,
  });
  const parts = { form: ask.root, field: ask.field, send: one(p.root, 'ask-send'), voice: one(p.root, 'ask-voice'),
    status: one(p.root, 'ask-status'), say: one(p.root, 'ask-say'), count: one(p.root, 'ask-count'), why: one(p.root, 'ask-why'),
    more: one(p.root, 'ask-more-btn'), panel: one(p.root, 'ask-more'), actions: one(p.root, 'ask-actions'), mode: one(p.root, 'ask-mode'),
    box: byClass(p.root, 'ask-disclose')[0] ?? null, row: byClass(p.root, 'ask-disclose-row')[0] ?? null };
  parts.mode.value = parts.mode.childNodes[0]?.getAttribute('value') ?? '';     // a browser's select shows its first option
  return { ...p, ask, calls, parts, answer: (a) => { answer = a; }, confirmWith: (c) => { confirmAnswer = c; } };
}
const pressSend = (m) => { m.parts.send.focus(); m.parts.form.dispatch('submit'); };
const allText = (root) => all(root).flatMap((n) => [...n.childNodes.filter((c) => c.text !== undefined).map((c) => c.text),
  ...[...n.attributes.values()]]).join('\n');

{
  // the parts, the labels, the descriptions, the live region
  const { root, parts, ask } = mount();
  const fieldLabel = one(root, 'ask-field-wrap');
  ok(fieldLabel.tagName === 'LABEL' && fieldLabel.contains(parts.field), 'the field is inside its label');
  eq(fieldLabel.childNodes[0].textContent, 'Question or objective', 'the console\'s label is today\'s');
  eq(parts.field.tagName, 'TEXTAREA', 'a multi-line field');
  eq(parts.field.getAttribute('placeholder'), 'Ask a question to research…', 'the placeholder says what it does (O4)');
  eq(parts.field.getAttribute('aria-describedby'), parts.count.getAttribute('id'), 'the field is described by its count only');
  eq(parts.count.getAttribute('aria-live'), 'polite', 'the console\'s count is live, as askCount is today');
  eq(parts.send.getAttribute('aria-describedby'), parts.why.getAttribute('id'), 'Send is described by why it cannot be pressed');
  eq(one(parts.send, 'ask-vh').textContent, 'Start research', 'Send says what today\'s button says');
  eq([parts.say.getAttribute('role'), parts.say.getAttribute('aria-live'), parts.say.getAttribute('aria-atomic')], ['status', 'polite', 'true'], 'the announcement is a polite live region');
  eq([parts.status.getAttribute('role'), parts.status.getAttribute('aria-live')], [null, null], 'the visible line is not a second live region');
  eq(parts.form.getAttribute('class'), 'ask-composer', 'the root class');
  ok(byClass(root, 'ask-attach').length === 0 && byClass(root, 'ask-attach-more').length === 0, 'upload off: no attach anywhere');
  for (const n of all(root)) for (const k of n.attributes.keys()) ok(k !== 'style' && !/^on/i.test(k), `${n.tagName}: no ${k}`);
  ok(ask.slots.voice === parts.voice && ask.slots.more.parentNode === parts.panel, 'the voice slot and More\'s slot');
  eq([parts.more.getAttribute('aria-expanded'), parts.more.getAttribute('aria-controls')], ['false', parts.panel.getAttribute('id')], 'More is a disclosure');
  ok(parts.panel.contains(parts.mode) && parts.mode.childNodes.length === 2, 'the kind of research is inside More');
  ok(parts.panel.contains(parts.row) && parts.row.hidden, 'the disclosure row is inside More, hidden');
  const p = mount({ app: 'pocket' });
  eq(one(p.root, 'ask-field-wrap').childNodes[0].textContent, 'Question for your Spark', 'Pocket\'s label is today\'s');
  eq([p.parts.field.getAttribute('maxlength'), p.parts.count.getAttribute('aria-live'), p.parts.box], ['300', null, null], 'Pocket: maxlength 300, its counter not live, no override');
  eq(one(p.parts.send, 'ask-vh').textContent, 'Submit', 'Pocket\'s Send says Submit');
}
{
  // exactly one of Talk and Send; the voice slot stays while a capture is live (setCapture, for 5C)
  const { doc } = page();
  const mic = new Node('button', doc);
  const m = mount({ slots: { voice: mic } });
  const one_of = () => [shown(m.parts.voice), shown(m.parts.send)];
  eq(one_of(), [true, false], 'empty: the voice slot');
  type(m.parts.field, 'Is numpy 2.5.5 recommended?');
  eq(one_of(), [false, true], 'text: Send');
  m.ask.setCapture(true);
  eq(one_of(), [true, true], 'a live capture keeps the microphone beside Send');
  ok(m.parts.voice.contains(mic) && byClass(m.root, 'ask-talk').length === 0, '5C\'s control in the slot');
  m.ask.setCapture('yes');
  eq(one_of(), [false, true], 'only an explicit true');
  type(m.parts.field, '  \n ');
  eq(one_of(), [true, false], 'only spaces: Talk');
}
{
  // Enter sends; Shift+Enter adds a line; an input method's Enter never sends; onSubmit gets text, mode, disclose
  const { parts, calls } = mount();
  type(parts.field, '  Is numpy 2.5.5 recommended? ');
  parts.mode.value = 'technical';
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
  eq(calls.submit[0], { text: 'Is numpy 2.5.5 recommended?', mode: 'technical', disclose: false }, 'onSubmit({ text, mode, disclose }) (§7.3)');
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
  key(m.parts.field, {});
  m.parts.form.dispatch('submit');
  m.ask.render(A.fromTask(consoleTask({ id: 'older', status: 'reading' })));   // a poll's line arrives during the flight
  ok(m.parts.send.disabled, 'still in flight: Send stays disabled');
  m.parts.form.dispatch('submit');
  eq(m.calls.submit.length, 1, 'nothing is sent twice');
  resolve({ kind: 'task', task: consoleTask() });
  await tick();
  eq([m.ask.busy, m.ask.value, shown(m.parts.send), shown(m.parts.voice)], [false, '', false, true], 'accepted: the field is emptied, Talk is back');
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
  ['server stopped', { kind: 'offline' }, 'Server stopped. Restart nsf console and open the new URL it prints.'],
  ['clarify', { kind: 'clarify', clarify: CLARIFY }, CLARIFY],
  ['a thrown adapter', () => Promise.reject(new Error('boom')), C_SENT.thrown()],
  ['a malformed outcome', { kind: 'task', task: { status: 'queued' } }, A.TEXT.both.unknownSubmit],
  ['Pocket out of reach, not kept', { kind: 'offline', kept: false, message: '10 questions are already waiting. Remove one first.' },
    P_SENT.notKept({ message: '10 questions are already waiting. Remove one first.' }), 'pocket'],
  ['Pocket hourly limit', { kind: 'error', status: 429, message: 'Spark returned 429' }, TODAY_P.fail(pocketError(429)), 'pocket'],
]) {
  const m = mount({ app });
  m.answer(outcome);
  type(m.parts.field, 'Ask about the Zephyr compiler');
  pressSend(m);
  await tick();
  eq(m.ask.value, 'Ask about the Zephyr compiler', `${name}: the field keeps the question`);
  eq(m.parts.status.textContent, line, `${name}: today's line`);
  for (let i = 0; i < 5; i += 1) { m.win.advance(60_000); await tick(); }
  eq(m.calls.submit.length, 1, `${name}: onSubmit was called once, and nothing sent it again`);
  ok(!m.ask.busy && !m.parts.send.disabled, `${name}: Send works again`);
  ok(m.doc.activeElement === m.parts.field, `${name}: the focus is back in the field`);
}
{
  // the console's `code` spans, as rich() draws them
  const m = mount();
  m.ask.render(A.fromSubmit({ kind: 'offline' }));
  eq(m.parts.status.childNodes.filter((c) => c.tagName === 'CODE').map((c) => c.textContent), ['nsf console'], 'backticks are a code span');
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
  o.parts.form.dispatch('submit');                             // sent by the page, focus not in the composer
  await tick();
  ok(o.doc.activeElement === o.doc.body, 'focus that was not in the composer is not taken');
}
{
  // H1, H2: the override. Today: a refusal shows the box (askDiscloseRow) unticked and focuses the field; any input
  // hides and unticks it (clearPrivacy); ticking it asks confirmAction and then sends the same question disclosed.
  const m = mount();
  m.answer({ kind: 'refused', kinds: ['email'] });
  type(m.parts.field, 'Ask jo@example.org about the Zephyr compiler ');
  pressSend(m);
  await tick();
  eq(m.parts.status.textContent, C_SENT.refused(['email']), 'today\'s refusal sentence');
  eq([shown(m.parts.row), m.parts.box.checked, m.parts.more.getAttribute('aria-expanded'), m.parts.field.getAttribute('aria-invalid')],
    [true, false, 'true', 'true'], 'the box is shown, unticked, inside More (opened for it); the field is marked');
  ok(m.doc.activeElement === m.parts.field, 'focus in the field, as today');
  eq(byClass(m.root, 'ask-action').length, 0, 'no button in the line: the box is the override');
  m.answer({ kind: 'task', task: consoleTask() });
  m.parts.box.checked = true;
  m.parts.box.dispatch('change');
  await tick();
  eq(m.calls.confirm.length, 1, 'ticking it asks the page\'s confirmation');
  eq(m.calls.confirm[0], ['send-anyway', { kinds: ['email'], ...A.disclosure(['email']) }], 'with today\'s words');
  eq(m.calls.submit.slice(1), [{ text: 'Ask jo@example.org about the Zephyr compiler', mode: 'auto', disclose: true }], 'one disclosed send of the refused text');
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
  m.parts.form.dispatch('submit');                             // Send again, undisclosed: in flight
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
  m.parts.form.dispatch('submit');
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
  // the count, as today: the console's whenever there is text, Pocket's always (characters and bytes, with the mode)
  const m = mount();
  eq(m.parts.count.textContent, '', 'console, empty: no count');
  type(m.parts.field, 'a');
  eq(m.parts.count.textContent, consoleCount('a').text, 'console: from the first character');
  type(m.parts.field, 'x'.repeat(2001));
  eq([m.parts.count.textContent, m.parts.count.getAttribute('data-over'), m.parts.send.disabled], [consoleCount('x'.repeat(2001)).text, 'true', true],
    'over: today\'s sentence in the count, Send disabled');
  key(m.parts.field, {});
  eq([m.calls.submit.length, m.doc.activeElement === m.parts.field], [0, true], 'nothing sent; focus in the field (askCount)');
  type(m.parts.field, '');
  m.parts.form.dispatch('submit');
  eq([m.calls.submit.length, m.parts.status.textContent], [0, C_SENT.empty], 'empty: today\'s words, nothing sent');
  const p = mount({ app: 'pocket', modes: [{ value: '', label: 'Let your Spark choose' }, { value: 'fact_verification', label: 'Check a claim' }] });
  eq(p.parts.count.textContent, pocketButtons('').count, 'Pocket, empty: the count is shown');
  type(p.parts.field, '𝄞'.repeat(252));
  eq([p.parts.count.textContent, p.parts.send.disabled], [pocketButtons('𝄞'.repeat(252)).count, false], 'Pocket: it fits');
  p.parts.mode.value = 'fact_verification';
  p.parts.mode.dispatch('change');
  const today = pocketButtons('𝄞'.repeat(252), { mode: 'fact_verification' });
  eq([p.parts.count.textContent, p.parts.send.disabled, p.parts.why.textContent], [today.count, today.disabled, today.hint], 'Pocket: with the kind of research it does not, as today');
}
{
  // setAvailability: the page disables Send with today's reason; Pocket's hint as buttons() writes it
  const m = mount();
  type(m.parts.field, 'q');
  m.ask.setAvailability({ send: false, reason: 'web-off' });
  eq([m.parts.send.disabled, m.parts.why.textContent], [true, TODAY_C.WEB_OFF_WHY], 'console: web access off');
  key(m.parts.field, {});
  eq(m.calls.submit.length, 0, 'and nothing is sent');
  m.ask.setAvailability({ send: true });
  eq([m.parts.send.disabled, m.parts.why.textContent], [false, ''], 'back on');
  const p = mount({ app: 'pocket' });
  for (const [text, avail, want] of [['', { send: true }, pocketButtons('')], ['q', { send: true }, pocketButtons('q')],
    ['q', { send: false, reason: 'unpaired' }, pocketButtons('q', { paired: false })], ['q', { send: true, online: false }, pocketButtons('q', { online: false })],
    ['x'.repeat(300) + '𝄞', { send: true }, pocketButtons('x'.repeat(300) + '𝄞')]]) {
    p.ask.setDraft(text);
    p.ask.setAvailability(avail);
    eq([p.parts.why.textContent, p.parts.send.disabled], [want.hint, want.disabled], `Pocket hint for ${JSON.stringify(text.slice(0, 5))} ${JSON.stringify(avail)}`);
  }
}
{
  // attach only on an explicit true, in two places; Pocket has none; More opens and closes; Talk goes to the page
  const m = mount({ slots: { attach: true } });
  const slot = one(m.root, 'ask-attach');
  const inMore = one(m.root, 'ask-attach-more');
  ok(one(m.root, 'ask-slot-left').contains(slot) && m.parts.panel.contains(inMore), 'beside More, and inside More');
  slot.dispatch('click');
  inMore.dispatch('click');
  eq(m.calls.attach, 2, 'both open the page\'s upload');
  eq(byClass(mount({ slots: { attach: 'yes' } }).root, 'ask-attach').length, 0, 'only an explicit true');
  m.parts.more.dispatch('click');
  eq([m.parts.more.getAttribute('aria-expanded'), m.parts.panel.hidden, m.calls.more], ['true', false, [true]], 'More opens');
  m.parts.more.dispatch('click');
  eq([m.parts.panel.hidden, m.calls.more], [true, [true, false]], 'and closes');
  one(m.root, 'ask-talk').dispatch('click');
  eq(m.calls.talk, 1, 'Talk goes to the page');
  m.ask.setModes([{ value: 'quick_lookup', label: 'Quick lookup' }]);
  eq(m.parts.mode.childNodes.map((o) => [o.getAttribute('value'), o.textContent]), [['quick_lookup', 'Quick lookup']], 'setModes replaces the kinds');
}
{
  // ids: 5D's ids land on their parts; the same id twice and a missing onSubmit are programming errors
  const ids = { form: 'askForm', field: 'askObjective', send: 'askBtn', count: 'askCount', status: 'askStatus', mode: 'askMode', disclose: 'askDisclose', discloseRow: 'askDiscloseRow' };
  const m = mount({ ids });
  eq([m.parts.form, m.parts.field, m.parts.send, m.parts.count, m.parts.status, m.parts.mode, m.parts.box, m.parts.row].map((n) => n.getAttribute('id')),
    Object.values(ids), 'the given ids');
  eq(m.parts.field.getAttribute('aria-describedby'), 'askCount', 'the field described by askCount');
  const { root } = page();
  const confirm = () => Promise.resolve(true);
  assert.throws(() => C.mountAsk(root, { onSubmit: () => null, confirm, ids: { field: 'askObjective', send: 'askObjective' } }), /the same id is given to two parts/, 'duplicate ids');
  assert.throws(() => C.mountAsk(root, { confirm }), /onSubmit must be a function/, 'no onSubmit');
  eq(root.childNodes.length, 0, 'nothing was built');
  // N6: an id already in the document (a second composer, or today's form not yet removed) throws too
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
  eq([m.parts.status.textContent, m.parts.say.textContent], ['Queued', 'Queued'], 'the first is shown and said at once');
  now += 100;
  m.ask.render(lines[1]);
  eq([m.parts.status.textContent, m.parts.say.textContent], ['Discovering', 'Queued'], 'the second is shown at once; its announcement waits');
  now += 100;
  m.ask.render(lines[2]);
  eq(m.win.timers.size, 1, 'one timer, never one per render');
  m.win.advance(1299);
  eq(m.parts.say.textContent, 'Queued', 'not before 1.5 s');
  m.win.advance(1);
  eq(m.parts.say.textContent, 'Reading', 'then the latest, the one in between skipped');
  m.ask.render(lines[2]);
  eq(m.win.timers.size, 0, 'the same words again: nothing to wait for');
  m.win.advance(1500);
  m.ask.render(lines[2]);
  eq(m.parts.say.textContent, 'Reading', 'still the same');
  m.win.advance(1500);
  m.ask.render(lines[3]);
  eq(m.parts.say.textContent, 'Completed', 'after the gap: at once');
}
{
  // N2: each attempt is announced, even in the same words as the last one; a repeated render alone is said once
  const said = (m) => {
    const log = [];
    const write = m.parts.say.replaceChildren.bind(m.parts.say);
    m.parts.say.replaceChildren = (...kids) => { log.push(kids.join('')); write(...kids); };
    return log;
  };
  const m = mount();
  const log = said(m);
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
  const nlog = said(n);
  const vm = A.fromTask(consoleTask({ status: 'reading' }));
  n.ask.render(vm);
  n.win.advance(5000);
  n.ask.render(vm);
  n.win.advance(5000);
  n.ask.render(A.fromTask(consoleTask({ status: 'reading' })));
  n.win.advance(5000);
  eq(nlog, ['Reading'], 'the same model rendered again with nothing between: said once');
  type(n.parts.field, 'q');
  n.ask.render(vm);
  eq(nlog, ['Reading', 'Reading'], 'after an edit the same words are said again');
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
  eq(m.parts.status.textContent, poll.line, 'the field no longer holds the refused text: the poll shows');
  await refuse();
  type(m.parts.field, 'Ask about it');
  m.ask.render(poll);
  eq(open(), [poll.line, null, false], 'closed by input: the poll shows');
  for (const close of [() => m.ask.clear(), () => m.ask.setDraft('Ask jo@example.org')]) {
    await refuse();
    close();
    m.ask.render(poll);
    eq(open(), [poll.line, null, false], 'closed by clear() and setDraft()');
  }
  await refuse();
  let resolve;
  m.answer(() => new Promise((r) => { resolve = r; }));
  m.parts.form.dispatch('submit');
  m.ask.render(poll);
  eq(open(), [poll.line, null, false], 'closed by a new Send: the poll shows while it is in flight');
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

// ---- 9. no privacy sentence anywhere in the composer (owner decision O27) --------------------------------------------
{
  const quoted = /\("(Up to 2000 characters\.[^"]+)", `index\.html:\d+`\)/.exec(flat(ARCH));
  const pocketSentence = /\("(Your Spark researches the public web[^"]+)", `research-ui\.mjs:\d+`\)/.exec(flat(ARCH));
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
    [['ask-field', m.parts.count.getAttribute('id')], ['ask-btn ask-send', m.parts.why.getAttribute('id')]], 'the field names its count, Send its reason; nothing names a privacy sentence');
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
  eq(rule('.ask-composer .ask-why:empty').display, 'none', 'no reason, no space');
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
  const root = rule('.ask-composer');
  eq([root.container, root.position, root['inset-block-end']], ['composer / inline-size', 'fixed', 'var(--composer-gap-b)'], 'phone: fixed at the bottom, the container');
  ok(/\(`container: composer \/ inline-size`\)/.test(SPEC), '§1.4 names that container');
  ok(/var\(--gutter\) \+ var\(--safe-l\)/.test(root['inset-inline']) && /var\(--safe-r\)/.test(root['inset-inline']), 'phone: 100% - 2G, plus the side insets');
  eq(rule('.ask-composer', ['@media (min-width: 600px)'])['inline-size'], 'min(100% - 2 * var(--gutter), var(--composer-max))', 'tablet and desktop width');
  const sideways = '@media (orientation: landscape) and (max-height: 499.98px) and (max-width: 999.98px)';
  ok(SPEC.includes(sideways.replace('@media ', '')), 'the sideways query is §1.1\'s');
  eq(rule('.ask-composer', [sideways]).position, 'fixed', 'a phone held sideways is a phone');
  eq(rule('.ask-composer', ['@media (min-width: 600px)']).position, 'relative', 'tablet and desktop: under the entity');
  eq(rule(':root.shell-root[data-mode="workspace"] .ask-composer', ['@media (min-width: 600px)']).position, 'sticky', 'Workspace: sticky');
  const gapB = /^\| composer \| bottom gap `([^`]+)`/m.exec(SPEC);
  ok(gapB && gapB[1] === tokens['--composer-gap-b'][0], '§3.4\'s bottom gap is the token');
  const bar = rule('.ask-composer .ask-bar');
  eq([bar['min-block-size'], bar['border-radius']], ['var(--composer-h)', 'var(--composer-radius)'], 'the pill: the height and radius tokens');
  const slots = /two button slots of (\d+) px/.exec(flat(SPEC));
  eq(`${slots[1]}px`, /--control-h:\s*(\d+px)/.exec(read('src/neuroscifi/presence/web/ui.css'))[1], 'slots are the 44 px control height');
  const btn = rule('.ask-composer .ask-btn');
  eq([btn['inline-size'], btn['block-size'], btn['min-block-size']], ['var(--control-h)', 'var(--control-h)', 'var(--control-h)'], '44 px targets');
  const disc = /voice and send (\d+) \(drawn discs (\d+)\)/.exec(flat(SPEC));
  eq(Number(disc[1]) - 2 * parseInt(btn.padding, 10), Number(disc[2]), 'the send disc is drawn at 36 inside 44');
  const field = /\(padding\) = \*\*(\d+) px\*\*/.exec(SPEC);
  eq(rule('.ask-composer .ask-field-wrap')['min-inline-size'], `${field[1]}px`, 'the field keeps 184 px');
  const pad = /2 × (\d+) \(padding\)/.exec(SPEC);
  eq(parseInt(bar['padding-inline'], 10) + parseInt(bar.border, 10), Number(pad[1]), 'the pill\'s padding plus border is 8 px');
  eq(bar['padding-block'], 'calc((var(--composer-h) - var(--control-h) - 2px) / 2)', 'the slots fit the pill\'s height');
  const narrow = /\| `composer` \(`container: composer \/ inline-size`\) \| the composer form \| `([^`]+)`/.exec(SPEC);
  eq(rule('.ask-composer .ask-attach', [`@container composer ${narrow[1]}`]).display, 'none', 'below 360 px attach leaves the pill');
  ok(rule('.ask-composer .ask-attach-more', [`@container composer ${narrow[1]}`]).display.startsWith('inline'), 'and appears inside More');
  eq(rule('.ask-composer .ask-attach-more').display, 'none', 'from 360 px it is only in the pill');
  const grow = /grows to (\d+) lines, at most (\d+svh)/.exec(SPEC);
  const fieldRule = rule('.ask-composer .ask-field');
  ok(fieldRule['max-block-size'].includes(`${grow[1]}lh`) && fieldRule['max-block-size'].includes(grow[2]), 'grows to 6 lines, at most 40svh');
  eq([fieldRule['font-size'], fieldRule['overflow-y']], ['var(--fs-md)', 'auto'], 'never under 16 px, then scrolls');
  const kb = rule(':root.shell-root[data-device="phone"][data-keyboard="open"] .ask-composer');
  const above = /the composer sits (\d+) px above the keyboard/.exec(flat(SPEC));
  ok(kb['inset-block'].includes(`- ${above[1]}px`) && kb['inset-block'].includes('var(--vvh') && kb['inset-block'].includes('var(--vv-top'), 'keyboard open: 8 px above it');
  ok(rule('.ask-composer .ask-bar:focus-within').outline.includes('var(--focus)'), 'the ring goes round the whole pill');
  eq(rule('.ask-composer .ask-btn', ['@media (prefers-reduced-motion: reduce)']).transition, 'none', 'reduced motion');
  ok(rule('.ask-composer .ask-bar', ['@media (forced-colors: active)']).border.includes('CanvasText'), 'forced colours: the pill has a real border');
  ok(rule('.ask-composer .ask-send', ['@media (forced-colors: active)']).border.includes('ButtonText'), 'and the send and voice buttons too');
  ok(rules.some((r) => r.context.includes('@media (prefers-contrast: more)')), 'more contrast');
  ok(!/transition:[^;]*(color|background|inline-size|block-size|width|height|inset)/.test(css), 'no colour or size is animated');
}

Date.now = realNow;
console.log(`ask checks passed (${checks} checks)`);
