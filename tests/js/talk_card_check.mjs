// "How we talk" (presence/web/talk-card.mjs, RELATIONAL): the pure model, and the card drawn into a stand-in document:
// the server's words stay text (no HTML is ever parsed), one change at a time with its outcome on the status line,
// the two forgets asked first, a switch the owner turned off held for a Pocket family, failures in the warning tone.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { TALK_WORDS as W, mountTalkCard, talkModel } from '../../src/neuroscifi/presence/web/talk-card.mjs';

let checks = 0;
const eq = (a, b, m) => { assert.deepEqual(a, b, m); checks++; };
const ok = (v, m) => { assert.ok(v, m); checks++; };

const doc = { createElement: (tag) => node(tag) };
function node(tag) {
  return {
    tag, attrs: {}, kids: [], listeners: {}, textContent: '', ownerDocument: doc, checked: false, disabled: false,
    selected: false, value: '',
    setAttribute(k, v) { this.attrs[k] = String(v); },
    removeAttribute(k) { delete this.attrs[k]; },
    append(...xs) { this.kids.push(...xs); },
    replaceChildren(...xs) { this.kids = xs; },
    addEventListener(type, fn) { (this.listeners[type] ??= []).push(fn); },
    fire(type) { for (const fn of this.listeners[type] ?? []) fn(); },
  };
}
const all = (n) => (typeof n === 'string' ? [] : [n, ...n.kids.flatMap(all)]);
const text = (n) => (typeof n === 'string' ? n : n.textContent + n.kids.map(text).join(''));
const find = (host, pred) => all(host).find(pred);
const settle = () => new Promise((r) => setTimeout(r, 0));

const ITEM = { id: 'de_1', words: 'Length: <b>short</b>', where: 'always', why: 'you said “<i>less</i>”', sure: 'Certain', withdraw: true };
const VIEW = { talk: true, learn: true, owner: true, allowed: { talk: true, learn: true }, available: true, damaged: false,
  learned: [ITEM], dimensions: [{ dimension: 'length', name: 'Length', less: 'shorter answers', more: 'fuller answers', choice: 'less' }],
  health: { exchanges: 3, misread: 1 } };

// ---- the model: never a throw; malformed parts left out -----------------------------------------------------------
for (const bad of [null, undefined, 'x', [], { learned: 'x', dimensions: [null, 3, {}], health: 'x' }]) {
  const m = talkModel(bad);
  eq([m.talk, m.learn, m.items, m.dimensions, m.health, m.owner], [false, false, [], [], '', false], `malformed ${JSON.stringify(bad)}`);
}
{
  const m = talkModel(VIEW);
  eq(m.items[0].text, 'Length: <b>short</b> (always). Why: you said “<i>less</i>”. Certain.', 'an item in plain words, its HTML as text');
  eq(m.dimensions[0].help, 'Less: shorter answers. More: fuller answers.', 'each choice says what less and more mean');
  eq(m.health, 'The last 14 days: 3 exchanges; misread once.', 'the last 14 days');
  eq(talkModel({ ...VIEW, health: { exchanges: 1, misread: 0 } }).health, 'The last 14 days: 1 exchange; misread never.', 'one exchange');
  eq(talkModel({ ...VIEW, health: { exchanges: 0, misread: 0 } }).health, '', 'no exchange, no line');
  eq(m.held, { talk: false, learn: false }, 'the owner is never held');
  eq(talkModel({ ...VIEW, owner: false, allowed: { talk: false, learn: true } }).held, { talk: true, learn: false }, 'a family under the owner\'s off');
  eq(talkModel({ ...VIEW, available: false }).notes, ['No answer model is set up, so your Neuro agent cannot talk yet. Add one with nsf setup --with model.'], 'no model, said');
  eq(talkModel({ ...VIEW, talk: false, available: false }).notes, [], 'no model is not said while talking is off');
  eq(talkModel({ ...VIEW, damaged: true }).notes, [W.damaged], 'damaged settings, said');
}

// ---- the card ------------------------------------------------------------------------------------------------------
const sent = [];
let answer = VIEW, refuse = null, agree = true;
const host = node('div'), status = node('p');
host.setAttribute('aria-busy', 'true');
let told = 0;
const card = mountTalkCard(host, status, {
  onForgotten: () => { told += 1; },
  read: async () => VIEW,
  send: async (body) => { sent.push(body); if (refuse) throw new Error(refuse); return answer; },
  confirm: async () => agree,
});
await card.load();
ok(!('aria-busy' in host.attrs), 'loaded: no longer busy');
const talkBox = find(host, (n) => n.attrs.id === 'talk-talk');
ok(talkBox && talkBox.attrs.role === 'switch' && talkBox.checked && !talkBox.disabled, 'the talk switch, on');
eq(find(host, (n) => n.attrs.id === 'talk-talk-help').textContent, W.talkHelp, 'the switch says what off means');
const li = find(host, (n) => n.tag === 'li');
ok(text(li).startsWith('Length: <b>short</b> (always).') && !all(host).some((n) => 'innerHTML' in n), 'the item is text');
const notRight = li.kids.find((n) => typeof n !== 'string' && n.tag === 'button');
eq([notRight.textContent, notRight.attrs['aria-label']], ['Not right', 'Not right: Length: <b>short</b>'], 'Not right names its item');
notRight.fire('click');
await settle();
eq([sent.at(-1), status.textContent], [{ withdraw: 'de_1' }, 'Switched off: Length: <b>short</b>'], 'Not right sends the item and says so');
talkBox.checked = false;
talkBox.fire('change');
await settle();
eq([sent.at(-1), status.textContent], [{ talk: false }, W.saved], 'a switch is one change');
const select = find(host, (n) => n.attrs.id === 'talk-dim-length');
eq(select.kids.filter((o) => o.selected).map((o) => o.attrs.value), ['less'], 'the choice shown');
select.value = 'more';
select.fire('change');
await settle();
eq(sent.at(-1), { set: { dimension: 'length', choice: 'more' } }, 'a choice is one change');
const button = (label) => find(host, (n) => n.tag === 'button' && n.textContent === label);
ok(button(W.forget).attrs.class === 'danger' && button(W.reset).attrs.class === undefined, 'only the forget is in the danger hue');
agree = false;
const before = sent.length;
button(W.forget).fire('click');
button(W.reset).fire('click');
await settle();
eq(sent.length, before, 'a forget not confirmed sends nothing');
agree = true;
button(W.forget).fire('click');
await settle();
eq([sent.at(-1), status.textContent, told], [{ forget: true }, W.forgotten, 1], 'Forget our conversations, confirmed, and the page told once');
button(W.reset).fire('click');
await settle();
eq([sent.at(-1), status.textContent], [{ reset: true }, W.resetDone], 'Start over, confirmed');
refuse = '<b>no</b>';
button(W.reset).fire('click');
await settle();
eq([status.textContent, status.attrs['data-tone']], ['Not saved: <b>no</b>', 'warn'], 'a failure in the warning tone, as text');
refuse = null;

// a family under the owner's off: the switch is held
card.draw({ ...VIEW, owner: false, talk: false, allowed: { talk: false, learn: true } });
const held = find(host, (n) => n.attrs.id === 'talk-talk');
ok(held.disabled && !held.checked, 'held off');
eq(find(host, (n) => n.attrs.id === 'talk-talk-help').textContent, W.held, 'and says why');
ok(!find(host, (n) => n.attrs.id === 'talk-learn').disabled, 'the other switch is the family\'s own');

// L1: a change that fails, or a control changed while one is in flight, shows the server's value again
card.draw(VIEW);
let release;
const slow = new Promise((r) => { release = r; });
const host3 = node('div'), status3 = node('p');
let fail = false;
const card3 = mountTalkCard(host3, status3, { read: async () => VIEW, send: async () => { if (fail) throw new Error('busy'); await slow; return VIEW; } });
await card3.load();
const box3 = () => find(host3, (n) => n.attrs.id === 'talk-talk');
box3().checked = false;
box3().fire('change');                                          // in flight
const learn3 = find(host3, (n) => n.attrs.id === 'talk-learn');
learn3.checked = false;
learn3.fire('change');                                          // changed meanwhile: not sent, shown as it was
ok(find(host3, (n) => n.attrs.id === 'talk-learn').checked, 'busy: the second switch shows the saved value again');
release();
await settle();
fail = true;
box3().checked = false;
box3().fire('change');
await settle();
ok(box3().checked, 'failed: the switch shows the saved value again');
eq([status3.textContent, status3.attrs['data-tone']], ['Not saved: busy', 'warn'], 'and says it was not saved');
const sel3 = find(host3, (n) => n.attrs.id === 'talk-dim-length');
sel3.value = 'more';
sel3.fire('change');
await settle();
eq(find(host3, (n) => n.attrs.id === 'talk-dim-length').kids.filter((o) => o.selected).map((o) => o.attrs.value), ['less'],
  'failed: the choice shows the saved value again');

// a device that follows the owner read-only (owner decision P-e): everything shown, nothing to change
card.draw({ ...VIEW, owner: true, read_only: true });
ok(talkModel({ ...VIEW, read_only: true }).readOnly && !talkModel(VIEW).readOnly, 'read only, from the view');
eq(host.kids[0].textContent, W.readOnly, 'it says where to change it');
ok(['talk-talk', 'talk-learn', 'talk-dim-length'].every((id) => find(host, (n) => n.attrs.id === id).disabled), 'switches and choices disabled');
eq(all(host).filter((n) => n.tag === 'button').length, 0, 'no Not right, Start over or Forget');
ok(text(host).includes('Length: <b>short</b> (always).'), 'what was learned still shown');

// nothing could be read
const host2 = node('div'), status2 = node('p');
await mountTalkCard(host2, status2, { read: async () => { throw new Error('offline'); } }).load();
eq([status2.textContent, status2.attrs['data-tone']], ['How we talk could not be read: offline', 'warn'], 'unread, said');

{
  // SEC-04: one older exchange forgotten from the page: listed newest first, its words as text, asked first
  const sent4 = [], host4 = node('div'), status4 = node('p');
  const view4 = { ...VIEW, exchanges: [{ turn: 'dt_2', said: 'I met <b>Torvik</b>' }, { turn: 'dt_1', said: 'hello' }, { said: 'no id' }] };
  eq(talkModel(view4).exchanges, [{ turn: 'dt_2', said: 'I met <b>Torvik</b>' }, { turn: 'dt_1', said: 'hello' }], 'malformed rows left out');
  await mountTalkCard(host4, status4, { read: async () => view4, send: async (body) => { sent4.push(body); return view4; }, confirm: async () => true }).load();
  const forget = find(host4, (n) => n.tag === 'button' && n.attrs['aria-label'] === `${W.forgetOne}: hello`);
  ok(forget, 'each exchange has its own Forget');
  forget.fire('click');
  await settle(); await settle();
  eq(sent4, [{ forget: 'dt_1' }], 'it forgets that exchange only');
  eq(talkModel({ ...VIEW }).exchanges, [], 'none: no list');
}

{
  // Day 1 review: what the person told, each fact forgotten on its own, asked first; shown read-only, never changed
  const sent5 = [], host5 = node('div'), status5 = node('p'), asked5 = [];
  const view5 = { ...VIEW, told: [{ id: 'df_2', words: 'Allergy: <b>penicillin</b>', said: 'I\'m allergic to penicillin.' },
    { id: 'df_1', words: 'Your brother\'s home: Dunmore', said: 'My brother lives in Dunmore.' }, { words: 'no id' }] };
  eq(talkModel(view5).told.map((t) => t.id), ['df_2', 'df_1'], 'malformed facts left out');
  eq(talkModel(view5).told[0].text, 'Allergy: <b>penicillin</b>. You said: “I\'m allergic to penicillin.”', 'a fact and their words, as text');
  await mountTalkCard(host5, status5, { read: async () => view5, send: async (body) => { sent5.push(body); return view5; },
    confirm: async (title, words) => { asked5.push([title, words]); return true; } }).load();
  const forget5 = find(host5, (n) => n.tag === 'button' && n.attrs['aria-label'] === `${W.forgetFact}: Your brother's home: Dunmore`);
  ok(forget5, 'each fact has its own Forget');
  forget5.fire('click');
  await settle(); await settle();
  eq(sent5, [{ forget_told: 'df_1' }], 'it forgets that fact only');
  eq(asked5[0][0], W.forgetFactTitle, 'asked first');
  eq(status5.textContent, `Forgotten: Your brother's home: Dunmore`, 'and says so');
  const host6 = node('div');
  await mountTalkCard(host6, node('p'), { read: async () => ({ ...view5, read_only: true }) }).load();
  ok(text(host6).includes('Your brother\'s home: Dunmore') && !find(host6, (n) => n.tag === 'button'), 'read only: shown, no Forget');
  eq(talkModel(VIEW).told, [], 'none: no list');
}

const source = readFileSync(new URL('../../src/neuroscifi/presence/web/talk-card.mjs', import.meta.url), 'utf8');
ok(!/innerHTML|insertAdjacentHTML|outerHTML/.test(source), 'the card never parses HTML');
console.log(`talk card check ok (${checks} checks)`);
