// The things the entity makes (docs/presence/EXPRESSIVE_FORM.md §Objects). A thing is two to five soft shapes and how
// each sits to the one before it: "cap wide dome, stem tall rod under". Nothing here knows a thing by name: the local
// model writes such a line for an idea it was told about (presence/drawing.py LINE, the same words), and where no
// line is known, an idea gets an abstract token made from its measured meaning, which claims to be no picture.
// Every shape has the same number of points, so any thing can flow into any other and into a plain drop of matter.
// Pure: no clock, no DOM, no Math.random.
import { clamp, hash, lerp, rng } from './morphology.mjs';

export const FORMS = Object.freeze(['ball', 'box', 'rod', 'cone', 'cup', 'dome', 'drop', 'leaf', 'hoop', 'star', 'wave', 'coil', 'bolt']);
export const SIZES = Object.freeze({ tiny: [0.26, 0.26], small: [0.5, 0.5], big: [1, 1], wide: [1.24, 0.5], tall: [0.46, 1.2] });
export const SITS = Object.freeze(['on', 'under', 'in', 'beside', 'across', 'around']);
export const N = 33, MOST = 5;                // points of a shape (the first again at the end of a closed one); shapes of a line
const OPEN = new Set(['rod', 'wave', 'coil', 'bolt']);      // lines, not surfaces
const TAU = Math.PI * 2;
const NAME = '[a-z]{2,10}', BODY = `(${Object.keys(SIZES).join('|')}) (${FORMS.join('|')})`;
const FIRST = new RegExp(`^(${NAME}) ${BODY}$`), NEXT = new RegExp(`^(${NAME}) (twice )?${BODY} (${SITS.join('|')})$`);

// One line as a list of shapes, or null when anything in it is outside the grammar. Never repaired.
export function parse(line) {
  if (typeof line !== 'string' || line.length > 260) return null;
  const said = line.split(', '); if (said.length < 2 || said.length > MOST) return null;
  const out = [];
  for (const [i, s] of said.entries()) {
    const m = (i ? NEXT : FIRST).exec(s); if (!m) return null;
    out.push(i ? { twice: !!m[2], size: m[3], form: m[4], sits: m[5] } : { twice: false, size: m[2], form: m[3], sits: null });
  }
  return faceless(out) && !eyed(build(out).parts) ? out : null;
}
// The same in the finished thing, however it was said: two like marks side by side inside something larger.
const box = ({ pts }) => { let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity; for (let i = 0; i < pts.length; i += 2) { a = Math.min(a, pts[i]); c = Math.max(c, pts[i]); b = Math.min(b, pts[i + 1]); d = Math.max(d, pts[i + 1]); } return { x: (a + c) / 2, y: (b + d) / 2, w: c - a, h: d - b }; };
const eyed = (parts) => { const q = parts.map(box), within = (m, o) => Math.max(m.w, m.h) < 0.45 * Math.max(o.w, o.h) && Math.abs(m.x - o.x) + m.w / 2 < o.w * 0.55 && Math.abs(m.y - o.y) + m.h / 2 < o.h * 0.55; return q.some((o, k) => !parts[k].open && q.some((m, i) => q.some((p, j) => j > i && i !== k && j !== k && within(m, o) && within(p, o) && Math.abs(m.y - p.y) < 0.14 && Math.abs(m.x - p.x) > 0.06 && Math.abs(m.h - p.h) < 0.14 && Math.abs(m.w - p.w) < 0.14))); };
// Two small marks inside something, or two round ones on top of it, would be eyes: no thing has a face (the only eyes are the entity's own).
const faceless = (list) => !list.some((p) => p.twice && ((['in', 'across'].includes(p.sits) && ['tiny', 'small'].includes(p.size)) || (['ball', 'hoop'].includes(p.form) && ['in', 'across', 'on'].includes(p.sits))));

// ---- the shapes, in a box of -0.5..0.5 both ways -------------------------------------------------------------------------
const round = (f, n = 72) => Array.from({ length: n + 1 }, (_, i) => f(-Math.PI / 2 + (i / n) * TAU, i / n));
const soft = (corners, r) => {       // a polygon with round corners
  const out = [], n = corners.length;
  for (let i = 0; i < n; i++) {
    const p = corners[i], a = corners[(i + n - 1) % n], b = corners[(i + 1) % n], to = (q) => { const d = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, k = Math.min(r, d / 2) / d; return [p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k]; }, s = to(a), e = to(b);
    for (let k = 0; k <= 6; k++) { const t = k / 6, u = 1 - t; out.push([u * u * s[0] + 2 * u * t * p[0] + t * t * e[0], u * u * s[1] + 2 * u * t * p[1] + t * t * e[1]]); }
  }
  return [...out, out[0]];
};
const line = (f, n = 72) => Array.from({ length: n + 1 }, (_, i) => f(i / n));
const SHAPE = {
  ball: () => round((a) => [0.5 * Math.cos(a), 0.5 * Math.sin(a)]),
  hoop: () => round((a) => [0.5 * Math.cos(a), 0.5 * Math.sin(a)]),
  box: () => soft([[0, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5], [-0.5, -0.5]], 0.16),
  cone: () => soft([[0, -0.54], [0.5, 0.5], [-0.5, 0.5]], 0.17),
  dome: () => soft([...line((t) => [-0.5 * Math.cos(Math.PI * t), 0.5 - Math.sin(Math.PI * t) ** 0.8], 14)], 0.1),
  cup: () => soft([...line((t) => [0.5 * Math.cos(Math.PI * t), -0.5 + Math.sin(Math.PI * t) ** 0.8], 14)], 0.1),
  drop: () => round((a) => { const u = (1 + Math.sin(a)) / 2; return [0.5 * Math.cos(a) * u ** 0.55, 0.5 * Math.sin(a)]; }),
  leaf: (w, h) => { const up = h >= w; return round((a) => { const s = Math.sin(a), c = Math.cos(a) * Math.abs(Math.cos(a)) ** 0.5; return up ? [0.5 * c * 0.9, 0.5 * s] : [0.5 * s, 0.5 * c * 0.9]; }); },
  star: () => round((a, t) => { const r = 0.36 + 0.14 * Math.cos(TAU * 7 * t); return [r * Math.cos(a), r * Math.sin(a)]; }, 140),
  rod: (w, h) => (h >= w ? line((t) => [0, 0.5 - t]) : line((t) => [t - 0.5, 0])),
  wave: (w, h) => (h > w * 1.4 ? line((t) => [0.5 * Math.sin(TAU * 1.25 * t), 0.5 - t]) : line((t) => [t - 0.5, 0.42 * Math.sin(TAU * 1.5 * t)])),
  coil: () => line((t) => { const a = TAU * 2.1 * t, r = 0.06 + 0.44 * t; return [r * Math.cos(a), r * Math.sin(a)]; }, 120),
  bolt: (w, h) => (h >= w ? line((t) => { const k = t * 3, i = Math.min(2, Math.floor(k)), z = [0.2, -0.45, 0.45, -0.2]; return [lerp(z[i], z[i + 1], k - i), t - 0.5]; }) : line((t) => { const k = t * 4, i = Math.min(3, Math.floor(k)), z = [0.5, -0.15, 0.15, -0.4, -0.5]; return [t - 0.5, lerp(z[i], z[i + 1], k - i)]; })),
};
// walked at even steps, N points
function walk(pts, n = N) {
  const at = [0]; for (let i = 1; i < pts.length; i++) at.push(at[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
  const len = at.at(-1) || 1, out = new Float64Array(2 * n);
  for (let k = 0, i = 0; k < n; k++) { const d = (k / (n - 1)) * len; while (i < pts.length - 2 && at[i + 1] < d) i++; const t = clamp((d - at[i]) / (at[i + 1] - at[i] || 1), 0, 1); out[2 * k] = lerp(pts[i][0], pts[i + 1][0], t); out[2 * k + 1] = lerp(pts[i][1], pts[i + 1][1], t); }
  return out;
}
const DROP = walk(SHAPE.ball());

// ---- putting them together -------------------------------------------------------------------------------------------------
// Where each shape sits: boxes first, each touching the one it belongs to, then all of it drawn to one size (about 1
// across, its middle at 0,0). A line stays thin whatever its size says.
export function build(list) {
  const placed = []; let before = null, whole = null, host = null;     // host: the last shape that carries others
  const join = (b) => { whole = whole ? [Math.min(whole[0], b[0]), Math.min(whole[1], b[1]), Math.max(whole[2], b[2]), Math.max(whole[3], b[3])] : [...b]; };
  for (const p of list) {
    let [w, h] = SIZES[p.size];
    if (p.form === 'rod') { if (p.size === 'wide') [w, h] = [1.1, 0.04]; else if (p.size === 'tall') [w, h] = [0.04, 0.95]; else [w, h] = ['beside', 'across'].includes(p.sits) ? [w, 0.04] : [0.04, h]; }
    if (p.form === 'wave' && h < w) h *= 0.6;
    const side = before && (before.twice || ['in', 'across', 'beside'].includes(before.sits));
    const to = !before ? [0, 0, 0, 0] : !side ? before.box : ['on', 'under', 'around'].includes(p.sits) ? whole : host.box;      // after something at the side: the whole, or what carries it
    const tx = (to[0] + to[2]) / 2, ty = (to[1] + to[3]) / 2, tw = to[2] - to[0], th = to[3] - to[1], into = 0.08;
    let spots = [[0, 0]];
    if (before) switch (p.sits) {
      case 'on': spots = p.twice ? [[tx - Math.max(0.27 * tw, 0.46 * w), to[1] - h / 2 + into], [tx + Math.max(0.27 * tw, 0.46 * w), to[1] - h / 2 + into]] : [[tx, to[1] - h / 2 + into]]; break;
      case 'under': spots = p.twice ? [[tx - Math.max(0.3 * tw, 0.5 * w), to[3] + h / 2 - into], [tx + Math.max(0.3 * tw, 0.5 * w), to[3] + h / 2 - into]] : [[tx, to[3] + h / 2 - into]]; break;
      case 'beside': spots = p.twice ? [[to[0] - w / 2 + into, ty + 0.1 * th], [to[2] + w / 2 - into, ty + 0.1 * th]] : [[to[2] + w / 2 - into, ty]]; break;
      case 'in': { const k = Math.min(1, (0.74 * Math.max(tw, 0.2)) / w, (0.74 * Math.max(th, 0.2)) / h); w *= k; h *= k; spots = p.twice ? [[tx, ty - 0.17 * th], [tx, ty + 0.17 * th]] : [[tx, ty + (before.form === 'cone' ? 0.14 * th : 0)]]; break; }
      case 'around': { const k = Math.max(1, (1.25 * tw) / w, (1.25 * th) / h); w *= k; h *= k; spots = [[tx, ty]]; break; }
      default: w = Math.min(w, 1.12 * tw || w); h = Math.min(h, 1.12 * th || h); spots = p.twice ? [[tx, ty - 0.16 * th], [tx, ty + 0.16 * th]] : [[tx, ty]];
    }
    const boxes = spots.map(([x, y], i) => ({ ...p, x, y, w, h, mirror: p.twice && i === 0, box: [x - w / 2, y - h / 2, x + w / 2, y + h / 2] }));
    placed.push(...boxes); for (const b of boxes) join(b.box);
    const b = boxes.map((q) => q.box); before = { ...p, box: [Math.min(...b.map((q) => q[0])), Math.min(...b.map((q) => q[1])), Math.max(...b.map((q) => q[2])), Math.max(...b.map((q) => q[3]))] };
    if (!p.sits || (['on', 'under', 'around'].includes(p.sits) && !p.twice && !OPEN.has(p.form))) host = before;
  }
  const size = Math.max(whole[2] - whole[0], whole[3] - whole[1], 0.2), cx = (whole[0] + whole[2]) / 2, cy = (whole[1] + whole[3]) / 2;
  const parts = placed.map((p, i) => {
    const pts = walk(SHAPE[p.form](p.w, p.h)), lean = p.twice && p.form === 'leaf' && p.sits === 'beside' ? (p.mirror ? 0.45 : -0.45) : 0, c = Math.cos(lean), s = Math.sin(lean);
    for (let k = 0; k < N; k++) { const x = pts[2 * k] * p.w * (p.mirror ? -1 : 1), y = pts[2 * k + 1] * p.h; pts[2 * k] = (p.x + x * c - y * s - cx) / size; pts[2 * k + 1] = (p.y + x * s + y * c - cy) / size; }
    return { pts, open: OPEN.has(p.form), hollow: p.form === 'hoop', tells: i === 0, back: p.sits === 'around' };
  });
  // painted from the back: what goes around first, then the order it was said in, what lies in or over something last
  return { parts: parts.sort((a, b) => (b.back ? 1 : 0) - (a.back ? 1 : 0)).slice(0, 8), w: (whole[2] - whole[0]) / size, h: (whole[3] - whole[1]) / size };
}

// ---- a token: an idea nobody has drawn ---------------------------------------------------------------------------------------
// One plain solid with something of its own: which, how round, how many parts follows from what was measured about the
// clause it came from (the twelve relations) and from the idea's own name, so one idea always has one token and
// related ideas have related ones. It is no picture of the idea, and nothing on the page says it is.
const LEANS = { connection: ['hoop', 'beside'], hierarchy: ['cone', 'under'], cycle: ['coil', 'in'], opposition: ['bolt', 'across'], growth: ['leaf', 'on'], convergence: ['ball', 'in'], dispersion: ['star', 'around'], flow: ['wave', 'under'], containment: ['cup', 'under'], sequence: ['box', 'beside'], precision: ['drop', 'in'], depth: ['dome', 'under'] };
export function token(key, axes = null) {
  const r = rng(hash(`token ${key}`)), solid = ['ball', 'box', 'dome', 'drop', 'cone', 'leaf'], sizes = ['big', 'big', 'tall', 'wide'];
  const known = Object.entries(axes ?? {}).filter(([a]) => LEANS[a]).sort((a, b) => b[1] - a[1]);
  const top = known.length ? known[Math.min(known.length - 1, Math.floor(r() * 1.99))][0] : Object.keys(LEANS)[Math.floor(r() * 12)];
  const [form, sits] = LEANS[top], line0 = OPEN.has(form) || form === 'hoop', base = solid[Math.floor(r() * solid.length)];
  return [{ twice: false, size: sizes[Math.floor(r() * 4)], form: base, sits: null }, { twice: !line0 && sits === 'beside', size: line0 ? 'small' : r() < 0.5 ? 'small' : 'tiny', form, sits: line0 && sits === 'under' ? 'across' : sits }];
}
// Matter that is not yet anything: what an idea is before it has been understood, and what it goes back to.
export const drop = () => ({ parts: [{ pts: Float64Array.from(DROP, (v) => v * 0.8), open: false, hollow: false, tells: true, back: false }], w: 0.8, h: 0.8 });

// ---- what it uses, in the same shapes -------------------------------------------------------------------------------------------
// Four plain things to work with: something to look through, to read from, pieces to look at, a way with stages. Their
// measures are the entity's own (its seed), and the number of stages is the number the server counted. The pieces stand for
// 'what is being looked through' and count nothing.
export const lens = () => build(parse('rim big hoop, grip small rod under'));
export function page(lines = 3) {
  const b = build([{ twice: false, size: 'big', form: 'box', sits: null }]), p = b.parts[0]; for (let k = 0; k < N; k++) p.pts[2 * k] *= 0.78;
  p.tells = false;
  for (let i = 0; i < clamp(lines, 2, 4); i++) { const y = -0.24 + i * 0.17, w = [0.24, 0.19, 0.25, 0.14][i]; b.parts.push({ pts: walk([[-0.24, y], [w, y]]), open: true, hollow: false, tells: i === 1, back: false }); }
  return { ...b, w: 0.78 };
}
export const piece = (seed, i) => { const r = rng(hash(`${seed} piece ${i}`)), f = ['box', 'ball', 'cone', 'dome', 'leaf'][(i + Math.floor(r() * 5)) % 5]; return build([{ twice: false, size: r() < 0.4 ? 'wide' : 'big', form: f, sits: null }]); };
// A way of `of` stages, the `at`th under way: a soft line with a mark for every stage. More than MARKS would run into each other:
// then the line has only its two ends and one mark as far along as the work is, and claims no number.
export const MARKS = 10;
export function way(of, at, seed = 1) {
  const many = Math.round(of), n = many > MARKS ? (at > 0 ? 3 : 2) : Math.max(1, many), now = many > MARKS ? (at > 0 ? 2 : 0) : at, bow = 0.1 + 0.08 * rng(hash(`way ${seed}`))(), f = (t) => [t - 0.5, -bow * Math.sin(Math.PI * 2 * t) - 0.16 * (t - 0.5)];
  const parts = [{ pts: walk(line(f)), open: true, hollow: false, tells: false, back: false }], s = Math.min(0.16, 0.5 / (many > MARKS ? MARKS : n));
  for (let i = 0; i < n; i++) { const [x, y] = f(n === 1 ? 0.5 : many > MARKS && n === 3 && i === 1 ? clamp((at - 1) / (many - 1), 0.1, 0.9) : i / (n - 1)), k = i + 1 === now ? 1.35 : 1; parts.push({ pts: Float64Array.from(DROP, (v, j) => v * s * k + (j % 2 ? y : x)), open: false, hollow: false, tells: i + 1 === now, full: many <= MARKS && i + 1 < now, back: false }); }
  return { parts, w: 1, h: 0.4 };
}
export const mark = () => ({ parts: [{ pts: walk([[-0.34, 0.02], [-0.1, 0.26], [0.36, -0.28]]), open: true, hollow: false, tells: true, back: false }], w: 0.7, h: 0.55 });
