// The Presence channel under node (no browser): after stop() the version is forgotten, so the first request after
// start() asks for the whole state (the console's long-poll with wait=0 and no since; Pocket's POST with no since).
// Run by tests/presence/test_channel_js.py.
import assert from 'node:assert/strict';

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; };
const eq = (a, b, msg) => { assert.deepEqual(a, b, msg); checks++; };

const listeners = new Map();
globalThis.document = {
  hidden: false,
  addEventListener: (type, fn) => listeners.set(type, fn),
  removeEventListener: (type) => listeners.delete(type),
};
const asked = [];
let answer = () => ({ version: 'v1', primary: { activity: 'idle' } });
globalThis.fetch = async (url, init = {}) => {
  asked.push({ url: String(url), body: init.body ?? null });
  return { ok: true, status: 200, json: async () => answer() };
};
const { ConsoleChannel, PocketChannel } = await import('../../src/neuroscifi/presence/web/channel.mjs');
const settle = () => new Promise((r) => setTimeout(r, 0));

// ---- the console's long-poll
const states = [], statuses = [];
let token = 'T';
const c = new ConsoleChannel({ token: () => token, onState: (s) => states.push(s), onStatus: (s) => statuses.push(s) });
c.pace = () => 1e9;                       // one request per start in this check
c.start();
await settle();
eq(asked.length, 1, 'the console asks once');
ok(asked[0].url.includes('wait=0') && !asked[0].url.includes('since='), 'the first request asks for the whole state at once');
eq(c.version, 'v1', 'the version it saw is kept while it runs');
eq(states.length, 1, 'the state was handed on');
c.stop();
eq(c.version, null, 'stop() forgets the version');
token = null;                             // locked: a start without a token says so and asks nothing
c.start();
await settle();
eq(asked.length, 1, 'no request without a token');
eq(statuses.at(-1), 'locked', 'the status says locked');
c.stop();
token = 'T';                              // unlocked again
c.start();
await settle();
eq(asked.length, 2, 'one request after the unlock');
ok(asked[1].url.includes('wait=0') && !asked[1].url.includes('since='), 'after a stop the first request is answered at once (no since)');
eq(statuses.at(-1), 'ok', 'the status is ok as soon as that answer arrives');
eq(states.length, 2, 'and the state is handed on again (the same version is not "unchanged")');
c.stop();

// ---- Pocket's conditional POST (shared module: the same reset, no other change)
asked.length = 0;
answer = () => ({ version: 'p1', primary: { activity: 'idle' } });
const p = new PocketChannel({ token: () => 'P', onState: () => {}, onStatus: () => {} });
p.pace = () => 1e9;
p.start();
await settle();
eq(JSON.parse(asked[0].body), {}, 'Pocket first posts no since');
eq(p.version, 'p1', 'and keeps the version while it runs');
p.stop();
eq(p.version, null, 'stop() forgets it in Pocket too');
p.start();
await settle();
eq(JSON.parse(asked[1].body), {}, 'after a restart Pocket asks for the whole state');
p.stop();

// ---- retrying (DESIGN_ENGINE A9) and the epoch (A6): `retrying` only while a request after a failure is in flight,
// `disconnected` between attempts; the first reply after a start or a return to the page opens an epoch
{
  asked.length = 0;
  const seen = [];
  let fail = false, hold = null;
  globalThis.fetch = async (url, init = {}) => {
    asked.push({ url: String(url), body: init.body ?? null });
    if (hold) await hold;
    if (fail) throw new Error('refused');
    return { ok: true, status: 200, json: async () => ({ version: 'r1', primary: { activity: 'idle' } }) };
  };
  const r = new ConsoleChannel({ token: () => 'T', onState: () => {}, onStatus: (st) => seen.push([st, r.epoch]) });
  r.pace = () => 1e9;
  r.start();
  await settle();
  eq(r.epoch, 1, 'the first reply opens the first epoch');
  eq(seen.at(-1), ['ok', 1], 'and the status that comes with it is already in that epoch');
  ok(asked[0].url.includes('wait=0'), 'the first request of an epoch is answered at once');
  r.stop();
  // a failure, then a retry held in flight: retrying while it is in flight, disconnected between the attempts
  seen.length = 0; asked.length = 0; fail = true;
  const sleeps = [];
  const realSet = globalThis.setTimeout;
  globalThis.setTimeout = (fn, ms) => { sleeps.push(ms); return realSet(fn, 0); };
  let release;
  r.start();
  await settle();
  eq(seen[0], ['disconnected', 2], 'a failed first request: disconnected, and the failure opens the epoch');
  ok(!seen.some(([st]) => st === 'retrying') || seen.findIndex(([st]) => st === 'retrying') > 0, 'never retrying before a failure');
  hold = new Promise((res) => { release = res; });
  fail = false;
  for (let i = 0; i < 5 && seen.at(-1)[0] !== 'retrying'; i++) await settle();
  eq(seen.at(-1), ['retrying', 2], 'the retry in flight: retrying, in the same epoch');
  ok(asked.at(-1).url.includes('wait=0'), 'a retry asks to be answered at once (the long-poll would hold it while the server is back)');
  release(); hold = null;
  for (let i = 0; i < 5 && seen.at(-1)[0] !== 'ok'; i++) await settle();
  eq(seen.at(-1), ['ok', 2], 'restored after a start that failed (connected before): ok, the same epoch');
  eq(seen.map(([st]) => st), ['disconnected', 'retrying', 'disconnected', 'retrying', 'ok'].slice(-seen.length),
    'between attempts the status is disconnected, retrying only around a request');
  ok(sleeps.filter((ms) => ms > 0)[0] === 1000, 'the back-off between attempts is unchanged (1 s first)');
  // connected, then lost, then restored: the same epoch (a live change the entity may show)
  seen.length = 0; fail = true;
  for (let i = 0; i < 5 && seen.at(-1)?.[0] !== 'disconnected'; i++) await settle();
  eq(seen.at(-1), ['disconnected', 2], 'lost: disconnected, the same epoch');
  fail = false;
  for (let i = 0; i < 8 && seen.at(-1)[0] !== 'ok'; i++) await settle();
  eq(seen.at(-1), ['ok', 2], 'connected, lost and restored: ok, still the same epoch (a live change, not a baseline)');
  r.stop();
  // a page never connected: its first request fails (that opens the epoch), then a reply comes: that reply is a
  // baseline too (a new epoch), so the entity plays no wake for a connection it never had
  seen.length = 0; fail = true;
  const fresh = new ConsoleChannel({ token: () => 'T', onState: () => {}, onStatus: (st) => seen.push([st, fresh.epoch]) });
  fresh.pace = () => 1e9;
  fresh.start();
  await settle();
  eq(seen[0], ['disconnected', 1], 'never connected, the first request fails: disconnected, epoch 1');
  fail = false;
  for (let i = 0; i < 8 && seen.at(-1)[0] !== 'ok'; i++) await settle();
  eq(seen.at(-1), ['ok', 2], 'its first reply opens a new epoch (a baseline: no wake)');
  fresh.stop();
  globalThis.setTimeout = realSet;
  // a hidden page and back: the next reply opens a new epoch
  seen.length = 0;
  r.start();
  await settle();
  const before = r.epoch;
  r.pause();
  r.resume();
  await settle();
  eq(r.epoch, before + 1, 'a return to the page (pause, resume) opens a new epoch at its first reply');
  r.stop();
  // a 403 says locked at once and is not a failure to retry
  seen.length = 0;
  globalThis.fetch = async () => ({ ok: false, status: 403, json: async () => ({}) });
  r.start();
  await settle();
  eq(seen.at(-1)[0], 'locked', 'refused access: locked, never retrying');
  eq(r.failed, false, 'locked is not retried as a failure');
  r.stop();
}

// Day 1 package 7 (OPS-08): a nap that ends by its timer leaves no listener on the loop's long-lived signal
{
  const added = [], removed = [];
  const signal = { addEventListener: (t, fn) => added.push(fn), removeEventListener: (t, fn) => removed.push(fn) };
  const n = new PocketChannel({ token: () => 'T', onState: () => {}, onStatus: () => {} });
  for (let i = 0; i < 5; i++) await n.nap(1, signal);
  eq(added.length, 5, 'each nap listens for the stop');
  eq(removed.length, 5, 'each nap that ends removes its listener again');
  ok(added.every((fn, i) => removed[i] === fn), 'the listener removed is the one added');
}

console.log(`presence channel checks passed (${checks} checks)`);
