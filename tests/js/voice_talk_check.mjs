// Package 5C: the compact microphone control (src/neuroscifi/voice/web/voice-talk.mjs) under node, no browser and no
// microphone. The REAL voice panel (voice-ui.mjs mountVoice), its REAL client (voice-client.mjs) and its REAL voice
// check run in a small fake DOM; only the browser's parts are stand-ins: getUserMedia and its tracks, the audio context
// and worklet, the server (a transport that records every call). Checks:
//   - nothing is asked of the browser on load (no getUserMedia, no permission query, no device list);
//   - every state from its signal: off, asking (a start in flight), live, speaking, unavailable (not secure, blocked
//     by the browser, speech recognition down, text only), with today's words;
//   - first use goes to the voice page and never touches getUserMedia, even when the server remembers consent; the
//     tap starts in place only under owner decision O31 (default b): one check per condition;
//   - a start goes through today's consent dialog and start path; live -> one tap stops it (tracks stopped, lease
//     released once, "nsf:capture" off once, the same "nsf:voice" as the panel's own switch);
//   - live turns false on every way a live capture ends; a start in flight is cancelled by micOff(), pagehide, consent
//     withdrawn, the session ended and Pocket's hidden page, and never goes live afterwards; a start whose lease or
//     getUserMedia never answers does not stay "starting";
//   - two controls, the panel and the voice check never open two captures; a second panel ends the first one's
//     capture; dispose removes every listener; a throwing host does not break the panel; setDisabled;
//   - "nsf:voice" and "nsf:capture" keep their shapes and every sentence of the voice files at commit 313c012 is still
//     there (a stored baseline, voice_talk_baseline.mjs: no git needed);
//   - the CSS: 44 px target, focus ring, reduced motion, forced colours keep the live state apart;
//   - a partial voice_status reply reads what it lacks as off (fix round 1 of ASK-B, B2: voice-ui.mjs statusOf)
//   - Pocket's Dictate folded into the icon (ASK-ANSWERS): setDictation, a tap calls the page's onDictate, a second
//     tap stops it, the live state on the icon, a live capture of the panel wins; off, the control is unchanged.
// Run by tests/voice/test_voice_ui_js.py.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import * as BASE from "./voice_talk_baseline.mjs";
import "./served_paths.mjs";   // voice-ui.mjs and voice-check.mjs import the agent's words from /presence/ (package W)

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const read = (rel) => readFileSync(`${ROOT}${rel}`, "utf8");

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks += 1; };
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks += 1; };

// ---- a small DOM ------------------------------------------------------------------------------------------------------
class Node {
  constructor(tag, doc) {
    this.tagName = tag.toUpperCase(); this.ownerDocument = doc; this.childNodes = []; this.parentNode = null;
    this.attributes = new Map(); this.listeners = new Map(); this.dataset = {}; this._value = null; this._checked = null;
  }
  get hidden() { return this.attributes.has("hidden"); }
  set hidden(v) { if (v) this.attributes.set("hidden", ""); else this.attributes.delete("hidden"); }
  get disabled() { return this.attributes.has("disabled"); }
  set disabled(v) { if (v) this.attributes.set("disabled", ""); else this.attributes.delete("disabled"); }
  get checked() { return this._checked ?? this.attributes.has("checked"); }
  set checked(v) { this._checked = Boolean(v); }
  get value() { return this._value ?? this.attributes.get("value") ?? (this.tagName === "SELECT" ? (this.options[0]?.value ?? "") : ""); }
  set value(v) { this._value = String(v); }
  get options() { return this.childNodes.filter((c) => c.tagName === "OPTION"); }
  get className() { return this.attributes.get("class") ?? ""; }
  set className(v) { this.attributes.set("class", String(v)); }
  get id() { return this.attributes.get("id") ?? ""; }
  set innerHTML(_) { throw new Error("innerHTML is not used"); }
  get innerHTML() { throw new Error("innerHTML is not used"); }
  insertAdjacentHTML() { throw new Error("insertAdjacentHTML is not used"); }
  setAttribute(k, v) {
    assert.notEqual(String(k).toLowerCase(), "style", "no style attribute");
    assert.ok(!/^on/i.test(k), `no event attribute: ${k}`);
    this.attributes.set(k, String(v));
  }
  getAttribute(k) { return this.attributes.has(k) ? this.attributes.get(k) : null; }
  removeAttribute(k) { this.attributes.delete(k); }
  #adopt(k) {
    const n = typeof k === "string" ? { text: k, parentNode: null } : k;
    if (n.parentNode) n.parentNode.childNodes = n.parentNode.childNodes.filter((c) => c !== n);
    n.parentNode = this;
    return n;
  }
  append(...kids) { for (const k of kids) this.childNodes.push(this.#adopt(k)); }
  replaceChildren(...kids) { for (const c of this.childNodes) c.parentNode = null; this.childNodes = []; this.append(...kids); }
  remove() { if (this.parentNode) { this.parentNode.childNodes = this.parentNode.childNodes.filter((c) => c !== this); this.parentNode = null; } }
  contains(n) { for (let x = n; x; x = x.parentNode) if (x === this) return true; return false; }
  addEventListener(type, fn) { if (!this.listeners.has(type)) this.listeners.set(type, []); this.listeners.get(type).push(fn); }
  removeEventListener(type, fn) { const l = (this.listeners.get(type) ?? []).filter((f) => f !== fn); if (l.length) this.listeners.set(type, l); else this.listeners.delete(type); }
  dispatch(type, props = {}) {
    const ev = { type, target: this, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...props };
    for (let n = this; n; n = n.parentNode) for (const fn of [...(n.listeners?.get(type) ?? [])]) fn(ev);
    return ev;
  }
  click() { if (!this.disabled) this.dispatch("click"); }   // a disabled button is not clickable, as in a browser
  focus() { this.ownerDocument.activeElement = this; }
  set textContent(t) { this.replaceChildren(String(t)); }
  get textContent() { return this.childNodes.map((c) => (c.text !== undefined ? c.text : c.textContent)).join(""); }
  querySelectorAll(sel) {
    const match = sel.startsWith(".") ? (n) => n.className.split(" ").includes(sel.slice(1)) : (n) => n.tagName === sel.toUpperCase();
    return all(this).slice(1).filter(match);
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] ?? null; }
}
const all = (n) => [n, ...(n.childNodes ?? []).filter((c) => c.tagName).flatMap(all)];
const byClass = (root, cls) => all(root).filter((n) => n.className.split(" ").includes(cls));
const one = (root, cls) => { const f = byClass(root, cls); assert.equal(f.length, 1, cls); return f[0]; };
const findText = (root, text) => all(root).find((n) => n.tagName === "BUTTON" && n.textContent === text);

// the page: window, document, navigator (the browser's parts are counted)
const win = new EventTarget();
win.isSecureContext = true;
const doc = new EventTarget();
doc.createElement = (t) => new Node(t, doc);
doc.createElementNS = (ns, t) => { assert.equal(ns, "http://www.w3.org/2000/svg"); return new Node(t, doc); };
doc.body = new Node("body", doc);
doc.hidden = false;
doc.defaultView = win;
doc.activeElement = null;
win.document = doc;
const asked = { getUserMedia: 0, enumerateDevices: 0, permissions: 0 };
let tracks = [];          // the tracks of the newest stream handed out
let gumPlan = null;       // null: a stream at once; a function: what getUserMedia does instead
const track = () => {
  const t = new EventTarget();
  t.readyState = "live"; t.stops = 0; t.label = "stand-in"; t.getSettings = () => ({});
  t.stop = () => { t.stops += 1; t.readyState = "ended"; };                         // no "ended" event, as browsers
  t.end = () => { t.readyState = "ended"; t.dispatchEvent(new Event("ended")); };   // the device went away
  return t;
};
const streamOf = (list) => ({ getTracks: () => list, getAudioTracks: () => list });
const fresh = () => { tracks = [track()]; return streamOf(tracks); };
// a getUserMedia that answers only when told: pending[i].give() hands out a stream, .tracks are its tracks
const pending = [];
const held = () => new Promise((resolve, reject) => {
  const p = { tracks: [track()] };
  p.give = () => { tracks = p.tracks; resolve(streamOf(p.tracks)); };
  p.refuse = (err) => reject(err);
  pending.push(p);
});
const nav = {
  mediaDevices: {
    async getUserMedia() {
      asked.getUserMedia += 1;
      if (gumPlan) return gumPlan();
      return fresh();
    },
    async enumerateDevices() { asked.enumerateDevices += 1; return []; },
  },
  permissions: { async query() { asked.permissions += 1; return { state: "prompt" }; } },
};
win.navigator = nav;
Object.defineProperty(globalThis, "navigator", { configurable: true, value: nav });
globalThis.window = win;
globalThis.document = doc;
let workletFails = false;
let resumeGate = null, workletGate = null;   // a promise: the audio context's resume / the worklet load waits for it
globalThis.AudioWorkletNode = function AudioWorkletNode() { return { port: { postMessage() {} }, connect() {}, disconnect() {} }; };
const ctx = { sampleRate: 48000, currentTime: 0, async resume() { if (resumeGate) await resumeGate; },
  audioWorklet: { async addModule() { if (workletGate) await workletGate; if (workletFails) throw new Error("module failed"); } },
  createMediaStreamSource: () => ({ connect() {}, disconnect() {} }),
  createAnalyser: () => ({ fftSize: 0, connect() {}, disconnect() {}, getFloatTimeDomainData() {} }) };

// what the page hears
const captures = [];
const voices = [];
win.addEventListener("nsf:capture", (e) => captures.push({ ...e.detail }));
win.addEventListener("nsf:voice", (e) => voices.push({ ...e.detail }));

// the server: it keeps consent, answers the lease (or not, while `hang` is set)
function server() {
  const calls = [];
  const s = { calls, voiceIn: true, voiceOut: true, consented: false, lease: { granted: true }, hang: false, late: [], gone: false,
    status() {
      return { available: { voice_in: s.voiceIn, voice_out: s.voiceOut },
        engines: { asr: { state: s.voiceIn ? "ready" : s.notSetUp ? "not_configured" : "down" }, tts: { state: s.voiceOut ? "ready" : "down" }, duplex: { state: "off" } },
        voices: ["af"], settings: { voice: "af", retain_audio: false, audio_ttl_hours: 24, transcript_visible: true },
        capture: { held: false, this_device: false, label: "" } };
    } };
  s.transport = {
    kind: "console",
    async get(op, q) {
      calls.push(["get", op]);
      if (op === "status") return s.status();
      if (op === "events" && s.gone) throw Object.assign(new Error("HTTP 404"), { status: 404 });   // the server ended it
      if (op === "events") return { events: [], seq: q.since, active: false };
      if (op === "transcripts") return { segments: [] };
      return {};
    },
    async post(op, body) {
      calls.push(["post", op, body.action ?? null]);
      if (op === "session") return { session: "s1", mode: "voice_text", consented: s.consented, events_seq: 0, pending: null };
      if (op === "consent") { s.consented = body.accept === true; return {}; }
      if (op === "capture" && body.action === "renew" && s.gone) throw Object.assign(new Error("HTTP 404"), { status: 404 });
      if (op === "capture" && body.action === "renew") return s.lease;
      // a lease that hangs: s.late[i](answer) grants it later, s.late[i].reject(err) fails it later
      if (op === "capture" && body.action === "acquire" && s.hang) return new Promise((resolve, reject) => s.late.push(Object.assign(resolve, { reject })));
      if (op === "capture") return { granted: true };
      return {};
    },
  };
  s.count = (op, action) => calls.filter((c) => c[1] === op && (action === undefined || c[2] === action)).length;
  return s;
}

const settle = async (n = 20) => { for (let i = 0; i < n; i += 1) await new Promise((r) => setImmediate(r)); };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

const UI = await import("../../src/neuroscifi/voice/web/voice-ui.mjs");
const CLIENT = await import("../../src/neuroscifi/voice/web/voice-client.mjs");
const T = await import("../../src/neuroscifi/voice/web/voice-talk.mjs");
const STATE = await import("../../src/neuroscifi/presence/web/ask-state.mjs");

// a control in its own slot, recording what it tells the page
function control(app = "console") {
  const slot = new Node("div", doc);
  doc.body.append(slot);
  const rec = { live: [], open: 0 };
  const talk = T.mountTalk(slot, { app, onOpenVoice: () => { rec.open += 1; }, onLive: (v) => rec.live.push(v) });
  const name = () => one(talk.button, "nsfv-vh").textContent;
  const said = () => {
    const id = talk.button.getAttribute("aria-describedby");
    return id ? all(talk.node).find((n) => n.id === id).textContent : "";
  };
  return { talk, rec, slot, name, said, tap: async () => { talk.button.click(); await settle(); } };
}
function panel(s, { pocket = false } = {}) {
  const root = new Node("div", doc);
  doc.body.append(root);
  const api = UI.mountVoice(root, s.transport, { owner: !pocket, storage: null, pauseInBackground: pocket });
  api.client._ensureContext = () => ctx;
  api.client._buf = new Float32Array(8);
  api.client._levelLoop = () => {};   // no audio level meter under node (its 15 Hz "nsf:voice" ticks are not looked at)
  return { api, root, client: api.client, mic: api.ui.mic, indicator: api.ui.indicator, consent: api.ui.consent,
    notice: () => all(root).find((n) => n.className === "nsfv-notice").textContent,
    allow: () => findText(api.ui.consent, "Allow microphone"), notNow: () => findText(api.ui.consent, "Not now"),
    session: () => findText(root, "Start voice session") ?? findText(root, "End voice session") };
}
// a tap that must open the voice page and start nothing
// (the panel's own start path is not even called: the control decides, not the client's last guard)
let startCalls = 0;
async function refuses(C, P, what) {
  const opened = C.rec.open, g = asked.getUserMedia, acq = P ? P.S.count("capture", "acquire") : 0, sc = startCalls;
  await C.tap();
  eq([C.rec.open - opened, asked.getUserMedia - g, P ? P.S.count("capture", "acquire") - acq : 0, C.talk.state === "live", startCalls - sc],
    [1, 0, 0, false, 0], `${what}: a tap opens the voice page and starts nothing`);
}

// ---- 1. before the panel: nothing asked of the browser; first use goes to the voice page ---------------------------------
const A = control();
const B = control();
eq([A.talk.state, B.talk.state], ["off", "off"], "no panel yet: off");
eq([A.rec.live, B.rec.live], [[false], [false]], "the page hears not-live once, at mount");
eq(A.name(), T.TALK_TEXT.talk, "off: the control is named Talk");
eq(A.talk.button.tagName, "BUTTON", "a real button: Enter and Space work, it takes focus");
eq(A.talk.button.getAttribute("type"), "button", "it never submits the composer's form");
await refuses(A, null, "no panel");
eq(asked, { getUserMedia: 0, enumerateDevices: 0, permissions: 0 }, "nothing asked of the browser on load or on that tap");
let earlyThrows = 0;
{ // L-e before any panel: a host whose onLive throws at mount; it is not told of the panel that mounts later
  const slot = new Node("div", doc);
  let thrown = null;
  try { T.mountTalk(slot, { onLive: () => { earlyThrows += 1; throw new Error("a host's bug"); } }); } catch (err) { thrown = err.message; }
  eq([thrown, earlyThrows, slot.childNodes.length], ["a host's bug", 1, 0], "no panel yet, onLive throws at mount: nothing appended");
}

// ---- 2. the panel mounts: the controls follow it ------------------------------------------------------------------------
const S = server();
const P = panel(S);
P.S = S;
{ const real = P.api.startMic; P.api.startMic = (...a) => { startCalls += 1; return real(...a); }; }
await settle();
eq([P.client.voiceIn, P.client.voiceOut], [true, true], "the panel's status read tells the client (one copy)");
eq(earlyThrows, 1, "the control whose mount threw before any panel: onLive is not called again when the panel mounts");
eq(asked, { getUserMedia: 0, enumerateDevices: 0, permissions: 0 }, "mounting the panel asks the browser nothing");
S.consented = true;   // the server remembers consent from an earlier visit
P.session().click();
await settle();
eq([P.client.session, P.client.consented, P.client.consentedHere], ["s1", true, false], "a session; consent known, not given in this page");
eq([A.talk.state, B.talk.state], ["off", "off"], "the controls read the panel's client");
await refuses(A, P, "first use in this page, even with the server's consent");

// ---- 3. consent through today's dialog, then the panel's start: both controls go live --------------------------------
S.consented = false;
P.client.consented = false;
P.mic.click();
await settle();
ok(!P.consent.hidden, "the panel's switch without consent: today's consent dialog");
eq([A.talk.state, A.name()], ["off", T.TALK_TEXT.talk], "an open consent dialog is not 'asking': the control keeps its off name");
// the icon's own shape (ASK-A D4: off and live told apart without colour alone): the first child at each level
const glyph = (c) => { let n = c.talk.button; while (n.childNodes && n.childNodes.length) n = n.childNodes[0]; return n.getAttribute("d"); };
const offGlyph = glyph(A);
await refuses(B, P, "the consent dialog open");
P.notNow().click();
await settle();
eq([P.consent.hidden, A.talk.state], [true, "off"], "Not now: the dialog closes");
P.mic.click();
await settle();
P.allow().click();
await settle();
eq(S.count("consent"), 1, "Allow microphone: consent sent to the server (today's path)");
eq([asked.getUserMedia, S.count("capture", "acquire")], [1, 1], "one capture, one lease");
eq([A.talk.state, B.talk.state, P.client.consentedHere], ["live", "live", true], "both controls live");
eq([A.rec.live, B.rec.live], [[false, true], [false, true]], "the page hears live once per control");
eq(A.name(), T.TALK_TEXT.live, "live: named Microphone on");
eq(A.talk.button.getAttribute("data-state"), "live", "the live look (shape and fill, CSS)");
ok(glyph(A) !== offGlyph && glyph(A).startsWith(offGlyph) && /M2 8v5M22 8v5$/.test(glyph(A)), "live: the microphone with a sound mark either side, not only another colour");
eq(P.indicator.textContent, "● Microphone on — capturing", "the panel says the same");
eq(captures, [{ source: "voice", kind: "microphone", on: true }], "nsf:capture on, once, as today");

// ---- 4. one tap stops it; the events are those of the panel's own switch --------------------------------------------
async function stopBy(how) {
  captures.length = 0; voices.length = 0;
  const releases = S.count("capture", "release");
  const t = tracks;
  await how();
  await settle();
  return { captures: [...captures], voices: voices.map((v) => ({ ...v })), released: S.count("capture", "release") - releases,
    stopped: t.map((x) => x.readyState) };
}
const byControl = await stopBy(() => A.tap());
eq(byControl.captures, [{ source: "voice", kind: "microphone", on: false }], "one tap: nsf:capture off once");
eq(byControl.released, 1, "one tap: the lease released once");
eq(byControl.stopped, ["ended"], "one tap: the tracks stopped");
eq([A.talk.state, B.talk.state, P.client.micOn], ["off", "off", false], "both controls off; the client off");
eq([A.rec.live.at(-1), B.rec.live.at(-1)], [false, false], "the page hears not-live");
eq(P.indicator.textContent, "Microphone off", "the panel says the same");
await A.tap();
eq([asked.getUserMedia, A.talk.state, B.talk.state], [2, "live", "live"], "consent given here: the control starts through the panel");
const byPanel = await stopBy(async () => { P.mic.click(); });
eq(byPanel.captures, byControl.captures, "the panel's switch sends the same nsf:capture");
eq(byPanel.voices, byControl.voices, "the panel's switch sends the same nsf:voice");
eq(byPanel.released, 1, "and releases once");
ok(byControl.voices.length >= 1 && byControl.voices.every((v) => v.mic_capturing === false), "nsf:voice says the microphone is off");
eq(Object.keys(byControl.voices[0]).sort(), ["level", "mic_capturing", "mode", "output_muted", "speaking"], "nsf:voice keeps its shape");

{ // a start in flight: the other taps open the voice page; the panel's switch tries again; one capture only
  const g = asked.getUserMedia, acquired = S.count("capture", "acquire"), released = S.count("capture", "release");
  const opens = [A.rec.open, B.rec.open];
  gumPlan = held;
  A.talk.button.click();
  await settle();
  eq([A.talk.state, B.talk.state, A.name()], ["asking", "asking", T.TALK_TEXT.asking], "asking: a start in flight (the browser's prompt)");
  await A.tap();
  await B.tap();
  eq([A.rec.open - opens[0], B.rec.open - opens[1], asked.getUserMedia - g], [1, 1, 1], "a tap during the start (either control) opens the voice page; no second start");
  captures.length = 0;
  P.mic.click();   // the panel's switch while the prompt waits: tries again, the first start is cancelled
  await settle();
  eq([asked.getUserMedia - g, S.count("capture", "release") - released, P.client.starting], [2, 1, true], "the switch tried again: the first start cancelled, its lease given back");
  pending[0].give();
  await settle();
  eq([pending[0].tracks[0].readyState, captures, P.client.micOn], ["ended", [], false], "the cancelled start's answer: its track stopped, no 'on'");
  eq([P.client.starting, A.talk.state], [true, "asking"], "the cancelled start ending does not end the newer start in flight");
  pending[1].give();
  await settle();
  gumPlan = null;
  eq([A.talk.state, B.talk.state, captures.map((c) => c.on), S.count("capture", "acquire") - acquired], ["live", "live", [true], 2], "then live once");
  // a double tap while stopping does not open it again
  A.talk.button.click();
  A.talk.button.click();
  await settle();
  eq([A.talk.state, asked.getUserMedia - g], ["off", 2], "a double tap on live: stopped, not reopened");
  pending.length = 0;
}

// ---- 5. M1: a start that never finishes does not stay "starting" -------------------------------------------------------
{ // getUserMedia never settles; micOff() cancels it and a new start works
  gumPlan = held;
  const released = S.count("capture", "release");
  await A.tap();
  eq([A.talk.state, P.client.starting], ["asking", true], "a prompt nobody answers: asking");
  await refuses(B, P, "a start that hangs");
  await P.client.micOff();
  await settle();
  eq([P.client.starting, A.talk.state, S.count("capture", "release") - released], [false, "off", 1], "micOff() cancels the hanging start and gives its lease back");
  gumPlan = null;
  await A.tap();
  eq(A.talk.state, "live", "afterwards a new start works");
  P.mic.click(); await settle();
  // ... and the hanging prompt is never heard from: it stays pending, nothing goes live from it
  eq(pending.length, 1, "the hung prompt never answered");
  pending.length = 0;
}
{ // the lease never answers: the start gives up after the lease wait, says so, and a new start works
  P.client.leaseWaitMs = 30;   // the default is one renewal period (RENEW_MS, 5 s); short here to keep the check quick
  S.hang = true;
  const g = asked.getUserMedia, released = S.count("capture", "release"), opened = A.rec.open;
  A.talk.button.click();
  await settle();
  eq([A.talk.state, P.client.starting], ["asking", true], "a lease that hangs: asking");
  await wait(60);
  await settle();
  eq([P.client.starting, A.talk.state, asked.getUserMedia - g, A.rec.open - opened], [false, "off", 0, 1], "the lease wait ran out: not starting, no getUserMedia, the voice page opens");
  eq(P.notice(), "The voice service did not answer, so the microphone stays off.", "the panel says why");
  eq(Boolean(all(P.root).find((n) => n.className === "nsfv-notice").hidden), false, "and shows it: the notice is never hidden (LIVING S1 fix round, M2)");
  S.late.shift()({ granted: true });   // the server answers after all
  await settle();
  eq(S.count("capture", "release") - released, 1, "a lease granted too late is given back");
  S.hang = false;
  P.client.leaseWaitMs = 5000;
  await A.tap();
  eq(A.talk.state, "live", "afterwards a new start works");
  P.mic.click(); await settle();
}
{ // cancelled while the lease is asked for, then granted: the late lease is given back, nothing else happens
  S.hang = true;
  const g = asked.getUserMedia, r = S.count("capture", "release");
  A.talk.button.click(); await settle();
  await P.client.micOff(); await settle();
  eq(S.count("capture", "release") - r, 0, "cancelled before the lease answered: nothing to give back yet");
  S.late.shift()({ granted: true }); await settle();
  eq([S.count("capture", "release") - r, asked.getUserMedia - g, P.client.micOn], [1, 0, false], "the lease granted after the cancel is given back; no getUserMedia");
  S.hang = false;
}
{ // cancelled while the lease is asked for, then the request fails: no error notice for a start already cancelled
  S.hang = true;
  const before = P.notice();
  A.talk.button.click(); await settle();
  await P.client.micOff(); await settle();
  S.late.shift().reject(Object.assign(new Error("HTTP 500"), { status: 500 })); await settle();
  eq([P.notice(), P.client.starting, P.client.micOn], [before, false, false], "a lease request that fails after the cancel: no notice, not starting");
  S.hang = false;
}
{ // cancelled while the audio context resumes: getUserMedia is never asked (no prompt, no microphone light)
  let open; resumeGate = new Promise((ok) => { open = ok; });
  const g = asked.getUserMedia, r = S.count("capture", "release");
  A.talk.button.click(); await settle();
  await P.client.micOff(); await settle();
  open(); resumeGate = null; await settle();
  eq([asked.getUserMedia - g, S.count("capture", "release") - r, P.client.micOn, P.client.starting], [0, 1, false, false], "cancelled during resume: no getUserMedia, the lease given back once");
}
{ // cancelled while the worklet loads: "on" then "off" once, its track ended, nothing left live
  let open; workletGate = new Promise((ok) => { open = ok; });
  P.client._workletLoaded = false;
  captures.length = 0;
  const r = S.count("capture", "release");
  A.talk.button.click(); await settle();
  eq(captures.map((c) => c.on), [true], "the chip is on while the worklet loads");
  const t = tracks;
  await P.client.micOff(); await settle();
  open(); workletGate = null; await settle();
  eq([captures.map((c) => c.on), t.map((x) => x.readyState), S.count("capture", "release") - r, P.client.micOn, P.client.stream, A.talk.state],
    [[true, false], ["ended"], 1, false, null, "off"], "cancelled during the worklet load: on and off once, track ended, one release, not live");
}
{ // a lease granted late to a start that timed out does not release the lease of a newer start in flight
  P.client.leaseWaitMs = 30;
  S.hang = true;
  A.talk.button.click(); await settle();
  await wait(60); await settle();
  S.hang = false;
  gumPlan = held;
  const r = S.count("capture", "release");
  await A.tap();
  eq(P.client.starting, true, "a newer start in flight (it holds the lease)");
  S.late.shift()({ granted: true }); await settle();
  eq(S.count("capture", "release") - r, 0, "the old start's late grant: not given back while the newer start may hold it");
  await P.client.micOff(); await settle();
  eq(S.count("capture", "release") - r, 1, "the newer start cancelled: given back once");
  gumPlan = null; pending.length = 0;
  P.client.leaseWaitMs = 5000;
}

// ---- 6. M2: a start in flight is ended, and never goes live afterwards ---------------------------------------------------
async function cancelledBy(what, how, { released = 1 } = {}) {
  gumPlan = held;
  captures.length = 0;
  const r = S.count("capture", "release"), n = A.rec.live.length;
  await A.tap();
  assert.equal(P.client.starting, true, `${what}: a start in flight`);
  await how();
  await settle();
  pending.at(-1).give();   // the browser answers afterwards
  await settle();
  gumPlan = null;
  eq([P.client.micOn, P.client.starting, A.talk.state === "live", pending.at(-1).tracks[0].readyState, captures, A.rec.live.slice(n)],
    [false, false, false, "ended", [], []], `${what} during a start: not live, its track stopped, no 'on'`);
  eq(S.count("capture", "release") - r, released, `${what}: the lease given back ${released} time(s)`);
  pending.length = 0;
}
await cancelledBy("micOff()", () => P.client.micOff());
await cancelledBy("pagehide", async () => { win.dispatchEvent(new Event("pagehide")); });
await cancelledBy("consent withdrawn", () => P.client.consent(false));
P.client.consented = true; S.consented = true;
// consent(false) also ended "given in this page": the next tap goes to the voice page; the switch starts it there
await refuses(A, P, "after consent withdrawn");
P.mic.click(); await settle(); P.mic.click(); await settle();
await cancelledBy("the session ended", async () => { P.client._event({ seq: 3, type: "session", status: "ended" }); }, { released: 0 });
eq([P.client.session, P.client.consentedHere], [null, false], "the server ended the session: no longer given in this page");
P.session().click(); await settle();
await refuses(A, P, "a new session after the server ended the old one");
P.mic.click(); await settle(); P.mic.click(); await settle();
{ // the session changed under a pending start without micOff (a forgotten conversation): the answer is not used
  gumPlan = held;
  captures.length = 0;
  const r = S.count("capture", "release");
  await A.tap();
  P.client._event({ seq: 4, type: "forgotten", new_session: "s2" });
  pending.at(-1).give();
  await settle();
  gumPlan = null;
  eq([P.client.micOn, pending.at(-1).tracks[0].readyState, captures, S.count("capture", "release") - r], [false, "ended", [], 1], "another session by the time the browser answers: not live, track stopped, lease given back");
  pending.length = 0;
  // N1: a forgotten conversation is a fresh session: the first tap opens the voice page again
  eq([P.client.session, P.client.consentedHere], ["s2", false], "forgotten: a fresh session, no longer given in this page");
  await refuses(A, P, "after a forgotten conversation (a fresh session)");
  P.client.session = "s1";
  P.mic.click(); await settle(); P.mic.click(); await settle();   // the panel's switch: given here again
}
{ // N1: the server ended the session through a 404 (the event poll), then a new session: the first tap opens the page
  S.gone = true;
  await P.client._poll(); await settle();
  eq([P.client.session, P.client.consentedHere], [null, false], "the event poll's 404: no session, no longer given in this page");
  S.gone = false;
  P.session().click(); await settle();
  eq(P.client.session, "s1", "a new session");
  await refuses(A, P, "a new session after the event poll's 404");
  P.mic.click(); await settle();
  eq(A.talk.state, "live", "the panel's switch starts it");
  // ... and through the lease renewal's 404 while live
  S.gone = true;
  await P.client._renewLease(); await settle();
  S.gone = false;
  eq([P.client.micOn, P.client.consentedHere, A.talk.state], [false, false, "off"], "the renewal's 404: off, no longer given in this page");
  P.session().click(); await settle();   // the person ends the old session (the client still names it) ...
  if (!P.client.session) { P.session().click(); await settle(); }   // ... and starts a new one
  await refuses(A, P, "a new session after the lease renewal's 404");
  P.mic.click(); await settle(); P.mic.click(); await settle();
  // start() itself: a new session whatever ended the old one asks again (here the old one was simply dropped)
  ok(P.client.consentedHere, "given here again");
  P.client.session = null;
  P.session().click(); await settle();
  eq([P.client.session, P.client.consentedHere], ["s1", false], "start(): every new session starts not given in this page");
  P.mic.click(); await settle(); P.mic.click(); await settle();
}

// ---- 7. every way a live capture ends turns live false ------------------------------------------------------------
async function liveAgain() {
  await A.tap();
  assert.equal(A.talk.state, "live", "live again");
  captures.length = 0;
}
async function ends(what, how) {
  await liveAgain();
  const nA = A.rec.live.length, nB = B.rec.live.length;
  await how();
  await settle();
  eq([A.talk.state === "live", B.talk.state === "live", A.talk.live], [false, false, false], `${what}: not live`);
  eq([A.rec.live.slice(nA), B.rec.live.slice(nB)], [[false], [false]], `${what}: the page hears not-live once`);
  eq(captures.filter((c) => !c.on).length, 1, `${what}: nsf:capture off once`);
}
await ends("the panel's switch", async () => { P.mic.click(); });
await ends("speech recognition failed (an error)", async () => { P.client._event({ seq: 5, type: "error", what: "asr", message: "x" }); });
await ends("pagehide", async () => { win.dispatchEvent(new Event("pagehide")); });
{ // L3: every track ended by itself: the capture ends through micOff() and every surface agrees
  const r = S.count("capture", "release");
  await ends("a track ended by itself", async () => { voices.length = 0; tracks[0].end(); });
  eq([P.client.micOn, P.indicator.textContent, P.mic.textContent, P.mic.getAttribute("aria-pressed"), P.root.dataset.mic],
    [false, "Microphone off", "Turn microphone on", "false", "false"], "the panel's switch, indicator and data-mic say off");
  ok(voices.length >= 1 && voices.at(-1).mic_capturing === false, "nsf:voice: mic_capturing false");
  eq([S.count("capture", "release") - r, P.notice()], [1, "The microphone stopped: the browser or the device ended the capture."], "the lease given back; the panel says why");
}
{ // a track already ended whose "ended" event has not arrived yet (a browser queues it): live is not claimed meanwhile
  await liveAgain();
  tracks[0].readyState = "ended";
  P.client.changed();
  eq([A.talk.state, P.indicator.textContent], ["off", "Microphone off"], "the control and the panel's indicator read the tracks, not only micOn");
  tracks[0].dispatchEvent(new Event("ended"));
  await settle();
  eq([P.client.micOn, P.indicator.textContent], [false, "Microphone off"], "then the event ends the capture");
}
await ends("the lease lost to another tab", async () => {
  S.lease = { granted: false, holder: { label: "Phone" } };
  await P.client._renewLease();
  S.lease = { granted: true };
});
{ // a change of input device: off, then on again
  await liveAgain();
  const n = A.rec.live.length;
  await P.client.setInput("usb-headset");
  await settle();
  eq(A.rec.live.slice(n), [false, true], "a change of device: the page hears not-live, then live with the new device");
  eq(captures.map((c) => c.on), [false, true], "nsf:capture off then on, as today");
  P.mic.click(); await settle();
}
await ends("the session ended", async () => { P.client._event({ seq: 6, type: "session", status: "ended" }); });
P.session().click(); await settle();
P.mic.click(); await settle(); P.mic.click(); await settle();   // a capture from the panel: given here again
await ends("consent withdrawn", async () => { await P.client.consent(false); });
P.mic.click(); await settle(); P.allow().click(); await settle();
eq([A.talk.state, P.client.consentedHere], ["live", true], "consent again through the dialog");
P.mic.click(); await settle();
{ // a start whose setup fails: it never went live, so onLive is not called at all; the voice page opens
  workletFails = true;
  P.client._workletLoaded = false;   // as on a page whose worklet module has not loaded yet
  captures.length = 0;
  const n = A.rec.live.length, opened = A.rec.open;
  await A.tap();
  workletFails = false;
  eq([A.talk.state, A.rec.live.slice(n), A.rec.open - opened], ["off", [], 1], "a failed start: never live, onLive not called, the voice page opens");
  eq(captures.map((c) => c.on), [true, false], "today's chip on and off for the failed setup");
  eq(tracks.map((t) => t.readyState), ["ended"], "its tracks stopped");
}
{ // "End voice session" (the person's own) ends "given in this page" too
  P.session().click(); await settle();
  eq([P.client.session, P.client.consentedHere], [null, false], "End voice session");
  P.session().click(); await settle();
  await refuses(A, P, "a new session after End voice session");
  P.mic.click(); await settle(); P.mic.click(); await settle();
}

// ---- 8. the tap rule, O31 default (b): one check per condition -----------------------------------------------------
{
  const ready = () => {
    const s = P.client.snapshot();
    return s.consentedHere && s.consented && s.session && s.voiceIn === true && s.mode === "voice_text" && s.voiceOut === true
      && !s.outputMuted && !s.checking && !s.micOn && !s.starting;
  };
  ok(ready(), "every condition holds");
  ok(T.talkState(P.client).canStart, "so the control may start in place");
  // consent given in this page, and a session: sections 2, 6 and 7 above
  await P.client.setMode("voice_in_text_out"); await settle();
  await refuses(A, P, "mode voice_in_text_out (the reply would be text on a page not shown)");
  await P.client.setMode("voice_text"); await settle();
  P.client.setMuted(true); await settle();
  await refuses(A, P, "speech output muted");
  P.client.setMuted(false); await settle();
  S.voiceOut = false; await P.api.refreshStatus(); await settle();
  eq(A.talk.state, "off", "speech output down: not unavailable (typing and listening still work on the voice page)");
  await refuses(A, P, "speech output down");
  S.voiceOut = true; await P.api.refreshStatus(); await settle();
  P.client.voiceIn = null; P.client.changed();
  await refuses(A, P, "speech recognition not known yet");
  await P.api.refreshStatus(); await settle();
  // the guided voice check capturing (L2)
  const g = asked.getUserMedia;
  const r = await P.api.check.micOn();
  eq([r.granted, P.client.checking, asked.getUserMedia - g], [true, true, 1], "the voice check captures; the client knows");
  await refuses(A, P, "the voice check capturing");
  await P.client.micOnNow();
  eq([asked.getUserMedia - g, P.client.micOn], [1, false], "micOnNow refuses while the voice check captures");
  await P.api.check.micOff();
  eq([P.client.checking, A.talk.state], [false, "off"], "the voice check stopped");
  { // L-a: the guided check begun while a start is in flight: that start is cancelled; ONE capture (the check's)
    gumPlan = held;
    captures.length = 0;
    await A.tap();
    eq(P.client.starting, true, "a start in flight");
    gumPlan = null;
    await P.api.check.begin();
    const got = await P.api.check.micOn();
    pending.at(-1).give(); await settle();
    eq([got.granted, P.client.micOn, P.client.starting, pending.at(-1).tracks[0].readyState, captures.map((c) => `${c.source} ${c.on}`)],
      [true, false, false, "ended", ["voice-check true"]], "the check begun during a pending start: only the check's capture is live");
    await P.api.check.micOff();
    pending.length = 0;
  }
  ok(ready(), "every condition holds again");
  await A.tap();
  eq(A.talk.state, "live", "and the control starts in place");
  P.mic.click(); await settle();
}

// ---- 9. the other states, each from its signal ---------------------------------------------------------------------
{ // speaking: the client's own flag (set where a reply plays), not muted
  P.client.speaking = true;
  P.client._report();
  eq([A.talk.state, A.name()], ["speaking", `${T.TALK_TEXT.talk} · ${T.TALK_TEXT.speaking}`], "speaking");
  P.client.setMuted(true);
  eq(A.talk.state, "off", "muted output is not speaking");
  P.client.setMuted(false);
  P.client.speaking = true;
  P.client._report();
  await liveAgain();
  eq(A.name(), `${T.TALK_TEXT.live} · ${T.TALK_TEXT.speaking}`, "live while it speaks: live first");
  P.client.speaking = false;
  P.mic.click(); await settle();
}
{ // the browser blocked the microphone
  gumPlan = () => Promise.reject(Object.assign(new Error("denied"), { name: "NotAllowedError" }));
  const opened = A.rec.open;
  await A.tap();
  gumPlan = null;
  eq([A.talk.state, A.said(), A.rec.open - opened], ["unavailable", T.TALK_TEXT.reason.blocked, 1], "blocked: unavailable, today's words, the voice page");
  eq(P.notice(), T.TALK_TEXT.reason.blocked, "the panel says the same words");
  await refuses(A, P, "blocked");
  P.mic.click(); await settle();
  eq([P.client.blocked, A.talk.state], [false, "live"], "the panel's switch succeeded: no longer blocked");
  P.mic.click(); await settle();
}
{ // speech recognition down: the panel's status read
  S.voiceIn = false;
  await P.api.refreshStatus();
  await settle();
  eq([A.talk.state, A.said()], ["unavailable", T.TALK_TEXT.reason.asrDown], "speech recognition down");
  eq(A.talk.button.getAttribute("aria-describedby"), A.talk.node.childNodes[1].id, "the reason is the button's description");
  ok(A.talk.node.childNodes[1].hidden && !A.talk.button.contains(A.talk.node.childNodes[1]), "a hidden description outside the button (not in its name)");
  await refuses(A, P, "speech recognition down");
  S.voiceIn = true;
  await P.api.refreshStatus();
  await settle();
  eq([A.talk.state, A.talk.button.getAttribute("aria-describedby")], ["off", null], "up again: off, no description");
}
{ // Day 1 package 6 (I5): speech recognition never set up on this machine says so in plain words
  S.voiceIn = false; S.notSetUp = true;
  await P.api.refreshStatus();
  await settle();
  eq([A.talk.state, A.said()], ["unavailable", "Voice is not set up on your machine yet. Typing works."], "voice not set up: the plain words");
  S.voiceIn = true; S.notSetUp = false;
  await P.api.refreshStatus();
  await settle();
  eq(A.talk.state, "off", "set up: off again");
}
{ // text only; unavailable wins over a start in flight
  await P.client.setMode("text_only");
  await settle();
  eq([A.talk.state, A.said()], ["unavailable", T.TALK_TEXT.reason.textOnly], "text only");
  await P.client.setMode("voice_text");
  await settle();
  eq(A.talk.state, "off", "a voice mode again");
  gumPlan = held;
  await A.tap();
  P.client.blocked = true; P.client.changed();
  eq(A.talk.state, "unavailable", "unavailable wins over asking");
  await P.client.micOff();
  P.client.blocked = false; P.client.changed();
  gumPlan = null; pending.length = 0;
}

// ---- 10. setDisabled: the composer's busy state ---------------------------------------------------------------------
{
  const aria = () => A.talk.button.getAttribute("aria-disabled");
  A.talk.setDisabled(true);
  const opened = A.rec.open, g = asked.getUserMedia;
  eq([aria(), A.talk.button.disabled], ["true", false], "busy: aria-disabled, never the disabled attribute (focus is kept)");
  A.talk.button.click(); await settle();
  eq([A.rec.open - opened, asked.getUserMedia - g, A.talk.state], [0, 0, "off"], "busy: a click does nothing");
  A.talk.setDisabled(false);
  eq(aria(), null, "not busy: no aria-disabled");
  await liveAgain();
  A.talk.button.focus();
  A.talk.setDisabled(true);
  eq(aria(), null, "busy but live: never disabled");
  await A.tap();
  eq([A.talk.state, aria(), A.talk.button.disabled, doc.activeElement === A.talk.button], ["off", "true", false, true],
    "a live capture is stopped by one tap even while busy; then aria-disabled, and the focus stays on the button");
  A.talk.setDisabled(false);
  eq(aria(), null, "not busy: enabled");
}

// ---- 11. dispose; a throwing host; a second panel -------------------------------------------------------------------
const stateWatch = [];
{
  const counted = new Map();
  const add = P.client.addEventListener.bind(P.client), rem = P.client.removeEventListener.bind(P.client);
  P.client.addEventListener = (t, fn, o) => { counted.set(t, (counted.get(t) ?? 0) + 1); add(t, fn, o); };
  P.client.removeEventListener = (t, fn, o) => { counted.set(t, (counted.get(t) ?? 0) - 1); rem(t, fn, o); };
  const C = control();
  eq(counted.get("state"), 1, "a control listens to the client's state once");
  C.talk.dispose();
  eq(counted.get("state"), 0, "dispose: the client's listener removed");
  eq([C.talk.button.listeners.size, C.slot.childNodes.length], [0, 0], "dispose: the click listener removed, the node gone");
  const n = C.rec.live.length;
  await liveAgain();
  eq(C.rec.live.length, n, "disposed: the page hears nothing more");
  C.talk.button.click();
  await settle();
  eq(C.rec.open, 0, "disposed: a click does nothing");
  { // L-e: a host whose onLive throws at mount: mountTalk throws, and nothing stays mounted
    const slot = new Node("div", doc);
    let thrown = null, onLiveCalls = 0, opened = 0;
    try {
      T.mountTalk(slot, { onOpenVoice: () => { opened += 1; }, onLive: () => { onLiveCalls += 1; throw new Error("a host's bug"); } });
    } catch (err) { thrown = err.message; }
    eq([thrown, onLiveCalls, slot.childNodes.length, counted.get("state")], ["a host's bug", 1, 0, 0],
      "onLive throws at mount: the error reaches the host, no node appended, no state listener left");
    stateWatch.push(() => onLiveCalls);   // read after a later panel mounts: no watcher stayed registered
  }
  P.client.addEventListener = add; P.client.removeEventListener = rem;
  // L1 and L7: a later panel while the first one captures; a host whose callback throws
  const D = control();
  D.talk.dispose();
  let calls = 0;
  const unwatchBad = UI.watchPanel(() => { calls += 1; if (calls > 1) throw new Error("a host's bug"); });   // throws for a later panel
  const S2 = server();
  const proto = EventTarget.prototype, real = proto.addEventListener;
  let stateListeners = 0;
  proto.addEventListener = function counting(type, fn, o) {
    if (this instanceof CLIENT.VoiceClient && type === "state") stateListeners += 1;
    return real.call(this, type, fn, o);
  };
  captures.length = 0;
  const r = S.count("capture", "release"), nA = A.rec.live.length, liveTrack = tracks[0];
  let P2;
  try { P2 = panel(S2); } finally { proto.addEventListener = real; }
  unwatchBad();
  ok(P2.api && P2.api.client && P2.root.__nsfVoice === P2.api, "a watcher that throws does not break the panel's mount");
  await settle();
  eq([P.client.micOn, liveTrack.readyState, captures.map((c) => c.on), S.count("capture", "release") - r],
    [false, "ended", [false], 1], "a later panel ends the earlier panel's capture first (no capture goes on unfollowed)");
  eq([A.rec.live.slice(nA), A.talk.state, B.talk.state], [[false], "off", "off"], "the controls follow the later panel, and the page hears not-live");
  eq(stateListeners, 3, "the later panel: its own render and the two live controls; nothing from the disposed ones");
  eq(stateWatch.map((f) => f()), [1], "the control whose mount threw is not told of the later panel (no watcher left)");
  eq([D.rec.live, D.talk.state], [[true], "live"], "disposed (mounted while live): a later panel does not reach it, it keeps what it last said");
  P2.api.stop();
  ok(P.api === UI.mountVoice(P.root, S.transport, {}), "one panel per root: mounting again gives the same handle");
}

// ---- 12. Pocket: the page hidden ends the capture and a start in flight; not on HTTPS -----------------------------------
{
  const SP = server();
  SP.consented = true;
  const PP = panel(SP, { pocket: true });
  PP.S = SP;
  await settle();
  PP.session().click(); await settle();
  PP.mic.click(); await settle();
  eq([A.talk.state, PP.client.consentedHere, SP.count("consent")], ["live", true, 0], "Pocket: the control follows Pocket's panel; a capture started here counts as given here");
  captures.length = 0;
  const n = A.rec.live.length;
  doc.hidden = true;
  doc.dispatchEvent(new Event("visibilitychange"));
  await settle();
  doc.hidden = false;
  eq([A.talk.state, A.rec.live.slice(n), captures.map((c) => c.on)], ["off", [false], [false]], "Pocket: the page hidden stops it, the page hears not-live");
  await A.tap();
  eq(A.talk.state, "live", "so the control may start it again");
  await A.tap();
  // a start in flight when the page goes to the background
  gumPlan = held;
  captures.length = 0;
  await A.tap();
  doc.hidden = true;
  doc.dispatchEvent(new Event("visibilitychange"));
  await settle();
  doc.hidden = false;   // back before the browser answers: the start was cancelled when the page went away
  pending.at(-1).give();
  await settle();
  eq([PP.client.micOn, PP.client.starting, pending.at(-1).tracks[0].readyState, captures], [false, false, "ended", []], "Pocket hidden during a start: cancelled, never live");
  // hidden when the browser answers, with no event in between: the answer is not used either
  doc.hidden = false;
  await A.tap();
  doc.hidden = true;
  pending.at(-1).give();
  await settle();
  doc.hidden = false;
  gumPlan = null;
  eq([PP.client.micOn, pending.at(-1).tracks[0].readyState, captures], [false, "ended", []], "Pocket: a page hidden when the browser answers: not live");
  pending.length = 0;
  PP.api.stop();
  win.isSecureContext = false;
  const Q = control("pocket");
  win.isSecureContext = true;
  eq([Q.talk.state, Q.said()], ["unavailable", T.TALK_TEXT.reason.insecure.pocket], "not on HTTPS: Pocket's own sentence");
  await refuses(Q, null, "not on HTTPS");
  Q.talk.dispose();
}

// ---- 13. the words and events of commit 313c012, unchanged ---------------------------------------------------------
{
  const VUI = "src/neuroscifi/voice/web/voice-ui.mjs", VC = "src/neuroscifi/voice/web/voice-client.mjs";
  eq(BASE.COMMIT, "313c012", "the stored baseline is the commit before 5C");
  for (const [rel, sentences] of Object.entries(BASE.SENTENCES)) {
    const now = read(rel);
    ok(sentences.length > 20, `${rel}: the baseline holds its sentences`);
    eq(sentences.filter((s) => !now.includes(s)), [], `${rel}: every sentence of 313c012 is still there`);
  }
  eq(T.TALK_TEXT.talk, STATE.TEXT.both.talk, "Talk is the composer's word");
  ok(read("src/neuroscifi/presence/web/shell.mjs").includes(`microphone: '${T.TALK_TEXT.live}'`), "Microphone on is the chip's word");
  eq([T.TALK_TEXT.asking, T.TALK_TEXT.speaking], ["Waiting for microphone permission", "reply playing"], "the two new words (5C), pinned");
  ok(!Object.values(T.TALK_TEXT).some((w) => typeof w === "string" && /NeuroS/.test(w)), "no product name in the control (brand rule: only where a sentence needs it)");
  ok(read(VUI).includes(`"${T.TALK_TEXT.reason.blocked}"`), "the blocked sentence is the panel's");
  ok(read("src/neuroscifi/voice/web/pocket-voice.mjs").includes(`"${T.TALK_TEXT.reason.insecure.pocket}"`), "Pocket's HTTPS sentence");
  ok(read(VC).includes(`"${T.TALK_TEXT.reason.insecure.console}"`), "the client's secure-context sentence");
  eq(T.TALK_TEXT.reason.asrDown, CLIENT.ASR_DOWN, "speech recognition down: the client's sentence");
  eq(T.TALK_TEXT.reason.textOnly, "No microphone and no speech; works without any voice service.", "text only: the mode's own words");
  ok(read(VC).includes(BASE.CAPTURE_EVENT), "nsf:capture is sent exactly as at 313c012");
  ok(read(VC).includes(BASE.VOICE_DETAIL), "nsf:voice's detail is built exactly as at 313c012");
  // every send site's line, compared with 313c012's: the same lines, less the one the fix round removed (L3: the
  // "every track ended" handler now ends the capture through micOff(), whose existing "off" is sent once). No line
  // moved into another form, none added.
  const SITE = /sendCapture\("voice", (true|false)\)|this\.presence\(|this\._report\(/g;
  const sites = (src) => src.split("\n").flatMap((l) => (l.match(SITE) ?? []).map(() => l.trim()));
  const REMOVED = 'if (this.stream === stream && this.micOn && !this.tracksLive()) sendCapture("voice", false);';
  eq(BASE.SEND_SITES.length, 25, "313c012 had 25 send sites");
  ok(BASE.SEND_SITES.includes(REMOVED), "the removed line was one of them");
  const expected = [...BASE.SEND_SITES];
  expected.splice(expected.indexOf(REMOVED), 1);
  eq([...sites(read(VC))].sort(), expected.sort(), "every send site of 313c012 is there, word for word, less the one removed");
  const src = read("src/neuroscifi/voice/web/voice-talk.mjs");
  ok(!/getUserMedia|permissions|enumerateDevices|innerHTML|\.style\b|aria-live|role:/.test(src.replace(/^\s*\/\/.*$/gm, "")),
    "the control asks the browser nothing, writes no HTML or style, and adds no live region");
}

// ---- 14. the CSS ---------------------------------------------------------------------------------------------------
{
  const css = read("src/neuroscifi/voice/web/voice.css");
  const rule = (sel) => { const m = new RegExp(`(^|\\n|\\})${sel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\{([^}]*)\\}`).exec(css); assert.ok(m, sel); return m[2]; };
  const btn = rule(".nsfv-talk");
  ok(/inline-size:var\(--control-h,44px\)/.test(btn) && /block-size:var\(--control-h,44px\)/.test(btn), "a 44 px target (§7.3)");
  ok(/inline-size:36px/.test(rule(".nsfv-talk-disc")) && /block-size:36px/.test(rule(".nsfv-talk-disc")), "a 36 px disc (§7.3)");
  ok(/outline:var\(--focus-w,3px\) solid var\(--focus/.test(rule(".nsfv-talk:focus-visible")) && /outline-offset:var\(--focus-gap,2px\)/.test(rule(".nsfv-talk:focus-visible")), "a 3 px focus ring 2 px off (§7.2)");
  ok(/@media \(prefers-reduced-motion:reduce\)\{:root:not\(\[data-motion=full\]\) \.nsfv-talk\{transition:none\}/.test(css) && /:root\[data-motion=reduce\] \.nsfv-talk\{transition:none\}/.test(css), "reduced motion: no transition (§6.7), the device's or the person's choice (ADR-154)");
  const forced = /@media \(forced-colors:active\)\{([\s\S]*?)\n\}/.exec(css.slice(css.indexOf(".nsfv-talk-wrap")));
  ok(forced && /\[data-state="live"\][^{]*\{[^}]*background:Highlight/.test(forced[1]) && /border:1px solid ButtonText/.test(forced[1]), "forced colours: a border, and the live state filled with Highlight (§6.9)");
  const off = rule('.nsfv-talk[aria-disabled="true"]');
  ok(/cursor:not-allowed/.test(off) && /color:var\(--ink-muted,#555\)/.test(off) && !/opacity/.test(off), "busy: the disabled look comes from aria-disabled, in grays (an ink token, no hue); the button itself is not dimmed, so its focus ring keeps full contrast");
  ok(/opacity:\.55/.test(rule('.nsfv-talk[aria-disabled="true"] .nsfv-talk-disc')), "busy: the disc dims");
  ok(/background:transparent/.test(rule("button.nsfv-talk:hover:not(:disabled)")), "the shared button hover background never paints the 44 px target");
  ok(!/\.nsfv-talk:disabled/.test(css), "the control has no :disabled look (it is never disabled)");
  ok(forced && /\[aria-disabled="true"\]\{color:GrayText/.test(forced[1]), "forced colours: busy is GrayText");
  ok(/\[data-state="asking"\][^{]*\{border:2px dashed/.test(css) && /\[data-state="speaking"\][^{]*\{border:2px dotted/.test(css), "asking and speaking differ by shape");
}

// ---- 15. Pocket: Dictate folded into the icon (owner decision ASK-ANSWERS); the console's control unchanged ---------
{
  const slot = new Node("div", doc);
  doc.body.append(slot);
  const rec = { open: 0, dictate: 0, live: [] };
  const talk = T.mountTalk(slot, { app: "pocket", onOpenVoice: () => { rec.open += 1; }, onLive: (v) => rec.live.push(v),
    onDictate: () => { rec.dictate += 1; } });
  const name = () => one(talk.button, "nsfv-vh").textContent;
  const C = { talk, tap: async () => { talk.button.click(); await settle(); } };
  eq([name(), talk.button.getAttribute("data-state")], [T.TALK_TEXT.talk, A.talk.button.getAttribute("data-state")],
    "by default the voice control, as on the console: named Talk, the panel's state");
  talk.setDictation({ live: true });
  eq(name(), T.TALK_TEXT.talk, "live without on changes nothing");
  talk.setDictation({ on: true });
  const g = asked.getUserMedia, acq = S.count("capture", "acquire"), lives = rec.live.length;
  eq([name(), talk.state, glyph(C)], [T.TALK_TEXT.dictate, "off", glyph(A)], "dictation on: named Dictate, the microphone at rest");
  eq(T.TALK_TEXT.dictate, "Dictate", "today's word of Pocket's Dictate button");
  await C.tap();
  eq([rec.dictate, rec.open, asked.getUserMedia - g, S.count("capture", "acquire") - acq], [1, 0, 0, 0],
    "a tap dictates (the page's onDictate): no voice page, no capture of the panel, no lease");
  talk.setDictation({ on: true, live: true });
  eq([name(), talk.state, talk.button.getAttribute("data-state")], [T.TALK_TEXT.live, "live", "live"],
    "listening: the live state on the icon, named Microphone on");
  ok(/M2 8v5M22 8v5$/.test(glyph(C)), "listening: the live glyph, told apart by shape");
  eq([rec.live.length - lives, talk.live], [0, false], "dictation is not the panel's capture: onLive and live stay as they were");
  talk.setDisabled(true);
  await C.tap();
  eq([rec.dictate, talk.button.getAttribute("aria-disabled")], [2, null], "a second tap stops it, even while busy (never disabled while live)");
  talk.setDictation({ on: true, live: false });
  await C.tap();
  eq([rec.dictate, talk.button.getAttribute("aria-disabled")], [2, "true"], "busy and not listening: a tap does nothing");
  talk.setDisabled(false);
  await liveAgain();
  eq([talk.state, name()], ["live", T.TALK_TEXT.live], "a live capture of the panel wins over dictation: shown live");
  await C.tap();
  eq([rec.dictate, A.talk.state, talk.state, name()], [2, "off", "off", T.TALK_TEXT.dictate],
    "and the tap stops the panel's capture, not dictation; then Dictate again");
  talk.setDictation({ on: false });
  eq(name(), T.TALK_TEXT.talk, "dictation off: Talk again");
  eq(one(A.talk.button, "nsfv-vh").textContent, T.TALK_TEXT.talk, "the console's control is untouched");
  // fix round 1 of ASK-B, C2: the start in flight (the page checks the device before it listens), seen and named, and
  // a tap then is the page's own (it cancels the start); never while busy blocks it
  talk.setDictation({ on: true, starting: true });
  eq([name(), talk.state, talk.button.getAttribute("data-state")], [T.TALK_TEXT.dictateStarting, "asking", "asking"],
    "starting: named Starting dictation, the dashed ring of a start in flight (shape, not hue)");
  eq(T.TALK_TEXT.dictateStarting, "Starting dictation", "its words");
  const d0 = rec.dictate;
  talk.setDisabled(true);
  // fix round 2 of ASK-B, L6: a tap cancels it, so it is an enabled control named "Starting dictation", busy or not
  eq(talk.button.getAttribute("aria-disabled"), null, "starting, even while busy: not aria-disabled (a tap cancels)");
  await C.tap();
  eq([rec.dictate - d0, rec.open], [1, 0], "a tap while starting is the page's (it cancels), even while busy; no voice page");
  talk.setDisabled(false);
  talk.setDictation({ on: true, live: true, starting: true });
  eq(talk.state, "live", "listening wins over starting");
  talk.setDictation({ on: false, starting: true });
  eq(name(), T.TALK_TEXT.talk, "starting without on changes nothing");
  talk.dispose();
}

// ---- 16. a partial voice_status reply (fix round 1 of ASK-B, B2): each part it lacks reads as off, no page error ----
{
  const partial = [[{ voice: true }, false, false], [{ voice: true, available: { voice_in: true } }, true, false],
    [{ available: {}, engines: { asr: { state: "ready" } }, settings: null }, false, false]];
  for (const [reply, vin, vout] of partial) {
    const st = UI.statusOf(reply);
    eq([st.available.voice_in, st.available.voice_out, st.engines.tts.state, st.voices, st.settings.transcript_visible, st.capture.held],
      [vin, vout, "off", [], false, false], `statusOf(${JSON.stringify(reply)}): what it lacks is off`);
  }
  const full = S.status();
  eq(UI.statusOf(full).available, full.available, "a full reply reads as it is");
  // fix round 2 of ASK-B, L2: only true is "available"; a reply that is null or not an object reads as an empty one
  for (const v of ["unknown", "false", 1, "true", {}]) {
    const st = UI.statusOf({ available: { voice_in: v, voice_out: v } });
    eq([st.available.voice_in, st.available.voice_out], [false, false], `statusOf: ${JSON.stringify(v)} is not available`);
  }
  for (const reply of [null, undefined, "voice", 7, true, [1, 2]]) {
    const st = UI.statusOf(reply);
    eq([st.available.voice_in, st.available.voice_out, st.engines.asr.state, st.voices], [false, false, "off", []],
      `statusOf(${JSON.stringify(reply)}): read as an empty reply`);
  }
  const SQ = server();
  const PQ = panel(SQ, { pocket: true });
  await settle();
  for (const [reply, vin, vout] of [...partial, [null, false, false], ["voice", false, false], [{ available: { voice_in: "unknown", voice_out: 1 } }, false, false]]) {
    SQ.status = () => reply;
    let thrown = null;
    try { await PQ.api.refreshStatus(); } catch (err) { thrown = err.message; }
    eq([thrown, PQ.client.voiceIn, PQ.client.voiceOut], [null, vin, vout], `the panel reads ${JSON.stringify(reply)} with no error`);
    eq(T.talkState(PQ.client).reason, vin ? null : "asrDown", "and the icon follows what the reply says");
  }
  PQ.api.stop();
}

A.talk.dispose(); B.talk.dispose();
P.api.stop();
console.log(`voice talk check ok: ${checks} checks`);
process.exit(0);
