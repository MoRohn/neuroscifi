// The ask box (docs/ui/PRESENCE_ARCHITECTURE.md §7.1, §7.3; docs/ui/RESPONSIVE_SPEC.md §3.5, §3.6; ADR-098), as the
// owner asked on 2026-12-04: "make sure the ask box is much more simplied in all versions, include a microphone icon
// for switching to/from voice mode. And make it all less clunky and the 'kind of research' selector should be removed
// and the model/system should automate and select automatically."
//
// At rest it is ONE rounded field (the pill): the text field, the page's microphone (the voice slot) and Send, in that
// order, at fixed places: nothing in the row moves when text comes or goes (fix round 1, R1); while the field is empty
// Send is dimmed and aria-disabled, and a tap on it does what Enter does. Nothing else is visible at rest: no visible
// label (the field's accessible name is the app's label), no count, no hint, no line and no space kept for one. Only
// when it is needed: the attach icon at the left of the field (only while the page says upload is on), More (only when
// the page gives it content: Pocket's Dictate), and, ABOVE the pill (R2: the pill never moves), joined to it as one
// opaque surface: the count from NEAR (80 %) of a limit, ONE state line with today's sentence for a real state and the
// actions it offers, and, after the console's privacy refusal, the box "Send these details to search providers
// anyway". There is no kind of research: the page sends every question as the automatic choice. Shared by the console
// and Pocket; each page gives it an adapter; it calls nothing on the network itself.
//
//   const ask = mountAsk(root, { app, limits, onSubmit, confirm, onMore, onAttach, onAction, top, slots, ids });
//   onSubmit({ text, disclose, ...extra }) -> Promise<outcome>   required (a missing one throws here); the only path to the
//            server. It may never settle: the ask box invents no timeout (it keeps "Working…" and `busy`), the page
//            owns timeouts. ask-state.mjs fromSubmit lists the outcomes.
//   confirm(action, { kinds, title, text, ok }) -> Promise<boolean>   the console's confirmation before a disclosure
//            (today's confirmAction dialog, with these words); required on the console (a missing one throws here)
//   onMore(open)  onAttach()  onAction(action, viewModel)   the page's own existing calls
//   top()   where the box may rise to, in px of the viewport: { field, state } or one number for both, or null (no cap).
//           field: the field's growth while typing stops there (the bottom of the entity's word, R3); state: the state
//           above the pill may take the room up to there (8 px under the header, lying over the entity if it must:
//           fix round 2, M3), and scrolls inside itself, from its first line, only past it
//   slots:  { attach: true only while upload is on, voice: the microphone's node (voice-talk.mjs), more: a node for
//            More (no node: no More) }
//   ids:    ids for the parts (the console passes askForm, askObjective, askBtn, askCount, askStatus, askDisclose,
//           askDiscloseRow); the same id twice in one mount, or an id already in the document, throws
//   ask.render(vm)  ask.setAvailability({ send, reason, online })  ask.value  ask.busy  ask.focus()
//   ask.clear()  ask.setDraft(text)  ask.send(text, extra)  ask.fit()  ask.dispose()  ask.slots.{voice, more}
//   ask.send(text, extra): the page's own question (the console's "Research this on the web now"), sent as a Send of
//           that text with `extra` given to onSubmit; the field keeps the person's draft
//
// Rules it keeps: Enter sends, Shift+Enter adds a line, an input method's Enter (composition) never sends; Enter or a
// tap on Send with an empty field sends nothing (the console says "Write a question or objective first.", Pocket
// nothing: "Type a question to enable Submit." names a Submit that is not there); while a submit is in flight Send and
// the disclosure box are disabled and another Enter does nothing; onSubmit is called once per Send, never again by
// itself; the field is emptied only when the outcome is accepted, and only if it still holds what was sent. After the
// console's privacy refusal the box shows while the refusal is open: while the field holds exactly the refused text
// (then the field is marked invalid), or, for the page's own question (ask.send's: the line and the confirmation name
// it), until the next input. A refusal of a text the person changed while it was in flight shows no box and does not
// mark the field: its line says nothing was sent and why (fix round 2, M1: "anyway" never sends what was removed).
// Any input removes the box and every action the outcome offered (as console.js clearPrivacy on input); ticking it
// asks the page's confirm, then sends the refused text once with disclose: true.
// Pocket has no override. While a Send is in flight or that refusal is open, render() of a task or outbox model (a
// poll) changes nothing: the line is about the newest question (B1); input, a new Send, clear() and setDraft() close
// the refusal. The visible line and its actions change at once; only the screen reader's announcement (a separate polite
// live region, outside the line so it is never hidden with it) waits, at most one per ANNOUNCE_GAP_MS (RESPONSIVE_SPEC
// §7.5), the latest text winning; the same words again are said again after a new Send or an edit, never for a
// repeated render alone. A model that is not one shows "Cannot tell what is happening with this question.". Focus:
// whether focus was inside the ask box is read when Send is pressed, before Send is disabled or hidden; after the
// outcome the field gets focus if it was, unless the page has meanwhile moved focus elsewhere. Text from data goes in
// with textContent only (`code` spans for the console's backticks, as its rich()). It holds no privacy sentence (owner
// decision O27): that is on the settings pages. Its real height (the dock it stands on included) is written to `--ask-h`
// on the page's root element, so the page keeps what it covers clear (scroll-padding, WCAG 2.4.11).
import { ACTIONS, LIMITS, TEXT, disclosure, fromDraft, fromSubmit, fromTask } from './ask-state.mjs';

export const ANNOUNCE_GAP_MS = 1500;
const SVG = 'http://www.w3.org/2000/svg';
const GLYPH = {
  send: 'M12 19V5M5 12l7-7 7 7',
  more: 'M12 5v14M5 12h14',
  attach: 'M20 11l-8 8a5 5 0 0 1-7-7l9-9a3.5 3.5 0 0 1 5 5l-9 9a2 2 0 0 1-3-3l8-8',
};
const PARTS = ['form', 'field', 'send', 'count', 'status', 'say', 'more', 'moreButton', 'attach', 'voice', 'disclose',
  'discloseRow'];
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
  // an id already in the page (another ask box, or the form this one replaces, still there)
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
  // the console's say(): `code` spans for backticks (console.js rich()); Pocket's text as it is. quote: the person's
  // own question inside the text, kept as plain text (its backticks are theirs; fix round 3, N7 d)
  const rich = (text) => text.split(/`([^`]+)`/).map((part, i) => {
    if (!(i % 2)) return part;
    const c = el('code');
    c.textContent = part;
    return c;
  });
  const write = (node, text, quote = '') => {
    if (app !== 'console') { node.textContent = text; return; }
    const at = quote ? text.indexOf(quote) : -1;
    const parts = at < 0 ? rich(text) : [...rich(text.slice(0, at)), quote, ...rich(text.slice(at + quote.length))];
    node.replaceChildren(...parts.filter((x) => x !== ''));
  };
  const quoteOf = (text) => (text === shownVm.line ? shownVm.quote || '' : '');

  // ---- the parts ----------------------------------------------------------------------------------------------------
  const form = el('form', 'ask-composer', { id: idOf('form'), novalidate: '' });
  // More: only when the page gives it content (Pocket's Dictate, owner decision O18)
  const moreNode = slots.more && typeof slots.more === 'object' ? slots.more : null;
  let panel = null, more = null;
  if (moreNode) {
    panel = el('div', 'ask-more', { id: idOf('more'), hidden: '' });
    const moreSlot = el('div', 'ask-more-slot');
    moreSlot.append(moreNode);
    panel.append(moreSlot);
    more = button('more', TEXT.both.more, 'ask-more-btn', { id: idOf('moreButton'), 'aria-expanded': 'false', 'aria-controls': idOf('more') });
  }
  const bar = el('div', 'ask-bar');
  const left = el('div', 'ask-slot ask-slot-left');
  let attach = null;
  if (slots.attach === true) {
    attach = button('attach', TEXT.both.attach, 'ask-attach', { id: idOf('attach') });
    left.append(attach);
  }
  if (more) left.append(more);
  const label = el('label', 'ask-field-wrap');
  const labelText = el('span', 'ask-vh');
  labelText.textContent = words.label.field;
  const fieldAttrs = { id: idOf('field'), rows: '1', placeholder: TEXT.both.placeholder, autocomplete: 'off',
    enterkeyhint: 'send', 'aria-describedby': idOf('count') };
  if (app === 'pocket') fieldAttrs.maxlength = String(limits.chars);        // Pocket's field today (index.html:11)
  const field = el('textarea', 'ask-field', fieldAttrs);
  label.append(labelText, field);
  const right = el('div', 'ask-slot ask-slot-right');
  // the microphone: always in the ask box when the page gives it (not swapped out while the person types)
  let voice = null;
  if (slots.voice && typeof slots.voice === 'object') {
    voice = el('div', 'ask-voice', { id: idOf('voice') });
    voice.append(slots.voice);
    right.append(voice);
  }
  const send = button('send', words.label.send, 'ask-send', { type: 'submit', id: idOf('send'), 'aria-describedby': idOf('status') });
  right.append(send);
  if (left.childNodes.length) bar.append(left);
  bar.append(label, right);
  // above the pill, only when there is something to say: the count, the one state line, its actions, the override
  // foot: the surface joined to the pill (its lower edge behind the pill's rounded corners, holding no content); in it
  // the part that scrolls, which ends at the pill's real top edge (fix round 2, M2)
  const foot = el('div', 'ask-foot', { hidden: '' });
  const inner = el('div', 'ask-foot-in');
  foot.append(inner);
  const count = el('p', 'ask-count', app === 'console' ? { id: idOf('count'), 'aria-live': 'polite' } : { id: idOf('count') });
  const status = el('p', 'ask-status', { id: idOf('status') });
  const actions = el('div', 'ask-actions');
  inner.append(count, status, actions);
  let box = null, row = null;
  if (app === 'console') {
    row = el('div', 'ask-disclose-row', { id: idOf('discloseRow'), hidden: '' });
    const check = el('label', 'ask-check');
    box = el('input', 'ask-disclose', { type: 'checkbox', id: idOf('disclose') });
    check.append(box, ' ' + words.label.disclose);
    row.append(check);
    inner.append(row);
  }
  const say = el('p', 'ask-vh ask-say', { id: idOf('say'), role: 'status', 'aria-live': 'polite', 'aria-atomic': 'true' });
  if (panel) form.append(panel);
  form.append(foot, bar, say);   // the state above the pill, in reading and Tab order too
  root.append(form);

  // ---- state: what is on screen, never a record of the request ------------------------------------------------------
  let busy = false, composing = false, disposed = false;
  let available = true, reason = null, online = true;
  let shownVm = fromDraft('', limits, { app });  // the last view model applied
  let refused = null;   // the console's privacy refusal: { text, kinds, own, extra } of the refused send (own: the field's)
  let timer = 0, pendingSay = null, saidAt = -Infinity, lastSaid = '';

  const draftNow = () => fromDraft(field.value, limits, { app });

  // why Send cannot be pressed, said on the state line only while the field holds text: the console's reason from the
  // page (setAvailability), Pocket's as research-ui.mjs buttons() says it, except "Type a question to enable Submit."
  // (with an empty field Send is dimmed and says what Enter says)
  function hint(draft, hasText) {
    if (!hasText) return '';
    const said = available ? '' : (typeof reason === 'string' && Object.hasOwn(words.why, reason) ? words.why[reason] : '');
    if (app === 'console' || !available) return said;
    if (busy) return '';                          // the line says "Sending your question…"
    if (!draft.count || draft.count.over) return words.line.shorten;
    return online ? '' : words.line.offlineHere;
  }

  function sync() {
    const draft = draftNow();
    // what the request allows (a draft model's controls are about its own text: the live draft decides those)
    const c = shownVm.from === 'draft' ? draft.controls : shownVm.controls;
    const hasText = field.value.trim() !== '';
    // always in the row (R1); empty: dimmed and aria-disabled, but a tap still says what Enter says
    send.disabled = busy || (hasText && (!available || !c.send.enabled || !draft.controls.send.enabled));
    if (hasText) send.removeAttribute('aria-disabled');
    else send.setAttribute('aria-disabled', 'true');
    if (more) more.disabled = busy || !c.more.enabled;
    if (attach) attach.disabled = busy || !c.attach.enabled;
    if (row) {
      row.hidden = !refusalOpen();
      box.disabled = busy;
    }
    // the count from NEAR of a limit, as today's words
    write(count, draft.count && draft.count.near ? draft.count.text : '');
    count.setAttribute('data-over', draft.count && draft.count.over ? 'true' : 'false');
    const why = hint(draft, hasText);
    // one state line: while the draft is over a limit the count is that line (an earlier outcome's line waits)
    const over = Boolean(draft.count && draft.count.over);
    const said = why || (shownVm.from === 'draft' || (over && app === 'console') ? '' : shownVm.line);
    write(status, said, quoteOf(said));
    status.setAttribute('data-tone', why ? (draft.count && draft.count.over ? 'danger' : 'warn') : shownVm.tone);
    const footWasHidden = foot.hidden;
    foot.hidden = !(count.textContent || status.textContent || actions.childNodes.length || (row && !row.hidden));
    // the count's live region was out of the page while nothing was above the field: its first words go through the
    // announcing line (the console's count only; Pocket's count is not live)
    if (footWasHidden && !foot.hidden && count.textContent && app === 'console') announce(count.textContent);
    // the room changes only when the state appears or goes (or the box's size, the window, the page: see fit());
    // a keystroke that changes neither reads no layout (fix round 2, M5)
    if (footWasHidden !== foot.hidden) fit();
  }

  // The room (R3, fix round 2 M2/M3, fix round 3 N4). The field grows by its own rule (6 lines / 40svh, ask.css) and
  // the room under top().field, the same with or without a state: a state never takes room from the field. The state
  // above the pill ends at the pill's real top edge (the layout does that) and may rise to top().state: past it, it
  // keeps a max-block-size and scrolls inside. Both are given back without top(). Run only when the room can change:
  // the box's size (the field's height, the state appearing, going or growing), the window, and the page's own call
  // when its entity moves or its word changes size (ask.fit()); never per keystroke.
  function fit() {
    if (disposed || typeof win.getComputedStyle !== 'function' || !field.style || !foot.style) return;
    const lim = typeof options.top === 'function' ? options.top() : null;
    const edge = (k) => { const v = typeof lim === 'number' ? lim : lim && typeof lim === 'object' ? lim[k] : null;
      return typeof v === 'number' && Number.isFinite(v) ? v : null; };
    const fieldTop = edge('field'), stateTop = edge('state');
    const px = (v) => parseFloat(v) || 0;
    const under = -px(win.getComputedStyle(foot).marginBottom);   // the part of the state behind the pill's corners
    if (stateTop === null) foot.style.removeProperty('max-block-size');
    else foot.style.setProperty('max-block-size', Math.max(0, bar.getBoundingClientRect().top + under - stateTop) + 'px');
    if (fieldTop === null) { field.style.removeProperty('--ask-room'); return; }
    const bottom = doc.documentElement.clientHeight - px(win.getComputedStyle(form).paddingBottom);
    const room = Math.max(0, bottom - fieldTop);
    const pill = px(win.getComputedStyle(bar).minHeight);
    const least = px(win.getComputedStyle(field).minHeight);
    const frame = pill - least;                                     // the pill's padding and border around the field
    field.style.setProperty('--ask-room', Math.max(least, room - frame) + 'px');
  }
  let fitting = 0;
  const later = typeof win.requestAnimationFrame === 'function' ? (fn) => win.requestAnimationFrame(fn) : null;
  // from the ResizeObserver: in the next frame, so the sizes fit() writes never loop inside one observation
  function fitSoon() {
    if (!later) { fit(); return; }
    if (fitting) return;
    fitting = later(() => { fitting = 0; fit(); });
  }

  function flush() {
    timer = 0;
    const text = pendingSay;
    pendingSay = null;
    if (disposed || text === null || text === lastSaid) return;
    write(say, text, quoteOf(text));              // the same words as the line (the console's `code` spans)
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
  // A task poll or the outbox replaces neither a Send in flight ("Working…": the line is about the newest question) nor
  // an open refusal: its line, aria-invalid and the box stay until the owner types, sends again, or the page calls
  // clear() or setDraft().
  function refusalOpen() { return refused !== null && (!refused.own || field.value === refused.text); }
  function render(vm) {
    if (disposed) return;
    const whole = vm && typeof vm === 'object' && typeof vm.line === 'string' && typeof vm.state === 'string'
      && vm.controls && ['send', 'talk', 'more', 'attach'].every((k) => vm.controls[k] && typeof vm.controls[k] === 'object');
    if (whole && (vm.from === 'task' || vm.from === 'outbox') && (busy || refusalOpen())) return;
    // a model that is not one says nothing about a send: the neutral "cannot tell"
    shownVm = whole ? vm : fromTask(null, { app });
    if (shownVm.from !== 'draft') {
      if (shownVm.invalid === true) field.setAttribute('aria-invalid', 'true');
      else field.removeAttribute('aria-invalid');
      // Pocket ties a refusal to the field (research-ui.mjs fail(), private_data)
      if (app === 'pocket') field.setAttribute('aria-describedby', shownVm.invalid === true ? idOf('count') + ' ' + idOf('status') : idOf('count'));
    }
    // a new kind of state is read from its first line; a refresh of the same kind (the 2-second poll) leaves a person
    // reading its later lines where they are (fix round 3, N7 f)
    if (form.getAttribute('data-state') !== shownVm.state) inner.scrollTop = 0;
    form.setAttribute('data-state', shownVm.state);
    actions.replaceChildren(...[shownVm.primary, shownVm.secondary].filter((a) => a && ACTIONS.includes(a.action)).map((a) => {
      const b = a.href ? el('a', 'ask-action', { href: a.href }) : el('button', 'ask-action', { type: 'button' });
      b.setAttribute('data-action', a.action);
      b.textContent = a.label;
      return b;
    }));
    sync();
    if (shownVm.from !== 'draft') announce(shownVm.line);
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

  // given: { text, extra } for a text the field does not hold (ask.send, or the refused text sent anyway)
  async function submit(disclose, given = null) {
    if (busy || disposed) return;
    const focusWasIn = form.contains(doc.activeElement);   // read before Send is disabled
    const text = given ? given.text : field.value;
    const trimmed = text.trim();
    if (given && !trimmed) return;
    if (!trimmed) {                                         // Enter or a tap with an empty field: nothing to send
      // the console says today's "Write a question or objective first."; Pocket's "Type a question to enable
      // Submit." is not shown (ASK-A D5: there is no Submit to enable)
      if (app === 'console') render(fromSubmit({ kind: 'empty' }, { app }));
      field.focus();
      return;
    }
    const draft = fromDraft(text, limits, { app });
    if (draft.count && draft.count.over) { field.focus(); return; }    // the count says why
    if (!available || !draft.controls.send.enabled || (shownVm.from !== 'draft' && !shownVm.controls.send.enabled)) return;
    busy = true;
    clearPrivacy();                               // a new send closes the refusal; its outcome may open a new one
    lastSaid = '';                                // each attempt is announced, even with the same words as the last
    render(fromSubmit({ kind: 'sending' }, { app }));
    let outcome;
    try {
      outcome = await options.onSubmit({ ...(given ? given.extra : null), text: trimmed, disclose: disclose === true });
    } catch {
      outcome = { kind: 'thrown' };
    }
    busy = false;
    if (disposed) return;
    // a privacy refusal names the page's own question (ask.send), or, when the person changed the field while it was
    // in flight, offers no "send anyway" at all: the box would send what they removed (fix round 2, M1)
    if (app === 'console' && outcome && typeof outcome === 'object' && outcome.kind === 'refused') {
      if (given) outcome = { ...outcome, question: trimmed };
      else if (field.value !== text) outcome = { ...outcome, edited: true };
    }
    const vm = fromSubmit(outcome, { app });
    if (vm.accepted && field.value === text) field.value = '';
    if (vm.override && row) {
      // own: the field's text (it is marked invalid); else the page's own question, which the field does not hold
      refused = { text, kinds: vm.kinds, own: !given, extra: given ? given.extra : null };
      box.checked = false;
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
    if (shownVm.state === 'empty') shownVm = draftNow();   // "write a question first" is no longer true
    lastSaid = '';                                // the next outcome is about this text: say it even if words repeat
    if (app === 'pocket') field.setAttribute('aria-describedby', idOf('count'));
    sync();
  });
  if (box) {
    on(box, 'change', async () => {
      if (!box.checked) return;
      const usable = () => !disposed && !busy && refusalOpen();
      if (!usable()) { box.checked = false; sync(); return; }
      let yes = false;
      try {
        yes = (await options.confirm('send-anyway', { kinds: refused.kinds,
          ...disclosure(refused.kinds, refused.own ? null : refused.text) })) === true;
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
      submit(true, refused.own ? null : { text: refused.text, extra: refused.extra });
    });
  }
  on(actions, 'click', (ev) => {
    const action = ev.target && typeof ev.target.getAttribute === 'function' ? ev.target.getAttribute('data-action') : null;
    if (!action || !ACTIONS.includes(action)) return;
    if (ev.target.tagName === 'A') ev.preventDefault();      // "Turn on web access" waits for the page that holds the switch
    call('onAction', action, shownVm);
  });
  if (more) on(more, 'click', () => openMore(more.getAttribute('aria-expanded') !== 'true'));
  if (attach) on(attach, 'click', () => call('onAttach'));
  // the real height for the page (scroll-padding: nothing focusable stays under the ask box, WCAG 2.4.11)
  const rootStyle = doc.documentElement && doc.documentElement.style;
  let sized = null;
  if (typeof win.ResizeObserver === 'function' && rootStyle) {
    sized = new win.ResizeObserver(() => {
      if (disposed) return;
      rootStyle.setProperty('--ask-h', form.getBoundingClientRect().height + 'px');
      fitSoon();
    });
    sized.observe(form, { box: 'border-box' });   // the dock's edge and padding change with the page (fix round 2, M4)
  }
  if (typeof win.addEventListener === 'function') on(win, 'resize', fit);
  // a control in the state that takes the focus is shown whole (the part scrolls inside itself; fix round 2, M2/M3)
  on(foot, 'focusin', (ev) => {
    if (ev.target && typeof ev.target.scrollIntoView === 'function') ev.target.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  });
  sync();
  fit();

  return {
    root: form,
    field,
    slots: { voice, more: moreNode },
    get value() { return field.value; },
    get busy() { return busy; },
    focus() { field.focus(); },
    clear() { field.value = ''; clearPrivacy(); sync(); },
    send(text, extra = {}) { return submit(false, { text: typeof text === 'string' ? text : '', extra }); },
    fit,
    setDraft(text) { field.value = typeof text === 'string' ? text : ''; clearPrivacy(); sync(); },
    // send: false while the page says Send cannot work (Pocket not paired or research off, the console's server
    // stopped), with reason a key of TEXT[app].why or none; online: false while the device is offline (Pocket's hint)
    setAvailability(state = {}) {
      available = state.send !== false;
      reason = typeof state.reason === 'string' ? state.reason : null;
      online = state.online !== false;
      sync();
    },
    render,
    dispose() {
      if (disposed) return;
      disposed = true;
      if (timer) win.clearTimeout(timer);
      timer = 0;
      if (fitting && typeof win.cancelAnimationFrame === 'function') win.cancelAnimationFrame(fitting);
      fitting = 0;
      pendingSay = null;
      if (sized) sized.disconnect();
      if (rootStyle) rootStyle.removeProperty('--ask-h');
      for (const [node, type, fn] of listeners) node.removeEventListener(type, fn);
      listeners.length = 0;
      form.remove();
    },
  };
}
