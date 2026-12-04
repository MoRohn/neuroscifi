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

console.log(`presence channel checks passed (${checks} checks)`);
