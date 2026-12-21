// Presence Cortex controller: channel -> interpreter -> planner -> motion engine -> renderer, plus the accessible
// status, the expand/collapse panel and the settings (theme, motion intensity). Used by the console and Pocket
// (console-boot.mjs, pocket-boot.mjs); the gallery uses the same planner, engine and renderer. The entity always moves
// (owner decision 2026-12-15, ADR-148): nothing stills it. Reduce Motion (ADR-154, replacing ADR-148's part that left
// the device's setting aside) makes it clearly calmer: the setting follows this device unless the person chooses
// "Reduce motion" or "Full motion" in the panel, and every moving part passes through the engine's budget (motion.mjs).
import { DEFAULT_PREFS, PREFS_KEY, INTENSITY_PREFS, SIZES, sizeClass } from './contracts.mjs';
import { interpret, INTERRUPT_MS } from './interpreter.mjs';
import { plan, planKey } from './planner.mjs';
import { MotionEngine } from './motion.mjs';
import { Renderer, Player, createSvg } from './renderer.mjs';
import { Announcer, urgency } from './a11y.mjs';
import { initTheme, themePref, setThemePref, THEME_PREFS, initMotion, motionPref, motionReduced, setMotionPref, onMotionChange, MOTION_PREFS } from './theme.mjs';
import { validateSpec } from './validator.mjs';
import { agentText, current } from './agent.mjs';
import { readingOf, eventsBetween, ASK_RECORDS } from './events.mjs';
import { direct, initialDirection, PLAIN } from './director.mjs';
import { Performer, eyeLimiter } from './behavior.mjs';
import { Living } from './living.mjs';
import { onShared } from './shared.mjs';

// Text entry only: typing into these means the owner is writing (a radio, checkbox or slider change is not typing).
const TEXT_ENTRY = 'textarea, [contenteditable=""], [contenteditable="true"], input:not([type]), '
  + 'input[type=text], input[type=search], input[type=email], input[type=url], input[type=tel], input[type=password], '
  + 'input[type=number]';

export const COMMIT_GAP_MS = 220;   // rapid state changes are coalesced: at most one scene commit per gap

export function loadPrefs() {
  try {
    const raw = JSON.parse(localStorage.getItem(PREFS_KEY) || '{}');
    // an old stored motion or modelExpressions value is read past, so the next save drops it
    return { intensity: raw.intensity in INTENSITY_PREFS ? raw.intensity : DEFAULT_PREFS.intensity,
      modelDoodles: raw.modelDoodles === true };
  } catch { return { ...DEFAULT_PREFS }; }
}
function savePrefs(prefs) { try { localStorage.setItem(PREFS_KEY, JSON.stringify(prefs)); } catch { /* not persisted */ } }

let uid = 0;
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined && v !== false) e.setAttribute(k, v === true ? '' : String(v));
  e.append(...kids);
  return e;
};
const option = (value, text) => el('option', { value }, text);

export class Presence {
  constructor(host, { channel = null, modelDoodles = false } = {}) {
    initTheme(); initMotion();
    const id = `pc${++uid}`;
    this.host = host;
    this.channel = channel;
    this.allowModel = modelDoodles;
    this.prefs = loadPrefs();
    this.server = null;
    this.local = { voice: null, typingAt: 0, interactedAt: 0, connection: channel ? 'connecting' : 'ok' };
    this.intent = null;
    this.scene = null;
    this.size = 'compact';
    this.smoothed = 0;
    this.lastCommit = 0;
    this.commitTimer = 0;
    this.transitions = 0;
    this.specs = new Map();
    this.battery = false;
    this.engine = new MotionEngine();
    this.engine.setMotion(motionReduced() ? 'reduce' : 'full');
    this.unmove = onMotionChange((reduced) => { this.engine.setMotion(reduced ? 'reduce' : 'full'); if (this.controls) this.controls.motion.value = motionPref(); });
    this.svg = createSvg();
    this.renderer = new Renderer(this.svg, { halo: true });
    this.player = new Player(this.engine, this.renderer);
    // the living body (living.mjs, MORPHOGENESIS.md): what the main figure always shows
    let store = null;
    try { store = sessionStorage; } catch { /* storage is off: the body starts fresh on every page */ }
    this.living = new Living(this.engine, { name: current() ?? 'neuro', store, ask: channel?.requestExpression ? (...a) => channel.requestExpression(...a) : null,
      meaning: channel?.requestMeaning ? (body) => channel.requestMeaning(body) : null,
      may: () => this.player.active });   // nothing is asked for a figure nobody sees moving
    this.living.deliberate = true;   // the local model always composes how it moves for a question (no setting)
    this.player.living = this.living;
    this.unshare = onShared((e) => this.living.hear(e));   // what both sides say, from the conversation bubble, inside this page
    this.views = [this.svg];   // every SVG of this presence on the page (the main figure plus indicators)
    // the behaviour engine (MOTION_ENGINE.md §Behaviour engine): readings -> events (events.mjs) -> the director
    // (director.mjs) -> postures and gestures on the rig (behavior.mjs). The page's clock and timers are passed in.
    this.ask = { typingSince: 0, stoppedAt: 0, stopWhy: null, log: [], seq: 0, dir: null };
    this.reading = null;
    this.memory = [];
    this.direction = initialDirection();
    this.behaviour = null;
    this.seq = 0;
    this.played = [];          // the last gestures played, with their evidence (read by the e2e checks)
    this.performer = new Performer(this.engine, { set: (fn, ms) => setTimeout(fn, ms), clear: (t) => clearTimeout(t) },
      () => { if (this.player?.raf) this.player.mode = 'physics'; });

    this.word = el('span', { class: 'pc-word', 'aria-hidden': 'true' }, 'Presence');
    this.name = el('span', { class: 'pc-vh' }, agentText('{Agent}'));
    this.live = el('p', { id: `${id}-live`, class: 'pc-vh', 'aria-live': 'polite' });
    this.alert = el('p', { class: 'pc-vh', 'aria-live': 'assertive' });
    this.toggle = el('button', { type: 'button', class: 'pc-toggle', 'aria-expanded': 'false', 'aria-controls': `${id}-panel`,
      'aria-describedby': `${id}-live`, 'data-presence-toggle': true, 'data-keep': true }, this.svg, this.name, this.word);
    this.stage = el('div', { class: 'pc-stage' });
    this.statusText = el('p', { class: 'pc-status' });
    this.facts = el('dl', { class: 'pc-facts' });
    const theme = el('select', { id: `${id}-theme`, 'data-keep': true }, option('system', 'Follow system'), option('light', 'Light'), option('dark', 'Dark'));
    const intensity = el('select', { id: `${id}-intensity`, 'data-keep': true }, option('low', 'Low'), option('normal', 'Normal'), option('high', 'High'));
    const motion = el('select', { id: `${id}-motion`, 'data-keep': true }, option('device', 'Follow this device'), option('reduce', 'Reduce motion'), option('full', 'Full motion'));
    theme.value = themePref(); intensity.value = this.prefs.intensity; motion.value = motionPref();
    theme.addEventListener('change', () => { if (THEME_PREFS.includes(theme.value)) setThemePref(theme.value); });
    motion.addEventListener('change', () => { if (MOTION_PREFS.includes(motion.value)) setMotionPref(motion.value); });
    intensity.addEventListener('change', () => this.setPrefs({ intensity: intensity.value }));
    const settings = el('div', { class: 'pc-settings' },
      el('label', { for: theme.id }, 'Theme'), theme,
      el('label', { for: motion.id }, 'Motion'), motion,
      el('label', { for: intensity.id }, 'Motion intensity'), intensity);
    if (modelDoodles) {
      const box = el('input', { type: 'checkbox', id: `${id}-model`, 'data-keep': true });
      box.checked = this.prefs.modelDoodles;
      box.addEventListener('change', () => this.setPrefs({ modelDoodles: box.checked }));
      settings.append(el('label', { class: 'pc-check', for: box.id }, box, 'Let the local model propose doodles for new concepts (validated; off by default)'));
    }
    this.controls = { theme, intensity, motion };
    const close = el('button', { type: 'button', class: 'pc-close', 'data-keep': true }, 'Close');
    close.addEventListener('click', () => this.collapse(true));
    this.panel = el('div', { id: `${id}-panel`, class: 'pc-panel', role: 'region', 'aria-labelledby': `${id}-head`, hidden: true },
      el('h2', { id: `${id}-head` }, agentText('{Agent}')), this.stage, this.statusText, this.facts, settings, close);
    this.root = el('div', { class: 'nsf-presence', 'data-size': 'compact' }, this.toggle, this.live, this.alert, this.panel);
    host.replaceChildren(this.root);
    this.announcer = new Announcer(this.live, this.alert);

    this.toggle.addEventListener('click', () => (this.expanded ? this.collapse(false) : this.expand()));
    this.root.addEventListener('keydown', (e) => { if (e.key === 'Escape' && this.expanded) { e.preventDefault(); this.collapse(true); } });
    this.onResize = () => this.fitPanel();
    addEventListener('resize', this.onResize);
    this.onVoice = (e) => this.voice(e.detail ?? {});
    addEventListener('nsf:voice', this.onVoice);
    this.onAsk = (e) => this.askEvent(e.detail ?? {});
    addEventListener('nsf:ask', this.onAsk);
    this.onInput = (e) => {
      if (this.root.contains(e.target)) return;
      if (e.target?.matches?.(TEXT_ENTRY)) { this.local.typingAt = Date.now(); this.engine.tap(0.5); this.request(); }   // not radios etc. (T2-11)
    };
    document.addEventListener('input', this.onInput, true);
    // The environment feeds the life layer directly (motion.mjs LIFE; nothing re-plans the scene): the owner's pointer
    // (attention), scrolling (inertia), window focus (calmer while the window is in the background).
    this.onPointer = (e) => this.lookAt(e.clientX, e.clientY, e.pointerType);
    addEventListener('pointermove', this.onPointer, { passive: true });
    addEventListener('pointerdown', this.onPointer, { passive: true });
    // a mouse leaving the window ends the attention; a lifted finger also fires pointerout, so touch keeps its hold
    this.onPointerOut = (e) => { if (!e.relatedTarget && e.pointerType === 'mouse') this.engine.release(); };
    document.addEventListener('pointerout', this.onPointerOut, { passive: true });
    this.scrolls = new WeakMap();
    this.onScroll = (e) => {
      const el = e.target === document ? document.scrollingElement : e.target;
      if (!el || typeof el.scrollTop !== 'number') return;
      const y = el.scrollTop, dy = y - (this.scrolls.get(el) ?? y);
      this.scrolls.set(el, y);
      this.rectAt = 0;
      if (dy) this.engine.kick(-Math.sign(dy) * Math.min(Math.abs(dy) * 3, 140));
      if (el !== this.panel) this.fitPanel();      // a sticky host moves until it sticks: the open panel's room with it
    };
    addEventListener('scroll', this.onScroll, { passive: true, capture: true });
    this.onFocus = () => this.engine.focus(true);
    this.onBlur = () => this.engine.focus(false);
    addEventListener('focus', this.onFocus);
    addEventListener('blur', this.onBlur);
    if (typeof document.hasFocus === 'function') this.engine.focus(document.hasFocus());
    this.onInteract = () => { const now = Date.now(); if (now - this.local.interactedAt > 5000) { this.local.interactedAt = now; this.request(); } };
    document.addEventListener('pointerdown', this.onInteract, true);
    document.addEventListener('keydown', this.onInteract, true);
    this.living.background = document.hidden;
    this.onVisibility = () => { this.living.background = document.hidden; if (document.hidden) { this.living.cancelDelivery(); this.living.keep(); } this.player.setVisible(!document.hidden); };
    this.onLeave = () => this.living.keep();
    addEventListener('pagehide', this.onLeave);
    this.onForget = () => this.living.forget();   // Pocket's pairing is erased: before its reload writes the body again
    addEventListener('nsf:forget', this.onForget);
    document.addEventListener('visibilitychange', this.onVisibility);
    this.svg.classList.toggle('pc-paused', document.hidden);
    if ('IntersectionObserver' in window) {
      this.seen = new Map();   // per view: on screen or not; the one frame loop runs while any view is visible
      this.io = new IntersectionObserver((entries) => {
        for (const x of entries) { this.seen.set(x.target, x.isIntersecting); x.target.classList.toggle('pc-paused', !x.isIntersecting); }
        this.player.setVisible(!document.hidden, [...this.seen.values()].some(Boolean));
      });
      this.io.observe(this.svg);
      // the open panel went partly off the screen because its host moved for another reason (a notice opened above
      // it): measure again. Without this the panel stays cut at the screen's end until the next scroll, resize or
      // change of the toggle's size
      this.panelIo = new IntersectionObserver(() => this.fitPanel(), { threshold: 1 });
      this.panelIo.observe(this.panel);
    }
    if ('ResizeObserver' in window) {
      this.ro = new ResizeObserver(() => { const s = sizeClass(this.svg.getBoundingClientRect().width); if (s !== this.size) { this.size = s; this.living.compact = s === 'compact' || s === 'indicator'; this.root.dataset.size = s; this.request(true); } });
      this.ro.observe(this.svg);
      // the panel hangs under the toggle: a word that wraps onto another line, or back, moves the open panel and
      // changes its room
      this.toggleRo = new ResizeObserver(() => this.fitPanel());
      this.toggleRo.observe(this.toggle);
    }
    navigator.getBattery?.().then((b) => {
      const update = () => { this.battery = !b.charging && b.level < 0.2; this.player.fpsCap = this.battery ? 30 : 0; this.applyEnergy(); };
      b.addEventListener('levelchange', update); b.addEventListener('chargingchange', update); update();
    }).catch(() => {});
    this.applyEnergy();
    this.player.start();
    if (channel) {
      channel.onState = (state) => { this.server = state; this.request(); };
      channel.onStatus = (status) => { this.local.connection = status; this.request(); };
      channel.start();
    }
    this.commit();
  }

  // Move the whole element (button, panel, the one SVG) to another host, e.g. the normal-size dock of the console's
  // research and voice views. Nothing restarts: the engine and frame loop are the same; the ResizeObserver re-plans
  // the scene for the new size class, and the morph carries the geometry across.
  mount(host) {
    if (!host || this.root.parentNode === host) return;
    if (this.expanded) this.collapse(false);
    host.append(this.root);
    this.root.dataset.place = host.dataset.presenceDock !== undefined ? 'dock' : 'header';
  }

  // A small status indicator elsewhere on the page (e.g. Pocket's navigation): a second, decorative view of the same
  // engine, drawn by the same frame loop; it keeps the body and eyes only and frames itself on them.
  addIndicator(host) {
    const svg = createSvg();
    svg.classList.add('pc-ind');
    const renderer = new Renderer(svg, { keep: SIZES.indicator.slots, keepWithoutEyes: SIZES.indicator.objectSlots, crop: true });
    host.replaceChildren(svg);
    this.views.push(svg);
    this.player.add(renderer);
    this.io?.observe(svg);
    return svg;
  }

  get expanded() { return this.toggle.getAttribute('aria-expanded') === 'true'; }

  expand() {
    this.toggle.setAttribute('aria-expanded', 'true');
    this.panel.hidden = false;
    // the same SVG moves into the panel (nothing restarts); on an interaction stage (dock) the figure is already the
    // hero, so it stays there and the panel carries the words, facts and settings
    if (this.root.dataset.place !== 'dock') this.stage.append(this.svg);
    this.controls.theme.value = themePref(); this.controls.motion.value = motionPref();
    this.renderPanel();
    this.fitPanel();
  }

  // The room from the open panel's top to the screen's end, as --pc-panel-room. A host the page cannot scroll (the
  // sticky one beside a Workspace page: console.css, Pocket's style.css) gives the panel that much and lets it scroll
  // inside itself, so its last row can be reached on a short screen or with large text. Measured when the panel
  // opens, and while it is open when the window changes, the page scrolls (a sticky host moves until it sticks), the
  // entity's word wraps onto another line (the toggle's size), or the host moves far enough to cut the panel at the
  // screen's end (the observers in the constructor). A move that leaves the panel whole is not measured: the panel
  // is then shorter than it could be until the next of these. The panel's top does not depend on its height there,
  // so the measure never feeds itself; a rule that read --pc-panel-room where the top does (the phone's bottom
  // sheet, theme.css) would. 4 px are kept clear of the screen's end, so that a part of a pixel in the panel's top
  // is never a row cut at its bottom. The panel gets the room and no more, with one exception: under 44 px (one
  // control's height, a window too short to be used) it keeps 44 px rather than vanish.
  fitPanel() {
    if (this.panel.hidden) return;
    const room = `${Math.max(44, Math.floor(innerHeight - this.panel.getBoundingClientRect().top) - 4)}px`;
    if (this.panel.style.getPropertyValue('--pc-panel-room') !== room) this.panel.style.setProperty('--pc-panel-room', room);
  }

  collapse(focus) {
    this.toggle.setAttribute('aria-expanded', 'false');
    this.panel.hidden = true;
    if (this.svg.parentNode !== this.toggle) this.toggle.prepend(this.svg);
    if (focus) this.toggle.focus();
  }

  setPrefs(change) {
    this.prefs = { ...this.prefs, ...change };
    savePrefs(this.prefs);
    this.applyEnergy();
    if ('modelDoodles' in change) this.request(true);
  }

  applyEnergy() {
    const pref = INTENSITY_PREFS[this.prefs.intensity] ?? 1;
    const subtle = this.intent?.subtle ? 0.5 : 1;
    this.engine.energy = pref * subtle * (this.battery ? 0.5 : 1) * (0.35 + 0.65 * this.smoothed);
    this.engine.vigor = pref * subtle * (this.battery ? 0.5 : 1);
    this.engine.activity = this.intent?.intensity ?? 0;   // the life layer smooths it over about a second
  }

  // Attention: the direction from the figure to the owner's pointer (or last touch), with less reach close by; it
  // returns to rest after a pause (6 s for a mouse, 1.6 s after a touch) or when the mouse leaves the window. The
  // figure measured is the largest view on screen (the hero, or Pocket's small indicator when the hero is away).
  lookAt(x, y, type) {
    if (!this.engine.alive || !Number.isFinite(x) || !Number.isFinite(y)) return;
    if (this.behaviour?.gaze === 'ask') return;   // one gaze arbiter: the ask box wins over the pointer while typing
    const now = performance.now();
    if (!this.rect || now - this.rectAt > 400) {
      let best = null;
      for (const v of this.views) {
        const r = v.getBoundingClientRect();
        if (r.width && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth && (!best || r.width > best.width)) best = r;
      }
      this.rect = best; this.rectAt = now;
    }
    const r = this.rect;
    if (!r) return;
    const dx = x - (r.left + r.width / 2), dy = y - (r.top + r.height / 2), m = Math.hypot(dx, dy);
    const reach = Math.min(1, m / Math.max(80, r.width));
    this.engine.look(m ? (dx / m) * reach : 0, m ? (dy / m) * reach : 0, type === 'touch' ? 1.6 : 6);
  }

  // Real voice activity from Lane V's page (event contract: docs/presence/VOICE_INTEGRATION.md).
  voice(d) {
    const now = Date.now(), prev = this.local.voice;
    if (this.living.voiceDelivery && (!d.speaking || d.interrupted || d.output_muted)) this.living.cancelDelivery();
    const v = { mic_capturing: d.mic_capturing === true, speaking: d.speaking === true, output_muted: d.output_muted === true,
      mode: ['voice_text', 'voice_in_text_out', 'text_only'].includes(d.mode) ? d.mode : 'voice_text',
      level: Number.isFinite(d.level) ? Math.max(0, Math.min(1, d.level)) : null, at: now,
      micSince: prev?.mic_capturing ? prev.micSince : now, speakingSince: prev?.speaking ? prev.speakingSince : now,
      interruptedAt: prev?.interruptedAt ?? 0, interruptedSrc: prev?.interruptedSrc ?? null };
    // Only a real barge-in or stop is an interruption (T2-05): the voice client says so (`interrupted: true` or
    // `interrupted_at`), or the server state carries it (hub interrupted_at -> user_interruption). Speech that
    // simply ended while the mic stays on is a finished reply, not an interruption.
    const src = Number.isFinite(d.interrupted_at) && d.interrupted_at > 0 ? d.interrupted_at : null;
    if (d.interrupted === true || (src !== null && src !== v.interruptedSrc)) { v.interruptedAt = now; v.interruptedSrc = src; }
    const changed = !prev || ['mic_capturing', 'speaking', 'output_muted', 'mode'].some((k) => prev[k] !== v[k]);
    this.local.voice = v;
    this.engine.level = this.intent?.audio ? (v.mode === 'text_only' || (this.intent.audio === 'output' && v.output_muted) ? null : v.level) : null;
    if (changed) {
      this.request();
      if (v.interruptedAt === now) setTimeout(() => this.request(), INTERRUPT_MS + 50);
    } else if (this.engine.level !== null) this.player.start();
  }

  // What the ask box tells the page (ask.mjs nsf:ask: transitions only, { kind } or { kind, taskId }). A run of typing
  // is kept as two times (its start, and its end with why); sent, accepted, refused and unsent as records, each one
  // event (events.mjs). The page's behaviour clock is performance.now (a wall clock set back would hold gestures).
  askEvent(d) {
    const a = this.ask, now = performance.now(), kind = d.kind;
    const typing = a.typingSince > a.stoppedAt;
    if (kind === 'typing') {
      if (!typing) { a.typingSince = now; a.dir = null; }
    } else if (kind === 'stopped' || kind === 'sent') {
      if (typing) { a.stoppedAt = now; a.stopWhy = kind === 'sent' ? 'the person sent the question' : 'the ask box said the typing stopped (no change for a moment, emptied or left)'; }
    }
    if (ASK_RECORDS.includes(kind)) {
      a.log.push({ seq: ++a.seq, kind, taskId: typeof d.taskId === 'string' && d.taskId.length <= 200 ? d.taskId : null });
      if (a.log.length > 16) a.log.shift();
    }
    if (kind === 'typing' || kind === 'stopped' || ASK_RECORDS.includes(kind)) this.request();
  }

  // The direction from the figure to the ask box (found by its class on this page), measured once per run of typing
  // (a layout read, as lookAt's).
  askDirection() {
    const a = this.ask;
    if (a.dir !== null && a.dir !== undefined) return a.dir;
    a.dir = false;
    const form = document.querySelector('.ask-composer');   // the composer (living S1: a div round the pill's form)
    const box = form ? form.getBoundingClientRect() : null;
    let fig = null;
    for (const v of this.views) {
      const r = v.getBoundingClientRect();
      if (r.width && (!fig || r.width > fig.width)) fig = r;
    }
    if (!box || !fig || !box.width) return a.dir;
    const dx = box.left + box.width / 2 - (fig.left + fig.width / 2), dy = box.top + box.height / 2 - (fig.top + fig.height / 2);
    const m = Math.hypot(dx, dy);
    if (m > 1) a.dir = { x: dx / m, y: dy / m };
    return a.dir;
  }

  // The behaviour engine's step, at the end of every commit: this moment's reading, the events since the last one,
  // the director's choice, and what the performer does with it.
  behave(intent) {
    const now = performance.now();
    const reading = readingOf({ seq: ++this.seq, epoch: this.channel?.epoch ?? 0, connection: this.local.connection,
      intent, server: this.server, ask: this.ask, voice: this.local.voice, now });
    const { events, memory } = eventsBetween(this.reading, reading, this.memory);
    this.reading = reading;
    this.memory = memory;
    const { state, behaviour } = direct(this.direction, { reading, events, dim: this.engine.dim, now });
    this.direction = state;
    this.behaviour = behaviour;
    if (events.length) this.events = events;
    this.living.feel(intent, { evidence: this.server?.evidence ?? null, typing: reading.typing.active, scene: this.scene, activities: this.server?.activities ?? null });
    this.living.events(events);
    const dir = behaviour.posture === 'lean-in' ? this.askDirection() : null;
    this.performer.setPosture(dir ? 'lean-in' : 'upright', dir);
    if (behaviour.gaze === 'ask') this.engine.release();
    if (behaviour.gesture) {
      this.performer.play(behaviour.gesture.name);
      this.played.push({ name: behaviour.gesture.name, event: behaviour.gesture.event, key: behaviour.gesture.key,
        evidence: behaviour.gesture.evidence, at: now });
      if (this.played.length > 20) this.played.shift();
    }
  }

  // Coalesce requests: commit now, or at the end of the current gap (latest state wins).
  request(force = false) {
    if (force) this.forceNext = true;
    if (this.commitTimer) return;
    const wait = Math.max(0, this.lastCommit + COMMIT_GAP_MS - performance.now());
    this.commitTimer = setTimeout(() => { this.commitTimer = 0; this.commit(); }, wait);
  }

  commit() {
    this.lastCommit = performance.now();
    const intent = interpret(this.server, this.local, Date.now());
    this.smoothed += ((intent.intensity ?? 0) - this.smoothed) * 0.5;
    this.intent = intent;
    this.applyEnergy();
    const v = this.local.voice;
    this.engine.level = intent.audio && v && v.mode !== 'text_only' && !(intent.audio === 'output' && v.output_muted) ? v.level : null;
    const spec = this.prefs.modelDoodles && this.allowModel ? this.specs.get(intent.concept)?.spec ?? null : null;
    const sig = planKey(intent, this.size, spec);
    if (sig !== this.sig || this.forceNext) {
      this.forceNext = false;
      this.sig = sig;
      const scene = plan(intent, { size: this.size, spec });
      this.scene = scene;
      this.transitions++;
      const t = performance.now() / 1000;
      this.engine.setScene(scene, { t, instant: !this.scene0 });
      this.engine.eyeLimit = eyeLimiter(scene);   // the eyes' whole travel within the eye rule (behavior.mjs)
      this.scene0 = true;
      this.root.dataset.concept = scene.concept;
      this.root.dataset.tier = scene.tier;
      this.player.start();
      this.maybeAskModel(intent, scene);
    } else this.player.start();
    // a real stage transition of the task being shown sends one wave round the outline and brightens the light
    const step = intent.step ? `${intent.taskId ?? ''}#${intent.step.index}/${intent.step.of}` : null;
    if (step && this.lastStep && step !== this.lastStep && step.split('#')[0] === this.lastStep.split('#')[0]) this.engine.pulse();
    this.lastStep = step;
    // disconnected, signed out or not yet known: a faint breath and a low light, and no attention (nothing to claim)
    this.engine.dim = intent.concept === 'disconnected' || !!intent.unknown;
    // the facts first (the word, the name, the live region), then the expression: a gesture never delays or changes them
    this.root.dataset.activity = intent.activity;
    this.word.textContent = intent.short;
    this.name.textContent = agentText('{Agent}: ') + intent.short + '. Show details';
    const said = urgency(intent, this.asked ?? null);
    this.asked = said.key;
    this.announcer.say(intent.text, { assertive: said.assertive });
    this.behave(intent);
    if (this.expanded) this.renderPanel();
  }

  async maybeAskModel(intent, scene) {
    if (!this.allowModel || !this.prefs.modelDoodles || !this.channel?.requestScene) return;
    if (scene.tier !== 'B' || scene.template || this.specs.has(intent.concept)) return;
    this.specs.set(intent.concept, { pending: true });
    const reply = await this.channel.requestScene(intent.concept).catch(() => null);
    const ok = reply?.status === 'ok' && validateSpec(reply.spec).length === 0;
    this.specs.set(intent.concept, ok ? { spec: reply.spec } : { failed: reply?.status ?? 'error' });
    if (ok && this.intent?.concept === intent.concept) this.request(true);
  }

  renderPanel() {
    const i = this.intent;
    if (!i) return;
    this.statusText.textContent = i.text;
    const rows = [['Activity', i.short], ['Source', i.subsystem ? i.subsystem.replace('_', ' ') : i.unknown ? 'not connected yet' : '—'],
      ['Progress', i.step ? `stage ${i.step.index} of ${i.step.of} (no percentage is known)` : 'not measured'],
      ['Intensity', i.intensity >= 0.6 ? 'high' : i.intensity >= 0.25 ? 'moderate' : 'low'],
      ['Conditions', i.condition.length ? i.condition.join(', ').replaceAll('_', ' ') : 'healthy'],
      ...(!this.living.on ? [['Composition', `${this.scene?.concept ?? '—'} (tier ${this.scene?.tier ?? '—'})`]] : (({ shape, expression, moves }) => [['Shape', shape], ['Expression', expression], ['Moved by', moves], ['Shows', this.living.showing()]])(this.living.account())),
      // the motion list: the last gesture by what it does, and the event that caused it (behavior.mjs, events.mjs)
      ['Last gesture', this.played.length
        ? PLAIN[this.played.at(-1).event] ?? 'none yet' : 'none yet']];
    // the owner's quiet switch (ADR-050), only while it is on
    if (i.sources?.background === 'quiet') rows.splice(4, 0, ['Background work', 'quiet: nothing runs unless you ask']);
    this.facts.replaceChildren(...rows.flatMap(([k, v]) => [el('dt', {}, k), el('dd', {}, v)]));
  }

  stats() {
    return { transitions: this.transitions, concept: this.scene?.concept, tier: this.scene?.tier, activity: this.intent?.activity,
      level: this.engine.level, reduced: this.engine.reduced, motion: this.engine.budget.mode, energy: this.engine.energy, maxSpeed: this.engine.maxSpeed,
      requests: this.channel?.requests ?? 0, connection: this.local.connection, ...this.player.stats,
      intervals: undefined, scriptMs: undefined, paths: this.svg.querySelectorAll('.pc-figure path').length, things: this.svg.querySelectorAll('.pc-things path').length };
  }

  destroy() {
    this.channel?.stop();
    this.unshare(); this.unmove();
    this.player.stop();
    this.announcer.dispose();
    clearTimeout(this.commitTimer);
    this.performer.stop();
    removeEventListener('pagehide', this.onLeave);
    removeEventListener('nsf:forget', this.onForget);
    removeEventListener('resize', this.onResize);
    removeEventListener('nsf:voice', this.onVoice);
    removeEventListener('nsf:ask', this.onAsk);
    document.removeEventListener('input', this.onInput, true);
    document.removeEventListener('pointerdown', this.onInteract, true);
    document.removeEventListener('keydown', this.onInteract, true);
    document.removeEventListener('visibilitychange', this.onVisibility);
    removeEventListener('pointermove', this.onPointer);
    removeEventListener('pointerdown', this.onPointer);
    document.removeEventListener('pointerout', this.onPointerOut);
    removeEventListener('scroll', this.onScroll, { capture: true });
    removeEventListener('focus', this.onFocus);
    removeEventListener('blur', this.onBlur);
    this.io?.disconnect(); this.ro?.disconnect(); this.panelIo?.disconnect(); this.toggleRo?.disconnect();
    this.host.replaceChildren();
  }
}

// Read-only hooks for the e2e tests and PERFORMANCE_RESULTS.md (frame pacing samples, counters); no setters.
export function expose(presence) {
  window.__nsfPresence = {
    stats: () => presence.stats(),
    frames: () => ({ intervals: presence.player.stats.intervals.slice(), scriptMs: presence.player.stats.scriptMs.slice() }),
    intent: () => JSON.parse(JSON.stringify(presence.intent)),
    scene: () => ({ concept: presence.scene?.concept, tier: presence.scene?.tier, fallbackReason: presence.scene?.fallbackReason ?? null, blend: presence.scene?.blend ?? null }),
    // the engine's rig (each channel's value and target), each slot's role, and how many slots wait for their start
    motion: () => ({ rig: presence.engine.rigState(), roles: Object.fromEntries([...presence.engine.slots].map(([n, s]) => [n, s.role])),
      eyes: [presence.engine.eyeShownX ?? 0, presence.engine.eyeShownY ?? 0], eyeLimited: typeof presence.engine.eyeLimit === 'function',
      waiting: [...presence.engine.slots.values()].filter((s) => s.pending).length }),
    slots: () => Object.fromEntries([...presence.engine.slots].map(([n, s]) => [n, s.pos ? { points: Array.from(presence.engine.view(s)), closed: !!s.closed } : null])),
    // the living body: what moves it, what it expresses, how it is doing (living.mjs)
    living: () => JSON.parse(JSON.stringify({ ...presence.living.stats(), deliberate: presence.living.deliberate })),
    // the behaviour engine: the director's last output, the last events with their evidence, the gestures played
    behaviour: () => JSON.parse(JSON.stringify({ behaviour: presence.behaviour, events: presence.events ?? [],
      played: presence.played, reading: presence.reading })),
  };
}
