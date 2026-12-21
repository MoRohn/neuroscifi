// NeuroSciFi Voice Cortex browser client (console and Pocket).
//
// Capture: getUserMedia (echo cancellation on) -> AudioWorklet (16 kHz PCM16 frames + RMS) -> energy VAD with an
// adaptive noise floor -> utterance chunks uploaded to the server (16 kHz PCM, <= 64 KiB each). Nothing is uploaded
// before an utterance is confirmed (MIN_SPEECH_MS of voiced audio), and nothing at all while the mic is off: mic off
// stops every MediaStreamTrack (the browser's capture indicator goes out) and releases the server-side lease.
// Playback: each reply arrives as sentences; sentence n+1 is fetched while n plays (WebAudio, gain = volume).
// Barge-in (vad.mjs): while speaking, user speech above the barge threshold for BARGE_MS stops playback at once on the
// client (no round trip), then the server is told; shorter or quieter speech is an overlap/backchannel and does
// not interrupt. Presence contract: window "nsf:voice" CustomEvent {mic_capturing, speaking, output_muted, mode,
// level, interrupted?} on every change and at LEVEL_HZ while capturing or speaking; level = RMS 0..1 from an
// AnalyserNode (mic while listening, output while speaking); interrupted: true once, when a barge-in or stop cut a
// playing reply (the same moment the server is told). "nsf:voice" never carries words.
// Words (docs/voice/STREAMING_AND_TRANSCRIPTS.md §7), events of this client only (voice-talk.mjs hands them to the
// page that mounted the control; nothing here stores or logs them):
//   "heard"  {utterance, text, settled, final}: what the person said, as it is recognised. Provisional readings come
//            from the chunk's answer and the `transcript` event, whichever is first, in reading order (an older
//            reading never after a newer one, nothing after the final); `settled` is the leading words two
//            consecutive readings agreed on (local agreement: they stay), `text` all of it. The final text replaces
//            everything (settled = text). An utterance cancelled (mic off), refused or dropped (too short, noise,
//            recognition failed) that showed words is withdrawn once: text "" and final true.
//   "spoken" {turn, n, text, at, duration, task, utterance}: sentence n of a spoken reply, when its audio starts (at:
//            performance.now() ms; duration: ms; task: the id of the research task the reply is about, or null;
//            utterance: the id of the utterance the reply answers, or null).
//            None for a sentence stopped before it began.

import { VAD, vadStep } from "./vad.mjs";

export const MODES = ["voice_text", "voice_in_text_out", "text_only"];
// What every capture asks the browser for (the voice session and the Voice check use the same processing).
export const CAPTURE = Object.freeze({ echoCancellation: true, noiseSuppression: true, autoGainControl: true,
                                       channelCount: 1 });
const CHUNK_MS = 500;
const CHUNK_RETRY_MS = 200;   // pause before the one retry of an audio chunk whose upload failed
const { END_SILENCE_MS, PREROLL_MS, FRAME_MS } = VAD;   // VAD thresholds and timings: vad.mjs
const LEVEL_HZ = 15;
const RENEW_MS = 5000;
// The attention chip of the shared shell (presence/web/shell.mjs, PRESENCE_ARCHITECTURE §6.3) hears every start and stop
// of a capture: window "nsf:capture" {source, kind, on}, sent when the microphone starts and when it stops (switched
// off, the page hidden or left, or every track ended by itself).
export function sendCapture(source, on) {
  globalThis.window?.dispatchEvent(new CustomEvent("nsf:capture", { detail: { source, kind: "microphone", on } }));
}
export const ASR_DOWN = "Speech recognition is unavailable, so the microphone is off. Type instead; text works without voice services.";
// Day 1 package 6 (I5, DAY1-M05): speech recognition was never set up on this machine (engines.py not_configured)
export const NOT_SET_UP = "Voice is not set up on your machine yet. Typing works.";
const NO_LEASE = "The voice service did not answer, so the microphone stays off.";
const DEVICE_ENDED = "The microphone stopped: the browser or the device ended the capture.";
const TIMED_OUT = Symbol("timed out");
const HEARD_KEPT = 16;   // utterances whose "heard" state is kept (a late reading of an older one is still dropped)

// Local agreement of two consecutive readings: the leading words they share, compared without case or punctuation.
const plain = (w) => w.toLowerCase().replace(/[^\p{L}\p{N}']/gu, "");
export function agree(st, text) {
  const words = String(text || "").split(/\s+/).filter(Boolean);
  let k = 0;
  while (k < words.length && k < st.prev.length && plain(words[k]) === plain(st.prev[k])) k++;
  if (k > st.settled.length) st.settled = words.slice(0, k);
  // a settled word never goes; one the newest reading agrees with takes that reading's form (its punctuation)
  st.settled = st.settled.map((w, i) => (i < words.length && plain(words[i]) === plain(w) ? words[i] : w));
  st.prev = words;
  return { settled: st.settled.join(" "), text: st.settled.concat(words.slice(st.settled.length)).join(" ") };
}
const CANCELLED = Symbol("cancelled");

// ---- transports -----------------------------------------------------------------------------------------------

export function consoleTransport(token) {
  const auth = { Authorization: `Bearer ${token}` };
  async function call(op, body, method) {
    const get = method === "GET";
    const url = `/api/voice/${op}` + (get && body ? "?" + new URLSearchParams(body).toString() : "");
    const res = await fetch(url, {
      method: method || "POST", headers: get ? auth : { ...auth, "Content-Type": "application/json" },
      body: get ? undefined : JSON.stringify(body || {}), cache: "no-store",
    });
    return res;
  }
  return {
    kind: "console",
    async json(op, body, method) {
      const res = await call(op, body, method);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw Object.assign(new Error(data.error || `HTTP ${res.status}`), { status: res.status });
      return data;
    },
    get(op, query) { return this.json(op, query, "GET"); },
    post(op, body) { return this.json(op, body, "POST"); },
    async speech(q) { return this.bin("speech", q); },
    async bin(op, q) {
      const res = await call(op, q, "GET");
      if (!res.ok) throw Object.assign(new Error(`${op} HTTP ${res.status}`), { status: res.status });
      return res.arrayBuffer();
    },
    async audio(headers, pcm) { return this.upload("audio", headers, pcm); },
    async upload(op, headers, pcm) {
      const res = await fetch(`/api/voice/${op}`, {
        method: "POST", body: pcm, cache: "no-store",
        headers: { ...auth, "Content-Type": "audio/L16; rate=16000", ...headers },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw Object.assign(new Error(data.error || `HTTP ${res.status}`), { status: res.status });
      return data;
    },
  };
}

export function pocketTransport(getKey) {
  async function call(op, init) {
    return fetch(`/api/voice_${op}`, { method: "POST", cache: "no-store", ...init });
  }
  const headers = () => ({ Authorization: `Bearer ${getKey()}` });
  return {
    kind: "pocket",
    async post(op, body) {
      const res = await call(op, { headers: { ...headers(), "Content-Type": "application/json" },
                                   body: JSON.stringify(body || {}) });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw Object.assign(new Error(data.error || `HTTP ${res.status}`), { status: res.status });
      return data;
    },
    get(op, query) { return this.post(op, query || {}); },
    async speech(q) { return this.bin("speech", q); },
    async bin(op, q) {
      const res = await call(op, { headers: { ...headers(), "Content-Type": "application/json" },
                                   body: JSON.stringify(q) });
      if (!res.ok) throw Object.assign(new Error(`${op} HTTP ${res.status}`), { status: res.status });
      return res.arrayBuffer();
    },
    async audio(h, pcm) { return this.upload("audio", h, pcm); },
    async upload(op, h, pcm) {
      const res = await call(op, { headers: { ...headers(), "Content-Type": "audio/L16; rate=16000", ...h },
                                   body: pcm });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw Object.assign(new Error(data.error || `HTTP ${res.status}`), { status: res.status });
      return data;
    },
  };
}

function rid(n = 12) {
  const a = new Uint8Array(n);
  crypto.getRandomValues(a);
  return Array.from(a, (b) => (b % 36).toString(36)).join("");
}

function rmsOf(analyser, buf) {
  analyser.getFloatTimeDomainData(buf);
  let s = 0;
  for (let i = 0; i < buf.length; i++) s += buf[i] * buf[i];
  return Math.min(1, Math.sqrt(s / buf.length));
}

// ---- the client ---------------------------------------------------------------------------------------------------

export class VoiceClient extends EventTarget {
  constructor(transport, { deviceId, storage, pauseInBackground } = {}) {
    super();
    this.t = transport;
    this.storage = storage || null;
    this.device = deviceId || this._stored("nsf.voice.device") || rid();
    this._store("nsf.voice.device", this.device);
    this.session = null;
    this.mode = "text_only";
    this.consented = false;
    this.micOn = false;
    this.outputMuted = this._stored("nsf.voice.muted") === "1";
    this.volume = Number(this._stored("nsf.voice.volume") || "0.9");
    this.inputDevice = this._stored("nsf.voice.input") || "";
    // What the panel and the compact control (voice-talk.mjs) both read, so they show the same truth: a start in
    // flight (the lease, the browser's permission prompt), consent given in this page and this session (the dialog's
    // "Allow microphone" or a capture started here), speech recognition and speech output available (the panel's
    // status read; null until known), the browser's refusal of the microphone and the guided voice check capturing
    // (voice-check.mjs). Changes are told with "state" only (changed()), never with "nsf:voice" or "nsf:capture".
    this.starting = false;
    this.consentedHere = false;
    this.voiceIn = null;
    this.voiceOut = null;
    this.notSetUp = false;      // speech recognition is not set up on this machine (the panel's status read)
    this.blocked = false;
    this.checking = false;
    this.pauseInBackground = pauseInBackground === true;   // Pocket: never go live on a hidden page
    this.leaseWaitMs = RENEW_MS;   // a lease request unanswered for one renewal period has failed
    this._gen = 0;                 // the start in flight; micOff() moves it on, which cancels that start
    this._startLease = false;      // the start in flight holds the lease
    this.speaking = false;
    this.userSpeaking = false;
    this.since = 0;
    this.pending = null;
    this.stats = { audioRequests: 0, audioBytes: 0, audioRetries: 0, utterances: 0, bargeIns: 0, overlaps: 0 };
    this.metrics = { turns: [], bargeIns: [], replies: [] };   // measured timings (performance.now() ms), read by tests and the UI
    this.vad = { floor: VAD.FLOOR_INIT, voiced: 0, silent: 0, active: false, confirmed: false, frames: [], pre: [],
                 utt: null, seq: 0, sent: 0, startedAt: 0, lastSend: 0, barge: false, onset: 0 };
    this.queue = Promise.resolve();
    this.playback = { turn: null, n: 0, sources: [], nextStart: 0, playing: 0, fetching: false };
    this._level = 0;
    this._polling = false;
    this._heard = new Map();   // utterance -> {n: newest reading shown, settled, prev, shown, done}
  }

  _stored(k) { try { return this.storage ? this.storage.getItem(k) : null; } catch { return null; } }
  _store(k, v) { try { if (this.storage) this.storage.setItem(k, v); } catch { /* private mode */ } }

  emit(type, detail) { this.dispatchEvent(new CustomEvent(type, { detail })); }

  presence(extra) {
    const detail = { mic_capturing: this.micOn, speaking: this.speaking && !this.outputMuted,
                     output_muted: this.outputMuted, mode: this.mode, level: this._level, ...extra };
    window.dispatchEvent(new CustomEvent("nsf:voice", { detail }));
  }

  _report(extra) {   // tell the server (Presence aggregator) what this client is doing; on change only, debounced
    clearTimeout(this._reportTimer);
    this._reportTimer = setTimeout(() => {
      if (!this.session) return;
      this.t.post("client", { session: this.session, mic_capturing: this.micOn, speaking: this.speaking,
                               user_speaking: this.userSpeaking, output_muted: this.outputMuted }).catch(() => {});
    }, 80);
    this.presence(extra);
    this.emit("state", this.snapshot());
  }

  snapshot() {
    return { session: this.session, mode: this.mode, micOn: this.micOn, speaking: this.speaking,
             userSpeaking: this.userSpeaking, outputMuted: this.outputMuted, volume: this.volume,
             consented: this.consented, pending: this.pending, stats: { ...this.stats },
             // live: the microphone is on and a track still captures (a track that ended by itself is not a capture)
             live: this.micOn && this.tracksLive() > 0, starting: this.starting, consentedHere: this.consentedHere,
             voiceIn: this.voiceIn, voiceOut: this.voiceOut, notSetUp: this.notSetUp, blocked: this.blocked, checking: this.checking };
  }

  // the views read the state again; nothing is sent to the server or to the page's "nsf:voice" / "nsf:capture"
  changed() { this.emit("state", this.snapshot()); }

  // ---- audio graph ------------------------------------------------------------------------------------------
  _ensureContext() {
    if (this.ctx) return this.ctx;
    const AC = window.AudioContext || window.webkitAudioContext;
    this.ctx = new AC({ latencyHint: "interactive" });
    this.gain = this.ctx.createGain();
    this.gain.gain.value = this.outputMuted ? 0 : this.volume;
    this.outAnalyser = this.ctx.createAnalyser();
    this.outAnalyser.fftSize = 1024;
    this.gain.connect(this.outAnalyser);
    this.outAnalyser.connect(this.ctx.destination);
    this._buf = new Float32Array(1024);
    return this.ctx;
  }

  _levelLoop() {
    if (this._levelTimer) return;
    this._levelTimer = setInterval(() => {
      if (!this.micOn && !this.speaking) {
        clearInterval(this._levelTimer);
        this._levelTimer = null;
        this._level = 0;
        this.presence();
        return;
      }
      if (this.speaking && this.outAnalyser) this._level = rmsOf(this.outAnalyser, this._buf);
      else if (this.micAnalyser) this._level = rmsOf(this.micAnalyser, this._buf);
      this.presence();
      this.emit("level", this._level);
    }, 1000 / LEVEL_HZ);
  }

  // ---- session ----------------------------------------------------------------------------------------------------
  async start(mode) {
    const s = await this.t.post("session", { action: "start", device: this.device, ...(mode ? { mode } : {}) });
    this.session = s.session;
    this.consentedHere = false;   // every new session asks again through the voice page first, whatever ended the old
    this.mode = s.mode;
    this.consented = s.consented;
    this.since = s.events_seq || 0;
    this.pending = s.pending;
    this._poll();
    this._report();
    return s;
  }

  async stop() {
    await this.micOff();
    this.stopSpeaking("stop");
    const sid = this.session;
    this.session = null;
    this.consentedHere = false;   // a new session asks again through the voice page first
    this._report();
    if (sid) await this.t.post("session", { action: "stop", session: sid }).catch(() => {});
  }

  async status(probe) {
    return this.t.get("status", { ...(this.session ? { session: this.session } : {}), ...(probe ? { probe: 1 } : {}) });
  }

  async consent(accept) {
    await this.t.post("consent", { session: this.session, accept });
    this.consented = accept;
    this.consentedHere = accept === true;
    if (!accept) await this.micOff();
    this._report();
  }

  async setMode(mode) {
    if (!MODES.includes(mode)) throw new Error("unknown mode");
    await this.t.post("mode", { session: this.session, mode });
    await this._applyMode(mode);
  }

  async _applyMode(mode) {
    this.mode = mode;
    if (mode === "text_only") await this.micOff();
    if (mode !== "voice_text") this.stopSpeaking("mode");
    this._report();
  }

  setMuted(muted) {
    this.outputMuted = !!muted;
    this._store("nsf.voice.muted", muted ? "1" : "0");
    if (this.gain) this.gain.gain.value = muted ? 0 : this.volume;
    if (muted) this.stopSpeaking("stop");
    this._report();
  }

  setVolume(v) {
    this.volume = Math.max(0, Math.min(1, Number(v)));
    this._store("nsf.voice.volume", String(this.volume));
    if (this.gain && !this.outputMuted) this.gain.gain.value = this.volume;
  }

  async inputs() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return [];
    const all = await navigator.mediaDevices.enumerateDevices();
    return all.filter((d) => d.kind === "audioinput").map((d, i) => ({ id: d.deviceId, label: d.label || `Microphone ${i + 1}` }));
  }

  async setInput(id) {
    this.inputDevice = id || "";
    this._store("nsf.voice.input", this.inputDevice);
    if (this.micOn) { await this.micOff(); await this.micOnNow(); }
  }

  // ---- microphone -------------------------------------------------------------------------------------------------
  // One capture at a time: while a start is in flight, the microphone is on or the guided voice check captures,
  // another start (a second tap, the panel and the compact control together) opens nothing. A start in flight is
  // cancelled by micOff() (switched off, the page hidden or left, consent withdrawn, the session ended): it then stops
  // any track it got and never goes live, so `starting` never stays true.
  async micOnNow(opts) {
    if (this.micOn || this.starting || this.checking) return;
    const gen = ++this._gen;
    this.starting = true;
    this._startLease = false;
    this.changed();
    try {
      await this._micOnNow(opts, gen);
    } finally {
      if (gen === this._gen) {   // not cancelled: micOff() already told the views
        this.starting = false;
        this._startLease = false;
        this.changed();
      }
    }
  }

  async _micOnNow({ handoff } = {}, gen = this._gen) {
    const stale = () => gen !== this._gen;
    if (!this.session) throw new Error("start a session first");
    if (this.mode === "text_only") throw new Error("text-only mode: switch to a voice mode first");
    if (!this.consented) throw Object.assign(new Error("consent required"), { code: "consent" });
    if (!window.isSecureContext || !navigator.mediaDevices) throw new Error("microphone needs a secure context (HTTPS)");
    const sid = this.session;
    const release = () => this.t.post("capture", { session: sid, action: "release" }).catch(() => {});
    const asked = this.t.post("capture", { session: sid, action: handoff ? "handoff" : "acquire",
                                           ...(handoff ? { confirm: handoff } : {}) });
    // a lease granted after this start gave up on it (timed out or cancelled) is given back, unless a newer capture
    // of this device holds or asks for it now
    const giveBackLate = () => asked.then((l) => { if (l && l.granted && !this.micOn && !this.starting) release(); }, () => {});
    let timer;
    let lease;
    try {
      lease = await Promise.race([asked, new Promise((_, no) => { timer = setTimeout(() => no(TIMED_OUT), this.leaseWaitMs); })]);
    } catch (err) {
      if (err !== TIMED_OUT) {
        if (stale()) return;   // a start the person already cancelled says nothing
        throw err;
      }
      giveBackLate();
      if (stale()) return;
      throw new Error(NO_LEASE);
    } finally {
      clearTimeout(timer);
    }
    if (stale()) { giveBackLate(); return; }
    if (!lease.granted) throw Object.assign(new Error(`The microphone is in use on ${lease.holder.label}`),
                                            { code: "busy", holder: lease.holder });
    this._startLease = true;   // from here a cancelling micOff() gives the lease back
    const ctx = this._ensureContext();
    await ctx.resume();
    if (stale()) return;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: {
        ...CAPTURE, ...(this.inputDevice ? { deviceId: { exact: this.inputDevice } } : {}) } });
    } catch (err) {
      if (stale()) return;
      this.blocked = Boolean(err && err.name === "NotAllowedError");
      this._startLease = false;
      await release();
      throw err;
    }
    // the browser answered: go live only if this start still stands (not cancelled, the same session, consent still
    // given, a Pocket page still shown); otherwise the tracks stop, the lease goes back and no "on" is sent
    const hidden = this.pauseInBackground && globalThis.document?.hidden === true;
    if (stale() || this.session !== sid || !this.consented || hidden) {
      for (const track of stream.getTracks()) track.stop();
      if (!stale()) { this._startLease = false; await release(); }
      return;
    }
    this.blocked = false;
    this.stream = stream;
    // the microphone is live from here: the shell's chip says so before anything else can fail, and any later
    // failure stops the tracks, gives the lease back and turns the chip off again
    sendCapture("voice", true);
    try {
      if (!this._workletLoaded) {
        await ctx.audioWorklet.addModule(new URL("./capture-worklet.mjs", import.meta.url));
        this._workletLoaded = true;
      }
      if (stale()) throw CANCELLED;   // cancelled while the worklet loaded: undone below, no error
      this.src = ctx.createMediaStreamSource(this.stream);
      this.micAnalyser = ctx.createAnalyser();
      this.micAnalyser.fftSize = 1024;
      this.node = new AudioWorkletNode(ctx, "nsf-capture");
      this.node.port.onmessage = (e) => this._frame(e.data);
      this.src.connect(this.micAnalyser);
      this.src.connect(this.node);
    } catch (err) {
      for (const track of stream.getTracks()) track.stop();
      if (this.stream === stream) {
        try { this.src?.disconnect(); } catch { /* gone */ }
        this.node = this.src = this.stream = this.micAnalyser = null;
      }
      if (!stale()) { this._startLease = false; await release(); }   // a cancelling micOff() gave it back already
      sendCapture("voice", false);
      if (stale()) return;
      throw err;
    }
    this.micOn = true;
    this.consentedHere = true;   // a capture started in this page, through today's consent check
    for (const track of stream.getTracks()) {
      // every track ended by itself (the device went away, the browser stopped it): the capture is over, so it ends
      // through micOff() and the switch, the indicator, "nsf:voice", "nsf:capture" and the lease all agree
      track.addEventListener("ended", () => {
        if (this.stream === stream && this.micOn && !this.tracksLive()) this.micOff(DEVICE_ENDED);
      });
    }
    this.vad = { ...this.vad, active: false, confirmed: false, frames: [], pre: [], voiced: 0, silent: 0 };
    this._renew = setInterval(() => this._renewLease(), RENEW_MS);
    this._levelLoop();
    this._report();
  }

  async micOff(reason) {
    const wasOn = this.micOn;
    const cancelled = this.starting;               // a start in flight is cancelled: it never goes live
    const heldLease = cancelled && this._startLease;
    if (cancelled) {
      this._gen += 1;
      this.starting = false;
      this._startLease = false;
    }
    this.micOn = false;
    if (wasOn) sendCapture("voice", false);
    if (this.vad.active && this.vad.confirmed && this.vad.utt) this._withdraw(this.vad.utt);   // no final will come
    this.userSpeaking = false;
    clearInterval(this._renew);
    if (this.node) { try { this.node.port.postMessage("stop"); this.node.disconnect(); } catch { /* gone */ } }
    if (this.src) { try { this.src.disconnect(); } catch { /* gone */ } }
    if (this.stream) for (const track of this.stream.getTracks()) track.stop();   // capture actually stops
    this.node = this.src = this.stream = this.micAnalyser = null;
    this.vad.active = false;
    this.vad.frames = [];
    this.vad.pre = [];
    if (cancelled) this.changed();
    if ((wasOn || heldLease) && this.session) {
      await this.t.post("capture", { session: this.session, action: "release" }).catch(() => {});
    }
    if (wasOn) { this._report(); if (reason) this.emit("notice", reason); }
  }

  tracksLive() {
    return this.stream ? this.stream.getTracks().filter((t) => t.readyState === "live").length : 0;
  }

  async _renewLease() {
    if (!this.micOn) return;
    try {
      const r = await this.t.post("capture", { session: this.session, action: "renew" });
      if (!r.granted) await this.micOff(`The microphone moved to ${r.holder && r.holder.label ? r.holder.label : "another device"}.`);
      else if (r.handoff_request && !(this.pending && this.pending.id === r.handoff_request.id)) {
        this.pending = { ...r.handoff_request, action: "handoff_grant" };   // another device asks: this holder decides
        this._report();
      }
    } catch (err) {
      if (err.status === 404) { this.consentedHere = false; await this.micOff("The voice session ended."); }
    }
  }

  async requestHandoff() {
    const r = await this.t.post("capture", { session: this.session, action: "request_handoff" });
    if (r.requested) {   // the microphone belongs to another principal: only its holder can hand it over
      this.emit("notice", "Asked the device that holds the microphone to hand it over; it moves here when that device allows it.");
      this._awaitHandoff();
      return null;
    }
    this.pending = r.confirm;
    this._report();
    return r.confirm;
  }

  async _awaitHandoff() {
    const sid = this.session;
    const deadline = Date.now() + 65000;
    this._handoffRefused = null;
    while (this.session === sid && !this.micOn && Date.now() < deadline) {
      await new Promise((ok) => setTimeout(ok, 2000));
      if (this._handoffRefused === sid) return;   // the holder refused: the server's notice already said so
      const st = await this.status().catch(() => null);
      if (st && st.capture && st.capture.this_device) { this.emit("handoff_granted", {}); return; }
    }
    if (this.session === sid && !this.micOn) this.emit("notice", "The other device did not hand over the microphone.");
  }

  // ---- VAD and upload -------------------------------------------------------------------------------------------------
  _frame({ pcm, rms }) {
    if (!this.micOn) return;   // a frame still in flight after mic off is dropped, never uploaded
    const v = this.vad;
    const now = performance.now();
    const playing = this.speaking && !this.outputMuted;
    const wasActive = v.active;
    const ev = vadStep(v, rms, playing, now, VAD);
    const chunk = new Int16Array(pcm);
    if (!wasActive) {
      v.pre.push(chunk);
      if (v.pre.length > PREROLL_MS / FRAME_MS) v.pre.shift();
      if (ev.start) {
        v.frames = v.pre.slice(); v.pre = [];
        this.userSpeaking = true;
        this._report();
      }
      return;
    }
    v.frames.push(chunk);
    if (ev.barge) {   // interruption: stop at once, tell the server afterwards
      const detected = performance.now();
      const stopped = this.stopSpeaking("barge_in");
      this.stats.bargeIns++;
      this.metrics.bargeIns.push({ onset: v.onset, detected, stopped, stop_ms: stopped - v.onset,
                                   after_detect_ms: stopped - detected });
    }
    if (ev.confirm) {
      v.utt = "u" + rid(10); v.seq = 0; v.sent = 0; v.startedAt = Date.now() / 1000; v.lastSend = now;
      this.stats.utterances++;
    }
    if (ev.end) {
      if (ev.overlap && this.speaking) {   // a short sound while speaking: backchannel/overlap, not an interruption
        this.stats.overlaps++;
        if (this.playback.turn) this.t.post("interrupt", { session: this.session, kind: "overlap" }).catch(() => {});
      }
      if (ev.confirmed) this._send(true, now - END_SILENCE_MS);
      v.frames = [];
      this.userSpeaking = false;
      this._report();
      return;
    }
    if (v.confirmed && now - v.lastSend >= CHUNK_MS) { v.lastSend = now; this._send(false); }
  }

  _send(final, speechEnd) {
    const v = this.vad;
    const frames = v.frames.slice(v.sent);
    v.sent = v.frames.length;
    const len = frames.reduce((n, f) => n + f.length, 0);
    const pcm = new Int16Array(len);
    let o = 0;
    for (const f of frames) { pcm.set(f, o); o += f.length; }
    const headers = { "X-NSF-Session": this.session, "X-NSF-Utterance": v.utt, "X-NSF-Seq": String(v.seq++),
                      "X-NSF-Final": final ? "1" : "0" };
    const utt = v.utt;
    const eou = final ? performance.now() : null;
    if (final) this.metrics.turns.push({ utterance: utt, eou, speech_end: speechEnd });
    this.queue = this.queue.then(async () => {
      if (!this.micOn && !final) return;   // never upload after mic off (a final chunk was captured while on)
      this.stats.audioRequests++;
      this.stats.audioBytes += pcm.byteLength;
      try {
        let r;
        try {
          r = await this.t.audio(headers, pcm.buffer);
        } catch (err) {
          // A dropped connection or a server error may have lost only the response: send the same chunk once more
          // (same sequence number; the hub acknowledges a repeat without adding it twice). A refusal is final.
          if (err.status && err.status < 500) throw err;
          this.stats.audioRetries++;
          await new Promise((ok) => setTimeout(ok, CHUNK_RETRY_MS));
          r = await this.t.audio(headers, pcm.buffer);
        }
        if (final) {
          const m = this.metrics.turns.find((x) => x.utterance === utt);
          if (m) { m.final_ack = performance.now(); m.transcript = r.text || ""; m.asr_ms = r.asr_ms; }
        }
        this.emit("upload", { utterance: utt, final, result: r });
        if (final) {
          if ((r.status === "final" || r.status === "busy") && r.text) this._heardFinal(utt, r.text);
          else if (r.status !== "duplicate") this._withdraw(utt);   // too short, noise, recognition failed
        } else if (r.text && Number.isInteger(r.reading)) this._heardReading(utt, r.text, r.reading);
        // the final recognition failed, or two readings of live text in a row: never capture for nothing. One failed
        // reading alone changes nothing: the next reading and the final recognition still come
        if ((r.status === "asr_failed" || (r.status === "provisional_failed" && !(r.failures < 2))) && this.micOn) await this.micOff(ASR_DOWN);
      } catch (err) {
        this._withdraw(utt);   // refused: this utterance goes no further
        this.emit("notice", `Audio not accepted: ${err.message}`);
        if (err.status === 409 && /hold the microphone|text-only|consent/.test(err.message)) await this.micOff();
      }
    });
  }

  // ---- what was heard (see the header) -------------------------------------------------------------------------------
  _heardState(utt) {
    let st = this._heard.get(utt);
    if (!st) {
      st = { n: 0, settled: [], prev: [], shown: false, done: false };
      this._heard.set(utt, st);
      if (this._heard.size > HEARD_KEPT) this._heard.delete(this._heard.keys().next().value);
    }
    return st;
  }

  _heardReading(utt, text, reading) {
    const st = this._heardState(utt);
    if (st.done || reading <= st.n) return;   // after the final, or older than what is shown
    st.n = reading;
    st.shown = true;
    this.emit("heard", { utterance: utt, ...agree(st, text), final: false });
  }

  _heardFinal(utt, text) {
    const st = this._heardState(utt);
    if (st.done) return;
    st.done = st.shown = true;
    this.emit("heard", { utterance: utt, text, settled: text, final: true });
  }

  _withdraw(utt) {
    const st = this._heardState(utt);
    if (st.done) return;
    st.done = true;
    if (st.shown) this.emit("heard", { utterance: utt, text: "", settled: "", final: true });
  }

  _withdrawAll() { for (const utt of [...this._heard.keys()]) this._withdraw(utt); }

  async say(text) {   // typed input through the same bridge (works in every mode, without voice services)
    return this.t.post("text", { session: this.session, text });
  }

  async confirm(accept) {
    if (!this.pending) return null;
    const { id, action } = this.pending;
    this.pending = null;
    this._report();
    if (action === "handoff_grant") {   // this device holds the microphone and another one asked for it
      const r = await this.t.post("capture", { session: this.session, action: accept ? "grant_handoff" : "refuse_handoff",
                                               confirm: id });
      if (accept) await this.micOff("The microphone moved to the other device.");
      return r;
    }
    return this.t.post("confirm", { session: this.session, id, accept });
  }

  // ---- events ---------------------------------------------------------------------------------------------------------
  async _poll() {
    if (this._polling) return;
    this._polling = true;
    let backoff = 500;
    while (this.session) {
      const sid = this.session;
      try {
        const r = await this.t.get("events", { session: sid, since: this.since, wait: 15 });
        backoff = 500;
        for (const e of r.events) { this.since = Math.max(this.since, e.seq); this._event(e); }
        // the server's own count: events a forget removed before they were handed out are passed over, so the next
        // poll waits for a new one instead of asking for them again at once (review 6 H-1). Not after the session
        // changed during this batch (a forgotten conversation's fresh session starts again at 0).
        if (this.session === sid && Number.isInteger(r.seq)) this.since = Math.max(this.since, r.seq);
        if (!r.active) break;
      } catch (err) {
        if (err.status === 404) { this.emit("notice", "The voice session ended."); this.session = null; this.consentedHere = false; break; }
        await new Promise((ok) => setTimeout(ok, backoff));
        backoff = Math.min(8000, backoff * 2);
      }
    }
    this._polling = false;
  }

  _event(e) {
    // the session ended or the conversation was forgotten (a fresh session): consent given in this page is over
    if (e.type === "forgotten" || (e.type === "session" && e.status === "ended")) {
      this.consentedHere = false;
      this._withdrawAll();
    }
    const seg = e.type === "transcript" && e.segment && e.segment.speaker === "user" && e.segment.source === "asr"
      ? e.segment : null;
    if (seg && seg.status === "provisional" && Number.isInteger(e.reading)) this._heardReading(seg.utterance, seg.text, e.reading);
    else if (seg && seg.status === "final" && seg.text) this._heardFinal(seg.utterance, seg.text);
    if (e.type === "transcript_dropped" && e.utterance) this._withdraw(e.utterance);
    if (e.type === "transcript" || e.type === "interrupted") { if (e.segment) this.emit("segment", e.segment); }
    else if (e.type === "reply") {
      if (e.segment) this.emit("segment", e.segment);
      const respondingTo = e.segment && e.segment.detail && e.segment.detail.responding_to;
      const m = this.metrics.turns.find((x) => x.utterance === respondingTo);
      const rec = { intent: e.reply.intent, source: e.reply.source, responding_to: respondingTo || null,
                    turn: e.turn ? e.turn.id : null, reply_event: performance.now() };
      this.metrics.replies.push(rec);
      if (m) m.reply_event = rec.reply_event;
      if (e.reply.confirm) { this.pending = e.reply.confirm; this._report(); }
      this.emit("reply", e.reply);
      if (e.turn && this.mode === "voice_text" && !this.outputMuted) this._play(e.turn, m, rec, e.reply.task_id, e.reply.delivery);
    } else if (e.type === "mode") { this._applyMode(e.mode); }
    else if (e.type === "stop_speaking") { this.stopSpeaking("stop"); }
    else if (e.type === "confirm") { this.pending = e.confirm; this._report(); }
    else if (e.type === "forgotten") { this.session = e.new_session; this.since = 0; this.emit("forgotten", e); this._poll(); }
    else if (e.type === "session" && e.status === "ended") { this.session = null; this.micOff(); this._report(); }
    else if (e.type === "error" && e.what === "asr" && this.micOn) this.micOff(ASR_DOWN);   // never capture for nothing
    else if (e.type === "notice" && e.handoff === "refused") this._handoffRefused = this.session;
    this.emit("event", e);
  }

  // ---- playback ---------------------------------------------------------------------------------------------------------
  async _play(turn, metric, rec, task = null, delivery = null) {
    // A late tool result stays in the transcript while a conversation is playing.
    if (task && this.playback.conversation) return;
    this.stopSpeaking("superseded");
    const ctx = this._ensureContext();
    const pb = this.playback = { turn: turn.id, n: 0, total: turn.sentences, sources: [], nextStart: 0, playing: 0,
                                 metric, conversation: Boolean(delivery), timers: new Map() };
    await ctx.resume().catch(() => {});
    const said = Array.isArray(turn.sentence_text) ? turn.sentence_text : [];
    for (let n = 0; n < turn.sentences; n++) {
      if (this.playback !== pb) return;
      let buf;
      try {
        const data = await this.t.speech({ session: this.session, turn: turn.id, n });
        buf = await ctx.decodeAudioData(data);
      } catch (err) {
        if (this.playback === pb && err.status !== 409) this.emit("notice", "Speech output failed; the reply is shown as text.");
        if (this.playback === pb) {
          pb.total = n;
          if (!pb.playing) this.stopSpeaking("failure");
        }
        break;
      }
      if (this.playback !== pb || this.outputMuted || this.mode !== "voice_text") return;
      const src = ctx.createBufferSource();
      src.buffer = buf;
      src.connect(this.gain);
      const at = Math.max(ctx.currentTime + 0.02, pb.nextStart);
      pb.nextStart = at + buf.duration;
      const index = n;
      src.onended = () => {
        pb.playing--;
        pb.n = index + 1;
        if (this.playback === pb && pb.playing === 0 && pb.n >= pb.total) this._finished(pb);
      };
      src.start(at);
      // "spoken" when this sentence's audio starts; stopSpeaking() cancels it for a sentence not begun
      const startsAt = performance.now() + Math.max(0, (at - ctx.currentTime) * 1000);
      const spoken = { turn: turn.id, n, text: typeof said[n] === "string" ? said[n] : "", at: startsAt,
                       duration: Math.round(buf.duration * 1000), task: typeof task === "string" && task ? task : null,
                       utterance: (rec && rec.responding_to) || null };
      const timer = setTimeout(() => {
        pb.timers.delete(timer);
        if (this.playback !== pb) return;
        if (index === 0 && delivery && ctx.state === "running" && this.volume > 0
            && !this.outputMuted && performance.now() - startsAt < 250) spoken.delivery = delivery;
        this.emit("spoken", spoken);
      }, Math.max(0, startsAt - performance.now()));
      pb.timers.set(timer, spoken);
      pb.sources.push(src);
      pb.playing++;
      if (n === 0) {
        const startsIn = (at - ctx.currentTime) * 1000;
        if (metric) metric.first_audio = performance.now() + startsIn;
        if (rec) rec.first_audio = performance.now() + startsIn;
        this.speaking = true;
        this._levelLoop();
        this._report();
      }
    }
  }

  _finished(pb) {
    this.speaking = false;
    this.playback = { turn: null, n: 0, sources: [], nextStart: 0, playing: 0 };
    this._report();
    if (this.session) this.t.post("interrupt", { session: this.session, kind: "finished", turn: pb.turn }).catch(() => {});
  }

  stopSpeaking(kind) {   // returns performance.now() when every source was stopped
    const pb = this.playback;
    for (const src of pb.sources || []) { try { src.onended = null; src.stop(); src.disconnect(); } catch { /* done */ } }
    const stopped = performance.now();
    for (const [timer, spoken] of pb.timers || []) {   // a sentence whose audio began just before the stop is told
      clearTimeout(timer);
      if (spoken.at <= stopped) this.emit("spoken", spoken);
    }
    if (pb.timers) pb.timers.clear();
    const had = pb.turn && (pb.sources || []).length;
    // a barge-in or stop of a reply that was playing is an interruption: Presence hears it from this event
    // (`interrupted: true`) and the server from the interrupt call below, so both agree (T2-05)
    const interrupted = Boolean(had && this.session && (kind === "barge_in" || kind === "stop"));
    this.playback = { turn: null, n: 0, sources: [], nextStart: 0, playing: 0 };
    if (this.speaking || interrupted) { this.speaking = false; this._report(interrupted ? { interrupted: true } : undefined); }
    if (interrupted) {
      const sentence = Math.min(pb.total || 0, pb.n || 0);
      this.t.post("interrupt", { session: this.session, kind, turn: pb.turn, sentence,
                                 stop_ms: kind === "barge_in" ? Math.round(stopped - this.vad.onset) : undefined })
        .catch(() => {});
    }
    return stopped;
  }
}
