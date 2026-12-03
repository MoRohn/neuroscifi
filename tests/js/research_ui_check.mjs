// Pocket's research outbox under node: the shipped mobile.js (pairing, reach, the shared count of failed requests) and
// research-ui.mjs together, with a small fake DOM, a fake clock (no timer fires unless the check fires it), and a fake
// Spark that signs every research reply with a key pinned at pairing, as the real Spark does. Each reply is held or
// released by the check, so the order of replies is exact.
//   - A reply to a request sent BEFORE a request failed (in research-ui.mjs or mobile.js) is not "your Spark answers":
//     it neither sends what waits, nor marks the Spark reachable, nor resets mobile.js's retry. A reply to a request
//     sent after the failure still does.
//   - Nothing is sent by itself while the device is offline; the outbox timer keeps its turn, so a question held by the
//     Spark's "not now" is not stuck. Send now still tries. The same waiting question is never sent twice at once.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {webcrypto} from "node:crypto";
import vm from "node:vm";
import * as nodeKey from "../../src/neuroscifi/pocket/web/node-key.mjs";

const WEB = new URL("../../src/neuroscifi/pocket/web/", import.meta.url);
const realTimeout = globalThis.setTimeout;

// ---- a small DOM ------------------------------------------------------------------------------------------------
const byId = new Map();
function element(tag = "div") {
  return {
    tagName: tag.toUpperCase(), textContent: "", value: "", hidden: false, disabled: false, checked: false, id: "",
    className: "", dataset: {}, style: {}, attributes: {}, kids: [], tabIndex: 0,
    classList: {add() {}, remove() {}, toggle() {}, contains: () => false},
    append(...c) { this.kids.push(...c); }, prepend(...c) { this.kids.unshift(...c); },
    replaceChildren(...c) { this.kids = [...c]; }, remove() {},
    setAttribute(k, v) { this.attributes[k] = String(v); }, getAttribute(k) { return this.attributes[k] ?? null; },
    removeAttribute(k) { delete this.attributes[k]; }, hasAttribute(k) { return k in this.attributes; },
    focus() { document.activeElement = this; }, scrollIntoView() {}, addEventListener() {},
    contains(x) { return x === this || this.kids.some(k => typeof k === "object" && k.contains?.(x)); },
    querySelector() { return null; }, querySelectorAll() { return []; },
    get firstChild() { return this.kids[0] ?? null; },
  };
}
for (const m of readFileSync(new URL("index.html", WEB), "utf8").matchAll(/\bid="([^"]+)"/g)) byId.set(m[1], element());
const $ = id => { assert(byId.has(id), "no #" + id + " in index.html"); return byId.get(id); };
const docListeners = {}, winListeners = {};
const on = (bag) => (name, f) => { (bag[name] ||= []).push(f); };
globalThis.document = {
  hidden: false, activeElement: null, getElementById: $, createElement: element, createTextNode: s => s,
  querySelectorAll: () => [], addEventListener: on(docListeners), hasFocus: () => true,
  dispatchEvent(ev) { for (const f of docListeners[ev.type] || []) f(ev); return true; },
};
globalThis.window = {addEventListener: on(winListeners), isSecureContext: true};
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
  if (route === "research_list") return {status: 200, body: {tasks: [], worker_running: true}};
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
await import(new URL("research-ui.mjs", WEB));

// ---- paired, and offline while the list asked for at pairing is still on its way (the e2e test's third POST) -----
hold = new Set(["research_list"]);
$("code").value = "test-code";
await $("pairform").onsubmit({preventDefault() {}});
await settle();
assert.equal($("linkstate").textContent, "Paired with Spark");
assert.equal(held.length, 1, "the list asked for at pairing is held");
navigator.onLine = false; fire("offline");
$("objective").value = "What is the latest Zephyr compiler?";
await $("researchform").onsubmit({preventDefault() {}});
await settle();
assert.equal($("researchmsg").textContent, "Your Spark is out of reach, so the question waits on this device. Pocket sends it once your Spark answers.");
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
assert.doesNotMatch(JSON.stringify($("outboxlist").kids), /Your Spark is out of reach\./);
$("outboxsend").onclick();
await settle();
assert.equal(submits().length, 2, "Send now tries even while the device says it is offline");
assert.match(JSON.stringify($("outboxlist").kids), /Your Spark is out of reach\./, "and the waiting question says why it was not sent");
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
assert.equal($("researchmsg").textContent, "Sent a waiting question to your Spark.");
assert.equal(submits().length, 3, "the failed tries and the send");
assert.deepEqual(submits()[0].data, submits()[2].data, "the same question with the same key");
assert.deepEqual(Object.keys(submits()[0].data).sort(), ["objective", "request"]);
assert.equal(waitingShown(), 0);
assert.equal($("linkstate").textContent, "Paired with Spark");

// ---- a lost reply while an older research request is on its way (the e2e lost-reply test) -----------------------
hold = new Set(["self_status"]);
$("researchrefresh").onclick();
await settle();
assert.equal(held.length, 1);
submitReply = () => "network";
$("objective").value = "Compare two compilers";
await $("researchform").onsubmit({preventDefault() {}});
await settle();
assert.equal(waitingShown(), 1);
assert.equal($("linkstate").textContent, "Paired · Spark unreachable");
let before = submits().length, reachBefore = reach.length;
release("self_status");
await settle();
assert.equal(submits().length, before, "the older reply does not resend the question on its own");
assert(!reach.slice(reachBefore).includes(true), "and does not mark the Spark reachable again");
assert.equal($("linkstate").textContent, "Paired · Spark unreachable");
assert.equal($("outboxsend").disabled, false, "Send now stays available");
// A reply to a request made after the failure is the moment to send again (the outbox's rule, unchanged).
submitReply = () => ({status: 200, body: {id: "task-2", replayed: true}});
$("researchrefresh").onclick();
await settle();
assert.equal(submits().length, before + 1, "a fresh reply from the Spark sends what waits");
assert.equal(waitingShown(), 0);
assert.equal(submits().at(-1).data.request, submits().at(-2).data.request, "with the same key");
assert.equal($("linkstate").textContent, "Paired with Spark");

// ---- a failure inside mobile.js counts too ------------------------------------------------------------------------
// A question waits (lost reply). A list is asked for after that; then mobile.js's own request fails (the Spark went
// away); then the list's reply arrives. It was sent before the latest failure, so it sends nothing.
submitReply = () => "network";
$("objective").value = "A third question";
await $("researchform").onsubmit({preventDefault() {}});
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
// The same for mobile.js's own replies: a state reply asked for before a failure does not say "Paired with Spark"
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
assert.equal($("linkstate").textContent, "Paired · Spark unreachable");
release("state");
await settle();
assert.equal($("linkstate").textContent, "Paired · Spark unreachable", "an older state reply does not say Paired with Spark");
assert.equal([...timers.values()].filter(t => [1000, 2000, 4000, 8000].includes(t.ms)).length, probes, "nor resets the retry");
release("episodes");             // asked for after the failure: a fresh reply
await settle();
// The retry (mobile.js's probe) reaches the Spark with fresh requests: the header comes back and the question is sent.
for (const ms of [1000, 2000, 4000, 8000]) fireTimers(ms);
await settle();
assert.equal($("linkstate").textContent, "Paired with Spark");
assert.equal(waitingShown(), 0, "a fresh reply sends what waits");
assert.equal(submits().length, before + 1);

// ---- the Spark said "not now", then the device goes offline: the question is not stuck ----------------------------
submitReply = () => ({status: 429, body: {error: "rate_limited"}});
$("objective").value = "A fourth question";
await $("researchform").onsubmit({preventDefault() {}});   // 429 at submit: refused now, not kept
await settle();
assert.equal(waitingShown(), 0);
submitReply = () => "network";
await $("researchform").onsubmit({preventDefault() {}});   // the field still holds it: out of reach now, so it waits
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
console.log("Passed research outbox with mobile.js: an older reply (after a research-ui.mjs or mobile.js failure) never sends, marks the Spark reachable or resets the retry; a fresh one does; nothing is sent offline and a held question keeps its turn; one send at a time.");
