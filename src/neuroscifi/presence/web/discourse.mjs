// What a piece of conversation says about its ideas (docs/presence/SEMANTIC_FORM.md §Reading): clauses, the ideas each
// one names, how it puts two of them to each other, and what it does to what was said before (corrects it, concludes,
// turns to something else). Closed-class words only (prepositions, conjunctions, a few verbs of relation): no topic is
// listed here and none has a shape. What a clause is ABOUT is measured by the server (presence/meaning.py); this module
// says WHERE in it the ideas stand. English; in another language it finds few relations and claims none.
// Pure: text in, plain objects out; nothing is kept, sent or logged.

const set = (s) => new Set(s.split(/\s+/));
const DET = set('the a an my your his her its our their this that these those some any no every each all both another one two three four many most few several such what which whose');
const PREP = set('of in on at to from by with about into onto over under above below beneath underneath amid despite throughout between among through across against within without inside outside behind beyond before after during toward towards near beside along around upon per via like than as for');
const PRON = set('i you he she it we they me him us them anybody everybody myself yourself itself themselves ourselves who whom someone anyone everyone something anything everything nothing nobody there here');
const BACK = set('it they them this that these those one');           // may stand for an idea already there
const FUNC = set(`and or but so yet nor if then because while when where why how whether though although unless until since is are was were be been being am do does did doing done
  has have had having can cannot could will would shall should may might must not never no yes ok okay just only also too very really quite rather even still already again once ever maybe perhaps please well
  oh hm hmm uh um let lets get gets got getting go goes going gone went come comes coming came say says said saying tell tells told think thinks thought know knows knew known mean means meant want wants wanted
  see sees saw seen look looks looking seem seems make makes made making take takes took taken give gives gave given put puts keep keeps kept use uses used using work works working happen happens happened
  same other others neither either alone different bigger smaller larger faster slower higher lower older newer younger stronger weaker longer shorter greater fewer harder easier deeper more less least much little lot bit kind sort thing things way ways part parts side sides actually basically simply exactly always often sometimes usually now today first second next last finally later
  out up down off back away together apart really own new old good bad big small long short high low great right wrong true false better worse best worst able sure possible likely own whole single main certain
  yesterday tomorrow tonight ago enemy enemies rivals opposites friends partners explain describe show help question answer example point idea reason fact case matter end start begin begins began beginning wait sorry thanks thank hello hi hey im ive youre dont doesnt didnt isnt arent wasnt cant wont thats whats theres heres lets id ill
  belong belongs round reverse opposite fit fits rest rests rely relies depend depends need needs require requires lead leads cause causes become becomes became turn turns grow grows follow follows hold holds contain contains include includes join joins link links linked connect connects connected fight fights oppose opposes`);
const VERB = set('is are was were be been am do does did has have had can could will would shall should may might must');      // a clause that has one of these has its verb
const RELATING = /^(?:(?:contain|include|surround|enclose|wrap|consist|hold|protect|belong|depend|rel[iy]e?|rest|need|require|obey|answer|support|underlie|underpin|feed|sustain|enable|come|lead|turn|become|grow|cause|produce|create|trigger|bring|rule|govern|control|direct|command|manage|oversee|head|follow|serve|report|oppose|fight|compete|clash|contradict|attack|resist|resemble|equal|mirror|echo|link|connect|join|bind|touch|meet|merge|fuse)(?:s|es|d|ed)?|became|grew|led|fought|began|started|came|met|made)$/;
const BEFORE_VERB = set('to never not cannot will would can could shall should must may might do does did dont doesnt didnt cant wont lets');
const ADVERB = /^(?!(?:fami|assemb|anoma|monopo|supp|rep|butterf|al|jel|bel|bul|li|bi|ju|f)ly$).*ly$/, GERUND = /^.{3,}(?:ing|ed)$/;
// Verbs that are as often the name of a thing: after a determiner they are that thing ("my work", "the end" is not).
const ALSO_NOUN = set('work works look looks use uses needs rest turn turns lead hold fight fights link links cause causes rests');
const LEAVES = { leaves: 'leaf', lives: 'life', wolves: 'wolf', selves: 'self', halves: 'half', shelves: 'shelf', knives: 'knife', wives: 'wife', loaves: 'loaf', people: 'person', children: 'child', men: 'man', women: 'woman' };
const SINGULAR = new Set(['news', 'gas', 'bias', 'atlas', 'canvas', 'lens', 'christmas', 'series', 'species', 'always', 'perhaps', 'towards', 'texas']);
// After these, "to" is not the sign of a verb: "leads to cancer", "belongs to", "listen to".
const TAKES_TO = /^(?:leads?|led|leading|belong(?:s|ed)?|due|thanks|next|close|compared|related|linked|connected|tied|bound|similar|opposed|equal|according|reports?|reported|listen(?:s|ed|ing)?|go|goes|going|went|come|comes|came|adds?|added|turn(?:s|ed)?|answers?|returns?|returned|move[sd]?|led|contributes?|contributed)$/;
const AUX = /^(?:is|are|was|were|be|been|am)$/;
const word = (w) => w.toLowerCase().replace(/[’']s$/, '').replace(/[’']/g, '');
// One name for the forms of a word: enough to see that "banks" and "bank" are one idea.
export function keyOf(w) {
  let k = word(w); if (Object.hasOwn(LEAVES, k)) return LEAVES[k];
  if (k.length < 4 || SINGULAR.has(k) || !/[^sui]s$/.test(k)) return k;
  if (/ies$/.test(k)) return k.length < 5 || /^(?:mov|cook|zomb|calor|prair|cooker|rook|part?|series|spec)ies$/.test(k) ? k.slice(0, -1) : `${k.slice(0, -3)}y`;
  if (/(?:ss|sh|x|zz|[^a]ch|[^ao]us|gas|bias|[^eio]is|[^h]oe)s?es$/.test(k) && !/(?:house|cause|clause|pause|noise|raise|rise|praise|promise|toe|foe|canoe)s$/.test(k) || /oes$/.test(k) && !/^(?:shoes|toes|foes|canoes)$/.test(k) || /(?:teach|beach|peach|coach|approach|reach|speech|breach|search|touch|church|stitch)es$/.test(k)) return k.slice(0, -2);
  return k.slice(0, -1);
}

// ---- clauses --------------------------------------------------------------------------------------------------------
const MAX_CLAUSES = 40, LONGEST = 400, LEAST = 3;
export function clauses(text) {
  const out = [];
  const plain = String(text ?? '').slice(0, 6000).replace(/```[\s\S]*?```|https?:\/\/\S+|\[[^\]]{0,200}\]/g, ' ').replace(/[*_`#>|]/g, ' ');
  for (const s of plain.match(/[^.!?;:\n—]+[.!?;:\n—]*/g) ?? []) {
    const ask = /\?/.test(s), parts = s.replace(/[.!?;:\n—]+$/, '').split(/,\s+|\s+(?=(?:but|because|while|whereas|although|so that|and then|which)\s)/i);
    let held = '';
    for (const [i, p] of parts.entries()) {   // a short piece belongs to its neighbour
      held = held ? `${held}, ${p}` : p;
      const next = parts[i + 1], n = held.trim().split(/\s+/).length;
      if (next === undefined || (n >= 4 && next.trim().split(/\s+/).length >= 4)) { if (/\p{L}/u.test(held)) out.push({ text: held.trim(), ask, last: next === undefined }); held = ''; }
    }
  }
  // a fragment ("No.", "Right.") is the opening of what follows it
  const joined = [];
  for (const c of out) { const p = joined.at(-1); if (p && p.text.split(/\s+/).length < LEAST && !p.ask) joined[joined.length - 1] = { ...c, text: `${p.text}, ${c.text}` }; else joined.push(c); }
  return joined.slice(0, MAX_CLAUSES).map((c) => (c.text.length > LONGEST ? { ...c, text: c.text.slice(0, LONGEST) } : c));
}
// The part of words still being said that will not change any more: up to the last clause boundary.
export function settledPart(text) { const t = String(text ?? ''), at = Math.max(...['.', '!', '?', ';', ':', ',', '\n'].map((c) => t.lastIndexOf(c))); return at < 0 ? '' : t.slice(0, at + 1); }

// ---- ideas ----------------------------------------------------------------------------------------------------------
// The nouns a clause names, found by their place (after a determiner or preposition, before a verb), in order:
// { key, label, at, to, back }. `back`: a pronoun that stands for what is already being talked about.
export function ideas(text) {
  const tokens = [...String(text ?? '').matchAll(/[\p{L}\p{N}][\p{L}\p{N}’'-]*/gu)].map((m) => ({ raw: m[0], w: word(m[0]), at: m.index, to: m.index + m[0].length }));
  const thing = (t) => { const p = tokens[tokens.indexOf(t) - 1]; return ALSO_NOUN.has(t.w) && !!p && DET.has(p.w) && !/^(?:that|this|these|those|which|what|who|each|all|both|one)$/.test(p.w); };
  // "what one gains, the other loses": after "one" and "the other" a word in -s is what they do
  const does = (t) => { const i = tokens.indexOf(t), p = tokens[i - 1]; return !!p && /[^s]s$/.test(t.w) && (p.w === 'one' || (p.w === 'other' && tokens[i - 2]?.w === 'the' && (!tokens[i + 1] || DET.has(tokens[i + 1].w) || PREP.has(tokens[i + 1].w)))); };
  const is = (t) => !!t && !does(t) && (thing(t) || isNoun(t));
  const isNoun = (t) => !DET.has(t.w) && !PREP.has(t.w) && !PRON.has(t.w) && !FUNC.has(t.w) && !FUNC.has(keyOf(t.w)) && t.w.length > 2 && !ADVERB.test(t.w) && !/^\d/.test(t.w);
  const add = (run, sure) => { const head = run.at(-1); if (head && (run.length > 1 || sure || !GERUND.test(head.w))) out.push({ key: keyOf(head.raw), label: run.slice(-2).map((x) => x.raw).join(' '), at: run[0].at, to: head.to, back: false }); };
  const out = [], gap = (a, b) => /[,;:()"“”]/.test(text.slice(a.to, b.at));
  let verb = tokens.some((t) => VERB.has(t.w)) || tokens.some((t) => RELATING.test(t.w));
  for (let i = 0; i < tokens.length; i++) {
    const t = tokens[i];
    if (['how', 'why', 'that', 'because', 'which', 'when', 'if'].includes(t.w)) verb = tokens.slice(i).some((x) => VERB.has(x.w) || RELATING.test(x.w));
    if (BACK.has(t.w) && (!is(tokens[i + 1]) || ['it', 'they', 'them'].includes(t.w))) { if (!out.some((o) => o.back)) out.push({ key: null, label: t.w, at: t.at, to: t.to, back: true }); continue; }
    if (!is(t)) continue;
    if (tokens[i - 1] && /^(?:is|are|was|were|be|been)$/.test(tokens[i - 1].w) && tokens[i + 1] && PREP.has(tokens[i + 1].w)) continue;   // "is hidden inside"
    let j = i; while (is(tokens[j + 1]) && !gap(tokens[j], tokens[j + 1])) j++;
    let run = tokens.slice(i, j + 1);
    const before = tokens[i - 1], after = tokens[j + 1], named = [before, tokens[i - 2]].some((x) => x && (DET.has(x.w) || PREP.has(x.w)) && x.w !== 'to');
    // a word right after a person, "to", "never" or "can" is a verb; so is the last of a run before a determiner
    // "birds eat seeds": between two plurals the word is what the first do to the second
    if (run.length === 3 && !verb && !before && [0, 2].every((k) => keyOf(run[k].w) !== run[k].w) && keyOf(run[1].w) === run[1].w) { add(run.slice(0, 1), true); add(run.slice(2), true); i = j; continue; }
    if (before && ((PRON.has(before.w) && !BACK.has(before.w)) || (['it', 'they'].includes(before.w) && !PREP.has(tokens[i - 2]?.w) && tokens[i - 2]?.w !== 'to') || (BEFORE_VERB.has(before.w) && (i > 1 || before.w === 'to') && !(before.w === 'to' && (TAKES_TO.test(tokens[i - 2]?.w ?? '') || /\bprefer/i.test(text)))))) run = run.slice(1);
    // "the sky is blue": one word after "is" with nothing after it is what the thing is like, not a second thing
    else if (run.length === 1 && !/[^s]s$/.test(t.w) && !/^\p{Lu}/u.test(t.raw) && before && AUX.test(before.w) && i > 1 && (!after || gap(t, after) || ['than', 'but', 'and', 'or', 'because', 'when', 'if'].includes(after.w))) continue;
    else if (run.length > 1) {
      // "seed germinates", "bridge carries load", "security pull against": a clause without a verb has it in here
      const said = run.findIndex((x, k) => k > 0 && RELATING.test(x.w) && !GERUND.test(x.w.replace(/ed$/, ''))), aux = tokens.slice(0, i).some((x) => VERB.has(x.w));
      const at = said > 0 && !aux && !(after && VERB.has(after.w)) ? said : verb ? -1 : run.findIndex((x, k) => k > 0 && /[^s]s$/.test(x.w)), end = after ? (DET.has(after.w) || PRON.has(after.w)) && !gap(run.at(-1), after) : !verb && /(?:[^s]s|[^s])$/.test(run.at(-1).w) && /s$/.test(run.at(-2).w) && !/s$/.test(run.at(-1).w);
      if (at < 0 && before && /^(?:make|let|help|see|watch)s?$/.test(before.w)) run = run.slice(0, -1);
      else if (at > 0) { add(run.slice(0, at), true); run = run.slice(at + 1); verb = true; } else if (end || (!verb && after && PREP.has(after.w) && after.w !== 'of')) { run = run.slice(0, -1); verb = true; }
    }
    add(run, named || (i === 0 && run.length === 1 && !!after && (RELATING.test(after.w) || AUX.test(after.w))));      // "Smoking leads to"
    i = j;
  }
  // "a fight between my work and my family": the word before "between" says how the two stand, it is not a third
  const held = out.findIndex((o) => /^\s+(?:[\p{L}]+\s+){0,3}between\b/iu.test(text.slice(o.to)) && BETWEEN.some(([re]) => re.test(o.key))); if (held >= 0 && out.length - held > 2) out.splice(held, 1);
  const seen = new Set();
  return out.filter((o) => o.back || (!seen.has(o.key) && seen.add(o.key))).slice(0, 6);
}

// ---- how two ideas stand to each other ------------------------------------------------------------------------------
// The eight ways two ideas can stand (the same names as presence/expression.py RELATIONS; a test compares them). Not
// a symmetrical list: `a in b` is not `b in a`. Everything else (a cycle, a hierarchy, a chain) is made of several.
export const RELATIONS = Object.freeze(['in', 'needs', 'against', 'then', 'over', 'like', 'with', 'apart']);
export const EVEN = new Set(['against', 'like', 'with', 'apart']);       // the order does not matter
const CUE = [   // [what stands between the two, the relation, how clearly it says so, whether it reads b -> a]
  [/\b(?:nothing to do with|unrelated|separate from|separated? from|independent of|regardless of|without|disconnected from|apart from|far from|away from|distant from|split from|cut off from|isolated from)\b/, 'apart', 0.8],
  [/\b(?:inside|within|part of|belongs? to|enclosed (?:by|in)|surrounded by|protected by|contained in|embedded in|nested in|hidden in|wrapped in)\b/, 'in', 0.8],
  [/\b(?:contains?|includes?|holds?|surrounds?|encloses?|wraps?|embeds?|consists? of|made (?:up )?of|full of|protects?|shelters?|harbou?rs?)\b/, 'in', 0.75, true],
  [/\b(?:depends? (?:up)?on|depending on|relies on|rely on|rests? (?:up)?on|built (?:up)?on|based on|needs?|requires?|driven by|fed by|supported by|obeys?|answers? to|follows? from)\b/, 'needs', 0.8],
  [/\b(?:supports?|underlies|underpins?|feeds?|carries|sustains?|enables?)\b/, 'needs', 0.7, true],
  [/\b(?:caused by|because of|due to|thanks to|results? from|resulted from|stems? from|comes? from|came from|grew (?:out of|from)|began as|started as|made from|after|followed? (?:by )?from|born (?:of|from))\b/, 'then', 0.7, true],
  [/\b(?:leads? to|led to|turns? into|turned into|becom(?:es?|ing)|became|results? in|grows? into|grew into|causes?|caused|produces?|creates?|triggers?|brings? about|before|and then|then|followed by|flows? into)\b/, 'then', 0.75],
  [/\b(?:above|rules?|governs?|controls?|directs?|commands?|manages?|oversees?|dominates?|heads?|leads)\b/, 'over', 0.75],
  [/\b(?:below|beneath|under|underneath|governed by|controlled by|ruled by|led by|managed by|directed by|follows?|serves?|reports? to)\b/, 'over', 0.7, true],
  [/\b(?:against|versus|vs|unlike|oppos(?:es?|ed to|ite)|fights?|fought|compet(?:es?|ing) with|conflicts? with|clash(?:es)? with|contradicts?|instead of|rather than|compared? (?:to|with)|in contrast to|differs? from|different from|attacks?|resists?|rather|whereas|than)\b/, 'against', 0.75],
  [/\b(?:just like|like|same as|the same|similar to|resembles?|equals?|equivalent to|identical to|as \w+ as|another word for|a form of|a kind of|reminds? \w+ of|mirrors?|echoes)\b/, 'like', 0.75],
  [/\b(?:linked (?:to|with)|connected (?:to|with)|joined (?:to|with)|tied to|bound (?:to|up with)|related to|links?|connects?|joins?|binds?|together with|along with|works? with|interacts? with|touch(?:es)?|meets?|merges? with|fuses? with)\b/, 'with', 0.75],
  [/^\s*,?\s*(?:or|but)(?:\s+(?:the|a|an|my|your|our|their|his|her|its|is|are))*\s*$/, 'against', 0.45], [/\b(?:is an?|are|is)\s*$/, 'like', 0.3], [/^\s*,?\s*and(?:\s+(?:the|a|an|my|your|our|their|his|her|its))*\s*$|\b(?:with|between|through)\b/, 'with', 0.35], [/\bof\b/, 'in', 0.3, true], [/\b(?:in|into)\b/, 'in', 0.45],
];
// said of both, after them: "freedom and security pull against each other"
const BOTH = [
  [/\b(?:nothing to do|unrelated|separate|independent|no (?:link|connection|relation)|apart|drift(?:ed|ing)?|split|unconnected|(?:never|not|n't) (?:\w+ )?(?:fit|meet|touch|mix))\b/, 'apart', 0.85],
  [/\b(?:against each other|each other'?s? enem|opposites?|opposed|enem(?:y|ies)|conflict|clash|compete|rivals?|at odds|contradict|disagree|fight|pull (?:in )?(?:different|opposite)|tension|incompatible)\b/, 'against', 0.85],
  [/\b(?:the same|alike|similar|identical|equal|equivalent|two sides of|mirror)\b/, 'like', 0.8],
  [/\b(?:one another|each other|together|friends|partners|connected|linked|joined|related|intertwined|cooperate|merge|fuse|meet|feed)\b/, 'with', 0.75],
];
const CHANGES = /\b(?:turn(?:s|ed|ing)?|melt(?:s|ed)?|chang(?:es?|ed)|transform(?:s|ed)?|grow(?:s)?|grew|make[s]?|made|develop(?:s|ed)?|evolv(?:es?|ed)|convert(?:s|ed)?|break(?:s)?|broke)\b/;
// The past as the present, so one cue serves both; "controlled by" keeps its form, it is said the other way round.
const present = (s) => s.replace(/\b(contain|surround|protect|shelter|depend|rest|need|requir|obey|support|sustain|enabl|creat|produc|trigger|rul|govern|control|direct|command|manag|dominat|follow|serv|attack|resist|oppos|compet|contradict|resembl|mirror|touch|includ|enclos|rel)(?:l?i?ed)\b(?!\s+(?:by|in|from|to)\b)/g, (m, v) => ({ requir: 'requires', enabl: 'enables', creat: 'creates', produc: 'produces', rul: 'rules', manag: 'manages', dominat: 'dominates', serv: 'serves', resembl: 'resembles', includ: 'includes', enclos: 'encloses', oppos: 'opposes', compet: 'competes', rel: 'relies' }[v] ?? `${v}s`)).replace(/\bfed\b(?! by)/g, 'feeds');
const TURNED = { in: 'apart', with: 'apart', like: 'against', against: null, needs: 'apart', then: 'apart', over: 'with', apart: 'with' };
const NOT = /\b(?:not|never|no longer|n['’]?t|nor|neither|hardly|cannot|stop(?:s|ped)?|isn|aren|doesn|don|didn|wasn)\b|n['’]t\b/;
const first = (list, s) => { let best = null; for (const [re, kind, s0, back] of list) { const m = re.exec(s); if (m && (!best || s0 > best.s + 0.2)) best = { kind, s: s0, back: !!back, at: m.index }; } return best; };
// [{ a, b, kind, s, cue }] between the clause's neighbouring ideas, a and b as indexes into `named`.
// What "... between A and B" says of the two, by the word that stands before it.
const BETWEEN = [[/\b(?:fights?|conflicts?|tensions?|wars?|struggles?|clash|rivalry|competition|contradictions?|disputes?|battles?|contrasts?|differences?)\b/, 'against', 0.8], [/\b(?:gaps?|distance|gulf|separation|walls?|split)\b/, 'apart', 0.7], [/\b(?:likeness|similarity|similarities|resemblance|parallels?)\b/, 'like', 0.75], [/\b(?:links?|bonds?|connections?|bridges?|ties?|cooperation|partnership|harmony|balance|friendship|relationship)\b/, 'with', 0.7]];
export function relations(text, named) {
  const t = String(text ?? '').toLowerCase().replace(/’/g, "'"), out = [];
  for (let i = 0; i + 1 < named.length; i++) {
    const a = named[i], b = named[i + 1], mid = t.slice(a.to, b.at), tail = t.slice(b.to, named[i + 2] ? named[i + 2].at : undefined), open = i === 0 ? t.slice(0, a.at) : '';
    let hit = first(CUE, present(mid)), weak = !hit || hit.s < 0.5;
    if (weak) { const late = first(BOTH, tail) ?? (/\bbetween\b/.test(open) ? first(BOTH, open) : null); if (late) { hit = { ...late, back: false }; if (NOT.test(tail) && !/\b(?:nothing|fit|meet|touch|mix)\b/.test(tail)) hit = { ...hit, kind: TURNED[hit.kind] }; } }
    if (i === 0 && /\bbetween\b/.test(open)) { const what = BETWEEN.find(([re]) => re.test(open.slice(0, open.lastIndexOf('between')))); if (what) hit = { kind: NOT.test(open) || /\bno\b/.test(open) ? (/differences?/.test(open) ? 'like' : TURNED[what[1]]) : what[1], s: what[2], back: false }; }
    if (/^\s*(?:also |really |do |don't |do not )?like\s/.test(mid) && keyOf(a.label.split(' ').at(-1)) !== word(a.label.split(' ').at(-1))) continue;                                  // "kids like candy"
    if (/\bwithout\b/.test(mid) && (NOT.test(t.slice(0, b.at)) || /^\W*no\b|\bnothing\b/.test(t))) { out.push({ a: i, b: i + 1, kind: 'needs', s: 0.75, cue: true }); continue; }   // "no kite flies without wind"
    if (hit?.kind === 'in' && /\binto\b/.test(mid) && CHANGES.test(t.slice(0, b.at))) hit = { kind: 'then', s: 0.75, back: false };              // "turns the soil into mud"
    if (hit?.kind === 'over' && /\bfollows?\b/.test(present(mid)) && !/\bfollow(?:s|ed)? (?:its|their|his|her|my|our|your)\b/.test(mid)) hit = { kind: 'then', s: 0.7, back: true };   // "night follows day"
    if (!hit || !hit.kind || (hit.s < 0.5 && NOT.test(mid))) continue;
    let { kind, s, back } = hit;
    if (NOT.test(mid) && s > 0.4 && !/\bnothing to do\b/.test(mid)) { kind = TURNED[kind]; s *= 0.85; back = false; if (!kind) continue; }
    // "the book on the table belongs to my brother": what is said is said of the book
    const of = i && s >= 0.5 && /^\s+(?:of|in|on|at|from|for|near|by|with)\s+(?:the |a |an |my |your |our |their |his |her |its )?$/.test(t.slice(named[i - 1].to, a.at)) ? i - 1 : i;
    out.push(back ? { a: i + 1, b: of, kind, s, cue: true } : { a: of, b: i + 1, kind, s, cue: true });
  }
  return out;
}

// "They are the same", "the two have nothing to do with each other": said of the pair already there. { kind, s } or null.
export function ofBoth(text) {
  const t = String(text ?? '').toLowerCase().replace(/’/g, "'");
  // "the one cannot exist without the other", "neither gets far alone", "each one needs the other": they hold together
  // (word by word and not by one pattern: several "anything in between" in a row take for ever on hostile text)
  const after = (re, from) => { if (from < 0) return -1; const hit = re.exec(t.slice(from)); return hit ? from + hit.index + hit[0].length : -1; };
  const one = after(/\b(?:one|each)\b/, 0), none = after(/\bneither\b/, 0), first1 = Math.max(one, none);
  if (after(/\bother\b/, after(/\b(?:without|needs?|depends? on)\b/, first1)) >= 0 && after(/\b(?:gains?|wins?|takes?)\b/, one) < 0 || after(/\balone\b/, none) >= 0) return { kind: 'with', s: 0.75 };
  if (after(/\b(?:loses?|needs?|shrinks?)\b/, after(/\bother\b/, after(/\b(?:gains?|wins?|takes?|grows?)\b/, one))) >= 0) return { kind: 'against', s: 0.7 };
  const m = /\b(?:they|both|the two|these two|those two|the pair)\b/.exec(t);
  if (!m) return null;
  const tail = t.slice(m.index + m[0].length), hit = first(BOTH, tail);
  const kind = hit && (NOT.test(tail) && !/\b(?:nothing|fit|meet|touch|mix)\b/.test(tail) ? TURNED[hit.kind] : hit.kind);
  return kind ? { kind, s: hit.s } : null;
}

// ---- what it does to what was said ------------------------------------------------------------------------------------
const MOVES = [
  ['turn', /\b(?:never ?mind|forget (?:it|that|about)|something else|different (?:topic|subject|question)|chang(?:e|ing) (?:of |the )?(?:subject|topic)|on another note|by the way|unrelated|let'?s talk about|moving on)\b/],
  ['flip', /\b(?:other way (?:a)?round|the reverse|the opposite|vice versa|backwards|reversed)\b/],
  ['correct', /^(?:no(?=[,.!;]|$)|no (?=it|that|you|the other)|nope|actually|wait|hold on|not quite|correction|i meant|i mean\b|on second thought)|\b(?:that'?s|that is|you'?re|you are|i was|you were|it'?s) (?:not (?:right|true|it|what i)|wrong|mistaken|incorrect)\b|\bi (?:was wrong|meant|misspoke|take (?:it|that) back)\b/],
  ['conclude', /^(?:so\b|therefore|thus|hence|overall|in (?:short|sum|the end|conclusion|other words)|to sum up|that'?s why|all in all|ultimately|altogether|taken together|which means|the point is)/],
  ['contrast', /^(?:but|however|yet|although|though|on the other hand|still|whereas|while)\b/],
  ['agree', /^(?:yes|yeah|yep|right|exactly|ok(?:ay)?|i see|got it|makes sense|true|of course|that makes sense|ah|aha|oh i see)\b/],
];
export function moveOf(text, ask = false) {
  const t = String(text ?? '').toLowerCase().replace(/’/g, "'").replace(/^[\s,"“]+/, '');
  // a question opens with "so", "right" or "wait" without concluding, agreeing or correcting
  for (const [name, re] of MOVES) if (ask ? ['turn', 'flip', 'correct'].includes(name) && re.test(t.replace(/^(?:wait|actually|hold on)\b[\s,.]*/, '')) : re.test(t)) return name;
  return ask ? 'ask' : 'say';
}

// One text as the context takes it: [{ text, ask, last, ideas, relations, move }].
export function read(text) {
  return clauses(text).map((c) => { const named = ideas(c.text); return { ...c, ideas: named, relations: relations(c.text, named), both: ofBoth(c.text), move: moveOf(c.text, c.ask) }; });
}
