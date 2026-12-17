// The composer's words, from real states only (docs/ui/PRESENCE_ARCHITECTURE.md §7.2; ADR-098; plan AD-5). Four pure,
// stateless mappings turn what an app already holds into what the composer says and offers:
//   fromTask(task, {app, workerMissing, workerDown})   the research task row (GET /api/web/tasks/{id}: webcortex/
//                                                      orchestrator.py _public; Pocket's research_get: task_detail)
//   fromSubmit(outcome, {app, workerMissing})          what one submit came back with (console.js submitResearch;
//                                                      Pocket's research_submit and its outbox, research-ui.mjs:874-905)
//   fromOutbox(entries, online, {...})                 Pocket's waiting questions (outbox.mjs rows)
//   fromDraft(text, limits, {app})                     the field's text against the real limits
// A conversation reply (RELATIONAL) is one submit outcome: fromSubmit({kind: 'talk', ...}).
// Each returns a frozen view model; the same input always gives a deep-equal output. No next(), no record of a request,
// no clock, no DOM, no network. Unknown or malformed input gives the honest "cannot tell" model, never a throw.
//
// The line a person reads is today's sentence for that app, word for word (console.js, the console's index.html,
// pocket/web/research-ui.mjs and Pocket's index.html at HEAD; tests/js/ask_check.mjs compares them). `word` is the short
// state word of §7.2 for the entity and the chip. Every word is in TEXT; strings from a server are shown with their
// control and direction-changing characters made spaces (clean()), so they read in the order they are written.
// Not to be confused with composer.mjs, which composes the entity's drawings.
import { agentText } from './agent.mjs';

export const STATES = Object.freeze(['empty', 'drafted', 'submitted', 'queued', 'running', 'awaiting_approval',
  'completed', 'failed', 'paused', 'offline', 'cancelled', 'unknown']);
export const TONES = Object.freeze(['normal', 'warn', 'danger']);
// The actions the composer draws under its line (ask.mjs), and nothing else. 'accept' is the thread's own (LIVING S1):
// an offered hand-off that surfaces by itself (Pocket).
export const ACTIONS = Object.freeze(['open', 'cancel', 'resume', 'run-again', 'continue', 'web-on', 'edit', 'remove',
  'send-now', 'accept', 'pick-up', 'choose', 'discard',     // these three: fromContinuity (V1 P-b, P-d)
  'look-up', 'forget-talk', 'places']);                     // a conversation reply's (RELATIONAL; places: Day 1 package 5)
// The thread (LIVING S1, owner decision LIVING-ANSWERS 3 and 4): at most this many page marks, then "+n"
export const MARKS_MAX = 8;
// The console's 2000 characters (webcortex MAX_OBJECTIVE) inside its 8192-byte body (console/server.py MAX_TEXT_BODY)
// less the 200 bytes the console's askCount kept for the rest of the body (console.js at db49f67; the ask box counts
// now); Pocket's 300 characters and 1024 bytes
// (research-ui.mjs MAX, MAX_BYTES; pocket/server.py).
export const LIMITS = Object.freeze({
  console: Object.freeze({ chars: 2000, bytes: 8192, reserve: 200 }),
  pocket: Object.freeze({ chars: 300, bytes: 1024, reserve: 0 }),
});
// A string from a server longer than this is shown cut (no real producer comes near it: the longest, a task's error,
// is a type name and 500 characters, orchestrator.py).
export const FIELD_MAX = 1000;

export const TEXT = Object.freeze({
  // the word of each state (§7.2 "Word shown"), for the entity and the chip; not the status line
  word: Object.freeze({
    empty: '', drafted: 'Draft', submitted: 'Sending', queued: 'Queued', running: 'Working, step {n} of 4', acting: 'Working',
    awaiting_approval: 'Waiting for you', completed: 'Done', failed: 'Failed', paused: 'Paused',
    offline: 'Offline · waiting to send', cancelled: 'Cancelled', unknown: 'Cannot tell',
    partial: 'Done, partly', waiting: 'Waiting to send', stopped: 'Offline',
  }),
  // both apps: the composer's own controls (RESPONSIVE_SPEC §3.5), the placeholder (owner decision O4) and the two
  // sentences for input that says nothing true. No "Kind of research": the owner's words of 2026-12-04 removed the
  // selector, and every question is sent as the automatic choice.
  both: Object.freeze({
    placeholder: 'Ask anything…', more: 'More', talk: 'Talk', attach: 'Choose files',
    unknown: 'Cannot tell what is happening with this question.',
    unknownSubmit: 'Cannot tell whether the question was sent. It is still in the field.',
    join: '{a} · {b}', cut: '{a}…', listMore: '{a}, {b}', listTwo: '{a} and {b}',
  }),
  console: Object.freeze({
    label: Object.freeze({ field: 'Ask anything', send: 'Send', open: 'Open', review: 'Open the proposal', cancel: 'Cancel',
      resume: 'Resume from checkpoint', 'run-again': 'Run again as a new task', 'web-on': 'Turn on web access',
      disclose: 'Send these details to search providers anyway', 'look-up': 'Look it up', 'forget-talk': 'Forget this',
      places: 'Allowed places' }),
    // console.js TASK_LABELS and taskLabel
    task: Object.freeze({ queued: 'Queued', discovering: 'Discovering', reading: 'Reading', evaluating: 'Evaluating',
      synthesizing: 'Synthesizing', acting: 'Acting', completed: 'Completed', partial: 'Partial', failed: 'Failed',
      cancelled: 'Cancelled', proposed: 'Proposed (awaiting your approval)', memory: 'Answered from memory' }),
    // console.js MODE_LABELS (modeLabel): the kind the server chose, named in the queued line
    mode: Object.freeze({ auto: 'Choose for me', quick_lookup: 'Quick lookup', deep_research: 'Deep research',
      fact_verification: 'Check a claim', comparative: 'Compare options', scientific: 'Scientific literature',
      technical: 'Technical (packages, releases, advisories)', continuous: 'Continuous investigation',
      change_detection: 'What changed', gap_resolution: 'Fill a knowledge gap', act: 'Action', none: '—' }),
    // console.js PRIVATE_KINDS (kindList)
    kind: Object.freeze({ email: 'an e-mail address', phone: 'a phone number', api_key: 'an API key',
      jwt: 'a login token', iban: 'a bank account number (IBAN)', credit_card: 'a card number',
      mac_address: 'a device (MAC) address', ipv4: 'an IP address', ipv6: 'an IP address',
      file_path: 'a file path on this computer', private_term: 'a term you marked private',
      evidence_root: "a name from {agent's} own evidence", root: "a name from {agent's} own evidence",
      mixed_script: 'text that mixes alphabets (a look-alike trick)', other: 'private data ({kind})', none: 'private details' }),
    line: Object.freeze({
      working: 'Working…',
      empty: 'Write a question or objective first.',
      queued: 'Research queued ({mode}): “{objective}”.{read} Its progress and report appear under Report.',
      already: 'Already running — opened the existing task. Its progress and report are under Report.{read}',
      read: ' “{anaphor}” was read as {subject}, from your previous question.',
      history: 'Answered from what {agent} has stored about “{topic}”: no web search was made.',
      refused: 'Nothing was sent. Your question contains {kinds}. Remove personal details such as e-mail addresses, phone numbers or names you marked private, or tick “Send these details to search providers anyway”.',
      refusedEdited: 'Nothing was sent. The question you sent contains {kinds}, and you have changed it since. Send it again when it is ready.',
      refusedOther: 'Nothing was sent. The question “{question}” contains {kinds}. Tick “Send these details to search providers anyway” to send it as written, or ask it again in your own words without them.',
      webOff: 'Web access is off, so nothing was sent. To research, choose “Turn on web access”.',
      allowance: 'Today’s allowance for autonomous research is used up, so this proposal cannot start now. Approve it again tomorrow, or raise the daily allowance with `nsf web config`.',
      writesPaused: 'Writes are paused by regulation ({reason}), so nothing was saved. Free disk space, forget evidence or raise the limit, then try again.',
      http: '{message}',
      busy: 'Your machine is busy with another request. Please try again in a moment.',
      offline: 'Your machine stopped answering. Run `nsf start` on it again and open the link it prints.',
      unexpected: 'Unexpected error in the console page.',
      tooLongChars: '{chars} characters: the limit is {limit}. Shorten the question; nothing is cut off for you.',
      tooLongBytes: 'Too long by {over} bytes. Shorten the question.',
      count: '{chars} of {limit} characters',
      stopping: 'Cancel requested: the run stops before its next network request.',
      noWorker: 'No research worker has picked this task up yet. Is the research service running? Start `neuroscifi-webcortex` (or run `nsf web work`), or restart the console with `--web-worker`.',
      workerDown: 'Your machine has no research worker running, so this task waits. Start `neuroscifi-webcortex` (or run `nsf web work`), or restart the console with `--web-worker`.',
      workerStopped: 'The research worker running this task stopped responding. Cancel it, or resume it once the worker runs again.',
      workerError: 'This research stopped because of an error inside the research worker. Resume it to continue from its last checkpoint; sources already read are reused.',
      actionError: 'This action stopped before it was done. Its report says what was done and what changed.',
      endedEarly: 'This research ended early ({label}).',
      ended: 'This research ended: {reason}.',
      confirmTitle: 'Send private details to search providers?',
      confirmText: 'Your question contains {kinds}. If you continue, the question is sent as written to search providers and to the sites they return, which may log it. This is recorded as your authorisation for this question only.',
      confirmTextOther: 'The question “{question}” contains {kinds}. If you continue, it is sent as written to search providers and to the sites they return, which may log it. This is recorded as your authorisation for this question only.',
      confirmOk: 'Send anyway',
    }),
    // why Send cannot be pressed (console.js syncControls: enable('askBtn', webOn, WEB_OFF_WHY))
    why: Object.freeze({ 'web-off': 'Turn on web access first.' }),
  }),
  pocket: Object.freeze({
    label: Object.freeze({ field: 'Ask anything', send: 'Send', open: 'Open', review: 'Open the proposal', cancel: 'Cancel research',
      continue: 'Continue research', edit: 'Edit', remove: 'Remove', 'send-now': 'Send now', accept: 'Accept hand-off',
      'look-up': 'Look it up', 'forget-talk': 'Forget this' }),
    // research-ui.mjs LABEL
    task: Object.freeze({ queued: 'Queued', discovering: 'Discovering', reading: 'Reading', evaluating: 'Evaluating',
      synthesizing: 'Synthesizing', acting: 'Acting', completed: 'Completed', partial: 'Partial', failed: 'Failed',
      cancelled: 'Cancelled' }),
    // research-ui.mjs PRIVATE_WORDS (Pocket's own check, before anything is sent)
    kind: Object.freeze({ api_key: 'an API key', jwt: 'a login token', email: 'an e-mail address',
      mac_address: 'a device (MAC) address', file_path: 'a file path' }),
    line: Object.freeze({
      sending: 'Sending your question…',
      queued: 'Queued on your machine. Its research worker runs it; this page follows each stage.',
      queuedNoWorker: 'Queued on your machine, but your machine has no research worker running: it waits until your owner starts one.',
      refusedHere: 'Nothing was sent. The question contains {kinds}. Remove personal details and send again.',
      outOfReach: 'Your machine is out of reach, so the question waits on this device. Pocket sends it once your machine answers.',
      unconfirmed: 'Pocket could not confirm your machine\'s reply, so the question waits on this device and is asked again. It is never queued twice.',
      notKept: '{reason} Nothing was stored; the question is still in the field.',
      couldNotKeep: 'Could not keep the question.',
      // fail(): code first, then status (research-ui.mjs:82-103)
      notAvailable: 'Research is not available from your machine.',
      unverified: 'Pocket could not confirm that this reply came from your machine, so nothing from it is shown. Check that this device is on your own network, or pair again.',
      noPin: 'This pairing does not know your machine\'s signing key, so Pocket cannot check its answers. Forget this pairing and pair again with a new code.',
      dailyBudget: 'Your machine\'s daily research budget is used up. Nothing was queued. It renews tomorrow, or the owner can raise it.',
      owned: 'Another of your devices is driving this research right now. Ask it to hand it over.',
      notContinuable: 'Only a cancelled, partial or failed question can be continued.',
      hourly: 'Limit reached: up to 10 questions per hour from your linked devices together. Try again later.',
      refusedBySpark: 'Refused by your machine: the question contains personal details such as an e-mail address, a phone number or a name you marked private. Nothing was stored or searched. Remove personal details and send again.',
      // the same refusal of a question the person has changed since (fix round 1 of ASK-B, C5; the console's M1)
      refusedBySparkEdited: 'Nothing was sent. Your machine refused the question you sent because it contains personal details, and you have changed it since. Send it again when it is ready.',
      paused: 'Your machine has paused new research because its storage needs attention. Nothing was queued. Try again after the owner frees space.',
      rejected: 'Your machine rejected that request. Keep the question within 300 characters and 1024 bytes.',
      pairing: 'Your machine no longer accepts this pairing. Pair again.',
      unreachable: 'Your machine is unreachable. Saved findings stay readable on this device.',
      status: 'Your machine could not do that right now (error {status}). Try again in a moment.',
      // a tap of Send with an empty field, and a question too long to send; the count (fix round 1 of ASK-B, B4 and C8:
      // the console's words win; bytes are named only when the bytes, not the characters, are over; fix round 2, W2: the
      // instruction is said once, on the line, so the count names only the bytes)
      typeFirst: 'Type a question first.',
      shorten: 'Shorten the question to send it.',
      offlineHere: 'This device is offline. Your question will wait here and be sent once your machine answers.',
      count: '{chars} of {limit} characters',
      tooLongBytes: 'Too long by {over} bytes.',
      // stageText()
      cancelling: 'Cancelling…',
      queuedTask: 'Queued · waiting for your machine\'s research worker',
      queuedNoWorkerTask: 'Queued · Your machine has no research worker running',
      step: '{label} · step {n} of 4{spent}',
      spent: ' · {searches} searches, {pages} pages so far',
      // the outbox (drawOutbox, drain, refusedNote)
      draining: 'Sending…',
      waiting: 'Waiting to send',
      waitingQuestion: 'Waiting to send “{question}”',   // the question that waits, named (fix round 1 of ASK-B, C6)
      waitingMore: 'Waiting to send “{question}” and {n} more',   // and how many others wait (fix round 2, L4)
      refusedNote: 'Not sent: your machine rejected it as written (at most 300 characters and 1024 bytes). Edit it or remove it.',
      sentOne: 'Sent a waiting question to your machine.',
      sentMany: 'Sent {n} waiting questions to your machine.',
      goneOne: 'One waiting question had already reached your machine and was removed there since; it was not sent again.',
      goneMany: '{n} waiting questions had already reached your machine and were removed there since; they were not sent again.',
      both: '{a} {b}',
    }),
    // research-ui.mjs NODE_TEXT: a research node's request refused
    node: Object.freeze({
      signature_required: 'Your machine accepts this research node\'s changes only when signed, and this device could not sign. Check the research node section below.',
      signature_invalid: 'Your machine refused this device\'s signature. Ask the owner to enrol this device again.',
      replayed_request: 'Your machine refused a repeated request. Try again.',
      malformed: 'Your machine refused this device\'s signature. Ask the owner to enrol this device again.',
      stale_request: 'Your machine refused the request because this device\'s clock differs from the machine\'s by more than 2 minutes. Correct the clock and try again.',
      node_revoked: 'The owner revoked this device as a research node, and your machine deleted its key. It can still ask and read research; ask the owner to enrol it again to drive research.',
      unknown_node: 'Your machine does not know this device\'s key. Ask the owner to enrol this device again.',
      wrong_family: 'Your machine refused the request: this device\'s key belongs to another pairing.',
      reenrol: 'This device was enrolled as a research node before your machine required signed requests. Enrol it again under “This device as a research node”; the owner confirms the fingerprint on your machine\'s console.',
    }),
    // why Send cannot work: none on Pocket, whose ask box is not shown while it cannot send (not paired, or research off
    // on the Spark; research-ui.mjs layout()), so no state showed the reason (fix round 2, W4)
    why: Object.freeze({}),
  }),
  // The thread (LIVING S1): the ask box's foot while it follows the page's focus task, and its details. Both apps.
  // The stage names are TEXT[app].task's; the stage states are the console's report words (console.js stageList);
  // the counts are Pocket's (stageText's "so far"); the honesty note is the console report's, which said "the stage
  // above" of the five pills that give way to the thread.
  thread: Object.freeze({
    named: '{word} · “{question}”',
    step: '{n} of 4',
    marks: '{n} pages so far', mark: '1 page so far', more: '+{n}',
    details: 'Details', detailsName: 'Details of this research',
    stages: 'Stages', counts: 'So far', asked: 'Asked from', kind: 'Chosen as', budget: 'Budget', question: 'Your question',
    learned: 'Learned',
    done: '{label} (done)', current: '{label} (in progress)', todo: '{label} (not reached)', finished: '{label} (finished)',
    honest: 'The stage is the one the worker reports; nothing is estimated.',
    spent: '{searches} searches, {pages} pages so far', spentSearches: '{searches} searches so far', spentPages: '{pages} pages so far',
    limit: '{used} of {max} {what}', searches: 'searches', pages: 'pages', seconds: 'seconds',
    offered: '“{owner}” offers this research to this device.', another: 'Another device',
  }),
  // a conversation reply (RELATIONAL; dialogue/turn.py): the reply as plain text, then the label that nothing was
  // looked up; "Look it up" sends the same words (or the question the reply offered) as research
  talk: Object.freeze({
    label: 'Conversation; nothing was looked up',
    forgotten: 'Forgotten: that exchange and what was learned from it.',
    forgottenAll: 'Forgotten: our conversations and what was learned from them.',
    forgetTitle: 'Forget this exchange?',
    forgetText: 'What you said, the reply and what was learned from them are forgotten. This cannot be undone.',
    forgetOk: 'Forget',
    // SEC-02: a look-up a reply offered is shown, editable, before it goes; words only earlier talk holds are left out
    lookTitle: 'Look this up on the web?',
    lookText: 'It would send: “{question}”.{left} You can change it in the ask box before you send it.',
    lookLeft: ' Left out, from what you said before: {words}. Type them in if you want them searched.',
    lookOk: 'Put it in the ask box',
    lookDraft: 'Check the question and change it if you want, then press Send.{left}',
    lookSeparator: ', ',
    lookButton: 'Look up “{question}”',
  }),
  // continuity (V1 P-b, P-d): fromContinuity and projectLine below
  continuity: Object.freeze({
    offer: 'Pick up where you stopped: “{objective}” ({status}).', pickUp: 'Pick up',
    card: 'Where you stopped: “{objective}” ({status}).', next: 'Next: {detail}.', nextAnswer: 'Next: your answer to “{question}”.',
    stopped: '“{objective}” stopped before it finished. Kept: {kept}. Nothing restarts by itself.',
    sources: '{n} sources read', source: '1 source read', steps: '{n} steps recorded', step: '1 step recorded',
    nothingKept: 'nothing it had found', continue: 'Continue', continueAction: 'Continue: read the place back first',
    discard: 'Discard', status: Object.freeze({ queued: 'queued', discovering: 'running', reading: 'running', evaluating: 'running',
      synthesizing: 'running', acting: 'running', completed: 'finished', partial: 'stopped part way', failed: 'stopped',
      cancelled: 'cancelled' }),
    project: 'Project: {name}', noProject: 'No project',
    discarded: '“{objective}” was discarded: what it had kept is forgotten.', discardTitle: 'Discard this research?',
    discardText: '“{objective}” and what it kept are forgotten: its sources read and its findings. Nothing restarts. This cannot be undone.',
    goal: 'Goal', constraints: 'Accepted constraints', questions: 'Open questions', approvals: 'Waiting for your approval',
    effects: 'What was done', nextStep: 'Next step', permissions: 'What it may do next', uncertain: 'Not established from the records',
    none: 'None.', notEstablished: 'Not established from the records.', inProject: 'In project {name}.',
    effect: '{outcome}; {check}.', outcome: Object.freeze({ verified: 'done and checked', unverified: 'done, not checked',
      failed: 'failed', refused: 'refused', cancelled: 'cancelled', exhausted: 'stopped at its limit' }),
    check: Object.freeze({ independent: 'checked another way', same_channel: 'checked only by the same tool', none: 'not checked' }),
    field: Object.freeze({ goal: 'goal', accepted_constraints: 'accepted constraints', open_questions: 'open questions',
      evidence_versions: 'sources read', decisions: 'your decisions', pending_approvals: 'pending approvals',
      completed_effects: 'what was done', next_step: 'next step', permissions: 'what it may do next' }),
  }),
});

const STAGES = ['discovering', 'reading', 'evaluating', 'synthesizing'];
// webcortex/types.py RUNNING_STATES: the research stages and an action task's one running status (NERVOUS E4)
const RUNNING = [...STAGES, 'acting'];
const TERMINAL = ['completed', 'partial', 'failed', 'cancelled'];
const WEB_ON_HREF = '#webEnable';
const PLACES_HREF = '#places';            // Day 1 package 5: the console's Allowed places page
// console.js errorBlock: a failure text that reads like code stays under technical detail, never in the line
const TECHNICAL = /[A-Z][A-Za-z]+(Error|Exception)\b|Traceback|\w+_\w+|\.py\b/;
const WRITES_PAUSED = /^(web memory )?writes are paused:\s*/i;
const WEB_OFF = /web access is (disabled|off)/i;
const ALLOWANCE = /allowance is spent/i;
const PRIVATE_DATA = /private data \(([^)]*)\)/i;
// The same rule as workspace.mjs and the artifact store (artifacts/store.py _CONTROL): control and direction-changing
// characters become spaces.
const CONTROL = /[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g;

// A field of the input, only its own (never one from a prototype); an object whose reading throws says nothing.
function own(o, k) {
  try {
    return o !== null && typeof o === 'object' && Object.hasOwn(o, k) ? o[k] : undefined;
  } catch {
    return undefined;
  }
}
const str = (v) => (typeof v === 'string' ? v : '');
const lookup = (table, key) => (typeof key === 'string' && Object.hasOwn(table, key) ? table[key] : undefined);
const fill = (template, values) => agentText(template).replace(/\{(\w+)\}/g, (m, k) => (Object.hasOwn(values, k) ? String(values[k]) : m));
const appOf = (options) => (own(options, 'app') === 'pocket' ? 'pocket' : 'console');

// A string from a server as it may be shown: control and direction-changing characters made spaces, trimmed, at most
// FIELD_MAX characters.
export function clean(value) {
  const text = str(value).replace(CONTROL, ' ').trim();
  const chars = [...text];
  return chars.length > FIELD_MAX ? fill(TEXT.both.cut, { a: chars.slice(0, FIELD_MAX).join('') }) : text;
}
// console.js short(), cut by code point as clean() cuts (never half of an emoji; fix round 3, N7 e): at most n
// characters, the last one an ellipsis
const short = (text, n) => { const chars = [...text]; return chars.length > n ? fill(TEXT.both.cut, { a: chars.slice(0, n - 1).join('') }) : text; };

function deepFreeze(o) {
  for (const v of Object.values(o)) if (v && typeof v === 'object') deepFreeze(v);
  return Object.freeze(o);
}

const control = (shown, enabled) => ({ shown, enabled });
const act = (app, action, extra = {}) => ({ action, label: TEXT[app].label[action], ...extra });

// The one shape every mapping returns. `from` names the mapping; `line` is what the status line shows and announces;
// `override` (with `kinds`) marks the console's privacy refusal that the owner may override; `quote`, when not empty, is
// the part of `line` that is the person's own question, shown as plain text. `controls`: from a task,
// an outcome or the outbox, Send and Talk "may show" (the field's text picks one) and `enabled` is false only while a
// submit is in flight; from a draft, they describe that draft's own text.
// `thread` (LIVING S1): null, or what the thread draws for the task this model is about (threadOf below); `say`: what
// the ask box's polite status region announces (the line, or for a running task its stage and step alone, so a count
// that rises is not announced again).
function model(state, { from, word = TEXT.word[state], line = word, tone = 'normal', step = null, primary = null,
  secondary = null, accepted = false, invalid = false, override = false, kinds = [], count = null, busy = false,
  text = null, quote = '', thread = null, say = null } = {}) {
  return deepFreeze({
    from, state, word, line, say: say ?? line, thread, tone, step, primary, secondary, accepted, invalid, override, kinds: [...kinds], count, quote,
    controls: {
      send: control(text === null ? true : text, !busy && (text === null || (text && !invalid))),
      talk: control(text === null ? true : !text, !busy),
      more: control(true, !busy),
      attach: control(true, !busy),
    },
  });
}

const unknown = (from, line = TEXT.both.unknown) => model('unknown', { from, line, tone: 'warn' });

// console.js kindList: words for the kinds the privacy screen named, in its order, each once
function kindList(kinds, app) {
  const list = (Array.isArray(kinds) ? kinds : []).filter((k) => typeof k === 'string').map(clean).filter(Boolean);
  const words = [...new Set(list.map((k) => { const w = lookup(TEXT[app].kind, k); return w === undefined ? fill(TEXT.console.kind.other, { kind: k.replaceAll('_', ' ') }) : agentText(w); }))];
  if (!words.length) return TEXT.console.kind.none;
  if (words.length === 1) return words[0];
  const head = words.slice(0, -1).reduce((a, b) => fill(TEXT.both.listMore, { a, b }));
  return fill(TEXT.both.listTwo, { a: head, b: words.at(-1) });
}

// The console's confirmation before a disclosure (console.js wireResearch, askDisclose's change): the page's dialog
// shows these words (confirmAction(title, text, okLabel)). `question`: a refused text the field does not hold (the
// page's own question, ask.send): the words then name it, quoted and WHOLE (the line names it cut to 90 characters;
// the dialog has the room and scrolls inside itself), so "anyway" never sends what the person cannot see (ASK-A fix
// round 2, M1; fix round 3, N7 c). Control and direction-changing characters become spaces, as clean() makes them:
// newlines and tabs too, so a question of several lines reads as one line here; it is sent as it was typed, with its
// newlines and tabs (ask.mjs gives onSubmit the text, trimmed at its ends only).
export function disclosure(kinds, question = null) {
  const said = typeof question === 'string' ? question.replace(CONTROL, ' ').trim() : '';
  return Object.freeze({ title: TEXT.console.line.confirmTitle, ok: TEXT.console.line.confirmOk,
    text: said ? fill(TEXT.console.line.confirmTextOther, { kinds: kindList(kinds, 'console'), question: said })
      : fill(TEXT.console.line.confirmText, { kinds: kindList(kinds, 'console') }) });
}

// ---- the task row ------------------------------------------------------------------------------------------------
// options: app, workerMissing, workerDown (as before); for the thread (LIVING S1): followup ({anaphor, subject}: how
// the question that started this task was read, from its submit), existing (true: the submit found this task already
// running), handoff ({owner}: Pocket only, another device offers this research to this one)
export function fromTask(task, options = {}) {
  try {
    return taskModel(task, appOf(options), own(options, 'workerMissing') === true, own(options, 'workerDown') === true, options);
  } catch {
    return unknown('task');
  }
}

function taskModel(t, app, workerMissing, workerDown, options = {}) {
  const vm = taskBase(t, app, workerMissing, workerDown);
  if (vm.state === 'unknown') return vm;
  const thread = threadOf(t, app, vm, options);
  // what the status region says: the step's sentence while a stage runs, else the line; an offered hand-off is said
  // with it the moment it appears ("surfaces by itself", LIVING-ANSWERS 4; fix round 2, minor 8)
  const said = vm.state === 'running' && !thread.note && thread.step ? fill(TEXT.pocket.line.step, { label: thread.word, n: vm.step, spent: '' }) : vm.line;
  const say = [said, thread.offered].filter(Boolean).join(' ');
  return model(vm.state, { ...vm, thread, say });
}

const countOf = (v) => (typeof v === 'number' && Number.isInteger(v) && v >= 0 ? v : null);

// The thread's view of a task (LIVING S1): what the line shows besides the sentence (the step, one mark per page, up to
// MARKS_MAX then "+n"), the sentence itself when it says more than the stage word (note), its own actions (an offered
// hand-off), and the details: the stages, the counts, who asked, the kind and why it
// was chosen, the budget, how the question was read. Only what the task row really holds; a field a source does not
// send (Pocket sends no origin, choice or budget) is left out, never guessed.
function threadOf(t, app, vm, options) {
  const T = TEXT.thread;
  const status = own(t, 'status');
  const finished = TERMINAL.includes(status);
  const labels = TEXT[app].task;
  const word = own(t, 'proposed') === true && !finished ? TEXT.console.task.proposed : labels[status];
  const usage = own(t, app === 'pocket' ? 'spent' : 'usage');
  const pages = countOf(own(usage, 'pages'));
  const searches = countOf(own(usage, app === 'pocket' ? 'searches' : 'queries'));
  // the sentence says more than the stage word: cancelling, no worker, the worker stopped, a proposal, an ending with
  // its reason, the submit's own sentence; a running stage's line (Pocket's step and counts) is the step and the marks
  const plain = vm.state === 'running' && !own(t, 'cancel_requested');
  const note = plain || vm.line === word ? '' : vm.line;
  const actions = [];
  const handoff = own(options, 'handoff');
  let offered = '';
  if (app === 'pocket' && handoff && typeof handoff === 'object') {
    actions.push(act('pocket', 'accept'));
    offered = fill(T.offered, { owner: clean(own(handoff, 'owner')) || T.another });
  }
  const sections = [];
  const done = new Set((Array.isArray(own(t, 'stages_done')) ? own(t, 'stages_done') : []).filter((s) => typeof s === 'string'));
  const stages = STAGES.map((key) => {
    const state = done.has(key) ? 'done' : status === key ? 'current' : 'todo';
    return { state, text: fill(T[state], { label: labels[key] }) };
  });
  stages.push(finished ? { state: 'finished', text: fill(T.finished, { label: labels[status] }) }
    : { state: 'todo', text: fill(T.todo, { label: labels.completed }) });
  // an action task has no research stages (NERVOUS 10.2): the list is left out, never shown as stages not reached
  if (own(t, 'mode') !== 'act') sections.push({ title: T.stages, items: [...stages, { state: 'note', text: T.honest }] });
  if (searches !== null || pages !== null) {
    // only the counts the task reports: an unknown count is left out, never shown as 0 (fix round 2, minor 5)
    const spent = searches !== null && pages !== null ? fill(T.spent, { searches, pages })
      : searches !== null ? fill(T.spentSearches, { searches }) : fill(T.spentPages, { pages });
    sections.push({ title: T.counts, items: [{ state: 'note', text: spent }] });
  }
  const origin = clean(own(t, 'origin_label'));
  if (origin) sections.push({ title: T.asked, items: [{ state: 'note', text: origin }] });
  const mode = own(t, 'mode');
  if (app === 'console' && typeof mode === 'string' && mode) {
    // the kind, and why it was chosen in the task's own recorded words (owner decision KIND-AUTO: a shown kind says why)
    const choice = own(t, 'choice');
    const why = [clean(own(choice, 'because_words')), clean(own(choice, 'fallback_words'))].filter(Boolean);
    sections.push({ title: T.kind, items: [{ state: 'note', text: lookup(TEXT.console.mode, mode) ?? clean(mode) },
      ...why.map((text) => ({ state: 'why', text }))] });
  }
  const budget = own(t, 'budget');
  if (app === 'console' && budget && typeof budget === 'object') {
    const items = [['queries', 'max_queries', T.searches], ['pages', 'max_pages', T.pages], ['seconds', 'max_seconds', T.seconds]]
      .map(([u, m, what]) => {
        const max = own(budget, m), used = own(usage, u);
        // a limit whose use the task does not report is left out, never "0 of N" (fix round 2, minor 5)
        if (typeof max !== 'number' || !Number.isFinite(max) || typeof used !== 'number' || !Number.isFinite(used)) return null;
        return { state: 'note', text: fill(T.limit, { used: Math.round(used), max: Math.round(max), what }) };
      }).filter(Boolean);
    if (items.length) sections.push({ title: T.budget, items });
  }
  const read = [];
  const followup = own(options, 'followup');
  if (followup && typeof followup === 'object') {
    read.push(fill(TEXT.console.line.read, { anaphor: clean(own(followup, 'anaphor')), subject: clean(own(followup, 'subject')) }).trim());
  }
  if (own(options, 'existing') === true) read.push(fill(TEXT.console.line.already, { read: '' }).trim());
  if (read.length) sections.push({ title: T.question, items: read.map((text) => ({ state: 'note', text })) });
  return sentences({
    id: clean(own(t, 'id')) || null, status: own(t, 'proposed') === true && !finished ? 'proposed' : status, word,
    // Pocket's line says the stage word whoever the entity shows (owner decision LIVING-ANSWERS 4: "one stage line on
    // Pocket, by the ask box"); the console's leaves it to the entity when the entity shows this task (answer 3)
    question: short(clean(own(t, 'objective')), 60), step: vm.step, note, offered, keepWord: app === 'pocket',
    // the marks show progress while it runs; once it has ended they would repeat its counts (Details) (G9)
    pages, marks: pages === null || finished ? 0 : Math.min(pages, MARKS_MAX), more: pages === null || finished ? 0 : Math.max(0, pages - MARKS_MAX),
    actions, sections,
  });
}

// The thread's words, ready to draw (ask.mjs picks one sentence by whether the entity's lead task is this one):
// quiet, when the entity shows this task: a running stage is the entity's word, so only what the line adds (the note, an
// offered hand-off); any other state (queued, a proposal, an ending) keeps its own word, which the entity's does not
// name as precisely; named, when the entity shows another task or none: the stage word, or the note, with the question
// it belongs to. The step ("2 of 4"), the marks' accessible name and the "+n" after the marks.
function sentences(th) {
  const T = TEXT.thread;
  const quiet = [th.note || (th.step && !th.keepWord ? '' : th.word), th.offered].filter(Boolean).join(' ');
  const base = th.note || th.word || '';
  const said = th.question && base && !base.includes(th.question) ? fill(T.named, { word: base, question: th.question }) : base;
  return { ...th, quiet, named: [said, th.offered].filter(Boolean).join(' '),
    stepText: th.step ? fill(T.step, { n: th.step }) : '',
    marksLabel: th.pages ? (th.pages === 1 ? T.mark : fill(T.marks, { n: th.pages })) : '',
    moreText: th.more ? fill(T.more, { n: th.more }) : '' };
}

function taskBase(t, app, workerMissing, workerDown) {
  if (t === null || typeof t !== 'object' || Array.isArray(t)) return unknown('task');
  const status = own(t, 'status');
  const at = STAGES.indexOf(status);
  if (status !== 'queued' && !RUNNING.includes(status) && !TERMINAL.includes(status)) return unknown('task');
  const proposed = own(t, 'proposed') === true;
  const cancelRequested = Boolean(own(t, 'cancel_requested'));
  const finished = TERMINAL.includes(status);
  const active = !finished && !proposed;
  const stopping = cancelRequested && active;
  const labels = TEXT[app].task;
  // a proposal waiting for the person is decided on its report page: the one button says where it leads (the
  // conversation bubble, transcript plan package A)
  const open = proposed && !finished ? act(app, 'open', { label: TEXT[app].label.review }) : act(app, 'open');
  const cancel = active && !cancelRequested ? act(app, 'cancel') : null;
  const again = !finished ? null : app === 'pocket' ? (status === 'completed' ? null : act(app, 'continue'))
    : status === 'failed' ? act(app, 'resume') : status === 'completed' ? null : act(app, 'run-again');
  const line = app === 'pocket' ? pocketLine(t, status, at, workerMissing) : consoleLine(t, status, at, stopping, proposed, workerMissing, workerDown);
  const base = { from: 'task', line, primary: open, secondary: cancel ?? again };
  if (proposed && !finished) return model('awaiting_approval', { ...base, tone: 'warn' });
  if (status === 'queued') return model('queued', { ...base, tone: workerMissing && !stopping ? 'warn' : 'normal' });
  if (status === 'acting') {     // an action task has no research stages: no step, its own word
    if (own(t, 'worker_alive') === false) return model('paused', { ...base, tone: 'warn' });
    return model('running', { ...base, word: TEXT.word.acting });
  }
  if (at >= 0) {
    if (own(t, 'worker_alive') === false) return model('paused', { ...base, tone: 'warn' });
    return model('running', { ...base, word: fill(TEXT.word.running, { n: at + 1 }), step: at + 1 });
  }
  if (status === 'completed') return model('completed', base);
  if (status === 'partial') return model('completed', { ...base, word: TEXT.word.partial, tone: 'warn' });
  if (status === 'failed') return model('failed', { ...base, tone: 'danger' });
  return model('cancelled', base);
}

// console.js renderReport: the task's label (taskLabel), and the one message the report shows for it
function consoleLine(t, status, at, stopping, proposed, workerMissing, workerDown) {
  const L = TEXT.console.line;
  const label = TEXT.console.task[status];
  if (proposed && !TERMINAL.includes(status)) return TEXT.console.task.proposed;
  if (stopping) return L.stopping;
  if (status === 'queued') return workerMissing ? (workerDown ? L.workerDown : L.noWorker) : label;
  if (RUNNING.includes(status)) return own(t, 'worker_alive') === false ? L.workerStopped : label;
  const error = clean(own(t, 'error'));
  if (status === 'completed') {
    const memory = own(own(own(t, 'result'), 'memory'), 'answered_from_memory') === true;
    return memory ? fill(TEXT.both.join, { a: label, b: TEXT.console.task.memory }) : label;
  }
  if (!error) return label;
  if (status === 'failed') return own(t, 'mode') === 'act' ? L.actionError : L.workerError;   // DAY1-L06
  if (TECHNICAL.test(error)) return fill(L.endedEarly, { label: label.toLowerCase() });
  return fill(L.ended, { reason: error.replace(/\.$/, '') });
}

// research-ui.mjs stageText
function pocketLine(t, status, at, workerMissing) {
  const L = TEXT.pocket.line;
  if (Boolean(own(t, 'cancel_requested')) && !TERMINAL.includes(status)) return L.cancelling;
  if (status === 'queued') return workerMissing ? L.queuedNoWorkerTask : L.queuedTask;
  if (at < 0) return TEXT.pocket.task[status];
  const s = own(t, 'spent');
  const searches = own(s, 'searches'), pages = own(s, 'pages');
  const count = (v) => typeof v === 'number' && Number.isFinite(v);
  const spent = count(searches) && (searches || (count(pages) && pages))
    ? fill(L.spent, { searches, pages: count(pages) ? pages : 0 }) : '';
  return fill(L.step, { label: TEXT.pocket.task[status], n: at + 1, spent });
}

// ---- one submit's outcome ----------------------------------------------------------------------------------------
// outcome: {kind:'sending'} while the request is in flight (the composer's own), or what came back:
//   {kind:'task', task}                       accepted: the task row (console), {id} or {id, replayed} (Pocket)
//   {kind:'history', topic, ...}              answered from the stored record (console/server.py _web_submit)
//   {kind:'clarify', clarify | text}          the server asks which subject a follow-up means
//   {kind:'talk', said, look_up, turn, asked} conversation answered (dialogue/turn.py): `said` as plain text with the
//                                             label; "Look it up" (the offered question, else `asked`, the words sent)
//                                             and "Forget this" (the exchange `turn`; not with `read_only`: a
//                                             device that follows the owner read-only forgets nothing of theirs)
//   {kind:'look_up', question, left_out}      "yes" to an offered look-up: its question is put in the ask box to be
//                                             checked first (SEC-02); `left_out`, the words left out of it
//   {kind:'forgotten', all}                   that exchange was forgotten, or (all: true) every conversation
//   {kind:'refused', kinds}                   the privacy screen found private data; nothing was sent. The console's
//                                             ask box adds `question` (the refused text is the page's own, ask.send:
//                                             the line names it) or `edited: true` (the person changed the field while
//                                             it was in flight: no "send anyway", the field is not marked)
//   {kind:'web-off'}                          409 "web access is disabled" (console) / 404 research off (Pocket)
//   {kind:'error', status, message, code}     any other refusal: the console's in its own words (errorText), Pocket's
//                                             by code and status (fail(); its transport message is never shown)
//   {kind:'thrown'}                           the page's submit threw something that is not a server's answer
//   {kind:'offline'}                          the console's server stopped answering (request(): fetch failed)
//   {kind:'offline', kept, unverified, message}   Pocket: out of reach (or an unconfirmed reply); kept: true when the
//                                             question waits in the outbox (the field empties), else `message` says why not
//   {kind:'empty'} | {kind:'too-long', chars, limit} | {kind:'too-long', bytes, limit}   stopped before sending
export function fromSubmit(outcome, options = {}) {
  const app = appOf(options);
  try {
    return submitModel(outcome, app, own(options, 'workerMissing') === true);
  } catch {
    return unknown('submit', TEXT.both.unknownSubmit);
  }
}

function submitModel(o, app, workerMissing) {
  const L = TEXT[app].line;
  const say = (state, line, extra = {}) => model(state, { from: 'submit', line, ...extra });
  if (o === null || typeof o !== 'object' || Array.isArray(o)) return unknown('submit', TEXT.both.unknownSubmit);
  const kind = own(o, 'kind');
  if (kind === 'sending') return say('submitted', app === 'pocket' ? L.sending : L.working, { busy: true });
  if (kind === 'task') return taskOutcome(own(o, 'task'), app, workerMissing);
  if (kind === 'history' && app === 'console') {
    const topic = clean(own(o, 'topic'));
    if (!topic) return unknown('submit', TEXT.both.unknownSubmit);
    return say('completed', fill(L.history, { topic: short(topic, 60) }), { accepted: true });
  }
  if (kind === 'clarify') {
    const question = clean(own(o, 'clarify') ?? own(o, 'text'));
    if (!question) return unknown('submit', TEXT.both.unknownSubmit);
    return say('drafted', question, { tone: 'warn' });
  }
  if (kind === 'talk') {
    // the whole reply (the server keeps at most 20000 characters), its control characters made spaces as clean()'s
    const said = str(own(o, 'said')).replace(CONTROL, ' ').trim(), question = clean(own(o, 'look_up'));   // N1: no offer from the server, no button (never the message itself)
    const turn = own(o, 'read_only') === true ? null : own(o, 'turn');
    // Day 1 package 5: a request to act with no folder allowed yet leads to the page that allows one (the console's
    // only), in place of a look-up: a request to act is never sent as research (SEC-01)
    const link = own(o, 'link'), places = app === 'console' && link !== null && typeof link === 'object' && link.href === PLACES_HREF;
    if (!said) return unknown('submit', TEXT.both.unknownSubmit);
    const primary = places ? act(app, 'places', { href: PLACES_HREF }) : question ? act(app, 'look-up', { question, leftOut: words_(own(o, 'left_out')),     // SEC-01: the button
      label: fill(TEXT.talk.lookButton, { question: short(question, 80) }) }) : null;           // says what it sends
    const secondary = typeof turn === 'string' && turn ? act(app, 'forget-talk', { turn }) : null;
    // Day 1 package 8: a learning applied to this reply is one plain line in its details only (nothing pushed)
    const applied = listOf(own(o, 'applied')).map(clean).filter(Boolean).slice(0, 3);
    const thread = applied.length ? sentences({ id: null, question: '', word: '', note: '', actions: [primary, secondary].filter(Boolean),
      sections: [{ title: TEXT.thread.learned, items: applied.map((text) => ({ state: 'note', text })) }], pages: null, marks: 0, more: 0 }) : undefined;
    // quote: the reply is the model's own words, drawn as plain text (no `code` spans; ask.mjs write())
    return say('completed', fill(TEXT.both.join, { a: said, b: TEXT.talk.label }), { word: '', accepted: true, quote: said,
      primary, secondary, ...(thread ? { thread } : {}) });
  }
  if (kind === 'look_up') {
    return say('drafted', fill(TEXT.talk.lookDraft, { left: lookLeftLine(own(o, 'left_out')) }), { word: '' });
  }
  if (kind === 'forgotten') return say('completed', own(o, 'all') === true ? TEXT.talk.forgottenAll : TEXT.talk.forgotten, { word: '' });
  if (kind === 'refused') return refusal(own(o, 'kinds'), app, own(o, 'question'), own(o, 'edited') === true);
  if (kind === 'web-off') return webOff(app);
  if (kind === 'continuity') return fromContinuity(own(o, 'answer'), { app });
  if (kind === 'error') {
    return app === 'pocket' ? pocketError(own(o, 'status'), own(o, 'code'), own(o, 'edited') === true, own(o, 'said'))
      : consoleError(own(o, 'status'), own(o, 'message'));
  }
  if (kind === 'thrown') return app === 'console' ? say('failed', L.unexpected, { tone: 'danger' }) : unknown('submit', TEXT.both.unknownSubmit);
  if (kind === 'offline') {
    if (app === 'console') return say('offline', L.offline, { word: TEXT.word.stopped, tone: 'warn' });
    if (own(o, 'kept') === true) {
      return say('offline', own(o, 'unverified') === true ? L.unconfirmed : L.outOfReach, { tone: 'warn', accepted: true });
    }
    const why = clean(own(o, 'message')) || L.couldNotKeep;
    return say('failed', fill(L.notKept, { reason: why }), { tone: 'warn' });
  }
  if (kind === 'empty') return say('empty', app === 'pocket' ? L.typeFirst : L.empty, { tone: 'warn' });
  if (kind === 'too-long') return tooLong(own(o, 'chars'), own(o, 'bytes'), own(o, 'limit'), app);
  return unknown('submit', TEXT.both.unknownSubmit);
}

// the words a look-up left out (SEC-02), listed in plain text: '' when none
export function leftOut(words) {
  return words_(words).join(TEXT.talk.lookSeparator);
}
const words_ = (words) => (Array.isArray(words) ? words : []).filter((w) => typeof w === 'string').map(clean).filter(Boolean);
// the look-up's words left out, as the line words them
export function lookLeftLine(words) {
  const left = leftOut(words);
  return left ? fill(TEXT.talk.lookLeft, { words: left }) : '';
}

function taskOutcome(task, app, workerMissing) {
  if (task === null || typeof task !== 'object' || typeof own(task, 'id') !== 'string' || !own(task, 'id')) {
    return unknown('submit', TEXT.both.unknownSubmit);
  }
  if (app === 'pocket') {
    // research_submit answers {id} (201) or {id, replayed} (200); Pocket says the same for both (research-ui.mjs:886-889)
    const seen = own(task, 'status') === undefined ? null : taskModel(task, 'pocket', workerMissing, false);
    if (seen && seen.state === 'unknown') return unknown('submit', TEXT.both.unknownSubmit);
    const L = TEXT.pocket.line;
    const line = workerMissing ? L.queuedNoWorker : L.queued;
    const row = seen ?? taskModel({ id: own(task, 'id'), status: 'queued' }, 'pocket', workerMissing, false);
    // the task's Cancel from the moment it is sent, as on the console: since LIVING S1 the card's Cancel is gone and
    // the thread's is the only one (owner decision LIVING-ANSWERS 4)
    return model(seen ? seen.state : 'queued', { from: 'submit',
      word: seen ? seen.word : TEXT.word.queued, line,
      tone: workerMissing ? 'warn' : 'normal', primary: act('pocket', 'open'), secondary: row.secondary, accepted: true,
      thread: sentences({ ...row.thread, note: line }) });
  }
  const seen = taskModel(task, 'console', false, false);
  if (seen.state === 'unknown') return unknown('submit', TEXT.both.unknownSubmit);
  const L = TEXT.console.line;
  const followup = own(task, 'resolved_followup');
  const anaphor = clean(own(followup, 'anaphor')), subject = clean(own(followup, 'subject'));
  const read = followup && typeof followup === 'object' ? fill(L.read, { anaphor, subject }) : '';
  const again = own(task, 'deduplicated') === true || own(task, 'existing') === true;
  const mode = own(task, 'mode');
  const modeWord = lookup(TEXT.console.mode, mode) ?? (typeof mode === 'string' ? clean(mode) : TEXT.console.mode.none);
  const line = again ? fill(L.already, { read })
    : fill(L.queued, { mode: modeWord, objective: short(clean(own(task, 'objective')), 90), read });
  // the thread holds how the question was read and that it was already running, for as long as it follows the task
  const thread = taskModel(task, 'console', false, false, { followup: followup && typeof followup === 'object' ? followup : null, existing: again }).thread;
  return model(seen.state, { from: 'submit', word: seen.word, line, tone: 'normal', step: seen.step, primary: seen.primary,
    secondary: seen.secondary, accepted: true, thread: sentences({ ...thread, note: line }) });
}

function refusal(kinds, app, question = null, edited = false) {
  if (app === 'pocket') {
    // Pocket's own check before sending (research-ui.mjs:878-883): no override, a draft to edit
    return model('drafted', { from: 'submit', line: fill(TEXT.pocket.line.refusedHere, { kinds: kindList(kinds, 'pocket') }),
      tone: 'warn', invalid: true });
  }
  // console: only the owner's tick of "send these details anyway", after its confirmation, sends it again (ask.mjs).
  // Every console refusal offers it: _web_submit refuses only a send without authorization (console/server.py:534-535),
  // and the console's composer always has the box (mountAsk requires its confirm).
  const list = (Array.isArray(kinds) ? kinds : []).filter((k) => typeof k === 'string').map(clean).filter(Boolean);
  const said = kindList(list, 'console');
  // the field was edited while the question was in flight: the refused text is gone from the screen, so there is no
  // "send anyway" (it would send what the person removed) and the field, which holds other text, is not marked
  if (edited) return model('drafted', { from: 'submit', line: fill(TEXT.console.line.refusedEdited, { kinds: said }), tone: 'warn' });
  const asked = typeof question === 'string' ? short(clean(question), 90) : '';
  if (asked) {
    // quote: the person's own characters inside the line, shown as plain text (no `code` span; fix round 3, N7 d)
    return model('awaiting_approval', { from: 'submit', line: fill(TEXT.console.line.refusedOther, { kinds: said, question: asked }),
      tone: 'warn', override: true, kinds: list, quote: asked });
  }
  return model('awaiting_approval', { from: 'submit', line: fill(TEXT.console.line.refused, { kinds: said }),
    tone: 'warn', invalid: true, override: true, kinds: list });
}

function webOff(app) {
  return app === 'pocket'
    ? model('failed', { from: 'submit', line: TEXT.pocket.line.notAvailable, tone: 'warn' })
    : model('failed', { from: 'submit', line: TEXT.console.line.webOff, tone: 'warn',
      primary: act('console', 'web-on', { href: WEB_ON_HREF }) });
}

const statusOk = (s) => typeof s === 'number' && Number.isInteger(s) && s >= 0 && s <= 599;

// console.js errorText (and the privacy refusal that submitResearch reads from a 400 first)
function consoleError(status, message) {
  if (!statusOk(status)) return unknown('submit', TEXT.both.unknownSubmit);
  const L = TEXT.console.line;
  const said = clean(message);
  const failed = (line, tone = 'danger') => model('failed', { from: 'submit', line, tone });
  const found = status === 400 ? PRIVATE_DATA.exec(str(message)) : null;
  if (found) return refusal(found[1].split(',').map((k) => k.trim()).filter(Boolean), 'console');
  if (status === 409 && WEB_OFF.test(str(message))) return webOff('console');
  if (status === 409 && ALLOWANCE.test(str(message))) return failed(L.allowance, 'warn');
  if (status === 507) {
    return model('paused', { from: 'submit', line: fill(L.writesPaused, { reason: clean(str(message).replace(WRITES_PAUSED, '')) }), tone: 'warn' });
  }
  if (status === 0) return model('offline', { from: 'submit', word: TEXT.word.stopped, line: said || L.offline, tone: 'warn' });
  if (status === 503) return failed(L.busy, 'warn');     // the instance is busy (OPS-27): plain words, never the API's
  return failed(fill(L.http, { message: said, status }).trim(), status >= 500 ? 'danger' : 'warn');
}

// research-ui.mjs fail(): the code first, then the status; the message ("Spark returned N") is never shown
function pocketError(status, code, edited = false, said = null) {
  if (!statusOk(status)) return unknown('submit', TEXT.both.unknownSubmit);
  const L = TEXT.pocket.line;
  const failed = (line, state = 'failed', extra = {}) => model(state, { from: 'submit', line, tone: status >= 500 ? 'danger' : 'warn', ...extra });
  if (code === 'not_paired') return failed('');     // the pairing was dropped here; the page already says why (fail())
  if (status === 404) return webOff('pocket');
  if (code === 'unverified') return failed(L.unverified);
  if (code === 'no_pin') return failed(L.noPin);
  const node = lookup(TEXT.pocket.node, code);
  if (node) return failed(node);
  if (code === 'daily_budget') return failed(L.dailyBudget);
  if (code === 'owned') return failed(L.owned);
  if (code === 'not_continuable') return failed(L.notContinuable);
  if (status === 429) return failed(L.hourly);
  // a field changed since the question left is not marked: it no longer holds what was refused (C5)
  if (code === 'private_data') return edited ? failed(L.refusedBySparkEdited, 'drafted') : failed(L.refusedBySpark, 'drafted', { invalid: true });
  if (status === 507) return failed(L.paused, 'paused', { tone: 'warn' });
  // the model could not answer: its plain words and the line of where to turn (dialogue/danger_help.py, text F)
  if (code === 'no_answer' && clean(said)) return failed(clean(said));
  if (status === 400) return failed(L.rejected);
  if (status === 403) return failed(L.pairing);
  if (status === 0) return failed(L.unreachable, 'offline', { word: TEXT.word.stopped });
  return failed(fill(L.status, { status }));
}

function tooLong(chars, bytes, limit, app) {
  const whole = (v) => typeof v === 'number' && Number.isInteger(v) && v >= 0;
  if (!whole(limit)) return unknown('submit', TEXT.both.unknownSubmit);
  const over = (whole(chars) && chars > limit) || (whole(bytes) && bytes > limit);
  if (!over) return unknown('submit', TEXT.both.unknownSubmit);
  const L = TEXT[app].line;
  const line = app === 'pocket' ? L.shorten
    : whole(chars) && chars > limit ? fill(L.tooLongChars, { chars, limit }) : fill(L.tooLongBytes, { over: bytes - limit });
  return model('drafted', { from: 'submit', line, tone: 'danger', invalid: true });
}

// ---- Pocket's outbox ---------------------------------------------------------------------------------------------
// entries: the rows research-ui.mjs keeps (outbox.mjs entry(): {id, created, keep, outbox: {objective, state, note,
// spark, tries, mode?}}); online: navigator.onLine (false: offline); draining: research-ui.mjs `draining`; heldBy:
// research-ui.mjs `heldBy` ('network' | 'spark' | null); sent, gone: drain()'s counts of its last round.
export function fromOutbox(entries, online, options = {}) {
  try {
    return outboxModel(entries, online, options);
  } catch {
    return unknown('outbox');
  }
}

function outboxModel(entries, online, options) {
  if (!Array.isArray(entries)) return unknown('outbox');
  const L = TEXT.pocket.line;
  const count = (v) => (typeof v === 'number' && Number.isInteger(v) && v > 0 ? v : 0);
  const heldBy = own(options, 'heldBy');
  const rows = entries.map((r) => own(r, 'outbox'))
    .filter((q) => typeof own(q, 'objective') === 'string' && ['waiting', 'refused'].includes(own(q, 'state')));
  if (entries.length && !rows.length) return unknown('outbox');
  const refused = rows.filter((q) => own(q, 'state') === 'refused');
  const waiting = rows.filter((q) => own(q, 'state') === 'waiting');
  if (own(options, 'draining') === true && waiting.length) return model('submitted', { from: 'outbox', line: L.draining });
  if (refused.length) {
    return model('failed', { from: 'outbox', line: clean(own(refused[0], 'note')) || L.refusedNote, tone: 'warn',
      primary: act('pocket', 'edit'), secondary: act('pocket', 'remove') });
  }
  if (waiting.length) {
    // drawOutbox: "Waiting to send", naming the question that waits, the latest (the field no longer holds it; C6),
    // and how many others wait with it (L4), with the latest try's note (laterNote)
    const note = clean(own(waiting.at(-1), 'note'));
    const asked = short(clean(own(waiting.at(-1), 'objective')), 90);
    const others = waiting.length - 1;
    const named = !asked ? L.waiting : others ? fill(L.waitingMore, { question: asked, n: others }) : fill(L.waitingQuestion, { question: asked });
    const line = note ? fill(TEXT.both.join, { a: named, b: note }) : named;
    const send = act('pocket', 'send-now');
    if (heldBy === 'spark') return model('paused', { from: 'outbox', line, tone: 'warn', primary: send, quote: asked });
    const off = online === false || heldBy === 'network';
    return model('offline', { from: 'outbox', word: off ? TEXT.word.offline : TEXT.word.waiting, line, tone: off ? 'warn' : 'normal',
      primary: send, quote: asked });
  }
  const sent = count(own(options, 'sent'));
  const gone = count(own(options, 'gone'));
  const said = [sent === 1 ? L.sentOne : sent ? fill(L.sentMany, { n: sent }) : '',
    gone === 1 ? L.goneOne : gone ? fill(L.goneMany, { n: gone }) : ''].filter(Boolean);
  return model('empty', { from: 'outbox', line: said.length === 2 ? fill(L.both, { a: said[0], b: said[1] }) : said[0] ?? '' });
}

// ---- the draft ---------------------------------------------------------------------------------------------------
// limits: LIMITS.console or LIMITS.pocket; app: whose count. Pocket's body is {objective} (no kind of research is chosen
// any more, so none is sent); the console counts as its askCount did (console.js at db49f67), with 'technical'. count.near: the text has reached
// NEAR of a limit (characters or bytes), from where the composer shows the count (ASK-A D5).
export const NEAR = 0.8;
export function fromDraft(text, limits, options = {}) {
  try {
    return draftModel(text, limits, appOf(options));
  } catch {
    return unknown('draft');
  }
}

function draftModel(text, limits, app) {
  const whole = (v) => typeof v === 'number' && Number.isInteger(v) && v > 0;
  const chars = own(limits, 'chars'), bytes = own(limits, 'bytes'), reserve = own(limits, 'reserve') ?? 0;
  if (typeof text !== 'string' || !whole(chars) || !whole(bytes) || !Number.isInteger(reserve) || reserve < 0 || reserve >= bytes) {
    return model('unknown', { from: 'draft', line: TEXT.both.unknown, tone: 'warn', text: false, invalid: true });
  }
  const n = [...text].length;
  const hasText = text.trim() !== '';
  // the body each app counts: the console's {objective: text, mode: 'technical'} (askCount at db49f67); Pocket's body() {objective}
  const body = app === 'pocket' ? { objective: text.trim() } : { objective: text, mode: 'technical' };
  const size = new TextEncoder().encode(JSON.stringify(body)).length;
  const room = bytes - reserve;
  const overChars = n > chars, overBytes = size > room;
  const over = overChars || overBytes;
  let line = hasText ? TEXT.word.drafted : '';
  let counted;
  if (app === 'pocket') {
    // the console's count; the bytes only when they, not the characters, are over (B4)
    counted = overBytes && !overChars ? fill(TEXT.pocket.line.tooLongBytes, { over: size - room })
      : fill(TEXT.pocket.line.count, { chars: n, limit: chars });
    if (over) line = TEXT.pocket.line.shorten;
  } else {
    const L = TEXT.console.line;
    if (overChars) line = fill(L.tooLongChars, { chars: n, limit: chars });
    else if (overBytes) line = fill(L.tooLongBytes, { over: size - room });
    counted = over ? line : n ? fill(L.count, { chars: n, limit: chars }) : '';
  }
  const near = over || n >= NEAR * chars || size >= NEAR * room;
  const count = { chars: n, bytes: size, over, near, text: counted };
  if (!hasText) return model('empty', { from: 'draft', line, count, text: false });
  return model('drafted', { from: 'draft', line, tone: over ? 'danger' : 'normal', invalid: over, count, text: true });
}

// ---- continuity (V1 P-b, P-d): the resume resolver's answers ----------------------------------------------------------
// fromContinuity(answer, {app, offer}): what the line says for an answer of webcortex/resume.py (submit's kinds resume,
// what_changed, which_task, which_project, project; GET /api/web/resume and Pocket's research_resume):
//   offer: true    on load or return: ONE continuation from the card, "Pick up" (the card is shown when chosen)
//   a card         where the work stopped, its next step in the server's own words, and the card in Details: goal,
//                  accepted constraints, open questions, pending approvals, completed effects, next step, what it may
//                  do next (the permissions' sentence); a field the
//                  records cannot establish (card.uncertain) is said to be not established, never filled. A stopped task
//                  says what was kept and offers to continue it (`continue`) and, for an action cut off midway, to
//                  discard it (`discard`): both go through the owner's existing requests; nothing restarts by itself.
//   which_task     the server's one question, one `choose` per candidate (`task` its id)
//   which_project, project, a card of nothing   the server's sentence
// The what-changed fields and the calculation are drawn by answer-frame.mjs into the page's part of the details.
export const CONTINUITY_TEXT = TEXT.continuity;
const C = CONTINUITY_TEXT;
const STOPPED = ['partial', 'failed', 'cancelled'];
const listOf = (v) => (Array.isArray(v) ? v : []);

// the line's words for the active project (V1 K3: plain text beside the line, never a second field)
export function projectLine(project) {
  const name = clean(project);
  return name ? fill(C.project, { name: short(name, 60) }) : C.noProject;
}

// The console's confirmation before an interrupted research is discarded (ask-console.mjs: the owner's forget of it,
// POST /api/web/tasks/<id>/discard): the page's dialog shows these words (confirmAction(title, text, okLabel))
export function discardConfirm(objective) {
  return Object.freeze({ title: C.discardTitle, text: fill(C.discardText, { objective: short(clean(objective), 200) }), ok: C.discard });
}

export function fromContinuity(answer, options = {}) {
  const app = appOf(options);
  try {
    return continuityModel(answer, app, own(options, 'offer') === true, own(answer, 'followed') === true);
  } catch {
    return unknown('submit', TEXT.both.unknown);
  }
}

// `followed` (Pocket's research_resume, V1 P-e): a task of another of the owner's surfaces, read only: no action on it
function continuityModel(a, app, offer, followed) {
  const kind = own(a, 'kind');
  const say = (state, line, extra = {}) => model(state, { from: 'continuity', line, ...extra });
  if (kind === 'deadline' && app === 'console') return say('awaiting_approval', '', { accepted: true });
  if (kind === 'discarded') {      // the page's own sentence once the server discarded it (ask-console.mjs)
    const objective = short(clean(own(a, 'objective')), 90);
    return objective ? say('completed', fill(C.discarded, { objective })) : unknown('submit', TEXT.both.unknown);
  }
  if (kind === 'which_task') {
    const question = clean(own(a, 'question'));
    const candidates = listOf(own(a, 'candidates')).filter((t) => typeof own(t, 'id') === 'string' && clean(own(t, 'objective')));
    if (!question || !candidates.length) return unknown('submit', TEXT.both.unknown);
    const actions = candidates.slice(0, 5).map((t) => act(app, 'choose', { label: short(clean(own(t, 'objective')), 60), task: own(t, 'id') }));
    return say('awaiting_approval', question, { tone: 'warn', thread: sentences({ id: null, question: '', word: '', note: question,
      actions, sections: [], pages: null, marks: 0, more: 0 }) });
  }
  if (kind === 'which_project' || kind === 'project') {
    const line = clean(own(a, kind === 'project' ? 'said' : 'question'));
    return line ? say(kind === 'project' ? 'completed' : 'awaiting_approval', line, { tone: kind === 'project' ? 'normal' : 'warn' })
      : unknown('submit', TEXT.both.unknown);
  }
  if (kind !== 'resume' && kind !== 'what_changed') return unknown('submit', TEXT.both.unknown);
  const card = own(a, 'card');
  if (card === null) {
    const said = clean(own(a, 'said'));
    return offer ? model('empty', { from: 'continuity', line: '' }) : said ? say('completed', said) : unknown('submit', TEXT.both.unknown);
  }
  const goal = own(card, 'goal');
  const id = own(goal, 'task_id'), objective = short(clean(own(goal, 'objective')), 90), status = own(goal, 'status');
  if (typeof id !== 'string' || !id || !objective || !lookup(C.status, status)) return unknown('submit', TEXT.both.unknown);
  const statusWord = C.status[status];
  if (offer) {
    return say(STOPPED.includes(status) ? 'paused' : status === 'completed' ? 'completed' : 'queued',
      fill(C.offer, { objective, status: statusWord }), { primary: act(app, 'pick-up', { label: C.pickUp, task: id }) });
  }
  const uncertain = new Set(listOf(own(card, 'uncertain')).filter((x) => typeof x === 'string'));
  const nextStep = own(card, 'next_step');
  const questions = listOf(own(card, 'open_questions'));
  const approvals = listOf(own(card, 'pending_approvals'));
  const asked = own(nextStep, 'question_id');
  const question = questions.find((q) => own(q, 'id') === asked);
  const next = uncertain.has('next_step') || !nextStep ? ''
    : question ? fill(C.nextAnswer, { question: short(clean(own(question, 'question')), 90) })
      : clean(own(nextStep, 'detail')) ? fill(C.next, { detail: clean(own(nextStep, 'detail')) }) : '';
  const effects = own(card, 'completed_effects');
  const evidence = listOf(own(card, 'evidence_versions'));
  // a stopped task: what was kept (its sources read, its recorded steps), and the owner's choice
  const stopped = STOPPED.includes(status);
  const actions = [];
  let line = [fill(C.card, { objective, status: statusWord }), next].filter(Boolean).join(' ');
  if (stopped) {
    const parts = [evidence.length ? (evidence.length === 1 ? C.source : fill(C.sources, { n: evidence.length })) : '',
      Array.isArray(effects) && effects.length ? (effects.length === 1 ? C.step : fill(C.steps, { n: effects.length })) : '']
      .filter(Boolean);
    const kept = parts.length ? parts.reduce((x, y) => fill(TEXT.both.listMore, { a: x, b: y })) : C.nothingKept;
    line = fill(C.stopped, { objective, kept });
    const step = own(nextStep, 'step');
    const cutOff = own(goal, 'mode') === 'act' && question && /^web:action:/.test(String(own(question, 'scope'))) && String(own(question, 'scope')).slice(11) === id;
    // continue: the research from its checkpoint (the existing requeue), or an action cut off midway through its
    // question (a continuation that reads the place back first); discard: that question answered no (recorded only),
    // or, for a cancelled or failed research on the console, the owner's forget of it and what it kept (POST
    // /api/web/tasks/<id>/discard; a partial one is a report finished with gaps: forgotten as research, not here)
    // none for a task followed read only, asked on another of the owner's surfaces (V1 P-e)
    if (!followed && cutOff && app === 'console') {
      actions.push(act(app, 'continue', { label: C.continueAction, task: id, question: own(question, 'id') }));
      actions.push(act(app, 'discard', { label: C.discard, task: id, question: own(question, 'id') }));
    } else if (!followed && step === 'continue' && own(nextStep, 'recoverable') === true) {
      actions.push(act(app, 'continue', { label: C.continue, task: id }));
    }
    if (!followed && !cutOff && app === 'console' && own(goal, 'mode') !== 'act' && status !== 'partial') actions.push(act(app, 'discard', { label: C.discard, task: id }));
  }
  const item = (text, state = 'note') => ({ state, text });
  const notEstablished = [item(C.notEstablished, 'uncertain')];
  const field = (name, rows) => (uncertain.has(name) ? notEstablished : rows.length ? rows : [item(C.none)]);
  const project = clean(own(goal, 'project'));
  const sections = [
    { title: C.goal, items: [item(clean(own(goal, 'objective'))), item(statusWord), ...(project ? [item(fill(C.inProject, { name: project }))] : [])] },
    { title: C.constraints, items: field('accepted_constraints', listOf(own(card, 'accepted_constraints')).map((k) => clean(own(k, 'statement'))).filter(Boolean).map((t) => item(t))) },
    { title: C.questions, items: field('open_questions', questions.filter((q) => !approvals.includes(q)).map((q) => clean(own(q, 'question'))).filter(Boolean).map((t) => item(t))) },
    { title: C.approvals, items: field('pending_approvals', approvals.map((q) => clean(own(q, 'question'))).filter(Boolean).map((t) => item(t))) },
    { title: C.effects, items: effects === null || uncertain.has('completed_effects') ? notEstablished
      : field('completed_effects', listOf(effects).map((e) => item(fill(C.effect, { outcome: lookup(C.outcome, own(e, 'outcome')) ?? clean(own(e, 'outcome')),
        check: lookup(C.check, own(e, 'verification')) ?? C.check.none })))) },
    { title: C.nextStep, items: uncertain.has('next_step') || !nextStep ? notEstablished : [item(next ? next.replace(/^Next: /, '') : clean(own(nextStep, 'detail')) || C.none)] },
  ];
  // what it has permission to do next (v1 F3): the server's own sentence from the card's permissions (the grants that
  // cover its places, whether this surface may act; a phone not marked as the owner's reads only that it cannot act)
  const permitted = clean(own(own(card, 'permissions'), 'said'));
  if (permitted) sections.push({ title: C.permissions, items: [item(permitted, uncertain.has('permissions') ? 'uncertain' : 'note')] });
  const named = [...uncertain].map((n) => lookup(C.field, n)).filter(Boolean);
  if (named.length) sections.push({ title: C.uncertain, items: named.map((n) => item(n, 'uncertain')) });
  const what = kind === 'what_changed' ? clean(own(own(a, 'what_changed'), 'sentence')) : '';
  const shownLine = what || line;
  return say(stopped ? 'paused' : status === 'completed' ? 'completed' : 'queued', shownLine, { tone: stopped ? 'warn' : 'normal',
    thread: sentences({ id, question: '', word: '', note: shownLine, actions, sections, pages: null, marks: 0, more: 0 }) });
}
