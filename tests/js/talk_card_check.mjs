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

const ITEM = { id: 'de_1', words: 'Length: <b>short</b>', where: 'always', why: 'you said “<i>less</i>”', sure: 'Sure: you told me', withdraw: true };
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
  eq(m.items[0].text, 'Length: <b>short</b> (always). Why: you said “<i>less</i>”. Sure: you told me.', 'an item in plain words, its HTML as text');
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
const card = mountTalkCard(host, status, {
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
eq([sent.at(-1), status.textContent], [{ forget: true }, W.forgotten], 'Forget our conversations, confirmed');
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

// nothing could be read
const host2 = node('div'), status2 = node('p');
await mountTalkCard(host2, status2, { read: async () => { throw new Error('offline'); } }).load();
eq([status2.textContent, status2.attrs['data-tone']], ['How we talk could not be read: offline', 'warn'], 'unread, said');

const source = readFileSync(new URL('../../src/neuroscifi/presence/web/talk-card.mjs', import.meta.url), 'utf8');
ok(!/innerHTML|insertAdjacentHTML|outerHTML/.test(source), 'the card never parses HTML');
console.log(`talk card check ok (${checks} checks)`);
