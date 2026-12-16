// Package B of the conversation bubble (docs/voice/STREAMING_AND_TRANSCRIPTS.md §7): the voice client's "heard" and
// "spoken" events and their way to the page through the compact control (voice-talk.mjs onHeard / onSpoken). No
// microphone, no speaker, no server: the transport, the audio context and the voice panel are stand-ins.
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

// voice-talk.mjs follows the page's voice panel through voice-ui.mjs watchPanel: a stand-in panel registry here
registerHooks({
  resolve(specifier, context, next) {
    if (specifier === "./voice-ui.mjs" && String(context.parentURL).endsWith("/voice-talk.mjs")) {
      const src = "export const MODE_TEXT = { text_only: ['Text only', 'Text only.'] };" +
        "export function watchPanel(fn) { (globalThis.__watchers ||= new Set()).add(fn);" +
        " if (globalThis.__panel) fn(globalThis.__panel); return () => globalThis.__watchers.delete(fn); }";
      return { url: "data:text/javascript," + encodeURIComponent(src), shortCircuit: true };
    }
    return next(specifier, context);
  },
});

const win = new EventTarget();
win.isSecureContext = true;
globalThis.window = win;
const voiceEvents = [];
win.addEventListener("nsf:voice", (e) => voiceEvents.push(e.detail));
const { VoiceClient, agree } = await import("../../src/neuroscifi/voice/web/voice-client.mjs");
const { mountTalk } = await import("../../src/neuroscifi/voice/web/voice-talk.mjs");

let checks = 0;
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks += 1; };
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));

function client(answers = []) {
  const t = { kind: "console", answers, posts: [],
    async post(op, body) { t.posts.push([op, body]); return op === "capture" ? { granted: true } : {}; },
    async get() { return { events: [], active: false }; },
    async audio(headers) {
      const next = t.answers.shift();
      if (next instanceof Error) throw next;
      return typeof next === "function" ? next(headers) : next || { status: "buffered" };
    },
    async speech() { return new ArrayBuffer(8); } };
  const c = new VoiceClient(t, { deviceId: "dev-heard-check" });
  c.session = "s1"; c.mode = "voice_text"; c.consented = true; c.micOn = true;
  const heard = [];
  c.addEventListener("heard", (e) => heard.push(e.detail));
  return { c, t, heard };
}
async function chunk(c, utt, final = false) {   // one upload of the open utterance, as _frame sends it
  c.vad.utt = utt;
  c.vad.frames.push(new Int16Array(320));
  c._send(final, final ? performance.now() : undefined);
  await c.queue;
}
const seg = (utterance, status, text, extra = {}) => ({ type: "transcript", seq: 1, segment: { utterance, status, text,
  speaker: "user", source: "asr" }, ...extra });

// ---- local agreement ----------------------------------------------------------------------------------------------------
{
  const st = { settled: [], prev: [] };
  eq(agree(st, "what is the"), { settled: "", text: "what is the" }, "one reading settles nothing");
  eq(agree(st, "what is the boiling"), { settled: "what is the", text: "what is the boiling" }, "two agree on 3 words");
  eq(agree(st, "What is the boiling point"), { settled: "What is the boiling", text: "What is the boiling point" },
     "agreed words take the newest form (case, punctuation)");
  eq(agree(st, "What is a boiling point of"), { settled: "What is the boiling", text: "What is the boiling point of" },
     "a reading that disagrees never takes a settled word back");
}

// ---- heard: readings in order from both ways, then the final replaces everything -------------------------------------------
{
  const { c, heard } = client([{ status: "provisional", text: "what is the", reading: 1 },
                               { status: "provisional", text: "what is the boiling", reading: 2 },   // also came by event
                               { status: "final", text: "What is the boiling point of water?" }]);
  await chunk(c, "uA");
  c._event(seg("uA", "provisional", "what is the boiling", { reading: 2 }));   // the event is first this time
  await chunk(c, "uA");                                                       // the same reading by the chunk: once
  c._event(seg("uA", "provisional", "what is", { reading: 1 }));             // older: dropped
  await chunk(c, "uA", true);
  c._event(seg("uA", "provisional", "what is the boiling point", { reading: 3 }));   // after the final: dropped
  c._event(seg("uA", "final", "What is the boiling point of water?"));           // the final again: once
  eq(heard, [
    { utterance: "uA", text: "what is the", settled: "", final: false },
    { utterance: "uA", text: "what is the boiling", settled: "what is the", final: false },
    { utterance: "uA", text: "What is the boiling point of water?", settled: "What is the boiling point of water?", final: true },
  ], "provisional in reading order, never older after newer, nothing after the final");
  eq(voiceEvents.every((d) => !("text" in d) && !("utterance" in d)), true, '"nsf:voice" carries no words');
}

// ---- withdrawn: refused, too short, noise, recognition failed, mic off, dropped, forgotten --------------------------------------
for (const [what, last] of [["too short", { status: "too_short" }], ["noise", { status: "empty" }],
                            ["recognition failed", { status: "asr_failed", error: "unreachable" }],
                            ["refused", Object.assign(new Error("consent required"), { status: 409 })]]) {
  const { c, heard } = client([{ status: "provisional", text: "hm", reading: 1 }, last]);
  await chunk(c, "uB");
  await chunk(c, "uB", !(last instanceof Error));
  c._event(seg("uB", "provisional", "hm hm", { reading: 2 }));
  eq(heard.map((h) => [h.text, h.final]), [["hm", false], ["", true]], `${what}: the words shown are withdrawn once`);
}
// one failed live reading alone: the microphone stays on and the final still comes; the second in a row turns it off
{
  const { c, heard } = client([{ status: "provisional", text: "how long", reading: 1 },
    { status: "provisional_failed", error: "unreachable", failures: 1 }, { status: "final", text: "How long is it?" }]);
  await chunk(c, "uF"); await chunk(c, "uF");
  eq(c.micOn, true, "one failed reading: the microphone stays on");
  await chunk(c, "uF", true);
  eq(heard.map((h) => [h.text, h.final]), [["how long", false], ["How long is it?", true]], "nothing withdrawn, the final words come");
  const two = client([{ status: "provisional_failed", error: "unreachable", failures: 2 }]).c;
  await chunk(two, "uG");
  eq(two.micOn, false, "two failed readings in a row: recognition is down, the microphone goes off");
}
{
  const { c, heard } = client([{ status: "empty" }]);
  await chunk(c, "uC", true);
  eq(heard, [], "an utterance that showed nothing withdraws nothing");
}
{
  const { c, heard } = client([{ status: "provisional", text: "turn the", reading: 1 }]);
  await chunk(c, "uD");
  c.vad.active = c.vad.confirmed = true;
  await c.micOff();
  c._event(seg("uD", "provisional", "turn the light", { reading: 2 }));
  eq(heard.map((h) => [h.text, h.final]), [["turn the", false], ["", true]], "mic off mid-utterance: withdrawn");
}
{
  const { c, heard } = client([{ status: "provisional", text: "you", reading: 1 }, { status: "provisional", text: "and so", reading: 1 }]);
  await chunk(c, "uE");
  c._event({ type: "transcript_dropped", seq: 2, utterance: "uE" });
  c.vad.utt = null;
  await chunk(c, "uF");
  c._event({ type: "forgotten", seq: 3, new_session: "s2" });
  eq(heard.map((h) => [h.utterance, h.text, h.final]),
     [["uE", "you", false], ["uE", "", true], ["uF", "and so", false], ["uF", "", true]], "dropped and forgotten: withdrawn");
}
{
  const { c, heard } = client([{ status: "provisional", text: "go on", reading: 1 }, { status: "duplicate", seq: 1 }]);
  await chunk(c, "uG");
  await chunk(c, "uG", true);                       // the final's answer was lost; its repeat says duplicate
  c._event(seg("uG", "final", "Go on."));
  eq(heard.map((h) => [h.text, h.final]), [["go on", false], ["Go on.", true]], "a duplicate final waits for the event");
}

{
  // a reply about a research task (the "reply" event's reply.task_id): every sentence names it, so the page binds the
  // voice turn to that task and hands its finished report to the bubble (ADR-149)
  const { c } = client();
  audio(c, 0.02);
  const spoken = [];
  c.addEventListener("spoken", (e) => spoken.push(e.detail));
  c.mode = "voice_text";
  c._event({ type: "reply", reply: { intent: "research_result", task_id: "task-7", source: "template" },
              turn: { id: "r7", sentences: 2, sentence_text: ["It is 412 km long.", "More is on screen."] } });
  await sleep(200);
  eq(spoken.map((s) => [s.turn, s.n, s.task]), [["r7", 0, "task-7"], ["r7", 1, "task-7"]], "spoken carries the reply's task");
}
// ---- spoken: each sentence when its audio starts; none for one stopped before it began ---------------------------------------
function audio(c, seconds) {
  const t0 = performance.now();
  const ctx = { get currentTime() { return (performance.now() - t0) / 1000; }, async resume() {},
                async decodeAudioData() { return { duration: seconds }; },
                createBufferSource: () => ({ connect() {}, start() {}, stop() {}, disconnect() {}, onended: null }) };
  c._ensureContext = () => ctx;
  c.gain = {};
  c._levelLoop = () => {};
}
{
  const { c } = client();
  audio(c, 0.05);
  const spoken = [];
  c.addEventListener("spoken", (e) => spoken.push(e.detail));
  const begun = performance.now();
  await c._play({ id: "r1", sentences: 3, sentence_text: ["One.", "Two.", "Three."] });
  await sleep(300);
  eq(spoken.map((s) => [s.turn, s.n, s.text, s.duration]), [["r1", 0, "One.", 50], ["r1", 1, "Two.", 50], ["r1", 2, "Three.", 50]],
     "every sentence, in order, with its words");
  eq(spoken.map((s) => s.task), [null, null, null], "a reply about no task: task null");
  const gaps = spoken.map((s) => Math.round(s.at - begun));
  eq(gaps.every((g, i) => i === 0 || g - gaps[i - 1] >= 45), true, `back to back, 50 ms apart: ${gaps}`);
}
{
  const { c } = client();
  audio(c, 0.2);
  const spoken = [];
  c.addEventListener("spoken", (e) => spoken.push(e.detail));
  await c._play({ id: "r2", sentences: 3, sentence_text: ["First.", "Second.", "Third."] });
  await sleep(80);
  c.stopSpeaking("barge_in");
  await sleep(400);
  eq(spoken.map((s) => s.n), [0], "a barge-in: no sentence that had not begun");
}

// ---- the compact control hands both to the page; nsf:voice never carries them ---------------------------------------------------
function fakeDoc() {
  const doc = { defaultView: { isSecureContext: true, navigator: { mediaDevices: {} } } };
  const make = () => {
    const n = { attrs: new Map(), kids: [], listeners: new Map(), textContent: "", ownerDocument: doc,
      setAttribute(k, v) { n.attrs.set(k, String(v)); }, getAttribute(k) { return n.attrs.get(k) ?? null; },
      removeAttribute(k) { n.attrs.delete(k); }, append(...k) { n.kids.push(...k); },
      addEventListener(t, f) { n.listeners.set(t, f); }, removeEventListener(t) { n.listeners.delete(t); }, remove() {} };
    return n;
  };
  doc.createElement = make;
  doc.createElementNS = make;
  return { doc, parent: make() };
}
{
  const { c } = client();
  globalThis.__panel = { client: c, async startMic() {}, async stopMic() {} };
  const { parent } = fakeDoc();
  const got = { heard: [], spoken: [] };
  const talk = mountTalk(parent, { onHeard: (d) => got.heard.push(d), onSpoken: (d) => got.spoken.push(d) });
  c.emit("heard", { utterance: "u1", text: "hello", settled: "", final: false });
  c.emit("spoken", { turn: "r1", n: 0, text: "Hi.", at: 1, duration: 2 });
  const { c: other } = client();                    // the panel's client changes: the control follows it
  for (const fn of globalThis.__watchers) fn({ client: other });
  c.emit("heard", { utterance: "u2", text: "old client", settled: "", final: false });
  other.emit("heard", { utterance: "u3", text: "new client", settled: "", final: false });
  talk.dispose();
  other.emit("heard", { utterance: "u4", text: "after dispose", settled: "", final: false });
  eq(got.heard.map((h) => h.text), ["hello", "new client"], "onHeard follows the panel's client and stops at dispose");
  eq(got.spoken, [{ turn: "r1", n: 0, text: "Hi.", at: 1, duration: 2 }], "onSpoken hands the sentence over as it is");
}
eq(voiceEvents.length > 0 && voiceEvents.every((d) => Object.keys(d).every((k) =>
  ["mic_capturing", "speaking", "output_muted", "mode", "level", "interrupted"].includes(k))), true,
  '"nsf:voice" keeps its fields: no words');
console.log(`voice heard check ok (${checks} checks)`);
process.exit(0);
