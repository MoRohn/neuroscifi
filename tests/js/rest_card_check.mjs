// The console's Rest card (console/web/rest.mjs) on a stand-in for console.js's helpers, no DOM: what it draws from the
// record of GET /api/rest, and which request each control sends. A switch that was refused goes back.
import assert from 'node:assert/strict';
import { show } from '../../src/neuroscifi/console/web/rest.mjs';

const h = (tag, attrs = {}, ...kids) => ({ tag, attrs, kids: kids.flat(Infinity).filter((k) => k !== null && k !== undefined && k !== false) });
const all = (node) => (typeof node === 'string' ? [] : [node, ...node.kids.flatMap(all)]);
const text = (node) => (typeof node === 'string' ? node : `${node.attrs.text ?? ''}${node.kids.map(text).join(' ')}`);

async function card(record, { refuse = false } = {}) {
  const sent = [], slots = { restCard: {}, restStatus: {} };
  let nodes = [];
  globalThis.document = { getElementById: (id) => slots[id] };
  const ctx = {
    h, badge: (t, tone) => h('span', { class: `badge ${tone}`, text: t }), empty: (t) => h('p', { class: 'empty', text: t }),
    agentText: (t) => t.replace('{agent}', 'your Neuro agent'),
    redraw: (slot, ...next) => { assert.equal(slot, slots.restCard); nodes = next.flat().filter(Boolean); },
    load: (key, waiting, work) => work(),
    api: async (method, path, body) => {
      sent.push([method, path, body]);
      if (method === 'GET') return record;
      if (refuse) throw new Error('refused');
      return { said: ['Done.'], rest: record };
    },
    act: async (control, status, work) => { try { status.textContent = await work(); } catch { status.textContent = 'refused'; } },
  };
  await show(ctx);
  const found = () => nodes.flatMap(all);
  return { sent, slots, found, words: () => nodes.map(text).join(' '),
    button: (label) => found().find((n) => n.tag === 'button' && (n.attrs['aria-label'] ?? text(n)) === label) };
}

const settle = () => new Promise((done) => setTimeout(done, 0));
const press = async (node, target = {}) => { node.attrs.onclick({ currentTarget: target }); await settle(); };

const off = { on: false, mode: 'off', problem: null, state: ['Rest is off.'], ran: ['Nothing to report.'], groups: [], timing: null };
let c = await card(off);
assert.match(c.words(), /Rest is off\./);
assert.match(c.words(), /Nothing yet\. This list fills while Rest is on\./);
assert.doesNotMatch(c.words(), /Timing/);
let box = c.found().find((n) => n.attrs.id === 'restSwitch');
assert.equal(box.attrs.checked, false);
let target = { checked: true };
box.attrs.onchange({ currentTarget: target });
await settle();
assert.deepEqual(c.sent.at(-1), ['POST', '/api/rest/config', { enabled: true }]);
assert.equal(c.slots.restStatus.textContent, 'Done.');
assert.equal(target.checked, true);

c = await card(off, { refuse: true });
box = c.found().find((n) => n.attrs.id === 'restSwitch');
target = { checked: true };
box.attrs.onchange({ currentTarget: target });
await settle();
assert.equal(target.checked, false, 'a refused switch goes back');

const on = { on: true, mode: 'waiting', problem: 'Saved settings could not be read.', state: ['Rest is on.', 'It waits 30 minutes.'],
  ran: ['It ran 1 time.'], timing: { on: true, lines: ['Timing is on.'], forget: ['owner', 'all'] },
  groups: [{ group: 'learned', heading: 'Learned', items: [{ id: 'go_1', words: 'A procedure', why: '', because: 'Noticed because.', undo: true }] },
    { group: 'left', heading: 'Left alone', items: [{ id: 'go_2', words: 'Another', why: 'Not enough.', because: 'Noticed.', undo: false }] }] };
c = await card(on);
assert.equal(c.found().filter((n) => n.tag === 'details').length, 1, 'what was left alone waits in a disclosure');
assert.match(c.words(), /Left alone \(1\)/);
assert.equal(c.found().filter((n) => n.attrs.class === 'badge warn').length, 1);
assert.equal(c.found().filter((n) => n.tag === 'button' && /^Undo/.test(n.attrs['aria-label'] ?? '')).length, 1);
await press(c.button('Undo: A procedure'));
assert.deepEqual(c.sent.at(-1), ['POST', '/api/rest/undo', { id: 'go_1' }]);
await press(c.button('Turn timing off'));
assert.deepEqual(c.sent.at(-1), ['POST', '/api/rest/timing', { action: 'off' }]);
await press(c.button('Delete my timing'));
assert.deepEqual(c.sent.at(-1), ['POST', '/api/rest/timing', { action: 'forget', person: 'owner' }]);
await press(c.button('Delete everyone’s timing'));
assert.deepEqual(c.sent.at(-1), ['POST', '/api/rest/timing', { action: 'forget', person: 'all' }]);
assert.match(c.words(), /while you are away, and stops when you are back/);
c = await card({ ...on, sleep_only: true });
assert.match(c.words(), /set to learn only during Sleep\. Turning Rest off and on again lets your Neuro agent learn while you are away too\./);
assert.doesNotMatch(c.words(), /stops when you are back/);
console.log('rest card: ok');
