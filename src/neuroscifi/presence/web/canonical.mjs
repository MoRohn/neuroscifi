// Tier A: curated canonical compositions (docs/presence/VISUAL_DESIGN_SYSTEM.md). The six entity states and the
// twelve activity scenes follow docs/assets/presence/reference-*.png (style and complexity ceiling), plus five system
// compositions in the same grammar (asking, error, waiting, recovering, disconnected). In every activity scene the
// creature (body, eyeL, eyeR) is Neuro itself, using the scene's object (docs/presence/CHARACTER.md, ADR-114).
// A composition is { id, tier, breathe, held, roles, indicator, slots: { slotName: { shape, tone, width, fill, dash,
// anims } } }. roles names what each mark is to the creature (ROLE_NAMES): `held` (it wears or carries it: the mark
// moves with the body), `standing` (an object on its own) or `spark` (a small accent stroke); held lists the held
// marks. indicator: the marks the 22 px indicator keeps for an activity scene (its object; null: body and eyes), and
// indicatorScale the size that object is drawn at against today's drawing of it (the indicator draws it at 1 / scale).
import * as g from './geometry.mjs';

const S = (shape, tone = 'ink', o = {}) => ({ shape, tone, width: o.width ?? 'bold', fill: !!o.fill, dash: !!o.dash,
  anims: o.anims ?? [] });
const fan = (x, y, tone, anims = [{ k: 'twinkle', amp: 0.12, period: 2.6 }]) => ({
  a0: S(g.line(x - 8, y + 4, x - 4, y - 4), tone, { anims: anims.map((a) => ({ ...a, phase: 0 })) }),
  a1: S(g.line(x - 2, y + 8, x + 6, y + 3), tone, { anims: anims.map((a) => ({ ...a, phase: 0.33 })) }),
  a2: S(g.line(x + 1, y + 15, x + 9, y + 14), tone, { anims: anims.map((a) => ({ ...a, phase: 0.66 })) }),
});
const ground = (y = 88, x0 = 10, x1 = 90) => S(g.line(x0, y, x1, y));
// The entity's internal marks follow ONE rule (docs/presence/VISUAL_DESIGN_SYSTEM.md §Eye marks): two short vertical
// strokes (attentive), two downward arcs (calm or closed: thinking, resting, dormant) or the working chevrons `> <`.
// Which one is drawn depends on activity energy (eyeKindFor), never on the concept. (cx, cy) is the centre of the pair;
// s scales it with the body, with floors that keep the two marks apart at small sizes.
export const EYE_KINDS = Object.freeze(['open', 'closed', 'working']);
export function eyeMarks(kind, cx, cy, s = 1, tone = 'ink') {
  if (kind === 'open') {
    const gap = Math.max(6.2, 7 * s), half = Math.max(2.4, 3.5 * s);
    return { eyeL: S(g.line(cx - gap / 2, cy - half, cx - gap / 2, cy + half), tone), eyeR: S(g.line(cx + gap / 2, cy - half, cx + gap / 2, cy + half), tone) };
  }
  if (kind === 'closed') {
    const r = Math.max(2.8, 4 * s), gap = Math.max(10, 13 * s);
    return { eyeL: S(g.arc(cx - gap / 2, cy, r, 15, 165, r * 0.8), tone, { width: 'fine' }),
      eyeR: S(g.arc(cx + gap / 2, cy, r, 15, 165, r * 0.8), tone, { width: 'fine' }) };
  }
  if (kind === 'working') {
    const w = Math.max(3.6, 5 * s), h = Math.max(3.4, 4 * s), tip = Math.max(2.6, 3 * s);
    return { eyeL: S(g.poly([[cx - tip - w, cy - h], [cx - tip, cy], [cx - tip - w, cy + h]]), tone),
      eyeR: S(g.poly([[cx + tip + w, cy - h], [cx + tip, cy], [cx + tip + w, cy + h]]), tone) };
  }
  return {};
}
// Activity energy -> eye kind: working energy (the working body, converging work) shows chevrons; calm or inward
// energy (thinking, resting, orbiting reorganisation, stillness) shows closed arcs; everything else is attentive.
export function eyeKindFor(body, motion) {
  if (body === 'working' || motion === 'converge') return 'working';
  if (body === 'thinking' || body === 'resting' || motion === 'orbit' || motion === 'still') return 'closed';
  return 'open';
}
const eyesOpen = (x, y, gap = 7, len = 7) => eyeMarks('open', x + gap / 2, y + len / 2, len / 7);
const eyesClosed = (x, y, gap = 13, r = 4, tone = 'ink') => eyeMarks('closed', x + gap / 2, y, r / 4, tone);

// The idle body: four soft, slightly asymmetric lobes (top, right, bottom, left) like the reference.
export const presentBody = (o = {}) => g.transform(g.polar(49, 50, (u) => 28 * (1 + 0.2 * Math.cos(4 * u - 0.5)
  + 0.07 * Math.cos(2 * u + 1.1) + 0.04 * Math.sin(3 * u + 0.6)), { sx: 1.06 }), o);
const smallBody = (cx, cy, r) => g.blob(cx, cy, r, [[2, 0.06, 0.9], [3, 0.07, 2.1], [4, 0.03, 0.4]]);

function bubble(cx, cy, rx, ry, tip) {
  const pts = [];
  for (let a = 74; a <= 404; a += 6) { const t = (a * Math.PI) / 180; pts.push([cx + Math.cos(t) * rx, cy + Math.sin(t) * ry]); }
  pts.push(tip);
  return g.shape(pts, true);
}
function question(x, y, s, tone, o = {}) {
  return { hook: S(g.shape(g.questionHook(x, y, s), false), tone, o),
    dot: S(g.dot(x, y + s * 0.62, 1.7), tone, { fill: true, anims: o.anims }) };
}
function cube(cx, cy, r) {
  const v = (deg) => [cx + Math.cos((deg * Math.PI) / 180) * r, cy + Math.sin((deg * Math.PI) / 180) * r];
  return [g.regular(cx, cy, r, 6, 0), g.poly([v(210), [cx, cy], v(-30), [cx, cy], v(90)])];
}
// The roles of a composition's marks, written out: { held: 'm0 m1', standing: 'm2', spark: 'a0 a1' }.
const roles = (by) => Object.fromEntries(Object.entries(by).flatMap(([role, names]) => names.split(' ').filter(Boolean).map((n) => [n, role])));

// ---- the creature in an activity scene (docs/presence/CHARACTER.md) ------------------------------------------------
// The seated body is the small body of reading and computing (smallBody, the same harmonics) at SEAT_R units: 0.67 of
// the solo body by area (the measure; at least 0.62 by rule). Its lowest point is 1.037 r under its centre, so `base`
// is the line it rests on. It sits upright in every scene (a tilt of 12 degrees or less was not seen at 112 px).
// look: where the eye pair sits, in body radii from the centre (toward what it attends to: TOWARD below). The
// seated eye pair keeps 7.8 units between its strokes (3.4 units clear: at least 1 px in a 40 px figure) and is
// 6.4 units tall. anims: given to the body and both eyes alike, so the eyes never leave it.
export const SEAT_R = 19.5;
const BASE = 85, FLOOR = 87;   // the line the creature and the standing objects rest on; the ground stroke under it
// The twelve scenes are drawn on that line and lifted by LIFT, so the ensemble of creature and object sits near the
// middle of the canvas rather than on its floor (the ground line is then y 84, the same stroke in all twelve, so a
// change of scene never moves it). lift() moves a whole drawing: every shape and the origin of every rotation.
const LIFT = -3;
const floor = () => ground(FLOOR, 6, 94);
// Today's object drawing (the reference grid's, as the 22 px indicator has always drawn it) placed in a scene: k times
// its size, moved by (dx, dy). Shapes, animation origins and animation distances all go through the same similarity,
// so the object is today's, only smaller. Returns a mark maker like S.
function copyAt(k, dx, dy) {
  const anim = (a) => ({ ...a, ...(a.ox !== undefined && { ox: a.ox * k + dx, oy: a.oy * k + dy }),
    ...(a.k === 'bob' && { amp: a.amp * k }), ...((a.k === 'shift' || a.k === 'converge') && { dx: a.dx * k, dy: a.dy * k }) });
  return (shape, tone = 'ink', o = {}) => S(g.transform(shape, { scale: k, ox: 0, oy: 0, dx, dy }), tone, { ...o, anims: (o.anims ?? []).map(anim) });
}
function lift(slots, dy = LIFT) {
  return Object.fromEntries(Object.entries(slots).map(([k, s]) => [k, { ...s, shape: g.transform(s.shape, { dy }),
    anims: s.anims.map((a) => (a.oy === undefined ? a : { ...a, oy: a.oy + dy })) }]));
}
export const SEAT_EYES = Object.freeze({ gap: 7.8, half: 3.2 });
export function seatedEyes(cx, cy, anims = []) {
  const { gap, half } = SEAT_EYES, x0 = cx - gap / 2, x1 = cx + gap / 2;
  return { eyeL: S(g.line(x0, cy - half, x0, cy + half), 'ink', { anims }), eyeR: S(g.line(x1, cy - half, x1, cy + half), 'ink', { anims }) };
}
// TOWARD: the look of a creature whose object is to its right: the eye pair as far sideways as the eye rule allows
// (2 units of clear space to the outline). Near the top of the drop the outline leaves the eyes little room to the
// side; at the height of the body's centre it leaves the most (0.35 r, 6.8 units), so the pair sits there.
export const TOWARD = Object.freeze([0.35, 0]);
function creature(cx, base, { r = SEAT_R, look = TOWARD, anims = [] } = {}) {
  const cy = base - 1.037 * r;
  return { body: S(smallBody(cx, cy, r), 'ink', { anims }), ...seatedEyes(cx + look[0] * r, cy + look[1] * r, anims) };
}

// Centre of the eye pair of each entity body (Tier B seats the same bodies and moves the pair with them).
export const ENTITY_EYES = Object.freeze({ present: [58.5, 45.5], thinking: [50, 47], working: [69, 46], responding: [47, 47],
  exploring: [42.5, 54.5], resting: [50.5, 62] });

export const ENTITY = {
  present: () => ({ breathe: true, roles: roles({ spark: 'a0 a1 a2' }), slots: { body: S(presentBody()), ...eyesOpen(55, 42), ...fan(76, 14, 'purple') } }),
  thinking: () => ({ roles: roles({ standing: 'm0', spark: 'a0 a1 a2' }), slots: { body: S(g.circle(50, 50, 24)),
    m0: S(g.ellipse(50, 52, 39, 12, -18), 'ink', { anims: [{ k: 'swing', amp: 9, period: 7.5, ox: 50, oy: 52 }] }),
    ...eyesClosed(43.5, 47), ...fan(77, 9, 'blue') } }),
  working: () => ({ roles: roles({ spark: 'a0 a1 a2' }), slots: {
    body: S(g.smoothClosed([[58, 30], [72, 30], [83, 37], [86, 48], [80, 58], [66, 63], [44, 64], [24, 65], [19, 62],
      [26, 58], [36, 54], [42, 44], [48, 35]], 8), 'ink', { anims: [{ k: 'bob', amp: 1.2, period: 1.6 }] }),
    ...eyeMarks('working', 69, 46),
    a0: S(g.line(8, 40, 30, 40), 'mint', { anims: [{ k: 'shift', dx: -5, period: 0.9 }] }),
    a1: S(g.line(4, 49, 22, 49), 'mint', { anims: [{ k: 'shift', dx: -6, period: 0.9, phase: 0.3 }] }),
    a2: S(g.line(12, 57, 20, 57), 'mint', { anims: [{ k: 'shift', dx: -4, period: 0.9, phase: 0.6 }] }) } }),
  responding: () => ({ roles: roles({ standing: 'm0 m1 m2', spark: 'a0 a1 a2' }), slots: { body: S(bubble(47, 48, 30, 22, [76, 74])),
    m0: S(g.dot(37, 48, 2.3), 'ink', { fill: true, anims: [{ k: 'dots', amp: 4, phase: 0, drive: 'signal' }] }),
    m1: S(g.dot(47, 48, 2.3), 'ink', { fill: true, anims: [{ k: 'dots', amp: 4, phase: 0.33, drive: 'signal' }] }),
    m2: S(g.dot(57, 48, 2.3), 'ink', { fill: true, anims: [{ k: 'dots', amp: 4, phase: 0.66, drive: 'signal' }] }),
    ...fan(79, 12, 'yellow') } }),
  exploring: () => {
    const q = question(78, 26, 10, 'pink', { anims: [{ k: 'twinkle', amp: 0.1, period: 2.2 }] });
    return { roles: roles({ spark: 'a0 a1' }), focus: ['a0', 'a1'], slots: { body: S(g.flower(44, 56, 25, 5, 0.17), 'ink', { anims: [{ k: 'swing', amp: 4, period: 3.4, ox: 44, oy: 70 }] }),
      ...eyesOpen(39, 51), a0: q.hook, a1: q.dot } };
  },
  resting: () => ({ roles: roles({ spark: 'a0 a1' }), slots: {
    body: S(g.smoothClosed([[22, 71], [26, 62], [34, 53], [44, 48], [56, 48], [67, 53], [75, 62], [80, 71], [70, 73],
      [51, 73.5], [31, 73]], 8)),
    ...eyesClosed(44, 62, 13, 3.8),
    a0: S(g.poly(g.zee(68, 38, 7)), 'purple', { anims: [{ k: 'bob', amp: 2.2, period: 4.2, decay: 12 }] }),
    a1: S(g.poly(g.zee(80, 25, 10)), 'purple', { anims: [{ k: 'bob', amp: 2.2, period: 4.2, phase: 0.5, decay: 12 }] }) } }),
};

// The twelve activity scenes: Neuro (body, eyeL, eyeR) with the object of the reference grid, using it. The object
// ensemble keeps to five ink marks (m0-m4) and three accent marks (a0-a2); m5 and a3 stay free for the overlays.
// The object is today's drawing (the one the 22 px indicator has always shown), placed by copyAt(); `indicator` names
// the marks that drawing kept, and `indicatorScale` the size it is drawn at here, so the indicator shows it unchanged.
// Every scene sits on the same ground line with the creature's base on BASE (achievement: on its ledge).
export const DOODLES = {
  // it reads the open book beside it; a line on each page (m3 stays free: a blend's accent takes it at 40 px). Each
  // page is today's, its top and bottom edges curved toward the spine as an open book's are.
  reading: () => {
    const o = copyAt(1, 0, 0);
    const page = (a, b, c, d, top, bottom) => g.shape([...g.quad(a, top, b, 12).pts, c, ...g.quad(c, bottom, d, 12).pts.slice(1)], true);
    return { roles: roles({ standing: 'm0 m1 m2 m4', spark: 'a0 a1 a2' }), indicator: ['m0', 'm1', 'm2'], indicatorScale: 1, focus: ['m0', 'm1'],
      slots: lift({ ...creature(21, BASE), ground: floor(),
        m0: o(page([47, 58], [62, 63], [62, 85], [47, 80], [55, 57.5], [55, 79.5])),
        m1: o(page([62, 63], [79, 56], [79, 79], [62, 85], [70, 56.5], [70, 79.5]), 'ink', { anims: [{ k: 'swing', amp: 3, period: 2.6, ox: 62, oy: 74 }] }),
        m2: o(g.line(50.5, 67, 58.5, 69.7), 'ink', { width: 'fine' }),
        m4: o(g.line(65.5, 69.5, 75.5, 65.4), 'ink', { width: 'fine', anims: [{ k: 'swing', amp: 3, period: 2.6, ox: 62, oy: 74 }] }),
        ...fan(74, 18, 'purple') }) };
  },
  // it works at the laptop beside it (today's laptop): the slanted screen stands on a keyboard deck with a front lip,
  // the deck clear of the ground stroke; on the screen a line of text and a mint cursor that blinks after it (no
  // sparks: reading has them; a dot there read as an eye, two lines as a card)
  computing: () => ({ roles: roles({ standing: 'm0 m1 m2', spark: 'a0' }), indicator: ['m0', 'm1', 'm2', 'a0'], indicatorScale: 1, focus: ['m0'],
    slots: lift({ ...creature(22, BASE), ground: floor(),
      m0: S(g.poly([[52, 73], [56, 43], [90, 43], [86, 73]])),
      m1: S(g.poly([[48, 73], [94, 73], [98, 78.5], [44, 78.5]], true)),
      m2: S(g.line(60, 57, 69, 57), 'ink', { width: 'fine' }),
      a0: S(g.poly([[74, 53], [79, 53], [79, 60], [74, 60]], true), 'mint', { fill: true, anims: [{ k: 'twinkle', amp: 0.45, period: 1.1 }] }) }) }),
  // it looks through the telescope; the star twinkles
  researching: () => {
    const o = copyAt(1, 0, -1);
    return { roles: roles({ standing: 'm0 m1 m2', spark: 'a0' }), indicator: ['m0', 'm1', 'm2'], indicatorScale: 1, focus: ['m0'],
      slots: lift({ ...creature(24, BASE), ground: floor(),
        m0: o(g.transform(g.roundRect(46, 34, 36, 11, 5), { rot: -28, ox: 64, oy: 40 }), 'ink',
          { anims: [{ k: 'swing', amp: 7, period: 3.4, ox: 60, oy: 47 }] }),
        m1: o(g.line(60, 47, 50, 86)), m2: o(g.line(60, 47, 72, 86)),
        a0: o(g.sparkle(87, 14, 7), 'yellow', { fill: true, anims: [{ k: 'twinkle', amp: 0.25, period: 1.8 }] }) }) };
  },
  // it has found something: the rocket at today's size, in flight above and near it, rising and coming back; its eyes
  // turned toward it (the owner's reference object; cold readers read a launch, see CHARACTER.md)
  discovery: () => {
    const o = copyAt(1, 20, -6);
    const rocket = (s) => g.transform(s, { rot: 38, ox: 50, oy: 46 });
    const fly = [{ k: 'bob', amp: 5, period: 2.6 }];
    return { roles: roles({ standing: 'm0 m1 m2 m3 a0' }), indicator: ['m0', 'm1', 'm2'], indicatorScale: 1, focus: ['m0'],
      slots: lift({ ...creature(22, BASE), ground: floor(),
        m0: o(rocket(g.smoothClosed([[50, 12], [58, 24], [60, 42], [57, 58], [43, 58], [40, 42], [42, 24]], 8)), 'ink', { anims: fly }),
        m1: o(rocket(g.circle(50, 34, 4.6)), 'ink', { anims: fly }),
        m2: o(rocket(g.poly([[42, 46], [33, 58], [42, 58]])), 'ink', { anims: fly }),
        m3: o(rocket(g.poly([[58, 46], [67, 58], [58, 58]])), 'ink', { anims: fly }),
        a0: o(rocket(g.poly([[45, 60], [50, 72], [55, 60]], true)), 'yellow', { fill: true, anims: [{ k: 'twinkle', amp: 0.3, period: 0.5 }, ...fly] }) }) };
  },
  // it has an idea: the bulb lights above its head and it looks up at it (one base line: at this size the reference's
  // three close into one mass)
  ideation: () => {
    const k = 0.6, o = copyAt(k, 14, -4.7);
    const ray = (x0, y0, x1, y1, ph) => o(g.line(x0, y0, x1, y1), 'yellow', { anims: [{ k: 'twinkle', amp: 0.3, period: 1.6, phase: ph }] });
    return { roles: roles({ held: 'm0 m1 m2 a0 a1 a2' }), indicator: ['m0', 'm1', 'm2'], indicatorScale: k, focus: ['m0'],
      slots: lift({ ...creature(40, BASE, { look: [0.1, -0.45] }), ground: floor(),
        m0: o(g.smoothClosed([[50, 16], [62, 20], [68, 32], [64, 46], [58, 56], [42, 56], [36, 46], [32, 32], [38, 20]], 8)),
        m1: o(g.poly([[44, 40], [50, 46], [50, 56], [50, 46], [56, 40]]), 'ink', { width: 'fine' }),
        m2: o(g.line(42, 62, 58, 62)),
        a0: ray(22, 34, 14, 30, 0), a1: ray(28, 16, 22, 8, 0.2), a2: ray(72, 16, 78, 8, 0.4) }) };
  },
  // it watches the flask, a bubble rising from it (the liquid sits inside the flask's stroke at the scene's size)
  experiment: () => {
    const k = 0.6, o = copyAt(k, 42, 35.8);
    return { roles: roles({ standing: 'm0 m1 a0', spark: 'a1 a2' }), indicator: ['m0', 'm1', 'a0'], indicatorScale: k, focus: ['m0'],
      slots: lift({ ...creature(29, BASE), ground: floor(),
        m0: o(g.poly([[43, 22], [57, 22], [57, 42], [74, 74], [70, 82], [30, 82], [26, 74], [43, 42]], true)),
        m1: o(g.line(38, 22, 62, 22)),
        a0: o(g.poly([[40, 64.4], [45, 61], [50, 64.4], [55, 61], [60, 64.4], [64, 74], [36, 74]], true), 'purple',
          { fill: true, anims: [{ k: 'shift', dx: 0, dy: 0.8, period: 2.2 }] }),
        a1: S(g.dot(74, 39, 2.6), 'purple', { fill: true, anims: [{ k: 'bob', amp: 2, period: 2 }] }),
        a2: S(g.dot(78, 29, 1.5), 'purple', { fill: true, anims: [{ k: 'bob', amp: 2, period: 2, phase: 0.45 }] }) }) };
  },
  // it holds the map up against its side and studies the route; the pin marks the place
  exploration: () => {
    const k = 0.52, o = copyAt(k, 39.8, 37.3), pin = copyAt(0.75, 33, 23);   // the pin larger, its point on the map's edge
    return { roles: roles({ held: 'm0 m1 m2 m3 m4 a0 a1' }), indicator: ['m0', 'm1', 'm2'], indicatorScale: k, focus: ['m0'],
      slots: lift({ ...creature(26, BASE), ground: floor(),
        m0: o(g.poly([[12, 32], [36, 25], [60, 33], [88, 25], [86, 78], [60, 86], [36, 78], [14, 85]], true)),
        m1: o(g.line(36, 25, 36, 78), 'ink', { width: 'fine' }), m2: o(g.line(60, 33, 60, 86), 'ink', { width: 'fine' }),
        m3: o(g.bezier([20, 70], [32, 52], [46, 72], [58, 56]), 'ink', { width: 'fine', dash: true }),
        m4: o(g.poly([[64, 58], [72, 66], [68, 62], [64, 66], [72, 58]]), 'ink', { width: 'fine' }),
        a0: pin(g.smoothClosed([[56, 8], [64, 12], [66, 20], [56, 36], [46, 20], [48, 12]], 6), 'purple'),
        a1: pin(g.dot(56, 19, 3), 'purple', { fill: true }) }) };
  },
  // it builds: today's group of three cubes beside it, the top one being added; it hangs over the notch between the
  // two below and is set down into it and lifted again, its inner edges in mint (the new cube). The two below are
  // today's, so the indicator keeps today's picture (the left cube whole, the right one's outline).
  construction: () => {
    const k = 1.02, o = copyAt(k, 26, 0.6), amp = 5;
    const [aH, aY] = cube(35, 68, 14), [bH, bY] = cube(59.2, 68, 14), [cH, cY] = cube(47.1, 47 - 9.8, 14);   // 9.8 above its place: it drops 5 (x k) to touch
    const down = [{ k: 'bob', amp, period: 2.4 }];
    return { roles: roles({ standing: 'm0 m1 m2 m3 m4', spark: 'a0' }), indicator: ['m0', 'm1', 'm3'], indicatorScale: k, focus: ['m2'],
      slots: lift({ ...creature(22, BASE), ground: floor(),
        m0: o(aH), m1: o(aY, 'ink', { width: 'fine' }), m2: o(cH, 'ink', { anims: down }), m3: o(bH), m4: o(bY, 'ink', { width: 'fine' }),
        a0: o(cY, 'mint', { width: 'fine', anims: down }) }) };
  },
  // it watches the big gear turn; the small gear turns the other way; one arc on each side of the big gear, opposed,
  // say it turns (today's opposite arc back; two arcs on one side read as a wifi sign)
  execution: () => {
    const k = 0.7, o = copyAt(k, 41, 26.9);
    return { roles: roles({ standing: 'm0 m1 m2 m3', spark: 'a0 a1' }), indicator: ['m0', 'm1', 'm2'], indicatorScale: k, focus: ['m0'],
      slots: lift({ ...creature(23, BASE), ground: floor(),
        m0: o(g.gear(40, 50, 20, 8), 'ink', { anims: [{ k: 'spin', speed: 0.55, ox: 40, oy: 50 }] }),
        m1: o(g.circle(40, 50, 6)),
        m2: o(g.gear(68, 70, 13, 7), 'ink', { anims: [{ k: 'spin', speed: -0.75, ox: 68, oy: 70 }] }),
        m3: o(g.circle(68, 70, 3.6)),
        a0: S(g.arc(69, 61.9, 21, -55, -10), 'blue'), a1: S(g.arc(69, 61.9, 21, 125, 170), 'blue') }) };
  },
  // it wears the headphones: the band arches clear over its head, a cup on each side; the level bars beside it follow
  // the measured microphone level only
  listening: () => {
    const k = 0.9, cx = 38, cy = BASE - 1.037 * SEAT_R, o = copyAt(k, cx - 45, cy - 2 - 59.4);
    const bar = (x, h) => S(g.line(x, cy - 2 - h / 2, x, cy - 2 + h / 2), 'mint', { anims: [{ k: 'level', min: 0.3, max: 1.7, drive: 'level' }] });
    return { roles: roles({ held: 'm0 m1 m2', standing: 'a0 a1 a2' }), indicator: ['m0', 'm1', 'm2'], indicatorScale: k, focus: ['a0', 'a1', 'a2'],
      slots: lift({ ...creature(cx, BASE), ground: floor(),
        m0: o(g.arc(50, 58, 31, 180, 360)), m1: o(g.roundRect(13, 54, 12, 24, 5.5)), m2: o(g.roundRect(75, 54, 12, 24, 5.5)),
        a0: bar(79, 10), a1: bar(85, 22), a2: bar(91, 14) }) };
  },
  // it sits by the seedling and watches it; the leaves sway and a tick rises above it
  growth: () => {
    const k = 0.75, o = copyAt(k, 34.5, 22);
    return { roles: roles({ standing: 'm0 m1 m2 m3', spark: 'a0 a1' }), indicator: ['m0', 'm1', 'm2', 'm3'], indicatorScale: k, focus: ['m1', 'm2', 'm3'],
      slots: lift({ ...creature(26, BASE), ground: floor(),
        m0: o(g.shape([...g.arc(50, 84, 22, 180, 360, 12).pts], true)),
        m1: o(g.quad([50, 72], [48, 60], [50, 48])),
        m2: o(g.smoothClosed([[50, 50], [42, 40], [30, 38], [32, 46], [42, 51]], 6), 'ink', { anims: [{ k: 'swing', amp: 4, period: 3, ox: 50, oy: 50 }] }),
        m3: o(g.smoothClosed([[50, 46], [56, 34], [70, 30], [68, 40], [58, 47]], 6), 'ink', { anims: [{ k: 'swing', amp: 4, period: 3, phase: 0.5, ox: 50, oy: 48 }] }),
        a0: o(g.line(58, 41, 64, 36), 'mint', { width: 'fine' }),
        a1: S(g.poly([[68, 37], [72, 32], [76, 37]]), 'mint', { anims: [{ k: 'bob', amp: 1.2, period: 2.4 }] }) }) };
  },
  // it sits on the ground beside the mountain, today's whole, at today's size: its peak stands above the creature's
  // head, and the creature looks up at the flag on it. The mountain's base is the ground line.
  achievement: () => {
    const o = copyAt(1, 18, 3);
    return { roles: roles({ standing: 'm0 m1 m2 m3 a0' }), indicator: ['m0', 'm1', 'm2'], indicatorScale: 1, focus: ['a0'],
      slots: lift({ ...creature(16, BASE), ground: floor(),
        m0: o(g.poly([[16, 84], [50, 32], [84, 84]], true)),
        m1: o(g.poly([[39, 49], [44, 54], [50, 48], [56, 55], [61, 49]]), 'ink', { width: 'fine' }),
        m2: o(g.line(50, 32, 50, 9)),
        m3: S(g.line(44.2, 79.3, 55, 63), 'ink', { width: 'fine', dash: true }),
        a0: o(g.poly([[50, 9], [67, 12], [61, 16], [67, 21], [50, 21]], true), 'purple', { fill: true, anims: [{ k: 'swing', amp: 5, period: 1.6, ox: 50, oy: 15 }] }) }) };
  },
};

// The drawing kit of the activity scenes, for the variants kept as test data (tests/presence/variants.mjs: drawings
// shown to the owner, never shipped); nothing in the product reads it.
export const KIT = Object.freeze({ g, S, roles, creature, lift, floor, copyAt, cube, fan, BASE, FLOOR });

export const SYSTEM = {
  asking: () => {
    const q = question(80, 22, 11, 'pink', { anims: [{ k: 'bob', amp: 1.5, period: 1.8 }] });
    return { breathe: true, roles: roles({ spark: 'a0 a1' }), focus: ['a0', 'a1'], slots: { body: S(presentBody()), ...eyesOpen(55, 42), a0: q.hook, a1: q.dot } };
  },
  error: () => ({ roles: roles({ standing: 'm0 m1' }), focus: ['m0', 'm1'], slots: { body: S(presentBody({ sy: 0.9, oy: 82 })), ...eyesOpen(55, 47, 7, 5),
    m0: S(g.line(84, 10, 84, 25)), m1: S(g.dot(84, 32, 2.2), 'ink', { fill: true }) } }),
  waiting: () => ({ breathe: true, roles: roles({ standing: 'm0 m1' }), focus: ['m0'], slots: { body: S(presentBody()), ...eyesOpen(55, 42),
    m0: S(g.circle(82, 18, 9), 'secondary', { width: 'fine' }),
    m1: S(g.poly([[82, 12], [82, 18], [86, 21]]), 'secondary', { width: 'fine', anims: [{ k: 'spin', speed: 0.5, ox: 82, oy: 18 }] }) } }),
  recovering: () => ({ roles: roles({ standing: 'm0 m1' }), focus: ['m0', 'm1'], slots: { body: S(presentBody()), ...eyesOpen(55, 42),
    m0: S(g.arc(81, 19, 9, -60, 230), 'blue', { anims: [{ k: 'spin', speed: 1.2, ox: 81, oy: 19 }] }),
    m1: S(g.poly([[86, 6], [88.5, 11.2], [83, 12.5]]), 'blue', { anims: [{ k: 'spin', speed: 1.2, ox: 81, oy: 19 }] }) } }),
  // retrying (the channel's request after a failure is in flight): the same broken ring turns about its centre
  disconnected: ({ retrying = false } = {}) => {
    const turn = retrying ? { anims: [{ k: 'spin', speed: 1.2, ox: 80, oy: 22 }] } : {};
    return { roles: roles({ standing: 'm0 m1' }), slots: {
      body: S(g.smoothClosed([[22, 71], [26, 62], [34, 53], [44, 48], [56, 48], [67, 53], [75, 62], [80, 71], [70, 73],
        [51, 73.5], [31, 73]], 8), 'secondary'),
      ...eyesClosed(44, 62, 13, 3.8, 'secondary'),   // dormant: calm marks, grey
      m0: S(g.arc(80, 22, 10, 200, 320), 'secondary', { width: 'fine', ...turn }),
      m1: S(g.arc(80, 22, 10, 20, 140), 'secondary', { width: 'fine', ...turn }) } };
  },
};

export const CANONICAL = { ...ENTITY, ...DOODLES };
export const CANONICAL_NAMES = Object.freeze(Object.keys(CANONICAL));
export const SYSTEM_NAMES = Object.freeze(Object.keys(SYSTEM));

// Overlays on any composition (slots m5 and a3 are kept free for them): a background activity orbits as a dot;
// a condition that is not primary shows as a small shape (never colour alone).
export const OVERLAY = {
  // the orbiting dot rests at the upper left (start angle -135 deg), clear of the props on the right
  orbit: (tone = 'mint') => ({ a3: S(g.dot(18.9, 20.9, 2.2), tone, { fill: true, anims: [{ k: 'orbit', r: 44, speed: 0.55, ox: 50, oy: 52, a0: -0.75 * Math.PI }] }) }),
  question: () => { const q = question(92, 82, 6, 'pink'); return { m5: q.hook, a3: q.dot }; },
  alert: () => ({ m5: S(g.line(93, 74, 93, 84)), a3: S(g.dot(93, 89, 1.8), 'ink', { fill: true }) }),
  degraded: () => ({ m5: S(g.arc(91, 84, 6, 200, 320), 'secondary', { width: 'fine' }), a3: S(g.arc(91, 84, 6, 20, 140), 'secondary', { width: 'fine' }) }),
};

// Blend accents (docs/presence/COGNITIVE_STATE_MAPPING.md §Blends): one small mark taken from the partner's own
// composition, drawn at the upper left, clear of the props on the right and of the overlays at the lower right.
// Not compositions: they are never drawn alone and add no name to CANONICAL_NAMES or SYSTEM_NAMES.
export const ACCENT = {
  // the thinking ring, small, with its own swing (structured motion)
  thinking: () => S(g.ellipse(15, 15, 10, 3.6, -18), 'ink', { width: 'fine', anims: [{ k: 'swing', amp: 9, period: 7.5, ox: 15, oy: 15 }] }),
  // one cube of construction, settling into place (geometric reorganisation)
  construction: () => S(g.regular(15, 15, 7, 6, 0), 'ink', { width: 'fine', anims: [{ k: 'converge', dx: 2, dy: 2, period: 3.2, phase: 0 }] }),
};

// A composition by name (options: what a maker takes, e.g. disconnected's retrying). held: the marks whose role is held.
// focus: the place of the object the creature attends to, in scene units (the middle of the named marks' extent, at
// rest), or null where there is none (the eyes rest). Data only: the behaviour layer may turn the eyes toward it.
function focusOf(c) {
  if (!Array.isArray(c.focus) || !c.focus.length) return null;
  const pts = c.focus.flatMap((n) => c.slots[n].shape.pts), xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const mid = (v) => Math.round(((Math.min(...v) + Math.max(...v)) / 2) * 100) / 100;
  return [mid(xs), mid(ys)];
}
export function composition(name, options = {}) {
  const make = Object.hasOwn(CANONICAL, name) ? CANONICAL[name] : Object.hasOwn(SYSTEM, name) ? SYSTEM[name] : null;
  if (!make) return null;
  const c = make(options);
  const r = { ...(c.roles ?? {}) };
  return { id: name, tier: CANONICAL[name] ? 'A' : 'A-system', breathe: !!c.breathe, roles: r,
    held: Object.keys(r).filter((k) => r[k] === 'held'), indicator: Array.isArray(c.indicator) ? [...c.indicator] : null,
    indicatorScale: Array.isArray(c.indicator) ? (c.indicatorScale ?? 1) : null, focus: focusOf(c), slots: c.slots };
}
