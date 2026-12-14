// The walkthrough's recorded replays (brief section 9, parts 2 and 3), loaded only on request: site.mjs imports this
// module when See Neuro at work is chosen or its sections come into view. Everything drawn here is the product's own
// code given recorded structures: the Presence controller (app/presence.mjs) fed the aggregator's recorded readings
// through its own seam (`presence.server = state; presence.request()`, as the console's channel does), and the answer
// forms (app/answer-frame.mjs: the revision form for What changed?, the outcome form for an action). The recordings
// are app/replays/*.json (tests/site_replays.py and tests/presence/fixtures/sequences.json); nothing is computed or
// invented here beyond putting recorded lists side by side. Reduced motion: nothing plays by itself.
import { Presence } from './app/presence.mjs';
import { drawWhatChanged, drawAnswer } from './app/answer-frame.mjs';

const reduce = matchMedia('(prefers-reduced-motion: reduce)');
const $ = (id) => document.getElementById(id);

async function recording(src) {
  const r = await fetch(src);
  if (!r.ok) throw new Error(`${src}: ${r.status}`);
  return r.json();
}

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined && v !== false) e.setAttribute(k, v === true ? '' : String(v));
  for (const k of kids.flat(Infinity)) if (k !== null && k !== undefined && k !== false) e.append(k);
  return e;
}

// The recordings' sources are planted test addresses (.example, RFC 2606): said as such, never offered as links.
function testAddresses(node) {
  for (const a of node.querySelectorAll('a[href]')) {
    let host = '';
    try { host = new URL(a.href).hostname; } catch { /* not an address */ }
    if (host.endsWith('.example')) a.replaceWith(el('span', { class: 'replay-test-address' }, a.textContent, ' (a test address)'));
  }
  return node;
}

// ---- part 2: one research run's readings, played by the product's Presence ----
let work = null;
export async function startWork({ autoplay = false } = {}) {
  if (work) { if (autoplay && !reduce.matches) work.play(); return work; }
  const root = $('work-replay');
  const data = await recording(root.dataset.src);
  if (work) return work;
  const readings = data.readings;
  const presence = new Presence($('work-presence'), { channel: null });
  const steps = [...document.querySelectorAll('#work-steps li')];
  const play = $('work-play'), prev = $('work-prev'), next = $('work-next');
  let at = 0, timer = 0, playing = false;
  function show(k) {
    at = Math.max(0, Math.min(readings.length - 1, k));
    presence.server = readings[at].state;
    presence.request();
    const current = steps.filter((li) => Number(li.dataset.reading) <= at).at(-1);
    for (const li of steps) if (li === current) li.setAttribute('aria-current', 'step'); else li.removeAttribute('aria-current');
    prev.disabled = at === 0;
    next.disabled = at === readings.length - 1;
  }
  function schedule() {
    clearTimeout(timer);
    if (!playing) return;
    if (at >= readings.length - 1) { pause(); return; }
    // the recorded gaps, four times faster, each between 0.38 and 2.2 seconds
    const gap = (readings[at + 1].now - readings[at].now) / 4;
    timer = setTimeout(() => { show(at + 1); schedule(); }, Math.min(2200, Math.max(380, gap)));
  }
  function pause() { playing = false; clearTimeout(timer); play.setAttribute('aria-pressed', 'false'); play.textContent = 'Play the recording'; }
  function start() {
    if (at >= readings.length - 1) show(0);
    playing = true;
    play.setAttribute('aria-pressed', 'true');
    play.textContent = 'Pause the recording';
    schedule();
  }
  play.addEventListener('click', () => (playing ? pause() : start()));
  prev.addEventListener('click', () => { pause(); show(at - 1); });
  next.addEventListener('click', () => { pause(); show(at + 1); });
  reduce.addEventListener?.('change', () => { if (reduce.matches) pause(); });
  $('work-controls').removeAttribute('data-pending');
  show(0);
  work = { presence, readings, show, pause, play: () => { if (!playing) start(); }, get at() { return at; }, get playing() { return playing; } };
  if (autoplay && !reduce.matches) start();
  return work;
}

// ---- part 3: change one fact; the rest stays in place ----
const CLASS_WORDS = { changes: 'Changes what is held', confirms: 'Confirms what is held', repeat: 'A copy',
  other_project: 'For another project', older_period: 'About an older period', new: 'New', irrelevant: 'Unrelated' };

function items(list) { return el('ul', {}, list.map((x) => el('li', {}, x))); }
function heldWords(i) { return `${i.statement} (project ${i.project}, ${i.status}${i.version > 1 ? `, version ${i.version}` : ''})`; }

function journeyState(s) {
  const byId = new Map(s.held.map((i) => [i.id, i]));
  const out = [];
  if (s.what_changed) {
    const frame = drawWhatChanged(s.what_changed);
    if (frame) out.push(testAddresses(frame));
  } else {
    out.push(el('h4', {}, 'What your Neuro agent holds'), items(s.held.map(heldWords)));
  }
  if (s.what_changed) {        // the first state has nothing before it to compare with
    const changed = s.changed.map((k) => heldWords(byId.get(k)));
    out.push(el('div', { class: 'change-lists' },
      el('div', {}, el('h4', {}, 'Held facts that changed'), changed.length ? items(changed) : el('p', {}, 'None yet: nothing held has changed.')),
      el('div', {}, el('h4', {}, 'Held facts that remained'), items(s.remained.map((k) => heldWords(byId.get(k)))))));
  }
  if (s.updates.length) {
    out.push(el('details', { class: 'tech' }, el('summary', {}, `The ${s.updates.length} updates, as they were classed`),
      el('table', { class: 'change-updates' },
        el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Class'), el('th', { scope: 'col' }, 'What it said'), el('th', { scope: 'col' }, 'Where'))),
        el('tbody', {}, s.updates.map((u) => el('tr', {}, el('td', {}, CLASS_WORDS[u.class] ?? u.class), el('td', {}, u.statement),
          el('td', {}, `${new URL(u.url).hostname} (a test address)`)))))));
  }
  return out;
}

function actionState(s) {
  const out = [];
  const drawn = drawAnswer(s.task, 'console');
  if (drawn) out.push(...drawn.nodes);
  const lines = s.task.result.limitations;
  if (lines.length) out.push(el('h4', {}, "The report's own lines"), items(lines));
  const gone = s.files_before.filter((f) => !s.files_after.includes(f));
  const added = s.files_after.filter((f) => !s.files_before.includes(f));
  const kept = s.files_after.filter((f) => s.files_before.includes(f));
  out.push(el('div', { class: 'change-lists' },
    el('div', {}, el('h4', {}, 'In the folder, changed'), gone.length || added.length
      ? items([...gone.map((f) => `${f}: no longer there`), ...added.map((f) => `${f}: new`)]) : el('p', {}, 'Nothing.')),
    el('div', {}, el('h4', {}, 'In the folder, remained'), items(kept))));
  return out;
}

let change = null;
export async function startChange() {
  if (change) return change;
  const root = $('change-replay');
  const [a, b] = await Promise.all([recording(root.dataset.a), recording(root.dataset.b)]);
  if (change) return change;
  const cases = { correction: { states: a.states, at: 0 }, permission: { states: b.states, at: 0 } };
  const view = $('change-view'), status = $('change-status');
  const correct = $('change-correct'), withdraw = $('change-withdraw'), next = $('change-next'), back = $('change-back');
  let current = 'correction';
  function render() {
    const c = cases[current];
    const s = c.states[c.at];
    const body = current === 'correction' ? journeyState(s) : actionState(s);
    view.replaceChildren(el('article', { class: 'change-state', 'data-case': current, 'data-state': s.id },
      el('p', { class: 'replay-label' }, a.label), el('h3', {}, s.what), ...body));
    status.textContent = s.what;
    correct.setAttribute('aria-pressed', String(current === 'correction' && c.at > 0));
    withdraw.setAttribute('aria-pressed', String(current === 'permission' && c.at > 0));
    next.hidden = !(current === 'correction' && c.at === 1);
    back.disabled = c.at === 0;
  }
  // the written-out text stays until a change is chosen: the swap follows the reader's own click, never a scroll
  function shown() { view.hidden = false; $('change-text').hidden = true; }
  correct.addEventListener('click', () => { current = 'correction'; cases.correction.at = 1; render(); shown(); });
  withdraw.addEventListener('click', () => { current = 'permission'; cases.permission.at = 1; render(); shown(); });
  // a button that hides or disables itself hands the keyboard focus on, so it is never dropped onto the page
  next.addEventListener('click', () => { cases.correction.at = 2; render(); back.focus(); });
  back.addEventListener('click', () => {
    const c = cases[current];
    if (c.at > 0) { c.at -= 1; render(); }
    if (back.disabled) (current === 'correction' ? correct : withdraw).focus();
    else if (!next.hidden) next.focus();
  });
  render();
  $('change-controls').removeAttribute('data-pending');
  change = { cases, get current() { return current; }, render };
  return change;
}

// read by the site's browser tests
window.__walk = { get work() { return work; }, get change() { return change; } };
