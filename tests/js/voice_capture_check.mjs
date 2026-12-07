// 3B fix round, item 6 (review M5): the shell's chip and the microphone. Once getUserMedia has given a live
// microphone, the chip's "on" event is sent at once; when setting up the capture then fails (the worklet module or
// the worklet node), the tracks stop, the voice panel gives its capture lease back, "off" is sent and the error goes
// on. The guided voice check also stops its tracks when the page is hidden, not only the chip. No real microphone:
// getUserMedia, the audio context and the worklet are stand-ins.
import assert from "node:assert/strict";
import { VoiceClient } from "../../src/neuroscifi/voice/web/voice-client.mjs";
import "./served_paths.mjs";   // voice-check.mjs imports the agent's words from /presence/ (package W)
const { VoiceCheck } = await import("../../src/neuroscifi/voice/web/voice-check.mjs");

const win = new EventTarget();
win.isSecureContext = true;
const captures = [];
win.addEventListener("nsf:capture", (e) => captures.push({ ...e.detail }));
globalThis.window = win;

let workletNode = () => ({ port: { postMessage() {} }, connect() {}, disconnect() {} });
globalThis.AudioWorkletNode = function AudioWorkletNode() { return workletNode(); };

let tracks = [];
const track = () => ({ readyState: "live", stops: 0, stop() { this.stops += 1; this.readyState = "ended"; },
                       addEventListener() {}, getSettings: () => ({}), label: "stand-in" });
Object.defineProperty(globalThis, "navigator", { configurable: true, value: { mediaDevices: {
  async getUserMedia() { tracks = [track()]; return { getTracks: () => tracks, getAudioTracks: () => tracks }; },
} } });

function context({ addModule }) {
  const node = () => ({ connect() {}, disconnect() {} });
  return { sampleRate: 48000, async resume() {}, audioWorklet: { addModule }, createMediaStreamSource: node,
           createAnalyser: () => ({ ...node(), fftSize: 0 }) };
}

function transport() {
  const posts = [];
  return { posts, kind: "console", async get() { return {}; },
           async post(op, body) { posts.push([op, body.action]); return op === "capture" ? { granted: true } : {}; } };
}

function client(ctx) {
  const t = transport();
  const c = new VoiceClient(t, { deviceId: "dev-capture-check" });
  c.session = "s1"; c.mode = "voice_text"; c.consented = true;
  c._ensureContext = () => ctx;
  return { c, t };
}

let checks = 0;

for (const [what, setup] of [
  ["the worklet module fails to load", () => context({ async addModule() { throw new Error("module failed"); } })],
  ["the worklet node cannot be made", () => {
    workletNode = () => { throw new Error("node failed"); };
    return context({ async addModule() {} });
  }],
]) {
  captures.length = 0;
  const { c, t } = client(setup());
  await assert.rejects(c.micOnNow(), /failed/, `voice panel, ${what}: the error goes on to the caller`);
  assert.deepEqual(captures, [{ source: "voice", kind: "microphone", on: true }, { source: "voice", kind: "microphone", on: false }],
    `voice panel, ${what}: "on" right after getUserMedia, then "off"`);
  assert.deepEqual(tracks.map((x) => x.readyState), ["ended"], `voice panel, ${what}: the tracks are stopped`);
  assert.deepEqual(t.posts, [["capture", "acquire"], ["capture", "release"]], `voice panel, ${what}: the lease is given back`);
  assert.equal(c.micOn, false, `voice panel, ${what}: the client does not say the microphone is on`);
  assert.equal(c.stream, null, `voice panel, ${what}: no stream is kept`);
  workletNode = () => ({ port: { postMessage() {} }, connect() {}, disconnect() {} });
  checks += 6;
}

{ // the voice panel's success path: "on" once, the microphone kept
  captures.length = 0;
  const { c } = client(context({ async addModule() {} }));
  c._levelLoop = () => {}; c._report = () => {}; c._renewLease = () => {};
  await c.micOnNow();
  assert.deepEqual(captures, [{ source: "voice", kind: "microphone", on: true }]);
  assert.equal(c.micOn, true);
  await c.micOff();
  assert.deepEqual(captures.map((x) => x.on), [true, false], "micOff turns the chip off");
  checks += 3;
}

for (const [what, setup] of [
  ["the worklet module fails to load", () => context({ async addModule() { throw new Error("module failed"); } })],
  ["the worklet node cannot be made", () => {
    workletNode = () => { throw new Error("node failed"); };
    return context({ async addModule() {} });
  }],
]) {
  captures.length = 0;
  const ctx = setup();
  const check = new VoiceCheck(transport(), { _ensureContext: () => ctx, _workletLoaded: false }, { surface: "console" });
  await assert.rejects(check.micOn(), /failed/, `voice check, ${what}: the error goes on to the caller`);
  assert.deepEqual(captures, [{ source: "voice-check", kind: "microphone", on: true }, { source: "voice-check", kind: "microphone", on: false }],
    `voice check, ${what}: "on" right after getUserMedia, then "off"`);
  assert.deepEqual(tracks.map((x) => x.readyState), ["ended"], `voice check, ${what}: the tracks are stopped`);
  assert.equal(check.stream, null, `voice check, ${what}: no stream is kept`);
  workletNode = () => ({ port: { postMessage() {} }, connect() {}, disconnect() {} });
  checks += 4;
}

{ // the voice check's pagehide: the tracks stop as well as the chip going off
  captures.length = 0;
  const ctx = context({ async addModule() {} });
  const check = new VoiceCheck(transport(), { _ensureContext: () => ctx, _workletLoaded: false }, { surface: "console" });
  const r = await check.micOn();
  assert.equal(r.granted, true);
  assert.deepEqual(captures.map((x) => x.on), [true]);
  win.dispatchEvent(new Event("pagehide"));
  assert.deepEqual(captures.map((x) => x.on), [true, false], "pagehide turns the chip off");
  assert.deepEqual(tracks.map((x) => x.readyState), ["ended"], "pagehide stops the tracks");
  checks += 4;
}

console.log(`voice capture check ok: ${checks} checks`);
