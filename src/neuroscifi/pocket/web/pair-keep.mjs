// A phone stays paired (Day 1 package 7, owner decision O-3; threat review: mobile/PAIRING_KEPT.md).
// The pairing credential and the pinned key of your machine are kept in this origin's IndexedDB, sealed with AES-GCM
// under a device key the browser generates NON-EXTRACTABLE and keeps beside them: no script can read the key's bytes,
// and the credential is never stored as plain text. Pocket's own origin can still unseal it (that is the point), so
// the defence against injected script stays the page's CSP; Unpair on the machine revokes every copy at once.
// Without IndexedDB or WebCrypto (old browsers, some private windows) nothing is kept: the pairing lives in tab memory.
// A pairing kept with a code (O-8) is sealed twice: under a key derived from the code (field-model.mjs vaultKey, PBKDF2),
// then under the device key. The code never leaves the phone and is never stored; wrong tries wait longer each time,
// and the count is kept beside the pairing, so a reload does not reset it.
import { vaultKey, newSalt, seal } from "./field-model.mjs";
const DB = "nsf-pair", STORE = "keep", KEY = "device-key", SEALED = "pairing", TRIES = "tries", enc = new TextEncoder();
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));

// The wait after n wrong codes in a row: none for the first 3, then 30 seconds, doubling, at most an hour.
export const pause = n => n < 3 ? 0 : Math.min(30000 * 2 ** (n - 3), 3600000);

export const available = () => !!(globalThis.crypto?.subtle && globalThis.indexedDB);

// `still` is asked in the same turn the transaction starts: transactions run in the order they start, so a keep
// whose pairing was forgotten meanwhile writes nothing, and one that starts first is deleted by the drop after it.
function store(mode, act, still = () => true) {
  return new Promise((done, fail) => {
    const open = indexedDB.open(DB, 1);
    open.onupgradeneeded = () => open.result.createObjectStore(STORE);
    open.onerror = () => fail(open.error);
    open.onsuccess = () => {
      if (!still()) { open.result.close(); done(false); return; }
      const db = open.result, t = db.transaction(STORE, mode), req = act(t.objectStore(STORE));
      t.oncomplete = () => { db.close(); done(req?.result); };
      t.onerror = t.onabort = () => { db.close(); fail(t.error); };
    };
  });
}

async function deviceKey() {
  let key = await store("readonly", s => s.get(KEY));
  if (!key) {
    key = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
    await store("readwrite", s => s.put(key, KEY));
  }
  return key;
}

// Keep {credential, spark} sealed while still() (the pairing is still this one), under `code` too when one is given;
// true when kept. Never throws: a phone that cannot keep it stays paired in this tab.
export async function keep(credential, spark, still = () => true, code = "") {
  if (!available() || !credential) return false;
  try {
    let inner = { credential, spark: spark || null };
    if (code) { const salt = newSalt(); inner = { coded: { salt, ...await seal(inner, await vaultKey(code, salt)) } }; }
    const key = await deviceKey(), iv = crypto.getRandomValues(new Uint8Array(12));
    const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, enc.encode(JSON.stringify(inner)));
    return await store("readwrite", s => { s.delete(TRIES); return s.put({ iv, data, at: Date.now() }, SEALED); }, still) !== false;
  } catch { return false; }
}

async function opened() {
  const box = await store("readonly", s => s.get(SEALED)), key = box && await store("readonly", s => s.get(KEY));
  if (!box || !key) return null;
  const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: box.iv }, key, box.data);
  return JSON.parse(new TextDecoder().decode(plain));
}
const pairing = out => typeof out?.credential === "string" && out.credential ? out : null;

// {credential, spark} kept on this device, {coded: true} when it waits for its code, or null (none, unreadable, or
// sealed under another key).
export async function restore() {
  if (!available()) return null;
  try { const out = await opened(); return out?.coded ? { coded: true } : pairing(out); } catch { return null; }
}

// Open a pairing kept with a code: {credential, spark}; {wrong: true, wait} for a wrong code; {wait} (milliseconds)
// while an earlier wrong code still holds tries back, without trying this one; null when nothing waits for a code.
export async function unlock(code, now = Date.now()) {
  if (!available()) return null;
  let box;
  try { box = (await opened())?.coded; } catch { return null; }
  if (!box) return null;
  const tries = await store("readonly", s => s.get(TRIES)) || { n: 0, until: 0 };
  if (now < tries.until) return { wait: tries.until - now };
  try {
    const key = await vaultKey(String(code), box.salt);
    const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: bytes(box.iv) }, key, bytes(box.body));
    const out = pairing(JSON.parse(new TextDecoder().decode(plain)));
    if (out) { await store("readwrite", s => s.delete(TRIES)); return out; }
  } catch {}
  const n = tries.n + 1, wait = pause(n);
  await store("readwrite", s => s.put({ n, until: now + wait }, TRIES));
  return { wrong: true, wait };
}

// Forget the kept pairing (Forget this pairing, Only for now, a forgotten code, or your machine refused it): the
// sealed copy, its device key and the count of wrong codes go.
export async function drop() {
  if (!available()) return;
  try { await store("readwrite", s => { s.delete(SEALED); s.delete(TRIES); return s.delete(KEY); }); } catch {}
}
