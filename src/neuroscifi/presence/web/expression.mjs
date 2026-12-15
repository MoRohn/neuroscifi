// The visual grammar (docs/presence/MORPHOGENESIS.md §Grammar). An expression is not a picture and has no name in a
// list: it is a few force fields, a material and a tempo, all continuous, that push on the body the individual already
// has. Who composes one: the local model ('model'), the meaning of the question measured by the embedding model
// ('meaning'), the meaning of its words from a small table where that model is not there ('words', presence/words.py),
// or the wording alone when the server says nothing ('wording', which says nothing about understanding). The same
// checks hold for all four; anything outside the grammar is refused, never repaired into something else.
// A pure module: presence/expression.py holds the same schema (tests/presence/test_expression.py compares them).
import { clamp, finite, hash, lerp, noise, rng, smooth } from './morphology.mjs';

export const EXPRESSION_SCHEMA = 'nsf.presence.expression/1';
// operator -> what it does to the matter. x, y: where (-1..1 of the figure); scale: how large; angle: degrees;
// count: how many; rate: how fast it turns or travels, signed; onset: when it starts, as a share of the attack.
export const OPERATORS = Object.freeze({
  attract: 'matter gathers toward a place', repel: 'a place pushes matter away', swirl: 'matter circles a place',
  stretch: 'drawn out along a direction', lobes: 'limbs grow in several directions', split: 'the body parts into several',
  ring: 'matter opens around an empty middle', chain: 'matter lines up along a curve', branch: 'arms divide outward',
  layer: 'matter settles in level bands', wave: 'a swell travels through', bend: 'the body folds around a side',
});
export const OPS = Object.freeze(Object.keys(OPERATORS));
export const SOURCES = Object.freeze(['model', 'meaning', 'words', 'wording']);
export const MAX_OPERATORS = 4;
const RANGE = Object.freeze({ weight: [0.01, 1], x: [-1, 1], y: [-1, 1], scale: [0, 1], angle: [-180, 180], count: [1, 6], rate: [-1, 1], onset: [0, 1] });
const UNIT = ['abstraction', 'movement', 'complexity'], MATERIAL = ['viscosity', 'tension', 'elasticity'];
export const TEMPO = Object.freeze({ attack: [1, 8], hold: [3, 40], release: [2, 14] });

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const within = (v, [lo, hi]) => typeof v === 'number' && Number.isFinite(v) && v >= lo && v <= hi;
// [] when the value is an expression; otherwise what is wrong with it.
export function expressionErrors(v) {
  if (!isObj(v)) return ['not an object'];
  const errors = [], keys = (o, want, at) => { for (const k of Object.keys(o)) if (!want.includes(k)) errors.push(`${at}${k}: unknown`); for (const k of want) if (!Object.hasOwn(o, k)) errors.push(`${at}${k}: missing`); };
  keys(v, ['schema', 'intention', ...UNIT, 'material', 'tempo', 'operators'], '');
  if (v.schema !== EXPRESSION_SCHEMA) errors.push('schema: unsupported');
  if (typeof v.intention !== 'string' || !v.intention.trim() || v.intention.length > 90 || /[<>\p{Cc}\p{Cf}]/u.test(v.intention)) errors.push('intention: 1-90 plain characters');
  for (const k of UNIT) if (!within(v[k], [0, 1])) errors.push(`${k}: 0..1`);
  if (!isObj(v.material)) errors.push('material: an object'); else { keys(v.material, MATERIAL, 'material.'); for (const k of MATERIAL) if (!within(v.material[k], [0, 1])) errors.push(`material.${k}: 0..1`); }
  if (!isObj(v.tempo)) errors.push('tempo: an object'); else { keys(v.tempo, Object.keys(TEMPO), 'tempo.'); for (const [k, r] of Object.entries(TEMPO)) if (!within(v.tempo[k], r)) errors.push(`tempo.${k}: ${r[0]}..${r[1]}`); }
  if (!Array.isArray(v.operators) || v.operators.length < 1 || v.operators.length > MAX_OPERATORS) errors.push(`operators: 1 to ${MAX_OPERATORS}`);
  else v.operators.forEach((o, i) => {
    if (!isObj(o)) { errors.push(`operators[${i}]: an object`); return; }
    keys(o, ['op', ...Object.keys(RANGE)], `operators[${i}].`);
    if (!OPS.includes(o.op)) errors.push(`operators[${i}].op: unknown`);
    for (const [k, r] of Object.entries(RANGE)) if (!within(o[k], r)) errors.push(`operators[${i}].${k}: ${r[0]}..${r[1]}`);
    if (!Number.isInteger(o.count)) errors.push(`operators[${i}].count: a whole number`);
  });
  return errors;
}

// ---- composing without a model ---------------------------------------------------------------------------------------
// A reading says how much a text is about each of twelve relations between things (not topics), 0..1, plus a latent
// vector of eight numbers in -1..1 that moves smoothly with the text. Each relation leans on operators; the strongest
// are the likeliest to be drawn, two to four mix, and every number in them is bent by the latent, by what is going on and by what was shown before.
export const AXES = Object.freeze(['connection', 'hierarchy', 'cycle', 'opposition', 'growth', 'convergence', 'dispersion', 'flow', 'containment', 'sequence', 'precision', 'depth']);
const LEAN = Object.freeze({
  connection: { split: 0.7, branch: 0.5, chain: 0.3 }, hierarchy: { branch: 0.8, layer: 0.5 }, cycle: { swirl: 0.8, ring: 0.6 },
  opposition: { split: 0.8, stretch: 0.5 }, growth: { lobes: 0.6, branch: 0.5, wave: 0.25 }, convergence: { attract: 0.9, swirl: 0.3 },
  dispersion: { repel: 0.6, lobes: 0.5, split: 0.35 }, flow: { wave: 0.8, chain: 0.4, bend: 0.3 }, containment: { ring: 0.8, bend: 0.4 },
  sequence: { chain: 0.8, wave: 0.35 }, precision: { attract: 0.6, stretch: 0.4 }, depth: { layer: 0.6, attract: 0.35, stretch: 0.3 },
});
// A reading of the wording alone: character trigrams hashed into a latent, so a small change of the words moves it a
// little and another sentence moves it far. The axes are a fixed projection of it: variety, with no claim of meaning.
export function readWording(text) {
  const t = ` ${String(text ?? '').toLowerCase().replace(/\s+/g, ' ').trim().slice(0, 400)} `, z = new Float64Array(8);
  for (let i = 0; i + 3 <= t.length; i++) { const h = hash(t.slice(i, i + 3)); for (let k = 0; k < 8; k++) z[k] += (h >>> (k * 3)) & 4 ? 1 : -1; }
  const s = Math.sqrt(Math.max(1, t.length)) * 0.9, latent = Array.from(z, (v) => Math.tanh(v / s));
  const axes = Object.fromEntries(AXES.map((a) => { let w = 0; for (let k = 0; k < 8; k++) w += latent[k] * Math.sin(hash(a) % 1000 + k * 2.399); return [a, smooth(0.5 + 0.42 * w)]; }));
  return { source: 'wording', axes, latent };
}
export function readingErrors(r) {
  if (!isObj(r) || !SOURCES.includes(r.source) || !isObj(r.axes) || !Array.isArray(r.latent) || r.latent.length !== 8) return ['not a reading'];
  if (!AXES.every((a) => within(r.axes[a], [0, 1])) || !r.latent.every((v) => within(v, [-1, 1]))) return ['a number out of range'];
  return [];
}

// dims: the nerve's state; recent: operator weights of the last expressions shown (signature()), which the choice
// leans away from, so asking the same thing again is answered by the same individual in another way.
const SPREAD = 0.25;  // how far chance moves a number off what the reading says: two askings differ, two questions differ more
const CHOICE = 10;   // how strongly a leaning counts in the draw (0: chance alone; large: always the strongest)
export function compose(reading, { dims = {}, seed = 1, recent = [], moment = 'asked' } = {}) {
  const r = rng(seed), z = reading.latent, d = (k) => clamp(finite(dims[k]), 0, 1), lean = Object.fromEntries(OPS.map((o) => [o, 0]));
  const mean = AXES.reduce((a, k) => a + reading.axes[k], 0) / AXES.length;
  for (const a of AXES) { const w = Math.max(0, reading.axes[a] - 0.75 * mean); for (const [op, k] of Object.entries(LEAN[a])) lean[op] += w * k; }
  OPS.forEach((op, i) => {
    const worn = recent.reduce((s, past, n) => s + (past[op] ?? 0) * 0.5 ** (recent.length - 1 - n), 0);
    lean[op] = (lean[op] + 0.3 * (1 + noise(z[i % 8] * 2 + i, z[(i + 3) % 8] * 2, 0.5, 11))) / (1 + 0.9 * worn);
  });
  // what it found gathers; a broad or uncertain search opens
  if (moment === 'found') { lean.attract += 0.28; lean.split *= 0.6; lean.repel *= 0.4; }
  lean.split += 0.35 * d('conflict'); lean.lobes += 0.2 * d('breadth'); lean.attract += 0.12 * d('focus');
  // The question decides, not chance: its relations and its own latent make the leanings (two questions about the same
  // relation lean differently), and the draw follows them closely. Chance and what was shown last bend a repeat.
  // A force fades out as it nears the cut, and every number belongs to its force and not to its rank, so a slightly
  // different reading gives a slightly different composition.
  const own = OPS.map((op, i) => ({ op, i, s: CHOICE * Math.log(Math.max(lean[op], 1e-3)) - Math.log(-Math.log(clamp(r(), 1e-9, 1 - 1e-9))), u: Array.from({ length: 6 }, r) })).sort((a, b) => b.s - a.s);
  const near = (v, s, u = r()) => v + (u - 0.5) * s * SPREAD, turn = 180 * z[2] + near(0, 70), cut = own[4].s, span = Math.max(own[0].s - cut, 1e-6);
  const operators = own.slice(0, 4).map((o) => ({ ...o, w: 0.9 * (o.s - cut) / span })).filter((o) => o.w > 0.01).map(({ op, i, w, u }) => ({ op, weight: clamp(w, 0.01, 1),
    x: clamp(near(0.55 * z[(i + 4) % 8], 0.5, u[0]), -1, 1), y: clamp(near(0.45 * z[(i + 5) % 8], 0.4, u[1]), -1, 1), scale: clamp(near(0.55 + 0.3 * z[(i + 1) % 8], 0.3, u[2]), 0, 1),
    angle: ((((turn + i * 67 + 180) % 360) + 360) % 360) - 180, count: clamp(Math.round(near(3.2 + 1.8 * z[(i + 6) % 8], 1.6, u[3])), 2, 6),
    rate: clamp(near(0.5 * z[(i + 7) % 8], 0.5, u[4]), -1, 1), onset: clamp(0.85 * (1 - w / 0.9) + 0.15 * u[5], 0, 1) }));
  const main = [...operators].sort((a, b) => b.weight - a.weight).slice(0, 2).map((o) => OPERATORS[o.op]);
  return { schema: EXPRESSION_SCHEMA, intention: main.join(', then ').slice(0, 90), abstraction: clamp(0.7 - 0.3 * reading.axes.precision + 0.1 * z[0], 0, 1),
    movement: clamp(0.3 + 0.3 * reading.axes.flow + 0.2 * d('energy') + 0.1 * z[1], 0, 1), complexity: clamp(0.25 + 0.35 * reading.axes.connection + 0.3 * d('complexity'), 0, 1),
    material: { viscosity: clamp(near(0.5 + 0.2 * z[3] - 0.2 * d('energy'), 0.2), 0, 1), tension: clamp(near(0.5 + 0.25 * reading.axes.precision - 0.15 * reading.axes.dispersion, 0.2), 0, 1), elasticity: clamp(near(0.45 + 0.2 * z[4], 0.3), 0, 1) },
    tempo: { attack: clamp(near(4 + z[5], 1), 1, 8), hold: clamp(near(11 + 4 * z[6], 5), 3, 40), release: clamp(near(5.5, 2), 2, 14) }, operators };
}
// the operators' weights of an expression, for `recent` and for measuring how far two are apart
export const signature = (e) => Object.fromEntries(e.operators.map((o) => [o.op, o.weight]));

// ---- time --------------------------------------------------------------------------------------------------------------
// Where an expression is at `t` seconds since it began, 0..1, with a small gathering the other way first
// (anticipation), and how much of one operator is there. `ending`: seconds since something let it go early, or null.
export function envelope(e, t, ending = null) {
  const { attack, hold, release } = e.tempo, rise = smooth(t / attack), dip = t < attack * 0.45 ? -0.1 * Math.sin((Math.PI * t) / (attack * 0.45)) : 0;
  const fall = ending !== null ? 1 - smooth(ending / release) : t > attack + hold ? 1 - smooth((t - attack - hold) / release) : 1;
  return rise * fall + dip * fall;
}
export const over = (e, t, ending = null) => (ending !== null ? ending >= e.tempo.release : t >= e.tempo.attack + e.tempo.hold + e.tempo.release);
export const share = (o, env) => o.weight * (env <= 0 ? env : smooth((env - 0.5 * o.onset) / (1 - 0.5 * o.onset)));

// ---- the operators as fields --------------------------------------------------------------------------------------------
// Where one operator would have cell i be, relative to the body's centre, in units of the figure (about 30 = the
// body's own radius), and how it would change its size. u: the cell's own place in the body (index / count, its seat
// angle and depth), q: where it is now. The body follows through its material; nothing is ever placed.
export function pull(o, cell, t, out) {
  const { i, n, seat, depth, qx, qy } = cell, a = (o.angle * Math.PI) / 180, w = o.rate * 0.3 * t, size = 14 + 24 * o.scale;
  const px = o.x * 20, py = o.y * 18, ca = Math.cos(a), sa = Math.sin(a);
  const many = Math.max(2, o.count);   // limbs, parts, arms and bands: one is none
  let x = qx, y = qy, r = 1;
  switch (o.op) {
    case 'attract': { const k = 0.25 + 0.45 * (1 - o.scale); x = lerp(qx, px, 1 - k * 0.6); y = lerp(qy, py, 1 - k * 0.6); break; }
    case 'repel': { const dx = qx - px, dy = qy - py, m = Math.hypot(dx, dy) || 1, f = size * 0.52 * Math.exp(-m / size); x = qx + (dx / m) * f; y = qy + (dy / m) * f; break; }
    case 'swirl': { const dx = qx - px * 0.4, dy = qy - py * 0.4, th = 0.35 * Math.sign(o.rate || 1) * (0.5 + Math.abs(o.rate)); x = px * 0.4 + (dx * Math.cos(th) - dy * Math.sin(th)) * 1.04; y = py * 0.4 + (dx * Math.sin(th) + dy * Math.cos(th)) * 1.04; break; }
    case 'stretch': { const al = qx * ca + qy * sa, ac = -qx * sa + qy * ca, k = 1.3 + 0.7 * o.scale; x = al * k * ca - (ac / k) * sa; y = al * k * sa + (ac / k) * ca; break; }
    case 'lobes': { const k = many, nearest = (Math.round(((seat - a - w) * k) / (2 * Math.PI)) * 2 * Math.PI) / k + a + w, m = (0.12 + 0.95 * depth * (0.7 + 0.3 * Math.sin(i * 2.4))) * size; x = Math.cos(nearest) * m; y = Math.sin(nearest) * m; r = lerp(1.1, 0.84, depth); break; }
    case 'split': { const g = i % many, th = a + w + (2 * Math.PI * g) / many, m = 0.72 * size, s = 0.35; x = Math.cos(th) * m + qx * s * 0.6; y = Math.sin(th) * m * 0.85 + qy * s * 0.6; break; }
    case 'ring': { const th = (2 * Math.PI * i) / n + a + w, m = 0.42 * size + 15; x = Math.cos(th) * m + px * 0.2; y = Math.sin(th) * m * 0.94 + py * 0.2; r = 0.66; break; }
    case 'chain': { const s = (2 * i) / (n - 1) - 1, along = s * (size + 6), across = Math.sin(s * Math.PI * (0.5 + 0.25 * o.count) + w) * (3 + 10 * o.scale); x = along * ca - across * sa; y = along * sa * 0.85 + across * ca; r = 0.78; break; }
    case 'branch': {
      if (i === 0) { x = -ca * size * 0.35; y = -sa * size * 0.35; r = 1.1; break; }
      const arm = i % many, rank = Math.floor((i - 1) / many) / Math.max(1, Math.floor((n - 2) / many)), spread = (arm / (many - 1) - 0.5) * (2.1 + 1.1 * o.scale);
      const th = a + spread * (0.45 + 0.75 * rank) + 0.12 * Math.sin(w + arm), m = (0.2 + 1.35 * rank) * size; x = Math.cos(th) * m - ca * size * 0.4; y = Math.sin(th) * m - sa * size * 0.4; r = lerp(0.8, 0.6, rank); break;
    }
    case 'layer': { const k = many, g = i % k, yy = ((g + 0.5) / k - 0.5) * 1.5 * size; x = qx * 1.25 + Math.sin(w + g * 1.7) * 4; y = yy; break; }
    case 'wave': { const al = qx * ca + qy * sa, s = Math.sin(al / (9 - 0.8 * o.count) - 2.2 * t * (0.3 + Math.abs(o.rate)) * Math.sign(o.rate || 1)) * (3 + 8 * o.scale); x = qx - sa * s; y = qy + ca * s; break; }
    case 'bend': { const al = qx * ca + qy * sa, ac = -qx * sa + qy * ca, th = (al / 30) * (0.8 + 1.1 * o.scale), R = 22; const bx = Math.sin(th) * (R - ac), by = R - Math.cos(th) * (R - ac); x = bx * ca - by * sa; y = bx * sa + by * ca; break; }
    default: break;
  }
  out[0] = x; out[1] = y; out[2] = r;
  return out;
}
