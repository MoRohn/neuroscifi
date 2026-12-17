// What to show (docs/presence/EXPRESSIVE_FORM.md §Choosing): from what is being talked about (context.mjs), what your
// Neuro agent is really doing (the interpreter's activity, its counted stage, its sources) and what things it has
// learned to draw (sketches), a handful of compositions is put together and weighed, and the simplest that says the
// most is taken: the bare body, a figure of the whole body, its parts as the ideas, one thing it does something with, two
// things and how they stand, or a thing to work with. None is tied to a word or a topic. The weights are below, each
// with its reason; the choice is an ordinary sum and can be read in the panel and in the tests.
// Pure: no clock, no DOM, no Math.random.
import { clamp, hash, noise, smooth } from './morphology.mjs';
import { MEASURES } from './pose.mjs';
import { STAGE_SCHEMA } from './stage.mjs';
import { token } from './objects.mjs';

const UP = -Math.PI / 2;
// What each measured relation between things leans the whole body toward (pose.mjs MEASURES). Tendencies that are mixed,
// turned and bent by the reading's own latent, not figures: `turn` is how far its direction is free.
const LEAN = Object.freeze({
  connection: { long: 0.8, foot: 0.95, cap: 0.95, slim: 0.5, turn: 0.5 }, hierarchy: { long: 0.8, tilt: UP, foot: 1, taper: 0.45, slim: 0.35, head: 0.9, turn: 0.1 },
  cycle: { long: 1, bend: 1, slim: 0.8, head: 0.1, turn: 1 }, opposition: { long: 0.95, waist: 0.95, slim: 0.3, head: 0.06, turn: 0.6 },
  growth: { long: 0.5, tilt: UP, fork: 1, many: 4, foot: 0.45, slim: 0.4, head: 0.5, turn: 0.2 }, convergence: { long: 0.7, taper: 0.9, tilt: UP, head: 0.12, turn: 0.4 },
  dispersion: { rays: 1, many: 6, slim: 0.3, turn: 1 }, flow: { long: 1, wave: 0.9, waves: 1.3, slim: 0.65, head: 0.95, turn: 0.3 }, containment: { long: 0.95, bend: -0.64, slim: 0.35, head: 0.1, turn: 0.2 },
  sequence: { long: 1, bead: 1, bend: 0.25, slim: 0.5, head: 0.96, turn: 0.3 }, precision: { long: 1, waist: -0.9, slim: 0.4, tilt: -0.5, turn: 0.7 }, depth: { long: 0.95, bend: 0.62, tilt: -1.9, slim: 0.5, head: 0.95, turn: 0.2 },
});
// How it carries itself while it does something with a thing at its side s (1: to the right). Its eyes' end goes toward it.
const CARRY = Object.freeze({
  attend: (s) => ({ long: 0.9, tilt: UP + 0.5 * s, bend: 0.42 * s, taper: 0.3, foot: 0.35, slim: 0.35, head: 0.93 }), present: (s) => ({ long: 0.62, tilt: UP - 0.3 * s, bend: 0.4 * s, foot: 0.95, taper: 0.3, slim: 0.2, head: 0.86 }),
  turn: (s) => ({ long: 0.9, tilt: UP + 0.1 * s, bend: 0.62 * s, slim: 0.4, taper: 0.2, head: 0.9 }), inspect: (s) => ({ long: 1, tilt: UP + 0.9 * s, bend: 0.5 * s, taper: 0.5, slim: 0.45, head: 0.95 }),
  search: (s) => ({ long: 0.95, tilt: UP + 0.85 * s, bend: -0.3 * s, taper: 0.6, slim: 0.35, head: 0.95 }), read: (s) => ({ long: 0.75, tilt: UP + 0.1 * s, bend: 0.5 * s, foot: 0.8, slim: 0.3, head: 0.88 }),
  assemble: (s) => ({ long: 0.5, tilt: UP, foot: 1, cap: 0.5, slim: 0.25, bend: 0.15 * s, head: 0.8 }), open: (s) => ({ long: 0.95, tilt: UP + 0.2 * s, bend: 0.72 * s, slim: 0.45, head: 0.94 }),
  gather: () => ({ long: 0.95, bend: -0.58, slim: 0.22, head: 0.5 }), plan: () => ({ long: 0.85, tilt: 0, bend: 0.3, waist: -0.6, slim: 0.2, head: 0.5 }), work: (s) => ({ long: 0.95, tilt: 0.15 * s + (s < 0 ? Math.PI : 0), taper: 0.85, slim: 0.3, head: 0.2 }),
  confirm: (s) => ({ long: 0.45, tilt: UP, foot: 0.6, fork: 0.5, many: 2, bend: 0.1 * s, slim: 0.2, head: 0.6 }),
});
// Two things: what the body does between them.
const BETWEEN = Object.freeze({
  against: { long: 0.8, waist: 0.7, head: 0.5 }, with: { long: 0.9, bend: -0.6, slim: 0.3, head: 0.5 }, like: { long: 0.75, waist: -0.3, bend: 0.2, head: 0.5 }, apart: { long: 1, waist: 0.95, slim: 0.35, head: 0.5 },
  over: { long: 0.8, tilt: 0, waist: -0.3, bend: 0.18, slim: 0.1, head: 0.5 },
  then: { long: 0.9, wave: 0.45, waves: 0.9, slim: 0.2, head: 0.8 },
});
// What is done with a thing while a kind of work runs: verb, tool, how much of a thing from the talk belongs in it, role.
const DOING = Object.freeze({
  listening: ['attend', null, 1, 'attend'], interpreting: ['attend', null, 1, 'attend'], reasoning: ['turn', null, 1, 'explore'], planning: ['plan', 'way', 0, 'explore'], searching: ['search', 'lens', 0, 'attend'],
  reading: ['read', 'page', 0, 'inform'], analyzing: ['open', null, 1, 'inform'], verifying: ['inspect', 'lens', 1, 'attend'], comparing: ['relate', null, 1, 'inform'], learning: ['gather', null, 1, 'explore'], consolidating: ['gather', null, 1, 'inform'],
  predicting: ['turn', null, 1, 'unsure'], simulating: ['turn', null, 1, 'explore'], executing: ['work', null, 1, 'attend'], generating: ['assemble', null, 1, 'explore'], responding: ['present', null, 1, 'inform'],
});
export const PACE = Object.freeze({ least: 3.2, next: 1.6, keep: 26, linger: 20 });       // s between two scenes; how long one stands with nothing new; how long one outlives the talk

const BLEND = ['fork', 'rays', 'foot', 'cap', 'bead', 'waist', 'wave', 'slim'];
const mix = (a, b, k) => Object.fromEntries([...new Set([...Object.keys(a), ...Object.keys(b)])].filter((n) => n !== 'turn').map((n) => [n, n === 'tilt' || n === 'many' || n === 'head' ? a[n] ?? b[n] : (a[n] ?? 0) * (1 - k) + (b[n] ?? 0) * k]));
const sane = (m) => { const o = { ...m }; if ('tilt' in o) o.tilt = Math.atan2(Math.sin(o.tilt), Math.cos(o.tilt)); for (const [k, [lo, hi]] of Object.entries({ bend: [-1, 1], long: [0, 1], slim: [0, 1], taper: [-1, 1], waist: [-1, 1] })) if (k in o) o[k] = clamp(o[k], lo, hi); return o; };

// The figure of a meaning: the relation it is most about, coloured by the next, turned by its own latent. { m, s }: the measures and how
// clearly one relation stands out, or null when nothing is measured.
export function figureOf(reading, seed = 1) {
  if (!reading?.axes) return null;
  const o = Object.keys(LEAN).sort((a, b) => reading.axes[b] - reading.axes[a]), [a, b] = o, z = reading.latent ?? [], mean = o.reduce((s, k) => s + reading.axes[k], 0) / o.length;
  const s = clamp((reading.axes[a] - mean) / 0.4, 0, 1), m = mix(LEAN[a], LEAN[b], 0.22 * clamp(reading.axes[b] / (reading.axes[a] || 1), 0, 1)), own = noise(hash(`${seed}`) % 991, 2.5, 0.5, 5), free = LEAN[a].turn;
  m.tilt = (m.tilt ?? 0) + free * (0.9 * (z[2] ?? 0) + 0.5 * own); if (free > 0.4 && (z[5] ?? 0) < 0 && m.bend) m.bend = -m.bend;
  m.long = (m.long ?? 0) * (1 + 0.08 * (z[1] ?? 0)); m.slim = (m.slim ?? 0) + 0.1 * (z[3] ?? 0);
  return { m: sane(m), s, axis: a };
}

// w: what is known now (see living.mjs `world`). last: what was chosen before: { kind, about, verb, side, age, past: [kind, ...] }.
// It turns to its other side when what it shows is all new: never with something in its hand, and never in the middle of one thing.
export function imagine(w, last = null) {
  const was = last?.side ?? (hash(`${w.seed}`) & 1 ? 1 : -1), kept = choose(w, last, was);
  if (!last || (last.n ?? 0) % 2 === 0 || (kept.kind === last.kind && kept.verb === last.verb && (kept.kind === 'work' || kept.about === last.about)) || (last.about && (w.ideas ?? []).some((i) => i.key === last.about && i.w > 0.2))) return kept;
  return choose(w, last, -was);
}
function choose(w, last, side) {
  const seed = hash(`${w.seed} ${last?.n ?? 0}`);
  const drawn = (k) => w.sketches?.get(k) ?? null, about = (w.ideas ?? []).filter((i) => i.w > 0.2).map((i) => ({ ...i, s: i.w * (drawn(i.key) ? 1.5 : 1) * (i.key === w.focus ? 1.15 : 1) })).sort((a, b) => b.s - a.s);
  // while it is still being asked an idea is only matter; then it is a token of what was measured, or the thing it was learned to be
  const thing = (k) => (k ? { id: k, line: w.unformed && !drawn(k) ? null : drawn(k) ?? token(k, w.axes) } : null), figure = figureOf(w, w.seed), doing = DOING[w.activity] ?? null, top = about[0]?.key ?? null;
  const list = [], add = (kind, score, d, figureM, hold, why) => list.push({ kind, score, why, pose: figureM ? { m: sane(figureM), hold } : null, d: { schema: STAGE_SCHEMA, verb: 'rest', subject: null, other: null, relation: null, tool: null, emphasis: null, side, ...d } });

  add('still', 0.3 + (w.calmer ? 0.3 : 0), {}, null, 0, 'nothing needs to be shown');
  const link = (w.links ?? []).filter((l) => l.s > 0.3).sort((a, b) => b.s - a.s)[0] ?? null, known = link ? [link.a, link.b].filter(drawn).length : 0, said = link ? `${link.a} ${link.kind} ${link.b}` : null;
  if (figure && w.talking && !w.compact) add('figure', 0.3 + 0.36 * figure.s - (link && !w.small ? 0.2 * link.s : 0), {}, figure.m, 0.86, `the whole body for ${figure.axis}`);       // what was said of two ideas goes before what the sentence is like as a whole
  if (link && (w.talking || w.working)) add('parts', 0.28 + 0.36 * link.s, { relation: null }, null, 0, 'its own parts are the ideas');       // form.mjs
  if (!w.small) {
    const work = doing && w.working;
    // what it is doing comes first while it is doing it: that is the one thing here that is simply true
    if (work && doing[1]) add('work', 0.8, { verb: doing[0], tool: doing[1], subject: doing[0] === 'inspect' && top ? thing(top) : null, ...(doing[1] === 'way' && w.step ? { of: Math.min(99, w.step.of), at: Math.min(99, w.step.of, w.step.index) } : {}), ...(doing[0] === 'search' ? { pieces: 3 } : {}), emphasis: { role: w.conflict > 0.35 ? 'unsure' : doing[3], on: 'tool' } }, CARRY[doing[0]](side), 0.84, `it is ${w.activity}`);
    else if (work && top && doing[0] !== 'relate') add('work', 0.66 + (drawn(top) ? 0.12 : 0), { verb: doing[0], subject: thing(top), ...(doing[0] === 'gather' ? { pieces: 3 } : {}), emphasis: { role: doing[3], on: 'subject' } }, CARRY[doing[0]](side), 0.84, `it is ${w.activity}`);
    if (w.found && top) add('found', 0.95, { verb: 'confirm', subject: thing(top), tool: 'mark', emphasis: { role: 'verified', on: 'tool' } }, CARRY.confirm(side), 0.7, 'the work has ended well');
    else if (w.found) add('found', 0.82, { verb: 'confirm', tool: 'mark', emphasis: { role: 'verified', on: 'tool' } }, CARRY.confirm(side), 0.7, 'the work has ended well');
    if (link && (w.talking || w.working)) {       // two things say how they stand more plainly than two lumps, once at least one is known by sight
      const r = link.kind, two = { subject: thing(link.a), other: thing(link.b) };
      add('two', 0.38 + 0.36 * link.s + 0.13 * known - 0.05 + (w.activity === 'comparing' && w.working ? 0.3 : 0) + (w.revise > 0.3 ? 0.08 : 0) + (said !== last?.told ? 0.2 : 0), { verb: 'relate', relation: r, ...two, emphasis: ['with', 'then'].includes(r) ? { role: w.settle > 0.3 ? 'insight' : 'inform', on: 'link' } : { role: r === 'against' ? 'unsure' : w.settle > 0.3 ? 'insight' : 'inform', on: r === 'needs' || r === 'over' ? 'other' : 'subject' } }, BETWEEN[r] ?? CARRY.present(side), 0.84, 'how two ideas stand to each other');
    }
    if (top && w.talking) {
      const verb = w.who === 'you' ? 'attend' : w.revise > 0.35 ? 'turn' : w.open > 0.45 ? 'turn' : 'present';
      add('one', 0.34 + 0.24 * Math.min(1, about[0].s) + (drawn(top) ? 0.17 : 0) + (w.who === 'you' && !link ? 0.1 : 0), { verb, subject: thing(top), emphasis: { role: verb === 'attend' ? 'attend' : w.settle > 0.3 ? 'insight' : verb === 'turn' ? 'explore' : 'inform', on: 'subject' } }, CARRY[verb](side), 0.82, 'the idea being talked about');
    }
  }
  // what it is busy with gives the body its bearing; what it is about gives that bearing its form
  if (figure && figure.s > 0.25) for (const c of list) if (c.pose && c.kind !== 'figure') for (const [k, v] of Object.entries(figure.m)) if (BLEND.includes(k)) c.pose.m[k] = clamp((c.pose.m[k] ?? 0) * 0.6 + v * 0.75, ...MEASURES[k]);
  if (w.working) for (const c of list) if (['figure', 'parts', 'one'].includes(c.kind) || (c.kind === 'two' && w.activity !== 'comparing')) c.score *= 0.82;       // what it is really doing goes before what it is about
  const pair = (d) => (d?.subject && d.other ? [d.subject.id, d.other.id].sort().join(' ') : null);
  // two things that stand together stay together while they still belong to each other, however that is now understood
  const same = (c) => last && c.kind === last.kind && (pair(c.d) ? pair(c.d) === pair(last.d) : (c.d.subject?.id ?? null) === last.about && c.d.verb === last.verb);
  for (const [i, c] of list.entries()) {
    const worn = (same(c) && last.age < PACE.keep) || (c.kind === 'two' && said !== last?.told) ? 0 : (last?.past ?? []).slice(-3).filter((k) => k === c.kind).length;
    c.score += same(c) ? (last.age < PACE.keep ? 0.12 : -0.08) : 0;                       // what stands is kept, for a while
    c.score -= ['work', 'found', 'still'].includes(c.kind) ? 0 : 0.07 * worn;             // and not the same way every time
    c.score -= 0.02 * ((c.d.subject ? 1 : 0) + (c.d.other ? 1 : 0) + (c.d.pieces ?? 0) / 3);       // every thing has to earn its place
    c.score += 0.025 * noise(seed % 887, i * 3.1, 0.5, 13);
  }
  list.sort((a, b) => b.score - a.score);
  const best = list[0];
  return { ...best, n: (last?.n ?? 0) + 1, about: best.d.subject?.id ?? null, verb: best.d.verb, side, told: best.kind === 'two' ? said : last?.told ?? null, others: list.slice(1, 4).map((c) => [c.kind, +c.score.toFixed(3)]) };
}
