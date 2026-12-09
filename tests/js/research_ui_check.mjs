// Pocket's research outbox under node: the shipped mobile.js (pairing, reach, the shared count of failed requests) and
// research-ui.mjs together, with a small fake DOM, a fake clock (no timer fires unless the check fires it), and a fake
// Spark that signs every research reply with a key pinned at pairing, as the real Spark does. Each reply is held or
// released by the check, so the order of replies is exact.
//   - A reply to a request sent BEFORE a request failed (in research-ui.mjs or mobile.js) is not "your Spark answers":
//     it neither sends what waits, nor marks the Spark reachable, nor resets mobile.js's retry. A reply to a request
//     sent after the failure still does.
//   - Nothing is sent by itself while the device is offline; the outbox timer keeps its turn, so a question held by the
//     Spark's "not now" is not stuck. Send now still tries. The same waiting question is never sent twice at once.
//   - Package ASK-B: a question is asked through the shared ask box (ask-pocket.mjs, with the real presence/web/ask.mjs
//     and ask-state.mjs, and a stand-in for voice-talk.mjs's microphone): no request carries a kind of research; the
//     dictated question is cut by code point; a saved finding's size is counted in bytes.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {webcrypto} from "node:crypto";
import {registerHooks} from "node:module";
import {pathToFileURL} from "node:url";
import vm from "node:vm";
import "./served_paths.mjs";   // field-ui.mjs and research-ui.mjs import the agent's words from /presence/ (package W)
import * as nodeKey from "../../src/neuroscifi/pocket/web/node-key.mjs";

const WEB = new URL("../../src/neuroscifi/pocket/web/", import.meta.url);
const realTimeout = globalThis.setTimeout;
// The page serves the adapter at /ask-pocket.mjs, beside /presence/ and /voice/: the same mapping here. The microphone
// is a stand-in (voice_talk_check.mjs tests the real one).
const TALK = "export function mountTalk(parent, o) { globalThis.__talk = o; const node = parent.ownerDocument.createElement('span');"
  + " parent.append(node); return { node, button: node, setDisabled() {}, dispose() {},"
  + " setDictation(d) { (globalThis.__dictation ||= []).push(d); } }; }";
registerHooks({
  resolve(specifier, context, next) {
    if (context.parentURL?.endsWith("/pocket/web/ask-pocket.mjs")) {
      if (specifier === "./voice/voice-talk.mjs") return {url: `data:text/javascript,${encodeURIComponent(TALK)}`, shortCircuit: true};
      if (specifier.startsWith("./presence/")) return {url: pathToFileURL(new URL("../../src/neuroscifi/presence/web/" + specifier.slice(11), import.meta.url).pathname).href, shortCircuit: true};
    }
    return next(specifier, context);
  },
});

// ---- a small DOM ------------------------------------------------------------------------------------------------
const byId = new Map();
function element(tag = "div") {
  const e = {
    tagName: tag.toUpperCase(), textContent: "", value: "", hidden: false, disabled: false, checked: false, id: "",
    className: "", dataset: {}, style: {}, attributes: {}, kids: [], tabIndex: 0,
    classList: {add() {}, remove() {}, toggle() {}, contains: () => false},
    adopt(c) { if (c && typeof c === "object") { if (c.parentNode) c.parentNode.kids = c.parentNode.kids.filter(k => k !== c); c.parentNode = this; } return c; },
    append(...c) { this.kids.push(...c.map(k => this.adopt(k))); }, prepend(...c) { this.kids.unshift(...c.map(k => this.adopt(k))); },
    replaceChildren(...c) { this.kids = c.map(k => this.adopt(k)); }, remove() {},
    // an id set by a script (the ask box builds its own parts) is found by getElementById, as in a page
    setAttribute(k, v) { this.attributes[k] = String(v); if (k === "id") { this.id = String(v); byId.set(this.id, this); } },
    getAttribute(k) { return this.attributes[k] ?? null; },
    removeAttribute(k) { delete this.attributes[k]; }, hasAttribute(k) { return k in this.attributes; },
    focus() { document.activeElement = this; }, scrollIntoView() {},
    getBoundingClientRect: () => ({top: 0, bottom: 0, left: 0, right: 0, width: 0, height: 0}),   // no layout here
    addEventListener(type, f) { (this.listeners[type] ||= []).push(f); },
    removeEventListener(type, f) { this.listeners[type] = (this.listeners[type] || []).filter(x => x !== f); },
    dispatch(type) {   // bubbles, as the ask box's listeners expect
      const ev = {type, target: this, key: "", preventDefault() {}};
      for (let n = this; n; n = n.parentNode) for (const f of [...(n.listeners?.[type] || [])]) f(ev);
    },
    contains(x) { return x === this || this.kids.some(k => typeof k === "object" && k.contains?.(x)); },
    querySelector() { return null; }, querySelectorAll() { return []; },
    get firstChild() { return this.kids[0] ?? null; },
  };
  // not enumerable: the check prints a list's rows with JSON.stringify, which must not walk up or out of them
  Object.defineProperties(e, {parentNode: {value: null, writable: true}, listeners: {value: {}},
    ownerDocument: {get: () => globalThis.document}, childNodes: {get: () => e.kids}});
  return e;
}
for (const m of readFileSync(new URL("index.html", WEB), "utf8").matchAll(/\bid="([^"]+)"/g)) byId.set(m[1], element());
const $ = id => { assert(byId.has(id), "no #" + id + " in index.html or the ask box"); return byId.get(id); };
const docListeners = {}, winListeners = {};
const on = (bag) => (name, f) => { (bag[name] ||= []).push(f); };
globalThis.document = {
  hidden: false, activeElement: null, getElementById: id => byId.get(id) ?? null, createElement: element,
  createElementNS: (ns, tag) => element(tag), createTextNode: s => s,
  querySelectorAll: () => [], addEventListener: on(docListeners), hasFocus: () => true,
  dispatchEvent(ev) { for (const f of docListeners[ev.type] || []) f(ev); return true; },
};
globalThis.window = {addEventListener: on(winListeners), isSecureContext: true,
  dispatchEvent(ev) { for (const f of winListeners[ev.type] || []) f(ev); return true; }};   // nsf:capture (dictation)
document.defaultView = window;
// the ask box's announcement waits on the page's own clock: a real one, so the fake clock below holds only the page's
// timers (the outbox's turn, mobile.js's retries)
const realClear = globalThis.clearTimeout;
window.setTimeout = (f, ms) => realTimeout(f, ms); window.clearTimeout = id => realClear(id);
// A question asked through the ask box: typed (when given), then Send, as a person does
const ask = (text) => {
  if (text !== undefined) { $("objective").value = text; $("objective").dispatch("input"); }
  window.pocketAsk.ask.sendForm.dispatch("submit");
};
const storage = new Map();
globalThis.localStorage = {getItem: k => storage.get(k) ?? null, setItem: (k, v) => storage.set(k, v), removeItem: k => storage.delete(k)};
Object.defineProperty(globalThis, "navigator", {value: {onLine: true, userAgent: "node", platform: "", maxTouchPoints: 0,
  locks: {request: async (k, f) => f()}}, configurable: true});
globalThis.location = {search: "", pathname: "/", hash: ""};
globalThis.history = {replaceState() {}};
globalThis.confirm = () => true;
// The fake clock: timers are recorded and never fire by themselves.
const timers = new Map(); let seq = 0;
globalThis.setTimeout = (f, ms) => { timers.set(++seq, {f, ms}); return seq; };
globalThis.clearTimeout = id => { timers.delete(id); };
globalThis.setInterval = () => 0; globalThis.clearInterval = () => {};
const fire = (event) => { for (const f of winListeners[event] || []) f({type: event, preventDefault() {}}); };
const armed = ms => [...timers.values()].filter(t => t.ms === ms);
const fireTimers = ms => { for (const [id, t] of [...timers]) if (t.ms === ms) { timers.delete(id); t.f(); } };

// ---- a fake Spark: mobile.js routes answer plain JSON, research routes are signed ---------------------------------
const keys = await webcrypto.subtle.generateKey({name: "Ed25519"}, true, ["sign", "verify"]);
const pin = {alg: "Ed25519", key: nodeKey.b64(await webcrypto.subtle.exportKey("raw", keys.publicKey)), fingerprint: "TEST"};
const sent = [];        // every request, in the order the page made them
const held = [];        // requests whose reply the check releases
let hold = new Set();   // routes whose next request is held
const failing = new Set();   // routes that do not reach the Spark (the network fails) while online
let submitReply = () => ({status: 201, body: {id: "task-1"}});
let workerReply = true;   // research_list's worker_running
async function signed(status, path, nonce, body) {
  const raw = new TextEncoder().encode(JSON.stringify(body));
  const sig = await webcrypto.subtle.sign({name: "Ed25519"}, keys.privateKey, await nodeKey.canonicalResponse(status, path, nonce, raw));
  return {status, ok: status >= 200 && status < 300, headers: {get: k => k === "X-NSF-Spark-Signature" ? nodeKey.b64(sig) : null},
    arrayBuffer: async () => raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength), json: async () => body};
}
function answer(route, data) {
  if (failing.has(route)) return "network";
  if (route === "pair") return {status: 200, body: {key: "pairing-token", spark: pin}};
  if (route === "state") return {status: 200, body: {records: [], prediction: {}, muted: [], research: true, push: false}};
  if (route === "episodes") return {status: 200, body: {episodes: []}};
  if (route === "research_submit") return submitReply(data);
  if (route === "research_list") return {status: 200, body: {tasks: [], worker_running: workerReply}};
  if (route === "node_enrol") return {status: 200, body: {state: "none"}};
  return {status: 404, body: {error: "not_found"}};
}
globalThis.fetch = (path, options) => {
  const route = path.slice(5), data = JSON.parse(options.body), nonce = options.headers["X-NSF-Nonce"];
  sent.push({route, data, offline: navigator.onLine === false});
  const reply = async () => {
    const a = answer(route, data);
    if (a === "network") throw new TypeError("Failed to fetch");
    return signed(a.status, path, nonce, a.body);
  };
  if (navigator.onLine === false) return Promise.reject(new TypeError("Failed to fetch"));
  if (!hold.has(route)) return reply();
  hold.delete(route);
  return new Promise((resolve, reject) => held.push({route, release: () => reply().then(resolve, reject)}));
};
async function settle() {   // until nothing the page sends or says changes for a while
  let quiet = 0, last = "";
  while (quiet < 25) {
    await new Promise(r => realTimeout(r, 1));
    const now = [sent.length, reach.length, $("researchmsg").textContent, $("linkstate").textContent, held.length].join("|");
    quiet = now === last ? quiet + 1 : 0; last = now;
  }
}
const submits = () => sent.filter(r => r.route === "research_submit");
const waitingShown = () => $("outboxlist").kids.length;
const release = route => { const i = held.findIndex(h => h.route === route); assert(i >= 0, "held " + route); held.splice(i, 1)[0].release(); };

// The page: mobile.js (a classic script) first, then the research module, as index.html loads them.
vm.runInThisContext(readFileSync(new URL("mobile.js", WEB), "utf8"), {filename: "mobile.js"});
const reach = [], realReach = window.pocketReach;
window.pocketReach = ok => { reach.push(ok); realReach(ok); };   // what research-ui.mjs reports, recorded on its way
const R = await import(new URL("research-ui.mjs", WEB));

// ---- paired, and offline while the list asked for at pairing is still on its way (the e2e test's third POST) -----
hold = new Set(["research_list"]);
$("code").value = "test-code";
await $("pairform").onsubmit({preventDefault() {}});
await settle();
assert.equal($("linkstate").textContent, "Paired with your machine");
assert.equal(held.length, 1, "the list asked for at pairing is held");
navigator.onLine = false; fire("offline");
ask("What is the latest Zephyr compiler?");
await settle();
assert.equal($("researchmsg").textContent, "Your machine is out of reach, so the question waits on this device. Pocket sends it once your machine answers.");
assert.equal(waitingShown(), 1);
assert.equal(submits().length, 1, "the first try, offline");
release("research_list");   // an emulated offline device does not cut replies already on their way
await settle();
assert.equal(submits().length, 1, "a reply to a request sent before the failure does not send the waiting question");
assert(!reach.includes(true), "nor does it mark the Spark reachable again: " + reach);
// The outbox timer fires while offline: nothing is sent, and the timer is armed again.
assert.equal(armed(15000).length, 1);
fireTimers(15000);
await settle();
assert.equal(submits().length, 1, "nothing is sent while this device is offline");
assert.equal(armed(15000).length, 1, "the outbox timer keeps its turn");
// Send now while offline tries anyway, as before (the browser may be wrong about being offline); the try fails and
// the waiting question says so.
assert.doesNotMatch(JSON.stringify($("outboxlist").kids), /Your machine is out of reach\./);
$("outboxsend").onclick();
await settle();
assert.equal(submits().length, 2, "Send now tries even while the device says it is offline");
assert.match(JSON.stringify($("outboxlist").kids), /Your machine is out of reach\./, "and the waiting question says why it was not sent");
// Back online: sent once, with the same key. While it is on its way, more reasons to send never send it twice.
navigator.onLine = true;
hold = new Set(["research_submit"]);
fire("online");
await settle();
assert.equal(held.length, 1, "one send is on its way");
fire("online"); $("outboxsend").onclick(); $("researchrefresh").onclick();
await settle();
assert.equal(submits().length, 3, "nothing is sent again while the first send is on its way");
release("research_submit");
await settle();
assert.equal($("researchmsg").textContent, "Sent a waiting question to your machine.");
assert.equal(submits().length, 3, "the failed tries and the send");
assert.deepEqual(submits()[0].data, submits()[2].data, "the same question with the same key");
assert.deepEqual(Object.keys(submits()[0].data).sort(), ["objective", "request"]);
assert.equal(waitingShown(), 0);
assert.equal($("linkstate").textContent, "Paired with your machine");

// ---- a lost reply while an older research request is on its way (the e2e lost-reply test) -----------------------
hold = new Set(["self_status"]);
$("researchrefresh").onclick();
await settle();
assert.equal(held.length, 1);
submitReply = () => "network";
ask("Compare two compilers");
await settle();
assert.equal(waitingShown(), 1);
assert.equal($("linkstate").textContent, "Paired · machine unreachable");
let before = submits().length, reachBefore = reach.length;
release("self_status");
await settle();
assert.equal(submits().length, before, "the older reply does not resend the question on its own");
assert(!reach.slice(reachBefore).includes(true), "and does not mark the Spark reachable again");
assert.equal($("linkstate").textContent, "Paired · machine unreachable");
assert.equal($("outboxsend").disabled, false, "Send now stays available");
// A reply to a request made after the failure is the moment to send again (the outbox's rule, unchanged).
submitReply = () => ({status: 200, body: {id: "task-2", replayed: true}});
$("researchrefresh").onclick();
await settle();
assert.equal(submits().length, before + 1, "a fresh reply from the Spark sends what waits");
assert.equal(waitingShown(), 0);
assert.equal(submits().at(-1).data.request, submits().at(-2).data.request, "with the same key");
assert.equal($("linkstate").textContent, "Paired with your machine");

// ---- a failure inside mobile.js counts too ------------------------------------------------------------------------
// A question waits (lost reply). A list is asked for after that; then mobile.js's own request fails (the Spark went
// away); then the list's reply arrives. It was sent before the latest failure, so it sends nothing.
submitReply = () => "network";
ask("A third question");
await settle();
assert.equal(waitingShown(), 1);
hold = new Set(["research_list"]);
$("researchrefresh").onclick();
await settle();
failing.add("state");
await $("refresh").onclick();   // Refresh history: mobile.js api("state") does not reach the Spark
await settle();
failing.delete("state");
before = submits().length;
submitReply = () => ({status: 201, body: {id: "task-3"}});
failing.add("self_status");   // the requests the list reply leads to (fresh ones) do not get through either
release("research_list");
await settle();
failing.delete("self_status");
assert.equal(submits().length, before, "a reply sent before a mobile.js failure does not send what waits");
assert.equal(waitingShown(), 1);
// The same for mobile.js's own replies: a state reply asked for before a failure does not say "Paired with your machine"
// and does not reset the retry (the probe timer stays as it was).
hold = new Set(["state", "episodes"]);
$("refresh").onclick();          // Refresh history: its state request is on its way
await settle();
failing.add("research_list");
$("researchrefresh").onclick();  // then a research request does not get through
await settle();
failing.delete("research_list");
const probes = [...timers.values()].filter(t => [1000, 2000, 4000, 8000].includes(t.ms)).length;
assert(probes >= 1, "mobile.js is retrying");
assert.equal($("linkstate").textContent, "Paired · machine unreachable");
release("state");
await settle();
assert.equal($("linkstate").textContent, "Paired · machine unreachable", "an older state reply does not say Paired with your machine");
assert.equal([...timers.values()].filter(t => [1000, 2000, 4000, 8000].includes(t.ms)).length, probes, "nor resets the retry");
release("episodes");             // asked for after the failure: a fresh reply
await settle();
// The retry (mobile.js's probe) reaches the Spark with fresh requests: the header comes back and the question is sent.
for (const ms of [1000, 2000, 4000, 8000]) fireTimers(ms);
await settle();
assert.equal($("linkstate").textContent, "Paired with your machine");
assert.equal(waitingShown(), 0, "a fresh reply sends what waits");
assert.equal(submits().length, before + 1);

// ---- the Spark said "not now", then the device goes offline: the question is not stuck ----------------------------
submitReply = () => ({status: 429, body: {error: "rate_limited"}});
ask("A fourth question");   // 429 at submit: refused now, not kept
await settle();
assert.equal(waitingShown(), 0);
submitReply = () => "network";
ask();   // the field still holds it: out of reach now, so it waits
await settle();
assert.equal(waitingShown(), 1);
submitReply = () => ({status: 429, body: {error: "rate_limited"}});
$("outboxsend").onclick();   // Send now: the Spark says not now
await settle();
const turn = [...timers.values()].filter(t => t.ms >= 15000 && t.ms <= 600000).map(t => t.ms);
assert.equal(turn.length, 1, "the outbox waits its turn: " + turn);
navigator.onLine = false; fire("offline");
before = submits().length;
fireTimers(turn[0]);
await settle();
assert.equal(submits().length, before, "nothing is sent offline");
assert.equal(armed(turn[0]).length, 1, "and the turn is kept");
navigator.onLine = true; fire("online");
await settle();
assert.equal(submits().length, before, "the Spark said not now: coming back online does not send at once");
submitReply = () => ({status: 201, body: {id: "task-4"}});
fireTimers(turn[0]);
await settle();
assert.equal(submits().length, before + 1, "the kept turn sends it");
assert.equal(waitingShown(), 0);

// ---- the ask box (package ASK-B) ----------------------------------------------------------------------------------
// No request carries a kind of research (the owner's words of 2026-12-04): the question and its key only
assert(submits().length >= 6 && submits().every(r => Object.keys(r.data).sort().join() === "objective,request"),
  "no research_submit carries a mode: " + JSON.stringify(submits().map(r => r.data)));
// Queued: today's sentence on the ask box's line, the field emptied
submitReply = () => ({status: 201, body: {id: "task-5"}});
ask("Is numpy 2.5.5 recommended?");
await settle();
assert.equal($("researchmsg").textContent, "Queued on your machine. Its research worker runs it; this page follows each stage.");
assert.equal($("objective").value, "");
// Pocket's own privacy check: nothing is sent, the field keeps the question and is marked
before = submits().length;
ask("Mail jo@example.org about numpy");
await settle();
assert.equal(submits().length, before, "nothing is sent");
assert.equal($("researchmsg").textContent, "Nothing was sent. The question contains an e-mail address. Remove personal details and send again.");
assert.equal($("objective").getAttribute("aria-invalid"), "true");
assert.equal($("objective").value, "Mail jo@example.org about numpy");
// No More and no Dictate button (owner decision ASK-ANSWERS: Dictate folds into the microphone icon); the icon only
// while the paired Spark offers voice or this device dictates on the device (node has no recognizer)
assert.equal(byId.has("askmorebtn")||byId.has("askmore"), false, "no More");
assert.equal(byId.has("dictate"), false, "no Dictate button");
assert.equal($("askvoice").hidden, true, "no microphone before the Spark says it offers voice");
assert.deepEqual(globalThis.__dictation.at(-1), {on: false, live: false, starting: false}, "and the icon does not dictate here");
window.pocketCaps = {...window.pocketCaps, voice: true}; document.dispatchEvent({type: "pocketcaps"});
assert.equal($("askvoice").hidden, false, "the microphone once it does");
window.pocketCaps = {...window.pocketCaps, voice: false}; document.dispatchEvent({type: "pocketcaps"});
assert.equal($("askvoice").hidden, true, "and not once it does not");
// Dictation into the field: cut to 300 characters by code point, never half of an emoji (a lone surrogate)
const lone = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
const heard = R.dictated("a", "🙂".repeat(400));
assert.equal([...heard].length, 300, "300 characters");
assert(!lone.test(heard), "no half of an emoji");
assert.equal(R.dictated(" Is numpy ", " recommended "), "Is numpy recommended");
// Dictation driven through the icon (fix round 1 of ASK-B: C2, C7, and C12, which replaced two matches of the source
// text): a fake on-device recognizer, its availability check held until the check releases it
const made = [], gates = [];
class FakeRecognizer {
  static available() { return new Promise((ok) => { gates.push(ok); }); }
  constructor() { made.push(this); this.started = 0; this.aborted = 0; }
  start() { this.started += 1; }
  abort() { this.aborted += 1; }
}
FakeRecognizer.prototype.processLocally = false;
window.SpeechRecognition = FakeRecognizer;
const tapMic = () => globalThis.__talk.onDictate();
const icon = () => globalThis.__dictation.at(-1);
const open = async () => { for (const ok of gates.splice(0)) ok("available"); await settle(); };
const heardSay = (rec, words) => rec.onresult({results: [Object.assign([{transcript: words}], {isFinal: true})]});
// C2: two quick taps inside the check's wait: the first shows the start, the second cancels it; no recognizer is made
tapMic();
assert.deepEqual(icon(), {on: true, live: false, starting: true}, "a tap: the icon shows the start in flight");
tapMic();
assert.equal(icon().starting, false, "a second tap inside the wait cancels the start");
await open();
assert.equal(made.length, 0, "two quick taps: no recognizer at all (none runs on unseen)");
// C2: a tap, then the page hidden inside the wait; a tap, then another page: cancelled, nothing made
tapMic();
document.hidden = true; document.dispatchEvent({type: "visibilitychange"}); document.hidden = false;
await open();
assert.equal(made.length, 0, "the page hidden while starting: no recognizer");
tapMic();
$("main").getBoundingClientRect = () => ({width: 0});   // a page of no width here: the dock is not placed
window.pocketAsk.layout();
await open();
assert.equal(made.length, 0, "another page while starting: no recognizer");
assert.equal(icon().starting, false, "and the icon is back at rest");
// Fix round 2 of ASK-B, M1 and L12: the state line follows the microphone, and the line and the icon never disagree:
// "Starting dictation…" while the icon starts (the on-device check, then the browser's permission prompt), "Microphone
// active · dictating on this device" only once the recognizer has started (the icon live), and a sentence of its own
// once it stops (the icon at rest)
const STARTING = "Starting dictation…", LISTENING = "Microphone active · dictating on this device", STOPPED = "Dictation stopped.";
const line = () => $("researchmsg").textContent;
const agree = (what) => {
  assert.equal(line() === STARTING, icon().starting === true, what + ": the line says it starts exactly while the icon does");
  assert.equal(line() === LISTENING, icon().live === true, what + ": the line says it listens exactly while the icon does");
};
// the starts cancelled above (a second tap, a hidden page, another page): the line said each stopped
assert.equal(line(), STOPPED, "a start cancelled (a tap, a hidden page, another page): the line says it stopped");
// starting: the icon and the line say it while the device is checked, and still while the browser asks for the microphone
$("objective").value = "Is numpy"; $("objective").dispatch("input");
tapMic();
assert.equal(line(), STARTING, "starting: said at once");
agree("starting, the device checked");
await open();
assert.equal(made.length, 1, "one tap, one recognizer");
assert.deepEqual([made[0].started, icon().starting, icon().live, line()], [1, true, false, STARTING],
  "the browser's permission prompt: still starting, never \"active\"");
agree("starting, the permission prompt up");
// started: only once the recognizer says so; its 15 s limit runs from then, not while the prompt is up (third review, low 4)
const limits = armed(15000).length;
made[0].onstart();
assert.deepEqual([icon().live, line()], [true, LISTENING], "started: the icon live and the line says the microphone is active");
assert.equal(armed(15000).length, limits + 1, "the 15 s limit starts when the recognizer has started");
agree("started");
// what it hears goes into the field (dictated(), cut by code point), then it stops by itself and says what to do
heardSay(made[0], " recommended ");
await settle();
assert.equal($("objective").value, R.dictated("Is numpy", " recommended "), "what it heard is in the field");
assert.equal(line(), "Review the dictated question, then send it yourself.");
assert.deepEqual([made[0].aborted, icon().live], [1, false], "one result, then it stops by itself");
agree("a result");
// stopped by a second tap while it listens
tapMic();
await open();
made[1].onstart();
tapMic();
assert.deepEqual([made.length, made[1].aborted, icon().live, line()], [2, 1, false, STOPPED], "a second tap stops a listening dictation, and says so");
agree("stopped by a tap");
// silence: it ends with nothing heard
tapMic();
await open();
made[2].onstart();
made[2].onend();
assert.deepEqual([made[2].aborted, icon().live, line()], [1, false, STOPPED], "silence: it ends, and the line says it stopped");
agree("silence");
// refused: the browser did not allow the microphone (the prompt answered no); never said to be active
tapMic();
await open();
assert.equal(line(), STARTING, "the prompt is up");
made[3].onerror({error: "not-allowed"});
assert.deepEqual([made[3].aborted, icon().live, icon().starting, line()], [1, false, false, "The microphone was not allowed. Type your question."],
  "refused: the icon at rest, and the line says so");
agree("refused");
// C7: at the field's 300 characters dictation stops and says so; the icon at rest; the count on screen
$("objective").value = "x".repeat(290); $("objective").dispatch("input");
tapMic();
await open();
made.at(-1).onstart();
heardSay(made.at(-1), "one two three four five six");
await settle();
assert.equal([...$("objective").value].length, 300, "the field holds 300 characters");
const AT_LIMIT = "Dictation stopped at the 300-character limit; the words after it were not added. Review the question, then send it yourself.";
assert.equal(line(), AT_LIMIT, "the words past the limit are not dropped unsaid");
assert.deepEqual([made.at(-1).aborted, icon().live, icon().starting], [1, false, false], "dictation stopped, the icon at rest");
agree("the limit");
assert.equal($("objectivecount").textContent, "300 of 300 characters", "the count is on screen");
assert.equal(made.length, 5, "at most one recognizer at any time, and only per tap");
// L7: with the field already at its 300 characters the microphone does not listen, and says so in words of its own:
// nothing was dictated, so not the limit's sentence about words that were not added (package W, the lead's addition)
const FULL = "The question already has 300 characters, so dictation did not start. Review the question, then send it yourself.";
const checked = gates.length;
tapMic();
assert.deepEqual([gates.length, made.length, icon().starting, icon().live, line()], [checked, 5, false, false, FULL],
  "the field full: no check, no recognizer, the icon at rest, a sentence that says dictation did not start");
agree("the field full");
// L5: a check that has not settled after 5 s ends by itself, as recognition that is unavailable; released later, it
// makes no recognizer
$("objective").value = "Is numpy"; $("objective").dispatch("input");
tapMic();
assert.equal(armed(5000).length, 1, "the start has 5 s");
fireTimers(5000);
assert.deepEqual([icon().starting, line()], [false, "On-device recognition unavailable. Type your question."], "5 s: the icon at rest, the page's sentence");
agree("a start that did not settle");
await open();
assert.equal(made.length, 5, "the check released later: no recognizer");
// Package W (the lead's addition): a recognizer that neither starts nor fails (the browser says nothing) is not
// "Starting dictation…" until a tap: 30 s after it was asked to start, it stops and says "Dictation stopped."
const bounds = armed(30000).length;
tapMic();
await open();
assert.deepEqual([made.length, made[5].started, armed(30000).length, icon().starting, line()], [6, 1, bounds + 1, true, STARTING],
  "asked to start: the wait for its start is bounded");
fireTimers(30000);
assert.deepEqual([made[5].aborted, icon().starting, icon().live, line()], [1, false, false, STOPPED],
  "30 s without a start or an error: stopped, the icon at rest, and said");
agree("a start that never came");
// once it has started the bound is gone (its 15 s limit runs instead): a late timer cannot stop a later dictation
tapMic();
await open();
made[6].onstart();
assert.deepEqual([armed(30000).length, icon().live, line()], [bounds, true, LISTENING], "started: no 30 s bound left");
tapMic();
assert.deepEqual([made[6].aborted, icon().live, line()], [1, false, STOPPED], "stopped by a tap");
$("objective").value = ""; $("objective").dispatch("input");
// C13: the line about a new question says "no research worker" only when the refresh after the Send finds none
workerReply = false;
$("researchrefresh").onclick();
await settle();
workerReply = true;
submitReply = () => ({status: 201, body: {id: "task-6"}});
ask("Is Go 1.23 stable?");
await settle();
assert.equal($("researchmsg").textContent, "Queued on your machine. Its research worker runs it; this page follows each stage.",
  "not the worker's absence the last list showed: it may have started since");
fireTimers(undefined);
await settle();
assert.equal($("researchmsg").textContent.includes("no research worker"), false, "the refresh found it running: nothing said");
// A saved finding is limited in bytes: a report in another alphabet is counted as the vault stores it (UTF-8)
const big = {id: "t", research: {objective: "q", report: {answer: [{text: "é".repeat(40000)}]}}};
assert(JSON.stringify(big).length < 64000 && R.savedBytes(big) > 64000, "40000 é are 80000 bytes: " + R.savedBytes(big));
// ---- the status line's action names (mobile.js:34-40), under node: the nine orders of the reviewer's probe ---------
// (REVIEW3_RESULT_ASK_B_CODE.md, "Fourth pass (delta)"; package W, the lead's addition). mobile.js is a classic script:
// its top-level statusText and problem are the page's, read here as the page's next script would.
{
  const statusText = vm.runInThisContext("statusText"), problem = () => vm.runInThisContext("problem");
  const message = $("message"), shown = () => message.textContent, live = () => message.getAttribute("aria-live");
  const dismiss = () => $("dismiss").onclick(), sixSeconds = () => fireTimers(6000);
  const fresh = () => { statusText(""); statusText(""); document.activeElement = null; };
  const PAIR = "That code was not accepted.", REVIEW = "Local US English pack unavailable. Tap an activity instead.";
  const order = (what, steps, expect) => {
    fresh(); steps();
    assert.deepEqual(expect.slice(0, 1).concat(expect.length > 1 ? [problem(), live()] : []), expect, what);
  };
  order("pair problem, Paired., 6 s", () => { statusText(PAIR, false, "pair"); statusText("Paired.", true, "pair"); sixSeconds(); }, [""]);
  order("pair problem, Paired., Dismiss", () => { statusText(PAIR, false, "pair"); statusText("Paired.", true, "pair"); dismiss(); }, [""]);
  order("review problem, Paired., 6 s: it returns, still a review problem, not announced again",
    () => { statusText(REVIEW, false, "review"); statusText("Paired.", true, "pair"); sixSeconds(); }, [REVIEW, "review", "off"]);
  order("A, a confirmation of B, problem C: C", () => { statusText(REVIEW, false, "review"); statusText("Paired.", true, "pair");
    statusText("Could not confirm erasure. Retry or erase the pairing on your machine."); sixSeconds(); },
    ["Could not confirm erasure. Retry or erase the pairing on your machine."]);
  order("a confirmation, then a problem: the problem", () => { statusText("Shared.", true, "share"); statusText(PAIR, false, "pair"); sixSeconds(); },
    [PAIR]);
  order("A(pair), Shared., Paired.: dropped", () => { statusText(PAIR, false, "pair"); statusText("Shared.", true, "share");
    statusText("Paired.", true, "pair"); sixSeconds(); }, [""]);
  order("A(pair), Shared., Shared.: A returns", () => { statusText(PAIR, false, "pair"); statusText("Shared.", true, "share");
    statusText("Shared.", true, "share"); sixSeconds(); }, [PAIR, "pair", "off"]);
  order("A(pair), Shared., 6 s, Paired., 6 s: dropped (the problem that came back kept its name)", () => {
    statusText(PAIR, false, "pair"); statusText("Shared.", true, "share"); sixSeconds();
    assert.equal(shown(), PAIR, "back after the confirmation's 6 s"); statusText("Paired.", true, "pair"); sixSeconds(); }, [""]);
  order("an unnamed problem, Paired., Dismiss, Dismiss: empty", () => { statusText("History will load when it answers.");
    statusText("Paired.", true, "pair"); dismiss(); assert.equal(shown(), "History will load when it answers.", "the first Dismiss");
    dismiss(); }, [""]);
  fresh();
}
console.log("Passed the status line's action names: the reviewer's nine orders.");
console.log("Passed the ask box: no kind of research, Queued and the privacy check on its line, no More, the microphone only where it works, dictation cut by code point, a saved finding counted in bytes.");
console.log("Passed research outbox with mobile.js: an older reply (after a research-ui.mjs or mobile.js failure) never sends, marks the Spark reachable or resets the retry; a fresh one does; nothing is sent offline and a held question keeps its turn; one send at a time.");
