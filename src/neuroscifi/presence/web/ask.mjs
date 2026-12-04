// The composer (docs/ui/PRESENCE_ARCHITECTURE.md §7.1, §7.3; docs/ui/RESPONSIVE_SPEC.md §3.5, §3.6; ADR-098): one
// labelled multi-line field and its button slots: More on the left (the kind of research, the console's "send these
// details anyway" box after a privacy refusal, the page's own content; attach beside More from 360 px of composer
// width while the page says upload is on, inside More when narrower), Talk or Send on the right (Send while the field
// holds text; Talk otherwise, and the voice slot also while the page says a capture is live), and under it the count,
// the status line, why Send cannot be pressed, and the actions the line offers. Shared by the console and Pocket; each
// page gives it an adapter (5D, 5F); it calls nothing on the network itself.
//
//   const ask = mountAsk(root, { app, limits, onSubmit, confirm, onTalk, onMore, onAttach, onAction, modes, slots, ids });
//   onSubmit({ text, mode, disclose }) -> Promise<outcome>   required (a missing one throws here); the only path to the
//            server. It may never settle: the composer invents no timeout (it keeps "Working…" and `busy`), the page
//            owns timeouts. ask-state.mjs fromSubmit lists the outcomes.
//   confirm(action, { kinds, title, text, ok }) -> Promise<boolean>   the console's confirmation before a disclosure
//            (today's confirmAction dialog, with these words); required on the console (a missing one throws here)
//   onTalk()  onMore(open)  onAttach()  onAction(action, viewModel)   the page's own existing calls
//   modes:  [{ value, label }] for "Kind of research" (ask.setModes replaces them)
//   slots:  { attach: true only while upload is on, voice: a node for the right slot (5C), more: a node for More }
//   ids:    ids for the parts (5D passes askForm, askObjective, askBtn, askCount, askStatus, askMode, askDisclose,
//           askDiscloseRow); the same id twice in one mount, or an id already in the document, throws
//   ask.render(vm)  ask.setAvailability({ send, reason, online })  ask.setCapture(live)  ask.setModes(list)
//   ask.value  ask.busy  ask.focus()  ask.clear()  ask.setDraft(text)  ask.dispose()  ask.slots.{voice, more}
//
// Rules it keeps: Enter sends, Shift+Enter adds a line, an input method's Enter (composition) never sends; while a
// submit is in flight Send and the disclosure box are disabled and another Enter does nothing; onSubmit is called once
// per Send, never again by itself; the field is emptied only when the outcome is accepted, and only if it still holds
// what was sent. After the console's privacy refusal the box "Send these details to search providers anyway" (inside
// More) exists only while the field holds exactly the refused text: any input removes it and every action the outcome
// offered (as console.js clearPrivacy on input); ticking it asks the page's confirm, then sends that same text once with
// disclose: true. Pocket has no override. While that refusal is open, render() of a task or outbox model (a poll) leaves
// the refusal's line, aria-invalid and box in place; input, a new Send, clear() and setDraft() close it. The visible line and its actions change at once; only the screen reader's
// announcement (a separate polite live region) waits, at most one per ANNOUNCE_GAP_MS (RESPONSIVE_SPEC §7.5), the latest
// text winning; the same words again are said again after a new Send or an edit, never for a repeated render alone. A
// model that is not one shows "Cannot tell what is happening with this question.". Focus: whether focus was inside the composer is read when Send is pressed, before Send is disabled or
// hidden; after the outcome the field gets focus if it was, unless the page has meanwhile moved focus elsewhere. Text
// from data goes in with textContent only (`code` spans for the console's backticks, as its rich()). It holds no
// privacy sentence (owner decision O27): that is on the settings pages.
import { ACTIONS, LIMITS, TEXT, disclosure, fromDraft, fromSubmit, fromTask } from './ask-state.mjs';

export const ANNOUNCE_GAP_MS = 1500;
const SVG = 'http://www.w3.org/2000/svg';
const GLYPH = {
  send: 'M12 19V5M5 12l7-7 7 7',
  talk: 'M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3',
  more: 'M12 5v14M5 12h14',
  attach: 'M20 11l-8 8a5 5 0 0 1-7-7l9-9a3.5 3.5 0 0 1 5 5l-9 9a2 2 0 0 1-3-3l8-8',
};
const PARTS = ['form', 'field', 'send', 'count', 'status', 'say', 'why', 'more', 'moreButton', 'attach', 'voice', 'mode',
  'disclose', 'discloseRow'];
let made = 0;

export function mountAsk(root, options = {}) {
  const app = options.app === 'pocket' ? 'pocket' : 'console';
  if (typeof options.onSubmit !== 'function') throw new TypeError('mountAsk: onSubmit must be a function');
  // the console's privacy refusal tells the owner to tick the disclosure box, which asks the page's confirmation first
  if (app === 'console' && typeof options.confirm !== 'function') throw new TypeError('mountAsk: the console needs confirm');
  const doc = root.ownerDocument;
  const ids = options.ids ?? {};
  const given = PARTS.map((p) => ids[p]).filter((v) => typeof v === 'string' && v);
  if (new Set(given).size !== given.length) throw new TypeError('mountAsk: the same id is given to two parts');
  // an id already in the page (another composer, or the form this one replaces, still there)
  if (typeof doc.getElementById === 'function' && given.some((id) => doc.getElementById(id))) {
    throw new TypeError('mountAsk: an id is already in the page');
  }
  const win = doc.defaultView ?? globalThis;
  const words = TEXT[app];
  const limits = options.limits ?? LIMITS[app];
  const slots = options.slots ?? {};
  const call = (name, ...args) => (typeof options[name] === 'function' ? options[name](...args) : undefined);
  const n = (made += 1);
  const idOf = (part) => (typeof ids[part] === 'string' && ids[part] ? ids[part] : 'ask-' + n + '-' + part);
  const listeners = [];
  const on = (el, type, fn) => { el.addEventListener(type, fn); listeners.push([el, type, fn]); };

  const el = (tag, cls, attrs = {}) => {
    const node = doc.createElement(tag);
    if (cls) node.setAttribute('class', cls);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    return node;
  };
  const glyph = (name) => {
    const svg = doc.createElementNS(SVG, 'svg');
    for (const [k, v] of [['viewBox', '0 0 24 24'], ['aria-hidden', 'true'], ['focusable', 'false'], ['class', 'ask-glyph']]) svg.setAttribute(k, v);
    const path = doc.createElementNS(SVG, 'path');
    path.setAttribute('d', GLYPH[name]);
    svg.append(path);
    return svg;
  };
  const button = (name, said, cls, attrs = {}) => {
    const b = el('button', 'ask-btn ' + cls, { type: 'button', ...attrs });
    const text = el('span', 'ask-vh');
    text.textContent = said;
    b.append(glyph(name), text);
    return b;
  };
  // the console's say(): `code` spans for backticks (console.js rich()); Pocket's text as it is
  const write = (node, text) => {
    if (app !== 'console') { node.textContent = text; return; }
    node.replaceChildren(...text.split(/`([^`]+)`/).map((part, i) => {
      if (!(i % 2)) return part;
      const c = el('code');
      c.textContent = part;
      return c;
    }).filter((x) => x !== ''));
  };

  // ---- the parts ----------------------------------------------------------------------------------------------------
  const form = el('form', 'ask-composer', { id: idOf('form'), novalidate: '' });
  const panel = el('div', 'ask-more', { id: idOf('more'), hidden: '' });
  const modeLabel = el('label', 'ask-mode-label', { for: idOf('mode') });
  modeLabel.textContent = TEXT.both.mode;
  const select = el('select', 'ask-mode', { id: idOf('mode') });
  panel.append(modeLabel, select);
  let box = null, row = null;
  if (app === 'console') {
    row = el('div', 'ask-disclose-row', { id: idOf('discloseRow'), hidden: '' });
    const check = el('label', 'ask-check');
    box = el('input', 'ask-disclose', { type: 'checkbox', id: idOf('disclose') });
    check.append(box, ' ' + words.label.disclose);
    row.append(check);
    panel.append(row);
  }
  const moreSlot = el('div', 'ask-more-slot');
  panel.append(moreSlot);
  const bar = el('div', 'ask-bar');
  const left = el('div', 'ask-slot ask-slot-left');
  const more = button('more', TEXT.both.more, 'ask-more-btn', { id: idOf('moreButton'), 'aria-expanded': 'false', 'aria-controls': idOf('more') });
  left.append(more);
  let attach = null, attachInMore = null;
  if (slots.attach === true) {
    attach = button('attach', TEXT.both.attach, 'ask-attach', { id: idOf('attach') });
    left.append(attach);
    attachInMore = el('button', 'ask-attach-more', { type: 'button' });
    attachInMore.textContent = TEXT.both.attach;
    panel.append(attachInMore);
  }
  const label = el('label', 'ask-field-wrap');
  const labelText = el('span', 'ask-vh');
  labelText.textContent = words.label.field;
  const fieldAttrs = { id: idOf('field'), rows: '1', placeholder: TEXT.both.placeholder, autocomplete: 'off',
    enterkeyhint: 'send', 'aria-describedby': idOf('count') };
  if (app === 'pocket') fieldAttrs.maxlength = String(limits.chars);        // Pocket's field today (index.html:11)
  const field = el('textarea', 'ask-field', fieldAttrs);
  label.append(labelText, field);
  const right = el('div', 'ask-slot ask-slot-right');
  const voice = el('div', 'ask-voice', { id: idOf('voice') });
  const talk = button('talk', TEXT.both.talk, 'ask-talk');
  if (slots.voice && typeof slots.voice === 'object') voice.append(slots.voice);
  else voice.append(talk);
  const send = button('send', words.label.send, 'ask-send', { type: 'submit', id: idOf('send'), 'aria-describedby': idOf('why') });
  right.append(voice, send);
  bar.append(left, label, right);
  const foot = el('div', 'ask-foot');
  const count = el('p', 'ask-count', app === 'console' ? { id: idOf('count'), 'aria-live': 'polite' } : { id: idOf('count') });
  const status = el('p', 'ask-status', { id: idOf('status') });
  const why = el('p', 'ask-why', { id: idOf('why') });
  const actions = el('div', 'ask-actions');
  const say = el('p', 'ask-vh ask-say', { id: idOf('say'), role: 'status', 'aria-live': 'polite', 'aria-atomic': 'true' });
  foot.append(count, status, why, actions, say);
  if (slots.more && typeof slots.more === 'object') moreSlot.append(slots.more);
  form.append(panel, bar, foot);
  root.append(form);

  // ---- state: what is on screen, never a record of the request ------------------------------------------------------
  let busy = false, composing = false, disposed = false, capturing = false;
  let available = true, reason = null, online = true;
  let shownVm = fromDraft('', limits, { app });  // the last view model applied
  let refused = null;                            // the console's privacy refusal: { text, kinds } of the refused send
  let timer = 0, pendingSay = null, saidAt = -Infinity, lastSaid = '';

  function setModes(list) {
    const was = select.value;
    select.replaceChildren(...(Array.isArray(list) ? list : []).filter((m) => m && typeof m.value === 'string').map((m) => {
      const o = el('option', null, { value: m.value });
      o.textContent = typeof m.label === 'string' ? m.label : m.value;
      return o;
    }));
    if ([...select.childNodes].some((o) => o.getAttribute && o.getAttribute('value') === was)) select.value = was;
  }
  setModes(options.modes);

  const draftNow = () => fromDraft(field.value, limits, { app, mode: select.value });

  // why Send cannot be pressed: the console's askBtn-why (enable()), Pocket's researchsubmithint (buttons())
  function hint(draft, hasText) {
    const said = available ? '' : (typeof reason === 'string' && Object.hasOwn(words.why, reason) ? words.why[reason] : '');
    if (app === 'console') return said;
    const over = !draft.count || draft.count.over;
    if (available && !busy && hasText && !over) return online ? '' : words.line.offlineHere;
    if (!available) return said;
    if (busy) return '';                          // the status line says "Sending your question…"
    return hasText ? words.line.shorten : words.line.typeFirst;
  }

  function sync() {
    const draft = draftNow();
    // what the request allows (a draft model's controls are about its own text: the live draft decides those)
    const c = shownVm.from === 'draft' ? draft.controls : shownVm.controls;
    const hasText = field.value.trim() !== '';
    // which of Talk and Send shows is the live field's; a live capture keeps the voice slot beside Send
    send.hidden = !hasText;
    voice.hidden = hasText && !capturing;
    send.disabled = busy || !available || !c.send.enabled || !draft.controls.send.enabled;
    talk.disabled = busy || !c.talk.enabled;
    more.disabled = busy || !c.more.enabled;
    more.hidden = !c.more.shown;
    select.disabled = busy;
    if (attach) attach.disabled = attachInMore.disabled = busy || !c.attach.enabled;
    if (row) {
      row.hidden = !(refused && field.value === refused.text);
      box.disabled = busy;
    }
    write(count, draft.count ? draft.count.text : '');
    count.setAttribute('data-over', draft.count && draft.count.over ? 'true' : 'false');
    write(why, hint(draft, hasText));
  }

  function flush() {
    timer = 0;
    const text = pendingSay;
    pendingSay = null;
    if (disposed || text === null || text === lastSaid) return;
    say.textContent = text;
    lastSaid = text;
    saidAt = Date.now();
  }
  // the screen reader's announcement: at most one per ANNOUNCE_GAP_MS, the latest text winning
  function announce(text) {
    if (!text) return;
    if (timer) { pendingSay = text; return; }
    if (text === lastSaid) return;
    pendingSay = text;
    const wait = saidAt + ANNOUNCE_GAP_MS - Date.now();
    if (wait <= 0) flush();
    else timer = win.setTimeout(flush, wait);
  }

  // Apply a view model: the line, its tone and its actions at once; the announcement through announce().
  // A task poll or the outbox does not replace an open refusal (the field still holds the refused text): its line,
  // aria-invalid and the box stay until the owner types, sends again, or the page calls clear() or setDraft().
  const refusalOpen = () => refused !== null && field.value === refused.text;
  function render(vm) {
    if (disposed) return;
    const whole = vm && typeof vm === 'object' && typeof vm.line === 'string' && typeof vm.state === 'string'
      && vm.controls && ['send', 'talk', 'more', 'attach'].every((k) => vm.controls[k] && typeof vm.controls[k] === 'object');
    if (whole && (vm.from === 'task' || vm.from === 'outbox') && refusalOpen()) return;
    // a model that is not one says nothing about a send: the neutral "cannot tell"
    shownVm = whole ? vm : fromTask(null, { app });
    if (shownVm.from !== 'draft') {
      if (shownVm.invalid === true) field.setAttribute('aria-invalid', 'true');
      else field.removeAttribute('aria-invalid');
      // Pocket ties a refusal to the field (research-ui.mjs fail(), private_data)
      if (app === 'pocket') field.setAttribute('aria-describedby', shownVm.invalid === true ? idOf('count') + ' ' + idOf('status') : idOf('count'));
    }
    write(status, shownVm.line);
    status.setAttribute('data-tone', shownVm.tone);
    form.setAttribute('data-state', shownVm.state);
    actions.replaceChildren(...[shownVm.primary, shownVm.secondary].filter((a) => a && ACTIONS.includes(a.action)).map((a) => {
      const b = a.href ? el('a', 'ask-action', { href: a.href }) : el('button', 'ask-action', { type: 'button' });
      b.setAttribute('data-action', a.action);
      b.textContent = a.label;
      return b;
    }));
    announce(status.textContent);
    sync();
  }

  function clearPrivacy() {
    refused = null;
    if (box) box.checked = false;
    field.removeAttribute('aria-invalid');
  }

  function openMore(open) {
    more.setAttribute('aria-expanded', open ? 'true' : 'false');
    panel.hidden = !open;
    call('onMore', open);
  }

  async function submit(disclose) {
    if (busy || disposed) return;
    const focusWasIn = form.contains(doc.activeElement);   // read before Send is disabled or hidden
    const text = field.value;
    const trimmed = text.trim();
    const mode = select.value;
    if (!trimmed) { render(fromSubmit({ kind: 'empty' }, { app })); field.focus(); return; }
    const draft = fromDraft(text, limits, { app, mode });
    if (draft.count && draft.count.over) { field.focus(); return; }    // the count says why (askCount)
    if (!available || !draft.controls.send.enabled || (shownVm.from !== 'draft' && !shownVm.controls.send.enabled)) return;
    busy = true;
    clearPrivacy();                               // a new send closes the refusal; its outcome may open a new one
    lastSaid = '';                                // each attempt is announced, even with the same words as the last
    render(fromSubmit({ kind: 'sending' }, { app }));
    let outcome;
    try {
      outcome = await options.onSubmit({ text: trimmed, mode, disclose: disclose === true });
    } catch {
      outcome = { kind: 'thrown' };
    }
    busy = false;
    if (disposed) return;
    const vm = fromSubmit(outcome, { app });
    if (vm.accepted && field.value === text) field.value = '';
    if (vm.override && row) {
      refused = { text, kinds: vm.kinds };
      box.checked = false;
      if (panel.hidden) openMore(true);
    } else if (vm.accepted) {
      clearPrivacy();
    } else if (box) {
      box.checked = false;
    }
    render(vm);
    if (focusWasIn) {
      const now = doc.activeElement;
      if (!now || now === doc.body || form.contains(now)) field.focus();
    }
  }

  // ---- events -------------------------------------------------------------------------------------------------------
  on(form, 'submit', (ev) => { ev.preventDefault(); submit(false); });
  on(field, 'compositionstart', () => { composing = true; });
  on(field, 'compositionend', () => { composing = false; });
  on(field, 'keydown', (ev) => {
    if (ev.key !== 'Enter' || ev.shiftKey) return;
    if (composing || ev.isComposing || ev.keyCode === 229) return;   // an input method's Enter picks a word
    ev.preventDefault();
    submit(false);
  });
  on(field, 'input', () => {
    // as console.js clearPrivacy on input: the override and every action of the last outcome go
    clearPrivacy();
    actions.replaceChildren();
    lastSaid = '';                                // the next outcome is about this text: say it even if words repeat
    if (app === 'pocket') field.setAttribute('aria-describedby', idOf('count'));
    sync();
  });
  on(select, 'change', () => sync());
  if (box) {
    on(box, 'change', async () => {
      if (!box.checked) return;
      const usable = () => !disposed && !busy && refused !== null && field.value === refused.text;
      if (!usable()) { box.checked = false; sync(); return; }
      let yes = false;
      try {
        yes = (await options.confirm('send-anyway', { kinds: refused.kinds, ...disclosure(refused.kinds) })) === true;
      } catch {
        yes = false;
      }
      if (disposed) return;
      if (!yes || !usable()) {
        box.checked = false;
        if (!yes) box.focus();
        sync();
        return;
      }
      submit(true);
    });
  }
  on(actions, 'click', (ev) => {
    const action = ev.target && typeof ev.target.getAttribute === 'function' ? ev.target.getAttribute('data-action') : null;
    if (!action || !ACTIONS.includes(action)) return;
    if (ev.target.tagName === 'A') ev.preventDefault();      // "Turn on web access" waits for the page that holds the switch
    call('onAction', action, shownVm);
  });
  on(talk, 'click', () => call('onTalk'));
  on(more, 'click', () => openMore(more.getAttribute('aria-expanded') !== 'true'));
  if (attach) {
    on(attach, 'click', () => call('onAttach'));
    on(attachInMore, 'click', () => call('onAttach'));
  }
  sync();

  return {
    root: form,
    field,
    slots: { voice, more: moreSlot },
    get value() { return field.value; },
    get busy() { return busy; },
    focus() { field.focus(); },
    clear() { field.value = ''; clearPrivacy(); sync(); },
    setDraft(text) { field.value = typeof text === 'string' ? text : ''; clearPrivacy(); sync(); },
    setModes(list) { setModes(list); sync(); },
    // send: false while the page says Send cannot work (Pocket not paired or research off, the console's web access
    // off), with reason a key of TEXT[app].why; online: false while the device is offline (Pocket's hint)
    setAvailability(state = {}) {
      available = state.send !== false;
      reason = typeof state.reason === 'string' ? state.reason : null;
      online = state.online !== false;
      sync();
    },
    // live: the page's capture (5C's microphone) is running: the voice slot stays shown, beside Send
    setCapture(live) { capturing = live === true; sync(); },
    render,
    dispose() {
      if (disposed) return;
      disposed = true;
      if (timer) win.clearTimeout(timer);
      timer = 0;
      pendingSay = null;
      for (const [node, type, fn] of listeners) node.removeEventListener(type, fn);
      listeners.length = 0;
      form.remove();
    },
  };
}
