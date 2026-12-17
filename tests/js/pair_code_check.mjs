// A kept pairing with a code (Day 1 package 7, O-8; mobile/PAIRING_KEPT.md): pair-keep.mjs seals the pairing under a
// key derived from the code inside the device-key seal, asks for it before giving the pairing back, waits longer after
// each wrong code (and a reload does not reset the wait), and a forgotten code means pairing again. "Only for now"
// keeps nothing.
import assert from "node:assert/strict";

const stored = new Map();
globalThis.indexedDB = {open() {   // one database, one store: get, put, delete (as tests/js/pair_keep_check.mjs)
  const req = {result: null};
  queueMicrotask(() => {
    req.result = {close() {}, transaction() {
      const t = {}, done = r => { queueMicrotask(() => t.oncomplete?.()); return r; };
      t.objectStore = () => ({get: k => done({result: structuredClone(stored.get(k))}),
                              put: (v, k) => done((stored.set(k, v), {})), delete: k => done((stored.delete(k), {}))});
      return t;
    }};
    req.onsuccess();
  });
  return req;
}};
const load = n => import("../../src/neuroscifi/pocket/web/pair-keep.mjs?" + n);   // a fresh module: a reload
const pair = await load(1), spark = {alg: "Ed25519", key: "AAAA"};

assert.deepEqual([0, 1, 2, 3, 4, 5, 20].map(pair.pause), [0, 0, 0, 30000, 60000, 120000, 3600000],
  "three free tries, then 30 seconds doubling, at most an hour");

assert.equal(await pair.keep("cred-1", spark, () => true, "4711"), true);
const sealed = stored.get("pairing");
assert.ok(!new TextDecoder().decode(sealed.data).includes("cred-1"));
const outer = JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt(
  {name: "AES-GCM", iv: sealed.iv}, stored.get("device-key"), sealed.data)));
assert.deepEqual(Object.keys(outer), ["coded"], "inside the device seal there is only the code's seal");
assert.ok(!JSON.stringify(outer).includes("cred-1") && !JSON.stringify(outer).includes("4711"),
  "neither the credential nor the code is readable with the device key alone");
assert.deepEqual(await pair.restore(), {coded: true}, "opening Pocket asks for the code; no credential without it");

let t = 1_000_000;
for (const n of [1, 2]) assert.deepEqual(await pair.unlock("0000", t += 1000), {wrong: true, wait: 0}, "try " + n);
assert.deepEqual(await pair.unlock("0000", t += 1000), {wrong: true, wait: 30000}, "the third wrong code waits");
assert.deepEqual(await pair.unlock("4711", t += 1000), {wait: 29000}, "even the right code waits out the delay");
const again = await load(2);                                     // a reload keeps the count and the wait
assert.deepEqual(await again.unlock("4711", t += 1000), {wait: 28000}, "a reload does not reset the wait");
assert.deepEqual(await again.unlock("1234", t += 30000), {wrong: true, wait: 60000}, "the wait grows");
assert.deepEqual(await again.unlock("4711", t += 60000), {credential: "cred-1", spark}, "the right code opens it");
assert.equal(stored.has("tries"), false, "the right code clears the count");
assert.deepEqual(await again.restore(), {coded: true}, "the next opening asks again");

// A forgotten code: Forget this pairing drops everything, so the phone pairs again.
await again.drop();
assert.equal(stored.size, 0);
assert.equal(await again.restore(), null);
assert.equal(await again.unlock("4711"), null, "nothing waits for a code after Forget this pairing");

// Without a code the pairing is restored as before (O-3), and the code's wrong-try count never applies to it.
assert.equal(await pair.keep("cred-2", null), true);
assert.deepEqual(await pair.restore(), {credential: "cred-2", spark: null});
assert.equal(await pair.unlock("0000"), null);
// "Only for now": the page keeps nothing and drops what an earlier pairing kept.
await pair.drop();
assert.equal(stored.size, 0, "Only for now leaves nothing on the phone");
assert.equal(await pair.restore(), null);

console.log("Passed pair code: sealed under the code inside the device seal, asked before use, wrong codes wait longer across reloads, forgotten code drops all; Only for now keeps nothing.");
