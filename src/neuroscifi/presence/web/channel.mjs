// State adapter: exactly one channel per page (docs/presence/PRESENCE_CORTEX_ARCHITECTURE.md §Channel).
// Console: a long-poll (GET /api/presence?since=&wait=20) — one request open at a time, answered as soon as the
// state changes. Pocket: a conditional POST /api/presence {"since"} every 2 s while something runs, 10 s when idle.
// Both can ask how the entity may express one task (POST /api/presence/expression; Pocket: its family's tasks only).
// Both stop while the page is hidden and back off on errors. Status: connecting | ok | disconnected | retrying | locked:
// `retrying` only while a request after a failure is in flight; between attempts the status is `disconnected`.
// `epoch` counts the first replies after a start or a return to the page (a restart, a hidden tab shown again): the
// reply that opens an epoch is a baseline for the entity's events (events.mjs), never an event itself. The first
// request of an epoch and every retry ask to be answered at once (the console's long-poll with wait=0), so the reply
// says what holds now rather than waiting up to 20 s for a change.
// Order (V1 P-c): the server numbers each reading (aggregator.py `seq`: rising, the same number for the same reading);
// a reading numbered below the last one applied is stale and an equal one a duplicate: both are dropped here, so the
// page never draws them and no event fires for them (a reading without a number, from an older server, is applied).
// Pocket polls at the fast pace for FAST_AFTER_SEND_MS after its ask box says a question was sent or accepted
// (nsf:ask, ask.mjs), and such a send ends an idle wait at once, so a task that finishes between two idle polls is
// not missed (the server shows a finish for 8 s, aggregator.py FINISHED_WINDOW, and the idle pace is 10 s).

export const FAST_AFTER_SEND_MS = 30000;

class Channel {
  constructor({ token, onState, onStatus }) {
    this.token = token;
    this.onState = onState;
    this.onStatus = onStatus;
    this.version = null;
    this.running = false;
    this.abort = null;
    this.status = 'connecting';
    this.requests = 0;
    this.backoff = 1000;
    this.epoch = 0;          // +1 at the first reply (or failure) after start() or a return from a hidden page
    this.fresh = false;      // the next reply opens a new epoch
    this.failed = false;     // the last request failed: the next one is a retry
    this.reached = false;    // a reply ever came: until then, the first reply is a baseline too (a page never connected)
    this.seq = null;         // the number of the last reading applied (kept across a stop: numbers only rise)
    this.dropped = 0;        // readings dropped as stale or duplicated
    this.wake = null;        // ends the current wait between requests
    this.onVisibility = () => { if (document.hidden) this.pause(); else this.resume(); };
  }

  setStatus(status) { if (status !== this.status) { this.status = status; this.onStatus?.(status); } }

  start() {
    if (this.running) return;
    this.running = true;
    document.addEventListener('visibilitychange', this.onVisibility);
    if (!document.hidden) this.resume();
  }

  // a stopped channel forgets the version it last saw: the first request after start() asks for the whole state, which
  // the server answers at once (the console's long-poll would otherwise hold an unchanged state for up to 20 s, and the
  // status would stay what it was before the stop, e.g. "locked", until then)
  stop() {
    this.running = false;
    document.removeEventListener('visibilitychange', this.onVisibility);
    this.pause();
    this.version = null;
  }

  pause() { this.abort?.abort(); this.abort = null; }

  resume() {
    if (!this.running || this.abort || document.hidden) return;
    this.fresh = true;
    const ctl = new AbortController();
    this.abort = ctl;
    this.loop(ctl.signal).finally(() => { if (this.abort === ctl) this.abort = null; });
  }

  async loop(signal) {
    while (!signal.aborted && this.running) {
      const token = this.token();
      if (!token) { this.setStatus('locked'); return; }
      let delay = 0;
      if (this.failed) this.setStatus('retrying');
      try {
        const body = await this.request(token, signal);
        this.requests++;
        this.backoff = 1000;
        this.failed = false;
        if (this.fresh || !this.reached) { this.fresh = false; this.epoch++; }
        this.reached = true;
        this.setStatus('ok');
        this.take(body);
        delay = this.pace(body);
      } catch (error) {
        if (signal.aborted) return;
        if (this.fresh) { this.fresh = false; this.epoch++; }
        if (error.status === 403) { this.failed = false; this.setStatus('locked'); return; }
        this.failed = true;
        this.setStatus('disconnected');
        delay = this.backoff;
        this.backoff = Math.min(30000, this.backoff * 2);
      }
      if (delay) await this.nap(delay, signal);
    }
  }

  // a reply's state handed to the page, unless it is unchanged, stale or a duplicate (above); true when handed on
  take(body) {
    if (!body || body.unchanged || !body.version) return false;
    const seq = Number.isSafeInteger(body.seq) ? body.seq : null;
    if (seq !== null && this.seq !== null && seq <= this.seq) { this.dropped++; return false; }
    if (seq !== null) this.seq = seq;
    this.version = body.version;
    this.onState(body);
    return true;
  }

  nap(ms, signal) {
    return new Promise((resolve) => {
      // Day 1 (OPS-08): the stop's listener goes with the nap; `once` alone removes it only when the stop comes
      const done = () => { clearTimeout(id); signal?.removeEventListener?.('abort', done); if (this.wake === done) this.wake = null; resolve(); };
      const id = setTimeout(done, ms);
      this.wake = done;
      signal?.addEventListener('abort', done, { once: true });
    });
  }
}

// A question about the entity's expression to this page's own server; null on failure.
async function post(path, token, body) {
  if (!token) return null;
  try {
    const response = await fetch(path, { method: 'POST', cache: 'no-store', credentials: 'omit',
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    return response.ok ? await response.json() : null;
  } catch { return null; }
}
// How it may express one task (presence/expression.py): the server reads the question itself.
const postExpression = (token, taskId, moment, deliberate) => post('/api/presence/expression', token, { task_id: taskId, moment, deliberate });
// What the words on the screen are about (presence/meaning.py): { texts } or { text, ideas }, as living.mjs asks.
const postMeaning = (token, body) => post('/api/presence/meaning', token, body);

export class ConsoleChannel extends Channel {
  constructor(options) { super(options); this.wait = options.wait ?? 20; }

  async request(token, signal) {
    const q = new URLSearchParams({ wait: String(this.version && !this.fresh && !this.failed ? this.wait : 0) });
    if (this.version) q.set('since', this.version);
    const response = await fetch(`/api/presence?${q}`, { headers: { Authorization: `Bearer ${token}` }, cache: 'no-store',
      credentials: 'omit', signal });
    if (!response.ok) throw Object.assign(new Error(`presence ${response.status}`), { status: response.status });
    return response.json();
  }

  pace() { return 0; }   // the server holds the request until something changes

  requestExpression(taskId, moment, deliberate) { return postExpression(this.token(), taskId, moment, deliberate); }

  requestMeaning(body) { return postMeaning(this.token(), body); }

  async requestScene(concept) {
    const token = this.token();
    if (!token) return null;
    const response = await fetch('/api/presence/scene', { method: 'POST', cache: 'no-store', credentials: 'omit',
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ concept }) });
    return response.ok ? response.json() : null;
  }
}

export class PocketChannel extends Channel {
  constructor(options) {
    super(options);
    this.busyMs = options.busyMs ?? 2000;
    this.idleMs = options.idleMs ?? 10000;
    this.idle = true;
    this.now = options.now ?? (() => Date.now());
    this.fastUntil = 0;
    this.onAsk = (e) => { if (['sent', 'accepted'].includes(e?.detail?.kind)) this.hurry(); };
  }

  start() {
    if (!this.running) globalThis.addEventListener?.('nsf:ask', this.onAsk);
    super.start();
  }

  stop() {
    globalThis.removeEventListener?.('nsf:ask', this.onAsk);
    super.stop();
  }

  // a question was sent: the fast pace for the window, and the current wait ends now
  hurry() {
    this.fastUntil = this.now() + FAST_AFTER_SEND_MS;
    this.wake?.();
  }

  async request(token, signal) {
    const response = await fetch('/api/presence', { method: 'POST', cache: 'no-store', credentials: 'omit', signal,
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify(this.version ? { since: this.version } : {}) });
    if (!response.ok) throw Object.assign(new Error(`presence ${response.status}`), { status: response.status });
    return response.json();
  }

  take(body) {
    const taken = super.take(body);
    if (taken) this.idle = ['idle', 'resting'].includes(body.primary?.activity);
    return taken;
  }

  requestExpression(taskId, moment, deliberate) { return postExpression(this.token(), taskId, moment, deliberate); }

  requestMeaning(body) { return postMeaning(this.token(), body); }

  pace() { return this.idle && this.now() >= this.fastUntil ? this.idleMs : this.busyMs; }
}
