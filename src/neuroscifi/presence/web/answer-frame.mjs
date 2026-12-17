// The answer's frame (LIVING package S2b-2, ADR-116; .omc/handoffs/living/BRIEF_S2B2.md): a report opens with its
// answer in the form the answer model chose (answer-model.mjs: verdict, compare, memory, brief, findings or
// document), one trust line and the cautions in words, drawn alike by the console (console.js reportBody) and Pocket
// (research-ui.mjs show), above today's report sections, which follow unchanged.
//
//   drawAnswer(task, source, {h, cite, actions, list, listCount}) -> {form, rule, nodes, holdsList} | null
//     source     'console' (GET /api/web/tasks/{id}) or 'pocket' (the signed research_get task)
//     h          the page's element builder h(tag, attrs, ...kids): attrs `class`, `text` (textContent), `on<event>`
//                (a listener), any other attribute set as a string; a built-in one when the page passes none
//     cite       the page's citation marks for a list of source numbers (links to its own #src-n or #rsrc-n)
//     actions    {id: function} for the action blocks the page already offers (the console's "Research this on the
//                web now"); an action the page does not pass is not drawn
//     list       () -> the page's own model-answer list (today's component, #modelAnswer or #rmodelanswer), placed as
//                the form's body; listCount: how many sentences that list holds
//   holdsList    the frame took the page's model-answer list (a light form): the page does not draw it again below.
//                The forms read from the report's structure (V1 P-a: revision, dispute, outcome) leave it in place.
//   null means: draw today's report exactly, and nothing else. It is returned for a task with no report, a response
//   that fails validateResponse, a form or block type this module has no drawing for, a model-answer list that does
//   not hold the response's sentences, Pocket's comparison (the owner's open point O-S3: Pocket's compare form waits
//   for its signed shape) and any throw.
//
// What is drawn: only what compose() returned and validateResponse() accepted, as text nodes and the page's own
// components; words from the answer model's tables and the few fixed words below; links only through the page's
// `cite` (its own anchors). Model sentences stay text. No markup is parsed or written here.
//
// The structure forms (V1 P-a): revision draws each changed page with what it said before (struck) and says now, the
// change played in place once when the frame arrives and both stated still with reduced motion; dispute draws the two
// sides next to each other (stacked when narrow), each with its claims, its sources by site and their dates; outcome
// draws checked / acted; not checked / not done, the report's own lines on what was and was not checked, and the undo
// that exists as the command to type (no page can undo an action: there is no console endpoint for it). A citation
// links to the source's entry in the page's list: the report keeps a source's address, not the passage's place in it.

import { factsFromConsole, factsFromPocket, compose, validateResponse, FORMS, CAUTIONS, STRUCTURED_WORDS, whatChanged,
  calculation, preview, DISAGREEMENT, conflictWords } from './answer-model.mjs';

// Stage "open" (owner question 7.1 not answered): today's sections follow the frame, all visible, in today's order;
// none is closed by the frame. The stage that closes them is not built.
export const STAGE = 'open';
const ADAPTERS = { console: factsFromConsole, pocket: factsFromPocket };
// a report the frame has nothing to add to, or a response compose() could only give as its fallback: today's report
const TODAY = new Set(['no-report', 'invalid-facts', 'invalid-response']);
// the forms a surface does not draw yet: today's report (DESIGN_SURFACES O-S3, the owner's open point)
const NOT_DRAWN = Object.freeze({ console: Object.freeze([]), pocket: Object.freeze(['compare']) });
// the actions a surface offers: only the console researches on the web from an answer (the lead's decision 3)
const OFFERS = Object.freeze({ console: true, pocket: false });
const LIGHT = new Set(['verdict', 'compare', 'memory', 'brief', 'findings']);
// the forms whose answer items are drawn in the frame as well as in today's section (BRIEF_S2B2 6)
const WITH_ITEMS = new Set(['verdict', 'findings']);
export const MILD_SHOWN = 3;
// The mild caution rows whose facts today's sections below the frame always show in words, per surface: only these
// may wait behind "n more" (the lead's decision 4); every other row is shown on top. Console: the source flags
// (sourceFlags: undated, encyclopedia, needs JavaScript, hidden elements removed, read not cited) and the Limitations
// and Uncertainties lists. Pocket: "Undated" on each source and the Limitations and Uncertainties lists.
export const SHOWN_BELOW = Object.freeze({
  console: Object.freeze(['undated', 'limitations', 'tertiary', 'needs-javascript', 'hidden-removed', 'read-not-cited']),
  pocket: Object.freeze(['undated', 'limitations']),
});
export const WORDS = Object.freeze({ answer: 'Answer', more: (n) => `${n} more`, aspect: 'Aspect',
  // a comparison side with no statement: no claim of the sources read mentions that item for this aspect
  // (webcortex/synthesis.py _comparison)
  empty: (name) => `The sources read say nothing about this for ${name}.`,
  // the mark the model label promises ("single-source statements are marked"), on a sentence that cites one source
  oneSource: 'Cites one source.',
  // the memory form's trust line: a saved copy, its date only where the report gives one (the cited cached sources'
  // retrieved_at, for a memory answer the knowledge item's last check), never counts or checks as if made now
  saved: (when) => `From a saved copy${when ? ` last checked ${when}` : ''}, not checked now.`,
  // the gaps caution, said as the gaps themselves (reasoning.gaps[].text)
  gap: (text) => `Missing from the evidence: ${text}`,
  moreGaps: (n) => `${n} more ${n === 1 ? 'gap' : 'gaps'} in the evidence.`,
  status: 'Its status is not known here.', state: 'Whether its sources were checked against each other is not known here.' });
// the memory form says "not checked now" in its trust line, so the cache caution is not said a second time on top
const SAID_BY_TRUST = Object.freeze({ memory: Object.freeze(['not-live']) });
const DRAWN_BLOCKS = new Set(['sentence', 'verdict', 'item', 'compare', 'row', 'note', 'action', 'document', 'revision', 'change',
  'dispute', 'side', 'outcome']);
// the structure forms' words: headings, labels and the plain sentences around the report's own values
export const FORM_WORDS = Object.freeze({ revision: 'What changed', dispute: 'Where the sources disagree', outcome: 'What was done',
  before: 'Before', now: 'Now', page: (url) => `On ${url}`,
  for: 'Supports the checked claim', against: 'Contradicts the checked claim',
  groups: (n) => `${n} independent ${n === 1 ? 'group' : 'groups'} of sources (copies of one story count once)`,
  published: (day) => (day === 'undated' ? 'undated' : `published ${day}`),
  undo: (path) => `To put ${path} back, run this on your machine: ` });
const STRUCTURE = new Set(['revision', 'dispute', 'outcome']);
const ROWS = new Map(CAUTIONS.map((row) => [row.id, row]));

// what each task's frame last showed: whether "n more" was open, and whether it was drawn before (no second fade)
const opened = new Set();
const drawnBefore = new Set();

function builtIn(tag, attrs = {}, ...kids) {
  const el = globalThis.document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') el.className = value;
    else if (key === 'text') el.textContent = value;
    else if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? '' : String(value));
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid);
  }
  return el;
}

export function drawAnswer(task, source, options = {}) {
  try {
    if (!Object.hasOwn(ADAPTERS, source)) return null;
    return frame(compose(ADAPTERS[source](task)), task, source, options && typeof options === 'object' ? options : {});
  } catch {
    return null;
  }
}

// The same drawing for a response given here (tests/presence/answer_frame_check.mjs gives broken ones); the pages call
// drawAnswer, which draws only what compose() returns.
export function drawResponse(response, task, source, options = {}) {
  try {
    if (!Object.hasOwn(ADAPTERS, source)) return null;
    return frame(response, task, source, options && typeof options === 'object' ? options : {});
  } catch {
    return null;
  }
}

function frame(r, task, source, { h = builtIn, cite = () => [], actions = {}, list = null, listCount = 0 }) {
  if (typeof h !== 'function' || typeof cite !== 'function') return null;
  if (!validateResponse(r).ok || !FORMS.includes(r.form) || TODAY.has(r.rule) || NOT_DRAWN[source].includes(r.form)) return null;
  if (!r.blocks.every((b) => DRAWN_BLOCKS.has(b.type)) || !r.cautions.every((c) => ROWS.has(c.id))) return null;
  const light = LIGHT.has(r.form);
  const said = r.blocks.filter((b) => b.type === 'sentence');
  const sentences = said.length;
  let answerList = null, entries = [];
  if (light) {
    // the form's body holds the page's own list; it must hold exactly the response's sentences, one entry each
    if (typeof list !== 'function' || listCount !== sentences || sentences < 1) return null;
    answerList = list();
    if (!answerList || typeof answerList !== 'object') return null;
    entries = Array.from(answerList.children ?? []);
    if (entries.length !== sentences) return null;
  }
  // the claim form: a sentence that only restates the checked claim is not listed again under it
  const claim = r.form === 'verdict' ? r.blocks.find((b) => b.type === 'verdict')?.statement : null;
  const restates = said.map((b) => Boolean(claim) && plain(b.text) === plain(claim));
  const listed = light && restates.some((x) => !x);
  const id = typeof task?.id === 'string' ? task.id : '';
  const marks = (numbers) => [cite(numbers)].flat(Infinity).filter((n) => n !== null && n !== undefined && n !== false);
  const kids = [];
  if (light) {
    kids.push(h('h4', { text: WORDS.answer }));
    kids.push(...body(r, h, marks, listed ? answerList : null, OFFERS[source] ? actions : {}));
  }
  if (STRUCTURE.has(r.form)) kids.push(h('h4', { text: FORM_WORDS[r.form] }), ...structure(r, h, marks));
  // an action is not research: no sources, agreement or cautions; its own lines say what was checked
  if (r.form !== 'outcome') {
    kids.push(h('p', { class: 'answertrust', id: 'answerTrust', text: r.form === 'memory' ? WORDS.saved(savedWhen(task, source)) : r.trust.words }));
    kids.push(...cautionList(r, h, source, id));
  }
  // last, once nothing can fail: the page's list loses the restated claim and gains the one-source marks
  const marked = entries.map((li, i) => (!restates[i] && said[i].citations.length === 1 ? h('p', { class: 'answersingle', text: WORDS.oneSource }) : null));
  entries.forEach((li, i) => { if (restates[i]) answerList.removeChild(li); else if (marked[i]) li.append(marked[i]); });
  if (light && !listed) answerList.parentNode?.removeChild(answerList);
  const fresh = id && !drawnBefore.has(id);
  if (id) drawnBefore.add(id);
  const node = h('div', { class: `answerframe${fresh ? ' arrive' : ''}`, id: 'answerFrame', 'data-form': r.form,
    'data-rule': r.rule }, kids);
  return { form: r.form, rule: r.rule, nodes: [node], holdsList: light };
}

// ---- the structure forms (V1 P-a) -------------------------------------------------------------------------------

// the conclusion first ("<Word>: ..." or "<Word>. ...", the word in strong), then the detail
function structure(r, h, marks) {
  const head = r.blocks[0];
  const word = typeof head.word === 'string' ? head.word : r.form === 'outcome' ? r.lead.slice(0, r.lead.indexOf('.')) : null;
  const strong = word && (r.lead.startsWith(`${word}:`) || r.lead.startsWith(`${word}.`));
  const out = [h('p', { class: 'answerlead', id: 'answerLead' }, strong ? h('strong', { text: word }) : null, strong ? r.lead.slice(word.length) : r.lead)];
  const rest = r.blocks.slice(1);
  if (r.form === 'revision') out.push(...rest.map((b) => change(b, h, marks)));
  if (r.form === 'dispute') out.push(h('div', { class: 'answerdispute' }, rest.map((b) => side(b, head, h, marks))));
  if (r.form === 'outcome') out.push(...outcome(head, h));
  return out;
}

// one page: its address (and its entry in the sources), then each statement it no longer holds, struck, and each it
// holds now; the arrival plays the change in place (ui.css 5b), and both are said in words either way
function change(b, h, marks) {
  const row = (label, tag, text) => h('li', { class: `answer${tag}` }, h('span', { class: 'answerword', text: `${label}: ` }), h(tag, { text }));
  return h('div', { class: 'answerchange' },
    h('p', { class: 'answerpage' }, FORM_WORDS.page(b.url), b.source >= 1 ? ' ' : null, b.source >= 1 ? marks([b.source]) : null),
    h('ul', { class: 'answerdiff' }, b.before.map((t) => row(FORM_WORDS.before, 'del', t)), b.after.map((t) => row(FORM_WORDS.now, 'ins', t))));
}

function side(b, head, h, marks) {
  const groups = b.side === 'for' ? head.supporting : head.contradicting;
  return h('section', { class: `answerside ${b.side}` },
    h('h5', { text: FORM_WORDS[b.side] }),
    h('p', { class: 'answergroups', text: FORM_WORDS.groups(groups) }),
    h('ul', { class: 'answerclaims' }, b.claims.map((c) => h('li', {}, c.text, ' ', marks(c.citations)))),
    h('ul', { class: 'answersites' }, b.sources.map((x) => h('li', {}, x.domain, ' ', marks(x.citations), ', ',
      x.dates.map(FORM_WORDS.published).join('; ')))));
}

function outcome(b, h) {
  const out = [];
  const lines = [...b.done, ...b.checked, ...b.notChecked];
  if (lines.length) out.push(h('ul', { class: 'answerchecks' }, lines.map((text) => h('li', { class: 'answerchecked', text }))));
  for (const u of b.undo) out.push(h('p', { class: 'answerundo' }, FORM_WORDS.undo(u.path), h('code', { text: u.command })));
  return out;
}

// ---- one function per block type --------------------------------------------------------------------------------

// in the response's order: the verdict, the sentences (the page's list, once; for a comparison its conclusion above
// the table), the comparison, the memory action, then the items. The memory note is not drawn: the trust line says it.
function body(r, h, marks, answerList, actions) {
  const out = [];
  const rows = r.blocks.filter((b) => b.type === 'row');
  const items = r.blocks.filter((b) => b.type === 'item');
  let placed = false;
  for (const b of r.blocks) {
    switch (b.type) {
      case 'verdict': out.push(verdict(r.lead, b, h, marks)); break;
      case 'compare':
        if (!placed && answerList) { out.push(answerList); placed = true; }
        out.push(compare(r.lead, b, rows, h, marks)); break;
      case 'sentence': if (!placed && answerList) { out.push(answerList); placed = true; } break;
      case 'note': break;
      case 'action': if (Object.hasOwn(actions ?? {}, b.id) && typeof actions[b.id] === 'function') out.push(action(b, h, actions[b.id])); break;
      case 'row': case 'item': break;
      default: throw new Error(`no drawing for ${b.type}`);
    }
  }
  if (WITH_ITEMS.has(r.form) && items.length) out.push(itemList(items, r, h, marks));
  return out;
}

// "<Verdict>. ..." with the word in strong, the rest of the model's sentence as text, then the verdict's citations
function verdict(lead, b, h, marks) {
  const word = typeof b.word === 'string' && lead.startsWith(`${b.word}.`) ? b.word : null;
  return h('p', { class: 'answerlead', id: 'answerLead' }, word ? h('strong', { text: word }) : null,
    word ? lead.slice(word.length) : lead, b.citations.length ? ' ' : null, marks(b.citations));
}

function compare(lead, b, rows, h, marks) {
  const cell = (x, name) => (x.text ? [x.text, x.citations.length ? ' ' : null, marks(x.citations)] : WORDS.empty(name));
  return h('table', { class: 'answercompare', id: 'answerCompare' },
    h('caption', { text: lead }),
    h('thead', {}, h('tr', {}, h('th', { scope: 'col', text: WORDS.aspect }), h('th', { scope: 'col', text: b.a }),
      h('th', { scope: 'col', text: b.b }))),
    h('tbody', {}, rows.map((row) => h('tr', {}, h('th', { scope: 'row', text: row.aspect }), h('td', {}, cell(row.A, b.a)),
      h('td', {}, cell(row.B, b.b))))));
}

function action(b, h, run) {
  return h('p', { class: 'buttons' }, h('button', { type: 'button', class: 'answeraction', id: 'answerResearchWeb', text: b.words,
    onclick: () => run() }));
}

function itemList(items, r, h, marks) {
  // a list of its own, unnumbered: the items are not further sentences of the answer above (whose numbers they would restart)
  return h('ul', { class: 'answeritems', id: 'answerItems' }, items.map((b) => h('li', {},
    h('p', {}, b.text, b.citations.length ? ' ' : null, marks(b.citations)),
    [...cautionLines(r.cautions.filter((c) => b.cautions.includes(c.id))).map((l) => l.text), ...b.notKnownHere.map((k) => (Object.hasOwn(WORDS, k) && typeof WORDS[k] === 'string' ? WORDS[k] : null))].filter(Boolean)
      .map((text) => h('p', { class: 'answeritemcaution', text })))));
}

// ---- the cautions: every severe one, the mild ones three at a time where the same facts show below ---------------

function cautionList(r, h, source, id) {
  const skip = new Set(SAID_BY_TRUST[r.form] ?? []);
  // the gaps caution only where the gaps themselves can be said
  const listed = r.cautions.filter((c) => !skip.has(c.id) && (c.id !== 'gaps' || c.detail.length > 0));
  if (!listed.length) return [];
  const below = new Set(SHOWN_BELOW[source]);
  const shown = [];
  const folded = [];
  let mild = 0;
  for (const c of listed) {
    if (!c.neverFolded && below.has(c.id) && mild >= MILD_SHOWN) folded.push(c);
    else shown.push(c);
    if (!c.neverFolded) mild += 1;
  }
  const item = ({ ids, severe, text }) => h('li', { class: severe ? 'severe' : null, 'data-answer-caution': ids.join(' '), text });
  const out = [h('ul', { class: 'answercautions', id: 'answerCautions' }, cautionLines(shown).map(item))];
  if (!folded.length) return out;
  const open = opened.has(id);
  const rest = h('ul', { class: 'answercautions', id: 'answerCautionsMore', hidden: !open }, cautionLines(folded).map(item));
  const more = h('button', { type: 'button', class: 'answermore', id: 'answerMore', 'aria-expanded': open ? 'true' : 'false',
    'aria-controls': 'answerCautionsMore', text: WORDS.more(folded.length),
    onclick: (ev) => {
      const now = ev?.currentTarget?.getAttribute?.('aria-expanded') !== 'true';
      ev.currentTarget.setAttribute('aria-expanded', now ? 'true' : 'false');
      rest.hidden = !now;
      if (now) opened.add(id); else opened.delete(id);
    } });
  return [...out, rest, h('p', { class: 'buttons' }, more)];
}

// A caution in words: the gaps caution as the gaps themselves (none where no gap can be said), any other in its row's
// words.
function cautionWords(c) {
  if (c.id !== 'gaps') return [c.words];
  return [...c.detail.map(WORDS.gap), c.count > c.detail.length ? WORDS.moreGaps(c.count - c.detail.length) : null].filter(Boolean);
}

// The lines a list of cautions is said in, in its order: [{ids, severe, text}]. The conflict rows are one line
// (conflictWords), where the first of them stands, its ids all named. The conversation bubble says the severe ones so too.
export function cautionLines(list) {
  const conflict = list.filter((c) => DISAGREEMENT.includes(c.id)).map((c) => c.id);
  return list.flatMap((c) => {
    if (!conflict.includes(c.id)) return cautionWords(c).map((text) => ({ ids: [c.id], severe: c.neverFolded, text }));
    return c.id === conflict[0] ? [{ ids: conflict, severe: true, text: conflictWords(conflict) }] : [];
  });
}

// ---- the folded part of the conversation bubble (bubble.mjs; ask.mjs draws it in its fold) -----------------------
// drawDisclosures(response, container, {h, open}) -> nodes: what the bubble keeps behind its icon button for an answer:
// the trust line, the mild cautions (the severe ones are the bubble's, never folded), and the response's disclosures
// (Sources, Evidence, Limits and uncertainties, How this was made, Full report), each a button that asks the page to
// open that part of the report: open(id). Without `open` the disclosures are not drawn (nothing to open them with).
// A response that fails validateResponse draws nothing. The container's children are replaced by the nodes. omit: the
// ids of disclosures the page draws elsewhere (the bubble draws "Full report" last in its fold).
export const FOLD_WORDS = Object.freeze({ count: (words, n) => `${words} (${n})` });
export function drawDisclosures(r, container, { h = builtIn, open = null, omit = [] } = {}) {
  let nodes = [];
  try {
    if (validateResponse(r).ok) {
      const skip = new Set(SAID_BY_TRUST[r.form] ?? []);
      if (r.form !== 'outcome') {
        nodes.push(h('p', { class: 'answertrust', text: r.form === 'memory' ? WORDS.saved(null) : r.trust.words }));
        const mild = cautionLines(r.cautions.filter((c) => !c.neverFolded && !skip.has(c.id))).map((l) => h('li', { 'data-answer-caution': l.ids.join(' '), text: l.text }));
        if (mild.length) nodes.push(h('ul', { class: 'answercautions' }, mild));
      }
      if (typeof open === 'function') {
        nodes.push(h('ul', { class: 'answerdisclosures' }, r.disclosures.filter((d) => !omit.includes(d.id)).map((d) => h('li', {},
          h('button', { type: 'button', class: 'answerdisclosure', 'data-disclosure': d.id,
            text: d.count >= 0 && d.id !== 'full' ? FOLD_WORDS.count(d.words, d.count) : d.words, onclick: () => open(d.id) })))));
      }
    }
  } catch {
    nodes = [];
  }
  if (container && typeof container.replaceChildren === 'function') container.replaceChildren(...nodes);
  return nodes;
}

// ---- small readings ---------------------------------------------------------------------------------------------

// a sentence and the checked claim compared as words: case, spacing and a closing full stop aside
function plain(text) {
  return String(text).trim().replace(/\s+/g, ' ').replace(/[.]+$/, '').toLowerCase();
}

// when the saved copy behind a memory answer was last checked: the day (UTC) of the cited cached sources'
// retrieved_at, or the first and last day; null when any is missing or not a time
function savedWhen(task, source) {
  const report = source === 'console' ? task?.result : task?.report;
  const sources = Array.isArray(report?.sources) ? report.sources.filter((s) => s && s.retrieval_mode === 'cache' && s.cited !== false) : [];
  const times = sources.map((s) => s.retrieved_at);
  if (!times.length || !times.every((t) => typeof t === 'number' && Number.isFinite(t) && t > 0 && t < 1e11)) return null;
  const day = (t) => new Date(t * 1000).toISOString().slice(0, 10);
  const first = day(Math.min(...times)), last = day(Math.max(...times));
  return first === last ? `on ${first}` : `between ${first} and ${last}`;
}

// ---- forms from a server's structured answer (V1 P-b, P-d) ------------------------------------------------------------
// Drawn from the answer model's whatChanged / calculation / preview models only (null when the input is not that shape:
// the page shows the server's sentence alone). Text nodes and the page's builder; links only to a web page at its
// passage (passageLink).
export const STRUCTURED_FORM_WORDS = Object.freeze({ calculation: 'What if', preview: 'What writing it would do' });

// what_changed through the revision form: before (struck) and now as the revision draws them, the decisive fact, the
// source opened at its passage with the passage quoted, what is unsettled
export function drawWhatChanged(wc, { h = builtIn } = {}) {
  const m = whatChanged(wc);
  if (!m) return null;
  const row = (f) => {
    const tag = f.state === 'before' ? 'del' : f.state === 'now' ? 'ins' : 'span';
    const known = f.text !== STRUCTURED_WORDS.notEstablished;
    const body = f.href ? h('a', { href: f.href, rel: 'noopener noreferrer', target: '_blank', text: f.text }) : h(known ? tag : 'span', { text: f.text });
    return h('li', { class: `answer${known ? tag : 'uncertain'} answerfield`, 'data-field': f.name, 'data-settled': String(f.settled) },
      h('span', { class: 'answerword', text: `${f.label}: ` }), body,
      f.passage ? h('q', { class: 'answerpassage', text: f.passage }) : null);
  };
  return h('div', { class: 'answerframe', id: 'continuityFrame', 'data-form': m.form, 'data-rule': m.rule },
    h('h4', { text: FORM_WORDS.revision }), h('p', { class: 'answerlead', text: m.lead }),
    h('div', { class: 'answerchange' }, h('ul', { class: 'answerdiff' }, m.fields.map(row))));
}

// the calculation form: each assumption editable; `recalc(assumptions)` is the page's request to the server (the
// page never calculates); nothing is drawn as a result until the server answers. Without `recalc` (Pocket: no request
// asks again there) the values are read only
export function drawCalculation(c, { h = builtIn, recalc = null } = {}) {
  const m = calculation(c);
  if (!m) return null;
  const W = STRUCTURED_WORDS;
  const inputs = m.assumptions.map((a, i) => h('input', { type: 'text', inputmode: 'decimal', class: 'answerinput', id: `calc-${i}`,
    value: a.value, 'data-name': a.name, 'data-unit': a.unit, readonly: typeof recalc !== 'function' }));
  const form = h('form', { class: 'answercalc', novalidate: true, onsubmit: (ev) => {
    ev.preventDefault();
    if (typeof recalc === 'function') {
      recalc(inputs.map((el, i) => ({ name: m.assumptions[i].name, value: String(el.value).trim(), unit: m.assumptions[i].unit })));
    }
  } },
  h('fieldset', {}, h('legend', { text: W.assumptions }), m.assumptions.map((a, i) => h('p', { class: 'answerassume' },
    h('label', { for: `calc-${i}`, text: a.name }), ' ', inputs[i], a.unit ? h('span', { class: 'answerunit', text: ` ${a.unit}` }) : null))),
  typeof recalc === 'function' ? h('button', { type: 'submit', class: 'answerrecalc', text: W.recalc }) : null);
  return h('div', { class: 'answerframe', id: 'calculationFrame', 'data-form': 'calculation' },
    h('h4', { text: STRUCTURED_FORM_WORDS.calculation }), m.lead ? h('p', { class: 'answerlead', text: m.lead }) : null, form,
    h('p', { class: 'answerresult' }, h('span', { class: 'answerword', text: `${W.result}: ` }), m.result),
    m.threshold ? h('p', { class: 'answerthreshold', text: m.threshold }) : null,
    h('p', { class: 'answerflips', text: m.flips }), m.uncertain ? h('p', { class: 'answeruncertain', text: m.uncertain }) : null);
}

// the preview form: what writing would do, a stale preview said stale, each overlap with both versions, the diff, and
// the command that writes it (no page writes into your folder)
export function drawPreview(p, { h = builtIn } = {}) {
  const m = preview(p);
  if (!m) return null;
  const W = STRUCTURED_WORDS;
  return h('div', { class: 'answerframe', id: 'previewFrame', 'data-form': 'preview', 'data-stale': String(Boolean(m.stale)) },
    h('h4', { text: STRUCTURED_FORM_WORDS.preview }), h('p', { class: 'answerlead', text: m.lead }),
    m.stale ? h('p', { class: 'answerstale', text: m.stale }) : null,
    m.staleInput ? h('p', { class: 'answerstale', text: m.staleInput }) : null,
    m.kept ? h('p', { class: 'answerkept', text: m.kept }) : null,
    m.conflicts.map((x) => h('div', { class: 'answerconflict' }, h('p', { class: 'answerword', text: W.yours }), h('pre', { text: x.owner }),
      h('p', { class: 'answerword', text: W.generated }), h('pre', { text: x.generated }))),
    m.diff.length && m.diff.some(Boolean) ? h('details', { class: 'answerpreviewdiff' }, h('summary', { text: W.diff }), h('pre', { text: m.diff.join('\n') })) : null,
    m.command ? h('p', { class: 'answerundo' }, W.write, h('code', { text: m.command })) : null);
}

// A citation may be one of several links to the same source. Retain the actual
// referring element and its position, scoped to this report's DOM lifetime.
export function inspectCitation(link, source, { useHistory = false } = {}) {
  if (!source) return;
  const doc = link.ownerDocument;
  const offset = link.getBoundingClientRect().top;
  doc.querySelector('.citation-return')?.remove();
  const back = doc.createElement('button');
  back.type = 'button';
  back.className = 'citation-return';
  back.textContent = 'Back to sentence';
  const restore = () => {
    if (!back.isConnected) return;
    back.remove();
    if (!link.isConnected) return;
    for (let d = link.closest('details'); d; d = d.parentElement?.closest('details')) d.open = true;
    link.focus({ preventScroll: true });
    doc.defaultView.scrollBy(0, link.getBoundingClientRect().top - offset);
  };
  if (useHistory) {
    // Pocket's system Back and the explicit button consume the same entry.
    // Only the current DOM owns the reference, never the history record.
    const win = doc.defaultView;
    win.history.pushState({ ...win.history.state, nsfCitation: true }, '', win.location.href);
    back.addEventListener('click', () => win.history.state?.nsfCitation ? win.history.back() : restore());
    back.addEventListener('citationback', restore);
  } else back.addEventListener('click', restore);
  source.append(back);
  source.scrollIntoView({ block: 'center' });
  source.focus({ preventScroll: true });
}
