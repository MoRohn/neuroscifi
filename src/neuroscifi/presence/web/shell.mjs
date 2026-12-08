// The shared shell of the console and Pocket (docs/ui/PRESENCE_ARCHITECTURE.md §2, §3.1, §6; ADR-095, ADR-096,
// ADR-101): the router over the destination table, the menu that is also the palette, the attention chip and the
// device-class mirror. Small pure units first (checked under node by tests/js/shell_check.mjs), then one thin DOM
// layer, `mountShell`, that the apps call once. Strict CSP: elements are built with createElement and textContent,
// classes from shell.css only, no inline style, no markup strings. Nothing here imports the entity: the stage is
// handed in by the app. Nothing here decides what a page may show from the screen or the browser's name.
import { DEFAULT_ID, GROUPS, byId, forApp, groupsFor, isAllowed, isItemId, rank, resolve } from './destinations.mjs';
import { agentText } from './agent.mjs';

export { rank } from './destinations.mjs';

// The device classes (RESPONSIVE_SPEC §1.1), in the cascade order of shell.css: phone values first with no query,
// then each block below overrides when it matches; the last match wins. shell.css uses the same strings.
export const DEVICE_QUERIES = Object.freeze([
  Object.freeze({ device: 'tablet', query: '(min-width: 600px)' }),
  Object.freeze({ device: 'desktop', query: '(min-width: 1200px)' }),
  Object.freeze({ device: 'tablet', query: '(min-width: 1200px) and (max-width: 1366px) and (pointer: coarse) and (hover: none)' }),
  Object.freeze({ device: 'phone', query: '(orientation: landscape) and (max-height: 499.98px) and (max-width: 999.98px)' }),
]);
export const PORTRAIT_QUERY = '(orientation: portrait)';
// Which host each mode uses (§2.1, §4.4); the stage (package 4A) moves the entity there.
export const MODE_HOST = Object.freeze({ presence: 'hero', workspace: 'adjacent', control: 'compact', locked: 'compact' });
export const RECENT_MAX = 5;            // §10: the last five destinations and items opened in this tab
export const ANNOUNCE_GAP_MS = 1500;    // RESPONSIVE_SPEC §7.5: at most one live announcement per 1.5 s
export const PREFIX_MS = 1000;          // §6.2: "g then p" only when the p follows the g within one second
// §6.2 (WCAG 2.1.4): the single-key shortcuts (/, ?, g p) are on unless the person turns them off (Appearance,
// "Single-key shortcuts"). The one stored value, named like theme.mjs's 'nsf.theme': 'off' or 'on'.
export const SINGLE_KEYS_KEY = 'nsf.single-keys';
export const ROUTE_HOPS_MAX = 8;        // redirects written by onRoute that the router follows in a row
export const SHELL_ROOT = 'shell-root';  // the class on <html> that switches shell.css on (tokens and layouts)
export const CAPTURE_SOURCES = Object.freeze(['voice', 'dictation', 'mark-voice', 'voice-check', 'sensing']);
export const CAPTURE_KINDS = Object.freeze(['microphone', 'camera', 'sensors']);
// Text entry, as presence.mjs reads typing, plus selects and content-editable elements (§6.2: single-key shortcuts
// never act there).
export const TEXT_ENTRY = 'textarea, select, [contenteditable=""], [contenteditable="true"], input:not([type]), '
  + 'input[type=text], input[type=search], input[type=email], input[type=url], input[type=tel], input[type=password], '
  + 'input[type=number]';

/** The device class from a `matches(query)` function: phone, unless a later block of the cascade matches. */
export function deviceClass(matches) {
  let device = 'phone';
  for (const { device: d, query } of DEVICE_QUERIES) if (matches(query)) device = d;
  return device;
}
export function orientation(matches) { return matches(PORTRAIT_QUERY) ? 'portrait' : 'landscape'; }

/** How the menu appears per class (§6.2): an anchored panel, a side sheet or a bottom sheet. */
export function sheetKind(device) { return device === 'desktop' ? 'panel' : device === 'tablet' ? 'side' : 'bottom'; }

/** The <html> attributes of a resolved address (§2.3), or of the locked page when `result` is null. */
export function routeState(result) {
  if (!result?.dest) return { 'data-mode': 'locked', 'data-group': null, 'data-view': null, 'data-item': null };
  return { 'data-mode': result.mode, 'data-group': result.group.toLowerCase(), 'data-view': result.dest.id,
    'data-item': result.item ?? null };
}

/** What opened the menu: the keyboard (activation without a pointer), else the pointer type of the pointerdown. */
export function openSource({ pointerType = null, keyboard = false } = {}) {
  if (keyboard || !pointerType) return 'keyboard';
  return pointerType === 'touch' || pointerType === 'pen' ? pointerType : 'mouse';
}

/** Where the focus goes when the menu opens (§6.2): touch and pen its heading (no keyboard rises), else the search. */
export function focusTarget(source) { return source === 'touch' || source === 'pen' ? 'menuTitle' : 'menuSearch'; }

/**
 * The keyboard map's shortcuts (§6.2; plan §6.2). `event` is key-event-like; `inText` says the focus is in a text
 * field, a select or a content-editable element; `prefix` is 'g' while a lone g waits (the caller ends the wait after
 * PREFIX_MS); `single` is the person's single-key preference. Returns 'menu' (Ctrl/Cmd+K: opens or closes), 'open'
 * (`/`: only opens), 'presence', 'help', 'prefix' (a g that waits for its second key) or null. Ctrl/Cmd+K acts
 * everywhere and always; single keys never in text and never while turned off.
 */
export function shortcut(event, { inText = false, prefix = null, single = true } = {}) {
  if (!event || event.isComposing || event.repeat) return null;
  const key = String(event.key ?? '');
  if ((event.ctrlKey || event.metaKey) && !event.altKey && key.toLowerCase() === 'k') return 'menu';
  if (!single || inText || event.ctrlKey || event.metaKey || event.altKey) return null;
  if (key === '/') return 'open';
  if (key === '?') return 'help';
  if (prefix === 'g' && key === 'p') return 'presence';
  if (key === 'g') return 'prefix';
  return null;
}

/**
 * The order of closing a sheet and navigating (RESPONSIVE_SPEC §5.3), as a pure step: (state, event) ->
 * { state, effects }. Events: { type: 'open', kind }, { type: 'choose', hash }, { type: 'dismiss' },
 * { type: 'popstate' }, { type: 'reopen' }. Effects, run in order: push (one history entry, same address), close,
 * back (history.back()), navigate (set the address). A sheet that pushed an entry navigates only after the popstate
 * of its own back; the anchored panel pushes none, so it closes and navigates at once. 'reopen' is an activation
 * while the close effect still runs (before its back or navigate): the close reverses, its entry is kept, and the
 * pending address is dropped. The browser's back while any kind is open closes it.
 */
export const SHEET_IDLE = Object.freeze({ open: false, pushed: false, awaitingPop: false, pending: null });
export function sheetStep(state, event) {
  const s = { ...SHEET_IDLE, ...state };
  switch (event?.type) {
    case 'open':
      if (s.open) return { state: s, effects: [] };
      return { state: { ...s, open: true, pushed: event.kind !== 'panel' },
        effects: event.kind !== 'panel' ? [{ do: 'push' }] : [] };
    case 'choose':
      if (!s.open) return { state: s, effects: [{ do: 'navigate', hash: event.hash }] };
      if (s.pushed) {
        return { state: { open: false, pushed: false, awaitingPop: true, pending: event.hash },
          effects: [{ do: 'close' }, { do: 'back' }] };
      }
      return { state: { ...SHEET_IDLE }, effects: [{ do: 'close' }, { do: 'navigate', hash: event.hash }] };
    case 'dismiss':
      if (!s.open) return { state: s, effects: [] };
      if (s.pushed) return { state: { ...SHEET_IDLE, awaitingPop: true }, effects: [{ do: 'close' }, { do: 'back' }] };
      return { state: { ...SHEET_IDLE }, effects: [{ do: 'close' }] };
    case 'popstate':
      if (s.awaitingPop) {
        return { state: { ...SHEET_IDLE }, effects: s.pending ? [{ do: 'navigate', hash: s.pending }] : [] };
      }
      // the browser's back while a sheet or the panel is open: a sheet's entry is already gone, so only close
      if (s.open) return { state: { ...SHEET_IDLE }, effects: [{ do: 'close' }] };
      return { state: s, effects: [] };
    case 'reopen':
      if (s.open) return { state: s, effects: [] };
      return { state: { open: true, pushed: s.awaitingPop, awaitingPop: false, pending: null }, effects: [] };
    default:
      return { state: s, effects: [] };
  }
}

/**
 * Recent destinations and items of this tab, newest first, in memory only (§10; ADR-102). An item is listed by the
 * name the app gives it (`label`, or later `name()`), never by its raw id: "An item in Knowledge" until it is named.
 */
export class Recents {
  constructor(max = RECENT_MAX) { this.max = max; this.list = []; }
  static #entry(dest, item, name) {
    return Object.freeze({ id: dest.id, item, name, hash: item ? `${dest.hash}/${encodeURIComponent(item)}` : dest.hash,
      label: item ? (name ? `${dest.label}: ${name}` : `An item in ${dest.label}`) : dest.label });
  }
  #same(id, item) { return (r) => r.id === id && r.item === item; }
  visit(dest, item = null, label = null) {
    if (!dest) return;
    const name = item ? (label ?? this.list.find(this.#same(dest.id, item))?.name ?? null) : null;
    const same = this.#same(dest.id, item);
    this.list = [Recents.#entry(dest, item, name), ...this.list.filter((r) => !same(r))].slice(0, this.max);
  }
  /** Give an item its plain name once the app knows it (a report's title, a claim's words). */
  name(dest, item, label) {
    if (!dest || !item || typeof label !== 'string' || !label.trim()) return;
    const same = this.#same(dest.id, item);
    this.list = this.list.map((r) => (same(r) ? Recents.#entry(dest, item, label.trim()) : r));
  }
  entries() { return this.list.map(({ id, item, hash, label }) => ({ id, item, hash, label })); }
}

// ---- the attention chip (§6.3) ------------------------------------------------------------------------------------
// Rows by urgency: 1 server stopped (console), 2 a microphone or camera capturing (both), 3 sensing (Pocket),
// 4 questions or approvals waiting (console), 5 writes paused (console), 6 the link to the Spark (Pocket),
// 7 an observation to review (Pocket), 8 a research node's enrolment waiting (console).
const CAPTURE_ON = Object.freeze({ microphone: 'Microphone on', camera: 'Camera on', sensors: 'Sensors on' });
const CAPTURE_OFF = Object.freeze({ microphone: 'Microphone off', camera: 'Camera off', sensors: 'Sensors off' });
const CAPTURE_GO = Object.freeze({ voice: ['#voice', 'voice'], dictation: ['#presence', 'presence'],
  'mark-voice': ['#mark', 'field'], 'voice-check': ['#voice', 'voice'], sensing: ['#sensor', 'field'] });
const LOOKS = Object.freeze(['waiting', 'privacy', 'offline', 'warn', 'danger']);
const plural = (n, one, many) => (n === 1 ? one : many.replace('{n}', String(n)));
const count = (n) => (Number.isInteger(n) && n > 0 ? n : 0);

const SENSING_ON = Object.freeze({ microphone: 'Sensing with the microphone', camera: 'Sensing with the camera',
  sensors: 'Sensing on' });
const SENSING_OFF = Object.freeze({ microphone: 'Microphone off', camera: 'Camera off', sensors: 'Sensing stopped' });
const keyPart = (x) => (typeof x === 'string' ? x : x === undefined || x === null ? '' : typeof x).slice(0, 40);

/**
 * The chip's model: each row is on only while its live signal says so; nothing is inferred and nothing is polled.
 * Every feeder returns what to announce for the change, { text, urgency }, or null. `capture` keeps one entry per
 * source and kind.
 */
export class Attention {
  constructor() {
    this.items = new Map();
    this.waiting = { on: false, count: 0 };
  }

  /** The general setter (§6.5 `setAttention`): item { text, urgency 1-8, look, glyph, target, dest, action } or null. */
  set(key, item) {
    const before = this.items.get(key) ?? null;
    if (!item) {
      this.items.delete(key);
      return before?.off ? Object.freeze({ text: before.off, urgency: before.urgency }) : null;
    }
    if (typeof item.text !== 'string' || !item.text.trim() || !Number.isInteger(item.urgency)
        || item.urgency < 1 || item.urgency > 8) throw new TypeError('nsf: an attention item needs text and urgency 1-8');
    const next = Object.freeze({ glyph: null, target: null, dest: null, action: null, off: null, ...item, key,
      look: LOOKS.includes(item.look) ? item.look : 'waiting', say: 'say' in item ? item.say : item.text });
    this.items.set(key, next);
    if ((before && before.text === next.text) || !next.say) return null;
    return Object.freeze({ text: next.say, urgency: next.urgency });
  }

  /**
   * `nsf:capture` detail { source, kind, on } (`state: 'start' | 'stop'` is read too). One row per source and kind, so
   * a sensing session's microphone and camera never switch each other off. A start whose source or kind is not one
   * of the known ones still lights a generic row ("Microphone or camera in use"): a live capture is never dropped.
   * Only an event that says neither start nor stop is ignored.
   */
  capture(detail) {
    const source = detail?.source;
    const kind = detail?.kind;
    const on = typeof detail?.on === 'boolean' ? detail.on
      : detail?.state === 'start' ? true : detail?.state === 'stop' ? false : null;
    if (on === null) return null;
    const key = `capture:${keyPart(source)}:${keyPart(kind)}`;
    if (!on) return this.set(key, null);
    if (!CAPTURE_SOURCES.includes(source) || !CAPTURE_KINDS.includes(kind)) {
      return this.set(key, { text: 'Microphone or camera in use', urgency: 2, look: 'privacy', glyph: 'mic',
        off: 'Microphone or camera off' });
    }
    const sensing = source === 'sensing';
    const [target, dest] = CAPTURE_GO[source];
    return this.set(key, { text: sensing ? SENSING_ON[kind] : CAPTURE_ON[kind], urgency: sensing ? 3 : 2, look: 'privacy',
      glyph: kind === 'camera' ? 'camera' : sensing && kind === 'sensors' ? 'sensor' : 'mic', target, dest, source,
      off: sensing ? SENSING_OFF[kind] : CAPTURE_OFF[kind] });
  }

  /** Row 1: the console's server stopped answering. The page's own alert says it aloud, so nothing is announced. */
  server(stopped) {
    this.set('server', stopped ? { text: 'Server stopped', urgency: 1, look: 'offline', glyph: 'link', say: null } : null);
    return null;
  }

  /** Row 4 from the Presence channel: lit exactly while `waiting` (awaiting_permission) holds. */
  questions({ waiting = false, count: n = null } = {}) {
    if (Number.isInteger(n) && n >= 0) this.waiting.count = n;
    this.waiting.on = waiting === true;
    return this.#questionRow();
  }

  /** Row 4's number from the header's own read (the newest number wins); it never lights the row by itself. */
  questionCount(n) {
    if (Number.isInteger(n) && n >= 0) this.waiting.count = n;
    return this.#questionRow();
  }

  #questionRow() {
    if (!this.waiting.on) return this.set('questions', null);
    const n = this.waiting.count;
    // the glyph is the count (§4); while no number is known it is "?", so the row, like every other, can drop its words
    // where the header is narrow or crowded and still shows something
    return this.set('questions', { text: n ? plural(n, '1 question', '{n} questions') : 'Waiting for you', urgency: 4,
      look: 'waiting', glyph: n ? String(n) : '?', target: '#questions', dest: 'questions',
      say: n ? plural(n, '1 question waits for you', '{n} questions wait for you') : 'Something waits for you' });
  }

  /** Row 5: writes are paused by regulation. */
  writes(paused) {
    return this.set('writes', paused ? { text: 'Writes paused', urgency: 5, look: 'warn', glyph: '!',
      target: '#overview', dest: 'overview' } : null);
  }

  /**
   * Row 6: Pocket's link state as { ok, text }. The app says whether the link is right (`ok: true`, or null: off);
   * `ok: false` lights the row with the link state's own words. The shell never judges the words.
   */
  link(state) {
    if (state !== null && state !== undefined && (typeof state !== 'object' || typeof state.ok !== 'boolean')) {
      throw new TypeError('nsf: link({ ok, text }) needs ok true or false');
    }
    if (!state || state.ok) return this.set('link', null);
    const words = typeof state.text === 'string' && state.text.trim() ? state.text.trim() : 'Not linked to your machine';
    return this.set('link', { text: words, urgency: 6, look: 'offline', glyph: 'link', target: '#spark', dest: 'spark' });
  }

  /** Row 7: observations waiting for review. */
  review(n) {
    const k = count(n);
    return this.set('review', k ? { text: `${k} to review`, urgency: 7, look: 'waiting', glyph: String(k),
      target: '#review', dest: 'field', say: plural(k, '1 observation to review', '{n} observations to review') } : null);
  }

  /** Row 8: research nodes waiting for the owner to let them in. */
  enrolment(n) {
    const k = count(n);
    return this.set('enrolment', k ? { text: plural(k, '1 device waits for you', '{n} devices wait for you'),
      urgency: 8, look: 'waiting', glyph: String(k), target: '#autoNodes', dest: 'autonomy' } : null);
  }

  /** Every lit row, most urgent first (ties by the order they were set). */
  rows() { return [...this.items.values()].sort((a, b) => a.urgency - b.urgency); }

  /** The chip: hidden, or the most urgent row's words with "+ n" for the others. */
  chip() {
    const rows = this.rows();
    if (!rows.length) return { hidden: true, text: '', more: 0, look: null, glyph: null, name: '' };
    const top = rows[0];
    const more = rows.length - 1;
    return { hidden: false, text: top.text, more, look: top.look, glyph: top.glyph,
      name: more ? `${top.text}, and ${more} more` : top.text };
  }
}

/**
 * The menu's model (§6.2): "Needs you" while the chip is lit, then either the ranked matches of a query or the
 * recent items and the four groups. Identical on every device class: the class is not an input.
 */
export function menuModel({ app, capabilities = {}, query = '', recents = [], attention = [], current = null } = {}) {
  const groups = groupsFor(app, capabilities);
  const listed = groups.flatMap((g) => g.entries);
  const allowed = new Set(listed.map((e) => e.id));
  const q = String(query ?? '').trim();
  const shown = new Map(listed.map((e) => [{ ...e, hint: e.hint && agentText(e.hint) }, e]));   // a hint is searched as it reads
  return {
    needsYou: [...attention],
    results: q ? rank(q, [...shown.keys()]).map((e) => shown.get(e)) : null,
    recent: q ? [] : recents.filter((r) => allowed.has(r.id) && !(r.id === current?.id && (r.item ?? null) === (current?.item ?? null))),
    groups: q ? [] : groups,
    current: current?.id ?? null,
  };
}

// ---- the DOM layer --------------------------------------------------------------------------------------------------
const SVG_NS = 'http://www.w3.org/2000/svg';
const GLYPHS = Object.freeze({
  menu: ['0 0 20 14', ['M0 1h20', 'M0 7h20', 'M0 13h20']],
  close: ['0 0 24 24', ['M6 6l12 12', 'M18 6L6 18']],
  mic: ['0 0 24 24', ['M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z', 'M5 11a7 7 0 0 0 14 0', 'M12 18v3']],
  camera: ['0 0 24 24', ['M3 7h4l2-3h6l2 3h4v13H3z', 'M12 10a3.5 3.5 0 1 0 0 7a3.5 3.5 0 1 0 0-7z']],
  sensor: ['0 0 24 24', ['M12 12h.01', 'M8.5 8.5a5 5 0 0 0 0 7', 'M15.5 8.5a5 5 0 0 1 0 7', 'M5.6 5.6a9 9 0 0 0 0 12.8',
    'M18.4 5.6a9 9 0 0 1 0 12.8']],
  link: ['0 0 24 24', ['M9 15l-2 2a3 3 0 0 1-4-4l2-2', 'M15 9l2-2a3 3 0 0 1 4 4l-2 2', 'M8 4v3', 'M4 8h3', 'M16 20v-3',
    'M20 16h-3']],
});

/**
 * Mount the header controls, the menu, the attention chip and the router. One call per page.
 *
 * The apps mount the shell before any microphone, camera or sensor can start: the shell hears `nsf:capture` only
 * from then on. A capture already live at mount is declared in `captures` (or later with `replay`).
 *
 * Options:
 * - app: 'console' | 'pocket'.
 * - stage: the Stage of package 4A, or null.
 * - intercept(hash) -> true when the app consumed the address (#token=, a later #pair=). It is called first, on every
 *   address, also while the console is locked. A #token= or #pair= address it declines is removed from the address
 *   (replaced, never a second history entry) and Presence opens.
 * - capabilities: the app's answers, e.g. { research, voice }: true, false or null while unknown. Each is the app's
 *   whole condition for that destination: Pocket's `research` is research-ui.mjs:128's (research on, or saved
 *   answers, or sharing, or questions waiting to send); Pocket's `voice` is pocket-voice.mjs's `available()`.
 *   Change them with `setCapabilities`.
 * - captures: [{ source, kind, on: true }] already live at mount.
 * - onRoute({ dest, anchor, item, from, focus, refused, allowed }); onHelp().
 * - locked: console, start locked.
 * - stops: { [capture source]: { label, run } }: the path's own stop for "Needs you".
 * - reducedMotion() -> true to open and close instantly.
 *
 * The menu holds every destination of the app from the start, in the document: one link per destination
 * (`[data-dest]`, with the table's `navId` as its id where it has one), `hidden` while not allowed. Each link has an
 * empty slot `[data-slot="ind"]` before its words for an indicator the app places (`slot(id)` returns it). The
 * `count` elements are adopted (or made) at mount. Sets the class SHELL_ROOT on <html>, which switches shell.css on;
 * a page can carry it in its markup for the first paint.
 *
 * Returns the Shell: go(id, { replace, item, label }), current(), lock(), unlock(), openMenu(source), closeMenu(),
 * setAttention(key, item), signals, replay(captures), setCapabilities(next), refreshMenu(), slot(id),
 * nameItem(id, item, label), announce(text, urgency), attention(), singleKeys { get(), set(on) }.
 */
export function mountShell({ app, doc = globalThis.document, win = globalThis.window ?? globalThis, stage = null,
  intercept = () => false, capabilities = {}, captures = [], onRoute = () => {}, onHelp = null, locked = false,
  stops = {}, reducedMotion = () => false } = {}) {
  if (app !== 'console' && app !== 'pocket') throw new TypeError('nsf: mountShell needs app "console" or "pocket"');
  const html = doc.documentElement;
  const header = doc.querySelector('header');
  const home = byId(app, DEFAULT_ID);
  const attention = new Attention();
  const recents = new Recents();
  let caps = { ...capabilities };
  let isLocked = locked;
  let current = null;
  let popped = null;            // the address of the last back/forward (a popstate onto an entry the shell stamped)
  let prefixAt = -Infinity;
  let query = '';
  let menuItems = [];
  let lastPointer = null;
  html.classList.add(SHELL_ROOT);

  const node = (tag, attrs = {}, ...kids) => {
    const n = doc.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined && v !== false) n.setAttribute(k, v === true ? '' : String(v));
    n.append(...kids);
    return n;
  };
  const glyph = (name) => {
    const [box, paths] = GLYPHS[name];
    const s = doc.createElementNS(SVG_NS, 'svg');
    for (const [k, v] of [['viewBox', box], ['aria-hidden', 'true'], ['focusable', 'false'], ['class', `shell-glyph shell-glyph-${name}`]]) s.setAttribute(k, v);
    for (const d of paths) { const p = doc.createElementNS(SVG_NS, 'path'); p.setAttribute('d', d); s.append(p); }
    return s;
  };
  const ensure = (id, make) => doc.getElementById(id) ?? make();
  const setAttrs = (el, attrs) => {
    for (const [k, v] of Object.entries(attrs)) if (v === null || v === undefined) el.removeAttribute(k); else el.setAttribute(k, String(v));
  };
  const hiddenUp = (el) => { for (let n = el; n; n = n.parentNode) if (n.hidden === true) return true; return false; };

  // ---- the single-key preference (§6.2; WCAG 2.1.4), the one value the shell stores ----
  const store = (() => { try { return win.localStorage ?? null; } catch { return null; } })();
  const readSingle = () => { try { return store?.getItem(SINGLE_KEYS_KEY) !== 'off'; } catch { return true; } };
  let single = readSingle();

  // ---- elements (adopted when the page already has them, §6.1's markup) ----
  header?.classList.add('shell-header');
  const chipText = node('span', { id: 'attentionText', class: 'shell-chip-text' });
  const chipGlyph = node('span', { class: 'shell-chip-glyph', 'aria-hidden': 'true' });
  const chipMore = node('span', { class: 'shell-chip-more', 'aria-hidden': 'true' });
  const chip = ensure('attention', () => node('button', { type: 'button', id: 'attention', class: 'shell-chip', hidden: true,
    'aria-haspopup': 'dialog', 'aria-controls': 'attentionList' }));
  chip.replaceChildren(node('span', { class: 'shell-chip-pill' }, chipGlyph, chipText, chipMore));
  const menuBtn = ensure('menuBtn', () => node('button', { type: 'button', id: 'menuBtn', class: 'shell-menu-btn',
    'aria-haspopup': 'dialog', 'aria-controls': 'menu', 'aria-expanded': 'false', title: 'Menu (Ctrl K or ⌘ K)' },
  glyph('menu'), node('span', { class: 'vh' }, 'Menu')));
  // an adopted button (the page's own markup) gets the same glyph: the page draws none of its own
  if (![...(menuBtn.childNodes ?? [])].some((n) => String(n.tagName).toLowerCase() === 'svg')) menuBtn.prepend(glyph('menu'));
  const keysLabel = () => menuBtn.setAttribute('aria-keyshortcuts', single ? 'Control+K Meta+K /' : 'Control+K Meta+K');
  keysLabel();
  if (header && !header.contains(chip)) header.append(chip);
  if (header && !header.contains(menuBtn)) header.append(menuBtn);
  const live = ensure('shellLive', () => {
    const p = node('p', { id: 'shellLive', class: 'vh', 'aria-live': 'polite' });
    if (header?.after) header.after(p); else doc.body.append(p);
    return p;
  });
  const main = doc.getElementById('main');
  if (main && main.getAttribute('tabindex') === null) main.setAttribute('tabindex', '-1');   // the focus's fallback

  const sheetHead = (titleId, title, closeName) => {
    const close = node('button', { type: 'button', class: 'shell-close', 'aria-label': closeName }, glyph('close'));
    return [node('div', { class: 'shell-sheet-head' }, node('span', { class: 'shell-grab', 'aria-hidden': 'true' }),
      node('h2', { id: titleId, class: 'shell-title', tabindex: '-1' }, title), close), close];
  };
  const [menuHead, menuClose] = sheetHead('menuTitle', 'Menu', 'Close the menu');
  const search = node('input', { type: 'search', id: 'menuSearch', class: 'shell-search-field', autocomplete: 'off',
    spellcheck: 'false', enterkeyhint: 'go', 'aria-controls': 'menuList' });
  const status = node('p', { id: 'menuStatus', class: 'shell-status vh', role: 'status' });
  const list = node('nav', { id: 'menuList', class: 'shell-menu-list', 'aria-label': 'Pages' });
  const section = (id, title) => {
    const ul = node('ul', { class: 'shell-list' });
    return [node('section', { class: 'shell-group', 'aria-labelledby': id, hidden: true },
      node('h3', { id, class: 'shell-group-title' }, title), ul), ul];
  };
  const [needsSec, needsList] = section('menuNeeds', 'Needs you');
  const [recentSec, recentList] = section('menuRecent', 'Recent');
  const [matchesSec, matchesList] = section('menuMatches', 'Matches');
  const groupSecs = GROUPS.map((g, i) => section(`menuGroup${i}`, g));
  list.append(needsSec, recentSec, matchesSec, ...groupSecs.map(([sec]) => sec));

  // every destination's entry, built once and kept in the document (§3.5): hidden while not allowed
  const entries = new Map();
  for (const e of forApp(app).filter((x) => x.menu)) {
    if (e.navId && doc.getElementById(e.navId)) throw new TypeError(`nsf: #${e.navId} is already in the page; the menu entry carries it`);
    const slot = node('span', { class: 'shell-ind', 'data-slot': 'ind', 'aria-hidden': 'true' });
    const a = node('a', { id: e.navId, href: e.hash, class: 'shell-entry', 'data-dest': e.id, 'data-key': `dest:${e.id}`, hidden: true },
      node('span', { class: 'shell-entry-label' }, slot, e.label));
    if (e.count) {
      const c = doc.getElementById(e.count) ?? node('span', { id: e.count });
      c.setAttribute('class', 'shell-count');
      a.append(c);
    }
    if (e.hint) a.append(node('span', { class: 'shell-entry-hint' }, agentText(e.hint)));
    a.addEventListener('click', (ev) => { ev.preventDefault(); menuSheet.choose(e.hash); });
    entries.set(e.id, { dest: e, li: node('li', { hidden: true }, a), a, slot });
  }
  const menu = ensure('menu', () => node('dialog', { id: 'menu', class: 'shell-menu', 'aria-labelledby': 'menuTitle' }));
  menu.replaceChildren(menuHead, node('div', { class: 'shell-search' },
    node('label', { for: 'menuSearch', class: 'shell-search-label' }, 'Go to'), search), status, list);
  const [attHead, attClose] = sheetHead('attentionTitle', 'Needs you', 'Close the list');
  const attList = node('ul', { id: 'attentionItems', class: 'shell-list shell-needs' });
  const attDialog = ensure('attentionList', () => node('dialog', { id: 'attentionList', class: 'shell-menu shell-attention',
    'aria-labelledby': 'attentionTitle' }));
  attDialog.replaceChildren(attHead, attList);
  for (const d of [menu, attDialog]) if (!d.isConnected) doc.body.append(d);

  // ---- announcements: one per ANNOUNCE_GAP_MS; what arrives meanwhile is joined, the most urgent first ----
  let lastSaid = -Infinity;
  let queue = [];
  let timer = 0;
  const flush = () => {
    timer = 0;
    if (!queue.length) return;
    const words = [...new Set(queue.sort((x, y) => x.urgency - y.urgency || x.seq - y.seq).map((q) => q.text))];
    queue = [];
    live.textContent = words.map((w) => w.replace(/[.\s]+$/, '')).join('. ');
    lastSaid = Date.now();
  };
  const say = (text, urgency = 9) => {
    if (typeof text !== 'string' || !text.trim()) return;
    const now = Date.now();
    if (now - lastSaid >= ANNOUNCE_GAP_MS && !timer) { live.textContent = text; lastSaid = now; return; }
    queue.push({ text, urgency, seq: queue.length });
    if (!timer) timer = win.setTimeout(flush, Math.max(0, ANNOUNCE_GAP_MS - (now - lastSaid)));
  };

  // ---- the device class mirror (data-device, data-orient), by matchMedia events only ----
  if (typeof win.matchMedia === 'function') {
    const lists = new Map([...DEVICE_QUERIES.map((q) => q.query), PORTRAIT_QUERY].map((q) => [q, win.matchMedia(q)]));
    const mirror = () => {
      const matches = (q) => !!lists.get(q)?.matches;
      setAttrs(html, { 'data-device': deviceClass(matches), 'data-orient': orientation(matches) });
    };
    for (const l of lists.values()) l.addEventListener?.('change', mirror);
    mirror();
  }

  // ---- the header's bottom line once content scrolls under it (an observer, no scroll listener) ----
  if (header && main && typeof win.IntersectionObserver === 'function') {
    const marker = node('div', { class: 'shell-marker', 'aria-hidden': 'true' });
    main.prepend(marker);
    new win.IntersectionObserver(([e]) => header.setAttribute('data-scrolled', e.isIntersecting ? 'false' : 'true'))
      .observe(marker);
  }

  // ---- sheets: one controller per dialog, the close-then-navigate order of sheetStep ----
  // focus returns to the opener; when the opener is gone or hidden (the chip after its last row), to main
  const refocus = (el) => { if (el?.isConnected && !hiddenUp(el) && typeof el.focus === 'function') el.focus(); else main?.focus?.(); };
  const controller = (dialog, button) => {
    let state = SHEET_IDLE;
    let opener = null;
    let restore = true;
    let gen = 0;               // a reopen during the close bumps it: the rest of that close is dropped
    const run = async (effects, g) => {
      for (const fx of effects) {
        if (g !== gen) return;
        if (fx.do === 'push') win.history.pushState({ nsfSheet: dialog.id }, '', win.location.href);
        else if (fx.do === 'back') win.history.back();
        else if (fx.do === 'navigate') navigate(fx.hash);
        else if (fx.do === 'close') {
          button?.setAttribute('aria-expanded', 'false');
          html.classList.remove('shell-modal');
          dialog.classList.add('is-closing');
          const running = typeof dialog.getAnimations === 'function' ? dialog.getAnimations() : [];
          if (running.length) await Promise.allSettled(running.map((a) => a.finished));
          if (g !== gen) return;
          dialog.classList.remove('is-closing');
          if (dialog.open) dialog.close();
          if (restore) refocus(opener);
        }
      }
    };
    const step = (event) => { const next = sheetStep(state, event); state = next.state; return run(next.effects, gen); };
    return {
      get open() { return state.open; },
      show() {
        if (state.open) return;
        if (dialog.open && dialog.classList.contains('is-closing')) {   // activated while closing: the close reverses
          gen += 1;
          state = sheetStep(state, { type: 'reopen' }).state;
          restore = true;
          dialog.classList.remove('is-closing');
          html.classList.add('shell-modal');
          button?.setAttribute('aria-expanded', 'true');
          return;
        }
        if (dialog.open) return;
        opener = doc.activeElement;
        restore = true;
        dialog.classList.toggle('is-instant', !!reducedMotion());
        dialog.showModal();
        html.classList.add('shell-modal');
        button?.setAttribute('aria-expanded', 'true');
        step({ type: 'open', kind: sheetKind(html.getAttribute('data-device')) });
      },
      dismiss() { return step({ type: 'dismiss' }); },
      choose(hash) { restore = false; return step({ type: 'choose', hash }); },
      popstate() { return step({ type: 'popstate' }); },
      // closed by the browser itself (a second Esc): keep the history and the focus right
      closed() { if (state.open) { button?.setAttribute('aria-expanded', 'false'); html.classList.remove('shell-modal'); step({ type: 'dismiss' }); } },
    };
  };
  const menuSheet = controller(menu, menuBtn);
  const attSheet = controller(attDialog, chip);
  for (const [dialog, sheet] of [[menu, menuSheet], [attDialog, attSheet]]) {
    dialog.addEventListener('cancel', (e) => { e.preventDefault(); sheet.dismiss(); });
    dialog.addEventListener('close', () => sheet.closed());
    dialog.addEventListener('click', (e) => {
      if (e.target !== dialog || typeof dialog.getBoundingClientRect !== 'function') return;
      const r = dialog.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) sheet.dismiss();
    });
  }
  menuClose.addEventListener('click', () => menuSheet.dismiss());
  attClose.addEventListener('click', () => attSheet.dismiss());
  // back/forward is a popstate onto an entry the shell stamped; a new address (link, code, menu) is not
  win.addEventListener('popstate', (e) => {
    popped = e?.state?.nsfEntry ? win.location.hash : null;
    menuSheet.popstate();
    attSheet.popstate();
  });

  // ---- rendering ----
  const sectionOf = (id) => {
    const el = doc.getElementById(id);
    if (!el) return null;
    for (const e of forApp(app)) for (const s of e.sections) { const sec = doc.getElementById(s); if (sec && sec !== el && sec.contains(el)) return s; }
    return null;
  };
  const exists = (id) => !!doc.getElementById(id);
  const needItem = (row, sheet) => {
    const li = node('li', { class: 'shell-need', 'data-look': row.look }, node('span', { class: 'shell-need-text' }, row.text));
    const action = row.action ?? (row.source ? stops[row.source] : null);
    if (action && typeof action.run === 'function') {
      const b = node('button', { type: 'button', class: 'shell-action', 'data-key': `need:${row.key}:act` }, action.label);
      b.addEventListener('click', () => { action.run(); });
      li.append(b);
    }
    const to = row.dest ? byId(app, row.dest) : null;
    if (to) {
      // the app's target only when the table reads it as a place inside the same destination, else the table's hash
      const r = row.target ? resolve(app, row.target, { sectionOf, exists }) : null;
      const href = r?.dest?.id === to.id && (r.rule === 3 || r.rule === 4) ? row.target : to.hash;
      const a = node('a', { href, class: 'shell-go', 'data-go': to.id, 'data-key': `need:${row.key}:go` }, `Go to ${to.label}`);
      a.addEventListener('click', (e) => { e.preventDefault(); sheet.choose(href); });
      li.append(a);
    }
    return li;
  };
  const recentItem = (r) => {
    const a = node('a', { href: r.hash, class: 'shell-entry', 'data-recent': r.id, 'data-key': `recent:${r.hash}` },
      node('span', { class: 'shell-entry-label' }, r.label));
    a.addEventListener('click', (ev) => { ev.preventDefault(); menuSheet.choose(r.hash); });
    return node('li', {}, a);
  };
  const focusables = (root) => {
    const out = [];
    const walk = (n) => {
      for (const c of n.childNodes ?? []) {
        if (c.hidden === true) continue;
        if (c.tagName === 'A' || c.tagName === 'BUTTON') out.push(c); else walk(c);
      }
    };
    walk(root);
    return out;
  };
  // re-rendering replaces "Needs you" and Recent: the focus goes back to the element with the same key
  const keep = (root, render, fallback) => {
    const active = doc.activeElement;
    const key = active && root.contains(active) ? active.getAttribute?.('data-key') : null;
    render();
    const now = doc.activeElement;
    if (!key || (now?.isConnected && root.contains(now) && !hiddenUp(now))) return;
    (focusables(root).find((n) => n.getAttribute('data-key') === key) ?? fallback())?.focus?.();
  };

  function renderMenu() {
    keep(list, () => {
      const model = menuModel({ app, capabilities: caps, query, recents: recents.entries(), attention: attention.rows(),
        current: current?.dest ? { id: current.dest.id, item: current.item } : null });
      needsList.replaceChildren(...model.needsYou.map((r) => needItem(r, menuSheet)));
      needsSec.hidden = !model.needsYou.length;
      for (const { dest, li, a } of entries.values()) {
        const allowed = isAllowed(dest, app, caps) === true;
        li.hidden = !allowed;
        a.hidden = !allowed;
        if (current?.dest?.id === dest.id && !current.item) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
      }
      // every entry back in its group first, so an entry that does not match stays in the document
      groupSecs.forEach(([sec, ul], i) => {
        ul.replaceChildren(...[...entries.values()].filter((x) => x.dest.group === GROUPS[i]).map((x) => x.li));
        sec.hidden = !!model.results || !model.groups[i].entries.length;
      });
      recentList.replaceChildren(...model.recent.map(recentItem));
      recentSec.hidden = !model.recent.length;
      matchesList.replaceChildren(...(model.results ?? []).map((e) => entries.get(e.id).li));
      matchesSec.hidden = !model.results?.length;
      if (model.results) {
        status.textContent = model.results.length ? plural(model.results.length, '1 match', '{n} matches')
          : `Nothing matches “${query.trim()}”.`;
        status.classList.toggle('vh', model.results.length > 0);
      } else {
        status.textContent = '';
        status.classList.add('vh');
      }
    }, () => search);
    menuItems = focusables(list);
  }
  function renderAttention() {
    keep(attList, () => attList.replaceChildren(...attention.rows().map((r) => needItem(r, attSheet))),
      () => doc.getElementById('attentionTitle'));
  }
  // Nothing in the header overlaps (§4). Where the entity stands centred in the header and the chip's words would come
  // within 8 px of it (header widths of about 480 to 700 px, with the longer rows), the chip drops its words and keeps
  // its glyph and count, as below 480 px (shell.css, data-crowded). Measured with the words shown, every time the chip's
  // rows change (renderChip), the header, the entity's host or the words change size (a page translation or an
  // extension rewrites them without renderChip), and once the page's fonts have loaded. The callback writes only
  // data-crowded, which changes the size of the chip and its words, never of the header or the host. Where only the
  // header or the host changed, it fits at once: the words lie deeper, so their change is delivered in the same frame.
  // Where the words are among the entries, it fits in a task of its own: changed inside the callback, they would be an
  // observed size changed at the depth delivered, a "ResizeObserver loop completed with undelivered notifications"
  // error (package CW2). The next fit measures the same words and so writes the same state: the round ends there.
  function fitChip() {
    chip.removeAttribute('data-crowded');
    const host = header?.querySelector?.('[data-stage="compact"]');
    if (chip.hidden || !host || typeof host.getBoundingClientRect !== 'function' || typeof chip.getBoundingClientRect !== 'function') return;
    const a = host.getBoundingClientRect(), c = chip.getBoundingClientRect();
    if (a.width && c.width && a.left < c.right + 8 && c.left < a.right + 8) chip.setAttribute('data-crowded', '');
  }
  if (header && typeof win.ResizeObserver === 'function') {
    let later = 0;
    const sizes = new win.ResizeObserver((entries) => {
      if (!entries.some((e) => e.target === chipText)) fitChip();
      else if (!later) later = win.setTimeout(() => { later = 0; fitChip(); }, 0);
    });
    sizes.observe(header);
    const host = header.querySelector('[data-stage="compact"]');
    if (host) sizes.observe(host);
    sizes.observe(chipText);
  }
  doc.fonts?.ready?.then?.(() => fitChip());
  function renderChip() {
    const c = attention.chip();
    const hadFocus = doc.activeElement === chip;
    chip.hidden = c.hidden;
    chipText.textContent = c.text;
    chipMore.textContent = c.more ? `+ ${c.more}` : '';
    if (c.hidden) { chip.removeAttribute('aria-label'); chip.removeAttribute('data-look'); } else setAttrs(chip, { 'aria-label': c.name, 'data-look': c.look });
    const g = c.glyph;
    chipGlyph.replaceChildren(...(g && GLYPHS[g] ? [glyph(g)] : g ? [g] : []));
    // a count that the words already hold is not shown twice once the words are visible (shell.css)
    if (g && /^\d+$/.test(g)) chipGlyph.setAttribute('data-count', ''); else chipGlyph.removeAttribute('data-count');
    fitChip();
    if (c.hidden && hadFocus) main?.focus?.();
    if (attSheet.open) {
      if (c.hidden) attSheet.dismiss(); else renderAttention();
    }
    renderMenu();
  }
  const changed = (said) => { if (said) say(said.text, said.urgency); renderChip(); };

  // ---- the router (§3.1): one hashchange listener per page ----
  const stamped = () => ({ ...(win.history.state ?? {}), nsfEntry: true });
  // `force`: an explicit request for the address already open (go() or the menu to the page you are on) re-runs it;
  // an address event that resolves to the page already open (a repeated hashchange, an alias) only scrolls and focuses
  // a place inside a page (an anchor, by mouse, keyboard or code alike): focus it, then bring it into view, at once
  // under reduced motion. The app brings it into view once more when the page's own loads have settled (onRoute).
  const toAnchor = (target, focus = true) => {
    if (focus) target.focus?.({ preventScroll: true });
    target.scrollIntoView?.({ block: 'start', behavior: reducedMotion() ? 'auto' : 'smooth' });
  };
  function show(result, focus, force = false) {
    if (result.replace) win.history.replaceState(stamped(), '', result.dest.hash);
    else if (!win.history.state?.nsfEntry) win.history.replaceState(stamped(), '');
    const same = current?.dest?.id === result.dest.id && (current.item ?? null) === (result.item ?? null);
    if (same && (result.anchor || !force)) {   // a place inside the page already open: no new route, no new loads
      current = result;
      const target = doc.getElementById(result.anchor ?? result.dest.heading);
      if (target && result.anchor) toAnchor(target, focus);
      else if (focus) target?.focus?.({ preventScroll: true });
      return;
    }
    const from = current?.dest ?? null;
    current = result;
    recents.visit(result.dest, result.item);
    const apply = () => {
      setAttrs(html, routeState(result));
      onRoute({ dest: result.dest, anchor: result.anchor, item: result.item, from, focus, refused: result.refused,
        allowed: result.allowed });
      const target = result.anchor ? doc.getElementById(result.anchor) : null;
      if (target) toAnchor(target);
      else if (focus) doc.getElementById(result.dest.heading)?.focus?.();
    };
    // the first placement at load is instant (§4.3); every later move is the stage's to animate
    if (stage && typeof stage.transition === 'function') stage.transition(MODE_HOST[result.mode], apply, { instant: from === null });
    else apply();
    renderMenu();
  }
  // One route at a time. A route asked for while one applies (onRoute or intercept changing the address, unlock()
  // inside intercept) runs once, after it, never inside it. An address written by onRoute is a redirect; a chain of
  // more than ROUTE_HOPS_MAX redirects (A -> B -> A ...) stops on the page it reached.
  let routing = false;
  let again = null;
  let redirectedTo = null;
  let hops = 0;
  function route(focus = false, force = false) {
    if (routing) { again = { focus: focus || !!again?.focus, force: force || !!again?.force }; return; }
    routing = true;
    try {
      let next = { focus, force };
      while (next) {
        again = null;
        routeOnce(next.focus, next.force);
        next = again;
      }
    } finally { routing = false; }
  }
  function routeOnce(focus, force) {
    const hash = win.location.hash;
    if (redirectedTo !== null && hash === redirectedTo) {
      hops += 1;
      redirectedTo = null;
      if (hops > ROUTE_HOPS_MAX) { hops = 0; return; }
    } else { hops = 0; redirectedTo = null; }
    if (intercept(hash)) return;               // first, even while locked: a #token= link unlocks the console
    const result = resolve(app, hash, { sectionOf, exists, capabilities: caps });
    let landed = hash;
    if (result.consumed) {                     // the app declined its own address: drop it, never keep it in history
      win.history.replaceState(stamped(), '', home.hash);
      landed = home.hash;
      if (!isLocked) show(resolve(app, ''), focus);
    } else if (isLocked) {
      return;
    } else if (result.rule === 5) {
      if (current) return;                       // an in-page anchor outside every destination: no route change
      landed = home.hash;
      show({ ...resolve(app, ''), replace: true }, false);   // loaded with #main: there is no destination to keep
    } else {
      if (result.replace) landed = result.dest.hash;
      show(result, focus, force);
    }
    if (win.location.hash !== landed) redirectedTo = win.location.hash;
  }
  function navigate(hash) {
    if (win.location.hash === hash) route(true, true); else win.location.hash = hash;
  }
  // focus moves on every new address (a link, the menu, code setting location.hash); not on back/forward
  win.addEventListener('hashchange', () => {
    const back = popped !== null && popped === win.location.hash;
    popped = null;
    route(!back);
  });
  doc.addEventListener('click', (e) => {
    const a = e.target?.closest?.('a[href="#main"]');
    if (!a || e.defaultPrevented) return;
    e.preventDefault();                          // the skip link: focus the main area, keep the address and the page
    main?.focus?.();
  });

  // ---- the menu's own keys and the global shortcuts ----
  const openMenu = (source = 'keyboard') => {
    if (isLocked) return;
    if (!menuSheet.open) { query = ''; search.value = ''; }
    renderMenu();
    menuSheet.show();
    doc.getElementById(focusTarget(source))?.focus?.();
  };
  menuBtn.addEventListener('pointerdown', (e) => { lastPointer = e.pointerType || null; });
  menuBtn.addEventListener('click', (e) => {
    const source = openSource({ pointerType: lastPointer, keyboard: e.detail === 0 });
    lastPointer = null;
    if (menuSheet.open) menuSheet.dismiss(); else openMenu(source);
  });
  chip.addEventListener('click', () => {
    if (attSheet.open) return;
    renderAttention();
    attSheet.show();
    const first = focusables(attList)[0];
    (first ?? doc.getElementById('attentionTitle'))?.focus?.();
  });
  search.addEventListener('input', () => { query = search.value; renderMenu(); });
  menu.addEventListener('keydown', (e) => {
    const active = doc.activeElement;
    const i = menuItems.indexOf(active);
    let next = null;
    if (e.key === 'ArrowDown') next = active === search || i < 0 ? menuItems[0] : menuItems[Math.min(i + 1, menuItems.length - 1)];
    else if (e.key === 'ArrowUp') next = i <= 0 ? search : menuItems[i - 1];
    else if (e.key === 'Home' && i >= 0) next = menuItems[0];
    else if (e.key === 'End' && i >= 0) next = menuItems[menuItems.length - 1];
    else if (e.key === 'Enter' && active === search) {
      e.preventDefault();
      if (query.trim()) focusables(matchesList)[0]?.click();   // an empty field goes nowhere
      return;
    }
    if (next) { e.preventDefault(); next.focus(); }
  });
  const isTextEntry = (el) => !!el && (el.isContentEditable === true || (typeof el.matches === 'function' && el.matches(TEXT_ENTRY)));
  win.addEventListener('keydown', (e) => {
    const now = Date.now();
    const action = shortcut(e, { inText: isTextEntry(doc.activeElement), prefix: now - prefixAt <= PREFIX_MS ? 'g' : null, single });
    prefixAt = action === 'prefix' ? now : -Infinity;
    if (!action || action === 'prefix') return;
    if (action === 'menu') { e.preventDefault(); if (menuSheet.open) menuSheet.dismiss(); else openMenu('keyboard'); }
    else if (action === 'open') { e.preventDefault(); if (!menuSheet.open) openMenu('keyboard'); }
    else if (action === 'presence' && !isLocked) {
      e.preventDefault();
      if (menuSheet.open) menuSheet.choose(home.hash); else navigate(home.hash);
    } else if (action === 'help' && typeof onHelp === 'function') { e.preventDefault(); onHelp(); }
  });
  doc.addEventListener('pointerdown', () => { prefixAt = -Infinity; });   // a click between g and p ends the wait
  win.addEventListener('storage', (e) => { if (e.key === SINGLE_KEYS_KEY) { single = readSingle(); keysLabel(); } });

  // ---- the capture event of every microphone, camera and sensor path (§6.3) ----
  win.addEventListener('nsf:capture', (e) => changed(attention.capture(e.detail)));
  const replay = (list) => { for (const c of Array.isArray(list) ? list : []) changed(attention.capture(c)); };

  const lockState = () => {
    menuBtn.hidden = isLocked;
    if (isLocked) { current = null; setAttrs(html, routeState(null)); if (menuSheet.open) menuSheet.dismiss(); }
  };
  lockState();
  renderChip();
  replay(captures);
  route(false);

  const feed = (name) => (...args) => changed(attention[name](...args));
  return {
    go(id, { replace = false, item = null, label = null } = {}) {
      const dest = byId(app, id);
      if (!dest) throw new RangeError(`nsf: no destination "${id}" in ${app}`);
      if (item !== null && !dest.item) throw new RangeError(`nsf: "${id}" opens no items`);
      if (item !== null && !isItemId(String(item))) throw new RangeError(`nsf: "${item}" is not an item id`);
      const hash = item !== null ? `${dest.hash}/${encodeURIComponent(String(item))}` : dest.hash;
      if (replace) { win.history.replaceState(stamped(), '', hash); route(true, true); } else navigate(hash);
      if (item !== null && label) { recents.name(dest, String(item), label); renderMenu(); }
    },
    current() { return current?.dest ? { dest: current.dest, mode: current.mode, group: current.group, item: current.item } : null; },
    lock() { isLocked = true; lockState(); },
    unlock() { isLocked = false; lockState(); route(false); },
    openMenu,
    closeMenu() { return menuSheet.dismiss(); },
    setAttention(key, item) { changed(attention.set(key, item)); },
    signals: Object.freeze({ server: feed('server'), writes: feed('writes'), questions: feed('questions'),
      questionCount: feed('questionCount'), enrolment: feed('enrolment'), link: feed('link'), review: feed('review'),
      capture: feed('capture') }),
    replay,
    setCapabilities(next) {
      caps = { ...next };
      renderMenu();
      if (current?.dest && isAllowed(current.dest, app, caps) === false) route(false);
    },
    refreshMenu() { renderMenu(); },
    slot(id) { return entries.get(id)?.slot ?? null; },
    nameItem(id, item, label) { recents.name(byId(app, id), item === null ? null : String(item), label); renderMenu(); },
    announce: say,
    attention() { return attention.rows(); },
    singleKeys: Object.freeze({
      get() { return single; },
      set(on) {
        single = on !== false;
        try { store?.setItem(SINGLE_KEYS_KEY, single ? 'on' : 'off'); } catch { /* private mode: kept for this page */ }
        keysLabel();
      },
    }),
  };
}
