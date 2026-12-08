// The agent's words: a sentence about the one a person talks to holds a token ({agent}, {Agent}, {agent's},
// {Agent's}) and is shown through words(). Until a name is chosen the token reads "your Neuro agent"; a chosen name
// stands alone. tests/data/agent_words.json is the contract, shared with src/neuroscifi/agent_words.py.
// No DOM access: Pocket, the console, the voice pages and node checks import it alike.

export const FORMS = Object.freeze({ en: Object.freeze({
  '{agent}': Object.freeze({ default: 'your Neuro agent', named: '{name}' }),
  '{Agent}': Object.freeze({ default: 'Your Neuro agent', named: '{name}' }),
  "{agent's}": Object.freeze({ default: "your Neuro agent's", named: "{name}'s" }),
  "{Agent's}": Object.freeze({ default: "Your Neuro agent's", named: "{name}'s" }) }) });

const ISOLATE_OPEN = '⁨';
const ISOLATE_CLOSE = '⁩';
const PATTERNS = new Map();

function pattern(lang) {
  const forms = Object.hasOwn(FORMS, lang) ? FORMS[lang] : null;
  if (!forms) throw new RangeError(`no agent words for language ${JSON.stringify(lang)}`);
  if (!PATTERNS.has(lang)) {
    const keys = Object.keys(forms).sort((a, b) => b.length - a.length);
    PATTERNS.set(lang, new RegExp(keys.map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'g'));
  }
  return { forms, re: PATTERNS.get(lang) };
}

// One pass, left to right; the output is never scanned again. A name is inserted literally (split/join, never a
// replacement pattern, so "$&" in a name stays "$&"); a "." after a name that ends in "." is dropped once.
export function words(template, name = null, { lang = 'en', isolate = false } = {}) {
  const { forms, re } = pattern(lang);
  const text = String(template);
  let out = '';
  let at = 0;
  re.lastIndex = 0;
  for (let m = re.exec(text); m; m = re.exec(text)) {
    const form = forms[m[0]];
    let shown;
    if (name === null || name === undefined) shown = form.default;
    else {
      const inserted = isolate ? ISOLATE_OPEN + name + ISOLATE_CLOSE : String(name);
      shown = form.named.split('{name}').join(inserted);
    }
    out += text.slice(at, m.index) + shown;
    at = m.index + m[0].length;
    if (name !== null && name !== undefined && String(name).endsWith('.') && form.named.endsWith('{name}')
        && text[at] === '.') at += 1;
  }
  return out + text.slice(at);
}

// W: no name can be chosen yet, so there is none to read. Package C makes it real.
export function current() { return null; }

export function agentText(template, opts) { return words(template, current(), opts); }
