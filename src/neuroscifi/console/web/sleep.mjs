// The Growth view's Sleep card (docs/sleep; spec section 11): drawn only from GET /api/sleep (sleep/view.py record).
// Every element of the card carries data-field, the field of that record it shows or acts on, and nothing in it moves
// or changes unless that record changed: the card is redrawn only when the record differs from the one drawn last (a
// poll every SLEEP_POLL_MS while Growth is open). The owner's commands go to POST /api/sleep/{now, wake, pause,
// resume, cancel, config}; a refusal comes back as a fixed word, said here in plain words with the word after it.
// console.js passes its helpers in (ctx), so the card requests, reports and confirms the way every other view does.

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
// The words `nsf sleep` says for the record's fixed words (states, why, close reasons, report lines, skips, agenda
// statuses) come in the record itself (its "words": sleep/cli.py's own tables), so the card and the terminal never
// drift apart. The tables below are the card's own: words the terminal does not say (it prints these as the words).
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
const TRIGGER_WORDS = { schedule: 'started by the schedule', manual: 'started by you (Sleep now)' };
const REQUEST_WORDS = { pause: 'pause', resume: 'resume', wake: 'wake', cancel: 'cancel' };
// what each request leaves the cycle in when it applies (cycle.py _apply_request)
const REQUEST_STATE = { pause: 'paused', resume: 'running', wake: 'closing', cancel: 'cancelled' };
const KIND_WORDS = { question: 'question', recheck: 're-check', hypothesis: 'hypothesis' };   // refs.AGENDA_KINDS
const VERDICT_WORDS = { supported: 'supported', unsupported: 'not supported', harmful: 'harmful',   // refs.VERDICTS
  inconclusive: 'inconclusive', void: 'void: the run did not count', not_run: 'not run' };
const POLICY_NAMES = { recheck_order: 'The order of re-checks', breadth_floor: 'The least breadth of research',
  stop_rule: 'When to stop researching', agenda_continuity: 'Carrying the agenda from one cycle to the next' };
const CATEGORY_WORDS = { strategy: 'strategy', parameter: 'setting', procedure: 'procedure', workflow: 'workflow',
  model_weights: 'model weights', prompt_configuration: 'prompt', retrieval_policy: 'retrieval' };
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
const ZONE_WORDS = {
  zone_not_set: 'Your machine names no time zone, so the window is read in UTC (23:00 means 23:00 UTC). Name one: `nsf sleep config --zone Europe/Berlin`',
  no_zone_database: 'Your machine has no time-zone database, so the window is read in UTC (23:00 means 23:00 UTC).',
  zone_unknown: 'The time zone you named is not known on your machine, so the window is read in UTC (23:00 means 23:00 UTC). Name another: `nsf sleep config --zone Europe/Berlin`',
};
const NO_SCHEDULER = 'Nothing on your machine starts sleep on its own: the tick timer is not enabled and nsf start is not running. Run `nsf start`, or enable the timer: `systemctl enable --now neuroscifi-webcortex-tick.timer`';
const SCHEDULER_UNKNOWN = 'Your machine does not let sleep see whether something starts it on its own. Check that `nsf start` is running, or that a timer runs `nsf sleep tick` every 15 minutes.';
// A closing cycle ends at the next pass (the scheduler's: the console never runs one); said when nothing runs it.
const NO_PASS = 'Nothing on your machine runs that pass now, so it stays closing until nsf start runs or the tick timer is enabled.';
const ALLOWANCE = 'Research during sleep is charged to the daily allowance for autonomous research, so it runs only while autonomous research is on. Nothing is applied without you: what research finds stays provisional, and no setting changes.';
const s = { ctx: null, rec: null, sig: '', dirty: false, timer: null, main: null, fold: null };
const $ = (id) => document.getElementById(id);
const status = () => $('sleepStatus');
const cap = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const money = (x) => (Number(x) > 0 ? `at most $${Number(x).toFixed(2)}` : 'no money');
const words = () => s.rec.words;
const why = (word) => words().why[word] ?? SETTING_WORDS[word] ?? 'it was refused';
// a fixed word no table says, as words: its underscores as spaces ("fact_verification" is "fact verification")
const plain = (word) => String(word).replaceAll('_', ' ');
const minutesOf = (seconds) => (seconds < 60 ? 'under a minute' : `${(seconds / 60).toFixed(1)} minutes`);

// The zone the windows are read in: UTC when it fell back (window.WARNINGS), the saved zone, or this browser's own
// (the console is served on your machine only, so the browser's zone is the machine's) for "system".
function zoneOf(rec) {
  if (rec.settings.zone_warning) return 'UTC';
  return rec.settings.timezone === 'system' ? undefined : rec.settings.timezone;
}

// An instant as `nsf sleep status` writes it ("Fri 15 Jan 23:00"), in the zone of the windows.
function when(rec, t) {
  if (t === null || t === undefined) return '—';
  const options = { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' };
  let parts;
  try {
    parts = new Intl.DateTimeFormat('en-GB', { ...options, timeZone: zoneOf(rec) }).formatToParts(new Date(t * 1000));
  } catch {
    parts = new Intl.DateTimeFormat('en-GB', options).formatToParts(new Date(t * 1000));
  }
  const p = Object.fromEntries(parts.map((x) => [x.type, x.value]));
  return `${p.weekday} ${p.day} ${p.month} ${p.hour}:${p.minute}`;
}

function bound(field, tag, attrs = {}, ...kids) { return s.ctx.h(tag, { ...attrs, 'data-field': field }, ...kids); }

function attention(field, text) {
  const { h, badge, rich } = s.ctx;
  return h('p', { class: 'sub', 'data-field': field }, badge('Attention', 'warn'), ' ', ...rich(text));
}

// ---- the main part: state, next window, the switch, the commands, the places, history --------------------------

function stateLine(rec) {
  const { badge } = s.ctx;
  const [word, sentence] = STATE_WORDS[rec.state] ?? [rec.state, rec.state];
  const c = rec.cycle;
  let said = sentence;
  if (rec.state === 'yielding') said = c.why ? `${sentence}, because ${why(c.why)}.` : `${sentence}.`;
  else if (rec.state === 'paused' && c.why) said = `${sentence} Resuming waits, because ${why(c.why)}.`;
  else if (rec.state === 'closing') said = `${sentence} The next pass ends it.${rec.scheduler === false ? ' ' + NO_PASS : ''}`;
  const field = rec.state === 'closing' ? 'scheduler' : 'state';   // the closing sentence also says the scheduler
  return bound('state', 'p', { class: 'sleepstate' }, badge(word, rec.cycle ? 'info' : 'neutral'), ' ',
    field === 'state' ? said : bound(field, 'span', { text: said }));
}

function cycleFacts(rec) {
  const { h, kv, technical } = s.ctx;
  const c = rec.cycle;
  const request = c.request === null ? null
    : `Your request to ${REQUEST_WORDS[c.request] ?? c.request} is waiting for the pass that works on the cycle.`;
  return bound('cycle', 'div', {},
    kv([['Phase now', bound('cycle.phase', 'span', { text: c.phase === null ? 'Between steps' : PHASE_WORDS[c.phase] ?? c.phase })],
        ['Started', bound('cycle.opened_at', 'span', { text: `${when(rec, c.opened_at)}, ${TRIGGER_WORDS[c.trigger] ?? c.trigger}` })],
        ['Ends by', bound('cycle.ends_at', 'span', { text: when(rec, c.ends_at) })],
        request ? ['Your request', bound('cycle.request', 'span', { text: request })] : null]),
    technical(kv([['Cycle', h('code', { 'data-field': 'cycle.id', text: c.id })],
      ['Step now', bound('cycle.step', 'span', { text: c.step ? `${c.step.phase}.${c.step.step} (${c.step.state})` : 'none yet' })]])));
}

function windowFacts(rec) {
  const { kv } = s.ctx;
  const w = rec.window;
  return bound('window', 'div', {}, kv([
    rec.enabled && w.open ? ['Window open now', bound('window.open', 'span', { text: `until ${when(rec, w.open.end)}` })] : null,
    ['Next window', bound('window.next', 'span', { text: spanText(rec, w.next, 'none: no day has a window') })]]));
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
  if (st.problem) out.push(attention('settings.problem', `The sleep settings could not be read (${st.problem}), so sleep is off. Turn it on again to save them.`));
  if (st.zone_warning) out.push(attention('settings.zone_warning', ZONE_WORDS[st.zone_warning] ?? st.zone_warning));
  if (rec.enabled || rec.cycle) {
    if (rec.scheduler === false) out.push(attention('scheduler', NO_SCHEDULER));
    if (rec.scheduler === null) out.push(attention('scheduler', SCHEDULER_UNKNOWN));
  }
  if (rec.enabled && !rec.autonomy_on) out.push(attention('autonomy_on', 'Autonomous research is off, so sleep researches nothing: a cycle only works through the records. Turn autonomous research on under Autonomy.'));
  return out;
}

function switchControl(rec) {
  const { h } = s.ctx;
  return bound('enabled', 'div', {},
    h('label', { class: 'check switch', for: 'sleepSwitch' },
      h('input', { type: 'checkbox', role: 'switch', id: 'sleepSwitch', 'aria-label': 'Sleep', checked: rec.enabled, 'aria-describedby': 'sleepSwitchHelp', onchange: onSwitch }),
      h('span', { class: 'switchtrack', 'aria-hidden': 'true' }, h('span', { class: 'knob' })), h('span', { text: 'Sleep' }),
      h('span', { class: 'switchword', 'aria-hidden': 'true', text: rec.enabled ? 'On' : 'Off' })),
    h('p', { id: 'sleepSwitchHelp', class: 'sub', text: 'Turning sleep on asks you to confirm. Turning it off cancels an open cycle at once.' }));
}

const COMMANDS = [['wake', 'Wake', ['running', 'paused', 'yielding']], ['pause', 'Pause', ['running', 'yielding']],
                  ['resume', 'Resume', ['paused']], ['cancel', 'Cancel the cycle', ['running', 'paused', 'yielding', 'closing']]];

function commands(rec) {
  const { h } = s.ctx;
  const c = rec.cycle;
  if (!c) {
    const refused = rec.refusal;
    return bound('refusal', 'div', {},
      h('div', { class: 'buttons', role: 'group', 'aria-label': 'Sleep commands' },
        h('button', { type: 'button', class: 'primary', id: 'sleepNow', disabled: refused !== null, 'aria-describedby': refused ? 'sleepNowWhy' : null, onclick: sleepNow }, 'Sleep now')),
      refused ? h('p', { class: 'sub why', id: 'sleepNowWhy', text: `Not now: ${why(refused)}.` }) : null);
  }
  const pending = c.request === 'cancel';
  return bound('cycle.state', 'div', { class: 'buttons', role: 'group', 'aria-label': 'Sleep commands' },
    COMMANDS.filter(([, , states]) => states.includes(c.state)).map(([word, label]) =>
      h('button', { type: 'button', id: `sleep${cap(word)}`, disabled: pending, onclick: (ev) => command(ev, word) }, label)));
}

// ---- the last report, the agenda and the candidate policies (record fields "report", "agenda", "policies") ------
// Shown once sleep is on or a cycle has run (while sleep is off and nothing ever ran, the card says only what turning
// it on will do): each says what is true, also when there is nothing yet. Fixed here, after the commands, in order.

// One report line (report.LINE) in words: its name (the terminal's word), its count, and its word: why a step did
// nothing, what was not measured, or the line's status (an agenda status, a value word); the references and counts
// behind it come in its "Details".
function lineText(e) {
  const W = words(), name = cap(W.lines[e.line] ?? plain(e.line)), w = e.word;
  const said = (x) => W.skips[x] ?? W.agenda[x] ?? VERDICT_WORDS[x] ?? plain(x);
  if (e.line === 'no_candidate_supported') return `${name}.`;               // the neutral outcome, a normal line
  if (w && W.skipped.includes(w)) return `${name}: not done, because ${said(w)}.`;
  if (w && W.unmeasured.includes(w)) return `${name}: ${said(w)}.`;
  if (e.line === 'gate' || e.line === 'snapshot') return `${name}: ${w ? said(w) : e.n}.`;   // a state, not a count
  if (e.line === 'policies') return `${name}: ${e.n}.`;                    // its word is the evidence (said below)
  return `${name}: ${e.n}${w ? ` (${said(w)})` : ''}.`;
}

function lineItem(e, n) {
  const { h } = s.ctx;
  const counts = Object.entries(e.counts ?? {});
  const more = counts.length || e.refs.length;
  return bound(`report.wake.lines.${n}`, 'li', {}, lineText(e),
    more ? h('details', { class: 'sleepdetails' },
      h('summary', { 'aria-label': `Details: ${lineText(e)}`, text: 'Details' }),
      counts.length ? h('p', { class: 'sub', text: counts.map(([k, v]) => `${plain(k)} ${v}`).join(', ') }) : null,
      e.refs.length ? h('ul', { class: 'sleeprefs' }, e.refs.map((r) => h('li', {}, h('code', { text: r })))) : null) : null);
}

function tally(t) {
  const parts = [[t.done, 'done'], [t.skipped, 'did nothing (said below)'], [t.failed, 'failed'], [t.waiting, 'waiting']]
    .filter(([n]) => n > 0).map(([n, word]) => `${n} ${word}`);
  return parts.length ? `Steps: ${parts.join(', ')}.` : 'No step ran.';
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
    return bound(t ? `report.wake.phases.${phase}` : 'report.wake.lines', 'div', { class: 'sleepphase' },
      h('h4', { text: PHASE_WORDS[phase] ?? cap(plain(phase)) }),
      t ? h('p', { class: 'sub', text: tally(t) }) : null,
      mine.length ? h('ul', { class: 'sleeplines' }, mine.map(([e, n]) => lineItem(e, n))) : null);
  });
}

function stepsTable(r) {
  const { table, technical, kv, h } = s.ctx;
  const rows = r.steps.map((x) => [`${x.phase}.${x.step}`, x.state, x.skipped ?? x.reason ?? '—', String(x.tries)]);
  return technical(kv([['Cycle', h('code', { 'data-field': 'report.cycle', text: r.cycle })]]),
    bound('report.steps', 'div', {}, table('Steps of the last cycle', ['Step', 'State', 'Why', 'Tries'], rows)));
}

function reportPlace(rec) {
  const { h, empty } = s.ctx;
  const r = rec.report;
  if (r === null) return [h('h3', { text: 'Last report' }), empty('No cycle has closed yet, so there is no report.')];
  const W = words();
  const ended = `${cap(W.states[r.state] ?? plain(r.state))}: ${W.close[r.close_reason] ?? plain(r.close_reason)}.`;
  const spent = r.spent && 'seconds' in r.spent
    ? `Work: ${minutesOf(r.spent.seconds)}, ${r.spent.tasks} research tasks, ${r.spent.requests} requests.` : null;
  return [h('h3', { text: 'Last report' }),
    h('p', { 'data-field': 'report.closed_at' },
      `The cycle of ${spanText(rec, { start: r.opened_at, end: r.closed_at }, '—')}, ${TRIGGER_WORDS[r.trigger] ?? plain(r.trigger)}. `,
      bound('report.close_reason', 'span', { text: ended })),
    spent ? h('p', { class: 'sub', 'data-field': 'report.spent', text: spent }) : null,
    r.wake === null
      ? h('p', { class: 'empty', 'data-field': 'report.wake', text: r.state === 'cancelled'
        ? 'This cycle was cancelled, so it wrote no report: a cancelled cycle runs no closing steps.'
        : 'This cycle wrote no report.' })
      : bound('report.wake', 'div', {}, phaseGroups(r.wake)),
    stepsTable(r)];
}

function agendaPlace(rec) {
  const { h, empty, table } = s.ctx;
  const a = rec.agenda;
  if (a === null) return [h('h3', { text: 'Agenda' }), empty('The agenda is empty: no research has been planned yet.')];
  const W = words(), statuses = Object.entries(a.counts).filter(([, n]) => n > 0);
  const total = statuses.reduce((sum, [, n]) => sum + n, 0);
  const code = (text) => (text ? h('code', { text }) : '—');
  const rows = a.items.map((x) => [code(x.id), KIND_WORDS[x.kind] ?? plain(x.kind), W.agenda[x.status] ?? plain(x.status),
    String(x.attempts), code(x.ref), code(x.task), code(x.parent)]);
  return [h('h3', { text: 'Agenda' }),
    h('p', { 'data-field': 'agenda.counts', text: statuses.map(([k, n]) => `${cap(W.agenda[k] ?? plain(k))}: ${n}`).join(', ') + '.' }),
    bound('agenda.items', 'div', {},
      table('Agenda items, newest first', ['Item', 'Kind', 'Status', 'Tried', 'About', 'Research task', 'Follows'], rows),
      total > a.items.length ? h('p', { class: 'sub', text: `The newest ${a.items.length} of ${total} items are shown.` }) : null)];
}

function policiesPlace(rec) {
  const { h, table } = s.ctx;
  const p = rec.policies;
  const head = h('h3', { text: 'Candidate policies' });
  if (p.evidence === 'unreadable') {
    return [head, h('p', { class: 'empty', 'data-field': 'policies.evidence', text: 'The list of candidate policies could not be read, so none is shown.' })];
  }
  const names = p.supported.map((x) => POLICY_NAMES[x] ?? cap(plain(x)));
  const rows = p.policies.map((x) => [POLICY_NAMES[x.policy] ?? cap(plain(x.policy)), CATEGORY_WORDS[x.category] ?? plain(x.category),
    VERDICT_WORDS[x.verdict] ?? plain(x.verdict)]);
  return [head,
    h('p', { 'data-field': 'policies.supported', text: names.length ? `Supported so far: ${names.join(', ')}.` : 'No candidate policy has a supported result yet.' }),
    h('p', { class: 'sub', 'data-field': 'policies.evidence', text: p.evidence === 'none'
      ? 'None has been tested yet: each shows “not run” until test runs have recorded evidence for it. Nothing is applied without you.'
      : `Evidence: ${plain(p.evidence)}. Nothing is applied without you.` }),
    p.policies.length ? bound('policies.policies', 'div', {}, table('Candidate policies and their results', ['Policy', 'Kind', 'Result'], rows)) : null,
    h('p', { class: 'sub', 'data-field': 'policies.model_weights', text: p.model_weights.length ? `Model weights: ${p.model_weights.length}.` : 'None of them changes the model’s weights.' })];
}

function places(rec) {
  const shown = rec.enabled || rec.history.length > 0 || rec.report !== null || rec.agenda !== null;
  return [['report', reportPlace], ['agenda', agendaPlace], ['policies', policiesPlace]].map(([key, make]) =>
    s.ctx.h('section', { class: 'sleepplace', 'data-place': key, 'data-field': key, hidden: !shown }, shown ? make(rec) : null));
}

function history(rec) {
  const { h, table, empty } = s.ctx;
  if (!rec.history.length) return bound('history', 'div', {}, h('h3', { text: 'History' }), empty('No cycle has run yet.'));
  const W = words();
  const rows = rec.history.map((x) => [
    `${when(rec, x.window_start)} to ${when(rec, x.window_end)}`,
    x.state === 'missed' ? 'not started' : TRIGGER_WORDS[x.trigger] ?? x.trigger,
    cap(W.states[x.state] ?? plain(x.state)) + (x.close_reason && x.state !== 'missed' ? ': ' + (W.close[x.close_reason] ?? plain(x.close_reason)) : ''),
    x.spent && 'seconds' in x.spent ? `${minutesOf(x.spent.seconds)} of work, ${x.spent.tasks} research tasks` : '—']);
  const t = table('Sleep cycles, newest first', ['Window', 'Started', 'How it ended', 'Work'], rows);
  return bound('history', 'div', {}, h('h3', { text: 'History' }), t);
}

function mainBlock(rec) {
  return [stateLine(rec), rec.cycle ? cycleFacts(rec) : windowFacts(rec), !rec.enabled && !rec.cycle ? offWords(rec) : null,
          ...attentionLines(rec), switchControl(rec), commands(rec), ...places(rec), history(rec)];
}

// ---- behind the disclosure: schedule and intensity, and the budgets ----------------------------------------------

function dayRow(rec, day, name) {
  const { h } = s.ctx;
  const span = rec.settings.schedule[day];
  return bound(`settings.schedule.${day}`, 'div', { class: 'sleepday' },
    h('label', { class: 'check', for: `sleepOn-${day}` },
      h('input', { type: 'checkbox', id: `sleepOn-${day}`, 'data-day': day, 'aria-label': `Sleep on ${name}`, checked: span !== null }), name),
    h('input', { type: 'time', id: `sleepFrom-${day}`, value: span ? span[0] : '23:00', disabled: span === null, 'aria-label': `${name}: from` }),
    h('span', { 'aria-hidden': 'true', text: 'to' }),
    h('input', { type: 'time', id: `sleepTo-${day}`, value: span ? span[1] : '06:00', disabled: span === null, 'aria-label': `${name}: until` }));
}

function settingsForm(rec) {
  const { h } = s.ctx;
  const st = rec.settings;
  return h('form', { id: 'sleepSettings', class: 'sleepform', novalidate: true, onsubmit: save,
                     oninput: () => { s.dirty = true; }, onchange: toggleDay },
    bound('settings.schedule', 'fieldset', {}, h('legend', { text: 'Windows' }), DAYS.map(([day, name]) => dayRow(rec, day, name)),
      bound('settings.timezone', 'p', { class: 'sub', text: st.timezone === 'system' ? 'Times are in your machine’s time zone.' : `Times are in the time zone ${st.timezone}.` })),
    bound('settings.intensity', 'div', {},
      h('label', { for: 'sleepIntensity', text: 'Intensity' }),
      h('select', { id: 'sleepIntensity', 'aria-label': 'Intensity' }, INTENSITIES.map((name) => {
        const b = rec.budgets[name];
        return h('option', { value: name, selected: name === st.intensity, 'data-field': `budgets.${name}` },
          `${cap(name)}: ${b.minutes} minutes of work, ${b.tasks} research tasks`);
      }))),
    bound('settings.duration_minutes', 'div', {},
      h('label', { for: 'sleepDuration', text: 'Longest cycle (minutes)' }),
      h('input', { type: 'number', id: 'sleepDuration', min: 1, max: 1440, step: 1, inputmode: 'numeric', 'aria-label': 'Longest cycle (minutes)',
                   value: st.duration_minutes ?? '', 'aria-describedby': 'sleepDurationHelp' }),
      h('p', { class: 'sub', id: 'sleepDurationHelp', 'data-field': 'settings.cap_minutes', text: `Empty: as long as the intensity’s minutes of work. Now: ${st.cap_minutes} minutes.` })),
    bound('settings', 'div', { class: 'buttons' },
      h('button', { type: 'submit', class: 'primary', id: 'sleepSave' }, 'Save'),
      h('button', { type: 'button', id: 'sleepUndo', onclick: undo }, 'Undo changes')));
}

function budgetBlock(rec) {
  const { h, kv, meter } = s.ctx;
  const c = rec.cycle;
  if (!c) {
    const b = rec.budget;
    return bound('budget', 'div', {}, h('h3', { text: 'Budget of a cycle' }), kv([
      ['Longest cycle', `${b.duration_minutes} minutes`], ['Minutes of work', String(b.minutes)], ['Research tasks', String(b.tasks)],
      ['Requests', String(b.requests)], ['Downloads', `${b.bytes / MB} MB`], ['Model calls', 'none'], ['Money', cap(money(b.money))]]));
  }
  const b = c.budget, sp = rec.spent;
  const rows = [['seconds', 'Minutes of work', 'min', sp.seconds, b.minutes * 60], ['tasks', 'Research tasks', 'count', sp.tasks, b.tasks],
                ['requests', 'Requests', 'count', sp.requests, b.requests], ['bytes', 'Downloads (MB)', 'count', sp.bytes / MB, b.bytes / MB]];
  return bound('spent', 'div', {}, h('h3', { text: 'Budget used by this cycle' }),
    h('ul', { class: 'meters', 'aria-label': 'Budget used by this cycle' }, rows.map(([key, name, unit, used, limit]) => {
      const left = Math.max(0, limit - used);
      const rest = unit === 'min' ? (left / 60).toFixed(1) + ' minutes' : String(Math.round(left));
      return meter('sleep', key, name, unit, { used, limit, left, foot: `${rest} left in this cycle` });
    })),
    h('p', { class: 'sub', 'data-field': 'cycle.budget', text: `No model calls and ${money(b.money)}.` }));
}

function foldBlock(rec) {
  const { h } = s.ctx;
  return bound('settings', 'details', { class: 'sleepfold' }, h('summary', { text: 'Schedule, intensity and budget' }),
    settingsForm(rec), budgetBlock(rec),
    h('p', { class: 'sub', 'data-field': 'budget', text: 'Research is charged to the daily allowance for autonomous research, set under Autonomy.' }));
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

function draw(rec) {
  const slot = $('sleepCard');
  mount(slot);
  slot.removeAttribute('aria-busy');
  s.rec = rec;
  const sig = JSON.stringify(rec);
  if (sig === s.sig) return;
  s.sig = sig;
  s.ctx.redraw(s.main, mainBlock(rec));
  if (!s.dirty) s.ctx.redraw(s.fold, foldBlock(rec));
}

function schedulePoll() {
  clearTimeout(s.timer);
  s.timer = setTimeout(async () => {
    s.timer = null;
    if (s.ctx.view() !== 'growth') return;
    if (!document.hidden && !s.ctx.offline()) {
      try { draw(await s.ctx.api('GET', '/api/sleep')); } catch { /* read again at the next poll */ }
    }
    schedulePoll();
  }, SLEEP_POLL_MS);
}

export async function show(ctx) {
  s.ctx = ctx;
  const rec = await ctx.load('sleep', [$('sleepCard')], () => ctx.api('GET', '/api/sleep'));
  if (rec) draw(rec);
  schedulePoll();
}

// ---- the owner's commands -----------------------------------------------------------------------------------------

// A POST whose refusal (409, or 400 for a setting) is said in plain words, with the fixed word after them.
async function post(path, body, said) {
  try {
    return await s.ctx.api('POST', path, body);
  } catch (error) {
    if (error instanceof s.ctx.ApiError && (error.status === 409 || error.status === 400)) {
      s.ctx.api('GET', '/api/sleep').then(draw).catch(() => {});
      throw new s.ctx.ApiError(0, `${said}: ${why(error.message)} (${error.message}).`);
    }
    throw error;
  }
}

function budgetWords(rec) {
  const b = rec.budget;
  return `at most ${b.minutes} minutes of work, ${b.tasks} research tasks, ${b.requests} requests and ${b.bytes / MB} MB, no model calls and ${money(b.money)}`;
}

async function sleepNow(ev) {
  const button = ev.currentTarget, rec = s.rec;
  const text = `A cycle started now lasts at most ${rec.budget.duration_minutes} minutes, with ${budgetWords(rec)}.` +
    ' Research during sleep is charged to the daily allowance for autonomous research. Nothing is applied without you, and Wake ends the cycle at any time.' +
    (rec.scheduler === false ? ' Nothing on your machine runs sleep on its own now, so the cycle waits until nsf start runs or the tick timer is enabled.' : '');
  if (!await s.ctx.confirmAction('Start a sleep cycle now?', text, 'Sleep now')) return;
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
  if (r.applied) return `Your request to ${word} did not apply: the cycle is ${W.states[r.state] ?? plain(r.state)} now.`;
  if (r.reason === 'slice_running') return `Your request to ${word} is recorded: ${why('slice_running')}.`;
  if (word === 'pause') return 'Your request to pause is recorded: it applies when the cycle runs again.';
  if (word === 'resume' && r.reason) return `Your request to resume is recorded: resuming waits, because ${why(r.reason)}.`;
  return `Your request to ${word} is recorded: it applies at the next pass.`;
}

function onText(rec) {
  const w = rec.window.next;
  return s.ctx.agentText('Inside each window, {agent} works through the records already held. ') +
    `Next window: ${spanText(rec, w, 'none is set')}. Each cycle has ${budgetWords(rec)}. ${ALLOWANCE} Your decision is recorded with the time.`;
}

async function onSwitch(ev) {
  const box = ev.currentTarget, on = box.checked;
  if (on) {
    box.checked = false;   // stays off until the owner confirms
    const ok = await s.ctx.confirmAction('Turn sleep on?', onText(s.rec), 'Turn on');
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
    return out.result.cancel ? 'Sleep is off, and the open cycle was cancelled.' : 'Sleep is off.';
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
