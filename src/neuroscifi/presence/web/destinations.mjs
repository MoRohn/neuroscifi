// The one destination table of the console and Pocket (docs/ui/PRESENCE_ARCHITECTURE.md §3 and §5; ADR-095, ADR-097).
// Plain data and pure functions: no DOM, no imports, no storage. The menu and palette, both routers and the parity
// checks read it; nothing else lists destinations. What a page may show is decided by the app and the server's answer
// (`capabilities`), never by the screen: nothing here reads the viewport, the pointer or the browser's name.
// A hint that names the agent holds its token ({agent}); shell.mjs shows and searches it through agent.mjs.

export const GROUPS = Object.freeze(['Presence', 'Workspace', 'Mind', 'System']);
export const MODES = Object.freeze(['presence', 'workspace', 'control']);
export const APPS = Object.freeze(['console', 'pocket']);
export const DEFAULT_ID = 'presence';
// Addresses an app consumes before routing (§3.1 rule 2): they are never destinations and never routed.
export const CONSUMED = Object.freeze({ console: Object.freeze(['#token=']), pocket: Object.freeze(['#pair=']) });
// An item address `#<hash>/<id>` (§3.1 rule 3): the id is one path segment of safe characters.
const ITEM_ID = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/;

// `navId`: the element id an entry's link carries, where today's scripts address a navigation link by id
// (research-ui.mjs:128 `navresearch`, pocket-voice.mjs:7 `navvoice`; §3.5). Null elsewhere.
const d = (entry) => ({ count: null, ask: false, menu: true, needs: null, item: null, navId: null, ...entry,
  legacy: Object.freeze([...(entry.legacy ?? [])]), sections: Object.freeze([...entry.sections]),
  keywords: Object.freeze([...(entry.keywords ?? [])]) });

const CONSOLE = [
  d({ id: 'presence', group: 'Presence', mode: 'presence', hash: '#presence', sections: ['home'], heading: 'h-presence',
    label: 'Presence', hint: 'Ask, and see what {agent} is doing now', order: 10, ask: true,
    keywords: ['home', 'ask', 'now', 'doing', 'start'] }),
  d({ id: 'voice', group: 'Presence', mode: 'presence', hash: '#voice', sections: ['voice'], heading: 'h-voice',
    label: 'Voice', hint: 'Talk and listen', order: 20, keywords: ['talk', 'speak', 'microphone', 'listen', 'voice check'] }),
  d({ id: 'research', group: 'Workspace', mode: 'workspace', hash: '#research', sections: ['research'],
    heading: 'h-research', label: 'Research', hint: 'Ask the web, follow tasks, read reports', order: 10, ask: true,
    count: 'activeCount', keywords: ['ask', 'question', 'report', 'history', 'sources', 'web', 'tasks'] }),
  d({ id: 'questions', group: 'Workspace', mode: 'workspace', hash: '#questions', sections: ['questions'],
    heading: 'h-questions', label: 'Questions', hint: 'Questions waiting for your answer', order: 20,
    count: 'openCount', keywords: ['answer', 'waiting', 'approval', 'pending'] }),
  d({ id: 'artifacts', group: 'Workspace', mode: 'workspace', hash: '#artifacts', sections: ['artifacts'],
    heading: 'h-artifacts', label: 'Made and kept', hint: 'Make, upload and keep things', order: 30,
    keywords: ['artifacts', 'make', 'upload', 'file', 'picture', 'table', 'document', 'kept', 'history'] }),
  d({ id: 'knowledge', group: 'Mind', mode: 'control', hash: '#knowledge', sections: ['knowledge'],
    heading: 'h-knowledge', label: 'Knowledge', hint: 'What {agent} has learned, and the review queue', order: 10,
    item: Object.freeze({ kind: 'knowledge', mode: 'workspace' }),
    keywords: ['facts', 'claims', 'learned', 'review', 'search', 'accept', 'reject'] }),
  d({ id: 'monitors', group: 'Mind', mode: 'control', hash: '#monitors', sections: ['monitors'], heading: 'h-monitors',
    label: 'Monitors', hint: 'Topics {agent} re-checks on a schedule', order: 15,
    keywords: ['monitor', 'watch', 'schedule', 'topic', 're-check', 'findings'] }),
  d({ id: 'teach', group: 'Mind', mode: 'control', hash: '#teach', sections: ['teach'], heading: 'h-teach',
    label: 'Teach & beliefs', hint: 'Teach {agent} and review beliefs', order: 20,
    keywords: ['teach', 'beliefs', 'teach and beliefs', 'observe', 'epoch', 'match', 'decision', 'explain'] }),
  d({ id: 'evidence', group: 'Mind', mode: 'control', hash: '#evidence', sections: ['evidence'], heading: 'h-evidence',
    label: 'Evidence', hint: 'The record behind what {agent} believes', order: 30,
    keywords: ['journal', 'camera', 'partner', 'proof', 'record'] }),
  d({ id: 'graphs', group: 'Mind', mode: 'control', hash: '#graphs', sections: ['graphs'], heading: 'h-graphs',
    label: 'Graphs', hint: 'Relationship graphs and fitting jobs', order: 40,
    item: Object.freeze({ kind: 'graph', mode: 'workspace' }),
    keywords: ['graph', 'relationships', 'simulate', 'datasets', 'fit', 'map'] }),
  d({ id: 'memory', group: 'Mind', mode: 'control', hash: '#memory', sections: ['memory'], heading: 'h-memory',
    label: 'Memory log', hint: 'What was kept, decided and deleted', order: 50,
    keywords: ['memory', 'memory log', 'deleted', 'decisions', 'browse', 'forget', 'inventory', 'history'] }),
  d({ id: 'growth', group: 'Mind', mode: 'control', hash: '#growth', sections: ['growth'], heading: 'h-growth',
    label: 'Growth', hint: 'How {agent} is developing, what was imagined, curiosity', order: 60,
    keywords: ['development', 'imagined', 'curiosity', 'counters', 'self'] }),
  d({ id: 'overview', group: 'System', mode: 'control', hash: '#overview', sections: ['overview'],
    heading: 'h-overview', label: 'Overview', hint: 'Health, resources and instance details', order: 10,
    keywords: ['status', 'overview', 'health', 'instance', 'writes', 'regulation', 'resources', 'providers', 'provider health', 'language model', 'birth'] }),
  d({ id: 'autonomy', group: 'System', mode: 'control', hash: '#autonomy', sections: ['autonomy'],
    heading: 'h-autonomy', label: 'Autonomy', hint: 'What {agent} may do without being asked', order: 20,
    keywords: ['autonomous', 'budget', 'limits', 'candidates', 'decisions', 'research nodes', 'devices', 'history'] }),
  d({ id: 'checkpoints', group: 'System', mode: 'control', hash: '#checkpoints', sections: ['checkpoints'],
    heading: 'h-checkpoints', label: 'Checkpoints', hint: 'Save and restore states', order: 30,
    keywords: ['backup', 'restore', 'save', 'snapshot', 'export', 'download', 'copy'] }),
  d({ id: 'phones', group: 'System', mode: 'control', hash: '#phones', sections: ['phones'], heading: 'h-phones',
    label: 'Add a device', hint: 'Pair a phone, tablet or computer', order: 40,
    keywords: ['device', 'devices', 'computer', 'laptop', 'desktop', 'pairing', 'phone', 'tablet', 'pair', 'add a phone', 'pocket', 'qr', 'unpair'] }),
  d({ id: 'places', group: 'System', mode: 'control', hash: '#places', sections: ['places'], heading: 'h-places',
    label: 'Allowed places', hint: 'Folders where {agent} may act when you ask', order: 45,
    keywords: ['folder', 'folders', 'allow', 'allowed', 'act', 'files', 'actions', 'grant', 'permission', 'remove', 'places'] }),
  // Day 1 package 6 (I5, docs/release/day1-2026-12-16/MANAGE_PAGES.md): the trash of the allowed folders, and updating
  // or removing the product, which the installer does (nothing is removed from the page)
  d({ id: 'trash', group: 'System', mode: 'control', hash: '#trash', sections: ['trash'], heading: 'h-trash',
    label: 'Trash', hint: 'Bring back what {agent} removed or wrote over', order: 47,
    keywords: ['trash', 'restore', 'put back', 'undo', 'deleted', 'bin', 'earlier version'] }),
  d({ id: 'learned', group: 'System', mode: 'control', hash: '#learned', sections: ['learned'], heading: 'h-learned',
    label: 'What it has learned', hint: 'What {agent} learned, each with an undo', order: 48,
    keywords: ['learned', 'learning', 'undo', 'habits', 'how we talk', 'procedures', 'tuning', 'trial'] }),
  d({ id: 'privacy', group: 'System', mode: 'control', hash: '#privacy', sections: ['privacy'], heading: 'h-privacy',
    label: 'Privacy and web', hint: 'What a question sends to search providers', order: 50,
    keywords: ['web', 'privacy', 'autonomous research', 'sandbox', 'phones', 'switch', 'web settings', 'web access'] }),
  d({ id: 'appearance', group: 'System', mode: 'control', hash: '#appearance', sections: ['appearance'],
    heading: 'h-appearance', label: 'Appearance', hint: 'Keyboard shortcuts', order: 60,
    keywords: ['theme', 'dark', 'light', 'motion', 'intensity', 'doodles'] }),
  d({ id: 'install', group: 'System', mode: 'control', hash: '#install', sections: ['install'], heading: 'h-install',
    label: 'Update or remove', hint: 'Get a new version, or remove the program, with the installer', order: 70,
    keywords: ['update', 'upgrade', 'version', 'new version', 'installer', 'uninstall', 'remove the program', 'delete the program'] }),
].map((e) => Object.freeze({ ...e, app: 'console', owner: true }));

const POCKET = [
  d({ id: 'presence', group: 'Presence', mode: 'presence', hash: '#presence', sections: ['home'], heading: 'h-presence',
    label: 'Presence', hint: 'Ask, and see what {agent} is doing', order: 10, ask: true,
    keywords: ['home', 'ask', 'now', 'doing', 'pair'] }),
  d({ id: 'voice', group: 'Presence', mode: 'presence', hash: '#voice', sections: ['voice'], heading: 'voicetitle',
    label: 'Voice', hint: 'Talk to {agent}', order: 20, needs: 'voice', navId: 'navvoice',
    keywords: ['talk', 'speak', 'microphone', 'listen', 'voice check'] }),
  d({ id: 'research', group: 'Workspace', mode: 'workspace', hash: '#research', sections: ['research'],
    heading: 'researchtitle', label: 'Research', hint: 'Answers from {agent}', order: 10, ask: true,
    needs: 'research', navId: 'navresearch',
    keywords: ['ask', 'question', 'answers', 'waiting to send', 'offline', 'history'] }),
  d({ id: 'field', group: 'Workspace', mode: 'workspace', hash: '#workspace', sections: ['workspace', 'sensor', 'mark', 'review'],
    heading: 'h-field', label: 'Field session', hint: 'Predict, sense, mark and review', order: 20,
    keywords: ['field', 'session', 'predict', 'sense', 'sound', 'light', 'mark', 'activity', 'review'] }),
  d({ id: 'localmem', group: 'Mind', mode: 'control', hash: '#localmem', sections: ['localmem'], heading: 'h-localmem',
    label: 'Memory', hint: 'What this device keeps', order: 10,
    keywords: ['memory', 'vault', 'device', 'offline', 'stored', 'memory on this device'] }),
  d({ id: 'evening', group: 'Mind', mode: 'control', hash: '#evening', sections: ['evening'], heading: 'h-evening',
    label: 'Evening review', hint: 'Review and forget what was learned today', order: 20,
    keywords: ['evening', 'review', 'forget', 'approval', 'today'] }),
  d({ id: 'spark', group: 'System', mode: 'control', hash: '#spark', sections: ['spark', 'researchnode', 'talkcard'],
    heading: 'h-spark', label: 'Your machine', hint: 'Pairing, linked devices and notices', order: 10,
    keywords: ['pair', 'pairing', 'code', 'machine', 'your machine', 'spark', 'your spark', 'research node', 'notify', 'notices', 'push', 'link'] }),
  d({ id: 'appearance', group: 'System', mode: 'control', hash: '#appearance', sections: ['appearance'],
    heading: 'h-appearance', label: 'Appearance', hint: 'Theme and motion', order: 20,
    keywords: ['theme', 'dark', 'light', 'motion'] }),
].map((e) => Object.freeze({ ...e, app: 'pocket', owner: false }));

export const DESTINATIONS = Object.freeze([...CONSOLE, ...POCKET]);

const menuOrder = (a, b) => GROUPS.indexOf(a.group) - GROUPS.indexOf(b.group) || a.order - b.order;

/** The entries of one app, in menu order (group, then `order`). */
export function forApp(app) { return DESTINATIONS.filter((e) => e.app === app).sort(menuOrder); }

/** The entry of `app` whose id is `id`, or null. */
export function byId(app, id) { return DESTINATIONS.find((e) => e.app === app && e.id === id) ?? null; }

/** True when `id` is a safe item id, the one path segment of an item address `#<hash>/<id>`. */
export function isItemId(id) { return typeof id === 'string' && ITEM_ID.test(id); }

/**
 * true, false, or null (not known yet: the server has not answered). Never reads the viewport or the mode.
 * `capabilities[dest.needs]` is the app's whole condition for the destination, not one server flag. Pocket's
 * `research` is today's condition of research-ui.mjs:128: research on, or saved answers, or sharing, or questions
 * waiting to send. So saved answers stay reachable offline. Pocket's `voice` is pocket-voice.mjs's `available()`.
 */
export function isAllowed(dest, app, capabilities = {}) {
  if (!dest || dest.app !== app) return false;
  if (app === 'pocket' && dest.owner) return false;
  if (!dest.needs) return true;
  const answer = capabilities?.[dest.needs];
  return answer === true ? true : answer === false ? false : null;
}

/** The four groups, in order, each with its listed entries the server has allowed. */
export function groupsFor(app, capabilities = {}) {
  const listed = forApp(app).filter((e) => e.menu && isAllowed(e, app, capabilities) === true);
  return GROUPS.map((group) => Object.freeze({ group, entries: listed.filter((e) => e.group === group) }));
}

function decoded(text) { try { return decodeURIComponent(text); } catch { return null; } }

function found(dest, rule, extra = {}) {
  const item = extra.item ?? null;
  return { dest, mode: item ? dest.item.mode : dest.mode, group: dest.group, item, anchor: null, rule, replace: false,
    consumed: false, refused: null, allowed: true, ...extra };
}

/**
 * Read an address by the rules of §3.1, in order. `sectionOf(id)` (from the page) names the destination section that
 * holds element `id`, or null; `exists(id)` says whether element `id` is in the page at all. With `capabilities`, a
 * destination the server refuses opens the default instead (`refused` names it, `replace` asks to rewrite the address).
 * Returns { dest, mode, group, item, anchor, rule, replace, consumed, refused, allowed }; `consumed: true` with
 * `dest: null` marks an address the page's own code reads (#token=, #pair=); `dest: null` with an anchor is rule 5.
 */
export function resolve(app, hash, { sectionOf = () => null, exists = () => false, capabilities = undefined } = {}) {
  const home = byId(app, DEFAULT_ID);
  const raw = typeof hash === 'string' ? hash : '';
  if (raw === '' || raw === '#') return found(home, 1);
  if ((CONSUMED[app] ?? []).some((prefix) => raw.startsWith(prefix))) {
    return { dest: null, mode: null, group: null, item: null, anchor: null, rule: 2, replace: false, consumed: true,
      refused: null, allowed: null };
  }
  const entries = forApp(app);
  let result = null;
  const direct = entries.find((e) => e.hash === raw || e.legacy.includes(raw));
  if (direct) result = found(direct, 3);
  if (!result) {
    const slash = raw.indexOf('/');
    if (slash > 1) {
      const owner = entries.find((e) => e.item && e.hash === raw.slice(0, slash));
      const id = decoded(raw.slice(slash + 1));
      if (owner && id !== null && ITEM_ID.test(id)) result = found(owner, 3, { item: id });
    }
  }
  const id = raw.startsWith('#') ? decoded(raw.slice(1)) : null;
  if (!result && id) {
    const section = entries.some((e) => e.sections.includes(id)) ? id : sectionOf(id);
    const owner = section ? entries.find((e) => e.sections.includes(section)) : null;
    if (owner) result = found(owner, 4, { anchor: id });
    else if (exists(id)) {
      return { dest: null, mode: null, group: null, item: null, anchor: id, rule: 5, replace: false, consumed: false,
        refused: null, allowed: null };
    }
  }
  if (!result) return found(home, 6, { replace: true });
  if (capabilities !== undefined) {
    const allowed = isAllowed(result.dest, app, capabilities);
    if (allowed === false) return found(home, result.rule, { replace: true, refused: result.dest.id, allowed: true });
    result.allowed = allowed;
  }
  return result;
}

const fold = (text) => String(text ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
  .replace(/\s+/g, ' ').trim();

function subsequence(needle, hay) {
  let i = 0;
  for (const c of hay) if (c === needle[i]) i += 1;
  return i === needle.length;
}

/**
 * Rank `entries` for the palette's query (§6.2): 0 the label is the text, 1 the label starts with it, 2 a keyword
 * starts with it, 3 the label or the hint contains it, 4 the label holds its letters in order (two letters or more).
 * Entries that match none are dropped; ties keep the menu order (group, then `order`).
 */
export function rank(query, entries) {
  const q = fold(query);
  if (!q) return [];
  const scored = [];
  for (const e of entries) {
    const label = fold(e.label);
    let score = null;
    if (label === q) score = 0;
    else if (label.startsWith(q)) score = 1;
    else if (e.keywords.some((k) => fold(k).startsWith(q))) score = 2;
    else if (label.includes(q) || fold(e.hint).includes(q)) score = 3;
    else if (q.length >= 2 && subsequence(q.replace(/ /g, ''), label.replace(/ /g, ''))) score = 4;
    if (score !== null) scored.push({ e, score });
  }
  return scored.sort((a, b) => a.score - b.score || menuOrder(a.e, b.e)).map((s) => s.e);
}

/** The palette's results for `app`: only listed destinations the server has allowed. */
export function search(query, app, capabilities = {}) {
  return rank(query, groupsFor(app, capabilities).flatMap((g) => g.entries));
}
