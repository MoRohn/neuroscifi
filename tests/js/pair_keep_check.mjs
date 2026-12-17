// A phone stays paired (Day 1 package 7, O-3; mobile/PAIRING_KEPT.md): pair-keep.mjs keeps the credential sealed under
// a non-extractable device key, restores it, and drops both; without IndexedDB nothing is kept.
import assert from "node:assert/strict";

const pair = await import("../../src/neuroscifi/pocket/web/pair-keep.mjs");
assert.equal(pair.available(), false, "no IndexedDB here yet");
assert.equal(await pair.keep("cred-1", null), false, "without IndexedDB nothing is kept");
assert.equal(await pair.restore(), null);

const stored = new Map();
globalThis.indexedDB = {open() {   // one database, one store: get, put, delete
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
assert.equal(pair.available(), true);
const spark = {alg: "Ed25519", key: "AAAA"};
assert.equal(await pair.keep("cred-1", spark), true);
const box = stored.get("pairing"), key = stored.get("device-key");
assert.ok(key instanceof CryptoKey && key.extractable === false, "the device key is non-extractable");
await assert.rejects(crypto.subtle.exportKey("raw", key), "no script reads the device key's bytes");
assert.ok(!new TextDecoder().decode(box.data).includes("cred-1"), "the credential is not stored as plain text");
assert.deepEqual(await pair.restore(), {credential: "cred-1", spark});
assert.equal(await pair.keep("cred-2", null), true);
assert.equal(stored.get("device-key"), key, "a new pairing is sealed under the same device key");
assert.deepEqual(await pair.restore(), {credential: "cred-2", spark: null});
stored.set("device-key", await crypto.subtle.generateKey({name: "AES-GCM", length: 256}, false, ["encrypt", "decrypt"]));
assert.equal(await pair.restore(), null, "sealed under another key: nothing to restore");
await pair.drop();
assert.equal(stored.size, 0, "Forget this pairing drops the sealed copy and its key");
assert.equal(await pair.restore(), null);
assert.equal(await pair.keep("cred-3", null, () => false), false, "a pairing forgotten meanwhile is not kept");
assert.equal(stored.has("pairing"), false);

console.log("Passed pair keep: sealed under a non-extractable device key, never plain text, restored, dropped; nothing kept without IndexedDB.");
