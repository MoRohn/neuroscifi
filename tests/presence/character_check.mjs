// The character in the twelve activity scenes under node (docs/presence/CHARACTER.md, ADR-114): Neuro is in every one,
// the same creature at the same size on the same ground, using its object; the size rules of the compact figure (the
// clear gap between the eyes at 40 px, the creature's area); no face beyond the two eyes (nothing inside the outline
// near them, nothing over them, no eye-like pair of round marks); the marks' roles and what the creature holds; what
// Pocket's 22 px indicator draws, through the renderer Pocket uses. Run by tests/presence/test_character_js.py;
// NSF_VERBOSE=1 prints the numbers.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, extname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import * as g from '../../src/neuroscifi/presence/web/geometry.mjs';
import { plan } from '../../src/neuroscifi/presence/web/planner.mjs';
import * as canonical from '../../src/neuroscifi/presence/web/canonical.mjs';
import { composition, presentBody, DOODLES, CANONICAL_NAMES, SYSTEM_NAMES, SEAT_EYES } from '../../src/neuroscifi/presence/web/canonical.mjs';
import { kept, drawVariant as drawKept } from './variants.mjs';
import { validateScene, eyeMarkKind } from '../../src/neuroscifi/presence/web/validator.mjs';
import { Renderer, createSvg } from '../../src/neuroscifi/presence/web/renderer.mjs';
import { MotionEngine } from '../../src/neuroscifi/presence/web/motion.mjs';
import { ACCENT_TONES, HOLDABLE, ROLE_NAMES, SIZES, STROKE, pointsFor } from '../../src/neuroscifi/presence/web/contracts.mjs';

let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; };
const base = { condition: [], others: [], secondary: [], priority: 'foreground', interaction: [] };
const scene = (concept, size = 'normal', extra = {}) => plan({ ...base, ...extra, concept }, { size });
const shown = (s) => Object.keys(s.slots).filter((k) => s.slots[k].visible !== false);
const CREATURE = ['body', 'eyeL', 'eyeR'];
const VIEWBOX = 112;            // renderer.createSvg: viewBox -6 -6 112 112
const COMPACT_PX = 40;          // the compact figure the rule is written for (the header, Pocket's header)
const verbose = !!process.env.NSF_VERBOSE;

// ---- the scenes ---------------------------------------------------------------------------------------------------
const ACTIVITY = ['reading', 'computing', 'researching', 'discovery', 'ideation', 'experiment', 'exploration', 'construction',
  'execution', 'listening', 'growth', 'achievement'];
ok(JSON.stringify(Object.keys(DOODLES)) === JSON.stringify(ACTIVITY), 'the twelve activity scenes, in their order');
ok(ACTIVITY.every((n) => CANONICAL_NAMES.includes(n)) && CANONICAL_NAMES.length + SYSTEM_NAMES.length === 23, 'the 23 names stay');
// one accent colour per scene, the one each had before Neuro joined it
const ACCENT = { reading: 'purple', computing: 'mint', researching: 'yellow', discovery: 'yellow', ideation: 'yellow',
  experiment: 'purple', exploration: 'purple', construction: 'mint', execution: 'blue', listening: 'mint', growth: 'mint',
  achievement: 'purple' };
// what the creature wears or carries (held: it moves with the body), by scene
const HELD = { listening: ['m0', 'm1', 'm2'], ideation: ['m0', 'm1', 'm2', 'a0', 'a1', 'a2'],
  exploration: ['m0', 'm1', 'm2', 'm3', 'm4', 'a0', 'a1'] };
// what Pocket's indicator draws: the object marks today's indicator showed (body and its first two marks, now m0-m2);
// growth keeps both leaves; reading, computing and researching show their object, not the bare figure (ADR-114)
const INDICATOR = { growth: ['m0', 'm1', 'm2', 'm3'], experiment: ['m0', 'm1', 'a0'], construction: ['m0', 'm1', 'm3'],
  computing: ['m0', 'm1', 'm2', 'a0'] };
// what the creature wears: the only marks that may sit on its head
const WORN = { listening: ['m0', 'm1', 'm2'] };
// the variants kept for the owner (tests/presence/variants.mjs, not shipped): every rule below holds for each of them
// as for the shipped scene; drawVariant(name, key) draws one in place of the shipped scene, drawVariant(name) puts the
// shipped one back
const drawVariant = (name, key = null) => drawKept(canonical, name, key);
const KEPT = kept(canonical.KIT, DOODLES);
const CASES = [...ACTIVITY.map((n) => [n, null]), ...Object.entries(KEPT).flatMap(([n, by]) => Object.keys(by).map((k) => [n, k]))];
const label = (name, key) => (key ? `${name} variant ${key}` : name);
// the mark a variant seats the creature on in place of the ground (on the summit)
const SEAT = { 'achievement:summit': 'm0' };

// ---- measures -----------------------------------------------------------------------------------------------------
const soloArea = Math.abs(g.area(g.resample(presentBody(), pointsFor('body'))));
// the creature against its solo (present) body, as a scale: the square root of the ratio of their areas
const scaleOf = (s) => Math.sqrt(Math.abs(g.area(s.slots.body.pts)) / soloArea);
// the clear gap between the two eye strokes (edge to edge), in units and in px of a figure `px` wide
function eyeGap(s, px = COMPACT_PX) {
  const a = g.bbox(s.slots.eyeL.pts), b = g.bbox(s.slots.eyeR.pts), units = b[0] - a[2] - STROKE[s.slots.eyeL.width];
  return { units, px: (units * px) / VIEWBOX };
}
const segs = (p) => { const out = []; for (let i = 0; i + 3 < p.length; i += 2) out.push([p[i], p[i + 1], p[i + 2], p[i + 3]]); return out; };
function segDist([ax, ay, bx, by], [cx, cy, dx, dy]) {
  const pt = (px, py, x0, y0, x1, y1) => {
    const vx = x1 - x0, vy = y1 - y0, L = vx * vx + vy * vy, t = L ? Math.max(0, Math.min(1, ((px - x0) * vx + (py - y0) * vy) / L)) : 0;
    return Math.hypot(px - x0 - t * vx, py - y0 - t * vy);
  };
  const cross = (x0, y0, x1, y1, x2, y2) => (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0);
  const d1 = cross(ax, ay, bx, by, cx, cy), d2 = cross(ax, ay, bx, by, dx, dy), d3 = cross(cx, cy, dx, dy, ax, ay), d4 = cross(cx, cy, dx, dy, bx, by);
  if (((d1 > 0) !== (d2 > 0)) && ((d3 > 0) !== (d4 > 0))) return 0;
  return Math.min(pt(ax, ay, cx, cy, dx, dy), pt(bx, by, cx, cy, dx, dy), pt(cx, cy, ax, ay, bx, by), pt(dx, dy, ax, ay, bx, by));
}
// the clear space between two drawn marks, ink edge to ink edge (their centre lines' distance less both half strokes)
function clearance(s, a, b) {
  let d = Infinity;
  for (const x of segs(s.slots[a].pts)) for (const y of segs(s.slots[b].pts)) d = Math.min(d, segDist(x, y));
  return d - STROKE[s.slots[a].width] / 2 - STROKE[s.slots[b].width] / 2;
}
function inside(p, x, y) {   // point in polygon (even-odd), p a closed outline's points
  let c = false;
  for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) {
    const [xi, yi, xj, yj] = [p[i], p[i + 1], p[j], p[j + 1]];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}
const pointsOf = (p) => Array.from({ length: p.length / 2 }, (_, i) => [p[2 * i], p[2 * i + 1]]);
const r2 = (v) => Math.round(v * 100) / 100;

// ---- Neuro is in every activity scene, at every size it is drawn whole; no face beyond its two eyes ------------------
const rows = [];
for (const [name, key] of CASES) {
  drawVariant(name, key);
  for (const size of ['expanded', 'normal', 'compact']) {
    const s = scene(name, size), at = `${label(name, key)} at ${size}`;
    ok(s.tier === 'A' && !s.fallbackReason && validateScene(s).length === 0, `${at}: a valid Tier A scene`);
    ok(CREATURE.every((k) => s.slots[k]?.visible), `${at}: the creature, body and both eyes`);
    ok([...CREATURE, 'ground'].every((k) => s.slots[k]?.tone === 'ink' && s.slots[k].width === 'bold' && !s.slots[k].fill && !s.slots[k].dash),
      `${at}: the creature and the ground in ink, bold, unfilled`);
    ok(s.slots.body.closed && eyeMarkKind(s.slots.eyeL)?.kind === 'open' && eyeMarkKind(s.slots.eyeR)?.kind === 'open', `${at}: a closed body, attentive eyes`);
    // the eyes are its own: the seated pair, 7.8 units apart, 6.4 tall
    const L = g.bbox(s.slots.eyeL.pts), R = g.bbox(s.slots.eyeR.pts);
    ok(Math.abs((R[0] - L[0]) - SEAT_EYES.gap) < 0.01 && Math.abs((L[3] - L[1]) - 2 * SEAT_EYES.half) < 0.01, `${at}: the seated eye pair`);
    const scale = scaleOf(s);
    // A3: the creature at least 0.62 of its solo size, by area; one size in all twelve
    ok(scale >= 0.62 && scale <= 0.7, `${at}: the creature is ${r2(scale)} of its solo size (0.62 to 0.70)`);
    const marks = shown(s).filter((k) => !CREATURE.includes(k));
    const eyePts = [...pointsOf(s.slots.eyeL.pts), ...pointsOf(s.slots.eyeR.pts)];
    const eyeC = [(L[0] + R[2]) / 2, (L[1] + L[3]) / 2];
    for (const k of marks) {
      const m = s.slots[k];
      // nothing in front of the eyes: every other mark keeps clear of them, ink to ink, and no closed mark (filled or
      // not) holds an eye inside it
      for (const e of ['eyeL', 'eyeR']) ok(clearance(s, k, e) >= 1, `${at}: ${k} clear of ${e} (${r2(clearance(s, k, e))} units)`);
      ok(!m.closed || !eyePts.some(([x, y]) => inside(m.pts, x, y)), `${at}: ${k} does not enclose an eye`);
      // nothing but the eyes inside the outline: a mark may touch or overlap the outline (a cup on the ear, the map
      // held against the side), never lie within it, and nothing of it within 14 units of the eyes (a mouth, brows)
      const pts = pointsOf(m.pts), within = pts.filter(([x, y]) => inside(s.slots.body.pts, x, y));
      ok(within.length <= 0.3 * pts.length, `${at}: ${k} lies outside the outline (${within.length} of ${pts.length} points within)`);
      ok(!within.some(([x, y]) => Math.hypot(x - eyeC[0], y - eyeC[1]) < 14), `${at}: nothing of ${k} inside the outline near the eyes`);
      // no limbs: only what it wears or carries touches its outline; anything else keeps a clear gap to it
      if (!s.held.includes(k) && k !== 'ground' && SEAT[`${name}:${key}`] !== k) ok(clearance(s, k, 'body') >= 1, `${at}: ${k} clear of the outline, not joined to it (${r2(clearance(s, k, 'body'))} units)`);
      // no hat, no antenna: a mark above the head that it does not wear keeps one stroke width of clear space to it
      const [hx0, hy0, hx1] = g.bbox(s.slots.body.pts), [mx0, , mx1, my1] = g.bbox(m.pts);
      if (!(WORN[name] ?? []).includes(k) && my1 <= hy0 + 6 && mx1 > hx0 && mx0 < hx1) {
        ok(clearance(s, k, 'body') >= STROKE.bold, `${at}: ${k} above the head, a stroke width clear of it (${r2(clearance(s, k, 'body'))} units)`);
      }
      // no single eye on an object: no filled round dot of about an eye's size at the eyes' height
      const [dx0, dy0, dx1, dy1] = g.bbox(m.pts), side = Math.max(dx1 - dx0, dy1 - dy0);
      const rad = pointsOf(m.pts).map(([x, y]) => Math.hypot(x - (dx0 + dx1) / 2, y - (dy0 + dy1) / 2));
      if (m.fill && m.closed && side <= 10 && Math.min(...rad) >= 0.75 * Math.max(...rad)) {
        ok(Math.abs((dy0 + dy1) / 2 - eyeC[1]) > 12, `${at}: ${k}, a filled dot, is not at the eyes' height (an eye on an object)`);
      }
    }
    // no second pair of eyes: no two round marks of about the same size side by side at eye scale
    const round = marks.map((k) => [k, g.bbox(s.slots[k].pts)]).filter(([k, [x0, y0, x1, y1]]) => s.slots[k].closed
      && Math.max(x1 - x0, y1 - y0) <= 14 && (x1 - x0) / Math.max(y1 - y0, 1e-9) > 0.6 && (x1 - x0) / Math.max(y1 - y0, 1e-9) < 1.67);
    for (let i = 0; i < round.length; i++) for (let j = i + 1; j < round.length; j++) {
      const [ka, a] = round[i], [kb, b] = round[j], sa = Math.max(a[2] - a[0], a[3] - a[1]), sb = Math.max(b[2] - b[0], b[3] - b[1]);
      const dx = Math.abs((a[0] + a[2]) / 2 - (b[0] + b[2]) / 2), dy = Math.abs((a[1] + a[3]) / 2 - (b[1] + b[3]) / 2), sz = Math.max(sa, sb);
      ok(!(Math.max(sa, sb) / Math.min(sa, sb) <= 1.4 && dy < 0.6 * sz && dx < 3 * sz), `${at}: ${ka} and ${kb} are not a pair of eyes`);
    }
    // the eyes sit inside the outline with room: at least 2 units of clear space to it (the solo body has 1.5)
    const room = Math.min(clearance(s, 'eyeL', 'body'), clearance(s, 'eyeR', 'body'));
    ok(room >= 2, `${at}: the eyes clear of the outline (${r2(room)} units)`);
    // the gaze: the eye pair turned sideways toward the object as far as that rule allows (half a unit further and it
    // would come within 2.2 units of the outline); ideation's bulb is straight above, so its eyes look up instead
    if (name !== 'ideation') {
      const side = Math.sign(s.focus[0] - (L[0] + R[2]) / 2), moved = (e) => ({ ...s, slots: { ...s.slots, [e]: { ...s.slots[e],
        pts: Float64Array.from(s.slots[e].pts, (v, i) => (i % 2 ? v : v + 0.5 * side)) } } });
      const further = Math.min(clearance(moved('eyeL'), 'eyeL', 'body'), clearance(moved('eyeR'), 'eyeR', 'body'));
      ok(side > 0 && further < 2.2, `${at}: the eyes turned toward the object as far as the eye rule allows (${r2(further)} units half a unit further)`);
    }
    // the object ensemble: five ink marks and three accent marks at most, m5 and a3 left to the overlays; one accent
    // colour, counted over every slot (the ground and the creature included)
    const objects = Object.keys(s.slots).filter((k) => HOLDABLE.includes(k));
    ok(!objects.includes('m5') && !objects.includes('a3'), `${at}: m5 and a3 stay free`);
    ok(objects.every((k) => (k[0] === 'm') === !ACCENT_TONES.includes(s.slots[k].tone)), `${at}: ink marks in m0-m4, accent marks in a0-a2`);
    const tones = new Set(Object.values(s.slots).map((m) => m.tone).filter((t) => ACCENT_TONES.includes(t)));
    ok(tones.size === 1 && tones.has(ACCENT[name]), `${at}: one accent colour, ${ACCENT[name]}`);
    if (size === 'compact' && !key) {
      const gap = eyeGap(s);
      // A3: at least 1 px of clear space between the eyes in a 40 px figure, geometrically (the rendered pixels were
      // measured once, CHARACTER.md)
      ok(gap.px >= 1, `${name}: the clear gap between the eyes at 40 px is ${r2(gap.px)} px`);
      rows.push({ name, scale: r2(scale), gapUnits: r2(gap.units), gapPx: r2(gap.px), room: r2(room), paths: shown(s).length,
        expandedPaths: shown(scene(name, 'expanded')).length });
    }
  }
  drawVariant(name);
}

// ---- one ground and one seat: a change of scene never moves the ground -------------------------------------------
{
  const planned = CASES.map(([n, k]) => { drawVariant(n, k); const s = scene(n); drawVariant(n); return [label(n, k), s, SEAT[`${n}:${k}`]]; });
  ok(new Set(planned.map(([, s]) => Array.from(s.slots.ground.pts, (v) => v.toFixed(6)).join(','))).size === 1, 'every scene and variant draws the same ground stroke');
  const seat = (s) => Math.max(...pointsOf(s.slots.body.pts).map(([, y]) => y));
  const groundY = scene('reading').slots.ground.pts[1], seat0 = seat(scene('reading'));
  for (const [n, s, on] of planned) {
    // on the ground; a variant that seats it elsewhere (the summit) has it rest on that mark's top as on the ground
    const lineY = on ? g.bbox(s.slots[on].pts)[1] : groundY;
    ok((on || Math.abs(seat(s) - seat0) < 1) && lineY - seat(s) > 1.5 && lineY - seat(s) < 3,
      `${n}: the creature sits on ${on ? 'its seat' : 'the ground'} (its lowest point ${r2(lineY - seat(s))} units above it)`);
  }
  // the morph: an engine (with its life layer) walked from every scene to every other; the ground never moves
  let moved = 0;
  for (const [, a] of planned) {
    const e = new MotionEngine();
    let t = 0;
    e.setScene(a, { t, instant: true });
    for (const [, b] of planned) {
      if (b === a) continue;
      e.setScene(b, { t });
      for (let f = 0; f < 40; f++) {
        e.step(1 / 30, t += 1 / 30);
        const p = e.view(e.slots.get('ground'));
        for (let i = 1; i < p.length; i += 2) moved = Math.max(moved, Math.abs(p[i] - groundY));
      }
    }
  }
  ok(moved < 1e-6, `the ground stays where it is through every change of scene (moved at most ${moved.toExponential(1)} units)`);
}

// ---- the creature uses its object: what it holds, and the roles of the marks --------------------------------------
for (const [name, key] of [...[...CANONICAL_NAMES, ...SYSTEM_NAMES].map((n) => [n, null]), ...CASES.filter(([, k]) => k)]) {
  if (key) drawVariant(name, key);
  const c = composition(name);
  const marks = Object.keys(c.slots).filter((k) => HOLDABLE.includes(k));
  ok(marks.every((k) => ROLE_NAMES.includes(c.roles[k])) && Object.keys(c.roles).every((k) => marks.includes(k)),
    `${name}: every mark has its role named, and only its marks`);
  ok(JSON.stringify(c.held) === JSON.stringify(marks.filter((k) => c.roles[k] === 'held')), `${name}: held is the marks whose role is held`);
  const want = HELD[name] ?? [];
  ok(JSON.stringify(c.held) === JSON.stringify(want), `${label(name, key)}: holds ${want.join(', ') || 'nothing'}`);
  // a held mark moves exactly with the body: it has no motion of its own that moves it away (a twinkle in place or
  // the level of the bars only)
  for (const k of c.held) ok(c.slots[k].anims.every((a) => a.k === 'twinkle' || a.k === 'level'), `${label(name, key)}: held ${k} moves only with the body`);
  if (key) drawVariant(name);
}
for (const [name, key] of CASES) for (const size of ['expanded', 'normal', 'compact']) {
  drawVariant(name, key);
  const s = scene(name, size);
  ok(Object.entries(s.roles).every(([k, v]) => s.slots[k] && ROLE_NAMES.includes(v)), `${label(name, key)} at ${size}: the scene carries every mark's role`);
  drawVariant(name);
}
// the acts the scenes draw: a cube set down touches the ones under it at the bottom of its travel (at full energy)
// and is lifted clear of them at rest; the peak above the creature's head; the liquid inside the flask; the cursor
// and the text on the laptop's screen, its deck clear of the ground; on the summit the flag stands beside the creature;
// the planted flag is taller than it; the kept indicator keeps the flag
{
  // how far the top mark drops before it touches a mark under it (to 0.01 unit), against how far its bob takes it
  const lands = (s, top, under) => {
    const amp = s.slots[top].anims.find((an) => an.k === 'bob').amp;
    const at = (d) => Math.min(...under.map((u) => clearance({ ...s, slots: { ...s.slots, [top]: { ...s.slots[top], pts: Float64Array.from(s.slots[top].pts, (v, i) => (i % 2 ? v + d : v)) } } }, top, u)));
    let lo = 0, hi = 3 * amp;
    while (hi - lo > 0.01) { const mid = (lo + hi) / 2; if (at(mid) > 0) lo = mid; else hi = mid; }
    return [at(0) >= 1 && lo <= amp && amp - lo < 0.5, lo, amp];
  };
  const bboxOf = (s, k) => g.bbox(s.slots[k].pts);
  let s = scene('construction');
  const [ok1, gap, amp] = lands(s, 'm2', ['m0', 'm3']);
  ok(ok1, `construction: the top cube lands between the two below at the bottom of its travel (it drops ${r2(gap)} units to touch, travel ${r2(amp)})`);
  ok(['m2', 'a0'].every((k) => s.slots[k].anims.some((an) => an.k === 'bob')) && ['m0', 'm1', 'm3', 'm4'].every((k) => !s.slots[k].anims.length),
    'construction: the top cube moves; the two below stand');
  s = scene('achievement');
  ok(bboxOf(s, 'body')[1] - bboxOf(s, 'm0')[1] >= 6, `achievement: the peak stands above the creature's head (by ${r2(bboxOf(s, 'body')[1] - bboxOf(s, 'm0')[1])} units)`);
  s = scene('experiment');
  ok(clearance(s, 'a0', 'm0') >= 0, `experiment: the liquid inside the flask, clear of its stroke (${r2(clearance(s, 'a0', 'm0'))} units)`);
  s = scene('computing');
  const [sx0, sy0, sx1, sy1] = bboxOf(s, 'm0'), inScreen = (k) => { const [x0, y0, x1, y1] = bboxOf(s, k); return x0 > sx0 && x1 < sx1 && y0 > sy0 && y1 < sy1; };
  ok(inScreen('m2') && inScreen('a0') && clearance(s, 'm2', 'm0') >= 1 && clearance(s, 'a0', 'm0') >= 1, 'computing: the text and the cursor on the screen, clear of its edges');
  ok(clearance(s, 'm1', 'ground') >= 1, `computing: the keyboard deck clear of the ground stroke (${r2(clearance(s, 'm1', 'ground'))} units)`);
  drawVariant('achievement', 'summit');
  s = scene('achievement');
  const [, top] = bboxOf(s, 'm0'), [fx0] = bboxOf(s, 'm2'), [, , bx2, by2] = bboxOf(s, 'body');
  ok(Math.abs(by2 - top) < 3 && fx0 > bx2, 'kept achievement on the summit: the creature on the summit, the flag beside it');
  drawVariant('achievement', 'planted');
  s = scene('achievement');
  ok(bboxOf(s, 'm0')[1] < bboxOf(s, 'body')[1] - 10 && bboxOf(s, 'm1')[1] > bboxOf(s, 'm0')[1], 'kept achievement, flag planted: the flag taller than the creature, the peak below it');
  drawVariant('achievement', 'flagKept');
  ok(composition('achievement').indicator.includes('a0'), 'kept achievement indicator: it keeps the flag');
  drawVariant('achievement');
}
// the held object leaves the creature's hold only to an overlay that takes its slot (never here: m5 and a3 are free)
ok(JSON.stringify(scene('listening', 'normal', { condition: ['awaiting_permission'] }).held) === '["m0","m1","m2"]', 'listening keeps its headphones under a question');
ok(scene('listening', 'normal', { condition: ['awaiting_permission'] }).roles.m5 === 'standing' && scene('present', 'normal', { subtle: true }).roles.a3 === 'spark',
  'an overlay names its own roles: the condition mark stands, the dot is a spark');

// ---- the focus: where the creature's attention is, for the behaviour layer ---------------------------------------
for (const [name, key] of CASES) {
  drawVariant(name, key);
  const s = scene(name), f = s.focus, at = label(name, key);
  ok(Array.isArray(f) && f.length === 2 && f.every((v) => v >= -4 && v <= 104), `${at}: a focus point on the canvas (${f})`);
  ok(f && !inside(s.slots.body.pts, f[0], f[1]), `${at}: the focus is outside the creature's outline`);
  ok(JSON.stringify(scene(name, 'compact').focus) === JSON.stringify(f), `${at}: the same focus at every size`);
  drawVariant(name);
}
ok(scene('present').focus === null && Array.isArray(scene('asking').focus) && JSON.stringify(scene('asking').focus) === JSON.stringify(composition('asking').focus),
  'present has no focus; asking looks at its question');
for (const bad of [[50], [50, 120], [NaN, 10], 'm0', { x: 1, y: 2 }]) {
  ok(validateScene({ ...scene('reading'), focus: bad }).some((x) => /focus/.test(x)), `focus ${JSON.stringify(bad)} rejected`);
}
ok(validateScene(scene('reading')).length === 0 && validateScene({ ...scene('reading'), focus: null }).length === 0, 'a focus point or null is valid');

// ---- Pocket's 22 px indicator, through the path Pocket uses -------------------------------------------------------
// Pocket's indicator is a second Renderer (Presence.addIndicator: keep, keepWithoutEyes, crop) on the engine of the
// header figure, which is compact. A minimal DOM stands in for the page.
const doc = { createElementNS: (ns, tag) => node(tag) };
function node(tag) {
  const attrs = new Map();
  return { tag, ownerDocument: doc, children: [], setAttribute: (k, v) => attrs.set(k, String(v)), getAttribute: (k) => attrs.get(k) ?? null,
    hasAttribute: (k) => attrs.has(k), removeAttribute: (k) => attrs.delete(k), append(...c) { this.children.push(...c); } };
}
function pocketIndicator(name, heroSize = 'compact') {
  const engine = new MotionEngine();
  engine.reduced = true;
  engine.setScene(scene(name, heroSize), { instant: true });
  const svg = createSvg(doc), r = new Renderer(svg, { keep: SIZES.indicator.slots, keepWithoutEyes: SIZES.indicator.objectSlots, crop: true });
  r.draw(engine);
  const paths = svg.children.find((c) => c.tag === 'g').children;
  const drawn = paths.filter((p) => p.getAttribute('class') !== 'pc-off');
  const [vx, vy, side] = svg.getAttribute('viewBox').split(' ').map(Number);
  // each drawn path's points in the viewBox's own frame (0..1): what the 22 px picture shows
  const shape = drawn.map((p) => `${p.getAttribute('data-slot')}:${(p.getAttribute('d').match(/-?\d+(\.\d+)?/g) ?? []).map(Number)
    .map((v, i) => ((v - (i % 2 ? vy : vx)) / side).toFixed(3)).join(',')}`).join(' ');
  return { slots: drawn.map((p) => p.getAttribute('data-slot')), shape, side };
}
for (const [name, key] of CASES) {
  drawVariant(name, key);
  const comp = composition(name), want = key ? comp.indicator : INDICATOR[name] ?? ['m0', 'm1', 'm2'];
  const pocket = pocketIndicator(name);
  ok(JSON.stringify(comp.indicator) === JSON.stringify(want), `${label(name, key)}: the indicator names ${want}`);
  ok(JSON.stringify(pocket.slots.slice().sort()) === JSON.stringify(want.slice().sort()), `${name}: Pocket's indicator draws ${want} (drew ${pocket.slots})`);
  ok(!pocket.slots.some((k) => [...CREATURE, 'ground'].includes(k)), `${name}: Pocket's indicator draws no creature and no ground`);
  ok(want.every((k) => scene(name, 'compact').slots[k]?.visible), `${name}: the header figure draws every mark the indicator keeps`);
  // one indicator picture per activity: the same beside any hero size, and the same as the planner's indicator size
  // (the gallery's), so the gallery shows what Pocket shows
  for (const size of ['normal', 'expanded', 'indicator']) ok(pocketIndicator(name, size).shape === pocket.shape, `${name}: the indicator beside a ${size} figure is the same picture`);
  // drawn at today's size: the object is scaled back by 1 / indicatorScale, so its strokes keep today's proportion
  const k = comp.indicatorScale, s = scene(name, 'compact'), [x0, y0, x1, y1] = want.map((m) => g.bbox(s.slots[m].pts))
    .reduce((a, b) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])]);
  ok(Math.abs(pocket.side - (Math.max(x1 - x0, y1 - y0) / k + 8)) < 0.05, `${name}: the indicator draws the object at 1 / ${k} of the scene's size`);
  drawVariant(name);
}
ok(ACTIVITY.every((n) => canonical.CANONICAL[n] === DOODLES[n]), 'after the variants the shipped scenes are drawn again');
ok(pocketIndicator('responding').slots.slice().sort().join() === 'body,m0,m1', 'a scene without eyes that names no indicator keeps body and its first marks');
ok(pocketIndicator('present').slots.slice().sort().join() === 'body,eyeL,eyeR', 'the figure that is not an activity keeps body and eyes');

// the kept variants are test data: no module of the product imports anything under tests/ (a static import, an
// export from, or a dynamic import whose specifier resolves into the tests folder)
{
  const here = dirname(fileURLToPath(import.meta.url)), root = resolve(here, '../..'), tests = join(root, 'tests') + sep;
  const walk = (d) => readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(d, e.name)) : [join(d, e.name)]));
  const modules = walk(join(root, 'src')).filter((f) => ['.mjs', '.js'].includes(extname(f)));
  const into = modules.flatMap((f) => [...readFileSync(f, 'utf8').matchAll(/(?:\bfrom\s*|\bimport\s*\(?\s*)['"]([^'"]+)['"]/g)]
    .map((m) => m[1]).filter((s) => s.startsWith('.') || s.startsWith('/')).map((s) => [f, resolve(dirname(f), s)])
    .filter(([, r]) => r.startsWith(tests)).map(([f, r]) => `${f.slice(root.length + 1)} -> ${r.slice(root.length + 1)}`));
  ok(modules.length > 30 && into.length === 0, `no module under src/ imports from tests/ (${modules.length} modules; ${into.join(', ') || 'none'})`);
}
if (verbose) {
  console.log('scene         scale  eye gap at 40 px  eyes to outline  paths at 40 / 240 px');
  for (const r of rows) console.log(`${r.name.padEnd(13)} ${String(r.scale).padEnd(6)} ${String(r.gapUnits).padStart(4)} u = ${String(r.gapPx).padEnd(5)} px  ${String(r.room).padStart(5)} u          ${r.paths} / ${r.expandedPaths}`);
}
console.log(`presence character checks passed: ${checks}`);
