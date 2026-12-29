// The Growth view's Rest card (continual-learning spec section 12): drawn only from GET /api/rest (rest/view.py card),
// whose sentences are the ones `nsf rest` and `nsf growth` say, so the card and the terminal do not drift apart. The
// owner's commands go to POST /api/rest/{config, timing, undo}; none asks for a confirmation. console.js passes its
// helpers in (ctx), as for the Sleep card.

const s = { ctx: null };
const $ = (id) => document.getElementById(id);

// True when the command was carried out; a refusal is said by act, in the server's plain words.
async function post(control, path, body) {
  let done = false;
  await s.ctx.act(control, $('restStatus'), async () => {
    const out = await s.ctx.api('POST', path, body);
    done = true;
    draw(out.rest);
    return out.said.join(' ');
  });
  return done;
}

function onSwitch(ev) {
  const box = ev.currentTarget, on = box.checked;
  post(box, '/api/rest/config', { enabled: on }).then((done) => { if (!done) box.checked = !on; });
}

function button(label, path, body, name = null) {
  return s.ctx.h('button', { type: 'button', 'aria-label': name, onclick: (ev) => post(ev.currentTarget, path, body) }, label);
}

function switchControl(card) {
  const { h, agentText } = s.ctx;
  return h('div', {},
    h('label', { class: 'check switch', for: 'restSwitch' },
      h('input', { type: 'checkbox', role: 'switch', id: 'restSwitch', 'aria-label': 'Rest', checked: card.on, 'aria-describedby': 'restSwitchHelp', onchange: onSwitch }),
      h('span', { class: 'switchtrack', 'aria-hidden': 'true' }, h('span', { class: 'knob' })),
      h('span', { text: 'Rest' }),
      h('span', { class: 'switchword', 'aria-hidden': 'true', text: card.on ? 'On' : 'Off' })),
    h('p', { id: 'restSwitchHelp', class: 'sub', text: agentText(card.sleep_only ? 'It is set to learn only during Sleep. Turning Rest off and on again lets {agent} learn while you are away too.'
      : 'When it is on, {agent} learns from your repeated requests while you are away, and stops when you are back.') }));
}

function item(it) {
  const { h } = s.ctx;
  return h('li', {}, h('strong', { text: it.words }), h('p', { class: 'sub', text: [it.why, it.because].filter(Boolean).join(' ') }),
    it.undo ? button('Undo', '/api/rest/undo', { id: it.id }, `Undo: ${it.words}`) : null);
}

// What was learned and what is being worked on are shown; what was only noticed or left alone waits in a disclosure.
function group(g) {
  const { h } = s.ctx;
  const list = h('ul', { class: 'restlist' }, g.items.map(item));
  if (g.group === 'learned' || g.group === 'working') return h('div', {}, h('h4', { text: g.heading }), list);
  return h('details', {}, h('summary', { text: `${g.heading} (${g.items.length})` }), list);
}

function timing(card) {
  const { h } = s.ctx;
  const t = card.timing;
  if (!t) return [];
  const buttons = [
    card.on ? button(t.on ? 'Turn timing off' : 'Turn timing on', '/api/rest/timing', { action: t.on ? 'off' : 'on' }) : null,
    t.forget.includes('owner') ? button('Delete my timing', '/api/rest/timing', { action: 'forget', person: 'owner' }) : null,
    t.forget.includes('all') ? button('Delete everyone’s timing', '/api/rest/timing', { action: 'forget', person: 'all' }) : null];
  return [h('h3', { text: 'Timing' }), ...t.lines.map((text) => h('p', { class: 'sub', text })),
    h('div', { class: 'buttons', role: 'group', 'aria-label': 'Timing commands' }, buttons.filter(Boolean))];
}

export function render(card, ctx) {
  s.ctx = ctx;
  const { h, badge, empty, agentText } = ctx;
  const [first, ...rest] = card.state;
  return [
    h('p', { class: 'reststate' }, badge(card.on ? 'On' : 'Off', 'neutral'), ' ', first),
    ...rest.map((text) => h('p', { class: 'sub', text })),
    card.problem ? h('p', { class: 'sub' }, badge('Attention', 'warn'), ' ', card.problem) : null,
    switchControl(card),
    h('h3', { text: 'What it did' }), ...card.ran.map((text) => h('p', { text })),
    h('h3', { text: agentText('What {agent} is learning and has learned') }),
    ...(card.groups.length ? card.groups.map(group) : [empty('Nothing yet. This list fills while Rest is on.')]),
    ...timing(card)];
}

function draw(card) { s.ctx.redraw($('restCard'), ...render(card, s.ctx)); }

export async function show(ctx) {
  s.ctx = ctx;
  const card = await ctx.load('rest', [$('restCard')], () => ctx.api('GET', '/api/rest'));
  if (card) draw(card);
}
