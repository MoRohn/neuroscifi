// "How we talk" (RELATIONAL; dialogue/cli.py view() and change()): the card on the console's Privacy and web page and
// in Pocket's "Your machine" section, for the person the page talks as (the owner, or a Pocket family).
//   talkModel(view)            pure: what the card says and offers, in the fixed words below; the server's words for an
//                              item and the person's own words stay strings, for the page to set as text
//   onForgotten()   told once the server has forgotten every conversation: the page's bubble empties itself of them
//   mountTalkCard(host, status, {read, send, confirm, onForgotten})   draws it into `host` with createElement and
//                              textContent only, sends one change at a time (send(body) -> the new view) and says the
//                              outcome on `status`, the card's polite status line; confirm(title, text, ok) asks before
//                              Start over and Forget our conversations
// Each person has the two switches; a Pocket family's only narrow the owner's, so one the owner switched off is shown
// off and cannot be changed there (`allowed`). A device that follows the owner read-only (`read_only`, owner decision
// P-e) shows everything and changes nothing. Grayscale: only a failure is said in the warning tone.
import { agentText } from './agent.mjs';

export const TALK_WORDS = Object.freeze({
  talk: 'Talk with {agent}',
  talkHelp: 'Off: every question goes to research, as before.',
  learn: 'Keep signs of how you like to be talked to',
  learnHelp: 'Your privacy choice. Off: signs of how you talk are not kept, and habits learned from them are not used; what you said yourself stays in force.',
  held: 'Switched off on your machine.',
  readOnly: 'Change this on your machine.',
  damaged: 'The conversation settings could not be read, so talking and learning are off until they are saved again.',
  noModel: 'No answer model is set up, so {agent} cannot talk yet. Add one with nsf setup --with model.',
  learned: 'What {agent} has learned',
  nothing: 'Nothing learned yet.',
  item: '{words} ({where}). Why: {why}. {sure}.',
  notRight: 'Not right',
  choose: 'Choose for yourself',
  chooseHelp: 'Less or more of each, or natural to leave it to the conversation.',
  choice: Object.freeze({ less: 'Less', natural: 'Natural', more: 'More' }),
  choiceHelp: 'Less: {less}. More: {more}.',
  health: 'The last 14 days: {n}; misread {m}.',
  reset: 'Start over',
  resetTitle: 'Start over?',
  resetText: 'What was learned about talking with you is forgotten. What you said stays.',
  forget: 'Forget our conversations',
  forgetTitle: 'Forget our conversations?',
  forgetText: 'Everything you said, every reply and what was learned from them are forgotten, spoken ones included. This cannot be undone.',
  forgetOk: 'Forget',
  working: 'Working…',
  saved: 'Saved.',
  withdrawn: 'Switched off: {words}',
  resetDone: 'Started over: what was learned is forgotten.',
  forgotten: 'Forgotten: our conversations and what was learned from them.',
  exchanges: 'Earlier exchanges',
  exchangesHelp: 'Forget one exchange: what you said, the reply, what repeated it later and what was learned from it.',
  forgetOne: 'Forget',
  forgetOneTitle: 'Forget this exchange?',
  forgetOneText: '“{said}”, the reply, later exchanges that repeated it and what was learned from them are forgotten. This cannot be undone.',
  forgottenOne: 'Forgotten: that exchange and what repeated it.',
  told: 'What you told {agent} about yourself',
  toldHelp: 'Used in every conversation on the devices that talk as you. Forget one and it is not used again.',
  toldItem: '{words}. You said: “{said}”',
  forgetFact: 'Forget',
  forgetFactTitle: 'Forget this?',
  forgetFactText: '“{words}” is forgotten, the archives included. The exchange you said it in stays under Earlier exchanges.',
  forgottenFact: 'Forgotten: {words}',
  failed: 'Not saved: {message}',
  unread: 'How we talk could not be read: {message}',
});
const W = TALK_WORDS;
const CHOICES = ['less', 'natural', 'more'];
const isObj = (x) => x !== null && typeof x === 'object' && !Array.isArray(x);
const str = (x) => (typeof x === 'string' ? x : '');
const fill = (template, values) => agentText(template).replace(/\{(\w+)\}/g, (m, k) => (Object.hasOwn(values, k) ? String(values[k]) : m));

// What the card shows for `view` (GET /api/talk, Pocket's talk_state): never a throw; anything malformed is left out.
export function talkModel(view) {
  const v = isObj(view) ? view : {};
  const owner = v.owner === true, readOnly = v.read_only === true;
  const talk = v.talk === true, learn = v.learn === true, allowed = isObj(v.allowed) ? v.allowed : {};
  const items = (Array.isArray(v.learned) ? v.learned : []).filter((i) => isObj(i) && str(i.id) && str(i.words))
    .map((i) => ({ id: i.id, text: fill(W.item, { words: str(i.words), where: str(i.where), why: str(i.why), sure: str(i.sure) }),
      words: str(i.words), withdraw: i.withdraw === true }));
  const dimensions = (Array.isArray(v.dimensions) ? v.dimensions : []).filter((d) => isObj(d) && str(d.dimension) && str(d.name))
    .map((d) => ({ dimension: d.dimension, name: d.name, help: fill(W.choiceHelp, { less: str(d.less), more: str(d.more) }),
      choice: CHOICES.includes(d.choice) ? d.choice : 'natural' }));
  const h = isObj(v.health) ? v.health : {};
  const n = Number.isInteger(h.exchanges) ? h.exchanges : 0, m = Number.isInteger(h.misread) ? h.misread : 0;
  return {
    owner, talk, learn, readOnly,
    held: { talk: !owner && allowed.talk === false, learn: !owner && allowed.learn === false },
    notes: [v.damaged === true ? W.damaged : '', talk && v.available === false ? agentText(W.noModel) : ''].filter(Boolean),
    items, dimensions,
    exchanges: (Array.isArray(v.exchanges) ? v.exchanges : []).filter((x) => isObj(x) && str(x.turn) && str(x.said))
      .map((x) => ({ turn: x.turn, said: x.said })),
    told: (Array.isArray(v.told) ? v.told : []).filter((t) => isObj(t) && str(t.id) && str(t.words))
      .map((t) => ({ id: t.id, words: t.words, text: str(t.said) ? fill(W.toldItem, { words: t.words, said: t.said }) : t.words })),
    health: n > 0 ? fill(W.health, { n: n === 1 ? '1 exchange' : `${n} exchanges`, m: m === 0 ? 'never' : m === 1 ? 'once' : `${m} times` }) : '',
  };
}

export function mountTalkCard(host, status, { read, send, confirm, onForgotten } = {}) {
  const doc = host.ownerDocument;
  let busy = false, readOnly = false, last = null;      // last: the view the server sent last
  const el = (tag, attrs = {}, text = null) => {
    const node = doc.createElement(tag);
    for (const [k, value] of Object.entries(attrs)) node.setAttribute(k, value);
    if (text !== null) node.textContent = text;
    return node;
  };
  const say = (text, failed = false) => {
    if (!status) return;
    status.textContent = text;
    if (failed) status.setAttribute('data-tone', 'warn'); else status.removeAttribute('data-tone');
  };
  // One change at a time; a control changed meanwhile, or a change that failed, shows the server's value again (the
  // last view drawn), never a value that was not saved
  async function change(body, done, ask = null) {
    if (busy) { draw(last); return; }
    if (ask && !(await confirm?.(ask.title, ask.text, ask.ok))) return;
    busy = true;
    say(W.working);
    try {
      const view = await send(body);
      if (body.forget === true) onForgotten?.();
      draw(view);
      say(done);
    } catch (error) {
      draw(last);
      say(fill(W.failed, { message: str(error?.message) }), true);
    } finally {
      busy = false;
    }
  }
  function switchRow(label, help, on, key, held) {
    const id = `talk-${key}`;
    const row = el('label', { class: 'check' });
    const box = el('input', { type: 'checkbox', role: 'switch', id, 'aria-describedby': `${id}-help` });
    box.checked = on;
    box.disabled = held || readOnly;
    box.addEventListener('change', () => change({ [key]: box.checked }, W.saved));
    row.append(box, ' ' + agentText(label));
    return [row, el('p', { class: 'sub', id: `${id}-help` }, held ? W.held : help)];
  }
  function draw(view) {
    last = view;
    const focused = doc.activeElement && host.contains?.(doc.activeElement) ? doc.activeElement.id : '';
    const m = talkModel(view);
    readOnly = m.readOnly;
    const parts = readOnly ? [el('p', { class: 'sub' }, W.readOnly)] : [];
    parts.push(...switchRow(W.talk, W.talkHelp, m.talk, 'talk', m.held.talk),
      ...switchRow(W.learn, W.learnHelp, m.learn, 'learn', m.held.learn));
    for (const note of m.notes) parts.push(el('p', { class: 'msg', 'data-tone': 'warn' }, note));
    parts.push(el('h3', {}, agentText(W.learned)));
    if (m.items.length) {
      const list = el('ul', { class: 'talk-learned' });
      for (const item of m.items) {
        const li = el('li', {}, item.text);
        if (item.withdraw && !readOnly) {
          const b = el('button', { type: 'button', 'aria-label': `${W.notRight}: ${item.words}` }, W.notRight);
          b.addEventListener('click', () => change({ withdraw: item.id }, fill(W.withdrawn, { words: item.words })));
          li.append(' ', b);
        }
        list.append(li);
      }
      parts.push(list);
    } else parts.push(el('p', { class: 'sub' }, W.nothing));
    if (m.health) parts.push(el('p', { class: 'sub' }, m.health));
    const more = el('details', {});
    more.append(el('summary', {}, W.choose), el('p', { class: 'sub' }, W.chooseHelp));
    for (const d of m.dimensions) {
      const id = `talk-dim-${d.dimension}`;
      const label = el('label', { for: id }, d.name);
      const select = el('select', { id, 'aria-describedby': `${id}-help` });
      select.disabled = readOnly;
      for (const c of CHOICES) {
        const o = el('option', { value: c }, W.choice[c]);
        o.selected = c === d.choice;
        select.append(o);
      }
      select.addEventListener('change', () => change({ set: { dimension: d.dimension, choice: select.value } }, W.saved));
      more.append(label, select, el('p', { class: 'sub', id: `${id}-help` }, d.help));
    }
    parts.push(more);
    if (m.told.length) {               // Day 1: what they told about themselves, each fact forgotten on its own
      const facts = el('details', {});
      facts.append(el('summary', {}, agentText(W.told)), el('p', { class: 'sub' }, W.toldHelp));
      const list = el('ul', { class: 'talk-told' });
      for (const t of m.told) {
        const li = el('li', {}, t.text);
        if (!readOnly) {
          const b = el('button', { type: 'button', class: 'danger', 'aria-label': `${W.forgetFact}: ${t.words}` }, W.forgetFact);
          b.addEventListener('click', () => change({ forget_told: t.id }, fill(W.forgottenFact, { words: t.words }),
            { title: W.forgetFactTitle, text: fill(W.forgetFactText, { words: t.words }), ok: W.forgetFact }));
          li.append(' ', b);
        }
        list.append(li);
      }
      facts.append(list);
      parts.push(facts);
    }
    if (m.exchanges.length) {          // SEC-04: one older exchange forgotten from the page
      const older = el('details', {});
      older.append(el('summary', {}, W.exchanges), el('p', { class: 'sub' }, W.exchangesHelp));
      const list = el('ul', { class: 'talk-exchanges' });
      for (const x of m.exchanges) {
        const li = el('li', {}, x.said);
        if (!readOnly) {
          const b = el('button', { type: 'button', class: 'danger', 'aria-label': `${W.forgetOne}: ${x.said}` }, W.forgetOne);
          b.addEventListener('click', () => change({ forget: x.turn }, W.forgottenOne,
            { title: W.forgetOneTitle, text: fill(W.forgetOneText, { said: x.said }), ok: W.forgetOne }));
          li.append(' ', b);
        }
        list.append(li);
      }
      older.append(list);
      parts.push(older);
    }
    const row = el('div', { class: 'buttons' });
    const reset = el('button', { type: 'button' }, W.reset);
    reset.addEventListener('click', () => change({ reset: true }, W.resetDone, { title: W.resetTitle, text: W.resetText, ok: W.reset }));
    const forget = el('button', { type: 'button', class: 'danger' }, W.forget);
    forget.addEventListener('click', () => change({ forget: true }, W.forgotten, { title: W.forgetTitle, text: W.forgetText, ok: W.forgetOk }));
    row.append(reset, forget);
    if (!readOnly) parts.push(row);
    host.replaceChildren(...parts);
    if (focused) doc.getElementById?.(focused)?.focus?.();     // the keyboard stays where it was
    host.removeAttribute('aria-busy');
  }
  async function load() {
    try {
      draw(await read());
    } catch (error) {
      host.removeAttribute('aria-busy');
      say(fill(W.unread, { message: str(error?.message) }), true);
    }
  }
  return { load, draw };
}
