// The Growth view's Sleep card (docs/sleep; spec section 11): drawn only from GET /api/sleep (sleep/view.py record).
// Every element of the card that shows text or a box carries data-field, the field of that record it shows or acts on
// (only structural tags inside a bound element go without: lists and their items, table parts, labels, summaries
// and disclosures), and nothing in it moves or changes unless that record changed: the card is redrawn only when the
// record differs from the one drawn last (a poll every SLEEP_POLL_MS while Growth is open). The owner's commands go to
// POST /api/sleep/{now, wake, pause, resume, cancel, config}; a refusal comes back as a fixed word, said here in plain
// words. console.js passes its helpers in (ctx), so the card requests, reports and confirms the way every other view
// does.

const SLEEP_POLL_MS = 15000;
const DAYS = [['mon', 'Monday'], ['tue', 'Tuesday'], ['wed', 'Wednesday'], ['thu', 'Thursday'], ['fri', 'Friday'],
              ['sat', 'Saturday'], ['sun', 'Sunday']];
const INTENSITIES = ['light', 'standard', 'deep'];
const MB = 1e6;
// The open cycle's state (sleep/cycle.py STATES), and "off" and "idle" when none is open: [badge, sentence]
const STATE_WORDS = {
  off: ['Off', 'Sleep is off.'],
  idle: ['On', 'Sleep is on. No cycle is open now.'],
  running: ['Asleep', 'A cycle is working through the records.'],
  paused: ['Paused', 'A cycle is paused by you.'],
  yielding: ['Waiting', 'A cycle is waiting'],
  closing: ['Closing', 'A cycle is closing: its research tasks are stopped and what it spent is counted.'],
};
// The words `nsf sleep` says for the record's fixed words come in the record itself (its "words": sleep/cli.py's own
// tables), so the card and the terminal never drift apart. The tables below are the card's own: its sentences, and
// its fallbacks for the terminal tables that are not served yet (a served word always wins: served()).
// The phases, in refs.PHASE_WORDS: what each one does (phases.py), for the open cycle and the report's groups. The
// report groups its lines in this order; the closing checks write their lines under "validate", between improve
// and close.
const PHASE_WORDS = { reflect: 'Looking back over the records since the last cycle',
  consolidate: 'Tidying the records: what expired, duplicates and contradictions',
  discover: 'Researching what the records give a reason to look into',
  synthesise: 'Writing follow-up questions from what was found',
  improve: 'Reviewing the checks and the candidate policies (nothing is applied)',
  validate: 'Checking what changed', close: 'Closing: the day’s snapshot and the report' };
const PHASE_ORDER = Object.keys(PHASE_WORDS);
const REQUEST_WORDS = { pause: 'pause', resume: 'resume', wake: 'wake', cancel: 'cancel' };
// what each request leaves the cycle in when it applies (cycle.py _apply_request)
const REQUEST_STATE = { pause: 'paused', resume: 'running', wake: 'closing', cancel: 'cancelled' };
// The card's own sentence for a "why" word whose terminal sentence names a command (the terminal keeps its own).
const CARD_WHY = { writes_paused: 'saving is paused for now' };
// The report lines that state something (their word), not a count.
const STATE_LINES = ['gate', 'snapshot', 'growth', 'm1'];
// The words that say a step could not run for a reason the owner can act on (refs.SKIPS): "needs you". Not the
// cycle's own budget: a cycle that used it up ends as planned (its remaining research steps say so in the report).
const BLOCKERS = ['no_worker', 'unavailable', 'web_off', 'growth_bound', 'autonomy_off', 'allowance_spent',
  'cap_reached', 'refused_at_submit'];
// sleep/cli.py SETTING_WORDS (config.ERRORS), the zone words (window.WARNINGS) and the route's own no_change: the
// console's own, because its fields are not the terminal's options (the terminal's words name its option syntax)
const SETTING_WORDS = {
  bad_enabled: 'on or off is true or false', bad_schedule: 'each day’s window is a start and an end, or off',
  bad_time: 'a time is a 24-hour HH:MM, like 23:00', empty_window: 'a window cannot start and end at the same time',
  schedule_overlap: 'a window that crosses midnight must end before the next day’s window starts',
  bad_timezone: 'a time zone is a name like Europe/Berlin, or system',
  bad_intensity: 'the intensity is light, standard or deep',
  bad_duration: 'the longest cycle is a whole number of minutes from 1 to 1440, or empty',
  bad_money: 'the money cap is a number of dollars from 0 to 1000, in whole cents',
  zone_unknown: 'that time zone is not known on your machine', no_zone_database: 'your machine has no time-zone database',
  zone_not_set: 'your machine names no time zone', no_change: 'nothing was changed',
};
// A zone that cannot be used: [what is wrong and what to do, in plain words; the terminal command, under "Technical
// detail", or null]. The card has no field for the zone, so naming one is done in a terminal.
const ZONE_COMMAND = 'In a terminal, with your own zone in place of Europe/Berlin: `nsf sleep config --zone Europe/Berlin`';
const ZONE_WORDS = {
  zone_not_set: ['Your machine names no time zone, so the window is read in UTC (23:00 means 23:00 UTC). To have it read in your own time, name your time zone for sleep: how is under Technical detail.', ZONE_COMMAND],
  no_zone_database: ['Your machine has no time-zone database, so the window is read in UTC (23:00 means 23:00 UTC).', null],
  zone_unknown: ['The time zone you named is not known on your machine, so the window is read in UTC (23:00 means 23:00 UTC). To have it read in your own time, name a time zone your machine knows: how is under Technical detail.', ZONE_COMMAND],
};
const DAMAGED = 'Your saved sleep settings were damaged, so sleep is off and the defaults are shown. Turning sleep on saves the settings shown below.';
const NO_SCHEDULER = 'Nothing on your machine starts sleep by itself yet, so no cycle will run. Run `nsf start`, or ask whoever set up your machine to turn on the sleep timer.';
const TIMER = 'The sleep timer is turned on with `systemctl enable --now neuroscifi-webcortex-tick.timer`; it runs `nsf sleep tick` every 15 minutes.';
const SCHEDULER_UNKNOWN = 'Sleep cannot tell whether anything starts it on your machine. If no cycle ever runs, start `nsf start`.';
const AUTONOMY_OFF = 'Autonomous research is off, so sleep researches nothing: a cycle only works through the records. Turn autonomous research on under Autonomy.';
// A cycle moves only while something runs sleep's pass (the scheduler's: the console never runs one).
const NOT_RUN_NOW = 'A cycle is open, but nothing on your machine runs it now.';
const NO_PASS = 'Nothing on your machine runs that pass now, so it stays closing until nsf start runs or the sleep timer is turned on.';
const ALLOWANCE = 'Research during sleep is charged to the daily allowance for autonomous research, so it runs only while autonomous research is on. Nothing is applied without you: what research finds stays provisional, and no setting changes.';
const s = { ctx: null, rec: null, sig: '', dirty: false, timer: null, main: null, fold: null, draws: 0 };
const $ = (id) => document.getElementById(id);
const status = () => $('sleepStatus');
const cap = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const money = (x) => (Number(x) > 0 ? `at most $${Number(x).toFixed(2)}` : 'no money');
const words = () => s.rec.words;
// The terminal's word for `key` in its table `name` (sleep/view.py WORDS), else null (never the raw word).
const served = (name, key) => words()[name]?.[key] ?? null;
const why = (word) => CARD_WHY[word] ?? words().why[word] ?? SETTING_WORDS[word] ?? 'it was refused';
// a fixed word no table says yet, as words: its underscores as spaces (only for names: a line's, a policy's)
const plain = (word) => String(word).replaceAll('_', ' ');
const minutesOf = (seconds) => (seconds < 60 ? 'under a minute' : `${(seconds / 60).toFixed(1)} minutes`);
const several = (n, one, many) => `${n} ${n === 1 ? one : many}`;

// An instant as `nsf sleep status` writes it ("Fri 15 Jan 23:00"), as the wall time of the windows' zone: the record
// gives that zone's offset at each instant it holds (view.py "offsets": the machine's own zone for "system", whatever
// zone this browser is in); an instant it does not hold is read in the saved zone, or this browser's.
function when(rec, t) {
  if (t === null || t === undefined) return '—';
  const options = { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' };
  const offset = rec.offsets?.[String(Math.trunc(t))];
  let parts;
  if (offset !== undefined) {
    parts = new Intl.DateTimeFormat('en-GB', { ...options, timeZone: 'UTC' }).formatToParts(new Date((Math.trunc(t) + offset * 60) * 1000));
  } else {
    const zone = rec.settings.zone_warning ? 'UTC' : rec.settings.timezone === 'system' ? undefined : rec.settings.timezone;
    try {
      parts = new Intl.DateTimeFormat('en-GB', { ...options, timeZone: zone }).formatToParts(new Date(t * 1000));
    } catch {
      parts = new Intl.DateTimeFormat('en-GB', options).formatToParts(new Date(t * 1000));
    }
  }
  const p = Object.fromEntries(parts.map((x) => [x.type, x.value]));
  return `${p.weekday} ${p.day} ${p.month} ${p.hour}:${p.minute}`;
}

function bound(field, tag, attrs = {}, ...kids) { return s.ctx.h(tag, { ...attrs, 'data-field': field }, ...kids); }
// An element a shared helper made (a badge, an empty line, a table's box), bound to the field it shows.
function mark(el, field) { el.setAttribute('data-field', field); return el; }
// A shared helper's whole element (a budget meter): every part of it shows that one field.
function markAll(el, field) {
  for (const e of [el, ...el.querySelectorAll('*')]) if (!e.hasAttribute('data-field')) e.setAttribute('data-field', field);
  return el;
}
// Text that may name commands in `backticks`, its <code> parts bound to the field the text shows.
function richBound(field, text) { return s.ctx.rich(text).map((x) => (x instanceof Node ? mark(x, field) : x)); }
// "Technical detail" (console.js), named for what it holds so two of them never share a redraw key (redraw keeps a
// disclosure open by its summary's name).
function technical(what, ...kids) {
  const box = s.ctx.technical(...kids);
  box.querySelector('summary').setAttribute('aria-label', `Technical detail: ${what}`);
  return box;
}

function attention(field, text) {
  const { h, badge } = s.ctx;
  return h('p', { class: 'sub', 'data-field': field }, mark(badge('Attention', 'warn'), field), ' ', ...richBound(field, text));
}

// ---- the main part: state, next window, the switch, the commands, the places, history --------------------------

function stateLine(rec) {
  const { badge } = s.ctx;
  let [word, sentence] = STATE_WORDS[rec.state] ?? [rec.state, rec.state];
  const c = rec.cycle;
  let said = sentence, field = 'state';
  if ((rec.state === 'running' || rec.state === 'yielding') && rec.scheduler === false) {
    [word, said, field] = ['Open', NOT_RUN_NOW, 'scheduler'];   // nothing moves it: never "working"
  } else if (rec.state === 'yielding') said = c.why ? `${sentence}, because ${why(c.why)}.` : `${sentence}.`;
  else if (rec.state === 'paused' && c.why) said = `${sentence} Resuming waits, because ${why(c.why)}.`;
  else if (rec.state === 'closing') {
    said = `${sentence} The next pass ends it.${rec.scheduler === false ? ' ' + NO_PASS : ''}`;
    field = 'scheduler';   // the closing sentence also says the scheduler
  }
  return bound('state', 'p', { class: 'sleepstate' }, mark(badge(word, rec.cycle ? 'info' : 'neutral'), 'state'), ' ',
    field === 'state' ? said : bound(field, 'span', { text: said }));
}

function cycleFacts(rec) {
  const { kv } = s.ctx;
  const c = rec.cycle;
  const request = c.request === null ? null
    : `Your request to ${REQUEST_WORDS[c.request] ?? c.request} is waiting for the pass that works on the cycle.`;
  return bound('cycle', 'div', {},
    kv([['Phase now', bound('cycle.phase', 'span', { text: c.phase === null ? (c.step ? 'between steps' : 'not started yet') : PHASE_WORDS[c.phase] ?? cap(plain(c.phase)) })],
        ['Started', bound('cycle.opened_at', 'span', { text: `${when(rec, c.opened_at)}, ${served('triggers', c.trigger) ?? 'started'}` })],
        ['Ends by', bound('cycle.ends_at', 'span', { text: when(rec, c.ends_at) })],
        request ? ['Your request', bound('cycle.request', 'span', { text: request })] : null]),
    technical('the open cycle', kv([['Cycle', bound('cycle.id', 'code', { text: c.id })],
      ['Step now', bound('cycle.step', 'span', { text: c.step ? `${c.step.phase}.${c.step.step} (${c.step.state})` : 'waiting for the next step' })]])));
}

function windowFacts(rec) {
  const { kv } = s.ctx;
  const w = rec.window;
  const next = rec.enabled ? 'Next window' : 'If you turn it on, the first window';
  return bound('window', 'div', {}, kv([
    rec.enabled && w.open ? ['Window open now', bound('window.open', 'span', { text: `until ${when(rec, w.open.end)}` })] : null,
    [next, bound('window.next', 'span', { text: spanText(rec, w.next, 'none: no day has a window') })]]));
}

// A window ({start, end}) in words, or `none` when there is no window.
function spanText(rec, w, none) { return w ? when(rec, w.start) + ' to ' + when(rec, w.end) : none; }

// When sleep is off: what turning it on will do (window, budget, the allowance, nothing applied by itself).
function offWords(rec) {
  const { h, agentText } = s.ctx;
  const b = rec.budget;
  return bound('enabled', 'div', { class: 'sleepoff' },
    h('p', { 'data-field': 'budget' }, agentText('When sleep is on, {agent} works through the records already held, inside each window and within a fixed budget a cycle: ') + `at most ${b.minutes} minutes of work and ${b.tasks} research tasks, no model calls and ${money(b.money)}.`),
    h('p', { class: 'sub', 'data-field': 'autonomy_on', text: ALLOWANCE }));
}

function attentionLines(rec) {
  const out = [];
  const st = rec.settings;
  if (st.problem) out.push(attention('settings.problem', DAMAGED));
  if (st.zone_warning) {
    const [said, how] = ZONE_WORDS[st.zone_warning] ?? ['The window is read in UTC.', null];
    out.push(how === null ? attention('settings.zone_warning', said)
      : bound('settings.zone_warning', 'div', {}, attention('settings.zone_warning', said),
        technical('the time zone', bound('settings.zone_warning', 'p', { class: 'sub' }, ...richBound('settings.zone_warning', how)))));
  }
  if (rec.enabled || rec.cycle) {
    if (rec.scheduler === false) {
      out.push(bound('scheduler', 'div', {}, attention('scheduler', NO_SCHEDULER),
        technical('starting sleep', bound('scheduler', 'p', { class: 'sub' }, ...richBound('scheduler', TIMER)))));
    }
    if (rec.scheduler === null) out.push(attention('scheduler', SCHEDULER_UNKNOWN));
  }
  if (rec.enabled && !rec.autonomy_on) out.push(attention('autonomy_on', AUTONOMY_OFF));
  return out;
}

function switchControl(rec) {
  const { h } = s.ctx;
  return bound('enabled', 'div', {},
    h('label', { class: 'check switch', for: 'sleepSwitch' },
      bound('enabled', 'input', { type: 'checkbox', role: 'switch', id: 'sleepSwitch', 'aria-label': 'Sleep', checked: rec.enabled, 'aria-describedby': 'sleepSwitchHelp', onchange: onSwitch }),
      bound('enabled', 'span', { class: 'switchtrack', 'aria-hidden': 'true' }, bound('enabled', 'span', { class: 'knob' })),
      bound('enabled', 'span', { text: 'Sleep' }),
      bound('enabled', 'span', { class: 'switchword', 'aria-hidden': 'true', text: rec.enabled ? 'On' : 'Off' })),
    bound('enabled', 'p', { id: 'sleepSwitchHelp', class: 'sub', text: 'Turning sleep on asks you to confirm. Turning it off cancels an open cycle (at once, or at its next step if it is working right now).' }));
}

const COMMANDS = [['wake', 'Wake', ['running', 'paused', 'yielding']], ['pause', 'Pause', ['running', 'yielding']],
                  ['resume', 'Resume', ['paused']], ['cancel', 'Cancel the cycle', ['running', 'paused', 'yielding', 'closing']]];

function commands(rec) {
  const c = rec.cycle;
  if (!c) {
    const refused = rec.refusal;
    return bound('refusal', 'div', {},
      bound('refusal', 'div', { class: 'buttons', role: 'group', 'aria-label': 'Sleep commands' },
        bound('refusal', 'button', { type: 'button', class: 'primary', id: 'sleepNow', disabled: refused !== null, 'aria-describedby': refused ? 'sleepNowWhy' : null, onclick: sleepNow }, 'Sleep now')),
      refused ? bound('refusal', 'p', { class: 'sub why', id: 'sleepNowWhy', text: `Not now: ${why(refused)}.` }) : null);
  }
  const pending = c.request === 'cancel';
  return bound('cycle.state', 'div', { class: 'buttons', role: 'group', 'aria-label': 'Sleep commands' },
    COMMANDS.filter(([, , states]) => states.includes(c.state)).map(([word, label]) =>
      bound('cycle.state', 'button', { type: 'button', id: `sleep${cap(word)}`, disabled: pending, onclick: (ev) => command(ev, word) }, label)));
}

// ---- the last report, the agenda and the candidate policies (record fields "report", "agenda", "policies") ------
// Shown once sleep is on or a cycle has run (while sleep is off and nothing ever ran, the card says only what turning
// it on will do): each says what is true, also when there is nothing yet. Fixed here, after the commands, in order.
// The report opens with three plain lines (what was looked over, what was researched and kept, what needs you); the
// phases' lines are behind "The whole report" with their counts in the terminal's words, record ids behind each line's
// "Record ids", and the steps (and a count under a key with no word, from a report older than its table) under
// "Technical detail".

const lineName = (e) => words().lines[e.line] ?? plain(e.line);
const said = (x) => words().skips[x] ?? words().agenda[x] ?? words().close[x] ?? served('values', x) ?? served('verdicts', x);

// One report line (report.LINE) in words: its name (the terminal's word), its count, and its word when a plain word
// says it: why a step did nothing, what was not measured, or the line's state; a word with no plain word is left out.
function lineText(e) {
  const W = words(), name = cap(lineName(e)), w = e.word, word = w ? said(w) : null;
  if (e.line === 'no_candidate_supported') return `${name}.`;               // the neutral outcome, a normal line
  if (e.line === 'not_run') return `This phase did not run${word ? `, because ${word}` : ''}.`;   // its word: why the cycle closed
  if (w && W.skipped.includes(w)) return `${name}: not done, because ${word ?? 'it had nothing to do'}.`;
  if (w && W.unmeasured.includes(w) && word) return `${name}: ${word}.`;
  if (STATE_LINES.includes(e.line) && word) return `${name}: ${word}.`;   // a state, not a count
  if (e.line === 'policies') return `${name}: ${e.n}.`;                    // its word is the evidence (said below)
  return `${name}: ${e.n}${word ? `, ${word}` : ''}.`;
}

// A line's counts: those a plain word names are said with it; the others go under the report's Technical detail.
function countsOf(e) {
  const named = [], bare = [];
  for (const [k, v] of Object.entries(e.counts ?? {})) {
    const word = served('counts', k);
    (word ? named : bare).push([word ?? k, v]);
  }
  return { named, bare };
}

// A line's sentence with the counts a plain word names
function lineSentence(e) {
  const { named } = countsOf(e);
  const count = (v) => (typeof v === 'number' ? v.toLocaleString('en') : v);   // 1130496 bytes as 1,130,496
  return lineText(e) + (named.length ? ` ${cap(named.map(([k, v]) => `${k}: ${count(v)}`).join(', '))}.` : '');
}

function lineItem(e, n) {
  const { h } = s.ctx;
  const field = `report.wake.lines.${n}`, refs = e.refs ?? [];
  const text = lineSentence(e);
  return bound(field, 'li', {}, text,
    refs.length ? bound(field, 'details', { class: 'sleepdetails' },
      h('summary', { 'aria-label': `Record ids: ${lineText(e)}`, text: 'Record ids' }),
      h('ul', { class: 'sleeprefs' }, refs.map((r) => h('li', {}, bound(field, 'code', { text: r }))))) : null);
}

function tally(t) {
  const parts = [t.done ? `${several(t.done, 'step', 'steps')} did work` : null,
    t.skipped ? `${t.skipped} had nothing to do` : null, t.failed ? `${t.failed} failed` : null,
    t.waiting ? `${t.waiting} waiting` : null].filter(Boolean);
  return parts.length ? `${cap(parts.join('; '))}.` : 'No step ran.';
}

function phaseGroups(wake) {
  const { h } = s.ctx;
  const indexed = wake.lines.map((e, n) => [e, n]);
  const known = [...PHASE_ORDER, ...Object.keys(wake.phases).filter((p) => !PHASE_ORDER.includes(p)),
                 ...new Set(wake.lines.map((e) => e.phase).filter((p) => !PHASE_ORDER.includes(p) && !(p in wake.phases)))];
  return known.map((phase) => {
    const mine = indexed.filter(([e]) => e.phase === phase);
    const t = wake.phases[phase];
    if (!mine.length && !t) return null;
    const field = t ? `report.wake.phases.${phase}` : 'report.wake.lines';
    return bound(field, 'div', { class: 'sleepphase' },
      bound(field, 'h4', { text: PHASE_WORDS[phase] ?? cap(plain(phase)) }),
      t ? bound(field, 'p', { class: 'sub', text: tally(t) }) : null,
      mine.length ? h('ul', { class: 'sleeplines' }, mine.map(([e, n]) => lineItem(e, n))) : null);
  });
}

// The three lines an owner reads first, from the report's lines and its phases' tallies.
function summary(wake) {
  const W = words(), lines = wake.lines;
  const counted = (e) => typeof e.n === 'number' && e.n > 0 && !(e.word && (W.skipped.includes(e.word) || W.unmeasured.includes(e.word)));
  const looked = lines.filter((e) => (e.phase === 'reflect' || e.phase === 'consolidate') && counted(e)
    && !STATE_LINES.includes(e.line) && !['failures', 'refusals'].includes(e.line)).map((e) => `${e.n} ${lineName(e)}`);
  const sum = (name) => lines.filter((e) => e.line === name && counted(e)).reduce((n, e) => n + e.n, 0);
  const queued = sum('submitted'), rechecked = sum('rechecked');
  const outcomes = lines.filter((e) => e.line === 'outcome' && counted(e))
    .map((e) => `${e.n} ${W.agenda[e.word] ?? 'with no status yet'}`);
  let research;
  if (queued + rechecked > 0) {
    const asked = [queued ? `${queued} ${W.lines.submitted ?? 'research tasks queued'}` : null,
      rechecked ? `${rechecked} ${W.lines.rechecked ?? 're-verifications queued'}` : null].filter(Boolean);
    research = `Researched: ${asked.join(', ')}${outcomes.length ? `; ${outcomes.join(', ')}` : ''}.`;
  } else {
    const reason = ['submitted', 'gate', 'rechecked'].map((name) => lines.find((e) => e.line === name && e.word && W.skipped.includes(e.word)))
      .find(Boolean);
    research = reason && said(reason.word) ? `Researched nothing this time, because ${said(reason.word)}.` : 'Researched nothing this time.';
  }
  const failedSteps = Object.values(wake.phases).reduce((n, t) => n + (Number(t?.failed) || 0), 0);
  const disputed = lines.filter((e) => e.line === 'outcome' && e.word === 'disputed' && counted(e)).reduce((n, e) => n + e.n, 0);
  const reasons = [...new Set(lines.filter((e) => BLOCKERS.includes(e.word)).map((e) => said(e.word)).filter(Boolean))];
  const needs = [failedSteps ? `${several(failedSteps, 'step', 'steps')} failed` : null,
    sum('failures') ? `${sum('failures')} ${W.lines.failures ?? 'failed tasks'}` : null,
    disputed ? `${several(disputed, 'agenda item', 'agenda items')} disputed` : null,
    sum('knowledge_disputed') ? `${sum('knowledge_disputed')} ${W.lines.knowledge_disputed ?? 'knowledge disputed'}` : null,
    reasons.length ? `some steps could not run, because ${reasons.join(' and ')}` : null].filter(Boolean);
  return [looked.length ? `Looked over the records: ${looked.join(', ')}.` : 'Looked over the records: nothing new since the last cycle.',
    research, needs.length ? `Needs you: ${needs.join('; ')}.` : 'Nothing needs you.'];
}

// A wake report as report.py writes it; anything else (a damaged row) is said to be unreadable, never thrown.
function readable(wake) {
  return wake !== null && typeof wake === 'object' && Array.isArray(wake.lines) && wake.phases !== null
    && typeof wake.phases === 'object' && wake.lines.every((e) => e !== null && typeof e === 'object'
      && typeof e.line === 'string' && typeof e.phase === 'string' && (e.refs === undefined || Array.isArray(e.refs)));
}

function wakeBlock(r) {
  const { h } = s.ctx;
  try {
    if (!readable(r.wake)) throw new TypeError('unreadable');
    const [looked, research, needs] = summary(r.wake);
    return [bound('report.wake.lines', 'p', { class: 'sleepsum', text: looked }),
      bound('report.wake.lines', 'p', { class: 'sleepsum', text: research }),
      bound('report.wake', 'p', { class: 'sleepsum', text: needs }),
      // behind the one disclosure: first the four headings `nsf sleep report` prints (V1 L4), then the phases
      bound('report.wake', 'details', { class: 'sleepwhole' }, h('summary', { text: 'The whole report' }),
        ...reportGroups(r.groups), bound('report.wake', 'div', {}, phaseGroups(r.wake)))];
  } catch {
    return [bound('report.wake', 'p', { class: 'empty', text: 'The report of this cycle could not be read.' })];
  }
}

// The report's four headings (report.groups, V1 L4), as `nsf sleep report` prints them: the terminal's heading words
// (words().groups), each group's lines in the card's words (a LINE) or the server's own sentence ({said}). A group
// with no line is not in the record, so it is not shown; a record without groups (an older server) shows none.
function reportGroups(groups) {
  const { h } = s.ctx;
  if (!Array.isArray(groups)) return [];
  return groups.filter((g) => g && typeof g === 'object' && served('groups', g.group) && Array.isArray(g.lines)).map((g, n) =>
    bound(`report.groups.${n}`, 'div', { class: 'sleepgroup', 'data-group': g.group },
      bound(`report.groups.${n}`, 'h4', { text: served('groups', g.group).replace(/:$/, '') }),
      h('ul', { class: 'sleeplines' }, g.lines.filter((e) => e && typeof e === 'object').map((e) =>
        bound(`report.groups.${n}`, 'li', { text: typeof e.said === 'string' ? e.said : typeof e.line === 'string' ? lineSentence(e) : '' })))));
}

function reportTechnical(r) {
  const { table, kv } = s.ctx;
  const rows = (Array.isArray(r.steps) ? r.steps : []).map((x) => [`${x.phase}.${x.step}`, x.state, x.skipped ?? x.reason ?? '—', String(x.tries)]);
  const bare = readable(r.wake) ? r.wake.lines.flatMap((e) => countsOf(e).bare.map(([k, v]) => [lineName(e), k, String(v)])) : [];
  return technical('the last report', kv([['Cycle', bound('report.cycle', 'code', { text: r.cycle })]]),
    mark(table('Steps of the last cycle', ['Step', 'State', 'Why', 'Tries'], rows), 'report.steps'),
    bare.length ? mark(table('Counts of the report’s lines', ['Line', 'Count', 'Value'], bare), 'report.wake.lines') : null);
}

function reportPlace(rec) {
  const { empty } = s.ctx;
  const r = rec.report;
  const head = bound('report', 'h3', { text: 'Last report' });
  if (r === null) return [head, mark(empty('No cycle has closed yet, so there is no report.'), 'report')];
  const W = words();
  const ended = `${cap(W.states[r.state] ?? 'closed')}: ${W.close[r.close_reason] ?? 'it closed'}.`;
  const spent = r.spent && 'seconds' in r.spent
    ? `Work: ${minutesOf(r.spent.seconds)}, ${r.spent.tasks} research tasks, ${r.spent.requests} requests.` : null;
  return [head,
    bound('report.closed_at', 'p', {},
      `The cycle of ${spanText(rec, { start: r.opened_at, end: r.closed_at }, '—')}, ${served('triggers', r.trigger) ?? 'started'}. `,
      bound('report.close_reason', 'span', { text: ended })),
    spent ? bound('report.spent', 'p', { class: 'sub', text: spent }) : null,
    ...(r.wake === null || r.wake === undefined
      ? [bound('report.wake', 'p', { class: 'empty', text: W.no_wake[r.state] ?? W.no_wake.open })]
      : wakeBlock(r)),
    reportTechnical(r)];
}

function agendaPlace(rec) {
  const { empty, table } = s.ctx;
  const a = rec.agenda;
  const head = bound('agenda', 'h3', { text: 'Agenda' });
  if (a === null) return [head, mark(empty('The agenda is empty: no research has been planned yet.'), 'agenda')];
  const W = words(), statuses = Object.entries(a.counts).filter(([, n]) => n > 0);
  const total = statuses.reduce((sum, [, n]) => sum + n, 0);
  const code = (text) => (text ? bound('agenda.items', 'code', { text }) : '—');
  const rows = a.items.map((x) => [code(x.id), cap(served('kinds', x.kind) ?? 'an item'), W.agenda[x.status] ?? 'with no status yet',
    String(x.attempts), code(x.ref), code(x.task), code(x.parent)]);
  return [head,
    bound('agenda.counts', 'p', { text: statuses.map(([k, n]) => `${cap(W.agenda[k] ?? 'with no status yet')}: ${n}`).join(', ') + '.' }),
    technical('the agenda', mark(table('Agenda items, newest first', ['Item', 'Kind', 'Status', 'Tried', 'About', 'Research task', 'Follows'], rows), 'agenda.items'),
      total > a.items.length ? bound('agenda.items', 'p', { class: 'sub', text: `The newest ${a.items.length} of ${total} items are shown.` }) : null)];
}

function policiesPlace(rec) {
  const { table } = s.ctx;
  const p = rec.policies;
  const head = bound('policies', 'h3', { text: 'Candidate policies' });
  if (p.evidence === 'unreadable') {
    return [head, bound('policies.evidence', 'p', { class: 'empty', text: 'The list of candidate policies could not be read, so none is shown.' })];
  }
  const name = (x) => served('policies', x) ?? plain(x);
  const names = p.supported.map(name);
  const rows = p.policies.map((x) => [cap(name(x.policy)), cap(served('categories', x.category) ?? 'other'),
    cap(served('verdicts', x.verdict) ?? 'not known')]);
  return [head,
    bound('policies.supported', 'p', { text: names.length ? `Supported so far: ${names.join(', ')}.` : 'No candidate policy has a supported result yet.' }),
    bound('policies.evidence', 'p', { class: 'sub', text: p.evidence === 'none'
      ? `None has been tested yet: each shows “${words().verdicts.not_run}” until test runs have recorded evidence for it. Nothing is applied without you.`
      : 'Their results come from recorded test runs. Nothing is applied without you.' }),
    p.policies.length ? mark(table('Candidate policies and their results', ['Policy', 'Kind', 'Result'], rows), 'policies.policies') : null,
    bound('policies.model_weights', 'p', { class: 'sub', text: p.model_weights.length ? `Model weights: ${p.model_weights.length}.` : 'None of them changes the model’s weights.' })];
}

function places(rec) {
  const shown = rec.enabled || rec.history.length > 0 || rec.report !== null || rec.agenda !== null;
  return [['report', reportPlace], ['agenda', agendaPlace], ['policies', policiesPlace]].map(([key, make]) =>
    s.ctx.h('section', { class: 'sleepplace', 'data-place': key, 'data-field': key, hidden: !shown }, shown ? make(rec) : null));
}

function history(rec) {
  const { table, empty } = s.ctx;
  const head = bound('history', 'h3', { text: 'History' });
  if (!rec.history.length) return bound('history', 'div', {}, head, mark(empty('No cycle has run yet.'), 'history'));
  const W = words();
  const rows = rec.history.map((x) => [
    `${when(rec, x.window_start)} to ${when(rec, x.window_end)}`,
    x.state === 'missed' ? 'not started' : served('triggers', x.trigger) ?? 'started',
    ((x.state === 'running' || x.state === 'yielding') && rec.scheduler === false ? 'Open, but nothing runs it'
      : cap(W.states[x.state] ?? 'closed')) + (x.close_reason && x.state !== 'missed' ? ': ' + (W.close[x.close_reason] ?? 'it closed') : ''),
    x.spent && 'seconds' in x.spent ? `${minutesOf(x.spent.seconds)} of work, ${x.spent.tasks} research tasks` : '—']);
  return bound('history', 'div', {}, head, mark(table('Sleep cycles, newest first', ['Window', 'Started', 'State', 'Work'], rows), 'history'));
}

function mainBlock(rec) {
  return [stateLine(rec), rec.cycle ? cycleFacts(rec) : windowFacts(rec), !rec.enabled && !rec.cycle ? offWords(rec) : null,
          ...attentionLines(rec), switchControl(rec), commands(rec), ...places(rec), history(rec)];
}

// ---- behind the disclosure: schedule and intensity, and the budgets ----------------------------------------------

function dayRow(rec, day, name) {
  const { h } = s.ctx;
  const span = rec.settings.schedule[day], field = `settings.schedule.${day}`;
  return bound(field, 'div', { class: 'sleepday' },
    h('label', { class: 'check', for: `sleepOn-${day}` },
      bound(field, 'input', { type: 'checkbox', id: `sleepOn-${day}`, 'data-day': day, 'aria-label': `Sleep on ${name}`, checked: span !== null }), name),
    bound(field, 'input', { type: 'time', id: `sleepFrom-${day}`, value: span ? span[0] : '23:00', disabled: span === null, 'aria-label': `${name}: from` }),
    bound(field, 'span', { 'aria-hidden': 'true', text: 'to' }),
    bound(field, 'input', { type: 'time', id: `sleepTo-${day}`, value: span ? span[1] : '06:00', disabled: span === null, 'aria-label': `${name}: until` }));
}

function settingsForm(rec) {
  const { h } = s.ctx;
  const st = rec.settings;
  return bound('settings', 'form', { id: 'sleepSettings', class: 'sleepform', novalidate: true, onsubmit: save,
                                     oninput: () => { s.dirty = true; }, onchange: toggleDay },
    bound('settings.schedule', 'fieldset', {}, h('legend', { text: 'Windows' }), DAYS.map(([day, name]) => dayRow(rec, day, name)),
      bound('settings.timezone', 'p', { class: 'sub', text: st.timezone === 'system' ? 'Times are in your machine’s time zone.' : `Times are in the time zone ${st.timezone}.` })),
    bound('settings.intensity', 'div', {},
      h('label', { for: 'sleepIntensity', text: 'Intensity' }),
      bound('settings.intensity', 'select', { id: 'sleepIntensity', 'aria-label': 'Intensity' }, INTENSITIES.map((name) => {
        const b = rec.budgets[name];
        return h('option', { value: name, selected: name === st.intensity, 'data-field': `budgets.${name}` },
          `${cap(name)}: ${b.minutes} min, ${b.tasks} tasks`);
      }))),
    bound('settings.duration_minutes', 'div', {},
      h('label', { for: 'sleepDuration', text: 'Longest cycle (minutes)' }),
      bound('settings.duration_minutes', 'input', { type: 'number', id: 'sleepDuration', min: 1, max: 1440, step: 1, inputmode: 'numeric', 'aria-label': 'Longest cycle (minutes)',
                   value: st.duration_minutes ?? '', 'aria-describedby': 'sleepDurationHelp' }),
      bound('settings.cap_minutes', 'p', { class: 'sub', id: 'sleepDurationHelp', text: `Empty: as long as the intensity’s minutes of work. Now: ${st.cap_minutes} minutes.` })),
    bound('settings', 'div', { class: 'buttons' },
      bound('settings', 'button', { type: 'submit', class: 'primary', id: 'sleepSave' }, 'Save'),
      bound('settings', 'button', { type: 'button', id: 'sleepUndo', onclick: undo }, 'Undo changes')));
}

function budgetBlock(rec) {
  const { h, kv, meter } = s.ctx;
  const c = rec.cycle;
  if (!c) {
    const b = rec.budget;
    return bound('budget', 'div', {}, bound('budget', 'h3', { text: 'Budget of a cycle' }), kv([
      ['Longest cycle', `${b.duration_minutes} minutes`], ['Minutes of work', String(b.minutes)], ['Research tasks', String(b.tasks)],
      ['Requests', String(b.requests)], ['Downloads', `${b.bytes / MB} MB`], ['Model calls', 'none'], ['Money', cap(money(b.money))]]));
  }
  const b = c.budget, sp = rec.spent;
  const rows = [['seconds', 'Minutes of work', 'min', sp.seconds, b.minutes * 60], ['tasks', 'Research tasks', 'count', sp.tasks, b.tasks],
                ['requests', 'Requests', 'count', sp.requests, b.requests], ['bytes', 'Downloads (MB)', 'count', sp.bytes / MB, b.bytes / MB]];
  return bound('spent', 'div', {}, bound('spent', 'h3', { text: 'Budget used by this cycle' }),
    h('ul', { class: 'meters', 'aria-label': 'Budget used by this cycle' }, rows.map(([key, name, unit, used, limit]) => {
      const left = Math.max(0, limit - used);
      const rest = unit === 'min' ? (left / 60).toFixed(1) + ' minutes' : String(Math.round(left));
      return markAll(meter('sleep', key, name, unit, { used, limit, left, foot: `${rest} left in this cycle` }), `spent.${key}`);
    })),
    bound('cycle.budget', 'p', { class: 'sub', text: `No model calls and ${money(b.money)}.` }));
}

function foldBlock(rec) {
  const { h } = s.ctx;
  return bound('settings', 'details', { class: 'sleepfold' }, h('summary', { text: 'Schedule, intensity and budget' }),
    settingsForm(rec), budgetBlock(rec),
    bound('budget', 'p', { class: 'sub', text: 'Research is charged to the daily allowance for autonomous research, set under Autonomy.' }));
}

// ---- drawing ------------------------------------------------------------------------------------------------------

function mount(slot) {
  if (s.main?.parentNode === slot && s.fold?.parentNode === slot) return;
  s.main = s.ctx.h('div', { class: 'sleepmain' });
  s.fold = s.ctx.h('div', { class: 'sleepfoldbox' });
  s.ctx.fill(slot, s.main, s.fold);
  s.sig = '';
  s.dirty = false;
}

// Every draw is counted. A read (GET) passes the count it was sent at: when the card was drawn since, its record may
// be older than the one shown (a poll in flight across a command), so it is dropped and the next poll reads again.
// A command's own answer always draws: it is the record after the owner's command. True when the record was drawn.
function draw(rec, sent = null) {
  if (sent !== null && sent !== s.draws) return false;
  s.draws += 1;
  const slot = $('sleepCard');
  mount(slot);
  slot.removeAttribute('aria-busy');
  s.rec = rec;
  const sig = JSON.stringify(rec);
  if (sig === s.sig) return true;
  s.ctx.redraw(s.main, mainBlock(rec));
  if (!s.dirty) s.ctx.redraw(s.fold, foldBlock(rec));
  s.sig = sig;
  return true;
}

// A cycle that opened or closed by itself (seen by a poll, not by the owner's own command) is said once, in the
// card's live region.
function changed(before, rec) {
  const was = before?.cycle?.id ?? null, now = rec.cycle?.id ?? null;
  if (before === null || was === now) return null;
  const W = rec.words, said = [];
  if (was !== null) {
    const past = rec.history.find((x) => x.id === was);
    said.push(past && past.close_reason
      ? `The sleep cycle ended: ${W.states[past.state] ?? 'closed'}, because ${W.close[past.close_reason] ?? 'it closed'}.`
      : 'The sleep cycle ended.');
  }
  if (now !== null) said.push(`A sleep cycle opened, ${served('triggers', rec.cycle.trigger) ?? 'started'}.`);
  return said.join(' ');
}

function schedulePoll() {
  clearTimeout(s.timer);
  s.timer = setTimeout(async () => {
    s.timer = null;
    if (s.ctx.view() !== 'growth') return;
    if (!document.hidden && !s.ctx.offline()) {
      try {
        const sent = s.draws, rec = await s.ctx.api('GET', '/api/sleep');
        const before = s.rec;   // the record drawn now, which a command may have drawn while this read was out
        const text = draw(rec, sent) ? changed(before, rec) : null;
        if (text) { status().textContent = text; status().className = 'msg ok'; }
      } catch { /* read again at the next poll */ }
    }
    schedulePoll();
  }, SLEEP_POLL_MS);
}

export async function show(ctx) {
  s.ctx = ctx;
  const sent = s.draws, rec = await ctx.load('sleep', [$('sleepCard')], () => ctx.api('GET', '/api/sleep'));
  if (rec) draw(rec, sent);
  schedulePoll();
}

// ---- the owner's commands -----------------------------------------------------------------------------------------

// A POST whose refusal (409, or 400 for a setting) is said in plain words; its fixed word stays in the response.
async function post(path, body, said) {
  try {
    return await s.ctx.api('POST', path, body);
  } catch (error) {
    if (error instanceof s.ctx.ApiError && (error.status === 409 || error.status === 400)) {
      const sent = s.draws;
      s.ctx.api('GET', '/api/sleep').then((rec) => draw(rec, sent)).catch(() => {});
      throw new s.ctx.ApiError(0, `${said}: ${why(error.message)}.`);
    }
    throw error;
  }
}

function budgetWords(rec) {
  const b = rec.budget;
  return `at most ${b.minutes} minutes of work, ${b.tasks} research tasks, ${b.requests} requests and ${b.bytes / MB} MB, no model calls and ${money(b.money)}`;
}

// What the dialogs add when nothing on the machine runs sleep, or sleep cannot tell.
function schedulerWords(rec, waits) {
  if (rec.scheduler === false) return ` Nothing on your machine starts sleep by itself yet, so ${waits} until nsf start runs or the sleep timer is turned on.`;
  if (rec.scheduler === null) return ' Sleep cannot tell whether anything starts it on your machine. If no cycle ever runs, start nsf start.';
  return '';
}

async function sleepNow(ev) {
  const button = ev.currentTarget, rec = s.rec;
  const text = `A cycle started now lasts at most ${rec.budget.duration_minutes} minutes, with ${budgetWords(rec)}.` +
    ' Research during sleep is charged to the daily allowance for autonomous research. Nothing is applied without you, and Wake ends the cycle at any time.' +
    schedulerWords(rec, 'the cycle waits');
  if (!await s.ctx.confirmAction('Start a sleep cycle now?', text, 'Sleep now', 'sleep.start')) { button.focus(); return; }
  s.ctx.act(button, status(), async () => {
    const out = await post('/api/sleep/now', {}, 'No cycle was started');
    draw(out.sleep);
    return `A cycle was started. It ends by ${when(out.sleep, out.sleep.cycle?.ends_at)} at the latest.`;
  });
}

function command(ev, word) {
  s.ctx.act(ev.currentTarget, status(), async () => {
    const out = await post(`/api/sleep/${word}`, {}, `Your request to ${word} was not recorded`);
    draw(out.sleep);
    return answer(word, out.result, out.sleep);
  });
}

// What a request did, said only as true as the answer is: "applied" also when the lifecycle cleared a request that
// could not apply in the cycle's state (cycle.py _apply_request), so the state after decides what is said.
function answer(word, r, rec) {
  const W = rec.words;
  if (r.applied && r.state === REQUEST_STATE[word]) {
    if (word === 'wake') return `The cycle is closing: the next pass ends it.${rec.scheduler === false ? ' ' + NO_PASS : ''}`;
    return { pause: 'The cycle is paused.', resume: 'The cycle is working again.', cancel: 'The cycle is cancelled.' }[word];
  }
  if (r.applied) return `Your request to ${word} did not apply: the cycle is ${W.states[r.state] ?? 'closed'} now.`;
  if (['slice_running', 'pause_waits', 'request_changed'].includes(r.reason)) return `Your request to ${word} is recorded: ${why(r.reason)}.`;
  if (word === 'resume' && r.reason) return `Your request to resume is recorded: resuming waits, because ${why(r.reason)}.`;
  if (word === 'pause') return 'Your request to pause is recorded: it applies when the cycle runs again.';
  return `Your request to ${word} is recorded: it applies at the next pass.`;
}

function onText(rec) {
  const w = rec.window.next;
  return s.ctx.agentText('Inside each window, {agent} works through the records already held. ') +
    `Next window: ${spanText(rec, w, 'none is set')}. Each cycle has ${budgetWords(rec)}. ${ALLOWANCE} Your decision is recorded with the time.` +
    schedulerWords(rec, 'no cycle will run');
}

async function onSwitch(ev) {
  const box = ev.currentTarget, on = box.checked;
  if (on) {
    box.checked = false;   // stays off until the owner confirms
    const ok = await s.ctx.confirmAction('Turn sleep on?', onText(s.rec), 'Turn on', 'sleep.on');
    box.focus();
    if (!ok) { status().textContent = 'Sleep stays off. Nothing was saved.'; status().className = 'msg ok'; return; }
    box.checked = true;
  }
  s.ctx.act(box, status(), async () => {
    let out;
    try {
      out = await post('/api/sleep/config', { enabled: on }, 'The setting was not saved');
    } catch (error) {
      box.checked = !on;
      throw error;
    }
    draw(out.sleep);
    if (on) return 'Sleep is on, recorded with the time.';
    const cancel = out.result.cancel;   // the open cycle's cancel: applied now, or at a working pass's next step
    if (cancel?.applied) return 'Sleep is off, and the open cycle was cancelled.';
    if (cancel?.cycle) return 'Sleep is off. The open cycle will be cancelled at its next step.';
    return 'Sleep is off.';
  });
}

function toggleDay(ev) {
  const day = ev.target?.dataset?.day;
  if (!day) return;
  for (const id of [`sleepFrom-${day}`, `sleepTo-${day}`]) $(id).disabled = !ev.target.checked;
}

function formBody() {
  const schedule = {};
  for (const [day] of DAYS) schedule[day] = $(`sleepOn-${day}`).checked ? [$(`sleepFrom-${day}`).value, $(`sleepTo-${day}`).value] : null;
  const raw = $('sleepDuration').value.trim(), n = Number(raw);
  return { schedule, intensity: $('sleepIntensity').value, duration_minutes: raw === '' ? null : Number.isInteger(n) ? n : raw };
}

function save(ev) {
  ev.preventDefault();
  const rec = s.rec, body = formBody(), st = rec.settings;
  if (JSON.stringify(body.schedule) === JSON.stringify(st.schedule) && body.intensity === st.intensity && body.duration_minutes === st.duration_minutes) {
    status().textContent = 'Nothing to save: the fields show the saved settings.';
    status().className = 'msg ok';
    return;
  }
  s.ctx.act($('sleepSave'), status(), async () => {
    const out = await post('/api/sleep/config', body, 'The settings were not saved');
    s.dirty = false;
    draw(out.sleep);
    const w = out.sleep.window.next;
    return `Saved. Next window: ${spanText(out.sleep, w, 'none is set')}.`;
  });
}

function undo() {
  s.dirty = false;
  const block = foldBlock(s.rec);
  block.open = true;   // the owner is in the disclosure: it stays open
  s.ctx.fill(s.fold, block);
  $('sleepUndo').focus();
  status().textContent = 'Changes undone: the fields show the saved settings.';
  status().className = 'msg ok';
}
