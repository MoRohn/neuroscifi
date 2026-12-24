// The answer model (LIVING package S2a; .omc/handoffs/living/DESIGN_SURFACES.md SD-3 as amended by V2-5, V2-6, V3-2,
// V3-3, V3-4): how a research report is shown, chosen by fixed rules over the report's real fields, never by a model
// and never from free text. Pure: no page, no clock, no randomness, no network; every function is total (any JSON value
// in, a value out, never a throw) and deterministic. answer-frame.mjs draws the forms on the console and Pocket.
// V1 P-a adds three forms chosen only from the report's structure, each falling back to the document (plain text) when
// a field it needs is malformed, and left unchosen when the report does not hold that structure:
//   revision  report.change (a change check): per page, the statements no longer there (before) and new (now)
//   dispute   the verdict's independent groups on both sides of the checked claim, with the sentences of each side
//             (verdict.supporting / .contradicting ids, contradictions[] that bear on the claim), their sources by
//             site (one site counts once, as claims.independence_groups counts it) and the sources' dates
//   outcome   an action's result.action (nervous/report.py): checked, acted; not checked, or not done, from the
//             outcome, channel and evidence fields; the report's own lines on what was and was not checked; the undo
//             that exists (a removal in the trash: the CLI's `nsf nervous trash restore ENTRY`; no page can undo)
//
//   factsFromConsole(task)  the console's task (GET /api/web/tasks/{id}: the whole report in task.result)  -> facts
//   factsFromPocket(task)   Pocket's signed task (pocket/server.py task_detail: the trimmed report)        -> facts
//                           A field the source does not send is the explicit value UNKNOWN ('unknown').
//   chooseForm(facts)       {form, rule}: the ordered rules of V2-5; a rule that needs an UNKNOWN field counts as
//                           matched for the exclusion and gives `document` (V3-2)
//   cautions(facts)         the rows of CAUTIONS that apply, in severity order, each with its fixed words and
//                           neverFolded (V2-6, V3-3); unknownCautions(facts): the rows this source cannot evaluate
//   compose(facts)          the nsf.response/1 object; validateResponse(r) -> {ok, problems}; anything invalid is
//                           composed as `document`
//   evidenceEdges(report, evidence)  the links that exist (V3-4): sentence -> cited source, finding -> claim ->
//                           source, claim -> claim with its kind; nothing else is drawn
//
// What the response holds: strings, numbers, booleans and ids taken from the report, and words from the fixed tables
// below. No markup is made here: a string from the web stays a string, for the renderer to set as text.
// validateResponse checks shape and the agreements it can see (the trust line against the cautions, an item's
// cautions against the response's); it cannot know the report, so a page draws only what compose() returns here,
// never a stored or transported response.

export const SCHEMA = 'nsf.response/1';
export const FACTS = 'nsf.facts/1';
export const UNKNOWN = 'unknown';
export const FORMS = Object.freeze(['verdict', 'compare', 'memory', 'brief', 'findings', 'document', 'revision', 'dispute', 'outcome']);

const U = UNKNOWN;
const MODEL_STATUSES = new Set(['model', 'rejected', 'degraded', 'not_configured', 'disabled', 'no_evidence', 'unavailable',
  'unauthorised', 'error']);
const VERDICT_LABELS = new Set(['supported', 'disputed', 'contested', 'insufficient']);
const VERDICT_STATES = new Set(['supported', 'disputed', 'insufficient', 'conflicting', 'temporally_unresolved', 'not_evaluated']);
const TASK_STATUSES = new Set(['queued', 'discovering', 'reading', 'evaluating', 'synthesizing', 'acting', 'completed',
  'partial', 'failed', 'cancelled', 'proposed']);
const TASK_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
// Control and direction-changing characters become spaces (as console/web/workspace.mjs cleans a label), so a string
// reads in the order it is written.
const CONTROL = /[\u0000-\u001f\u007f-\u009f؜‎‏‪-‮⁦-⁩]/g;

// ---- reading JSON safely ---------------------------------------------------------------------------------------------

const isObj = (x) => x !== null && typeof x === 'object' && !Array.isArray(x);
// An own property only: a key such as "constructor" or "__proto__" in the JSON is data, never the prototype's.
const get = (o, k) => (isObj(o) && Object.prototype.hasOwnProperty.call(o, k) ? o[k] : undefined);
const has = (o, k) => isObj(o) && Object.prototype.hasOwnProperty.call(o, k);
const text = (x, max = 2000) => (typeof x === 'string' ? x.replace(CONTROL, ' ').trim().slice(0, max) : null);
const int = (x, lo = 0, hi = 1e9) => (Number.isInteger(x) && x >= lo && x <= hi ? x : null);
const num = (x) => (typeof x === 'number' && Number.isFinite(x) ? x : null);
const bool = (x) => (typeof x === 'boolean' ? x : U);
// A list: absent or null is empty, anything else that is not a list is UNKNOWN.
const list = (x) => (x === undefined || x === null ? [] : Array.isArray(x) ? x : U);
const cites = (x) => (Array.isArray(x) ? [...new Set(x.filter((n) => int(n, 1, 10000) !== null))].slice(0, 40) : []);
const texts = (x, n = 40, max = 600) => {
  const l = list(x);
  return l === U ? U : l.map((s) => text(s, max)).filter(Boolean).slice(0, n);
};
const known = (x) => x !== U;
// a date: seconds, or a full valid ISO 8601 date string (a stored report from before dates were numbers:
// "2026-11-16T12:00:49Z"); the calendar is checked by hand (no clock is used here)
const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d{1,9})?)?(?:Z|[+-]\d{2}:\d{2})?)?$/;
const isDate = (x) => {
  if (num(x) !== null) return true;
  const m = typeof x === 'string' ? ISO_DATE.exec(x.trim()) : null;
  if (!m) return false;
  const [y, mo, d, h = 0, mi = 0, s = 0] = m.slice(1).map((v) => (v === undefined ? undefined : Number(v)));
  const leap = (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1];
  return mo >= 1 && mo <= 12 && d >= 1 && d <= days && h <= 23 && mi <= 59 && s <= 59;
};
// the day (UTC, YYYY-MM-DD) of a date as isDate reads it, else null; seconds since the epoch are counted out by hand
// (the civil calendar from a day number), so the module stays free of the clock's API
const pad = (n, w) => String(n).padStart(w, '0');
const dayOf = (x) => {
  if (num(x) !== null) {
    if (!(x >= 0 && x < 253402300800)) return null;          // 1970-01-01 to 9999-12-31
    const z = Math.floor(x / 86400) + 719468, era = Math.floor(z / 146097), doe = z - era * 146097;
    const yoe = Math.floor((doe - Math.floor(doe / 1460) + Math.floor(doe / 36524) - Math.floor(doe / 146096)) / 365);
    const doy = doe - (365 * yoe + Math.floor(yoe / 4) - Math.floor(yoe / 100)), mp = Math.floor((5 * doy + 2) / 153);
    const d = doy - Math.floor((153 * mp + 2) / 5) + 1, m = mp < 10 ? mp + 3 : mp - 9;
    return `${pad(yoe + era * 400 + (m <= 2 ? 1 : 0), 4)}-${pad(m, 2)}-${pad(d, 2)}`;
  }
  return typeof x === 'string' && isDate(x) ? x.trim().slice(0, 10) : null;
};

// ---- adapters --------------------------------------------------------------------------------------------------------

function base(source, task) {
  const t = isObj(task) ? task : {};
  const id = text(get(t, 'id'), 64);
  const status = text(get(t, 'status'), 40);
  return {
    schema: FACTS, source,
    taskId: id && TASK_ID.test(id) ? id : null,
    question: text(get(t, 'objective'), 2000) ?? '',
    kind: text(get(t, 'mode'), 40) ?? U,
    // a status this module does not know is UNKNOWN: it never reads as finished (REVIEW_S2A m4)
    taskStatus: status !== null && TASK_STATUSES.has(status) ? status : U,
  };
}

function modelStatus(x) {
  const s = text(get(x, 'status'), 40);
  return s === null ? U : MODEL_STATUSES.has(s) ? s : 'other';
}

function generatedBy(x) {
  const by = text(get(x, 'generated_by'), 200);
  if (by === null) return { by: U, name: null };
  if (by === 'template') return { by: 'template', name: null };
  if (by.startsWith('model:') && by.length > 6) return { by: 'model', name: by.slice(6) };
  return { by: 'other', name: null };
}

// The states the builders write, per place (every value each can write; anything else is UNKNOWN):
//   answer[].status, findings[].status   the cluster label (claims.py _build): corroborated, single_source, contested,
//                                         insufficient; provisional (orchestrator.py _mark_knowledge_status, memory);
//                                         answer[] also holds the count sentence, status summary (synthesis.py)
//   answer[].verification.state, findings[].verification.state, verdict.state, reasoning.answer[].states{}
//                                         ADR-035 (claims.py VerificationState): supported, disputed, insufficient,
//                                         conflicting, temporally_unresolved, not_evaluated (reasoning.py claim_state
//                                         normalises a sentence's states to these)
//   verdict.label                         claims.py STATE_TO_LEGACY: supported, disputed, contested, insufficient
//   Pocket's reasoning.answer[].states[]  since LIVING S2b-1 every ADR-035 state and the legacy labels
//                                         (pocket/server.py claim_states, derived from claims.py); a Pocket answer
//                                         saved before (its reasoning has no "status") went through a fixed list that
//                                         kept supported, disputed and insufficient only (POCKET_KEEPS): there
//                                         conflicting, temporally_unresolved and not_evaluated may have been dropped
// Legacy sentence states (contested, single_source) are read as legacy readings only; the guard no longer writes them.
const CLUSTER_STATUSES = new Set(['corroborated', 'single_source', 'contested', 'insufficient', 'provisional']);
const CLAIM_STATES = new Set(['supported', 'disputed', 'insufficient', 'conflicting', 'temporally_unresolved', 'not_evaluated']);
const POCKET_KEEPS = new Set(['supported', 'disputed', 'insufficient', 'corroborated', 'single_source', 'contested']);
// The count sentence (synthesis.py _lead, the item it puts first with type "template" and status "summary"): an object
// is that sentence when its status says so; a string (a report from before answer items were objects) when it reads as
// _lead writes it. Anything else is kept as an item: unsure, keep it.
const COUNT_SENTENCE = /^(?:Notable statements: the request asks no question|\d+ sources? read; \d+ statement clusters? had usable evidence|No usable claims were extracted from \d+ sources? read|No source was read: )/;
const isCount = (a) => (isObj(a) ? get(a, 'status') === 'summary' : typeof a === 'string' && COUNT_SENTENCE.test(a.trim()));
const statusOf = (a) => {
  const s = text(get(a, 'status'), 40);
  return s !== null && CLUSTER_STATUSES.has(s) ? s : U;
};
const stateOf = (a) => {
  const v = get(a, 'verification');
  if (v === undefined || v === null) return null;          // a report from before states were computed
  const s = isObj(v) ? text(get(v, 'state'), 40) : null;
  return s !== null && CLAIM_STATES.has(s) ? s : U;
};

function answerItems(answer, withState) {
  if (answer === U) return U;
  return answer.filter((a) => !isCount(a)).slice(0, 200).map((a) => {
    if (typeof a === 'string') return { text: text(a, 2000) ?? '', citations: [], status: U, state: U };
    if (!isObj(a)) return null;
    return { text: text(get(a, 'text'), 2000) ?? '', citations: cites(get(a, 'citations')), status: statusOf(a),
      state: withState ? stateOf(a) : U };
  }).filter((a) => a && a.text);
}

function findingsOf(x) {
  const l = list(x);
  if (l === U) return U;
  return l.filter(isObj).slice(0, 200).map((a) => ({ text: text(get(a, 'statement'), 2000) ?? '', citations: cites(get(a, 'citations')),
    status: statusOf(a), state: stateOf(a) })).filter((a) => a.text);
}

function sentenceStates(states) {
  return isObj(states) ? Object.keys(states).map((k) => text(get(states, k), 40)).filter(Boolean) : [];
}

function contradictionsOf(x) {
  const l = list(x);
  if (l === U) return U;
  const side = (s) => (isObj(s) ? { text: text(get(s, 'text'), 1000) ?? '', citation: int(get(s, 'citation'), 1, 10000),
    id: claimId(get(s, 'id')) } : null);
  // aboutClaim: the report says the contradiction bears on the checked claim (synthesis.py _verdict_contradiction
  // writes verdict: true); without that it is about another statement. checked: that row's own word, so side a is the
  // sentence for the claim (or the claim itself, with no citation) and side b the one against it
  return l.filter(isObj).slice(0, 40).map((c) => ({ reason: text(get(c, 'reason'), 300) ?? '',
    description: text(get(c, 'description'), 600), a: side(get(c, 'a')), b: side(get(c, 'b')), aboutClaim: get(c, 'verdict') === true,
    checked: get(c, 'verdict') === true }));
}

function freshnessOf(f) {
  if (f === undefined || f === null) return null;
  if (!isObj(f)) return U;
  return { satisfied: bool(get(f, 'satisfied')), cls: text(get(f, 'class'), 40) ?? U };
}

function lead(answer) {
  if (answer === U) return null;
  const first = answer.find(isCount);
  return first === undefined ? null : text(isObj(first) ? get(first, 'text') : first, 2000);
}

export function factsFromConsole(task) {
  try {
    return consoleFacts(task);
  } catch {
    return { ...base('console', null), report: false };
  }
}

function consoleFacts(task) {
  const f = base('console', task);
  const r = get(task, 'result');
  f.followup = (() => {
    const x = get(task, 'resolved_followup');
    if (x === undefined || x === null) return null;
    return isObj(x) ? { question: text(get(x, 'question'), 2000) ?? '' } : U;
  })();
  if (!isObj(r)) {
    f.report = false;
    return f;
  }
  f.report = true;
  const x = get(r, 'reasoning');
  const answer = list(get(r, 'answer'));
  if (x === undefined || x === null) {
    f.model = { by: 'absent', name: null, status: 'absent', sentences: [], note: null, unanswered: null, abstained: false,
      gaps: [], rejected: 0, period: null };
  } else if (!isObj(x)) {
    f.model = { by: U, name: null, status: U, sentences: U, note: null, unanswered: null, abstained: U, gaps: U, rejected: U, period: U };
  } else {
    const sentences = list(get(x, 'answer'));
    const rejected = list(get(x, 'rejected'));
    f.model = {
      ...generatedBy(x), status: modelStatus(x),
      sentences: sentences === U ? U : sentences.filter(isObj).slice(0, 40).map((s) => {
        return { text: text(get(s, 'text'), 2000) ?? '', citations: cites(get(s, 'citations')), states: sentenceStates(get(s, 'states')),
          hedged: bool(get(s, 'hedged')), flagged: isObj(get(s, 'flag')),
          insufficiency: has(s, 'insufficiency') ? Boolean(get(s, 'insufficiency')) : false };
      }).filter((s) => s.text),
      note: text(get(get(x, 'note'), 'text'), 600), unanswered: text(get(get(x, 'unanswered'), 'text'), 600),
      abstained: get(x, 'abstained') === true,
      gaps: texts((list(get(x, 'gaps')) === U ? U : list(get(x, 'gaps')).map((g) => get(g, 'text'))), 20),
      rejected: rejected === U ? U : rejected.length,
      period: windowOf(get(x, 'period')),
    };
  }
  f.lead = lead(answer);
  f.items = answerItems(answer, true);
  f.findings = findingsOf(get(r, 'findings'));
  const v = get(r, 'verdict');
  if (v === undefined || v === null) f.verdict = null;
  else if (!isObj(v)) f.verdict = U;
  else {
    const label = text(get(v, 'label'), 40);
    const state = text(get(v, 'state'), 40);
    const g = get(v, 'independent_groups');
    const groups = isObj(g) && int(get(g, 'supporting')) !== null && int(get(g, 'contradicting')) !== null
      ? { supporting: get(g, 'supporting'), contradicting: get(g, 'contradicting') } : U;
    f.verdict = { label: label !== null && VERDICT_LABELS.has(label) ? label : U,
      state: state === null ? null : VERDICT_STATES.has(state) ? state : U,
      statement: text(get(v, 'statement'), 600) ?? '', citations: cites(get(v, 'citations')), groups, ...claimIds(v) };
  }
  const contradictions = list(get(r, 'contradictions'));
  f.contradictions = contradictionsOf(contradictions);
  aboutTheClaim(f, v, contradictions);
  f.comparison = comparisonOf(get(r, 'comparison'), false);
  const m = list(get(r, 'methodology'));
  f.methodology = m === U ? U : m.length;
  const mem = get(r, 'memory');
  f.memory = mem === undefined || mem === null ? false : isObj(mem) ? get(mem, 'answered_from_memory') === true : U;
  f.uncertainties = texts(get(r, 'uncertainties'), 40);
  f.limitations = texts(get(r, 'limitations'), 40);
  f.freshness = freshnessOf(get(r, 'freshness'));
  f.live = has(r, 'live') ? bool(get(r, 'live')) : U;
  const sources = list(get(r, 'sources'));
  f.sources = sources === U ? U : sources.filter(isObj).slice(0, 200).map((s) => {
    const flags = isObj(get(s, 'flags')) ? get(s, 'flags') : {};
    const inj = list(get(flags, 'injection'));
    return {
      n: int(get(s, 'n'), 1, 10000), title: text(get(s, 'title'), 300) ?? '', url: text(get(s, 'url'), 2000) ?? '',
      domain: text(get(s, 'domain'), 255) ?? '',
      dated: has(s, 'published_at') ? isDate(get(s, 'published_at')) : U, day: dayOf(get(s, 'published_at')),
      mode: text(get(s, 'retrieval_mode'), 20) ?? U,
      cited: has(s, 'cited') ? bool(get(s, 'cited')) : U,
      // truncated: cut at the size limit (extract.py :1011) or before extraction (truncated_extraction, extract.py :801)
      injection: inj === U ? U : inj.length, truncated: Boolean(get(flags, 'truncated')) || Boolean(get(flags, 'truncated_extraction')),
      future: get(s, 'future_published_at') !== undefined && get(s, 'future_published_at') !== null,
      searchDate: get(s, 'date_source') === 'search_engine', tertiary: get(s, 'source_type') === 'tertiary',
      js: Boolean(get(flags, 'js_suspected')), hidden: int(get(flags, 'hidden_removed')) ?? 0,
    };
  });
  const sense = get(r, 'sense');
  f.sense = sense === undefined || sense === null ? null
    : isObj(sense) ? { label: text(get(sense, 'label'), 200) ?? text(get(sense, 'sense'), 200) ?? '', note: text(get(sense, 'note'), 600) } : U;
  const aside = get(r, 'set_aside');
  const senseAside = isObj(sense) ? list(get(sense, 'set_aside')) : [];
  f.setAside = (aside === undefined || aside === null ? 0 : isObj(aside) ? Object.keys(aside).length : U);
  if (known(f.setAside) && known(senseAside)) f.setAside += senseAside.length;
  const caution = get(task, 'caution');
  f.caution = caution === undefined || caution === null ? { answer: [], verdict: null }
    : isObj(caution) ? { answer: (list(get(caution, 'answer')) === U ? [] : get(caution, 'answer') ?? []).map((y) => text(get(y, 'text'), 600)),
      verdict: text(get(get(caution, 'verdict'), 'text'), 600) } : U;
  const k = get(r, 'consolidation');
  f.review = isObj(k) && Array.isArray(get(k, 'provisional')) ? get(k, 'provisional').length : 0;
  f.monitor = monitorOf(get(r, 'monitoring'));
  // a dependency or change check: the table is the content
  f.table = [get(r, 'dependencies'), get(r, 'change')].some((x) => x !== undefined && x !== null);
  f.change = changeOf(get(r, 'change'), false);
  f.action = actionOf(get(r, 'action'));
  return f;
}

// the claim ids the verdict counts for and against the checked statement (a list of short ids, else none)
function claimIds(v) {
  const ids = (k) => (Array.isArray(get(v, k)) ? get(v, k).map(claimId).filter((x) => x !== null).slice(0, 200) : []);
  return { supportingIds: ids('supporting'), contradictingIds: ids('contradicting') };
}

// report.change (orchestrator.py _compare_with_previous): null without one; {since: null, pages: []} for the first
// check (no earlier snapshot, so nothing before); UNKNOWN when a field is not of its shape, or (Pocket) when only part
// of a list arrived. Each page: its address and the statements no longer there (before) and new (after).
function changeOf(c, pocket) {
  if (c === undefined || c === null) return null;
  if (!isObj(c)) return U;
  if (pocket ? get(c, 'baseline') === false : get(c, 'baseline_task') === null) return { since: null, pages: [] };
  const pages = get(c, 'pages');
  const since = dayOf(get(c, 'since'));
  if (!(pocket ? get(c, 'baseline') === true : typeof get(c, 'baseline_task') === 'string') || since === null || !Array.isArray(pages)) return U;
  if (pages.length > 40 || (pocket && int(get(c, 'pages_total')) !== pages.length)) return U;
  const out = [];
  for (const p of pages) {
    const url = text(get(p, 'url'), 2000);
    const before = get(p, 'removed'), after = get(p, 'added');
    const lines = (l) => Array.isArray(l) && l.length <= 40 && l.every((x) => typeof x === 'string');
    if (!isObj(p) || !url || !lines(before) || !lines(after)) return U;
    if (pocket && (int(get(p, 'removed_total')) !== before.length || int(get(p, 'added_total')) !== after.length)) return U;
    out.push({ url, before: before.map((x) => text(x, 2000)).filter(Boolean), after: after.map((x) => text(x, 2000)).filter(Boolean) });
  }
  return { since, pages: out };
}

// result.action of an action task (nervous/report.py build): null without one, UNKNOWN when a field is not one of the
// words the builder writes or the fields disagree (independent is exactly "the outcome is verified"). The state, from
// the fields only (report.py words them the same way): checked when verified with every claim read back another way
// (the channel is independent, or a claim was read back, and none rests on the action's own answer or the written
// text); acted, not checked for any other verified or unverified outcome; not done for failed, refused, cancelled and
// exhausted. The undo that exists: a removal moved to the trash (levels/cli.py: from ".nervous-trash/<entry>/<to>"),
// put back by the owner's command `nsf nervous trash restore <entry>`, and a file written over, whose earlier content
// `nsf nervous put-back <kept>` puts back (Day 1 package 4); no other note has a command.
const ACT_OUTCOMES = ['verified', 'unverified', 'failed', 'refused', 'cancelled', 'exhausted'];
const ACT_CHANNELS = ['independent', 'same_channel', 'none'];
const ACT_EVIDENCE = ['read_back', 'composed', 'acknowledged', 'unchanged'];
const TRASH_NOTE = /^\.nervous-trash\/(\d{1,16}-[0-9a-f]{6})\/(.+)$/;
const KEPT_NOTE = /^nc_[0-9a-f]{32}$/;
export const OUTCOME_STATES = Object.freeze(['checked', 'acted-not-checked', 'not-done']);
function actionOf(a) {
  if (a === undefined || a === null) return null;
  if (!isObj(a)) return U;
  const outcome = get(a, 'outcome'), channel = get(a, 'channel'), checked = get(a, 'checked'), undo = get(a, 'undo');
  const notChecked = get(a, 'not_checked');
  if (!ACT_OUTCOMES.includes(outcome) || !ACT_CHANNELS.includes(channel) || get(a, 'independent') !== (outcome === 'verified')) return U;
  if (!Array.isArray(checked) || !checked.every((c) => isObj(c) && ACT_EVIDENCE.includes(get(c, 'evidence')))) return U;
  if (!Array.isArray(undo) || !(notChecked === undefined || Array.isArray(notChecked))) return U;
  const evidence = checked.map((c) => get(c, 'evidence'));
  const inPart = evidence.some((e) => e === 'composed' || e === 'acknowledged');
  const state = outcome === 'verified' && !inPart && (channel === 'independent' || evidence.includes('read_back')) ? 'checked'
    : outcome === 'verified' || outcome === 'unverified' ? 'acted-not-checked' : 'not-done';
  const commands = undo.filter(isObj).map((u) => {
    const from = get(u, 'from'), to = get(u, 'to');
    const m = get(u, 'undo') === 'move_path' && typeof from === 'string' && typeof to === 'string' ? TRASH_NOTE.exec(from) : null;
    const clean = m && m[2] === to && text(to, 600) === to && !to.startsWith('/') && !to.split('/').includes('..');
    if (clean) return { path: to, command: `${RESTORE} ${m[1]}` };
    const path = get(u, 'path'), kept = get(u, 'undo_capture');
    const over = get(u, 'undo') === 'write_file' && typeof kept === 'string' && KEPT_NOTE.test(kept) && typeof path === 'string'
      && text(path, 600) === path && !path.startsWith('/') && !path.split('/').includes('..');
    return over ? { path, command: `${PUT_BACK} ${kept}` } : null;
  }).filter(Boolean).slice(0, 40);
  return { state, undo: commands };
}
const RESTORE = 'nsf nervous trash restore', PUT_BACK = 'nsf nervous put-back';
// the report's own lines on the final check (nervous/report.py LIMITATIONS "checked" and "not_checked"; pinned by
// tests/presence/test_answer_forms.py)
export const CHECK_LINES = Object.freeze({ checked: 'What the final check read: ', notChecked: 'Not checked: ' });
// Day 1 package 4: the report's own lines on what was changed and how to undo it (nervous/report.py LIMITATIONS
// "operations", "other_changes", "planted", "trash", "undo", "cannot_undo", "no_undo"), shown whatever the outcome, a
// failure or a stop included (pinned by tests/presence/test_answer_forms.py)
export const DONE_LINES = Object.freeze(['What was done: ', 'Something else in the place changed too',
  'What was read is data', 'Moved to the trash: ', 'How to undo it: ', 'Cannot be undone from here: ',
  'There is no undo for this', 'A command left files that programs on your machine obey']);

// a contradiction bears on the checked claim when it says so (verdict: true) or when one of its sides is a claim the
// verdict counts against the claim (verdict.contradicting; S-09 lists such a claim once, possibly in an ordinary
// contradiction: REVIEW_S2A m2). `raw` is the report's own list, in the order contradictionsOf read it.
function aboutTheClaim(f, v, raw) {
  const against = isObj(v) && Array.isArray(get(v, 'contradicting')) ? new Set(get(v, 'contradicting').filter((x) => typeof x === 'string' || Number.isInteger(x))) : null;
  if (!against || f.contradictions === U || raw === U) return;
  const rows = raw.filter(isObj).slice(0, 40);
  f.contradictions.forEach((c, i) => {
    if (['a', 'b'].some((s) => against.has(get(get(rows[i], s), 'id')))) c.aboutClaim = true;
  });
}

// the comparison: none, its rows, or UNKNOWN; on Pocket a comparison whose rows arrived only in part is UNKNOWN
function comparisonOf(c, pocket) {
  if (c === undefined || c === null) return null;
  if (!isObj(c) || !Array.isArray(get(c, 'items')) || list(get(c, 'rows')) === U) return U;
  const rows = list(get(c, 'rows'));
  if (pocket && (int(get(c, 'rows_total')) === null || int(get(c, 'rows_total')) > rows.length)) return U;
  const [a, b] = get(c, 'items');
  const cell = (y) => (isObj(y) ? { text: text(get(y, 'text'), 1000) ?? '', citations: cites(get(y, 'citations')) } : null);
  return { a: text(a, 200) ?? '', b: text(b, 200) ?? '',
    rows: rows.filter(isObj).slice(0, 40).map((row) => ({ aspect: text(get(row, 'aspect'), 200) ?? '',
      A: cell(get(row, 'A')), B: cell(get(row, 'B')) })) };
}

// answer monitoring (webcortex/monitoring.py assess): weak when below its threshold, or its sufficiency check says
// the evidence is not enough, or selective answering decided so
function monitorOf(mon) {
  return mon === undefined || mon === null ? null : !isObj(mon) ? U : {
    weak: get(mon, 'below_threshold') === true || get(mon, 'decision') === 'not_enough_evidence' || get(get(mon, 'sufficiency'), 'enough') === false,
    why: texts(get(get(mon, 'sufficiency'), 'why'), 5, 300) };
}

// reasoning.period (reasoning.py window_note, LIVING S2b-1): no accepted sentence cites a claim dated inside the period
// the question names; null when the rule did not fire
function windowOf(w) {
  if (w === undefined || w === null) return null;
  if (!isObj(w) || !text(get(w, 'text'), 300)) return U;
  return { text: text(get(w, 'text'), 300), undated: int(get(w, 'undated')) ?? U,
    searchDated: has(w, 'search_dated') ? int(get(w, 'search_dated')) ?? U : 0 };
}

export function factsFromPocket(task) {
  try {
    return pocketFacts(task);
  } catch {
    return { ...base('pocket', null), report: false };
  }
}

// Pocket's signed report (pocket/server.py phone_report). Since LIVING S2b-1 it carries, besides reasoning
// {generated_by, answer[{text, citations, states[], flagged}], note, unanswered}, answer[], verdict {label, confidence,
// statement, citations}, contradictions[], uncertainties[], limitations[], freshness, sources[] and caution, the facts
// the chooser reads: reasoning {status, abstained, gaps[], rejected_count, period, answer[].hedged, .insufficiency},
// answer[].state, findings[] {statement, citations, status, state}, verdict {state, independent_groups,
// contradicting[]}, contradictions[] {verdict, a.id, b.id}, freshness.window_seconds, sources[] {cited, flags
// {injection, truncated, js_suspected, hidden_removed}, future_published_at, date_source, source_type}, comparison,
// methodology_rows, sense {label, note}, set_aside_count, monitoring, table, answered_from_memory and totals (how
// many each capped list held). A field the report does not carry (an answer saved on a phone before S2b-1, or a field
// never sent: the follow-up, the knowledge review) is UNKNOWN, and so is a list the phone received only in part.
function pocketFacts(task) {
  const f = base('pocket', task);
  f.followup = U;                           // never sent: the rewritten follow-up names an earlier question
  const r = get(task, 'report');
  if (!isObj(r)) {
    f.report = false;
    return f;
  }
  f.report = true;
  const sent = (k) => has(r, k);
  const totals = isObj(get(r, 'totals')) ? get(r, 'totals') : null;
  // a list the phone received only in part (its total is larger than what arrived) is UNKNOWN; a shape from before
  // S2b-1 has no totals and is read as before, as the whole list. A null total is either no list in the report (then
  // nothing arrived) or more items than the server counts (over 1000: pocket/server.py _count), so a null total with
  // items is UNKNOWN (REVIEW_S2B1 m4)
  const whole = (k, l) => {
    if (l === U || !totals) return l;
    if (get(totals, k) === null) return l.length ? U : l;
    const n = int(get(totals, k));
    return n !== null && n <= l.length ? l : U;
  };
  const x = get(r, 'reasoning');
  if (x === undefined || x === null) {
    // a report with no reasoning: known as absent in the shape since S2b-1 (it has totals); a saved older shape cannot tell
    f.model = totals ? { by: 'absent', name: null, status: 'absent', sentences: [], note: null, unanswered: null, abstained: false, gaps: [], rejected: 0, period: null }
      : { by: 'absent', name: null, status: U, sentences: [], note: null, unanswered: null, abstained: U, gaps: U, rejected: U, period: U };
  } else if (!isObj(x)) {
    f.model = { by: U, name: null, status: U, sentences: U, note: null, unanswered: null, abstained: U, gaps: U, rejected: U, period: U };
  } else {
    const sentences = list(get(x, 'answer'));
    const period = get(x, 'period');
    f.statesCut = !has(x, 'status');         // a shape from before S2b-1 passed only some states (POCKET_KEEPS)
    f.model = { ...generatedBy(x), status: has(x, 'status') && get(x, 'status') !== null ? modelStatus(x) : U,
      sentences: sentences === U ? U : sentences.filter(isObj).slice(0, 40).map((s) => ({
        text: text(get(s, 'text'), 2000) ?? '', citations: cites(get(s, 'citations')),
        states: Array.isArray(get(s, 'states')) ? get(s, 'states').map((y) => text(y, 40)).filter(Boolean) : [],
        hedged: has(s, 'hedged') ? bool(get(s, 'hedged')) : U, flagged: get(s, 'flagged') === true,
        insufficiency: has(s, 'insufficiency') ? Boolean(get(s, 'insufficiency')) : U })).filter((s) => s.text),
      note: text(get(x, 'note'), 600), unanswered: text(get(x, 'unanswered'), 600),
      abstained: has(x, 'abstained') ? get(x, 'abstained') === true : U,
      gaps: has(x, 'gaps') ? texts(get(x, 'gaps'), 20) : U,
      rejected: has(x, 'rejected_count') ? int(get(x, 'rejected_count')) ?? U : U,
      period: !has(x, 'period') ? U : windowOf(period) };
  }
  const answer = whole('answer', list(get(r, 'answer')));
  f.lead = lead(list(get(r, 'answer')));        // the count sentence comes first, so a capped list still has it
  // an item's state is sent since S2b-1 (null: the report had no verification for it); before, it is UNKNOWN; a
  // status Pocket sends as "" (none in the report) is UNKNOWN
  f.items = answer === U ? U : answer.filter((a) => !isCount(a)).slice(0, 200).map((a) => {
    if (typeof a === 'string') return { text: text(a, 2000) ?? '', citations: [], status: U, state: U };
    if (!isObj(a)) return null;
    return { text: text(get(a, 'text'), 2000) ?? '', citations: cites(get(a, 'citations')), status: statusOf(a), state: pocketState(a) };
  }).filter((a) => a && a.text);
  f.findings = sent('findings') ? whole('findings', list(get(r, 'findings'))) : U;
  if (f.findings !== U) {
    f.findings = f.findings.filter(isObj).slice(0, 200).map((a) => ({ text: text(get(a, 'statement'), 2000) ?? '',
      citations: cites(get(a, 'citations')), status: statusOf(a), state: pocketState(a) })).filter((a) => a.text);
  }
  const v = get(r, 'verdict');
  if (v === undefined || v === null) f.verdict = null;
  else if (!isObj(v)) f.verdict = U;
  else {
    const label = text(get(v, 'label'), 40);
    const g = get(v, 'independent_groups');
    const groups = isObj(g) && int(get(g, 'supporting')) !== null && int(get(g, 'contradicting')) !== null
      ? { supporting: get(g, 'supporting'), contradicting: get(g, 'contradicting') } : U;
    f.verdict = { label: label !== null && VERDICT_LABELS.has(label) ? label : U, state: pocketState(v),
      statement: text(get(v, 'statement'), 600) ?? '', citations: cites(get(v, 'citations')), groups, ...claimIds(v) };
  }
  const contradictions = whole('contradictions', list(get(r, 'contradictions')));
  f.contradictions = contradictionsOf(contradictions);
  aboutTheClaim(f, v, contradictions);
  const c = get(r, 'comparison');
  f.comparison = !sent('comparison') ? U : comparisonOf(c, true);
  f.methodology = !sent('methodology_rows') ? U : get(r, 'methodology_rows') === null ? 0 : int(get(r, 'methodology_rows')) ?? U;
  f.memory = sent('answered_from_memory') ? bool(get(r, 'answered_from_memory')) : U;
  f.uncertainties = whole('uncertainties', texts(get(r, 'uncertainties'), 40));
  f.limitations = whole('limitations', texts(get(r, 'limitations'), 40));
  // phone_report always sends freshness, {class: "", satisfied: false} when the report had none (pocket/server.py
  // phone_report); Pocket's own view shows freshness only with a class (research-ui.mjs show()), and so does this
  const fresh = get(r, 'freshness');
  f.freshness = isObj(fresh) && get(fresh, 'class') === '' ? null : freshnessOf(fresh);
  f.live = has(r, 'live') ? bool(get(r, 'live')) : U;
  const sources = whole('sources', list(get(r, 'sources')));
  f.sources = sources === U ? U : sources.filter(isObj).slice(0, 200).map((s) => {
    const flags = get(s, 'flags');
    const flag = (k) => (isObj(flags) && has(flags, k) ? get(flags, k) : undefined);
    const now = has(s, 'cited');             // the fields S2b-1 added come together; an older shape has none
    return {
      n: int(get(s, 'n'), 1, 10000), title: text(get(s, 'title'), 300) ?? '', url: text(get(s, 'url'), 2000) ?? '',
      domain: text(get(s, 'domain'), 255) ?? '', dated: has(s, 'published_at') ? isDate(get(s, 'published_at')) : U,
      day: dayOf(get(s, 'published_at')), mode: text(get(s, 'retrieval_mode'), 20) ?? U,
      cited: now ? bool(get(s, 'cited')) : U,
      injection: !isObj(flags) ? U : int(flag('injection')) ?? U,
      truncated: !isObj(flags) ? U : flag('truncated') === true,
      future: now ? get(s, 'future_published_at') !== null && get(s, 'future_published_at') !== undefined : U,
      searchDate: now ? get(s, 'date_source') === 'search_engine' : U,
      tertiary: now ? get(s, 'source_type') === 'tertiary' : U,
      js: !isObj(flags) ? U : flag('js_suspected') === true,
      hidden: !isObj(flags) ? U : int(flag('hidden_removed')) ?? 0,
    };
  });
  const sense = get(r, 'sense');
  f.sense = !sent('sense') ? U : sense === null ? null
    : isObj(sense) ? { label: text(get(sense, 'label'), 200) ?? '', note: text(get(sense, 'note'), 600) } : U;
  f.setAside = sent('set_aside_count') ? int(get(r, 'set_aside_count')) ?? U : U;
  const caution = get(r, 'caution');
  f.caution = caution === undefined || caution === null ? { answer: [], verdict: null }
    : isObj(caution) ? { answer: (Array.isArray(get(caution, 'answer')) ? get(caution, 'answer') : []).map((y) => text(y, 600)),
      verdict: text(get(caution, 'verdict'), 600) } : U;
  f.review = U;                             // never sent: the knowledge review is the owner's
  f.monitor = sent('monitoring') ? monitorOf(get(r, 'monitoring')) : U;
  f.table = sent('table') ? bool(get(r, 'table')) : U;
  // a shape before V1 sends no change: none, so the revision form is not chosen and the report is drawn as before
  f.change = sent('change') ? changeOf(get(r, 'change'), true) : null;
  f.action = null;                          // never sent: Pocket cannot start an action (phone_report sends none)
  return f;
}

// an ADR-035 state as Pocket sends it: null (the report had none for it), a known state, else UNKNOWN; a field not
// sent (an older shape) is UNKNOWN
function pocketState(a) {
  if (!has(a, 'state')) return U;
  const s = get(a, 'state');
  if (s === null) return null;
  return typeof s === 'string' && CLAIM_STATES.has(s) ? s : U;
}

// ---- the chooser (V2-5 as amended by V3-2) ---------------------------------------------------------------------------

// Each rule answers true (it matches), false, or UNKNOWN (a field it needs is not known here). First match wins; an
// UNKNOWN answer stops the walk with `document` (rule "<id>-unknown"): an exclusion over an unknown field counts as
// matched, and a positive rule is taken only when every field it needs is known and good.
const sourcesRead = (f) => (f.sources === U ? U : f.sources.length);
// Nothing is demoted (lead decision (b), 2026-12-08): every answer item and finding is drawn under the lead with its
// own cautions. Which of them a model sentence restates cannot be read from the report (a sentence names the claim
// ids of the model's bundle, reasoning.py bundle(), which are not findings' ids), so none is left out; only a
// statement word for word the same as a lead sentence is not drawn twice. UNKNOWN when either list is not known.
function underLead(f) {
  if (f.items === U || f.findings === U || !isObj(f.model) || f.model.sentences === U) return U;
  const seen = new Set(f.model.sentences.map((s) => s.text));
  const out = [];
  for (const a of [...f.items, ...f.findings]) {
    if (seen.has(a.text)) continue;
    seen.add(a.text);
    out.push(a);
  }
  return out;
}
const MAX_BLOCKS = 80;
// The fields by which a report says it does not answer the question (read from the builders):
//   reasoning.unanswered      reasoning.py: no sentence survived; "say this rather than an unrelated quote"
//   reasoning.note            only its verdict-note part (noteKind): the checked statement is a judgement or not
//                             established
//   the count sentence (answer[0]) "Notable statements: the request asks no question ..." (synthesis.py W-19: the
//                             statements listed are not answers), "No usable claims were extracted ...", "No source
//                             was read: ..." (synthesis.py _lead)
//   limitations "No claim relevant to the question could be extracted ...", "No source was read, so no claim ...",
//                             "Cancelled before claims were extracted ..." (synthesis.py, orchestrator.py W-21)
//   reasoning.answer[].insufficiency  reasoning.py insufficiency(): the sentence is one caveat ("the evidence does
//                             not establish ...") about the question
//   reasoning.period          reasoning.py window_note (LIVING S2b-1): the question names a period and no accepted
//                             sentence cites a claim dated inside it (a claim's event date is the first date in its
//                             sentence, so a correct answer can be flagged: docs/mcs/KNOWN_LIMITATIONS.md 11)
// (a weak answer monitor is the weak-evidence rule; a rejected or abstained model answer is model-answer-not-used)
// reasoning.note has three writers: reasoning.py verdict_note ("... does not establish ..."), written only when
// verdict.state is insufficient or not_evaluated; reasoning.py window_note, which appends its words (and is also
// reasoning.period); and orchestrator.py _sense_note, which appends sense.note or writes it alone (an informing note:
// which sense of a name was answered; REVIEW_S2A TR1). 'not-established' when a verdict note or the window words are
// in it, 'sense' when the note is the sense note alone, null for no note, UNKNOWN when this source cannot tell (a
// Pocket answer saved before S2b-1: its verdict label insufficient also stands for temporally_unresolved, and it has
// no sense).
function noteKind(f) {
  const note = isObj(f.model) ? f.model.note : null;
  if (!note) return null;
  if (isObj(f.model.period)) return 'not-established';
  if (isObj(f.sense) && f.sense.note && note === f.sense.note) return 'sense';
  const v = f.verdict;
  if (v === U) return U;
  if (v && (v.state === 'insufficient' || v.state === 'not_evaluated')) return 'not-established';
  if (v && v.state === U) return v.label === 'insufficient' || v.label === U ? U : 'sense';   // Pocket: label only
  // no verdict note can be in it; the sense note is its only other writer
  return f.sense === U ? 'sense' : U;
}
const NO_ANSWER_LEAD =/^(?:Notable statements: the request asks no question|No usable claims were extracted|No source was read: )/;
const NOTHING_USABLE = /^No claim relevant to the question could be extracted|^No source was read, so no claim|^Cancelled before claims were extracted/;
// the claim states a lead sentence may not rest on in a light form (lead decision on B1)
const DOUBTFUL = ['disputed', 'insufficient', 'not_evaluated'];
// Day 1 package 6 (UAT-09, DAY1-L02): the model's sentences, each citing a source, hedged wherever its claim is not
// supported, none on a disputed claim and none a caveat, are shown as written, with the weakness said beside them (the
// weak-evidence caution, never folded, and the trust line). Before, a single-source look-up went to the document form
// and the page said only "I could not answer this well" although the answer was right.
const HEDGEABLE = ['supported', 'insufficient', 'not_evaluated'];
function hedgedAnswer(f) {
  const m = f.model;
  if (!isObj(m) || m.status !== 'model' || !Array.isArray(m.sentences) || !m.sentences.length) return false;
  return m.sentences.every((s) => Array.isArray(s.citations) && s.citations.length > 0 && Array.isArray(s.states) && s.states.length > 0
    && s.states.every((x) => HEDGEABLE.includes(x)) && (s.hedged === true || s.states.every((x) => x === 'supported'))
    && s.insufficiency !== true);
}
const keptOn = (f) => (f.source === 'pocket' && f.statesCut !== false ? POCKET_KEEPS : null);

// The two sides of a dispute (V1 P-a), from the report's fields only: for the checked claim, the first side of each
// contradiction that bears on it (synthesis.py _verdict_contradiction: a, unless it is the checked statement itself,
// which has no citation) and any side whose id the verdict lists as supporting; against it, the second side and any
// side the verdict lists as contradicting. A sentence said by several sources is one claim with all their citations;
// the sources are grouped by site (one site counts once, as the verdict's independent groups count it), each citation
// with its date. null when a side has nothing to show (the form is not chosen); UNKNOWN when a side cites a source the
// report does not list.
function disputeSides(f) {
  const v = f.verdict;
  const pro = new Set(v.supportingIds ?? []), con = new Set(v.contradictingIds ?? []);
  const sides = { for: [], against: [] };
  const add = (side, s) => { if (isObj(s) && s.text && s.citation !== null) sides[side].push(s); };
  for (const c of f.contradictions) {
    for (const s of [c.a, c.b]) {
      if (isObj(s) && s.id !== null && pro.has(s.id)) add('for', s);
      else if (isObj(s) && s.id !== null && con.has(s.id)) add('against', s);
    }
    if (c.checked) { if (!(c.a && pro.has(c.a.id))) add('for', c.a); if (!(c.b && con.has(c.b.id))) add('against', c.b); }
  }
  if (!sides.for.length || !sides.against.length) return null;
  const byN = new Map((Array.isArray(f.sources) ? f.sources : []).filter((s) => s.n !== null).map((s) => [s.n, s]));
  const out = {};
  for (const [side, list] of Object.entries(sides)) {
    const claims = new Map();
    for (const s of list) {
      if (!byN.has(s.citation)) return U;
      const key = s.text.replace(/\s+/g, ' ').toLowerCase();
      const claim = claims.get(key) ?? { text: s.text, citations: [] };
      if (!claim.citations.includes(s.citation)) claim.citations.push(s.citation);
      claims.set(key, claim);
    }
    const cells = [...claims.values()].slice(0, 20).map((c) => ({ text: c.text, citations: c.citations.sort((a, b) => a - b).slice(0, 40) }));
    const sites = new Map();
    for (const n of [...new Set(cells.flatMap((c) => c.citations))].sort((a, b) => a - b)) {
      const src = byN.get(n);
      const site = sites.get(src.domain || `#${n}`) ?? { domain: src.domain || src.url, citations: [], dates: [] };
      site.citations.push(n);
      site.dates.push(src.day ?? 'undated');
      sites.set(src.domain || `#${n}`, site);
    }
    out[side] = { claims: cells, sources: [...sites.values()].slice(0, 20) };
  }
  return out;
}
const RULES = Object.freeze([
  ['no-report', 'document', (f) => f.report !== true],
  // V1 P-a: the three forms read from the report's structure come before every form read from the model's answer; a
  // field of theirs that is malformed gives the document (UNKNOWN), one that is absent leaves the form unchosen
  ['outcome', 'outcome', (f) => (f.action === U ? U : f.action !== null && f.action !== undefined)],
  ['revision', 'revision', (f) => {
    if (f.change === U) return U;
    return isObj(f.change) && f.change.pages.some((p) => p.before.length + p.after.length > 0);
  }],
  // a verdict, its groups or the contradictions this source cannot read leave the dispute unchosen: the rules below
  // give that report the document as before (verdict-unknown and the others); only a side the form would draw wrong
  // (a claim citing a source the report does not list) is the dispute's own malformed field
  ['dispute', 'dispute', (f) => {
    const v = f.verdict;
    if (!isObj(v) || !isObj(v.groups) || f.contradictions === U || !Array.isArray(f.contradictions)) return false;
    if (!(v.groups.supporting >= 1 && v.groups.contradicting >= 1)) return false;
    if ((v.state === U || v.state === null) && v.label === U) return false;
    const read = sourcesRead(f);
    if (read === U || read === 0) return false;
    const sides = disputeSides(f);
    return sides === U ? U : sides !== null;
  }],
  ['model-answer-not-used', 'document', (f) => {
    const m = f.model;
    if (!isObj(m)) return true;
    if (m.by === 'absent' || m.by === 'template' || m.by === 'other') return true;
    if (m.by === U || m.status === U || m.sentences === U) return U;
    return m.status !== 'model' || m.sentences.length === 0;
  }],
  // the report itself says the answer does not answer the question (the second read, case 15): before every light form
  ['not-answered', 'document', (f) => {
    const m = f.model;
    const note = noteKind(f);
    if (m.unanswered || note === 'not-established') return true;     // reasoning.unanswered, a verdict note
    if (isObj(m.period)) return true;                                 // reasoning.period: nothing dated in the period
    if (f.lead && NO_ANSWER_LEAD.test(f.lead)) return true;          // the count sentence says nothing was answered
    if (Array.isArray(f.limitations) && f.limitations.some((x) => NOTHING_USABLE.test(x))) return true;
    const said = Array.isArray(m.sentences) ? m.sentences : [];
    if (said.some((s) => s.insufficiency === true)) return true;      // a model sentence that is one caveat
    return note === U || m.period === U || !Array.isArray(f.limitations) || !Array.isArray(m.sentences)
      || said.some((s) => s.insufficiency === U) ? U : false;
  }],
  ['scientific-methodology', 'document', (f) => {
    if (f.kind === U || f.methodology === U) return U;
    return f.kind === 'scientific' && f.methodology > 0;
  }],
  // a dependency or change check: its table is the content, drawn by the document (a design gap V2-5 leaves open,
  // REVIEW_S2A minor 12; placed by the builder for the lead)
  ['table-report', 'document', (f) => f.table],
  // the answer monitor (webcortex/monitoring.py assess) judged the evidence weak: below its threshold, its sufficiency
  // check not enough, or selective answering said so (lead decision (a), 2026-12-08); no monitoring record: no signal
  ['weak-evidence', 'document', (f) => (f.monitor === U || f.monitor === undefined ? U
    : f.monitor !== null && f.monitor.weak && !hedgedAnswer(f))],
  // a lead sentence rests on a disputed, insufficient or not-evaluated claim (the guard accepts such a sentence when it
  // is hedged, reasoning.py :2393-2398)
  ['doubtful-lead', 'document', (f) => {
    if (hedgedAnswer(f)) return false;
    const kept = keptOn(f);
    const hit = f.model.sentences.some((s) => s.states.some((x) => DOUBTFUL.includes(x)));
    if (hit) return true;
    return kept && f.model.sentences.length && DOUBTFUL.some((x) => !kept.has(x)) ? U : false;
  }],
  // every statement must fit under the lead; if they do not, nothing is cut: the document shows them all
  ['too-many-statements', 'document', (f) => {
    const more = underLead(f);
    if (more === U) return U;
    const rows = isObj(f.comparison) ? f.comparison.rows.length : 0;
    return f.model.sentences.length + more.length + rows + 3 > MAX_BLOCKS;
  }],
  ['verdict', 'verdict', (f) => {
    if (f.verdict === U) return U;
    if (f.verdict === null) return false;
    const read = sourcesRead(f);
    if (read === U) return U;
    if (read === 0) return false;             // the console's guard (console.js reportBody): no verdict from nothing
    if (f.verdict.groups === U || f.contradictions === U || (f.verdict.label === U && (f.verdict.state === U || f.verdict.state === null))) return U;
    return true;
  }],
  ['compare', 'compare', (f) => (f.comparison === U ? U : f.comparison !== null && f.comparison.rows.length > 0)],
  ['memory', 'memory', (f) => (f.memory === U ? U : f.memory === true)],
  ['brief', 'brief', (f) => f.model.sentences.length <= 2],
  ['findings', 'findings', (f) => f.model.sentences.length >= 3],
]);
export const RULE_IDS = Object.freeze([...RULES.map(([id]) => id), ...RULES.map(([id]) => `${id}-unknown`), 'unplaced',
  'invalid-facts', 'invalid-response']);

export function chooseForm(facts) {
  try {
    if (!isObj(facts) || facts.schema !== FACTS) return { form: 'document', rule: 'invalid-facts' };
    for (const [id, form, test] of RULES) {
      const got = test(facts);
      if (got === U) return { form: 'document', rule: `${id}-unknown` };
      if (got === true) return { form, rule: id };
    }
    return { form: 'document', rule: 'unplaced' };
  } catch {
    return { form: 'document', rule: 'invalid-facts' };
  }
}

// ---- the caution table (V2-6, severity order V3-3) -------------------------------------------------------------------

// One row per cautionary fact: id, the words shown (fixed), fold ('never': always visible in words; 'may': may sit
// behind "n more"), the report fields it reads (for the allow-list test, tests/presence/test_answer_model.py) and
// test(facts) -> null (does not apply) | {count, detail[]} (applies) | UNKNOWN (this source does not send the field).
// V3-3 names the never-folded rows in order (contested ... single source) and the only rows that may fold (undated,
// truncated, provisional, word sense, hedges, set aside). Rows V3-3 names in neither list are placed by the builder:
// a doubt about what the answer says is never folded; a note about how a source was read may fold. Those placements
// were reported to the lead (S2a report, and its fix round: claim-disputed and retrieval-failures are never folded).
const opener = (f, re) => (f.uncertainties === U ? U : f.uncertainties.filter((x) => re.test(x)));
const OPENERS = [/^Single source:/, /^Contested:/, /^Undated source:/, /^Truncated:/, /^Provisional:/, /^Instruction-like content/,
  /source\(s\) excluded as adversarial/, / also names /, /retrieval failure\(s\) may have hidden evidence/];
// Failures of search engines, sites and rate limits (lead decision (e): never folded, the same in every report):
// synthesis.py writes each failure first among the limitations as "<who>: <code>" (_failure_label: the provider or
// engine or host, no space, then the code) and the uncertainty "N retrieval failure(s) may have hidden evidence";
// orchestrator.py notes "<site>: ... asked for fewer requests", "<url> was not read (<code>: ...)" and failed lookups.
const FAILURE_LINE = /^[^\s:]{1,300}: \S/;
const FAILURE_NOTE = /asked for fewer requests|was not read \(|lookup\(s\) failed|retrieval failure\(s\) may have hidden evidence/;
const isFailure = (x) => FAILURE_LINE.test(x) || FAILURE_NOTE.test(x);
// orchestrator.py: "cancelled by request: partial report", background.STOPPED "stopped by quiet ...", W-21
const STOPPED = /^cancelled by request|^stopped by quiet|^Cancelled before claims were extracted/i;
const BUDGET = /budget[ _]exhausted|budget ran out/i;
const count = (n, detail = []) => (n > 0 ? { count: n, detail: detail.filter(Boolean).slice(0, 3) } : null);
const any = (...parts) => {
  // the sum of known parts; UNKNOWN when nothing applies and some part is unknown
  let n = 0, unknown = false;
  const detail = [];
  for (const p of parts) {
    if (p === U) unknown = true;
    else if (p) { n += p.count; detail.push(...p.detail); }
  }
  return n > 0 ? count(n, detail) : unknown ? U : null;
};
const fromList = (l, pick, show = () => null) => {
  if (l === U) return U;
  const hits = l.filter(pick);
  return count(hits.length, hits.map(show));
};
// `key`: the field (or fields) the test reads; where some entry does not know it, a miss is UNKNOWN rather than "does
// not apply"
const within = (l, pick, show, key) => {
  const got = fromList(l, pick, show);
  const keys = key ? [key].flat() : [];
  return got === null && keys.length && l !== U && l.some((x) => keys.some((k) => x[k] === U)) ? U : got;
};
const STOPPED_TASKS = ['partial', 'cancelled', 'failed'];
const itemsWith = (f, pick, key) => within(f.items, pick, (a) => a.text, key);
// the answer items and the findings (Pocket sends no findings: UNKNOWN unless an item already applies)
const statementsWith = (f, pick, key) => any(itemsWith(f, pick, key), f.findings === U ? U : within(f.findings, pick, (a) => a.text, key));
const sentencesWith = (f, pick, key) => (isObj(f.model) ? within(f.model.sentences, pick, (s) => s.text, key) : U);
// a sentence state: on Pocket a state its server drops (pocket/server.py CLAIM_STATES) is UNKNOWN unless found
const sentencesIn = (f, state) => {
  const got = sentencesWith(f, (s) => s.states.includes(state));
  const kept = keptOn(f);
  return got === null && kept && !kept.has(state) && isObj(f.model) && f.model.sentences !== U && f.model.sentences.length ? U : got;
};
// the caution rows an item or finding carries by its own status and state (drawn with it under the lead)
const ITEM_STATUS = { contested: 'contested', single_source: 'single-source', insufficient: 'insufficient', provisional: 'provisional' };
const ITEM_STATE = { disputed: 'claim-disputed', conflicting: 'conflicting', insufficient: 'insufficient',
  temporally_unresolved: 'temporally-unresolved', not_evaluated: 'not-evaluated' };
const verdictIs = (f, ...values) => {
  if (f.verdict === U) return U;
  if (f.verdict === null) return null;
  const v = f.verdict;
  if (values.includes(v.state) || (values.includes(v.label) && (v.state === null || v.state === U || v.state === v.label))) {
    return count(1, [v.statement]);
  }
  return v.state === U ? U : null;
};
const citedSources = (f) => (f.sources === U ? U : f.sources.some((s) => s.cited === U) ? f.sources : f.sources.filter((s) => s.cited));
const sourcesWith = (f, key, pick = (v) => v === true) => {
  if (f.sources === U) return U;
  if (f.sources.some((s) => s[key] === U)) return U;
  return fromList(f.sources, (s) => pick(s[key]), (s) => s.domain);
};

export const CAUTIONS = Object.freeze([
  { id: 'contested', fold: 'never', words: 'Sources disagree about part of this answer.',
    fields: ['answer[].status', 'findings[].status', 'reasoning.answer[].states', 'verdict.label', 'uncertainties'],
    test: (f) => any(statementsWith(f, (a) => a.status === 'contested', 'status'),
      sentencesWith(f, (s) => s.states.includes('contested')),       // a legacy sentence state
      f.verdict && f.verdict !== U && f.verdict.label === 'contested' ? count(1, [f.verdict.statement]) : null,
      fromList(opener(f, OPENERS[1]), () => true, (x) => x)) },
  // B1: the state the guard writes for a statement that credible evidence contradicts (placed by the builder next to
  // contested: both say the sources disagree about something the answer says)
  { id: 'claim-disputed', fold: 'never', words: 'Sources contradict a statement in this answer.',
    fields: ['answer[].verification.state', 'findings[].verification.state', 'reasoning.answer[].states'],
    test: (f) => any(statementsWith(f, (a) => a.state === 'disputed', 'state'), sentencesIn(f, 'disputed')) },
  { id: 'contradictions', fold: 'never', words: 'Some sources contradict others.',
    fields: ['contradictions[].description', 'contradictions[].reason', 'verdict.independent_groups.contradicting'],
    test: (f) => {
      if (f.contradictions === U) return U;
      const groups = f.verdict && f.verdict !== U && f.verdict.groups !== U ? f.verdict.groups.contradicting : 0;
      return count(Math.max(f.contradictions.length, groups), f.contradictions.map((c) => c.description ?? c.reason));
    } },
  { id: 'conflicting', fold: 'never', words: 'Credible sources conflict, and neither side clearly outweighs the other.',
    fields: ['answer[].verification.state', 'findings[].verification.state', 'verdict.state', 'reasoning.answer[].states'],
    test: (f) => any(statementsWith(f, (a) => a.state === 'conflicting', 'state'), sentencesIn(f, 'conflicting'),
      verdictIs(f, 'conflicting')) },
  { id: 'verdict-disputed', fold: 'never', words: 'The sources contradict the claim that was checked.',
    fields: ['verdict.label', 'verdict.state'], test: (f) => verdictIs(f, 'disputed') },
  { id: 'verdict-insufficient', fold: 'never', words: 'There is not enough evidence to decide the claim that was checked.',
    fields: ['verdict.label', 'verdict.state'], test: (f) => verdictIs(f, 'insufficient') },
  { id: 'flagged', fold: 'never', words: "The model's self-check flagged a sentence; the checks did not confirm the problem.",
    fields: ['reasoning.answer[].flag'], test: (f) => sentencesWith(f, (s) => s.flagged) },
  { id: 'unanswered', fold: 'never', words: 'The evidence read does not answer the question.',
    fields: ['reasoning.unanswered.text'], test: (f) => (isObj(f.model) && f.model.unanswered ? count(1, [f.model.unanswered]) : null) },
  { id: 'partial', fold: 'never', words: 'This is a partial answer: the research stopped before it finished.',
    fields: ['limitations', 'task.status'], test: (f) => {
      const stopped = f.limitations === U ? U : f.limitations.some((x) => STOPPED.test(x));
      if (STOPPED_TASKS.includes(f.taskStatus) || stopped === true) return count(1);
      return f.taskStatus === U || stopped === U ? U : null;
    } },
  { id: 'not-fresh', fold: 'never', words: 'The sources may be out of date for this question.',
    fields: ['freshness.satisfied'], test: (f) => {
      if (f.freshness === U || (f.freshness && f.freshness.satisfied === U)) return U;
      return f.freshness && f.freshness.satisfied === false ? count(1) : null;
    } },
  { id: 'not-live', fold: 'never', words: 'Read from the cache, not checked live now.',
    fields: ['live', 'sources[].retrieval_mode'], test: (f) => {
      const pool = citedSources(f);
      if (pool !== U && pool.some((s) => s.mode === 'cache')) return count(pool.filter((s) => s.mode === 'cache').length || 1);
      if (f.live === false && pool !== U && pool.length) return count(1);
      if (pool !== U && pool.some((s) => s.mode === U)) return U;     // a source read in a way not said (REVIEW_S2B1 m8)
      return f.live === U || pool === U ? U : null;
    } },
  { id: 'single-source', fold: 'never', words: 'Part of this answer rests on a single source.',
    fields: ['answer[].status', 'findings[].status', 'reasoning.answer[].states', 'uncertainties', 'sources[].cited'],
    test: (f) => {
      // one cited source: UNKNOWN where the source does not say which sources were cited (Pocket)
      const one = f.sources === U || f.sources.some((s) => s.cited === U) ? U : f.sources.filter((s) => s.cited).length === 1 ? count(1) : null;
      return any(statementsWith(f, (a) => a.status === 'single_source', 'status'),
        sentencesWith(f, (s) => s.states.includes('single_source')),  // a legacy sentence state
        fromList(opener(f, OPENERS[0]), () => true, (x) => x), one);
    } },
  // not named by V3-3; doubts about what the answer says, so never folded
  // N1 (REVIEW_S2A second review): the answer monitor's judgement, said in words beside the document it causes
  { id: 'weak-evidence', fold: 'never', words: 'The answer check found that the evidence read is not enough for a confident answer.',
    fields: ['monitoring.below_threshold', 'monitoring.decision', 'monitoring.sufficiency.enough', 'monitoring.sufficiency.why'],
    test: (f) => (f.monitor === U || f.monitor === undefined ? U : f.monitor && f.monitor.weak ? count(1, f.monitor.why === U ? [] : f.monitor.why) : null) },
  // LIVING S2b-1 (reader case 15): the question names a period and the answer rests on nothing dated inside it
  { id: 'outside-period', fold: 'never', words: 'Nothing this answer rests on is dated within the period the question asks about.',
    fields: ['reasoning.period.text', 'reasoning.period.undated', 'reasoning.period.search_dated'], test: (f) => {
      const w = isObj(f.model) ? f.model.period : U;
      if (w === U || w === undefined) return U;
      if (w === null) return null;
      return count(1, [w.text, w.undated === U ? null : w.undated ? `${plural(w.undated, 'statement is', 'statements are')} undated` : null,
        w.searchDated === U ? null : w.searchDated ? `${plural(w.searchDated, 'statement is', 'statements are')} dated only by a search engine` : null]);
    } },
  { id: 'insufficient', fold: 'never', words: 'The evidence for part of this answer is insufficient.',
    fields: ['answer[].status', 'findings[].status', 'answer[].verification.state', 'findings[].verification.state',
      'reasoning.answer[].states', 'reasoning.answer[].insufficiency'],
    test: (f) => any(statementsWith(f, (a) => a.status === 'insufficient' || a.state === 'insufficient', ['status', 'state']),
      sentencesIn(f, 'insufficient'), sentencesWith(f, (s) => s.insufficiency === true, 'insufficiency')) },
  { id: 'temporally-unresolved', fold: 'never', words: 'Whether this is still true now is not established.',
    fields: ['answer[].verification.state', 'findings[].verification.state', 'verdict.state', 'reasoning.answer[].states'],
    test: (f) => any(statementsWith(f, (a) => a.state === 'temporally_unresolved', 'state'), sentencesIn(f, 'temporally_unresolved'),
      verdictIs(f, 'temporally_unresolved')) },
  { id: 'not-evaluated', fold: 'never', words: 'The claim was not evaluated (a judgement, or no usable evidence).',
    fields: ['verdict.state', 'answer[].verification.state', 'findings[].verification.state', 'reasoning.answer[].states'],
    test: (f) => any(verdictIs(f, 'not_evaluated'), statementsWith(f, (a) => a.state === 'not_evaluated', 'state'), sentencesIn(f, 'not_evaluated')) },
  { id: 'model-answer', fold: 'never', words: 'No model-written answer passed the checks; the quoted evidence is shown.',
    fields: ['reasoning.status', 'reasoning.abstained'],
    test: (f) => {
      const m = f.model;
      if (!isObj(m)) return null;
      if (m.status === 'rejected' || m.abstained === true) return count(1);
      return m.status === U ? U : null;
    } },
  { id: 'model-unavailable', fold: 'never', words: 'No model-written answer is available; the quoted evidence is shown.',
    fields: ['reasoning.status'],
    test: (f) => {
      const m = f.model;
      if (!isObj(m)) return null;
      if (['degraded', 'unavailable', 'error', 'unauthorised', 'no_evidence'].includes(m.status)) return count(1);
      return m.status === U ? U : null;
    } },
  { id: 'rules-note', fold: 'never', words: 'A rules note says what the evidence does not establish.',
    // only a verdict note (TR1); a sense note alone is the word-sense row's, said once there
    fields: ['reasoning.note.text', 'verdict.state', 'sense.note'], test: (f) => {
      const kind = noteKind(f);
      return kind === U ? U : kind === 'not-established' ? count(1, [f.model.note]) : null;
    } },
  { id: 'caution-lines', fold: 'never', words: 'Some statements rest on sources that cannot be shown to be independent.',
    fields: ['task.caution'], test: (f) => {
      if (f.caution === U) return U;
      const lines = [...f.caution.answer.filter(Boolean), f.caution.verdict].filter(Boolean);
      return count(lines.length, lines);
    } },
  { id: 'injection', fold: 'never', words: 'A source held text aimed at the reader; that text was set aside.',
    fields: ['sources[].flags.injection', 'uncertainties'],
    test: (f) => any(sourcesWith(f, 'injection', (v) => v > 0), fromList(opener(f, OPENERS[5]), () => true),
      fromList(opener(f, OPENERS[6]), () => true)) },
  { id: 'future-date', fold: 'never', words: 'A source gave a publication date in the future; that date was set aside.',
    fields: ['sources[].future_published_at'], test: (f) => sourcesWith(f, 'future') },
  { id: 'followup', fold: 'never', words: 'Your question was read as a follow-up to the one before.',
    fields: ['task.resolved_followup'], test: (f) => (f.followup === U ? U : f.followup ? count(1, [f.followup.question]) : null) },
  { id: 'budget', fold: 'never', words: 'The research budget ran out before everything was read.',
    fields: ['limitations'], test: (f) => fromList(f.limitations, (x) => BUDGET.test(x), (x) => x) },
  // lead decision (e): a failed search engine, site or rate limit is never folded, in every report alike
  { id: 'retrieval-failures', fold: 'never', words: 'Some searches or sources failed or were refused, so evidence may be missing.',
    fields: ['limitations', 'uncertainties'],
    test: (f) => any(fromList(f.limitations, isFailure, (x) => x), fromList(f.uncertainties, (x) => FAILURE_NOTE.test(x), (x) => x)) },
  { id: 'other-uncertainties', fold: 'never', words: 'Other uncertainties are stated.',
    fields: ['uncertainties'], test: (f) => fromList(f.uncertainties, (x) => !OPENERS.some((re) => re.test(x)), (x) => x) },
  // the rows that may fold: V3-3's mild list, then notes about how a source was read
  { id: 'undated', fold: 'may', words: 'Some sources are undated.',
    fields: ['sources[].published_at', 'uncertainties'],
    test: (f) => {
      const pool = citedSources(f);
      return any(pool === U || pool.some((s) => s.dated === U) ? U : count(pool.filter((s) => !s.dated).length, pool.filter((s) => !s.dated).map((s) => s.domain)),
        fromList(opener(f, OPENERS[2]), () => true));
    } },
  { id: 'truncated', fold: 'may', words: 'Some sources were cut short when read.',
    fields: ['sources[].flags.truncated', 'sources[].flags.truncated_extraction', 'uncertainties'],
    test: (f) => any(sourcesWith(f, 'truncated'), fromList(opener(f, OPENERS[3]), () => true)) },
  { id: 'provisional', fold: 'may', words: 'Some statements are provisional.',
    fields: ['answer[].status', 'findings[].status', 'uncertainties'],
    test: (f) => any(statementsWith(f, (a) => a.status === 'provisional', 'status'), fromList(opener(f, OPENERS[4]), () => true)) },
  { id: 'word-sense', fold: 'may', words: 'The question was read in one sense of a name that has several.',
    fields: ['sense.label', 'sense.sense', 'sense.note', 'uncertainties'],
    test: (f) => (f.sense === U ? U : f.sense ? count(1, [f.sense.label, f.sense.note]) : fromList(opener(f, OPENERS[7]), () => true, (x) => x)) },
  { id: 'hedges', fold: 'may', words: 'Some sentences are hedged.',
    fields: ['reasoning.answer[].hedged'], test: (f) => {
      if (!isObj(f.model) || f.model.sentences === U) return U;
      if (f.model.sentences.some((s) => s.hedged === U)) return f.model.sentences.length ? U : null;
      return sentencesWith(f, (s) => s.hedged === true);
    } },
  { id: 'set-aside', fold: 'may', words: 'Some pages were set aside as being about something else.',
    fields: ['set_aside', 'sense.set_aside'], test: (f) => (f.setAside === U ? U : count(f.setAside)) },
  { id: 'limitations', fold: 'may', words: 'Limits of this research are stated.',
    fields: ['limitations'],
    test: (f) => fromList(f.limitations, (x) => !isFailure(x) && !STOPPED.test(x) && !BUDGET.test(x), (x) => x) },
  { id: 'gaps', fold: 'may', words: 'Gaps in the evidence are named.',
    fields: ['reasoning.gaps[].text'], test: (f) => (!isObj(f.model) || f.model.gaps === U ? U : fromList(f.model.gaps, () => true, (x) => x)) },
  { id: 'rejected-sentences', fold: 'may', words: 'Some model sentences failed the checks and are not shown.',
    fields: ['reasoning.rejected'], test: (f) => (!isObj(f.model) || f.model.rejected === U ? U : count(f.model.rejected)) },
  { id: 'search-date', fold: 'may', words: "A source's date comes from the search engine, not the page.",
    fields: ['sources[].date_source'], test: (f) => sourcesWith(f, 'searchDate') },
  { id: 'tertiary', fold: 'may', words: 'An encyclopedia (a tertiary source) is among the sources.',
    fields: ['sources[].source_type'], test: (f) => sourcesWith(f, 'tertiary') },
  { id: 'needs-javascript', fold: 'may', words: 'A page needed JavaScript and may have been read in part.',
    fields: ['sources[].flags.js_suspected'], test: (f) => sourcesWith(f, 'js') },
  { id: 'hidden-removed', fold: 'may', words: 'Hidden text was removed from a page before it was read.',
    fields: ['sources[].flags.hidden_removed'], test: (f) => sourcesWith(f, 'hidden', (v) => v > 0) },
  { id: 'read-not-cited', fold: 'may', words: 'Some sources were read but not cited.',
    fields: ['sources[].cited'], test: (f) => sourcesWith(f, 'cited', (v) => v === false) },
].map((row, i) => Object.freeze({ ...row, severity: i + 1, fields: Object.freeze(row.fields) })));
const CAUTION_BY_ID = new Map(CAUTIONS.map((row) => [row.id, row]));

// ---- the conflict cautions in one sentence (ADR-151) ----------------------------------------------------------------
// Five rows say that sources conflict, each a different fact. Where several apply, the pages say them as one sentence
// that keeps every fact: what the sources contradict (the checked claim, a statement in the answer), that they are
// divided among themselves, and that credible ones conflict with neither side ahead. A row is left unsaid only where
// the sentence already says it: "some contradict each other" beside "disagree about part of this answer" or
// "credible sources conflict". Contradicting the claim or a statement alone never says the sources are divided, and the
// joined sentence says "Sources", not the claim row's "The sources", which beside a division would read as all of them.
// Only the words are joined: the response keeps every row (validateResponse), and so does the trust line's count.
// These are also the rows beside which the trust line may not say anything but that the sources disagree (M2).
export const DISAGREEMENT = Object.freeze(['contested', 'claim-disputed', 'contradictions', 'conflicting', 'verdict-disputed']);
export function conflictWords(ids) {
  const has = (id) => ids.includes(id);
  const held = DISAGREEMENT.filter(has);
  if (held.length < 2) return held.length ? CAUTION_BY_ID.get(held[0]).words : null;
  const weighed = 'credible sources conflict, and neither side clearly outweighs the other';
  const claim = has('verdict-disputed') ? 'contradict the claim that was checked' : null;
  const part = has('contested') ? 'disagree about part of this answer' : null;
  const statement = has('claim-disputed') ? (part ? 'contradict a statement in it' : 'contradict a statement in this answer') : null;
  const said = claim && statement && !part ? [`${claim} and a statement in this answer`] : [claim, part, statement].filter(Boolean);
  let head = said.length ? `Sources ${said.length > 1 ? `${said.slice(0, -1).join(', ')} and ${said.at(-1)}` : said[0]}` : null;
  if (head && has('contradictions') && !part && !has('conflicting')) head += ', and some contradict each other';
  if (!has('conflicting')) return `${head}.`;
  return head ? `${head}; ${weighed}.` : CAUTION_BY_ID.get('conflicting').words;
}

// The report fields that are not cautions, each with why (V3-3's allow-list, M1 of REVIEW_S2A): every key path the
// report builders emit, at every depth, is a field a CAUTIONS row reads or is named here. A path names itself and its
// list elements (x[]) only, never what lies under it (tests/presence/test_answer_model.py walks every key).
const each = (paths, why) => Object.fromEntries(paths.map((p) => [p, why]));
const QUOTE_SIDE = ['citation', 'domain', 'event_at', 'id', 'kind', 'published_at', 'source_type', 'text', 'type'];
export const NOT_CAUTIONS = Object.freeze({
  ...each(['service_date', 'service_date.date', 'service_date.zone'],
    'the requested calendar day and time zone. Host calendar assumptions appear in limitations and freshness.satisfied records missing current evidence'),
  ...each(['evidence_map', 'evidence_map[].part', 'evidence_map[].candidate_findings', 'evidence_map[].citations'],
    'links from question parts to findings and sources. Missing evidence is listed in limitations'),
  'evidence_map[].conflicts': 'indexes of existing contested findings already counted by status and verification state',
  ...each(['observation', 'observation.checked_at', 'observation.field', 'observation.available'],
    'device version check details. A failed observation is stated in the answer and limitations'),
  'sources[].release_field': 'the name of the registry field that supplied the cited version',
  ...each(['context_budget', 'context_budget.estimate', 'context_budget.reserve', 'context_budget.dropped'],
    'prompt sizing and counts of omitted optional memory records. Required evidence and corrections stay intact'),
  question: 'what was asked', mode: 'the kind of research', as_of: 'when the report was written', generated_by: 'who wrote the answer, as reasoning.generated_by: it decides the form (model-answer-not-used)',
  ...each(['answer[].text', 'findings[].statement'], 'the statement itself'),
  ...each(['answer[].type', 'findings[].type'], 'quote or template'),
  ...each(['answer[].citations', 'findings[].citations'], 'its sources'),
  ...each(['answer[].corroborating', 'findings[].corroborating'], 'its supporting sources'),
  'findings[].related': 'sources about the same subject, not cited as support',
  ...each(['answer[].confidence', 'findings[].confidence'], 'a number; its doubt is status and verification.state'),
  ...each(['answer[].uncertainty', 'findings[].uncertainty'], 'a number; as confidence'),
  ...each(['answer[].value', 'findings[].value'], 'a ranking number'),
  ...each(['answer[].copies', 'findings[].copies'], 'copies against independent sources: said in words by the caution lines (task.caution)'),
  ...each(['answer[].independent_sources', 'findings[].independent_sources'], 'as copies'),
  ...each(['answer[].verification.basis', 'findings[].verification.basis'], 'why the state was given'),
  ...each(['answer[].verification.category', 'findings[].verification.category'], 'the kind of claim'),
  ...each(['answer[].verification.reason', 'findings[].verification.reason'], 'why the state was given, in the evidence view'),
  ...each(['answer[].notable', 'findings[].notable'], 'a statement listed for a request without a question; the lead says so'),
  ...each(['answer[].knowledge_id', 'findings[].knowledge_id'], 'the stored item it came from'),
  ...each(['answer[].knowledge_status', 'findings[].knowledge_status'], "the stored item's review state; a provisional one makes status provisional (orchestrator.py _mark_knowledge_status)"),
  'findings[].kind': 'statement, metadata, interpretation', 'findings[].key': 'the cluster key', 'findings[].claims': 'its claim ids, for the evidence map',
  'findings[].package': 'the package it is about', 'findings[].published_at': 'a date; the doubts are undated and not-fresh',
  'findings[].event_at': 'the date of the event it names, never a timeline (CRITIC finding 4)',
  'findings[].superseded': 'a newer release of the same package was read: it is ordered after it (C-02); the newer one is the answer',
  'findings[].section': 'findings or interpretations, in a scientific report',
  'comparison.items': 'the two things compared', 'comparison.rows[].aspect': 'the aspect compared',
  ...Object.fromEntries(['A', 'B'].flatMap((s) => [[`comparison.rows[].${s}.text`, 'the content of the compare form'],
    [`comparison.rows[].${s}.type`, 'quote or template'], [`comparison.rows[].${s}.citations`, 'its sources'],
    [`comparison.rows[].${s}.confidence`, 'a number; as confidence'],
    [`comparison.rows[].${s}.status`, "the status of the same cluster's finding (synthesis.py _comparison picks from ranked), read there"]])),
  'comparison.rows[].status': 'a per-side status map; the same clusters as findings[], read there',
  ...each(['methodology[].source', 'methodology[].design', 'methodology[].sample', 'methodology[].kind', 'methodology[].preprint',
    'methodology[].year'], 'the content of the scientific document (scientific-methodology: document)'),
  'freshness.class': 'what freshness was required', 'freshness.window_seconds': 'as class', 'freshness.ttl_seconds': 'as class',
  'freshness.required_seconds': 'as class', 'freshness.newest_source_at': 'a date; the doubt is freshness.satisfied',
  'freshness.observed_at': 'as newest_source_at',
  'sources[].n': 'its number', 'sources[].title': 'its title', 'sources[].url': 'its address', 'sources[].domain': 'its site',
  'sources[].kind': 'page, pdf, api, feed', 'sources[].retrieved_at': 'when it was read', 'sources[].modified_at': 'a revision date, never shown as publication',
  'sources[].modified_source': 'where modified_at came from',
  'sources[].date_note': 'why a date was set aside or what a modification date is; the doubts are future_published_at and published_at',
  'sources[].search_published_at': 'the date itself; the doubt is date_source',
  'sources[].flags.boilerplate_removed': 'page furniture removed', 'sources[].flags.zero_width_removed': 'invisible characters removed; counted in hidden_removed (extract.py :792)',
  'sources[].flags.reordered_blocks_removed': 'text shown out of order, removed; counted in hidden_removed (extract.py :792)',
  'sources[].flags.reordered_lines_removed': 'as reordered_blocks_removed',
  'sources[].flags.quarantined_sentences': 'the sentences set aside for an injection finding: the injection row',
  'sources[].flags.quarantined_markdown_sentences': 'as quarantined_sentences',
  'sources[].flags.quarantined_title': 'the title held an injection: flags.injection lists it (safety.py :186-188), the injection row',
  'sources[].flags.injection[].pattern': 'what was found; the injection row says that something was', 'sources[].flags.injection[].count': 'as pattern',
  'verdict.statement': 'the claim checked', 'verdict.citations': 'its sources', 'verdict.confidence': 'a number; the doubt is label and state',
  'verdict.supporting': 'claim ids', 'verdict.contradicting': 'claim ids; every one is listed in contradictions[] (S-09); read by the verdict sentence to tell which contradictions bear on the claim',
  'verdict.independent_groups.supporting': 'the groups for; the doubt is the groups against', 'verdict.basis': 'why the state was given', 'verdict.category': 'the kind of claim',
  'verdict.category_reason': 'as category', 'verdict.aspect': 'which aspect was checked', 'verdict.shape': 'event, value or version',
  'verdict.reasons': 'how the verdict was reached, under How this was made', 'verdict.summary': 'the verdict in words',
  'verdict.advisory_check': 'a registry check', 'verdict.timeframe': 'the dates behind verdict.state (temporally unresolved)',
  ...Object.fromEntries(['a', 'b'].flatMap((s) => QUOTE_SIDE.map((k) => [`contradictions[].${s}.${k}`, 'one side of the contradiction, drawn in it']))),
  'contradictions[].values': 'the values that differ', 'contradictions[].assessment': 'which side the report leans to; the contradiction is said either way',
  'contradictions[].verdict': 'the contradiction bears on the checked claim: read by the verdict sentence (lead decision (d)), not a caution of its own',
  'reasoning.answer[].text': 'the model sentence', 'reasoning.answer[].citations': 'its sources', 'reasoning.answer[].claims': "the bundle's claim ids",
  'reasoning.answer[].attributed': 'the attribution the code appended; hedges says it',
  'reasoning.generated_by': 'who wrote the answer: it decides the form (model-answer-not-used)', 'reasoning.label': 'a fixed label',
  'reasoning.reason': 'the technical reason behind reasoning.status, under How this was made',
  'reasoning.unanswered.by': 'who wrote the note (rules)', 'reasoning.note.by': 'as unanswered.by', 'reasoning.gaps[].by': 'who named the gap',
  'reasoning.period.by': 'as unanswered.by', 'reasoning.period.window_seconds': 'the period; its words are the text',
  'reasoning.period.claims': 'how many claims the answer rests on; the doubt is the text',
  'reasoning.rejected[].text': 'a refused sentence, never shown as an answer', 'reasoning.rejected[].reasons': 'why it was refused',
  ...each(['reasoning.critique.judged', 'reasoning.critique.reason', 'reasoning.critique.restatements', 'reasoning.critique.status'], 'how the self-check ran; a flag it raised is reasoning.answer[].flag'),
  ...each(['reasoning.usage.answer_tokens_per_second', 'reasoning.usage.calls', 'reasoning.usage.completion_tokens', 'reasoning.usage.first_token_ms',
    'reasoning.usage.latency_ms', 'reasoning.usage.model', 'reasoning.usage.prompt_tokens'], 'model calls and tokens'),
  'reasoning.presentation': "the owner's instruction on how to write; never a form choice (R4)",
  ...each(['usage.browser_sessions', 'usage.bytes', 'usage.pages', 'usage.queries', 'usage.render_requests', 'usage.requests', 'usage.seconds', 'usage.tokens'], 'what was spent; running out is a limitation line (the budget row)'),
  ...each(['usage.prefetch_unused_requests', 'usage.prefetch_unused_bytes'], 'pages read ahead and not used: spent, not evidence'),
  budget: 'what could be spent (null in a research report)',
  ...each(['budget.max_browser_sessions', 'budget.max_bytes', 'budget.max_concurrency', 'budget.max_context_tokens', 'budget.max_depth', 'budget.max_pages',
    'budget.max_queries', 'budget.max_render_requests', 'budget.max_requests', 'budget.max_seconds'], 'a limit of the run'),
  ...each(['context_pack.items[].citations', 'context_pack.items[].confidence', 'context_pack.items[].content.notice', 'context_pack.items[].content.source',
    'context_pack.items[].content.text', 'context_pack.items[].content.untrusted', 'context_pack.items[].status', 'context_pack.items[].type',
    'context_pack.sources[].domain', 'context_pack.sources[].n', 'context_pack.sources[].published_at', 'context_pack.sources[].title',
    'context_pack.sources[].release_field', 'context_pack.sources[].retrieved_at',
    'context_pack.sources[].url', 'context_pack.tokens', 'context_pack.uncertainty'], 'what an agent is handed (MCP); a copy of answer and sources'),
  ...each(['consolidation.contested[].hypothesis_id', 'consolidation.contested[].key', 'consolidation.contested[].knowledge_id', 'consolidation.contested[].pending_id',
    'consolidation.contested[].reason', 'consolidation.contested[].state', 'consolidation.held[].hypothesis_id', 'consolidation.held[].key',
    'consolidation.held[].reasons', 'consolidation.held[].statement', 'consolidation.held[].status', 'consolidation.held[].verification',
    'consolidation.pending', 'consolidation.questions_deferred', 'consolidation.review_question', 'consolidation.strengthened', 'consolidation.superseded',
    'consolidation.unchanged', 'consolidation.shadow_would_hold', 'consolidation.shadow_would_admit'], 'what this research did to stored knowledge, after the answer'),
  'consolidation.provisional': 'knowledge waiting for review: the review link (document section review)',
  'memory.answered_from_memory': 'where the answer came from: the memory form', 'memory.knowledge_ids': 'the items it rests on',
  'memory.provisional_ids': 'provisional items: their answer items carry status provisional (the provisional row)', 'memory.reasons': 'why memory was used',
  'monitoring.sufficiency.shown': 'what the monitor showed itself; its judgement is the weak-evidence row',
  ...each(['monitoring.kind', 'monitoring.score', 'monitoring.confidence', 'monitoring.confidence_note', 'monitoring.claim_probability',
    'monitoring.claim_probability_basis', 'monitoring.calibration.applied', 'monitoring.calibration.fitted_on', 'monitoring.calibration.stratum',
    'monitoring.threshold', 'monitoring.selective_basis', 'monitoring.statement', 'monitoring.target_risk', 'monitoring.note', 'monitoring.version'],
  "the monitor's numbers and settings; its judgement is below_threshold"),
  ...each(['agreement', 'contradictions', 'critique', 'evidence', 'guard', 'independence', 'stale', 'state'].map((k) => `monitoring.components.${k}`), 'a term of the monitor\'s score'),
  ...each(['escalated', 'guard_refused', 'max_pages', 'pages', 'pages_after_last_gain', 'queries', 'requests', 'stopped_early', 'verified_after_page',
    'verified_gain_per_page'].map((k) => `monitoring.depth.${k}`), 'how deep the run read'),
  ...each(['agreement.agrees', 'agreement.disagrees', 'answered_from_memory', 'contradicting_groups', 'contradictions', 'critique.flagged', 'critique.kept',
    'critique.removed', 'critique.status', 'guard.abstained', 'guard.kept', 'guard.refused', 'guard.status', 'independence.circular', 'independence.citations',
    'independence.effective_groups', 'independence.families', 'independence.groups', 'independence.one_family', 'kind', 'posterior', 'stale', 'state',
    'supporting_groups'].map((k) => `monitoring.signals.${k}`), "an input of the monitor; each is read from the report's own fields, which the rows read"),
  'sense.name': 'the name read in one sense', 'sense.by': 'how the sense was chosen', 'sense.others': 'the other senses; the note says them',
  'sense.sources': 'which sense each page was about (keys are addresses)',
  ...each(['title', 'url', 'domain', 'published_at', 'date', 'date_source', 'found_by'].map((k) => `unread_headlines[].${k}`), 'a headline seen and not read; a limitation line says so'),
  dependencies: 'a dependency check: its table is the content (rule table-report: document)',
  ...each(['baseline_task', 'since', 'unchanged', 'pages[].url', 'pages[].content_changed', 'pages[].added', 'pages[].removed'].map((k) => `change.${k}`),
    'a change check: the content of the revision form (its before and after); malformed, the document'),
  ...each(['episode', 'outcome', 'channel', 'steps', 'levels', 'reflex', 'skill', 'reason', 'undo', 'checked', 'independent', 'not_checked']
    .map((k) => `action.${k}`), "an action's result: the content of the outcome form, whose state is its words; its limits are limitation lines"),
});

function evaluate(facts) {
  const applies = [], unknown = [];
  if (!isObj(facts) || facts.schema !== FACTS || facts.report !== true) return { applies, unknown };
  for (const row of CAUTIONS) {
    let got;
    try { got = row.test(facts); } catch { got = U; }
    if (got === U) unknown.push(row.id);
    else if (got) {
      applies.push({ id: row.id, words: row.words, severity: row.severity, neverFolded: row.fold === 'never',
        count: got.count, detail: got.detail.map((d) => text(d, 300)).filter(Boolean) });
    }
  }
  return { applies, unknown };
}

export function cautions(facts) {
  return evaluate(facts).applies;
}

export function unknownCautions(facts) {
  return evaluate(facts).unknown;
}

// ---- the response (nsf.response/1) -----------------------------------------------------------------------------------

const VERDICT_WORDS = { supported: 'Supported', disputed: 'Disputed', contested: 'Contested', insufficient: 'Not enough evidence',
  conflicting: 'Conflicting', temporally_unresolved: 'Not established for now', not_evaluated: 'Not evaluated' };
export const DISCLOSURES = Object.freeze({ sources: 'Sources', evidence: 'Evidence', limits: 'Limits and uncertainties',
  how: 'How this was made', full: 'Full report' });
const MEMORY_NOTE = 'From what I already know.';
const MEMORY_ACTION = 'Research this on the web now';
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function sentenceBlocks(f) {
  return f.model.sentences.map((s) => ({ type: 'sentence', text: s.text, citations: s.citations, states: s.states.slice(0, 8),
    flagged: s.flagged }));
}

// Each answer item and finding not word for word a lead sentence, with the caution rows its own status and state carry
// (lead decision (b)); what this source does not say about it is named.
function itemBlocks(f) {
  return underLead(f).map((a) => {
    const ids = [ITEM_STATUS[a.status], ITEM_STATE[a.state]].filter(Boolean);
    return { type: 'item', text: a.text, citations: a.citations,
      cautions: CAUTIONS.filter((row) => ids.includes(row.id)).map((row) => row.id),
      notKnownHere: [a.status === U ? 'status' : null, a.state === U ? 'state' : null].filter(Boolean) };
  });
}

// lead decision (d): "<Verdict>." and then what contradicts what, in words the data supports: a contradiction is said
// to concern the checked claim only when the report says so (a contradicting group, or contradictions[].verdict)
function verdictLead(f) {
  const v = f.verdict;
  const key = v.state && v.state !== U && VERDICT_WORDS[v.state] ? v.state : v.label;
  const word = VERDICT_WORDS[key] ?? 'Verdict';
  const about = f.contradictions.filter((c) => c.aboutClaim).length;
  const others = f.contradictions.length - about;
  const groups = v.groups.contradicting;
  const parts = [`${word}.`];
  if (groups > 0) parts.push(`${plural(groups, 'group of sources contradicts', 'groups of sources contradict')} the checked claim.`);
  else if (about > 0) parts.push(`The sources contradict the checked claim on ${plural(about, 'point', 'points')}.`);
  if (others > 0) {
    parts.push(`The sources contradict each other on ${plural(others, groups + about > 0 ? 'other point' : 'point', groups + about > 0 ? 'other points' : 'points')}.`);
  }
  parts.push(`${CLAIM_CHECKED} ${v.statement || 'not recorded'}.`);
  return { word, key, about, lead: parts.join(' ') };
}
const CLAIM_CHECKED = 'Claim checked:';

const OUTCOME_WORDS = { checked: 'Checked', 'acted-not-checked': 'Acted; not checked', 'not-done': 'Not done' };
const lines = (f, prefix) => (Array.isArray(f.limitations) ? f.limitations.filter((x) => x.startsWith(prefix)).slice(0, 40) : []);

function bodyOf(form, f) {
  switch (form) {
    case 'outcome': {
      const a = f.action, did = f.lead || '';
      return { lead: `${OUTCOME_WORDS[a.state]}.${did ? ` ${did}` : ''}`, blocks: [{ type: 'outcome', state: a.state, did,
        done: DONE_LINES.flatMap((prefix) => lines(f, prefix)).slice(0, 40),
        checked: lines(f, CHECK_LINES.checked), notChecked: lines(f, CHECK_LINES.notChecked), undo: a.undo }] };
    }
    case 'revision': {
      const c = f.change;
      const pages = c.pages.filter((p) => p.before.length + p.after.length > 0);
      const count = (k) => pages.reduce((n, p) => n + p[k].length, 0);
      const byUrl = new Map((Array.isArray(f.sources) ? f.sources : []).filter((s) => s.n !== null && s.url).map((s) => [s.url, s.n]));
      return { lead: `Changed since ${c.since}: on ${plural(pages.length, 'page', 'pages')}, ${plural(count('before'), 'statement', 'statements')} `
          + `no longer there, ${plural(count('after'), 'statement', 'statements')} new.`,
        blocks: [{ type: 'revision', since: c.since }, ...pages.slice(0, 40).map((p) => ({ type: 'change', url: p.url,
          source: byUrl.get(p.url) ?? -1, before: p.before, after: p.after }))] };
    }
    case 'dispute': {
      const v = f.verdict;
      const key = v.state && v.state !== U && VERDICT_WORDS[v.state] ? v.state : v.label;
      const word = VERDICT_WORDS[key] ?? 'Verdict';
      const sides = disputeSides(f);
      const { supporting: pro, contradicting: con } = v.groups;
      return { lead: `${word}: ${plural(pro, 'independent group of sources supports', 'independent groups of sources support')} the checked `
          + `claim and ${con} ${con === 1 ? 'contradicts' : 'contradict'} it. ${CLAIM_CHECKED} ${v.statement || 'not recorded'}.`,
        blocks: [{ type: 'dispute', word, state: key, statement: v.statement, supporting: pro, contradicting: con },
          { type: 'side', side: 'for', ...sides.for }, { type: 'side', side: 'against', ...sides.against }] };
    }
    case 'verdict': {
      const { word, key, about, lead } = verdictLead(f);
      return { lead, blocks: [{ type: 'verdict', word, state: key, statement: f.verdict.statement, citations: f.verdict.citations,
        supporting: f.verdict.groups.supporting, contradicting: f.verdict.groups.contradicting,
        contradictions: f.contradictions.length, aboutClaim: about }, ...sentenceBlocks(f), ...itemBlocks(f)] };
    }
    case 'compare': {
      const c = f.comparison;
      const cell = (x) => (x ? { text: x.text, citations: x.citations } : { text: '', citations: [] });
      return { lead: `${c.a || 'A'} and ${c.b || 'B'}, compared on ${plural(c.rows.length, 'aspect', 'aspects')}.`,
        blocks: [{ type: 'compare', a: c.a, b: c.b }, ...c.rows.map((row) => ({ type: 'row', aspect: row.aspect, A: cell(row.A), B: cell(row.B) })),
          ...sentenceBlocks(f), ...itemBlocks(f)] };
    }
    case 'memory':
      return { lead: f.model.sentences.map((s) => s.text).join(' '),
        blocks: [...sentenceBlocks(f), { type: 'note', words: MEMORY_NOTE }, { type: 'action', id: 'research-web', words: MEMORY_ACTION },
          ...itemBlocks(f)] };
    case 'brief':
      return { lead: f.model.sentences.map((s) => s.text).join(' '), blocks: [...sentenceBlocks(f), ...itemBlocks(f)] };
    case 'findings':
      return { lead: f.model.sentences[0].text, blocks: [...sentenceBlocks(f), ...itemBlocks(f)] };
    default:
      return { lead: '', blocks: [{ type: 'document', sections: documentSections(f) }] };
  }
}

// The sections today's report draws (console.js reportBody order), for the ones the facts know to be there.
function documentSections(f) {
  if (!isObj(f) || f.report !== true) return [];
  const n = (x) => (Array.isArray(x) ? x.length : 0);
  const m = isObj(f.model) ? f.model : {};
  return [
    ['model-answer', m.by === 'model' && n(m.sentences) > 0], ['answer', n(f.items) > 0 || Boolean(f.lead)],
    ['verdict', isObj(f.verdict) && n(f.sources) > 0], ['comparison', isObj(f.comparison) && n(f.comparison.rows) > 0],
    ['methodology', typeof f.methodology === 'number' && f.methodology > 0], ['contradictions', n(f.contradictions) > 0],
    ['uncertainties', n(f.uncertainties) > 0], ['limitations', n(f.limitations) > 0], ['freshness', isObj(f.freshness)],
    ['sources', true], ['review', typeof f.review === 'number' && f.review > 0],
  ].filter(([, on]) => on).map(([name]) => name);
}

export const TRUST_VALUES = Object.freeze({ agree: ['disagree', 'no-disagreement-found', 'one-source', 'none-read', U],
  retrieval: ['live', 'cache', 'none-read', U], written: ['model', 'quoted', U], finished: ['yes', 'no', U],
  evidence: ['weak', 'not-judged-weak', U] });
const STOPPED_WORDS = 'stopped before it finished';
const NOT_KNOWN_FINISHED = 'whether the research finished is not known here';
const WEAK_WORDS = 'The answer check found the evidence not enough';
const LIVE_WORDS = 'read live';
const ASSURANCE = /no disagreement|each sentence checked/;

// Every part is read from the facts, never from the caution rows, so that validateResponse can check the two against
// each other.
function trustOf(f, applies, unknown) {
  const sources = Array.isArray(f.sources) ? f.sources : null;
  const cited = sources ? (sources.some((s) => s.cited === U) ? null : sources.filter((s) => s.cited).length) : null;
  const pool = sources ? (cited === null ? sources : sources.filter((s) => s.cited)) : null;
  const ids = new Set(applies.map((c) => c.id));
  const agree = DISAGREEMENT.some((id) => ids.has(id)) ? 'disagree'
    : DISAGREEMENT.some((id) => unknown.includes(id)) ? U
      : pool && pool.length > 1 ? 'no-disagreement-found' : pool && pool.length === 1 ? 'one-source' : 'none-read';
  // from the cache when a source read says so or the report says it was not live (the second read, case 09 on Pocket)
  const retrieval = !pool || f.live === U ? U : !pool.length ? 'none-read'
    : pool.some((s) => s.mode === 'cache') || f.live === false ? 'cache' : pool.some((s) => s.mode === U) ? U : 'live';
  const m = isObj(f.model) ? f.model : {};
  const written = m.by === 'model' && Array.isArray(m.sentences) && m.sentences.length && m.status !== U ? 'model'
    : m.by === U ? U : m.by === 'model' && m.status === U ? U : 'quoted';
  // finished only when the task says completed and no stop line says otherwise; a status not known or still running
  // is not finished, and said so (REVIEW_S2A m4)
  const stoppedLine = Array.isArray(f.limitations) && f.limitations.some((x) => STOPPED.test(x));
  const finished = STOPPED_TASKS.includes(f.taskStatus) || stoppedLine ? 'no'
    : f.taskStatus === 'completed' && f.limitations !== U ? 'yes' : U;
  // the answer monitor's judgement (N1): when it found the evidence weak, nothing in the line reads as assurance
  const evidence = f.monitor === U || f.monitor === undefined ? U : f.monitor && f.monitor.weak ? 'weak' : 'not-judged-weak';
  const weak = evidence === 'weak';
  const limits = (Array.isArray(f.limitations) ? f.limitations.length : 0) + (Array.isArray(f.uncertainties) ? f.uncertainties.length : 0);
  const words = [
    finished === 'no' ? `Research ${STOPPED_WORDS}` : finished === U ? NOT_KNOWN_FINISHED[0].toUpperCase() + NOT_KNOWN_FINISHED.slice(1) : null,
    weak ? WEAK_WORDS : null,
    sources === null ? 'Sources not known here' : sources.length ? `${plural(sources.length, 'source', 'sources')} read${cited !== null ? `, ${cited} cited` : ''}` : 'No sources were read',
    { disagree: 'the sources disagree', 'no-disagreement-found': weak ? null : 'no disagreement was found', 'one-source': 'one source',
      'none-read': null, [U]: 'agreement not known here' }[agree],
    { live: LIVE_WORDS, cache: 'partly or wholly from the cache', 'none-read': null, [U]: null }[retrieval],
    { model: weak ? 'written by the model from the evidence' : 'written by the model from the evidence, each sentence checked',
      quoted: 'quoted from the sources', [U]: 'how it was written is not known here' }[written],
    limits ? `${plural(limits, 'stated limit or uncertainty', 'stated limits and uncertainties')}` : null,
  ].filter(Boolean).map((w, i) => (i === 0 ? w[0].toUpperCase() + w.slice(1) : w)).join('; ');
  return { sources: sources ? sources.length : -1, cited: cited ?? -1, agree, retrieval, written, finished, evidence, limits,
    cautions: applies.length, notKnownHere: unknown.slice(), words: `${words}.` };
}

function disclosuresOf(f) {
  const sources = Array.isArray(f.sources) ? f.sources.length : -1;
  const limits = (Array.isArray(f.limitations) ? f.limitations.length : 0) + (Array.isArray(f.uncertainties) ? f.uncertainties.length : 0)
    + (Array.isArray(f.contradictions) ? f.contradictions.length : 0);
  return [{ id: 'sources', words: DISCLOSURES.sources, count: sources }, { id: 'evidence', words: DISCLOSURES.evidence, count: -1 },
    { id: 'limits', words: DISCLOSURES.limits, count: limits }, { id: 'how', words: DISCLOSURES.how, count: -1 },
    { id: 'full', words: DISCLOSURES.full, count: -1 }];
}

function build(facts, form, rule) {
  const f = isObj(facts) && facts.schema === FACTS ? facts : { report: false, question: '' };
  const { applies, unknown } = evaluate(f);
  const body = bodyOf(form, f);
  return { schema: SCHEMA, form, rule, question: typeof f.question === 'string' ? f.question : '', lead: body.lead,
    blocks: body.blocks, trust: trustOf(f, applies, unknown), cautions: applies, disclosures: disclosuresOf(f) };
}

const LAST_RESORT = Object.freeze({ schema: SCHEMA, form: 'document', rule: 'invalid-response', question: '', lead: '',
  blocks: [{ type: 'document', sections: [] }], trust: { sources: -1, cited: -1, agree: U, retrieval: U, written: U, limits: 0,
    finished: U, evidence: U, cautions: 0, notKnownHere: [], words: 'Nothing is known about this answer here.' }, cautions: [],
  disclosures: [{ id: 'sources', words: DISCLOSURES.sources, count: -1 }, { id: 'full', words: DISCLOSURES.full, count: -1 }] });

export function compose(facts) {
  try {
    const { form, rule } = chooseForm(facts);
    const r = build(facts, form, rule);
    if (validateResponse(r).ok) return r;
    const d = build(facts, 'document', 'invalid-response');
    if (validateResponse(d).ok) return d;
  } catch {
    // fall through to the last resort
  }
  return structuredClone(LAST_RESORT);
}

// ---- the validator ---------------------------------------------------------------------------------------------------

const BLOCK_KEYS = {
  sentence: { text: 's', citations: 'ints', states: 'strs', flagged: 'b' },
  verdict: { word: 's', state: 's', statement: 's', citations: 'ints', supporting: 'i', contradicting: 'i', contradictions: 'i', aboutClaim: 'i' },
  item: { text: 's', citations: 'ints', cautions: 'strs', notKnownHere: 'strs' },
  compare: { a: 's', b: 's' },
  row: { aspect: 's', A: 'cell', B: 'cell' },
  note: { words: 's' },
  action: { id: 's', words: 's' },
  document: { sections: 'strs' },
  revision: { since: 's' },
  change: { url: 's', source: 'i-', before: 'strs', after: 'strs' },
  dispute: { word: 's', state: 's', statement: 's', supporting: 'i', contradicting: 'i' },
  side: { side: 's', claims: 'cells', sources: 'sites' },
  outcome: { state: 's', did: 's', done: 'strs', checked: 'strs', notChecked: 'strs', undo: 'undos' },
};
const TRUST_KEYS = { sources: 'i-', cited: 'i-', agree: 's', retrieval: 's', written: 's', finished: 's', evidence: 's', limits: 'i', cautions: 'i',
  notKnownHere: 'strs', words: 's' };
const CAUTION_KEYS = { id: 's', words: 's', severity: 'i', neverFolded: 'b', count: 'i', detail: 'strs' };
const DISCLOSURE_KEYS = { words: 's', id: 's', count: 'i-' };
const TOP_KEYS = ['schema', 'form', 'rule', 'question', 'lead', 'blocks', 'trust', 'cautions', 'disclosures'];
const SECTIONS = new Set(['model-answer', 'answer', 'verdict', 'comparison', 'methodology', 'contradictions', 'uncertainties',
  'limitations', 'freshness', 'sources', 'review']);

function typed(value, type) {
  switch (type) {
    case 's': return typeof value === 'string' && value.length <= 4000;
    case 'b': return typeof value === 'boolean';
    case 'i': return Number.isInteger(value) && value >= 0;
    case 'i-': return Number.isInteger(value) && value >= -1;
    case 'ints': return Array.isArray(value) && value.length <= 40 && value.every((n) => Number.isInteger(n) && n >= 1);
    case 'strs': return Array.isArray(value) && value.length <= 40 && value.every((s) => typeof s === 'string' && s.length <= 4000);
    case 'cell': return plain(value) && Object.keys(value).length === 2 && typed(value.text, 's') && typed(value.citations, 'ints');
    case 'cells': return Array.isArray(value) && value.length >= 1 && value.length <= 40 && value.every((c) => typed(c, 'cell') && c.citations.length >= 1);
    case 'sites': return Array.isArray(value) && value.length >= 1 && value.length <= 40 && value.every((x) => plain(x) && Object.keys(x).length === 3
      && typed(x.domain, 's') && typed(x.citations, 'ints') && typed(x.dates, 'strs') && x.dates.length === x.citations.length);
    case 'undos': return Array.isArray(value) && value.length <= 40 && value.every((x) => plain(x) && Object.keys(x).length === 2
      && typed(x.path, 's') && typeof x.command === 'string'
      && (x.command.startsWith(`${RESTORE} `) || /^nsf nervous put-back nc_[0-9a-f]{32}$/.test(x.command)));
    default: return false;
  }
}

const plain = (x) => isObj(x) && (Object.getPrototypeOf(x) === Object.prototype || Object.getPrototypeOf(x) === null);

function shape(x, keys, where, problems) {
  if (!plain(x)) { problems.push(`${where}: not a plain object`); return false; }
  const want = Object.keys(keys);
  for (const k of Object.keys(x)) if (!want.includes(k)) problems.push(`${where}: unexpected key ${k}`);
  for (const k of want) if (!typed(x[k], keys[k])) problems.push(`${where}.${k}: wrong type`);
  return true;
}

export function validateResponse(r) {
  const problems = [];
  try {
    if (!plain(r)) return { ok: false, problems: ['not a plain object'] };
    for (const k of Object.keys(r)) if (!TOP_KEYS.includes(k)) problems.push(`unexpected key ${k}`);
    if (r.schema !== SCHEMA) problems.push('schema');
    if (!FORMS.includes(r.form)) problems.push('form');
    if (!RULE_IDS.includes(r.rule)) problems.push('rule');
    if (!typed(r.question, 's')) problems.push('question');
    if (!typed(r.lead, 's') || (r.form !== 'document' && !r.lead)) problems.push('lead');
    if (!Array.isArray(r.blocks) || r.blocks.length > 80) problems.push('blocks');
    else {
      r.blocks.forEach((b, i) => {
        if (!plain(b) || !Object.hasOwn(BLOCK_KEYS, b.type)) { problems.push(`blocks[${i}]: type`); return; }
        const { type, ...rest } = b;
        shape(rest, BLOCK_KEYS[type], `blocks[${i}]`, problems);
        if (type === 'document' && Array.isArray(b.sections) && !b.sections.every((s) => SECTIONS.has(s))) problems.push(`blocks[${i}].sections`);
      });
      // the items (answer items and findings under the lead) come last in every light form
      const all = r.blocks.map((b) => (plain(b) ? b.type : null));
      const firstItem = all.indexOf('item');
      const types = firstItem < 0 ? all : all.slice(0, firstItem);
      if (firstItem >= 0 && (r.form === 'document' || !all.slice(firstItem).every((t) => t === 'item'))) problems.push('items are drawn last, under the lead');
      const sentences = types.filter((t) => t === 'sentence').length;
      const fits = {
        verdict: types[0] === 'verdict' && types.filter((t) => t === 'verdict').length === 1,
        compare: types[0] === 'compare' && types.includes('row'),
        memory: sentences >= 1 && types.includes('note') && types.includes('action'),
        brief: sentences >= 1 && sentences <= 2 && types.every((t) => t === 'sentence'),
        findings: sentences >= 3 && types.every((t) => t === 'sentence'),
        document: types.length === 1 && types[0] === 'document',
        revision: types[0] === 'revision' && types.length >= 2 && types.slice(1).every((t) => t === 'change'),
        dispute: types.join() === 'dispute,side,side' && r.blocks[1].side === 'for' && r.blocks[2].side === 'against',
        outcome: types.length === 1 && types[0] === 'outcome' && OUTCOME_STATES.includes(r.blocks[0].state)
          && r.lead.startsWith(`${OUTCOME_WORDS[r.blocks[0].state]}.`),
      }[r.form];
      if (!fits) problems.push(`blocks do not fit the form ${r.form}`);
      // a dispute says in its sentence that the sources contradict the claim
      if (r.form === 'dispute' && !/contradicts? it\./.test(r.lead)) problems.push('a dispute does not say so in its sentence');
      if (r.form === 'verdict' && plain(r.blocks[0]) && r.blocks[0].contradicting + r.blocks[0].contradictions > 0
          && !/contradict/.test(r.lead.split(CLAIM_CHECKED)[0])) problems.push('a verdict with a contradiction does not say so in its sentence');
      // an item's cautions are rows of the response's own cautions
      const shown = new Set(Array.isArray(r.cautions) ? r.cautions.map((c) => (plain(c) ? c.id : null)) : []);
      r.blocks.forEach((b, i) => {
        if (plain(b) && b.type === 'item' && Array.isArray(b.cautions) && !b.cautions.every((id) => shown.has(id))) problems.push(`blocks[${i}]: a caution the response does not hold`);
      });
    }
    // M2: the trust line agrees with the cautions
    if (shape(r.trust, TRUST_KEYS, 'trust', problems)) {
      const t = r.trust;
      for (const [k, values] of Object.entries(TRUST_VALUES)) if (!values.includes(t[k])) problems.push(`trust.${k}: not a known value`);
      const held = new Set(Array.isArray(r.cautions) ? r.cautions.map((c) => (plain(c) ? c.id : null)) : []);
      const words = typeof t.words === 'string' ? t.words : '';
      if (DISAGREEMENT.some((id) => held.has(id)) && t.agree !== 'disagree') problems.push('trust: a disagreement caution applies, but the sources are not said to disagree');
      if ((t.agree === 'disagree') !== words.includes('the sources disagree')) problems.push('trust: the words do not say what agree says');
      if (t.agree !== 'no-disagreement-found' && /no disagreement/i.test(words)) problems.push('trust: the words say no disagreement was found');
      if (!Array.isArray(r.cautions) || t.cautions !== r.cautions.length) problems.push('trust.cautions: not the number of cautions');
      if ((t.finished === 'no') !== held.has('partial')) problems.push('trust: a stopped task and the partial caution disagree');
      if ((t.finished === 'no') !== words.includes(STOPPED_WORDS)) problems.push('trust: a stopped task is not said to have stopped');
      // an unknown end is said as unknown (REVIEW_S2A m4)
      if (t.finished === U && !/whether the research finished is not known here|nothing is known about this answer/i.test(words)) problems.push('trust: an unknown end is not said to be unknown');
      if (t.finished !== U && /whether the research finished is not known/i.test(words)) problems.push('trust: a known end is said to be unknown');
      // live only when no cache caution applies (the second read, case 09 on Pocket)
      if (held.has('not-live') && (t.retrieval === 'live' || words.includes(LIVE_WORDS))) problems.push('trust: read live is said while a cache caution applies');
      if (t.retrieval !== 'live' && words.includes(LIVE_WORDS)) problems.push('trust: the words say live, retrieval does not');
      // a weak answer check is said, and nothing reads as assurance beside it (N1)
      if ((t.evidence === 'weak') !== held.has('weak-evidence')) problems.push('trust: the weak-evidence caution and the trust line disagree');
      if (t.evidence === 'weak' && (!words.includes(WEAK_WORDS) || ASSURANCE.test(words))) problems.push('trust: weak evidence is not said, or assurance is given beside it');
      if (r.rule === 'weak-evidence' && !held.has('weak-evidence')) problems.push('a document chosen for weak evidence does not say so');
    }
    if (!Array.isArray(r.cautions)) problems.push('cautions');
    else {
      let last = 0;
      const seen = new Set();
      r.cautions.forEach((c, i) => {
        if (!shape(c, CAUTION_KEYS, `cautions[${i}]`, problems)) return;
        const row = CAUTION_BY_ID.get(c.id);
        if (!row) { problems.push(`cautions[${i}]: unknown id`); return; }
        if (c.words !== row.words || c.severity !== row.severity || c.neverFolded !== (row.fold === 'never')) problems.push(`cautions[${i}]: not the table's row`);
        if (seen.has(c.id) || c.severity < last) problems.push(`cautions[${i}]: out of order or repeated`);
        if (c.count < 1) problems.push(`cautions[${i}]: count`);
        seen.add(c.id);
        last = c.severity;
      });
    }
    if (!Array.isArray(r.disclosures)) problems.push('disclosures');
    else {
      r.disclosures.forEach((d, i) => {
        if (shape(d, DISCLOSURE_KEYS, `disclosures[${i}]`, problems) && DISCLOSURES[d.id] !== d.words) problems.push(`disclosures[${i}]: not a fixed disclosure`);
      });
      // R2 and O-S2: the sources and the full report are always one disclosure away
      const ids = r.disclosures.map((d) => (plain(d) ? d.id : null));
      if (!ids.includes('sources') || !ids.includes('full')) problems.push('disclosures: sources and full report are required');
    }
  } catch {
    problems.push('the response could not be read');
  }
  return { ok: problems.length === 0, problems };
}

// ---- evidence edges (V3-4) -------------------------------------------------------------------------------------------

export const EDGE_KINDS = Object.freeze(['cites', 'has-claim', 'from-source', 'supports', 'contradicts', 'supersedes', 'duplicates']);
const CLAIM_LINKS = new Set(['supports', 'contradicts', 'supersedes', 'duplicates']);
const claimId = (x) => (int(x, 0) !== null ? String(x) : typeof x === 'string' && /^[\w:-]{1,80}$/.test(x) ? x : null);

// report: the console's task.result; evidence: GET /api/web/tasks/{id}/evidence ({sources, claims, links}). Returns
// {nodes, edges}: node ids are "sentence:i", "finding:j", "claim:<id>", "source:<n>"; only links that exist are
// returned. There is no sentence -> source "contradicts" edge: a model sentence only cites (V3-4, CRITIC N1).
export function evidenceEdges(report, evidence) {
  const edges = [], nodes = new Map();
  try {
    const node = (id, kind, label) => { if (!nodes.has(id)) nodes.set(id, { id, kind, label: label ?? '' }); return id; };
    const sources = list(get(report, 'sources'));
    const byNumber = new Map(), byUrl = new Map();
    for (const s of sources === U ? [] : sources) {
      const n = int(get(s, 'n'), 1, 10000);
      if (n === null) continue;
      byNumber.set(n, text(get(s, 'title'), 300) || text(get(s, 'domain'), 255) || '');
      const url = text(get(s, 'url'), 2000);
      if (url) byUrl.set(url, n);
    }
    const source = (n) => node(`source:${n}`, 'source', byNumber.get(n));
    const x = get(report, 'reasoning');
    const sentences = isObj(x) && generatedBy(x).by === 'model' ? list(get(x, 'answer')) : [];
    (sentences === U ? [] : sentences).forEach((s, i) => {
      if (!isObj(s)) return;
      for (const n of cites(get(s, 'citations'))) {
        if (byNumber.has(n)) edges.push({ kind: 'cites', from: node(`sentence:${i}`, 'sentence', text(get(s, 'text'), 300)), to: source(n) });
      }
    });
    const claims = new Map();
    const evClaims = list(get(evidence, 'claims'));
    for (const c of evClaims === U ? [] : evClaims) {
      const id = claimId(get(c, 'id'));
      if (id !== null) claims.set(id, c);
    }
    const sourceOfClaim = (c) => {
      for (const k of ['canonical_url', 'source_url']) {
        const url = text(get(c, k), 2000);
        if (url && byUrl.has(url)) return byUrl.get(url);
      }
      return null;
    };
    const findings = list(get(report, 'findings'));
    (findings === U ? [] : findings).forEach((f, j) => {
      const ids = list(get(f, 'claims'));
      for (const raw of ids === U ? [] : ids) {
        const id = claimId(raw);
        if (id === null || !claims.has(id)) continue;
        const c = claims.get(id);
        edges.push({ kind: 'has-claim', from: node(`finding:${j}`, 'finding', text(get(f, 'statement'), 300)), to: node(`claim:${id}`, 'claim', text(get(c, 'text'), 300)) });
        const n = sourceOfClaim(c);
        if (n !== null) edges.push({ kind: 'from-source', from: `claim:${id}`, to: source(n) });
      }
    });
    const links = list(get(evidence, 'links'));
    for (const l of links === U ? [] : links) {
      const kind = get(l, 'kind');
      const a = claimId(get(l, 'src')), b = claimId(get(l, 'dst'));
      if (!CLAIM_LINKS.has(kind) || a === null || b === null || !claims.has(a) || !claims.has(b)) continue;
      edges.push({ kind, from: node(`claim:${a}`, 'claim', text(get(claims.get(a), 'text'), 300)),
        to: node(`claim:${b}`, 'claim', text(get(claims.get(b), 'text'), 300)) });
    }
  } catch {
    return { nodes: [], edges: [] };
  }
  const seen = new Set();
  const unique = edges.filter((e) => { const k = `${e.kind} ${e.from} ${e.to}`; if (seen.has(k)) return false; seen.add(k); return true; });
  return { nodes: [...nodes.values()], edges: unique };
}

// ---- forms from a server's structured answer (V1 P-b, P-d) ------------------------------------------------------------
// Each reads only the structure the server sent and returns a frozen model, or null when the input is not that shape
// (the page then shows the server's sentence as plain text). Values are shown as the records hold them, around the
// fixed words below; nothing is computed or guessed here.
export const STRUCTURED_WORDS = Object.freeze({
  before: 'Before', now: 'Now', decisive: 'What changed it', source: 'Source', passage: 'The passage',
  unsettled: 'Not settled yet', notSettled: '{a} (not settled)', notEstablished: 'Not established from the records.',
  nothingChanged: 'Nothing it rests on has changed.', byOwner: 'Your own decision', none: 'Nothing.',
  marked: 'You marked item {id} {status}.', recheck: 'A re-check of item {id} is open.',
  question: 'Question {id} waits for your answer.', pending: 'Source {source} changes item {item}; no item reflects it yet.',
  // the calculation form: what-if over a task's conclusion (webcortex what-if, lane k3); the page never calculates
  assumptions: 'Assumptions', result: 'Result', threshold: 'The conclusion flips at {name} {value}{unit}.',
  flips: 'With these assumptions the conclusion no longer holds.', holds: 'With these assumptions the conclusion holds.',
  uncertain: 'Not established: {names}.', recalc: 'Ask again with these values', unit: ' {unit}',
  // the preview form: what writing a made artifact into a file of yours would do (artifacts/revise.py preview); the
  // action sentences are the command line's (artifacts/cli.py PREVIEW_WORDS)
  preview: Object.freeze({
    new: 'PATH does not exist yet; it would be written as made.',
    same: 'PATH already holds exactly this; nothing would change.',
    replace: 'PATH is as it was written; it would be replaced by the new version.',
    keep: 'The new version changes nothing that was made before; PATH would stay as you left it.',
    merge: 'PATH would get the new version with your own edits kept (below: what would change).',
    overlap: 'Your edits and the new version change the same part of PATH, so nothing can be written; both are shown below.',
    no_base: 'PATH was not written here before, so your edits cannot be told from it; nothing would be written.' }),
  kept: 'Your edits kept: {n}.', yours: 'Yours', generated: 'New', diff: 'What would change',
  stale: 'This preview is out of date: {files} changed since it was made, so writing it would be refused. Preview it again.',
  staleInput: 'An input is not the one this was made from: {files}; make it again first.',
  write: 'To write it, run on your machine: ',
});
const W = STRUCTURED_WORDS;
const put = (template, values) => template.replace(/\{(\w+)\}/g, (m, k) => (Object.hasOwn(values, k) ? String(values[k]) : m));
const said = (x, n = 2000) => (typeof x === 'string' ? x.replace(CONTROL, ' ').trim().slice(0, n) : '');
const shown = (x) => (typeof x === 'number' && Number.isFinite(x) ? String(x) : said(x, 200));

// A link only to a web page, opened at its passage when the passage is known: a text fragment of its first words
// (https://wicg.github.io/scroll-to-text-fragment/), which a browser that has no fragments ignores (the passage is
// shown beside the link either way).
export function passageLink(url, passage) {
  let u;
  try { u = new URL(url); } catch { return null; }
  if (u.protocol !== 'https:' && u.protocol !== 'http:') return null;
  const words = said(passage).split(/\s+/).filter(Boolean).slice(0, 12).join(' ');
  if (!words) return u.href;
  const enc = encodeURIComponent(words).replace(/-/g, '%2D').replace(/,/g, '%2C').replace(/&/g, '%26');
  return `${u.href.split('#')[0]}#:~:text=${enc}`;
}

function field(wc, name) {
  const f = get(wc, name);
  if (!isObj(f) || typeof f.settled !== 'boolean' || !Array.isArray(f.records)) return null;
  return f;
}

// what_changed (webcortex/whatchanged.py build) through the revision form: the prior conclusion (before), the decisive
// fact and its source with the passage, the current recommendation (now), what is unsettled. `lead` is the server's own
// sentence. Each field: {name, state, label, text, settled, href?, passage?}.
export function whatChanged(wc) {
  try {
    const names = ['prior_conclusion', 'decisive_fact', 'source', 'current_recommendation', 'unsettled'];
    const f = Object.fromEntries(names.map((n) => [n, field(wc, n)]));
    const lead = said(get(wc, 'sentence'));
    if (names.some((n) => f[n] === null) || !lead) return null;
    const uncertain = Array.isArray(get(wc, 'uncertain')) ? wc.uncertain.filter((x) => typeof x === 'string') : [];
    const mark = (text, x) => (x.settled || x.value === null ? text : put(W.notSettled, { a: text }));
    const statement = (x) => (isObj(x.value) && said(x.value.statement) ? mark(said(x.value.statement), x) : W.notEstablished);
    const out = [{ name: 'prior_conclusion', state: 'before', label: W.before, text: statement(f.prior_conclusion), settled: f.prior_conclusion.settled }];
    const d = f.decisive_fact;
    let fact = W.notEstablished;
    if (d.value === null && d.settled) fact = W.nothingChanged;
    else if (isObj(d.value) && said(d.value.statement)) fact = mark(said(d.value.statement), d);
    else if (isObj(d.value) && typeof d.value.status === 'string' && int(d.value.knowledge_id, 1) !== null) {
      fact = said(d.value.note) || put(W.marked, { id: d.value.knowledge_id, status: said(d.value.status, 40) });
    }
    out.push({ name: 'decisive_fact', state: 'fact', label: W.decisive, text: fact, settled: d.settled });
    const s = f.source;
    const src = { name: 'source', state: 'source', label: W.source, text: s.value === null && s.settled ? W.none : W.notEstablished, settled: s.settled };
    if (isObj(s.value) && s.value.by === 'owner') src.text = W.byOwner;
    else if (isObj(s.value) && passageLink(s.value.url, '') !== null) {
      src.text = mark(said(s.value.url), s);
      src.href = passageLink(s.value.url, s.value.passage);
      if (said(s.value.passage)) src.passage = said(s.value.passage);
    }
    out.push(src);
    out.push({ name: 'current_recommendation', state: 'now', label: W.now, text: statement(f.current_recommendation), settled: f.current_recommendation.settled });
    const open = Array.isArray(f.unsettled.value) ? f.unsettled.value : [];
    const lines = open.map((x) => (int(get(x, 'recheck'), 1) !== null ? put(W.recheck, { id: x.recheck })
      : int(get(x, 'question'), 1) !== null ? put(W.question, { id: x.question })
        : int(get(x, 'source_id'), 1) !== null ? put(W.pending, { source: x.source_id, item: shown(get(x, 'changes')) }) : null)).filter(Boolean);
    if (f.unsettled.value === null) lines.push(W.notEstablished);
    for (const text of lines.length ? lines : [W.none]) out.push({ name: 'unsettled', state: 'unsettled', label: W.unsettled, text, settled: f.unsettled.settled });
    return Object.freeze({ form: 'revision', rule: 'what-changed', lead, fields: Object.freeze(out.map(Object.freeze)), uncertain: Object.freeze(uncertain) });
  } catch {
    return null;
  }
}

// calculation (the what-if JSON: {task_id, assumptions[{name, value, unit, records[]}], result{value, unit},
// conclusion, threshold{name, value, unit}|null, flips, uncertain[]}): editable assumptions; the page sends the edited
// values to the server, which answers with a new calculation (the page never calculates).
export function calculation(c) {
  try {
    const rows = get(c, 'assumptions');
    if (!Array.isArray(rows) || !rows.length || rows.length > 40 || typeof get(c, 'flips') !== 'boolean') return null;
    const unitOf = (u) => (said(u, 40) === 'date' ? '' : said(u, 40));   // a date's own kind, not a unit to show
    const assumptions = rows.map((a) => ({ name: said(get(a, 'name'), 200), value: shown(get(a, 'value')), unit: unitOf(get(a, 'unit')),
      records: Array.isArray(get(a, 'records')) ? a.records.filter((r) => typeof r === 'string' || int(r, 1) !== null).map(String) : [] }));
    if (assumptions.some((a) => !a.name || !a.value)) return null;
    const r = get(c, 'result');
    if (!isObj(r) || !shown(r.value)) return null;
    const unit = (u) => (unitOf(u) ? put(W.unit, { unit: unitOf(u) }) : '');
    const t = get(c, 'threshold');
    const uncertain = Array.isArray(get(c, 'uncertain')) ? c.uncertain.map((x) => said(x, 200)).filter(Boolean) : [];
    return Object.freeze({ form: 'calculation', taskId: said(get(c, 'task_id'), 64), lead: said(get(c, 'conclusion')),
      assumptions: Object.freeze(assumptions.map(Object.freeze)), result: `${shown(r.value)}${unit(r.unit)}`,
      threshold: isObj(t) && said(t.name) && shown(t.value) ? put(W.threshold, { name: said(t.name, 200), value: shown(t.value), unit: unit(t.unit) }) : '',
      flips: c.flips ? W.flips : W.holds, uncertain: uncertain.length ? put(W.uncertain, { names: uncertain.join(', ') }) : '' });
  } catch {
    return null;
  }
}

// preview (artifacts/revise.py preview, and kept() with `changed`): the action in the command line's words, the edits
// kept, each conflict with both versions, the diff, and a stale preview said stale.
export function preview(p) {
  try {
    const action = get(p, 'action'), path = said(get(p, 'path'), 2000);
    if (!Object.hasOwn(W.preview, action) || !path) return null;
    const list = (k) => (Array.isArray(get(p, k)) ? p[k] : []);
    const changed = list('changed').map((x) => said(x, 2000)).filter(Boolean);
    const stale = list('stale_inputs').map((x) => said(x, 2000)).filter(Boolean);
    return Object.freeze({ form: 'preview', lead: W.preview[action].replace('PATH', path), path,
      kept: list('kept').length ? put(W.kept, { n: list('kept').length }) : '',
      conflicts: Object.freeze(list('conflicts').filter(isObj).slice(0, 40).map((x) => Object.freeze({ owner: said(x.owner), generated: said(x.generated) }))),
      diff: (typeof get(p, 'diff') === 'string' ? p.diff.split('\n') : []).slice(0, 400).map((l) => l.replace(CONTROL, ' ').slice(0, 2000)),
      stale: changed.length ? put(W.stale, { files: changed.join(', ') }) : '',
      staleInput: stale.length ? put(W.staleInput, { files: stale.join(', ') }) : '',
      writable: get(p, 'writable') === true && !changed.length,
      command: get(p, 'writable') === true && !changed.length && /^artifact-[0-9a-f]{32}$/.test(String(get(p, 'artifact_id')))
        ? [`nsf artifact write ${p.artifact_id} ${path}`, ...Object.keys(isObj(p.inputs) ? p.inputs : {}).map((x) => `--input ${said(x, 2000)}`)].join(' ') : '' });
  } catch {
    return null;
  }
}
